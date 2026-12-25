"""红藤秘弈离线测试：牌型估值、决策、OCR 行解析、手牌识别（实机截图）。"""
import os
import sys
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import tasks.vine as vine_mod  # noqa: E402
from tasks.vine import (  # noqa: E402
    INFORMANT_DEFS, VineAuto, choose_action, is_hand_buttons, is_result_page,
    is_shop_screen, parse_counts, parse_needed, plan_shop_actions, run_vine,
    score5)


class _FakeLoopLive:
    """离线模拟红藤连续对局页面（不点击真实游戏）。"""

    def __init__(self, idle=60, mode="confirm", claim_fail=None):
        self.cur = "Alt | 功能轮盘Tab | 召唤马匹"
        self.idle = idle
        self.mode = mode
        self.claim_fail = claim_fail
        self.rechallenge_clicks = 0
        self.confirm_clicks = 0

    def text(self):
        return self.cur

    def texts(self):
        return [(w, 0.99, (0, 0, 4, 2)) for w in ("重新挑战", "确认", "确定", "领取奖励")
                if w in self.cur]

    def frame(self):
        return None

    def click(self, _x, _y):
        if "是否重新挑战" in self.cur:
            self.confirm_clicks += 1
            self.cur = "回合开始 | 竞秘 | 回合 1/8"
        elif "重新挑战" in self.cur:
            self.rechallenge_clicks += 1
            if self.mode == "confirm":
                self.cur = "是否重新挑战 | 取消 | 确认"
            elif self.mode == "direct":
                self.cur = "回合开始 | 竞秘 | 回合 1/8"
            # mode == "stuck": 点击后仍停在结算页


class _FakeLoopVine:
    def __init__(self, live, log=print):
        self.L = live
        self.log = log
        self.plays = []
        self.claim_calls = 0
        self.resets = 0
        self.shots = []

    @staticmethod
    def is_world(t):
        return ("召唤马匹" in t) or ("功能轮盘" in t)

    def ensure_world(self, tries=8):
        return True

    def goto_lobby(self):
        self.L.cur = "红藤秘弈 | 开始竞秘"
        return True

    def start_game(self):
        self.L.cur = "回合开始 | 竞秘 | 回合 1/8"

    def play(self, max_steps=800, time_limit=1200, stop_at_shop=False):
        self.plays.append(1)
        self.L.cur = (f"{self.L.idle}/300+ | 竞秘成功 | 获得道具 | 6/6 | 可能获得 | "
                      "30000 | 消耗：30 | 退出 | 重新挑战 | 领取奖励")
        return {"stop": "result", "text": self.L.cur}

    def claim_result(self, allowed=True):
        self.claim_calls += 1
        if self.L.claim_fail:
            return {"claimed": False, "reason": self.L.claim_fail, "cost": 30,
                    "idle_before": self.L.idle, "idle_after": self.L.idle}
        if self.L.idle < 30:
            return {"claimed": False, "reason": "not_enough_idle", "cost": 30,
                    "idle_before": self.L.idle, "idle_after": self.L.idle}
        self.L.idle -= 30
        self.L.cur = (f"{self.L.idle}/300+ | 竞秘成功 | 获得道具 | 6/6 | 可能获得 | "
                      "30000 | 退出 | 重新挑战")
        return {"claimed": True, "reason": "ok", "cost": 30,
                "idle_before": self.L.idle + 30, "idle_after": self.L.idle}

    def reset_run(self):
        self.resets += 1

    def _shot(self, t, name):
        self.shots.append(name)

    def _click_exact(self, frame, words):
        for w in words:
            if w in self.L.cur:
                self.L.click(0, 0)
                return w
        return None

    def exit_activity(self, tries=12):
        self.L.cur = "Alt | 功能轮盘Tab | 召唤马匹"
        return True


def _run_fake_loop(live, **kw):
    logs = []
    created = []

    def factory(lv, log=print):
        v = _FakeLoopVine(lv, log=log)
        created.append(v)
        return v

    with mock.patch.object(vine_mod, "VineAuto", factory), \
            mock.patch.object(vine_mod.time, "sleep", lambda _s: None):
        res = run_vine(live, log=lambda *a: logs.append(" ".join(str(x) for x in a)), **kw)
    return res, created[-1], logs


