"""P0 离线测试：不碰游戏、不发真实输入、不注册全局热键。

覆盖：
  * 停止开关 + w32 输入闸门（新输入抛 StopRequested，松开键不拦）
  * game_settings.row_value 解析（用实机日志同样的 OCR token）
  * 历练选阶：面板没有所选阶数时返回 no_stage、按 ESC、绝不降级点一阶
  * 历练领奖：x60 选 60 档；找不到所选档时 ESC 取消（不默认领奖）
  * 历练寻路：快速移动落地后 W 小步 + OCR 找提示优先，沙漏模板仅回退；战后重新传送领奖
  * GUI 新控件存在 + 选项数据正确（off-screen 构建，不显示/不跑事件循环）
"""
from __future__ import annotations

import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SP_GUI_TEST"] = "1"
os.environ["SP_NO_HOTKEY"] = "1"
os.environ.pop("SP_UI_LANG", None)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

# This file used to leave config.PATH at the developer's real config.json.
# The selected stage then depended on whatever the live GUI had last set
# (the developer's config used "auto"), so a clean checkout could fail the
# P0 gate.  Always build the test window from an isolated empty config.
from sc import config  # noqa: E402

_TMP = tempfile.TemporaryDirectory(prefix="csp_p0_offline_")
config.PATH = os.path.join(_TMP.name, "config.json")

FAILS = []


