# CSP 主窗口原生 Windows 11 Snap Layouts / 顶部贴靠栏实测报告

- 日期：2026-12-31（本机时钟，UTC+08:00），实施与实点集中在 22:08–22:50。
- 分支：`feat/csp-native-snap-20261231`，独立 worktree `F:\bsp\_research\csp-snap-layout-20261231`，基线 `main@4a4f5fc`。
- 范围：只修改本分支的 CSP Qt Widgets 壳层代码、测试与本报告；未改主工作树未提交文件、真实 `config.json`、项目任务数据或游戏；未 push。
- 重大纠正：用户实际要的是 **CSP 自绘无边框主窗口被鼠标拖到屏幕顶部时，Windows 原生快捷贴靠栏出现并可选布局吸附**，不是 Windows 系统任务栏。先前系统任务栏上移与本分支无关，已确认恢复到底部（见 §1）。

## 1. 前置：Windows 任务栏已恢复原生底部

到达实施时（22:08:00）只读检查发现系统已由 Windows 自身设置恢复为底部；本次没有再发任何任务栏变更点击，只打开原生设置页复核后关闭：

- 原生 UIA：`LocationGridView selected=底部`，底部选中，顶部/左侧/右侧均未选中；任务栏大小默认、对齐居中、自动隐藏关、所有显示器显示开、分组始终。
- Win32：`Shell_TrayWnd rect=(0,1380)-(2560,1440)`；`Shell_SecondaryTrayWnd rect=(-2560,1386)-(0,1446)`；主屏工作区恢复 `(0,0) 2560×1380`，副屏 `(-2560,6) 2560×1380`。
- Explorer PID/启动时间未变（11896 / 23528）；`TaskbarLocation=3` 是 Windows 设置页面写回的“底部”显式值（最初默认是缺省；没有手工改注册表）。
- 回滚核对记录：`F:\bsp\_research\windows11-taskbar-20261231\evidence\implementation\rollback\rollback-evidence.txt`。任务栏最终状态在测试过程中另行只读复查仍为底部。

## 2. 原因定位（代码 + 真窗口实测）

基线 `gui/qt_app.py`：

1. `MainWindow.__init__` 设 `Qt.FramelessWindowHint | Qt.Window` + `Qt.WA_TranslucentBackground`，自绘圆角背景。
2. `TitleBar.mousePressEvent/mouseMoveEvent` 用 `QMouseEvent.globalPosition()` 减偏移后自己调用 `self.win.move()`。这是纯 Qt 客户端模拟拖动，绕开 Windows 原生 caption move loop，因此 Windows 不把它识别为标题栏拖动，不出现拖到顶部的 Snap 布局栏、边缘 Snap 或原生还原手势。
3. 原生 `nativeEvent` 只处理 `WM_NCHITTEST` 的边缘/四角 resize 命中并返回 HTLEFT 等；其余都交给 Qt。真实 Windows 的 Holo 窗口基线样式为 `0x96000000`（WS_POPUP 等），**没有 WS_THICKFRAME / WS_MAXIMIZEBOX**。
4. 底部“状态栏”实际是 `MainWindow.status: QLabel`，位于 footer 左侧，右侧是 `QSizeGrip`；它没有自定义拖动。点击它不会被 Windows 当作 caption；它之前也不能像顶部标题栏那样手动 move。
5. `toggle_max` 只凭私有 `_maxed` 布尔值切换；若原生拖动/Win 键让窗口最大化，`_maxed` 可能仍是 False，另存的 restore 判断会不准确。

实验对照：仅在 Qt `mousePressEvent` 里 `ReleaseCapture+SendMessage(WM_NCLBUTTONDOWN,HTCAPTION)` 并补样式，只能让窗口被原生移动；用真实注入鼠标拖至顶部时不如标准窗口可靠显示 Snap bar，且仍属客户端发起的替代路径。最终采用 Windows 自己从 `WM_NCHITTEST` 判定 caption 的正规自定义标题栏方式，真实鼠标测试原生栏出现。

