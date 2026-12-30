"""Offline regression for the two-stage monthly-card daily-first-login flow.

Live evidence: F:\\bsp\\_research\\monthly-card-login-20261228\\current_game_window.png
(2026-12-28, full desktop).  The checked-in fixture is a *desensitised centre
crop* of that frame only: columns 538..1381 of 1920 keep the game's monthly
notice centred and exclude the left assistant window (which showed a UID) and
the right proxy window.  The original evidence files are never modified.

No live game/launcher/process is touched here: OCR runs on the saved crop and
the launch/runner/UiKit loops are driven with fake inputs and fake clocks.
"""
from __future__ import annotations

import os
import sys
import tempfile
import types
from unittest import mock

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import sc.monthly_card as mc  # noqa: E402
from sc import live as sc_live  # noqa: E402
from sc import screens  # noqa: E402
from sc import uikit  # noqa: E402
from sc.vision import Ocr, imread  # noqa: E402
import tasks.launch as launch  # noqa: E402
import tasks.runner as runner  # noqa: E402

FIXTURE = os.path.join(ROOT, "tools", "fixtures", "monthly_card_login_20261228.png")
W, H = 1920, 1080


def _legend_hits(label="剩余天数：29", claim="点击领取"):
    hits = [(label, 0.97, (900, 326, 163, 33))]
    if claim is not None:
        hits.append((claim, 0.995, (925, 738, 71, 23)))
    return hits


def _reward_hits(title="获得月卡资源"):
    return [(title, 0.98, (760, 300, 400, 60))]


def _world_hits():
    return [("功能轮盘", 0.99, (1450, 800, 120, 30)),
            ("召唤马匹", 0.99, (1500, 740, 100, 30))]


