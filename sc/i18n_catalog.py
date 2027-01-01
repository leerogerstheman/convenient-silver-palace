"""English catalog for the assistant UI (source keys are Chinese literals)."""
from __future__ import annotations

EN: dict[str, str] = {
    # ---------------- shell / navigation
    "Convenient Silver Palace · 每日助手": "Convenient Silver Palace · Daily Assistant",
    "Convenient Silver Palace": "Convenient Silver Palace",
    # legacy titles kept so old configs/screenshots/log comparisons still map
    "Silver Palace 每日助手": "Silver Palace Daily Assistant",
    "SILVER PALACE · 每日助手": "SILVER PALACE · DAILY ASSISTANT",
    "显示窗口": "Show window",
    "立即每日": "Run Daily Now",
    "退出": "Exit",
    "拖动此处或窗口边缘可调整大小": "Drag here or a window edge to resize",
    "调整窗口大小": "Resize window",
    "概览": "Overview", "每日": "Daily", "任务": "Tasks", "抽卡": "Gacha",
    "工具": "Tools", "地图": "Map", "日志": "Logs", "设置": "Settings",
    "常规": "General",
    "以管理员重启": "Restart as administrator",
    "● 管理员：否": "● Admin: No",
    "● 管理员：是": "● Admin: Yes",
    "就绪": "Ready",
    "检测中…": "Checking…",
    "上次运行": "Last run",
    "游戏窗口": "Game window",
    "当前画面": "Current screen",
    "权限": "Permissions",
    "实时画面": "Live preview",
    "等待画面…": "Waiting for frame…",
    "快捷操作": "Quick actions",
    "提示": "Tips",
    "说明": "Notes",
    "运行日志": "Run log",
    "清空": "Clear",
    "保存": "Save",
    "浏览…": "Browse…",
    "简体中文": "简体中文 (Chinese)",
    "跟随系统": "Follow system",
    "English": "English",
    # ---------------- status / dynamic
    "界面就绪 · F5 每日流程 · F6 干跑分析 · F8 停止任务":
        "UI ready · F5 Run Daily · F6 Dry run · F8 Stop task",
    "已连接": "Connected",
    "未找到": "Not found",
    "先打开 SilverPalace": "Start SilverPalace first",
    "管理员": "Administrator",
    "普通权限": "Standard user",
    "可以点击": "Can send clicks",
    "鼠标会被拦截": "Mouse input will be blocked",
    "本次会话": "This session",
    "窗口被遮挡": "Window occluded",
    "移开助手或开启自动最小化": "Move the assistant aside or enable auto-minimize",
    "主菜单": "Main menu", "主菜单·第2页": "Main menu · page 2",
    "Agenda": "Agenda", "City Roaming": "City Roaming",
    "游戏世界": "Game world", "加载中": "Loading", "大地图": "World map",
    "地产": "Property", "说明页": "Info page", "未识别": "Not recognized",
    "月卡登录图例": "Monthly card notice", "月卡奖励提示": "Monthly card reward",
    "正在执行…": "Running…", "正在停止…": "Stopping…",
    "当前没有运行中的任务": "No task is currently running",
    "停止按钮": "Stop button",
    "画面被窗口遮挡\n（把助手窗口移开，或开启“运行时最小化”）":
        "Preview is covered\n(Move this window aside or enable auto-minimize)",
    # ---------------- overview
    "⏻  启动游戏（计划任务，免 UAC）": "⏻  Launch game (scheduled task, no UAC)",
    "⚡  一键：启动 → 进世界 → 每日流程": "⚡  One-click: launch → enter world → daily flow",
    "▶  立即执行每日流程": "▶  Run daily flow now",
    "◇  干跑分析（不点击）": "◇  Dry run (no clicks)",
    "◈  环境自检": "◈  Self-check",
    "■  停止当前任务（F8）": "■  Stop current task (F8)",
    "游戏以管理员运行，点击需要管理员权限。\n"
    "首次使用建议先「干跑分析」确认识别正确。\n"
    "「启动游戏」走已注册的计划任务（SilverPalaceAutoLaunch），"
    "首次需运行 python main.py launch 注册一次。":
        "The game runs as administrator, so sending clicks requires admin rights.\n"
        "For the first run, use \"Dry run\" to verify screen recognition.\n"
        "\"Launch game\" uses the registered task (SilverPalaceAutoLaunch); "
        "run \"python main.py launch\" once if it is not registered.",
    # ---------------- daily plan
    "每日执行计划": "Daily run plan",
    "在这里勾选今天要执行的项目。点「开始每日」只执行已勾选的日常步骤和采集路线；"
    "想只按预设路线采集，点路线区的「只运行选中的采集路线」。程序不会购买、充值、分解或出售。":
        "Tick what should run today. \"Run Daily\" executes only the ticked daily steps and gathering routes. "
        "To gather with presets only, use \"Run selected routes only\" in the route section. "
        "The assistant never purchases, tops up, salvages, or sells.",
    "全选步骤": "Select all steps",
    "清空步骤": "Clear steps",
    "① 日常步骤（可多选）": "1. Daily steps (multi-select)",
    "② 采集路线（预设 · 可多选）": "2. Gathering routes (presets · multi-select)",
    "③ 运行": "3. Run",
    "① 查看游戏内今日待办（只读）": "1. Game day's to-do list (read-only)",
    "② 单独执行某项（立即开始）": "2. Run one task immediately",
    "领取邮件": "Claim mail",
    "打开邮件页并点「领取全部」。": "Open Mail and click \"Claim All\".",
    "每日签到": "Daily sign-in",
    "城中大事 → 开幕签到 → 领取。": "City Events → Opening Sign In → Claim.",
    "城中大事 → 开幕签到 → 领取；当前版本开幕签到已结束时自动改领十四日推演。":
        "City Events → Opening Sign In → Claim (if Opening Sign In has ended, claim the current Fourteen-Day sign-in instead).",
    "十四日推演签到": "Fourteen-Day Deduction sign-in",
    "城中大事 → 十四日推演 → 领取。": "City Events → Fourteen-Day Deduction → Claim.",
    "城中大事补领（实验）": "City Events extras (experimental)",
    "逐个活动页尝试领取；默认关闭，未完整验证。":
        "Try claiming on every event tab; off by default and not fully verified.",
    "送礼": "Send gift",
    "今日待办有送礼任务时送 1 次；角色用同谋上次档案，礼物规则见下方。":
        "Send once when today's to-do has a gift task; uses the last accomplice profile. Gift rules below.",
    "商店（只看不买）": "Store (look only, never buy)",
    "打开商店后退出，不进行任何购买。": "Open the Store and leave without buying anything.",
    "城中漫游 · 领取已完成任务": "City Roaming · claim completed tasks",
    "只领已完成任务奖励与活跃档位礼包，不点「前往」。":
        "Claim completed-task rewards and activity-tier gifts only; never clicks \"Go\".",
    "城中漫游 · 快速冲 100": "City Roaming · rush to 100",
    "执行房产证券/送礼/绝技等任务，达到 100 活跃即停；会消耗精力和 1 份礼物。":
        "Run property stocks / gift / ultimate tasks and stop at 100 activity; spends stamina and one gift.",
    "地产收益": "Property income",
    "领取城市地产当前可领取的收益。": "Claim the currently available City Property income.",
    "侦探行令": "Detective Warrant",
    "领取行录、纪事中可领取的奖励。": "Claim available rewards in the warrant records.",
    "破幕（抽卡）记录录入": "Revelation (gacha) history import",
    "逐页 OCR 4 个卡池并写入本地记录，约 4 分钟；默认关闭。":
        "OCR all four banners page by page into the local history (about 4 minutes); off by default.",
    "送礼偏好（角色走「同谋」上次查看的档案）":
        "Gift preference (uses the last profile opened under \"Accomplice\")",
    "礼物": "Gift",
    "最低默契（默认 ≤400）": "Lowest affinity (default ≤400)",
    "优先指定礼物（找不到→最低默契）": "Prefer a gift (fallback: lowest affinity)",
    "只送指定礼物（找不到→跳过不送）": "Only the specified gift (skip if missing)",
    "指定礼物名，如 永生花束（优先/只送模式生效）":
        "Gift name, e.g. 永生花束 (used by Prefer/Only modes)",
    "默认自动选默契增量最低且不超过 400 的可用礼物，避免 +1000 的特殊礼；"
    "「优先指定」或「只送指定」模式下，明确指定的礼物允许超过 400 默契。":
        "By default it picks the available gift with the lowest affinity gain at or below 400, "
        "avoiding +1000 special gifts. In Prefer/Only modes an explicitly named gift may exceed 400.",
    "还没有路线预设。可用命令行 route-plan / route-record 生成 routes/*.json。":
        "No route presets yet. Use the CLI commands route_plan / route_record to create routes/*.json.",
    "路线由网站点位筛选 + 一次实机录制生成。勾选后按预设顺序自动传送到图钉、"
    "走到采集点并按 F 拾取；不是按网站坐标猜直线。":
        "Routes come from website point selection plus one in-game recording. When ticked, the assistant "
        "teleports to the pin, walks the recorded waypoints and presses F. It does not guess straight lines from map coordinates.",
    "也可以在「开始每日」时连同已勾选的日常步骤一起执行。":
        "It can also run together with the ticked daily steps when you press \"Run Daily\".",
    "▶  只运行选中的采集路线": "▶  Run selected routes only",
    "▶  开始每日（按勾选）": "▶  Run Daily (checked items)",
    "干跑（不操作）": "Dry run (no actions)",
    "只冲100（最快）": "Fast 100 only (fastest)",
    "开始每日 = 已勾选的日常步骤 → 已勾选的采集路线。":
        "Run Daily = ticked daily steps → ticked gathering routes.",
    "每天定时执行": "Run on schedule",
    "选择定时小时（00–23）": "Choose scheduled hour (00–23)",
    "选择定时分钟（00–59）": "Choose scheduled minute (00–59)",
    "· 勾选结果会保存，下次打开仍保留；只执行勾选的项目。\n"
    "· 干跑只做识别与计划分析，不点击、不移动；会验证已选路线文件但不会进入游戏执行。\n"
    "· 运行日志、截图和 report_*.md 报告保存在 logs/ 与 shots/。":
        "· Ticks are saved and restored next time; only ticked items run.\n"
        "· A dry run only recognizes screens and plans; it does not click or move, and validates selected route files without playing them.\n"
        "· Logs, screenshots and report_*.md files are saved under logs/ and shots/.",
    "材料": "Material", "区域": "Region",
    "不按上方勾选，直接执行城中漫游冲 100：达到 100 活跃即停，会消耗资源。":
        "Ignores the ticks above and rushes City Roaming to 100 activity; stops at 100 and spends resources.",
    "尚未勾选任何项目。请勾选日常步骤或采集路线。":
        "Nothing is ticked. Select daily steps or gathering routes.",
    "已选 {ns} 个日常步骤、{nr} 条采集路线。":
        "Selected: {ns} daily steps, {nr} gathering routes. ",
    "日常步骤（{n}）：{names}": "Daily steps ({n}): {names}",
    "采集路线（{n}）：{names}": "Gathering routes ({n}): {names}",
    "将执行：": "Will run: ",
    "、": ", ", "；": "; ",
    "没有勾选任何日常步骤或采集路线。": "No daily steps or gathering routes are selected.",
    "没有勾选任何采集路线。": "No gathering route is selected.",
    "需要管理员权限：游戏是管理员进程": "Administrator rights are required because the game runs elevated.",
    "保存步骤勾选失败：": "Failed to save the step selection: ",
    "保存路线勾选失败：": "Failed to save the route selection: ",
    "每日流程 + 采集路线": "Daily flow + gathering routes",
    "每日流程": "Daily flow", "采集路线": "Gathering routes", "干跑分析": "Dry run analysis",
    "采集路线结束：完成 {ok}/{n} 条，共拾取 {collected} 个，用时 {sec:.0f}s":
        "Gathering routes finished: {ok}/{n} completed, {collected} items picked, {sec:.0f}s elapsed",
    # ---------------- tasks page
    "任务页 · 查看今日任务与单独执行": "Tasks · today's game list and one-off actions",
    "① 只读查询：打开游戏里的「待办事项 → 城中漫游」，把今日任务、进度、奖励读成表格。"
    "它只是看板，不会替你完成这些任务，也不会点「领取 / 前往」。\n"
    "② 单独执行：下面的历练、地产、侦探按钮，点哪个就立刻操作哪个。"
    "想按顺序跑多项，或每天自动跑，请回「每日」页勾选。":
        "1. Read-only: opens the in-game To-Do → City Roaming list and OCRs tasks, progress and rewards into a table. "
        "It is a board only: it does not complete tasks and never clicks Claim / Go.\n"
        "2. One-off actions: the training, property and warrant buttons below act immediately when clicked. "
        "To queue several items or run daily, tick them on the Daily page instead.",
    "⟳  读取今日待办（只读）": "⟳  Read today's to-dos (read-only)",
    "点按钮后打开 待办事项 → 城中漫游 并 OCR 任务列表；只读，不会点「领取 / 前往」。":
        "Opens To-Do → City Roaming and OCRs the task list; read-only, never clicks Claim / Go.",
    "读取今日待办": "Read today's to-dos",
    "以下按钮不使用上面的任务列表，也不受「每日」页勾选影响。"
    "例如「开始历练」会立刻进入历练并按所选配置开打，开始前请确认资源。":
        "The buttons below do not use the list above and ignore the Daily page ticks. "
        "For example, \"Start training\" enters training immediately with the chosen settings; check your resources first.",
    "单独执行：历练 · 刷精力": "One-off: Training · spend stamina",
    "分类": "Category", "副本": "Dungeon", "阶数": "Stage", "轮数": "Runs", "领奖": "Reward",
    "▶  单独开始历练": "▶  Start training now",
    "单倍 · 扣 30 精力": "Single · 30 stamina",
    "双倍 · 扣 60 精力（2 倍奖励）": "Double · 60 stamina (2×)",
    "检查并开启简化模式+辅助": "Check and enable Simplified mode + assists",
    "战斗模式：默认沿用当前设置（不自动修改）":
        "Combat mode: current game settings kept (no automatic change)",
    "开始前自动检查并开启简化模式+辅助（默认不调整，沿用当前设置）":
        "Check and enable Simplified mode + assists before each run (off by default; keep current settings)",
    "会执行：待办事项 → 历练 → 选择上面的分类/副本/阶数 → 前往 → 快速移动 → "
    "走近光柱按 F → 进入历练 → 自动战斗 → 原地转视角找沙漏并走位领奖（找不到才回退菜单重进）。\n"
    "支持 4 类 24 个普通副本；已实测 实战锻炼·一阶、动机分析·一阶、燃烧实验·一阶，其它副本/阶数待实机验证。"
    "开始前默认不调整游戏战斗设置（沿用当前设置）；需要自动切换简化模式+辅助时，勾选上方选项或点左侧按钮。\n"
    "每次领奖扣 30 精力，双倍扣 60；进入战斗本身不扣。动机分析/资金筹集若没有快速移动会中止并回世界。":
        "Flow: To-Do → Training → pick the category/dungeon/stage above → Go → Quick Move → "
        "approach the pillar and press F → enter training → auto combat → rotate the camera and walk to the hourglass "
        "to claim (falling back to menu navigation only if not found).\n"
        "Supports 4 categories and 24 normal dungeons; Combat Training · Stage 1, Motive Analysis · Stage 1 and Combustion Experiment · Stage 1 "
        "are live-tested, other dungeons/stages are pending. Game combat settings are left untouched by default; "
        "tick the option above or press the button on the left to switch to Simplified mode + assists automatically.\n"
        "Each claim costs 30 stamina (60 for double); entering combat alone costs none. Motive Analysis / Fund Raising "
        "abort and return to the world if Quick Move is not unlocked.",
    "单独执行：地产收益 · 侦探行令": "One-off: Property income · Detective Warrant",
    "◈  单独领取地产收益": "◈  Claim property income now",
    "✦  单独领取侦探行令": "✦  Claim Detective Warrant now",
    "地产：ESC → 地产（城市地产）→ 点左上「当前可领取」→ 直接到账。\n"
    "侦探行令：行录 + 纪事（当日/本周/本期）逐个点「领取」，不会点「等级购买」。":
        "Property: ESC → Property (City Property) → click \"Claimable now\" at the top left.\n"
        "Detective Warrant: claim records / chronicle entries; never clicks \"Buy levels\".",
    "这里不保存勾选，也不排队执行；按哪个按钮就立刻开始。批量或定时执行请回「每日」页。":
        "Nothing is queued or saved here; each button starts immediately. For batch or scheduled runs, use the Daily page.",
    # ---------------- gauges / stats / tool descriptions
    "程度": "Progress",
    "进度": "Progress", "奖励": "Reward", "状态": "Status",
    "分类": "Category",
    # ---------------- gacha page
    "破幕记录": "Revelation records",
    "抽卡记录 · 本地存档 data/gacha_history.json":
        "Pull history · local save data/gacha_history.json",
    "⟳  刷新记录（游戏内读取）": "⟳  Refresh records (from game)",
    "导出 JSON": "Export JSON", "导出 CSV": "Export CSV", "导入 JSON": "Import JSON",
    "卡池": "Banner", "类型": "Type", "时间": "Time",
    "全部卡池": "All banners", "限时剧目": "Limited Play", "限时独白": "Limited Monologue",
    "固定剧目": "Standard Play", "固定独白": "Standard Monologue",
    "全部类型": "All types", "角色": "Character", "动机": "Motif",
    "近 180 天": "Last 180 days", "至今": "All time",
    "抽卡记录仅保存在本机 data/gacha_history.json；布局参考 Starward（统计卡片 / 按卡池分区的出金记录 / 高星记录 / 明细表）。":
        "Pull history is stored only in local data/gacha_history.json; layout follows Starward "
        "(stat cards / 5★ history grouped by banner / high-rarity records / table).",
    "出金记录（按卡池分区；每根条 = 距上次五星的抽数）":
        "5★ history (grouped by banner; each bar = pulls since the previous 5★)",
    "按卡池分区；全部卡池时每池显示最近 1 次 5★ 与 2 次 4★，全部高星见下表。":
        "Grouped by banner; with All banners, each banner shows its latest 5★ and 2 latest 4★. "
        "All high-rarity records are in the table below.",
    "本池显示最近 2 次 5★ 与 3 次 4★，全部高星见下表。":
        "This banner shows its latest 2 5★ and 3 latest 4★; all high-rarity records are in the table below.",
    "全部记录（按卡池分区）": "All records (grouped by banner)",
    "存档共 {n} 条 · 近 {d} 天": "{n} records in save · last {d} days",
    "存档共 {n} 条 · 至今（全部历史）": "{n} records in save · all time (full history)",
    "更新 {t} · {n} 条": "Updated {t} · {n} records",
    "分池": "Per banner",
    "各池独立计算，见出金记录": "Calculated separately per banner; see 5★ history",
    "本卡池距上次五星": "Pulls since last 5★ on this banner",
    "存档更新：{t} · 显示 {n} 条 · 近 {d} 天":
        "Save updated: {t} · Showing {n} · last {d} days",
    "近 {d} 天没有抽卡记录。": "No pull records in the last {d} days.",
    "全部历史中还没有抽卡记录。": "No pull records in the full history yet.",
    "近 {d} 天内「{pool}」没有抽卡记录。":
        "No pull records for \"{pool}\" in the last {d} days.",
    "「{pool}」在全部历史中没有抽卡记录。":
        "No pull records for \"{pool}\" in the full history.",
    "{n} 条 · 5★ {g} · 4★ {p} · 均 {avg} 抽 · 垫 {pity}":
        "{n} records · 5★ {g} · 4★ {p} · avg {avg} pulls · pity {pity}",
    "{n} 条": "{n} records",
    "本卡池范围内还没有金色记录（名字颜色为金色才算 5★）":
        "No 5★ records in this banner for this period (only gold names count as 5★)",
    "时间范围可选「近 180 天」或「至今」；「至今」显示本地存档中的全部历史记录，不设时间下限。"
    "星级按游戏内名字颜色推断（金 5★ / 紫 4★ / 蓝 3★ / 普通）；"
    "「垫 N」= 该卡池内距上一次五星已抽 N 发，按各池完整历史计算，不受时间筛选影响。"
    "来源：游戏内「破幕记录」OCR，约 1 小时延迟。四/五星图标部分沿用原有来源（官方性未核实），动机图另取自第三方社区 wiki nod.wiki（非官方；来源见 data/gacha_icons.json）；"
    "仅本地展示，权利归原权利人（游戏美术版权归 Elementa/乐元素 所有），未取得再分发授权。":
        "Time range can be Last 180 days or All time; All time shows the complete local history with no lower date bound. "
        "Rarity is inferred from the in-game name color (gold 5★ / purple 4★ / blue 3★ / normal). "
        "\"Pity N\" = pulls since the last 5★ on that banner, calculated from each banner's full history and unaffected by the time filter. "
        "Source: in-game Revelation records OCR, about 1 hour delayed. "
        "Some 4★/5★ icons keep their original sources (official status unverified); motive thumbnails are additionally from the third-party community wiki nod.wiki (unofficial; see data/gacha_icons.json). Shown locally only; rights remain with their respective owners (game art © Elementa / 乐元素); no redistribution permission has been obtained.",
    "总抽数": "Total pulls", "五星（金）": "5★ (gold)", "四星（紫）": "4★ (purple)",
    "平均出金": "Avg. pulls per 5★", "当前垫抽": "Current pity", "角色数量": "Characters",
    "出金记录（每根条 = 距上次五星的抽数）": "5★ history (each bar = pulls since the previous 5★)",
    "高星记录（5★ / 4★）": "High-rarity records (5★ / 4★)",
    "全部记录": "All records",
    "「{pool}」记录": "{pool} records",
    "稀有度": "Rarity", "距上次五星": "Since last 5★",
    "名称": "Name",
    "存档共 {n} 条": "{n} records in save",
    "按名字颜色推断": "Inferred from name color",
    "抽 / 金": "pulls / 5★",
    "范围内暂无金色记录": "No 5★ records in range",
    "筛选范围内距上次金": "Pulls since last 5★ in filter",
    "角色记录数": "Character records",
    "存档更新：{t} · 显示 {n} 条": "Save updated: {t} · Showing {n}",
    "抽": "pulls", "抽 {n}": "{n} pulls", "垫 {n}": "pity {n}",
    "普通": "Normal",
    "当前范围内还没有四/五星记录。\n金色/紫色按游戏内名字颜色推断。":
        "No 4★/5★ records in the current range.\nGold/purple rarity is inferred from the in-game name color.",
    "暂无五星记录": "No 5★ records yet",
    "最近四星（共 {n} 条）": "Recent 4★ ({n})",
    "其余 {n} 条见图标表格 ↓": "Other {n} in the table below ↓",
    "星级按游戏内名字颜色推断（金 5★ / 紫 4★ / 蓝 3★ / 普通）；"
    "「垫 N」= 该卡池内距上一次五星已抽 N 发。来源：游戏内「破幕记录」OCR，约 1 小时延迟。"
    "四/五星图标部分沿用原有来源（官方性未核实），动机图另取自第三方社区 wiki nod.wiki（非官方；来源见 data/gacha_icons.json）；仅本地展示，权利归原权利人（游戏美术版权归 Elementa/乐元素 所有），未取得再分发授权。":
        "Rarity is inferred from the in-game name color (gold 5★ / purple 4★ / blue 3★ / normal). "
        "\"Pity N\" = pulls since the last 5★ on that banner. Source: in-game Revelation records OCR, about 1 hour delayed. "
        "Some 4★/5★ icons keep their original sources (official status unverified); motive thumbnails are additionally from the third-party community wiki nod.wiki (unofficial; see data/gacha_icons.json). Shown locally only; rights remain with their respective owners (game art © Elementa / 乐元素); no redistribution permission has been obtained.",
    "读取抽卡记录失败：": "Failed to read pull history: ",
    "本次新增：刷新后按本地旧存档差异判断单抽/十连（记录页约 1 小时延迟，不判断是否首次获得）。":
        "New this refresh: compared with the previous local archive to identify single/ten-pulls "
        "(the in-game record page is about 1 hour delayed and does not mark first-time ownership).",
    "本次新增：": "New this refresh: ",
    "本次新增：{n} 条 / {g} 组（单抽 {s}、十连 {t}、未识别 {u}）。":
        "New this refresh: {n} records / {g} groups "
        "(single {s}, ten-pull {t}, unrecognized {u}).",
    "本次刷新未完成，没有识别新增记录。": "This refresh did not finish; no new pulls were identified.",
    "本次刷新没有发现新增抽卡记录。": "No new pull records were found in this refresh.",
    "首次建立抽卡存档：本次入库 {n} 条；不判断单抽/十连。":
        "First pull-history archive: {n} records imported; single/ten-pull is not inferred.",
    "单抽": "Single pull",
    "十连": "Ten-pull",
    "；另有 {n} 组见日志": "; {n} more groups are in the log",
    # ---------------- logs/settings shared
    "项目目录：": "Project folder: ",
    "截图与临时文件：shots\\（旧截图按保留天数自动清理）；日志与报告：logs\\；模板：templates\\":
        "Screenshots and scratch files: shots\\ (old program screenshots are pruned by keep-days); logs and reports: logs\\; templates: templates\\",
    "F8：全局停止当前任务；停止按钮在「概览」页。":
        "F8: stop the current task globally; the Stop button is on the Overview page.",
    # native day/night appearance theme selector (title bar + Settings page)
    "外观主题": "Appearance theme",
    "外观主题：": "Appearance theme:",
    "外观主题：日间（浅色）": "Appearance theme: Day (light)",
    "外观主题：夜间（深色）": "Appearance theme: Night (dark)",
    "☀ 日间": "☀ Day",
    "☾ 夜间": "☾ Night",
    "日间": "Day",
    "夜间": "Night",
    "日间（浅色主题）：明亮暖白，适合白天使用":
        "Day (light theme): bright warm white, suited to daytime use",
    "夜间（深色主题）：月夜银厅，默认外观，适合夜间使用":
        "Night (dark theme): Moonlit Salon, the default look, suited to low light",
    "选择后立即切换整个界面并自动保存；窗口顶部右侧也始终可以切换。":
        "Switches the whole interface immediately and saves automatically; the same switch is always at the top right of the window.",
    "保存失败，当前仍为{theme}": "Not saved; still {theme}",
    "外观主题保存失败，当前仍为{theme}；请检查配置文件是否可写。":
        "Failed to save the appearance theme; it is still {theme}. Check that the configuration file is writable.",
    "界面语言（重启后生效）": "Interface language (takes effect after restart)",
    "执行任务时自动最小化窗口（避免挡住游戏截图）":
        "Minimize this window while a task runs (so it does not cover the game capture)",
    "预览刷新间隔(ms)": "Preview refresh interval (ms)",
    "游戏启动器 exe": "Game launcher exe",
    "留空 = 自动检测（默认 F:\\SilverPalaceLauncherGlobal\\…\\SilverPalaceLauncherGlobal.exe / 运行中的启动器）":
        "Empty = auto-detect (default F:\\SilverPalaceLauncherGlobal\\…\\SilverPalaceLauncherGlobal.exe / running launcher)",
    "自动清理旧截图（只清本程序生成的，保留最近":
        "Auto-clean old screenshots (only files generated by this app; keep the newest",
    " 天": " days",
    "；手动放入/文档图不删）": "; manually added/document images are kept)",
    "保存截图时遮住左下角 UID / 延迟（隐私遮挡）":
        "Mask the UID/latency at bottom-left when saving screenshots (privacy)",
    "选择游戏启动器（SilverPalaceLauncherGlobal.exe）":
        "Choose the game launcher (SilverPalaceLauncherGlobal.exe)",
    "可执行文件 (*.exe)": "Executable (*.exe)",
    "保存语言设置失败：": "Failed to save language setting: ",
    # ---------------- tools page
    "工具": "Tools",
    "自动战斗模式": "Auto-combat mode",
    "简化模式（推荐 · 游戏开简化+五辅助；中键锁定+按住左键，只响应化解/闪避提示）":
        "Simplified (recommended; enable Simplified + five assists in game; middle-click lock + hold left click, reacts to resolve/dodge prompts)",
    "经典模式（旧 DSL 策略脚本：按 data/fight_strategy.txt 循环 E/Q/切人）":
        "Classic (old DSL strategy script: loop E/Q/switch from data/fight_strategy.txt)",
    "启动游戏": "Launch game",
    "计划任务拉起到进世界（免 UAC），进度见 logs/launch_task.log":
        "Start via the scheduled task and enter the world (no UAC); progress in logs/launch_task.log",
    "回世界": "Back to world",
    "ESC 退出所有菜单/页面，回到游戏世界": "Press ESC through menus/pages until the game world is reached",
    "自动战斗": "Auto-combat",
    "按上方所选模式战斗（需已在战斗中，不主动开怪；简化模式会中键锁定+按住左键）":
        "Fight using the mode above (you must already be in combat; it does not start fights)",
    "抽卡记录": "Gacha history",
    "破幕记录：4 个池子逐页 OCR 存到 data/gacha_history.json（约 4 分钟）":
        "OCR all four banners page by page into data/gacha_history.json (about 4 minutes)",
    "自动采集3个（实验）": "Auto-gather 3 (experimental)",
    "当前区域：传送到图钉→地图SIFT定位→走近附近采集物→按 F 拾取；到 3 个停（不跨区；只按 WASD/F，不点购买/领奖）":
        "Current region: teleport to a pin → SIFT map localization → walk to nearby plants → press F; stops at 3 (never crosses regions; only WASD/F, never buys/claims)",
    "历练刷精力": "Training · spend stamina",
    "使用任务页所选分类/副本/阶数/轮数/领奖档；支持 4 类 24 个副本；仅领奖扣精力":
        "Uses the category/dungeon/stage/runs/reward chosen on the Tasks page; 4 categories, 24 dungeons; only claiming costs stamina",
    "使用待办页所选分类/副本/阶数/轮数/领奖档；支持 4 类 24 个副本；仅领奖扣精力":
        "Uses the category/dungeon/stage/runs/reward chosen on the Tasks page; 4 categories, 24 dungeons; only claiming costs stamina",
    "探索截图": "Explore screenshots",
    "打开每个面板并截图，用于补全流程": "Open every panel and screenshot it to complete the flow",
    "战斗探测": "Combat probe",
    "旧版进副本截战斗界面（进入不扣精力；会留下未领奖励，优先用历练流程）":
        "Old probe that enters a dungeon to capture the combat UI (entering costs no stamina but leaves unclaimed rewards; prefer Training)",
    "观战采样": "Spectate sampling",
    "连续截图 60 秒（不点击、不主动开怪）":
        "Capture frames for 60 seconds (no clicks, does not start fights)",
    "录制路线": "Record route",
    "录下你的跑图操作（F9 停止），可回放": "Record your movement (F9 stops); can be replayed",
    "回放路线": "Replay route",
    "回放最近一次录制的路线": "Replay the most recent recorded route",
    "回主菜单": "Back to main menu",
    "自动翻回菜单第 1 页": "Flip back to menu page 1",
    "截图": "Screenshot",
    "保存当前画面到 shots/（启动时会按保留天数清理旧的程序生成截图）":
        "Save the current frame to shots/ (old program screenshots are pruned at startup)",
    "OCR 识别": "OCR",
    "识别当前画面全部文字": "Recognize all text in the current frame",
    "打开日志目录": "Open log folder",
    "查看运行日志与报告": "View run logs and reports",
    "地图传送": "Map teleport",
    "思维图钉地点名（留空=当前视野最大锚点），如 及时报亭":
        "Thought-pin place name (empty = largest pin in view), e.g. 及时报亭",
    "传送到图钉": "Teleport to pin",
    "会打开游戏地图 → 点蓝色四角星（思维图钉）→ 右侧面板「快速移动」→ 落地；只识别当前视野里可见的锚点。":
        "Opens the game map → clicks a blue four-point star (thought pin) → \"Quick Move\" in the right panel → lands. Only pins visible in the current view are recognized.",
    "红藤秘弈（实验）": "Red Vine Gambit (experimental)",
    "自动打一局": "Auto-play one match",
    "自动进入红藤→挑战/继续→自动对局→商店自动买「提升XX等级」的牌型升级→结算领奖→退出回世界。"
    "领奖次数 0=只玩不领；每次领奖消耗=结算道具数×5 空闲行程（实测 10/20/25）。"
    "一局约 10~15 分钟；商店升级已接入（实测可打到第 8 回合，仍不保证通关，失败结算也能领奖）；"
    "遇到不认识画面会停下并截图，不盲点。":
        "Enters Red Vine → Challenge/Continue → auto-plays → buys \"raise XX level\" upgrades in the shop → claims rewards → exits to world. "
        "Claims 0 = play only. Each claim costs settlement items × 5 idle trips (observed 10/20/25). "
        "One match is about 10–15 minutes; shop upgrades are integrated (reached round 8, a win is not guaranteed; failed settlements can still claim). "
        "Unrecognized screens stop and capture a screenshot instead of blind clicking.",
    "咖啡工坊（实验）": "Coffee Workshop (experimental)",
    "自动跑一局": "Auto-play one run",
    "自动进店（日常营业）→按订单选豆/杯/配料→火候（按住空格看条）→牛奶打发（空格点射）→"
    "自动出杯到结算→按结算页显示的消耗核对领奖→退出回世界。"
    "一局约 3~5 分钟、可出 60+ 单；实测早期回目领奖 6→6000，后续回目 20→20000（消耗/奖励均按当次结算显示解析，不写死）；"
    "次奖预算 0=只玩不领；不认识的图标/页面会停下并截图。":
        "Enters the shop (daily business) → selects beans/cup/toppings from the order → controls heat (hold Space) → steams milk (tap Space) → serves through settlement → checks the settlement's displayed cost and claims → exits to world. "
        "One run is 3–5 minutes and can serve 60+ orders; observed claims 6→6000 early and 20→20000 later (cost/reward are parsed from settlement, not hardcoded). "
        "Claim budget 0 = play only; unknown icons/pages stop and screenshot.",
    # ---------------- map page (behavior unchanged, text only)
    "全收集地图": "Collectibles map",
    "宝箱": "Chests", "探索": "Exploration", "采集": "Gathering", "收集": "Collectibles",
    "生成路线": "Generate route",
    "鼠标拖动画布，滚轮缩放。默认点位：korv.top 白银城全收集地图（玩家整理）。"
    "可导入本地 Gucia Library（Hyperlayer/五号）解压目录：仅本机读取，不随包分发数据与美术素材；"
    "Gucia 是手动地图，不提供自动寻路。":
        "Drag to pan, scroll to zoom. Default points: the community korv.top Silver Palace collectibles map. "
        "You may import a local Gucia Library (Hyperlayer) folder: it is read locally only and its data/art are not redistributed. "
        "Gucia is a manual map and provides no automatic pathfinding.",
    "Gucia Library 解压目录（data.js 所在；留空则用默认 korv.top 数据）":
        "Gucia Library folder (contains data.js; empty = bundled korv.top data)",
    "选择目录…": "Choose folder…",
    "导入 Gucia 数据": "Import Gucia data",
    "图钉附近采集点": "Gather points near pins",
    "列出每个思维图钉附近的采集物小簇（只读数据；不执行寻路/采集）":
        "List gathering clusters near each thought pin (read-only data; no pathfinding or gathering)",
    "显示 {n} / {total} 个点": "Showing {n} / {total} points",
    "读到 {n} 条 · 重置倒计时 {cd} · 只读，不点领取/前往":
        "Read {n} entries · Reset in {cd} · Read-only; does not click Claim/Go",
    # ---------------- route status (also used as log strings)
    "路线（干跑）：{name} · {summary}": "Route (dry run): {name} · {summary}",
    "路线：开始预设 {name}": "Route: starting preset {name}",
    "路线：[{id}] 开始 · 预计 {n} 次拾取，共 {total} 个路径点":
        "Route: [{id}] starting · {n} pickups expected across {total} waypoints",
    "路线：前往路径点 {i}/{n} ({x:.1f},{y:.1f})，当前距离 {dist:.1f}":
        "Route: heading to waypoint {i}/{n} ({x:.1f},{y:.1f}), distance {dist:.1f}",
    "路线：本步位移 {moved:.1f}，距路径点 {dist:.1f}":
        "Route: moved {moved:.1f}, distance to waypoint {dist:.1f}",
    "路线：位移很小，尝试带跳（{n}/2）":
        "Route: little movement; trying a jump ({n}/2)",
    "路线：到达路径点 {i}，按 F 拾取": "Route: reached waypoint {i}, pressing F to pick up",
    "路线：路径点 {i} 已到达": "Route: reached waypoint {i}",
    "路线：路径点 {i} 已到达（仅走路线，不拾取）":
        "Route: reached waypoint {i} (walk only, no pickup)",
    "路线：未确认到新的物品提示（可能已经采集过）":
        "Route: no new pickup toast observed (may already be collected)",
    "路线：路径点 {i} 未能到达（{why}），跳过":
        "Route: could not reach waypoint {i} ({why}); skipping",
    "路线：[{id}] 完成：拾取 {collected}/{need}，跳过 {missed}，用时 {elapsed:.0f}s":
        "Route: [{id}] finished: picked {collected}/{need}, skipped {missed}, {elapsed:.0f}s elapsed",
    "路线：传送到 {pin} 失败（{why}），已停止":
        "Route: teleport to {pin} failed ({why}); stopped",
    "路线：目标图钉 {pin} 未能在城市地图中移到可点击区域；"
    "请确认该图钉已解锁且地图能正常拖动":
        "Route: could not bring the target pin {pin} into a clickable area on the city map; "
        "check that the pin is unlocked and the map can be dragged.",
    "路线：执行异常：": "Route: execution error: ",
    "路线：未选择任何路线": "Route: no route selected",
    "路线：读取预设失败：{err}": "Route: failed to load preset: {err}",
    "路线：录制失败，未写入预设（{err}）": "Route: recording failed; preset not written ({err})",
    "路线：录制未完整完成（{collected}/{need}），未写入预设":
        "Route: recording incomplete ({collected}/{need}); preset not written",
    "路线：已保存 {path}": "Route: saved {path}",
    # ---------------- dungeon / stage data labels
    "日常筹备": "Daily Prep", "潜质探索": "Potential Explore",
    "行装整顿": "Gear Upkeep", "手法积累": "Technique Study",
    "实战锻炼": "Combat Training", "动机分析": "Motive Analysis", "资金筹集": "Fund Raising",
    "燃烧实验": "Combustion Experiment", "凝结实验": "Condensation Experiment",
    "电激实验": "Electroshock Experiment", "重力实验": "Gravity Experiment",
    "辐射实验": "Radiation Experiment", "纯化实验": "Purification Experiment",
    "腐化实验": "Corruption Experiment", "狼王的狩猎": "Wolf King's Hunt",
    "督察的管制": "Inspector's Crackdown", "乱党的骚动": "Rebel Uprising",
    "滚石的炮火": "Rolling Stone Artillery", "英雄的道路": "Hero's Path",
    "护卫的刚韧": "Guard's Fortitude", "凶手的执意": "Murderer's Obsession",
    "亡者的谕示": "The Dead's Oracle", "救星的援手": "Savior's Aid",
    "证人的裁决": "Witness's Verdict",
    "一阶": "Stage 1", "二阶": "Stage 2", "三阶": "Stage 3",
    "四阶": "Stage 4", "五阶": "Stage 5", "六阶": "Stage 6",
    "一阶（已实测）": "Stage 1 (tested)",
    "自动（最高已解锁）": "Auto (highest)",
    "（已实测）": " (tested)",
    "（未实机验证）": " (untested)",
    "（快速移动未解锁，需先手动跑一次）": " (Quick Move locked)",
    "普通": "Normal",
    " 次领奖": " claims",
    "简化模式（推荐）": "Simplified (recommended)",
    "经典模式（旧 DSL）": "Classic (legacy DSL)",
    "简化模式：在游戏设置里开启「简化+五项辅助」；自动战斗时中键锁定并按住左键，"
    "只响应化解/闪避提示。\n经典模式：旧 DSL 策略脚本，按 data/fight_strategy.txt 循环 E/Q/切人。":
        "Simplified: enable Simplified + five assists in game settings; auto-combat locks with middle-click "
        "and holds left-click, reacting only to resolve/dodge prompts.\n"
        "Classic: legacy DSL script loops E/Q/switch from data/fight_strategy.txt.",
    "均 {n}": "avg {n}",
    "还没有金色记录（名字颜色为金色才算 5★）": "No gold records yet (only gold name color counts as 5★)",
    # ---------------- new daily-flow UI (v0.2)
    "采集结束：{n} 条路线，预期拾取 {e}，实际拾取 {a}":
        "Gathering done: {n} routes, expected {e}, collected {a}",
    "界面就绪 · F5 开始每日任务 · F6 干跑 · F8 停止任务":
        "Ready · F5 start daily tasks · F6 dry run · F8 stop",
    "抽卡记录 · 破幕": "Gacha Records · Pomu",
    "抽卡记录仅保存在本机 data/gacha_history.json；布局参考 Starward（统计卡片 / 出金条 / 高星记录 / 明细表）。":
        "The gacha archive is stored only locally in data/gacha_history.json; layout inspired by Starward "
        "(stat cards / gold pull bars / rare list / record table).",
    "星级按游戏内名字颜色推断（金 5★ / 紫 4★ / 蓝 3★ / 普通）；「垫 N」= 该卡池内距上一次五星已抽 N 发。来源：游戏内「破幕记录」OCR，约 1 小时延迟。":
        "Rarity is inferred from the in-game name color (gold 5★ / purple 4★ / blue 3★ / normal); "
        "“pity N” = pulls since the last 5★ in that pool. Source: in-game Pomu history OCR, ~1 h delay.",
    "正在运行采集路线…": "Running gathering routes…",
    "；{b} 条与预期不符（标红）": "; {b} routes differ from expected (red)",
    "准备执行：{n} 项": "Preparing {n} items",
    "准备执行…": "Preparing…",
    "每日任务": "Daily Tasks",
    "干跑分析：只读，不点击、不移动。": "Dry run: read-only, no clicking or movement.",
    "步骤": "Step", "预期": "Expected", "实际 / 说明": "Actual / Notes",
    "尚未启用任何步骤。勾选后点「开始每日任务」。":
        "No steps enabled. Tick the ones you want, then press Start Daily Tasks.",
    "将执行 {n} 项：": "Will run {n} items: ",
    "空闲": "Idle",
    "少拾取 {n} 个（节点可能未刷新/被阻挡）":
        "{n} fewer than expected (nodes may not have respawned/be blocked)",
    "采集未产生结果：": "Gathering produced no result: ",
    "全局停止快捷键：F8。": "Global stop hotkey: F8.",
    "正在执行：{t}（{i}/{n}）": "Running: {t} ({i}/{n})",
    "没有启用任何步骤。请先勾选要执行的项目。":
        "No steps enabled. Please tick the items you want first.",
    "需要管理员权限：游戏以管理员运行，正在请求提权":
        "Administrator rights required (the game runs elevated); requesting elevation",
    "该单项任务没有启用（请到每日任务页勾选对应项目）。":
        "That item is not enabled (tick it on the Daily Tasks page).",
    "（快速移动未解锁）": " (Quick Move locked)",
    "还没有路线预设。": "No route presets yet.",
    "完成": "Done", "不符": "Mismatch",
    "正在执行：{t}（{i}/{n}）· {d}": "Running: {t} ({i}/{n}) · {d}",
    "保存失败：": "Save failed: ",
    "截图：shots\\；日志与报告：logs\\；模板：templates\\；配置：config.json":
        "Screenshots: shots\\; logs & reports: logs\\; templates: templates\\; config: config.json",
    "{t}：{s} · {a}": "{t}: {s} · {a}",
    "本次结束：": "Finished: ",
    "每日任务结束：": "Daily tasks finished: ",
    "报告：{p}": "Report: {p}",
    "等待": "Pending", "运行中": "Running", "跳过": "Skipped", "注意": "Warning",
    "失败": "Failed", "计划": "Planned",
    "启动游戏": "Launch game", "刷取体力": "Spend stamina", "红藤秘弈": "Scarlet Gambit",
    "咖啡工坊": "Coffee House", "送礼": "Gift", "奖励领取": "Rewards",
    "希尔伯特旅馆": "Hilbert Hotel", "结束": "Finish", "自动日常": "Auto dailies",
    "地产收益": "Property income", "城中漫游（F2）": "City Roaming (F2)",
    "关闭游戏": "Close game", "关闭脚本": "Close script",
    "全部": "All", "信息": "Info", "成功": "Success", "警告": "Warning", "错误": "Error",
    "独立任务": "Independent Tasks",
    "干跑分析（不操作）": "Dry run (read-only)",
    # ---------------- page body strings (v0.2)
    " 次": " times",
    "① 启动游戏": "1  Launch game",
    "② 自动日常": "2  Auto dailies",
    "③ 送礼": "3  Gift",
    "④ 奖励领取": "4  Rewards",
    "⑤ 希尔伯特旅馆": "5  Hilbert Hotel",
    "⑥ 结束": "6  Finish",
    "■  停止": "■  Stop",
    "▶  开始每日任务": "▶  Start Daily Tasks",
    "▶  开始每日任务（按勾选）": "▶  Start Daily Tasks (checked)",
    "▶  运行选中采集路线": "▶  Run selected gathering routes",
    "任务状态（预期 / 实际）": "Task Status (expected / actual)",
    "全选": "Select all",
    "关闭脚本（CSP）": "Close script (CSP)",
    "其他工具": "Other tools",
    "刷取体力一次": "Spend stamina once",
    "咖啡工坊一局": "Coffee House once",
    "红藤秘弈一局": "Scarlet Gambit once",
    "送礼一次": "Gift once",
    "希尔伯特旅馆一次": "Hilbert Hotel once",
    "领取地产收益": "Claim property income",
    "城中漫游领取（F2）": "Claim City Roaming (F2)",
    "地产收益（左上角「当前可领取」）": "Property income (top-left \"Claimable\")",
    "城中漫游（F2 → 待办事项 → 城中漫游）": "City Roaming (F2 → To-do → City Roaming)",
    "√": "√",
    "勾选「每日任务」后点「开始每日任务」。": "Tick items on Daily Tasks, then press Start Daily Tasks.",
    "勾选要执行的步骤；没有勾选的不会执行。顺序固定为：启动游戏 → 自动日常 → 送礼 → 奖励领取 → 希尔伯特旅馆 → 结束。每项完成后核对预期与实际，不符或失败会标红。":
        "Tick the steps to run; unchecked items are not executed. Fixed order: Launch → Auto dailies → Gift → "
        "Rewards → Hilbert Hotel → Finish. Each item's expected vs actual result is checked afterwards; "
        "mismatches and failures are shown in red.",
    "单独运行的采集与单项任务。这里不改变「每日任务」的勾选，但会沿用每日任务页里单项的参数（副本/阶数/次数、红藤与咖啡领奖次数、送礼偏好、旅馆配置）。运行结束后同样核对预期与实际。":
        "Standalone gathering and one-off tasks. This page does not change Daily Tasks ticks, but reuses the "
        "per-item parameters from Daily Tasks (dungeon/stage/runs, claim counts, gift preference, hotel config). "
        "Results are checked against expectations the same way.",
    "单项执行": "Run a single task",
    "单项执行只运行所选的一项（不执行启动游戏/结束等）；参数与每日任务页共用。结果会显示在「每日任务」页的运行状态表中。":
        "Runs only the selected item (no launch/finish); parameters are shared with Daily Tasks and results "
        "appear in the Daily Tasks status table.",
    "双倍 · 扣 60 精力": "Double · 60 stamina",
    "启动参数（可选）": "Launch arguments (optional)",
    "游戏启动": "Game launch",
    "立即启动游戏": "Launch game now",
    "追加给启动器的命令行参数；一般留空": "Extra command-line arguments for the launcher; usually empty",
    "游戏已在世界时跳过启动；否则调用游戏启动/登录流程并等待进入世界。":
        "Skips launch if the game is already in world; otherwise runs the launch/login flow and waits for the world.",
    "每轮领奖扣 30 精力（双倍 60）；战斗设置默认不调整，沿用游戏当前设置。需要开启简化模式+辅助时，到「设置 → 游戏」或手动先检查。":
        "Each claim costs 30 stamina (60 for double); combat settings are NOT auto-changed and follow the current "
        "game settings. To enable Simplified mode + assists, do it manually or via the helper.",
    "今日待办有送礼任务时送 1 次；角色走「同谋」上次查看的档案。默认自动选默契增量最低且 ≤400 的礼物；明确指定的礼物允许超过 400。未完成任务/送礼次数用完会跳过，不会重复送。":
        "Sends 1 gift when today's to-do list has a gift task, using the last-viewed profile under "
        "Associate. By default picks the lowest-trust gift ≤ 400; an explicitly named gift may exceed 400. "
        "Skips when the task is done or limits are used up, never sends twice.",
    "自动打一局（约 10–15 分钟）；每次领奖消耗结算道具数×5 空闲行程。0=只玩不领。":
        "Plays one run (~10–15 min); each claim costs the number of settlement items × 5 idle trips. 0 = play only.",
    "红蔷薇": "Red Rose", "阿芙": "Alf", "劳伦": "Lorin",
    "边沁": "Bentham", "尔阁": "Argos", "库拉蒂": "Gratia",
    "自动在大厅切换到所选角色，并按角色机制调整出牌与商店策略":
        "Switches to the selected character in the lobby and adapts play and shop strategy to that character",
    "自动完成一局日常营业（约 3–5 分钟，可出 60+ 单）；领奖消耗按结算页显示。0=只玩不领。":
        "Completes one daily business run (~3–5 min, 60+ orders); claims cost as shown on the settlement page. "
        "0 = play only.",
    "地产：ESC → 地产 → 点左上角「当前可领取」，点后徽标消失才算领到。城中漫游：按 F2 打开待办事项 → 城中漫游，领取已完成任务与 20/40/60/80/100 活跃档位礼包（只点领取，不点前往）。":
        "Property: ESC → Property → click \"Claimable\" at top-left; claimed only when the badge disappears. "
        "City Roaming: press F2 → To-do → City Roaming, claim finished tasks and 20/40/60/80/100 activity gifts "
        "(only Claim buttons, never Go).",
    "F2 → 待办事项 → 希尔伯特旅馆 → 旅馆卡片 → 大厅 → 选层级/难度 → 登记入住。阵容未满 4 人时先应用「推荐搭档」；已有进行中的进度会继续而不会终止。主控角色在场战斗，其余 3 名协战角色由简化战斗的奇袭技辅助。每间房战斗后选催化剂/礼宾卡；达到房间数后退出战斗并结算。每次结算按当前进度给每周积分（周上限 3000）；流程结束会重新读取 F2 旅馆页核对积分是否增加。":
        "F2 → To-do → Hilbert Hotel → hotel card → lobby → pick tier/difficulty → check in. When fewer than 4 "
        "characters are set, applies the recommended lineup first; an in-progress run is resumed, not aborted. "
        "The main character fights on field while the 3 assists help through the simplified combat's surprise "
        "skills. After each room fight, pick a catalyst/courtesy card; after the planned rooms, leave the fight "
        "and settle. Settlement grants weekly points by progress (weekly cap 3000); the F2 hotel tab is re-read "
        "afterwards to check whether the points increased.",
    "流程全部结束后的收尾动作；可单独选、同时选或都不选。关闭游戏先于关闭脚本执行。":
        "Clean-up after all steps finish; pick either, both, or neither. The game is closed before the script.",
    "状态颜色：绿=完成，灰=跳过，黄=注意，红=与预期不符/失败。":
        "Status colors: green = done, grey = skipped, amber = warning, red = mismatch/failed.",
    "清空状态": "Clear status",
    "当前任务进度": "Current task progress",
    "运行状态（预期 / 实际）": "Run status (expected / actual)",
    "每日任务流程": "Daily task flow",
    "自动日常（刷取体力 / 红藤秘弈 / 咖啡工坊）": "Auto dailies (Spend stamina / Scarlet Gambit / Coffee House)",
    "自动日常（领取邮件 / 刷取体力 / 红藤秘弈 / 咖啡工坊）": "Auto dailies (Claim mail / Spend stamina / Scarlet Gambit / Coffee House)",
    "打开游戏邮箱并点击一次「领取全部」；只领取，不删除邮件": "Open the in-game mailbox and click Claim all once; claims only, never deletes mail",
    "层级": "Tier", "难度": "Difficulty", "次数": "Runs", "每次房间数": "Rooms per run",
    "领奖次数": "Claims", "级别": "Level", "结果": "Result", "路线": "Route",
    "实际拾取": "Collected", "预期拾取": "Expected",
    "选择路线后运行；完成后按路线列出预期拾取与实际拾取数量。":
        "Select routes and run; results list expected and actual pickups per route.",
    "采集材料（路线预设）": "Gather materials (route presets)",
    "正在进行中": "In progress",
    "其他采集物研究结论（2026-12-22~23）：小罐螺 / 可回收白砂 / 短效电激核心 的大量节点位于屋顶、屋顶花园、平台或檐口，现有地面 2D 路线器无法到达；未把未拾取成功的路线写入预设。金枝槲寄生 · 桥前区 已有 3 点实采路线，节点未刷新时预期会有缺口并在结果中标红。":
        "Findings (2026-12-22~23): many nodes for Snail / Reclaimable White Sand / Short-lived Electro Core are on "
        "roofs, roof gardens, platforms or ledges unreachable by the current 2D ground route runner; no unverified "
        "route was saved. Golden Mistletoe · Bridgehead has a 3-point live-tested route; if nodes have not "
        "respawned, the expected shortfall is shown in red.",
    "截图与日志": "Screenshots & logs",
    "自动清理旧截图（保留最近": "Auto-clean old screenshots (keep latest",
    "；只清理本程序生成的截图）": "; only CSP-generated screenshots)",
    "自动滚动到最新": "Auto-scroll to latest",
    "导出日志…": "Export logs…",
    "摩登时代层级": "Modern Era Tier",
    "窃语与秘辛层级": "Whisper & Secret Tier",
    "辉煌岁月层级": "Glorious Years Tier",
    "难度 I": "Difficulty I", "难度 II": "Difficulty II",
    "难度 III": "Difficulty III", "难度 IV": "Difficulty IV",
    "留空 = 自动检测（默认 F:\\SilverPalaceLauncherGlobal\\…\\SilverPalaceLauncherGlobal.exe）":
        "Empty = auto-detect (default F:\\SilverPalaceLauncherGlobal\\…\\SilverPalaceLauncherGlobal.exe)",
    "启动游戏时优先使用这里的启动器路径；留空则自动检测默认安装位置或正在运行的启动器。游戏窗口/登录由游戏启动器自行处理（参考 BetterGI / Star Rail Assistant 的路径设置）。游戏与助手都需要管理员权限；按 F8 可随时停止。":
        "The launcher path is preferred when launching; empty auto-detects the default install or a running "
        "launcher. The launcher handles the game window/login (like BetterGI / Star Rail Assistant path "
        "settings). Both the game and CSP need administrator rights; F8 stops at any time.",
    "思维图钉地点名（留空=当前视野最大锚点）": "Thought-pin location name (empty = largest anchor in view)",
    "全选": "Select all",
    "自动（最高已解锁）": "Auto (highest unlocked)",
    "自动（最高可用）": "Auto (highest available)",
    "周积分满 3000 即停": "Stop at 3000 weekly points",
    "协战自动奇袭（2/3/4）": "Auto assist bursts (2/3/4)",
    "摩登时代": "Modern Era",
    "窃语与秘辛": "Whispers & Secrets",
    "辉煌岁月": "Glorious Years",
    "旅馆简化战斗里，按 2/3/4 号位循环按协战奇袭键；小怪先聚怪，BOSS 先破韧再增伤。":
        "In simplified Hotel combat, cycles the 2/3/4 assist burst keys; group mobs first, break the boss "
        "and then buff damage.",
    "F2 → 待办事项 → 希尔伯特旅馆 → 旅馆卡片 → 大厅 → 选层级/难度 → 登记入住。三个层级可分别勾选或全选：多选时按周功绩从高到低排序（摩登 II 优先），每层固定打满 12 间，周积分到 3000 即停；单层仍按「每次房间数/次数」执行。难度「自动」会扫描已解锁档位并选择最高档，点到未解锁档位会自动回退。阵容默认按账号现有图鉴自动择优：主控 灰姑娘（厄什栗）/侦探等，2/3/4 号位优先 馨西亚二世（聚怪）+ 考狄莱（破韧）+ 尔阁（增伤）；已有进行中的进度会继续而不会终止。每间房战斗后按主控流派选催化剂/礼宾卡；流程结束重新读取 F2 旅馆页核对周积分。":
        "F2 → To-do → Hilbert Hotel → hotel card → lobby → pick tier/difficulty → check in. The three tiers "
        "can be ticked separately or all at once: multi-tier runs are ordered by weekly points (Modern II "
        "first), each plays all 12 rooms, and stop at 3000 weekly points; a single tier still uses rooms/runs. "
        "Difficulty \"Auto\" scans unlocked tiers and picks the highest, falling back when a locked one is "
        "clicked. The team is auto-picked from the account roster: Cinderella (Eshili)/Detective as main, "
        "with Cynthia II (grouping) + Cordelia (break) + Erge (damage amp) in slots 2/3/4. An in-progress "
        "run is resumed, never aborted. Catalysts/courtesy cards follow the main's build; the F2 hotel tab is "
        "re-read after the run to verify weekly points.",
    "F2 → 待办事项 → 希尔伯特旅馆 → 旅馆卡片 → 大厅 → 选层级/难度 → 登记入住。三个层级可分别勾选或全选：多选时按周功绩从高到低排序（摩登 II 优先），每层固定打满 12 间，周积分到 3000 即停；单层仍按「每次房间数/次数」执行。难度「自动」会选择最高已解锁且无需「自选启示」的档位，点到未解锁档位会自动回退；手动选到需要自选奖励的 III/IV 档会停止并提示。阵容默认按账号现有图鉴自动择优：主控 灰姑娘（厄什栗）/侦探等，2/3/4 号位优先 馨西亚二世（聚怪）+ 考狄莱（破韧）+ 尔阁（增伤）；已有进行中的进度会继续而不会终止。每间房战斗后按主控流派选催化剂/礼宾卡；流程结束重新读取 F2 旅馆页核对周积分。":
        "F2 → To-do → Hilbert Hotel → hotel card → lobby → pick tier/difficulty → check in. The three tiers "
        "can be ticked separately or all at once: multi-tier runs are ordered by weekly points (Modern II "
        "first), each plays all 12 rooms, and stop at 3000 weekly points; a single tier still uses rooms/runs. "
        "Difficulty \"Auto\" picks the highest unlocked tier that does not need self-selected epiphanies, and "
        "falls back when a locked one is clicked; manually choosing a III/IV tier that needs the self-select "
        "reward stops with a message. The team is auto-picked from the account roster: Cinderella "
        "(Eshili)/Detective as main, with Cynthia II (grouping) + Cordelia (break) + Erge (damage amp) in "
        "slots 2/3/4. An in-progress run is resumed, never aborted. Catalysts/courtesy cards follow the "
        "main's build; the F2 hotel tab is re-read after the run to verify weekly points.",
    "5★ {g} · 4★ {p}": "5★ {g} · 4★ {p}",
    "路线：本步重标定失败，继续用上次方向": "Route: recalibration failed for this step; keeping the previous heading",
    # ---------------- stamina multi-entry plan (daily page)
    "#": "#",
    "固定次数": "Fixed runs",
    "按精力自动": "Auto by stamina",
    "自动阶位（最高已解锁）": "Auto stage (highest unlocked)",
    "阶数决定进入哪一个阶位；只有选「自动阶位（最高已解锁）」才会在运行时按画面解锁情况选择最高可用阶位。":
        "Stage selects which difficulty tier to enter. Only Auto stage (highest unlocked) reads the panel at run time and picks the highest available unlocked tier.",
    "自动最高次数（60精力/轮，不改阶位）": "Auto-max runs (60 stamina/run; stage unchanged)",
    "仅决定次数，不改变「阶数」。固定次数：按「轮数」执行。按精力自动：用当前精力 ÷ 所选领奖档（30/60）计算轮数，「轮数」为上限（1–8）。自动最高次数（60精力/轮，不改阶位）：不看「轮数」，用当前精力 ÷ 60 取最高轮次，实际领奖仍按所选 30/60 档扣精力；都先扣除保留精力，余数保留":
        "Chooses only the run count; it never changes Stage. Fixed runs: run the Runs count. Auto by stamina: compute runs from current stamina ÷ the selected reward tier (30/60); Runs is the upper limit (1–8). Auto-max runs (60 stamina/run; stage unchanged): ignore Runs and take the highest count from current stamina ÷ 60; actual claims are still charged at the selected 30/60 tier. All subtract the reserve first and keep the remainder.",
    "自动最高次数模式不使用「轮数」：按可用精力 ÷ 60 计算最高轮次；只决定次数，不改变阶位":
        "Auto-max runs ignores Runs: the highest count is available stamina ÷ 60; it only decides the run count and never changes the stage",
    "「阶数」决定进哪个阶位；「次数」只决定刷几轮。「自动阶位（最高已解锁）」才会按当前账号解锁情况选最高阶位；「自动最高次数（60精力/轮，不改阶位）」只计算轮数，不会把阶位改成最高。":
        "Stage chooses which tier to enter; Runs mode only chooses how many attempts to make. Auto stage (highest unlocked) is the only option that picks the highest tier unlocked for the current account. Auto-max runs (60 stamina/run; stage unchanged) only computes the run count and never changes the stage to the highest tier.",
    "固定次数为执行轮数；按精力自动时作为上限（1–8）":
        "Fixed: number of runs to execute; Auto by stamina: upper limit (1–8)",
    "＋ 添加条目": "＋ Add entry",
    "删除选中": "Remove selected",
    "上移": "Move up",
    "下移": "Move down",
    "保留精力": "Reserve stamina",
    "不参与分配/守卫的精力；自动次数会先扣除它，固定条目也不能把它花掉":
        "Stamina kept out of allocation/guards; auto runs subtract it first and fixed entries also cannot spend it",
    "精力不足时": "When stamina is short",
    "停止整个计划": "Stop the whole plan",
    "跳过该条目": "Skip this entry",
    "条目失败时": "When an entry fails",
    "预计消耗": "Est. cost",
    "精力计划最多 24 个条目": "A stamina plan can have at most 24 entries",
    "精力计划至少保留一个条目": "Keep at least one stamina entry",
    "精力计划：没有启用的条目。": "Stamina plan: no enabled entries.",
    "双倍 60": "Double 60",
    "单倍 30": "Single 30",
    "自动≤{n}": "Auto ≤{n}",
    "自动最高次数(60/轮)": "Auto-max runs (60/run)",
    "≤{n}": "≤{n}",
    "固定 {n}": "Fixed {n}",
    "-{n}": "-{n}",
    "停用": "Off",
    "共 {n} 条：固定 {f} 条 / 自动 {a} 条；固定预计消耗 {c} 精力（自动条目运行时按当前精力计算）。":
        "{n} entries: {f} fixed / {a} auto; fixed entries cost {c} stamina (auto entries are computed from the live stamina at run time).",
    " 其中自动最高 {m} 条（次数模式，不改阶位）：按 60 精力/轮预算取最高轮次（忽略「轮数」），实际领奖仍按所选 30/60 档扣精力，余数保留。":
        " Among them {m} auto-max (run mode only; stage unchanged): highest runs at a 60 stamina/run budget (Runs ignored); actual claims are still charged at the selected 30/60 tier and the remainder is kept.",
    " 保留 {r} 精力。": " Reserve {r} stamina.",
    "计划按表格顺序逐条执行（上移/下移或选中改参数）：固定次数先占预算，自动次数只花满足固定条目后的剩余精力（扣除保留精力）；「自动最高次数（60精力/轮，不改阶位）」只按每轮 60 精力预算计算最高轮次，忽略「轮数」，不改变所选阶位，实际领奖仍按所选 30/60 档扣费。读不到精力时所有自动条目按 0 次处理，不再盲刷。每轮打完立刻领奖；精力不足 / 条目失败按上面的规则停止或跳过，避免继续白耗。领奖面板消耗 30（双倍 60）；战斗设置默认不调整。":
        "Entries run from top to bottom (move up/down or select a row to edit): fixed runs claim their budget first; auto runs spend only what remains after fixed entries (minus the reserve). Auto-max runs (60 stamina/run; stage unchanged) only computes the highest count at a 60-stamina budget per run and ignores Runs; it never changes the selected stage. Actual claims are still charged at the selected 30/60 tier. When stamina cannot be read, all auto entries plan 0 runs instead of blind-farming. Each run claims its reward immediately; shortages/failures stop or skip by the rules above so nothing keeps burning stamina. Reward panel costs 30 (double 60); combat settings are not changed by default.",
    # ---------------- local web UI · logs slice (web/logs.html + logs.js)
    "日志操作": "Log actions",
    "日志内容": "Log content",
    "按日志级别筛选": "Filter by log level",
    "消息": "Message",
    "回到底部": "Back to bottom",
    "显示 {shown} / {total} 条": "Showing {shown} / {total} entries",
    "连接中…": "Connecting…",
    "加载失败": "Load failed",
    "自动滚动": "Auto-scroll",
    "跟随中": "Following",
    "已暂停": "Paused",
    "暂无日志": "No logs yet",
    "任务开始后显示。": "Logs appear here once a task starts.",
    "当前筛选下无日志": "No logs in this filter",
    "查看全部": "View all",
    "已清空": "Cleared",
    "清空失败": "Clear failed",
    "已导出": "Exported",
    "导出失败": "Export failed",
    "无法打开日志目录": "Could not open the log folder",

    # ---------------- native Independent page · per-item counts
    "单独运行的采集与单项任务。这里不改变「每日任务」的勾选；红藤、咖啡的局数/营业次数与领奖预算在本页单独设置并保存，其余参数沿用每日任务页。运行结束后同样核对预期与实际。": "Standalone gathering and single tasks. Daily Tasks checkboxes are not changed; Scarlet Gambit/Coffee House rounds and claim budgets are set and saved on this page, while other parameters follow Daily Tasks. Expected vs actual is verified afterwards.",
    "局数": "Rounds",
    "营业次数": "Business sessions",
    "领奖预算": "Claim budget",
    " 局": " rounds",
    "▶ 运行红藤秘弈": "▶ Run Scarlet Gambit",
    "▶ 运行咖啡工坊": "▶ Run Coffee House",
    "本次要打的完整对局数（0–10）；0=不执行。": "Number of full matches to play (0–10); 0 = do not run.",
    "全部对局合计最多成功领奖几次（0=只打不领；实际上限不超过局数）。": "Maximum successful claims across all matches (0 = play without claiming; capped by the number of matches).",
    "本次要完成的日常营业局数（0–10）；1 次=1 局营业（多单/杯），不是 1 杯。0=不执行。": "Number of full daily-business sessions (0–10); 1 session serves many orders/cups, not one cup. 0 = do not run.",
    "全部营业合计最多成功领奖几次（每局结算最多 1 次；0=只营业不领）。": "Maximum successful claims across all sessions (at most once per settlement; 0 = run without claiming).",
    "每局约 10–15 分钟；每次领奖消耗结算道具数×5 空闲行程（实测 10/20/25）。0 局=不执行；领奖预算 0=只打不领，预算/行程不足后不再领奖，剩余局不会多耗领奖资源。角色沿用每日任务页当前选择。": "About 10–15 minutes per match; each claim costs settlement items × 5 idle travel (measured 10/20/25). 0 rounds = do not run; claim budget 0 = play without claiming; once the budget or idle travel runs out, remaining rounds do not claim or spend more. Role follows the Daily Tasks page.",
    "每次=一局日常营业（约 3–5 分钟，可完成 60+ 单/杯，不是单杯）。领奖预算为全部营业合计成功领奖次数（每次营业最多领 1 次），消耗按结算页显示；0 次=不执行；预算 0=只营业不领；营业失败即停不重试。": "One session = one full daily-business run (about 3–5 minutes, 60+ orders/cups, not one cup). The claim budget is the total successful claims across sessions (at most one per session); cost follows the settlement page. 0 sessions = do not run; budget 0 = run without claiming; a failed session stops without retry.",
    "每次=一局日常营业（约 3–5 分钟，可完成 60+ 单/杯，不是单杯）。营业次数=实际要完成的营业局数；领奖预算=全部营业合计最多成功领奖次数（每局结算最多 1 次，实际上限不超过营业次数）；消耗按结算页显示。营业次数 0=不执行；预算 0=只营业不领；营业失败即停不重试。": "One session = one full daily-business run (about 3–5 minutes, 60+ orders/cups, not one cup). Business sessions is how many sessions are actually run; the claim budget is the maximum successful claims across all sessions (at most once per settlement, capped by the number of sessions); cost follows the settlement page. 0 sessions = do not run; budget 0 = run without claiming; a failed session stops without retry.",
    "单项执行只运行所选的一项（不执行启动游戏/结束等）；红藤/咖啡的次数与领奖预算在本页单独设置并保存，其余参数沿用每日任务页。结果会显示在「每日任务」页的运行状态表中。": "Single-task execution runs only the selected item (no launch/end steps); Scarlet Gambit/Coffee House rounds and claim budgets are set and saved on this page, other parameters follow Daily Tasks. Results appear in the Daily Tasks run-status table.",
    "该任务不属于独立单项（城中漫游只在每日任务的奖励领取中执行）。": "This item is not an independent single task (City Roaming runs only in Daily Tasks → Rewards).",
    "{label}为 0，未执行，也不会启动或操作游戏。": "{label} is 0; not run, and the game will not be launched or touched.",
    "红藤秘弈局数": "Scarlet Gambit rounds",
    "咖啡工坊营业次数": "Coffee House sessions",
    "精力不足时自动使用稳定剂": "Use Stabilizer automatically when stamina is short",
    "默认关闭。开启后仅在固定次数目标缺精力时，经 M 地图补充弹窗确认消耗 1 个稳定剂（名义 +60 精力，上限 240）；目标优先：最后一枚可补齐显式固定目标，规划按封顶后的有效值 min(240, 当前精力+60×枚数) 估算，实际以确认到账为准。按精力自动/自动最高不会因道具增加轮次。有效入账按库存恰好-1与实测到账计算：普通/溢出实增60记60、封顶只记实际增量（如182→240记58），自然恢复不计道具信用。库存/读数/确认异常立即停止；背包只用于只读核对库存。": "Off by default. When enabled, only a fixed-run target short of stamina may consume 1 Stabilizer through the confirmation dialog in the M map refill panel (nominal +60 stamina, cap 240). Target first: the last item may complete an explicit fixed-run target, and planning projects the capped effective value min(240, current + 60 x items); the actual confirmed credit prevails. Auto / Auto max never gains runs from items. Effective credit is recomputed from stock -1 and the observed arrival: a normal/overflow gain of 60 credits 60, while a capped gain credits only the actual increment (e.g. 182 -> 240 credits 58); natural recovery is never credited to the item. Missing stock/readings or an unconfirmed result stops immediately; the backpack is opened read-only to verify the count.",
    "每次任务最多使用": "Max uses per task",
    "一次自动任务（例如一次每日刷取体力）最多自动确认几个稳定剂；0 表示不自动使用。": "Maximum Stabilizers automatically confirmed in one automatic task (for example one daily stamina run); 0 = never use automatically.",
    "每日最多使用": "Max uses per day",
    "本地自然日内所有自动任务合计最多确认几个稳定剂；确认前即占用名额，未证实的尝试也计入，避免重复消耗。": "Maximum Stabilizers confirmed across all automatic tasks in one local calendar day. A slot is reserved before confirmation and unverified attempts still count, preventing a repeated spend.",
    "恢复道具开启：仅固定目标有缺口时自动使用稳定剂（每次任务≤{a}、每日≤{b}；目标优先，最后一枚可补齐显式固定目标，按封顶后的有效值规划，有效入账以实测到账为准；额度或容量不足/库存不足/读不到/确认异常即停）。": "Stamina item enabled: Stabilizer is used only for an explicit fixed-target shortfall (max {a} per task, {b} per day). Target first: the last item may complete an explicit fixed target; planning uses the capped effective value and credited value follows the observed arrival. Stops on insufficient quota or capacity, low stock, unknown values, or an unconfirmed use.",
    # ---------------- native custom picture backdrop (default Qt six pages)
    "已还原为上次保存的外观。": "Restored the last saved appearance.",
    "已填入默认值，保存后才会生效。": "Default values inserted; save to apply them.",
    "界面外观": "Interface appearance",
    "从本机选择一张图片作为默认原生六页共用的背景；只读取本机文件，不上传、不写日志，默认不启用。": "Choose a picture on this computer as the shared backdrop for the six native pages. It is read locally only: nothing is uploaded or logged, and no picture is enabled by default.",
    "本机图片": "Local image",
    "粘贴本机图片的绝对路径，例如 D:\\Pictures\\background.png": "Paste an absolute path to a local image, e.g. D:\\Pictures\\background.png",
    "界面外观：本机背景图片路径": "Interface appearance: local backdrop image path",
    "本机背景图片的绝对路径；也可粘贴带一对引号的路径": "Absolute path to a local backdrop image; a path wrapped in one pair of quotes is accepted",
    "浏览本机背景图片": "Browse for a local backdrop image",
    "从本机选择图片并立即预览（尚未保存）": "Choose a local image and preview it immediately (not saved yet)",
    "清除图片": "Clear image",
    "清除背景图片草稿": "Clear the draft backdrop image",
    "清除草稿中的图片并预览默认主题；保存后才会真正清除": "Remove the picture from the draft and preview the default theme; save to apply the removal",
    "背景图不透明度": "Backdrop image opacity",
    "背景图片的不透明度：0% 完全透明，100% 完全不透明": "Backdrop image opacity: 0% is fully transparent, 100% is fully opaque",
    "面板 / 卡片不透明度": "Panel / card opacity",
    "面板、卡片与侧栏的表面不透明度；不改变文字颜色和透明度": "Surface opacity for panels, cards and the sidebar; text colour and opacity are unchanged",
    "面板或卡片不透明度": "Panel or card opacity",
    "主题遮罩强度": "Theme scrim strength",
    "叠在图片上的主题遮罩强度：0% 无遮罩，100% 最强；深色主题压暗，浅色主题提亮": "Strength of the theme scrim over the picture: 0% none, 100% strongest; dark theme darkens, light theme brightens",
    "铺放方式": "Placement",
    "铺满窗口（cover）": "Fill the window (cover)",
    "完整显示（contain）": "Show the whole image (contain)",
    "图片铺放方式": "Image placement",
    "铺放方式：cover 铺满并裁切，contain 完整显示；不会拉伸变形": "Placement: cover fills and crops; contain shows the whole image without stretching",
    "对齐位置": "Anchor",
    "图片对齐位置": "Image anchor position",
    "图片在窗口中的对齐锚点；铺满裁切时决定保留哪一侧": "Anchor for the picture inside the window; with cover cropping it decides which side is kept",
    "居中": "Center",
    "顶部": "Top",
    "底部": "Bottom",
    "左侧": "Left",
    "右侧": "Right",
    "默认主题": "Default theme",
    "未启用背景图片，界面保持当前原生主题。": "No backdrop image is active; the interface keeps the current native theme.",
    "还原为已保存": "Revert to saved",
    "还原为已保存的外观": "Revert to the saved appearance",
    "丢弃草稿，恢复为上次成功保存的外观": "Discard the draft and restore the last successfully saved appearance",
    "填入默认值": "Insert defaults",
    "填入默认外观数值": "Insert default appearance values",
    "把控件恢复为默认外观并预览；尚未保存": "Reset the controls to default appearance and preview; not saved yet",
    "保存外观": "Save appearance",
    "保存界面外观": "Save interface appearance",
    "验证并保存当前外观；保存失败会恢复上次已保存的外观": "Validate and save the current appearance; a failed save restores the last saved appearance",
    "仅支持本机 PNG、JPG、JPEG、WebP、BMP，单文件不超过 20 MB、源图不超过 24 MP。选择图片或拖动滑块会实时预览；点击“保存外观”后才会写入配置并在重启后保留。": "Local PNG, JPG, JPEG, WebP or BMP only; at most 20 MB per file and 24 MP per source image. Choosing an image or moving a slider previews live; click Save appearance to persist it across restarts.",
    "提示：面板或遮罩不透明度越低，文字越可能受底图干扰；可随时还原为已保存或填入默认值。": "Tip: lower panel or scrim opacity makes text more likely to be affected by the picture. You can always revert to saved or insert defaults.",
    "外观已保存并应用。": "Appearance saved and applied.",
    "正在保存外观…": "Saving appearance…",
    "正在保存…": "Saving…",
    "源图 {sw}×{sh} · 原生预览 {w}×{h} · 解码像素 {kb} KB": "Source {sw}×{sh} · Native preview {w}×{h} · Decoded pixels {kb} KB",
    "选择背景图片": "Choose background image",
    "图片文件 (*.png *.jpg *.jpeg *.webp *.bmp)": "Image files (*.png *.jpg *.jpeg *.webp *.bmp)",
    "正在读取本机图片并生成安全预览…": "Reading the local image and building a safe preview…",
    "正在准备预览…": "Preparing preview…",
    "正在预览…": "Previewing…",
    "正在读取界面外观设置…": "Reading appearance settings…",
    "正在读取…": "Reading…",
    "保存失败 · 当前仍为上次保存的外观。": "Save failed · the last saved appearance is still active.",
    "保存失败": "Save failed",
    "已应用": "Applied",
    "背景图片不可用，当前使用默认主题。": "Backdrop image unavailable; using the default theme.",
    "不可用": "Unavailable",
    "实时预览 · 更改尚未保存。": "Live preview · changes are not saved yet.",
    "实时预览": "Live preview",
    "预览失败 · 保留上次有效外观。": "Preview failed · keeping the last valid appearance.",
    "预览失败": "Preview failed",
    "已保存并应用。": "Saved and applied.",
    "界面外观设置已保存并应用。": "Interface appearance saved and applied.",
}
