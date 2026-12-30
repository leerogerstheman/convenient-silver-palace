"""地产收益与协助重新派遣（GUI 入口委托 tasks.rewards.estate_claim）。

流程：主菜单 → 地产 → 「当前可领取」用 Y 领取。
协助入口（城市地产右上圆形 X）打开「协助报告」后还有第二段：核对页底
B「关闭」/ Y「一键协助」，只按 Y 一次，确认出现「协助开始」并自动回到
城市地产。运行中的「协助总览」倒计时仍按旧保护处理（不召回、不放弃奖励）；
按钮未知、警告弹出或点击后未确认时绝不虚报成功。
"""
from __future__ import annotations

import re
import time

from sc.padnav import PadNav

ROOT_MARKER = ("计划阶段", "福荣区", "古塔")


def _coins(g) -> int | None:
    """读右上角古董币数字。"""
    from sc.vision import Ocr

    hits = Ocr().read(g.frame(focus=False), min_score=0.6)
    best = None
    for text, score, box in hits:
        t = text.replace(",", "").replace("，", "")
        m = re.fullmatch(r"\d{2,7}", t.strip())
        if m and box[0] > 1200 and box[1] < 200:  # 右上角
            v = int(m.group(0))
            if best is None or box[0] > best[1]:
                best = (v, box[0])
    return best[0] if best else None


def _estate_page_ok(g) -> bool:
    from sc.vision import Ocr

    txt = " ".join(h[0] for h in Ocr().read(g.frame(focus=False), min_score=0.6))
    return any(k in txt for k in ROOT_MARKER)


def claim_estate(g, log=print) -> bool:
    """Delegate to rewards.estate_claim (timed income + assist overview safety)."""
    from tasks.rewards import estate_claim
    res = estate_claim(g, log=log)
    return res.get("status") == "claimed"
