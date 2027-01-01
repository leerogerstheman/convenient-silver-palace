# CSP 任务栏应用按钮无法最小化已激活主窗口：诊断与修复（2027-01-01）

- 分支/worktree：`fix/taskbar-minimize-20270101`，`F:\bsp\_research\csp-taskbar-minimize-20270101`，基线 `main@3fea4fb`（v1.5.1 后一个加固提交）。
- 范围：只改本 worktree 的 `gui/win_native_frame.py`、`gui/qt_app.py`（仅注释）、测试、`.gitignore` 与文档；未 push、未部署、未升版本、未重启或修改安装版 v1.5.1、真实 `config.json`、真实账本或游戏，未做任何实机游戏输入。
- 结论先行：**根因是 Win32 `GWL_STYLE` 缺少 `WS_MINIMIZEBOX (0x00020000)`。** Qt 的 `FramelessWindowHint` 会清掉它；v1.5.0 的原生 Snap 加固只补了 `WS_THICKFRAME | WS_MAXIMIZEBOX`，漏了最小化框位。Explorer 对“已激活应用”的任务栏按钮点击依赖这个样式位才会投递 `WM_SYSCOMMAND / SC_MINIMIZE`；缺位时点击被 shell 吞掉，HWND 收不到任何消息。最小化后的任务栏按钮恢复走另一路径，不需要该位，所以出现“能从任务栏恢复/点到前面，却不能从任务栏最小化”的不对称。

## 1. 涉及代码与消息合同

- `MainWindow.__init__`：`setWindowFlags(Qt.FramelessWindowHint | Qt.Window)` + `WA_TranslucentBackground`，主窗口是自绘圆角 Qt 顶层。
- v1.5.1 的 `gui/win_native_frame.enable_native_snap_frame()` 在 Qt show 后把顶层 `GWL_STYLE` 从 Holo 基线 `0x96000000` 补到 `0x96050000`：有 `WS_THICKFRAME (0x40000)`、`WS_MAXIMIZEBOX (0x10000)`，**没有 `WS_MINIMIZEBOX (0x20000)`**；同时没有也不应添加 `WS_CAPTION/WS_SYSMENU`。
- `gui/qt_app.MainWindow.showEvent`、`_ensure_native_snap_frame`、`WindowStateChange` 的 0ms 回调及 `_reapply_titlebar` 的延迟重放负责在 Qt 样式同步后幂等重确认；`nativeEvent` 只在 `WM_NCHITTEST` 返回 caption/边缘/`HTMAXBUTTON` 并转发最大化按钮的 NC 点击，不拦截任务栏激活点击、`WM_SYSCOMMAND`、`WM_SIZE` 或 `WindowStateChange`。
- 自绘标题栏最小化按钮是普通客户端 `QPushButton`，`clicked -> MainWindow.showMinimized()`；它不需要 `WS_MINIMIZEBOX`，所以 v1.5.1 中自绘按钮一直可用，进一步掩盖了任务栏路径的问题。自动任务结束后走同一 `showMinimized()`；恢复/托盘显示走 `restore_window()`（`showNormal/raise_/activateWindow`）。

## 2. 真实 Windows QPA 隔离诊断

方法：从本 worktree 用 `D:\Python312\python.exe -X utf8` 启动独立 scratch 探针（不在仓库内），真实 `QT_QPA_PLATFORM=windows`（Qt 6.12.1，系统 DPR 1.25），加载**未修改/修改后的真实 `gui.qt_app.MainWindow`**。临时 `config.PATH` 位于证据目录；`SP_GUI_TEST=1`、禁热键、禁托盘、停掉 `t_status/t_preview/t_sched/t_logs`，窗口标题改为 `CSP Taskbar Minimize Probe - OWN TEST`，不触发任务/游戏。探针用 `WM` 跟踪与 Qt `changeEvent`/Win32 `GetWindowPlacement/IsWindowIconic/GetWindowLongPtr` 周期落盘。证据目录：`F:\bsp\_research\csp-taskbar-minimize-evidence-20270101`（`baseline2/` 为原代码，`fixed/` 为修复后代码；均不进入提交）。

