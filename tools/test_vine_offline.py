"""红藤秘弈离线测试：牌型估值、决策、OCR 行解析、手牌识别（实机截图）。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tasks.vine import (  # noqa: E402
    INFORMANT_DEFS, VineAuto, choose_action, is_hand_buttons, parse_counts,
    parse_needed, plan_shop_actions, score5)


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
