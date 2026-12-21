"""简化模式战斗 HUD 识别（720p）。

来源/依据：ok-sp（Els00Qan/ok-sp）combat.py（2026-12-17 版）与 README 的说明，已核对：
  * 游戏「设置 → 战斗」开启 **简化模式** 后，短按/长按普通攻击会按预设手法顺序自动连段；
    敌方攻击即将命中时会触发时间缓速并显示「应对提示」；
    再打开 辅助化解 / 进攻辅助 / 自动释放处决 / 自动释放大招 / 自动释放切人 后，E/Q/处决/切人由游戏自己放。
  * 战斗时：中键锁定一次，**持续按住左键**；只响应画面中下方临时闪现的
    「鼠标右键 + 化解」/「Shift + 闪避」提示（键帽+文字叠在一起）。
  * 右上角常驻的「锁定 / 化解 / 闪避Shift」只是图例，永远在，不能当提示。
  * 提示位置（1280x720）：x 604..676、y 449..508（玩家正下方）。
  * 另外还有黄光十字（化解）/ 红光十字（闪避）两种“星”预警（star / red_features 两个逻辑回归模型）。
本模块的函数是 ok-sp 里同名函数的移植（模板与权重文件就在 vendor/oksp_ref/ 下）。
"""
from __future__ import annotations

import json
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, "vendor", "oksp_ref")

_ANCHORS = None
_MODELS = None
_LOADED = False


def _load():
    global _ANCHORS, _MODELS, _LOADED
    if _LOADED:
        return
    import cv2  # noqa: F401  (确保 cv2 可用；实际只在函数里用)
    with np.load(os.path.join(REF, "combat_hud.npz")) as d:
        _ANCHORS = {k: d[k] for k in d.files}
    with np.load(os.path.join(REF, "simple_hud.npz"), allow_pickle=False) as d:
        _MODELS = {"simple_hud": d["mode_hud"], "simple_lesson": d["lesson"]}
    with np.load(os.path.join(REF, "tutorial_hud.npz")) as d:
        _MODELS["tutorial"] = d["title"]
    with open(os.path.join(REF, "combat_model.json"), encoding="utf-8") as f:
        _MODELS["guard"] = json.load(f)
    with open(os.path.join(REF, "red_model.json"), encoding="utf-8") as f:
        _MODELS["red"] = json.load(f)
    _LOADED = True


def to720(frame):
    """1538x870（或任意）BGR 帧 → 1280x720 灰度帧。"""
    import cv2
    img = frame
    if img.ndim == 3:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    else:
        gray = img
    h, w = gray.shape[:2]
    if (w, h) != (1280, 720):
        gray = cv2.resize(gray, (1280, 720), interpolation=cv2.INTER_AREA)
    return gray


# ---------------------------------------------------------------- HUD 是否在战斗
def hud_scores(gray):
    import cv2
    a = _ANCHORS
    rois = (gray[330:477, 1110:], gray[330:477, 1110:], gray[568:630, 1110:],
            gray[624:695, 1040:1185], gray[642:700, 490:600], gray[147:247, :82])
    return np.array([cv2.matchTemplate(r, a[k], cv2.TM_CCOEFF_NORMED).max()
                     for k, r in zip(("guard", "dash", "e", "q", "hp", "task"), rois)], dtype="f")


def defense_keys(gray):
    """右侧图例里「化解 / 闪避」两行的键位（常驻，用于核对键位；不触发动作）。"""
    import cv2
    roi = gray[330:477, 1110:]
    keys = {}
    for name, move, key in (("guard", "guard", "右键"), ("dash", "dodge", "Shift")):
        t = _ANCHORS[name]
        _min, score, _minl, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(roi, t, cv2.TM_CCOEFF_NORMED))
        if score < 0.58:
            continue
        h, w = t.shape
        patch = roi[y:y + h, x:x + w]
        if (cv2.matchTemplate(patch[:, :28], t[:, :28], cv2.TM_CCOEFF_NORMED)[0, 0] > 0.58 and
                cv2.matchTemplate(patch[:, 30:], t[:, 30:], cv2.TM_CCOEFF_NORMED)[0, 0] > 0.65):
            keys[move] = key
    return keys


