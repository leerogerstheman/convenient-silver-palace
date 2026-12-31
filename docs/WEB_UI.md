# 本地 HTML 前端（可选迁移层 · 六页总装）

> 状态：六个页面均已接入真实 `MainWindow`。**不设置开关时仍是完整原生 Qt Widgets UI**，不会导入 `PySide6.QtWebEngine*` / `gui.web_host` / `gui.web_pages`，也不会创建 WebEngine 进程。无 WebEngine 的环境（如只装 `PySide6-Essentials`）默认照常启动；即使设置了开关也会逐页回退原生并记录 warning。
>
> **2026-12-31 原生背景补充：** 现在不设置 `SP_WEB_UI` 也能使用自定义图片背景：默认原生六页由 `gui/native_backdrop.py` + `gui/native_appearance.py` + `MainWindow/ qt_theme` 提供同样的六键能力，入口是原生设置页「界面外观」卡片，与这里的 Web 实现共用 `sc/ui_backdrop.py` 校验/限制、同一组 `ui.background_*` 配置和同一 `config.save` 回滚 helper。Web 侧行为、API、白名单与测试保持兼容（保存后还会通知原生层刷新）；下面各节关于「仅可选 Web」的旧描述保留作历史实现记录，以本节和 `docs/CONFIGURATION.md` 为准。详见 `docs/THEMES.md` 的原生背景补充与 `docs/CHANGELOG.md`。

## 1. 启用方式

```powershell
# PowerShell：只把指定页面切到本地 HTML；重启程序后生效
$env:SP_WEB_UI = "overview"                 # 单页
$env:SP_WEB_UI = "logs,daily,settings"      # 多页
$env:SP_WEB_UI = "all"                      # 六页全开
$env:CSP_WEB_UI = "gacha"                   # 等价别名（SP_WEB_UI 优先）
python gui_launcher.py                      # 或原有运行/打包方式
```

- 页面键：`overview`（0）、`daily`（1）、`gacha`（2）、`independent`（3）、`logs`（4）、`settings`（5）；也接受分号/空格分隔、大小写混合。
- `all` / `ALL` 展开为全部六页；`off` / `0` / `none` / `false` / 未知值忽略。`SP_WEB_UI` 与 `CSP_WEB_UI` 同时设置时取 `SP_WEB_UI`（即使它是 `off`）。
- 环境变量只影响本次进程，不写 `config.json`，不改默认值；原有托盘、F8、F5/F6、定时器、原生页控件全部保留。
- 页面按需懒加载：只有真正进入某个已启用页面时才构造它的 host/bridge。`overview` 是首页：启用它时程序启动即进入 HTML 概览（而不是先显示原生概览）。
- 任一页面构造/加载失败：该页从本次会话的启用集合移除，隐藏该 host，立即显示 `QStackedWidget` 中保留的原生页并写 `warn` 日志；其他页面不受影响。日志页保留隐藏的旧 host/bridge 引用用于诊断与 `_render_logs()` 回退。
- 切回原生页：`goto(idx)` 会隐藏所有 web host 并 `stack.show()`；`SP_WEB_UI` 未包含的页面永远走原生。再次进入同一页复用已加载 host，不重复建 profile/channel。
- `settings` 的语言修改仍按原语义“保存后重启生效”，不在运行中热切全局 `i18n`，避免 web 页与原生壳/任务语言不一致。

## 2. 页面 → 真实接线

| 键 | 入口（附 `?theme=dark|light` 启动提示） | Channel 对象 | Bridge / Controller | Host |
|---|---|---|---|---|
| overview | `csp://app/overview.html` | `cspOverview` | `OverviewWebBridge(MainWindow)`：读 `bridge.log/busy/frame/progress/status/stopped`，动作 `do_launch_game / do_selftest / do_daily / do_dry / request_stop` | 通用 `WebPageHost` |
| daily | `csp://app/daily.html` | `cspDaily` | `DailyWebBridge(MainWindow)`：完整 canonical plan 校验/持久化、`start_run` → **`MainWindow.daily_start(plan, dry)`**、保存后 **`MainWindow.daily_on_saved(plan)`**、`request_stop`；`on_log` 实时转发 | 通用 `WebPageHost` |
| gacha | `csp://app/gacha.html` | `cspGacha` | `GachaWebBridge(NativeGachaController(MainWindow))`：刷新 `do_gacha`、导出/导入 JSON/CSV 走原生对话框与 `tasks.gacha`；`refresh_gacha()` 末尾 `notify_updated(...)`，原生 OCR/导入完成会推 `gacha_updated` | `GachaWebHost`（保留原加固实现） |
| independent | `csp://app/independent.html` | `cspIndependent` | `IndependentWebBridge(IndependentControllerAdapter(MainWindow))`：`describe/set_route/execute/stop`，动作经 `win.run_bg(...)`，路由勾选写 `cfg["routes"]` 并同步原生 `route_boxes` | `IndependentWebHost`（保留原加固实现） |
| logs | `csp://app/logs.html` | `csp` | `WebUiBridge(MainWindow)`：环形 3000 条、50ms 批量推 `log_batch`、清空/导出/打开目录；启动从 `_log_buf` 种子回放 | `LogsWebHost`（`WebPageHost` 薄子类） |
| settings | `csp://app/settings.html` | `cspSettings` | `SettingsWebBridge(MainWindowSettingsController(MainWindow))`：快照、校验保存、清理确认、浏览启动器、打开固定目录、`launch_game`（`do_launch_game`） | 通用 `WebPageHost` |

