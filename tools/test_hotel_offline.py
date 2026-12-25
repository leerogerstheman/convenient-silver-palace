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
assert hotel.HOTEL_TEAM_PARTNERS == ("馨西亚二世", "考狄莱", "尔阁")

# ---- 多层级排程 / 自动组队 / 协战奇袭 / 流派选卡（2026-12-26）
from tasks import hotel_strategy as hs  # noqa: E402

# 单层沿用操作者 rooms；多层固定满 12 间并按期望周功绩排序
single = hs.build_schedule([2], 1, 3, 2)
assert len(single) == 2 and all(s["rooms"] == 3 and s["tier"] == 2 for s in single)
multi = hs.build_schedule([1, 2, 3], 0, 1, 1)
assert [s["tier"] for s in multi] == [1, 3, 2], multi
assert all(s["rooms"] == 12 for s in multi), multi
# 指定难度 I 时 辉煌 I 只有 200，排在最后
multi_i = hs.build_schedule([1, 2, 3], 1, 1, 1)
assert [s["tier"] for s in multi_i] == [1, 2, 3], multi_i

# 自动组队：本账号有考狄莱 → 馨西亚/考狄莱/尔阁；缺考狄莱 → 法索补位
roster = {n: (100, 100, 0) for n in
          ("厄什栗", "侦探", "汀思黎", "馨西亚二世", "阿芙", "法索", "尔阁", "考狄莱")}
team = hs.choose_team(roster)
assert team["main"] == "厄什栗" and team["partners"] == ["馨西亚二世", "考狄莱", "尔阁"], team
roster.pop("考狄莱")
team = hs.choose_team(roster)
assert team["partners"] == ["馨西亚二世", "法索", "尔阁"], team
assert hs.choose_team({})["main"] is None

# 协战奇袭键：2 号位馨西亚、3 号位考狄莱、4 号位尔阁；小怪先聚怪、BOSS 先破韧
kp = hs.support_key_plan(("馨西亚二世", "考狄莱", "尔阁"))
assert kp["mob"][0] == "2" and kp["boss"][0] == "3", kp
assert kp["mob"] == ["2", "3", "4"] and kp["boss"] == ["3", "4", "2"], kp

# 流派选卡：侦探的专属卡/寒水方不应被灰姑娘的专属卡压过
det_cat = hs.score_card("催化剂选择", {"name": "寒水方", "text": ["寒水方", "技能伤害触发范围伤害", "低频"]}, "detective")
det_low = hs.score_card("催化剂选择", {"name": "发烟硫", "text": ["发烟硫", "普攻燃烧", "高频"]}, "detective")
assert det_cat > det_low, (det_cat, det_low)
det_gift = hs.score_card("礼宾卡选择", {"name": "猎鹿时节", "text": ["猎鹿时节", "技能伤害提升", "低频"]}, "detective")
det_other = hs.score_card("礼宾卡选择", {"name": "火中锻剑", "text": ["火中锻剑", "灰姑娘淬火", "高频"]}, "detective")
assert det_gift > det_other, (det_gift, det_other)
assert hs.strategy_for_main("灰姑娘") == "cinderella"
assert hs.strategy_for_main("侦探") == "detective"

# OCR 详情名提取：只接受白名单名字/别名/绝技名，标签与残句必须拒绝
assert hs.character_from_text("选择角色 | 阿耳戈斯之眼 | 消耗：50 | 高频 | 增益 | 尔阁 | **** | Level") == "尔阁"
assert hs.character_from_text("调试实验（消耗：50 | 破韧 | 增益 | 汀思黎") == "汀思黎"
assert hs.character_from_text("俱焚之车（消耗：50 | 高频 | 直伤 | 灰姑娘") == "厄什栗"
assert hs.character_from_text("渡鸦如是说 | 消耗：50 | 低频 | 直伤 | 侦探跃起对目标发起强力攻击") == "侦探"
assert hs.character_from_text("新月的垂怜 | 消耗：50 | 低频 | 增益 | 馨西亚与猫骑士们") == "馨西亚二世"
assert hs.character_from_text("选择角色 | 异常 | 直伤 | Level") is None
assert hs.character_from_text("解。") is None
assert hs.character_from_text("") is None

# 未解锁难度识别（层级页红字）
assert hotel._difficulty_locked("难度II | 通关周功绩 | +1,000 | 危情等级达到3级且通关上一难度后解锁")
assert not hotel._difficulty_locked("难度II | 通关周功绩 | +1,000 | 配置阵容 | 登记入住")

# 周积分已满：cap_stop=True 时不应进入任何一局
from unittest import mock  # noqa: E402
with mock.patch.object(hotel, "open_hotel",
                       return_value={"ok": True, "weekly": 3000, "weekly_max": 3000}), \
        mock.patch.object(hotel, "leave_to_world", return_value=True), \
        mock.patch("sc.live.Live", return_value=object()):
    res_cap = hotel.run_hotel(g=object(), tiers=[1, 2, 3], difficulty=0,
                              cap_stop=True)
