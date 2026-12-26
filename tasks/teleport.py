"""游戏内地图传送（2026-12-17 实测，1.0.1.11，1538x870 基准帧）。

链路：ESC 菜单 → 双击「地图」→ 地图页 → 点蓝色四角星（思维图钉 = 传送锚点）
      → 右侧面板（标题「思维图钉」+ 地点名 + 描述 + 右下「快速移动」）
      → 点「快速移动」→（可能弹「是否快速移动…」确认）→ 落地世界。
地图页文本：区域名 + 「探索度 xx.xx%」+ 各街区名（教堂北区/美食广场/诺斯花房/福荣区/时尚步行街…）。
"""
from __future__ import annotations

import time

from sc import stop as _stop



def map_page_visible(text: str) -> bool:
    """城市地图页的 OCR 指纹（2026-12-26 实机）。

    部分城区/帧里 OCR 只读到右上角收集进度「63/240+」或地图地标（及时报亭），
    读不到「探索度」。只认「探索度」会让 open_map / _ensure_city_map 误判失败，
    尽管地图已经打开。进度分母只认城市地图的 /240，避免把菜单里的 215/4575 当地图。
    """
    import re
    t = text or ""
    compact = re.sub(r"\s+", "", t)
    return ("探索度" in t or "/240" in compact or "及时报亭" in t
            or ("快速移动" in t and "追踪目标" in t))

