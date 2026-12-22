"""离线测试 P0 快速冲 100：组合规划 + 每轮绝技进度自适应 + 到 100 即停（不碰游戏）。"""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tasks import daily, gift, roaming, todo, training

ok = True


def check(cond, msg):
    global ok
    print(("  ok  " if cond else "  FAIL") + " " + msg)
    if not cond:
        ok = False


def T(name, cur, total, reward):
    return {"name": name, "cur": cur, "total": total, "reward": reward,
            "state": "领取" if cur >= total else "前往"}


BASE = [
    T("累计消耗150点精力", 0, 150, "+60"),
    T("释放3次绝技", 0, 3, "+20"),
    T("向任意角色送出1份礼物", 0, 1, "+20"),
    T("通关1次希尔伯特旅馆", 0, 1, "+80"),
    T("领取1次房产证券", 0, 1, "+30"),
]

# ---- 1) 纯规划
check(roaming.plan_fast100(50, BASE) == ["estate", "gift"],
      f"50 分 + 房产证券/送礼/绝技 -> 最快组合 estate+gift，实际 {roaming.plan_fast100(50, BASE)}")
t = copy.deepcopy(BASE)
t[0]["cur"] = 60
t[4]["cur"] = 1
check(roaming.plan_fast100(80, t) == ["gift"], "80 分（证券已完，绝技 0/3，送礼可做）-> gift（1.5min）")
t[1]["cur"] = 2
check(roaming.plan_fast100(80, t) == ["gift"], "80 分绝技 2/3 仍不如送礼快 -> gift")
t = copy.deepcopy(BASE)
check(roaming.plan_fast100(80, t) == ["estate"], "80 分证券+送礼都可做 -> estate 1min 更快")
check(roaming.plan_fast100(80, t, allow_gift=False) == ["estate"], "禁礼物时仍走 estate")
check(roaming.plan_fast100(80, [x for x in t if "证券" not in x["name"]], allow_gift=True) == ["gift"],
      "80 分无证券、有送礼 -> gift")
check(roaming.plan_fast100(80, [x for x in t if "证券" not in x["name"]]+[], allow_spend=False) == [],
      "allow_spend=False 默认也不送礼")
t = copy.deepcopy(BASE)
t = [x for x in t if "证券" not in x["name"]]
check(roaming.plan_fast100(50, t) == ["stamina"],
      f"无房产证券(50 分)：纯精力 x30 5 轮比 绝技2轮+精力5轮 快 -> {roaming.plan_fast100(50, t)}")
t = copy.deepcopy(BASE)
check(roaming.plan_fast100(80, t) == ["estate"], "80 分有房产证券 -> estate 单做即可到 100")
t = [T("向任意角色送出1份礼物", 0, 1, "+20"), T("通关1次希尔伯特旅馆", 0, 1, "+80")]
check(roaming.plan_fast100(50, t) == [], "只剩未自动化的送礼/旅馆 -> 不硬凑，返回空")
check(roaming.plan_fast100(50, BASE, allow_spend=False) == [], "不允许消耗精力且未达目标 -> 空")
t = copy.deepcopy(BASE)
check(roaming.plan_fast100(80, t, allow_spend=False) == ["estate"], "不允许精力时房产证券仍可做")
check(roaming.plan_fast100(100, BASE) == [], "已达成 -> 空")
check(roaming.plan_fast100(35, BASE) == ["estate", "gift", "ult"],
      f"35 分缺 65：estate+gift+ult 最快 -> 实际 {roaming.plan_fast100(35, BASE)}")


class FakeActions:
    def __init__(self, g):
        self.g = g


