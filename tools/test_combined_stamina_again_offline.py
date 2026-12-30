# -*- coding: utf-8 -*-
"""Joined regression for the two 2026-12-30 stamina fixes.

Real Trainer.run / claim_reward / _record_settlement / _settle_with_again
run against the scripted fake from the two focused suites.  The game charges
60 for each selected x60 claim but prints the base price 30 plus three
"双倍" badges; after each non-final claim the real code clicks「再来一次」and
the next round must start AutoFight directly without world/F/stage replay.
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from tasks import stamina_cost as scost  # noqa: E402
import test_trainer_again_after_claim_offline as again  # noqa: E402
import test_trainer_inplace_reentry_offline as base  # noqa: E402


def test_three_rounds_x60_display_base30_with_again_direct():
    live = again.AgainLive(stamina=200, again_mode="battle", again_delay_reads=3,
                           settlement_display_base=True)
    plan = base._plan([base._entry(mode="auto60", stage="auto", cost=60, runs=3)])
    res, logs, tr = again._run(live, plan)

    # Cost: three x60 tiers actually charged 60 each, though the page printed 30.
    assert res["planned_runs"] == 3 and res["planned_cost"] == 180, res
    assert res["runs_done"] == 3 and res["claims"] == 3, res
    assert res["results"] == again._pairs(3), res["results"]
    assert res["claimed_costs"] == [60, 60, 60], res["claimed_costs"]
    e = res["entries"][0]
    assert (e["planned"], e["done"], e["claimed"], e["cost_settled"], e["status"]) == (
        3, 3, 3, 180, "ok"), e
    assert live.stamina == 20, live.stamina
    for k, ev in enumerate(res["claimed_cost_evidence"]):
        assert ev["round"] == k + 1 and ev["expected"] == 60, ev
        assert ev["reading"] == 30 and ev["displayed_reading"] == 30, ev
        assert ev["effective"] == 60 and ev["trusted"] is True, ev
        assert ev["converted"] is True and ev["double_badges"] == 3, ev
        assert ev["conversion"] == scost.DOUBLE_BASE_DISPLAY, ev

    # Flow: the middle two rounds enter directly via「再来一次」; last round exits.
    assert res["again_attempts"] == 2 and res["again_reentries"] == 2, res
    assert res["again_fallbacks"] == 0 and res["again_uncertain"] == 0, res
    assert res["in_place_attempts"] == 0 and res["in_place_reentries"] == 0, res
    assert live.fight_starts == ["battle"] * 3, live.fight_starts
    assert live.selected_stages == ["四阶"], live.selected_stages
    assert live.again_entries == [("实战锻炼", "四阶"), ("实战锻炼", "四阶")], live.again_entries
    assert live.exits == 1, live.exits
    assert again._words(live) == [
        ("settlement", "再来一次"),
        ("settlement", "再来一次"),
        ("settlement", "退出历练"),
    ], again._words(live)
    assert tr.last_settlement["effective_cost"] == 60, tr.last_settlement
    assert any("折算 30×2=60/轮" in x for x in logs), logs
    print("PASS joined x60 base-30 display + 再来一次: booked 180, both intermediate rounds direct, final exits")


if __name__ == "__main__":
    test_three_rounds_x60_display_base30_with_again_direct()
    print("ALL PASS joined stamina cost + again-after-claim offline regression")
