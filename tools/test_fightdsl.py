"""自动战斗 DSL 与 HUD 解析的离线自测（不需要游戏开着）。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sc import fightdsl
from tasks.autofight import AutoFight, parse_hud, target_defeated


def main():
    txt = """
    # comment
    默认  attack(0.3), attack(0.3), e, wait(0.1), q, check
    侦探  charge(0.5), e(hold), shift, dash(0.2), switch(2), key(f), click, ready, w(0.4), s(0.4), a(0.2), d(0.2)
    """
    scripts = fightdsl.parse_text(txt)
    assert set(scripts) == {"默认", "侦探"}, scripts.keys()
    assert [s.name for s in scripts["默认"]] == ["attack", "attack", "e", "wait", "q", "check"]
    assert scripts["默认"][0].seconds() == 0.3
    assert scripts["侦探"][0].seconds() == 0.5
    assert scripts["侦探"][1].arg == "hold"
    assert fightdsl.steps_for(scripts, "陌生人") == scripts["默认"]
    assert fightdsl.steps_for(scripts, "侦探") == scripts["侦探"]
    # 加载正式策略文件
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "fight_strategy.txt")
    real = fightdsl.load(p)
    assert "默认" in real and real["默认"], real
    print("strategy steps:", len(real["默认"]), [s.name for s in real["默认"]])

    # HUD 解析
    h1 = parse_hud("击败所有敌人 3/4 02:33:82 化解 闪避")
    assert h1["in_combat"] and h1["counter"] == 3 and h1["total"] == 4 and h1["timer"], h1
    h2 = parse_hud("历练成功 获得 符瓶x1")
    assert h2["finished"], h2
    h3 = parse_hud("领取奖励 F")
    assert h3["claim_prompt"], h3
    h4 = parse_hud("抓取 观察 召唤马匹 功能轮盘")
    assert not h4["in_combat"] and not h4["finished"], h4
    h5 = parse_hud("击败所有敌人 10/10")
    assert target_defeated(h5) and not target_defeated(h1), (h5, h1)

    # 引擎：用假 OCR 文本 + dry 模式跑
    class G:
        def __init__(self):
            self.presses = []
        def click(self, *a, **k):
            pass
        def press(self, k):
            self.presses.append(("press", k))
        def key_down(self, k):
            self.presses.append(("down", k))
        def key_up(self, k):
            self.presses.append(("up", k))

    g = G()
    texts = iter(["击败所有敌人 1/4 01:20:00", "击败所有敌人 2/4 01:18:00", "历练成功 获得 符瓶x1"])
    af = AutoFight(g, log=lambda m: None, text_reader=lambda: next(texts, "历练成功"))
    res = af.run(max_seconds=10, dry=False)
    assert res == "finished", res
    assert ("press", "f") in g.presses, g.presses

    # not_combat 分支
    af2 = AutoFight(g, log=lambda m: None, text_reader=lambda: "抓取 观察 召唤马匹")
    res2 = af2.run(max_seconds=5, dry=False)
    assert res2 == "not_combat", res2

    # 历练目标数已满：finish_on_done=True 时立刻结束，不等 12s 无战斗特征空窗
    af3 = AutoFight(g, log=lambda m: None, text_reader=lambda: "击败所有敌人 10/10")
    res3 = af3.run(max_seconds=10, dry=True, finish_on_done=True)
    assert res3 == "finished", res3
    print("ALL OK")


if __name__ == "__main__":
    main()