def check(cond, msg, detail=""):
    print(("  PASS " if cond else "  FAIL ") + msg + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        FAILS.append(msg)


def test_stop_gate():
    print("[1] stop gate / w32")
    from sc import stop, w32
    orig = w32._send_inputs
    sent = []
    w32._send_inputs = lambda inputs: sent.append(len(inputs))
    try:
        stop.clear()
        stop.request("unit-test")
        raised = []
        for fn in (lambda: w32.move_mouse(10, 10), lambda: w32.click(10, 10),
                   lambda: w32.key_down("w"), lambda: w32.mouse_down("left"),
                   lambda: w32.scroll(10, 10, 1), lambda: w32.press("f"),
                   lambda: w32.drag(0, 0, 20, 20)):
            try:
                fn()
                raised.append(False)
            except stop.StopRequested:
                raised.append(True)
        check(all(raised), "停止后新输入全部被拦截", raised)
        check(sent == [], "被拦截时没有实际发送输入", sent)
        # 松开键不拦（清理逻辑需要）
        w32.key_up("w")
        w32.mouse_up("left")
        check(len(sent) == 2, "停止后 key_up/mouse_up 仍可松键", sent)
    finally:
        w32._send_inputs = orig
        stop.clear()


def test_parse():
    print("[2] game_settings parsing")
    from tasks.game_settings import (row_value, looks_combat, is_world, is_menu,
                                     settings_from_text)
    entries = [
        # 实机里这句说明文字也会包含「操作模式」，不能把它的 y 当行坐标
        ("并显示本次攻击的应对提示。操作模式可在后续游戏中随时切换。", 1.0, (507, 201, 433, 21)),
        ("操作模式", 0.99, (500, 300, 80, 20)),
        ("简化模式", 0.99, (1300, 300, 90, 20)),
        ("辅助化解", 0.99, (500, 340, 80, 20)),
        ("B", 0.99, (1250, 340, 20, 20)),
        ("关", 0.99, (1300, 340, 20, 20)),
        ("自动释放切人", 0.99, (500, 700, 120, 20)),
        ("开", 0.99, (1300, 700, 20, 20)),
    ]
    v, c = row_value(entries, "操作模式")
    check(v == "简化模式", "操作模式 读到 简化模式", (v, c))
    v2, c2 = row_value(entries, "辅助化解")
    check(v2 == "关" and c2 is not None, "辅助化解 读到 关 + 点击坐标", (v2, c2))
    v3, _ = row_value(entries, "自动释放切人")
    check(v3 == "开", "自动释放切人 读到 开", v3)
    check(looks_combat("Esc | 02:27.33 | 击败所有敌人 0/10"), "战斗 HUD 识别")
    check(not looks_combat("召唤马匹 | 功能轮盘"), "世界画面不误判战斗")
    check(is_world("召唤马匹 功能轮盘") and is_menu("破幕 侦探行令 待办事项"), "世界/菜单判定")
    s = settings_from_text("操作模式 | 经典模式 | 辅助化解 | 关 | 辅助化解X") if False else \
        settings_from_text("操作模式 经典模式 辅助化解 关 进攻辅助 开 自动释放处决 关 "
                           "自动释放大招 开 自动释放切人 关")
    check(s["mode"] == "经典模式" and s["assists"]["辅助化解"] == "关"
          and s["assists"]["进攻辅助"] == "开" and s["assists"]["自动释放切人"] == "关",
          "整段文本状态解析", s)


class FakeG:
    def __init__(self):
        self.downs, self.ups, self.presses = [], [], []

    def focus(self):
        return True

    def key_down(self, k):
        self.downs.append(k)

    def key_up(self, k):
        self.ups.append(k)

    def press(self, k, *a, **kw):
        self.presses.append(k)


class FakeLive:
    def __init__(self, texts=None, entries=None, frame=None):
        self.g = FakeG()
        self._texts = list(texts or [])
        self._entries = list(entries or [])
        self._frame = frame
        self.last = ""
        self.clicks, self.text_clicks, self.presses = [], [], []
        self.frames = 0

    def text(self):
        if self._texts:
            self.last = self._texts.pop(0)
        return self.last

    def frame(self):
        self.frames += 1
        return self._frame

    def texts(self, *a, **kw):
        return list(self._entries)

    def click(self, x, y, button="left", settle=0.0):
        self.clicks.append((x, y, button))

    def click_text(self, word, region=None, button="left"):
        self.text_clicks.append(word)
        return True

    def press(self, key, delay=0.05):
        self.presses.append(key)


def test_no_stage_fallback():
    print("[3] training stage selection (visual unlock + auto + no fallback)")
    from tasks import training
    import numpy as np
    real_sleep = training.time.sleep
    training.time.sleep = lambda *_: None
    try:
        # 模拟选阶面板：一阶/三阶行亮（已解锁），其余暗（上锁）
        frame = np.zeros((870, 1538, 3), np.uint8)
        frame[100:155, 20:245] = 190
        frame[220:280, 20:245] = 190
        unlocked = training.detect_unlocked_stages(frame)
        check(unlocked == ["一阶", "三阶"], "亮度检测已解锁阶位 [一阶,三阶]", unlocked)
        # 二阶虽然 OCR 文本里有，但视觉是上锁 → stage_locked，不点任何阶位/进入
        panel = ("实战锻炼·三阶 | 实战锻炼·一阶 | 实战锻炼·二阶 | 48/240 | "
                 "进入历练")
        live = FakeLive(
            ["召唤马匹 开启历练 48/240"] + [panel] * 8,
            # 实机卡片布局：标题在上、同列的「前往」在卡片底部
            entries=[("实战锻炼", 1.0, (600, 500, 80, 24)),
                     ("前往", 1.0, (618, 556, 45, 26)),
                     ("资金筹集", 1.0, (900, 500, 80, 24)),
                     ("前往", 1.0, (918, 556, 45, 26)),
                     ("动机分析", 1.0, (1200, 500, 80, 24)),
                     ("前往", 1.0, (1218, 556, 45, 26))],
            frame=frame)
        waits = iter(["快速移动 | 前往", "召唤马匹", "召唤马匹", panel])
        logs = []
        tr = training.Trainer(live, log=lambda m: logs.append(str(m)))
        tr.goto_todo_lilian = lambda *a, **k: True
        tr.wait_until = lambda pred, timeout=10.0, interval=0.8: next(waits, panel)
        res = tr.enter_battle(kind="实战锻炼", stage="二阶")
        check(res == "stage_locked", "所选二阶上锁 → stage_locked（不进入）", res)
        check((640, 569, "left") in live.clicks,
              "按 OCR 配对点「实战锻炼」自己卡片下方的 前往（不是别的卡）", live.clicks)
        check(not any(c[:2] == training.STAGE_XY[s] for c in live.clicks
                      for s in ("一阶", "二阶", "三阶")),
              "上锁/未选定时没有点任何阶位行", live.clicks)
        check("进入历练" not in live.text_clicks, "没有点进入历练", live.text_clicks)
        check("esc" in live.presses, "按 ESC 退出选阶面板", live.presses)
        check(any("上锁" in x for x in logs), "日志说明所选阶位上锁", logs[-4:])

        # auto = 已解锁里最高 三阶；点击第三行并确认标题
        live2 = FakeLive(["实战锻炼·三阶 | 进入历练", "实战锻炼·三阶 | 进入历练"],
                         frame=frame, entries=[])
        tr2 = training.Trainer(live2, log=lambda m: logs.append(str(m)))
        chosen, err = tr2.choose_stage("实战锻炼", "auto")
        check(chosen == "三阶" and err == "", "auto 选最高已解锁三阶", (chosen, err))
        check(live2.clicks and live2.clicks[0][:2] == training.STAGE_XY["三阶"],
              "auto 点击的是三阶行坐标", live2.clicks)
        # 面板检测不到任何已解锁行 → no_stage（不盲点）
        live3 = FakeLive(["实战锻炼·一阶 | 进入历练"], frame=np.zeros((870, 1538, 3), np.uint8))
        tr3 = training.Trainer(live3, log=lambda m: logs.append(str(m)))
        chosen3, err3 = tr3.choose_stage("实战锻炼", "一阶")
        check(chosen3 is None and err3 == "no_stage" and not live3.clicks,
              "检测不到已解锁行 → no_stage 且不点击", (chosen3, err3, live3.clicks))

        # 实机多行卡片：自动配对必须排除标题上方的上一行按钮
        live4 = FakeLive([], entries=[
            ("前往", 1.0, (676, 358, 45, 28)),
            ("亡者的谕示", 1.0, (623, 416, 98, 24)),
            ("前往", 1.0, (676, 524, 45, 27)),
        ])
        tr4 = training.Trainer(live4, log=lambda m: logs.append(str(m)))
        clicked4 = tr4._click_dungeon_card("亡者的谕示")
        check(clicked4 and (698, 537, "left") in live4.clicks,
              "多行卡片点自己下方的 前往，不点上方的上一行按钮", live4.clicks)

        # 潜质探索第 3 行：按钮在首屏视口外 → 下滚后配对同列按钮
        class ScrollFakeLive(FakeLive):
            def __init__(self):
                super().__init__()
                self.scrolls = []
                self.views = [
                    [("腐化实验", 1.0, (643, 583, 77, 25)),
                     ("前往", 1.0, (676, 524, 45, 27))],
                    [("腐化实验", 1.0, (642, 521, 80, 27)),
                     ("前往", 1.0, (677, 628, 44, 28))],
                ]

            def texts(self, *a, **kw):
                return list(self.views[0])

            def scroll(self, x, y, notches):
                self.scrolls.append(notches)
                if notches < 0 and len(self.views) > 1:
                    self.views.pop(0)

        live5 = ScrollFakeLive()
        tr5 = training.Trainer(live5, log=lambda m: logs.append(str(m)))
        clicked5 = tr5._click_dungeon_card("腐化实验")
        check(clicked5 and -4 in live5.scrolls
              and any(c[:2] == (699, 642) for c in live5.clicks),
              "首屏按钮不可见时下滚列表再点同列 前往", (live5.scrolls, live5.clicks))

        # 行装整顿：横向卡片条，第二屏的副本要拖动后才能点到
        class DragFakeLive(FakeLive):
            def __init__(self):
                super().__init__()
                self.drags = []
                self.view = 0
                self.views = [
                    [("狼王的狩猎", 1.0, (444, 249, 98, 24)),
                     ("前往", 1.0, (519, 664, 42, 23))],
                    [("逃犯的计谋", 1.0, (1104, 249, 98, 24)),
                     ("前往", 1.0, (1182, 664, 42, 23))],
                ]

            def texts(self, *a, **kw):
                return list(self.views[self.view])

            def drag(self, x1, y1, x2, y2, duration=0.4):
                self.drags.append((x1, y1, x2, y2))
                if x2 < x1:
                    self.view = min(len(self.views) - 1, self.view + 1)
                else:
                    self.view = max(0, self.view - 1)

        live6 = DragFakeLive()
        tr6 = training.Trainer(live6, log=lambda m: logs.append(str(m)))
        clicked6 = tr6._click_dungeon_card("逃犯的计谋")
        check(clicked6 and (1203, 675, "left") in live6.clicks
              and any(d[2] < d[0] for d in live6.drags),
              "行装整顿横向拖动后点第二屏副本的 前往", (live6.drags, live6.clicks))
    finally:
        training.time.sleep = real_sleep


def test_claim_cost():
    print("[4] training claim cost 30/60")
    from tasks import training
    import sc.vision as vision
    real_sleep = training.time.sleep
    real_ocr = vision.Ocr
    training.time.sleep = lambda *_: None
    try:
        # --- 60：应点 60 那行，再点 领取奖励
        ocr_q = [
            [("消耗x30获取奖励", 0.9, (500, 500, 200, 30)),
             ("消耗x60获取2倍奖励", 0.9, (500, 560, 220, 30))],
            [("领取奖励", 0.9, (850, 600, 100, 40))],
        ]

        class FakeOcr:
            def read(self, img, min_score=0.3):
                return ocr_q.pop(0) if ocr_q else []

        vision.Ocr = FakeOcr
        panel = ("可消耗精力领取对应奖励 消耗x30获取奖励 消耗x60获取2倍奖励 放弃奖励 "
                 "领取奖励 | 精力 100/240")
        done = "历练成功 获得 1600 消耗：30 退出历练 再来一次"
        live = FakeLive([panel, done, "召唤马匹 功能轮盘"])
        logs = []
        tr = training.Trainer(live, log=lambda m: logs.append(str(m)))
        tr.wait_until = lambda pred, timeout=10.0, interval=0.8: live.last
        ok = tr.claim_reward(open_panel=True, cost=60)
        check(ok is True, "x60 领奖成功返回 True", (ok, logs[-4:]))
        check(live.clicks and live.clicks[0] == (610, 575, "left"),
              "x60 点的是「消耗x60获取2倍奖励」中心", live.clicks)
        check(any(c[:2] == (900, 620) for c in live.clicks), "随后点 领取奖励", live.clicks)
        check(any("x60" in x for x in logs), "日志记录选中了 x60 档", logs)

        # --- 60 但选项只有 30：必须 ESC 取消，不点领取
        ocr_q[:] = [[("消耗x30获取奖励", 0.9, (500, 500, 200, 30))]]
        live2 = FakeLive([panel])
        tr2 = training.Trainer(live2, log=lambda m: logs.append(str(m)))
        tr2.wait_until = lambda pred, timeout=10.0, interval=0.8: live2.last
        ok2 = tr2.claim_reward(open_panel=True, cost=60)
        check(ok2 is False, "找不到 60 档时返回 False", ok2)
        check(live2.clicks == [], "找不到 60 档时没有点任何领奖按钮", live2.clicks)
        check("esc" in live2.presses, "找不到 60 档时按 ESC 取消", live2.presses)

        # --- 30 仍按 30 那行
        ocr_q[:] = [
            [("消耗x30获取奖励", 0.9, (500, 500, 200, 30)),
             ("消耗x60获取2倍奖励", 0.9, (500, 560, 220, 30))],
            [("领取奖励", 0.9, (850, 600, 100, 40))],
        ]
        live3 = FakeLive([panel, done, "召唤马匹 功能轮盘"])
        tr3 = training.Trainer(live3, log=lambda m: logs.append(str(m)))
        tr3.wait_until = lambda pred, timeout=10.0, interval=0.8: live3.last
        ok3 = tr3.claim_reward(open_panel=True, cost=30)
        check(ok3 is True and live3.clicks and live3.clicks[0] == (600, 515, "left"),
              "x30 点的是 30 那行", (ok3, live3.clicks))
    finally:
        training.time.sleep = real_sleep
        vision.Ocr = real_ocr


def test_hourglass_and_walk_approach():
    print("[4b] hourglass fallback + W-step primary approach")
    import cv2
    import numpy as np
    from tasks import training
    # 沙漏模板匹配：把 far 模板贴到纯色画面已知位置，应该能找回中心附近
    tpl = cv2.imread(training.HOURGLASS_TEMPLATE_DIR + r"\hourglass_far.png")
    check(tpl is not None, "hourglass_far.png 模板可读")
    frame = np.full((870, 1538, 3), 28, np.uint8)
    fw, fh = int(tpl.shape[1] * 0.9), int(tpl.shape[0] * 0.9)
    tt = cv2.resize(tpl, (fw, fh), interpolation=cv2.INTER_AREA)
    px, py = 640, 350
    frame[py:py + fh, px:px + fw] = tt
    hit = training.find_hourglass(frame)
    ecx, ecy = px + fw // 2, py + fh // 2
    check(hit is not None and abs(hit["cx"] - ecx) <= 28 and abs(hit["cy"] - ecy) <= 28,
          "沙漏模板定位到贴入位置附近", hit if hit else None)
    check(training.find_hourglass(np.zeros((870, 1538, 3), np.uint8)) is None,
          "空白画面不误判为沙漏")
    check(training.camera_turn_counts(120) > 0 and training.camera_turn_counts(-120) < 0
          and training.camera_turn_counts(99999) == 3200,
          "视角偏差 → 鼠标 counts 方向/限幅", (training.camera_turn_counts(120),
                                      training.camera_turn_counts(-120)))

    real_sleep = training.time.sleep
    training.time.sleep = lambda *_: None
    try:
        panel = "动机分析 | 110/240 | 进入历练 | 消耗：30"
        claim_panel = ("可消耗精力领取对应奖励 | 消耗x30获取奖励 | 消耗x60获取2倍奖励 | "
                       "放弃奖励 | 领取奖励")
        # W 小步 + OCR 看到提示 → 按 F；不触发模板兜底
        live = FakeLive(["落地没有提示", "落地 开启历练", panel])
        logs = []
        tr = training.Trainer(live, log=lambda m: logs.append(str(m)))
        fallback = []
        tr.approach_hourglass_and_press_f = lambda *a, **k: (
            fallback.append(1) or claim_panel)
        got = tr._open_hourglass_panel(initial_text="落地 | 召唤马匹")
        check("进入历练" in got, "小步 W 到提示后按 F 打开选阶面板", got)
        check(live.g.downs == ["w", "w", "f"] and live.g.ups == ["w", "w", "f"],
              "按 2 次 W 小步后看到提示，只按 1 次 F", (live.g.downs, live.g.ups))
        check(not fallback, "W 成功时没有触发沙漏模板兜底", fallback)
        check(any("小步 W ×2" in x for x in logs),
              "日志写明前进了几次 W 小步", logs)

        # 出发时已经在面板里：不按 W，不按 F，也不回退
        live2 = FakeLive([])
        tr2 = training.Trainer(live2, log=lambda m: None)
        got2 = tr2._open_hourglass_panel(initial_text=panel)
        check(got2 == panel and not live2.g.downs and not live2.g.presses,
              "面板已打开时不再走位/按键", (got2, live2.g.downs, live2.g.presses))

        # W 走满仍无提示 → 才回退旧的模板接近
        tr3 = training.Trainer(FakeLive([]), log=lambda m: None)
        fallback3 = []
        tr3.walk_to_hourglass_panel = lambda initial_text=None: "落地没有提示"
        tr3.approach_hourglass_and_press_f = lambda budget=2.5: (
            fallback3.append(budget) or claim_panel)
        got3 = tr3._open_hourglass_panel()
        check(got3 == claim_panel and fallback3 == [2.5],
              "W 小步未打开面板时才回退模板", (got3, fallback3))
    finally:
        training.time.sleep = real_sleep


def test_claim_only_failure_is_reported():
    print("[4b2] claim-only failure is not reported as claimed")
    from tasks import training
    real_sleep = training.time.sleep
    training.time.sleep = lambda *_: None
    try:
        claim_panel = ("可消耗精力领取对应奖励 | 消耗x30获取奖励 | 消耗x60获取2倍奖励 | "
                       "放弃奖励 | 领取奖励")
        live = FakeLive(["落地 领取奖励"], entries=[])
        tr = training.Trainer(live, log=lambda m: None)
        tr.goto_todo_lilian = lambda *a, **k: True
        tr._click_dungeon_card = lambda *a, **k: True
        waits = iter(["快速移动 | 前往", "召唤马匹", "召唤马匹", claim_panel])
        tr.wait_until = lambda pred, timeout=10.0, interval=0.8: next(waits, claim_panel)
        calls = []
        tr.claim_reward = lambda **k: (calls.append(k) or False)
        res = tr.enter_battle(kind="动机分析", stage="auto", claim_only=True, cost=60,
                              category="日常筹备")
        check(res == "claim_failed" and calls and calls[0].get("open_panel") is True,
              "领奖面板打开但领取失败 → claim_failed，不误报 claimed", (res, calls))
    finally:
        training.time.sleep = real_sleep


def test_after_battle_reenter_claim():
    print("[4c] after-battle claim goes through menu re-entry")
    from tasks import training
    real_sleep = training.time.sleep
    training.time.sleep = lambda *_: None
    try:
        calls = []
        live = FakeLive(["召唤马匹 精力 120/240", "召唤马匹 精力 120/240"])
        logs = []
        tr = training.Trainer(live, log=lambda m: logs.append(str(m)))

        def fake_enter_battle(**kw):
            calls.append(dict(kw))
            return "claimed" if kw.get("claim_only") else "battle"

        tr.enter_battle = fake_enter_battle
        tr.fight = lambda *a, **k: "finished"
        tr.settle_observe = lambda *a, **k: None
        tr.leave_battle_to_world = lambda *a, **k: True
        tr.claim_after_battle = lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("in-place claim should not run"))
        res = tr.run(kind="动机分析", stage="auto", runs=1, cost=60, simple_mode=True)
        first_ok = (len(calls) >= 1 and calls[0].get("kind") == "动机分析"
                    and not calls[0].get("claim_only"))
        check(len(calls) == 2 and first_ok, "先正常进入战斗", calls)
        check(calls[-1].get("claim_only") is True and calls[-1].get("cost") == 60,
              "战后用 claim_only 重新进同一副本领奖", calls)
        check(res.get("results") == ["finished", "claim:claimed"],
              "战斗 + 赛后传送领奖结果正常", res)
        check(not any("沙漏兜底" in x or "回退" in x for x in logs),
              "不再执行原地找沙漏/模板兜底流程", logs)
    finally:
        training.time.sleep = real_sleep