核心文件：

| 文件 | 作用 |
|---|---|
| `gui/web_host.py` | 通用 `WebPageHost`：独立 off-record `QWebEngineProfile`、每实例只读 `csp://app` 白名单 handler、拦截器、导航白名单、每页独立 `QWebChannel`；`PAGE_FILES/PAGE_ENTRIES/PAGE_OBJECTS`；挂载 `cspTheme` + 该页业务 bridge；按 `ui.theme` 选深/浅背景与入口 query；`LogsWebHost` 兼容子类。收尾新增生命周期预览释放：`loadStarted` 触发 `_on_page_load_started()`，`closeEvent` 与 `destroyed` 直接调用桥的幂等 `pause_preview(reason)`；无该方法的其他页 bridge 自动跳过。 |
| `gui/web_pages.py` | 纯延迟页面工厂 `build_web_page(key, win)`：桥/适配器/控制器/host 的真实构造；不 import WebEngine，只有被 `MainWindow` 懒调用时才加载各页模块 |
| `gui/qt_app.py` | 六页映射、`web_ui_pages()`、`goto()` 分发/隐藏/回退、`_ensure_web_page(idx)`、`_on_web_page_load_state`、`on_log` 转发日志与每日、`daily_start`、`daily_on_saved`、`refresh_gacha` 通知；保留旧日志兼容属性。原生侧新增 `MainWindow._theme_controller/_native_theme`、`_apply_native_theme()`、`_on_theme_controller_changed()`、动态角色/状态/gacha/日志重着色与 DWM 调用；纯原生模式仍不导入 WebEngine。 |
| `web/*.html/css/js` | 六页静态资源（含 earlier copy-pass 精简后的稳定文案）；`web/qwebchannel.js` 是带 CSP 补丁的 vendored Qt 调度器（见 §2.1），`overview.js` 不再在 `pagehide` 发预览释放 RPC |
| `web/backdrop.css` / `web/backdrop.js` | 并行落地的本地背景外观运行时；六个页面均已加载，设置页由 `CspBackdrop.mountSettings` 挂载“界面外观”区 |
| `web/csp_theme.css` / `web/csp_theme.js` / `web/csp_theme_light_<page>.css` | 白天/黑夜主题运行时与六页浅色覆盖样式；`csp_theme.js` 同步在 `<head>` 加载，按 URL `?theme=` 在首帧前设置 `data-theme`；切换控件的夜间/白天标签随 `document.documentElement.lang` 本地化（EN: Dark/Light） |
| `tools/theme_build.py` / `tools/theme_tokens.json` | 主题生成器（仅标准库）与设计 token/手写补丁；`python tools/theme_build.py --out <临时目录>` 可从当前页面 CSS 逐字节重建六份 `csp_theme_light_<page>.css`，从不改暗色原稿；已纳入版本管理 |
| `gui/web_backdrop.py` / `sc/ui_backdrop.py` | `BackdropBridgeMixin`（给各页桥增加只读 `get_appearance`/`appearance_changed`）与有界本地图片缓存；由各桥自行继承，不新增 channel 对象 |
| `gui/web_theme.py` | `ThemeController`（持久 `ui.theme` = `dark`/`light`，经 `sc.config.save` 写盘、失败回滚）、`ThemeBridge`（`get_theme` / `set_theme` / `themeChanged`）、`attach_theme` / `theme_files` / `themed_entry`；控制器挂在真实窗口 `_csp_theme_controller`，`MainWindow` 与所有 Web host 共用；`ThemeBridge` 注册受控 `cspTheme`，各页 open 时同步主题广播 |
| `gui/qt_theme.py` / `gui/assets/chevron_light.png` | 原生 Moonlit/Daylight 的 QSS、语义色板、QPalette、DWM 标题栏属性 helper；亮色 PNG 是 `QComboBox::down-arrow` 实际资源；`spec` 原有 `gui/assets` 整目录 datas 已收集它，本次不改 spec、不重建包 |
| `sc/i18n_catalog.py` | 日志页新增源键英文词条（其他页自带上/中英词典或 bridge 标签） |
| `ConvenientSilverPalace.spec` | 显式收集 34 个白名单 web 资源 + 全部懒加载桥/宿主隐式导入（含 `gui.web_backdrop`/`gui.web_theme`/`sc.ui_backdrop`）；移除 DevTools/debug pak/无关 locale；不整目录打包 `web/` |

### 关键行为补充

