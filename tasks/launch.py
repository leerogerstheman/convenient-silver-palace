"""启动游戏完整链路（以管理员跑，推荐走计划任务）：
UIA 点启动器「开始游戏」→ 处理更新弹窗 → 标题画面 CLICK TO START → 自动登录 → 进世界。

已验证（2026-12-15 晚）：从 schtasks /Run 到进世界全自动，含「更新已完成，请重新启动游戏」弹窗处理。
"""
from __future__ import annotations

import ctypes
import glob
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sc import stop as _stop  # noqa: E402
from sc import w32  # noqa: E402
from sc.monthly_card import (  # noqa: E402
    MonthlyCardFlow, detect_monthly_card, detect_monthly_reward,
)
from sc.relogin import login_page_action as _login_page_action  # noqa: E402
from sc.vision import Ocr  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOT = os.path.join(ROOT, "shots")
SHIPPING = "SilverPalaceClient-Win64-Shipping.exe"
DEFAULT_LAUNCHER = r"F:\SilverPalaceLauncherGlobal\1.2.8.2345\SilverPalaceLauncherGlobal.exe"
# Qt top-level helpers owned by the launcher process.  They are not UI: the
# screen-change observer, the tray message window and two 1x1 own-DC windows.
# Never restore/focus them just because pywinauto returns them.
_INTERNAL_LAUNCHER_WINDOW_TITLES = frozenset({
    "", "QTrayIconMessageWindow", "SilverPlaceLauncher",
})
_NO_WIN = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
# Retry cadence while a monthly-card first-login notice is still on screen.
_MONTHLY_CLICK_INTERVAL = 2.0
ocr = Ocr()


def _is_internal_launcher_window(title: str) -> bool:
    return (title or "").strip() in _INTERNAL_LAUNCHER_WINDOW_TITLES


def _clean_env():
    """给游戏启动器的干净环境：打包 GUI 的 PATH 里带 _internal，会让游戏误加载助手自带的 DLL
    （实测 21:31 启动的游戏加载了 dist\\SilverPalaceDaily\\_internal\\msvcp140.dll）→ 去掉它。"""
    env = os.environ.copy()
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        mp = os.path.normcase(os.path.abspath(meipass))
        parts = env.get("PATH", "").split(os.pathsep)
        keep = []
        for pth in parts:
            if not pth:
                continue
            try:
                if os.path.normcase(os.path.abspath(pth)) == mp:
                    continue
            except Exception:
                pass
            keep.append(pth)
        env["PATH"] = os.pathsep.join(keep)
    return env


def _run(args, **kw):
    """运行控制台子进程时不弹黑框/不抢前台（打包成无控制台 GUI 时尤其关键）。"""
    kw.setdefault("stdin", subprocess.DEVNULL)
    kw.setdefault("capture_output", True)
    kw["creationflags"] = kw.get("creationflags", 0) | _NO_WIN
    return subprocess.run(args, **kw)


def log(msg: str) -> None:
    line = f"{time.strftime('[%H:%M:%S]')} {msg}"
    print(line, flush=True)
    # 打包 GUI 里 stdout 不存在：写文件 + 发到 GUI 日志总线，便于用户看到启动进度/排错
    try:
        p = os.path.join(ROOT, "logs", "launch_task.log")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass
    try:
        from sc import logbus
        logbus.emit("[启动] " + msg, "info")
    except Exception:
        pass


def game_running() -> bool:
    out = _run(["tasklist", "/FI", f"IMAGENAME eq {SHIPPING}", "/FO", "CSV", "/NH"],
               text=True).stdout
    return SHIPPING in out


def game_hwnd():
    return w32.find_window(title_sub="SilverPalace", exe=SHIPPING)