assert res_cap["ok"] and res_cap["status"] == "cap" and not res_cap["runs"], res_cap
assert res_cap["weekly_before"] == 3000 and res_cap["weekly_after"] == 3000, res_cap

# 自动难度：从 IV 往下找到最高已解锁；固定难度锁定则回退一档；
# 难度 III/IV 页出现「自选奖励」时自动跳过、手动指定则拒绝（不静默降级）
class _DiffLive:
    def __init__(self, unlocked, self_select=()):
        self.unlocked = set(unlocked)
        self.self_select = set(self_select)
        self.clicked = None

    def click(self, x, y):
        for d, pos in hotel.DIFF_POS.items():
            if tuple(pos) == (x, y):
                self.clicked = d

    def text(self):
        if self.clicked in self.unlocked:
            if self.clicked in self.self_select:
                return "摩登时代层级 | 难度III | 配置阵容 | 自选奖励 | 主控角色"
            return "摩登时代层级 | 难度 | 通关周功绩 | +500 | 配置阵容"
        return "摩登时代层级 | 难度 | 危情等级达到3级且通关上一难度后解锁"


_orig_sleep = hotel.time.sleep
hotel.time.sleep = lambda *_a, **_k: None
try:
    dl = _DiffLive({1, 2})
    assert hotel._select_difficulty(dl, 0, lambda *a: None) == 2
    dl2 = _DiffLive({1})
    assert hotel._select_difficulty(dl2, 2, lambda *a: None) == 1
    dl3 = _DiffLive({1, 2, 3}, self_select={3})
    assert hotel._select_difficulty(dl3, 0, lambda *a: None) == 2
    dl4 = _DiffLive({1, 2, 3}, self_select={3})
    assert hotel._select_difficulty(dl4, 3, lambda *a: None) is None
finally:
    hotel.time.sleep = _orig_sleep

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

# run_hotel 的 auto / manual 两条路径都必须真正调用 configure_team 落位；
# 配不上时返回 team_not_configured，不能声称成功。
class _ProbeLive:
    def text(self):
        return ""

    def click_text(self, *a, **k):
        return True

    def click(self, *a, **k):
        pass

    def press(self, *a, **k):
        pass

    def scroll(self, *a, **k):
        pass


def _run_team_probe(team_mode, team):
    calls = []
    roster = {"厄什栗": (1, 1, 0), "馨西亚二世": (2, 2, 0),
              "考狄莱": (3, 3, 0), "尔阁": (4, 4, 0)}
    with mock.patch.object(hotel, "open_hotel",
                           return_value={"ok": True, "weekly": 0, "weekly_max": 3000}), \
            mock.patch("sc.live.Live", return_value=_ProbeLive()), \
            mock.patch.object(hotel, "_wait_for", return_value="登记入住"), \
            mock.patch.object(hotel, "_select_difficulty", return_value=2), \
            mock.patch.object(hotel, "_open_lineup", return_value=True), \
            mock.patch.object(hotel, "_discover_roster", return_value=roster), \
            mock.patch.object(hotel, "configure_team",
                              side_effect=lambda *a, **k: (calls.append((a, k)), False)[1]), \
            mock.patch.object(hotel, "leave_to_world", return_value=True), \
            mock.patch("tasks.hub.read_hotel_tab",
                       return_value={"ok": True, "weekly": 0, "weekly_max": 3000}), \
            mock.patch("tasks.hub.close_hub", return_value=True):
        res = hotel.run_hotel(g=object(), tiers=[1], difficulty=0,
                              team_mode=team_mode, team=team, cap_stop=False)
    return res, calls


res_auto, auto_calls = _run_team_probe("auto", None)
assert len(auto_calls) == 1, auto_calls
assert auto_calls[0][1]["main"] == "厄什栗", auto_calls[0]
assert tuple(auto_calls[0][1]["partners"]) == ("馨西亚二世", "考狄莱", "尔阁"), auto_calls[0]
assert auto_calls[0][1]["roster"], "auto 必须带 roster 按名字落位"
assert res_auto["error"] == "team_not_configured" and not res_auto["ok"], res_auto

res_manual, manual_calls = _run_team_probe(
    "manual", {"main": "侦探", "partners": ("馨西亚二世", "法索", "尔阁")})
assert len(manual_calls) == 1, manual_calls
assert manual_calls[0][1]["main"] == "侦探", manual_calls[0]
assert tuple(manual_calls[0][1]["partners"]) == ("馨西亚二世", "法索", "尔阁"), manual_calls[0]
assert manual_calls[0][1]["roster"] is None
assert res_manual["error"] == "team_not_configured" and not res_manual["ok"], res_manual

print("PASS hotel offline helpers (door labels, team map, card scoring, settlement, classify)")
