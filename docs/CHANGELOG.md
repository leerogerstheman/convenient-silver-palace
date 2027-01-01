# 更新日志

## v1.5.2 — 2027-01-01：修复点击 Windows 任务栏应用按钮无法最小化

- **发布构建与本机部署（2027-01-01 21:04–21:05）：** 从干净 `main@c7ea9b6` 重建 one-folder，PyInstaller 约 123 秒成功；候选与部署后冻结 `--selftest` 均退出 0，报告首行 `CSP Convenient Silver Palace v1.5.2`、`frozen=True`、OCR ok，无 FAIL/MISS。exe SHA-256 `a452ad3691f53d08425498590774119c7fe5bbbd90e551346933f6c279a902f4`。发布包 `CSP-v1.5.2-win64.zip` 622 文件 / 241,564,865 字节、SHA-256 `033faa050136111d57cc91b87beb85ff32a1b5e69b975e91e0527ad5b2a035a5`，zip 完整性通过、无配置/历史/日志/截图。旧安装版 v1.5.1 PID 38404 完整备份后替换；新 PID 38116，真实 HWND style **`0x96070000`**（含 `WS_MINIMIZEBOX`）、exstyle `0x80100`，窗口存活响应。用户配置（`F2BD414A…A674`）与抽卡历史（`6B2449E6…CE48C`）前后一致；42 份日志仅 `exe_selftest.txt` 按例更新，27 张截图均保持，真实默认稳定剂账本未创建。证据见 `F:\bsp\_research\release-v1.5.2-20270101\deploy_result.json` 与 `docs/DEVELOPMENT.md` 顶部。

- **用户可见现象与根因：** 点击底部 Windows 任务栏里的 CSP 应用按钮，窗口只能被带到最前，已在前台时再点也不能最小化。真实隔离 Windows 11 / Qt 6.12.1 QPA 实测确认：问题在 **Win32 样式位缺 `WS_MINIMIZEBOX (0x00020000)`**。`MainWindow` 是 `FramelessWindowHint | Qt.Window` 自绘无边框窗口，Qt 会清掉三个按钮/边框位；v1.5.0 原生 Snap 只补了 `WS_THICKFRAME | WS_MAXIMIZEBOX`（真实 HWND `0x96050000`），漏了最小化框。Explorer 对已激活应用的任务栏按钮只有在目标 HWND 声明最小化框时才投递 `WM_SYSCOMMAND / SC_MINIMIZE`；缺位时真实点击连一个窗口消息都不发（证据基线 `appended_bytes=0`、仍 normal/visible）。最小化后的任务栏恢复走另一条不需要该位的路径（实测收到 `SC_RESTORE` 可恢复），所以出现“能恢复/点到前面、不能最小化”的不对称。自绘 `—` 按钮走 Qt 客户端 `showMinimized()`，基线一直可用，不是同一路径。
- **修复：** `gui/win_native_frame.py` 新增 `WS_MINIMIZEBOX`、`NATIVE_FRAME_STYLE_BITS` 与纯函数 `native_frame_style()`；`enable_native_snap_frame()` 现在幂等补齐 `WS_THICKFRAME | WS_MAXIMIZEBOX | WS_MINIMIZEBOX`，继续由现有 `showEvent`/`WindowStateChange`/延迟重放重确认，不添加 `WS_CAPTION/WS_SYSMENU`、不绘原生标题栏/按钮、不重建 HWND、不调用 `hide()`。`gui/qt_app.py` 仅更新对应注释/诊断说明。修复后实测真实 HWND `0x96070000`；自绘 `—` 仍经 `WM_LBUTTONDOWN/UP → showMinimized → WM_SIZE SIZE_MINIMIZED` 最小化；最小化后仍 `IsWindowVisible=true`/Qt `isVisible=true`，任务栏按钮保留。原生 Snap hit-test/caption/`HTMAXBUTTON`/边缘缩放、自绘最小化/最大化/关闭、主题、自动最小化 `showMinimized()`、`restore_window()` 与托盘逻辑均未改；系统托盘通知区图标仍是“显示窗口”语义，不等同于任务栏应用按钮，本轮不把托盘单击/双击改为最小化。
- **真实任务栏物理点击证据（隔离新进程、临时配置、不碰安装版/真实配置/游戏）：** 在 `F:\bsp\_research\csp-taskbar-minimize-evidence-20270101` 留档。基线未改代码用原子 `SendInput` 真实左键点击任务栏探针按钮：已激活时零业务消息、状态不变；自绘最小化按钮正常；最小化后真实点击任务栏收到 `SC_RESTORE` 并恢复原 rect。对同一基线 HWND 仅外部补 `WS_MINIMIZEBOX` 后，真实点击立刻收到 `WM_SYSCOMMAND wParam=0xf020 SC_MINIMIZE → WM_SIZE SIZE_MINIMIZED`，`IsIconic=true`、style `0xb6070000`。修复代码由 `showEvent` 自身得到 `0x96070000`：真实任务栏点击已激活窗口收到 `SC_MINIMIZE`（`t=27540.95ms`）与 `WM_SIZE SIZE_MINIMIZED`（`t=27544.66ms`），`IsIconic=true`/visible=true/style `0xb6070000`；最小化态真实点击收到 `SC_RESTORE`（`t=37214.31ms`）与 `WM_SIZE SIZE_RESTORED`（`t=37216.51ms`），回到 `0x96070000`、`showCmd=1`、原 rect `(925,375)-(2175,1225)`、Qt visible/active；恢复后再点真实任务栏按钮再次收到 `SC_MINIMIZE`/`SIZE_MINIMIZED`（`t=58650.96/58654.75ms`）并再次恢复。修复后真实点击自绘 `—`（`WM_LBUTTONDOWN/UP`）仍最小化。共享桌面上后台态首次点击只激活、待窗口成为前台后下一次已激活点击才最小化，符合标准多窗口切换。
- **自动化回归：** 新增 `tools/test_taskbar_minimize_real_window.py`（真实 Windows QPA 隔离子进程）：实跑 **3 tests OK，退出码 0**；锁定活 HWND 三位齐全且无 CAPTION/SYSMENU/owner、真实 shell 已观测到的 `WM_SYSCOMMAND SC_MINIMIZE/SC_RESTORE` 连做两轮 normal↔minimized（保留 visible、parked/normal rect 精确回原、`showCmd` 2/1、Qt 状态同步、style 保持），以及真实窗口自绘最小化/最大化还原/`restore_window`/`showMinimized` 自动最小化路径。扩展 `tools/test_native_snap_layout_offline.py` 实跑 **10 tests OK，退出码 0**；`test_native_theme_offline` 9、`test_native_theme_entry_offline` 10、`test_native_title_icon_offline` 8、`test_gui_layout_offline` 6 均 `OK` 且退出码 0。`tools/test_native_theme_real_window.py` 仅同步新样式契约并 `py_compile` 通过；本机 `D:\Python312` 实查 `import PySide6.QtWebEngineWidgets` 退出 1（缺模块）、旧 WebEngine venv 不存在，故该大测试未实跑，不冒充全绿。
- **文档与边界：** 详细诊断/证据索引/表格式消息与边界见 [`RESEARCH_CSP_TASKBAR_MINIMIZE_20270101.md`](RESEARCH_CSP_TASKBAR_MINIMIZE_20270101.md)，旧 Snap 报告已加勘误；`.gitignore` 显式放行新回归。未 push、未部署、未升版本、未重启或修改安装版；安装版需 lead 构建部署后生效。修复后未重新用物理鼠标做拖顶 Snap 栏/半屏吸附（共享桌面输入竞争；相关 `WM_NCHITTEST` 与 Snap 逻辑零改动，旧真实证据保留、离线 Snap 10 项与真实 QPA 样式/自绘最大化回归通过）；托盘未注入真实点击。多显示器异 DPI、其他 Windows/Qt 版本未覆盖。

## v1.5.1 — 2027-01-01：滚轮防护、阶位诊断与稳定剂补齐目标修复

- **发布构建与本机部署（2027-01-01）：** 从干净 `main@f997a83` 用既有隔离 PyInstaller 环境重建 one-folder；冻结候选与部署后的 `--selftest` 均退出 0，报告首行 `CSP Convenient Silver Palace v1.5.1`、`frozen=True`、OCR ok，无 FAIL/MISS。发布包 `CSP-v1.5.1-win64.zip` 622 文件、SHA-256 `66e1cfe11392f3ec00f4003b79ec34fe22ad09496e6d8452400757f7b4dceadf`，完整性与敏感文件检查通过。本机安装版 exe SHA-256 `85918786d2df92f8fe259580807be6e0dd041d858b249eaf9fe6854bf764ffa7`，由 v1.5.0 完整备份后替换，新 GUI 启动存活。用户配置（外部保存后的 `F2BD414A…A674`，2709 字节）和抽卡历史（`6B2449E6…CE48C`）前后一致；42 份日志中原有 40 份内容保持（`exe_selftest.txt` 按例更新，`shots_cleanup.log` 由正常清理改写），启动时应用正常的 2 天截图保留策略清理了 3 张 2026-12-30 旧截图，完整原截图在回滚树可找回。证据与回滚位置见 `docs/DEVELOPMENT.md` 顶部及 `F:\bsp\_research\release-v1.5.1-20270101\deploy_result.json`。

### 阶位/次数防混淆与 stage_locked 回报

- **根因（配置来源已由用户补充线索修正）：** 故障时保存的是显式 `daily.stamina_plan.entries[0].stage="六阶"` 与独立的 `mode="auto60"`；阶位下拉的自动项数据值是 `"auto"`，不存在自动映射保存成六阶的代码错误。更关键的是，v1.5.0 的阶位/次数/领奖等 13 个原生下拉框都是普通 `QComboBox`，没有滚轮防护；真实 Qt 控件隔离实验确认，关闭且未聚焦的阶位框每向下滚一格就前进一档并立即落盘（一阶→auto→二阶→…→六阶；从 auto 向下 5 格即六阶），普通 `tr_mode` 一格即可从固定次数变成按精力自动，而 `NumericDropdown` 的轮数/保留精力忽略滚轮。真实时间线：01-01 04:25 旧安装版仍以 `auto` 成功选四阶；04:41 旧安装配置备份已是显式六阶；`deploy_status.log` 证明 17:04 v1.5.0 部署基线与启动后配置仍是该备份（SHA-256 首段 `4bef4c6d`），17:12 用户改分类/副本后才成为故障时的潜质探索·凝结实验·六阶。故显式六阶**最可能是旧版界面滚轮误触后即时自动保存、随后被 v1.5.0 原样保留**，并非有意手选，也不是 v1.5.0 安装或训练运行中误触；配置无鼠标审计，物理动作属高度可能而非录像级证明。**本组负责文案与诊断；完整滚轮防护已由同批独立修复完成，并与其他修复随 v1.5.1 发布（见下节）。v1.5.0 安装版的历史行为以当时实际部署为准。**
- **原生 UI：** 阶位项改称「自动阶位（最高已解锁）」；次数项改称「自动最高次数（60精力/轮，不改阶位）」，表格同列改称「自动最高次数(60/轮)」，新增常驻提示与 tooltips，并在计划摘要重申次数不改阶位。底层选项值仍是 `stage="auto"` / `mode="auto60"`，配置兼容不变；可选 HTML 与英文文案同步。
- **运行/报告：** 计划摘要与日志分开打印「阶位=…；次数模式=…」；全部启用条目在进入前因 `stage_locked` 被拦截且实际 0 战 0 领奖时，`DailyRunner` 改为直接说明哪个阶位未解锁、本次识别到哪些已解锁档、未消耗精力，并给出应改的字段，不再拿计划 120 精力与实际未扣做误导性的扣费差异告警；`stage_locked` 仍保留在 detail 供排障；提示同时说明若并非有意指定高阶，可能是鼠标滚轮滑过普通下拉框误改了选项并已自动保存，应先点击核对整条计划。此诊断只解释风险，不等同于修复滚轮。
- **离线回归：** 新增 `tools/test_stage_mode_independence_20270101_offline.py`（隔离临时配置 + 合成帧 + 记录型假 Live/假回传，绝不发实机输入、不读真实配置、不耗真实精力）：覆盖 `auto`/各别名在三种次数模式下保持 `auto`，显式六阶配 `auto60` 原样保存/重启/表格显示，六阶上锁零点击仅 ESC，自动阶位选识别到的四阶，Runner 不产生虚假扣费警告，以及英文翻译。相关既有回归同步更新并通过。
### 原生表单控件滚轮防护：只滚页面，不再误改选项/数值

- **确认的交互层根因：** 默认原生界面此前只给有限数值下拉 `NumericDropdown` 加了 `wheelEvent ignore()`；13 个主窗口普通 `QComboBox`（分类、副本、**阶数**、次数模式、领奖档、精力不足/条目失败策略、红藤角色、礼物模式、旅馆难度、抽卡时间范围、日志级别、界面语言）和原生外观面板的 2 个 `QComboBox`（铺放方式、对齐位置）仍是 Qt 原生控件，聚焦或鼠标经过时滚轮会直接推进 `currentIndex` 并照常发出 `currentIndexChanged`/保存信号；外观面板 3 个 `QSlider`（背景图/面板/遮罩不透明度）同样会被滚轮改值。原 `test_gui_value_dropdowns_offline` 只向 `NumericDropdown` 发滚轮，未覆盖这些兄弟控件。此处只确认交互层可复现，不承担对真实用户当日配置成因的取证，也未读取或改写其真实阶位。
- **系统修复：** 新增 `gui/qt_wheel_guard.py`，提供可复用的 `WheelSafeComboBox`、`WheelSafeFontComboBox`、`WheelSafeSlider`、`WheelSafeDial`、`WheelSafeSpinBox`、`WheelSafeDoubleSpinBox`、`WheelSafeDateEdit`、`WheelSafeDateTimeEdit`、`WheelSafeTimeEdit`；`wheelEvent` 统一 `ignore()`，不依赖焦点、hover、滚轮方向或 `angleDelta/pixelDelta`。事件不被吞掉而由 Qt 正常冒泡给外层 `QScrollArea`。`QScrollBar`（含下拉列表内部滚动条）刻意不拦截，保留正常滚动能力。
- **覆盖范围：** `gui/qt_app.py` 13 个普通下拉全部替换为 `WheelSafeComboBox`；`gui/native_appearance.py` 2 个下拉和 3 个滑块替换为 `WheelSafeComboBox`/`WheelSafeSlider`；`NumericDropdown` 改为继承 `WheelSafeComboBox`（16 个实例含定时小时/分钟）。默认原生六页共 **31 个 QComboBox（15 普通 + 16 数值）+ 3 个 QSlider = 34 个既有可被滚轮改值的控件全部受保护**；原生页没有 `QSpinBox/QDoubleSpinBox/QTimeEdit/QDateEdit/QDateTimeEdit/QDial/QFontComboBox` 实例，但已提供对应安全基类供后续使用。未修改阶位/奖励/次数等业务逻辑、配置键或默认值；已随 v1.5.1 发布。
- **显式交互保留：** 鼠标左键打开列表并点击选项、键盘方向/Enter、Escape 取消、滑块左键点击/拖动与方向键、下拉弹窗自身用滚轮浏览列表均可用；弹窗打开时滚轮只滚动列表，不移动高亮/当前值，只有显式点击或键盘确认才提交。Qt 6.12.1 下实测默认弹窗滚轮本来就只滚视图；本次回归锁定该语义，若未来 Qt 改回会由测试拦截。
- **新增离线回归（`tools/test_gui_wheel_guard_offline.py`，5 组、12 条 PASS）：** 真实默认原生 `MainWindow` + 临时 `config.json`，滚轮经顶层 `QWindow` 的 `QTest.wheelEvent` 投递；先断言源码 AST 中 11 类原始构造器零残留、运行时清点 31+3。逐一对 34 个控件测未聚焦/聚焦、上/下标准滚轮(±120)、细粒度(±15)、仅 `pixelDelta`、横向滚轮：值/索引/文本/配置字节均不变；33 个位于可滚动页面的控件同时验证外层页面双方向标准/细粒度滚动（日志级别所在页内容不溢出、外层无滚动范围）。阶位先置安全值 `auto`，未聚焦/聚焦下所有滚轮变体均保持 `auto` 且临时配置逐字节不变；另以真实鼠标点击阶位打开弹窗、滚轮上下/高精度/横向浏览、Escape 取消、Enter 与点击显式提交、点击后聚焦闭框再滚轮全部验证。3 个滑块额外验证真实左键点击改值后滚轮不改值且保焦点，左右方向键正常。数值弹窗用 90 行 `sp_shot_days` 列表验证真实滚轮使滚动条下行再上行，值/当前行/高亮/临时配置不变，再显式点击新行才保存。独立窗口对 7 个新增安全基类验证焦点内外标准/细粒度滚轮不改值且页面滚动，`WheelSafeSpinBox` 键盘上下仍正常；同一 `QWheelEvent` 对未加固的 `QComboBox/QSlider/QSpinBox` 阳性对照确实改值并吞掉页面滚动。
- **既有回归实跑（隔离 worktree，均退出 0）：** `test_gui_value_dropdowns_offline`（既有数值滚轮守卫、点击/键盘、证据）、`test_gui_actions_offline`、`test_gui_i18n_offline`、`test_gui_layout_offline`、`test_gui_responsive_offline`、`test_native_backdrop_ui_offline`、`test_native_backdrop_hidpi_offline`、`test_native_backdrop_core_offline`、`test_native_theme_offline` 全部通过（新增回归约 150 秒，其余按各自日志）。
- **真实 Windows QPA 冒烟：** 非离屏 `QT_QPA_PLATFORM=windows` 新进程、仅展示自己临时配置窗口：31 个下拉均为安全类、3 个滑块安全；阶位 `auto` 在未聚焦/聚焦下 ±120/±15 均不改值而外层滚动条实际移动；闭框数值下拉(45)与遮罩滑块(50)聚焦滚轮不改值且页面移动；打开阶位/数值弹窗后真实窗口滚轮保持 `auto`/7 与高亮不变、临时配置字节不变，数值弹窗内部滚动条移动。冒烟在独立证据目录留档，未注入系统键鼠、未动游戏/安装版/真实配置。
- **范围边界：** 默认原生纯 Qt 六页与原生外观面板已覆盖。可选 `SP_WEB_UI` HTML 页本次仅静态查看：`daily.html` 有原生 `select/number/time`，`settings.html` 有原生 `select/range`，仍依赖 Chromium 默认行为，本次未改也未做真实 WebEngine 验证（本机 `D:\Python312` 无 `QtWebEngine`/`QtWebChannel`）；真实触控板仅 `pixelDelta` 的系统级连续滚动未在实体设备上测，离屏合成像素事件已验证不改值、细粒度角度滚轮已验证页面继续滚动。本次修复不替用户恢复或改动任何真实配置；若实际配置仍停在受影响的未解锁阶位，需要在界面显式选择「自动阶位（最高已解锁）」或已解锁的 ≤四阶并确认保存。
### 稳定剂“补齐目标优先”修复（2027-01-01）


