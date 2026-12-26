"""P0 自动采集（当前区域）：地图标定 + 短距离 WASD 移动 + F 交互拾取。

已验证机制（2026-12-20，1.0.1.13，1538×870）：
- 世界右下：抓取=鼠标左键、观察=鼠标右键；F=交互/拾取键。采集物靠近后按 F，会弹出
  “金枝槲寄生 x1”等物品提示（OCR 可能把“槲”读成“栅”）。
- 思维图钉「桥前区」TP0202 周围 40px 内 3 个金枝槲寄生（GM0205/0208/0211），都在街边花坛，
  传送后可走到并按 F 拾取；实机三个都拿到了。
- 城市地图是一张连续地图；已解锁的思维图钉（Cognito Pin）可以在不同城区之间随意快速移动。
  图钉不在当前地图视野内时，先按 SIFT 投影算方向，拖动地图把它移入可点击区域，再点它传送；
  不能因为角色不在预设区域就拒绝路线。
- 坐标：`sc.worldmap.locate(mapframe)` 用 SIFT 把本机 data/map.webp 与游戏地图对齐，
  反算玩家 Gucia 坐标；再用一次短 W 标定当前镜头朝向（不移动鼠标），分解 W/S/A/D 时间。

边界：只按 W/A/S/D/F、开关地图、传送；不会点击购买/领奖/消耗资源。移动可能受地形阻挡，
每一小步都会重新开地图定位修正；拿不到就换点，目标次数达到即停。
"""
from __future__ import annotations

import math
import re
import time

from sc import minimap
from sc import stop as _stop
from sc import worldmap

ROOT_REGION_HINTS = None
PICK_RE = re.compile(r"(金枝.{0,3}寄生|可回收白砂|小罐螺|短效电激核心|"
                     r"golden\s+(?:branch\s+)?mistletoe|mistletoe|"
                     r"recyclable\s+white\s+sand|reclaimable\s+white\s+sand|"
                     r"short[- ]lived\s+electro\s+core|ephemeral\s+electro\s+core|"
                     r"jar\s+snail|white\s+sand)", re.IGNORECASE)
ITEMS_Q = (r"(?:金枝.{0,3}寄生|可回收白砂|可回收白砂|小罐螺|短效电激核心|短效电击核心|"
           r"golden(?:branch)?mistletoe|mistletoe|reclaimablewhitesand|whitesand|jarsnail|snail|"
           r"shortlivedelectrocore|electrocore)")
PICKUP_KEYS = ("金枝", "白砂", "小罐螺", "电激", "mistletoe", "white sand", "snail", "electro core")

# 实机确认可达的图钉/花坛簇：桥前区 TP0202 附近 GM0205/GM0208/GM0211
# （GM0201/0202/0203 在装饰树篱内部，F 无法交互——不要作为首选）。
PIN_HINTS = {
    "桥前区": {"pin": "TP0202", "pos": (3304.4, 1823.0),
              "preferred": ["GM0205", "GM0208", "GM0211"]},
}

# The city map is one continuous map: unlocked 思维图钉 (Cognito Pins) are fast
# travel targets from any quarter.  A pin may simply be outside the current
# pan/zoom viewport; the collector pans the map until the target is clickable.
MAP_CENTER = (768.0, 435.0)
MAP_SAFE_BOX = (30.0, 80.0, 1508.0, 828.0)  # keep away from the HUD/zoom rail


def map_point_clickable(p) -> bool:
    x, y = float(p[0]), float(p[1])
    return MAP_SAFE_BOX[0] <= x <= MAP_SAFE_BOX[2] and MAP_SAFE_BOX[1] <= y <= MAP_SAFE_BOX[3]


def pan_delta_to_center(p, max_step: float = 460.0) -> tuple[float, float]:
    """Screen-pixel drag vector that moves map content point ``p`` toward center.

    Dragging content by (dx, dy) moves a point on the map by (dx, dy); so the
    desired vector is center - p, clipped to a safe single-drag length.  The
    caller repeats after re-aligning the shifted viewport.
    """
    dx = MAP_CENTER[0] - float(p[0])
    dy = MAP_CENTER[1] - float(p[1])
    scale = min(1.0, float(max_step) / max(abs(dx), abs(dy), 1e-6))
    return dx * scale, dy * scale