真实任务栏按钮位置用只读 UIA 枚举确认：主屏底部 `Shell_TrayWnd` 的 Python 探针按钮 rect `(1555,1380)-(1610,1440)`，中心物理像素 `(1582,1410)`；安装版 `ConvenientSilverPalace` 是另一枚按钮（rect `(1390,1380)-(1445,1440)`），从未点击、关闭、重启或修改它。探针未使用隐藏/`hide()`；最小化后 HWND 仍 `IsWindowVisible=true`、Qt `isVisible=true`，任务栏按钮保留（真实点击可恢复即为证）。

真实指针操作：桌面为多对话共享，其他输入曾在我们分离的 `SetCursorPos`/`mouse_event` 调用之间移动光标，造成最初几次试点的 `cursor_after` 漂移，故丢弃并改用**单个 `SendInput` 数组原子提交绝对移动+左键按下+抬起**，进程先 `SetProcessDPIAware()` 并按物理虚拟屏归一化。仅在数组确实落在任务栏按钮、命中探针自绘按钮或探针处于前台时计入；多次真实点击后立即读取到探针 `IsIconic=true`。未改系统任务栏设置，未向 CSP 伪造鼠标消息替代真实点击。指针/前台偶发被其它进程切换的原始痕迹保留在证据目录，不当作修复失败。

### 2.1 修复前基线（`baseline2/events.jsonl`、`baseline2/state_*.json`）

基线真实 HWND `0x2a11ec`（PID 26380）：`style=0x96050000`、`exstyle=0x80100`，可见、普通态、非最大化。

| 真实操作 | 实际收到的消息 / 状态 | 结论 |
|---|---|---|
| 探针已激活（前台）时，真实左键点击探针的 Windows 任务栏按钮中心 `(1582,1410)` | **探针事件文件追加字节数 0**：没有 `WM_SYSCOMMAND`、`WM_SHOWWINDOW`、`WM_SIZE`、激活变化；`IsIconic=false`、`style=0x96050000`，Qt/进程仍 active、normal、visible。 | 点击已到达任务栏按钮（光标悬停白色按钮态），但 Explorer 因缺 `WS_MINIMIZEBOX` 根本不向窗口投递最小化请求；“已激活时点任务栏无效”。 |
| 基线自绘最小化按钮，真实左键点击物理中心 `(2039,415)` | 窗口收到 `WM_LBUTTONDOWN`/`WM_LBUTTONUP`；Qt `showMinimized` 后 `WM_WINDOWPOSCHANGING → WM_WINDOWPOSCHANGED → WM_MOVE → WM_SIZE(wParam=1,SIZE_MINIMIZED)`；`IsIconic=true`、`style=0xb6050000`、`showCmd=2`、rect parked `(-32000,-32000,-31801,-31966)`、`isVisible=true`、Qt `isMinimized=true`。 | 自绘按钮走客户端路径，一直正常；与任务栏路径不同。 |
| 基线已最小化时，真实点击任务栏按钮 | 探针被恢复：Qt 事件 `WindowStateChange`/activation、`WM_WINDOWPOSCHANGED`、`SC_RESTORE`，回到 `rect=(925,375)-(2175,1225)`、`style=0x96050000`、`IsIconic=false`，Qt active/visible。 | 从任务栏恢复不依赖缺失位，所以用户能“点回最前”。 |
| 恢复/激活后再次真实点击任务栏按钮 | 再次 **0 个窗口消息**，状态仍 normal/visible/style `0x96050000`，无最小化。 | 标准“已激活按钮再点即最小化”失效可稳定复现。 |
| 仅用外部 `SetWindowLongPtrW(GWL_STYLE)` 给同一探针补 `0x20000`（不改其他代码），`0x96050000 → 0x96070000`，随后真实点击任务栏按钮 | 当探针在前台时点击：先见正常激活事件，随后收到 **`WM_SYSCOMMAND wParam=0xf020 lParam=0, SC_MINIMIZE`**，紧接 `WM_WINDOWPOSCHANGING/WM_WINDOWPOSCHANGED/WM_MOVE/WM_SIZE wParam=1 SIZE_MINIMIZED`；`IsIconic=true`、`style=0xb6070000`、`showCmd=2`、parked rect、Qt `isMinimized=true`、visible=true。 | 单补这一位即足以恢复 Explorer 的激活点击最小化路径，确认根因。external-style trial1/trial2 与 `state_after_fixed_second_minimize_click.json` 等为证。 |
| 补位后最小化态真实点击任务栏按钮 | `SC_RESTORE (0xf120)`、`WM_SIZE wParam=0 SIZE_RESTORED`，恢复原 rect、style `0x96070000`。 | 最小化/恢复切换可往返；补位不影响恢复。 |