def click_start_via_uia() -> bool:
    """在启动器里用 UI Automation 找「开始游戏」按钮并点击；找不到就先恢复主窗口重试。"""
    from pywinauto import Desktop

    def _find_and_click() -> bool:
        found_btn = False
        for w in Desktop(backend="uia").windows():
            try:
                title = (w.window_text() or "").strip()
                if _is_internal_launcher_window(title):
                    # Calling restore()/set_focus() on these made the Qt
                    # observer/tray/1x1 helpers pop out as four extra
                    # interfaces beside the real launcher (2026-12-28).
                    continue
                pid = w.element_info.process_id
                out = _run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                           text=True).stdout
                if "SilverPalaceLauncher" not in out:
                    continue
                try:
                    if w.is_minimized():
                        log("启动器窗口最小化 → 恢复")
                        w.restore()
                        time.sleep(1.0)
                except Exception:
                    pass
                # 关键：启动器可能被别的窗口（如助手界面）盖住。不前置的话，
                # w32.click 点到的是最上层窗口，UIA 能“看见”按钮但游戏不会启动。
                try:
                    w.set_focus()
                except Exception:
                    pass
                try:
                    hwnd_w = int(getattr(w, "handle", 0) or 0)
                    if hwnd_w and not w32.is_foreground(hwnd_w):
                        w32.set_foreground(hwnd_w)
                except Exception:
                    pass
                time.sleep(0.35)
                names = []
                for c in w.descendants():
                    try:
                        t = (c.element_info.name or "").strip()
                        if t:
                            names.append(t)
                            if "开始游戏" in t.replace(" ", ""):
                                r = c.rectangle()
                                if r.right - r.left < 5 or r.bottom - r.top < 5:
                                    continue
                                if r.left < -3000 or r.top < -3000 or r.right > 20000 or r.bottom > 20000:
                                    # 最小化窗口的 UIA 坐标是 (-32000,-32000) 这类垃圾值，点了没用
                                    log(f"UIA「开始游戏」坐标在屏幕外 ({r.left},{r.top},{r.right},{r.bottom})，跳过")
                                    continue
                                cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2
                                log(f"UIA「开始游戏」@ ({cx},{cy})")
                                w32.click(cx, cy)
                                found_btn = True
                    except Exception:
                        pass
                log(f"UIA 窗口 {title!r} 文字: {' | '.join(names[:30])}")
            except Exception:
                pass
        return found_btn

    for attempt in range(3):
        if _find_and_click():
            return True
        if attempt < 2:
            # ① 先试 ShowWindow 恢复；② 不行就整个重启启动器（新实例主窗口必在前台）
            import ctypes.wintypes as wt

            user32 = ctypes.windll.user32

            @ctypes.CFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
            def cb(h, l):
                pid = wt.DWORD()
                user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                out = _run(["tasklist", "/FI", f"PID eq {pid.value}", "/FO", "CSV", "/NH"],
                           text=True).stdout
                if "SilverPalaceLauncher" in out:
                    n = user32.GetWindowTextLengthW(h)
                    buf = ctypes.create_unicode_buffer(n + 1)
                    user32.GetWindowTextW(h, buf, n + 1)
                    if _is_internal_launcher_window(buf.value):
                        return True
                    user32.ShowWindow(h, 9)  # SW_RESTORE
                    user32.SetForegroundWindow(h)
                return True
            user32.EnumWindows(cb, 0)
            time.sleep(1.5)
            if attempt == 1:
                try:
                    _restart_launcher()
                except Exception as e:
                    log(f"重启启动器失败: {e}")
                    break
    # OCR 兜底：PrintWindow 大窗口找按钮
    try:
        img = capture_window(7932876) if "capture_window" in globals() else None
    except Exception:
        img = None
    if img is not None and img.size:
        import cv2
        cv2.imwrite(os.path.join(SHOT, "launcher_ocr_fb.png"), img)
        for t2, _s, box in ocr.read(img, min_score=0.5):
            if "开始游戏" in t2.replace(" ", ""):
                class R2(ctypes.Structure):
                    _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long),
                                ("r", ctypes.c_long), ("b", ctypes.c_long)]
                rc = R2()
                ctypes.windll.user32.GetWindowRect(7932876, ctypes.byref(rc))
                cx = rc.l + box[0] + box[2] // 2
                cy = rc.t + box[1] + box[3] // 2
                log(f"OCR 兜底找到「开始游戏」，点 ({cx},{cy})")
                w32.click(cx, cy)
                return True
    return False


def find_launcher_exe() -> str | None:
    """启动器 exe 路径：设置页(launch.launcher_exe) → 本机默认 → 运行中的启动器进程 → 常见目录。"""
    try:
        from sc import config as _cfg
        p = ((_cfg.load().get("launch") or {}).get("launcher_exe") or "").strip()
        if p:
            return p if os.path.exists(p) else None
    except Exception:
        pass
    if os.path.exists(DEFAULT_LAUNCHER):
        return DEFAULT_LAUNCHER
    try:
        import psutil
        for pr in psutil.process_iter(["name", "exe"]):
            nm = (pr.info.get("name") or "").lower()
            ex = pr.info.get("exe") or ""
            if "silverpalacelauncher" in nm and ex and os.path.exists(ex):
                return ex
    except Exception:
        pass
    cands = []
    for root in ("F:\\", "D:\\", "C:\\"):
        try:
            cands += glob.glob(os.path.join(root, "SilverPalaceLauncherGlobal", "*",
                                            "SilverPalaceLauncherGlobal.exe"))
        except Exception:
            pass
    return sorted(cands)[-1] if cands else None