def has_pickup_toast(text: str) -> bool:
    """OCR 文本里是否出现采集物获得提示（容忍 槲→栅 误读和 x1 粘连）。"""
    raw = text or ""
    compact = re.sub(r"\s+", "", raw)
    # English names contain spaces, so check the raw text before stripping.
    if PICK_RE.search(raw) or PICK_RE.search(compact):
        return True
    # 宽松兜底：必须同时包含物品与数量/寄生等，避免命中右下常驻“抓取”
    if "金枝" in compact and "寄生" in compact:
        return True
    low = compact.lower()
    return "mistletoe" in low or "electrocore" in low


def has_pickup_quantity_toast(text: str) -> bool:
    """严格版获得提示：物品名后紧跟 ×N/xN（允许 OCR 在中间夹空格或把 × 读成 *）。

    实机/玩家教程（BV1hFSbzzEju）提示小罐螺采集有几秒延迟才显示完成；严格版用于
    在等待延迟时区分「常驻提示/地名」与真正的「物品名 x数量」获得行，避免把场景
    OCR 或采集提示误当成已拾取。普通 has_pickup_toast 保留宽松语义供既有调用/测试。
    """
    compact = re.sub(r"\s+", "", text or "").replace("×", "x").replace("*", "x").replace("X", "x")
    return bool(re.search(ITEMS_Q + r"x\d+", compact))


def _region_of(name: str):
    if not name or "-" not in name:
        return None
    return name.rsplit("-", 1)[-1].strip() or None


def load_gather_points() -> list[dict]:
    """本机自带地图点位里的采集物（Gucia 数据版本更新时可另用 tasks.gucia）。"""
    from sc import mapsite
    data = mapsite.load()
    pts = []
    for p in data.get("points", []):
        if p.get("cat") != "gather" or not p.get("pos"):
            continue
        pts.append({"id": p.get("id", ""), "name": p.get("name", ""),
                    "pos": (float(p["pos"][0]), float(p["pos"][1])),
                    "region": _region_of(p.get("name", ""))})
    return pts


def _move_basis(vel):
    """(W 速度向量, A 速度向量)；Gucia x=东、y=南，左向量=(fy,-fx)。"""
    fx, fy = float(vel[0]), float(vel[1])
    return (fx, fy), (fy, -fx)


def move_durations(delta, vel) -> dict:
    """把 Gucia 位移分解成 W/S + A/D 的按键时长（秒，正数）。"""
    dx, dy = float(delta[0]), float(delta[1])
    f, l = _move_basis(vel)
    ff = f[0] * f[0] + f[1] * f[1]
    ll = l[0] * l[0] + l[1] * l[1]
    if ff <= 1e-9 or ll <= 1e-9:
        raise ValueError("速度标定无效")
    a = (dx * f[0] + dy * f[1]) / ff
    b = (dx * l[0] + dy * l[1]) / ll
    return {"wd": a, "ad": b,
            "w_key": "w" if a >= 0 else "s", "w_sec": abs(a),
            "a_key": "a" if b >= 0 else "d", "a_sec": abs(b)}


