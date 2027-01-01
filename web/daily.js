/* CSP · 每日任务页 logic (daily.js)
 * Plain ES2017 in an IIFE; no eval, no inline handlers, no remote resources.
 * All dynamic strings are written with textContent / DOM nodes. The page never
 * writes config itself: every change is validated and persisted by cspDaily. */
(function () {
  'use strict';

  const LANG = { current: 'zh' };
  const EN = {
    /* ---------- static UI ---------- */
    "每日例程": "Daily Ritual",
    "每日任务": "Daily Tasks",
    "编排六步例程，按固定顺序执行，并在每一步后核对预期与实际。未勾选的步骤不会执行。": "Run selected steps in order and reconcile each result.",
    "连接中…": "Connecting…",
    "已连接": "Connected",
    "正在载入": "Loading",
    "读取今日编排": "Loading today's plan",
    "开始": "Run",
    "干跑": "Dry run",
    "停止": "Stop",
    "正在停止…": "Stopping…",
    "开始每日任务": "Start Daily Tasks",
    "干跑分析": "Dry run",
    "今日流程": "Today's Flow",
    "全选": "Select all",
    "清空": "Clear",
    "启动游戏": "Launch game",
    "已在世界时跳过": "Skipped if already in world",
    "游戏已在世界时跳过启动；否则调用启动/登录流程并等待进入世界。": "Skips if already in world; otherwise launches the game and waits for the world.",
    "自动日常": "Auto dailies",
    "刷取体力 · 红藤秘弈 · 咖啡工坊": "Spend stamina · Scarlet Gambit · Coffee House",
    "领取邮件": "Claim mail",
    "刷取体力": "Spend stamina",
    "列表顺序即优先级；新条目会复制当前展开的条目。": "List order is priority.",
    "添加条目": "Add entry",
    "保留精力": "Reserve stamina",
    "恢复体力道具": "Stamina recovery item",
    "精力不足时自动使用稳定剂": "Use Stabilizer automatically when stamina is short",
    "每次任务最多使用": "Max uses per task",
    "每日最多使用": "Max uses per day",
    "恢复道具默认关闭；开启后仅补固定次数目标的缺口（每枚名义60精力，上限240），按精力自动/自动最高不加轮次。目标优先：最后一枚可补齐显式固定目标，规划按封顶后的有效值估算；实际有效入账以库存-1与实测到账为准，封顶时只记实际增量（如182→240记58），自然恢复不计入道具信用。库存不足、读不到、额度或容量不足或确认异常即停。": "Off by default. When enabled, only a fixed-run target shortfall may use Stabilizer (nominal 60 stamina per item, cap 240); Auto / Auto max gains no runs. Target first: the last item may complete an explicit fixed target, and planning projects the capped effective value. Actual effective credit is verified from stock -1 and the observed arrival; a capped gain credits only the actual increment (e.g. 182 -> 240 credits 58), and natural recovery is not credited to the item. Stops on low stock, unreadable values, insufficient quota or capacity, or an unconfirmed use.",
    "精力不足时": "When stamina is short",
    "停止整个计划": "Stop the whole plan",
    "跳过该条目": "Skip this entry",
    "条目失败时": "When an entry fails",
    "战前设置": "Pre-run check",
    "开打前自检并开启简化模式与五项辅助": "Verify and enable Simplified mode + five assists before battle",
    "固定条目先占预算，自动条目只花扣除保留精力后的余量；读不到精力时自动条目按 0 次处理。每轮打完即领奖，领奖扣 30 精力（双倍 60）。": "Fixed entries claim the budget first; auto entries only spend what remains after the reserve. If stamina cannot be read, auto entries plan 0 runs. Each run claims its reward: 30 stamina (60 for double).",
    "红藤秘弈": "Scarlet Gambit",
    "角色": "Character",
    "领奖次数": "Claims",
    "营业次数": "Business sessions",
    "领奖预算": "Claim budget",
    "自动打一局（约 10–15 分钟）；每次领奖消耗结算道具数 × 5 空闲行程，0 = 只玩不领。": "Plays one run (~10–15 min); each claim costs the number of settlement items × 5 idle trips. 0 = play only.",
    "咖啡工坊": "Coffee House",
    "每次=一局日常营业（约 3–5 分钟，可完成 60+ 单/杯，不是单杯）。营业次数=实际要完成的营业局数；领奖预算=全部营业合计最多成功领奖次数（每局结算最多 1 次，实际上限不超过营业次数）；消耗按结算页显示。营业次数 0=不执行；预算 0=只营业不领；营业失败即停不重试。": "One session = one full daily-business run (about 3–5 minutes, 60+ orders/cups, not one cup). Business sessions is how many sessions are actually run; the claim budget is the maximum successful claims across all sessions (at most once per settlement, capped by the number of sessions); cost follows the settlement page. 0 sessions = do not run; budget 0 = run without claiming; a failed session stops without retry.",
    "送礼": "Send gift",
    "今日待办有送礼任务时送 1 次": "One gift when today's to-do list has a gift task",
    "礼物策略": "Gift strategy",
    "最低默契（默认 ≤400）": "Lowest trust (default, ≤400)",
    "优先指定礼物（找不到 → 最低默契）": "Prefer named gift (fallback → lowest trust)",
    "只送指定礼物（找不到 → 跳过不送）": "Only named gift (not found → skip)",
    "指定礼物": "Named gift",
    "优先 / 只送模式生效": "Used by Prefer / Only modes",
    "角色沿用「同谋」上次查看的档案；默认选择默契增量最低且 ≤400 的礼物，明确指定的礼物允许超过 400。": "Uses the last profile viewed under Associate. Picks the lowest trust gain ≤400 by default; a named gift may exceed 400.",
    "执行细节": "Execution notes",
    "今日待办有送礼任务时送 1 次；角色走「同谋」上次查看的档案。默认自动选默契增量最低且 ≤400 的礼物；明确指定的礼物允许超过 400。未完成任务/送礼次数用完会跳过，不会重复送。": "Sends 1 gift when today's to-do has a gift task; skips if missing or out of attempts. Never sends twice.",
    "奖励领取": "Claim rewards",
    "只领取，不点前往": "Claim only, never Go",
    "地产收益": "Property income",
    "城中漫游": "City Roaming",
    "左上角「当前可领取」": "Top-left \"Claimable\" badge",
    "F2 → 待办事项 → 城中漫游": "F2 → To-do → City Roaming",
    "地产以「当前可领取」徽标消失为准；漫游领取已完成任务与 20 / 40 / 60 / 80 / 100 活跃档位礼包。": "Property counts when the \"Claimable\" badge disappears; Roaming claims finished tasks and 20/40/60/80/100 activity gifts.",
    "地产：ESC → 地产 → 点左上角「当前可领取」，点后徽标消失才算领到。城中漫游：按 F2 打开待办事项 → 城中漫游，领取已完成任务与 20/40/60/80/100 活跃档位礼包（只点领取，不点前往）。": "Property: ESC → Property → click \"Claimable\" at top-left; claimed only when the badge disappears. City Roaming: press F2 → To-do → City Roaming, claim finished tasks and the 20/40/60/80/100 activity gifts (only Claim buttons, never Go).",
    "希尔伯特旅馆": "Hilbert Hotel",
    "周上限 3000": "Weekly cap 3000",
    "执行层级": "Tiers",
    "摩登时代": "Modern Era",
    "窃语与秘辛": "Whispers & Secrets",
    "辉煌岁月": "Glorious Years",
    "难度": "Difficulty",
    "自动（最高可用）": "Auto (highest available)",
    "难度 I": "Difficulty I",
    "难度 II": "Difficulty II",
    "难度 III": "Difficulty III",
    "难度 IV": "Difficulty IV",
    "每次房间数": "Rooms per run",
    "间": "rooms",
    "次数": "Runs",
    "周积分满 3000 即停": "Stop when weekly points reach 3000",
    "协战自动奇袭（2/3/4）": "Auto assist bursts (2/3/4)",
    "F2 → 待办事项 → 希尔伯特旅馆 → 旅馆卡片 → 大厅 → 选层级/难度 → 登记入住。三个层级可分别勾选或全选：多选时按周功绩从高到低排序（摩登 II 优先），每层固定打满 12 间，周积分到 3000 即停；单层仍按「每次房间数/次数」执行。难度「自动」会选择最高已解锁且无需「自选启示」的档位，点到未解锁档位会自动回退；手动选到需要自选奖励的 III/IV 档会停止并提示。已有进行中的进度会继续而不会终止。每间房战斗后按主控流派选催化剂/礼宾卡；流程结束重新读取 F2 旅馆页核对周积分。": "F2 → To-do → Hilbert Hotel → hotel card → lobby → pick tier/difficulty → check in. The three tiers can be ticked individually or with Select all: with multiple tiers they run ordered by expected weekly points (Modern II first), always play all 12 rooms per tier, and stop once weekly points reach 3000; a single tier keeps Rooms per run / Runs. Difficulty Auto picks the highest unlocked option that needs no self-selected epiphanies, and falls back when an option is locked; a manual III/IV that requires self-selected rewards stops with a notice. An in-progress run is resumed, not aborted. After each room, catalyst/courtesy cards follow the main character's build; the F2 hotel tab is re-read at the end to verify weekly points.",
    "阵容默认按账号现有图鉴自动择优：主控灰姑娘（厄什栗）/侦探等，2/3/4 号位优先馨西亚二世（聚怪）+考狄莱（破韧）+尔阁（增伤）。": "By default the roster is chosen automatically from the account's unlocked collection: main Cinderella (厄什栗) / Detective and similar; slots 2/3/4 prefer 馨西亚二世 (gather) + 考狄莱 (break) + 尔阁 (amplify).",
    "结束": "Finish",
    "流程收尾 · 可选动作": "Clean-up · optional actions",
    "关闭游戏": "Close game",
    "关闭脚本（CSP）": "Close script (CSP)",
    "流程全部结束后的收尾动作；可单独选、同时选或都不选。关闭游戏先于关闭脚本执行。": "The game closes before the script exits.",
    "预期与实际": "Expected vs Actual",
    "每完成一项即核对；不符或失败会标红。": "Reconciles each item as it finishes; mismatches and failures are flagged red.",
    "尚未勾选任何步骤": "No steps selected yet",
    "在左侧编排后，这里会预先列出每项的预期结果。": "Tick steps on the left to preview each expected result here.",
    "完成": "Done",
    "跳过": "Skipped",
    "注意": "Review",
    "不符 / 失败": "Mismatch / Failed",
    "清空状态": "Clear status",
    "定时执行": "Schedule",
    "每日执行时间": "Daily run time",
    "每天定时执行": "Run daily at this time",
    "上次运行": "Last Run",
    "本次会话尚无运行记录。完成一次任务后，这里会保留结果摘要与用时。": "Completed runs show a summary and duration here.",
    "运行日志": "Run Log",
    "暂无运行日志": "No logs yet",
    "开始任务后，进度、核对结果与异常原因会实时显示在这里。": "Progress and errors appear here once a task starts.",
    "仅保存在本机会话，不上传网络": "Session-only · never uploaded",
    "回到最新": "Back to latest",

    /* ---------- data / save status ---------- */
    "已保存 {time}": "Saved {time}",
    "正在保存…": "Saving…",
    "保存失败": "Save failed",
    "保存失败：{message} 已恢复为上次保存的配置。": "Save failed: {message} Restored the last saved configuration.",
    "字段校验失败：{field}（{reason}）": "Invalid field: {field} ({reason})",
    "缺少字段": "missing field",
    "未知字段": "unknown field",
    "类型错误": "wrong type",
    "超出范围": "out of range",
    "取值无效": "invalid value",
    "内容过长": "too long",
    "条目过多": "too many entries",
    "至少保留一个条目": "at least one entry is required",
    "时间格式应为 HH:mm": "time must be HH:mm",
    "包含不允许的控制字符": "contains control characters",
    "不能为空": "must not be empty",
    "任务正在运行，暂时不能修改或启动。": "A task is running; editing and starting are locked until it finishes.",
    "没有启用任何步骤。请先勾选要执行的项目。": "No steps are enabled. Tick at least one item first.",
    "当前没有运行中的任务。": "No task is running right now.",
    "未能启动任务。请确认没有其他任务在运行，并检查运行日志（可能需要管理员权限）。": "The task did not start. Make sure nothing else is running and check the run log (administrator rights may be required).",
    "启动任务时出错，请查看运行日志。": "Starting the task failed. Please check the run log.",
    "停止请求发送失败，请稍后重试。": "Could not send the stop request. Please try again.",
    "请求参数无效。": "The request parameters were invalid.",
    "本地界面响应超时，请重试。": "The local UI timed out. Please try again.",
    "配置保存失败，已恢复上次保存的内容。请检查 config.json 是否可写。": "Saving the configuration failed. The last saved content was restored. Check that config.json is writable.",
    "本地界面暂不可用，请重试。": "The local UI is unavailable. Please try again.",
    "无法连接本地界面（{code}）。请确认页面由 CSP 本地宿主加载后重试。": "Could not connect to the local UI ({code}). Open this page through the CSP local host and try again.",
    "操作失败，请重试。": "The action failed. Please try again.",

    /* ---------- flow summary / stamina ---------- */
    "尚未启用任何步骤。勾选后即可开始。": "No steps enabled yet. Tick a step to begin.",
    "将执行 {n} 项：": "Will run {n} items: ",
    "精力计划 · {n} 条": "Stamina plan · {n} entries",
    "精力计划：没有启用的条目。": "Stamina plan: no enabled entries.",
    "共 {n} 条：固定 {f} 条 / 自动 {a} 条；固定预计消耗 {c} 精力（自动条目运行时按当前精力计算）。": "{n} entries: {f} fixed / {a} auto; fixed entries will spend {c} stamina (auto entries are calculated at run time from current stamina).",
    "其中自动最高 {m} 条（次数模式，不改阶位）：按 60 精力/轮预算取最高轮次（忽略「轮数」），实际领奖仍按所选 30/60 档扣精力，余数保留。": "Among them {m} auto-max (run mode only; stage unchanged): highest runs at a 60 stamina/run budget (Runs ignored); actual claims are still charged at the selected 30/60 tier and the remainder is kept.",
    "保留 {r} 精力。": "Reserve {r} stamina.",

    /* ---------- plan entry editor ---------- */
    "启用 / 停用此条目": "Enable / disable this entry",
    "启用条目 {n}": "Enable entry {n}",
    "上移条目 {n}": "Move entry {n} up",
    "下移条目 {n}": "Move entry {n} down",
    "上移": "Move up",
    "下移": "Move down",
    "已停用": "Disabled",
    "固定 {runs} 轮 · −{spend} 精力": "Fixed {runs} runs · −{spend} stamina",
    "自动 ≤{runs} 轮 · ≤{spend} 精力": "Auto ≤{runs} runs · ≤{spend} stamina",
    "次数·自动最高（60/轮） · 实际每轮 −{cost} 精力": "Runs: auto-max (60/run) · actual −{cost} stamina per run",
    "分类": "Category",
    "副本": "Dungeon",
    "阶数": "Stage",
    "领奖": "Reward",
    "模式": "Mode",
    "轮数": "Runs",
    "一阶（已实测）": "Stage I (verified)",
    "自动阶位（最高已解锁）": "Auto stage (highest unlocked)",
    "{stage}（未实机验证）": "{stage} (not live-verified)",
    "自动": "Auto",
    "一阶": "Stage I",
    "二阶": "Stage II",
    "三阶": "Stage III",
    "四阶": "Stage IV",
    "五阶": "Stage V",
    "六阶": "Stage VI",
    "单倍 · 扣 30 精力": "Single · 30 stamina",
    "双倍 · 扣 60 精力": "Double · 60 stamina",
    "固定次数": "Fixed runs",
    "按精力自动": "Auto by stamina",
    "自动最高次数（60精力/轮，不改阶位）": "Auto-max runs (60 stamina/run; stage unchanged)",
    "轮数（自动最高忽略）": "Runs (ignored by Auto max)",
    "自动最高次数模式不使用「轮数」：按可用精力 ÷ 60 计算最高轮次；只决定次数，不改变阶位": "Auto-max runs ignores Runs: the highest count is available stamina ÷ 60; it only decides the run count and never changes the stage",
    "删除此条目": "Delete this entry",
    "修改即时保存；上移 / 下移可调整执行顺序。": "Changes save instantly; use Up / Down to change execution order.",
    "减少条目 {n} 的轮数": "Decrease runs for entry {n}",
    "增加条目 {n} 的轮数": "Increase runs for entry {n}",

    /* ---------- notes ---------- */
    "多层级：每层固定打满 12 间，按周功绩从高到低排序。": "Multiple tiers: all 12 rooms per tier, ordered by expected weekly points.",
    "周积分到 3000 即停。": "Stops when weekly points reach 3000.",
    "周积分满 3000 仍继续。": "Continues even after weekly points reach 3000.",
    "单层级：按「每次房间数 × 次数」执行。": "Single tier: follows Rooms per run × Runs.",
    "阵容来源：自动择优（team_mode=auto），按账号图鉴选择主控与 2/3/4 号位。": "Lineup source: auto-select (team_mode=auto), choosing the main and slots 2/3/4 from the account's collection.",
    "阵容来源：手动沿用已保存的阵容（team_mode=manual），本页不修改阵容。": "Lineup source: manual, using the saved lineup (team_mode=manual). This page does not edit the lineup.",
    "流程结束后将关闭游戏窗口。": "The game window will be closed when the flow ends.",
    "流程结束后将退出 CSP（关闭脚本）。": "CSP will exit when the flow ends (Close script).",
    "未启用定时。开启后，应用运行期间每天到点自动开始。": "Schedule is off. When enabled, it starts automatically at this time each day while the app is running.",
    "下次触发：{when} · 本机时间；应用运行期间有效。": "Next trigger: {when} · local time; active while the app is running.",
    "今天 {time}": "Today {time}",
    "明天 {time}": "Tomorrow {time}",
    "定时时间格式无效，请使用 HH:mm（00:00–23:59）。": "Invalid schedule time. Use HH:mm (00:00–23:59).",

    /* ---------- deck ---------- */
    "待命": "Standing by",
    "项已就绪": "items ready",
    "尚未选择步骤": "No steps selected",
    "按左侧固定顺序执行": "Runs in the fixed order on the left",
    "至少勾选一个步骤后即可开始": "Tick at least one step to start",
    "尚未开始 · 计划执行 {n} 项": "Not started · {n} items planned",
    "尚未启用任何步骤": "No steps enabled",
    "正在准备干跑": "Preparing dry run",
    "正在启动": "Starting",
    "正在确认运行条件…": "Checking run conditions…",
    "正在提交运行请求…": "Submitting run request…",
    "干跑中": "Dry running",
    "运行中": "Running",
    "按固定顺序执行中": "Running in order",
    "准备执行下一项…": "Preparing the next item…",
    "正在停止": "Stopping",
    "等待安全退出": "Waiting for a safe exit",
    "当前动作会在安全检查点结束": "The current action stops at the next safe checkpoint",
    "正在停止 · 请稍候…": "Stopping…",
    "干跑完成": "Dry run complete",
    "已完成": "Complete",
    "需留意": "Review needed",
    "干跑分析完成": "Dry run finished",
    "全部步骤已完成": "All steps completed",
    "已完成，请核对结果": "Finished — review the results",
    "本次结束：{summary}": "Finished: {summary}",
    "用时 {t}": "Took {t}",
    "报告 {name}": "Report {name}",
    "已停止": "Stopped",
    "本次运行已停止": "This run was stopped",
    "未完成的步骤不再执行": "Remaining steps will not run",
    "已停止 · 已保留当前结果，未完成项不再执行": "Stopped · finished results are kept; unfinished items will not run",
    "运行中断": "Interrupted",
    "未收到完成汇总": "No completion summary received",
    "运行未正常结束，请查看运行日志": "The run did not finish normally — check the run log",
    "运行中断 · 请检查运行日志后重试": "Interrupted · check the run log and try again",
    "其他任务运行中": "Another task is running",
    "编排暂时锁定": "Editing locked",
    "当前有其他任务在运行": "Another task is running",
    "同一时间只执行一个任务，完成后再开始日程": "Only one task runs at a time; start the ritual after it finishes",
    "其他任务运行中 · 编排暂时锁定": "Another task is running · editing is locked",
    "完成 {n} 项": "{n} done",
    "跳过 {n} 项": "{n} skipped",
    "注意 {n} 项": "{n} to review",
    "不符 {n} 项": "{n} mismatched",
    "失败 {n} 项": "{n} failed",
    "干跑 {n} 项": "{n} dry-planned",
    "无结果": "No results",
    "{s} 秒": "{s}s",
    "{m} 分 {s} 秒": "{m}m {s}s",
    "{m} 分": "{m}m",
    "任务已完成": "Task completed",
    "干跑已完成": "Dry run completed",
    "任务已停止": "Task stopped",
    "任务未正常结束，请查看日志": "The task ended unexpectedly — check the log",
    "结束 · {summary}": "Finished · {summary}",
    "正在执行…": "Running…",
    "已请求退出 CSP": "CSP exit requested",

    /* ---------- ledger ---------- */
    "预期": "Expected",
    "实际": "Actual",
    "备注": "Note",
    "待执行": "Queued",
    "等待": "Waiting",
    "计划": "Planned",
    "未执行": "Not run",
    "本次运行已停止，未完成项不再执行": "This run was stopped; unfinished items did not run",
    "运行已停止，未完成项不再执行": "Run stopped; unfinished items did not run",
    "{n} 项": "{n} items",

    /* ---------- last run / logs ---------- */
    "全部符合": "All clear",
    "需核对": "Review",
    "已中断": "Interrupted",
    "干跑标签": "Dry run",
    "未完成": "Incomplete",
    "运行已停止": "Run stopped",
    "运行未正常结束": "Run ended unexpectedly",
    "信息": "Info",
    "成功": "OK",
    "警告": "Warn",
    "错误": "Error",
    "红蔷薇": "Red Rose",
    "阿芙": "Alf",
    "劳伦": "Lorin",
    "边沁": "Bentham",
    "尔阁": "Argos",
    "库拉蒂": "Gratia",
    "启动游戏": "Launch game",
    "领取邮件": "Claim mail",
    "刷取体力": "Spend stamina",
    "城中漫游（F2）": "City Roaming (F2)",
    "关闭脚本": "Close script",
    "编辑条目 {n}": "Edit entry {n}",
    "减少": "Decrease",
    "增加": "Increase",
    "请先修正标红的表单字段。": "Fix the highlighted fields first.",
    "已发送停止请求，等待当前动作安全退出。": "Stop requested; waiting for the current action to exit safely.",
    "全选同时勾选了「关闭游戏」与「关闭脚本」；可在步骤 06 取消。": "Select all also ticks Close game and Close script; untick them in step 06 if not wanted.",
    "本地界面连接失败": "Local UI connection failed",
    "连接失败": "Connection failed",
    "本地界面不可用": "Local UI unavailable",
    "不符": "Mismatch",
    "失败": "Failed",
    "保存失败：{message}": "Save failed: {message}",
    "次": " times"
  };

  /* Concise zh display copy for selected keys. Keys stay unchanged so EN lookup is stable. */
  const ZH = {
    "编排六步例程，按固定顺序执行，并在每一步后核对预期与实际。未勾选的步骤不会执行。": "按固定顺序执行所选步骤，并逐项核对结果。",
    "游戏已在世界时跳过启动；否则调用启动/登录流程并等待进入世界。": "已在世界则跳过；否则启动游戏并等待进入世界。",
    "列表顺序即优先级；新条目会复制当前展开的条目。": "列表顺序即优先级。",
    "角色沿用「同谋」上次查看的档案；默认选择默契增量最低且 ≤400 的礼物，明确指定的礼物允许超过 400。": "角色取「同谋」上次查看的档案；默认选默契增量最低且 ≤400 的礼物，指定礼物可超过 400。",
    "今日待办有送礼任务时送 1 次；角色走「同谋」上次查看的档案。默认自动选默契增量最低且 ≤400 的礼物；明确指定的礼物允许超过 400。未完成任务/送礼次数用完会跳过，不会重复送。": "待办有送礼任务时送 1 次；任务缺失或次数用完则跳过，不重复赠送。",
    "地产以「当前可领取」徽标消失为准；漫游领取已完成任务与 20 / 40 / 60 / 80 / 100 活跃档位礼包。": "地产以「当前可领取」徽标消失为准；漫游领已完成任务与 20/40/60/80/100 活跃礼包。",
    "流程全部结束后的收尾动作；可单独选、同时选或都不选。关闭游戏先于关闭脚本执行。": "关闭游戏先于关闭脚本执行。",
    "每完成一项即核对；不符或失败会标红。": "每完成一项即核对；不符或失败标红。",
    "在左侧编排后，这里会预先列出每项的预期结果。": "勾选左侧步骤后，这里会列出预期结果。",
    "本次会话尚无运行记录。完成一次任务后，这里会保留结果摘要与用时。": "完成一次任务后显示摘要与用时。",
    "开始任务后，进度、核对结果与异常原因会实时显示在这里。": "任务开始后，进度与异常会显示在这里。",
    "仅保存在本机会话，不上传网络": "仅保存在本次会话，不上传",
    "暂无运行日志": "暂无日志",
    "字段校验失败：{field}（{reason}）": "字段无效：{field}（{reason}）",
    "按固定顺序执行中": "按顺序执行中",
    "正在停止 · 请稍候…": "正在停止…",
    "请先修正标红的表单字段。": "请先修正标红的字段。"
  };

  function t(key, vars) {
    const table = LANG.current === 'en' ? EN : Object.prototype.hasOwnProperty.call(ZH, key) ? ZH : null;
    let s = table && Object.prototype.hasOwnProperty.call(table, key) ? table[key] : key;
    if (vars) {
      for (const k of Object.keys(vars)) {
        s = s.split('{' + k + '}').join(String(vars[k]));
      }
    }
    return s;
  }

  const $ = function (id) { return document.getElementById(id); };
  function el(tag, className, text) {
    const n = document.createElement(tag);
    if (className) n.className = className;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }
  const SVG_NS = 'http://www.w3.org/2000/svg';
  function makeTickBox() {
    const box = el('span', 'box');
    box.setAttribute('aria-hidden', 'true');
    const svg = document.createElementNS(SVG_NS, 'svg');
    svg.setAttribute('class', 'tick');
    const use = document.createElementNS(SVG_NS, 'use');
    use.setAttribute('href', '#i-check');
    svg.appendChild(use);
    box.appendChild(svg);
    return box;
  }
  function clone(v) { return JSON.parse(JSON.stringify(v)); }
  function clampInt(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function pad2(n) { return String(Math.max(0, Math.floor(Number(n) || 0))).padStart(2, '0'); }
  function nowClock() {
    const d = new Date();
    return pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds());
  }
  function todayStamp() {
    const d = new Date();
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }
  const TIME_RE = /^([01]\d|2[0-3]):[0-5]\d$/;
  const ACTIVE_PHASES = { starting: true, running: true, stopping: true };
  function isRunActive(run) { return !!(run && ACTIVE_PHASES[run.phase]); }

  const state = {
    ready: false, api: null, busy: false, run: null, lastRun: null,
    plan: null, confirmedPlan: null, derived: null, confirmedDerived: null,
    meta: null, language: 'zh', version: '', logs: [], logSeen: new Set(), logNextSeq: 0
  };
  const ui = {
    expandedEntry: 0, submitting: false, pendingAction: false, stopPending: false,
    logFollow: true, planListSig: '', notified: new Set(), startedAt: 0
  };
  const save = { desired: 0, saved: 0, running: false, promise: null };
  const pendingBoot = { envelope: null, logs: [] };

  /* ------------------------------------------------------------------ errors / feedback */
  const ERROR_REASONS = {
    validation_failed: null, busy: '任务正在运行，暂时不能修改或启动。', no_steps: '没有启用任何步骤。请先勾选要执行的项目。',
    not_running: '当前没有运行中的任务。', not_started: '未能启动任务。请确认没有其他任务在运行，并检查运行日志（可能需要管理员权限）。',
    start_failed: '启动任务时出错，请查看运行日志。', stop_failed: '停止请求发送失败，请稍后重试。', invalid_argument: '请求参数无效。',
    timeout: '本地界面响应超时，请重试。', transport_error: '本地界面暂不可用，请重试。', save_failed: '配置保存失败，已恢复上次保存的内容。请检查 config.json 是否可写。',
    validation: null
  };
  const REASON_TEXT = {
    missing_field: '缺少字段', unknown_field: '未知字段', wrong_type: '类型错误', out_of_range: '超出范围',
    invalid_value: '取值无效', too_long: '内容过长', too_many_entries: '条目过多', too_few_entries: '至少保留一个条目',
    invalid_time: '时间格式应为 HH:mm', control_chars: '包含不允许的控制字符', empty: '不能为空'
  };
  function formatError(err) {
    const code = err && err.code ? String(err.code) : 'unknown';
    if (code === 'validation_failed') {
      const field = err && err.field ? String(err.field) : 'plan';
      const reasonKey = err && err.reason ? String(err.reason) : 'invalid_value';
      const reason = t(REASON_TEXT[reasonKey] || reasonKey);
      return t('字段校验失败：{field}（{reason}）', { field: field, reason: reason });
    }
    if (code === 'snapshot_failed' || code === 'unsupported' || code === 'clear_failed' || code === 'invalid_argument' || code === 'transport_error' || code === 'method_unavailable') {
      return t(ERROR_REASONS[code] || '操作失败，请重试。');
    }
    if (ERROR_REASONS[code]) return t(ERROR_REASONS[code]);
    return t('操作失败，请重试。');
  }
  let alertTimer = null;
  let toastTimer = null;
  function showPlanAlert(message) {
    const box = $('planAlert');
    if (!box) return;
    $('planAlertText').textContent = message;
    box.hidden = false;
    if (alertTimer) clearTimeout(alertTimer);
    alertTimer = null;
  }
  function clearPlanAlert() {
    const box = $('planAlert');
    if (box) box.hidden = true;
  }
  function showToast(message, kind) {
    const node = $('toast');
    if (!node) return;
    node.textContent = message;
    node.className = 'toast' + (kind ? ' is-' + kind : '');
    node.hidden = false;
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { node.hidden = true; }, 3600);
  }
  function setSaveNote(kind, message) {
    const node = $('saveNote');
    if (!node) return;
    node.className = 'save-note' + (kind ? ' is-' + kind : '');
    node.textContent = message || '';
  }
  function setPill(kind, message) {
    const pill = $('bridgePill');
    if (pill) pill.className = 'conn-pill ' + kind;
    const txt = $('pillText');
    if (txt) txt.textContent = message;
  }
  function setSchedError(message) {
    const box = $('schedError');
    const input = $('inpSchedTime');
    if (!box || !input) return;
    if (message) {
      box.textContent = message;
      box.hidden = false;
      input.setAttribute('aria-invalid', 'true');
    } else {
      box.hidden = true;
      box.textContent = '';
      input.removeAttribute('aria-invalid');
    }
  }

  /* ------------------------------------------------------------------ i18n */
  function applyStaticLanguage() {
    const nodes = document.querySelectorAll('[data-i18n]');
    for (let i = 0; i < nodes.length; i++) {
      const key = nodes[i].getAttribute('data-i18n');
      if (key) nodes[i].textContent = t(key);
    }
    document.documentElement.lang = LANG.current === 'en' ? 'en' : 'zh-CN';
    document.documentElement.dataset.language = LANG.current;
  }

  /* ------------------------------------------------------------------ save manager */
  function setSaving(kind, text) { setSaveNote(kind, text); }
  function markSaved() {
    const stamp = nowClock();
    setSaveNote('saved', t('已保存 {time}', { time: stamp }));
    document.documentElement.dataset.savedAt = stamp;
  }
  function requestSave() {
    save.desired++;
    setSaveNote('saving', t('正在保存…'));
    if (!save.running) {
      save.running = true;
      save.promise = runSaveLoop().then(function (ok) {
        save.running = false;
        return ok;
      }, function () {
        save.running = false;
        return false;
      });
    }
    return save.promise;
  }
  async function runSaveLoop() {
    while (save.desired > save.saved) {
      if (!state.api) return false;
      const v = save.desired;
      const snapshot = clone(state.plan);
      let res = null;
      try { res = await state.api.savePlan(snapshot); } catch (err) { res = null; }
      if (!res || !res.ok) {
        const err = (res && res.error) || { code: 'transport_error' };
        save.desired = save.saved;
        try {
          rollbackAfterSaveFailure(err);
        } catch (failErr) {
          document.documentElement.dataset.rollbackError = String(failErr && failErr.stack || failErr);
          setSaveNote('error', t('保存失败'));
        }
        return false;
      }
      save.saved = v;
      state.confirmedPlan = clone(res.plan);
      state.confirmedDerived = res.derived;
      if (v === save.desired) {
        clearPlanAlert();
        applyServerPlan(res.plan, res.derived, {});
        markSaved();
      }
    }
    return save.desired === save.saved;
  }
  function rollbackAfterSaveFailure(err) {
    const message = formatError(err);
    if (state.confirmedPlan) {
      state.plan = clone(state.confirmedPlan);
      state.derived = clone(state.confirmedDerived);
      setSchedError('');
      try {
        syncStaticControlsFromPlan();
        renderPlanList({});
        renderDerivedLocal();
      } catch (rollbackErr) {
        document.documentElement.dataset.rollbackError = String(rollbackErr && rollbackErr.stack || rollbackErr);
      }
    }
    setSaveNote('error', t('保存失败'));
    showPlanAlert(t('保存失败：{message}', { message: message }));
  }
  async function flushSave() {
    try {
      if (save.running) await save.promise;
      if (save.desired > save.saved) await requestSave();
      return save.desired === save.saved;
    } catch (err) {
      return false;
    }
  }
  function entriesSignature(plan) {
    try { return JSON.stringify(plan.stamina_plan.entries); } catch (e) { return ''; }
  }

  /* ------------------------------------------------------------------ plan <-> static controls */
  const BOOL_PATHS = {
    chkLaunch: ['launch'], chkAuto: ['auto'], chkMail: ['auto_sub', 'mail'], chkStamina: ['auto_sub', 'stamina'], chkVine: ['auto_sub', 'vine'],
    chkCoffee: ['auto_sub', 'coffee'], chkGift: ['gift'], chkReward: ['reward'], chkEstate: ['reward_sub', 'estate'],
    chkRoaming: ['reward_sub', 'roaming'], chkHotel: ['hotel'], chkHotelCap: ['hotel_cfg', 'cap_stop'],
    chkHotelSupport: ['hotel_cfg', 'support_skills'], chkEnd: ['end'], chkCloseGame: ['end_sub', 'close_game'],
    chkCloseScript: ['end_sub', 'close_script'], chkEnsure: ['stamina', 'ensure_settings'],
    chkRecovery: ['stamina_recovery', 'enabled']
  };
  function getPath(obj, path) { let cur = obj; for (const k of path) cur = cur[k]; return cur; }
  function setPath(obj, path, value) { let cur = obj; for (let i = 0; i < path.length - 1; i++) cur = cur[path[i]]; cur[path[path.length - 1]] = value; }
  function setChecked(id, value) { const n = $(id); if (n) n.checked = !!value; }
  function setValue(id, value) { const n = $(id); if (n) n.value = String(value); }
  function syncStaticControlsFromPlan() {
    const p = state.plan;
    if (!p) return;
    for (const id of Object.keys(BOOL_PATHS)) setChecked(id, getPath(p, BOOL_PATHS[id]));
    setValue('selGiftMode', p.gift_pref.mode);
    setValue('inpGiftPref', p.gift_pref.preferred);
    setValue('selVineRole', p.vine.role);
    setValue('numVineClaims', p.vine.claims);
    setValue('numCoffeeRuns', p.coffee.runs);
    setValue('numCoffeeClaims', p.coffee.claims);
    setValue('selOnShort', p.stamina_plan.on_short);
    setValue('selOnFail', p.stamina_plan.on_fail);
    setValue('numReserve', p.stamina_plan.reserve);
    setValue('numRecoveryTask', p.stamina_recovery.max_per_task);
    setValue('numRecoveryDay', p.stamina_recovery.max_per_day);
    setValue('selHotelDiff', String(p.hotel_cfg.difficulty));
    const tiers = p.hotel_cfg.tiers || [];
    setChecked('chkTier1', tiers.indexOf(1) >= 0);
    setChecked('chkTier2', tiers.indexOf(2) >= 0);
    setChecked('chkTier3', tiers.indexOf(3) >= 0);
    setChecked('chkHotelAll', tiers.length === 3);
    setValue('numHotelRooms', p.hotel_cfg.rooms);
    setValue('numHotelRuns', p.hotel_cfg.runs);
    setChecked('chkSched', p.schedule.enabled);
    const timeInput = $('inpSchedTime');
    if (timeInput && TIME_RE.test(p.schedule.time) && document.activeElement !== timeInput) timeInput.value = p.schedule.time;
    else if (timeInput && TIME_RE.test(p.schedule.time)) timeInput.value = p.schedule.time;
  }
  function populateStaticOptions() {
    const roleSel = $('selVineRole');
    if (!roleSel || !state.meta) return;
    roleSel.replaceChildren();
    for (const r of state.meta.roles) {
      const o = document.createElement('option');
      o.value = r.value;
      o.textContent = r.label;
      roleSel.appendChild(o);
    }
  }
  function timeIsValid(value) { return typeof value === 'string' && TIME_RE.test(value); }
  function syncDraftFromDom() {
    if (!state.plan) return true;
    let changed = false;
    const prefInput = $('inpGiftPref');
    if (prefInput) {
      const val = prefInput.value.trim();
      if (val !== state.plan.gift_pref.preferred) {
        state.plan.gift_pref.preferred = val;
        changed = true;
      }
    }
    const timeInput = $('inpSchedTime');
    if (timeInput) {
      const tv = timeInput.value;
      if (!timeIsValid(tv)) {
        setSchedError(t('定时时间格式无效，请使用 HH:mm（00:00–23:59）。'));
        return false;
      }
      setSchedError('');
      if (tv !== state.plan.schedule.time) {
        state.plan.schedule.time = tv;
        changed = true;
      }
    }
    if (changed) requestSave();
    return true;
  }

  /* ------------------------------------------------------------------ rendering: plan list */
  const ITEM_TITLES = {
    'launch': '启动游戏', 'mail': '领取邮件', 'auto.stamina': '刷取体力', 'auto.vine': '红藤秘弈', 'auto.coffee': '咖啡工坊',
    'gift': '送礼', 'reward.estate': '地产收益', 'reward.roaming': '城中漫游（F2）',
    'hotel': '希尔伯特旅馆', 'end.close_game': '关闭游戏', 'end.close_script': '关闭脚本'
  };
  const STEP_IDS = [['step-launch', 'launch'], ['step-auto', 'auto'], ['step-gift', 'gift'], ['step-reward', 'reward'], ['step-hotel', 'hotel'], ['step-end', 'end']];
  function titleFor(id, fallback) { return t(ITEM_TITLES[id] || fallback || id); }
  function categoryLabel(value) {
    const cat = (state.meta && state.meta.categories || []).find(function (c) { return c.value === value; });
    return cat ? cat.label : value;
  }
  function dungeonLabel(catValue, kindValue) {
    const cat = (state.meta && state.meta.categories || []).find(function (c) { return c.value === catValue; });
    if (!cat) return kindValue;
    const d = (cat.dungeons || []).find(function (x) { return x.value === kindValue; });
    return d ? d.label : kindValue;
  }
  function entryCalcText(e) {
    let base;
    if (e.mode === 'auto60') base = t('次数·自动最高（60/轮） · 实际每轮 −{cost} 精力', { cost: e.cost });
    else if (e.mode === 'auto') base = t('自动 ≤{runs} 轮 · ≤{spend} 精力', { runs: e.runs, spend: e.runs * e.cost });
    else base = t('固定 {runs} 轮 · −{spend} 精力', { runs: e.runs, spend: e.runs * e.cost });
    return e.enabled ? base : t('已停用') + ' · ' + base;
  }
  function makeEntrySelect(id, options, value, entryField, index) {
    const shell = el('div', 'select-shell');
    const s = document.createElement('select');
    s.id = id;
    s.dataset.entryField = entryField;
    s.dataset.entryIndex = String(index);
    for (const opt of options) {
      const o = document.createElement('option');
      o.value = opt.value;
      o.textContent = opt.label;
      if (opt.value === value) o.selected = true;
      s.appendChild(o);
    }
    shell.appendChild(s);
    return shell;
  }
  function makeEditorField(labelText, forId, control) {
    const f = el('div', 'field');
    const lab = el('label', 'field-label', labelText);
    lab.htmlFor = forId;
    f.appendChild(lab);
    f.appendChild(control);
    return f;
  }
  function buildEditor(e, i) {
    const limits = state.meta.limits;
    const wrap = el('div', 'entry-editor');
    wrap.id = 'entry-' + i + '-editor';
    wrap.setAttribute('role', 'group');
    wrap.setAttribute('aria-label', t('编辑条目 {n}', { n: i + 1 }));
    wrap.hidden = ui.expandedEntry !== i;
    const grid = el('div', 'editor-grid');
    const catOptions = state.meta.categories.map(function (c) { return { value: c.value, label: c.label }; });
    grid.appendChild(makeEditorField(t('分类'), 'entry-' + i + '-category',
      makeEntrySelect('entry-' + i + '-category', catOptions, e.category, 'category', i)));
    const catObj = state.meta.categories.find(function (c) { return c.value === e.category; }) || state.meta.categories[0];
    const kindOptions = (catObj ? catObj.dungeons : []).map(function (d) { return { value: d.value, label: d.label }; });
    grid.appendChild(makeEditorField(t('副本'), 'entry-' + i + '-kind',
      makeEntrySelect('entry-' + i + '-kind', kindOptions, e.kind, 'kind', i)));
    const stages = state.meta.stages || [];
    const stageOptions = [];
    if (stages.length) {
      stageOptions.push({ value: stages[0], label: t('一阶（已实测）') });
      stageOptions.push({ value: 'auto', label: t('自动阶位（最高已解锁）') });
      for (let k = 1; k < stages.length; k++) stageOptions.push({ value: stages[k], label: t('{stage}（未实机验证）', { stage: t(stages[k]) }) });
    }
    grid.appendChild(makeEditorField(t('阶数'), 'entry-' + i + '-stage',
      makeEntrySelect('entry-' + i + '-stage', stageOptions, e.stage, 'stage', i)));
    const costOptions = [{ value: 30, label: t('单倍 · 扣 30 精力') }, { value: 60, label: t('双倍 · 扣 60 精力') }];
    grid.appendChild(makeEditorField(t('领奖'), 'entry-' + i + '-cost',
      makeEntrySelect('entry-' + i + '-cost', costOptions, e.cost, 'cost', i)));
    const modeOptions = [{ value: 'fixed', label: t('固定次数') }, { value: 'auto', label: t('按精力自动') }, { value: 'auto60', label: t('自动最高次数（60精力/轮，不改阶位）') }];
    grid.appendChild(makeEditorField(t('模式'), 'entry-' + i + '-mode',
      makeEntrySelect('entry-' + i + '-mode', modeOptions, e.mode, 'mode', i)));
    const stepper = el('div', 'stepper');
    const minus = el('button', 'stepper-btn entry-stepper-btn', '−');
    minus.type = 'button'; minus.tabIndex = -1;
    minus.dataset.entryStep = '-1'; minus.dataset.entryIndex = String(i);
    minus.id = 'entry-' + i + '-runs-minus';
    minus.setAttribute('aria-label', t('减少条目 {n} 的轮数', { n: i + 1 }));
    minus.title = t('减少');
    const runs = document.createElement('input');
    runs.type = 'number'; runs.inputMode = 'numeric';
    runs.id = 'entry-' + i + '-runs';
    runs.min = String(limits.runs_min); runs.max = String(limits.runs_max); runs.step = '1';
    runs.value = String(e.runs);
    runs.dataset.entryField = 'runs'; runs.dataset.entryIndex = String(i);
    const plus = el('button', 'stepper-btn entry-stepper-btn', '+');
    plus.type = 'button'; plus.tabIndex = -1;
    plus.dataset.entryStep = '1'; plus.dataset.entryIndex = String(i);
    plus.id = 'entry-' + i + '-runs-plus';
    plus.setAttribute('aria-label', t('增加条目 {n} 的轮数', { n: i + 1 }));
    plus.title = t('增加');
    const autoMax = e.mode === 'auto60';
    if (autoMax) runs.title = t('自动最高次数模式不使用「轮数」：按可用精力 ÷ 60 计算最高轮次；只决定次数，不改变阶位');
    minus.disabled = autoMax || e.runs <= limits.runs_min;
    runs.disabled = autoMax;
    plus.disabled = autoMax || e.runs >= limits.runs_max;
    stepper.appendChild(minus); stepper.appendChild(runs); stepper.appendChild(plus);
    grid.appendChild(makeEditorField(autoMax ? t('轮数（自动最高忽略）') : t('轮数'), 'entry-' + i + '-runs', stepper));
    wrap.appendChild(grid);
    const foot = el('div', 'editor-foot');
    const del = el('button', 'btn-text-danger', t('删除此条目'));
    del.type = 'button';
    del.id = 'entry-' + i + '-delete';
    del.dataset.entryAction = 'delete'; del.dataset.entryIndex = String(i);
    del.disabled = state.plan.stamina_plan.entries.length <= limits.entries_min;
    foot.appendChild(del);
    foot.appendChild(el('span', 'editor-hint', t('修改即时保存；上移 / 下移可调整执行顺序。')));
    wrap.appendChild(foot);
    return wrap;
  }
  function buildEntry(e, i, total) {
    const limits = state.meta.limits;
    const li = el('li', 'plan-entry');
    li.dataset.index = String(i);
    if (ui.expandedEntry === i) li.classList.add('is-open');
    if (!e.enabled) li.classList.add('is-off');
    const row = el('div', 'entry-row');
    const checkLabel = el('label', 'check check--row');
    checkLabel.title = t('启用 / 停用此条目');
    const input = document.createElement('input');
    input.type = 'checkbox';
    input.id = 'entry-' + i + '-enabled';
    input.checked = !!e.enabled;
    input.dataset.entryField = 'enabled';
    input.dataset.entryIndex = String(i);
    input.setAttribute('aria-label', t('启用条目 {n}', { n: i + 1 }));
    checkLabel.appendChild(input);
    checkLabel.appendChild(makeTickBox());
    checkLabel.appendChild(el('span', 'sr-only', t('启用条目 {n}', { n: i + 1 })));
    row.appendChild(checkLabel);

    const main = el('button', 'entry-main');
    main.type = 'button';
    main.id = 'entry-' + i + '-toggle';
    main.dataset.entryAction = 'toggle';
    main.dataset.entryIndex = String(i);
    main.setAttribute('aria-expanded', ui.expandedEntry === i ? 'true' : 'false');
    main.setAttribute('aria-controls', 'entry-' + i + '-editor');
    main.appendChild(el('span', 'entry-index', pad2(i + 1)));
    main.appendChild(el('span', 'entry-title', categoryLabel(e.category) + ' · ' + dungeonLabel(e.category, e.kind)));
    const tag = el('span', 'entry-tag' + (e.stage === 'auto' ? ' is-auto' : ''), e.stage === 'auto' ? t('自动') : t(e.stage));
    main.appendChild(tag);
    main.appendChild(el('span', 'entry-calc', entryCalcText(e)));
    row.appendChild(main);

    const actions = el('div', 'entry-actions');
    const up = el('button', 'icon-btn', '↑');
    up.type = 'button'; up.id = 'entry-' + i + '-up';
    up.dataset.entryAction = 'up'; up.dataset.entryIndex = String(i);
    up.disabled = i === 0;
    up.setAttribute('aria-label', t('上移条目 {n}', { n: i + 1 }));
    up.title = t('上移');
    const down = el('button', 'icon-btn', '↓');
    down.type = 'button'; down.id = 'entry-' + i + '-down';
    down.dataset.entryAction = 'down'; down.dataset.entryIndex = String(i);
    down.disabled = i === total - 1;
    down.setAttribute('aria-label', t('下移条目 {n}', { n: i + 1 }));
    down.title = t('下移');
    actions.appendChild(up); actions.appendChild(down);
    row.appendChild(actions);
    li.appendChild(row);
    li.appendChild(buildEditor(e, i));
    return li;
  }
  function renderPlanList(opts) {
    const list = $('planList');
    if (!list || !state.plan || !state.meta) return;
    const entries = state.plan.stamina_plan.entries;
    const hadExplicit = opts && Object.prototype.hasOwnProperty.call(opts, 'focusId');
    let focusId = hadExplicit ? opts.focusId : null;
    if (!hadExplicit) {
      const ae = document.activeElement;
      if (ae && ae.id && list.contains(ae)) focusId = ae.id;
    }
    if (ui.expandedEntry !== null) {
      if (!entries.length) ui.expandedEntry = null;
      else ui.expandedEntry = clampInt(Number(ui.expandedEntry) || 0, 0, entries.length - 1);
    }
    const frag = document.createDocumentFragment();
    for (let i = 0; i < entries.length; i++) frag.appendChild(buildEntry(entries[i], i, entries.length));
    list.replaceChildren(frag);
    ui.planListSig = entriesSignature(state.plan);
    if (focusId) {
      const target = $(focusId);
      if (target && typeof target.focus === 'function' && !target.disabled) {
        try { target.focus({ preventScroll: true }); } catch (e) { /* older engine */ }
      }
    }
  }
  function setExpandedEntry(idx) {
    ui.expandedEntry = idx;
    const list = $('planList');
    if (!list) return;
    const items = list.children;
    for (let i = 0; i < items.length; i++) {
      const li = items[i];
      const open = ui.expandedEntry === i;
      li.classList.toggle('is-open', open);
      const editor = li.querySelector('.entry-editor');
      if (editor) editor.hidden = !open;
      const btn = li.querySelector('.entry-main');
      if (btn) btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    }
  }

  /* ------------------------------------------------------------------ rendering: derived summaries */
  function syncStepStates() {
    const p = state.plan;
    for (const pair of STEP_IDS) {
      const li = $(pair[0]);
      if (li) li.classList.toggle('is-on', !!p[pair[1]]);
    }
  }
  function renderFlowSummary() {
    const node = $('planSummary');
    if (!node) return;
    const rows = state.derived && state.derived.rows ? state.derived.rows : [];
    if (!rows.length) {
      node.textContent = state.ready ? t('尚未启用任何步骤。勾选后即可开始。') : '';
      return;
    }
    node.textContent = t('将执行 {n} 项：', { n: rows.length }) + rows.map(function (r) { return titleFor(r.id, r.title); }).join(' → ');
  }
  function renderStaminaDerived() {
    const p = state.plan;
    if (!p) return;
    const st = (state.derived && state.derived.stamina_stats) || { total: p.stamina_plan.entries.length, enabled: 0, fixed: 0, auto: 0, auto60: 0, fixed_cost: 0, reserve: p.stamina_plan.reserve };
    const badge = $('staminaBadge');
    if (badge) badge.textContent = t('精力计划 · {n} 条', { n: st.total });
    const summary = $('staminaSummary');
    if (summary) {
      if (!st.enabled) summary.textContent = t('精力计划：没有启用的条目。');
      else {
        let text = t('共 {n} 条：固定 {f} 条 / 自动 {a} 条；固定预计消耗 {c} 精力（自动条目运行时按当前精力计算）。', { n: st.total, f: st.fixed, a: st.auto + (st.auto60 || 0), c: st.fixed_cost });
        if (st.auto60) text += ' ' + t('其中自动最高 {m} 条（次数模式，不改阶位）：按 60 精力/轮预算取最高轮次（忽略「轮数」），实际领奖仍按所选 30/60 档扣精力，余数保留。', { m: st.auto60 });
        if (st.reserve) text += ' ' + t('保留 {r} 精力。', { r: st.reserve });
        summary.textContent = text;
      }
    }
    const cap = $('planCount');
    if (cap && state.meta) cap.textContent = p.stamina_plan.entries.length + ' / ' + state.meta.limits.entries_max;
  }
  function renderHotelNote() {
    const p = state.plan;
    const note = $('hotelModeNote');
    if (!p || !note) return;
    const hc = p.hotel_cfg;
    if ((hc.tiers || []).length > 1) {
      note.textContent = t('多层级：每层固定打满 12 间，按周功绩从高到低排序。') + ' ' + (hc.cap_stop ? t('周积分到 3000 即停。') : t('周积分满 3000 仍继续。'));
    } else {
      note.textContent = t('单层级：按「每次房间数 × 次数」执行。');
    }
  }
  function renderTeamNote() {
    const node = $('hotelTeamNote');
    if (!node || !state.plan) return;
    node.textContent = state.plan.hotel_cfg.team_mode === 'manual'
      ? t('阵容来源：手动沿用已保存的阵容（team_mode=manual），本页不修改阵容。')
      : t('阵容来源：自动择优（team_mode=auto），按账号图鉴选择主控与 2/3/4 号位。');
  }
  function renderEndWarning() {
    const p = state.plan;
    const node = $('endWarning');
    if (!p || !node) return;
    const parts = [];
    if (p.end && p.end_sub.close_game) parts.push(t('流程结束后将关闭游戏窗口。'));
    if (p.end && p.end_sub.close_script) parts.push(t('流程结束后将退出 CSP（关闭脚本）。'));
    if (!parts.length) { node.hidden = true; node.textContent = ''; return; }
    node.textContent = parts.join(' ');
    node.hidden = false;
  }
  function nextRunDate(timeText, now) {
    const parts = timeText.split(':');
    const next = new Date(now.getFullYear(), now.getMonth(), now.getDate(), parseInt(parts[0], 10), parseInt(parts[1], 10), 0, 0);
    if (next.getTime() <= now.getTime()) next.setDate(next.getDate() + 1);
    return next;
  }
  function renderScheduleNote() {
    const p = state.plan;
    const note = $('schedNext');
    if (!p || !note) return;
    if (!TIME_RE.test(p.schedule.time)) { note.textContent = ''; return; }
    if (!p.schedule.enabled) {
      note.className = 'sched-note';
      note.textContent = '';
      return;
    }
    const now = new Date();
    const next = nextRunDate(p.schedule.time, now);
    const timeText = pad2(next.getHours()) + ':' + pad2(next.getMinutes());
    const sameDay = next.getFullYear() === now.getFullYear() && next.getMonth() === now.getMonth() && next.getDate() === now.getDate();
    const when = sameDay ? t('今天 {time}', { time: timeText }) : t('明天 {time}', { time: timeText });
    note.className = 'sched-note is-on';
    note.textContent = t('下次触发：{when} · 本机时间；应用运行期间有效。', { when: when });
  }
  function applyServerPlan(plan, derived, opts) {
    state.plan = clone(plan);
    state.derived = derived;
    syncStaticControlsFromPlan();
    const sig = entriesSignature(state.plan);
    if (sig !== ui.planListSig || (opts && opts.forceList)) renderPlanList({});
    renderDerivedLocal();
  }
  function renderDerivedLocal() {
    if (!state.plan) return;
    syncStepStates();
    renderFlowSummary();
    renderStaminaDerived();
    renderHotelNote();
    renderTeamNote();
    renderEndWarning();
    renderScheduleNote();
    applyGating();
    renderDeck();
    renderLedger();
    updateDataset();
  }

  /* ------------------------------------------------------------------ rendering: gating */
  function applyGating() {
    const p = state.plan;
    if (!p) return;
    const runActive = isRunActive(state.run);
    const locked = !state.ready || ui.submitting || ui.pendingAction || state.busy || runActive;
    const headerChecks = ['chkLaunch', 'chkAuto', 'chkGift', 'chkReward', 'chkHotel', 'chkEnd'];
    for (const id of headerChecks) { const n = $(id); if (n) n.disabled = locked; }
    const map = {
      fsAuto: locked || !p.auto, fsStamina: locked || !p.auto, fsVine: locked || !p.auto, fsCoffee: locked || !p.auto,
      fsGift: locked || !p.gift, fsReward: locked || !p.reward, fsHotel: locked || !p.hotel, fsEnd: locked || !p.end
    };
    for (const id of Object.keys(map)) { const n = $(id); if (n) n.disabled = !!map[id]; }
    const all = $('btnAll'); if (all) all.disabled = locked;
    const none = $('btnNone'); if (none) none.disabled = locked;
    const items = state.derived && state.derived.rows ? state.derived.rows.length : 0;
    const canStart = state.ready && !locked && items > 0;
    const runBtn = $('btnRun'); if (runBtn) runBtn.disabled = !canStart;
    const dryBtn = $('btnDry'); if (dryBtn) dryBtn.disabled = !canStart;
    const stopping = !!(state.run && state.run.phase === 'stopping');
    const stopAvail = state.ready && !ui.submitting && !ui.stopPending && !stopping && (state.busy || runActive);
    const stopBtn = $('btnStop'); if (stopBtn) stopBtn.disabled = !stopAvail;
    const busyStop = stopping || ui.stopPending;
    if (stopBtn) stopBtn.setAttribute('aria-busy', busyStop && (state.busy || runActive) ? 'true' : 'false');
    const stopTxt = $('btnStopText'); if (stopTxt) stopTxt.textContent = busyStop && (state.busy || runActive) ? t('正在停止…') : t('停止');
    if (runBtn) runBtn.setAttribute('aria-busy', ui.submitting ? 'true' : 'false');
    if (dryBtn) dryBtn.setAttribute('aria-busy', ui.submitting ? 'true' : 'false');
    const clear = $('btnClearStatus'); if (clear) clear.disabled = locked || !state.run;
    const sched = $('chkSched'); if (sched) sched.disabled = locked;
    const time = $('inpSchedTime'); if (time) time.disabled = locked;
    const multi = (p.hotel_cfg.tiers || []).length > 1;
    const roomsInput = $('numHotelRooms');
    const roomsOff = locked || !p.hotel || multi;
    if (roomsInput) {
      roomsInput.disabled = roomsOff;
      if (multi && roomsInput.value !== '12') roomsInput.value = '12';
    }
    const roomBtns = document.querySelectorAll('button[data-stepper="numHotelRooms"]');
    for (let i = 0; i < roomBtns.length; i++) roomBtns[i].disabled = roomsOff;
    const add = $('btnEntryAdd');
    if (add) add.disabled = locked || !p.auto || p.stamina_plan.entries.length >= state.meta.limits.entries_max;
    const recOff = locked || !p.auto || !p.auto_sub.stamina;
    ['chkRecovery', 'numRecoveryTask', 'numRecoveryDay'].forEach(function (id) { const n = $(id); if (n) n.disabled = recOff; });
  }

  /* ------------------------------------------------------------------ rendering: command deck */
  function countsSummary(counts) {
    if (!counts) return '';
    const defs = [['ok', '完成 {n} 项'], ['skip', '跳过 {n} 项'], ['warn', '注意 {n} 项'], ['mismatch', '不符 {n} 项'], ['fail', '失败 {n} 项'], ['planned', '干跑 {n} 项']];
    const parts = [];
    for (const d of defs) {
      const n = Number(counts[d[0]] || 0);
      if (n > 0) parts.push(t(d[1], { n: n }));
    }
    return parts.join(' · ');
  }
  function formatElapsed(sec) {
    if (typeof sec !== 'number' || !isFinite(sec) || sec < 0) return '';
    const total = Math.round(sec);
    if (total < 60) return t('{s} 秒', { s: total });
    const m = Math.floor(total / 60);
    const s = total % 60;
    return s ? t('{m} 分 {s} 秒', { m: m, s: s }) : t('{m} 分', { m: m });
  }
  function setDeck(phase, tone, fields) {
    const deck = $('commandDeck');
    if (!deck) return;
    deck.dataset.phase = phase;
    deck.dataset.tone = tone;
    $('deckState').textContent = fields.state;
    $('deckNum').textContent = fields.num;
    const denom = $('deckDenom');
    denom.hidden = !fields.denom;
    denom.textContent = fields.denom || '';
    $('deckTitle').textContent = fields.title;
    $('deckSub').textContent = fields.sub || '';
    const focus = $('deckFocus');
    focus.textContent = fields.focus || '';
    focus.title = fields.focus || '';
    $('deckRatio').textContent = fields.ratio || '';
    const prog = $('deckProgress');
    if (prog) {
      prog.max = Math.max(1, fields.max || 1);
      prog.value = clampInt(fields.value || 0, 0, Math.max(1, fields.max || 1));
      if (fields.ratio) prog.setAttribute('aria-valuetext', fields.ratio); else prog.removeAttribute('aria-valuetext');
    }
  }
  function renderDeck() {
    if (!state.ready) return;
    const run = state.run;
    const busy = state.busy;
    const total = state.derived && state.derived.rows ? state.derived.rows.length : 0;
    if (run && ACTIVE_PHASES[run.phase]) {
      const isDry = run.mode === 'dry' || !!run.dry;
      const rows = run.rows || [];
      const row = run.current ? rows.find(function (r) { return r.id === run.current; }) : null;
      const rowTitle = row ? titleFor(row.id, row.title) : '';
      if (run.phase === 'stopping') {
        setDeck('stopping', 'warning', {
          state: t('正在停止'), num: pad2(run.completed), denom: '/ ' + pad2(run.total),
          title: t('等待安全退出'), sub: t('当前动作会在安全检查点结束'), focus: '',
          ratio: run.completed + ' / ' + run.total, max: run.total, value: run.completed
        });
        return;
      }
      if (run.phase === 'starting') {
        setDeck('starting', 'running', {
          state: isDry ? t('正在准备干跑') : t('正在启动'), num: pad2(0), denom: '/ ' + pad2(run.total),
          title: isDry ? t('干跑分析') : t('每日任务'), sub: t('正在提交运行请求…'), focus: '',
          ratio: '0 / ' + run.total, max: run.total, value: 0
        });
        return;
      }
      // The title already names the current step; the footer carries only its latest detail.
      const latest = row ? (row.actual || row.expected || '') : '';
      const focus = row ? latest : t('准备执行下一项…');
      setDeck('running', 'running', {
        state: isDry ? t('干跑中') : t('运行中'),
        num: pad2(run.completed), denom: '/ ' + pad2(run.total), title: row ? rowTitle : (isDry ? t('干跑分析') : t('每日任务')),
        sub: '', focus: focus, ratio: run.completed + ' / ' + run.total, max: run.total, value: run.completed
      });
      return;
    }
    if (run && run.phase === 'finished') {
      const isDry = run.mode === 'dry' || !!run.dry;
      const counts = run.counts || {};
      const hasDanger = (counts.mismatch || 0) + (counts.fail || 0) > 0;
      const hasWarn = (counts.warn || 0) > 0;
      const tone = run.ok ? 'success' : (hasDanger ? 'danger' : (hasWarn ? 'warning' : 'warning'));
      const summary = countsSummary(counts) || t('无结果');
      const meta = [];
      if (formatElapsed(run.elapsed)) meta.push(t('用时 {t}', { t: formatElapsed(run.elapsed) }));
      if (run.report_name) meta.push(t('报告 {name}', { name: run.report_name }));
      setDeck('finished', tone, {
        state: run.ok ? (isDry ? t('干跑完成') : t('已完成')) : t('需留意'),
        num: pad2(run.completed), denom: '/ ' + pad2(run.total),
        title: run.ok ? (isDry ? t('干跑分析完成') : t('全部步骤已完成')) : t('已完成，请核对结果'), sub: summary, focus: meta.join(' · '),
        ratio: run.completed + ' / ' + run.total, max: run.total, value: run.completed
      });
      return;
    }
    if (run && (run.phase === 'stopped' || run.phase === 'ended')) {
      const stopped = run.phase === 'stopped';
      const summary = countsSummary(run.counts);
      setDeck(run.phase, stopped ? 'warning' : 'danger', {
        state: stopped ? t('已停止') : t('运行中断'),
        num: pad2(run.completed), denom: '/ ' + pad2(run.total),
        title: stopped ? t('本次运行已停止') : t('未收到完成汇总'),
        sub: stopped ? (summary || t('未完成的步骤不再执行')) : t('运行未正常结束，请查看运行日志'),
        focus: '',
        ratio: run.completed + ' / ' + run.total, max: run.total, value: run.completed
      });
      return;
    }
    if (busy && !run) {
      setDeck('busy', 'running', {
        state: t('其他任务运行中'), num: pad2(total), denom: '',
        title: t('编排暂时锁定'), sub: '', focus: '',
        ratio: '', max: Math.max(1, total), value: 0
      });
      return;
    }
    setDeck('idle', 'neutral', {
      state: t('待命'), num: pad2(total), denom: '',
      title: total ? t('项已就绪') : t('尚未选择步骤'),
      sub: '', focus: '',
      ratio: '0 / ' + total, max: Math.max(1, total), value: 0
    });
  }

  /* ------------------------------------------------------------------ rendering: run ledger */
  function statusLabel(status, preview) {
    switch (status) {
      case 'running': return t('运行中');
      case 'ok': return t('完成');
      case 'skip': return t('跳过');
      case 'warn': return t('注意');
      case 'mismatch': return t('不符');
      case 'fail': return t('失败');
      case 'planned': return t('计划');
      case 'stopped': return t('已停止');
      case 'notrun': return t('未执行');
      case 'pending': return preview ? t('待执行') : t('等待');
      default: return t('待执行');
    }
  }
  function displayStatus(row, run, preview) {
    const st = row.status || 'pending';
    if (preview) return 'pending';
    const phase = run ? run.phase : '';
    if (st === 'pending' && (phase === 'finished' || phase === 'stopped' || phase === 'ended')) return 'notrun';
    if (st === 'running' && (phase === 'stopped' || phase === 'ended')) return 'stopped';
    if (st === 'running' && phase === 'finished') return 'ok';
    return st;
  }
  function renderLedger() {
    const list = $('ledgerList');
    const empty = $('ledgerEmpty');
    const badge = $('ledgerBadge');
    if (!list || !empty || !badge) return;
    const run = state.run;
    const preview = !run;
    let rows = [];
    if (run) rows = run.rows || [];
    else if (state.derived && state.derived.rows) rows = state.derived.rows;
    badge.textContent = t('{n} 项', { n: rows.length });
    if (!rows.length) {
      list.replaceChildren();
      list.hidden = true;
      empty.hidden = false;
      return;
    }
    empty.hidden = true;
    list.hidden = false;
    const frag = document.createDocumentFragment();
    for (const row of rows) {
      const st = displayStatus(row, run, preview);
      const li = el('li', 'ledger-row is-' + st + (preview ? ' is-preview' : ''));
      li.setAttribute('role', 'listitem');
      li.dataset.id = row.id || '';
      li.dataset.status = st;
      const head = el('div', 'ledger-head');
      head.appendChild(el('span', 'ledger-title', titleFor(row.id, row.title)));
      head.appendChild(el('span', 'status-chip st--' + st, statusLabel(st, preview)));
      li.appendChild(head);
      const expLine = el('div', 'ledger-line');
      expLine.appendChild(el('span', 'ledger-key', t('预期')));
      expLine.appendChild(el('span', 'ledger-val', String(row.expected || '')));
      li.appendChild(expLine);
      const showActual = st !== 'pending' && st !== 'notrun';
      if (showActual) {
        let actual = String(row.actual || '');
        if (!actual && st === 'running') actual = t('正在执行…');
        if (!actual && st === 'stopped') actual = t('已停止');
        const actLine = el('div', 'ledger-line ledger-actual');
        actLine.appendChild(el('span', 'ledger-key', t('实际')));
        actLine.appendChild(el('span', 'ledger-val', actual));
        li.appendChild(actLine);
        const detail = String(row.detail || '');
        if (detail) {
          const note = el('div', 'ledger-note');
          note.appendChild(el('span', 'ledger-key', t('备注')));
          note.appendChild(el('span', 'ledger-val', detail));
          li.appendChild(note);
        }
      }
      frag.appendChild(li);
    }
    list.replaceChildren(frag);
  }

  /* ------------------------------------------------------------------ rendering: last run */
  function renderLastRun() {
    const body = $('lastRunBody');
    const badge = $('lastRunBadge');
    if (!body || !badge) return;
    const lr = state.lastRun;
    if (!lr) {
      badge.hidden = true;
      badge.textContent = '';
      badge.className = 'mini-badge';
      body.replaceChildren();
      return;
    }
    const phase = lr.phase || 'finished';
    const counts = lr.counts || {};
    let label; let cls;
    if (phase === 'finished') {
      if (lr.ok) { label = t('全部符合'); cls = 'is-success'; }
      else if ((counts.mismatch || 0) + (counts.fail || 0) > 0) { label = t('需核对'); cls = 'is-danger'; }
      else { label = t('需核对'); cls = 'is-warn'; }
    } else if (phase === 'stopped') { label = t('已停止'); cls = 'is-warn'; }
    else { label = t('已中断'); cls = 'is-danger'; }
    badge.hidden = false;
    badge.className = 'mini-badge ' + cls;
    badge.textContent = label;
    const frag = document.createDocumentFragment();
    const top = el('div', 'lastrun-top');
    let shownTime = lr.finished_clock || lr.finished_at || '';
    if (lr.finished_at && typeof lr.finished_at === 'string' && lr.finished_at.indexOf(todayStamp()) === 0 && lr.finished_clock) {
      shownTime = t('今天 {time}', { time: lr.finished_clock });
    }
    top.appendChild(el('span', 'lastrun-time', shownTime));
    const tags = el('div', 'lastrun-tags');
    if (lr.mode === 'dry' || lr.dry) tags.appendChild(el('span', 'tag tag--dry', t('干跑')));
    if (phase === 'stopped') tags.appendChild(el('span', 'tag tag--warn', t('已停止')));
    if (phase === 'ended') tags.appendChild(el('span', 'tag tag--warn', t('已中断')));
    if (lr.close_script && phase === 'finished') tags.appendChild(el('span', 'tag tag--warn', t('已请求退出 CSP')));
    if (tags.childNodes.length) top.appendChild(tags);
    frag.appendChild(top);
    let summary;
    if (phase === 'finished') summary = countsSummary(counts) || (lr.ok ? t('全部符合') : t('无结果'));
    else if (phase === 'stopped') summary = t('运行已停止，未完成项不再执行');
    else summary = t('运行未正常结束，请查看运行日志');
    frag.appendChild(el('p', 'lastrun-summary', summary));
    const metaParts = [];
    if (formatElapsed(lr.elapsed)) metaParts.push(t('用时 {t}', { t: formatElapsed(lr.elapsed) }));
    if (lr.report_name) metaParts.push(t('报告 {name}', { name: lr.report_name }));
    if (metaParts.length) frag.appendChild(el('p', 'lastrun-meta', metaParts.join(' · ')));
    body.replaceChildren(frag);
  }

  /* ------------------------------------------------------------------ rendering: log feed */
  const LEVEL_LABELS = { info: '信息', ok: '成功', warn: '警告', err: '错误' };
  const LOG_RENDER_MAX = 80;
  function normalizeLogLevel(level) {
    return Object.prototype.hasOwnProperty.call(LEVEL_LABELS, level) ? level : 'info';
  }
  function addLogRecord(rec) {
    if (!Array.isArray(rec) || rec.length < 4) return false;
    const seq = Number(rec[0]);
    if (!isFinite(seq) || state.logSeen.has(seq)) return false;
    state.logSeen.add(seq);
    state.logs.push({ seq: seq, ts: String(rec[1]), level: normalizeLogLevel(String(rec[2])), msg: String(rec[3]) });
    state.logs.sort(function (a, b) { return a.seq - b.seq; });
    if (state.logs.length > 500) {
      const removed = state.logs.splice(0, state.logs.length - 500);
      for (const r of removed) state.logSeen.delete(r.seq);
    }
    if (seq + 1 > state.logNextSeq) state.logNextSeq = seq + 1;
    return true;
  }
  function renderLogs() {
    const viewport = $('logViewport');
    const list = $('logList');
    const empty = $('logEmpty');
    const count = $('logCount');
    const bottom = $('btnLogBottom');
    if (!viewport || !list || !empty || !count || !bottom) return;
    count.textContent = String(state.logs.length);
    if (!state.logs.length) {
      list.replaceChildren();
      empty.hidden = false;
      bottom.hidden = true;
      return;
    }
    empty.hidden = true;
    const prevTop = viewport.scrollTop;
    const wasNearBottom = (viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight) < 30;
    const recent = state.logs.slice(-LOG_RENDER_MAX);
    const frag = document.createDocumentFragment();
    for (const rec of recent) {
      const line = el('div', 'log-line');
      line.dataset.level = rec.level;
      line.appendChild(el('span', 'log-time', rec.ts));
      line.appendChild(el('span', 'log-level lv-' + rec.level, t(LEVEL_LABELS[rec.level] || '信息')));
      line.appendChild(el('span', 'log-msg', rec.msg));
      frag.appendChild(line);
    }
    list.replaceChildren(frag);
    const follow = ui.logFollow || wasNearBottom;
    if (follow) {
      ui.logFollow = true;
      viewport.scrollTop = viewport.scrollHeight;
      bottom.hidden = true;
    } else {
      viewport.scrollTop = prevTop;
      bottom.hidden = false;
    }
  }

  /* ------------------------------------------------------------------ run state envelope */
  function updateDataset() {
    const ds = document.documentElement.dataset;
    const deck = $('commandDeck');
    const run = state.run;
    ds.busy = state.busy ? '1' : '0';
    ds.phase = deck && deck.dataset.phase ? deck.dataset.phase : 'idle';
    ds.runPhase = run ? String(run.phase) : 'none';
    ds.runId = run ? String(run.id) : '';
    ds.items = String(state.derived && state.derived.rows ? state.derived.rows.length : 0);
    ds.total = run ? String(run.total || 0) : String(state.derived && state.derived.rows ? state.derived.rows.length : 0);
    ds.completed = run ? String(run.completed || 0) : '0';
    ds.entries = state.plan ? String(state.plan.stamina_plan.entries.length) : '0';
    ds.expanded = ui.expandedEntry === null ? '' : String(ui.expandedEntry);
    ds.logs = String(state.logs.length);
    ds.saved = String(save.saved);
    ds.desired = String(save.desired);
    ds.locked = isLocked() ? '1' : '0';
  }
  function maybeAnnounce(run) {
    if (!run) return;
    const phase = run.phase;
    if (phase !== 'finished' && phase !== 'stopped' && phase !== 'ended') return;
    const key = String(run.id) + ':' + phase;
    if (ui.notified.has(key)) return;
    ui.notified.add(key);
    if (phase === 'finished') {
      if (run.ok) showToast((run.mode === 'dry' || run.dry) ? t('干跑已完成') : t('任务已完成'));
      else showToast(t('结束 · {summary}', { summary: countsSummary(run.counts) || t('需核对') }), 'warn');
    } else if (phase === 'stopped') showToast(t('任务已停止'), 'warn');
    else showToast(t('任务未正常结束，请查看日志'), 'error');
  }
  function applyRunEnvelope(payload, opts) {
    if (!payload || typeof payload !== 'object') return;
    if (Object.prototype.hasOwnProperty.call(payload, 'busy')) state.busy = !!payload.busy;
    if (Object.prototype.hasOwnProperty.call(payload, 'run')) state.run = payload.run || null;
    if (Object.prototype.hasOwnProperty.call(payload, 'last_run')) state.lastRun = payload.last_run || null;
    renderLedger();
    renderDeck();
    applyGating();
    renderLastRun();
    updateDataset();
    if (opts && opts.announce) maybeAnnounce(state.run);
  }
  function handleRunStateSignal(payload) {
    if (!state.ready) { pendingBoot.envelope = payload; return; }
    applyRunEnvelope(payload, { announce: true });
  }
  function handleLogBatchSignal(dto) {
    if (!dto || !Array.isArray(dto.records)) return;
    if (!state.ready) { for (const rec of dto.records) pendingBoot.logs.push(rec); return; }
    let added = false;
    for (const rec of dto.records) { if (addLogRecord(rec)) added = true; }
    if (added) { renderLogs(); updateDataset(); }
  }

  /* ------------------------------------------------------------------ actions */
  function isLocked() {
    return !state.ready || ui.submitting || ui.pendingAction || state.busy || isRunActive(state.run);
  }
  function stripInitialDisabled() {
    const nodes = document.querySelectorAll('.step-controls input, .step-controls select, .step-controls button');
    for (let i = 0; i < nodes.length; i++) nodes[i].removeAttribute('disabled');
  }
  function commitGiftPref() {
    if (isLocked()) { syncStaticControlsFromPlan(); return; }
    const input = $('inpGiftPref');
    if (!input) return;
    const val = input.value.trim();
    if (input.value !== val) input.value = val;
    if (val !== state.plan.gift_pref.preferred) {
      state.plan.gift_pref.preferred = val;
      requestSave();
    }
  }
  function commitScheduleTime() {
    if (isLocked()) { syncStaticControlsFromPlan(); return; }
    const input = $('inpSchedTime');
    if (!input) return;
    const tv = input.value;
    if (!timeIsValid(tv)) {
      setSchedError(t('定时时间格式无效，请使用 HH:mm（00:00–23:59）。'));
      return;
    }
    setSchedError('');
    if (tv !== state.plan.schedule.time) {
      state.plan.schedule.time = tv;
      renderScheduleNote();
      requestSave();
    }
  }
  function handleBoolChange(ev) {
    const target = ev.target;
    const path = BOOL_PATHS[target.id];
    if (!path) return;
    if (isLocked()) { syncStaticControlsFromPlan(); return; }
    setPath(state.plan, path, !!target.checked);
    renderDerivedLocal();
    requestSave();
  }
  function currentNumericValue(id) {
    const p = state.plan;
    switch (id) {
      case 'numReserve': return p.stamina_plan.reserve;
      case 'numRecoveryTask': return p.stamina_recovery.max_per_task;
      case 'numRecoveryDay': return p.stamina_recovery.max_per_day;
      case 'numVineClaims': return p.vine.claims;
      case 'numCoffeeRuns': return p.coffee.runs;
      case 'numCoffeeClaims': return p.coffee.claims;
      case 'numHotelRooms': return p.hotel_cfg.rooms;
      case 'numHotelRuns': return p.hotel_cfg.runs;
      default: return 0;
    }
  }
  function setNumericField(id, value) {
    const p = state.plan;
    let changed = false;
    switch (id) {
      case 'numReserve':
        if (p.stamina_plan.reserve !== value) { p.stamina_plan.reserve = value; changed = true; }
        break;
      case 'numRecoveryTask':
        if (p.stamina_recovery.max_per_task !== value) { p.stamina_recovery.max_per_task = value; changed = true; }
        break;
      case 'numRecoveryDay':
        if (p.stamina_recovery.max_per_day !== value) { p.stamina_recovery.max_per_day = value; changed = true; }
        break;
      case 'numVineClaims':
        if (p.vine.claims !== value) { p.vine.claims = value; changed = true; }
        break;
      case 'numCoffeeRuns':
        if (p.coffee.runs !== value) { p.coffee.runs = value; changed = true; }
        break;
      case 'numCoffeeClaims':
        if (p.coffee.claims !== value) { p.coffee.claims = value; changed = true; }
        break;
      case 'numHotelRooms':
        if ((p.hotel_cfg.tiers || []).length > 1) return false;
        if (p.hotel_cfg.rooms !== value) { p.hotel_cfg.rooms = value; changed = true; }
        break;
      case 'numHotelRuns':
        if (p.hotel_cfg.runs !== value) { p.hotel_cfg.runs = value; changed = true; }
        break;
      default:
        break;
    }
    if (changed) { renderDerivedLocal(); requestSave(); }
    return changed;
  }
  function handleStaticStepperClick(ev) {
    const btn = ev.target && ev.target.closest ? ev.target.closest('button[data-stepper]') : null;
    if (!btn || btn.matches(':disabled')) return;
    if (isLocked()) return;
    const input = $(btn.dataset.stepper);
    if (!input || input.matches(':disabled')) return;
    const min = Number(input.min); const max = Number(input.max);
    let cur = parseInt(input.value, 10);
    if (!isFinite(cur)) cur = Number(currentNumericValue(input.id)) || min;
    const next = clampInt(cur + parseInt(btn.dataset.step, 10), min, max);
    if (next === cur) return;
    input.value = String(next);
    setNumericField(input.id, next);
  }
  function handleNumberChange(ev) {
    const input = ev.target;
    if (!input || !input.id) return;
    if (['numReserve', 'numRecoveryTask', 'numRecoveryDay', 'numVineClaims', 'numCoffeeRuns', 'numCoffeeClaims', 'numHotelRooms', 'numHotelRuns'].indexOf(input.id) < 0) return;
    if (isLocked()) { syncStaticControlsFromPlan(); return; }
    const min = Number(input.min); const max = Number(input.max);
    if (input.value === '') { input.value = String(currentNumericValue(input.id)); return; }
    let n = parseInt(input.value, 10);
    if (!isFinite(n)) { input.value = String(currentNumericValue(input.id)); return; }
    n = clampInt(n, min, max);
    input.value = String(n);
    if (input.id === 'numHotelRooms' && (state.plan.hotel_cfg.tiers || []).length > 1) {
      input.value = '12';
      return;
    }
    setNumericField(input.id, n);
  }
  function syncHotelChecks() {
    const tiers = state.plan.hotel_cfg.tiers || [];
    setChecked('chkTier1', tiers.indexOf(1) >= 0);
    setChecked('chkTier2', tiers.indexOf(2) >= 0);
    setChecked('chkTier3', tiers.indexOf(3) >= 0);
    setChecked('chkHotelAll', tiers.length === 3);
  }
  function applyHotelTiers(tiers) {
    const sorted = tiers.slice().sort(function (a, b) { return a - b; });
    state.plan.hotel_cfg.tiers = sorted;
    state.plan.hotel_cfg.tier = sorted[0];
    if (sorted.length > 1) state.plan.hotel_cfg.rooms = 12;
    syncStaticControlsFromPlan();
    renderDerivedLocal();
    requestSave();
  }
  function handleTierChange() {
    if (isLocked()) { syncStaticControlsFromPlan(); return; }
    const checked = [1, 2, 3].filter(function (n) { return $('chkTier' + n).checked; });
    applyHotelTiers(checked.length ? checked : [1]);
  }
  function handleHotelAllChange(ev) {
    if (isLocked()) { syncStaticControlsFromPlan(); return; }
    applyHotelTiers(ev.target.checked ? [1, 2, 3] : [1]);
  }
  function handleSchedToggle(ev) {
    if (isLocked()) { syncStaticControlsFromPlan(); return; }
    state.plan.schedule.enabled = !!ev.target.checked;
    renderScheduleNote();
    requestSave();
  }

  async function selectAll(on) {
    if (isLocked()) return;
    if (!syncDraftFromDom()) { showToast(t('请先修正标红的表单字段。'), 'error'); return; }
    if (ui.pendingAction) return;
    ui.pendingAction = true;
    applyGating();
    try {
      const saved = await flushSave();
      if (!saved) return;
      let res = null;
      try { res = await state.api.selectAll(!!on); } catch (err) { res = null; }
      if (!res || !res.ok) {
        const err = (res && res.error) || { code: 'transport_error' };
        const message = formatError(err);
        showPlanAlert(message);
        showToast(message, 'error');
        return;
      }
      clearPlanAlert();
      state.plan = clone(res.plan);
      state.derived = res.derived;
      state.confirmedPlan = clone(res.plan);
      state.confirmedDerived = res.derived;
      save.desired = save.saved + 1;
      save.saved = save.desired;
      syncStaticControlsFromPlan();
      renderDerivedLocal();
      markSaved();
      updateDataset();
      if (on && res.plan.end && res.plan.end_sub.close_script) {
        showToast(t('全选同时勾选了「关闭游戏」与「关闭脚本」；可在步骤 06 取消。'), 'warn');
      }
    } finally {
      ui.pendingAction = false;
      applyGating();
      renderDeck();
      updateDataset();
    }
  }

  async function triggerRun(mode) {
    if (!state.ready || ui.submitting || ui.pendingAction || state.busy || isRunActive(state.run)) return;
    if (!syncDraftFromDom()) { showToast(t('请先修正标红的表单字段。'), 'error'); return; }
    if (ui.submitting || state.busy || isRunActive(state.run)) return;
    if (!state.derived || !state.derived.rows || !state.derived.rows.length) {
      const msg = t('没有启用任何步骤。请先勾选要执行的项目。');
      showPlanAlert(msg);
      showToast(msg, 'warn');
      return;
    }
    ui.submitting = true;
    applyGating();
    renderDeck();
    updateDataset();
    try {
      const saved = await flushSave();
      if (!saved) return;
      if (!state.derived || !state.derived.rows || !state.derived.rows.length) {
        const msg = t('没有启用任何步骤。请先勾选要执行的项目。');
        showPlanAlert(msg);
        return;
      }
      let res = null;
      try { res = await state.api.startRun(mode); } catch (err) { res = null; }
      if (!res || !res.ok) {
        const err = (res && res.error) || { code: 'transport_error' };
        const message = formatError(err);
        showPlanAlert(message);
        showToast(message, 'error');
        return;
      }
      clearPlanAlert();
      applyRunEnvelope({ run: res.run, busy: res.busy, last_run: res.last_run }, { announce: true });
    } finally {
      ui.submitting = false;
      applyGating();
      renderDeck();
      updateDataset();
    }
  }

  async function triggerStop() {
    if (!state.ready) return;
    if (!state.busy && !isRunActive(state.run)) {
      showToast(t('当前没有运行中的任务。'), 'warn');
      return;
    }
    if (ui.stopPending) return;
    if (state.run && state.run.phase === 'stopping') return;
    ui.stopPending = true;
    applyGating();
    renderDeck();
    try {
      let res = null;
      try { res = await state.api.requestStop(); } catch (err) { res = null; }
      if (!res || !res.ok) {
        const err = (res && res.error) || { code: 'transport_error' };
        if (err.code === 'not_running') { showToast(t('当前没有运行中的任务。'), 'warn'); return; }
        const message = formatError(err);
        showPlanAlert(message);
        showToast(message, 'error');
        return;
      }
      if (res.run !== undefined || res.busy !== undefined) {
        applyRunEnvelope({ run: res.run, busy: res.busy, last_run: res.last_run }, { announce: false });
      }
      if (!res.already) showToast(t('已发送停止请求，等待当前动作安全退出。'), 'warn');
    } finally {
      ui.stopPending = false;
      applyGating();
      renderDeck();
      updateDataset();
    }
  }

  async function clearRunStatus() {
    if (isLocked() || !state.run) return;
    if (ui.pendingAction) return;
    ui.pendingAction = true;
    applyGating();
    try {
      let res = null;
      try { res = await state.api.clearStatus(); } catch (err) { res = null; }
      if (!res || !res.ok) {
        const err = (res && res.error) || { code: 'transport_error' };
        const message = formatError(err);
        showPlanAlert(message);
        showToast(message, 'error');
        return;
      }
      clearPlanAlert();
      applyRunEnvelope({ run: null, busy: res.busy, last_run: res.last_run }, { announce: false });
    } finally {
      ui.pendingAction = false;
      applyGating();
      renderDeck();
      updateDataset();
    }
  }

  /* ------------------------------------------------------------------ stamina plan list events */
  function addEntry() {
    if (isLocked()) return;
    const p = state.plan;
    const entries = p.stamina_plan.entries;
    const max = state.meta.limits.entries_max;
    if (!p.auto || entries.length >= max) return;
    const srcIdx = ui.expandedEntry === null ? entries.length - 1 : clampInt(ui.expandedEntry, 0, entries.length - 1);
    const copy = clone(entries[srcIdx] || entries[entries.length - 1]);
    copy.enabled = true;
    entries.push(copy);
    ui.expandedEntry = entries.length - 1;
    renderPlanList({ focusId: 'entry-' + ui.expandedEntry + '-toggle' });
    renderDerivedLocal();
    requestSave();
  }
  function handlePlanListClick(ev) {
    const list = $('planList');
    const btn = ev.target && ev.target.closest ? ev.target.closest('button') : null;
    if (!list || !btn || !list.contains(btn) || btn.disabled || btn.matches(':disabled')) return;
    if (isLocked()) return;
    const entries = state.plan.stamina_plan.entries;
    const idx = parseInt(btn.dataset.entryIndex, 10);
    if (!isFinite(idx) || idx < 0 || idx >= entries.length) return;
    if (btn.dataset.entryStep) {
      const limits = state.meta.limits;
      const e = entries[idx];
      const next = clampInt(e.runs + parseInt(btn.dataset.entryStep, 10), limits.runs_min, limits.runs_max);
      if (next === e.runs) return;
      e.runs = next;
      const preferred = btn.id;
      renderPlanList({ focusId: preferred });
      const after = $(preferred);
      if ((!after || after.disabled) && $('entry-' + idx + '-runs')) {
        try { $('entry-' + idx + '-runs').focus({ preventScroll: true }); } catch (err) { /* noop */ }
      }
      renderDerivedLocal();
      requestSave();
      return;
    }
    const action = btn.dataset.entryAction;
    if (action === 'toggle') {
      setExpandedEntry(ui.expandedEntry === idx ? null : idx);
      updateDataset();
      return;
    }
    if (action === 'up' || action === 'down') {
      const delta = action === 'up' ? -1 : 1;
      const j = idx + delta;
      if (j < 0 || j >= entries.length) return;
      const tmp = entries[idx]; entries[idx] = entries[j]; entries[j] = tmp;
      if (ui.expandedEntry === idx) ui.expandedEntry = j;
      else if (ui.expandedEntry === j) ui.expandedEntry = idx;
      renderPlanList({ focusId: null });
      const newBtnId = 'entry-' + j + '-' + action;
      const moved = $(newBtnId);
      if (moved && !moved.disabled) { try { moved.focus({ preventScroll: true }); } catch (err) { /* noop */ } }
      else { const tog = $('entry-' + j + '-toggle'); if (tog) { try { tog.focus({ preventScroll: true }); } catch (err) { /* noop */ } } }
      updateDataset();
      requestSave();
      return;
    }
    if (action === 'delete') {
      if (entries.length <= state.meta.limits.entries_min) return;
      entries.splice(idx, 1);
      ui.expandedEntry = Math.min(idx, entries.length - 1);
      renderPlanList({ focusId: 'entry-' + ui.expandedEntry + '-toggle' });
      renderDerivedLocal();
      requestSave();
    }
  }
  function handlePlanListChange(ev) {
    const target = ev.target;
    if (!target || !target.dataset || !target.dataset.entryField) return;
    const entries = state.plan ? state.plan.stamina_plan.entries : [];
    const idx = parseInt(target.dataset.entryIndex, 10);
    if (!isFinite(idx) || idx < 0 || idx >= entries.length) return;
    if (isLocked()) { renderPlanList({ focusId: null }); return; }
    const e = entries[idx];
    const field = target.dataset.entryField;
    const limits = state.meta.limits;
    const focusId = document.activeElement === target ? target.id : null;
    let rebuild = true;
    if (field === 'enabled') {
      e.enabled = !!target.checked;
    } else if (field === 'category') {
      const cat = state.meta.categories.find(function (c) { return c.value === target.value; });
      if (!cat) { rebuild = false; }
      else { e.category = cat.value; e.kind = cat.dungeons[0].value; }
    } else if (field === 'kind') {
      const cat = state.meta.categories.find(function (c) { return c.value === e.category; });
      if (!cat || !cat.dungeons.some(function (d) { return d.value === target.value; })) rebuild = false;
      else e.kind = target.value;
    } else if (field === 'stage') {
      if (target.value !== 'auto' && state.meta.stages.indexOf(target.value) < 0) rebuild = false;
      else e.stage = target.value;
    } else if (field === 'cost') {
      e.cost = parseInt(target.value, 10) === 60 ? 60 : 30;
    } else if (field === 'mode') {
      e.mode = target.value === 'auto' ? 'auto' : (target.value === 'auto60' ? 'auto60' : 'fixed');
    } else if (field === 'runs') {
      if (target.value === '') { target.value = String(e.runs); rebuild = false; }
      else {
        let n = parseInt(target.value, 10);
        if (!isFinite(n)) { target.value = String(e.runs); rebuild = false; }
        else { e.runs = clampInt(n, limits.runs_min, limits.runs_max); }
      }
    } else {
      return;
    }
    if (!rebuild) {
      // restore the DOM control from canonical state
      renderPlanList({ focusId: focusId });
      return;
    }
    renderPlanList({ focusId: focusId });
    renderDerivedLocal();
    requestSave();
  }

  /* ------------------------------------------------------------------ wiring */
  let handlersBound = false;
  function bindStaticHandlers() {
    if (handlersBound) return;
    handlersBound = true;
    for (const id of Object.keys(BOOL_PATHS)) {
      const n = $(id);
      if (n) n.addEventListener('change', handleBoolChange);
    }
    ['chkTier1', 'chkTier2', 'chkTier3'].forEach(function (id) { const n = $(id); if (n) n.addEventListener('change', handleTierChange); });
    const hall = $('chkHotelAll'); if (hall) hall.addEventListener('change', handleHotelAllChange);
    const sched = $('chkSched'); if (sched) sched.addEventListener('change', handleSchedToggle);
    const giftMode = $('selGiftMode');
    if (giftMode) giftMode.addEventListener('change', function () {
      if (isLocked()) { syncStaticControlsFromPlan(); return; }
      state.plan.gift_pref.mode = giftMode.value; requestSave();
    });
    const giftPref = $('inpGiftPref'); if (giftPref) giftPref.addEventListener('change', commitGiftPref);
    const role = $('selVineRole');
    if (role) role.addEventListener('change', function () {
      if (isLocked()) { syncStaticControlsFromPlan(); return; }
      state.plan.vine.role = role.value; requestSave();
    });
    const onShort = $('selOnShort');
    if (onShort) onShort.addEventListener('change', function () {
      if (isLocked()) { syncStaticControlsFromPlan(); return; }
      state.plan.stamina_plan.on_short = onShort.value; requestSave();
    });
    const onFail = $('selOnFail');
    if (onFail) onFail.addEventListener('change', function () {
      if (isLocked()) { syncStaticControlsFromPlan(); return; }
      state.plan.stamina_plan.on_fail = onFail.value; requestSave();
    });
    const diff = $('selHotelDiff');
    if (diff) diff.addEventListener('change', function () {
      if (isLocked()) { syncStaticControlsFromPlan(); return; }
      state.plan.hotel_cfg.difficulty = parseInt(diff.value, 10) || 0; requestSave();
    });
    ['numReserve', 'numRecoveryTask', 'numRecoveryDay', 'numVineClaims', 'numCoffeeRuns', 'numCoffeeClaims', 'numHotelRooms', 'numHotelRuns'].forEach(function (id) {
      const n = $(id); if (n) n.addEventListener('change', handleNumberChange);
    });
    const clock = $('inpSchedTime'); if (clock) clock.addEventListener('change', commitScheduleTime);
    document.addEventListener('click', handleStaticStepperClick);
    const all = $('btnAll'); if (all) all.addEventListener('click', function () { selectAll(true); });
    const none = $('btnNone'); if (none) none.addEventListener('click', function () { selectAll(false); });
    const run = $('btnRun'); if (run) run.addEventListener('click', function () { triggerRun('run'); });
    const dry = $('btnDry'); if (dry) dry.addEventListener('click', function () { triggerRun('dry'); });
    const stop = $('btnStop'); if (stop) stop.addEventListener('click', triggerStop);
    const clear = $('btnClearStatus'); if (clear) clear.addEventListener('click', clearRunStatus);
    const add = $('btnEntryAdd'); if (add) add.addEventListener('click', addEntry);
    const planList = $('planList');
    if (planList) {
      planList.addEventListener('click', handlePlanListClick);
      planList.addEventListener('change', handlePlanListChange);
    }
    const logViewport = $('logViewport');
    if (logViewport) logViewport.addEventListener('scroll', function () {
      const nearBottom = (logViewport.scrollHeight - logViewport.scrollTop - logViewport.clientHeight) < 30;
      ui.logFollow = nearBottom;
      const bottom = $('btnLogBottom');
      if (bottom) bottom.hidden = nearBottom || !state.logs.length;
    });
    const logBottom = $('btnLogBottom');
    if (logBottom) logBottom.addEventListener('click', function () {
      ui.logFollow = true;
      if (logViewport) logViewport.scrollTop = logViewport.scrollHeight;
      logBottom.hidden = true;
    });
    document.addEventListener('keydown', function (ev) {
      const key = ev.key;
      if (key !== 'F5' && key !== 'F6' && key !== 'F8') return;
      if (ev.ctrlKey || ev.altKey || ev.metaKey || ev.shiftKey) return;
      ev.preventDefault();
      if (ev.repeat) return;
      if (key === 'F5') triggerRun('run');
      else if (key === 'F6') triggerRun('dry');
      else triggerStop();
    });
  }

  /* ------------------------------------------------------------------ boot */
  async function boot() {
    try {
      if (!window.CspDailyBridge || typeof window.CspDailyBridge.connect !== 'function') throw new Error('bridge_script_missing');
      const api = await window.CspDailyBridge.connect({ onRunState: handleRunStateSignal, onLogBatch: handleLogBatchSignal });
      state.api = api;
      const snap = await api.getSnapshot();
      if (!snap || !snap.ok || !snap.plan || !snap.meta || !snap.derived) {
        throw new Error((snap && snap.error && snap.error.code) || 'snapshot_failed');
      }
      state.language = snap.language === 'en' ? 'en' : 'zh';
      LANG.current = state.language;
      applyStaticLanguage();
      state.version = snap.version || '';
      state.meta = snap.meta;
      state.plan = clone(snap.plan);
      state.confirmedPlan = clone(snap.plan);
      state.derived = snap.derived;
      state.confirmedDerived = snap.derived;
      state.run = snap.run || null;
      state.lastRun = snap.last_run || null;
      state.busy = !!snap.busy;
      state.ready = true;
      stripInitialDisabled();
      populateStaticOptions();
      bindStaticHandlers();
      syncStaticControlsFromPlan();
      ui.planListSig = '';
      ui.expandedEntry = 0;
      renderPlanList({ focusId: null });
      renderLastRun();
      renderDerivedLocal();
      document.documentElement.dataset.bridge = 'connected';
      document.documentElement.dataset.ready = '1';
      setPill('is-connected', t('已连接'));
      let initialLogs = [];
      try {
        const res = await api.getLogs(0, 500);
        if (res && res.ok && Array.isArray(res.records)) initialLogs = res.records;
      } catch (err) { initialLogs = []; }
      for (const rec of initialLogs) addLogRecord(rec);
      if (pendingBoot.logs.length) {
        for (const rec of pendingBoot.logs) addLogRecord(rec);
        pendingBoot.logs.length = 0;
      }
      renderLogs();
      updateDataset();
      if (pendingBoot.envelope && pendingBoot.envelope.run) {
        const env = pendingBoot.envelope;
        pendingBoot.envelope = null;
        applyRunEnvelope(env, { announce: false });
      }
    } catch (err) {
      state.ready = false;
      const rawCode = err && err.message ? String(err.message) : 'connect_failed';
      const known = ['bridge_script_missing', 'transport_unavailable', 'qwebchannel_unavailable', 'bridge_object_missing', 'channel_failed', 'snapshot_failed'];
      const code = known.indexOf(rawCode) >= 0 ? rawCode : 'connect_failed';
      const message = t('无法连接本地界面（{code}）。请确认页面由 CSP 本地宿主加载后重试。', { code: code });
      document.documentElement.dataset.ready = 'error';
      document.documentElement.dataset.bridge = 'error';
      document.documentElement.dataset.error = code;
      setPill('is-error', t('连接失败'));
      showPlanAlert(message);
      $('deckState').textContent = t('连接失败');
      $('deckFocus').textContent = message;
      $('deckTitle').textContent = t('本地界面不可用');
      $('deckNum').textContent = '——';
      $('deckSub').textContent = '';
      $('commandDeck').dataset.phase = 'error';
      $('commandDeck').dataset.tone = 'danger';
      updateDataset();
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