# ---------------------------------------------------------------- pure OCR/layout
def test_legend_recognition_varies_days_and_tolerates_ocr_typos():
    expected_click = (925 + 71 // 2, 738 + 23 // 2)  # centre of 点击领取
    for days in (1, 2, 7, 9, 10, 15, 28, 29, 30, 31, 99):
        for template in ("剩余天数：{}", "剩余天数:{}", "剩余天数：{}天",
                         " 剩余 天数 ： {} "):
            notice = mc.match_monthly_card(_legend_hits(template.format(days)), W, H)
            assert notice is not None, (days, template)
            assert notice.remaining_days == days, (days, notice)
            assert notice.clicked_claim and notice.click == expected_click, notice
            assert notice.click_reason == "点击领取区域"
    # One substituted / missing / inserted OCR character on the label or prompt.
    for text, days in (("剩佘天数：12", 12), ("剩余天刴：7", 7),
                       ("剩余夭数:3", 3), ("剩余的天数：8", 8),
                       ("剩余天29", 29)):
        notice = mc.match_monthly_card(
            [(text, 0.91, (900, 326, 163, 33)), ("点击领驭", 0.88, (925, 738, 71, 23))],
            W, H)
        assert notice is not None and notice.remaining_days == days, (text, notice)
        assert notice.click == expected_click, (text, notice)
    # Claim prompt faded out: exact label still advances via the safe anchor.
    notice = mc.match_monthly_card(_legend_hits(claim=None), W, H)
    assert notice is not None and not notice.clicked_claim
    assert notice.click == mc.fallback_click_point(W, H) == (960, 751)
    assert "安全" in notice.click_reason
    # OCR split the same row into label and digits.
    split = [("剩余天数", 0.97, (900, 326, 100, 33)),
             ("29", 0.98, (1008, 328, 40, 30)),
             ("点击领取", 0.99, (925, 738, 71, 23))]
    notice = mc.match_monthly_card(split, W, H)
    assert notice is not None and notice.remaining_days == 29, notice
    # A fuzzy label alone is not enough; digits/claim/art must corroborate it.
    fuzzy_only = [("剩佘天数", 0.9, (900, 326, 163, 33))]
    assert mc.match_monthly_card(fuzzy_only, W, H) is None
    assert mc.match_monthly_card(fuzzy_only, W, H, art_present=True) is not None
    with_claim = fuzzy_only + [("点击领取", 0.99, (925, 738, 71, 23))]
    assert mc.match_monthly_card(with_claim, W, H).clicked_claim
    # Normalised positions scale with the frame.
    scaled = [("剩余天数：8", 0.97, (360, 130, 65, 13)), ("点击领取", 0.99, (370, 295, 28, 9))]
    notice = mc.match_monthly_card(scaled, 768, 432)
    assert notice is not None and notice.remaining_days == 8
    assert notice.click == (370 + 28 // 2, 295 + 9 // 2)
    print("PASS monthly legend: different remaining days, OCR typos, faded prompt, split line, scaling")


def test_reward_prompt_recognition_and_safe_second_click():
    box = (760, 300, 400, 60)
    expected = (760 + 400 // 2, 300 + 60 // 2)
    for title in ("获得月卡资源", "获得月卡资原", "获得 月卡资源：x1",
                  "获得月卡资源 ×2", "月卡资源"):
        notice = mc.match_monthly_reward([(title, 0.96, box)], W, H)
        assert notice is not None, title
        assert notice.click == expected and notice.click_reason == "奖励提示文字", notice
        assert not notice.from_joined_hits
    # The reward prompt alone must never be mistaken for stage one.
    assert mc.match_monthly_card(_reward_hits(), W, H) is None
    # OCR split the title into two adjacent hits: still recognised, clicks title.
    split = [("获得月卡", 0.95, (700, 300, 140, 40)), ("资源", 0.96, (845, 300, 70, 40))]
    notice = mc.match_monthly_reward(split, W, H)
    assert notice is not None and notice.from_joined_hits
    assert notice.click == (700 + 140 // 2, 300 + 40 // 2)
    # Too many wrong characters / low confidence must not advance.
    assert mc.match_monthly_reward([("获徎月卡资原", 0.9, box)], W, H) is None
    assert mc.match_monthly_reward([("获得月卡资源", 0.20, box)], W, H) is None
    print("PASS reward prompt: 获得月卡资源 + typo/split tolerance + safe title click")


def test_non_monthly_pages_never_produce_a_click_target():
    ordinary = [
        [("白银之城", 0.99, (800, 280, 200, 60)), ("CLICK TO START", 0.99, (760, 600, 300, 40))],
        [("登入", 0.99, (1700, 80, 80, 30)), ("退出", 0.99, (1700, 980, 80, 30))],
        [("更新已完成，请重新启动游戏", 0.99, (700, 400, 500, 40)),
         ("确认", 0.99, (930, 900, 80, 30))],
        _world_hits(),
        [("点击领取", 0.99, (100, 100, 100, 30))],           # same word in a side panel
        [("剩余鱼术：12", 0.99, (900, 326, 163, 33))],       # too many wrong chars
        [("剩余天数：29", 0.20, (900, 326, 163, 33))],       # too low OCR confidence
        [("剩余天数：29", 0.99, (20, 20, 163, 33))],         # wrong zone (top-left)
        [("获得奖励", 0.99, (760, 300, 200, 60)), ("点击领取", 0.99, (925, 738, 71, 23))],
    ]
    for hits in ordinary:
        assert mc.match_monthly_card(hits, W, H) is None, hits
        assert mc.match_monthly_reward(hits, W, H) is None, hits
    # A bare claim button without the card art is never sufficient.
    claim_only = [("点击领取", 0.99, (925, 738, 71, 23))]
    assert mc.match_monthly_card(claim_only, W, H) is None
    assert mc.match_monthly_card(claim_only, W, H, art_present=True) is not None
    print("PASS title/login/update/world/other claims are not monthly-card clicks")


def test_two_stage_flow_counters_and_timeout_diagnostics():
    flow = mc.MonthlyCardFlow(click_interval=2.0, max_clicks_per_stage=2)
    assert flow.take_click("legend", 10.0) is True
    assert flow.take_click("reward", 11.0) is False          # global cooldown
    assert flow.take_click("reward", 12.0) is True
    assert flow.take_click("reward", 13.0) is False
    assert flow.take_click("reward", 15.0) is True
    assert flow.take_click("reward", 30.0) is False          # bounded retry budget
    assert flow.legend_clicks == 1 and flow.reward_clicks == 2 and flow.total_clicks == 3
    detail = flow.timeout_detail()
    assert "获得月卡资源" in detail and "已点击奖励提示 2 次" in detail
    assert "月卡图例点击 1 次" in detail and "最后识别阶段=reward" in detail
    legend_only = mc.MonthlyCardFlow(click_interval=2.0)
    assert legend_only.take_click("legend", 0.0)
    d1 = legend_only.timeout_detail()
    assert "已点击图例 1 次" in d1 and "未识别到「获得月卡资源」提示" in d1
    reward_only = mc.MonthlyCardFlow(click_interval=2.0)
    assert reward_only.take_click("reward", 0.0)
    d2 = reward_only.timeout_detail()
    assert "已点击奖励提示 1 次" in d2 and "尚未" not in d2
    idle = mc.MonthlyCardFlow()
    assert "未识别到月卡图例" in idle.timeout_detail()
    print("PASS two-stage flow counters, cooldown and timeout diagnostics")


# ---------------------------------------------------------------- real fixture OCR
def test_real_desensitised_fixture_ocr_and_mild_animation_variants():
    img = imread(FIXTURE)
    assert img.shape == (1080, 844, 3), img.shape
    ocr = Ocr()
    hits = ocr.read(img, min_score=0.5)
    joined = " | ".join(h[0] for h in hits)
    assert "剩余天数" in joined and "领取" in joined, joined
    assert "UID" not in joined.upper() and "Clash" not in joined and "CSP" not in joined
    notice = mc.detect_monthly_card(img, hits)
    assert notice is not None and notice.remaining_days == 29, notice
    assert notice.clicked_claim and notice.click == (422, 750), notice
    assert notice.label_ratio == 1.0 and notice.claim_ratio == 1.0
    assert mc.looks_like_monthly_card_text(joined)
    # The bright ornate-card corroborator is present on the real frame, but a
    # blank frame with only claim text is still rejected.
    claim_only = [h for h in hits if "领取" in h[0]]
    rescued = mc.detect_monthly_card(img, claim_only)
    assert rescued is not None and rescued.clicked_claim and rescued.remaining_days is None
    blank = np.zeros((1080, 1920, 3), dtype=np.uint8)
    assert mc.detect_monthly_card(blank, [("点击领取", 0.99, (925, 738, 71, 23))]) is None
    # Mild animation/compression-like differences: fade, blur, proportional scale.
    darker = np.clip(img.astype(np.float32) * 0.86, 0, 255).astype(np.uint8)
    brighter = np.clip(img.astype(np.float32) * 1.12, 0, 255).astype(np.uint8)
    blurred = cv2.GaussianBlur(img, (3, 3), 0.8)
    scaled = cv2.resize(img, (1266, 810), interpolation=cv2.INTER_AREA)
    for name, variant in (("darker", darker), ("brighter", brighter),
                          ("blurred", blurred), ("scaled", scaled)):
        vhits = ocr.read(variant, min_score=0.5)
        vnotice = mc.detect_monthly_card(variant, vhits)
        assert vnotice is not None, name
        assert vnotice.remaining_days == 29, (name, vnotice)
        assert vnotice.clicked_claim, name
        # OCR boxes may round a pixel or two differently after fade/blur/scale.
        assert abs(vnotice.click[0] - variant.shape[1] // 2) <= 3, (name, vnotice.click, variant.shape)
        assert 0.68 * variant.shape[0] <= vnotice.click[1] <= 0.71 * variant.shape[0], name
    print("PASS real saved-frame crop: OCR, claim target, card fallback, fade/blur/scale variants")


# ---------------------------------------------------------------- screen classification
def test_screen_classification_lists_both_monthly_pages():
    class Bank:
        def find(self, *a, **kw):
            return None

    class FakeGame:
        bank = Bank()

    f = np.zeros((16, 16, 3), dtype=np.uint8)
    g = FakeGame()
    assert "monthly_card" in screens.SCREENS and "monthly_reward" in screens.SCREENS
    with mock.patch.object(screens, "_ocr_text", return_value="剩余天数：17 | 点击领取"):
        assert screens.detect(g, frame=f, ocr_fallback=True, focus=False) == "monthly_card"
    with mock.patch.object(screens, "_ocr_text", return_value="获得月卡资源 | 点击空白处继续"):
        assert screens.detect(g, frame=f, ocr_fallback=True, focus=False) == "monthly_reward"
    with mock.patch.object(screens, "_ocr_text", return_value="获得月卡资原"):
        assert screens.detect(g, frame=f, ocr_fallback=True, focus=False) == "monthly_reward"
    with mock.patch.object(screens, "_ocr_text", return_value="登入 | 退出 | 白银之城"):
        assert screens.detect(g, frame=f, ocr_fallback=True, focus=False) == "unknown"
    print("PASS screen/page classification distinguishes both monthly pages from title/login/unknown")


# ---------------------------------------------------------------- launch.main loop
class _FakeClock:
    def __init__(self, now=1000.0):
        self.now = float(now)
        self.sleeps = []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += max(0.0, float(seconds))


class _FakeW32:
    """Only the surface launch.main uses: capture/click/window geometry."""

    def __init__(self, clock, on_click):
        self.clock = clock
        self.on_click = on_click
        self.clicks = []

    def client_rect(self, _hwnd):
        return (100, 50, W, H)

    def is_foreground(self, _hwnd):
        return True

    def set_foreground(self, _hwnd):
        return True

    def capture(self, _x, _y, _w, _h):
        return np.zeros((H, W, 3), dtype=np.uint8)

    def click(self, x, y):
        self.clicks.append((int(x), int(y)))
        self.on_click(int(x), int(y))


def _run_launch_script(hits_for, on_click):
    """Drive the real launch.main with fake time, capture, OCR and clicks."""
    clock = _FakeClock()
    logs = []
    fake_w32 = _FakeW32(clock, on_click)
    if hasattr(launch.main, "_last_click"):
        delattr(launch.main, "_last_click")
    old_time = launch.time
    try:
        with tempfile.TemporaryDirectory(prefix="csp-monthly-launch-") as tmp:
            with mock.patch.object(launch, "time", clock), \
                    mock.patch.object(launch, "w32", fake_w32), \
                    mock.patch.object(launch, "game_hwnd", return_value=4321), \
                    mock.patch.object(launch, "ocr_hits", side_effect=lambda _img: hits_for()), \
                    mock.patch.object(launch, "log", side_effect=lambda msg: logs.append(str(msg))), \
                    mock.patch.object(launch, "SHOT", tmp), \
                    mock.patch.object(launch._stop, "is_set", return_value=False), \
                    mock.patch("sc.vision.TemplateBank.find", return_value=None):
                ok = bool(launch.main())
            shots = sorted(os.listdir(tmp))
        return ok, fake_w32.clicks, logs, shots, clock.now
    finally:
        if hasattr(launch.main, "_last_click"):
            delattr(launch.main, "_last_click")
        launch.time = old_time


def test_launch_main_two_clicks_then_world_and_diagnostics():
    state = {"phase": "legend", "seen": []}

    def hits_for():
        state["seen"].append(state["phase"])
        if state["phase"] == "legend":
            return _legend_hits("剩余天数：29")
        if state["phase"] == "reward":
            return _reward_hits()
        return _world_hits()

    def on_click(_x, _y):
        if state["phase"] == "legend":
            state["phase"] = "reward"
        elif state["phase"] == "reward":
            state["phase"] = "world"

    ok, clicks, logs, shots, _elapsed = _run_launch_script(hits_for, on_click)
    assert ok is True
    assert state["seen"] == ["legend", "reward", "world"], state["seen"]
    # Global screen coords = client origin (100,50) + target inside the frame.
    assert clicks == [(100 + 960, 50 + 749), (100 + 960, 50 + 330)], clicks
    text = "\n".join(logs)
    assert "月卡每日登录图例" in text and "第1次点击「点击领取区域」" in text and "(960,749)" in text
    assert "月卡奖励提示" in text and "获得月卡资源" in text
    assert "第2次点击「奖励提示文字」" in text and "(960,330)" in text
    assert "已进入游戏世界" in text
    assert text.index("第1次点击") < text.index("第2次点击") < text.index("已进入游戏世界")
    assert "标题画面点击" not in text and "登录画面点击" not in text
    assert "launch_monthly_card.png" in shots and "launch_monthly_reward.png" in shots
    assert "launch_world.png" in shots, shots

    # Second-stage never completes: stop after a bounded number of clicks and
    # report exactly where it was stuck (no third blind click per frame).
    stuck = {"phase": "legend"}

    def stuck_hits():
        return _legend_hits() if stuck["phase"] == "legend" else _reward_hits()

    def stuck_click(_x, _y):
        if stuck["phase"] == "legend":
            stuck["phase"] = "reward"
        # reward prompt deliberately never dismisses

    ok2, clicks2, logs2, _shots2, elapsed2 = _run_launch_script(stuck_hits, stuck_click)
    assert ok2 is False
    assert len(clicks2) == 1 + 4, clicks2       # 1 legend + bounded 4 reward retries
    assert all(c == (1060, 799) for c in clicks2[:1]) and all(c == (1060, 380) for c in clicks2[1:])
    tail = logs2[-1]
    assert tail.startswith("超时未进入世界") and "获得月卡资源" in tail, tail
    assert "已点击奖励提示 4 次" in tail and "月卡图例点击 1 次" in tail
    assert "最后识别阶段=reward" in tail and elapsed2 >= 600

    # Stuck on stage one: bounded legend retries and a different diagnosis.
    def legend_only_hits():
        return _legend_hits("剩余天数：7")

    ok3, clicks3, logs3, _shots3, _elapsed3 = _run_launch_script(legend_only_hits, lambda _x, _y: None)
    assert ok3 is False and len(clicks3) == 4, clicks3
    assert "已点击图例 4 次" in logs3[-1] and "未识别到「获得月卡资源」提示" in logs3[-1], logs3[-1]
    print("PASS launch.main: legend→click1→获得月卡资源→click2→world; stuck-stage timeout diagnosis")


def test_launch_main_preserves_title_login_update_and_world_paths():
    # Ordinary no-monthly-card login: title CLICK TO START → real login 登入 → world.
    state = {"phase": "title"}

    def normal_hits():
        if state["phase"] == "title":
            return [("白银之城", 0.98, (800, 280, 200, 60))]
        if state["phase"] == "login":
            return [("登入", 0.99, (1700, 80, 80, 30)), ("退出", 0.99, (1700, 980, 80, 30))]
        return _world_hits()

    def normal_click(_x, _y):
        if state["phase"] == "title":
            state["phase"] = "login"
        elif state["phase"] == "login":
            state["phase"] = "world"

    ok, clicks, logs, _shots, _elapsed = _run_launch_script(normal_hits, normal_click)
    assert ok is True
    assert clicks == [(100 + 960, 50 + int(H * 0.55)),       # title centre 55%
                     (100 + 1740, 50 + 95)], clicks         # 登入 text centre
    text = "\n".join(logs)
    assert "标题画面点击" in text and "登录画面点击「登入」" in text and "已进入游戏世界" in text
    assert "月卡" not in text

    # Update popup still uses 确认 and waits for restart.
    state2 = {"phase": "update"}

    def update_hits():
        if state2["phase"] == "update":
            return [("更新已完成，请重新启动游戏", 0.99, (700, 400, 500, 40)),
                    ("确认", 0.99, (930, 900, 80, 30))]
        return _world_hits()

    def update_click(_x, _y):
        state2["phase"] = "world"

    ok2, clicks2, logs2, _shots2, _elapsed2 = _run_launch_script(update_hits, update_click)
    assert ok2 is True and clicks2 == [(100 + 970, 50 + 915)], clicks2
    assert "更新弹窗" in "\n".join(logs2) and "月卡" not in "\n".join(logs2)
    # Already in world: zero clicks.
    ok3, clicks3, logs3, _shots3, _elapsed3 = _run_launch_script(_world_hits, lambda _x, _y: None)
    assert ok3 is True and clicks3 == [] and "已进入游戏世界" in "\n".join(logs3)
    print("PASS launch.main keeps title→login→world, update confirmation and already-in-world flows")


# ---------------------------------------------------------------- runner/UiKit startup
class _RunnerGame:
    alive = True
    hwnd = 1


class _TwoStageLive:
    """Scripted Live normalized to 1538x870, with two-stage click transitions."""

    def __init__(self, start="legend", sticky_reward=False):
        self.phase = start
        self.sticky_reward = bool(sticky_reward)
        self.clicks = []
        self.presses = []
        self.observed = []

    def _hits(self):
        if self.phase == "legend":
            return [("剩余天数：29", 0.97, (740, 258, 138, 34)),
                    ("点击领取", 0.995, (733, 594, 72, 22))]
        if self.phase == "reward":
            return [("获得月卡资源", 0.98, (640, 300, 260, 50))]
        return [("功能轮盘", 0.99, (1200, 700, 100, 30)), ("召唤马匹", 0.99, (1230, 660, 100, 30))]

    def frame(self):
        return np.zeros((870, 1538, 3), dtype=np.uint8)

    def texts(self, _frame=None, min_score=0.5):
        hits = self._hits()
        self.observed.append(hits[0][0])
        return hits

    def text(self):
        return " | ".join(h[0] for h in self._hits())

    def click(self, x, y):
        self.clicks.append((int(x), int(y)))
        if self.phase == "legend":
            self.phase = "reward"
        elif self.phase == "reward" and not self.sticky_reward:
            self.phase = "world"

    def press(self, key, delay=0.05):
        self.presses.append(key)


class _Ctx:
    def __init__(self, game):
        self.game = game
        self.launched = 0

    def get_game(self):
        return self.game

    def launch(self):
        self.launched += 1
        return True


def _launch_plan():
    return {"launch": True, "auto": False, "gift": False, "reward": False,
            "hotel": False, "end": False,
            "auto_sub": {"stamina": False, "vine": False, "coffee": False},
            "reward_sub": {"estate": False, "roaming": False}}


def test_runner_startup_advances_both_prompts_without_relaunch_or_esc():
    game = _RunnerGame()
    ctx = _Ctx(game)
    logs = []
    events = []
    r = runner.DailyRunner(ctx, _launch_plan(), log=logs.append, emit=events.append)
    L = _TwoStageLive(start="legend")
    with mock.patch.object(sc_live, "Live", return_value=L), \
            mock.patch.object(runner.time, "sleep", lambda *_a, **_k: None):
        assert r._run_launch() is True
    assert L.clicks == [(733 + 72 // 2, 594 + 22 // 2),   # click 1: 点击领取 centre
                        (640 + 260 // 2, 300 + 50 // 2)], L.clicks  # click 2: reward title
    assert L.presses == [], L.presses
    assert L.phase == "world"
    assert ctx.launched == 0, "already-running client must not be relaunched"
    res = events[-1]
    assert res.get("type") == "result" and res["status"] == "ok", res
    assert "游戏已在运行" in res["actual"] and "无需重新启动" in res["actual"], res
    text = "\n".join(logs)
    assert "第1次点击「点击领取区域」" in text and "第2次点击「奖励提示文字」" in text, text
    assert "获得月卡资源" in text
    monthly_lines = [line for line in logs if "月卡" in line]
    assert monthly_lines and all("ESC" not in line for line in monthly_lines), monthly_lines

    # User/previous pass already clicked once: starting on the reward prompt
    # still performs the required second click and reaches the world.
    L2 = _TwoStageLive(start="reward")
    with mock.patch.object(sc_live, "Live", return_value=L2), \
            mock.patch.object(runner.time, "sleep", lambda *_a, **_k: None):
        assert r._ensure_world(game, tries=3) is True
    assert L2.clicks == [(770, 325)] and L2.presses == [] and L2.phase == "world"

    # Reward prompt never dismisses: bounded second clicks + explicit diagnosis.
    L3 = _TwoStageLive(start="reward", sticky_reward=True)
    logs3 = []
    r3 = runner.DailyRunner(_Ctx(game), _launch_plan(), log=logs3.append, emit=lambda _e: None)
    with mock.patch.object(sc_live, "Live", return_value=L3), \
            mock.patch.object(runner.time, "sleep", lambda *_a, **_k: None):
        assert r3._ensure_world(game, tries=6) is False
    assert len(L3.clicks) == 4 and L3.presses == [], (L3.clicks, L3.presses)
    tail = logs3[-1]
    assert "未确认进入游戏世界" in tail and "获得月卡资源" in tail, tail
    assert "已点击奖励提示 4 次" in tail and "最后识别阶段=reward" in tail, tail
    print("PASS runner startup: two clicks on existing client, reward-only entry, bounded failure diagnosis")


class _UiGame:
    def __init__(self):
        self.phase = "legend"
        self.clicks = []
        self.presses = []

    def frame(self):
        return np.zeros((870, 1538, 3), dtype=np.uint8)

    def click(self, x, y):
        self.clicks.append((int(x), int(y)))
        if self.phase == "legend":
            self.phase = "reward"
        elif self.phase == "reward":
            self.phase = "world"

    def press(self, key, delay=0.05):
        self.presses.append(key)


def test_uikit_back_to_world_handles_both_monthly_prompts():
    game = _UiGame()

    class FakeActions:
        def __init__(self, _game):
            pass

        def texts(self, _frame=None, region=None):
            live = _TwoStageLive(start=game.phase)
            out = []
            for t, s, box in live._hits():
                out.append(types.SimpleNamespace(text=t, score=s, box=box))
            return out

        def press(self, key):
            game.presses.append(key)

    logs = []
    kit = uikit.UiKit(game, log=logs.append)
    kit.a = FakeActions(game)
    with mock.patch.object(uikit.time, "sleep", lambda *_a: None):
        assert kit.ensure_world() is True
    assert game.clicks == [(769, 605), (770, 325)], game.clicks
    assert game.presses == []
    text = "\n".join(logs)
    assert "第1次点击「点击领取区域」" in text and "第2次点击「奖励提示文字」" in text
    assert "获得月卡资源" in text
    print("PASS UiKit back-to-world: both monthly prompts clicked, no ESC")


if __name__ == "__main__":
    test_legend_recognition_varies_days_and_tolerates_ocr_typos()
    test_reward_prompt_recognition_and_safe_second_click()
    test_non_monthly_pages_never_produce_a_click_target()
    test_two_stage_flow_counters_and_timeout_diagnostics()
    test_screen_classification_lists_both_monthly_pages()
    test_launch_main_two_clicks_then_world_and_diagnostics()
    test_launch_main_preserves_title_login_update_and_world_paths()
    test_runner_startup_advances_both_prompts_without_relaunch_or_esc()
    test_uikit_back_to_world_handles_both_monthly_prompts()
    test_real_desensitised_fixture_ocr_and_mild_animation_variants()
    print("ALL MONTHLY CARD TWO-STAGE LOGIN OFFLINE TESTS OK")
