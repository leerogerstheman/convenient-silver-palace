"""注册（并启动）SilverPalace 自动启动计划任务。需管理员运行一次。

之后任何进程都可以 `schtasks /Run /TN SilverPalaceAutoLaunch` 无弹窗启动游戏。
"""
from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
TASK = "SilverPalaceAutoLaunch"


def main() -> None:
    cmd = f'"{PY}" "{os.path.join(ROOT, "tasks", "launch_task.py")}"'
    r = subprocess.run(
        ["schtasks", "/Create", "/TN", TASK, "/TR", cmd,
         "/SC", "ONCE", "/ST", "00:00", "/RL", "HIGHEST", "/F"],
        capture_output=True, text=True)
    print("create:", r.returncode, (r.stdout or r.stderr).strip())
    if r.returncode != 0:
        sys.exit(1)
    r = subprocess.run(["schtasks", "/Run", "/TN", TASK], capture_output=True, text=True)
    print("run:", r.returncode, (r.stdout or r.stderr).strip())


if __name__ == "__main__":
    main()
