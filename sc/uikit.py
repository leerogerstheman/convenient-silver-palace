"""分辨率无关的页面导航：OCR 判页 + OCR 文字定位双击。

背景（2026-12-16 实测）：
* 主菜单九宫格格子单击无效，必须双击；
* 同一窗口在不同分辨率/显示器上 UI 大小不同，固定坐标会漂移，所以用 OCR 文字定位；
* 世界画面右侧有「召唤马匹 / 功能轮盘」等按键提示，可据此判定"在世界里"。
"""
from __future__ import annotations

import time

from sc.actions import Actions
from sc.monthly_card import (
    MonthlyCardFlow, detect_monthly_card, detect_monthly_reward,
)

WORLD_HINTS = ("召唤马匹", "功能轮盘")
GRID_WORDS = ("城中大事", "待办事项", "阶段计划", "银河商港", "能力映现", "线索板")


class UiKit:
    def __init__(self, game, log=print, verbose: bool = False):
        self.g = game
        self.log = log
        self.a = Actions(game, verbose=verbose)

    # ------------------------------------------------------------ 判页
    def text(self) -> str:
        return " | ".join(h.text for h in self.a.texts())

    @staticmethod
    def is_world_text(t: str) -> bool:
        return any(w in t for w in WORLD_HINTS)

    @staticmethod
    def is_grid_text(t: str) -> bool:
        return sum(1 for w in GRID_WORDS if w in t) >= 3

    def is_world(self) -> bool:
        return self.is_world_text(self.text())

    def is_grid_menu(self) -> bool:
        return self.is_grid_text(self.text())

    # ------------------------------------------------------------ 导航
    def open_menu(self, tries: int = 4) -> bool:
        """从世界/子页面进入九宫格主菜单（ESC 在世界的开、在菜单的关，所以每步都 OCR 确认）。"""
        for _ in range(tries):
            t = self.text()
            if self.is_grid_text(t):
                return True
            self.a.press("esc")
            time.sleep(1.2)
        return self.is_grid_menu()

    def ensure_world(self, tries: int = 8) -> bool:
        """一路回到游戏世界（含两段式月卡每日首次登录提示）。

        月卡图例先点领取区域/安全落点；随后出现的「获得月卡资源」提示
        再做第二次安全点击，之后才等待世界 HUD。未知画面仍只等待，
        不会盲目 ESC；月卡提示也绝不发送 ESC。
        """
        monthly = MonthlyCardFlow(click_interval=0.0)
        for _ in range(max(1, int(tries))):
            f = self.g.frame()
            hits = self.a.texts(f)
            t = " | ".join(h.text for h in hits)
            if self.is_world_text(t):
                return True
            legend = detect_monthly_card(f, hits)
            reward = None if legend is not None else detect_monthly_reward(f, hits)
            if legend is not None or reward is not None:
                stage = "legend" if legend is not None else "reward"
                item = legend if legend is not None else reward
                if monthly.take_click(stage, time.time()):
                    cx, cy = item.click
                    self.g.click(cx, cy)
                    if stage == "legend":
                        self.log(f"月卡每日登录图例：{item.describe()} → 第1次点击"
                                 f"「{item.click_reason}」({cx},{cy})，等待获得月卡资源提示")
                    else:
                        self.log(f"月卡奖励提示：{item.describe()} → 第2次点击"
                                 f"「{item.click_reason}」({cx},{cy})，等待进入世界")
                    time.sleep(1.2)
                else:
                    time.sleep(0.5)
                continue
            self.a.press("esc")
            time.sleep(1.2)
        ok = self.is_world()
        if not ok:
            self.log(f"uikit: 未确认进入游戏世界；{monthly.timeout_detail()}")
        return ok

    def open_page(self, tile: str, settle: float = 3.0, verify: str | None = None) -> bool:
        """打开主菜单 → 双击指定格子。verify 给页面 OCR 关键字。"""
        if not self.open_menu():
            self.log("uikit: 无法打开菜单")
            return False
        if not self.a.dclick_text(tile, settle=0.3):
            self.log(f"uikit: 菜单里没找到「{tile}」")
            return False
        time.sleep(settle)
        if verify is not None:
            t = self.text()
            if verify not in t:
                self.log(f"uikit: 页面校验失败（不含 {verify}）: {t[:80]}")
                return False
        return True

    # ------------------------------------------------------------ 组合动作
    def click_until(self, text: str, check, tries: int = 2, wait: float = 2.0,
                    double: bool = False) -> bool:
        """点文字 → 等 → 用 check(txt) 验证；不行就双击再试。"""
        for i in range(tries):
            if i == 0 and not double:
                ok = self.a.click_text(text, settle=0.3)
            else:
                ok = self.a.dclick_text(text, settle=0.3)
            if not ok:
                continue
            time.sleep(wait)
            if check(self.text()):
                return True
        return False
