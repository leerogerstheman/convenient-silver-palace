"""地产收益领取（纯手柄，不需要管理员）。

流程：菜单 → 城中动向 → 地产（默认选中左节点）→ 等载入 → Y 领取 → 校验古董币上涨。
任何一步校验失败就按 B 安全退出，绝不乱点。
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
    nav = PadNav(g, log=log)
    if not nav.open_menu():
        log("estate: 菜单打不开，放弃")
        return False
    before = _coins(g)
    log(f"estate: 打开前古董币 {before}")
    if not nav.open_page("地产", settle=4.0, verify=ROOT_MARKER):
        log("estate: 进不了地产页，放弃")
        nav.close_menu()
        return False
    if not _estate_page_ok(g):
        log("estate: 页面校验失败（不是地产页），退出")
        nav.close_menu()
        return False
    nav.tap("y", gap=1.5)
    time.sleep(0.8)
    after = _coins(g)
    log(f"estate: 领取后古董币 {after}")
    ok = before is not None and after is not None and after > before
    if not ok:
        # 可能本来就满的/无收益，不算失败，但记录
        log("estate: 数字没涨（可能没有待领收益）")
    nav.close_menu()
    log(f"estate: 完成 {'并已领取' if ok else '（无变化）'}")
    return ok