## 3. 最终实现

### 3.1 `gui/win_native_frame.py`（新文件）

- `native_windows_qpa(window)`：仅 `sys.platform=="win32"` 且 `QGuiApplication.platformName()=="windows"` 且可见时启用；offscreen 回归与非 Windows 不触碰。
- `enable_native_snap_frame(window)`：在 Qt show 后幂等给顶层 HWND 的 `GWL_STYLE` 加 **`WS_THICKFRAME (0x00040000) | WS_MAXIMIZEBOX (0x00010000)`**，再 `SetWindowPos(SWP_FRAMECHANGED|NOMOVE|NOSIZE|NOZORDER|NOACTIVATE)`。不设 WS_CAPTION/WS_SYSMENU，不加原生标题文字/菜单/边框绘制。实测样式 `0x96000000 → 0x96050000`，DWM extended frame bounds 仍等于 HWND rect，深色圆角外观保留（证据01–05）。
- 全程吞掉 API 异常并写诊断；非目标平台返回 `applied=False`。Qt 在 show/主题延迟同步时可能重写样式，`MainWindow.showEvent`、`_reapply_titlebar`（现有 80/260/700ms 重放）及 `WindowStateChange` 的 0ms 回调都重新幂等确认。

### 3.2 `gui/qt_app.py`

- **`TitleBar.draggable_at(pos)`**：空白标题栏与纯装饰子控件（brand_icon、dot、title QLabel）是可拖动 caption 表面；`ThemeSwitch` 及其内部按钮、三枚窗口按钮（`QPushButton`）仍为客户端控件，绝不吞点击。
- **真实 Windows 的标题拖动**：`WM_NCHITTEST` 在标题可拖动区域返回 **`HTCAPTION (2)`**，由 USER32/DefWindowProc 自己运行移动循环。`TitleBar.mousePressEvent` 在真实 Windows QPA 不再开始 Qt 模拟拖动；offscreen/其他平台仍保留原增量 fallback，所以旧布局/拖动单测继续覆盖。
- **底部状态栏拖动把手**：`status` QLabel 的整个可见矩形在 `WM_NCHITTEST` 返回 `HTCAPTION`。状态文字仍是原 QLabel，更新文本/QSS 不改；`QSizeGrip` 不在该矩形内，仍保留自己的拖动角与提示。外圈 6px resize 命中优先于 caption，底部边框仍可调整大小。
- **悬停自绘最大化按钮的原生 Snap Layouts**：只对 `TitleBar.maximize_button` 自身矩形返回 **`HTMAXBUTTON (9)`**；`WM_NCLBUTTONDOWN/DBLCLK/UP` 映射到该 Qt 按钮的按下状态与 `click()`。三枚按钮中最小化和关闭仍为普通客户端点击，最大化按钮可真实点击切换最大化/还原。
- **四边/四角**：保留原有 `resize_hit_code` 优先级和 HT* 返回；新增的厚框/最大化位使 Windows 将其视为正常可缩放、可最大化的顶层，但视觉仍由 Qt 自绘。
- **最大化状态同步**：`changeEvent(WindowStateChange)` 用真实 `isMaximized()` 更新 `_maxed` 并重确认原生样式；`toggle_max()` 直接读 `isMaximized()`，不再信任可能过期的私有布尔值。原生拖到顶/拖边/Win 方向键导致的状态变化因此能正确反应。
- **未改**：TTK/QSS、paintEvent 圆角与主题表面、窗口 minimum/size、窗口标题、任务/日志/网络/管理员等业务逻辑、真实配置格式、web overlay、项目源码其他文件。

## 4. 真实 Windows 验收（隔离临时配置，自建输入，不碰真实 CSP/游戏）