- **每日页**：`daily_start(plan, dry)` 直接用桥已校验并落盘的 canonical plan 启动，`run→_start_plan→run_bg("每日任务")`、`dry→run_bg("干跑分析")`，不再从原生控件二次收集（避免丢 `hotel_cfg.team_mode/team` 等只读字段）；返回 `{"accepted": true}`，未真正进入 busy 则返回 error，由桥判 `start_failed`/`not_started`，不假装启动。每日页保存后 `daily_on_saved` → `_load_daily_into_widgets()` 同步原生控件；`_load_daily_into_widgets` 现在用 `QSignalBlocker` 同步 `chk_sched`/`time_edit`，所以 `tick_schedule`（仍读原生控件）能看到页面上保存的定时开关/时间，不会出现“页面保存成功但到点不触发”。原生 F5/F6/托盘/单页动作仍走原路径。
- **抽卡页**：`NativeGachaController` 的导出/导入/刷新都走原 `tasks.gacha`；原生页面刷新后 bridge `notify_updated` 推送最新视图。新页面与原生页共用同一份存档路径（测试用临时合成存档替换 `tasks.gacha.load_history/save_history`，不碰真实数据）。
- **独立任务**：保留“不自动 UAC”的安全语义（需管理员动作在页面明确禁用并说明原因）；`set_route` 成功同步原生复选框；任务线程通过既有 `run_bg` 管道，不直接碰页面。
- **日志**：`on_log` 写入 `_log_buf`，日志桥存在时追加环形缓冲，每日桥存在时也追加其 500 条摘要环；日志页启用期间原生 `QPlainTextEdit` 不再逐条重绘（回退时由 `_render_logs()` 从 `_log_buf` 重画）。键盘 F8 仍由原生处理并同步到概览/每日/独立状态。
- **外观背景**：六个 `*_bridge` 继承 `BackdropBridgeMixin`，页面 `*_bridge.js`/`gacha.js` 在 `window.CspBackdrop` 存在时绑定 `raw`，只增加只读外观查询 `get_appearance` 与通知 `appearance_changed`，不开放配置/文件/窗口对象；设置页新增“界面外观”区（背景图本地路径、透明度、铺放方式、确认保存/实时预览），由 `SettingsWebBridge` 的 `get_appearance_settings/preview_appearance/save_appearance/choose_background` 与 `BackdropService` 支撑，图像只在内存中缓存为有界 data URL，不写日志/不上传。
- **白天/黑夜主题**：`MainWindow.cfg['ui']['theme']`（默认 `dark`）经同一 `ThemeController` 持久化；每个 host 从该共享控制器取页面背景色与 `csp://app/<page>.html?theme=dark|light` 首帧提示；切换控件由 `csp_theme.js` 生成，经 `cspTheme.set_theme` 写盘并由 `themeChanged` 广播，所有已打开页面即时更新 `data-theme`。`MainWindow` 也订阅同一 `changed`，所以 Web 内点击成功会立刻更新已创建的原生外壳；纯原生调用同一 controller 也更新原生并广播到已打开页面。保存失败不发 `changed`：Web 发起页从乐观上色回滚并标 `data-csp-theme-persist=error`，原生保持上次确认主题；重启按保存的 `ui.theme` 冷启动（纯原生无 WebEngine 也尊重 light）。`qt_theme.apply_app_theme`、原生控件/动态角色覆盖与对比度见 `docs/THEMES.md`。

### 2.1 概览重载竞态：根因、修法与 QWebChannel 边界

**现象与根因。** 旧版概览页在 `pagehide` 里调用异步 `cspOverview.setPreviewActive(false)`，本意是离开页面时释放预览。Qt WebEngine 的一个 `QWebEnginePage` 在其整个生命周期共用同一个 `qt.webChannelTransport` 和同一个原生 `QWebChannel`；每次 `reload()` 或导航却会建新 JS realm，vendored `qwebchannel.js` 的 `execId` 又从 0 重新计数，`execCallbacks` 也重新为空。旧文档的 `setPreviewActive(false)` 请求已经发给原生桥，释放动作仍会执行；其响应回来时，transport 已把消息交给新文档的 `QWebChannel`。如果新文档还没建到同号回调，就在 vendored `handleResponse` 里出现 `Uncaught TypeError: channel.execCallbacks[message.id] is not a function`；如果新文档的初始化/业务请求已经占用了同号回调，则会用旧预览请求的响应去兑现一个无关的新 Promise（本轮基线实测：旧/新文档第一请求都是 id 1，旧响应直接错误触发了新回调）。因此这不是“预览帧发太多”或单纯 console 噪声，而是跨文档响应串台；只在前端 `catch`、只把预览关掉，或只压掉 console 报错，都不是正确修复。

**分层修法（职责分离，不吞业务错误）。**
1. **去掉自制的迟到响应源头**：`web/overview.js` 删除 `pagehide` 的异步 RPC；`OverviewWebBridge.pause_preview()` 加同一 `_lock` 幂等释放，`WebPageHost` 在 `QWebEnginePage.loadStarted`、宿主 `closeEvent`、`QWidget.destroyed` 同步调用，`stop()` 也清空预览态。重载开始即停止新预览帧（`_on_frame` 原有门控不动）；不广播状态，因为新文档尚未监听，它就绪后照常 `get_snapshot` 并 `setPreviewActive(true)` 自行恢复。`visibilitychange` 的隐藏暂停/显示恢复、手动预览开关都仍走原 `set_preview_active`，未被禁用或绕过。
2. **在 QWebChannel 调度器本身隔离跨文档响应**：`web/qwebchannel.js` 每个 channel 的起始请求 ID 从随机 4096-ID 槽取（共 523,776 槽，起始值 `<=0x7FEFF000`，后续分配仍在 2^31 内；优先 `window.crypto.getRandomValues`，否则 `Math.random`，两者异常才按时间降级）。旧/新文档通常在不相交槽中，迟到响应不会命中新回调。`handleResponse` 用自有属性且 `typeof === "function"` 检查，孤立/重复响应直接丢弃；正常响应先取回调、从表删除，再调用一次，正常页面调用语义不变。`init`/方法调用/信号注册等所有带回调的 `exec` 共用该 id 分配；信号投递格式与 `deleteLater` 等业务沙箱规则未改。