def check_loop_offline():
    check(is_result_page("竞秘成功 | 领取奖励 | 再来 | 重新挑战"), "结算页判定")
    check(not is_result_page("红藤秘弈 | 开始竞秘 | 开始竞秘"), "非结算页不误判")

    # 连续模式：空闲行程只够 2 次领奖，但用「重新挑战」继续打到 4 局；确认弹窗可处理
    live = _FakeLoopLive(idle=60, mode="confirm")
    res, v, logs = _run_fake_loop(live, claims=10, max_runs=4, keep_playing=True)
    check(res["stop"] == "done" and res["claimed"] == 2 and len(v.plays) == 4,
          "连续 4 局只领 2 次奖", (res, len(v.plays)))
    check(len(res["runs"]) == 4 and all(r["play"]["stop"] == "result" for r in res["runs"]),
          "每局都有结果记录", res["runs"])
    check(v.claim_calls == 4 and res["runs"][2]["claim"]["reason"] == "not_enough_idle",
          "空闲不足后仍继续但不领奖", (v.claim_calls, res["runs"][2]))
    check(live.rechallenge_clicks == 3 and live.confirm_clicks == 3,
          "重新挑战与确认弹窗各 3 次", (live.rechallenge_clicks, live.confirm_clicks))
    check(v.resets == 3 and live.cur.startswith("Alt | 功能轮盘Tab"),
          "每局重置本地状态并最终回世界", (v.resets, live.cur))
    check(any("第 4 局开始" in s for s in logs) and any("重新挑战确认弹窗" in s for s in logs),
          "连续局有日志", logs)

    # 默认模式：claims=1 时仍只打 1 局并领 1 次，不擅自多开
    live = _FakeLoopLive(idle=120, mode="direct")
    res, v, _ = _run_fake_loop(live, claims=1, max_runs=3, keep_playing=False)
    check(res["stop"] == "done" and res["claimed"] == 1 and len(v.plays) == 1,
          "非连续模式仍只领 1 次/1 局", (res, len(v.plays)))
    check(live.rechallenge_clicks == 0 and live.cur.startswith("Alt | 功能轮盘Tab"),
          "非连续模式领完即回世界", live.cur)

    # 连续模式：点击重新挑战后仍停结算页 → 停止并留影，不空转
    live = _FakeLoopLive(idle=0, mode="stuck")
    res, v, _ = _run_fake_loop(live, claims=0, max_runs=3, keep_playing=True)
    check(res["stop"] == "rechallenge_stuck" and len(v.plays) == 1,
          "重新挑战卡住就停", (res, len(v.plays)))
    check(v.shots == ["vine_rechallenge_stuck"], "重新挑战卡住留影", v.shots)

    # 领奖已点击但未确认 → 连续模式也必须停手，不继续点下一局
    live = _FakeLoopLive(idle=300, mode="direct", claim_fail="unverified")
    res, v, _ = _run_fake_loop(live, claims=3, max_runs=3, keep_playing=True)
    check(res["stop"] == "claim_unverified" and len(v.plays) == 1
          and live.rechallenge_clicks == 0,
          "领奖未确认就停手", (res, len(v.plays), live.rechallenge_clicks))
    print("PASS 连续对局状态机（领奖预算/不领继续/确认弹窗/卡住/未确认停手）")


