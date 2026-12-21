"""计划任务入口（管理员）：把 stdout 重定向到日志，然后执行任务。

- 存在 probe.flag：执行 elev_job.txt 指向的脚本（或默认 tools/coldstart_test.py），
  输出写到 logs/elev_<脚本名>.log，结束时打印 [[DONE]]/[[FAIL]] 哨兵。
- 否则：执行正常的「启动游戏」流程，输出写到 logs/launch_task.log。
"""
from __future__ import annotations

import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "logs")


def main() -> None:
    os.makedirs(LOG, exist_ok=True)
    try:
        from sc import w32 as _w32
        _w32.set_dpi_aware()  # 物理像素坐标，和 UIA 一致
    except Exception:
        pass
    # 隐藏任务进程的控制台窗口，别抢游戏的前台
    try:
        import ctypes
        ch = ctypes.windll.kernel32.GetConsoleWindow()
        if ch:
            ctypes.windll.user32.ShowWindow(ch, 0)
    except Exception:
        pass

    flag = os.path.join(ROOT, "probe.flag")
    if os.path.exists(flag):
        try:
            os.remove(flag)
        except OSError:
            pass
        target = ""
        jobf = os.path.join(ROOT, "elev_job.txt")
        if os.path.exists(jobf):
            try:
                target = open(jobf, encoding="utf-8").read().strip()
            except OSError:
                target = ""
        if not target or not os.path.exists(target):
            target = os.path.join(ROOT, "tools", "coldstart_test.py")
        base = os.path.splitext(os.path.basename(target))[0]
        jf = open(os.path.join(LOG, f"elev_{base}.log"), "w", encoding="utf-8", errors="replace")
        sys.stdout = jf
        sys.stderr = jf
        try:
            src = open(target, encoding="utf-8").read()
            g = {"__name__": "__main__", "__file__": target}
            exec(compile(src, target, "exec"), g)
            print("[[DONE]]", flush=True)
        except BaseException:
            traceback.print_exc()
            print("[[FAIL]]", flush=True)
        finally:
            try:
                jf.flush()
                jf.close()
            except Exception:
                pass
        return

    lf = open(os.path.join(LOG, "launch_task.log"), "a", encoding="utf-8", errors="replace")
    sys.stdout = lf
    sys.stderr = lf
    try:
        from tasks.launch import main as launch_main
        launch_main()
        print("[[DONE]]", flush=True)
    except BaseException:
        traceback.print_exc()
        print("[[FAIL]]", flush=True)
    finally:
        try:
            lf.flush()
            lf.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
