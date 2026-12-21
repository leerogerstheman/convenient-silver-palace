"""手柄菜单导航（ViGEm 虚拟手柄，不需要管理员）。

实测结论（2026-12-15，公测第 2 天）：
- start  : 开/关主菜单（九宫格大菜单）；游戏失焦时也有效
- back   : 世界里直接开大地图
- y      : 菜单里 = 声望与危情等级说明页；地产页 = 领取收益；地图上选中图钉 = 快速移动(传送)！
- a/b    : 确认 / 返回
- lb/rb  : 页内切标签（行录页签、委托分类等）
- 左摇杆 : 移动角色（世界）/ 平移地图（地图页）
- 右摇杆 : 转视角（世界）/ 滚动长页（说明页）
- rs     : ⚠ 地图页按 RS 会弹「精力补充」——千万别碰
- RS(按下): 菜单右下角提示「RS 脱离卡死」
- 十字键 : 大菜单格子间移动，选择位置每次打开重置到「城中大事」
- 地图页光标固定在屏幕 (700,675) 附近，平移地图把目标钉套进光标圈再按 A 选中
- 窗口 1538x870 时部分页面 UI 左右溢出被裁（快速移动按钮在画面外），
  自动化时最好把窗口恢复成 2308x1305 或全屏
- 状态判定别用 sc.screens.detect（它只认顶部栏小菜单模板，失焦时 world 也认不出），
  这里统一用 OCR 关键字判定
"""
from __future__ import annotations

import time

from sc.gp import Pad

GRID_KEYS = ("城中大事", "待办事项", "阶段计划", "银河商港", "线索板", "能力映现")


def _ocr_texts(g) -> str:
    from sc.vision import Ocr

    f = g.frame(focus=False)
    return " ".join(h[0] for h in Ocr().read(f, min_score=0.55))


class PadNav:
    """用手柄在大菜单 / 地图 / 世界之间导航，OCR 结果做逐步校验。"""

    MENU_GRID = {  # 十字键路径（从重置点「城中大事」出发）
        "城中大事": (),
        "待办事项": ("right",),
        "角色": ("right", "right"),
        "搭档": ("right", "right", "right"),
        "破幕": ("right",) * 5,
        "侦探行令": ("right",) * 6,
        "地图": ("right",) * 7,
        "城中动向": ("down",),
        "背包": ("down", "right"),
        "委托": ("down", "right", "right"),
        "阶段计划": ("down", "right", "right", "right"),
        "同谋": ("down",) + ("right",) * 4,
        "能力映现": ("down",) + ("right",) * 5,
        "地产": ("down",) + ("right",) * 6,
        "银河商港": ("down",) + ("right",) * 7,
        "线索板": ("down",) + ("right",) * 8,
    }

    def __init__(self, game, log=print):
        self.g = game
        self.pad = Pad()
        self.log = log

    # ---------------------------------------------------------- primitives
    def tap(self, name: str, times: int = 1, gap: float = 0.3):
        self.pad.tap(name, times=times, interval=0.18)
        time.sleep(gap)

    def menu_open(self) -> bool:
        txt = _ocr_texts(self.g)
        return any(k in txt for k in GRID_KEYS)

    def open_menu(self, tries: int = 4) -> bool:
        """把九宫格大菜单弄出来（不管当前在世界/子页面/菜单）。"""
        for i in range(tries):
            if self.menu_open():
                return True
            # 奇数次按 start（世界/菜单），偶数次按 b（子页面里先退一层）
            self.tap("start" if i % 2 == 0 else "b", gap=1.4)
        return self.menu_open()

    def close_menu(self, tries: int = 5) -> bool:
        for _ in range(tries):
            if not self.menu_open():
                return True
            self.tap("b", gap=1.3)
        return not self.menu_open()

    def open_page(self, tile: str, settle: float = 3.5, verify: tuple[str, ...] = ()) -> bool:
        """打开大菜单并进入指定格子页。verify 给页面 OCR 关键字，校验失败会退回来。"""
        if tile not in self.MENU_GRID:
            raise KeyError(f"未知格子 {tile}")
        if not self.open_menu():
            self.log("padnav: 菜单打不开")
            return False
        # 回到重置点：关一次再开（选择会重置到城中大事）
        self.tap("b", gap=1.3)
        if not self.open_menu():
            self.log("padnav: 菜单重开失败")
            return False
        for k in self.MENU_GRID[tile]:
            self.tap(k, gap=0.25)
        self.tap("a", gap=settle)
        if verify and not any(k in _ocr_texts(self.g) for k in verify):
            self.log(f"padnav: {tile} 页面校验失败")
            self.close_menu()
            return False
        return True
