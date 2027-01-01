"""Convenient Silver Palace (CSP) - CLI entry point (v1.5.1).

Usage:
  python main.py selftest          # 环境自检（窗口/截图/OCR/管理员/输入）
  python main.py shot [name]       # 截图到 shots/
  python main.py ocr               # 对当前画面做 OCR 并打印
  python main.py diagnose [png]    # 只读识别诊断：模板峰值 + 屏幕判定 + OCR 候选
  python main.py daily [--dry]     # 执行每日流程（--dry 只分析不点击）
  python main.py record            # 录制每日流程（F9 结束）
  python main.py replay flow.json  # 回放录制的流程
  python main.py pad a;b;down      # 用虚拟手柄操作（无需管理员）
  python main.py elevate           # 以管理员身份重启自己
"""
from __future__ import annotations

import argparse
import ctypes
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:  # never crash on characters the console code page cannot encode
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
except Exception:
    pass

LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")


class _Tee:
    """Duplicate everything to a log file so a closed console still leaves a trace."""

    def __init__(self, *streams):
        self.streams = [s for s in streams if s is not None]

    def write(self, data):
        for s in self.streams:
            try:
                s.write(data)
                s.flush()
            except Exception:
                pass

    def flush(self):
        for s in self.streams:
            try:
                s.flush()
            except Exception:
                pass


def _start_log() -> str:
    os.makedirs(LOG_DIR, exist_ok=True)
    path = os.path.join(LOG_DIR, time.strftime("run_%Y%m%d_%H%M%S.log"))
    fh = open(path, "a", encoding="utf-8", errors="replace")
    sys.stdout = _Tee(sys.__stdout__, fh)
    sys.stderr = _Tee(sys.__stderr__, fh)
    print(f"[log] {path}")
    return path

from sc import w32
from sc.game import Game


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_admin() -> bool:
    """Re-launch this script elevated (UAC prompt)."""
    params = " ".join([f'"{a}"' for a in sys.argv])
    exe = sys.executable
    r = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, os.getcwd(), 1)
    return r > 32


def relaunch_admin_args(argv: list[str]) -> bool:
    """Launch an arbitrary command elevated (UAC prompt)."""
    exe, params = argv[0], " ".join(f'"{a}"' for a in argv[1:])
    r = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params,
                                            os.path.dirname(os.path.abspath(__file__)), 1)
    return r > 32


def cmd_selftest(g: Game) -> None:
    from sc.actions import Actions

    print("=" * 60)
    print("Convenient Silver Palace (CSP) 自检 · v1.5.1")
    print("=" * 60)
    print(f"管理员: {is_admin()}   (游戏是管理员进程，鼠标注入需要管理员)")
    x, y, w, h = g.client()
    print(f"窗口: hwnd={g.hwnd} client=({x},{y}) {w}x{h} 标题={w32.window_title(g.hwnd)!r}")
    t0 = time.time()
    f = g.frame()
    print(f"截图: {f.shape} {1000*(time.time()-t0):.0f}ms mean={f.mean():.1f}")
    print(f"保存: {g.save('selftest')}")

    a = Actions(g)
    t0 = time.time()
    hits = a.texts()
    print(f"OCR: {len(hits)} 条 {1000*(time.time()-t0):.0f}ms")
    for h in hits[:12]:
        print(f"   {h.score:.2f} {h.text!r} @ {h.box}")

    # input check: move the cursor and read it back
    p0 = w32.cursor_pos()
    w32.move_mouse(p0.x + 40, p0.y + 40)
    time.sleep(0.15)
    p1 = w32.cursor_pos()
    moved = (p0.x, p0.y) != (p1.x, p1.y)
    print(f"鼠标注入: {'OK' if moved else '被拦截（需要管理员）'}  {p0} -> {p1}")
    if not moved and not is_admin():
        print("  -> 游戏是管理员进程，Windows UIPI 会拦截非管理员的鼠标事件。")
        print("     请用 run.bat（右键以管理员身份运行）或 python main.py elevate。")
    print("=" * 60)


