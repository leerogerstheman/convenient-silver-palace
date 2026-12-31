"""城中漫游每日任务自动完成（实验，会消耗精力）。

流程：读取「待办事项 → 城中漫游」今日任务 → 先领已完成的「领取」奖励 →
逐条处理未完成任务（安全白名单，其余一律跳过）→ 动作后重新读取确认进度 → 最后再领一次。

能自动处理的：
  * 「累计消耗 N 点精力」→ 历练 实战锻炼·一阶 刷（进战斗不扣；**每次领奖选 x30 才扣 30**，需要 allow_spend=True）
  * 「释放 3 次绝技」/ 「击败 N 个敌人」等战斗类 → 打 1 轮 历练（简化模式下补按 Q；
    2026-12-19 实测一轮推进 2 次绝技）
  * 「领取 1 次房产证券」/ 地产类 → 调一次地产「当前可领取」
  * 「登录游戏」→ 自动完成，不管
不处理（只记录）：送礼、希尔伯特旅馆、空闲行程（小游戏）、其他未知任务
"""
from __future__ import annotations

import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DUMP_DIR = os.path.join(ROOT, "shots", "af_frames")


def classify(name: str) -> str:
    if "精力" in name and ("消耗" in name or "累计" in name):
        return "stamina"
    if "行程" in name and ("消耗" in name or "累计" in name):
        return "idle"
    if "绝技" in name:
        return "ult"
    if "礼物" in name:
        return "gift"
    if "希尔伯特" in name:
        return "hotel"
    if "登录" in name:
        return "login"
    if "证券" in name or "地产" in name:
        return "estate"
    if "击败" in name or "战斗" in name or "历练" in name:
        return "battle"
    return "unknown"


def _claim(A, log):
    from tasks.daily import safe_click_text
    n = 0
    for _ in range(8):
        if safe_click_text(A, "领取") or safe_click_text(A, "全部领取") or safe_click_text(A, "一键领取"):
            n += 1
            time.sleep(1.0)
        else:
            break
    return n


def format_tasks(tasks) -> str:
    lines = []
    for t in tasks:
        state = t.get("state") or ("已完成" if t["cur"] >= t["total"] else "—")
        lines.append(f"  · {t['name']} {t['cur']}/{t['total']} {t.get('reward', '')} [{state}]")
    return "\n".join(lines)


# ---------------------------------------------------------------- 快速冲 100（P0）
# 2026-12-19 实测（v1.0.1.13）：
#   * 简化战斗一轮（自动 Q）可推进「释放绝技」2 次（0→2/3）；下一轮 2→3/3。
#   * 一轮实战锻炼 x30 约 4.4~4.7 分钟；房产证券任务约 1 分钟。
#   * 目标 100 时的最快组合按“奖励/预计耗时”选，不按任务列表顺序。
ROUND_MIN = 4.6
ESTATE_MIN = 1.0
GIFT_MIN = 1.5
ULT_PER_ROUND_EST = 2
STAMINA_PER_ROUND = 30
BATTLE_PER_ROUND = 10


def _task_reward(t) -> int:
    import re
    m = re.search(r"\+\s*(\d+)", str(t.get("reward") or ""))
    return int(m.group(1)) if m else 0


