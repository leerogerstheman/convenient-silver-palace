"""破幕（抽卡）记录：游戏内「破幕记录」对话框 OCR 采集 + 本地存档 + 统计。

游戏路径（2026-12-17 实测）：
  破幕页（ESC 菜单 / 主界面）→ 点底部「记录」图标（在「思绪兑换」和「搭档首演」之间，
  1538x870 基准帧坐标约 (314, 795)）→ 「破幕记录」对话框：
    破幕类型下拉：限时剧目 / 限时独白 / 固定剧目 / 固定独白
    表格列：类型(角色/动机) | 名称 | 破幕类型 | 破幕时间
    每页 5 行，底部「‹ 1/13 ›」翻页
  每个类型切换后表格是异步加载的，需要等页码+行都出现再 OCR。
  注意：破幕记录有约 1 小时延迟（游戏提示），最近 1 小时内的抽卡要等下一次再采。

存档：data/gacha_history.json
  {"uid": "...", "updated": "...", "records": [
      {"key", "type", "name", "banner", "time", "color", "first_seen"}, ...]}
  color = 名称文字颜色（gold/purple/blue/空），是按像素色相猜的稀有度线索，待校准。
  banner = 记录行里的「破幕类型」列（限时剧目/限时独白/固定剧目/固定独白）。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime

from sc import stop as _stop

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(ROOT, "data", "gacha_history.json")

BANNERS = ("限时剧目", "限时独白", "固定剧目", "固定独白")

# 1538x870 基准帧坐标（OCR 会自适应；这些只用于没有文字的图标/箭头）
RECORD_ICON = (314, 795)
TYPE_DROPDOWN = (472, 307)
NEXT_DX = 83          # 下一页箭头相对页码指示器中心的偏移
ROW_HALF = 15         # 同一行内 y 容差

TIME_RE = re.compile(r"(20\d\d)-(\d\d)-(\d\d)\s*(\d\d):(\d\d):(\d\d)")
PAGE_RE = re.compile(r"^\s*(\d{1,3})\s*/\s*(\d{1,3})\s*$")


# ------------------------------------------------------------------ OCR 解析
def _clean(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def norm_time(text: str):
    """'2026-12-1701:25:45' / '2026-12-17 01:25:45' → '2026-12-17 01:25:45'"""
    m = TIME_RE.search(text or "")
    if not m:
        return None
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)} {m.group(4)}:{m.group(5)}:{m.group(6)}"


def find_page_indicator(items):
    """items: [(text, score, (x,y,w,h))] → (page, total, box) | None"""
    for t, _s, b in items:
        m = PAGE_RE.match(_clean(t))
        if m and (b[1] + b[3] / 2) > 560:
            return int(m.group(1)), int(m.group(2)), b
    return None


def classify_color(frame, name_box):
    """名称列文字的主色相 → gold / purple / blue / ''（普通深色文字）。

    注意：只有「角色」名是彩色（紫=4★ 一档），动机名是深色普通字；
    阈值 V>190 很关键，否则深色字的彩色描边会被误判成金色/蓝色。
    """
    if frame is None or not name_box:
        return ""
    y, h = name_box[1], name_box[3]
    y1, y2 = max(0, y - 6), y + h + 6
    x1, x2 = 520, 800
    crop = frame[y1:y2, x1:x2]
    if crop.size == 0:
        return ""
    try:
        import cv2
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    except Exception:
        return ""
    hh, ss, vv = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    mask = (ss > 80) & (vv > 190)
    n = int(mask.sum())
    if n < 25:
        return ""
    hs = hh[mask]
    purple = int(((hs >= 115) & (hs <= 160)).sum())
    gold = int(((hs >= 8) & (hs <= 38)).sum())
    blue = int(((hs >= 86) & (hs < 115)).sum())
    best = max((purple, "purple"), (gold, "gold"), (blue, "blue"))
    if best[0] < 25 or best[0] < 0.5 * n:
        return ""
    return best[1]


def _ocr_colored_name(ocr, frame, cy, color):
    """彩色角色名右侧常带一个金色「升级/重复」小箭头，OCR 会把它读成『众』。

    把非文字色的像素涂成背景色后再 OCR（2x 放大），能稳定得到干净的角色名。
    """
    try:
        import cv2
        import numpy as np
    except Exception:
        return None
    y1, y2 = max(0, int(cy) - 22), int(cy) + 22
    x1, x2 = 520, 800
    cell = frame[y1:y2, x1:x2]
    if cell.size == 0:
        return None
    cell = cell.copy()
    hsv = cv2.cvtColor(cell, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    bright = (s > 70) & (v > 150)
    if color == "purple":
        text = (h >= 115) & (h <= 160) & bright
        other = (h >= 5) & (h <= 45) & bright
    elif color == "gold":
        text = (h >= 5) & (h <= 45) & bright
        other = ((h >= 100) & (h <= 165) & bright)
    elif color == "blue":
        text = (h >= 86) & (h <= 120) & (s > 60) & (v > 140)
        other = (h >= 5) & (h <= 45) & bright
    else:
        return None
    if int(text.sum()) < 25 or int(other.sum()) < 8:
        return None
    bgpix = cell[(s < 40) & (v > 180)]
    bg = tuple(int(x) for x in np.median(bgpix, axis=0)) if len(bgpix) > 50 else (230, 230, 230)
    cell[other] = bg
    up = cv2.resize(cell, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
    res = ocr.read(up, min_score=0.25)
    if not res:
        return None
    parts = sorted(((b[0], t) for t, _s, b in res))
    txt = "".join(t for _x, t in parts).strip()
    return txt or None


def parse_page(items, frame=None, ocr=None):
    """一页记录 → (rows, page, total, indicator_box)。

    rows 按时间升序：[{type,name,banner,time,color}]
    """
    ind = find_page_indicator(items)
    page, total, ibox = ind if ind else (None, None, None)
    times = []
    for t, _s, b in items:
        nt = norm_time(t)
        if nt and (b[1] + b[3] / 2) > 380:
            times.append((nt, b))
    rows = []
    for nt, tb in times:
        cy = tb[1] + tb[3] / 2
        cells = {"type": [], "name": [], "banner": [], "time": []}
        name_box = None
        for t, _s, b in items:
            if b is tb:
                continue
            ccx = b[0] + b[2] / 2
            ccy = b[1] + b[3] / 2
            if abs(ccy - cy) > ROW_HALF:
                continue
            labels = _clean(t)
            if "破幕类型" in labels or "破幕时间" in labels or "名称" == labels or "类型" == labels:
                continue  # 表头
            if norm_time(t):
                continue
            if ccx < 790 and labels in BANNERS:
                continue  # 下拉列表残留 / 表头选中的类型展示
            if ccx < 520:
                cells["type"].append((ccx, labels))
            elif ccx < 800:
                cells["name"].append((ccx, labels))
                if name_box is None:
                    name_box = b
            elif ccx < 960:
                cells["banner"].append((ccx, labels))

        def join(lst):
            lst.sort()
            return "".join(s for _x, s in lst).strip()

        typ = join(cells["type"])
        if "角色" in typ:
            typ = "角色"
        elif "动" in typ or "机" in typ:
            typ = "动机"
        name = join(cells["name"])
        color = classify_color(frame, name_box) if frame is not None else ""
        if ocr is not None and frame is not None and color in ("purple", "gold", "blue"):
            nm = _ocr_colored_name(ocr, frame, cy, color)
            if nm:
                name = nm
        rows.append({
            "type": typ,
            "name": name,
            "banner": join(cells["banner"]),
            "time": nt,
            "color": color,
        })
    rows.sort(key=lambda r: r["time"])
    return rows, page, total, ibox


# ------------------------------------------------------------------ 游戏内采集
class GachaScraper:
    def __init__(self, live, log=None, save_dir=None):
        self.L = live
        self.log = log or (lambda *a: print(time.strftime("[%H:%M:%S]"), *a, flush=True))
        self.save_dir = save_dir

    # -- 基础
    def _text(self):
        return self.L.text()

    def in_dialog(self):
        t = self._text()
        return "破幕记录" in t

    def go_to_pomu(self, tries=8):
        """确保在破幕页：不在的话用 ESC 回菜单，再双击「破幕」，等页面加载。"""
        for _ in range(tries):
            t = self._text()
            if "破幕" in t and ("限时剧目" in t or "破幕记录" in t or "破幕1次" in t):
                return True
            if "破幕" in t and "侦探行令" in t and "待办事项" in t:
                # 在 ESC 菜单：双击 破幕 格子
                self.L.dclick_text("破幕")
                time.sleep(1.0)
                continue
            self.L.press("esc")
            time.sleep(1.2)
        t = self._text()
        return "破幕" in t and ("限时剧目" in t or "破幕记录" in t or "破幕1次" in t)

    def open_dialog(self, timeout=12.0):
        if self.in_dialog():
            return True
        t = self._text()
        if "破幕" not in t or ("限时剧目" not in t and "限时独白" not in t):
            self.log("当前不在破幕页：", t[:70])
            return False
        self.L.click(*RECORD_ICON)
        end = time.time() + timeout
        while time.time() < end:
            _stop.check()
            time.sleep(0.8)
            if self.in_dialog():
                return True
        return False

    def close_dialog(self):
        if not self.in_dialog():
            return True
        self.L.press("esc")
        time.sleep(0.8)
        if self.in_dialog():
            self.L.click(1200, 228)  # 对话框右上 X
            time.sleep(0.8)
        return not self.in_dialog()

    # -- 类型切换
    def _dropdown_open(self, items=None):
        """下拉列表是否展开（选项在 y 330..520、x<720 处出现）。"""
        items = self.L.texts() if items is None else items
        for t, _s, b in items:
            cy = b[1] + b[3] / 2
            cx = b[0] + b[2] / 2
            if _clean(t) in BANNERS and 330 <= cy <= 520 and cx < 720:
                return True
        return False

    def current_banner(self, items=None):
        """下拉框当前显示的破幕类型（标签在 y≈307、x<720）。"""
        items = self.L.texts() if items is None else items
        for t, _s, b in items:
            cy = b[1] + b[3] / 2
            cx = b[0] + b[2] / 2
            if _clean(t) in BANNERS and 290 <= cy <= 325 and cx < 720:
                return _clean(t)
        return None

    def select_banner(self, name, timeout=30.0):
        """打开下拉 → 点 name → 等表格加载出页码。失败时不按 ESC（会关掉对话框）。"""
        box = None
        for attempt in range(2):
            self.L.click(*TYPE_DROPDOWN)
            end = time.time() + 6.0
            while time.time() < end:
                _stop.check()
                time.sleep(0.6)
                items = self.L.texts()
                if not self._dropdown_open(items):
                    continue
                for t, _s, b in items:
                    cy = b[1] + b[3] / 2
                    cx = b[0] + b[2] / 2
                    if _clean(t) == name and 330 <= cy <= 520 and cx < 720:
                        box = b
                        break
                if box is not None or self._dropdown_open(items):
                    break
            if box is not None:
                break
            # 下拉没开或没找到：若开着先点掉（点当前标签行）再重试
            if self._dropdown_open():
                # 点标签区域（y≈307）收起列表
                self.L.click(*TYPE_DROPDOWN)
                time.sleep(0.8)
            self.log("下拉列表里没找到", name, "（重试）")
        if box is None:
            self.log("下拉列表里没找到", name)
            return False
        self.L.click(box[0] + box[2] // 2, box[1] + box[3] // 2)
        # 等表格真正换成新类型：下拉收起 + 页码出现 + 行里的「破幕类型」列全是 name（或没有数据）
        end = time.time() + timeout
        while time.time() < end:
            _stop.check()
            time.sleep(0.8)
            items = self.L.texts()
            if self._dropdown_open(items):
                continue
            txt = "".join(t for t, *_ in items)
            if not find_page_indicator(items):
                continue
            if "没有破幕数据" in txt:
                time.sleep(0.4)
                return True
            times = [t for t, *_ in items if norm_time(t)]
            if not times:
                continue
            same_banner = sum(1 for t, *_ in items if _clean(t) == name)
            # 每行都会在「破幕类型」列出现一次 name（表头/下拉标签不算），至少要有行数那么多
            if same_banner >= len(times):
                time.sleep(0.4)  # 等内容渲染稳定
                return True
        self.log("切换", name, "后表格没加载出来")
        return False

    # -- 读一页
    def read_table(self, expected_page=None, timeout=18.0, prev_rows=None, expected_banner=None):
        """OCR 当前表格页，直到页码出现且（有行 或 明确没有数据）。

        若 rows 与 prev_rows 的身份字段相同（翻页后内容还没刷新），继续等；
        行的「破幕类型」列与 expected_banner 不一致（切类型后旧表还在）也继续等。
        缺名字/类型的行会再 OCR 一次补齐。
        """
        end = time.time() + timeout
        rows, page, total, ibox, frame = [], None, None, None, None

        def ident(rs):
            return [(r["time"], r["type"], r["name"], r["banner"]) for r in rs]

        while True:
            _stop.check()
            frame = self.L.frame()
            items = self.L.ocr.read(frame, min_score=0.35)
            rows, page, total, ibox = parse_page(items, frame, ocr=self.L.ocr)
            txt = " ".join(t for t, *_ in items)
            page_ok = page is not None and (expected_page is None or page == expected_page)
            same = prev_rows is not None and ident(rows) == ident(prev_rows)
            banner_ok = True
            if expected_banner and rows:
                hits = sum(1 for r in rows if r["banner"] == expected_banner)
                banner_ok = hits >= max(1, int(len(rows) * 0.6))
            if page_ok and banner_ok and (rows or "没有破幕数据" in txt) and not same:
                break
            if time.time() > end:
                break
            time.sleep(0.6)
        if expected_banner and rows:
            hits = sum(1 for r in rows if r["banner"] == expected_banner)
            if hits < max(1, int(len(rows) * 0.6)):
                rows = []
        # 补齐空字段（OCR 偶尔漏掉紫色/彩色名字）
        if rows and any(not r["name"] or not r["type"] for r in rows):
            for _ in range(2):
                time.sleep(0.5)
                frame2 = self.L.frame()
                items2 = self.L.ocr.read(frame2, min_score=0.35)
                rows2, _p, _t, _b = parse_page(items2, frame2, ocr=self.L.ocr)
                by_time = {r["time"]: r for r in rows2}
                for r in rows:
                    r2 = by_time.get(r["time"])
                    if r2:
                        for k in ("type", "name", "banner", "color"):
                            if not r.get(k) and r2.get(k):
                                r[k] = r2[k]
                if all(r["name"] and r["type"] for r in rows):
                    break
        return rows, page, total, ibox, frame

    def next_page(self, prev_page, timeout=9.0, attempts=2):
        items = self.L.texts()
        ind = find_page_indicator(items)
        if not ind:
            return False
        page, total, box = ind
        if page >= total:
            return False
        cx = box[0] + box[2] // 2
        cy = box[1] + box[3] // 2
        for attempt in range(attempts):
            self.L.click(cx + NEXT_DX, cy)
            end = time.time() + timeout
            while time.time() < end:
                _stop.check()
                time.sleep(0.7)
                ind2 = find_page_indicator(self.L.texts())
                if ind2 and ind2[0] == page + 1:
                    return True
                if ind2 and ind2[0] != page:
                    return False  # 跳到了非下一页，避免再次点击越页
            ind_now = find_page_indicator(self.L.texts())
            if ind_now and ind_now[0] == page + 1:
                return True
            if ind_now and ind_now[0] != page:
                return False
            if attempt + 1 < attempts:
                self.log(f"翻页未响应（停在第 {page}/{total} 页），重试")
                time.sleep(0.3)
        return False

    # -- 一个类型的全部页
    def scrape_banner(self, name, max_pages=80, already_selected=False):
        if not already_selected and not self.select_banner(name):
            self.log(name, "选择失败，跳过")
            return []
        rows, page, total, _ibox, _frame = self.read_table(expected_banner=name)
        if page is None:
            self.log(name, "读不到页码，跳过")
            return []
        out, pages = [], 0
        prev_rows = None
        while True:
            pages += 1
            if self.save_dir and _frame is not None:
                try:
                    from sc.vision import imwrite
                    from sc.shots_cleanup import mask_uid, uid_mask_enabled
                    os.makedirs(self.save_dir, exist_ok=True)
                    saved = mask_uid(_frame) if uid_mask_enabled() else _frame
                    imwrite(os.path.join(self.save_dir, f"{name}_{page}.png"), saved)
                except Exception:
                    pass
            if rows and len(rows) < 5 and total and page < total:
                self.log(name, f"第 {page} 页只读到 {len(rows)} 行（可能漏读）")
            for r in rows:
                r = dict(r)
                r["banner_query"] = name
                out.append(r)
            if page is None or total is None or page >= total or pages >= max_pages:
                break
            if not self.next_page(page):
                self.log(name, f"翻页失败（停在第 {page}/{total} 页）")
                break
            prev_rows = rows
            page += 1
            rows, page, total, _ibox, _frame = self.read_table(expected_page=page, prev_rows=prev_rows,
                                                               expected_banner=name)
            if not rows:
                self.log(name, "第", page, "页读不到行，停止")
                break
        self.log(name, f"采集 {pages} 页 / 共 {total} 页，{len(out)} 条")
        return out

    def scrape(self, banners=BANNERS, max_pages=80):
        if not self.open_dialog():
            self.log("没打开破幕记录对话框")
            return []
        all_rows = []
        # 对话框刚打开时默认显示某个类型；先等它加载完，直接读当前类型（不再点下拉）
        cur = None
        end = time.time() + 12.0
        while time.time() < end:
            _stop.check()
            time.sleep(0.8)
            items = self.L.texts()
            cur = self.current_banner(items)
            if cur and find_page_indicator(items):
                break
        order = list(banners)
        if cur in order:
            order.remove(cur)
            order.insert(0, cur)
        for i, name in enumerate(order):
            all_rows.extend(self.scrape_banner(name, max_pages=max_pages,
                                               already_selected=(i == 0 and name == cur)))
        return all_rows


# ------------------------------------------------------------------ 存档
def record_key(r) -> str:
    raw = "|".join([r.get("type", ""), r.get("name", ""), r.get("banner", ""), r.get("time", ""),
                    str(r.get("n", 0))])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def load_history(path=DATA_PATH):
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict) and isinstance(data.get("records"), list):
                return data
        except Exception:
            pass
    return {"uid": "", "updated": "", "records": []}


def save_history(history, path=DATA_PATH):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(history, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _edit_distance(a, b, cap=2):
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        prev = cur
    return prev[-1]


def fix_names(history):
    """用历史里出现 ≥2 次的名字纠正 OCR 错字（同类型、前缀一致、差 1 字或漏了「之谜」）。"""
    from collections import Counter
    recs = history.get("records", [])
    cnt = Counter((r.get("type", ""), r.get("name", "")) for r in recs if r.get("name"))
    common = {n for (t, n), c in cnt.items() if c >= 2}
    fixed = 0
    for r in recs:
        n = r.get("name", "")
        if not n or cnt.get((r.get("type", ""), n), 0) >= 2:
            continue
        for c in common:
            if c == n:
                continue
            ok = (len(c) == len(n) and c[:2] == n[:2] and _edit_distance(n, c) == 1) \
                or (c.startswith(n) and c[len(n):] == "之谜")
            if ok:
                r["name"] = c
                fixed += 1
                break
    if fixed:
        # 重新算 key 并去重
        seen = {}
        for r in recs:
            r["key"] = record_key(r)
            seen.setdefault(r["key"], r)
        history["records"] = sorted(seen.values(), key=lambda x: x.get("time", ""), reverse=True)
    return fixed


def merge_records_ex(history, scraped, uid=""):
    """合并采集结果（按 key 去重）→ (history, added_count, 本次新增记录)。

    `merge_records` 的增强版。新增记录保持入库时的 n（同名同秒的第 n 条），
    可供后续按「同卡池、同秒」聚合以推断单抽/十连。只返回本次新入库的记录，
    不包含旧存档里已有的记录。
    """
    idx = {}
    for r in history.get("records", []):
        k = r.get("key") or record_key(r)
        r["key"] = k
        idx[k] = r
    added = 0
    new_records = []
    seen_sig = {}
    for r in scraped:
        rec = {
            "type": (r.get("type") or "").strip(),
            "name": (r.get("name") or "").strip(),
            "banner": (r.get("banner") or "").strip() or (r.get("banner_query") or "").strip(),
            "time": r.get("time") or "",
            "color": r.get("color") or "",
        }
        if not rec["time"] or not rec["name"]:
            continue
        sig = (rec["type"], rec["name"], rec["banner"], rec["time"])
        rec["n"] = seen_sig.get(sig, 0)
        seen_sig[sig] = rec["n"] + 1
        k = record_key(rec)
        if k in idx:
            if rec["color"] and not idx[k].get("color"):
                idx[k]["color"] = rec["color"]
            continue
        rec["key"] = k
        rec["first_seen"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        idx[k] = rec
        added += 1
        new_records.append(rec)
    history["records"] = sorted(idx.values(), key=lambda x: x.get("time", ""), reverse=True)
    history["updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if uid:
        history["uid"] = uid
    fix_names(history)
    if new_records:
        # fix_names 可能纠正错字并重新计算 key；过滤掉纠正后与旧记录合并掉的条目。
        final_keys = {r.get("key") for r in history.get("records", [])}
        new_records = [r for r in new_records if r.get("key") in final_keys]
    return history, added, new_records


def merge_records(history, scraped, uid=""):
    """合并采集结果（按 key 去重）→ (history, added_count)。

    十连的同一秒里可能有重复物品（同名同秒），所以相同 (type,name,banner,time)
    的第 1/2/3… 个出现分别记 n=0/1/2…，key 里带 n 才不会互相吃掉。
    """
    history, added, _new_records = merge_records_ex(history, scraped, uid=uid)
    return history, added


RARITY_TEXT = {
    "gold": "金（推断5★）",
    "purple": "紫（推断4★）",
    "blue": "蓝（推断3★）",
    "": "普通",
}


def group_new_pulls(records):
    """把本次新增记录按「卡池 + 同一秒」分组，推断单抽/十连。

    破幕记录的十连 10 条记录共享同一个时间戳；单抽是一条。按组内条数判断：
    1 条 → single，10 条 → ten，其余（OCR 漏行 / 同秒多次抽）→ unknown。
    返回按时间倒序的组：
      {"time", "banner", "count", "kind": "single"|"ten"|"unknown", "records": [...]}
    """
    buckets = {}
    for r in records or []:
        time_s = (r.get("time") or "").strip()
        name = (r.get("name") or "").strip()
        if not time_s or not name:
            continue
        banner = (r.get("banner") or r.get("banner_query") or "").strip()
        buckets.setdefault((time_s, banner), []).append(r)
    groups = []
    for (time_s, banner), rs in buckets.items():
        count = len(rs)
        kind = "single" if count == 1 else ("ten" if count == 10 else "unknown")
        groups.append({
            "time": time_s,
            "banner": banner,
            "count": count,
            "kind": kind,
            "records": sorted(rs, key=lambda r: (r.get("type") or "", r.get("name") or "",
                                                 r.get("n") or 0)),
        })
    groups.sort(key=lambda g: (g["time"], g["banner"]), reverse=True)
    return groups


def _pull_item_text(r):
    typ = r.get("type") or "?"
    name = r.get("name") or "?"
    rarity = RARITY_TEXT.get(r.get("color") or "", "普通")
    return f"{typ} {name}（{rarity}）"


def _count_group_kinds(groups):
    kinds = {"single": 0, "ten": 0, "unknown": 0}
    for g in groups:
        k = g.get("kind")
        kinds[k if k in kinds else "unknown"] += 1
    return kinds


def format_new_pulls(groups, max_groups=60, compact=False):
    """将 group_new_pulls 的结果转成可读文本。"""
    if not groups:
        return ""
    kinds = _count_group_kinds(groups)
    total = sum(int(g.get("count") or 0) for g in groups)
    lines = [
        f"本次新增识别：{len(groups)} 组 / {total} 条"
        f"（单抽 {kinds['single']}、十连 {kinds['ten']}、未识别 {kinds['unknown']}）。"
        "按同卡池、同秒的条数推断；仅基于破幕记录，约 1 小时延迟，不判断是否首次获得："
    ]
    for g in groups[:max_groups]:
        count = int(g.get("count") or 0)
        kind = g.get("kind")
        label = {"single": "单抽", "ten": "十连"}.get(kind, "未识别抽数")
        head = f"{label} · {g.get('time') or '?'} · {g.get('banner') or '未知卡池'}"
        if compact:
            names = "、".join(_pull_item_text(r) for r in g.get("records", []))
            lines.append(f"{head}：{names}")
        else:
            lines.append(f"{head}（{count} 条）")
            for r in g.get("records", []):
                lines.append("  - " + _pull_item_text(r))
    if len(groups) > max_groups:
        lines.append(f"……其余 {len(groups) - max_groups} 组未展开；"
                     f"完整记录见 {DATA_PATH}")
    return "\n".join(lines)


def recognize_new_pulls(old_record_count, new_records, max_groups=60):
    """本次刷新相对旧存档的新增识别结果。

    返回 {"mode", "count", "groups", "kinds", "text"}:
      none      本次没有新增
      first_sync 旧存档为空，无法区分历史记录与本次抽取，只入库不判断抽数
      pulls     正常新增；groups 按同池同秒分组，可读取单抽/十连及明细
    """
    count = len(new_records or [])
    if count == 0:
        return {"mode": "none", "count": 0, "groups": [],
                "kinds": {"single": 0, "ten": 0, "unknown": 0},
                "text": "本次刷新未发现新增抽卡记录。"}
    if int(old_record_count or 0) <= 0:
        return {"mode": "first_sync", "count": count, "groups": [],
                "kinds": {"single": 0, "ten": 0, "unknown": 0},
                "text": f"首次建立抽卡存档：本次入库 {count} 条；"
                        "缺少旧存档，不推断单抽/十连。"}
    groups = group_new_pulls(new_records)
    return {"mode": "pulls", "count": count, "groups": groups,
            "kinds": _count_group_kinds(groups),
            "text": format_new_pulls(groups, max_groups=max_groups)}


# ------------------------------------------------------------------ 统计
COLOR_TO_RARITY = {"gold": 5, "purple": 4, "blue": 3}   # 仅按文字颜色猜，待校准


def summarize(records):
    """→ dict：总数、各池子条数、颜色分布、金色（推断 5★）间隔、当前垫抽、角色列表。"""
    recs = sorted([r for r in records if r.get("time")], key=lambda r: r["time"])
    out = {"total": len(recs), "banners": {}, "colors": {}, "gold": [], "chars": []}
    for b in sorted({r.get("banner", "?") for r in recs}):
        sub = [r for r in recs if r.get("banner") == b]
        out["banners"][b] = len(sub)
    for r in recs:
        c = r.get("color") or "normal"
        out["colors"][c] = out["colors"].get(c, 0) + 1
        if c == "purple" or r.get("type") == "角色":
            out["chars"].append({"time": r["time"], "name": r.get("name", ""),
                                 "banner": r.get("banner", ""), "color": c})
    # 金色（推断 5★）的间隔：同一 banner 内，从上一个金色之后到这个词条共多少抽
    by_banner = {}
    for r in recs:
        by_banner.setdefault(r.get("banner", "?"), []).append(r)
    for b, sub in by_banner.items():
        since = 0
        for r in sub:
            since += 1
            if r.get("color") == "gold":
                out["gold"].append({"banner": b, "name": r.get("name", ""), "time": r["time"], "n": since})
                since = 0
        out.setdefault("pity", {})[b] = since
    return out


def format_report(history):
    recs = history.get("records", [])
    st = summarize(recs)
    lines = []
    lines.append(f"破幕记录：{st['total']} 条（存档更新于 {history.get('updated') or '—'}）")
    if not recs:
        return "\n".join(lines)
    lines.append("各池子：" + "  ".join(f"{k} {v} 条" for k, v in st["banners"].items()))
    colors = st["colors"]
    lines.append("名称颜色（gold=5★ / purple=4★ 为按颜色推断，待校准）：金色 %d / 紫色 %d / 蓝色 %d / 普通 %d"
                 % (colors.get("gold", 0), colors.get("purple", 0), colors.get("blue", 0),
                    colors.get("normal", 0)))
    if st["chars"]:
        lines.append("角色记录：")
        for c in st["chars"]:
            lines.append(f"  {c['time']}  {c['banner']}  {c['name']}  {c['color']}")
    if st["gold"]:
        lines.append("金色（推断 5★）记录：")
        for g in st["gold"]:
            lines.append(f"  {g['time']}  {g['banner']}  {g['name']}  第 {g['n']} 抽")
        avg = st["total"] / len(st["gold"])
        lines.append(f"金色合计 {len(st['gold'])} 个，平均 {avg:.1f} 抽/个")
    else:
        lines.append("没有金色记录（按名称颜色判断）")
    if st.get("pity"):
        lines.append("当前距上次金色：" + "  ".join(f"{b} {n} 抽" for b, n in st["pity"].items()))
    # 最近 8 条
    lines.append("最近 8 条：")
    for r in recs[:8]:
        lines.append(f"  {r.get('time')}  [{r.get('type')}] {r.get('name')}  ({r.get('banner')})  {r.get('color') or ''}")
    return "\n".join(lines)


def fetch_uid_from_ocr(L) -> str:
    m = re.search(r"UID[:：]?\s*(\d{6,})", L.text())
    return m.group(1) if m else ""


# ------------------------------------------------------------------ 前端用数据整理
RARITY_LABEL = {"gold": "5★", "purple": "4★", "blue": "3★", "": "普通"}

# ---------------------------------------------------------------- 页面展示用本地缩略图
# 来源见 data/gacha_icons.json 的 source / nod_wiki 字段与 tools/fetch_nod_motive_icons.py；
# 仅本地抽卡记录页展示，权利归原权利人（游戏美术版权归 Elementa/乐元素 所有），未取得再分发授权。
GACHA_ASSET_DIR = os.path.join(ROOT, "gui", "assets", "gacha")
GACHA_ICON_MAP_PATH = os.path.join(ROOT, "data", "gacha_icons.json")
_ICON_MAP_CACHE = None


def load_icon_map() -> dict:
    global _ICON_MAP_CACHE
    if _ICON_MAP_CACHE is None:
        try:
            with open(GACHA_ICON_MAP_PATH, encoding="utf-8") as f:
                data = json.load(f)
            _ICON_MAP_CACHE = data.get("icons", {}) if isinstance(data, dict) else {}
        except Exception:
            _ICON_MAP_CACHE = {}
    return _ICON_MAP_CACHE


def icon_path(name: str):
    """记录名 → 本地素材绝对路径；没有映射/文件缺失返回 None（GUI 退回文字卡）。"""
    key = (name or "").strip()
    if not key:
        return None
    icons = load_icon_map()
    fn = icons.get(key) or icons.get(key.replace(" ", ""))
    if not fn and "·" in key:
        fn = icons.get(key.split("·", 1)[0].strip())
    if not fn:
        return None
    p = os.path.join(GACHA_ASSET_DIR, fn)
    return p if os.path.isfile(p) else None
RARITY_ORDER = {"gold": 5, "purple": 4, "blue": 3, "": 0}


def enrich(records):
    """给每条记录算 since（同一卡池内距上一次金色（含自己）的抽数），按时间倒序返回新列表。

    前端「抽卡记录」表格用：金色行显示它消耗了多少抽，其他行显示已经垫了多少抽。
    """
    by = {}
    for r in sorted([r for r in records if r.get("time")], key=lambda r: r["time"]):
        by.setdefault(r.get("banner", "") or "?", []).append(r)
    out = []
    for _banner, sub in by.items():
        since = 0
        for r in sub:
            since += 1
            rr = dict(r)
            rr["since"] = since
            rr["rarity"] = RARITY_ORDER.get(r.get("color") or "", 0)
            if r.get("color") == "gold":
                since = 0
            out.append(rr)
    out.sort(key=lambda r: (r.get("time", ""), r.get("n", 0)), reverse=True)
    return out


def export_csv(records, path):
    """导出 CSV（时间,类型,名称,卡池,颜色,推断稀有度,距上次金,备注）。"""
    import csv
    rows = enrich(records)
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["时间", "类型", "名称", "卡池", "名称颜色", "推断稀有度", "距上次金色抽数", "同秒序号"])
        for r in reversed(rows):
            w.writerow([r.get("time", ""), r.get("type", ""), r.get("name", ""),
                        r.get("banner", ""), r.get("color", "") or "普通",
                        RARITY_LABEL.get(r.get("color") or "", "普通"),
                        r.get("since", ""), r.get("n", 0)])
    return path


# ------------------------------------------------------------------ 入口
def scan_gacha(g=None, banners=BANNERS, max_pages=80, log=None):
    """采集破幕记录并做「相对旧存档的新增识别」。

    返回 dict：added / history / new_records / new_groups / new_mode / new_report 等。
    游戏内破幕记录本身约有 1 小时延迟，且不标记是否首次获得；这里只能根据
    「同一卡池、同一秒的条数」推断单抽（1 条）或十连（10 条）。
    """
    log = log or print
    history = load_history()
    old_count = len(history.get("records", []))

    def failed(err, message):
        log(message)
        return {
            "added": 0, "history": history, "new_records": [], "new_groups": [],
            "new_mode": "error", "new_report": message, "new_count": 0,
            "old_count": old_count, "error": err,
        }

    from sc.live import Live
    L = Live(game=g) if g is not None else Live()
    scraper = GachaScraper(L, log=log)
    if not scraper.in_dialog():
        if not scraper.go_to_pomu():
            return failed("not_on_pomu", "不在破幕页，且回不到破幕页（先回到游戏世界再试）")
        if not scraper.open_dialog():
            return failed("no_record_dialog", "没能打开破幕记录对话框")
    uid = fetch_uid_from_ocr(L)
    rows = scraper.scrape(banners=banners, max_pages=max_pages)
    history, added, new_records = merge_records_ex(history, rows, uid=uid)
    save_history(history)
    scraper.close_dialog()
    rec = recognize_new_pulls(old_count, new_records)
    log(f"抽卡记录：本次 OCR {len(rows)} 行，新增 {added} 条，"
        f"存档共 {len(history['records'])} 条 → {DATA_PATH}")
    log(rec["text"])
    return {
        "added": added, "history": history, "new_records": new_records,
        "new_groups": rec["groups"], "new_mode": rec["mode"],
        "new_report": rec["text"], "new_count": rec["count"],
        "new_kinds": rec["kinds"],
        "old_count": old_count, "error": "",
    }


def run_gacha(g=None, banners=BANNERS, max_pages=80, log=None):
    """兼容旧接口：采集并合并，返回 (added, history)。"""
    res = scan_gacha(g=g, banners=banners, max_pages=max_pages, log=log)
    return res["added"], res["history"]


def print_report(path=DATA_PATH):
    print(format_report(load_history(path)))