class MapTeleport:
    def __init__(self, live, log=None):
        self.L = live
        self.log = log or print

    def _log(self, *a):
        try:
            self.log(" ".join(str(x) for x in a))
        except Exception:
            pass

    # ---------------------------------------------------------- 打开地图
    def open_map(self, tries: int = 8) -> bool:
        L = self.L
        for _ in range(tries):
            _stop.check()
            t = L.text()
            if map_page_visible(t):
                return True
            if "点击空白区域关闭" in t or "已获得" in t:
                L.click(768, 500)
                time.sleep(0.8)
                continue
            if "破幕" in t and "侦探行令" in t and "待办事项" in t:
                L.dclick_text("地图")
                _end = time.time() + 8.0
                while time.time() < _end:
                    if map_page_visible(L.text()):
                        return True
                    time.sleep(0.4)
                continue
            if "召唤马匹" in t or "功能轮盘" in t:
                L.press("esc")
                time.sleep(1.3)
                continue
            L.press("esc")
            time.sleep(1.3)
        return map_page_visible(L.text())

    # ---------------------------------------------------------- 找锚点
    @staticmethod
    def find_waypoints(frame, panel_x: int = 1050):
        """蓝色四角星（思维图钉）中心坐标，按面积从大到小。排除右侧面板区。

        2026-12-19 实机校准：普通蓝色事件图标是 ~23×23 的圆角方块（高宽比≈1.0），
        思维图钉是 ~19×24 的竖长四角星（高宽比≥1.12）；必须按形状过滤，
        否则会点到事件图标、弹出「未知事件」面板而找不到锚点。
        """
        import cv2
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, (90, 50, 120), (125, 255, 255))
        n, _lab, st, _c = cv2.connectedComponentsWithStats(mask, 8)
        out = []
        for i in range(1, n):
            x, y, w, h, a = st[i]
            if (80 <= a <= 500 and 20 <= h <= 36 and 12 <= w <= 24
                    and h >= w * 1.12):
                cx, cy = int(x + w // 2), int(y + h // 2)
                if cx < panel_x:
                    out.append((cx, cy, int(a)))
        out.sort(key=lambda c: -c[2])
        return out

    @staticmethod
    def panel_location(text: str) -> str:
        """从面板文本里取地点名：'思维图钉 | 及时报亭 | 教堂北区 | ...' → '及时报亭'。"""
        parts = [p.strip() for p in text.replace("\n", "|").split("|")]
        for i, p in enumerate(parts):
            if p == "思维图钉" and i + 1 < len(parts):
                return parts[i + 1]
        return ""

    def _ensure_city_map(self) -> bool:
        """地图若在室内/楼层视图或未知事件弹层，先回到城市地图。返回是否可用。"""
        import re
        L = self.L
        t = L.text()
        if not map_page_visible(t):
            return False
        if re.search(r"[一二三四五六]层", t):
            self._log("地图处于室内/楼层视图，点左下角按钮切回城市地图")
            L.click(68, 776)
            time.sleep(1.3)
            t = L.text()
        if "事件目标" in t or ("未知事件" in t and map_page_visible(t)):
            L.click(1472, 22)
            time.sleep(0.7)
            t = L.text()
        return map_page_visible(t)

    @staticmethod
    def _close_panel(L) -> None:
        """关掉右侧任何面板（事件/图钉详情），回到干净地图。"""
        t = L.text()
        if "快速移动" in t or "事件目标" in t or "未知事件" in t:
            L.click(1472, 22)
            time.sleep(0.65)

    # ---------------------------------------------------------- 传送
    def teleport(self, name: str | None = None, index: int = 0, max_tries: int = 3) -> dict:
        """打开地图 → 点蓝色锚点（name=None 时取第 index 个面积最大的）→ 面板「快速移动」→ 等落地。

        返回 {"ok": bool, "name": 地点名, "text": 面板文本前 200 字}
        """
        L = self.L
        for _attempt in range(max_tries):
            if not self.open_map():
                return {"ok": False, "name": "", "text": "map_not_open"}
            if not self._ensure_city_map():
                self._log("地图未回到城市视图，重试")
                continue
            self._close_panel(L)
            pts = []
            for _ in range(5):
                _stop.check()
                time.sleep(0.7)
                pts = self.find_waypoints(L.frame())
                if pts:
                    break
            if not pts:
                self._log("当前视野没有识别到蓝色四角星思维图钉（可在游戏地图里拖动/切到当前区域）")
                return {"ok": False, "name": "", "text": "no_waypoints"}
            first = index % len(pts)
            order = [pts[first]] + [p for i, p in enumerate(pts) if i != first]
            for cx, cy, _a in order:
                _stop.check()
                if "探索度" not in L.text():
                    self._log("地图被意外关闭，重开后再找")
                    break
                self._log(f"点锚点 ({cx},{cy})")
                L.click(cx, cy)
                time.sleep(1.3)
                # 面板文字有时会比「快速移动」晚一点稳定（先读到 X/?），多读几次
                t, loc = "", ""
                for _ in range(4):
                    t = L.text()
                    loc = self.panel_location(t)
                    if "快速移动" in t and loc and loc.strip() not in ("X", "x", "?", "？"):
                        break
                    time.sleep(0.45)
                if "快速移动" not in t:
                    if "事件目标" in t or "未知事件" in t:
                        # 蓝色事件图标不是图钉；关掉弹层继续找
                        L.click(1472, 22)
                        time.sleep(0.6)
                    continue
                if name and name not in loc:
                    self._log(f"  不是「{name}」（面板：{loc}），换下一个")
                    self._close_panel(L)
                    continue
                self._log(f"面板地点「{loc}」→ 快速移动")
                L.click_text("快速移动", region=(1050, 700, 460, 180))
                time.sleep(1.2)
                t2 = L.text()
                if "是否快速移动" in t2:
                    for w in ("确认", "确定", "是"):
                        if L.click_text(w, region=(500, 380, 600, 300)):
                            break
                ok = L.wait_text("召唤马匹", timeout=25) or L.wait_text("功能轮盘", timeout=2)
                return {"ok": ok, "name": loc, "text": t[:200]}
        return {"ok": False, "name": "", "text": "teleport failed"}


def teleport_to(g, name: str | None = None, index: int = 0, log=None) -> dict:
    from sc.live import Live
    L = Live(game=g) if g is not None else Live()
    return MapTeleport(L, log=log).teleport(name=name, index=index)