### 2.2 修复后（`fixed/events.jsonl`、`fixed/state_*.json`）

修复后由真实 `MainWindow.showEvent` 自身完成补位：探针 HWND `0x1311ee`（PID36308），`style=0x96070000`、`exstyle=0x80100`、初始 rect `(925,375)-(2175,1225)`；`_native_frame.applied=true`、`required_bits=0x70000`、无错误。

| 场景 | 真实操作 | 实际消息 / 最终状态 |
|---|---|---|
| 任务栏激活点击最小化（第一次） | 先真实点击探针任务栏按钮使此前台（或 `SetForegroundWindow` 后确认 `GetForegroundWindow==探针`），同一原子输入点击 `(1582,1410)` | `t=27540.95ms WM_SYSCOMMAND w=0xf020 l=0x0 (SC_MINIMIZE)`；`t=27544.66 WM_SIZE w=0x1 SIZE_MINIMIZED`；Qt `qt_hide/report WindowStateChange isMinimized=true,isVisible=true`。最终 `IsIconic=true`、`style=0xb6070000`、`showCmd=2`、rect parked、visible=true、Qt minimized=true、boxed `state_02_after_active_taskbar_click_minimized.json`。 |
| 最小化态真实点击任务栏恢复 | 不强制前台的纯原子点击 `(1582,1410)` | `t=37214.31 WM_SYSCOMMAND w=0xf120 l=0x0 SC_RESTORE`；`t=37216.51 WM_SIZE w=0x0 SIZE_RESTORED`；`IsIconic=false`、`style=0x96070000`、`showCmd=1`、rect 精确回 `(925,375)-(2175,1225)`、Qt visible=true、minimized=false、active=true、前台=探针。`state_03_after_taskbar_restore_click.json`。 |
| 恢复后再次成为激活窗口并真实点击任务栏按钮 | 再次原子点击 `(1582,1410)`（已恢复且前台） | `t=58650.96 WM_SYSCOMMAND SC_MINIMIZE`；`t=58654.75 WM_SIZE SIZE_MINIMIZED`；`IsIconic=true`、`style=0xb6070000`、visible=true、Qt minimized=true。`state_05_after_restored_then_active_click_minimized_again.json`。 |
| 再次从任务栏恢复 | 纯原子点击同一按钮 | `t=71303.6 SC_RESTORE`、`WM_SIZE SIZE_RESTORED`；图标态解除，normal rect/style 恢复，可见。`state_06_restored_again.json`。 |
| 自绘最小化按钮回归 | 恢复普通态后真实左键点击自绘 `—` 物理中心 `(2039,415)` | `t=81114.19 WM_LBUTTONDOWN`、`t=81114.76 WM_LBUTTONUP`；`t=81122.96 WM_SIZE SIZE_MINIMIZED`；Qt minimized=true、visible=true；`IsIconic=true`、`style=0xb6070000`、visible=true、showCmd=2。`state_08_after_self_drawn_min_button_click.json`。 |
| 后台态首次点击任务栏（标准多窗口语义） | 探针非前台时真实点击其任务栏按钮 | 事件只有激活/窗口位置变化与 Qt active=true，没有 `SC_MINIMIZE`；首次点击只把该应用带到前台，随后已激活再点才最小化（见本节上表实测）。这符合标准 Windows 任务栏行为，并非回归。共享桌面其他输入随后又切走前台，原始 `fixed/events.jsonl` 保留。 |