def test_two_round_loop_and_stamina_guard():
    print("[4c2] two-round loop + stamina guard (offline, live 2-round still pending)")
    from tasks import training
    real_sleep = training.time.sleep
    training.time.sleep = lambda *_: None
    try:
        calls = []
        live = FakeLive(["召唤马匹 精力 120/240"] * 4)
        tr = training.Trainer(live, log=lambda m: None)

        def fake_enter_battle(**kw):
            calls.append(dict(kw))
            return "claimed" if kw.get("claim_only") else "battle"

        tr.enter_battle = fake_enter_battle
        tr.fight = lambda *a, **k: "finished"
        tr.settle_observe = lambda *a, **k: None
        tr.leave_battle_to_world = lambda *a, **k: True
        res = tr.run(kind="动机分析", stage="auto", runs=2, cost=60, simple_mode=True)
        check(len(calls) == 4 and [bool(c.get("claim_only")) for c in calls] ==
              [False, True, False, True],
              "2 轮各进入一次 + 战后再进入领奖一次", calls)
        check(res.get("results") == ["finished", "claim:claimed",
                                     "finished", "claim:claimed"],
              "2 轮结果按轮记录", res.get("results"))
        check(res.get("claimed_costs") == [60, 60] and res.get("planned_cost") == 120,
              "2 轮领奖成本记录为 [60, 60] / 计划 120",
              (res.get("claimed_costs"), res.get("planned_cost")))

        # 当前 37 精力 < 60：多轮必须直接停，不能误进第一轮
        entered = []
        live2 = FakeLive(["召唤马匹 精力 37/240"])
        tr2 = training.Trainer(live2, log=lambda m: None)
        tr2.enter_battle = lambda **k: (entered.append(k) or "battle")
        res2 = tr2.run(kind="动机分析", stage="auto", runs=2, cost=60, simple_mode=True)
        check(not entered and res2.get("results") == [],
              "精力 37<60 时直接停止，不进入任何一轮", (entered, res2.get("results")))
    finally:
        training.time.sleep = real_sleep


