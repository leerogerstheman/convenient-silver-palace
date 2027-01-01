"""每日任务执行器：按勾选的流程逐项执行并核对「预期 / 实际」。

流程（可在界面逐项勾选，不勾选的不执行）：

    启动游戏
    自动日常 → 邮件（可选）/ 刷取体力（自选副本）/ 红藤秘弈 / 咖啡工坊
    送礼
    奖励领取 → 地产收益 / 城中漫游（F2）
    希尔伯特旅馆
    结束 → 关闭游戏 / 关闭脚本

每个步骤完成后发出 ``result`` 事件，包含 ``status``：

    ok / skip（无可做，如任务已完成）/ warn / mismatch（与预期不符，红色）/ fail

事件通过 ``emit(dict)`` 回调交给 GUI/CLI。
"""
from __future__ import annotations

import json
import os
import time
import traceback

from sc import stop as _stop
from sc.monthly_card import (
    MonthlyCardFlow, detect_monthly_card, detect_monthly_reward,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

STAGE_DEFS = [
    ("launch", "启动游戏", []),
    ("auto", "自动日常", [("mail", "领取邮件"), ("stamina", "刷取体力"), ("vine", "红藤秘弈"),
                          ("coffee", "咖啡工坊")]),
    ("gift", "送礼", []),
    ("reward", "奖励领取", [("estate", "地产收益"), ("roaming", "城中漫游（F2）")]),
    ("hotel", "希尔伯特旅馆", []),
    ("end", "结束", [("close_game", "关闭游戏"), ("close_script", "关闭脚本")]),
]

ITEM_TITLES = {
    "launch": "启动游戏",
    "mail": "领取邮件",
    "auto.stamina": "刷取体力",
    "auto.vine": "红藤秘弈",
    "auto.coffee": "咖啡工坊",
    "gift": "送礼",
    "reward.estate": "地产收益",
    "reward.roaming": "城中漫游（F2）",
    "hotel": "希尔伯特旅馆",
    "end.close_game": "关闭游戏",
    "end.close_script": "关闭脚本",
}
ITEM_GROUP = {
    "launch": "launch", "mail": "auto", "auto.stamina": "auto", "auto.vine": "auto",
    "auto.coffee": "auto", "gift": "gift", "reward.estate": "reward",
    "reward.roaming": "reward", "hotel": "hotel",
    "end.close_game": "end", "end.close_script": "end",
}

# 独立单项页可直接运行的项目。城中漫游（reward.roaming）仍保留给每日任务
# 的「奖励领取」，但不再属于独立单项入口，避免用户在独立任务页误触领奖。
INDEPENDENT_ITEM_IDS = ("auto.stamina", "auto.vine", "auto.coffee", "gift",
                        "reward.estate", "hotel")

# 次数上限与现有界面 0..10 的口径一致；后端同样夹紧，不能只靠 QSpinBox。
VINE_MAX_RUNS = 10
COFFEE_MAX_RUNS = 10
MAX_CLAIMS = 10


def _clamp_int(value, default: int, lo: int, hi: int) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = int(default)
    return max(lo, min(hi, n))


def normalize_vine_cfg(plan: dict) -> dict:
    """Normalize daily/independent Scarlet Gambit parameters.

    ``runs`` is optional for backward compatibility.  When absent the old daily
    semantics stay untouched (``run_vine`` receives only ``claims``).  When
    present it is an explicit number of matches; ``claims`` is the total
    successful-claim budget and can never exceed the number of matches.
    """
    raw = plan.get("vine") if isinstance(plan, dict) else {}
    raw = raw if isinstance(raw, dict) else {}
    raw_claims = raw.get("claims", 1)
    if raw_claims is None:
        raw_claims = 0
    claims = _clamp_int(raw_claims, 1, 0, MAX_CLAIMS)
    role = str(raw.get("role") or "红蔷薇")
    has_runs = raw.get("runs") is not None
    runs = _clamp_int(raw.get("runs"), 1, 0, VINE_MAX_RUNS) if has_runs else None
    effective = min(claims, runs) if has_runs else claims
    return {"role": role, "claims": claims, "runs": runs, "has_runs": has_runs,
            "effective_claims": effective}


def normalize_coffee_cfg(plan: dict) -> dict:
    """Normalize Coffee House parameters to the canonical daily/independent shape.

    One run is one full daily-business session (``CoffeeRunner.run``), which
    serves many orders/cups and can claim at most once at settlement.  ``runs``
    is the number of sessions to actually start (0..COFFEE_MAX_RUNS); ``claims``
    is the total successful-claim budget shared across those sessions, so the
    effective budget is ``min(claims, runs)`` (each session claims at most once).

    Legacy daily configs stored only ``claims``.  The old daily page showed that
    single number as the Coffee House count, so a saved ``claims=N`` means the
    user asked for N sessions.  It is migrated to ``runs=N, claims=N``.  The one
    special case is ``claims=0``: the old page documented it as "play one run,
    do not claim", produced by ``run_coffee(claims=0, runs=<default 1>)``; it
    therefore migrates to ``runs=1, claims=0``.  Migration lives here (not only
    in the GUI) so old configs/files saved by any path still execute the right
    number of sessions.
    """
    raw = plan.get("coffee") if isinstance(plan, dict) else {}
    raw = raw if isinstance(raw, dict) else {}
    raw_claims = raw.get("claims", 1)
    if raw_claims is None:
        raw_claims = 0
    claims = _clamp_int(raw_claims, 1, 0, MAX_CLAIMS)
    raw_runs = raw.get("runs")
    if raw_runs is not None:
        runs = _clamp_int(raw_runs, 1, 0, COFFEE_MAX_RUNS)
    else:
        # Legacy claims-only daily shape: the visible count was the number of
        # sessions the user expected; 0 meant one session with no claiming.
        runs = min(COFFEE_MAX_RUNS, max(1, claims))
    effective = min(claims, runs)
    return {"claims": claims, "runs": runs, "has_runs": True,
            "effective_claims": effective}


def normalize_independent_cfg(raw: dict) -> dict:
    """Defaults/normalization for the native independent-task controls.

    Independent Coffee House controls have always stored ``runs`` and ``claims``
    separately.  A config without ``runs`` predates that control and keeps its
    original meaning: exactly one session, with ``claims`` as the claim budget.
    It must not inherit the daily page's legacy claims-to-sessions migration.
    """
    raw = raw if isinstance(raw, dict) else {}
    vine = normalize_vine_cfg({"vine": raw.get("vine") or {}})
    coffee_raw = raw.get("coffee")
    coffee_raw = coffee_raw if isinstance(coffee_raw, dict) else {}
    if coffee_raw.get("runs") is None:
        coffee_raw = {**coffee_raw, "runs": 1}
    coffee = normalize_coffee_cfg({"coffee": coffee_raw})
    return {
        "vine": {"runs": vine["runs"] if vine["has_runs"] else 1,
                 "claims": vine["claims"]},
        "coffee": {"runs": coffee["runs"], "claims": coffee["claims"]},
    }


def is_world_text(t: str) -> bool:
    t = t or ""
    return (("功能轮盘" in t or "召唤马匹" in t)
            and "会员特权" not in t
            and not ("进度" in t and ("层级" in t or "难度" in t)))


# Text markers of known non-world pages.  Used only to decide whether an ESC
# is likely to close a panel; unknown/transitional frames never trigger input.
_NON_WORLD_MARKERS = ("城市地产", "协助报告", "协助总览", "城中大事", "待办事项",
                      "银河商港", "能力映现", "线索板", "探索度", "声望与危情")
_MENU_GRID_WORDS = ("城中大事", "待办事项", "阶段计划", "银河商港", "能力映现", "线索板")


def looks_non_world(t: str) -> bool:
    """True only for OCR text that clearly belongs to a non-world UI page."""
    t = t or ""
    if is_world_text(t):
        return False
    if sum(1 for w in _MENU_GRID_WORDS if w in t) >= 2:
        return True
    return any(w in t for w in _NON_WORLD_MARKERS)


# ---------------------------------------------------------------- 选择/预期
def enabled_items(plan: dict) -> list[str]:
    """Return enabled execution item ids in execution order."""
    out: list[str] = []
    if plan.get("launch"):
        out.append("launch")
    if plan.get("auto"):
        sub = plan.get("auto_sub") or {}
        # Optional for old saved plans/fixtures: mail is enabled only when the
        # config explicitly opts in (the current GUI persists the checkbox).
        if sub.get("mail"):
            out.append("mail")
        for k in ("stamina", "vine", "coffee"):
            if sub.get(k):
                out.append("auto." + k)
    if plan.get("gift"):
        out.append("gift")
    if plan.get("reward"):
        sub = plan.get("reward_sub") or {}
        for k in ("estate", "roaming"):
            if sub.get(k):
                out.append("reward." + k)
    if plan.get("hotel"):
        out.append("hotel")
    if plan.get("end"):
        sub = plan.get("end_sub") or {}
        if sub.get("close_game"):
            out.append("end.close_game")
        if sub.get("close_script"):
            out.append("end.close_script")
    return out


def stamina_expected(plan: dict) -> str:
    """Human-readable expectation for the stamina step (multi-entry aware)."""
    from tasks import stamina_plan as sp
    p = sp.plan_from_config(plan)
    entries = [e for e in p["entries"] if e["enabled"]]
    if not entries:
        return "精力计划：没有启用的条目"
    one = entries[0]
    if len(entries) == 1 and one["mode"] == "fixed" and not p["reserve"]:
        return (f"{one['category']}·{one['kind']}·{sp.stage_label(one['stage'])} ×{one['runs']}："
                f"完成 {one['runs']} 轮并领奖，精力 -{one['runs'] * one['cost']}")

    def desc(e):
        # 阶位与次数是两个独立维度。旧文案把“六阶”和“自动最高”并排，容易被读成
        # 自动选阶；这里始终把阶位和次数模式分开标注，并明确次数模式不改阶位。
        base = f"{e['category']}·{e['kind']}；阶位={sp.stage_label(e['stage'])}"
        if e["mode"] == "fixed":
            return f"{base}；次数模式=固定 {e['runs']} 轮（-{e['runs'] * e['cost']}）"
        if e["mode"] == "auto60":
            # Planning basis is 60 stamina/round; the actual claim tier (cost)
            # still decides what is really deducted.
            return (f"{base}；次数模式=自动最高（按60精力/轮预算算最高轮次，实际每轮 -{e['cost']}，"
                    "不设轮数上限；只决定轮数，不改变阶位）")
        return f"{base}；次数模式=按精力自动≤{e['runs']} 轮（每轮 -{e['cost']}；只决定轮数，不改变阶位）"

    parts = f"精力计划（共 {len(entries)} 条）：" + "；".join(desc(e) for e in entries)
    extra = []
    if p["reserve"]:
        extra.append(f"保留 {p['reserve']} 精力")
    extra.append("不足即停" if p["on_short"] == "stop" else "不足跳过条目")
    extra.append("失败即停" if p["on_fail"] == "stop" else "失败跳过条目")
    text = parts + "；" + "，".join(extra)
    from tasks import stamina_recovery as srec
    rcfg = srec.normalize_config((plan or {}).get("stamina_recovery"))
    if rcfg["enabled"]:
        text += "；" + srec.config_summary(rcfg)
    return text


def expected_text(item: str, plan: dict) -> str:
    if item == "launch":
        return "检测到游戏世界；未启动时启动并进入世界"
    if item == "mail":
        return "打开游戏邮箱并执行「领取全部」；确认邮件页打开后回到世界"
    if item == "auto.stamina":
        return stamina_expected(plan)
    if item == "auto.vine":
        v = normalize_vine_cfg(plan)
        role = v["role"]
        if v["has_runs"]:
            n, m = int(v["runs"]), int(v["effective_claims"])
            if n <= 0:
                return "红藤秘弈 0 局：不执行，不启动或操作游戏"
            return (f"大厅切换为 {role}，完成 {n} 局红藤秘弈；"
                    f"最多成功领奖 {m} 次（领奖预算 {v['claims']} 次）")
        n = v["claims"]
        return (f"大厅切换为 {role} 并完成 1 局红藤秘弈"
                + (f"并领奖 {n} 次" if n else "（不领奖）"))
    if item == "auto.coffee":
        c = normalize_coffee_cfg(plan)
        n, m = int(c["runs"]), int(c["effective_claims"])
        if n <= 0:
            return "咖啡工坊 0 次营业：不执行，不启动或操作游戏"
        return (f"完成 {n} 次咖啡工坊营业（每次为一局营业，可完成多单/杯）；"
                f"最多成功领奖 {m} 次（领奖预算 {c['claims']} 次）")
    if item == "gift":
        return "送出 1 份礼物；角色今日可接受次数应减少"
    if item == "reward.estate":
        return "领取地产定时收益（「当前可领取」应消失）；协助报告页按「一键协助」并确认出现「协助开始」返回地产（协助总览倒计时中不召回、不放弃奖励）"
    if item == "reward.roaming":
        return "F2 城中漫游：领取已完成任务与活跃档位礼包"
    if item == "hotel":
        h = plan.get("hotel_cfg") or {}
        tiers = [int(t) for t in (h.get("tiers") or [h.get("tier", 1)]) if str(t).isdigit()]
        tiers = tiers or [1]
        names = {1: "摩登时代", 2: "窃语与秘辛", 3: "辉煌岁月"}
        tier_txt = "全部层级" if len(tiers) == 3 else "+".join(names.get(t, str(t)) for t in tiers)
        diff = int(h.get("difficulty", 0) or 0)
        diff_txt = "自动难度" if diff == 0 else f"难度{diff}"
        if len(tiers) > 1:
            how = f"每层满 12 间 ×{h.get('runs', 1)} 轮"
        else:
            how = f"每次 {h.get('rooms', 1)} 间 ×{h.get('runs', 1)} 次"
        stop = "；周积分到 3000 即停" if h.get("cap_stop", True) else "；周积分满仍继续"
        return f"{tier_txt}·{diff_txt}·{how}；结算后每周积分应增加（周上限 3000）{stop}"
    if item == "end.close_game":
        return "关闭游戏窗口/进程"
    if item == "end.close_script":
        return "本次流程结束后关闭 CSP"
    return ""


def plan_rows(plan: dict) -> list[dict]:
    """Rows for the GUI status table (enabled items in execution order)."""
    rows = []
    for iid in enabled_items(plan):
        rows.append({"id": iid, "group": ITEM_GROUP.get(iid, ""),
                     "title": ITEM_TITLES.get(iid, iid),
                     "expected": expected_text(iid, plan), "status": "pending",
                     "actual": "", "detail": ""})
    return rows


# ---------------------------------------------------------------- runner
class DailyRunner:
    def __init__(self, ctx, plan: dict, log=None, emit=None, dry: bool = False):
        self.ctx = ctx
        self.plan = plan
        self._given_log = log or (lambda *a: None)
        self.log = self._task_log
        self.emit = emit or (lambda e: None)
        self.dry = bool(dry)
        self.results: list[dict] = []
        self.game = None
        self._t0 = time.time()
        # Set when an overlay/network guard returns an explicit fatal code
        # (network_* / monthly_card_unresolved).  The runner then stops issuing
        # any further task input and skips the "best effort" cleanup ESC so a
        # disconnect dialog or the preserved run is never clicked/dismissed.
        self._fatal_abort: str | None = None
        self._task_log_path: str | None = None
        self._task_log_ready = False
        # 最近一次 auto.stamina 的结构化恢复道具账目（仅显式开启时非空）。
        self._last_recovery_report: dict | None = None

    # ------------------------------------------------ durable task log
    def _open_task_log(self) -> str | None:
        """Create a per-run log under logs/ so GUI-only failures survive.

        Some failures are only visible in the in-memory GUI log (the GUI keeps
        a bounded deque, not a file). Every DailyRunner log line, including the
        coffee order stream and full exception stacks, is mirrored here.
        Set CSP_NO_TASK_LOG=1 to disable (offline tests that must not write).
        """
        if self._task_log_ready:
            return self._task_log_path
        self._task_log_ready = True
        if os.environ.get("CSP_NO_TASK_LOG") == "1":
            return None
        try:
            d = os.path.join(ROOT, "logs")
            os.makedirs(d, exist_ok=True)
            ts = time.strftime("%Y%m%d_%H%M%S")
            base = os.path.join(d, f"task_{ts}_{os.getpid()}_{time.time_ns() % 1000000000:09d}")
            path = base + ".log"
            with open(path, "x", encoding="utf-8") as fh:
                fh.write(f"# CSP task log started {time.strftime('%Y-%m-%d %H:%M:%S')} pid={os.getpid()} dry={self.dry}\n")
            self._task_log_path = path
        except Exception as e:  # noqa: BLE001
            self._task_log_path = None
            try:
                self._given_log(f"创建任务日志失败：{e}")
            except Exception:
                pass
        return self._task_log_path

    def _task_log(self, *args, **kwargs) -> None:
        """Mirror to the caller's logger and append the same line to disk."""
        msg = " ".join(str(a) for a in args)
        try:
            self._given_log(*args, **kwargs)
        except Exception:
            pass
        path = self._open_task_log()
        if not path:
            return
        try:
            level = kwargs.get("level") or (args[1] if len(args) > 1 else "info")
            stamp = time.strftime("%Y-%m-%d %H:%M:%S")
            with open(path, "a", encoding="utf-8") as fh:
                for line in (msg.splitlines() or [""]):
                    fh.write(f"[{stamp}] [{level}] {line}\n")
                fh.flush()
        except Exception:
            # Logging must never break automation; the GUI copy still exists.
            pass

    # ------------------------------------------------ events
    def _start(self, item):
        self.emit({"type": "start", "id": item, "title": ITEM_TITLES.get(item, item),
                   "expected": expected_text(item, self.plan)})

    def _result(self, item, status, actual, detail="", expected=None):
        ev = {"type": "result", "id": item, "group": ITEM_GROUP.get(item, ""),
              "title": ITEM_TITLES.get(item, item),
              "expected": expected or expected_text(item, self.plan),
              "status": status, "actual": actual, "detail": detail}
        self.results.append(ev)
        self.emit(ev)
        self.log(f"[{ITEM_TITLES.get(item, item)}] {status}: {actual}"
                 + (f"（{detail}）" if detail else ""))

    def _update(self, item, detail):
        self.emit({"type": "update", "id": item, "detail": detail})

    # ------------------------------------------------ helpers
    def _get_game(self):
        try:
            self.game = self.ctx.get_game() or self.game
        except Exception as e:  # noqa: BLE001
            self.log(f"获取游戏窗口失败：{e}")
            self.game = None
        return self.game

    def _ensure_world(self, g=None, tries: int = 8,
                      allow_monthly: bool = True) -> bool:
        """Wait until the game world HUD is confirmed, leaving panels safely.

        The previous loop blindly pressed ESC after every unrecognised frame.
        An OCR miss on the world HUD therefore opened the menu (and the next
        ESC closed it again), looking like wild page flipping.  Now ESC is
        sent only when the OCR text positively identifies a non-world panel,
        at most three times; unknown/loading frames are simply re-read.

        The monthly-card daily-first-login flow is handled explicitly and is
        TWO-STAGE: legend → click 1 → "获得月卡资源" prompt → click 2 → world.
        Neither stage ever sends ESC or falls into the unknown-frame path; a
        stage that remains visible is retried with a bounded budget and its
        exact state is reported on failure.
        """
        from sc.live import Live
        g = g or self._get_game()
        if not g:
            return False
        try:
            L = Live(game=g)
        except Exception as e:  # noqa: BLE001
            self.log(f"回到世界前无法取得前台/可见的游戏窗口：{e}")
            return False
        esc = 0
        last_t = ""
        monthly = MonthlyCardFlow(click_interval=0.0)
        for _attempt in range(max(1, int(tries))):
            frame = None
            hits = []
            try:
                # One capture + one OCR per probe; template-only helpers and
                # test doubles without frame()/texts() fall back to text().
                if hasattr(L, "frame") and hasattr(L, "texts"):
                    frame = L.frame()
                    hits = L.texts(frame)
                    t = " | ".join(h[0] for h in hits)
                else:
                    t = L.text()
            except _stop.StopRequested:
                raise
            except Exception as e:  # noqa: BLE001
                self.log(f"读取游戏画面失败：{e}")
                time.sleep(0.35)
                continue
            last_t = t or ""
            if is_world_text(last_t):
                return True
            if frame is not None and hits:
                try:
                    from sc.live_guard import detect_network_dialog
                    net_dialog = detect_network_dialog(frame, hits)
                except Exception:
                    net_dialog = None
                if net_dialog is not None:
                    # A disconnect dialog is not a panel to ESC out of.  Never
                    # send any key here; report not-in-world and let the
                    # task-level guard / external watchdog handle recovery.
                    self.log("检测到网络异常弹窗（"
                             f"{net_dialog.get('message', '')!r}）：不发送 ESC/点击，"
                             "等待网络恢复或外部 watchdog")
                    return False
            if allow_monthly and frame is not None and hits:
                try:
                    legend = detect_monthly_card(frame, hits)
                    reward = (None if legend is not None
                              else detect_monthly_reward(frame, hits))
                except Exception as e:  # noqa: BLE001
                    legend = reward = None
                    self.log(f"月卡登录提示识别异常：{e}")
                if legend is not None or reward is not None:
                    stage = "legend" if legend is not None else "reward"
                    item = legend if legend is not None else reward
                    if monthly.take_click(stage, time.time()):
                        try:
                            cx, cy = item.click
                            L.click(cx, cy)
                            if stage == "legend":
                                self.log(f"月卡每日登录图例：{item.describe()} → "
                                         f"第1次点击「{item.click_reason}」({cx},{cy})，"
                                         "等待获得月卡资源提示")
                            else:
                                self.log(f"月卡奖励提示：{item.describe()} → "
                                         f"第2次点击「{item.click_reason}」({cx},{cy})，"
                                         "等待进入世界")
                            time.sleep(1.0)
                        except _stop.StopRequested:
                            raise
                        except Exception as e:  # noqa: BLE001
                            self.log(f"推进月卡登录提示时点击失败：{e}")
                            time.sleep(0.35)
                    else:
                        # Same animated prompt still visible: do not spam clicks.
                        time.sleep(0.55)
                    continue
            if looks_non_world(last_t) and esc < 3:
                try:
                    L.press("esc")
                    esc += 1
                    time.sleep(1.0)
                except _stop.StopRequested:
                    raise
                except Exception as e:  # noqa: BLE001
                    self.log(f"退回世界时发送 ESC 失败：{e}")
                    time.sleep(0.35)
            else:
                # Loading/transition or an OCR miss: do not toggle the menu.
                time.sleep(0.55)
        if allow_monthly:
            self.log(f"未确认进入游戏世界（尝试 {tries} 次，ESC {esc} 次）：{last_t[:120]!r}；"
                     f"{monthly.timeout_detail()}")
        else:
            # Quick read-only world probe: never pretend a monthly prompt seen
            # here was "unrecognised" (the full pass below will advance it).
            self.log(f"快速探测未处于游戏世界（尝试 {tries} 次，ESC {esc} 次）：{last_t[:120]!r}")
        return False

    # ------------------------------------------------ step impls
    def _run_mail(self):
        from sc.actions import Actions
        from tasks.daily import claim_mail
        g = self._get_game()
        if not g:
            self._result("mail", "fail", "没有游戏窗口")
            return
        if self.dry:
            self._result("mail", "planned", "干跑：未进入邮箱")
            return
        self._ensure_world(g)
        try:
            res = claim_mail(Actions(g), False) or {}
        except Exception as e:  # noqa: BLE001
            self._result("mail", "fail", f"领取邮件异常：{e}")
            return
        if not res.get("opened"):
            self._result("mail", "fail", "未能打开邮件页")
            return
        world = self._ensure_world(g)
        if int(res.get("clicks") or 0) > 0:
            status = "ok" if world else "warn"
            self._result("mail", status,
                         f"邮件页已打开，点击领取 {res['clicks']} 次" +
                         ("，已回到世界" if world else "，未能确认回到世界"))
        else:
            self._result("mail", "skip", "邮件页已打开，没有可领取的邮件")

    def _run_launch(self):
        if self.dry:
            self._result("launch", "planned", "干跑：未启动游戏")
            return True
        g = self._get_game()
        # Quick probe without monthly clicks: already in the world?
        if g and self._ensure_world(g, tries=1, allow_monthly=False):
            self._result("launch", "ok", "游戏已在世界，无需启动")
            return True
        if g and self._ensure_world(g):
            # Already-running client left on a known transient login page
            # (including monthly-card legend → reward prompt → world).  This
            # pass safely advanced it; do not ask the launcher to start again.
            self._result("launch", "ok", "游戏已在运行，已进入游戏世界，无需重新启动")
            return True
        confirmed = False
        try:
            # ctx.launch() returns True only when the launch flow itself
            # observed the world HUD (see tasks.launch.main).  It no longer
            # means merely "a game window exists".
            confirmed = bool(self.ctx.launch())
        except Exception as e:  # noqa: BLE001
            self._result("launch", "fail", f"启动失败：{e}")
            return False
        g = self._get_game()
        world = bool(g and self._ensure_world(g, tries=6))
        if g and (world or confirmed):
            actual = ("已启动游戏并进入世界" if world else
                      "启动流程已确认进入游戏世界（复检时画面识别暂未匹配）")
            self._result("launch", "ok", actual)
            return True
        self._result("launch", "fail",
                     "启动后未确认进入游戏世界" if confirmed else "启动游戏失败（看日志）")
        return False

    def _run_stamina(self):
        from sc.live import Live
        from tasks import hub, stamina_plan as sp
        from tasks.training import run_training
        g = self._get_game()
        if not g:
            self._result("auto.stamina", "fail", "没有游戏窗口")
            return
        if self.dry:
            self._result("auto.stamina", "planned", "干跑：未进入历练")
            return
        c = self.plan.get("stamina") or {}
        ensure = bool(c.get("ensure_settings", False))
        plan = sp.plan_from_config(self.plan)
        m = sp.legacy_mirror(plan, ensure_settings=ensure)
        kind = m["kind"]
        category = m["category"]
        stage = m["stage"]
        runs = int(m["runs"])
        cost = int(m["cost"])
        self._ensure_world(g)
        L = Live(game=g)
        before = hub.read_stamina(L)
        from tasks import stamina_recovery as srec
        rcfg = srec.normalize_config(self.plan.get("stamina_recovery"))
        recovery_kw = {"recovery": rcfg} if rcfg["enabled"] else {}
        try:
            res = run_training(g, kind=kind, stage=stage, runs=runs, cost=cost,
                               category=category, log=self.log,
                               ensure_settings=ensure, plan=plan,
                               start_stamina=before, **recovery_kw)
        except Exception as e:  # noqa: BLE001
            self._result("auto.stamina", "fail", f"历练异常：{e}")
            return
        results = [str(x) for x in (res.get("results") or [])]
        fin = results.count("finished")
        claims = results.count("claim:claimed")
        abort_code = next((str(x) for x in results
                           if str(x).startswith(("network_", "monthly_"))), "")
        if not abort_code:
            reason0 = str(res.get("stop_reason") or "")
            if reason0.startswith(("network_", "monthly_")):
                abort_code = reason0
        if not abort_code and str(res.get("error") or "").startswith(("network_", "monthly_")):
            abort_code = str(res.get("error")).split(":", 1)[0].strip()
        if abort_code:
            # No world-recovery ESC, no post-run stamina OCR: freeze input and
            # hand the exact status to the outer watchdog.
            self._fatal_abort = abort_code
            if abort_code == "network_relogin_recovered":
                tail = ("已自动重新登录并确认回到游戏世界；原历练上下文中断，"
                        "未继续旧轮次/未补发输入，请重新发起任务")
            else:
                tail = "已停止发键并保留当前画面，等待外部 watchdog"
            self._result("auto.stamina", "fail",
                         f"{abort_code}：历练本局中止（已完成 {fin} 轮）；{tail}",
                         res.get("error") or res.get("stop_reason") or abort_code)
            return
        # 阶位未解锁是进入前的配置门卫，不是“打了 0 轮/精力没扣”的扣费异常。
        # 只在所有启用条目都因 stage_locked 被拦截、且实际未开战/未领奖时走这条
        # 可读说明；其它失败仍沿用下面的通用核对，避免掩盖真实的部分执行。
        entries = res.get("entries") or []
        blocked = [(i, e) for i, e in enumerate(entries)
                   if isinstance(e, dict) and e.get("status") == "failed"
                   and e.get("reason") == "stage_locked"]
        active = [(i, e) for i, e in enumerate(entries)
                  if isinstance(e, dict) and e.get("status") != "disabled"]
        if blocked and fin == 0 and claims == 0 and len(blocked) == len(active) and not abort_code:
            bits = []
            for i, e in blocked:
                req = sp.stage_label(e.get("stage", ""))
                detail = e.get("reason_detail") if isinstance(e.get("reason_detail"), dict) else {}
                unlocked = [str(x) for x in (detail.get("unlocked") or []) if str(x).strip()]
                msg = f"条目{i + 1} {e.get('kind', '')}：所选阶位「{req}」未解锁"
                if unlocked:
                    msg += f"（本次画面检测到的已解锁阶位：{'、'.join(unlocked)}）"
                msg += "，安全中止；未点选上锁阶位、未进入战斗、未领奖、未消耗精力"
                bits.append(msg)
            actual = ("未执行：" + "；".join(bits) + "。请把该条目的「阶数」改为"
                      f"「{sp.AUTO_STAGE_LABEL}」或该副本已解锁的阶位；"
                      "「次数模式：自动最高（60精力/轮）」只决定轮数，不会更改阶位。"
                      "若并非有意指定高阶，可能是鼠标滚轮滑过界面下拉框时误改了选项并自动保存："
                      "请点击「阶数」重新选择，并顺便核对同一条目的分类、副本、次数模式、轮数和领奖档后再运行")
            self._result("auto.stamina", "warn", actual,
                         "stage_locked（配置指定了未解锁的阶位；进入前拦截，未消耗精力）")
            return
        after = None
        try:
            self._ensure_world(g)
            after = hub.read_stamina(Live(game=g))
        except Exception:
            pass
        planned_runs = res.get("planned_runs")
        if not isinstance(planned_runs, int) or planned_runs < 0:
            planned_runs = runs
        planned_cost = res.get("planned_cost")
        if not isinstance(planned_cost, int) or planned_cost < 0:
            planned_cost = planned_runs * cost
        exp_cost = planned_cost
        delta = (before - after) if (before is not None and after is not None) else None
        observed_delta = delta
        recovery = res.get("recovery") if isinstance(res.get("recovery"), dict) else None
        if recovery is not None:
            self._last_recovery_report = recovery
        vrec = srec.verified_recovery_credit(recovery) if recovery is not None else \
            {"credit": 0, "uses": 0, "observed_gain": 0, "events": []}
        recovery_credit = int(vrec["credit"]) if delta is not None else 0
        recovery_note = ""
        if recovery is not None:
            recovery_note = "恢复道具：" + srec.report_text(recovery)
            if recovery_credit:
                # 只有库存恰好 -1 且原始到账可证明的确认事件才加入；加的是有效信用
                # （普通/溢出实增60、封顶实增1..59，如182→240记58；自然+1不入道具信用）。
                delta = observed_delta + recovery_credit
                recovery_note += (f"；扣费口径：观测净变化 {observed_delta:+d}（期初 {before}、期末 {after}）"
                                  f" + 道具确认补充 {recovery_credit} = 可核对净减少 {delta}")
            elif recovery.get("confirmed_uses") or recovery.get("attempted"):
                recovery_note += "；道具证据不完整，不抵扣精力，仍按原规则核对"
        claimed_costs = [c for c in (res.get("claimed_costs") or []) if isinstance(c, int)]
        entries = res.get("entries") or []
        multi_txt = ""
        if isinstance(entries, list) and (len(entries) > 1
                                          or any(str(e.get("status", "ok")) != "ok"
                                                 for e in entries if isinstance(e, dict))):
            bits = []
            for i, e in enumerate(entries):
                if not isinstance(e, dict):
                    continue
                st = str(e.get("status", ""))
                if st == "disabled":
                    continue
                reason = str(e.get("reason", ""))
                bits.append(f"条目{i + 1} {e.get('kind', '')} {e.get('done', 0)}/"
                            f"{e.get('planned', 0)}"
                            + (f"（{reason}）" if reason and st != "ok" else ""))
            if bits:
                multi_txt = "；" + "，".join(bits)
        if planned_runs == 0 and not res.get("error"):
            reason = str(res.get("stop_reason") or "")
            if not reason:
                enabled = [e for e in entries if isinstance(e, dict)
                           and e.get("status") != "disabled"]
                reason = (enabled[0].get("reason") if enabled else "") or ""
            reason_txt = {"insufficient": "精力不足",
                          "stamina_unknown": "读不到当前精力",
                          "no_stamina": "精力不足"}.get(reason, reason)
            if reason_txt:
                actual = f"未执行（{reason_txt}，计划 0 轮）"
            else:
                actual = "未执行（没有启用的条目）"
            if recovery_note:
                actual += "；" + recovery_note
            self._result("auto.stamina", "skip", actual + multi_txt,
                         f"当前精力 {before}，保留 {plan.get('reserve', 0)}；"
                         "按规则没有可执行轮次" + ("；" + recovery_note if recovery_note else ""))
            return
        cost_detail = ""
        # delta 是期内“净减少”（期初 - 期末），不是扣费总额。自然恢复是期间收入：
        # 期末 = 期初 + 自然恢复 - 消耗，故 消耗 = 期初 + 自然恢复 - 期末。
        # 结算 OCR 可信时用它确认总消耗，净减少与总消耗之差即自然恢复；OCR 缺失时
        # 由 reconcile 在同一净值口径下按容差核对，不能把净减少直接当成已消耗。
        from tasks.stamina_cost import MAX_REGEN, reconcile_stamina_cost
        if claimed_costs:
            # 交叉核对：合法档位的结算 OCR 读数 + 计划档位 + 实测精力净变化。
            # 异常 OCR（如 30 读成 3）不能一票否决净值确认的正确扣费；
            # 但读数与净值相符的少扣/多扣、读数不符所选档位仍判失败。
            rec = reconcile_stamina_cost(exp_cost, claimed_costs, observed_delta,
                                         evidence=res.get("claimed_cost_evidence"),
                                         recovery_credit=recovery_credit)
            cost_ok = bool(rec.get("ok"))
            cost_detail = str(rec.get("detail") or "")
            mode = rec.get("mode")
            regen = rec.get("regen")
            if mode == "ocr":
                converted_n = int(rec.get("converted_count") or 0)
                if converted_n:
                    # x60 double-reward tier: the settlement page prints the base
                    # price 30 and "双倍" reward badges; the real charge is 30 x 2
                    # = 60 per converted round.  Spell the conversion out instead
                    # of silently presenting the displayed base number as the cost.
                    shown = "/".join(str(v) for v in (rec.get("converted_displays") or []))
                    total_txt = rec.get("total")
                    if converted_n == len(rec.get("ocr_readings") or []):
                        cost_txt = (f"结算页双倍档按基础档显示消耗 {shown}（同帧带「双倍」奖励标记），"
                                    f"按 x60 双倍档折算 30×2=60/轮，实际合计 {total_txt}（预期 {exp_cost}）")
                    else:
                        cost_txt = (f"结算页确认消耗 {total_txt}（预期 {exp_cost}）；"
                                    f"其中 {converted_n} 轮按基础档显示 {shown}（同帧带「双倍」奖励标记），"
                                    f"按 x60 双倍档折算 30×2=60/轮计入实际消耗")
                else:
                    cost_txt = f"结算页确认消耗 {rec.get('total')}（预期 {exp_cost}）"
                if rec.get("repaired"):
                    cost_txt += "；OCR拆位读数已按相邻字框还原"
                if delta is not None:
                    if cost_ok and isinstance(regen, int) and 0 < regen <= MAX_REGEN:
                        cost_txt += (f"；实测精力 {before}→{after}（净减少 {delta}），"
                                     f"期间自然恢复约 +{regen}")
                    elif cost_ok and converted_n and regen == 0:
                        cost_txt += (f"；实测精力 {before}→{after}（净减少 {delta}）"
                                     f"与双倍档折算应扣一致")
                    elif not cost_ok:
                        cost_txt += f"；精力读数 {before}→{after}"
                if converted_n and delta is None:
                    cost_txt += "；实测精力读数不可用，本次仅有结算页语义证据、未能用精力差交叉验证"
            elif mode == "delta_bad_ocr":
                raws = "/".join(str(v) for v in (rec.get("raw_values") or []))
                cost_txt = (f"结算页OCR读数 {raws} 异常（合法档位仅30/60）；"
                            f"实测精力 {before}→{after}（净减少 {delta}）"
                            f"确认消耗 {exp_cost}（预期 {exp_cost}）")
                if isinstance(regen, int) and regen > 0:
                    cost_txt += f"；期间自然恢复约 +{regen}"
            elif mode == "delta_overrode_ocr":
                # Legal-tier OCR reading conflicted with both the plan and the
                # measured net drop; delta uniquely confirms the planned cost.
                ocr_txt = "/".join(str(v) for v in (rec.get("ocr_readings") or [])) \
                    or str(rec.get("trusted_total"))
                cost_txt = (f"结算页OCR读数 {ocr_txt} 与实测不符；"
                            f"实测精力 {before}→{after}（净减少 {delta}）"
                            f"确认消耗 {exp_cost}（预期 {exp_cost}）")
                if isinstance(regen, int) and regen > 0:
                    cost_txt += f"；期间自然恢复约 +{regen}"
            elif mode == "delta_missing_ocr":
                if isinstance(regen, int) and regen > 0 and before is not None and after is not None:
                    # Spell out the same-basis gross/net reconciliation: the drop is smaller
                    # only because natural recovery added income during the run.
                    cost_txt = (f"结算页未读到消耗；实测精力 {before}→{after}（净减少 {delta}）；"
                                f"按同一口径（期初 + 期间自然恢复 - 期末）：期初 {before} + "
                                f"期间自然恢复约 +{regen} - 期末 {after} = 消耗 {rec.get('total')}"
                                f"（预期 {exp_cost}）")
                else:
                    cost_txt = (f"结算页未读到消耗；实测精力 {before}→{after}（净减少 {delta}）"
                                f"确认消耗 {exp_cost}（预期 {exp_cost}）")
            elif mode == "missing_unverified":
                cost_txt = f"结算页未读到消耗，精力读数不可用（未能交叉验证，预期 {exp_cost}）"
            else:
                # Never present an anomalous/provisional OCR number as confirmed.
                cost_txt = cost_detail or "消耗无法确认"
                if delta is not None and before is not None and after is not None \
                        and f"{before}→{after}" not in cost_txt:
                    cost_txt += f"；精力读数 {before}→{after}"
        else:
            # Legacy/mocked trainer result without per-round claim evidence: same net rule.
            if delta is None:
                cost_ok = True
                cost_detail = ""
                cost_txt = "精力 未读到"
            else:
                regen = exp_cost - delta
                cost_ok = 0 <= regen <= MAX_REGEN
                if cost_ok and regen > 0 and before is not None and after is not None:
                    cost_txt = (f"精力 {before}→{after}（净减少 {delta}）；"
                                f"按同一口径（期初 + 期间自然恢复 - 期末）：期初 {before} + "
                                f"期间自然恢复约 +{regen} - 期末 {after} = 消耗 {exp_cost}"
                                f"（预期 {exp_cost}）")
                    cost_detail = ""
                elif cost_ok:
                    cost_txt = (f"精力 {before}→{after}（净减少 {delta}）"
                                f"确认消耗 {exp_cost}（预期 {exp_cost}）")
                    cost_detail = ""
                else:
                    if delta > exp_cost:
                        cost_detail = (f"实测精力净减少 {delta}，超过预期消耗 {exp_cost}"
                                       f"（至少多扣 {delta - exp_cost}）")
                    else:
                        cost_detail = (f"实测精力仅净减少 {delta}，按自然恢复容差 "
                                       f"0–{MAX_REGEN} 不足以确认预期消耗 {exp_cost}"
                                       f"（相差 {exp_cost - delta}）")
                    cost_txt = cost_detail
        actual = f"战斗完成 {fin}/{planned_runs}，领奖 {claims}/{planned_runs}，{cost_txt}"
        if recovery_note:
            actual += "；" + recovery_note
        if multi_txt:
            actual += multi_txt
        ok = fin >= planned_runs and claims >= planned_runs and cost_ok
        problems = []
        if isinstance(entries, list):
            for i, e in enumerate(entries):
                if not isinstance(e, dict):
                    continue
                st = str(e.get("status", "ok"))
                if st in ("ok", "disabled", "pending"):
                    continue
                problems.append(f"条目{i + 1} {e.get('kind', '')} {st}"
                                + (f"（{e.get('reason', '')}）" if e.get("reason") else ""))
        stop = str(res.get("stop_reason") or "")
        if res.get("error"):
            self._result("auto.stamina", "fail", actual + f"；错误：{res.get('error')}")
        elif ok and not problems:
            self._result("auto.stamina", "ok", actual)
        elif ok and problems:
            # An entry was skipped by on_short/on_fail=skip; the rest matched.
            self._result("auto.stamina", "warn", actual, "；".join(problems))
        elif not stop and problems and fin <= planned_runs:
            # The plan continued past a skipped/failed entry (skip semantics);
            # surface it as a warning, not a hard mismatch.
            detail = list(problems)
            if fin < planned_runs:
                detail.append(f"战斗完成 {fin}/{planned_runs}")
            if claims < planned_runs:
                detail.append(f"领奖 {claims}/{planned_runs}")
            if not cost_ok:
                detail.append(cost_detail)
            self._result("auto.stamina", "warn", actual, "；".join(detail))
        else:
            detail = []
            if fin < planned_runs:
                detail.append(f"战斗完成 {fin}/{planned_runs}")
            if claims < planned_runs:
                detail.append(f"领奖 {claims}/{planned_runs}")
            if not cost_ok:
                detail.append(cost_detail)
            if stop:
                detail.append(f"停止原因 {stop}")
            self._result("auto.stamina", "mismatch", actual,
                         "；".join(detail) or "结果与预期不符")

    def _run_vine(self):
        from sc.live import Live
        from tasks.vine import run_vine
        v = normalize_vine_cfg(self.plan)
        claims = int(v["claims"])
        role = v["role"]
        explicit = bool(v["has_runs"])
        runs_req = int(v["runs"]) if explicit else None
        effective = int(v["effective_claims"])
        if self.dry:
            if explicit:
                self._result("auto.vine", "planned",
                             f"干跑：未进入红藤秘弈（计划 {runs_req} 局，领奖预算 {effective} 次）")
            else:
                self._result("auto.vine", "planned", "干跑：未进入红藤秘弈")
            return
        if explicit and runs_req <= 0:
            self._result("auto.vine", "skip", "计划 0 局，未执行（未启动/操作游戏）")
            return
        g = self._get_game()
        if not g:
            self._result("auto.vine", "fail", "没有游戏窗口")
            return
        self._ensure_world(g)
        t0 = time.time()
        try:
            if explicit:
                # Explicit rounds: keep the claim budget separate and allow the
                # remaining matches to continue without claiming once the budget
                # (or idle travel) is exhausted.  Still never retries a failed
                # or unverified claim inside run_vine.
                res = run_vine(Live(game=g), log=self.log, claims=effective,
                               role=role, enter=True, exit_world=True,
                               max_runs=runs_req, keep_playing=True)
            else:
                # Legacy daily plan (no runs key): identical call to v1.2.0.
                res = run_vine(Live(game=g), log=self.log, claims=claims,
                               role=role, enter=True, exit_world=True)
        except Exception as e:  # noqa: BLE001
            self._result("auto.vine", "fail", f"红藤秘弈异常：{e}")
            return
        got = int(res.get("claimed", 0) or 0)
        world = bool(res.get("world"))
        stop = res.get("stop")
        rounds_done = len(res.get("runs") or [])
        if explicit:
            actual = (f"角色={role}，stop={stop}，完成 {rounds_done}/{runs_req} 局，"
                      f"领奖 {got}/{effective} 次（预算 {claims} 次），回世界={world}，"
                      f"用时 {time.time() - t0:.0f}s")
            ok = (stop == "done" and rounds_done >= runs_req
                  and got >= effective and world)
            detail = "预期：" + expected_text("auto.vine", self.plan)
        else:
            actual = (f"角色={role}，stop={stop}，完成 {rounds_done} 局，领奖 {got}"
                      f"/{claims} 次，回世界={world}，用时 {time.time() - t0:.0f}s")
            ok = stop == "done" and got >= claims and world
            detail = "预期完成 1 局并领奖、回到世界"
        if ok:
            self._result("auto.vine", "ok", actual)
        else:
            self._result("auto.vine", "mismatch" if stop == "done" else "fail",
                         actual, detail)

    def _run_coffee(self):
        from sc.live import Live
        from tasks.coffee import run_coffee
        c = normalize_coffee_cfg(self.plan)
        claims = int(c["claims"])
        runs_req = int(c["runs"])
        effective = int(c["effective_claims"])
        if self.dry:
            self._result("auto.coffee", "planned",
                         f"干跑：未进入咖啡工坊（计划 {runs_req} 次营业，领奖预算 {effective} 次）")
            return
        if runs_req <= 0:
            self._result("auto.coffee", "skip", "计划 0 次营业，未执行（未启动/操作游戏）")
            return
        g = self._get_game()
        if not g:
            self._result("auto.coffee", "fail", "没有游戏窗口")
            return
        self._ensure_world(g)
        t0 = time.time()
        try:
            # The canonical plan always carries the actual number of sessions.
            # Legacy claims-only daily configs were migrated by normalize_coffee_cfg
            # above, so they run the same bounded multi-session loop as the
            # independent page; claims is the shared budget (<= runs).
            res = run_coffee(Live(game=g), claims=effective, log=self.log,
                             enter=True, exit_world=True, runs=runs_req)
        except Exception as e:  # noqa: BLE001
            self._result("auto.coffee", "fail", f"咖啡工坊异常：{e}")
            return
        got = int(res.get("claimed", 0) or 0)
        world = bool(res.get("world"))
        stop = res.get("stop")
        # Never reduce a non-success to a bare "stopped"/"error": carry the real
        # exception or operator-stop reason into the persisted report.
        reason = str(res.get("stop_reason") or res.get("error") or "").strip()
        reason_note = f"原因={reason}，" if stop != "done" and reason else ""
        rounds = res.get("runs")
        rounds = rounds if isinstance(rounds, list) else []
        done = len(rounds)
        served = int(res.get("served", 0) or 0)
        won_all = (done >= runs_req
                   and all(isinstance(r, dict) and bool(r.get("won")) for r in rounds))
        cost_bits = [str(r.get("cost")) for r in rounds
                     if isinstance(r, dict) and r.get("cost") is not None]
        actual = (f"stop={stop}，{reason_note}完成 {done}/{runs_req} 次营业，出杯 {served}，"
                  f"领奖 {got}/{effective} 次（预算 {claims} 次），"
                  f"消耗 {','.join(cost_bits) or '-'}，回世界={world}，"
                  f"用时 {time.time() - t0:.0f}s")
        ok = (stop == "done" and done >= runs_req and won_all
              and got >= effective and world)
        detail = "预期：" + expected_text("auto.coffee", self.plan)
        if ok:
            self._result("auto.coffee", "ok", actual)
        else:
            self._result("auto.coffee", "mismatch" if stop == "done" else "fail",
                         actual, detail)

    def _run_gift(self):
        from tasks.gift import give_gift_once
        g = self._get_game()
        gp = self.plan.get("gift_pref") or {}
        mode = gp.get("mode", "lowest")
        pref = gp.get("preferred", "")
        if self.dry:
            self._result("gift", "planned", f"干跑：送礼偏好 mode={mode} {pref}")
            return
        if not g:
            self._result("gift", "fail", "没有游戏窗口")
            return
        self._ensure_world(g)
        try:
            res = give_gift_once(g, log=self.log, mode=mode, preferred=pref)
        except Exception as e:  # noqa: BLE001
            self._result("gift", "fail", f"送礼异常：{e}")
            return
        skipped = res.get("skipped")
        if res.get("ok"):
            actual = (f"送出「{res.get('gift')}」默契 +{res.get('trust')}；"
                      f"该角色今日可接受次数 {res.get('before')}→{res.get('after')}")
            self._result("gift", "ok", actual)
            return
        if skipped in ("today_no_gift_task", "gift_task_already_complete", "dry"):
            self._result("gift", "skip", f"未送：{skipped}", 
                         {"today_no_gift_task": "今日待办没有送礼任务",
                          "gift_task_already_complete": "今日送礼任务已完成",
                          "dry": "干跑"}.get(skipped, ""))
            return
        if skipped in ("character_daily_limit", "daily_gift_limit"):
            self._result("gift", "skip", f"未送：{skipped}", "角色今日赠送次数已用完")
            return
        reason = {
            "no_affordable_gift": "没有默契增量 ≤400 的可用礼物（可在送礼偏好调整）",
            "preferred_gift_not_found": "指定礼物在面板中找不到（只送指定模式）",
            "preview_verify_failed": "礼物预览复核不一致，未盲送",
            "gift_panel_not_found": "礼物面板未打开",
            "talk_options_not_found": "送礼对话选项未出现",
            "office_prompt_not_found": "未等到事务所互动提示",
            "cannot_reach_world": "无法回到世界",
            "profile_not_found": "角色档案未打开",
            "confirm_not_found": "赠礼确认框未出现",
            "menu_not_found": "主菜单打不开",
        }.get(skipped, f"未完成（{skipped}）")
        self._result("gift", "mismatch", f"未送：{skipped}", reason)

    def _run_estate(self):
        from tasks import rewards
        g = self._get_game()
        if self.dry:
            self._result("reward.estate", "planned", "干跑：未领取地产收益")
            return
        if not g:
            self._result("reward.estate", "fail", "没有游戏窗口")
            return
        self._ensure_world(g)
        try:
            res = rewards.estate_claim(g, log=self.log)
        except Exception as e:  # noqa: BLE001
            self._result("reward.estate", "fail", f"地产领取异常：{e}")
            return
        st = res.get("status")
        if st == "claimed":
            self._result("reward.estate", "ok", res.get("detail", ""))
        elif st == "nothing":
            self._result("reward.estate", "skip", res.get("detail", ""))
        else:
            self._result("reward.estate", "fail", res.get("detail", "领取失败"))

    def _run_roaming(self):
        from tasks import rewards
        g = self._get_game()
        if self.dry:
            self._result("reward.roaming", "planned", "干跑：未领取城中漫游奖励")
            return
        if not g:
            self._result("reward.roaming", "fail", "没有游戏窗口")
            return
        self._ensure_world(g)
        try:
            res = rewards.roaming_claim_f2(g, log=self.log)
        except Exception as e:  # noqa: BLE001
            self._result("reward.roaming", "fail", f"城中漫游领取异常：{e}")
            return
        st = res.get("status")
        actual = res.get("detail", "")
        if st == "claimed":
            self._result("reward.roaming", "ok", actual)
        elif st == "nothing":
            self._result("reward.roaming", "skip", actual)
        else:
            self._result("reward.roaming", "fail", actual or "领取异常")
        return

    def _run_hotel(self):
        from tasks.hotel import run_hotel
        g = self._get_game()
        if self.dry:
            self._result("hotel", "planned", "干跑：未进入希尔伯特旅馆")
            return
        if not g:
            self._result("hotel", "fail", "没有游戏窗口")
            return
        self._ensure_world(g)
        h = self.plan.get("hotel_cfg") or {}

        def prog(tag, detail):
            self._update("hotel", detail)

        try:
            res = run_hotel(g, log=self.log, tier=h.get("tier", 1),
                            tiers=h.get("tiers"), difficulty=h.get("difficulty", 0),
                            rooms=h.get("rooms", 1), runs=h.get("runs", 1),
                            cap_stop=bool(h.get("cap_stop", True)),
                            team_mode=str(h.get("team_mode", "auto") or "auto"),
                            team=h.get("team"),
                            support_skills=bool(h.get("support_skills", True)),
                            progress=prog)
        except Exception as e:  # noqa: BLE001
            self._result("hotel", "fail", f"旅馆异常：{e}")
            return
        wb, wa = res.get("weekly_before"), res.get("weekly_after")
        rewards = res.get("rewards") or []
        rtxt = ""
        if rewards:
            r0 = rewards[-1]
            rtxt = (f"；结算奖励 每周+{r0.get('weekly')} 会员+{r0.get('membership')} "
                    f"兑换+{r0.get('exchange')}")
        actual = (f"每周积分 {wb}→{wa}"
                  + (f"（+{wa - wb}）" if (wb is not None and wa is not None) else "")
                  + f"；通关房间 {res.get('rooms_cleared', 0)}；结算 {len(rewards)} 次"
                  + rtxt + f"；用时 {res.get('elapsed', 0):.0f}s")
        st = res.get("status")
        code = str(res.get("error") or st or "")
        if code.startswith(("network_", "monthly_")):
            # Honest structured failure: no settle/quit/purchase was sent after
            # the abort; progress is preserved for the external watchdog.
            self._fatal_abort = code
            if code == "network_relogin_recovered":
                tail = "；已自动重新登录并确认回到游戏世界，原旅馆局不续跑，请重新发起任务"
            else:
                tail = "；已停止发键并保留当前画面，等待外部 watchdog"
            self._result("hotel", "fail",
                         f"{code}：旅馆本局中止；每周积分 {wb}→{wa}；"
                         f"已确认通关房间 {res.get('rooms_cleared', 0)}；"
                         f"结算 {len(rewards)} 次；用时 {res.get('elapsed', 0):.0f}s{tail}",
                         res.get("detail") or code)
            return
        if res.get("ok"):
            self._result("hotel", "ok", actual)
        elif st == "mismatch":
            self._result("hotel", "mismatch", actual,
                         res.get("detail") or "结算后每周积分没有增加")
        elif st == "warn":
            self._result("hotel", "warn", actual, res.get("detail", ""))
        else:
            self._result("hotel", "fail", actual,
                         res.get("detail") or res.get("error") or "旅馆流程未完成")

    def _run_close_game(self):
        g = self._get_game()
        if self.dry:
            self._result("end.close_game", "planned", "干跑：未关闭游戏")
            return
        try:
            already = not (g and g.alive)
            if not already:
                self.ctx.close_game()
                t0 = time.time()
                while time.time() - t0 < 12:
                    if not (g and g.alive):
                        break
                    time.sleep(0.5)
            alive = bool(g and g.alive)
            if not alive:
                self._result("end.close_game", "ok",
                             "游戏已关闭" if not already else "游戏本来就没有运行")
            else:
                self._result("end.close_game", "warn", "已发送关闭请求，但游戏窗口仍在")
        except Exception as e:  # noqa: BLE001
            self._result("end.close_game", "fail", f"关闭游戏异常：{e}")

    def _run_close_script(self):
        self._result("end.close_script", "ok" if not self.dry else "planned",
                     "流程结束后关闭脚本（CSP）" if not self.dry else "干跑：不关闭")

    # ------------------------------------------------ main
    def run(self) -> dict:
        self._open_task_log()
        items = enabled_items(self.plan)
        self.emit({"type": "plan", "items": [{"id": i, "title": ITEM_TITLES.get(i, i),
                                              "group": ITEM_GROUP.get(i, "")}
                                             for i in items]})
        self.log(f"开始每日任务：{len(items)} 项：{', '.join(ITEM_TITLES.get(i, i) for i in items)}")
        if not items:
            self.log("没有勾选任何步骤，不执行")
            self.emit({"type": "done", "ok": True, "empty": True,
                       "summary": "没有勾选任何步骤", "results": []})
            return {"ok": True, "empty": True, "results": [], "close_script": False}

        dispatcher = {
            "launch": self._run_launch,
            "mail": self._run_mail,
            "auto.stamina": self._run_stamina,
            "auto.vine": self._run_vine,
            "auto.coffee": self._run_coffee,
            "gift": self._run_gift,
            "reward.estate": self._run_estate,
            "reward.roaming": self._run_roaming,
            "hotel": self._run_hotel,
            "end.close_game": self._run_close_game,
            "end.close_script": self._run_close_script,
        }
        from sc import stop as _stop
        for item in items:
            _stop.check()
            if item == "end.close_script":
                # 关闭脚本最后执行，记录请求而不发 result 以外动作
                self._start(item)
                self._run_close_script()
                continue
            self._start(item)
            fn = dispatcher.get(item)
            if fn is None:
                self._result(item, "fail", "未知步骤")
                continue
            try:
                fn()
            except _stop.StopRequested:
                self._result(item, "fail", "用户停止")
                raise
            except Exception as e:  # noqa: BLE001
                self.log(traceback.format_exc())
                self._result(item, "fail", f"异常：{e}")
            if self._fatal_abort:
                if self._fatal_abort == "network_relogin_recovered":
                    self.log("网络恢复状态 network_relogin_recovered：已自动重新登录并确认回到游戏世界；"
                             "原任务上下文已中断，停止执行后续任务步骤，不自动续跑旧状态，请重新发起任务")
                else:
                    self.log(f"严重状态 {self._fatal_abort}：停止执行后续任务步骤，"
                             "保留当前画面/进度，交由外部 watchdog 继续")
                break
            if item == "end.close_game":
                # 关闭游戏后，后续（关闭脚本）仍可执行
                pass
        # Best-effort final cleanup: a failed/partial last step must not leave
        # the user stranded on an assist report, hub or menu page.
        cleanup_world = None
        if self._fatal_abort:
            cleanup_world = False
            self.log(f"收尾：存在中止状态 {self._fatal_abort}，不发 ESC/点击，保留当前画面")
        elif not self.dry and self.game is not None and getattr(self.game, "alive", False):
            try:
                cleanup_world = self._ensure_world(self.game, tries=4)
                self.log("收尾：已回到游戏世界" if cleanup_world
                         else "收尾：未能确认回到游戏世界（保留当前画面）")
            except _stop.StopRequested:
                raise
            except Exception as e:  # noqa: BLE001
                cleanup_world = False
                self.log(f"收尾回世界异常：{e}")
        ok = all(r.get("status") in ("ok", "skip", "planned") for r in self.results)
        close_script = bool((self.plan.get("end_sub") or {}).get("close_script")
                            and self.plan.get("end") and not self.dry)
        report = {"ok": ok, "results": self.results, "close_script": close_script,
                  "items": items, "dry": self.dry, "cleanup_world": cleanup_world,
                  "elapsed": round(time.time() - self._t0, 1)}
        if self._last_recovery_report is not None:
            report["stamina_recovery"] = self._last_recovery_report
        if self._fatal_abort:
            report["abort"] = self._fatal_abort
            if self._fatal_abort.startswith("network_"):
                report["network_error"] = self._fatal_abort
            if self._fatal_abort == "network_relogin_recovered":
                report["network_restored"] = True
        if self._task_log_path:
            report["task_log"] = self._task_log_path
        path = self._write_report(report)
        report["report_path"] = path
        summary = self._summary(ok)
        if self._fatal_abort:
            if self._fatal_abort == "network_relogin_recovered":
                summary += ("；中止状态 network_relogin_recovered"
                            "（已自动重新登录并确认回到世界，原任务停止，请重新发起）")
            else:
                summary += f"；中止状态 {self._fatal_abort}（保留画面等待 watchdog）"
        done_ev = {"type": "done", "ok": ok, "summary": summary,
                   "results": self.results, "close_script": close_script,
                   "report_path": path, "cleanup_world": cleanup_world,
                   "elapsed": report["elapsed"]}
        if self._fatal_abort:
            done_ev["abort"] = self._fatal_abort
            if self._fatal_abort.startswith("network_"):
                done_ev["network_error"] = self._fatal_abort
            if self._fatal_abort == "network_relogin_recovered":
                done_ev["network_restored"] = True
        self.emit(done_ev)
        self.log(f"每日任务结束：{summary}（{report['elapsed']:.0f}s）", "ok" if ok else "warn")
        return report

    def _summary(self, ok):
        cnt = {"ok": 0, "skip": 0, "warn": 0, "mismatch": 0, "fail": 0, "planned": 0}
        for r in self.results:
            cnt[r.get("status", "fail")] = cnt.get(r.get("status", "fail"), 0) + 1
        bits = []
        if cnt["ok"]:
            bits.append(f"完成 {cnt['ok']} 项")
        if cnt["skip"]:
            bits.append(f"跳过 {cnt['skip']} 项")
        if cnt["warn"]:
            bits.append(f"注意 {cnt['warn']} 项")
        if cnt["mismatch"]:
            bits.append(f"与预期不符 {cnt['mismatch']} 项")
        if cnt["fail"]:
            bits.append(f"失败 {cnt['fail']} 项")
        if cnt["planned"]:
            bits.append(f"干跑 {cnt['planned']} 项")
        return "，".join(bits) or "无结果"

    def _write_report(self, report) -> str:
        try:
            d = os.path.join(ROOT, "logs")
            os.makedirs(d, exist_ok=True)
            ts = time.strftime("%Y%m%d_%H%M%S")
            path = os.path.join(d, f"daily_{ts}.md")
            lines = [f"# 每日任务报告 {time.strftime('%Y-%m-%d %H:%M:%S')}",
                     "", f"- 用时：{report.get('elapsed', 0):.0f}s",
                     f"- 总结果：{'通过' if report.get('ok') else '有差异/失败'}"]
            if report.get("cleanup_world") is not None:
                lines.append("- 收尾画面：" + ("已回到游戏世界" if report.get("cleanup_world")
                                               else "未确认回到游戏世界"))
            if report.get("task_log"):
                lines.append(f"- 完整任务日志：{report.get('task_log')}")
            lines += ["",
                     "| 步骤 | 状态 | 预期 | 实际 | 备注 |", "| --- | --- | --- | --- | --- |"]
            for r in self.results:
                lines.append("| {t} | {s} | {e} | {a} | {d} |".format(
                    t=r.get("title", ""), s=r.get("status", ""),
                    e=str(r.get("expected", "")).replace("|", "/"),
                    a=str(r.get("actual", "")).replace("|", "/"),
                    d=str(r.get("detail", "")).replace("|", "/")))
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            try:
                with open(os.path.join(d, f"daily_{ts}.json"), "w", encoding="utf-8") as f:
                    json.dump(report, f, ensure_ascii=False, indent=2)
            except Exception:
                pass
            return path
        except Exception as e:  # noqa: BLE001
            self.log(f"写报告失败：{e}")
            return ""