隔离方式：外部 scratch harness `F:\bsp\_research\csp-snap-layout-evidence-20261231\probe_launch.py` 从本分支导入 `gui.qt_app.MainWindow`，`config.PATH` 指向 scratch `tmp-config\config.json`（空默认值），`SP_GUI_TEST=1`、`SP_NO_HOTKEY=1`、禁托盘、停计时器，仅标题改为 `CSP Native Snap Probe - OWN TEST`。它不是用户的真实 CSP，也不写项目 `config.json`。真输入来自 Windows-MCP 或 scratch Python `ctypes` 调 USER32 `SetCursorPos/mouse_event`；后者是真实 OS 鼠标事件，不是 Qt 假事件。每轮模拟用过的 helper 与探针进程均已结束；未关闭任何用户应用。取证截图仅保留自测 CSP 深色界面/系统 Snap UI；不含私人内容的才复制入证据目录。

### 4.1 验收结果表（全部为真实窗口实测）

| 场景 | 真实操作 | 实测结果 |
|---|---|---|
| 原生形态/样式 | Qt show 后只读 `GetWindowLongPtr`、DWM | `style=0x96050000`、`WS_THICKFRAME=WS_MAXIMIZEBOX=True`，无 CAPTION/SYSMENU；`rect=(375,225)-(2000,1325)` 物理 px；Qt logical `(300,180) 1300×880`，DPR1.25；原生 frame 诊断 `applied=true`；DWM ext 与 rect 相同。 |
| **标题栏拖到顶部 → Windows 原生 Snap 栏** | 在自绘深色标题空白物理 `(1000,262)` 按下左键，逐步拖到 `(1280,3)`，保持鼠标按下 | 探针仍是原宽高自绘深色圆角窗，被 Windows 移动到顶部；**屏幕顶部出现原生圆角 Snap 布局条**，含原生分区缩略图/建议图标，不是 Qt 绘制。截图 `01_titlebar_drag_top_snap_bar.png`。松开后窗口被 Windows 原生最大化：`IsZoomed=true`、`Qt.isMaximized=true`、`_maxed=true`、`rect=(0,0)-(2560,1380)`、style `0x97050000`。 |
| **从 Snap 栏选择分区并吸附** | 从标题 `(1000,262)` 拖到顶 `(1280,3)`，稳定进入 Snap 栏后移到第一块高分区中心物理 `(765,80)`，保持后释放 | Windows 将探针准确吸附为 **左半屏**：`rect=(0,0)-(1280,1380)`物理，Qt logical `(0,0) 1024×1104`，`isMaximized=false`，`_maxed=false`。证据 `state_after_snapbar_zone1.json`、仅裁自测窗口的 `03_after_snapbar_zone_left_half.png`。 |
| **拖到屏幕边 → 半屏** | 已左半屏，真实按在标题 `(500,35)` 拖到右边物理 `(2558,600)` 保持后释放 | 准确吸附 **右半屏**：`rect=(1280,0)-(2560,1380)`物理，Qt logical `(1024,0) 1024×1104`，`isMaximized=false`，`_maxed=false`。证据 `state_after_right_edge_drag.json`、`04_after_right_edge_drag_right_half.png`。 |
| **底部状态栏也发同一原生拖动并出栏** | 恢复深色浮动窗口后，真实按在 `status` QLabel 内物理 `(900,1303)`（由 Qt meta：窗口原点+status rect×DPR得），拖到顶 `(1280,3)` 保持 | 原生 Snap 栏再次出现；这次被拖窗口只剩底端状态条在顶部中央，可见“就绪”和右下角 grip，周围为 Windows Snap 的 DWM 模糊背景，证明拖动确实从底部状态栏发起。截图 `05_statusbar_drag_top_snap_bar.png`。释放后窗口原生最大化 `rect=(0,0)-(2560,1380)`，`isMaximized=true`，`_maxed=true`。 |
| **悬停自绘最大化按钮 → Snap Layouts** | 浮动窗口按钮中心物理 `(1909,265)` 真实鼠标移入并停 2 秒 | Windows 原生 Snap Layouts flyout 自动出现在按钮下方，包含多组布局缩略图和建议窗口图标；截图局部 `02_hover_custom_maximize_snap_layouts.png`（仅取自己窗口区域）。移开鼠标即消失。 |
| **自绘最大化按钮点击/还原** | 左半屏时真实点击自绘最大化按钮 `(1189,40)`；随后最大化时真实点击其新位置 `(2469,40)` | 第一次：`rect=(0,0)-(2560,1380)`、`isMaximized=true`、`_maxed=true`、`style=0x97050000`。第二次：回到原浮动 `rect=(375,225)-(2000,1325)`、logical `300,180 1300×880`、`isMaximized=false`、`_maxed=false`。HTMAXBUTTON 的 NC 消息转发真实有效。 |
| **最小化仍可用** | 浮动正常态真实点击自绘最小化按钮中心 `(1864,265)` | `isMinimized=true`、`isActive=false`、Qt logical原尺寸的 parked geometry；Windows style `0xb6050000`，rect parked `(-32000,-32000)…`。随后由测试以 SW_RESTORE 唤回，恢复原 `rect=(375,225)-(2000,1325)`、非最小、active、`_maxed=false`。这方向与小化按钮真实点击；自动日常内部也是调用同一 `showMinimized()`，`restore_window()` 仍 `showNormal/raise_/activateWindow`，完整自动任务采集中未跑（不干扰正在进行的实机对话）。 |
| **右边框拖拽仍可改大小** | 浮动窗口真实拖动可见右边框 `(1997,700)→(2077,700)` 1.5s | `rect` 右边界 2000→2080（宽 +80px），`qt` 宽1300→1364逻辑，高保持880，仍浮动。证据 `state_after_right_border_resize.json`。 |
| **右下角拖拽仍可双向改大小** | 从可见圆角内部命中区 `(2075,1318)` 实际拖到 `(2015,1278)`（缩回） | `rect=(375,225)-(2020,1285)`：相对上一态右界2080→2020（−60px）、下界1325→1285（−40px），Qt logical宽1364→1316、高880→848。证据 `state_after_corner_resize.json`。圆角透明外缘本身不属于可点击命中区，和普通圆角窗口一致；在可见弧内拖动成功。 |
| **最小化/最大化状态同步** | 原生拖到顶/拖边以及点击按钮后读探针内部 `_maxed` 与 Qt/Win32 | 原生拖顶后 `isMaximized=true,_maxed=true`；吸附半屏 `isMaximized=false,_maxed=false`；自点最大化/还原同步；不再出现私有标志过期导致按钮第一次无效。 |
| **保留深色圆角/无原生标题栏外观** | 检查所有自测截图、DWM 边界 | 原生 Snap 拖动期间及正常浮动/最大化，窗口内部仍全部是 CSP 的 Qt Widgets 深色界面、圆角自绘边、顶部原始品牌/主题控件/三枚自绘按钮；看不到额外系统白色标题栏或系统按钮。DWM ext==HWND rect。 |

