"""截图保留策略（方案 A）：自动清理 shots/ 里超过 N 天的“程序生成”截图。

规则：
  * shots/ 根目录：只删文件名命中 GENERATED_PREFIXES、扩展名是图片的文件；
    文档/用户手动放的图（ui_*.png、qt_gui.png、hud_right_zoom.png、team_sw_montage.png、
    team_wheel_zoom2.png、warn_montage.png 以及任何不认识的命名）一律不碰。
  * 批次目录：shots/af_frames、shots/combat_mon、shots/gacha_dbg（本程序专用）里的图片；
    非图片（index.jsonl 等）不删。
  * 默认保留最近 7 天（config: shots.keep_days）；shots.auto_cleanup=False 可关闭。
  * 只清 mtime 早于截止时间的文件；新文件/手动文件保留。
  * 不会递归清理其它未知子目录。
"""
from __future__ import annotations

import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "shots")
IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

# 当前 GUI / 任务会产生的前缀（用户手动放的其它命名不会被清）
GENERATED_PREFIXES = (
    "daily_", "daily_err_", "ex_", "probe_", "settle_", "launch_", "launcher_", "combat_",
    "shot_", "audit_", "tut_", "af_", "title_", "lilian_", "settings_", "roaming_", "roam_",
    "job_", "pomu_", "xingling_", "signin_", "mail_", "reward_", "stamina_", "state_",
    "menu_", "login_", "map_", "tab_", "walk_", "click_", "hover_", "post_", "dbg_", "ct_",
    "paradigm_", "motive_", "teleport_", "todo_", "touch_click", "set_", "elev_state",
    "after_", "before_", "key_", "gp_", "world_", "hud_", "hp_", "train_", "hub_", "qt_",
)
GENERATED_EXACT = {
    "selftest", "up", "back", "now", "grid", "page", "exit", "agenda", "hotel", "estate",
    "gui", "printwindow", "tour_up", "tray_area", "minimap_zoom", "night_start", "fg_now",
    "uac_check", "live_state", "ddtest", "launch_", "walk_end", "back_world",
}
# 旧调试图（清单缺失时按名字兜底；已由 .managed.json 覆盖的以清单为准）
GENERATED_PREFIXES += ("exp", "train", "team_sw_", "team_test_", "team_b", "hub", "qt_")
MANIFEST_FILE = ".managed.json"
# 即使命中前缀也必须保留（文档/说明里引用的图）
PROTECTED_NAMES = {
    "qt_gui.png", "hud_right_zoom.png", "team_sw_montage.png", "team_wheel_zoom2.png",
    "warn_montage.png",
}
MANAGED_SUBDIRS = ("af_frames", "combat_mon", "gacha_dbg")


def _rel(path: str, shots_dir: str) -> str:
    return os.path.relpath(path, shots_dir).replace(os.sep, "/")


# 保存截图时的隐私遮挡：左下角 UID/延迟所在条带（按 1538x870 基准比例）
UID_MASK_X = 400
UID_MASK_BOTTOM = 38


def mask_uid(img):
    """返回遮挡了左下角 UID/延迟区域的图像副本（0.75x 等缩放图按比例算）。"""
    try:
        if img is None:
            return img
        out = img.copy()
        h, w = out.shape[:2]
        if w <= 0 or h <= 0:
            return out
        x1 = min(w, int(round(w * UID_MASK_X / 1538.0)))
        y0 = max(0, h - int(round(h * UID_MASK_BOTTOM / 870.0)))
        out[y0:h, 0:x1] = 0
        return out
    except Exception:
        return img


def uid_mask_enabled() -> bool:
    """config: shots.mask_uid（默认开）；环境变量 SP_MASK_UID=0 可临时关闭。"""
    if os.environ.get("SP_MASK_UID") == "0":
        return False
    try:
        from sc import config as _cfg
        return bool((_cfg.load().get("shots") or {}).get("mask_uid", True))
    except Exception:
        return True


def is_program_generated(path: str, shots_dir: str = SHOTS,
                         manifest: set[str] | None = None) -> bool:
    name = os.path.basename(path)
    ext = os.path.splitext(name)[1].lower()
    if ext not in IMG_EXTS:
        return False
    if name in PROTECTED_NAMES or name.lower().startswith("ui_"):
        return False
    rel = _rel(path, shots_dir)
    parts = rel.split("/")
    if len(parts) > 1:
        if parts[0] not in MANAGED_SUBDIRS:
            return False
    if manifest and rel in manifest:
        return True
    if len(parts) > 1:
        return True
    stem = os.path.splitext(name)[0]
    if stem in GENERATED_EXACT:
        return True
    return any(name.startswith(p) for p in GENERATED_PREFIXES)