def cmd_daily(g: Game, dry: bool) -> None:
    from tasks.daily import run_daily

    if not is_admin() and not dry:
        print("!! 鼠标注入需要管理员权限（游戏以管理员运行）。")
        if relaunch_admin():
            print("已请求管理员权限，请在弹出的 UAC 窗口点“是”。")
            return
        print("提权失败，改为 --dry 分析模式。")
        dry = True
    from sc import config
    rcfg = config.load().get("daily", {}).get("stamina_recovery")
    run_daily(g, dry=dry, recovery=rcfg)


def cmd_explore(g: Game) -> None:
    from tasks.daily import run_explore

    if not is_admin():
        print("!! 探索模式需要管理员权限。")
        if relaunch_admin():
            print("已请求管理员权限，请在弹出的 UAC 窗口点“是”。")
            return
        print("提权失败，退出。")
        return
    run_explore(g)


def cmd_combat_probe(g: Game, card: int) -> None:
    from tasks.daily import run_combat_probe

    if not is_admin():
        print("!! 战斗探测需要管理员权限。")
        if relaunch_admin():
            print("已请求管理员权限，请在弹出的 UAC 窗口点“是”。")
            return
        print("提权失败，退出。")
        return
    run_combat_probe(g, card=card)


def cmd_diagnose(args) -> int:
    """Read-only recognition doctor: never clicks, focuses, or edits templates."""
    import json
    from sc import recognition_doctor as doctor

    expected = (args.expect or "").strip() or None
    image = (args.arg or "").strip()
    try:
        if image:
            if not os.path.isfile(image):
                raise FileNotFoundError("image not found: %s" % image)
            report = doctor.diagnose_image(image, expected=expected)
        else:
            from sc.game import Game
            try:
                game = Game().attach(timeout=3.0)
            except Exception as exc:  # noqa: BLE001
                print("识别诊断：没有找到游戏窗口（%s）。" % exc)
                print("可传入已有截图离线诊断：python -X utf8 main.py diagnose path\\to\\shot.png")
                return 1
            report = doctor.diagnose_live(game, expected=expected)
    except (OSError, ValueError) as exc:
        print("识别诊断失败：%s" % exc)
        return 1
    except Exception as exc:  # noqa: BLE001
        print("识别诊断失败：%s: %s" % (type(exc).__name__, exc))
        return 1

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(doctor.format_report(report, top=args.text_top))
    if not report.get("ok"):
        return 1
    if expected is not None and not report.get("match"):
        return 2
    return 0


def cmd_record(g: Game, out: str) -> None:
    from sc.record import Recorder, save_flow

    rec = Recorder(g)
    steps = rec.record()
    save_flow(steps, out)


def cmd_replay(g: Game, path: str, speed: float, verify: bool) -> None:
    from sc.record import load_flow, replay

    replay(g, load_flow(path), speed=speed, verify=verify)


def cmd_pad(spec: str) -> None:
    from sc.gp import Pad

    pad = Pad()
    for part in spec.split(";"):
        if not part:
            continue
        head, _, rest = part.partition(":")
        if head in ("stick", "rstick"):
            x, y, d = rest.split(",")
            (pad.stick if head == "stick" else pad.right_stick)(float(x), float(y), float(d))
        elif head == "wait":
            time.sleep(float(rest))
        else:
            pad.tap(part)
    print("pad done")