**为什么必须动 vendored 文件，是否有更局部做法？** 迟到消息由 `qt.webChannelTransport.onmessage` 送进 `QWebChannel.handleResponse`；响应体只有协议 id/data，没有“来源文档”字段。页面业务 JS 拿到的是已封装对象/Promise，无法在 vendored 分发前按文档代次拒绝消息；同一 transport 上再建 channel 也只会共享/争抢响应，不是隔离。只删除概览 `pagehide` 能消除这次已知自触发源，却不能防重载瞬间其它在途 `get_snapshot`、主题保存等任意 RPC；只加 `try/catch` 或只加存在性检查能消掉 TypeError，却仍可能在同号时悄悄调用错回调。故采用“源头移除 + 调度器两小层防御”的最小通用修法。更彻底但要改更多生产面的替代是：由原生 host 给每个新文档注入单调 generation token，或改 Qt C++ transport 按文档代次隔离响应；那能做成确定性隔离，但需跨所有页面/加载路径或自定义 Qt 构建，本项未采用。当前随机槽是概率隔离（每个在途旧回调约 1/523,776，非数学保证），孤立 ID 的忽略是确定性的；这一残余风险在 §7 明示。

**专门测试。** `tools/test_web_overview_reload_offline.py` 两层并举：QtQml `QJSEngine` 独立 realm 直接执行真实 `web/qwebchannel.js`（种子化随机数），断言槽范围/顺序分配、两文档不共享 id；旧文档孤立响应、未知 id、重复响应不抛错且不兑现新 Promise；旧文档的迟到 id 不触发新回调；新文档正确响应只触发一次并从 `execCallbacks` 删除；旧文档自己的正常回调仍可用。随后真实 WebEngine 反复重载：浅色启动/主题往返/背景保持、每轮预览自动恢复、隐藏暂停时帧数冻结、显示恢复、关闭释放、新 host 冷启，所有 console 条目为 0。


## 3. 安全边界

- **无端口、无外链**：`csp://app` 自定义 scheme（`SecureScheme|LocalScheme|LocalAccessAllowed`）只读 `web/` 白名单文件；无 HTTP/WS 服务、无 `file://`、无 CDN/远程字体/远程图片；CSS 中唯一 `url()` 是 `daily.css` 的 `data:image/svg+xml` 内联箭头。
- **每页独立最小权限**：每个 host 实例自带 profile/handler/interceptor/page/channel。handler 只返回该页白名单里存在的固定文件名；拦截器记录并阻止一切非白名单请求；`acceptNavigationRequest` 只允许本页 `csp://app/<entry>`（含主题 query）及同页白名单资源。gacha/independent 的专用 host 使用各自等价白名单（现均含 `backdrop.*`、`csp_theme.*` 与该页 `csp_theme_light_<page>.css`）。
- **每页独立 channel、只注册两个受控对象**：每页自己的业务 bridge（`csp` / `cspOverview` / `cspGacha` / `cspDaily` / `cspSettings` / `cspIndependent`）+ 主题功能新增的共享 `cspTheme`（`ThemeBridge`，仅 `get_theme` / `set_theme` / `themeChanged`，不能访问业务状态/配置/文件）。集成测试用 `QWebChannel.registeredObjects()` 实测每个 channel 键集合恰为 `{该页 bridge, cspTheme}`，两个值均为 bridge 实例，绝不是 `MainWindow`、`config`、任务对象；外观能力通过各业务 bridge 自身的只读 `get_appearance` 暴露，不再新增第三个对象。`deleteLater` 由各页 façade 客户端移除（gacha.js 内联处理）。
- **无常驻凭据/持久状态**：父级匿名 `QWebEngineProfile` → `isOffTheRecord()==True`、`NoPersistentCookies`、`MemoryHttpCache`；禁用 LocalStorage、剪贴板、弹窗、插件、全屏、ErrorPage、远程/本地文件互访、下载。
- **无调试端点**：`register_web_scheme()` 清除 `QTWEBENGINE_REMOTE_DEBUGGING`；生产代码不创建 DevTools 页面/端口、不写该环境变量、不嵌 HTTP/WS 服务器。DevTools/CDP 只存在于各页独立研究测试中，从未合入生产。gacha/independent 单测中的 `offscreen/playwright` 也不进入生产。
- **严格 CSP**：六页 meta 均为 `default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'none'; object-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none'`；无内联脚本/样式/事件属性、无 `eval/new Function/innerHTML`（仅注释中出现 `innerHTML` 字样）、无 localStorage/indexedDB/WebSocket。所有页面文本走 `textContent`，日志/任务/路由/外观名均按不可信文本处理（XSS 载荷单页测试覆盖）。
- **页面沙箱边界**：页面脚本只拿到白名单桥方法；Python 端每个参数做类型/范围/白名单校验，错误只回结构化 code，不回堆栈/绝对路径/异常文本（导出/导入路径只在原生对话框与适配器内部）。

## 4. 白名单（按页，仅必需文件）