- **问题与只读事实：** 安装版 v1.5.0 的最新任务日志（2027-01-01 17:33:56–17:35:12）里，固定 4 轮×60=240 精力、起始 OCR 精力 2、恢复 enabled、每次/每日上限 4、reserve 0，却在读库存/开弹窗前就报 `budget_insufficient`，confirmed/used 均为 0。原因是旧纯策略用 `fits=(240-2)//60=3` 只试 k=1..3，而 fixed 条目只有补到 240 才 planned，于是永远“不足”；这是“严格完整 + 名义 +60 不许越过 240”的策略边界，不是使用额度真的不够。
- **补齐目标优先：** 固定显式目标仍优先且仍是唯一使用理由；候选 k 只到剩余额度，把每枚名义 +60 投影到封顶后的有效值 `min(240, raw + k*60)`，取最小 k 使某个启用的 fixed 行 planned 相比 base 增加/完成。固定 4×60：raw2/mx4→4、raw2/mx3→0、raw181/182/239/mx1→1、raw180/mx1→1、raw59/mx3→0、raw59/mx4→4、raw0/mx4→4、raw60/mx3→3、raw120/mx2→2、raw240/242→no_gap；固定 2×60：raw0/mx1→0（不烧半途无效）、mx2→2。auto/auto60 仍不因道具加轮次，reserve 仍保护，多固定条目继续走 `allocate` 原优先级语义。不新增“浪费阈值”；raw239 最后一枚只增 1 也按用户选择补齐并透明记账。
- **原因拆分：** 新增/区分 `capacity_insufficient`（即使投影到容量上限 240、扣 reserve 后仍无法完成任何启用固定目标；含已封顶但目标仍不可达）与 `budget_insufficient`（剩余额度内凑不出进展），并与 `stamina_unknown` / `no_fixed_target` / `no_gap` 分开；`overflow_risk` 状态、原因及“溢出风险不使用”文案从核心/GUI/i18n/Web 移除。`report_text`/`config_summary`/GUI 摘要与 tooltip/中英目录/可选 Web 提示同步新口径。
- **按有效到账授信（A/B/C 安全兼容）：** `_make_event` 仍要求确认 dispatched 且库存恰好 -1。未封顶/溢出 A：实测增益 60（或同时自然 +1 的 61）记道具有效信用 60，自然 1 不入账。封顶 B：after 恰为 240 且 before<240，实增即有效信用 `gap=240-before`（1..59），例如 182→240 实增/入账 58、封顶少入账 2，239→240 实增/入账 1、少入账 59；before179→240 的 61 只记道具 60 + 自然 1。C/到账不足/库存没减或多减/读不到/类型不对：确认失败、该事件信用 0、只发过的一次不重试、Runner 不进入后续训练领奖，账本已预留名额保留。每事件 `restored` 改为可计入账务的有效信用而非固定名义 60，并加性记录 `nominal`（恒 60）、`cap_loss`、`natural_gain`；`verified_recovery_credit` 只从原始 before/after 库存与精力重算并校验每笔 `restored`、汇总 `credit==restored_total`、`uses==confirmed_uses`，篡改/自相矛盾整体信用 0。`report_text` 逐笔展示库存/精力前后、实增 observed_gain、名义、有效入账与封顶少入账，未证实只显示观测变化并标“未计入信用”，伪造摘要不再以“已使用并确认”开头。Runner/stamina_cost 扣费口径仍为 `观测净减少 + 已证实的有效信用`，原 OCR/双倍/自然容差/少扣多扣守卫不变；raw2 四次 B 到 240 的离线全链路：信用 60+60+60+58=238，四次领奖 4×60=240，期末 0、期初 2、观测净减 2，调整 2+238=240 判 ok，虚记名义 240 会得 242 并失败。
- **只读实机核实与未验证边界：** 2027-01-01 18:19–18:21 走 `tools/elev_run.py` + `SP_ACTOR=stamina` 的只读探针仅调用 `read_inventory/open_dialog/cancel_dialog` 与只读 OCR/脱敏快照：地图读数为 **10/240（≤180）**，补充弹窗仍呈标准可确认态（精力补充/选择精力补充方式/消耗1稳定剂补充60精力/取消/确认），随后只点取消并回到世界。按约定 ≤180 不等待自然恢复、不消耗/购买、不反复试，故**高精力 >180 时游戏最终是 A 溢出到 >240、B 封顶到 240 还是 C 拒绝，仍无实机证据**；探针前后 `read_inventory` 均返回 `item_identity_unverified`，库存模块未独立读成，仅弹窗 OCR 看到数量 19。全程未调用 confirm/use、未点确认、未改真实 config/ledger/game。代码仅以离线模拟覆盖 A/B/C；高精力真机行为仍待用户另行授权验证。
- **受控真实单枚尝试与到账 UI 修正（2027-01-01 19:06–19:09，依据人类用户经 lead 的最新直接授权）：** 用户指定沿固定 M 地图路线实际“用的做法试试”，仅授权尝试使用 **1 枚**稳定剂、隔离证据/隔离账本，不接着多枚/领奖/刷材料，不到账不明即停、不重试不手工补点。工作分支按授权在隔离目录 `F:\bsp\_research\csp-stamina-recovery-fill-20270101-evidence\controlled_one_use_20270101\run_20270101_190622` 执行：临时内存计划 fixed 60×1、cfg enabled max_per_task=1/max_per_day=1、账本仅写该 run 下 `isolated_ledger.json`，真实 config/默认账本未写。只读固定 M 首层弹窗实测起始地图精力 **17**、稳定剂卡数量 **19**；取消回世界后控制器新鲜地图读数 **18**、只读库存 **19**。19:07:20 唯一一次 `confirm_use`：19:07:22 首层「确认」仅1次，19:07:25 最终确认「兑换次数：1」仅1次，19:07:28 读到奖励页「已获得 60」并只点空白关闭1次；`confirm_call_count=1`，无第二次尝试。**旧到账判定误报 unverified：** 奖励关闭后游戏回到的仍是首层「精力补充/选择精力补充方式」弹窗（带地图 HUD），而旧代码只在“弹窗消失只剩地图 HUD”时置 accepted_hud，故返回 `dispatched=true, confirm_clicks=2, before_stock=19,before_stamina=18,after_stamina=78,reward_obtained_seen=true, accepted_hud=false,dialog_gone_observed=false,after_stock=null,world=false,reason=world_not_confirmed_after_use`；控制器按 fail-closed 记 `unverified/recovery_confirmation_unverified, attempted=1, confirmed_uses=0, restored_total=0`，隔离账本 `{date:2027-01-01,attempts:1}`。**没有重试或伪造成功。** 随后独立只读后验 `post_verify_20270101_190825`（仅 `cancel_dialog/read_inventory/open_dialog+cancel`，零 confirm/use）：当场 OCR 实为 `78/240 | 精力补充 | 选择精力补充方式 | 18 | 消耗1稳定剂补充60精力 | 取消 | 确认`（`post_immediately_after_attempt.png/.json`），取消/ M 回世界后只读背包 `ok=true, stock=18, matched_cell=[783,421], 标题稳定剂/描述/ x18`（`driver/inventory_190907.png/.json`），再只读固定 M 弹窗仍为精力 **78**、数量 **18**（`post_refill_display_after_inventory.png/.json`），最终只取消回世界 `world=true`。**物理结论明确：恰好消耗1枚（19→18）、精力+60（18→78）、奖励页已见，无自然恢复干扰；这是低精力普通 +60，不是高精力 A/B/C 样本。** 原始隔离 run 的报告/账本保持保守原样（不篡改证据）；新代码用该真实 OCR 序列离线回放可正确记 confirmed/credit60。
- **确认到账 UI 修正（同一分支后续提交）：** `parse_dialog_state` 增加 `offer_quantity`，只从首层「选择精力补充方式」固定卡位（1538×870 基线 x≈700,y≈410 的纯数字 token；货币2071在x≈803，二层最终框 phrase=False 不参与）读取稳定剂数量。`confirm_use` 记录 `before_offer_quantity/after_offer_quantity`，仅在最终确认已点、奖励「已获得60」已见并已点空白关闭、地图 HUD 新读数经 `_recovery_credit_from_raw(before_stamina, st_now)["accepted"]` 判为有效到账（普通/溢出实增60或含自然+1的61；封顶B实增1..59也接受，不再硬编码≥before+60，否则封顶会误超时）、首层补充弹窗完整 ready、且稳定剂卡数量恰为 before-1 连续2次观测同时成立时，置 `accepted_hud=true, accepted_via_refill_menu=true`；随后仍只 `cancel_dialog`（取消/M，绝不确认）回世界并以库存核对；旧“弹窗消失只剩地图 HUD”路径保留。数量读不到/未减/错减、HUD未增、奖励未见、最终未确认均不授信，仍 fail-closed 不取消不重试。新增 `tools/test_stamina_recovery_refill_menu_20270101_offline.py` **5组PASS**：首层数量19/18与最终框None解析及错量拒绝、用本次真实前后/奖励/回弹窗/取消/库存18 token 的完整回放（恰两次确认点击、一次空白、一次取消、一次候选格选中，从不点使用；新代码产 confirmed restored60 并经 verified/text 复核）；另增纯规则/超时回归：封顶B before181/182/183/200/239→240仅实增1..59驱动也接受并按gap记信用58/59/57/40/1，裸地图与首层两形态；无reward或旧值/不足/拒绝观测超时unverified，仍只两次确认一次空白、不取消不重试不点使用、信用0；driver级负例：数量没减（HUD78但卡仍19）、未封顶到账不足（HUD60/240 before18，实增42）、差一点到240（HUD239/240 before182，实增57）均超时unverified零信用；UI到账已接受但read_inventory返回错库存x19（未扣）或x17（扣2）时只各确认一次/不重试，`_make_event`按stock_delta_+0/+2拒绝confirmed=false/restored0、verified credit0，控制器unverified）。本次没有也不得再次真实确认来“复测新代码”；高精力>180 A/B/C与封顶到账仍待另行授权验证。
- **验证（纯离线/临时文件/fake driver）：** 新增 `tools/test_stamina_recovery_fill_20270101_offline.py`（12 组全 PASS，含上述矩阵、A/B/C、自然+1、封顶 credit 重算与伪造报告、文案/源码 i18n、真实 Trainer.run+DailyRunner._run_stamina raw2 四次到 240 信用 238 的 Runner ok）；更新并实跑 `tools/test_stamina_recovery_offline.py` 11 组 PASS；`test_stamina_plan_offline.py`、`test_stamina_cost_offline.py`、`test_combined_stamina_again_offline.py`、`test_runner_offline.py`、`test_daily_round_auto_offline.py`、`test_gui_i18n_offline.py`、`test_gui_value_dropdowns_offline.py`、`test_gui_actions_offline.py`、`test_web_daily_offline.py`、`test_daily_mail_offline.py`、`test_p0_offline.py`、`node --check web/daily.js` 实跑通过；`test_i18n_offline.py` 仍仅既有基线 `tasks/gather_route.py:387` 缺词条，本轮未改。以上为该阶段的纯离线/隔离验证，测试未改真实配置或账本；随后按用户另行授权进行的受控单枚真实验证及修复见下方记录。
- **后续只读诊断：库存定位格位过期，已补修（2027-01-01 18:42–18:58）。** 收到集成审查后先做逐步只读诊断（新证据目录 `F:\bsp\_research\csp-stamina-recovery-fill-20270101-evidence\inventory_readonly_diag_20270101\`，旧证据未覆盖）。18:42/18:45 游戏先停在带「哨区/探索度65.77%/中心环塔/14/240+」的非标准 HUD，`world_markers=false`；一次 B 后 9.35s 内 6 帧/OCR 不变（像素差仅环境动画），未再输入；18:48 用既有只读 `cancel_dialog`（仅 M/ESC 导航取消，不点确认/使用）回到标准世界。随后 18:50–18:53 逐步只读：B 打开背包后继承的类别是 **动机**（不是贵重物），E 逐次为 动机→养成材料→消耗品→其他材料→委托→贵重物（共5次），到贵重物后点旧固定格位 `(668,421)` 在多个时刻均稳定选中 **「历练的秘藏箱」礼包 x8**（右侧 OCR 标题/礼包/x8/“使用后可以从英雄的历练x1…选择”/「使用」按钮；`title_ok=false, desc_ok=false, stock=8`），因此旧 `read_inventory` 返回 `item_identity_unverified`——这正是前次两次失败的原因；不是类别循环失败、等待不足或 OCR 没读出，而是固定格位过时/选错物品。把 2026-12-31 成功截图 `(668,421)` 的稳定剂图标模板在 2027-01-01 当前帧匹配：旧图标整体右移一列（约115px），最佳匹配从 `(668,421)` 移到 **`(783,421)`**（相关度约0.98）；只读点 `(783,421)` 实测 OCR `稳定剂`（score 1.000）/消耗品/`x19`/`使用后可恢复60点精力。`parse_inventory_state` 全部字段 `is_inventory=true, category=贵重物, title_ok=true, desc_ok=true, stock=19`，B 关闭后 `world_markers=true`，全程未点使用/确认。
- **库存定位修复（同一 worktree 新提交）：** `MapStaminaRecoveryUI.read_inventory` 不再把单个 `(668,421)` 当稳定剂；候选只枚举当前已观察到的第三行8个物品格中心 `(783,421),(668,421),(898,421),(553,421),(438,421),(323,421),(208,421),(93,421)`（不含前两行/行外/空白/右侧按钮）；本实例优先复用上次真正通过身份核对的缓存格位（缓存变旧也会先重新核对失败、清除后回退整行枚举），**每一格点击后都重新用 `parse_inventory_state` 要求精确标题「稳定剂」+描述「使用后可恢复60点精力」同时成立**，绝不放宽为礼包/近似名称/错误描述；一旦身份成立即停在该格（库存没读成也不转点其他物品），全部候选都不符则 `item_identity_unverified`，仍不点使用/确认并 B 关闭回世界。返回增加 `matched_cell/cell_attempts` 加性诊断字段。顺带加固 `_snapshot` 证据 JSON：OCR 若把左下账号标识误读成 UID/JID/U1D 或长数字串也不落盘（PNG 原已 `mask_uid`），不改变身份/库存判定。新增 `tools/test_stamina_inventory_locator_20270101_offline.py`（6组全PASS：当前783首格成功且只枚举第三行8格、旧668与右侧898回退、礼包/近似标题/错误描述/假库存全部拒绝且只点候选格不点使用、身份成立但库存读不到不换格、已验证格位缓存复用并逐次重新核对且布局再变时陈旧缓存失效回退、已继承贵重物不按E+证据脱敏）；更新旧两段确认回放的新主格位断言。实机只用 patched `read_inventory` 做只读验证：`ok=true, stock=19, matched_cell=[783,421], cell_attempts=1`，输入只有 B + 5×E + click(783,421) + B；随后无输入只读确认 `world=true, inventory=false`。未调用 `confirm_use/open_dialog`、未点使用/确认；高精力 A/B/C 仍未验证，仍需另行授权。

## v1.5.0 — 2027-01-01：原生图片背景、稳定剂恢复与 Windows 原生 Snap

- **原生自定义图片背景：** 默认纯 Qt 六页可在原生设置选择本地图片、实时预览/保存/回滚，支持透明度和铺放等六项外观控制；空路径维持原主题。详见下方「原生自定义图片背景」全部记录。
- **稳定剂恢复精力（默认关闭）：** 每日/独立历练的固定次数目标缺精力时可显式启用，在每次任务与每日两个 0–10 上限内经地图精力补充两段确认使用稳定剂（每枚 +60）；auto/auto60 不因道具增轮，库存/读数/确认异常或 240 溢出风险保守停止。红藤与咖啡消耗空闲行程，不接入。详见 [`STAMINA_RECOVERY_20261231.md`](STAMINA_RECOVERY_20261231.md)。
- **CSP 原生 Windows Snap：** 无边框主窗口保留自绘外观，新增原生 `WS_THICKFRAME/WS_MAXIMIZEBOX` 与 `WM_NCHITTEST`：标题栏空白/装饰区及底部状态栏为真实 caption 拖动，拖向屏幕顶部显示 Windows 11 Snap 布局栏并可吸附；悬停自绘最大化按钮显示原生贴靠布局；边缘缩放、最小化/还原和主题保持。详见 [`RESEARCH_CSP_NATIVE_SNAP_20261231.md`](RESEARCH_CSP_NATIVE_SNAP_20261231.md)。
- **验证：** 2027-01-01 从干净 main 重新构建 v1.5.0 并替换本机安装版；冻结包 `--selftest`（候选与部署后）通过并保留完整 WebEngine。新增背景测试 30+10+3、Snap 9、稳定剂 11 组及 GUI/主题/任务/桥接回归通过；真实窗口覆盖拖顶贴靠、半屏吸附、背景激活态、最大化/最小化/边缘缩放。稳定剂实机只消耗一枚并验证 +60；奖励卡自动关闭和“道具信用抵扣同跑 ok”仅有离线回放。详见 DEVELOPMENT 与验证记录。