def main() -> None:
    ap = argparse.ArgumentParser(description="Convenient Silver Palace (CSP) daily assistant")
    ap.add_argument("command", nargs="?", default="selftest",
                    choices=["selftest", "shot", "ocr", "diagnose", "daily", "explore", "combat_probe",
                             "combat_watch", "combat_monitor", "estate", "launch", "autofight", "gacha", "training", "roaming", "fast100", "teleport", "gather", "combat_mode", "record_move", "play_move", "map", "vine", "coffee", "hotel",
                             "gucia", "routes", "route_run", "route_plan", "route_record",
                             "route_validate", "route_migrate",
                             "record", "replay", "pad", "elevate", "admin"])
    ap.add_argument("arg", nargs="?", default="")
    ap.add_argument("--dry", action="store_true", help="只分析不点击")
    ap.add_argument("--script", default="", help="战斗策略脚本路径（默认 data/fight_strategy.txt）")
    ap.add_argument("--kind", default="实战锻炼",
                    help="历练副本：4 类 17 个普通副本之一，如 实战锻炼/燃烧实验/狼王的狩猎/英雄的道路")
    ap.add_argument("--stage", default="一阶",
                    help="历练选阶：一阶~六阶，或 auto（最高已解锁；仅一阶实机验证）")
    ap.add_argument("--cost", type=int, default=30, choices=[30, 60],
                    help="历练领奖档：30 单倍 / 60 双倍（2 倍奖励）")
    ap.add_argument("--mode", default="simple", choices=["simple", "classic"],
                    help="自动战斗模式：simple 简化（默认）/ classic 旧 DSL 策略")
    ap.add_argument("--auto-settings", action="store_true",
                    help="历练开始前自动检查并开启简化模式+辅助（默认不进入设置、不修改战斗选项）")
    ap.add_argument("--claims", type=int, default=1,
                    help="活动自动领奖次数预算（红藤/咖啡 0~10；0=只玩不领；红藤单次=道具数×5 空闲行程，咖啡按结算页显示核对）")
    ap.add_argument("--role", default="红蔷薇",
                    help="红藤秘弈角色：红蔷薇/阿芙/劳伦/边沁/尔阁/库拉蒂（默认红蔷薇；脚本在大厅自动切换）")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--region", default="", help="gucia：只看某个区域（如 临河区/桥前区/丰草区）")
    ap.add_argument("--max-dist", type=float, default=120.0,
                    help="gucia：图钉周围采集物距离阈值（地图坐标，默认 120）")
    ap.add_argument("--top", type=int, default=12, help="gucia：输出前 N 个采集小簇")
    ap.add_argument("--out", default=os.path.join("records", "daily.json"))
    ap.add_argument("--id", default="", help="路线预设 id（route_record 用）")
    ap.add_argument("--material", default="", help="采集物 itemId 或名称（route_plan/route_record 用）")
    ap.add_argument("--source", default="both", choices=["both", "gucia", "korv.top"],
                    help="路线选点的网站数据源：gucia / korv.top / both")
    ap.add_argument("--gucia-dir", default="", help="Gucia Library 目录（默认读 config.json → gucia_dir）")
    ap.add_argument("--need", type=int, default=-1, help="route_run 最多拾取次数（-1=按预设）")
    ap.add_argument("--resume", default="",
                    help="route_run：显式恢复一个未完成的 v2 运行（run_id 或日志目录）；默认不自动恢复")
    ap.add_argument("--session-dir", default="",
                    help="route_run：v2 证据根目录（默认 logs/route_runs）")
    ap.add_argument("--targets", default="",
                    help="route_record 指定站点 target id（逗号分隔，按顺序录制；省略=该图钉周围全部）")
    ap.add_argument("--difficulty", type=int, default=0, choices=[0, 1, 2, 3, 4],
                    help="hotel：难度 0=自动最高已解锁，1~4=难度 I~IV（默认 0）")
    ap.add_argument("--rooms", type=int, default=1,
                    help="hotel：本次结算前通关的房间数 1~12（默认 1）")
    ap.add_argument("--hotel-runs", type=int, default=1,
                    help="hotel：连续刷取次数（默认 1）")
    ap.add_argument("--expect", default="",
                    help="diagnose：期望的画面状态（world/menu/menu_page2/agenda/roaming/map/estate/info/loading/monthly_card/monthly_reward/unknown）")
    ap.add_argument("--json", action="store_true",
                    help="diagnose：输出完整 JSON（便于留证或脚本复核）")
    ap.add_argument("--text-top", type=int, default=20,
                    help="diagnose：终端最多显示多少条 OCR 候选文字（默认 20；JSON 保留全部）")
    args = ap.parse_args()

    if args.command == "elevate":
        print("请求管理员权限...")
        relaunch_admin()
        return
    if args.command == "admin":
        print(is_admin())
        return
    if args.command == "pad":
        cmd_pad(args.arg)
        return
    if args.command in ("daily", "training", "roaming", "fast100", "gacha", "autofight", "teleport", "gather",
                        "combat_mode", "launch", "record_move", "play_move", "combat_probe",
                        "combat_watch", "combat_monitor", "explore", "vine", "coffee", "hotel",
                        "route_run", "route_record"):
        # 截图保留策略（方案 A）：程序启动时清理超过 keep_days 的程序生成截图
        try:
            from sc.shots_cleanup import auto_cleanup
            auto_cleanup(log=print)
        except Exception as e:  # noqa: BLE001
            print(f"[warn] 截图自动清理失败：{e}", flush=True)
        # 全局 F8 = 停止当前自动化（与 GUI 相同的停止开关）
        try:
            from sc import hotkey, stop as _stop
            hotkey.start_f8(
                lambda: _stop.request("F8"),
                on_error=lambda e: print(f"[warn] 全局 F8 注册失败（err={e}）；Ctrl+C 仍可停止", flush=True))
            print("[hotkey] 全局 F8 = 停止当前任务", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"[warn] F8 热键不可用：{e}", flush=True)
    if args.command == "gacha" and args.arg in ("report", "stats", "sum"):
        from tasks.gacha import print_report
        print_report()
        return
    if args.command == "gucia":
        # Gucia Library 是手动浏览器地图，只读本地数据，不需要挂游戏/管理员
        from tasks.gucia import load_library, gather_clusters, cluster_lines, summary
        from sc import config
        cfg = config.load()
        root = (args.arg or "").strip() or (cfg.get("gucia_dir") or "").strip()
        if not root:
            print("用法：python main.py gucia <Gucia Library 解压目录> [--region 临河区] [--max-dist 120]")
            print("也可以在 GUI 地图页选择目录（保存到 config.json → gucia_dir）。")
            return
        try:
            lib = load_library(root)
        except Exception as e:  # noqa: BLE001
            print(f"[gucia] 读取失败：{e}")
            return
        s = summary(lib)
        print(f"Gucia Library：{s['root']}")
        print(f"点位 {s['markers']}（采集物 {s['gathers']}，图钉 {s['pins']}，区域 {s['regions']}；"
              f"地面路线区 {s['routes']}）")
        region = (args.region or "").strip() or None
        if region:
            print(f"筛选区域：{region}")
        clusters = gather_clusters(lib, max_dist=float(args.max_dist), region=region)
        print(f"图钉附近采集小簇（≤{args.max_dist:g}px，共 {len(clusters)} 簇）：")
        for line in cluster_lines(clusters, limit=int(args.top)):
            print("  " + line)
        print("提示：Gucia 是手动地图，不提供游戏自动寻路/交互；坐标与传送图钉来自其本地数据。"
              "本工具地图页可导入同一目录（仅本机读取，不随包分发）。")
        return

    # Offline route commands must work with the game closed.
    if args.command == "routes":
        from sc import routelib
        rs = routelib.list_routes()
        if not rs:
            print("还没有路线预设（routes/*.json）。先用 route_plan 选点，再用 route_record 实机录制。")
        for r in rs:
            print(f"- {r.get('id')} | {routelib.route_name(r, 'zh')} | {routelib.route_summary(r, 'zh')}"
                  f" | {r.get('_path', '')}")
        return
    if args.command == "route_plan":
        import json
        from sc import routelib
        material = (args.material or args.arg or "").strip()
        if not material:
            print("用法：python main.py route_plan gather_mistletoe --region 桥前区 [--source both] [--id 名称]")
            return
        region = (args.region or "桥前区").strip()
        rid = args.id.strip() or (material.replace("-", "_") + "_" + routelib.region_en(region).lower().replace(" ", "_"))
        try:
            draft = routelib.draft_route(rid, material, region, source=args.source,
                                         radius=float(args.max_dist or 120.0), gucia_dir=args.gucia_dir or None)
        except Exception as e:  # noqa: BLE001
            print(f"[route_plan] 失败：{e}")
            return
        print(json.dumps(draft, ensure_ascii=False, indent=2))
        print("\n提示：这是站点数据草稿，不含可达性验证。运行 route_record 实机录制后才会生效。")
        return
    if args.command == "route_validate":
        import json
        from sc import routelib
        from sc.route_schema import compile_route, RouteValidationError
        spec = (args.arg or "").strip()
        if not spec:
            print("用法：python -X utf8 main.py route_validate <route_id|path>")
            return
        path = spec if os.path.isfile(spec) else routelib.route_path(spec)
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
        except Exception as e:  # noqa: BLE001
            print(json.dumps({"ok": False, "file": path, "errors": [f"读取失败: {e}"]},
                             ensure_ascii=False, indent=2))
            raise SystemExit(1)
        asset_root = os.path.join(os.path.dirname(os.path.abspath(path)), "assets",
                                  str(raw.get("id", "")))
        try:
            comp = compile_route(raw, check_assets=True, asset_root=asset_root)
        except RouteValidationError as e:
            print(json.dumps({"ok": False, "file": path, "errors": e.errors},
                             ensure_ascii=False, indent=2))
            raise SystemExit(1)
        plan = comp["route"]
        steps = [s for t in plan["targets"] for s in t["steps"]]
        out = {"ok": True, "file": path, "id": plan["id"], "source_schema": comp["source_schema"],
               "schema": 2, "route_digest": comp["digest"],
               "targets": len(plan["targets"]), "steps": len(steps),
               "pickups": sum(1 for s in steps if s["op"] == "pickup"),
               "expected_units": sum(int(t["expected_units"]) for t in plan["targets"]),
               "warnings": comp["warnings"]}
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return
    if args.command == "route_migrate":
        import json
        from sc import routelib
        from sc.route_schema import compile_route, RouteValidationError
        spec = (args.arg or "").strip()
        if not spec:
            print("用法：python -X utf8 main.py route_migrate <route_id|path> [--out new_v2.json]（不覆盖原文件）")
            return
        path = spec if os.path.isfile(spec) else routelib.route_path(spec)
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
            comp = compile_route(raw)
        except RouteValidationError as e:
            print(json.dumps({"ok": False, "errors": e.errors}, ensure_ascii=False, indent=2))
            raise SystemExit(1)
        except Exception as e:  # noqa: BLE001
            print(json.dumps({"ok": False, "errors": [str(e)]}, ensure_ascii=False, indent=2))
            raise SystemExit(1)
        plan = comp["route"]
        # Strip internal helper fields from the serialisable plan.
        def _strip(v):
            if isinstance(v, dict):
                return {k: _strip(x) for k, x in v.items()
                        if not (isinstance(k, str) and k.startswith("_"))}
            if isinstance(v, list):
                return [_strip(x) for x in v]
            return v
        plan = _strip(plan)
        text = json.dumps(plan, ensure_ascii=False, indent=2) + "\n"
        default_out = os.path.normpath(os.path.join("records", "daily.json"))
        if args.out and os.path.normpath(args.out) != default_out:
            out_path = args.out
            if os.path.exists(out_path):
                print(f"拒绝覆盖已有文件：{out_path}（请换一个新路径）")
                raise SystemExit(2)
            os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(text)
            print(json.dumps({"ok": True, "written": out_path, "id": plan["id"],
                              "route_digest": comp["digest"], "warnings": comp["warnings"]},
                             ensure_ascii=False, indent=2))
        else:
            print(text, end="")
        return

    if args.command == "route_run" and args.dry:
        # Dry run is an offline validation/summary: do not attach to the game
        # or require administrator just to inspect routes.
        from tasks.gather_route import run_routes
        spec = (args.arg or "").strip()
        ids = None if spec in ("", "all") else [x.strip() for x in spec.split(",") if x.strip()]
        res = run_routes(route_ids=ids, dry=True, log=print)
        print("route_run:", res)
        return

    if args.command == "diagnose":
        # Pure read-only entry; must work without touching the game window.
        raise SystemExit(cmd_diagnose(args))

    w32.set_dpi_aware()
    if args.command == "launch":
        g = Game()  # 游戏可能没开，attach 放到命令里做
    else:
        g = Game().attach()

    if args.command == "selftest":
        cmd_selftest(g)
    elif args.command == "shot":
        print(g.save(args.arg or time.strftime("shot_%H%M%S")))
    elif args.command == "ocr":
        from sc.actions import Actions
        Actions(g).ocr_dump()
    elif args.command == "daily":
        cmd_daily(g, args.dry)
    elif args.command == "explore":
        cmd_explore(g)
    elif args.command == "combat_probe":
        cmd_combat_probe(g, int(args.arg) if args.arg.isdigit() else 0)
    elif args.command == "combat_watch":
        from tasks.combat import watch_combat
        watch_combat(g, float(args.arg) if args.arg else 60.0)
    elif args.command == "combat_monitor":
        from tasks.combat import monitor_combat
        monitor_combat(g, float(args.arg) if args.arg else 3600.0)
    elif args.command == "estate":
        from tasks.estate import claim_estate
        claim_estate(g)
    elif args.command == "autofight":
        from tasks.autofight import AutoFight
        if not is_admin():
            print("自动战斗需要管理员（游戏以管理员运行）。")
            if relaunch_admin():
                return
            return
        simple = args.mode != "classic"
        af = AutoFight(g, script_path=args.script or None, log=print, simple_mode=simple)
        seconds = float(args.arg) if args.arg else 120.0
        print(f"[autofight] mode={'simple' if simple else 'classic'} seconds={seconds}")
        res = af.run_simple(seconds) if simple else af.run(seconds)
        print("autofight:", res)
    elif args.command == "gacha":
        from tasks.gacha import run_gacha, format_report
        if not is_admin():
            print("抽卡记录采集需要管理员权限（游戏以管理员运行）。")
            if relaunch_admin():
                return
            return
        added, hist = run_gacha(g, log=print)
        print(format_report(hist))
    elif args.command == "training":
        from tasks.training import run_training
        if not is_admin() and not args.dry:
            print("历练自动化需要管理员权限（游戏以管理员运行）。")
            if relaunch_admin():
                return
            return
        runs = int(args.arg) if args.arg.isdigit() else 1
        from tasks.stamina_recovery import normalize_config as _norm_recovery
        _rc = _norm_recovery((cfg.get("daily") or {}).get("stamina_recovery"))
        _rkw = {"recovery": _rc} if _rc["enabled"] else {}
        res = run_training(g, kind=args.kind, stage=args.stage, runs=runs,
                           cost=args.cost, strategy=args.script or None, dry=args.dry,
                           log=print, ensure_settings=bool(args.auto_settings), **_rkw)
        print("training:", res)
    elif args.command == "teleport":
        from tasks.teleport import teleport_to
        if not is_admin():
            print("地图传送需要管理员（游戏以管理员运行）。")
            if relaunch_admin():
                return
            return
        a = (args.arg or "").strip()
        name = None if (not a or a.isdigit()) else a
        index = int(a) if a.isdigit() else 0
        res = teleport_to(g, name=name, index=index, log=print)
        print("teleport:", res)
    elif args.command == "gather":
        from tasks.gather import run_gather
        if not is_admin():
            print("自动采集需要管理员权限（游戏以管理员运行）。")
            if relaunch_admin():
                return
            return
        need = int(args.arg) if (args.arg or "").strip().isdigit() else 3
        res = run_gather(g=g, log=print, need=need, teleport=True)
        print("gather:", res)
    elif args.command == "route_run":
        from sc import routelib
        from tasks.gather_route import run_routes
        if not args.dry and not is_admin():
            print("运行采集路线需要管理员权限（游戏以管理员运行）。")
            return
        spec = (args.arg or "").strip()
        if spec in ("", "all"):
            ids = None
        else:
            ids = [x.strip() for x in spec.split(",") if x.strip()]
        need = None if args.need is None or int(args.need) < 0 else int(args.need)
        res = run_routes(g=g, route_ids=ids, dry=args.dry, log=print, need=need,
                         resume=(args.resume.strip() or None),
                         session_root=(args.session_dir.strip() or None))
        if args.dry:
            print("route_run:", res)
        else:
            print("route_run:", {k: res.get(k) for k in
                                 ("ok", "collected", "need", "expected", "elapsed", "error",
                                  "load_errors") if k in res})
            for r in res.get("routes", []):
                print(f"[route] {r.get('id')} status={r.get('status')} ok={r.get('ok')} "
                      f"collected={r.get('collected')}/{r.get('need')} "
                      f"error={r.get('error')} reason={r.get('reason')}")
                print(f"[route] run_id={r.get('run_id')} evidence={r.get('evidence_dir')}")
                for t in r.get("targets", []) or []:
                    if not isinstance(t, dict):
                        continue
                    print(f"  - {t.get('target_id')}: {t.get('status')} "
                          f"units={t.get('units_confirmed', 0)} "
                          f"reason={t.get('reason')} qty_conf={t.get('qty_confidence')} "
                          f"events={t.get('event_ids')}")
                for w in r.get("warnings", []) or []:
                    if str(w).startswith("anchor asset"):
                        print(f"  warning: {w}")
    elif args.command == "route_record":
        import json
        from sc import routelib
        from tasks.gather_route import record_route
        if not is_admin():
            print("录制采集路线需要管理员权限（游戏以管理员运行）。")
            return
        material = (args.material or args.arg or "").strip()
        region = (args.region or "桥前区").strip()
        rid = args.id.strip()
        if not material or not rid:
            print("用法：python main.py route_record gather_mistletoe --region 桥前区 --id mistletoe_bridgehead --material gather_mistletoe")
            return
        try:
            draft = routelib.draft_route(rid, material, region, source=args.source,
                                         radius=float(args.max_dist or 120.0), gucia_dir=args.gucia_dir or None)
        except Exception as e:  # noqa: BLE001
            print(f"[route_record] 站点选点失败：{e}")
            return
        if args.targets.strip():
            order = [x.strip() for x in args.targets.split(",") if x.strip()]
            by_id = {t.get("id"): t for t in draft.get("site_targets", [])}
            missing = [x for x in order if x not in by_id]
            if missing:
                print(f"[route_record] 站点草稿里没有这些 target：{missing}")
                return
            chosen = [by_id[x] for x in order]
            draft["site_targets"] = chosen
            draft["waypoints"] = [
                {"x": round(float(t["pos"][0]), 2), "y": round(float(t["pos"][1]), 2),
                 "action": "pickup", "target_id": t["id"], "tolerance": 3.0}
                for t in chosen
            ]
            draft["expected"] = len(chosen)
        print("站点草稿：", json.dumps(draft.get("site_targets", []), ensure_ascii=False))
        if args.dry:
            print(json.dumps(draft, ensure_ascii=False, indent=2))
            print("干跑：未进入游戏录制。")
            return
        route = record_route(draft, g=g, log=print)
        res = route.get("record_result") or {}
        print("route_record:", {k: res.get(k) for k in ("ok", "collected", "need", "error", "elapsed")})
        print("saved:", route.get("_path") or "(未写入)")
    elif args.command == "combat_mode":
        from tasks.game_settings import ensure_simple_mode
        from sc.live import Live
        if not is_admin():
            print("读取/修改游戏战斗设置需要管理员（游戏以管理员运行）。")
            if relaunch_admin():
                return
            return
        enable = (args.arg or "").strip() != "check"
        res = ensure_simple_mode(Live(game=g), enable=enable, log=print, force=True)
        print("combat_mode:", res)
    elif args.command == "roaming":
        from tasks.roaming import run_roaming_daily
        if not is_admin() and not args.dry:
            print("城中漫游自动化需要管理员权限（游戏以管理员运行）。")
            if relaunch_admin():
                return
            return
        allow = (args.arg == "spend") and not args.dry
        _rc = (cfg.get("daily") or {}).get("stamina_recovery")
        _rkw = {"recovery": _rc} if _rc and _rc.get("enabled") is True else {}
        summary = run_roaming_daily(g, log=print, allow_spend=allow, **_rkw)
        print("roaming:", summary.get("claimed"), summary.get("acted"), summary.get("skipped"))
    elif args.command == "fast100":
        from tasks.roaming import run_roaming_fast100
        if not is_admin() and not args.dry:
            print("快速冲 100 需要管理员权限（游戏以管理员运行）。")
            if relaunch_admin():
                return
            return
        t0 = time.time()
        _rc = (cfg.get("daily") or {}).get("stamina_recovery")
        _rkw = {"recovery": _rc} if _rc and _rc.get("enabled") is True else {}
        res = run_roaming_fast100(g, log=print, target=100, allow_spend=not args.dry,
                                  dry=args.dry, **_rkw)
        print("fast100:", {k: v for k, v in res.items() if k != "tasks"})
        print(f"fast100 wall={time.time() - t0:.1f}s")
    elif args.command == "vine":
        from tasks.vine import run_vine
        from sc.live import Live
        if not is_admin():
            print("红藤秘弈自动化需要管理员权限（游戏以管理员运行）。")
            if relaunch_admin():
                return
            return
        claims = max(0, min(10, int(args.claims)))
        res = run_vine(Live(game=g), log=print, claims=claims, role=args.role)
        print("vine:", {k: v for k, v in res.items() if k != "runs"})
        for r in res.get("runs", []):
            print("  run", r)
    elif args.command == "coffee":
        from tasks.coffee import run_coffee
        from sc.live import Live
        if not is_admin():
            print("咖啡工坊自动化需要管理员权限（游戏以管理员运行）。")
            if relaunch_admin():
                return
            return
        claims = max(0, min(10, int(args.claims)))
        res = run_coffee(Live(game=g), log=print, claims=claims, enter=True, exit_world=True)
        print("coffee:", res)
    elif args.command == "hotel":
        from tasks.hotel import run_hotel
        from sc.live import Live
        if not is_admin():
            print("希尔伯特旅馆自动化需要管理员权限（游戏以管理员运行）。")
            if relaunch_admin():
                return
            return
        raw_tiers = (args.arg or "").strip().replace("，", ",").replace(" ", ",")
        if raw_tiers.lower() in ("all", "*", "全部", "全选"):
            tiers = [1, 2, 3]
        else:
            parts = raw_tiers.split(",") if "," in raw_tiers else list(raw_tiers)
            tiers = [int(p) for p in parts if p.isdigit() and 1 <= int(p) <= 3]
            tiers = list(dict.fromkeys(tiers)) or [1]
        res = run_hotel(Live(game=g), log=print, tiers=tiers,
                        difficulty=max(0, min(4, int(args.difficulty))),
                        rooms=max(1, min(12, int(args.rooms))),
                        runs=max(1, min(5, int(args.hotel_runs))))
        print("hotel:", res)
    elif args.command == "launch":
        # 已注册计划任务（最高权限）→ 无弹窗启动；没注册过则请求 UAC 注册一次
        r = subprocess.run(["schtasks", "/Query", "/TN", "SilverPalaceAutoLaunch"],
                           capture_output=True, text=True)
        if r.returncode == 0:
            r2 = subprocess.run(["schtasks", "/Run", "/TN", "SilverPalaceAutoLaunch"],
                                capture_output=True, text=True)
            print("schtasks /Run:", (r2.stdout or r2.stderr).strip())
            print("进度见 logs/launch_task.log，进世界后自动结束。")
        else:
            print("计划任务未注册，请求 UAC 注册一次（以后不再弹窗）...")
            if not relaunch_admin_args([sys.executable,
                                        os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                     "tools", "setup_launch_task.py")]):
                print("提权失败。")
        return
    elif args.command == "record_move":
        from sc.macro import Recorder
        rec = Recorder()
        rec.record(duration=900)
        print("saved", rec.save(args.arg or None))
    elif args.command == "play_move":
        from sc import macro
        macro.play(macro.load(args.arg or macro.latest() or ""))
    elif args.command == "map":
        from sc import mapsite
        data = mapsite.load()
        for line in mapsite.summary_lines(data):
            print(line)
        route = mapsite.nearest_route(mapsite.points("gather", data), limit=int(args.arg or 30))
        print(f"采集点贪心路线 {len(route)} 个，长度 {mapsite.route_length(route):.0f}px")
    elif args.command == "record":
        cmd_record(g, args.out)
    elif args.command == "replay":
        cmd_replay(g, args.arg or args.out, args.speed, not args.no_verify)


def _main_guarded() -> None:
    _start_log()
    try:
        main()
    except SystemExit:
        raise
    except BaseException:
        import traceback
        tb = traceback.format_exc()
        print(tb)
        try:
            with open(os.path.join(LOG_DIR, "last_error.txt"), "w", encoding="utf-8") as f:
                f.write(tb)
        except Exception:
            pass
        raise


if __name__ == "__main__":
    _main_guarded()