def _load_manifest(shots_dir: str) -> set[str]:
    try:
        import json
        with open(os.path.join(shots_dir, MANIFEST_FILE), encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and isinstance(data.get("files"), list):
            return set(str(x) for x in data["files"])
    except Exception:
        pass
    return set()


def _save_manifest(shots_dir: str, names: set[str]) -> None:
    try:
        import json
        with open(os.path.join(shots_dir, MANIFEST_FILE), "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "files": sorted(names)}, fh, ensure_ascii=False, indent=1)
    except Exception:
        pass


def seed_manifest(shots_dir: str | None = None, log=None) -> int:
    """一次性把现有截图登记为“程序生成的”（跳过文档/UI 保护名与未知子目录）。"""
    shots_dir = shots_dir or SHOTS
    names: set[str] = set()
    for d in [shots_dir] + [os.path.join(shots_dir, x) for x in MANAGED_SUBDIRS]:
        if not os.path.isdir(d):
            continue
        for ent in os.scandir(d):
            if not ent.is_file():
                continue
            name = ent.name
            if os.path.splitext(name)[1].lower() not in IMG_EXTS:
                continue
            if name in PROTECTED_NAMES or name.lower().startswith("ui_"):
                continue
            names.add(_rel(ent.path, shots_dir))
    _save_manifest(shots_dir, names)
    if log is not None:
        try:
            log(f"截图清单已登记 {len(names)} 张旧图")
        except Exception:
            pass
    return len(names)


def cleanup_old_shots(shots_dir: str | None = None, keep_days: float = 7.0,
                      now: float | None = None, dry: bool = False, log=None) -> dict:
    shots_dir = shots_dir or SHOTS
    cutoff = (now if now is not None else time.time()) - float(keep_days) * 86400.0
    manifest = _load_manifest(shots_dir)
    removed: list[str] = []
    freed = 0
    kept = 0
    candidates = 0
    dirs = [shots_dir] + [os.path.join(shots_dir, d) for d in MANAGED_SUBDIRS]
    for d in dirs:
        if not os.path.isdir(d):
            continue
        try:
            items = list(os.scandir(d))
        except OSError:
            continue
        for ent in items:
            try:
                if not ent.is_file():
                    continue
                path = ent.path
                if not is_program_generated(path, shots_dir, manifest=manifest):
                    continue
                candidates += 1
                if ent.stat().st_mtime >= cutoff:
                    kept += 1
                    continue
                if not dry:
                    os.remove(path)
                rel = _rel(path, shots_dir)
                removed.append(rel)
                freed += ent.stat().st_size
            except OSError:
                continue
    if manifest and removed and not dry:
        manifest.difference_update(removed)
        _save_manifest(shots_dir, manifest)
    res = {"removed": removed, "removed_count": len(removed), "kept": kept,
           "candidates": candidates, "freed_bytes": freed, "dry": dry, "keep_days": keep_days}
    if log is not None:
        try:
            mb = freed / (1024 * 1024)
            log(f"截图清理：保留最近 {keep_days:g} 天，扫描候选 {candidates} 张，"
                f"删除 {len(removed)} 张（释放 {mb:.1f} MB），保留 {kept} 张"
                + ("（干跑，未删除）" if dry else ""))
        except Exception:
            pass
    return res


def auto_cleanup(shots_dir: str | None = None, cfg: dict | None = None, log=None,
                 force: bool = False, save_log: bool = True) -> dict:
    """读 config 的 shots 策略并执行清理；返回清理结果（skip=True 表示关闭）。"""
    if cfg is None:
        try:
            from sc import config as _cfg
            cfg = _cfg.load()
        except Exception:
            cfg = {}
    scfg = (cfg or {}).get("shots") or {}
    if not force and not scfg.get("auto_cleanup", True):
        return {"skip": True, "removed_count": 0, "removed": [], "freed_bytes": 0}
    days = float(scfg.get("keep_days", 7) or 7)
    res = cleanup_old_shots(shots_dir=shots_dir, keep_days=days, log=log)
    if save_log and res.get("removed_count"):
        try:
            log_dir = os.path.join(ROOT, "logs")
            os.makedirs(log_dir, exist_ok=True)
            with open(os.path.join(log_dir, "shots_cleanup.log"), "a", encoding="utf-8") as fh:
                fh.write(time.strftime("%Y-%m-%d %H:%M:%S") + f" keep_days={days:g} "
                         f"removed={res['removed_count']} freed={res['freed_bytes']} "
                         + " ".join(res["removed"][:50]) + "\n")
        except Exception:
            pass
    return res