### 原生自定义图片背景细节（2026-12-31，feat/native-backdrop-20261231）

默认原生 Qt Widgets 六页现在无需 `SP_WEB_UI` 即可用**用户本机图片做背景**，对齐项目已有可选 Web 背景的六项可控能力并保持现有 Web 行为不回归。

### 原生界面与用户体验
- **入口**：原生「设置」页顶部「外观主题」卡片下方新增「界面外观」卡片（`gui/native_appearance.py`）：本机图片路径框可粘贴绝对路径并 Enter/失焦即时预览，或「浏览…」调用原生文件对话框选 PNG/JPG/JPEG/WebP/BMP；`清除图片`、`还原为已保存`、`填入默认值`、`保存外观` 及三档百分比滑块、铺放/位置下拉。全控件中英文、可访问名称/tooltip；英文界面无中文残留。
- **六键能力对齐**：背景图不透明度（默认 .9）、面板/卡片不透明度（默认 .9）、主题遮罩强度（默认 .45）、`cover`/`contain`、`center/top/bottom/left/right`；深色主题用暗纱 `(4,8,16)`、浅色用暖亮纱 `(250,246,238)`。**默认/空路径/清空保存后**完全走原月夜银厅与日间原生分支，基础 `DARK_QSS`/`LIGHT_QSS` 不改一字节；不内置示例图/图库，不引入 SRA 代码或素材，不支持远程 URL/GIF/SVG。
- **实时草稿与可靠保存**：选图/粘贴/拖滑块/改下拉只在内存预览（不写 cfg/磁盘、不写审计日志）；`保存外观` 先严格校验+实际解码成功才写盘；成功只改 `ui.background_image/opacity/panel_opacity/scrim_opacity/fit/position` 六键并保留其它 `ui.*`/未知键/顶层配置，写盘失败逐键回滚内存与可见画面/控件并显示错误；`还原为已保存`丢弃草稿。内存预览栈保留上一张有效图：不存在、目录、URL/UNC、伪装扩展、损坏、超限或 Pillow 缺失均给出只含安全文件名的可读错误且不破坏当前有效画面/已保存路径。
- **原生主题合成**：仅当有效用户图可见时 `MainWindow.paintEvent` 走新分支：主题底色→用户图（整图 alpha，`target_rect` cover/contain+五锚点，QPainter 平滑绘制）→主题 scrim→既有圆角金边；重启后按保存配置自动加载。激活态窗口级 QSS = 原主题 QSS + 仅在需要时追加的 `Sidebar/Card/NativeTitleBar/footer` 覆盖：卡片/侧栏有效 alpha=`native_panel_alpha(panel_opacity)=panel_opacity**2.2`（端点 0→全透、1→全不透；默认 .9→约 .793，避免深色卡面几乎遮死底图同时保留玻璃层次；与 Web 的 CSS 数值语义不同，已在文档注明）；标题栏/底部状态用 `max(panel_opacity, floor)` 固定可读表面（dark .78/light .84），文字/角色色沿用原主题。不做原生毛玻璃/模糊；面板或遮罩很低时 UI 提示可读性风险，可一键还原/填默认。切主题只换 scrim/表面 QSS，不重读不重解码。
- **Web 兼容**：现有 `SP_WEB_UI` 背景 API/DTO/CSS/JS 行为不变；`MainWindowSettingsController.commit_appearance` 改调共享 `ub.commit_ui_settings` 保持原回滚/错误；Web 保存成功后会通知原生服务 `reload_saved()`，原生保存成功会广播已有 `_csp_backdrop_service`，两入口共用同一组 `ui.background_*`。

### 实现/安全/性能要点
- `sc/ui_backdrop.py` 抽出唯一安全解码门 `_load_working`（Web `prepare_image` 与新 `prepare_raster` 共用：仍 20 MiB/24 MP/单边 10000、魔数+扩展双检、截断禁用、炸弹告警升级错误、EXIF 定向、色彩模式白名单、LANCZOS 只降不升）。新增 `PreparedRaster`（原始 RGBA，`repr=False` 防误打日志）、`source_key`（realpath+mtime_ns+size）与 `commit_ui_settings`；原生预览最长边上限 4096，不传 data URL/Base64。
- `gui/native_backdrop.py`：每窗口一个 `NativeBackdropService`，私有单线程 `QThreadPool` 后台解码+GUI 线程构建 QImage；generation 丢弃过期任务、同源仅合成变化不重解码、文件变更/删除使缓存键失效；解码后再 stat 一致才入缓存；LRU 上限 3 项/96 MiB，单张超预算仍可服务当前请求但不驻留。`save()` 只有在解码成功后才在 GUI 线程写盘；`shutdown()` 忽略迟到结果。错误/状态/日志不含完整路径或图像字节；真实合成 PNG 1600×1000 一次实测从预览请求到可显示约 0.33 s（单次证据，不是性能承诺）。
- `gui/qt_theme.py` 新增 `BACKDROP_THEME/BACKDROP_CHROME_FLOOR/NATIVE_PANEL_GAMMA/native_panel_alpha/qss_for_native_backdrop`；`gui/qt_app.py` 在构造、主题切换、绘制、原生设置页、关闭事件做最小挂钩。`ConvenientSilverPalace.spec` hiddenimports 显式加入新原生两模块；无新增第三方依赖（沿用 Pillow/PySide6）。

### 实际验证（2026-12-31，本隔离 worktree）
- 新增测试全通过：`tools/test_native_backdrop_core_offline.py` **30/30**（共享栅格/EXIF/五格式/透明/大图降采样到4096/拒绝分支/几何/状态机/无效预览保留上一张/缺失 Pillow/过期任务/缓存 LRU+文件变更/保存仅六键中性日志广播/盘失败与解码失败回滚/默认值迁移不写盘/Web reload/共享提交回滚）；`tools/test_native_backdrop_ui_offline.py` **10/10**（真实默认原生 `MainWindow` 离屏：无图 QSS/入口/滑块初值、浏览 mock 草稿预览与像素差且不落盘、主题切换+多尺寸不重解码、五类非法路径安全错误+保存不调用、保存六键+日志无路径+新窗口重启恢复、清除/还原/填默认/保存清空、盘失败可见/控件/配置回滚、英文/可访问名无中文残留、默认/最小窗口可滚动无重叠、QSS 端点 gamma 契约）；`tools/test_native_backdrop_hidpi_offline.py` **3/3 倍率**（offscreen `QT_SCALE_FACTOR=1.25/1.5/2.0`：真实窗口逻辑1300×880对应物理1625×1100、1950×1320、2600×1760；缩放到900×600后物理1125×750、1350×900、1800×1200，切 light 仍单次解码 `misses=1`）。
- 既有回归实跑通过：`test_web_backdrop_offline.py` **17**、`test_web_settings_bridge_offline.py` **24**、`test_web_theme_offline.py` **9**、`test_native_theme_offline.py` **9**、`test_native_theme_entry_offline.py` **10**、`test_gui_layout_offline.py` **6**（本分支首次跑出现一次 gacha 汇总标签高度19<24 的瞬时失败，重跑6/6通过；干净基线 worktree 同样6/6通过，不涉及本次改动文件）、`test_gui_actions_offline.py` 脚本全 PASS、`test_gui_i18n_offline.py` OK、`test_gui_responsive_offline.py` OK。
- **真实 Windows 窗口证据**：平台 `windows`、Qt 6.12.1、系统 DPR 1.25；用脚本在新进程中真实显示默认原生 `MainWindow`（仅自己窗口，无系统键鼠注入），用桌面 `ImageGrab` 截取 23 张 PNG（6页×dark/light 草稿预览、overview 默认/保存后/重启后/最小尺寸、settings 默认/预览/保存后、极端竖图 contain-bottom 等）。`F:\bsp\_research\backdrop-native-evidence-20261231\report.json`：`ok=True`，**13/13** 检查通过；保存后读回临时配置仅我们的合成路径/数值；日志含中性保存句且不含路径/文件名/data URL；真实窗口 1300×880、最小 900×600、重启恢复保存的六项。该目录及截图是证据物，不进入发布包。
- **冻结包冒烟（非发布）**：隔离 PyInstaller 6.22.3 构建到证据目录 `pyi-dist\ConvenientSilverPalace`，**590 文件/328.9 MB**，日志 `Build complete`；`--selftest` 退出0（7.7s）。构建环境只有 `PySide6-Essentials`，日志对可选 `QtWebEngineWidgets/QtWebEngineCore/QtWebChannel` hiddenimport 报 not found（本机既有环境限制，非本次新增）；冻结 exe 放入证据用临时配置后正常原生显示已保存图片，`frozen_probe.json` `ok=true`，截图 `screenshots/frozen_native_active_saved.png`。
- **未能执行/已知限制**：`test_web_native_theme_offline.py`、`test_web_integration_offline.py` 在本机 `D:\Python312` 因无 `PySide6.QtWebChannel`（只装 Essentials，无 Addons/WebEngine）收集阶段即失败，未验证真实 WebEngine 联调；未在真实多显示器异 DPI 组合上实拍（只有主屏真实1.25倍率+离屏1.25/1.5/2.0缩放数学/输出）；未在生产安装目录/真实用户 config 上运行（均隔离）；不提供原生模糊、每页独立图、内置图、自由取景/缩放或远程图；极低面板/遮罩为用户主动选择，界面只警告不强制下限；QThreadPool 中已开始的 Pillow 解码无法强制中断，只丢弃迟到结果。

## v1.4.2 — 2026-12-30

日间/夜间主题切换性能修复。默认界面、主题配色、配置键和任务逻辑不变；v1.4.1 的断线恢复、抽卡提前停止翻页与动机缩略图全部保留。

### 外观主题：消除整应用样式表重刷
- **原因：** `MainWindow._apply_native_theme()` 每次切换都会通过 `qt_theme.apply_app_theme()` 调用 `QApplication.setStyleSheet()`，让 Qt 重新解析/传播样式并重刷整应用的 671–725 个控件（包含当时不可见的页面和抽卡表）。本机 Windows QPA 隔离测量中，仅这一步就约 1.44–2.65 秒；它是主线程同步执行，不是截屏、OCR、网络或动画等待，也不是屏幕渲染本身需要这么久。
- **修复：** 新增 `qt_theme.apply_app_palette()`（只更新全应用调色板和 `csp_native_theme` 属性）与 `qt_theme.apply_window_theme()`（把主题 QSS 只设在 `MainWindow` 上，由子控件继承）。`MainWindow` 启动时清掉任何遗留的应用级 QSS；入口 `main()` 只先应用调色板；托盘 `QMenu` 以 `MainWindow` 为父对象，继续继承同一套主题样式。保留 `apply_app_theme()` 供独立预览工具/单测使用。
- **实测：** 同一台 Windows 桌面、同源码、临时配置与隔离的 302 条抽卡记录回放：应用级 `setStyleSheet` 为 1.44–2.65 秒，窗口级为 0.38–0.40 秒；修复后一次完整 `set_theme`（含配置保存、窗口样式、标题栏/控件更新）约 0.58 秒，离屏约 0.42 秒。主题切换仍是同步即时生效，不改为延迟动画。
- **验证：** `test_native_theme_offline.py` 9 项、`test_native_theme_entry_offline.py` 10 项、`test_web_native_theme_offline.py` 40/40、真实 Windows 窗口像素/DWM 回归 75/75、`test_gui_layout_offline.py` 6 项、`test_gui_value_dropdowns_offline.py` 通过。真实窗口测试同步修订了过期的按钮枚举（只看 3 个最小化/最大化/关闭按钮）和 QSS 断言（检查窗口级 QSS，且全应用 QSS 为空）。

## v1.4.1 — 2026-12-30

稳定性、抽卡体验与素材补齐更新。默认仍是纯 Qt Widgets 原生六页，不改默认配置，不新增后台键鼠能力；v1.4.0 的咖啡工坊、地产两段式协助、历练连续多轮、月卡守卫与希尔伯特旅馆长跑均保留。

### 断线错误码 80：严格识别与自动恢复
- `sc/live_guard.py` 增加专用的 `session_lost_error80` 严格识别：标题精确「提示」、正文同时包含「网络波动」「连接已断开」「请重新登录」、精确错误码 `80`、精确按钮「确认」，并要求每一步处于实测弹窗的保守中央区域、上下/列对齐且 OCR 置信度 ≥ 0.80。普通提示、其它错误码/按钮、偏位、歧义、低置信度均不产生点击目标；属于断线家族但证据不足时以 `network_disconnect_unconfirmed` 停止并记录原因。原通用短暂网络弹窗的白名单处理保留。
- 命中后每个提示只点一次「确认」，先释放按住的操作键；弹窗仍在则等 `network_confirm_timeout` 后以 `network_prompt_unconfirmed` 停止，不重复点同一提示。弹窗消失后，只有连续两次稳定识别到已验证的登录/标题页才开始重新进入流程；空白/加载/未知页面只等待，超时 `network_transition_timeout`，不点击未知画面。
- 新增 `sc/relogin.py`，复用并统一 `tasks/launch.py` 的登录页/标题页判断与安全点击。恢复流程覆盖标题页 → 登录页 → 登录后月卡两段提示（各最多 2 次）→ 连续两次识别到世界 HUD 才记为成功（`network_relogin_recovered`，附 `world_confirmed=True`）。实际标题动作优先点击 OCR 命中的 `CLICK TO START` 提示框中心；动画期 `LICKTOSTART`、`KTOSTART` 等 OCR 变体仍可识别标题，只在提示行漏读但标题仍确认时回退旧 55% 中心位置。需要人工的选服/账号/扫码/验证/真正更新等页面不点击、不填凭据，以 `network_relogin_required` 或 `network_relogin_timeout` 停止。
- 每次「确认」间隔 ≥ `network_click_cooldown`，每段恢复最多 `network_max_confirms=2` 次；重复出现错误码 80 最终以 `network_repeated_disconnect` 停止。整体受 `network_timeout=60s` 约束，登录点击有间隔 ≥3s、最多 4 次的预算。
- 回到世界后不会盲目续跑旧任务：`NetworkReloginRecovered` 沿既有中止通道停止 AutoFight/历练/旅馆/runner 的旧上下文；runner 事件与报告新增 `network_restored=true`，明确提示「已自动重新登录并确认回到世界，原任务停止，请重新发起」，不再误写保留断线画面。通用短暂网络弹窗恢复原画面后继续原任务的行为不变。
- **真实页面与验证边界：** 人工点击测试中，真实页面顺序为「错误码 80 弹窗 → 登录页（登入/退出）→ 正在检查资源完整性（0.46%→100%，约 10 秒）→ 白银之城标题页（CLICK TO START / Asia / 退出）→ 世界 HUD」。据此把资源完整性检查从「更新提示」改归加载过渡，并把标题点击从固定 55% 中心改为 OCR 实际提示框中心（旧固定点实测高约 169px）；用新分类器回放 300 秒只读监测的 216 次 OCR 全部判为标题页。经授权尝试的两次提权合成点击（普通 30ms 与按住 221ms）未使错误码 80 弹窗消失；随后由用户手动点击「确认」和标题进入世界，自动点击的完整链路仍未获得实机端到端验证，不宣称已全自动实机走通。监测证据保存在研究目录、不入库。
- **离线测试：** 新增 `tools/test_disconnect_error80_offline.py` 14 组（真实脱敏截图 OCR 与几何、变暗/模糊/缩放、非目标零点击、正常恢复、标题→登录→资源完整性进度→月卡→世界、重复断线/超时/人工页/点击预算、AutoFight 松手、runner/launch 集成）；`test_live_guard_overnight_offline.py` 22 组、`test_monthly_card_login_offline.py`、`test_runner_offline.py`、`test_launch_window_filter_offline.py` 等既有回归通过。

### 抽卡记录：遇到整页旧记录即提前停止翻页
- `tasks/gacha.py` 的 `GachaScraper` 接收只读旧存档视图；`scrape_banner()` 逐页把当页记录与旧档核对，**整页都属于已保存的同一批记录且同秒批次已闭合**时，不再向更旧的页翻页；有新增时只读到第一张「整页旧记录」的边界页。`tasks/daily.py` 把刚读取的旧档传给采集器，后续仍由原 `merge_records_ex()` 去重/补序号/颜色回填/纠名、生成新增识别并保存。
- 核对不是只比时间：按 `merge_records_ex` 相同顺序计算同签名出现次数，再以 `record_key(type,name,banner,time,n)` 做整页多重集匹配，覆盖同秒多条、同名重复、十连跨页和页尾批次尚未闭合。只在旧档非空、字段/key/连续 `n` 校验可信、页码与每页行数正常时启用；空档、损坏、异常页形、漏读/无法确认或不能证明旧档完整时保守回退原来的全量翻页。每个卡池独立判断，其它卡池异常不阻塞本池。
- 新增 `scrape_stats` / `last_banner_stats` 诊断和“提前停止：第 N 页整页命中旧存档”日志。`scan_gacha()` 仅新增 `scrape_stats` 字段，其它返回契约、`run_gacha()` 二元组和 UI 不变。
- 已知取舍：提前停止后只对实际读到的较新页做颜色回填，旧档更早页原有缺失的 `color` 不会在本次补齐；若旧档缺失记录恰位于任何可停边界之后且缺失量仍满足一致性上限，仅凭旧档本身无法发现。覆盖空档/坏结构/明显缺页/同秒重数缺口的保守回退。
- **测试：** `tools/test_gacha.py` 新增 17 个离线用例（无新增每池只读第1页、有新增到首张全旧页、半新半旧边界、十连同秒跨页、`n` 复用、旧档缺行/缺 key/坏字段/坏连续序号回退、其它池损坏、颜色回填与页形异常、`scan_gacha` 契约）；并用只读真实存档按各池页形状回放，三池均停在第 1 页、新增 0、合并前后一致。`test_gacha_icons.py`、`test_web_gacha_static.py`、`test_web_gacha_bridge.py` 通过；`test_web_integration_offline.py` 因当前环境缺 `PySide6.QtWebChannel` 在导入阶段未运行，与本次改动无关。