def check_shop_description_regression():
    """回归：商店商品描述含「回合开始时/出牌」时不能被当成回合过场或手牌。"""
    text = ("56 | 知情者5/5 | 桌边服务 | 两面派 | 若1次出牌即获得胜利，这名知情者获得 "
            "x0.1可信度 | 混沌召唤 | 回合开始时，增加1张混沌印记传闻到牌组 | "
            "火漆印章0/2 | 8 | 购买 | 6 | 购买 | 4 | 更换 | 下一回合 | 52/52")
    check(is_shop_screen(text), "商店识别（含回合开始时描述）", text)
    check(not is_hand_buttons(text), "商店描述含出牌不误判手牌")
    check(not is_result_page(text), "商店不误判结算页")

    class FakeL:
        def __init__(self):
            self.mode = "shop"
            self.clicks = []

        def frame(self):
            return object()

        def text(self, frame=None):
            if self.mode == "shop":
                return text
            return ("竞秘成功 | 获得道具 6/6 | 可能获得 30000 | 消耗：30 | "
                    "退出 | 重新挑战 | 领取奖励")

        def texts(self, frame=None):
            if self.mode == "shop":
                return [("下一回合", 0.99, (0, 0, 4, 2))]
            return []

        def move(self, *a):
            pass

        def click(self, x, y, *a, **k):
            self.clicks.append((x, y))
            if self.mode == "shop":
                self.mode = "result"

    class FakeVine(vine_mod.VineAuto):
        def __init__(self, live):
            self.L = live
            self.g = type("G", (), {"is_foreground": lambda self: True,
                                    "focus": lambda self: None})()
            self.shop_seen = 0
            self.log = lambda *a, **k: None

        def do_shop(self, frame=None, *a, **k):
            self.shop_seen += 1
            return {"bought": []}

    live = FakeL()
    v = FakeVine(live)
    with mock.patch.object(vine_mod.time, "sleep", lambda _s: None):
        res = v.play(max_steps=20, time_limit=10)
    check(res.get("stop") == "result", "含回合开始的商店能继续到结算", res)
    check(v.shop_seen == 1, "商店处理被调用", v.shop_seen)
    check((760, 200) not in live.clicks,
          "不会把商店描述当回合开始而狂点空白", live.clicks)
    check((2, 1) in live.clicks, "商店点下一回合", live.clicks)
    print("PASS 商店描述含回合开始时不再卡死")


def check_final_prompt_regression():
    """回归：12 回合后的「红藤尽头」提示页必须先点结算，不能当普通结算狂点空白。"""
    final_text = ("竞秘成功 | 回合12/12 | [秘密线索]获得 10 | 胜利奖励 3 | "
                  "剩余出牌次数 2 | 额外线索 5 | 结算 | 红藤尽头")

    class FakeL:
        def __init__(self):
            self.mode = "final"
            self.clicks = []

        def frame(self):
            return object()

        def text(self, frame=None):
            if self.mode == "final":
                return final_text
            return ("竞秘成功 | 获得道具 8/8 | 可能获得 40000 | 消耗：40 | "
                    "跳过并退出 | 重新挑战 | 领取奖励")

        def texts(self, frame=None):
            if self.mode == "final":
                return [("结算", 0.99, (600, 700, 120, 40))]
            return []

        def move(self, *a):
            pass

        def click(self, x, y, *a, **k):
            self.clicks.append((x, y))
            if self.mode == "final":
                self.mode = "result"

    class FakeVine(vine_mod.VineAuto):
        def __init__(self, live):
            self.L = live
            self.g = type("G", (), {"is_foreground": lambda self: True,
                                    "focus": lambda self: None})()
            self.log = lambda *a, **k: None

    live = FakeL()
    v = FakeVine(live)
    with mock.patch.object(vine_mod.time, "sleep", lambda _s: None):
        res = v.play(max_steps=20, time_limit=10)
    check(res.get("stop") == "result", "红藤尽头点结算后进入结算页", res)
    check(live.clicks == [(660, 720)], "只点红藤尽头页的结算按钮", live.clicks)
    check((760, 790) not in live.clicks, "不对红藤尽头页狂点空白", live.clicks)
    print("PASS 红藤尽头页优先结算不再空转")


def check_tutorial_regression():
    """回归：新机制教学页正文提到“桌边服务”时，应点确定而不是误判商店。"""
    text = ("红藤秘弈-内幕交换 | 随着难度的增加，可以前往内幕交换，消耗古董币解锁更强力的"
            "知情者来助力对局 | 解锁后的知情者将有概率在桌边服务中被收买 | 确定 | UID:3600433690")
    check(not is_shop_screen(text), "含桌边服务的教学页不误判商店", text)

    class FakeL:
        def __init__(self):
            self.mode = "tutorial"
            self.clicks = []

        def frame(self):
            return object()

        def text(self, frame=None):
            if self.mode == "tutorial":
                return text
            return ("竞秘成功 | 获得道具 8/8 | 可能获得 40000 | 消耗：40 | "
                    "跳过并退出 | 重新挑战 | 领取奖励")

        def texts(self, frame=None):
            if self.mode == "tutorial":
                return [("确定", 0.99, (700, 750, 120, 40))]
            return []

        def move(self, *a):
            pass

        def click(self, x, y, *a, **k):
            self.clicks.append((x, y))
            if self.mode == "tutorial":
                self.mode = "result"

    class FakeVine(vine_mod.VineAuto):
        def __init__(self, live):
            self.L = live
            self.g = type("G", (), {"is_foreground": lambda self: True,
                                    "focus": lambda self: None})()
            self.log = lambda *a, **k: None

        def do_shop(self, *a, **k):
            raise AssertionError("教学页被误判为商店")

    live = FakeL()
    v = FakeVine(live)
    with mock.patch.object(vine_mod.time, "sleep", lambda _s: None):
        res = v.play(max_steps=20, time_limit=10)
    check(res.get("stop") == "result", "教学页点确定后进入后续流程", res)
    check(live.clicks == [(760, 770)], "只点教学页的确定按钮", live.clicks)
    print("PASS 内幕交换教学页不再误判商店并能点确定")


