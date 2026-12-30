"""Offline checks for real-estate parsers: income, countdown protection, two-stage report.

Pure string fixtures only (no game window / OCR engine).  The 2026-12-29 report
fixture is the text actually returned by RapidOCR on the live native frame.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tasks import rewards  # noqa: E402


# ---------------------------------------------------------------- timed income
s = rewards.parse_estate_status(
    "城市地产 | 当前可领取 | 6,924 | 330 | 04:59后可领取收益 | 计划阶段")
assert s["estate"] and s["claimable"] and s["next_in"] == "04:59", s
s2 = rewards.parse_estate_status("城市地产 | 04:02后可领取收益 | 210 | 12")
assert s2["estate"] and not s2["claimable"] and s2["next_in"] == "04:02", s2
s3 = rewards.parse_estate_status(
    "城市地产 | 当前可领取 | 29,135 | 1,938 | 协助完成，可领取奖励 | 计划阶段")
assert s3["assist_ready"], s3

# ------------------------------------------- old countdown overview stays guarded
a = rewards.parse_assist_overview(
    "协助总览 | 协助 | 流动沙龙 | 已达到协助上限：2/2 | 滨河公园 10:12:52 | "
    "A召回 2000 | 仲夏夜宴会厅 10:12:52 | 召回 2000 | B返回")
assert a["assist"] and a["overview"] and not a["report"], a
assert a["in_progress"] and a["limit"] and a["recall_or_abort"], a
assert not a["abort_warning"] and not a["dispatch_ready"], a
assert a["rows"] == ["滨河公园", "仲夏夜宴会厅"], a
assert a["countdowns"] == ["10:12:52", "10:12:52"], a
w = rewards.parse_assist_overview(
    "提示 | 召回协助角色将中止协助，无法获得奖励，是否召回？ | B取消 | A确认")
assert w["abort_warning"] and not w["assist"] and not w["dispatch_ready"], w

# Live 2026-12-29 after one Y on the report: three running rows / 3/3.
live_overview = "\n".join([
    "城市地产", "协助总览", "LB", "协助", "流动沙龙", "已达到协助上限：3/3", "RB",
    "滨河公园", "11:58:58", "召回", "2000",
    "光见教堂", "11:58:58", "召回", "2000",
    "仲夏夜宴会厅", "11:58:58", "召回", "2000", "B返回"])
o = rewards.parse_assist_overview(live_overview)
assert o["overview"] and o["assist"] and not o["report"], o
assert o["in_progress"] and o["limit"] and o["recall_or_abort"], o
assert o["countdowns"] == ["11:58:58", "11:58:58", "11:58:58"], o
assert not o["dispatch_ready"] and not rewards._is_estate_main(live_overview, o)

# --------------------------------- 2026-12-29 report is a real two-stage page
# Exact RapidOCR lines from report_full_native.png (native 1920x1080 client frame).
live_report = "\n".join([
    "协助报告", "M光见教堂", "LS", "2000", "M仲夏夜宴会厅", "2000",
    "M滨河公园", "2000", "B", "关闭", "一键协助", "UID:3600433690", "l83ms"])
r = rewards.parse_assist_overview(live_report)
assert r["assist"] and r["report"] and not r["overview"], r
assert r["rows"] == ["滨河公园", "仲夏夜宴会厅", "光见教堂"], r
assert not r["countdowns"] and not r["in_progress"], r
assert r["dispatch_label"] and r["close_label"] and r["dispatch_ready"], r
assert not r["abort_warning"] and not r["recall_or_abort"], r
assert not rewards._is_estate_main(live_report, r)

# Shipped glyph may share the OCR box with its label; whitespace is harmless.
r_y = rewards.parse_assist_overview(
    "协助报告\n光见教堂 2000\n仲夏夜宴会厅 2000\n滨河公园 2000\nⒷ 关闭\nY 一键协助")
assert r_y["dispatch_ready"] and r_y["close_label"], r_y

# User's guessed labels were NOT on the real page: never guess / never click them.
for guessed in ("重新派遣", "一键派遣", "一键召回", "召回", "一键协助角色"):
    g = rewards.parse_assist_overview(
        "协助报告 | 光见教堂 2000 | 关闭 | " + guessed)
    assert g["report"] and not g["dispatch_ready"], (guessed, g)
    assert not g["dispatch_label"], (guessed, g)
# The label must be an exact button token, not a substring of a sentence.
prose = rewards.parse_assist_overview(
    "协助报告 | 光见教堂 2000 | 关闭 | 请点击一键协助按钮")
assert prose["report"] and not prose["dispatch_label"] and not prose["dispatch_ready"], prose

# Even if a stale/underlying 一键协助 label is still read, any recall/abort
# wording forbids the second press.
for danger in ("是否召回", "召回协助角色将中止协助，无法获得奖励，是否召回？", "中止协助", "放弃奖励"):
    d = rewards.parse_assist_overview(
        "协助报告 | 光见教堂 2000 | 关闭 | 一键协助 | 提示 | " + danger)
    assert d["recall_or_abort"] and not d["dispatch_ready"], (danger, d)

# Only the plain estate main page counts as returned (overview/report do not).
assert rewards._is_estate_main("城市地产 | 当前可领取 | 3,911 | 132 | 计划阶段")
estate_started = "城市地产 | RS | 当前可领取 | 协助开始 | 计划阶段 | 返回"
assert rewards._is_estate_main(estate_started)
assert rewards._is_estate_main("城市地产 | 当前可领取 | 协助开始", rewards.parse_assist_overview(estate_started))
assert not rewards._is_estate_main("城市地产 | 协助报告 | 关闭 | 一键协助")
assert not rewards._is_estate_main("城市地产 | 协助总览 | 滨河公园 | 10:00:00 | 召回")

print("PASS estate off-line parsers: income cooldown; live report buttons/guards; live 3/3 countdown overview; warning")