`fixed/events.jsonl` 中日志时间戳为探针自启动毫秒；`state_*.json` 为对应落盘快照。探针及所有自建输入脚本均为 scratch，实验结束后已终止自建探针进程。全程未触碰真实 config/账本/游戏/安装进程。

## 3. 修复实现

- `gui/win_native_frame.py`：新增 `WS_MINIMIZEBOX=0x00020000`、`NATIVE_FRAME_STYLE_BITS=WS_THICKFRAME|WS_MAXIMIZEBOX|WS_MINIMIZEBOX` 与纯函数 `native_frame_style(style)`；`enable_native_snap_frame()` 用其幂等 OR 三位并校正样式、`SetWindowPos(SWP_FRAMECHANGED|NOMOVE|NOSIZE|NOZORDER|NOACTIVATE)`，校验三位都在；诊断增加 `required_bits=0x70000`。仍不设置 `WS_CAPTION/WS_SYSMENU`，不绘制原生按钮；保留原有 `showEvent/WindowStateChange/延迟重放` 重确认，Qt 最小化/还原改写样式后也能保留位。
- `gui/qt_app.py`：只更新 `_ensure_native_snap_frame` 与 `nativeEvent` 注释说明第三位的任务栏合同；不改窗口 flags 初始化、不改 `nativeEvent` 消息处理、`showMinimized/showNormal/restore_window/raise_/activateWindow`、自绘按钮、Snap hit-test、主题、自动最小化、托盘逻辑。
- 未使用 `hide()` 或 `setWindowFlag(Qt.WindowMinimizeButtonHint)` 触发 Qt 重建 HWND；直接补标准非客户样式位避免任务栏按钮丢失或 Qt 窗口重建风险。

## 4. 回归测试与真实退出码

环境均为 `D:\Python312\python.exe -X utf8`，仓库根/本 worktree运行；PowerShell 将 unittest 的 stderr 进度显示成 NativeCommandError 不影响真实退出码，下表记录实际 `EXIT`。