def run_sim(start_points, ult_step=2, ult_total=3, with_gift=False):
    """模拟一次完整快速100；返回 (summary, calls, rounds)。"""
    tasks0 = [
        T("累计消耗150点精力", 0, 150, "+60"),
        T("释放3次绝技", 0, ult_total, "+20"),
        T("向任意角色送出1份礼物", 0, 1, "+20"),
        T("通关1次希尔伯特旅馆", 0, 1, "+80"),
        T("领取1次房产证券", 0, 1, "+30"),
    ]
    if not with_gift:
        tasks0 = [x for x in tasks0 if "礼物" not in x["name"]]
    state = {"points": start_points, "tasks": tasks0}
    page = {"on": False}
    calls = []

    def fake_actions(g):
        return FakeActions(g)

    def fake_read(g=None, log=None, settle=1.6):
        page["on"] = True      # read_roaming 会打开待办页
        return {"points": state["points"], "tasks": copy.deepcopy(state["tasks"]),
                "countdown": "测试", "text": ""}

    def fake_claim(A, log):
        if not page["on"]:
            return 0           # 模拟：在世界/其他页时没有「领取」按钮
        n = 0
        for t in list(state["tasks"]):
            if t["cur"] >= t["total"]:
                rew = int(t["reward"].lstrip("+"))
                state["points"] += rew
                state["tasks"].remove(t)
                n += 1
        return n

    def fake_single(g, key):
        calls.append(("single", key))
        page["on"] = False     # 地产/送礼动作结束在世界
        if key == "estate":
            for t in state["tasks"]:
                if "证券" in t["name"]:
                    t["cur"] = t["total"]
        elif key == "gift":
            for t in state["tasks"]:
                if "礼物" in t["name"]:
                    t["cur"] = t["total"]
        else:
            raise AssertionError(key)
        return None

    def fake_train(g, **kw):
        calls.append(("train", kw.get("runs"), kw.get("cost")))
        page["on"] = False
        assert kw.get("runs") == 1
        for t in state["tasks"]:
            if "绝技" in t["name"]:
                t["cur"] = min(t["total"], t["cur"] + ult_step)
        return {"results": ["finished", "claim:claimed"]}

    saved = (daily.Actions, daily.run_single, todo.read_roaming, training.run_training,
             roaming._claim, roaming._to_world)
    daily.Actions = fake_actions
    daily.run_single = fake_single
    todo.read_roaming = fake_read
    training.run_training = fake_train
    roaming._claim = fake_claim
    roaming._to_world = lambda g, log=None: True
    try:
        res = roaming.run_roaming_fast100(object(), log=lambda *a: None, target=100)
    finally:
        (daily.Actions, daily.run_single, todo.read_roaming, training.run_training,
         roaming._claim, roaming._to_world) = saved
    return res, calls


res, calls = run_sim(50, with_gift=True)
check(res["points_after"] == 100 and res["target_met"],
      f"送礼已打通：50 分 -> estate+gift 直接 100：{res['points_before']}→{res['points_after']}")
check([c[0] for c in calls] == ["single", "single"] and
      [c[1] for c in calls] == ["estate", "gift"], f"动作顺序 estate→gift：{calls}")
check(res["rounds"] == 0 and res["claimed"] == 2,
      f"不训练、领 2 次：rounds={res['rounds']} claimed={res['claimed']}")

res, calls = run_sim(50, ult_step=2, with_gift=False)
check(res["points_after"] == 100 and res["target_met"], f"模拟 50→100：{res['points_before']}→{res['points_after']}")
check(res["rounds"] == 2, f"实测节奏 2 次/轮 -> 只打 2 轮，实际 {res['rounds']}")
check([c[0] for c in calls] == ["single", "train", "train"], f"动作顺序 estate→2 轮训练：{calls}")
check(res["claimed"] == 2, f"领取次数 2（证券+绝技）-> {res['claimed']}")

res, calls = run_sim(50, ult_step=3)
check(res["points_after"] == 100 and res["rounds"] == 1,
      f"若一轮 3 次绝技则 1 轮结束（自适应）：rounds={res['rounds']}")

res, calls = run_sim(50, ult_step=1)
check(res["points_after"] == 100 and res["rounds"] == 3,
      f"若一轮仅 1 次绝技则 3 轮（不会少打）：rounds={res['rounds']}")

res, calls = run_sim(100)
check(res["points_after"] == 100 and res["rounds"] == 0 and not calls,
      f"已 100 -> 不动作：calls={calls}")

# 不可达：送礼/旅馆不能自动化，应停且不消耗
state_calls = []


def unreachable():
    state = {"points": 50, "tasks": [T("向任意角色送出1份礼物", 0, 1, "+20"),
                                     T("通关1次希尔伯特旅馆", 0, 1, "+80")]}
    saved = (daily.Actions, todo.read_roaming, roaming._claim)
    daily.Actions = lambda g: FakeActions(g)
    todo.read_roaming = lambda g=None, log=None, settle=1.6: {
        "points": state["points"], "tasks": copy.deepcopy(state["tasks"]), "countdown": ""}
    roaming._claim = lambda A, log: 0
    try:
        return roaming.run_roaming_fast100(object(), log=lambda *a: None, target=100)
    finally:
        daily.Actions, todo.read_roaming, roaming._claim = saved


res = unreachable()
check(res["points_after"] == 50 and res["rounds"] == 0 and not res["acted"],
      "只剩送礼/旅馆 -> 不消耗、不假达成")

# ---- 送礼面板解析（2026-12-19 实机 OCR 样本）
sel = ("赠送礼物 | 默契等级 | 法索 | +200585/800 | 永生花束 | 可作为礼物赠送，提升与赠礼角色的默契 | "
       "法索今日可接受 | 3/3 (+0) | 0今日可赠送：11 | 清空选择 | 赠送 | UID")
check(gift.parse_gift_preview(sel) == ("永生花束", 200),
      f"礼物预览解析 -> {gift.parse_gift_preview(sel)}")