def defense_prompt(gray):
    """画面中下方临时「键帽+文字」提示 → ('guard'|'dodge', (x,y))；没有 → ('', ()).

    只匹配 (604..676, 449..508) 这块（玩家正下方），右上角图例不在这个区域。
    """
    import cv2
    center = gray[449:508, 604:676]
    if center.shape[0] < 59 or center.shape[1] < 72:
        return "", ()
    matches = []
    for move in ("guard", "dodge"):
        for icon, text in zip(_ANCHORS["key_" + move], _ANCHORS["text_" + move]):
            h, w = icon.shape
            _min, score, _minl, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(center[:34], icon, cv2.TM_CCOEFF_NORMED))
            if score < 0.72 or center[y:y + h, x:x + w].std() < 18:
                continue
            cx = x + w // 2
            if abs(cx - 36) > 12:
                continue
            label = center[y + 20:y + 37, cx - 13:cx + 13]
            if label.size and cv2.matchTemplate(label, text, cv2.TM_CCOEFF_NORMED).max() >= 0.53:
                matches.append((move, (604 + cx, 449 + y + h // 2)))
                break
    return matches[0] if len(matches) == 1 else ("", ())


def active(gray):
    """是否在战斗中（模板法；ok-sp 原版 active()，含简化模式/教学关的判定）。"""
    import cv2
    guard, dash, e, q, hp, task = hud_scores(gray)
    if hp > 0.70 and max(guard, dash) > 0.49:
        label = cv2.matchTemplate(gray[310:388, 1110:1260], _MODELS["simple_hud"],
                                  cv2.TM_CCOEFF_NORMED).max()
        if label > 0.70 and (min(guard, dash) > 0.46 or
                             cv2.matchTemplate(gray[140:215, :235], _MODELS["simple_lesson"],
                                               cv2.TM_CCOEFF_NORMED).max() > 0.68):
            return True
    if not ((guard > 0.60 and dash > 0.55) or (guard > 0.46 and dash > 0.72 and task > 0.64)):
        return False
    if sum([e > 0.58, q > 0.56, hp > 0.70, task > 0.62]) >= 2:
        return True
    return bool(hp > 0.65 and cv2.matchTemplate(gray[130:250, :280], _MODELS["tutorial"],
                                                cv2.TM_CCOEFF_NORMED).max() > 0.67)


# ---------------------------------------------------------------- 黄光/红光十字（备选）
def predict(f, model):
    x = np.array(f, dtype=float)
    x[7] = min(x[7], 10.0)
    w = np.array(model["weights"])
    z = (x - model["mean"]) / model["std"]
    return float(1 / (1 + np.exp(-np.clip(z @ w[:-1] + w[-1], -35, 35))))


def cue(frame720_bgr):
    """黄/红光十字预警（ok-sp Guard.cue）：黄光→化解(右键)，红光→闪避(Shift)。返回 ('guard'|'dodge'|'', (x,y))。

    只在没有「键帽提示」时作补充；在简化模式里一般不用它。
    """
    import cv2
    if frame720_bgr.ndim != 3:
        return "", ()
    img = frame720_bgr
    # ---- red features
    roi = img[36:612, 128:1152]
    b, g, r = cv2.split(roi)
    mask = cv2.inRange(roi, (56, 0, 211), (226, 185, 255))
    mask &= (cv2.subtract(r, g) > 64).astype("uint8")
    if cv2.countNonZero(mask) >= 500:
        horiz = cv2.boxFilter(mask, cv2.CV_32F, (321, 1), borderType=cv2.BORDER_CONSTANT)
        vert = cv2.boxFilter(mask, cv2.CV_32F, (1, 291), borderType=cv2.BORDER_CONSTANT)
        score = cv2.dilate(horiz, np.ones((15, 1), np.uint8)) * cv2.dilate(vert, np.ones((1, 15), np.uint8))
        _min, s, _minl, (x, y) = cv2.minMaxLoc(score)
        if s >= 0.02:
            l = mask[max(0, y - 16):y + 17, max(0, x - 170):max(0, x - 35)]
            rt = mask[max(0, y - 16):y + 17, x + 35:x + 171]
            top = mask[max(0, y - 155):max(0, y - 35), max(0, x - 16):x + 17]
            bot = mask[y + 35:y + 156, max(0, x - 16):x + 17]
            arms = [(a.max(axis=k) > 0).sum() / n if a.size else 0
                    for a, k, n in [(l, 0, 135), (rt, 0, 136), (top, 1, 120), (bot, 1, 121)]]
            core = roi[max(0, y - 54):y + 55, max(0, x - 54):x + 55]
            glint = cv2.inRange(core, (155, 144, 241), (255, 255, 255))
            fs = [s, max(horiz[max(0, y - 7):y + 8, x]), max(vert[y, max(0, x - 7):x + 8]),
                  min(arms), np.mean(arms), cv2.countNonZero(glint) / 10000, sorted(arms)[1], max(arms)]
            f = np.array(fs, "f")
            if f[3] > 0.21 and f[4] > 0.52 and predict(f, _MODELS["red"]) >= 0.53:
                return "dodge", (x + 128, y + 36)
    # ---- gold star
    b, g, r = cv2.split(roi)
    bright = ((r > 235) & (g > 217) & (b > 95)).astype(np.float32)
    line_x = cv2.boxFilter(bright, -1, (309, 1), borderType=cv2.BORDER_CONSTANT)
    line_y = cv2.boxFilter(bright, -1, (1, 277), borderType=cv2.BORDER_CONSTANT)
    score = cv2.dilate(line_x, np.ones((7, 1), np.uint8)) * cv2.dilate(line_y, np.ones((1, 7), np.uint8))
    _min, strength, _minl, (x, y) = cv2.minMaxLoc(score)
    if strength < 0.023:
        return "", ()
    xx, yy = np.ogrid[-128:129, -128:129]
    radius = xx * xx + yy * yy
    msk = radius < 128 ** 2
    crop = roi[max(0, y - 128):y + 129, max(0, x - 128):x + 129]
    m = msk[max(0, 128 - y):max(0, 128 - y) + crop.shape[0], max(0, 128 - x):max(0, 128 - x) + crop.shape[1]]
    bh, gh, rh = [c.astype("i") for c in cv2.split(crop)]
    warm = (rh > 224) & (gh > 178) & (rh - bh > 36) & (rh - gh < 54)
    white = (bh > 218) & (gh > 245) & (rh > 245)
    orange = (rh > 220) & (rh - gh > 62)
    gold = (rh > 235) & (gh > 211) & (rh - bh > 32) & (rh - gh < 42)

    def frac(a):
        return np.count_nonzero(a & m) / m.sum()

    rows = line_x[max(0, y - 4):y + 5, x].max()
    cols = line_y[y, max(0, x - 4):x + 5].max()
    f = np.array([strength, rows, cols, frac(warm), frac(white), frac(orange), frac(gold),
                  frac(gold) / (frac(orange) + 0.03)], "f")
    if bool(f[1] > 0.54 and f[2] > 0.55 and f[3] > 0.025 and f[6] > 0.009 and predict(f, _MODELS["gold"]) >= 0.60):
        return "guard", (x + 128, y + 36)
    return "", ()


_load()