def test_daily_wait_helper():
    print("[4e] daily page wait returns as soon as marker appears")
    from tasks import daily
    from sc.actions import TextHit

    class FakeActions:
        def __init__(self, seq):
            self.seq = list(seq)
            self.calls = 0

        def texts(self):
            self.calls += 1
            txt = self.seq.pop(0) if self.seq else "稳定页"
            return [TextHit(txt, 1.0, (0, 0, 1, 1))]

    real_sleep = daily.time.sleep
    daily.time.sleep = lambda *_: None
    try:
        cur = FakeActions(["城中大事 | 加载中", "十四日推演 | 待领取", "不应读到"])
        got = daily.wait_text_any(cur, ("十四日推演",), timeout=5.0)
        check("十四日推演" in got and cur.calls == 2,
              "轮询到页面标记就返回，不再固定等满", (got, cur.calls))
    finally:
        daily.time.sleep = real_sleep


def test_default_no_settings_adjust():
    print("[4d] training default keeps current game combat settings")
    from tasks import training
    import tasks.game_settings as gs
    real_sleep = training.time.sleep
    training.time.sleep = lambda *_: None
    calls = []
    orig = gs.ensure_simple_mode
    gs.ensure_simple_mode = lambda *a, **k: (calls.append((a, k)) or {"ok": True, "summary": "simplified"})
    try:
        live = FakeLive(["召唤马匹 精力 120/240"])
        tr = training.Trainer(live, log=lambda m: None)
        tr.enter_battle = lambda **k: "stage_locked"
        logs = []
        tr.log = lambda *a: logs.append(" ".join(str(x) for x in a))
        res = tr.run(kind="实战锻炼", stage="一阶", runs=1, dry=False, simple_mode=True)
        check(not calls and not res.get("mode"),
              "ensure_settings 默认 False → 不调用 ensure_simple_mode", (calls, res))
        check(any("默认不调整" in x for x in logs), "日志明确写了默认不调整战斗设置", logs[:3])
        tr2 = training.Trainer(FakeLive(["召唤马匹 精力 120/240"]), log=lambda m: None)
        tr2.enter_battle = lambda **k: "stage_locked"
        res2 = tr2.run(kind="实战锻炼", stage="一阶", runs=1, dry=False,
                       simple_mode=True, ensure_settings=True)
        check(len(calls) == 1 and res2.get("mode", {}).get("ok") is True,
              "显式 ensure_settings=True → 才调用简化模式自检", (calls, res2))
    finally:
        training.time.sleep = real_sleep
        gs.ensure_simple_mode = orig