check(gift.parse_gift_preview(sel.replace("+200585/800", "+1000585/800")) == ("永生花束", 1000),
      "特殊礼物 +1000 被识别（>400 会拒送）")
# 2026-12-22 live: OCR lost the "/800" suffix; gain and current trust stay joined.
for joined, exp_gain in (("+200185", 200), ("+400185", 400), ("+1000185", 1000),
                         ("+1000", 1000)):
    got = gift.parse_gift_preview(sel.replace("+200585/800", joined))
    check(got == ("永生花束", exp_gain),
          f"无 /800 预览 {joined} -> {got} (expected {exp_gain})")
check(gift.parse_gift_preview(sel.replace("+200585/800", "+200185"), current_trust=185)
      == ("永生花束", 200), "已知当前默契 185 且缺 /800 -> 增量 200")
check(gift.choose_gift([(200, 0, "永生花束"), (400, 1, "观赏型液银生物")]) == (200, 0, "永生花束"),
      "缺 /800 解析后按最低默契选中永生花束")
check(gift.parse_gift_preview("赠送礼物 | 请选择要赠送的礼物") == (None, None),
      "未选中礼物不误判")
check(gift._parse_limits("法索今日可接受 | 3 /3 (+0) | 0今日可赠送：12") == (3, 12),
      f"次数解析 -> {gift._parse_limits('法索今日可接受 | 3 /3 (+0) | 0今日可赠送：12')}")
check(gift._parse_limits("2/3 (+0) 今日可赠送：11") == (2, 11), "送礼后次数解析")

# ---- 玩家礼物偏好（只选礼物；角色仍走同谋上次档案）
cands = [(400, 0, "观赏型液银生物"), (200, 1, "永生花束"),
         (100, 2, "自律机械猫咪玩偶"), (100, 3, "自律机械猫咪玩偶")]
check(gift.choose_gift(cands) == (100, 2, "自律机械猫咪玩偶"),
      f"默认最低默契 -> {gift.choose_gift(cands)}")
check(gift.choose_gift(cands, mode="lowest", preferred="永生花束") == (100, 2, "自律机械猫咪玩偶"),
      "最低默契模式忽略指定名")
check(gift.choose_gift(cands, mode="prefer", preferred="永生花束") == (200, 1, "永生花束"),
      f"优先指定礼物 -> {gift.choose_gift(cands, mode='prefer', preferred='永生花束')}")
check(gift.choose_gift(cands, mode="prefer", preferred="不存在的礼物") == (100, 2, "自律机械猫咪玩偶"),
      "优先指定找不到 -> 退回最低默契")
check(gift.choose_gift(cands, mode="only", preferred="不存在的礼物") is None,
      "只送指定找不到 -> 跳过")
check(gift.choose_gift([(1000, 0, "特殊礼物")], mode="lowest") is None,
      "最低默契模式拒送 +1000 特殊礼")
check(gift.choose_gift([(1000, 0, "特殊礼物")], mode="prefer", preferred="特殊礼物") == (1000, 0, "特殊礼物"),
      "玩家明确指定 -> 允许超过 400（+1000 指定礼）")
check(gift.choose_gift([(100, 0, "自律机械猫咪玩偶")], mode="only", preferred="猫咪玩偶") == (100, 0, "自律机械猫咪玩偶"),
      "指定名可部分匹配（猫咪玩偶）")
from sc import config as _config
check(_config.DEFAULTS["gift_pref"] == {"mode": "lowest", "preferred": ""},
      f"config 默认 gift_pref -> {_config.DEFAULTS.get('gift_pref')}")

# ---- 活跃度档位礼包红点检测（2026-12-22 实机坐标）
import numpy as np
from tasks.daily import activity_tier_has_red, ACTIVITY_TIER_CENTERS, ACTIVITY_RED_OFFSET

blank = np.zeros((870, 1538, 3), dtype=np.uint8)
check(not any(activity_tier_has_red(blank, t) for t in ACTIVITY_TIER_CENTERS),
      "空画面无活跃礼包红点")
for tier, (ix, iy) in ACTIVITY_TIER_CENTERS.items():
    img = blank.copy()
    cx = ix + ACTIVITY_RED_OFFSET[0]
    cy = iy + ACTIVITY_RED_OFFSET[1]
    img[cy - 5:cy + 5, cx - 5:cx + 5] = (0, 0, 240)   # BGR red dot
    hit = [t for t in ACTIVITY_TIER_CENTERS if activity_tier_has_red(img, t)]
    check(hit == [tier], f"活跃礼包红点只命中 {tier} -> {hit}")
check(activity_tier_has_red(np.zeros((720, 1280, 3), dtype=np.uint8), 20) is False,
      "非 1538x870 画面不盲判红点")

print("\nALL FAST100 OFFLINE TESTS OK" if ok else "\nSOME FAST100 TESTS FAILED")
sys.exit(0 if ok else 1)
