"""Offline checks for the real-estate page parsers (no game window)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tasks import rewards  # noqa: E402

s = rewards.parse_estate_status(
    "城市地产 | 当前可领取 | 6,924 | 330 | 04:59后可领取收益 | 计划阶段")
assert s["estate"] and s["claimable"] and s["next_in"] == "04:59", s
s2 = rewards.parse_estate_status("城市地产 | 04:02后可领取收益 | 210 | 12")
assert s2["estate"] and not s2["claimable"] and s2["next_in"] == "04:02", s2
s3 = rewards.parse_estate_status(
    "城市地产 | 当前可领取 | 29,135 | 1,938 | 协助完成，可领取奖励 | 计划阶段")
assert s3["assist_ready"], s3

a = rewards.parse_assist_overview(
    "协助总览 | 协助 | 流动沙龙 | 已达到协助上限：2/2 | 滨河公园 10:12:52 | "
    "A召回 2000 | 仲夏夜宴会厅 10:12:52 | 召回 2000 | B返回")
assert a["assist"] and a["in_progress"] and a["limit"], a
assert a["rows"] == ["滨河公园", "仲夏夜宴会厅"], a
assert a["countdowns"] == ["10:12:52", "10:12:52"], a
assert not a["abort_warning"], a
w = rewards.parse_assist_overview(
    "提示 | 召回协助角色将中止协助，无法获得奖励，是否召回？ | B取消 | A确认")
assert w["abort_warning"] and not w["assist"], w

print("PASS estate off-line parsers (income claim cooldown, assist countdown/warning)")