**证据目录**：`F:\bsp\_research\csp-snap-layout-evidence-20261231\evidence\`；逐项原始状态/日志在 `verification-summary.json`，截图为 01–05 PNG。仅浅显显示器的物理截图由 scratch 自动截取/裁剪，不含用户现有 CSP 或 DSH 聊天画面。

### 4.2 自动化回归

从本分支用 `D:\Python312\python.exe -X utf8` 直接运行：

- 新增 `tools/test_native_snap_layout_offline.py`：**9/9 OK**（0.64s）。覆盖 WIN32 常量、offscreen 不声称原生风格、标题装饰/空白为 caption、主题控件与关闭/最小化按钮仍 client、最大化按钮唯一 HTMAXBUTTON、底部状态文字 caption、QSizeGrip 非 caption、8 方向 resize 不变、越界0、`toggle_max` 不信任过期标志、`WindowStateChange` 同步。
- `tools/test_gui_layout_offline.py`：**6 tests OK**（27.7s）。
- `tools/test_native_title_icon_offline.py`：**8 OK**（7.4s）；含 offscreen brand icon→TitleBar fallback拖动保留。
- `tools/test_native_theme_entry_offline.py`：**10 OK**（14.9s）。
- `tools/test_native_theme_offline.py`：**9 OK**（4.8s）。
- 修改了 `tools/test_native_theme_real_window.py` 的原先“必须没有 WS_THICKFRAME”断言：新契约应是无 CAPTION/SYSMENU、但必须有 THICKFRAME+MAXIMIZEBOX；DWM ext==rect、圆角/控件/暗亮主题的其余检查保持。**此真实 WebEngine 主题大测试未在本机完整运行**：系统 Python 无 `PySide6.QtWebEngineWidgets`，报告提到的独立 WebEngine venv 路径不存在；只做了语法检查和离线主题回归，不能声称它已全绿。暗色 native-only 真窗口已由本报告§4实点；亮色切换逻辑未在本轮另行实点，仅离线测试通过。
- 证据日志：`F:\bsp\_research\csp-snap-layout-evidence-20261231\test-native-snap-offline.log` 与 `regression-*.log`。

## 5. 回滚与限制

- **回滚代码**：本分支尚未合并；不想要改动时 `git -C F:\bsp\silverpalace worktree remove F:\bsp\_research\csp-snap-layout-20261231`（先保存提交）或丢弃分支 `feat/csp-native-snap-20261231`。主工作树从始至终未改。
- **回滚系统任务栏**：已回到原生底部；若未来再次误切顶部，只需原生设置位置点回底部。本分支代码完全不读写任务栏设置。
- **未覆盖/边界**：只在主屏 2560×1440、125% DPI 真点；未另测副屏/不同 DPI 缩放/不同 Windows 构建/触控笔。纯 offscreen不能证明系统 Snap，本报告真实验收靠§4的真实 main window + OS 输入与截图。没有自写贴靠浮层或伪造 Windows UI。用户若要求触碰实际运行中的正式 CSP 进程（旧已启动版本不会热加载本分支），需由 lead 合并并重启发布；本分支不重启、不替换用户正在使用的程序。没有 push、没有碰游戏输入锁或项目正式配置。
- **已知设计**：底部状态栏作为原生 caption 后，单击已激活窗口的 caption 不会“最小化”（普通原生标题栏也如此；单次点击只用于激活/拖动，双击 caption 为 Windows 默认最大/还原手势）。最小化请用自绘最小化按钮，实测正常；这是按用户“像原生标题栏一样拖动/顶部出栏”做的正确语义，没有把 caption 单击伪造成最小化按钮。

## 6. 后续勘误（2027-01-01）：原生样式合同补入 WS_MINIMIZEBOX

v1.5.0 本报告 §3.1/§4 的两位样式 `WS_THICKFRAME | WS_MAXIMIZEBOX`（`0x96050000`）对 Snap 足够，但对 Windows 任务栏应用按钮不完整：`FramelessWindowHint` 同时清掉了 `WS_MINIMIZEBOX (0x00020000)`，导致点击**已激活** CSP 的任务栏按钮被 Explorer 吞掉、无法最小化（最小化态点击恢复仍可用，自绘最小化按钮也不用该位）。修复分支 `fix/taskbar-minimize-20270101` 在 `gui/win_native_frame.py` 的必补位加入 `WS_MINIMIZEBOX`，真实 HWND 变为 `0x96070000`（最小化态 `0xb6070000`、最大化态仍三位齐全）；仍无 `WS_CAPTION/WS_SYSMENU`，`WM_NCHITTEST`/`HTCAPTION`/`HTMAXBUTTON`/边缘缩放/`toggle_max`/主题逻辑均未改。上文本报告保留为 v1.5.0 当时实测记录；新合同、真实任务栏物理点击前后消息与回归退出码见 [`RESEARCH_CSP_TASKBAR_MINIMIZE_20270101.md`](RESEARCH_CSP_TASKBAR_MINIMIZE_20270101.md)。最小化/还原仍可用自绘按钮或 tray 的显示路径；任务栏按钮现在与标准 Windows 应用一致：后台首次点击激活/置前，已激活点击最小化，最小化后点击恢复。