class GatherCollector:
    def __init__(self, live, log=None, need: int = 3, teleport: bool = True,
                 target_ids=None, skip_ids=None, max_targets: int = 8,
                 region: str | None = None, max_key_sec: float = 5.0,
                 points: list[dict] | None = None, teleport_hint: dict | None = None):
        from tasks.teleport import MapTeleport
        self.L = live
        self.log = log or (lambda *a: None)
        self.need = max(1, int(need))
        self.teleport_first = bool(teleport)
        self.target_ids = list(target_ids) if target_ids else None
        self.skip_ids = set(skip_ids or [])
        self.max_targets = int(max_targets)
        self.fixed_region = (region or "").strip() or None
        self.max_key_sec = float(max_key_sec)
        # Route/site mode can supply its own site points and teleport pin
        # instead of relying on the original korv.top table / PIN_HINTS.
        self.points = points
        self.teleport_hint = teleport_hint
        self.S = MapTeleport(live, log=self._log)
        self.vel = None

    # ------------------------------------------------------------ 基础
    def _log(self, *a):
        try:
            self.log(" ".join(str(x) for x in a))
        except Exception:  # noqa: BLE001
            pass

    def _to_world(self, tries: int = 6) -> bool:
        L = self.L
        for _ in range(tries):
            _stop.check()
            t = L.text()
            if "召唤马匹" in t or "功能轮盘" in t:
                return True
            L.press("esc")
            time.sleep(0.85)
        t = L.text()
        return "召唤马匹" in t or "功能轮盘" in t

    def _region_from_text(self, text: str, points=None) -> str | None:
        if self.fixed_region and self.fixed_region in (text or ""):
            return self.fixed_region
        if not text:
            return None
        names = sorted({p["region"] for p in (points or load_gather_points()) if p.get("region")},
                       key=len, reverse=True)
        for n in names:
            if n in text:
                return n
        if self.fixed_region:
            return self.fixed_region
        head = text.split("|", 1)[0].strip()
        return head or None

    def _map_position(self, debug_name: str | None = None):
        """从世界开城市地图→SIFT 定位→回世界；失败返回 None。"""
        L = self.L
        if not self._to_world():
            self._log("采集：无法回到世界，无法开地图")
            return None
        if not self.S.open_map():
            self._log("采集：地图打不开")
            return None
        try:
            if not self.S._ensure_city_map():
                self._log("采集：地图不在城市视图")
                return None
            self.S._close_panel(L)
            time.sleep(0.5)
            t = L.text()
            if "探索度" not in t and "桥前区" not in t and "区" not in t:
                self._log("采集：地图页文本异常", t[:80])
            frame = L.frame()
            if debug_name:
                try:
                    L.save(debug_name)
                except Exception:  # noqa: BLE001
                    pass
            pos = worldmap.locate(frame)
            if not pos:
                self._log("采集：地图 SIFT 定位失败（视野/缩放/画面可能变化）")
                return None
            return {"x": float(pos["x"]), "y": float(pos["y"]),
                    "inliers": pos.get("inliers"), "text": t,
                    "region": self._region_from_text(t)}
        finally:
            # 从地图回世界：ESC 到菜单，再 ESC 到世界（循环检查）
            for _ in range(4):
                tt = L.text()
                if "召唤马匹" in tt or "功能轮盘" in tt:
                    break
                L.press("esc")
                time.sleep(0.75)

    def _locate_fast(self, hint, debug_name: str | None = None):
        """BetterGI 式小地图局部定位；失败回退到开大地图。

        hint 是上一位置 (x,y)。小地图 SIFT 单次约 0.1–0.3 秒，与大地图
        SIFT 的 ~10 单位误差同一量级，但打开地图本身要 10 秒以上。
        若识别位置相对 hint 跳动过大（重复纹理误配），直接放弃并回退，
        避免拿着假坐标继续走。
        """
        if hint is not None:
            try:
                frame = self.L.frame()
                mm = minimap.locate(frame, (float(hint[0]), float(hint[1])))
                if mm and math.hypot(mm["x"] - float(hint[0]),
                                     mm["y"] - float(hint[1])) <= 120.0:
                    return {"x": float(mm["x"]), "y": float(mm["y"]),
                            "inliers": mm.get("inliers"), "source": "minimap",
                            "region": self.fixed_region}
            except Exception:  # noqa: BLE001
                pass
        return self._map_position(debug_name)

    def _calibrate_forward(self, p0):
        """按一个方向键 1.0s 后重新定位，得到当前朝向的 W 速度（Gucia 单位/秒）。

        优先 W；若面朝墙走不动，依次用 S/A/D 反推 W 方向（A=左=(fy,-fx)，
        D=右=(-fy,fx)）。这样不需要用鼠标转镜头。
        """
        cur = p0
        # key → 把该键实测速度换算成 W 速度
        conv = {
            "w": lambda x, y: (x, y),
            "s": lambda x, y: (-x, -y),
            "a": lambda x, y: (-y, x),
            "d": lambda x, y: (y, -x),
        }
        for key in ("w", "s", "a", "d"):
            self._to_world()
            self.L.g.key_down(key); time.sleep(1.0); self.L.g.key_up(key)
            time.sleep(0.35)
            p1 = self._map_position("gather_cal_after_" + key)
            if not p1:
                continue
            vx, vy = (p1["x"] - cur["x"]) / 1.0, (p1["y"] - cur["y"]) / 1.0
            measured = math.hypot(vx, vy)
            if measured < 3.0 or measured > 25.0:
                cur = p1
                self._log(f"采集：{key.upper()} 标定无效 Δ=({vx:.1f},{vy:.1f})/s，换方向")
                continue
            fx, fy = conv[key](vx, vy)
            speed = math.hypot(fx, fy)
            out = {"vel": (fx, fy), "speed": speed, "key": key,
                   "from": (cur["x"], cur["y"]), "to": (p1["x"], p1["y"])}
            self._log(f"采集：朝向标定（按 {key.upper()}）→ W速度=({fx:.2f},{fy:.2f}) 单位/秒，"
                      f"speed={speed:.1f}")
            return out
        self._log("采集：四个方向键都走不动或标定异常，无法确定朝向")
        return None

    def _move(self, delta):
        """按当前 vel 分解并按住 W/S 与 A/D（分开按，降低斜向速度归一化误差）。"""
        plan = move_durations(delta, self.vel)
        L = self.L
        _stop.check()
        for key, sec in ((plan["w_key"], plan["w_sec"]), (plan["a_key"], plan["a_sec"])):
            sec = min(sec, self.max_key_sec)
            if sec < 0.10:
                continue
            L.g.key_down(key); time.sleep(sec); L.g.key_up(key)
            time.sleep(0.18)
        time.sleep(0.25)
        return plan

    def _hop(self, plan):
        """位移很小多半是矮花坛/台阶挡住：按刚才的方向键带跳短走一下。"""
        L = self.L
        for key, field in (("w", "w_sec"), ("a", "a_sec")):
            k = plan.get(key + "_key")
            sec = min(float(plan.get(field, 0.0)), 1.2)
            if not k or sec < 0.12:
                continue
            L.g.key_down(k)
            time.sleep(0.06)
            L.press("space")
            time.sleep(sec)
            L.g.key_up(k)
            time.sleep(0.18)
        time.sleep(0.25)

    def _pickup(self) -> bool:
        """目标旁按 F；等旧提示消失后，看是否冒出新采集物提示。"""
        L = self.L
        self._to_world()
        # 必须等旧提示先清空；否则会把它误算成本次 F 的收获
        for _ in range(10):
            if not has_pickup_toast(L.text()):
                break
            time.sleep(0.4)
        if has_pickup_toast(L.text()):
            self._log("采集：旧物品提示长时间不消失，无法确认新拾取，先跳过")
            return False
        for attempt in range(2):
            _stop.check()
            L.press("f")
            got = False
            # 小罐螺等采集有数秒动画/网络延迟才弹「物品名 xN」（B 站 BV1hFSbzzEju），
            # 原来只等 2s 会把已触发但提示稍晚到来的拾取误判为失败。默认最多等 6s。
            polls = max(1, int(getattr(self, "pickup_toast_polls", 12)))
            for _ in range(polls):
                time.sleep(0.5)
                if has_pickup_toast(L.text()):
                    got = True
                    break
            if got:
                self._log(f"采集：F 拾取成功（第{attempt+1}次）")
                return True
            t = L.text()
            if "互动动作" in t or ("对话" in t and "召唤马匹" not in t and "功能轮盘" not in t):
                self._log("采集：F 打开了对话/动作菜单，ESC 关闭")
                L.press("esc"); time.sleep(0.65)
        return False

    # ------------------------------------------------------------ 目标
    # ------------------------------------------------------------ 地图页点指定图钉
    def _teleport_pin(self, hint: dict) -> dict:
        """打开城市地图 → SIFT 对齐 → 拖动到目标图钉可见 → 点击图钉 → 快速移动。

        The city map is continuous and unlocked pins can be used across
        quarters; never reject a route merely because the character is in a
        different region.  The target pin is located by its Gucia coordinate
        and the viewport is panned until it is clickable.
        """
        L = self.L
        if not self._to_world():
            return {"ok": False, "name": "", "text": "not_world"}
        if not self.S.open_map():
            return {"ok": False, "name": "", "text": "no_map"}
        try:
            if not self.S._ensure_city_map():
                return {"ok": False, "name": "", "text": "no_city_map"}
            self.S._close_panel(L)
            time.sleep(0.5)
            a = worldmap.align(L.frame())
            if not a:
                return {"ok": False, "name": "", "text": "align_failed"}
            p = worldmap.project(a, hint["pos"])
            if not p:
                return {"ok": False, "name": "", "text": "project_failed"}
            # The pin can be far outside the current viewport (another
            # quarter).  Pan the continuous city map until SIFT/projection
            # puts it in a clickable area.
            for _pan in range(12):
                if map_point_clickable(p):
                    break
                dx, dy = pan_delta_to_center(p)
                sx, sy = MAP_CENTER[0] - dx / 2.0, MAP_CENTER[1] - dy / 2.0
                ex, ey = MAP_CENTER[0] + dx / 2.0, MAP_CENTER[1] + dy / 2.0
                self._log(f"采集：图钉 {hint.get('pin')} 在视野外 ({p[0]:.0f},{p[1]:.0f})，"
                          f"拖动地图 ({dx:+.0f},{dy:+.0f}) 移向中心")
                old = (float(p[0]), float(p[1]))
                L.drag(sx, sy, ex, ey, duration=0.55)
                time.sleep(0.85)
                a = None
                for _try in range(3):
                    a = worldmap.align(L.frame())
                    if a:
                        break
                    time.sleep(0.35)
                if not a:
                    return {"ok": False, "name": hint.get("pin", ""),
                            "text": "align_failed_after_pan"}
                p = worldmap.project(a, hint["pos"])
                if not p:
                    return {"ok": False, "name": "", "text": "project_failed"}
                if math.hypot(p[0] - old[0], p[1] - old[1]) < 12.0:
                    self._log(f"采集：拖动后地图没有移动，停止找图钉 {hint.get('pin')}")
                    break
            if not map_point_clickable(p):
                self._log(f"采集：图钉 {hint.get('pin')} 仍不在可见区域 "
                          f"({p[0]:.0f},{p[1]:.0f})")
                return {"ok": False, "name": hint.get("pin", ""), "text": "pin_offscreen"}
            self._log(f"采集：地图投影 {hint.get('pin')} → ({p[0]:.0f},{p[1]:.0f})，点击图钉")
            L.click(p[0], p[1]); time.sleep(1.4)
            t = L.text()
            if "快速移动" not in t:
                return {"ok": False, "name": hint.get("pin", ""), "text": "no_panel:" + t[:80]}
            L.click_text("快速移动", region=(1050, 700, 460, 180)); time.sleep(1.2)
            t2 = L.text()
            if "是否快速移动" in t2:
                for w in ("确认", "确定", "是"):
                    if L.click_text(w, region=(500, 380, 600, 300)):
                        break
            # Live 2026-12-22: 首冠区/教堂南区 loads took ~25-35s; the old
            # 25s OCR timeout reported failure even though 快速移动 had landed.
            # Wait longer and accept either world HUD prompt before giving up.
            ok = L.wait_text("召唤马匹", timeout=45)
            if not ok:
                ok = L.wait_text("功能轮盘", timeout=8)
            if not ok:
                self._log("采集：快速移动后仍未确认世界界面，按 ESC 恢复")
            return {"ok": bool(ok), "name": hint.get("pin", ""), "text": t[:160]}
        finally:
            try:
                self._to_world()
            except Exception:  # noqa: BLE001
                pass

    def _targets(self, region, pos, attempted):
        pts = list(self.points) if self.points is not None else load_gather_points()
        if region:
            pts = [p for p in pts if p.get("region") in (region, None)] or pts
        if self.target_ids:
            order = {tid: i for i, tid in enumerate(self.target_ids)}
            pts = [p for p in pts if p["id"] in order]
            pts.sort(key=lambda p: order.get(p["id"], 999))
            return [p for p in pts if p["id"] not in attempted]
        remaining = [p for p in pts if p["id"] not in attempted and p["id"] not in self.skip_ids]
        hint = self.teleport_hint or PIN_HINTS.get(region or "")
        if hint:
            pref = hint.get("preferred", [])
            pref_pts = [p for p in remaining if p["id"] in pref]
            if pref_pts:
                pref_pts.sort(key=lambda p: pref.index(p["id"]))
                return pref_pts
        remaining.sort(key=lambda p: math.hypot(p["pos"][0] - pos[0], p["pos"][1] - pos[1]))
        return remaining

    # ------------------------------------------------------------ 主流程
    def run(self) -> dict:
        t0 = time.time()
        out = {"ok": False, "need": self.need, "collected": 0, "picked": [],
               "attempted": [], "step": "start", "error": None, "elapsed": 0.0,
               "waypoints": [], "teleport": None}
        try:
            _stop.check()
            if not self._to_world():
                out["error"] = "not_world"; return out
            loc = self._map_position("gather_start_map")
            if not loc:
                out["error"] = "map_localize_failed"; return out
            out["start"] = {"x": loc["x"], "y": loc["y"]}
            region = loc.get("region") or self.fixed_region
            self._log(f"采集：当前位置 ({loc['x']:.1f},{loc['y']:.1f})，区域 {region}")
            # 传送到目标图钉（图钉可在其他城区；拖动地图找它；失败就在原地收集）
            if self.teleport_first and region:
                hint = self.teleport_hint or PIN_HINTS.get(region)
                if hint:
                    tr = self._teleport_pin(hint)
                else:
                    from tasks.teleport import teleport_to
                    tr = teleport_to(self.L.g, name=region, log=self._log)
                if tr.get("ok"):
                    if hint:
                        out["teleport"] = {"pin_id": hint.get("pin", ""), "pos": list(hint.get("pos", []))}
                    time.sleep(0.9)
                    after = self._map_position("gather_after_tp_map")
                    if not after:
                        out["error"] = "post_teleport_localize_failed"; return out
                    loc = after
                    region = (loc.get("region") if loc else None) or region
                    self._log(f"采集：已传送到「{tr.get('name')}」，定位 ({loc['x']:.1f},{loc['y']:.1f})")
                else:
                    self._log(f"采集：当前区域传送失败（{tr.get('text')}），原地继续")
            cal = self._calibrate_forward(loc)
            if not cal:
                out["error"] = "facing_calibration_failed"; return out
            self.vel = cal["vel"]
            out["vel"] = [round(self.vel[0], 2), round(self.vel[1], 2)]
            attempted = set()
            while out["collected"] < self.need and len(out["attempted"]) < self.max_targets:
                _stop.check()
                loc = self._map_position() or loc
                # 每次重新选最近未尝试目标（或使用 target_ids 顺序）
                cands = self._targets(region, (loc["x"], loc["y"]), attempted)
                if not cands:
                    break
                tgt = cands[0]
                tid = tgt["id"]; attempted.add(tid)
                out["attempted"].append(tid)
                self._log(f"采集：目标 {tid} {tgt['name']} @{tgt['pos']}")
                stuck = 0
                # Live 2026-12-22: map-localization noise made the loop hover
                # at 4.5-5.6m from a reachable site (never <=3.0), so this
                # target was reported "not reached" without ever pressing F.
                # Try the interaction once within pickup range, keep closing
                # if no prompt appears, and allow a few more small steps.
                PICK_TRY_DIST = 4.0
                for step in range(10):
                    _stop.check()
                    dx, dy = tgt["pos"][0] - loc["x"], tgt["pos"][1] - loc["y"]
                    dist = math.hypot(dx, dy)
                    out["last_dist"] = round(dist, 1)
                    if dist <= PICK_TRY_DIST:
                        if self._pickup():
                            out["collected"] += 1
                            out["picked"].append(tid)
                            if dist <= 3.0:
                                # Old tight behaviour: record where we stood.
                                wp = {"x": round(float(loc["x"]), 2),
                                      "y": round(float(loc["y"]), 2),
                                      "action": "pickup", "target_id": tid,
                                      "tolerance": 3.0}
                            else:
                                # Picked from a little farther out; replay can
                                # stop near the site itself with matching tol.
                                wp = {"x": round(float(tgt["pos"][0]), 2),
                                      "y": round(float(tgt["pos"][1]), 2),
                                      "action": "pickup", "target_id": tid,
                                      "tolerance": 4.5}
                            out["waypoints"].append(wp)
                            break
                        if dist <= 2.5:
                            # Close enough that F should have worked; do not
                            # keep grinding into the object.
                            break
                    # Map-localization steps near a node used to overshoot
                    # (4.5 -> 7.0m in one press).  Half-size steps below 9m
                    # let the loop settle inside the ~3m interaction range.
                    scale = 0.55 if dist < 9.0 else 1.0
                    plan = self._move((dx * scale, dy * scale))
                    wsec = min(plan["w_sec"], self.max_key_sec)
                    asec = min(plan["a_sec"], self.max_key_sec)
                    self._log(f"采集：移动 Δ=({dx:.1f},{dy:.1f}) → {plan['w_key']}{wsec:.2f}s + "
                              f"{plan['a_key']}{asec:.2f}s（原距 {dist:.1f}）")
                    newloc = self._map_position("gather_move_map")
                    if not newloc:
                        break
                    moved = math.hypot(newloc["x"] - loc["x"], newloc["y"] - loc["y"])
                    ndist = math.hypot(tgt["pos"][0] - newloc["x"], tgt["pos"][1] - newloc["y"])
                    self._log(f"采集：新位置 ({newloc['x']:.1f},{newloc['y']:.1f})，本步位移 {moved:.1f}，"
                              f"距目标 {ndist:.1f}")
                    loc = newloc
                    if moved < 0.8:
                        stuck += 1
                        if stuck >= 3:
                            self._log("采集：连续多次几乎没有位移（地形阻挡），换下一个目标")
                            break
                        self._log(f"采集：位移很小，尝试带跳越过矮障（{stuck}/2）")
                        self._hop(plan)
                        hoploc = self._map_position("gather_hop_map")
                        if hoploc:
                            loc = hoploc
                            self._log(f"采集：跳跃后位置 ({hoploc['x']:.1f},{hoploc['y']:.1f})")
                    else:
                        stuck = 0
            out["ok"] = out["collected"] >= self.need
        except Exception as e:  # noqa: BLE001
            if type(e).__name__ == "StopRequested" or "停止" in str(e):
                out["error"] = "stopped"
            else:
                out["error"] = f"{type(e).__name__}: {e}"
                self._log("采集异常：", out["error"])
        finally:
            try:
                self._to_world()
            except Exception:  # noqa: BLE001
                pass
            out["elapsed"] = round(time.time() - t0, 1)
        return out


def run_gather(g=None, live=None, log=None, need: int = 3, teleport: bool = True,
               target_ids=None, skip_ids=None, max_targets: int = 8,
               region: str | None = None, points: list[dict] | None = None,
               teleport_hint: dict | None = None) -> dict:
    from sc.live import Live
    L = live if live is not None else (Live(game=g) if g is not None else Live())
    return GatherCollector(L, log=log, need=need, teleport=teleport,
                           target_ids=target_ids, skip_ids=skip_ids,
                           max_targets=max_targets, region=region,
                           points=points, teleport_hint=teleport_hint).run()