def _restart_launcher() -> bool:
    """杀掉并重新拉起启动器（管理员任务里跑），让主窗口回到前台。"""
    log("重启启动器…")
    exe = find_launcher_exe()
    if not exe or not os.path.exists(exe):
        log("没找到启动器路径：到助手「设置 → 游戏启动器路径」填写 SilverPalaceLauncherGlobal.exe")
        return False
    _run(["taskkill", "/IM", os.path.basename(exe), "/F"], text=True)
    # Launcher restart used to leave its old MonitorGlobal helper alive next
    # to the new launcher's monitor (two copies observed 2026-12-27).  Only
    # this explicit restart path cleans them; normal launch never kills them.
    try:
        _run(["taskkill", "/IM", "SilverPalaceMonitorGlobal.exe", "/F"], text=True)
    except Exception:
        pass
    time.sleep(3)
    subprocess.Popen([exe], cwd=os.path.dirname(exe), env=_clean_env())
    time.sleep(12)
    log("启动器已重启")
    return True


def launcher_running() -> bool:
    try:
        out = _run(["tasklist", "/FO", "CSV", "/NH"], text=True).stdout
        return "SilverPalaceLauncher" in out
    except Exception:
        return False


def launch_game_via_task(log=log) -> bool:
    """通过计划任务 SilverPalaceAutoLaunch 拉起游戏（管理员上下文、免 UAC）。"""
    import subprocess
    nw = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    q = subprocess.run(["schtasks", "/Query", "/TN", "SilverPalaceAutoLaunch"],
                       capture_output=True, text=True, creationflags=nw)
    if q.returncode != 0:
        log("计划任务 SilverPalaceAutoLaunch 未注册：先运行 python main.py launch 注册一次")
        return False
    r = subprocess.run(["schtasks", "/Run", "/TN", "SilverPalaceAutoLaunch"],
                       capture_output=True, text=True, creationflags=nw)
    ok = r.returncode == 0
    log("已请求启动游戏（进度见 logs/launch_task.log）" if ok
        else "启动请求失败：" + (r.stderr or r.stdout or "").strip())
    return ok


def start_launcher(exe: str | None = None) -> bool:
    """启动器没开时按配置路径/自动检测拉起它（给首次启动用）。"""
    exe = exe or find_launcher_exe()
    if not exe or not os.path.exists(exe):
        log("启动器未运行，也找不到启动器路径：到助手「设置 → 游戏启动器路径」填写")
        return False
    args = [exe]
    try:
        import shlex
        from sc import config as _cfg
        extra = str((_cfg.load().get("launch") or {}).get("extra_args") or "").strip()
        if extra:
            args += shlex.split(extra, posix=False)
    except Exception:
        pass
    try:
        subprocess.Popen(args, cwd=os.path.dirname(exe), env=_clean_env())
        log(f"已拉起启动器：{exe}" + ("（含追加参数）" if len(args) > 1 else ""))
        return True
    except Exception as e:  # noqa: BLE001
        log(f"拉起启动器失败：{e}")
        return False