### 抽卡页：补齐 67 张动机缩略图
- 从第三方社区 wiki nod.wiki 的动机图鉴（<https://nod.wiki/zh-cn/silver-palace/wiki?sp=motives&pg=1>、`pg=2`）取得 72 条卡面（71 个不同中文名），为原先缺图的 67 个动机名新增 128×128 JPEG 缩略图并加入 `data/gacha_icons.json`。本地存档此前缺图的 18 个三星动机全部覆盖；现在图鉴全部 71 个动机名有映射，真实存档 36 个不同名称 0 个缺图；原有角色图、别名解析与 4 张旧动机图保留。站上同名「洞若观火之谜」有两张不同卡面，映射采用页面靠前的 `CI-SP-ITM-A75E58`，另一张记录在清单 `alternates`。
- 新图从 1048×588 RGBA WebP 避开透明圆角后裁 584×584 并缩成 128×128 JPEG，文件名唯一全小写 ASCII（`gui/assets/gacha/motive_*.jpg`）。清单不再把全部素材统称为“官方公开物料”：区分旧来源与第三方 nod.wiki，`nod_wiki` 记录来源页、访问日期、条目编号、原图路径、裁剪框与权利声明（非官方、授权与再分发范围未核实）；Qt 抽卡页脚注、中英 i18n、`docs/CREDITS.md`、`THIRD_PARTY_NOTICES.md` 同步修改。
- 新增可复现工具 `tools/fetch_nod_motive_icons.py`（条目编号缓存原图、校验 RIFF 长度并真实解码、统一裁剪/缩放/转码；静态索引为 2026-12-30 快照）。`tools/test_gacha_icons.py`、`test_web_gacha_bridge.py`、`test_web_gacha_static.py`、`test_web_gacha_render.py`、`test_gui_i18n_offline.py`、`test_gui_actions_offline.py` 通过；`test_i18n_offline.py` 仍有既有基线缺 `tasks/gather_route.py:387` 词条问题，本轮未改该文件。未对图片再分发授权作独立核实，也未在真实客户端检查新图显示。

## v1.4.0 — 2026-12-30

稳定性、长跑与准确记账更新。默认仍是纯 Qt Widgets 原生六页，不新增后台键鼠能力；保留 v1.3.0 的响应式布局、品牌图标、有限数值下拉和既有配置兼容。

### 咖啡工坊：营业次数、领奖预算与颜色识别

- 每日任务 `daily.coffee` 规范为 `runs`（营业次数/完整营业局数）与 `claims`（全部营业合计成功领奖上限），独立任务 `independent.coffee` 保持自己的 `runs/claims`。旧配置只有 `claims=N` 时迁移为 `runs=N, claims=N`；`claims=0` 迁移为 1 局只营业不领。每局结算最多领 1 次，预算不超过营业次数；0 局不执行，营业失败即停，不重试。
- `CoffeeRunner` 支持连续多局并按预算限制领奖，旧 `claims` 语义兼容；原生每日页与独立页均把「营业次数」「领奖预算」分开显示并保存，旧配置经界面保存后写回新字段。1 次营业是一局完整营业（约 3–5 分钟，可出 60+ 单/杯），不是一杯。
- 暖色糖浆槽按真实亮像素色相做保守兜底，形状模型把焦糖/奶油/香草等误认成榛果时可凭稳定金黄色证据改判；原始红色候选仍保持原判，未知配料/未知页面立即停止并保留截图。新增每日咖啡多局、旧配置迁移、未知/冲突配料与暖色识别回归。

### 城市地产：两段式协助

- 按实机新版流程适配「城市地产 → 协助报告 → 一键协助（手柄 Y）→ 协助开始」。报告页只在标题、唯一白名单动作「一键协助」和无召回/中止警告同时成立时允许发送一次 Y；不把用户记忆中的「重新派遣/一键派遣」或句内子串当按钮。
- 发送后只有同时确认回到普通城市地产主界面且读到「协助开始」才记为已重新派遣；按钮晚渲染、提示稍后出现、未知文案、超时或只确认其中一项都不补按、不计成功。从总览进入的倒计时/召回警告分支继续只用 B 取消/退出，绝不按 A/召回。`estate_claim` 与 runner 区分已确认派遣、已领定时收益和未确认，不把未派遣当成功跳过。

### 刷取体力：连续多轮、界面重排与实际扣费

- **领奖后直接续战：** 同一计划条目还有下一预算法轮时，在结算页完成原领奖取证后点右下「再来一次」；有界轮询确认明确战斗 HUD（倒计时/击败所有敌人）后，下一轮跳过开局精力读取、选阶/传送，直接交给既有 AutoFight。最后一轮仍只点「退出历练」回世界收尾。缺按钮/未点中/超时仍停留结算页则回退一次「退出历练」→世界→既有原地 F 路线；确认或精力提示只尝试取消/ESC 一次，绝不点确认，也不重复点「再来一次」；取消失败或不明画面记 `again_uncertain` 并停止，连 `on_fail=skip` 也不盲开下一条。新增诊断计数 `again_attempts/again_reentries/again_fallbacks/again_uncertain`。
- **保留原地续轮回退：** v1.3.0 之后已加入的领奖后原地 F 续轮保留作回退路径；正常路径第二轮起不再走 F2/待办/副本卡/传送，也不必在点「再来一次」成功后重新选阶。离线回归仍覆盖原地 F 重试、失败回退及边界。
- **x60 双倍档记账：** 实机 2026-12-30 证据显示，选「消耗x60获取2倍奖励」时结算页奖励区有多个「双倍」标记、消耗行却印基础价「消耗：30」，实际每轮扣 60。新增 `resolve_settlement_charge` 仅在所选档位为 60、同帧 OCR 干净未修复读到 30、至少 2 个独立精确「双倍」token 同时成立时按 `30×2=60/轮` 折算；`Trainer.run` 的 `claimed_costs/cost_settled` 记实际 60，原始展示 30 与换算依据保留在取证 JSON。正常 30 档仍记 30；页面已显示 60 不再翻倍；标记不足、读数缺失/异常/歧义/拆位修复均不换算，仍走原告警或净值核对。runner 报告明确写出展示值、换算与实际合计（三轮 180），实测精力净减 90/181 等真实差异仍报 mismatch。
- **编辑布局：** 每日刷取体力一行整理为 分类 → 副本 → 阶数 → 次数 → 轮数 → 领奖，保留自动最高/保留精力/失败策略及原生下拉。

### 希尔伯特旅馆、月卡与断网守卫

- **旅馆长跑与非战斗交接：** 按已勾选层级（默认自动最高已解锁难度）与每周积分上限持续运行；AutoFight 每轮输入前优先识别礼宾卡/催化剂/纪念品选择、暂停中/保留进度/退出战斗、结算等明确非战斗界面，立即松开左键并交回旅馆主循环，避免把卡牌描述里的“击败敌人”误当战斗。主循环在选卡、暂停、结算和继续下一间之间接手；周积分达到 3000 正常停止。
- **实机结果：** 2026-12-30 夜间 03:38–05:11 实机从周积分 1000 打到 3000/3000，最终连续段完成 36 间/3 次结算（摩登时代 III、辉煌岁月 II、窃语与秘辛 I），05:11:45 因周上限正常退出，游戏保持在大世界。修复后实机多次自动交接选卡并继续结算；早期卡死原因与修复过程见交付记录。
- **月卡与断网：** 启动流程新增月卡每日首次登录两段式识别（图例/剩余天数 → 第一次点击 → 「获得月卡资源」→ 第二次点击 → 主世界）；`sc.live_guard` 为月卡点击设置间隔/次数/超时上限，对明确网络提示只做少量限频重试，失败保留进度并明确返回，不含盲点未知按钮。新增离线状态机、真实月卡图例截图识别、旅馆/AutoFight 交接回归；整夜实机未真正遇到月卡图例或断网，覆盖边界为离线测试，不宣称实机命中。

### 启动器与整合验证

- **启动器窗口过滤：** UIA 只操作真正的启动器主窗口，忽略 Qt 内部/托盘/1×1 辅助窗口，避免多窗口时点错或误报；启动失败路径保留明确日志/受限重试。
- **验证范围：** 本版新增或扩展离线回归覆盖咖啡多局/旧配置迁移/未知与暖色配料、地产两段式白名单与确认、启动窗口过滤、月卡两帧、断网/月卡守卫、旅馆/战斗非战斗 UI 交接、双倍记账换算、原地续轮与「再来一次」直接续战，以及两项刷体力修复的组合路径。主会话在合并后重跑相关回归均 exit 0；`test_p0_offline.py` 仍只有既有 GUI 阶数下拉文案断言失败，在两个隔离副本的原始基线同样复现，与本版补丁无关，未修改该断言掩盖。
- **未实机覆盖：** 咖啡连续多局完整营业/领奖、月卡首次登录、断网重连、x60 新记账规则在部署后的真实下一轮、以及「再来一次」连续多轮（尤其第二场后奖励到账、其它副本/x30/确认弹窗）仍应以实玩日志继续核对；技术路径均带明确失败/回退边界，见本版 Release 说明。