| 页面 | HTML/CSS/JS | 共享/运行时 |
|---|---|---|
| logs | `logs.html/.css/.js`、`csp_bridge.js` | `qwebchannel.js`、`backdrop.css/js`、`csp_theme.css/js`、`csp_theme_light_logs.css`（10） |
| overview | `overview.html/.css/.js`、`overview_bridge.js` | 同上（`csp_theme_light_overview.css`，10） |
| gacha | `gacha.html/.css/.js`（无单独 façade，页内直接使用 `QWebChannel`） | `qwebchannel.js`、`backdrop.css/js`、`csp_theme.css/js`、`csp_theme_light_gacha.css`（9） |
| daily | `daily.html/.css/.js`、`daily_bridge.js` | 同上（`csp_theme_light_daily.css`，10） |
| settings | `settings.html/.css/.js`、`settings_bridge.js` | 同上（`csp_theme_light_settings.css`，10） |
| independent | `independent.html/.css/.js`、`independent_bridge.js` | 同上（`csp_theme_light_independent.css`，10） |

共 **34** 个受白名单约束并被 spec 显式收集的唯一文件（六页各 9–10 个，共享 `qwebchannel.js`、`backdrop.*`、`csp_theme.*` 与六份浅色覆盖样式）。静态审计确认 `web/` 恰为这 34 个文件、无未授权残留；每个页面的 HTML `<script src>`/`<link rel=stylesheet>` 恰好等于该页白名单；不存在引用未授权资源的页面。并行落地的 `backdrop.*` 与 `csp_theme.*` 均已接入宿主白名单、页面与打包清单。

## 5. i18n

- 语言来自全局 `sc.i18n`（启动时按 `config.ui.language` 或 `SP_UI_LANG` 解析，`settings` 保存后重启生效）。
- logs：`WebUiBridge.labels()` 从 `sc/i18n_catalog.py` 取英文；新增源键已入 catalog（`test_i18n_offline.py` 纳入 `gui/web_bridge.py`）；`logs.js` 本地 `EN_EMBEDDED` 兜底。
- overview：bridge 自带 `STRINGS` 中英对（190 词条），快照 `language/labels` 驱动静态与动态标签。
- gacha/daily/settings/independent：页面自带中英词典或 `EN_EXTRA`/`SETTINGS_EN`，快照 `language` + labels 驱动；每日表单、设置页、独立任务页的 `document.documentElement.lang` 随快照切到 `en`/`zh-CN`。
- 已保留 `_copy-pass` 对各页 HTML/JS 的文案精简（未恢复被删的冗余长文案/眉题）；页面测试中仅保留与新结构一致的断言。`copy-pass` 对 `logs.md` 等仍属“后端 labels 待实施建议”的条目未改业务提示/数值/API。
- 主题切换控件：`csp_theme.js` 按 `document.documentElement.lang` 切换英文 `Dark/Light/Light mode · Daylight Salon/Dark mode · Moonlit Salon/Interface appearance · Light or dark` 与中文“黑夜/白天…”；`MutationObserver` 监听 `<html lang>`，当各页在英文快照后把 `lang` 设为 `en` 时即时重绘标签（英文设置页实测无中文残留，除语言名“简体中文 (Chinese)”本身）。
- 已知边界：英文模式下任务后端动态结果（`tasks.runner.expected_text` 等）与部分任务日志原文仍可能为中文，这是现有后端语言边界；页面静态壳与所有页面自有标签已英文。

## 6. 验证（可复现）

环境（本项最终复验）：**只用隔离 venv `F:\bsp\_research\webengine-spike\venv\Scripts\python.exe`**（PySide6 6.12.1 系列；实际跑过 WebEngine/QtQml）。最终命令均从 `F:\bsp\_research\release-five\wt\native-ui` 执行，测试只用临时配置/合成数据/替换后台执行边界，不启动游戏、不点真实任务、不读写真实账号/`gacha_history`/`shots`/真实会话数据。下表 §6.1–6.4 为前序 Web 验收历史记录；本轮续跑实测汇总见 §6.5。

### 6.1 单页测试（集成后复跑全通过）

```powershell
cd F:\bsp\silverpalace
$py = "F:\bsp\_research\webengine-spike\venv\Scripts\python.exe"
& $py -X utf8 tools\test_web_bridge_offline.py           # 日志桥（原生解释器也可）
& $py -X utf8 tools\test_web_logs_offline.py              # 真实 MainWindow+WebEngine 日志页
& $py -X utf8 tools\test_web_overview_bridge_offline.py   # 12 通过
& $py -X utf8 tools\test_web_overview_ui_offline.py       # 209 真实 WebEngine 断言
& $py -X utf8 tools\test_web_gacha_bridge.py
& $py -X utf8 tools\test_web_gacha_static.py              # 74 静态（已更新为含 backdrop + csp_theme 运行时）
& $py -X utf8 tools\test_web_gacha_render.py              # 3278 渲染断言 / 20 截图（集成后最新通过值）
& $py -X utf8 tools\test_web_daily_offline.py
& $py -X utf8 tools\test_web_daily_ui_offline.py
& $py -X utf8 tools\test_web_settings_bridge_offline.py   # 24 通过
& $py -X utf8 tools\test_web_settings_ui_offline.py
& $py -X utf8 tools\test_web_independent_offline.py       # 22/22
& $py -X utf8 tools\test_web_independent_ui_offline.py    # 12/12（需可用 Chrome）
& $py -X utf8 tools\test_web_backdrop_offline.py          # 外观/主题混入与设置桥外观 API：17 通过
& $py -X utf8 tools\test_web_theme_offline.py             # 主题控制器纯逻辑：9 tests（白名单/读取/持久化/回滚/广播/单控制器）
```