| 测试 | 实际退出码 | 结果 |
|---|---|---|
| 新增 `tools/test_taskbar_minimize_real_window.py -v` | **0** | `Ran 3 tests in 2.304s`，OK（复跑日志见证据目录）。真实 Windows QPA 子进程临时配置(无托盘/热键/真实任务)：①实时 HWND `style` 同时含 `WS_THICKFRAME|WS_MAXIMIZEBOX|WS_MINIMIZEBOX`，无 `WS_CAPTION/WS_SYSMENU`，无 owner，`native_frame.applied=true`；②向子进程真实 HWND 投递真实任务栏点击修复后实际到达的 `WM_SYSCOMMAND SC_MINIMIZE`→断言 `IsIconic=true`、visible=true、`showCmd=2`、parked rect、Qt minimized/visible、style 三位仍在；`SC_RESTORE`→断言 normal rect 精确还原、`showCmd=1`、visible、Qt minimized=false；连做两轮；③真实 QPA 中自绘最小化按钮 `.click()`、`restore_window()`、自绘最大化再还原、`showMinimized()` 自动最小化路径与恢复均通过并保持样式合同。 |
| `tools/test_native_snap_layout_offline.py -v`（扩展） | **0** | `Ran 10 tests in 0.582s`，OK（复跑日志见证据目录）。原 9 项全部保留并新增 `test_native_frame_style_includes_taskbar_minimize_box`：常量/组合含 `WS_MINIMIZEBOX=0x20000`；实际基线 `0x96000000`→`0x96070000`，旧两位 `0x96050000`→`0x96070000`，幂等、保留未知位、不添加 CAPTION/SYSMENU；offscreen `required_bits=0x70000`；原有 offscreen 自绘按钮、caption/HTMAXBUTTON/Snap hit-test/resize 八向/`toggle_max` 状态同步等全部通过。 |
| `tools/test_native_theme_offline.py` | **0** | `Ran 9 tests in 4.286s`，OK（4.9s墙钟）。 |
| `tools/test_native_theme_entry_offline.py` | **0** | `Ran 10 tests in 13.558s`，OK（14.1s墙钟）。 |
| `tools/test_native_title_icon_offline.py` | **0** | `Ran 8 tests in 6.193s`，OK（6.6s墙钟）。 |
| `tools/test_gui_layout_offline.py` | **0** | `Ran 6 tests in 26.867s`，OK（27.5s墙钟）。 |
| `tools/test_native_theme_real_window.py`（仅更新契约与语法） | py_compile **0**；未实跑 | `D:\Python312` 的检查 `import PySide6.QtWebEngineWidgets` 实际 **EXIT=1**：`ModuleNotFoundError: No module named 'PySide6.QtWebEngineWidgets'`；报告提到的 `F:\bsp\_research\webengine-spike\venv\Scripts\python.exe` 不存在。只把 `_window_meta` 加 `ws_minimizebox` 并把断言扩为三位+仍无 CAPTION/SYSMENU；**不声称该 WebEngine 大测试已运行或全绿**。 |

测试日志在证据目录根 `test_taskbar_minimize_real_window.log`、`test_native_snap_layout_offline.log`、`test_native_theme_offline.log`、`test_native_theme_entry_offline.log`、`test_native_title_icon_offline.log`、`test_gui_layout_offline.log`。无既有基线失败被当成通过；未运行的测试明确列出。

## 5. 任务栏按钮与通知区域托盘的区别 / 边界

- 用户所说“屏幕下方状态栏里的脚本图标”在实测任务栏上就是 **Windows 任务栏应用按钮**（`Taskbar.TaskListButtonAutomationPeer`）；已按标准交互修复：非激活点击先激活窗口，已激活点击最小化，最小化后再点恢复。没有把任务栏按钮点击映射成托盘单击。
- 系统托盘通知区（右下角溢出/图标）是另一套机制：v1.5.1 代码 `tray.activated` 只在 `QSystemTrayIcon.Trigger` 调 `restore_window()`，右键菜单“显示窗口”同样恢复；这是显示语义，本轮未改，也不应顺手把托盘单击/双击变成最小化。隔离探针为免与已有安装版产生第二个托盘通知图标而禁用了托盘；托盘回归仅靠代码审阅（未改该路径）和 `restore_window()` 真窗口回归，未对真实用户通知区注入点击。
- 未直接物理点击安装版 v1.5.1 的任务栏按钮（避免干扰用户正在运行的应用）；安装版只读样式为 `0x96050000` 与基线探针一致，修复后的 `0x96070000` 由同源代码新进程实测。安装版需 lead 重新构建/部署后才获得修复。
- 真机 post-fix 未重新做拖到顶 Snap 栏/半屏吸附的物理鼠标拖动（桌面共享输入竞争大）；该项旧行为由原有未改的 `WM_NCHITTEST` 路径、offscreen Snap 10 项、real QPA 新测试断言三位仍在/无原生边框、以及修复后真实最大化按钮/最小化/恢复实测共同保护。半屏/任务栏固定等系统交互无代码改动，残余风险低但非本轮重新录像级验证。多显示器异 DPI、不同 Windows 版本任务栏实现未测试；本机 Windows 11 + Qt 6.12.1 实测。未 push、未部署、未升版本。