def test_shots_policy():
    print("[6] screenshot retention policy A")
    import tempfile
    import shutil
    import time as _time
    from sc import shots_cleanup as scn
    import sc.game as sgame
    import numpy as np
    import cv2
    now = 1_800_000_000.0
    old = now - 9 * 86400
    tmp = tempfile.mkdtemp(prefix="sp_shots_")
    try:
        for sub in ("af_frames", "combat_mon", "gacha_dbg", "unknown_dir"):
            os.makedirs(os.path.join(tmp, sub), exist_ok=True)
        files = {
            "daily_old.png": old, "daily_new.png": now, "ui_old.png": old,
            "my_vacation.png": old, "exp0_old.png": old, "shot_old.png": old,
            "misc_old.png": old, "misc_keep.png": old,
            "af_frames/af_0001.png": old, "af_frames/keep.txt": old,
            "combat_mon/live.jpg": old, "gacha_dbg/固定剧目_1.png": old,
            "unknown_dir/foo.png": old, "protected_doc.png": old,
        }
        for rel, ts in files.items():
            p = os.path.join(tmp, rel)
            with open(p, "w", encoding="utf-8") as fh:
                fh.write("x" * 100)
            os.utime(p, (ts, ts))
        with open(os.path.join(tmp, scn.MANIFEST_FILE), "w", encoding="utf-8") as fh:
            fh.write('{"version":1,"files":["misc_old.png","ui_old.png"]}')
        res = scn.cleanup_old_shots(shots_dir=tmp, keep_days=7, now=now, dry=False)
        removed = set(res["removed"])
        expect_removed = {"daily_old.png", "exp0_old.png", "shot_old.png", "misc_old.png",
                          "af_frames/af_0001.png", "combat_mon/live.jpg",
                          "gacha_dbg/固定剧目_1.png"}
        check(removed == expect_removed, "只删过期程序图（含清单内/批次目录）",
              sorted(removed ^ expect_removed))
        for keep in ("daily_new.png", "ui_old.png", "my_vacation.png", "af_frames/keep.txt",
                     "unknown_dir/foo.png", "misc_keep.png", "protected_doc.png"):
            check(os.path.exists(os.path.join(tmp, keep)), "保留 " + keep)
        check(not res["dry"], "非干跑")
        # JPG 小图保存
        real = sgame.SHOT_DIR
        sgame.SHOT_DIR = tmp
        try:
            g = object.__new__(sgame.Game)
            frame = np.zeros((870, 1538, 3), np.uint8)
            pj = g.save("small_test", frame=frame, jpeg=True, scale=0.5, quality=80)
            check(pj.endswith("small_test.jpg") and os.path.exists(pj), "JPG 小图落盘", pj)
            im = cv2.imread(pj)
            check(im is not None and im.shape[:2] == (435, 769), "JPG 为 0.75→0.5 缩放尺寸",
                  None if im is None else im.shape)
            pp = g.save("png_test", frame=frame)
            check(pp.endswith("png_test.png") and os.path.exists(pp), "默认 PNG 行为不变", pp)
        finally:
            sgame.SHOT_DIR = real
        # auto_cleanup 关闭时不删
        res2 = scn.auto_cleanup(shots_dir=tmp, cfg={"shots": {"auto_cleanup": False}},
                                force=False, save_log=False)
        check(res2.get("skip") is True, "auto_cleanup 关闭时跳过")
        # 隐私遮挡：左下角 UID 条带变黑，其余像素不变
        im = np.full((870, 1538, 3), 200, np.uint8)
        masked = scn.mask_uid(im)
        check(int(masked[850, 100].max()) == 0 and int(masked[800, 100].max()) == 200,
              "mask_uid 只遮左下角条带", (masked[850, 100], masked[800, 100]))
        small = scn.mask_uid(np.full((435, 769, 3), 200, np.uint8))
        check(int(small[425, 50].max()) == 0 and int(small[400, 50].max()) == 200,
              "mask_uid 按比例作用于 0.5x 网格")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_gui():
    print("[5] GUI controls (offscreen, no event loop)")
    from sc import i18n
    i18n.set_language("zh")
    from PySide6.QtWidgets import QApplication
    from gui.qt_app import MainWindow
    app = QApplication.instance() or QApplication(sys.argv)
    w = MainWindow()
    w.ensure_game = lambda: None
    try:
        for t in (w.t_status, w.t_preview, w.t_sched, w.t_logs):
            t.stop()
        check(os.path.abspath(config.PATH).startswith(os.path.abspath(_TMP.name)),
              "P0 GUI 测试使用隔离配置，不读取仓库或用户 config.json", config.PATH)
        check(w.stack.count() == 6, "6 个主页面", w.stack.count())
        check([b.text().split()[-1] for b in w.nav_btns] ==
              ["概览", "每日任务", "抽卡记录", "独立任务", "日志", "设置"],
              "导航 6 栏", [b.text() for b in w.nav_btns])
        check(hasattr(w, "btn_stop") and not w.btn_stop.isEnabled(), "概览有停止按钮且初始禁用")
        w.on_busy(True)
        check(w.btn_stop.isEnabled() and not w.btn_run.isEnabled(), "运行中停止可用/开始每日禁用")
        w.on_busy(False)
        check(not w.btn_stop.isEnabled() and w.btn_run.isEnabled(), "结束后恢复")
        check(w.tr_category.count() == 4 and w.tr_category.currentData() == "日常筹备",
              "历练分类下拉 4 类", (getattr(w, "tr_category", None) and w.tr_category.count()))
        check(w.tr_kind.currentData() == "实战锻炼" and w.tr_kind.count() == 3,
              "默认 日常筹备·实战锻炼（3 项）")
        check(all("未解锁" not in w.tr_kind.itemText(i) for i in range(w.tr_kind.count())),
              "副本下拉不写死快速移动解锁状态（运行时 no_quickmove 兜底）")
        w.tr_category.setCurrentIndex(w.tr_category.findData("潜质探索"))
        check(w.tr_kind.count() == 7 and w.tr_kind.currentData() == "燃烧实验"
              and w.tr_category.currentData() == "潜质探索",
              "切到潜质探索 → 7 个副本（燃烧实验…）",
              (w.tr_kind.count(), w.tr_kind.currentData()))
        w.tr_category.setCurrentIndex(w.tr_category.findData("行装整顿"))
        check(w.tr_kind.count() == 8 and w.tr_kind.currentData() == "狼王的狩猎",
              "行装整顿 8 个副本（含异国的挑战、骑士的决斗、飞驰的灯影、逃犯的计谋）",
              (w.tr_kind.count(), w.tr_kind.currentData()))
        w.tr_category.setCurrentIndex(w.tr_category.findData("手法积累"))
        check(w.tr_kind.count() == 6 and w.tr_kind.currentData() == "英雄的道路",
              "手法积累 6 个副本", (w.tr_kind.count(), w.tr_kind.currentData()))
        w.tr_category.setCurrentIndex(w.tr_category.findData("日常筹备"))
        check(w.tr_kind.currentData() == "实战锻炼", "切回 日常筹备 仍在 实战锻炼")
        check(w.tr_stage.currentData() == "一阶" and w.tr_stage.findData("auto") >= 0
              and "已实测" in w.tr_stage.itemText(0)
              and any("未实机验证" in w.tr_stage.itemText(i) for i in range(w.tr_stage.count())),
              "阶数带实测/自动最高已解锁/未验证标注",
              [w.tr_stage.itemText(i) for i in range(w.tr_stage.count())])
        check(w.tr_reward.count() == 2 and w.tr_reward.itemData(0) == 30
              and w.tr_reward.itemData(1) == 60, "领奖档 30/60 可选")
        check(hasattr(w, "ck_hotel_t1") and hasattr(w, "ck_hotel_t3")
              and hasattr(w, "ck_hotel_all") and hasattr(w, "cb_hotel_diff")
              and w.cb_hotel_diff.findData(0) >= 0
              and w.sp_hotel_rooms.maximum() == 12, "旅馆层级多选/全选/自动难度/房间数控件")
        check(hasattr(w, "ck_close_game") and hasattr(w, "ck_close_script"),
              "结束选项：关闭游戏/关闭脚本")
        check(hasattr(w, "ed_tp") and hasattr(w, "btn_tp"), "独立任务页有地图传送输入/按钮")
        check(hasattr(w, "ed_launcher") and hasattr(w, "btn_launcher_save"),
              "设置页有启动器路径")
        check(isinstance(w.cfg.get("launch", {}).get("launcher_exe"), str),
              "config 有 launch.launcher_exe", w.cfg.get("launch"))
        check(hasattr(w, "chk_shots") and hasattr(w, "sp_shot_days")
              and w.sp_shot_days.value() >= 1, "设置页有截图自动清理开关/天数")
        check(hasattr(w, "chk_mask_uid") and w.chk_mask_uid.isChecked(),
              "设置页有 UID 遮挡开关（默认开）")
        check(isinstance(w.cfg.get("shots", {}).get("keep_days"), int),
              "config 有 shots.keep_days", w.cfg.get("shots"))
    finally:
        w.close()
        app.processEvents()


def main():
    for fn in (test_stop_gate, test_parse, test_no_stage_fallback, test_claim_cost,
               test_hourglass_and_walk_approach, test_claim_only_failure_is_reported,
               test_after_battle_reenter_claim, test_two_round_loop_and_stamina_guard,
               test_daily_wait_helper, test_default_no_settings_adjust,
               test_shots_policy, test_gui):
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            FAILS.append(f"{fn.__name__}: {e}")
    print()
    if FAILS:
        print("FAILED:", FAILS)
        sys.exit(1)
    print("ALL P0 OFFLINE TESTS OK")


if __name__ == "__main__":
    main()