def _click_tray_icon() -> bool:
    """在任务栏通知区域找白银之城/启动器图标并点击（Explorer 是普通权限，点得动）。"""
    from pywinauto import Desktop

    desktop = Desktop(backend="uia")
    candidates = []
    try:
        tray = desktop.window(class_name="Shell_TrayWnd")
        candidates.append(tray)
    except Exception:
        pass
    for tray in candidates:
        for c in tray.descendants():
            try:
                name = (c.element_info.name or "").strip()
                if ("白银" in name or "Silver" in name or "Palace" in name) and name != "":
                    r = c.rectangle()
                    cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2
                    log(f"托盘图标「{name}」@ ({cx},{cy})，双击")
                    w32.click(cx, cy)
                    w32.click(cx, cy)
                    return True
            except Exception:
                pass
    # 可能在溢出区：点 V 形展开再找
    try:
        for c in desktop.window(class_name="Shell_TrayWnd").descendants():
            nm = (c.element_info.name or "")
            if "显示隐藏" in nm or ("通知" in nm and "V" in nm) or "-chevron" in nm.lower():
                r = c.rectangle()
                w32.click((r.left + r.right) // 2, (r.top + r.bottom) // 2)
                time.sleep(1.2)
                break
        for w in desktop.windows():
            cls = w.element_info.class_name or ""
            if "NotifyIconOverflow" in cls or "ToolbarWindow" in cls:
                for c in w.descendants():
                    name = (c.element_info.name or "").strip()
                    if "白银" in name or "Silver" in name:
                        r = c.rectangle()
                        w32.click((r.left + r.right) // 2, (r.top + r.bottom) // 2)
                        log(f"溢出区托盘图标「{name}」已点击")
                        return True
    except Exception as e:
        log(f"溢出区查找失败: {e}")
    log("托盘里没找到白银之城图标")
    return False


def ocr_hits(img) -> list:
    """One OCR pass per frame, keeping boxes for page-specific actions."""
    try:
        return list(ocr.read(img, min_score=0.5))
    except Exception:
        return []


def ocr_texts(img) -> str:
    return " ".join(h[0] for h in ocr_hits(img))


def in_world(img, txt: str, hwnd: int | None = None) -> bool:
    # 标题画面 / 更新弹窗
    if "白银之城" in txt or "CLICK" in txt.upper().replace(" ", "") or "更新" in txt:
        return False
    # 先确认游戏窗口在画面最上层（否则 BitBlt 抓到的可能是盖在上面的别的窗口）
    if hwnd:
        try:
            x, y, w, h = w32.client_rect(hwnd)
            pt = w32.POINT(x + w // 2, y + h // 2)
            root = w32.user32.GetAncestor(w32.user32.WindowFromPoint(pt), 2)
            if root != hwnd:
                return False
        except Exception:
            pass
    # 世界画面的按键提示（分辨率无关）
    if "召唤马匹" in txt or "功能轮盘" in txt:
        return True
    from sc.vision import TemplateBank
    import cv2
    f = cv2.resize(img, (1538, 870), interpolation=cv2.INTER_AREA)
    return bool(TemplateBank().find(f, "world_minimap", 0.65))


def _network_family(hits, width: int, height: int):
    """Strict error-80 family verdict only (never generic transient dialogs)."""
    from sc.live_guard import match_network_dialog
    try:
        verdict = match_network_dialog(list(hits), int(width), int(height))
    except Exception:
        return None
    kind = str((verdict or {}).get("kind") or "")
    if kind.startswith("session_lost"):
        return verdict
    return None


def main() -> bool:
    """Run the launch chain; return True only after the world HUD was seen."""
    import cv2

    os.makedirs(SHOT, exist_ok=True)
    t0 = time.time()
    last_stage = None
    monthly = MonthlyCardFlow(click_interval=_MONTHLY_CLICK_INTERVAL)
    while time.time() - t0 < 600:
        if _stop.is_set():
            log("收到停止请求，结束启动流程")
            return False
        hwnd = game_hwnd()
        if not hwnd:
            if not game_running():
                # 首次启动/关掉了启动器：先按配置路径把启动器拉起来
                if not launcher_running():
                    if start_launcher():
                        time.sleep(12)
                started = False
                for _try in range(4):
                    if click_start_via_uia():
                        started = True
                        break
                    time.sleep(8)
                if not started:
                    log("UIA 没找到「开始游戏」（启动器没开或窗口还没起来）")
                    return False
                time.sleep(10)
            time.sleep(2)
            continue
        # 游戏窗口可能被其它窗口盖住：后续点击/截图判定都要求它在前台/可见
        try:
            if not w32.is_foreground(hwnd):
                w32.set_foreground(hwnd)
        except Exception:
            pass
        x, y, wd, ht = w32.client_rect(hwnd)
        if wd <= 100:
            time.sleep(2)
            continue
        img = w32.capture(x, y, wd, ht)
        if not img.size:
            time.sleep(2)
            continue
        mean = float(img.mean())
        stage = ("black" if mean < 5 else "dark" if mean < 40 else
                 "mid" if mean < 120 else "bright")
        hits = ocr_hits(img)
        txt = " ".join(h[0] for h in hits)

        # 真实断网现场（错误码 80）不是更新弹窗：复用守卫的严格识别与
        # 「确认一次 → 核实登录页 → 点击登入/标题 → 月卡提示 → 世界」状态机。
        # 只有专用 family 命中才进入；普通标题/登录/月卡/更新路径保持原样。
        if hits:
            from sc.live_guard import (
                GuardAbort, LiveGuard, NetworkReloginRecovered,
            )
            verdict = _network_family(hits, wd, ht)
            if verdict is not None:
                log("检测到错误码 80 断线提示：交由有界自动重登流程（确认一次→核实登录页→进入世界）")

                class _GuardClock:
                    def time(self):
                        return time.time()

                    def sleep(self, seconds):
                        time.sleep(seconds)

                def _capture_live():
                    im = w32.capture(x, y, wd, ht)
                    return im, ocr_hits(im)

                def _click_frame(cx, cy):
                    w32.click(x + int(cx), y + int(cy))

                guard = LiveGuard(log=log, clock=_GuardClock())
                try:
                    guard.service(_capture_live, click=_click_frame, initial=(img, hits))
                except NetworkReloginRecovered as exc:
                    log(f">>> 断线自动恢复已确认进入游戏世界：{exc.detail}")
                    try:
                        cv2.imwrite(os.path.join(SHOT, "launch_world.png"), img)
                    except Exception:
                        pass
                    return True
                except GuardAbort as exc:
                    log(f"断线自动恢复未完成（{exc.code}）：{exc.detail}")
                    return False

        if "更新已完成" in txt or "重新启动游戏" in txt:
            log("更新弹窗 → 确认并等待自动重启")
            pt = None
            for t2, _s, box in hits:
                if t2.strip() == "确认":
                    pt = (box[0] + box[2] // 2, box[1] + box[3] // 2)
                    break
            pt = pt or (wd // 2, int(ht * 0.855))
            w32.click(x + pt[0], y + pt[1])
            time.sleep(6)
            continue

        if in_world(img, txt, hwnd):
            log(f">>> 已进入游戏世界（t={time.time()-t0:.0f}s），完成！")
            cv2.imwrite(os.path.join(SHOT, "launch_world.png"), img)
            return True

        # 月卡每日首次登录是两段式：全屏月卡图例（剩余天数：N / 点击领取）
        # → 第一次点击 → 「获得月卡资源」奖励提示 → 第二次点击 → 主世界。
        # 旧流程既无这两段文案也无世界 HUD，会一直等到 600s 超时。
        legend = detect_monthly_card(img, hits)
        reward = None if legend is not None else detect_monthly_reward(img, hits)
        if legend is not None or reward is not None:
            stage = "legend" if legend is not None else "reward"
            item = legend if legend is not None else reward
            if monthly.take_click(stage, time.time()):
                cx, cy = item.click
                w32.click(x + cx, y + cy)
                if stage == "legend":
                    log(f"月卡每日登录图例：{item.describe()} → 第1次点击「{item.click_reason}」"
                        f"({cx},{cy})，等待获得月卡资源提示")
                    shot_name = "launch_monthly_card.png"
                else:
                    log(f"月卡奖励提示：{item.describe()} → 第2次点击「{item.click_reason}」"
                        f"({cx},{cy})，等待进入世界")
                    shot_name = "launch_monthly_reward.png"
                first_of_stage = (monthly.legend_clicks == 1 if stage == "legend"
                                  else monthly.reward_clicks == 1)
                if first_of_stage:
                    try:
                        cv2.imwrite(os.path.join(SHOT, shot_name), img)
                    except Exception:
                        pass
                time.sleep(2.5 if stage == "legend" else 2.0)
                continue
            # 同一提示的入场/退场动画仍在：只等待，绝不落入标题/登录分支误点。
            time.sleep(0.8)
            continue

        # 登录画面（右上「登入」、右下「退出」、左下版本号）：点「登入」
        # 判断与点击目标由 sc.relogin 提供，断线重登复用同一套已验证规则。
        step = _login_page_action(hits, wd, ht)
        if step["kind"] == "login":
            cx, cy = step["click"]
            w32.click(x + cx, y + cy)
            if step.get("button_found"):
                log(f"登录画面点击「{step.get('label')}」@ ({cx},{cy})")
            else:
                log("登录画面没找到「登入」按钮，点画面中心")
            time.sleep(4)
            continue

        # 标题画面：CLICK TO START（不在世界时每 15s 点一次中央）
        if step["kind"] == "title":
            if not hasattr(main, "_last_click") or time.time() - main._last_click > 15:
                cx, cy = step["click"]
                w32.click(x + cx, y + cy)
                main._last_click = time.time()
                log(f"标题画面点击 ({cx},{cy})")
                time.sleep(3)
                continue

        if stage != last_stage:
            log(f"t={time.time()-t0:4.0f}s {wd}x{ht} mean={mean:.0f} ({stage}) {txt[:80]}")
            cv2.imwrite(os.path.join(SHOT, f"launch_{stage}_{int(time.time()-t0):03d}.png"), img)
            last_stage = stage
            # 标题画面：CLICK TO START
            if "CLICK" in txt.upper().replace(" ", "") or (stage == "mid" and "白银之城" in txt):
                w32.click(x + wd // 2, y + int(ht * 0.55))
        time.sleep(2.0)
    log(f"超时未进入世界：{monthly.timeout_detail()}")
    return False

if __name__ == "__main__":
    main()
