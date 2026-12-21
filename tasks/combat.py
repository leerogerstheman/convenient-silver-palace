"""战斗相关：观战采样（先把战斗界面拍下来，再写自动战斗）。"""
from __future__ import annotations

import json
import os
import time

import cv2
import numpy as np

from sc import stop as _stop
from sc.actions import Actions
from sc.game import BASE_H, BASE_W
from sc.screens import detect
from sc.shots_cleanup import mask_uid, uid_mask_enabled

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def monitor_combat(g, seconds: float = 3600.0, interval: float = 0.30, outdir: str | None = None) -> int:
    """持续监测（只截图，绝不点击/按键）：画面变化就存档，并记录场景时间线。

    产物（默认 shots/combat_mon/）：
      live.jpg     每次采样的最新画面（覆盖写）
      index.jsonl  每个存档帧：时间/文件名/状态/帧间差
      *.jpg        关键帧（按 epoch 毫秒命名）
    """
    a = Actions(g)
    out = outdir or os.path.join(ROOT, "shots", "combat_mon")
    os.makedirs(out, exist_ok=True)
    live = os.path.join(out, "live.jpg")
    idx_path = os.path.join(out, "index.jsonl")
    a.log(f"持续监测开始：最长 {seconds:.0f}s，每 {interval}s 采样，变化才存档 -> {out}")

    end = time.time() + seconds
    prev_gray = None
    state = None
    last_state_saved = None
    last_save = 0.0
    n = 0
    saved = 0
    next_alive = time.time() + 60
    idx = open(idx_path, "a", encoding="utf-8")
    try:
        while time.time() < end:
            if _stop.is_set():
                a.log("收到停止请求，结束战斗监测")
                break
            t0 = time.time()
            try:
                raw = g.raw(focus=False)  # never steal focus
            except Exception as e:  # noqa: BLE001
                a.log(f"截图失败: {e}")
                time.sleep(0.5)
                continue
            visible = g.is_foreground() or g.is_visible()
            if raw.shape[1] == BASE_W and raw.shape[0] == BASE_H:
                frame = raw
            else:
                frame = cv2.resize(raw, (BASE_W, BASE_H), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(cv2.resize(frame, (192, 108)), cv2.COLOR_BGR2GRAY)
            diff = 0.0 if prev_gray is None else float(np.mean(cv2.absdiff(gray, prev_gray)))
            prev_gray = gray

            if n % 3 == 0 or state is None:
                state = detect(g, frame)

            try:
                if uid_mask_enabled():
                    frame = mask_uid(frame)
                cv2.imwrite(live, frame, [cv2.IMWRITE_JPEG_QUALITY, 88])
            except Exception:
                pass

            now = time.time()
            changed = diff > 2.5
            transition = state != last_state_saved
            if visible and (changed or transition or now - last_save >= 10.0):
                name = f"{int(now * 1000)}_{state}.jpg"
                out_frame = mask_uid(frame) if uid_mask_enabled() else frame
                cv2.imwrite(os.path.join(out, name), out_frame,
                            [cv2.IMWRITE_JPEG_QUALITY, 82])
                idx.write(json.dumps({
                    "t": time.strftime("%H:%M:%S", time.localtime(now)),
                    "ts": round(now, 2),
                    "file": name,
                    "state": state,
                    "diff": round(diff, 2),
                }, ensure_ascii=False) + "\n")
                idx.flush()
                last_save = now
                last_state_saved = state
                saved += 1

            if time.time() >= next_alive:
                a.log(f"监测中… 采样 {n} 帧，存档 {saved} 张，当前状态 {state}")
                next_alive = time.time() + 60
            n += 1
            iv = 0.18 if state == "unknown" else interval
            time.sleep(max(0.0, iv - (time.time() - t0)))
    finally:
        idx.close()
        a.log(f"监测结束：采样 {n} 帧，存档 {saved} 张")
    return saved


def watch_combat(g, seconds: float = 60.0, interval: float = 0.5) -> int:
    """只截图不点击：你去打一架，这里连续采样战斗画面。"""
    a = Actions(g)
    a.log(f"观战采样开始：{seconds:.0f}s，每 {interval}s 一张（不会点击任何东西）")
    end = time.time() + seconds
    i = 0
    while time.time() < end:
        if _stop.is_set():
            a.log("收到停止请求，结束观战采样")
            break
        try:
            a.shot_jpg(f"combat_{i:03d}")
        except Exception as e:  # noqa: BLE001
            a.log(f"截图失败: {e}")
        i += 1
        time.sleep(interval)
    a.log(f"观战结束，共 {i} 张 -> shots/combat_*.jpg（小图）")
    return i
