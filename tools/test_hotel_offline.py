"""Offline checks for Hilbert Hotel pure helpers (no game window)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tasks import hotel  # noqa: E402


class FakeLive:
    def __init__(self, entries):
        self._entries = entries

    def texts(self):
        return self._entries


def box(x, y, w=60, h=22):
    return (x, y, w, h)


# door label parsing / ranking
entries = [
    ("战斗", 0, box(900, 350)),          # x=930
    ("无伤战斗", 0, box(1200, 350)),      # x=1230
    ("随机事件", 0, box(600, 350)),       # x=630
    ("补给商店", 0, box(300, 350)),       # x=330
    ("休整", 0, box(200, 350)),          # x=230
    ("摩登时代层级 难度 I", 0, box(80, 50)),
    ("跳跃", 0, box(1400, 800)),
]
labels = hotel._door_labels(FakeLive(entries))
by = {d["label"]: d for d in labels}
assert by["战斗"]["x"] == 930 and by["战斗"]["kind"] == "battle"
assert by["无伤战斗"]["kind"] == "battle"
assert by["随机事件"]["kind"] == "event"
assert by["补给商店"]["kind"] == "shop"
assert by["休整"]["kind"] == "rest"
assert "摩登时代层级难度I" not in by
assert sorted(labels, key=hotel._door_rank)[0]["label"] == "战斗"
# OCR 把「战斗」读成「战头」时也归类为战斗门
t = hotel._door_labels(FakeLive([("战头", 0, box(500, 350))]))
assert len(t) == 1 and t[0]["kind"] == "battle" and t[0]["label"] == "战斗"

# alias mapping and known roster map for the main DPS
assert hotel._canon_hotel_name("灰姑娘") == "厄什栗"
assert set(hotel.ROSTER_KNOWN) == {"厄什栗", "馨西亚二世", "法索", "尔阁"}
assert hotel.HOTEL_TEAM_MAIN == "厄什栗"
assert hotel.HOTEL_TEAM_PARTNERS == ("馨西亚二世", "法索", "尔阁")

# card column scoring: 发烟硫 / 火中锻剑 preferred for the high-frequency main
cat = hotel._score_card("催化剂选择", {"name": "发烟硫", "text": ["发烟硫", "普攻有概率触发燃烧[高频]造成额外的普攻伤害。", "高频", "直伤"]})
cat_low = hotel._score_card("催化剂选择", {"name": "水蓝贝", "text": ["水蓝贝", "释放奇袭技时主控角色韧性提高。", "协战", "增益"]})
assert cat > cat_low, (cat, cat_low)
gift = hotel._score_card("礼宾卡选择", {"name": "火中锻剑", "text": ["火中锻剑", "灰姑娘释放强化蓄力攻击后进入临时淬火状态", "高频"]})
gift_other = hotel._score_card("礼宾卡选择", {"name": "挥金如土", "text": ["挥金如土", "每拥有10张入住招待券，最终伤害提升1%。"]})
assert gift > gift_other, (gift, gift_other)

# new settlement summary format (退房离店 · +500/+50/+100)
r = hotel.parse_settlement("退房离店 | 难度112/12 | 获得催化剂4 | 每周报酬 | 会员特权 | 积分兑换 | +500 | +50 | +100 | 退出 | 重新挑战")
assert r["weekly"] == 500 and r["membership"] == 50 and r["exchange"] == 100, r
assert r["progress"] == [12, 12], r

# start-interaction prompt: the left-side objective alone must NOT trigger F.
obj = FakeLive([("开启战斗", 1, box(60, 320, 110, 24))])
assert not hotel._start_prompt(obj, "进度 11/12 | 开启战斗 | 摩登时代层级 | 难度 I | ...")
# objective + interaction prompt as two text occurrences = real prompt
assert hotel._start_prompt(obj, "开启战斗 | 进度 | 开启战斗")
# a central hit is treated as the real F prompt even if text has one occurrence
ctr = FakeLive([("开启战斗", 1, box(650, 420, 110, 24))])
assert hotel._start_prompt(ctr, "进度 | 开启战斗")

# full-clear summary: contains 「获得礼宾卡 12」 but must be settled, not treated
# as the 获得礼宾卡 reward popup (live regression 2026-12-25 02:16–02:19).
summary_txt = ("退房离店 | 难度I 12/12 | 获得催化剂 5 | 获得礼宾卡 12 | 获得纪念品 1 | "
               "每周报酬 | 会员特权 | 积分兑换 | +500 | +50 | +100 | 退出 | 重新挑战")
assert hotel._is_summary(summary_txt)
assert hotel.classify(summary_txt) == "settlement"
r = hotel.parse_settlement(summary_txt)
assert r["weekly"] == 500 and r["membership"] == 50 and r["exchange"] == 100, r
assert r["kind"] == "退房离店", r
# a real reward overlay must not be mistaken for a summary
assert not hotel._is_summary("已获得 | 点击空白处关闭 | 获得礼宾卡")

# other states
assert hotel.classify("选择一扇门进入下一房间 | 恢复生命值 | 购买 | 战斗") == "room_door"
assert hotel.classify("暂停中 | 进度 | 继续 | 保留进度 | 退出战斗 | 脱离卡死") == "pause"
assert hotel.classify("客房寻珍 | 当前进度可获得以上奖励，是否结算？ | 取消 | 确认") == "exit_confirm"
assert hotel.classify("进度 | 5/12 | 摩登时代层级 难度 I | 交互后结算本局") == "run_other"
assert hotel.classify("待办事项 | 希尔伯特旅馆 | 城中漫游 | 作战范式") == "hub"

print("PASS hotel offline helpers (door labels, team map, card scoring, settlement, classify)")
