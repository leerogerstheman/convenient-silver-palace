"""红藤秘弈离线测试：牌型估值、决策、OCR 行解析、手牌识别（实机截图）。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tasks.vine import (  # noqa: E402
    VineAuto, choose_action, parse_counts, parse_needed, score5)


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

    # OCR 解析
    check(parse_counts("弃牌(4) | 出牌（3)") == (4, 3), "弃牌/出牌次数解析", parse_counts("弃牌(4) | 出牌（3)"))
    check(parse_needed("我方：540 | 对方：1500") == 960, "我方/对方分数解析", parse_needed("我方：540 | 对方：1500"))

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