def plan_fast100(points, tasks, target=100, excluded=frozenset(),
                 allow_spend=True, ults_per_round=ULT_PER_ROUND_EST,
                 allow_gift: bool | None = None):
    """离线可测的纯规划：选一组「预计耗时最短」的可自动任务，使奖励和≥缺口。

    可自动任务：estate(约1min)、gift(约1.5min)、ult/stamina/battle(训练类，每轮约4.6min)。
    返回按建议执行顺序排列的 kind 列表；凑不够返回 []。礼物动作会消耗 1 份礼物，
    allow_gift 默认跟随 allow_spend（只读/不允许消耗时不送）。
    """
    if points is None:
        return []
    if allow_gift is None:
        allow_gift = allow_spend
    need = int(target) - int(points)
    if need <= 0:
        return []
    cands = {}
    for kind in ("estate", "gift", "ult", "stamina", "battle"):
        if kind == "gift" and not allow_gift:
            continue
        if kind in ("ult", "stamina", "battle") and not allow_spend:
            continue
        ts = [t for t in tasks if classify(t["name"]) == kind
              and t["cur"] < t["total"] and t["name"] not in excluded]
        if not ts:
            continue
        reward = sum(_task_reward(t) for t in ts)
        if reward <= 0:
            continue
        if kind == "estate":
            rounds, cost = 1, ESTATE_MIN
        elif kind == "gift":
            rounds, cost = 0, GIFT_MIN
        elif kind == "ult":
            rounds = sum(max(1, -(-(t["total"] - t["cur"]) // max(1, ults_per_round))) for t in ts)
            cost = rounds * ROUND_MIN
        elif kind == "stamina":
            rounds = sum(max(1, -(-(t["total"] - t["cur"]) // STAMINA_PER_ROUND)) for t in ts)
            cost = rounds * ROUND_MIN
        else:
            rounds = sum(max(1, -(-(t["total"] - t["cur"]) // BATTLE_PER_ROUND)) for t in ts)
            cost = rounds * ROUND_MIN
        cands[kind] = (reward, rounds, cost)
    kinds = list(cands)
    best = None
    for mask in range(1, 1 << len(kinds)):
        chosen = [kinds[i] for i in range(len(kinds)) if mask & (1 << i)]
        reward = sum(cands[k][0] for k in chosen)
        if reward < need:
            continue
        cost = sum(cands[k][2] for k in chosen)
        rounds = sum(cands[k][1] for k in chosen)
        key = (cost, rounds, len(chosen))
        if best is None or key < best[0]:
            best = (key, chosen)
    if best is None:
        return []
    order = {"estate": 0, "gift": 1, "ult": 2, "stamina": 3, "battle": 4}
    return sorted(best[1], key=lambda k: order[k])


def _to_world(g, log=None) -> bool:
    """从待办/菜单退到世界（只在需要外部动作前调用）。"""
    from sc.live import Live
    L = Live(game=g)
    for _ in range(8):
        t = L.text()
        if "功能轮盘" in t or "召唤马匹" in t or "脱轨" in t:
            return True
        L.press("esc")
        time.sleep(1.0)
    if log:
        log("  ⚠ 退不回世界，停止外部动作")
    return False


def _train_bad(results) -> bool:
    bad_words = ("no_stamina", "no_todo", "no_prompt", "no_panel", "no_landing", "no_map",
                 "no_stage", "no_card", "no_quickmove", "stage_locked", "stopped",
                 "mode_unverified", "kind_unsupported")
    if not results:
        return True
    for r in results:
        s = str(r)
        if s.startswith("recovery_"):
            return True
        if s in bad_words or (s.startswith("claim:") and s != "claim:claimed"):
            return True
    return False


def _recovery_controller(recovery):
    """None=完全旧行为；字典=仅显式 enabled；控制器=同一高优先级任务共享次数。"""
    if recovery is None:
        return None
    from tasks import stamina_recovery as _sr
    if isinstance(recovery, _sr.StaminaRecoveryController):
        return recovery if recovery.cfg.get("enabled") else None
    cfg = _sr.normalize_config(recovery)
    return _sr.StaminaRecoveryController(cfg) if cfg.get("enabled") else None


def run_roaming_fast100(g, log=None, target=100, allow_spend=True, dry=False,
                        max_runs=8, allow_gift: bool | None = None,
                        recovery=None) -> dict:
    """【P0 快速冲 100】按奖励/预计耗时选最便宜任务（房产证券/送礼/绝技），达到 target 立刻停。

    与旧 `run_roaming_daily` 的差别：
      * 不再按列表顺序；用 `plan_fast100` 按奖励/预计耗时选组合；
      * 送礼（2026-12-19 打通）也纳入：通常 房产证券+送礼 = 50 分，2~3 分钟到 100；
      * 绝技训练**每次只跑 1 轮**，跑完重读进度再决定下一轮（实测 2 次/轮，
        所以 0/3 只需 2 轮；若某轮 3 次或 1 次也会自适应）；
      * 每次动作后重新开待办、领奖并读活跃度，达到 target（默认 100）即停；
      * 旅馆/未知任务仍跳过；凑不够目标时明确报告，不乱花精力/礼物。
    """
    log = log or print
    from tasks.daily import Actions, run_single
    from tasks.todo import read_roaming
    from tasks.training import run_training

    if allow_gift is None:
        allow_gift = allow_spend
    # 快速100 的多次「历练1轮」共属同一次自动任务：共用同一个恢复道具控制器
    # 与每任务/每日额度；默认 recovery=None 时不触碰道具路径。
    rec_ctl = _recovery_controller(recovery)
    recoveries: list[dict] = []
    A = Actions(g)
    t0 = time.time()
    data = read_roaming(g, log=log)
    tasks = data.get("tasks", [])
    points = data.get("points")
    points_before = points
    log(f"[快速100] 起始活跃={points} 目标={target}\n{format_tasks(tasks)}")
    if points is None:
        if dry:
            return {"target": target, "points_before": None, "points_after": None,
                    "target_met": False, "claimed": 0, "acted": [], "skipped": {},
                    "rounds": 0, "elapsed": time.time() - t0, "tasks": tasks,
                    "error": "读不到活跃度"}
        log("[快速100] ⚠ 读不到活跃度，退回旧的逐条自动流程（可能先刷精力）")
        old = run_roaming_daily(g, log=log, allow_spend=allow_spend, max_runs=max_runs,
                                recovery=rec_ctl)
        old.update(target=target, points_before=None, points_after=None,
                   target_met=False, elapsed=time.time() - t0)
        return old

    if dry:
        plan = plan_fast100(points, tasks, target=target, allow_spend=allow_spend,
                            allow_gift=allow_gift)
        log(f"[干跑] 快速100 方案={plan}（需要更多时会逐轮重读进度）")
        return {"target": target, "points_before": points, "points_after": points,
                "target_met": points >= target, "claimed": 0, "acted": [], "skipped": {},
                "rounds": 0, "elapsed": time.time() - t0, "tasks": tasks, "plan": plan}

    claimed = 0
    acted: list[str] = []
    skipped: dict[str, str] = {}
    used_names: set[str] = set()
    rounds_used = 0

    def refresh_claim():
        nonlocal claimed, data, tasks, points, A
        n = _claim(A, log)
        claimed += n
        if n:
            data = read_roaming(g, log=log)
            tasks = data.get("tasks", [])
            points = data.get("points", points)
        return n

    # 先把现成可领的领了（可能直接到 100）
    refresh_claim()
    log(f"[快速100] 初领后活跃={points}")
    steps = 0
    while steps < 16 and (points is None or points < target):
        steps += 1
        plan = plan_fast100(points, tasks, target=target, excluded=used_names | set(skipped),
                            allow_spend=allow_spend, allow_gift=allow_gift)
        if not plan:
            log(f"[快速100] 当前可自动化任务凑不到目标（活跃 {points}/{target}），停止不浪费精力")
            break
        kind = plan[0]
        pend = [t for t in tasks if classify(t["name"]) == kind
                and t["cur"] < t["total"] and t["name"] not in used_names and t["name"] not in skipped]
        if not pend:
            continue
        t = pend[0]
        name = t["name"]
        log(f"[快速100] 方案={plan} → 执行 {kind}: {name}（{t['cur']}/{t['total']}）")

        if kind in ("estate", "gift"):
            if kind == "gift" and not allow_gift:
                skipped[name] = "不允许消耗礼物"
                log("  ⊘ 不允许消耗礼物，停止")
                break
            if not _to_world(g, log):
                skipped[name] = "退不回世界"
                break
            b0 = time.time()
            label = "送礼" if kind == "gift" else "地产领取"
            run_single(g, kind)
            elapsed_act = time.time() - b0
            # 重要：动作结束后通常在世界/其他页，必须重开待办再读进度、领奖
            data = read_roaming(g, log=log)
            tasks = data.get("tasks", [])
            points = data.get("points", points)
            refresh_claim()
            t2 = next((x for x in tasks if x["name"] == name), None)
            finished = t2 is None or t2["cur"] >= t2["total"]
            acted.append(f"{name}: {label} {elapsed_act:.0f}s" + ("" if finished else "（未完成）"))
            if not finished:
                skipped[name] = f"{label}未完成任务"
                log(f"  ⊘ {skipped[name]}")
            used_names.add(name)
            continue

        if kind in ("ult", "stamina", "battle"):
            if not allow_spend:
                skipped[name] = "不允许消耗精力"
                log("  ⊘ 不允许消耗精力，停止")
                break
            if rounds_used >= max_runs:
                skipped[name] = f"达到轮数上限（max_runs={max_runs}）"
                log("  ⊘ 达到轮数上限，停止")
                break
            if not _to_world(g, log):
                skipped[name] = "退不回世界"
                break
            before_pts = points
            before_cur = t["cur"]
            b0 = time.time()
            rec_kw = {"recovery": rec_ctl} if rec_ctl is not None else {}
            res = run_training(g, kind="实战锻炼", stage="一阶", runs=1, cost=30,
                               log=log, dump_dir=DUMP_DIR, **rec_kw)
            if isinstance(res.get("recovery"), dict):
                recoveries.append(res["recovery"])
            rounds_used += 1
            if _train_bad(res.get("results")):
                skipped[name] = f"历练失败 {res.get('results')}"
                used_names.add(name)
                log(f"  ⊘ {skipped[name]}")
                # 奉还后刷新页面，避免收尾读不到
                data = read_roaming(g, log=log)
                tasks = data.get("tasks", [])
                points = data.get("points", points)
                break
            # 回到待办：重读任务进度与活跃度，先领已完成奖励
            data = read_roaming(g, log=log)
            tasks = data.get("tasks", [])
            refresh_claim()
            t2 = next((x for x in tasks if x["name"] == name), None)
            after_cur = t2["cur"] if t2 else t["total"]
            points = data.get("points", points)
            acted.append(f"{name}: 历练1轮 进度 {before_cur}→{after_cur}/{t['total']} "
                         f"活跃 {before_pts}→{points} 用时{time.time() - b0:.0f}s")
            log(f"  一轮后：{name} {before_cur}→{after_cur}/{t['total']}，活跃 {before_pts}→{points}")
            if t2 is not None and after_cur < t["total"] and after_cur <= before_cur:
                skipped[name] = "本轮未推进任务进度"
                used_names.add(name)
                log("  ⊘ 本轮未推进，停止不再消耗")
            if t2 is None or after_cur >= t["total"]:
                used_names.add(name)
            # 每轮只做一轮就回到规划器：绝技可能 2 次/轮；若 3 次/轮一轮即满
            continue
        # 理论不可达
        skipped[name] = "无可用自动动作"
        break

    # 收尾：再领一次 + 重读活跃度
    refresh_claim()
    data = read_roaming(g, log=log)
    tasks = data.get("tasks", [])
    points = data.get("points", points)
    met = points is not None and points >= target
    summary = {"target": target, "points_before": points_before, "points_after": points,
               "target_met": met, "claimed": claimed, "acted": acted, "skipped": skipped,
               "rounds": rounds_used, "elapsed": time.time() - t0, "tasks": tasks,
               "recoveries": recoveries}
    log(f"[快速100] 结束：活跃 {points_before}→{points}，目标 {target} "
        f"{'已达成' if met else '未达成'}；领奖 {claimed} 次；训练 {rounds_used} 轮；"
        f"用时 {summary['elapsed']:.0f}s")
    return summary


def run_roaming_daily(g, log=None, allow_spend=False, max_runs=8, recovery=None):
    """跑一遍「城中漫游」：领奖 + 做能做的任务。返回 summary dict。

    max_runs 默认 8（240 精力上限）：150 精力任务 5 场 + 释放 3 次绝技约 3 场。
    """
    log = log or print
    from tasks.daily import Actions
    from tasks.todo import read_roaming
    rec_ctl = _recovery_controller(recovery)
    recoveries: list[dict] = []
    A = Actions(g)
    data = read_roaming(g, log=log)
    tasks = data.get("tasks", [])
    log(f"城中漫游：读到 {len(tasks)} 条任务" + (f"，倒计时 {data.get('countdown')}" if data.get("countdown") else ""))
    log("今日任务：\n" + format_tasks(tasks))
    claimed = _claim(A, log)
    log(f"先领了 {claimed} 次")
    skipped: dict[str, str] = {}
    acted: list[str] = []
    used = 0     # 本轮已用历练轮数（全局上限 max_runs）
    for _ in range(10):
        data = read_roaming(g, log=log)
        tasks = data.get("tasks", [])
        pending = [t for t in tasks if t["cur"] < t["total"] and t["name"] not in skipped]
        if not pending:
            break
        t = pending[0]
        name = t["name"]
        kind = classify(name)
        log(f"处理任务：{name}（{t['cur']}/{t['total']}）→ {kind}")
        if kind in ("stamina", "ult", "battle"):
            if not allow_spend:
                skipped[name] = "需要消耗精力（allow_spend=False）"
                log("  ⊘ 未允许消耗精力，跳过")
                continue
            need = max(0, t["total"] - t["cur"])
            if kind == "stamina":
                # 每次领奖「消耗：30」计 30 进度、扣 30 精力（进战斗不扣）；150 → 5 次领奖
                runs = -(-need // 30)
            elif kind == "ult":
                # 2026-12-19 实测：简化战斗补按 Q，一轮推进 2 次绝技（0→2/3）；
                # 旧假设 1 次/轮（3 轮）偏保守。先按 2/轮估算轮数，循环重读仍会自适应。
                runs = max(1, -(-need // 2))
            else:
                # 战斗类（击败 N 个敌人）：一阶实战锻炼一场 10 个敌人
                runs = max(1, -(-need // 10))
            left = max_runs - used
            if left <= 0:
                skipped[name] = f"达到轮数上限（max_runs={max_runs}）"
                log(f"  ⊘ {skipped[name]}")
                continue
            runs = max(1, min(runs, left))
            from tasks.training import run_training
            rec_kw = {"recovery": rec_ctl} if rec_ctl is not None else {}
            res = run_training(g, kind="实战锻炼", stage="一阶", runs=runs, log=log,
                               dump_dir=DUMP_DIR, **rec_kw)
            if isinstance(res.get("recovery"), dict):
                recoveries.append(res["recovery"])
            used += runs
            acted.append(f"{name}: 历练 {runs} 轮 -> {res.get('results')}")
            log(f"  历练 {runs} 轮 → {res.get('results')}")
            if not res.get("results") or any(
                    str(r).startswith("recovery_") or str(r) in ("no_stamina", "no_todo", "no_prompt", "no_panel", "no_landing",
                               "no_map", "no_stage", "no_card", "no_quickmove", "stage_locked",
                               "stopped", "mode_unverified", "kind_unsupported")
                    or (str(r).startswith("claim:") and str(r) != "claim:claimed")
                    for r in res.get("results")):
                skipped[name] = f"历练失败 {res.get('results')}"
                log(f"  ⊘ {skipped[name]}")
                break
            continue
        if kind == "estate":
            from tasks.daily import run_single
            run_single(g, "estate")
            acted.append(f"{name}: 地产收益 领取")
            continue
        reasons = {"gift": "需要角色送礼交互；未做",
                   "hotel": "希尔伯特旅馆可进入（待办→左侧旅馆卡片传送），但 12 层门选择/流程尚未自动化；未做",
                   "idle": "空闲行程需小游戏（红藤秘弈/咖啡工坊/骑术）未接入；未做",
                   "login": "登录自动完成", "unknown": "未识别任务；未做"}
        skipped[name] = reasons.get(kind, "跳过")
        log(f"  ⊘ {skipped[name]}")
    # 收尾：再领一次 + 汇总
    data = read_roaming(g, log=log)
    tasks = data.get("tasks", [])
    claimed2 = _claim(A, log)
    log(f"收尾领了 {claimed2} 次")
    log("最终状态：\n" + format_tasks(tasks))
    summary = {"tasks": tasks, "claimed": claimed + claimed2, "acted": acted,
               "skipped": skipped, "countdown": data.get("countdown", ""),
               "recoveries": recoveries}
    return summary