def check(cond, name, detail=""):
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"  -> {detail}" if not cond and detail else ""))
    if not cond:
        raise AssertionError(name)


def main():
    # 牌型
    cases = [
        (["AS", "KS", "QS", "JS", "TS"], "族中秘闻"),
        (["AS", "AH", "AD", "AC", "2S"], "四家族"),
        (["AS", "AH", "AD", "2S", "2H"], "三二互证"),
        (["AS", "2S", "3S", "4S", "6S"], "同族"),
        (["2S", "3H", "4D", "5C", "6S"], "连环"),
        (["AS", "AH", "AD", "2S", "3H"], "三方"),
        (["AS", "AH", "2S", "2H", "3D"], "双发"),
        (["AS", "AH", "2S", "3H", "4D"], "成对"),
        (["AS", "2H", "3S", "4H", "6D"], "散证"),
    ]
    for cards, want in cases:
        kind, val, counted = score5(cards)
        check(kind == want, f"牌型 {want}", kind)

    # 决策：成手成牌够高就打，散牌不够就弃
    hand = ("AR", "KR", "JR", "TR", "QR", "4Y", "3Y", "2B")
    act, chosen, why = choose_action(hand, 4, 4, 150)
    check(act == "play" and all(0 <= i < len(hand) for i in chosen), "高顺/同族够分就打", (act, chosen, why))
    bad = ("2R", "4G", "6B", "8Y", "9R", "JB", "QY", "3G")
    act2, chosen2, why2 = choose_action(bad, 4, 4, 2000)
    check(act2 == "discard" and 1 <= len(chosen2) <= 5, "散牌低于门槛就弃牌", (act2, chosen2, why2))
    act3, chosen3, why3 = choose_action(bad, 0, 1, 2000)
    check(act3 == "play" and 1 <= len(chosen3) <= 5, "没弃牌次数就出牌", (act3, chosen3, why3))
    # 配额策略：后期小牌不急着出（还有弃牌次数就弃牌找大牌）
    small = ("2R", "2G", "5B", "7Y", "9R", "JB", "QY", "3G")
    act4, chosen4, why4 = choose_action(small, 4, 4, 4500)
    check(act4 == "discard", "后期低于配额先弃牌", (act4, chosen4, why4))
    check("达配额" in choose_action(hand, 4, 4, 150, values=None)[2],
          "早期够配额直接出牌")
    # 商店升级后的估值应更高
    leveled = dict(__import__("tasks.vine", fromlist=["VALUES"]).VALUES)
    leveled["同族"] = (50 + 15, 6 + 3)
    base_val = score5(["AS", "2S", "3S", "4S", "6S"])[1]
    up_val = score5(["AS", "2S", "3S", "4S", "6S"], values=leveled)[1]
    check(up_val > base_val, "商店升级影响估值", (base_val, up_val))

    # 知情者计分（小丑牌式加算/乘算）：不买知情者时的基础分数必须保持不变
    flush = ["AS", "2S", "3S", "4S", "6S"]
    base_kind, base_val, base_counted = score5(flush)
    check(base_kind == "同族" and base_val == 76 * 6, "同族基础分 456", (base_kind, base_val))
    kind, val, _ = score5(flush, informants=["储君之冠"])
    check(kind == "同族" and val == (76 + 15) * (6 + 10), "储君之冠 每张+3传闻+2可信度", val)
    kind, val, _ = score5(flush, informants=["同乐之冠"])
    check(val == 76 * 16, "同乐之冠 同族+10可信度", val)
    kind, val, _ = score5(flush, informants=["互斥集"])
    check(val == (76 + 60) * 6, "互斥集 徽记全不同+60传闻", val)
    kind, val, _ = score5(flush, informants=["公信之冠"])
    check(val == 76 * (6 + 18), "公信之冠 九种牌型等级和×2", val)
    # 双射之冠：成对包含，使用当前永久累积值
    pair = ["AS", "AH", "2C", "3D", "4S"]
    b_kind, b_val, _ = score5(pair)
    s_kind, s_val, _ = score5(pair, informants=["双射之冠"],
                              informant_values={"双射之冠": 16})
    check(b_kind == "成对" and s_val > b_val, "双射之冠 当前可信度叠加", (b_val, s_val))
    k2, v2, _ = score5(pair, informants=["二进之冠"])
    check(v2 == (30 + 11 + 11) * (2 + 15), "二进之冠 恰好2张计分+15可信度", v2)
    # 计划购买：优先知情者；线索不足/槽满时不买
    offers = [
        {"slot": "TL", "kind": "三方", "price": 3, "point": (1, 1), "title": "三花拉格"},
        {"slot": "TR", "kind": None, "informant": "首秀", "price": 5,
         "point": (2, 2), "title": "首秀"},
    ]
    actions = plan_shop_actions(offers, 10, focus="同族")
    check([a[1].get("slot") for a in actions] == ["TR", "TL"],
          "商店优先买知情者，随后买可用牌型升级", actions)
    actions = plan_shop_actions(offers, 3, focus="三方")
    check([a[1].get("slot") for a in actions] == ["TL"], "线索不足时跳过昂贵知情者", actions)
    actions = plan_shop_actions(offers, 99, focus="同族", owned=5)
    check(all(a[0] != "informant" for a in actions),
          "知情者槽满后不再购买知情者", actions)
    scatters = [{"slot": "BR", "kind": "散证", "price": 3, "point": (3, 3),
                 "title": "孤独拉格"}]
    check(plan_shop_actions(scatters, 99) == [], "散证升级不自动购买")
    check(plan_shop_actions([{"slot": "TL", "kind": "成对", "price": 3,
                              "point": (1, 1), "title": "琥珀拉格"}], 5),
          "成对升级可购买（不再被 focus 一刀切排除）")
    check(set(INFORMANT_DEFS) >= {"首秀", "储君之冠", "同乐之冠", "二进之冠",
                                  "稳定结构"}, "知情者图鉴")

    # OCR 解析
    check(parse_counts("弃牌(4) | 出牌（3)") == (4, 3), "弃牌/出牌次数解析", parse_counts("弃牌(4) | 出牌（3)"))
    check(parse_needed("我方：540 | 对方：1500") == 960, "我方/对方分数解析", parse_needed("我方：540 | 对方：1500"))
    # 商店知情者描述里可能含“弃牌/出牌”，不能当手牌画面
    shop_text = ("63 | 知情者1/5 | 桌边服务 | 默契之冠 | 穷途之冠 | "
                 "剩余弃牌次数大于等于2时 | 购买 | 同心拉格 | 下一回合")
    check(not is_hand_buttons(shop_text), "商店描述含弃牌时不误判手牌")
    check(is_hand_buttons("回合 3/8 | 弃牌(4) | 出牌(3) | 我方 0 对方 1500"), "牌桌按钮仍识别")
    check(not is_hand_buttons("剩余出牌次数 | 领取奖励"), "结算页不误判手牌")

    # 连续对局状态机（离线假页面）
    check_loop_offline()
    check_shop_description_regression()
    check_final_prompt_regression()
    check_tutorial_regression()

    # 手牌识别（需要实机截图；不存在则跳过）
    shot = os.path.join(ROOT, "shots", "redvine_board_0.png")

    class Dummy:
        g = None

    if os.path.exists(shot):
        import cv2
        v = VineAuto(Dummy(), log=print)
        im = cv2.imread(shot)
        h = v.read_hand(im)
        want = ("AR", "KR", "KG", "9R", "5G", "3Y", "3B", "2B")
        check(h is not None and h["cards"] == want and h["raised"] == (),
              "实机截图手牌识别", h and h["cards"])
    else:
        print("  SKIP  实机截图不存在，跳过读牌")
    print("ALL VINE OFFLINE TESTS OK")


if __name__ == "__main__":
    main()