> `test_web_overview_ui_offline.py` 的 209 项断言全部通过、`ui-test-report.json` 中 `ok=true`；该脚本沿用研究的 `taskkill /T` 自清 WebEngine 子进程，在本机进程退出码可能表现为 1（收尾方式所致，不是断言失败）。

### 6.2 新集成验收（真实 MainWindow / 真实 WebEngine）

```powershell
& $py -X utf8 tools\test_web_integration_offline.py --out F:\bsp\_research\final-accept-verify\integration-r2
```

脚本默认先做静态/打包审计，再为每个模式拉起独立子进程（隔离运行，互不串状态）：

| 模式 | 验证内容 |
|---|---|
| static | 全部 34 个 web 资源/白名单一一对应、无未引用残留；无 inline/eval/外链/远程字体；生产无 DevTools/HTTP；spec 显式包含 34 资源 + 全部隐式导入；`.gitignore` 保留所有新测试与主题生成器 `tools/theme_build.py`/`tools/theme_tokens.json` |
| default | 不带开关：六页逐个 `goto` 均为原生 `QStackedWidget`；`PySide6.QtWebEngine*`、`gui.web_host`、`gui.web_pages` 均未导入；标志解析边界（空/未知/`off`/别名/`ALL`/混合） |
| no-engine（`D:\Python312`） | 无 WebEngine 默认原生启动；`SP_WEB_UI=all` 六页全部逐页回退原生 + warning，原生控件/日志仍可用 |
| alt-env | `CSP_WEB_UI=overview` 真实加载 |
| page:overview | 进入 HTML、受控对象绑定（页 bridge + cspTheme）、页面按钮真实调用 `do_launch_game → run_bg("启动游戏")`、状态/事件回 DOM、切回原生、再进入复用 host、加载失败回退+warning |
| page:daily | 礼物勾选与定时表单 → 真实 bridge → 临时 `config.json` + 原生 `ck_gift`/`chk_sched`/`time_edit` 同步；`btnRun`/`btnDry` → `daily_start` → `run_bg("每日任务"/"干跑分析")`；清状态 |
| page:gacha | 合成存档 9 条/180 天 5 条 → 页面；真实 tab 点击 → `get_view` 过滤 2 条；导出按钮 → 临时 JSON 9 条；刷新按钮 → `do_gacha → run_bg("破幕记录")`；`refresh_gacha → gacha_updated` 清 busy |
| page:independent | 合成路由列表；真实勾选 → `set_route` → 临时配置 + 原生 `route_boxes`；截图按钮 → `request_action → adapter.execute → run_bg("截图")` → 事件 → console 显示“截图已保存” |
| page:logs | 实时 `w.log` 到页面 DOM；`btnClear` 清空环与 `_log_buf`、epoch 递增；切原生后原生 `QPlainTextEdit` 仍收日志 |
| page:settings | 真实 checkbox+保存 → `save_settings → MainWindowSettingsController.commit` → 临时配置 + 原生 `chk_min`；不触发无关清理；失败回退 |
| all | `SP_WEB_UI=all`：初始只懒建 overview；依次操作全部六页；六 host/六 bridge/六 channel 互不共享；回访复用；单页失败只回退该页、其余保持可用 |
| en | `SP_WEB_UI=all` + `SP_UI_LANG=en` 全部六页 `document.documentElement.lang=en` 且 bridge 快照 `language=en`（并逐页截图） |

每个启用页断言：实际请求集合 == 该页白名单、所有拦截/导航阻断为 0、控制台错误 0、`profile.isOffTheRecord()==True`、cookie 策略禁用持久、`registeredObjects()` 恰为 `{该页 bridge, cspTheme}`（两值均为 bridge QObject，`cspTheme` 为 `ThemeBridge`，不是 MainWindow）、URL 为 `csp://app/<page>.html?theme=dark`；页面截图由真实 `QWebEngineView.grab()` 取像素并做非单色抽样。

**上一轮完整运行（历史验收；本项最终复验见 §6.5）（2026-12-26T21:57:19，隔离副本 `_research\final-accept-verify\root`）**：静态/打包审计 **363 项通过、0 失败**（含新主题生成器/令牌与主题单测的 `.gitignore` 放行检查）；11 个子模式全部 `exit=0`、共 **579 项集成断言通过**（default 30、alt-env 18、page:logs 30、page:overview 30、page:gacha 33、page:daily 37、page:settings 33、page:independent 36、all 164、en 147、no-engine 21）。总报告 `ok=true`，共生成 38 张真实页面/整窗截图。

**最终收尾真实窗口复验（同日，独立验收探针 `_research\final-accept-verify\real_window_accept.py`，162 项断言全通过）**：在源码隔离副本 + 临时 `config.json` + 合成存档上启动真实 `MainWindow`（1300×880，`SP_WEB_UI=all`）。六页黑夜加载并真实截屏；抽卡页本地缩略图解码显示（高星 2 张 + 明细 5 张，未收录名退回文字圆章）；概览页真实点击“白天”后临时配置仅 `/ui/theme` 变为 `light`、其余五个已打开页面即时广播切换；设置页输入合成测试图并调 80/75/40 三档不透明度，预览只驻内存，点击保存后临时配置落盘且六页同时应用透明背景与底图（页面背景透明、图像计算不透明度 0.8、像素差异 55.7%–85.5%）。六页最终 0 控制台错误/消息、0 被拦截或非本地请求、0 导航阻断，channel 仍仅“页面业务桥 + cspTheme”。证据见 §6.4。


