"""BetterGI 风格的战斗脚本 DSL（白银之城版）。

每行一个角色的技能循环，示例：
    # 注释行
    默认  attack(0.35), attack(0.35), attack(0.35), e, attack(0.35), attack(0.35), q, wait(0.2), check

步骤语法：
    attack(秒)      连续普通攻击（左键点击），默认 0.3 秒
    charge(秒)      长按左键蓄力重击，默认 0.5 秒
    e / q           战技 / 绝技；e(hold) / q(hold) 为长按
    shift / dash(秒) 闪避（按住 Shift），默认 0.2 秒
    w(秒) a(秒) s(秒) d(秒)  移动
    switch(1-4)     切换角色（等价于按 1~4 键）
    key(键)         任意按键（如 space / f / tab）
    click           点击画面中央一次
    wait(秒)        等待，默认 0.3 秒
    ready           等待技能就绪（保守：等 1 秒）
    check           交给引擎重新判断战斗是否结束（原地无动作）
"""
from __future__ import annotations

import re
from dataclasses import dataclass

ACTIONS = {"attack", "charge", "e", "q", "shift", "dash", "w", "a", "s", "d",
           "switch", "key", "click", "wait", "check", "ready"}
_ACTION_RE = re.compile(r"^\s*([a-zA-Z]+)\s*(?:\(([^)]*)\))?\s*$")
_FIRST_ACTION_RE = re.compile(
    r"(?<![A-Za-z_])(attack|charge|wait|check|ready|click|switch|key|dash|shift|e|q|w|a|s|d)\b")


@dataclass
class Step:
    name: str
    arg: str | None = None

    def seconds(self, default: float = 0.3) -> float:
        try:
            if self.arg in (None, "", "hold"):
                return default
            return float(self.arg)
        except (TypeError, ValueError):
            return default


def parse_steps(text: str) -> list[Step]:
    steps: list[Step] = []
    for tok in re.split(r"[,，;；]", text):
        tok = tok.strip()
        if not tok:
            continue
        m = _ACTION_RE.match(tok)
        if not m:
            raise ValueError(f"无法解析步骤: {tok!r}")
        name = m.group(1).lower()
        if name not in ACTIONS:
            raise ValueError(f"未知动作: {name!r}")
        arg = m.group(2)
        arg = arg.strip() if arg is not None else None
        steps.append(Step(name, arg))
    return steps


def parse_text(text: str) -> dict[str, list[Step]]:
    """解析整份脚本，返回 {角色名: [Step...]}。名字缺省为「默认」。"""
    scripts: dict[str, list[Step]] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        m = _FIRST_ACTION_RE.search(line)
        if not m:
            continue
        label = line[:m.start()].strip(" :：").strip()
        name = label or "默认"
        steps = parse_steps(line[m.start():])
        if steps:
            scripts[name] = steps
    return scripts


def load(path: str) -> dict[str, list[Step]]:
    with open(path, encoding="utf-8") as f:
        return parse_text(f.read())


FALLBACK = [Step("attack", "0.35"), Step("attack", "0.35"), Step("e"), Step("attack", "0.35"),
            Step("attack", "0.35"), Step("q"), Step("wait", "0.2")]


def steps_for(scripts: dict[str, list[Step]], name: str | None = None) -> list[Step]:
    if name and name in scripts:
        return scripts[name]
    for k in ("默认", "default"):
        if k in scripts:
            return scripts[k]
    if scripts:
        return next(iter(scripts.values()))
    return list(FALLBACK)