- **人工点击后的只读真机监测与流程修正（2026-12-30 21:30:51–21:32:05）：** 用户本人点掉错误码 80 后，以约 8fps 只读连续抓帧（574 帧，保存 551 张）并做 42 次实机 OCR，全程零输入、未抢前台。监测首帧（21:30:51.309）已是登录页「登入 / 退出 / 版本号：1.0.1.21」，`classify_recovery_screen` 仍命中 `login`、精确标签「登入」、按钮中心 `(1854,235)`（1920×1080 物理帧）；确认点击本身发生在监测启动前，故确认→登录页的瞬时耗时未测得。约 21:30:54 后进入「正在检查资源完整性」：实测 21:30:55.159 为 0.46%（13/2803）→ 12.91% → 23.47% → 28.65% → 35.00% → 44.63% → 21:31:05.037 为 100.00%（2803/2803），随后黑场/渐亮过渡；21:31:12.000 起持续稳定到监测结束（约 52s）在标题页：「公告 / 设置 / 白银之城 / 登出 / 修复 / CLICKTOSTART / Asia / 退出 / 版本号」，命中 `title`；当时运行中的旧分类器返回固定 `(960,594)`，实测提示位置与后续修正见下。全程未出现错误码 80 弹窗、月卡图例/奖励或世界 HUD，最终停在等待点击的标题页，未再输入。**据此修正：** 资源完整性检查是登录后会自动完成并到标题页的瞬态加载，不是需要人工的更新弹窗；`sc.relogin` 将「检查资源完整性 / 正在检查」从 `UPDATE_MARKERS` 移到 `LOADING_MARKERS`（真正「更新已完成/正在更新」仍为 `update` 人工停止）。离线新增实测 OCR 夹具回放与守卫重放：确认→登入→资源检查进度→标题→确认世界，守卫会等待进度而不误停。监测证据仅在 `F:\bsp\_research\disconnect-live-20261230\user_click_monitor_2130\`，不入库。**续观察与标题点击坐标修正（21:35:37–21:40 只读续监测，`user_click_monitor_2130_part2`）：** 用户未再操作，标题页持续稳定约 5 分钟；完整 300 秒续监测的 216 次实机 OCR 中 `CLICKTOSTART` 129 次、动画丢首字母的 `LICKTOSTART` 85 次、碎片 `TOSTART`/`KTOSTART` 各 1 次，真实提示框中心原始分辨率 1920×1080 下 x=956–979.5（中位 965）、y=762.5–764（中位 763），而旧规则固定点 `(960,594)` 高悬约 169px。新版 `login_page_action` 优先点击 OCR 命中的 CLICK TO START 提示框中心，仅当提示行漏识别而标题页仍被确认时保留旧 55% 中心兜底；同时仅凭提示 token 即可识别标题页，避免标题动画期间 OCR 把「白银之城」读成中/门/凸/口/白銀等变体时误判 unknown。用新分类器回放全部 216 次实机 OCR：216/216 均为 `title`（旧分类仅 195 title + 21 unknown，误判来自 `LICKTOSTART` 加白银之城 logo 字符被动画干扰读成中/门/凸/扫/口/石/日/白銀/银之城等变体）；完整/丢首 C 的命中中心随实际帧约 `(956..980,762..764)`，碎片命中也仍落在提示行上。离线测试已覆盖这些真实 OCR 变体。

- **人工点击标题后只读确认世界（2026-12-30 21:43:50–21:43:54）：** 用户手动点击 CLICK TO START 后，提权只读探针的新鲜实机帧/OCR 已显示世界 HUD（抓取/观察/召唤马匹/跳跃/冲刺/缓和/功能轮盘等），故探针在发送任何输入前主动中止，本代理没有点击标题；标题→世界过渡耗时未捕获，修正后的自动标题点击坐标仍仅离线验证。随后 21:44:06–21:44:23 被动监测见用户继续手动进入九宫格菜单/背包/消耗品详情；证据 `title_click_live_2143/`、`world_after_user_title_2145/`（均 _research，不入库）。

## v1.3.0 — 2026-12-27

界面可用性与任务次数控制更新版本。默认仍是纯 Qt Widgets 原生六页，不改为 HTML/WebEngine；配置键和既有每日任务流程保持兼容，不增加后台键鼠能力。

### 品牌图标、响应式窗口与有限数值下拉

- **左上品牌图标：** 复用随包官方应用插画 `gui/assets/app_256.png`（与 app.ico 的256px帧同源，不新增外部素材/依赖），新增原生绘制 `BrandIcon`：标题栏最左24×24、侧栏品牌区44×44，按设备像素比从源图重采样，夜间金色/日间青铜描边；不拦截拖动或点击，不遮标题、主题入口或窗口按钮。冻结自检要求该资产存在。
- **窗口缩放与滚动：** 修复默认原生窗口无边框却不能拖边缩放、硬最小1080×700，以及部分页面内容宽于视口却把横向滚动条设为 AlwaysOff 导致裁字的问题。现在支持左右/上下/对角拖边与右下角手柄，默认1300×880、最小900×600、无固定最大；六页进入 AsNeeded 横/纵滚动容器，只有内容超出才显示明显、可拖、日夜主题一致的滚动条。
- **流式换行与表格高度：** 新增 `FlowLayout` 让每日精力参数/操作/奖励/旅馆、独立任务按钮与新增次数控件、抽卡标题/筛选页签、日志工具栏整项换行并增高；新增 `WrappingTable` 自动重算换行行高、提供长内容提示。统计卡副标题/标题/筛选说明正确换行，主题保存失败提示移到第二行不再挤压按钮。
- **有限数值下拉：** 新增 `gui/qt_value_dropdown.py` 的 `NumericDropdown`、`TimeSelect` 与读取规范化。原生13个有限控件均为点击展开的真实非可编辑下拉：每日轮数1–8、保留精力0–240、红藤/咖啡领奖次数0–10、旅馆房间1–12、轮数1–5、截图保留天数1–90；定时小时00–23与分钟00–59（完整1440个时刻）；独立红藤局数/领奖预算与咖啡营业次数/领奖预算各0–10。保留原完整选项范围、配置类型与边界钳制/非法回退；关闭时滚轮不误改、上下键+Enter/Escape、中英文/主题可用。预览毫秒等连续自由值仍是文本输入。

### 独立任务：红藤/咖啡次数与领奖预算

- **独立红藤：** 新增局数0–10、领奖预算0–10（默认各1），存 `independent.vine.runs/claims`，真实调用 `run_vine(..., claims=min(claims,runs), max_runs=runs, keep_playing=True)`；局数是完整对局数，预算为全部对局合计成功领奖上限。0局不调度/不操作；预算0仍打满但不领；预算/行程不足后不再领，领奖无法核验仍立即停。
- **独立咖啡：** 新增营业次数0–10、领奖预算0–10（默认各1），存 `independent.coffee.runs/claims`；`CoffeeRunner.run()` 真正循环多局，每局结算最多领1次，共用预算，失败即停并报告完成局数/杯数/领奖数。**1次=一局完整日常营业（约3–5分钟、可出60+单/杯），不是1杯。** 领奖预算不会随局数自动增加。
- **城中漫游：** 从独立任务原生页、HTML页及独立调度移除领奖入口与动作；直接请求单项 `reward.roaming` 也不再执行。**每日任务里的城中漫游完整保留**。没有 `runs` 字段的旧每日红藤/咖啡调用保持原语义，独立配置不改 `daily.*`。
- **离线验证：** `test_independent_controls_offline.py` 覆盖真实控件/持久化、0与上限、独立→runner参数、红藤领奖预算/行程不足/停止、咖啡假对象多局/失败/预算、旧每日兼容；运行后与有限数值下拉整合为 `NumericDropdown`（不再保留 QSpinBox）。未用真实游戏做多局验证，咖啡多局实机交互与红藤多局停止点需后续小次数实测。

### 整合验证

- 五个独立分支整合后重跑：图标8项、自动最高8组、响应式6项、数值下拉（含独立4个新增字段点击选择/保存/重启）、独立任务控制全部通过；既有 GUI 动作/中英文/原生与网页主题/桥接/runner/精力计划/事故回归/红藤等通过。
- 布局测试修正了对旧1080×700最小值的过期断言，并让离屏事件泵真正让出事件循环等待链式 LayoutRequest；产品在自然事件循环下（已按多语言、多尺寸复查）换行与滚动正常。真实Windows窗口拖边手感、125%/150%缩放与多屏仍需发布前/后实窗复核。
- 自动最高/独立多局/新下拉跨页交互均为离线假对象或离屏 QTest；没有消耗真实游戏精力或资源，没有执行新的抽卡刷新或上传个人历史。

### 每日刷取体力：「自动最高（60精力/轮）」

- **背景：** 原「按精力自动」已能从原生每日页选择，按所选领奖档实际 `cost`（30/60）计算且受「轮数」上限约束。本次保留旧固定/自动模式不变，新增第三模式「自动最高（60精力/轮）」。
- **口径：** 自动最高忽略「轮数」，按可用精力（先扣保留精力，读数超过 240 按 240）÷ 60 取最高轮次，240 精力最多 4 轮，余数保留。每规划一轮按 60 精力占用共享预算；实际领奖仍按所选 30/60 档扣精力，结算预期也是实际档位费用。因此 30 档 + 自动最高是保守规划：240 精力计划 4 轮、实际扣 120（不会多扣，也不会跑满旧自动的 8 轮）。固定条目仍先按实际成本预留，多个自动/自动最高条目按行序使用剩余预算；读不到精力时自动最高按 0 安全回退，运行中可用精力不足 60（哪怕够 30）即停。
- **界面与配置：** 原生每日页模式下拉新增可见项，选中后禁用「轮数」；表格/摘要中英说明、保存 `mode="auto60"`、重启恢复；可选 HTML 的 schema 与编辑器同步支持。旧固定/自动配置与行为兼容。
- **离线验证：** `tools/test_daily_round_auto_offline.py` 8 组覆盖纯边界/优先级/配置往返、Trainer 假 Live 循环、runner 报告含自然恢复/不足/未知/运行时守卫、原生 Qt 真实控件/英文、可选 HTML schema。合并后与响应式布局、统一数值下拉及独立任务控件共存回归通过；未实机消耗真实精力，未改用户真实任务计划。

## v1.2.0 — 2026-12-27

界面入口与体力结算校验修复版本。默认界面仍是纯 Qt Widgets 原生六页，不切换为 HTML/WebEngine；不新增游戏内自动化玩法，不改变任务顺序或配置格式。

### 默认原生界面：补回日间/夜间主题入口

- **根因：** v1.1.0 及更早的正式包默认是纯 Qt Widgets 原生界面，未启用 HTML 六页；白天/黑夜胶囊原本只由 `web/csp_theme.js` 在可选 HTML 页面动态注入，默认原生窗口没有任何调用 `ThemeController` 的可见入口。这不是按钮藏得深或图标太小，而是默认交付缺少入口。
- **常驻 + 设置页：** 自定义标题栏右侧新增常驻「外观主题：☀ 日间 / ☾ 夜间」，位于页面栈之外，所有原生页面和默认/最小窗口尺寸均可见可点；原生「设置」页顶部新增同名「外观主题」卡片，两处共用窗口唯一的 `ThemeController`，不新增配置键。
- **切换、保存与回滚：** 点击调用 `ThemeController.set_theme()`，成功后立即重绘全部原生控件、调色板/QSS 与标题栏，只保存 `ui.theme`（`dark` 夜间默认 / `light` 日间）；重复点击当前主题不重复写盘。保存失败沿用控制器回滚，两处按钮回到实际仍生效的主题，行内显示「保存失败，当前仍为夜间/日间」并记录警告日志，不假装已保存。
- **键盘与中英文：** 两处按钮可勾选、可读文字、独立焦点、可用 Tab/Shift+Tab 到达及空格切换，提供可访问名称与工具提示；中英文 i18n catalog 同步（`Appearance theme: ☀ Day / ☾ Night`）。可选 HTML 前端的共享 `cspTheme` 桥仍继续使用同一 `ui.theme`。
- **回归：** `tools/test_native_theme_entry_offline.py` 新增 10 项真实 `MainWindow` QWidget 树 / 离屏 QTest 回归：两主题及缺失/非法初始值、标题栏与设置页真实点击、只写 `ui.theme`、共享控制器/桥同步、重复与快速点击、两个方向保存失败回滚与恢复、英文标签/提示/可访问名称、全部原生页面默认/最小尺寸可见可点、Tab/空格、两主题按钮对比度。并跑原生/网页主题、桥接、背景、GUI 动作、i18n、布局等既有测试。

### 每日任务：结算消耗 OCR 不再误杀正确扣减

- **事故与根因：** 2026-12-27 17:40 一轮实际精力 59→29（正好扣 30）、计划 30、战斗与领奖均 1/1，结算 OCR 却读到 3。旧 `Trainer.claim_reward` 在 `Live.text()` 用 `" | "` 拼接的全文上跑单条正则，接受任意 1–3 位数为结算读数；`Trainer.run` 将 3 直接写入 `claimed_costs`，`runner` 因 3≠30 判 mismatch。原始帧当时未保存，不能倒推本次是 OCR 把 30 误识别为 3，还是把 `3`/`0` 拆成两个 token 被截成 3；两种机制均已覆盖。
- **解析与证据：** 新 `tasks/stamina_cost.py` 的 `parse_settlement_reading()` 从同一次 OCR 的文本、分数、文字框解析，支持全角数字/空白、单 token、相邻字框连续数字拆位（同一行、间距阈值内、最多三位数字续片）和纯文本回退；不相邻、不同行、混合数字不拼接，缺失/多值歧义/非法值如实返回。`Live` 缓存当次原始 OCR items 与帧；`Trainer.claim_reward` 记录结构化证据，并在每次领奖保存脱敏的 `shots/settle_cost_{ok|suspect}_*.png` 与同名 JSON（OCR 原文、分数、文字框、解析候选、可疑标记），失败不影响领奖。
- **交叉校验：** `Trainer.run` 区分合法档位（30/60）读数与异常/缺失读数，后者不再充当已确认消耗，而以该轮计划值为暂估并标 `trusted=false`。`reconcile_stamina_cost()` 同时核对逐轮预期、合计与实际精力差（沿用自然恢复容差 0–15）：异常 OCR `3` + 实测扣 30 判通过并按实测说明；异常读数自身与实际相符（如 OCR 20 且实扣 20）仍失败；合法 OCR 与计划合计冲突时仅在实测唯一吻合计划且与 OCR 不相容时按实测覆盖；真正的多扣、少扣、错档、多轮读数对调仍失败；完全缺失读数时不放宽容差。旧调用方式保持兼容。
- **离线验证：** 新增 `tools/test_stamina_cost_offline.py` 13 组通过：纯解析/歧义边界、交叉校验正反例、真实 `Trainer.claim_reward → Trainer.run → DailyRunner` 假 OCR/假帧端到端、多轮、取证脱敏与保存失败容错，以及 `Live` OCR 快照。`test_runner_offline.py`、`test_stamina_plan_offline.py`、`test_incident_20261227_offline.py` 等通过；`test_p0_offline.py` 的既有 1 项阶数默认标注失败在干净 `5b6ea94` 配同一工作区 `stage=auto` 配置可复现，与本次改动无关。
- **实机边界：** 本版不消耗真实游戏资源做结算探测；17:40 异常误读的复现与实机保存帧/OCR框分布、真实胜场扣减仍待游玩时继续观察。同日 17:32 的城中漫游切前台失败为独立未修问题，不在本版本宣称解决之列。实际验证范围见各 Release 说明。

### 文档与交付

- README、配置指导、新手教程、使用指南、故障排查统一说明：默认是纯 Qt 原生六页，HTML 仅由 `SP_WEB_UI`（旧别名 `CSP_WEB_UI`）显式启用；v1.2.0 原生主题入口位于标题栏右侧与设置页顶部，不再需要启用可选 HTML 才能切换。
## v1.1.0 — 2026-12-27

稳定性与资源占用修复版本。功能范围与 v1.0.0 相同，不新增游戏内自动化玩法；重点修复真实运行中“点每日任务后开很多页面、整机像卡死且报告误判失败”的事故。完整交付证据见维护记录 `reports/delivery-20261227-daily-freeze-fix.md`（不随公开包分发）。

- **OCR 线程有界：** `sc/vision.py` 的 RapidOCR/onnxruntime 会话默认 `intra_op_num_threads=2`、`inter_op_num_threads=1`，可用环境变量 `CSP_OCR_THREADS` 覆盖（钳制在 1..CPU 数）。旧版每个会话默认开满物理核；事故时助手单进程曾占约 9 个逻辑核，与游戏叠加把 16 线程 CPU 顶到 99.6%。
- **空闲与任务期不再重复抓屏/OCR：** 助手被遮挡、最小化或非激活时，状态轮询与预览不做无意义的抓屏；任务执行期间状态线程不再与任务抢 OCR/CPU；本地化 HUD 的额外 OCR 每次“查看会话”最多一次并缓存，预览增加单飞限频。
- **启动确认与回世界：** 启动流程只有在 OCR 确认真实世界 HUD 后才返回成功；runner 不再因为复检时一次识别未匹配就误报“启动失败”。`_ensure_world` 每次只抓一帧、只对明确识别出的非世界面板按 ESC（最多三次），未知/加载/过渡帧只等待复读，不再盲按 ESC 在世界与菜单间反复切换。任务结束记录 `cleanup_world`，报告的“收尾画面”显示是否回到世界。
- **前台与可见性：** 补全 `sc/w32.py` 的 64 位 Win32 原型；`set_foreground` 使用输入队列附加、激活并重试，返回值只取真实 `GetForegroundWindow` 结果。`Game.is_visible` 检验游戏窗口可见/非最小化，并允许游戏自有进程的子窗口/弹窗；其它进程遮挡仍拒绝输入。`Live` 初始化为焦点与可见性提供一次短暂重试，失败仍安全停止输入。
- **协助报告安全关闭：** `tasks/rewards.py` 同时识别旧「协助总览」与新实机「协助报告」。已在报告中时不再按 A 或点「一键协助」，只按 B 返回地产页并核对「协助完成，可领取奖励」是否消失；无法确认时如实报告未确认，不计为已领奖励，不反复点击。
- **启动器重启清理：** 仅显式 `_restart_launcher` 路径额外清理旧的 `SilverPalaceMonitorGlobal.exe`；正常启动不杀监控进程。实际新机正常启动仍可能看到启动器自己拉起的两个监控进程，它们 CPU 近零。
- **打包：** `ConvenientSilverPalace.spec` 的 vendor 白名单过滤源码测试产生的 `__pycache__` / `.pyc` / `.pyo`，避免把构建机缓存带进正式包。正式构建 556 文件，离线自检 60 OK / 0 FAIL，随包许可证校验通过。
- **离线回归：** 新增 `tools/test_incident_20261227_offline.py` 六组回归：受限 OCR 线程与单引擎；空闲/忙碌门控、一次缓存、预览单飞；世界恢复不盲按 ESC；启动确认防止误报；失败步骤后的收尾记录；协助报告不误操作与警告路径。
- **真实游戏回归（最终管理员版，2026-12-27 16:37–16:42）：** 从游戏关闭状态由正式 exe 启动，16:38:05 点启动器开始游戏，16:39:31 确认进入世界；16:42:30 每日任务报告完成，用时 280.3 秒，总结果通过，收尾确认回到世界。启动游戏 `ok`、地产收益 `ok`；刷取体力因当前精力 49 不足一轮 60 按规则 `skip`，城中漫游因没有可领奖励 `skip`。未装新驱动、未改游戏文件。本次没有实际执行战斗、红藤、咖啡或旅馆，也没有确认协助报告结算；这些分支只有离线或既有历史验证，不因本版本升级而宣称全部重新实机通过。
- **资源实测：** 回归助手任务期间平均约 1.19 个逻辑核（进入世界后的任务段约 1.34 核），采样峰值约 2.11 核；任务完成后静置 15 秒平均约 0.010 核，旧版同场景空闲约 2.31 核。游戏自身渲染空闲约 4.8 核，助手不再把系统算力耗尽。

## v1.0.0 — 2026-12-27

首个 `v1.0.0` 正式版本取代此前的 `v0.1 Beta` / `v0.2 Beta 开发中` 标签。功能范围与已知边界见根目录 [README](../README.md)，首次使用先读[零基础新手教程](GETTING_STARTED.md)。

- **界面与主题**：六页本地 HTML（概览、每日任务、抽卡记录、独立任务、日志、设置）与 Qt 原生外框/侧栏统一明暗主题；修复原生标题栏主题回写、页面切换、概览重载和旧版本页面与配置主题不同步的问题；补充中英文界面、背景与可读性回归。
- **核心任务**：在原有单副本刷取体力、红藤、咖啡、送礼、地产、城中漫游和希尔伯特旅馆基础上，加入多副本精力计划、红藤六角色及各自策略、希尔伯特多层级排程/自动组队/周积分上限。各项实机覆盖范围不同，特别是多副本自动次数、新角色对局、新协战键尚未完整实机，详见 README 功能表。
- **安装包**：发布包为完整离线的 Windows x64 one-folder，内置 Python/Qt/OCR 运行时，不含本机配置、抽卡存档、日志、截图或研究资料。移除未使用的 Qt 模块、QML、部分翻译/调试资源和第三方安装器/测试资料；最终名称与体积以 GitHub Release 附件为准。发布 exe 保持管理员清单以匹配游戏权限。
- **文档**：重写 README 为「下载 → 三步开始 → 功能状态 → 已知限制 → 数据与声明」，新增[零基础新手教程](GETTING_STARTED.md)、[配置指导](CONFIGURATION.md)、[发布部署说明](RELEASE_DEPLOYMENT.md)与界面截图。旧研究日志保留为历史记录，若与 README／教程冲突，以当前版本说明为准。
- **发布材料**：随包附带按最终构建重新盘点的[第三方许可与声明](../THIRD_PARTY_NOTICES.md)、[数据来源与致谢](CREDITS.md)、许可原文及校验清单；它们不是法律意见，也不代表已完成权利清零。
- **验证**：离线集成回归、最终候选隔离自检、真实打包窗口的黑白主题/六页渲染与 30 分钟长稳结果见本次 GitHub Release 说明及仓库测试记录。真实游戏消费性流程、管理员交互式 UAC 环境、Windows 10/多 DPI/多屏等未因打包回归而自动覆盖。
- **已知限制**：采集路线仍未新增成功拾取；当前完整流程需要前台真实键鼠并会接管电脑；未实现可靠全后台。不要在其他窗口输入时运行任务，不要在有价值的账号上使用。

## 未发布 — 2026-12-26：抽卡记录页时间筛选改为「近 180 天 / 至今」并核对页签联动

- 抽卡记录页时间下拉只保留 `近 180 天`（默认）与 `至今`；`至今` 不设时间下限，包含本地存档里截至现在的全部抽卡记录，`近 180 天` 继续按当前时间往前 180 天过滤。只影响页面显示/统计，不删除存档，也不影响 JSON/CSV 导出与导入。
- 所有随范围变化的文案同步更新：统计卡副标题在至今时显示「存档共 N 条 · 至今（全部历史）」；无记录提示按全部/具体池与两种时间范围分别措辞；无金色、无四/五星占位标明「当前范围内」；页脚改为说明两项时间与完整历史垫抽。
- 各卡池当前垫抽（统计卡与出金段头）改回按该池完整历史计算，不再随时间窗缩小；表内「距上次五星」仍由完整历史 `enrich()` 得出。全部卡池时明细表标题为「全部记录（按卡池分区）」，具体卡池时标题为 `「卡池名」记录`（例如 `「限时剧目」记录`），避免切页后标题仍写「全部记录」造成误读。
- 联动核对：在 e36be84 的离屏 Qt 基线实测点击全部 5 个页签与时间下拉，明细表/统计即时变化，源码当前已联动；观察到页面不更新应首先排查仍在运行的旧进程或旧打包版本（需重启/重新打包），本轮未重启用户进程、未覆盖 `dist/`。
- 测试：`tools/test_gui_actions_offline.py` 扩展抽卡时间/页签/空状态/中英文文案/导入导出回归；相关离线测试与 i18n 结果见 `docs/DEVELOPMENT.md`。

## 未发布 — 2026-12-26：采集物机制研究、实机复测与新发现（0 拾取；地图 OCR/延迟提示修复）

- **实机（游戏 1.0.1.21 当天记录，14:19–16:25，`elev_run`+实机锁）**：没有新增拾取，0 个成功。`tools/job_gather_park.py` 在丰草区滨河公园步行到未试过的 GM0313/0314/0315（3.2/2.4/3.2/2.2/3.0 地图单位）按 F，均无 toast；`job_gather_sweep*` 在 GM0312 旁原地 30 个朝向环扫 F 无 toast；`job_gather_nav0516.py` 用新鼠标航向闭环从 TP0501 走到福荣区 CN0516 旁 (2651.15,3777.69)，距节点 1.4 单位，随后 F/俯视/30 朝向环扫仍 0；在暖金色店招光斑上按 F 并长按左键约 3.2s 也无数量 toast。没有把任何探针写入 `routes/`，内置预设与默认流程不变。
- **研究更新（B 站教程/评论，详见 `docs/RESEARCH_GATHER.md` 第 0.7 节与 `F:\bsp\coordination\GATHER_LIVE_REPORT.md`）**：小罐螺主要吸附在楼房墙壁/栏杆、少数地面，实物很大且发金色光，夜间更易辨认；**长按鼠标左键可远程采集**，采集有**数秒延迟**才弹完成；图鉴的采集区域按整栋建筑计，2D 同坐标不代表同层，很多在楼上。可回收白砂在烟囱/屋顶，需飞马或高低差起飞；电激核心有地面故障电网解谜也有楼顶个例；Gucia 俯视图可见 GM 点落在树冠上。
- **`tasks/teleport.py`**：新增 `map_page_visible(text)`；部分城区/帧 OCR 只读到 `63/240+` / `及时报亭` 而漏读「探索度」，旧版误报地图打不开。`open_map`/菜单双击等待/`_ensure_city_map` 改用 OCR 指纹（只认城市进度 `/240`，不会把菜单 `215/4575` 当地图）；实机修复 TP0501、TP0301 传送/定位。
- **`tasks/gather.py`**：新增严格获得行 `has_pickup_quantity_toast`（物品名后紧跟 `xN/×N`，容忍空格/大小写/栅槲误读），宽松函数保留；`_pickup` 按 F 后轮询 2s→**6s**（`pickup_toast_polls` 可调），覆盖小罐螺数秒延迟，避免把已触发但提示晚到误判失败。
- **离线**：`tools/test_gather_offline.py` 增严格提示正反例、地图 OCR 指纹正反例、模拟延迟 2.5s 的 `_pickup` 用例；统筹在全新隔离副本（不含本地 `config.json`）复跑 `test_gather_offline.py`、`test_routes_offline.py`、`test_p0_offline.py` 三项均 exit 0（gather 的复用副本当时 `test_p0_offline.py` 曾报两项与本改动无关的既有失败，位于默认流程/阶数标注断言，未复现）。新增实机探针在 `tools/`（gitignore）：`job_gather_state/look/camcal/sweep/sweep2/snail0516/nav0516/snailaim/trygrab/park/parkreturn/parkresume/tidy2.py`，其中 `job_gather_nav0516.py` 是首个经实机验证的纯鼠标航向闭环远距到达样例，但未集成进任务模块、不宣称可自动拾取。新测试若提交需跟踪 `tools/test_gather_offline.py`。

## 未发布 — 2026-12-26：历练多副本精力计划与按精力自动次数（v0.2 Beta 开发中）

- **多副本计划**：`daily.stamina_plan` 支持有序条目列表（跨分类），每条含分类/副本/阶数/领奖档 30 或 60/次数规则（`fixed` 固定次数或 `auto` 按当前精力自动，`runs` 在 auto 下是上限 1–8）/启用状态；顶层含 `reserve` 保留精力、`on_short` 与 `on_fail`（`stop` 停止整个计划 / `skip` 跳过该条目）。旧 `daily.stamina` 在 `config.load()` 自动迁移为一条固定计划；第 1 条始终镜像回旧字段，旧配置/旧脚本兼容。
- **预算规则**：固定条目先按顺序占预算（整条够才排），自动条目只花满足固定条目后的剩余额度、按顺序 `min(上限, 可用 // 单轮消耗)`，余数保留；可用 = `min(读数, 240) - 保留`（溢出按 240 计，保守）；读不到精力时自动条目按 0 次（安全回退），固定条目沿用旧守卫。执行中每轮复查，不足即停；战斗未 `finished`、回不到世界或领奖失败按失败处理，默认停止整个计划，不再继续白耗。
- **GUI**：每日页「刷取体力」保留原 分类/副本/阶数/轮数/领奖 控件并新增「固定次数 / 按精力自动」、条目表（#/分类/副本/阶数/领奖/次数/预计消耗）、「＋添加条目 / 删除选中 / 上移 / 下移」、「保留精力」、「精力不足时 / 条目失败时」下拉和计划摘要；第 1 条镜像旧字段，重启后恢复；全部新词条已补中英文。
- **runner**：预期/实际按计划给出；计划 0 轮记 `skip`，被 skip 的条目记 `warn`（详情列原因），计划停止或次数/结算消耗不符记 `mismatch`；`auto.stamina` 仍作为每日流程的一个步骤，单项「刷取体力一次」执行整份计划。
- **参考**：BetterGI 自动秘境（刷到体力用尽 + 可选次数上限 + OCR 精度不足建议保留 20+ 体力）、March7thAssistant `power_plan`（有序副本计划/剩余次数/保留/继续默认副本）、StarRailAssistant（自由选关卡/次数/顺序）。引用与借鉴/未借鉴点见 `docs/RESEARCH_STAMINA.md`。
- **离线验证**：新增 `tools/test_stamina_plan_offline.py` 全过；隔离副本下 `test_p0_offline.py`、`test_runner_offline.py`、`test_gui_actions_offline.py`、`test_gui_i18n_offline.py`、`test_i18n_offline.py`、`test_gui_responsive_offline.py` 通过。**未做实机验证、未消耗真实精力**：多副本切换、F2 精力读取、自动次数选阶/领奖、跨条目衔接需在实机锁下由统筹确认后执行。

## 未发布 — 2026-12-26：希尔伯特旅馆三层级多选、自动组队与流派策略（v0.2 Beta 开发中）

- 层级选择从单选下拉改为 **摩登时代 / 窃语与秘辛 / 辉煌岁月** 三个复选框 + 「全选」；新增「难度：自动（最高可用）」「周积分满 3000 即停」「协战自动奇袭（2/3/4）」。配置 `hotel_cfg` 新增 `tiers`、`cap_stop`、`team_mode`、`support_skills`，保留旧 `tier` 兼容。
- 多层级行为：按期望周功绩排序（当前账号自动难度为 摩登 II → 辉煌 II → 窃语 I），每层固定打满 12 间，`runs` 轮；每次结算后读 F2，周积分 ≥3000 立即停止。开局已满 3000 默认跳过，取消「即停」仍可拿首通/启示。单层保持原 rooms/runs。
- 新 `tasks/hotel_strategy.py`（纯函数）：层级排程、周功绩表、按账号图鉴自动组队（主控 厄什栗/侦探…，2/3/4 号位优先级 馨西亚二世 → 考狄莱 → 尔阁，法索补位）、主控流派选卡评分（灰姑娘高频/侦探技能/汀思黎破韧）、协战奇袭键位计划、角色名白名单/别名/绝技名解析。当前账号图鉴一屏 16 人（含考狄莱；游戏池 19 人），自动择优得到 厄什栗 + 馨西亚二世 + 考狄莱 + 尔阁。
- `tasks/hotel.py`：图鉴 4×4 当前页按名字扫描（白名单 + 两次一致才接受 + 绝技名兜底；16/16 实机识别）；清空当前队伍后按 1/2/3/4 落位（垃圾桶 1455,651）；**`run_hotel` 的 auto 与 manual 两条路径都会真正调用 `configure_team` 落位，配置不确认时记 `team_not_configured` 并放弃登记入住（修复只算不配的缺陷）**；难度选择会识别「后解锁」红字并在锁定时回退；每层记录 tier/difficulty/team；周上限即停；`cap_stop` 跳过路径。**12-26 实机发现 1.0.1.21 的摩登 III 底部按钮为「自选奖励」（需先选两种启示），新增门禁：自动难度跳过需自选启示的档位（摩登 III→II）；手动指定则停止并报 `difficulty_unavailable`，不静默降级。** `open_hotel` 的 F2 从 50ms 轻点改为按住 0.3s（实机 02:08 轻点被卡顿漏掉）。`tasks/autofight.py` 的简化战斗新增可选 `support_keys`：按 2/3/4 位循环协战奇袭，小怪先聚怪、BOSS 先破韧再增伤（未实机验证）。
- 入口：GUI、runner 预期/实际、CLI `main.py hotel all` / `hotel 1,3 --difficulty 0`；i18n 中英词条。
- 离线验证：`tools/test_hotel_offline.py`（排程/组队/选卡/奇袭键位/锁档回退/自选奖励门禁/上限跳过/`run_hotel` auto 与 manual 都调用 `configure_team` 且失败返回 `team_not_configured`）、`tools/test_gui_actions_offline.py`、`tools/test_runner_offline.py`、`tools/test_gui_i18n_offline.py` 通过。`tools/test_p0_offline.py` 的旅馆控件断言已更新；该文件另有 2 项与本改动无关的既存失败（日常副本/阶数文案，来自并行改动）。
- 实机验证（`tools/elev_run.py` + `tools/job_hotel_modes_check.py`，02:14–02:36，日志 `logs/elev_job_hotel_modes_check.log`、`shots/hotel_modes_lobby.png`/`hotel_modes_tier*_diff*.png`/`hotel_modes_team_after.png`）：进入大厅读到周积分 **3000/3000**；锁档红字正常；加门禁后自动难度为 **摩登 II / 窃语 I / 辉煌 II**；三选一排程输出正确，因满上限走 `cap_stop` 跳过（未进入任何一局，未消耗）。图鉴扫描与自动组队：02:15 第一版两屏扫描出现 4 个错名且队伍错位；改为白名单 + 单屏 + 清队落位后，02:33–02:35 复测 **16/16 识别，自动选出 厄什栗 + 馨西亚二世 + 考狄莱 + 尔阁 并成功落位**（未点登记入住；游戏内保存阵容因此更新）。
- 实机验证（`tools/job_hotel_run_team_check.py`，02:43–02:45，日志 `logs/elev_job_hotel_run_team_check.log`、`shots/hotel_run_team_before_checkin.png`）：直接跑 `run_hotel(tiers=[1], difficulty=0, cap_stop=False, team_mode="auto")`，在 `_click_exact("登记入住")` 前用异常拦截。结果为 `run_hotel` 内自动扫描 16/16、选出并**实际经 `configure_team` 落位 厄什栗+馨西亚二世+考狄莱+尔阁**，到「登记入住」按钮被拦截，未登记、未消耗；测试后回到大世界。另可见图鉴顺序两次实机不同（按名字扫描仍正确）。协战按键与真实战斗全流程未跑，已与统筹约定全流程前先对齐。
- 研究记录与来源：`docs/RESEARCH_HOTEL.md` 文首 2026-12-26 节；外部参考 B 站「靡弦」旅馆攻略、Hako 英文攻略、GameRant、18183。

## 未发布 — 2026-12-26：红藤秘弈角色切换与按角色策略（v0.2 Beta 开发中）

- `tasks/vine.py` 新增 6 角色表 `ROLE_ORDER` / `ROLE_INFO`（红蔷薇 / 阿芙 / 劳伦 / 边沁 / 尔阁 / 库拉蒂）及按角色策略：
  - 大厅用左侧被动说明 OCR 识别当前角色（ROI 按 1280×720 `[85,200,315,185]` 换算到 1538×870），`switch_role()` 点右箭头（`>E`，OCR 定位优先、基准坐标兜底）循环切到目标角色并复核；未知角色、未解锁或读不清返回 `ok=False` 并停止，不盲点「挑战」。
  - 阿芙：6 个知情者槽、每回合 3 次出牌（次数仍从牌桌 OCR 读取），购买权重偏向单次高倍/同谋类；劳伦：不买依赖人物牌的知情者（首秀 / 上流阶层 / 安可），偏向对子、数字、花色；边沁：只剩最后 1 次弃牌且估分达到配额 85% 时改为出牌（保留弃牌换线索），拉高节俭、压低最后一战/穷途；尔阁：4 槽、`min_buy=60` 只留强牌，支持 10 张重叠手牌（按白卡水平范围动态算槽位、只裁可见条）；库拉蒂：只买月/羽毛向知情者，不买雪/蔷花色。
  - 新接口：`plan_shop_actions(..., role=, max_informants=)`、`choose_action(..., clue_saver=)`、`VineAuto(role=)`、`run_vine(..., role=)`；`role_from_passive()` / `role_from_text()` / `VineAuto.lobby_role()` / `is_lobby()` / `switch_role()`。
- 入口：GUI 每日任务「红藤秘弈」行新增「角色」下拉（保存 `daily.vine.role`）；runner 传入角色并显示在预期/实际；CLI `main.py vine --role 尔阁`；`config.json` 默认 `红蔷薇`；中英词条已补。
- 离线验证：`tools/test_vine_offline.py` 新增角色被动识别、各角色商店过滤、边沁省弃牌、尔阁 10 张槽位（合成白卡帧）、大厅箭头切换状态机（切换/已到位/锁定/OCR 定位箭头）、未知角色拒绝；`tools/test_gui_actions_offline.py` 补角色下拉保存与重建；`tools/test_gui_i18n_offline.py`、`tools/test_runner_offline.py` 通过（`tools/test_i18n_offline.py` 仍有 2 个与本次无关的既缺词条：gacha 的 `5★ {g} · 4★ {p}` 与 `tasks/gather_route.py` 的「本步重标定失败」）。
- 实机（2026-12-26 02:17–02:20，游戏 1.0.1.21，`tools/elev_run.py` + 实机锁）：`tools/job_vine_roles_lobby.py` 进大厅时当前角色**红蔷薇**（已通关 5/8）；右箭头循环识别 6 个角色全部已解锁（红蔷薇 / 阿芙 / 劳伦 / 边沁 / 尔阁 / 库拉蒂）；`switch_role("阿芙")` 1 次点击成功、`switch_role("红蔷薇")` 5 次点击切回成功；`exit_to_world()` 返回 True，回大世界且原角色恢复。日志 `logs/elev_job_vine_roles_lobby.log`，截图 `shots/vine_role_lobby_00.png`、`shots/vine_role_switched_alf.png`、`shots/vine_role_final.png`。仅大厅验证，未进对局；02:00 左右游戏曾因网络波动（错误码 80）不响应输入，统筹 02:13 重启后恢复。**尔阁 10 张手牌几何与各角色对局策略仍待实机复核。**

## 未发布 — 2026-12-26 凌晨：抽卡页按卡池分区、补高高星素材（v0.2 Beta 开发中）

- 卡池筛选改为 5 个页签：`全部卡池 / 限时剧目 / 限时独白 / 固定剧目 / 固定独白`。全部卡池时，出金记录、高星记录、明细表都按有记录的卡池分段，不再把不同池的记录混成一张流水表；单池页签只显示该池。
- 出金图按卡池分段，每行标出该次出金的日期与时间；每池有独立平均线，段头显示条数、5★ / 4★ 数、平均出金、当前垫抽。不再把所有池放进同一张出金图。
- 去掉「类型（角色/动机）」筛选与明细表的类型列（数据文件仍保留 `type` 字段，导出原样保留）。时间范围改为 `近 7 / 30 / 180 天`，默认 `近 180 天`；只影响页面显示与统计，不删除更早的存档。
- 全部卡池时「当前垫抽」不再显示跨池相加的数，改为「分池」并指向下方各池垫抽；单池页签仍显示该池数值。
- 补全高星图片：`劳伦` 归到已有的 `劳伦警长` 立绘；`骑士精神之谜`、`青春期之谜` 使用官方 B 站《隐藏的书页》封面（`BV1qKxe64EpK`、`BV1rByhzXEZm`）裁成 128px 缩略图。当前 251 条存档中的 18 个四/五星名称都能找到本地图片；`tools/prepare_gacha_icons.py` 已同步改为按配置生成。
- 验证：`tools/test_gacha.py`、`tools/test_gacha_icons.py`、`tools/test_gui_actions_offline.py`、`tools/test_gui_i18n_offline.py` 全过；1600×1050 离屏截图检查了全部卡池与单池界面。未操作游戏、未消耗抽卡资源，正式抽卡存档未改动；运行中的 CSP 仍需重启后加载新界面。

## 未发布 — 2026-12-26 凌晨：破幕记录新增识别（v0.2 Beta 开发中）

- 抽卡记录页「刷新记录」读取完四个卡池后，会与刷新前的本地存档对比，识别相对旧档新增的记录；原有读取、合并、统计流程保持兼容。`tasks/gacha.py` 新增 `merge_records_ex()`、`group_new_pulls()`、`recognize_new_pulls()`、`scan_gacha()`；`merge_records()` / `run_gacha()` 仍返回原来的 2 元组。
- 单抽/十连按「同一卡池、同一秒」的条数推断：1 条=单抽、10 条=十连，其他条数=未识别（不硬判）。首次建立空存档时只入库、不推断，避免把历史记录误报为本次抽取。输出组数、条数、单抽/十连/未识别组数及逐条类型/名称/颜色推断；**破幕记录不含「是否首次获得」**，且查询约 1 小时延迟。
- GUI 抽卡页顶部显示本次新增汇总，日志列出明细；旧每日流程 `tasks/daily.py::collect_gacha` 同步接入（新 GUI 每日任务计划当前不包含抽卡步骤）。中文/英文词条已补。`GachaScraper.next_page()` 增加一次翻页重试。
- 实机只读验证（2026-12-26 00:57–00:59，使用临时存档副本，正式 `data/gacha_history.json` MD5 前后一致）：旧档 **196** 条，本次 OCR **247** 行，相对旧档新增 **55** 条；识别为 **46 组（单抽 45、十连 1、未识别 0）**。真实十连为 `2026-12-25 00:39:32 · 固定剧目`，10 条为：守护之谜、宝匣之谜、断尾之谜、炮声之谜×2、狂速之谜、重金之谜、馥郁之谜、咯队长、汀思黎。验证时限时独白停在第 6/7 页，重试后仍未翻过第 7 页（未进一步定位是否为页码 OCR 或末页边界）；新增识别读取到的部分不受影响。
- 离线测试：`tools/test_gacha.py`、`tools/test_gui_actions_offline.py`、`tools/test_gui_i18n_offline.py` 通过；隔离配置的 `tools/test_p0_offline.py` 全过。结果见 `logs/gacha_new_verify_result.json`。

## 未发布 — 2026-12-26 凌晨：等待改轮询，缩短点击后的等待（v0.2 Beta 开发中）

- `tasks/training.py`：`wait_until` 的轮询间隔 0.8s → 0.25s；点卡片、选分类、选阶位等位置去掉「先睡固定秒数再 OCR」；待办事项页改用「一直 OCR 等到页签/分类出现就点」的 `_click_text_until`，少一轮整页 OCR；领奖的几处 0.7–1.5s 固定等待缩短。正式 `run()` 不再在每场战斗后调用 4 连拍 `settle_observe`（约 10s 的纯诊断等待；手动测试脚本仍可调用）。
- `tasks/autofight.py`：新增 `target_defeated()` 和 `run(..., finish_on_done=True)` / `run_simple(..., finish_on_done=True)`。历练 HUD 出现「击败所有敌人 n/n」且倒计时消失时直接返回 `finished`，不等通用的 12s 无战斗特征空窗；默认仍为 False，旅馆仍保留 12s 的 boss 入场/转场保护。`Trainer.fight()` 对历练启用。
- `tasks/daily.py`：新增 `wait_text_any()`，把商店/城中漫游/城中大事/十四日推演等页面加载的 2–3s 固定 `sleep` 改为「看到页面标记就继续，超时兜底」；各领取循环和侦探行令/抽卡页的等待也缩短。邮件页因缺少稳定的中英文通用标题词，保留原有保守等待，没有为了快而抢跑。
- 实机无消耗计时（2026-12-26 00:02–00:05，只走到动机分析选阶面板后 ESC，未点领取、未进战斗）：第一版 37.41s，合并「等页签并点字」后 **33.98s**；其中待办事项/选分类段 **11.72→8.99s**。本轮终点是选阶面板（64/240，未消耗精力），不能与此前 42.41s 的「进到战斗 HUD」整段直接相减（此前同起点到选阶面板约 35s）。
- 离线：`tools/test_p0_offline.py`（隔离配置）全过，新增 `[4e]` 页面轮询用例、`[4c2]` 2 轮循环与「精力 37<60 不进场」保护用例；`tools/test_fightdsl.py` 全过，新增目标满即结束的断言。
- 实机完整 1 轮（00:15:35–00:17:14，动机分析·auto，x30，消耗 30 精力）：结果 `['finished', 'claim:claimed']`，总 **99.1s**。首轮 `enter_battle` 32.61s、战斗 28.69s（10/10 时「击败目标已满 10/10 → 结束战斗」直接返回，未等 12s 空窗）、回世界 4.11s（未调用 4 连拍 `settle_observe`）、领奖重进 30.99s、`claim_reward` 8.53s；领奖前面板 66 精力，`claimed_costs=[30]`，最终回到世界。结果：`logs/train_full_verify_result.json`。
- 每日免费步骤实机复跑（00:21–00:23，旧版 `run_daily` 的 mail/signin/fourteen/store/detective，未送礼、未动体力奖励）：无异常，总 **158s**；邮件 43.8s、签到 26.1s（含回退到十四日）、十四日 17.4s（因 signin 与 fourteen 同时勾选又跑了一遍）、商店 14.5s、侦探行令 56.4s；精力读数 36→37（自然恢复，未消耗），最终回世界。结果：`logs/daily_free_verify_result.json`。
- 当前配置的「每日任务」新计划是启动 + 自动日常（2 轮×60=**120 精力**），当前只有 **37 精力**，所以该计划和多轮历练都跑不了；用 x30 测 2 轮也需要 60。等精力足够或明确授权用恢复道具后再测。Gift/城中漫游奖励按当前配置未执行。
- 尚未实机复核：当前配置的「每日任务」新计划（120 精力）与多轮历练。当前正在运行的 CSP GUI 仍是旧进程，需要重启后才会加载这些改动。

## 未发布 — 2026-12-25 深夜：历练改走 W 小步，战后重新传送领奖（v0.2 Beta 开发中）

- `tasks/training.py` 的历练接近改为「快速移动落地后用小步 W（0.2 秒）+ 每步 OCR」：看到「开启历练/领取奖励」提示就停并按 F，最多 8 小步；只有这条失败才回退旧的沙漏模板/转视角接近。开局不再先用模板对齐沙漏。
- 战后不再在原地点按 F/S/W 转圈找沙漏；改为直接重走 `待办事项 → 历练 → 同一副本 → 前往 → 快速移动`，再用同一套 W 小步 + F 打开领奖面板（开战与领奖是同一个沙漏交互点）。旧的 `claim_after_battle` 原地寻奖路径移除；`claim_reward` 返回 False 时不再误报 `claimed`，改为返回 `claim_failed` 交给流程记失败。
- 实机 2026-12-25：22:45 在动机分析落地后 W 1 次即出现「开启历练」；23:02–23:05 完整打了一轮（动机分析·auto，10/10），回世界后沿同一传送链只用 W 1 次就出现「领取奖励」并打开领奖面板（114/240）。开局 `enter_battle` 44.85 秒、战斗 75.57 秒、战后到领奖面板 42.9 秒；本轮只验证到领奖面板，未点领取，奖励留在待领。
- 离线：`tools/test_p0_offline.py` 新增/更新 [4b] W 小步主路径与模板兜底、[4c] 战后走菜单重进领奖的用例；训练/寻路相关检查通过。

## 未发布 — 2026-12-25 上午：红藤小丑牌式策略通关、采集定位研究（v0.2 Beta 开发中）

### 红藤秘弈：知情者计分与商店购买

- `tasks/vine.py` 增加小丑牌式计分（牌型筹码 × 可信度）：计分牌点数 + 33 种可确定性计分的知情者（按牌面/花色/奇偶/人物牌、牌型包含关系、不计分牌数、剩余弃牌、牌型等级、永久成长、终倍率等），并支持 `双射之冠`/`节律之冠` 的跨出牌成长。
- 商店由“只买拉格升级”改为：**优先买知情者**（5 槽）、再买非散证的牌型升级（同族 focus 优先，但成对/双发/三方/连环/三二互证/族中秘闻升级也可买）；记录等级和已持有知情者；不再无脑买散证。商品解析扩展到标题/描述/价格。
- 修复商店知情者描述含「剩余弃牌次数」被误判为手牌页的问题（新增 `is_hand_buttons`）；纯函数 `plan_shop_actions` 便于离线测试。购买后线索计数滚动动画会被单次 OCR 误读，改为等动画结束并连续两次读到同一扣款值才认定（已在 11:38 起的完整对局中复核，多次购买扣款均正确）。
- **实机**：2026-12-25 09:13–09:29 一局第 8 回合清场，结算「竞秘成功 | 6/6 | 30000 | 消耗 30」，领取后空闲行程 **266→236**。前半段停在商店（`hand_fail` 误判，非失败），09:25 从商店续跑；详情见 `docs/RESEARCH_VINE.md` 第 0.1 节与 `logs/elev_job_vine_informant_test.log`、`logs/elev_job_vine_continue.log`。
- **连续长跑模式**：`run_vine(..., keep_playing=True)`（默认 `False`，原每日任务行为不变）。领奖预算内且空闲足够时正常领奖，之后继续「重新挑战」但不再点领奖、不扣行程；重新挑战后会核对已离开结算页（有确认弹窗则确认），领奖已点击但未确认或仍卡结算页时停止并留影。新增 `is_result_page()`、`is_shop_screen()` 和离线状态机测试（预算/不领继续/确认弹窗/卡住/未确认停手/商店回归）。
- **新商店卡死修复**：第 4 局在 12:24:22 进入商店后 12 分钟无日志、反复点空白。根因是商店商品「混沌召唤」描述中的“回合开始时”被 `play()` 的 `if "回合开始" in t` 过场分支命中，且该分支早于商店处理。现在 `is_shop_screen(t)`（`下一回合`/`桌边服务`）会在手牌和回合过场判断中排除商店；新增带假页面的 `play()` 回归测试，验证会调用 `do_shop` 并点「下一回合」而不会点空白。
- **红藤终局提示卡死修复**：第 5 局 12/12 通关后的「结算 / 红藤尽头」画面带「竞秘成功/胜利奖励/剩余出牌」，旧逻辑先落入普通回合结算分支反复点空白，且旧终局点击代码把 `L.texts()` 的分数位当坐标（`h[1] > 650` 恒假）。现在先识别「红藤尽头」，从 box 计算「结算」中心并点击，找不到按钮则留影停止不空转；新增假画面回归验证只点结算按钮、不点空白。
- **内幕交换教学页误判商店修复**：第 6 局开局弹出「红藤秘弈-内幕交换」教学页，正文提到“桌边服务”被旧 `is_shop_screen` 判成商店，循环“读不到秘密线索 / 下一回合”。现在商店要求「下一回合」或「桌边服务+购买」；在 `play()` 早段识别带「确定」的红藤教学/机制提示页并点击，旧的后置教学分支删除；新增假教学页回归，验证不会调用 `do_shop` 且只点「确定」。
- **实机长跑（进行中）**：2026-12-25 11:38 从大世界启动，截至 14:03 已完成 **9 局：8 胜 1 负**（前 6 局通关；第 7 局失败；第 8/9 局 12 回合通关）。前 4 局各 8/8、40,000、消耗 40（10 回合）；第 5 局 12 回合、15/15、75,000、消耗 75；第 6 局 12 回合、2/15、10,000、消耗 10（当时空闲 11，游戏按可负担件数给 2 件）。累计 6 次领奖、已扣空闲 245、结算预览 260,000；第 7/8/9 局空闲不足时结算页读不到消耗值（`no_cost`），均**不点领取**，仍自动「重新挑战」开始下一局，确认了“只打不领继续”路径。当前空闲 2，第 10 局进行中。三次卡死均通过现场续跑恢复；日志：`logs/elev_job_vine_loop.log`、`elev_job_vine_resume.log`、`elev_job_vine_resume2.log`、`elev_job_vine_resume3.log`；详情见 `docs/RESEARCH_VINE.md` §0.2。
- 仍未实现：火漆印记/卡牌版本计分、商店刷新、从界面重读已持有知情者（续跑需人工恢复）、10 张手牌/6 槽角色、角色/难度选择。

### 世界采集：小地图定位与视频反查

- 研究了 BetterGI 的 `AutoPathing`/`AutoTrackPath` 实现：路线是“人工/工具录制”的路径点，每个点带 `x,y`、移动方式（步行/奔跑/冲刺/攀爬/飞行/跳跃）与动作（拾取/战斗等）；运行时高频用**小地图定位**、失败或位置跳跃过大时回退大地图，而不是在 2D 地图上自动 A* 生成路线。
- CSP 新增（默认关闭、可选用）：
  - `GatherCollector._locate_fast()`：小地图 SIFT 局部定位，识别点相对 hint 跳动 >120 单位就拒绝并回退开地图；
  - `RouteRunner(fast=..., recalibrate=...)`：每步重新标定相机相对的 W 方向（实机相机自动跟随会导致数秒/多步后 W 方向变化，旧单次标定的长路线会走反）；`run_routes` 透传两个开关。
- 用 B 站视频帧做地图反查：`whitesand_spot.mp4` 的 7.8s/13.2s 地图可直接与 Gucia 底图 SIFT 对齐，玩家约 (2236,4377)，上传者圆圈标出的屋顶白砂簇为 RW0103/0104/0105；`snail_spawn.mp4` 73.6s/88s 的小地图 SIFT 反算玩家约 (3585,3705)，最近 Gucia 小罐螺节点仍在 ~600 单位外。
- 按视频坐标实机从 TP0401 走到 (约 3633,3717)（`shots/snail2_target_scene.png`、`snail2_scene_left/right.png`），画面与视频中的临河区街道、蓝紫花坛和台阶相符，但按 F 无拾取提示；没有把这条路线写成预设。同一天上午的多段实机日志显示 W 标定方向持续变化，是此前多步路线反向/偏移的直接原因。
- 实机 09:32–09:44 用新导航走桥前区树篱侧 5 个 GM 节点（GM0207/0210/0209/0206/0204）：**7/7 路径点到达、0/5 拾取**（2–5 地图单位内按 F 均无新提示，764 秒）；这些点此前未见本账号采过，更像树篱/树冠上层或不可交互高度。仍未保存新路线，城中漫游「获取 3 个采集物」08:30 仍为 0/3。
- 视频评论确认采集物颜色：**金色=小罐螺、紫色=短效电激核心、绿色=可回收白砂、蓝色=金枝槲寄生**；88s 帧的金色光点位于临河区 PHARMACIE 白色拱门庭院（约 3585,3705）。09:57–10:12 按该坐标试走：只到达 1/4 个 goto 点，在 (3614,3704) 后向庭院内被墙体/花坛挡住，855 秒后放弃；研究脚本收尾处有一个 `Live._to_world` 调用错误，未执行 F 拾取（不影响导航结论）。无新拾取、无新增路线。
- 另有新测试覆盖小地图命中/回退和“每步重标定”。

## 未发布 — 2026-12-25 夜间实机修复与验证（v0.2 Beta 开发中）

### 希尔伯特旅馆

- **实机完整通关 12/12（摩登时代 · 难度 I）**：F2 读 weekly 990 → 续订 11/12 存档 → 清掉 24 敌房间（进度 11→12）→ 通过「首领战斗」门 → 击败最终 boss → 退房离店结算 → 退出回世界 → F2 复核 **990 → 1490（+500）**。结算页：催化剂 5、礼宾卡 12、纪念品 1、会员特权 +50、积分兑换 +100。
- **修复 1（卡在沙漏前）**：`_start_prompt` 以前把左侧目标的「开启战斗」当成真实交互提示，续订后角色离沙漏数米就反复按 F。现在要求双命中或屏幕中/右部提示命中，否则 W 走近再按 F。实测「走 1 步 → F → 开战」成功。
- **修复 2（结算页被当奖励弹窗）**：12/12 退房离店页含水「获得礼宾卡 12」，旧 popup 判断每次都点空白。新增 `_is_summary` 并放在弹窗分支前；`classify`/`parse_settlement` 支持「退房离店」；完整结算已成功点「退出」并回世界。
- **暂停菜单「保留进度」**：实测保存并回到层级页（约 70 秒，仍显示续订/终止），不会结算；可用于修复/中断后继续。
- **层级/难度表修订**（12-25 02:03）：大厅右下角是三个层级选择，各层级解锁难度不同；摩登时代 I +500/II **+1,000**、辉煌岁月 I +200/II +500（均要求 12/12 通关）；窃语与秘辛只解锁 I。详细见 `docs/RESEARCH_HOTEL.md` 第 0 节。
- **精力/商店**：住宿激励在难度 II 层级页显示（消耗精力，规则原文），第 5 层清完后还会在选门房出现「（可选）消耗精力换取奖励 / 住宿激励」门（02:30:05 实测）；自动化不进入、不兑换。第 4/10 层补给房 NPC 有「购买」交互（本次未购买，只使用免费回血桌）。未确认项已列在研究文档。
- **难度 II 与周封顶**：第一次难度 II（02:21–02:42）在最终 boss 加载/入场时只 3.5 秒无战斗 HUD，`AutoFight` 误判 finished，`run_hotel` 18 秒 unknown 后 ESC 结算，拿到 **+900（1490→2390）**。修复 AutoFight 离战等待 3.5→12 秒、`run_hotel` unknown 容忍 18→60 秒后，第二次难度 II（02:43–03:11，约 28 分钟）完整 12/12，最终 boss 约 3 分 25 秒；结算退房离店，F2 复核 **2390→3000**（名义 +1,000，封顶只入账 +610）。03:12 再次 F2 读取 **3000/3000**，本周打满。
- 新增/修改离线测试覆盖：`_is_summary` / 「退房离店」结算解析、起始提示判定、旧测试仍通过。

### 地产

- **定时收益**：实机确认在「当前可领取」时用**手柄 Y** 领取（键盘 Y/鼠标点徽标不稳定），领取后金额清零并变成「mm:ss 后可领取收益」；隔一段时间会再次出现「当前可领取」。`rewards.estate_claim` 已改为手柄 Y 优先 + 鼠标点徽标兜底，并核对徽标消失/出现倒计时。
- **协助总览（右上圆形 X 2/2）**：实机打开后显示滨河公园/仲夏夜宴会厅两行（各带 10 小时余倒计时）；主页面在可领取时会出现「协助完成，可领取奖励」。**倒计时中按 A 会弹出「召回将中止协助，无法获得奖励」**，自动化遇到该提示立即按 B 取消，绝不提前召回；已完成时再按 A 领取，并在返回地产后核对提示消失。本次 01:52 实测：Y 领取成功、协助两项仍在倒计时（未召回）、安全返回世界。
- 新增 `tools/test_estate_offline.py`；`tasks/daily.py` 旧地产入口和 `tasks/estate.py` 都改为委托给新实现。

### 红藤秘弈 / 咖啡工坊

- 咖啡：实机自动完成第 7 关「理论与实践」**42 单**、奖励 20,000、消耗 20 空闲行程（281→261）、回到大厅；控火与奶泡全自动。新增可选的 `stage=1..7` 关卡选择（左侧行选择 + 右侧标题核对，`CoffeeRunner.select_stage`；默认沿用当前关）。7 关卡片标题旁消耗数字=4/4/6/6/15/15/20，本次核对第 7 关 20。
- 红藤：实机 1 局（约 10 分钟），现有策略层只买牌型升级，最终**竞秘失败**；失败页仍给 3/3 道具（可能 15,000），领取消耗 15 空闲行程（262→247）并核对成功。消耗链通，但胜率低；未改对局策略。
- 详细实机记录见 `docs/RESEARCH_COFFEE.md` / `docs/RESEARCH_VINE.md` 新增的第 0 节。

### 世界采集

- 2026-12-25 01:53–02:03 试了两个未采过的金枝槲寄生簇：TP0201→GM0201（最接近 2.8m，F 无提示）、TP0501→GM0527（最接近 1.6m，F 无提示）；均 0 拾取；加上 12-24 内置路线 TP0202 0/3，本账号城市漫游「获取 3 个采集物」仍 0/3。传送/对齐/走位正常，说明仅 2D 贴近不够（节点可能已采或高度不同）。未新增路线预设；详见 `docs/GATHER_ROUTES_STATUS.md` 第 0 节。

## 未发布 — 2026-12-23 每日任务流程重构（v0.2 Beta 开发中）

### 新的六页界面

主导航改为 **概览 / 每日任务 / 抽卡记录 / 独立任务 / 日志 / 设置**：

- **概览**：游戏窗口、当前画面、权限、实时预览，快捷操作（启动游戏 / 开始每日任务 / 干跑 / 环境自检 / 停止 F8），以及「当前任务进度」（进度条 + 当前步骤）。
- **每日任务**：按新流程逐项勾选，未勾选的不执行：
  1. **启动游戏**（已在世界则跳过）
  2. **自动日常**：刷取体力（自选分类/副本/阶数/轮数/30 或 60 领奖档）、红藤秘弈（领奖次数 0–10）、咖啡工坊（领奖次数 0–10）
  3. **送礼**（沿用同谋档案与礼物偏好；今日无任务/已完成会跳过，不重复送）
  4. **奖励领取**：地产收益（ESC → 地产 → 左上角「当前可领取」）与 **F2 城中漫游**（F2 → 待办事项 → 城中漫游；领取已完成任务与 20/40/60/80/100 活跃档位礼包，只点领取不点前往）
  5. **希尔伯特旅馆**（层级 / 难度 / 每次房间数 / 次数）
  6. **结束**：关闭游戏、关闭脚本可分别勾选，也可都不选（先关游戏再关脚本）
- **抽卡记录**：保持原有读取/筛选/导出/导入，页面布局参考 Starward（统计卡片 / 出金条 / 高星记录 / 明细表）。
- **独立任务**：采集材料路线（勾选、运行、按路线显示预期/实际拾取个数）、单项执行（刷体力/红藤/咖啡/送礼/地产/城中漫游/旅馆一次）、其他工具（回世界、回主菜单、截图、OCR、录制/回放、地图传送）。
- **日志**：级别筛选、自动滚动、清空、打开日志目录、导出日志。
- **设置**：界面语言、自动最小化、预览间隔、截图清理/隐私遮挡、**游戏启动器路径与附加启动参数**，可立即启动游戏。

### 状态与结果核对

- 每个步骤都有「预期 / 实际」两列；执行后显示 **完成（绿）/ 跳过（灰）/ 注意（黄）/ 不符或失败（红）**，底部状态栏同步显示当前步骤与进度。
- 核对项：
  - 刷取体力：战斗完成与领奖次数应为计划轮数；结算页 OCR 的「消耗：N」应等于轮数×30/60。原始精力读数会受自然恢复影响，只作为附带信息；结算消耗为准。
  - 红藤 / 咖啡：`stop=done`、领奖次数达到预算、已回世界。
  - 送礼：礼物面板中角色今日可接受次数必须减少；无任务/已完成/次数用尽记为跳过。
  - 地产：点后「当前可领取」徽标消失才算领到；无收益记为跳过。
  - 城中漫游：记录任务奖励领取次数、活跃档位礼包、活跃度前后值与剩余可领取项。
  - 希尔伯特旅馆：开始与结算后都读取 F2 旅馆页的「每周积分 X/3000」，结算后应增加（或已达上限）。
  - 采集路线：按每条路线比较预期拾取与实际拾取个数，短缺会标红。
- 每次运行写出 `logs/daily_YYYYmmdd_HHMMSS.md` 与 `.json` 报告。

### 希尔伯特旅馆自动化（2026-12-23 实机研究）

实机研究并跑通「F2 → 待办事项 → 希尔伯特旅馆 → 旅馆卡片 → 大厅 → 选择层级（摩登时代 / 窃语与秘辛 / 辉煌岁月）→ 难度 I–IV → 登记入住」：

- 旅馆大厅左侧显示 每周报酬 X/3000、会员特权、Lv 与 积分兑换；**每周积分上限 3000**。
- 阵容不足 4 人时先点「推荐搭档」再点第 2 个「应用」→「应用成功」，4 人阵容（主控 + 3 协战）即可入住；有进行中的进度时显示「续订客房」，自动化会继续该进度而不会终止。
- 房间内：`F` 开启战斗（简化模式 AutoFight，中键锁定 + 按住左键 + 化解/闪避 + 按 Q 奇袭技）；战斗结束后依次出现 **催化剂选择 / 礼宾卡选择**（点中间卡片再点「确认」），随后是「选择一扇门进入下一房间」。
- 默认每次只要求 1 间房：清完 1 间后 `ESC → 退出战斗 → 确认 → 结算页 → 退出 → 右上角返回 ×2 → 大世界`。实机 2026-12-23 04:29–04:32：1 间房结算得到 每周报酬 +40、积分兑换 +10，**每周积分 80→120**，用时 216 秒，回到世界后从 F2 旅馆页复核成功。
- 「选择一扇门进入下一房间」的自动走门仍是**尽力而为**（前进/转视角/提示 F，最多 45 秒）；找不到门或达到计划房间数都会带当前进度结算，不影响积分。默认 1 间；界面可设 1–12 间。每日任务「通关 1 次希尔伯特旅馆」需要完整通关，本轮只验证了 1/12 结算路径，该日常任务仍可能需要更高的 `rooms` 或手动通关。
- 不点击「终止并结算」（除非没有进行中进度不涉及）、不碰住宿激励兑换、购买、充值等资源消耗入口。
- **未通过项（2026-12-24 清晨复测）**：打包版按 12 间 ×5 次跑每日旅馆时第一间即异常中止（自动战斗的按住左键在监测任务抢焦点后失效，随后报无法切前台）；手工不打断验证到第 3 间（前 2 间已清，周积分 170→220），但观察到门厅多门对齐困难、生命值跨房间保留（第 3 间仅 20/692 后失败）且现有状态循环未处理战斗失败页，因此当前仍不能可靠刷满 3000。详见 `DEVELOPMENT.md` 清晨旅馆复测段落。

### 其他实机验证（2026-12-23 每日重置后）

- **历练副本覆盖补齐到 4 类 24 个**：行装整顿实际为 8 张横向卡片（狼王的狩猎 / 督察的管制 / 乱党的骚动 / 滚石的炮火 / 异国的挑战 / 骑士的决斗 / 飞驰的灯影 / 逃犯的计谋），可左右拖动翻看。修复多行网格里标题与「前往」配对错行（会误点上一行副本）的问题；潜质探索的腐化实验按钮在首屏视口外时自动下滚；行装整顿按横向拖动选卡。`DUNGEONS` 由 20 增至 24。
- **实机验证**：手动解锁后，日常筹备·动机分析·一阶 ×1 跑通（战斗 10/10、领奖 1/1、结算页确认消耗 30 精力）；逐个打开 24 个普通副本地图核对，20 个有「快速移动」，当前账号仅资金筹集、腐化实验、狼王的狩猎、滚石的炮火未解锁（只显示「前往 / 追踪」）。
- **红藤秘弈 / 咖啡工坊策略研究**：整理规则/牌型/角色差异/奖励兑换/社区打法与 CSP 当前自动能力缺口，见 [RESEARCH_VINE.md](RESEARCH_VINE.md) 与 [RESEARCH_COFFEE.md](RESEARCH_COFFEE.md)（只研究，不改这两项代码）。

- 地产收益：领取成功（「当前可领取」消失并出现倒计时）。
- F2 城中漫游：领取 1 个已完成任务奖励 + 20 档活跃礼包，活跃度 0→50（任务列表：累计消耗 150 精力、释放 3 次绝技、送出 1 份礼物、通关 1 次希尔伯特旅馆、获取 3 个采集物）。
- 送礼复测：仍走「同谋」上次档案 → 赠礼 → 事务所对话 → 礼物面板；选出「永生花束 +200」，可接受次数 3→2，成功。
- 刷取体力：日常筹备·实战锻炼·一阶 ×1，战斗 10/10 完成并领奖（结算页「消耗：30」）；因结算消耗改为以 OCR 结果为准，修复了自然恢复导致 144→115 被误判为 -29 的问题。本轮战后原地领奖未打开面板，自动回退到菜单重进领奖并成功。
- 采集路线复测：金枝槲寄生·桥前区 3/3 路径点到达，3 个节点均无拾取提示（0/3，节点仍未刷新/可能已采集过），结果会按预期 3、实际 0 标红。
- 离线回归：`test_runner_offline.py` 新增（流程分发、结果核对、红字/跳过、结算消耗、干跑）；`test_gui_actions_offline.py` / `test_gui_i18n_offline.py` 按新六页界面重写；其余既有测试通过。

## 未发布 — 2026-12-22 历练体验优化

- **默认不调整游戏战斗设置**：历练开始前不再自动进入「设置 → 战斗」切换简化模式与五项辅助，直接沿用玩家当前设置；需要自动切换时勾选任务页的新选项，或点「检查并开启简化模式+辅助」手动执行。日志会明确记录「默认不调整」。GUI、CLI（`--auto-settings` 显式开启）与 `run_training` 默认值统一为不调整。
- **战斗结束后原地领奖，不再重新传送**：实机发现战斗结束站在沙漏光柱里时，光柱与交互提示会隐藏，原地按 F 也无效；后退离开后原路小步走回（每个约 0.25 秒小步都按一次 F），走到触发圈时按 F 即打开领奖面板。实测后退 12 步（约 3 秒）再原路走回，第 10 步打开「可消耗精力领取对应奖励」面板并成功领奖。仍保留沙漏模板/转视角兜底（`templates/hourglass_far.png`、`hourglass_near.png`；当前发现沙漏隐藏时光靠模板不稳，因此不再作为主路径）以及最后的「菜单 → 历练 → 前往 → 快速移动」回退。思路参考 BetterGI 自动秘境战后回到奖励点按 F。
- **小地图/方向**：蓝色菱形是支线任务追踪，不是历练领奖目标；自动走近沙漏改为直接按原路 S→W 折返并按 F，不再朝远处蓝色标记走。
- 离线测试新增：沙漏模板定位、空白画面不误判、视角转向 counts 方向、战后原地「后退 S→走回 W→按 F」路径与回退、默认不调用设置自检、GUI 复选框默认不勾选且只勾选时才传 `ensure_settings=True`。

## v0.1 Beta — 2026-12-22 对比调研补充更新

在首个公开测试版发布后，对 GitHub 上同类《白银之城》自动化项目做了对比（详见 [COMPARISON.md](COMPARISON.md)），并补充了以下改动：

- **城中漫游活跃档位礼包（20/40/60/80/100）**：并入「城中漫游 · 领取已完成任务」步骤。按礼包图标红点识别可领取档位（20 档红点、已领蓝勾已用真实 1538×870 截图验证），逐个点击并在红点消失后才计为成功；出现奖励弹层会按 ESC 关闭；未确认的档位不重复点击。12-22 当日 5 档均已被账号领取，因此「点击→红点消失」完整路径待次日 04:00 重置后复测。
- **其他 3 种采集物路线调研**：检查了小罐螺（115 节点）、可回收白砂（81）、短效电激核心（74）的图钉/节点及地图高度环境，并进行了多轮实机接近/拾取尝试；这些材料大量位于屋顶、屋顶花园、平台、檐口，现有 2D 地面路线器无法稳定到达，**没有把未拾取成功的路线写入预设**。完整记录见 [GATHER_ROUTES_STATUS.md](GATHER_ROUTES_STATUS.md)。
- **路线基础设施修复**：跨区传送后的世界界面等待 25 s → 45 s 并兼容「功能轮盘」提示，避免远城区传送成功却被误报失败（TP0402 实测）；地面接近新增 4 m 内先试按 F、9 m 内半速小步，避免旧版在 4.5–5.6 m 抖动却从不按 F。
- 只读探测了阶段计划页面（12-22 当前 3/7、无领取按钮），并记录了阶段计划、一键派遣、悬赏缉录、5 类 24 副本等未实现缺口；本轮不写入未验证的领取/战斗代码。
- 文档：新增 [COMPARISON.md](COMPARISON.md)、[GATHER_ROUTES_STATUS.md](GATHER_ROUTES_STATUS.md)，更新 README 的步骤说明与验证边界；`tools/test_fast100.py` 增加活跃礼包红点识别回归用例。

## v0.1 Beta — 2026-12-22

CSP（Convenient Silver Palace）首个公开测试版。项目此前以「Silver Palace 每日助手」的名称开发，本次统一更名为 **Convenient Silver Palace (CSP)**，版本号从内部迭代号重置为 v0.1 Beta。

### 新功能与体验

- **每日计划**：11 个日常步骤和采集路线可多选；顶部实时显示「已选 / 将执行」；支持全选/清空步骤、开始每日、只运行选中路线、干跑、只冲 100、每日定时、送礼偏好。
- **任务页**：区分「只读读取今日待办」与「单独执行历练 / 地产 / 侦探行令」；历练支持 4 类 20 个普通副本、阶位与轮数/奖励选择。
- **采集路线预设**：内置「金枝槲寄生 · 桥前区」；从站点选点到实机录制、JSON 预设、GUI 勾选回放。支持跨城区思维图钉传送，目标图钉在视野外时自动拖动地图寻找。
- **抽卡记录**：游戏内「破幕」记录 OCR 读取、卡池/类型/时间筛选、统计、出金图、表格、JSON/CSV 导出与 JSON 导入；新用户没有存档也可正常使用。
- **中英双语界面**：导航、每日、任务、抽卡、工具、地图、日志、设置及动态状态/路线提示；设置中切换后重启生效。
- **后台状态识别**：状态轮询移到后台线程，避免界面卡顿；中文/不同分辨率下用局部 OCR 识别游戏世界；窗口被遮挡时明确提示。
- **英文游戏 OCR 词表**：常见菜单、按钮、区域、世界 HUD、拾取提示可归一化为中文规范标签（离线测试覆盖，英文客户端逐屏实机校准尚未完成）。

### 用户端验证中发现并修复的问题（2026-12-21 ~ 12-22）

- 修复「一键」忽略已勾选采集路线的问题；修复空勾选时内部默认 8 步被意外执行的问题（`run_daily(enabled=set())` 现在真的不执行任何步骤）。
- 修复中文客户端/当前分辨率下状态卡把游戏世界显示为「未识别」的问题（SIFT 模板不匹配时增加轻量 HUD OCR 检测）。
- 修复「每日签到」误点「十四日推演」里的「待签到」格子、打开道具详情的问题；现在只识别「开幕签到」活动标签，活动下架时自动改领当前十四日推演，并写入日志。
- 修复「抽卡记录」界面刷新时日志回调只接受一个参数、导致读取立即失败的问题（`GachaScraper` 会传多个日志片段；`Actions.log` 与 GUI 适配器均已支持）；修复后实机读取 112 → 157 条。
- **只读待办/送礼漏掉屏幕下方任务**（12-22 重置后实机发现）：旧读取只解析首屏 3 条，送礼任务排在第 4 行时被误判为“今日没有送礼任务”。现在 `read_roaming` 会用滚轮只读翻阅整张任务列表、合并全部行（过滤被页签裁切的垃圾行和重复项），再滚回顶部；任务页与「快速冲 100」也使用完整列表。
- **礼物默契增量解析错误**（12-22 实机）：OCR 丢掉 `/800` 后缀时（例如 `+200185`），旧逻辑把 200185 当成增量并拒绝送礼。现在会把末尾 3 位当前默契拆出，正确得到 +200/+400；实测成功送出「永生花束 +200」，角色次数 3→2。
- **活跃数 OCR 漏读/截断导致快速 100 提前结束**（12-22 实机）：左下大号活跃数字曾出现 70 完全漏读、90 读成 9。现在对左下活跃数字做 2×灰度裁剪 OCR（优先于全屏结果），并补充滚动合并与礼物解析的离线回归用例。修复后实机「只冲 100」从活跃 90 正常执行并升至 150。
- 「回放路线」「回主菜单」补充管理员权限检查；离线工具与文档移除过时的“地图只能传本地”等错误说明。
- 公开包不再包含个人 `data/gacha_history.json`；自检不再要求该文件存在，缺失时按 0 条存档处理。
- 项目品牌、窗口标题、侧栏、托盘、程序名、安装包与文档统一为 Convenient Silver Palace (CSP)。

### 已实机验证（v0.1 验证记录）

- 用户端「任务 → 读取今日待办（只读）」、工具「回世界」。
- 用户端「每日」：选择 8 个默认步骤并执行（邮件、签到兼容、十四日推演、送礼、商店、漫游领取、地产收益、侦探行令）；具体结果见 README 验证表。
- 用户端「任务 → 历练」：日常筹备 · 实战锻炼 · 一阶 ×1，进入战斗并自动完成、领取奖励（30 精力）、回到世界。
- 用户端「抽卡 → 刷新记录」：读取成功，存档 112 → 157 条。
- 用户端「每日 → 只运行选中的采集路线」：从其他城区自动拖动地图 4 次找到 TP0202，传送到桥前区并到达 3/3 路径点；采集点因尚未刷新未能拾取（不是传送失败）。
- 用户端「干跑（不操作）」：对已选步骤和路线只做读取/校验，无操作。
- **2026-12-22 04:00 每日重置后复测**：
  - 每日默认 8 步完整跑完：邮件点击「领取全部」；「开幕签到」下架后自动改领十四日推演并成功领取 1 次；送礼修复后成功送出永生花束 +200；商店打开退出；漫游领取 1 次；地产收益领取成功；侦探行令当日纪事领取 1 次；结束回世界。
  - 任务页只读按钮自动滚动读到 5 条任务（含原先不可见的「累计消耗10点空闲行程」等）并回到世界。
  - 一键实测：游戏已在世界时 4 秒完成世界检测，执行勾选的邮件并回到世界。
  - 「只冲 100」修复后从活跃 90 自动执行历练、领奖并升到 150 后停止；此前修复过程中累计消耗约 120 精力。
  - 实验「城中大事补领」扫描 9 个活动页，当前账号没有「领取」可点（0 次），正常回世界。
  - 每日「破幕记录采集」：4 个卡池共新增 39 条、存档共 196 条，约 210 秒，回世界。
- 离线回归：见 `docs/DEVELOPMENT.md` 列出的 17 个公开测试文件，涵盖选择/执行分发、参数持久化、界面双语、性能、路线数据、抽卡导入导出、地图预览、设置项、滚动任务合并与礼物解析等。

### 已知问题与待验证

- **金枝槲寄生拾取复测**：2026-12-20 采过后到 12-22 凌晨超过 48 小时未刷新；`auto_replay_verified` 仍为 `false`，等待采集物刷新后跑一次路线确认 F 拾取。刷新周期未在官方/攻略中找到权威说明（只确认不是每日 04:00）。
- **英文游戏客户端**：词表 + 离线测试完成，未逐屏实机校准。
- **城中大事补领（实验）**：12-22 复测时账号没有可领取的活动奖励，仅验证了扫描流程和回到世界；“实际点到并领取”的分支仍待有可领活动时复测，故保持默认关闭。
- **只冲 100 的结束画面**：完成后停留在城中漫游/菜单页面，按 ESC 或点「回世界」返回；不自动购买或充值。
- **长时/消耗性实验工具**（红藤秘弈、咖啡工坊、自动战斗、战斗探测、观战采样等）：本轮做了按钮与参数分发的离线验证，未全部重新完整实跑；使用前请看说明并自行承担风险。
- **地图页重做**：v0.1 未实施，保留点位浏览、筛选和路线预览；实际路线执行在「每日」页。
- **路线速度**：每个移动小步需重新打开地图做 SIFT 定位（约 20 秒），3 点路线约 3–5 分钟。
- **旧任务模块内部日志**仍主要为中文。