### 6.3 原生默认态回归（上一轮历史清单；本项最终关键复跑用隔离 venv，见 §6.5）

全部通过：`test_web_bridge_offline.py`、`test_i18n_offline.py`、`test_gui_i18n_offline.py`、`test_gui_actions_offline.py`、`test_gui_responsive_offline.py`、`test_routes_offline.py`、`test_runner_offline.py`、`test_stamina_plan_offline.py`、`test_todo.py`、`test_fightdsl.py`。

### 6.4 证据目录

- `F:\bsp\_research\integration-final\report.json`：总报告（静态审计 + 每个模式退出码/检查数/截图/日志）。
- `F:\bsp\_research\integration-final\evidence\*.json`：各模式逐条断言、页面/场景结果。
- `F:\bsp\_research\integration-final\logs\`：各模式 stdout/stderr、单页/原生回归日志。
- `F:\bsp\_research\integration-final\screenshots\integration_<page>_<mode>.png`：真实页面截图（另有 `_window.png` 整窗图）。
- `F:\bsp\_research\integration-final\isolated-build\`：隔离 PyInstaller one-folder 构建产物与日志（`dist/`、`build/`、`build.log/.err`），不覆盖生产 `dist`。

最终收尾独立复验（2026-12-26，全部在本轮新建目录，未覆盖既有证据）：

- `F:\bsp\_research\final-accept-verify\integration-r2\report.json`：最终集成总报告（静态审计 363/363；11 模式 579 断言；`logs/`、`evidence/`、`screenshots/` 同目录）。
- `F:\bsp\_research\final-accept-verify\real-window\report.json`：真实窗口 162 项断言；`screenshots/` 含六页黑夜/白天/白天+自定义底图及整窗截图，`temp_config_after_save.json` 为合成临时配置快照，`assets/synthetic-backdrop.png` 为合成测试图。
- `F:\bsp\_research\final-accept-verify\unit\results.json` 与同名 `*.log`：隔离 venv 单测/渲染日志；`ui-overview-shots/`、`ui-settings-out/`、`ui-gacha-render/` 为本轮新生成的截图与报告；`venv-test_web_theme_offline.log` 为主题控制器 9 项新单测。

### 6.5 本项收尾最终实测（`F:\bsp\_research\release-five\native-ui\final-review\`，新建目录未覆盖旧证据）

| 实际运行（均在上述工作树、隔离 venv、`-X utf8`） | 退出码 | 实测结果/证据 |
|---|---|---|
| `tools\test_native_theme_offline.py` | 0 | `Ran 8 tests ... OK`；`final_native_theme.log`。覆盖 QSS/调色板与 ≥4.5 状态对比度、DWM mock 回退/拒绝/异常、暗→亮→暗像素无损、纯原生从 saved light 冷启且未导入 WebEngine、保存失败不改原生主题。 |
| `tools\test_web_native_theme_offline.py` | 0（复跑一次仍 0） | 两次均 `passed=40,total=40`；`final_web_native_theme.log`、`final_web_native_theme_2.log`。真实 `MainWindow+WebEngine+SP_WEB_UI=overview`，临时 config/合成底图/合成帧；点页面“白天”立即切换已建原生壳，仅 `ui.theme` 持久化，预览继续；保存失败 Web 回滚、原生保持 light；再切暗成功且调色板恢复原值。 |
| `tools\test_web_overview_reload_offline.py`（默认） | 0 | `passed=108,total=108,rounds=10,failures=[]`；`final_overview_reload_1.log`（含 17 项 QJSEngine 协议断言，见 §2.1）。 |
| `tools\test_web_overview_reload_offline.py 12`（3 次） | 0/0/0 | 每次 `passed=120,total=120,rounds=12,failures=[]`；`final_overview_reload_2.log`、`_3.log`、`_4.log`。持续主题往返、供帧、重载、隐藏/显示、关闭/重开；无 console error/warning。 |
| 基线 `git archive c3057e8` 到 `final-review\before-src` 加最终测试（仅复现，不改基线源码） | 1（预期） | `before_fix_final_test.log`：`passed=88,total=108,rounds=10,failures=20`。旧版两文档均 `execId=0`、首请求 id 都 1；旧响应错投新回调，且 10 轮中 9 轮各 2 条 `Uncaught TypeError: channel.execCallbacks[message.id] is not a function`（共 18 条）。前轮 `native-ui\repro\before_fix_reload_test.log` 的旧测试 60/67 也记录同类错误。 |
| `tools\test_web_integration_offline.py --out F:\bsp\_research\release-five\native-ui\final-review\integration` | 0 | `final_integration.log`：静态/打包审计 365/365（新增测试的 `.gitignore` 放行纳入检查）；11 子模式 default30/alt-env18/page:logs30/page:overview30/page:gacha33/page:daily37/page:settings33/page:independent36/all164/en147/no-engine21 = **579 项全 PASS**；`OVERALL: PASS`，报告 `integration\report.json`。 |
| 关键旧回归：`tools\test_gui_actions_offline.py`、`test_gui_i18n_offline.py`、`test_gui_responsive_offline.py`、`test_web_theme_offline.py`、`test_web_backdrop_offline.py`、`test_web_overview_bridge_offline.py` | 均 0 | 同目录 `legacy_native_actions.log`/`legacy_native_i18n.log`/`legacy_native_responsive.log`/`legacy_web_theme.log`（Ran 9 OK）/`legacy_web_backdrop.log`（Ran 17 OK）/`legacy_web_overview_bridge.log`。 |

- 修复前复现注意：上一轮 `repro\repro_before.log` 的 NumPy uint8 `OverflowError` 是旧复现脚本自身问题（后续 `repro_overview_reload.py` 已修成 int32 并持续供帧），不当作产品主故障；主故障证据是 `before_fix_reload_test.log` 与本轮 `before_fix_final_test.log`。`regress\` 为前轮日志，本轮最终结论只引用 `final-review\` 的重新实测。
- `.gitignore` 只新增 3 条测试白名单（`tools/test_native_theme_offline.py`、`test_web_native_theme_offline.py`、`test_web_overview_reload_offline.py`），原始 UTF-8 BOM 噪声已还原；`gui/qt_theme.py` 与 `gui/assets/chevron_light.png` 不在忽略规则内，正常跟踪。未改 `ConvenientSilverPalace.spec`，未重打生产包。

## 7. 已知边界 / 未验证风险

1. **未运行真实游戏/真实任务**：所有任务动作只在 `MainWindow.run_bg` 后台执行边界替换为合成线程（发同样的 `busy/log` 信号），真实 handler/适配器/桥/页面均运行，但不点击游戏、不 OCR、不执行计划任务、不申请管理员提权；实机 `do_*` 行为仍由原后端测试负责。
2. **真实用户环境**：未读取真实 `config.json`/`gacha_history.json`/`shots`，未在真实管理员完整性下验证 QtWebEngine；正式发布前建议在可回退测试账号/机器上以管理员实测一遍并复核 UAC/关闭游戏等边界。
3. **Web 与原生并存**：已接通页面刷新通知、日志转发、保存后原生控件/定时器同步；但若用户同时打开原生页（回退后）并改动设置，web 页下次进入/快照才看到新值，不是跨页实时双向热同步（F5/F6/F8 运行时信号会即时同步运行态）。
4. **英文动态任务结果**：runner 返回的动态预期/实际文本仍可能为中文（见 §5）。
5. **高 DPI/多屏/读屏**：单页测试覆盖 1440×900、1280×720、150% 缩放等；真实多显示器不同 DPI、Windows 高对比、读屏软件未人工验收。
6. **键盘/焦点**：原生壳 F5/F6/F8/托盘继续有效；Web 页内部键盘操作由各页自身测试验证，未做真实读屏测试。
7. **并行任务**：`backdrop.*`（界面外观/背景）与 `csp_theme.*`（白天/黑夜主题）均已落地、接入宿主与页面白名单、纳入打包并进入集成验收（测试中发现的过时断言/主题切换控件英文标签已同步修正）。抽卡缩略图、文案精简第二轮等并行改动在本次验收后仍可能继续更新页面资产与测试；提交前请复跑对应测试。
8. **打包已实测隔离构建**：在 `_research\integration-final\isolated-build\src`（不含真实 config/gacha_history/logs/shots/tools/research）用隔离 venv + PyInstaller 6.22.3 执行 one-folder 构建成功（85.8s，exit 0）。产物 **3285 个文件 / 689.9 MB**；`_internal/web` 恰好包含 **34 个白名单资源**且与当前源字节逐一一致；含 `QtWebEngineProcess.exe`、`Qt6WebEngineCore/Widgets.dll`、`Qt6WebChannel.dll`、`icudtl.dat`、`qtwebengine_resources.pak`；locale 仅 `en-GB/en-US/zh-CN`；无 DevTools pak/debug pak、无 `config.json`/`gacha_history.json`/`elev_job.txt`、无 `tools/`/`_research/`/`logs/`/`shots/`；`warn-*.txt` 未报任何 `gui.web_*`/`ui_backdrop`/`gui.web_theme`/`web_pages` 缺失。未交互式启动打包后的 exe（避免弹出真实 GUI/托盘），运行期行为由源码 + 隔离 venv 的真实 MainWindow/WebEngine 测试覆盖。 **历史构建早于本项原生主题/QWebChannel 收尾，不包含最终的 `qt_theme.py`/`chevron_light.png`/vendored 补丁，不应当作最终打包产物证据；本项未重建 dist。** 最终入包依据：spec 原有 `(gui/assets 目录, gui/assets)` datas 整目录收集 + `qt_app` 静态导入 `gui.qt_theme`。
9. **概览重载修复的残余风险**：QWebChannel 采用随机槽隔离而非原生日代次 token，不能数学上保证两次文档永不落入同槽（按每个在途旧回调约 1/523,776）；若 Web Crypto 与 `Math.random` 均失败还会降级到时间派生槽。第二层只确定性地忽略无主/重复响应，不能识别撞号的错投回调。已知 `pagehide` 源已移除；未修改 Qt C++ transport，也未对真实游戏/管理员做长稳压力测试，验收边界为最终 10+12×3 轮真实重载、协议级测试及集成回归。
