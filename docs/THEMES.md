# CSP 新前端 · 白天 / 黑夜双模式主题（Moonlit Salon / Daylight Salon）

状态（续跑收尾）：Web 六页与原生 Qt 外壳均已接入 dark/light；概览重载/QWebChannel 迟到响应竞态已修复并复跑通过。日期 2026-12-26。本项只在 `release-five/native-ui` 工作树与隔离 venv/临时配置/合成数据下工作，未运行真实游戏、未读写真实用户配置/抽卡/日志/截图、未改生产 `dist`、未重启用户 GUI；未安装依赖、未改驱动或全局环境。

## 1. 设计方向

| | 黑夜 `dark`（默认） | 白天 `light` |
|---|---|---|
| 主题名 | 月夜银厅 Moonlit Salon | 银厅晨光 Daylight Salon |
| 底 | 石墨蓝黑 + 极淡香槟金/冷蓝径向光 | 雾银蓝灰画布 + 象牙白/暖白卡面 + 极淡香槟金/冷蓝晨光 |
| 字 | 象牙、银灰层次 | 暖石墨主字、靛灰次级字，正文/占位/禁用/状态字全部重新选色 |
| 强调 | 香槟金高光 + 象牙字 | 古铜金文字（`#70501c` 起）与更深的琥珀/玫瑰/松绿/钢蓝语义墨色；主按钮仍是明亮金属香槟渐变 + 深墨字 + 古铜描边 |
| 层级 | 低明度表面 + 细亮边 + 软阴影 | 高明度明度阶梯 + 冷/暖细边 + 克制的暖灰阴影；输入框、次要按钮、单选瓦片使用 `#667280` 实线边界（浅底对比 ≥3.8:1） |

- 白天不是反色或统一刷白：每个页面由生成器按**属性角色**（文字/背景/边框/阴影）与**色相家族**（中性、金/琥珀、危险玫瑰、成功绿、信息蓝、紫）重映射；按钮金色渐变按明度重新排成金属渐变；深色媒体预览（概览实时画面区域）与 dialog `::backdrop` 仍保持暗色覆盖层以保证截图/模态可读。
- 黑夜在原有色板基础上做了 AA 精修：仅提升低对比的弱文字/禁用文字/焦点与少量边界；日志页暗色原本已全部通过，未改其暗色观感。暗色下不可用的主按钮（如每日任务运行中的“开始每日任务”、设置页无改动时的“保存更改”）改为明确的暗色中性禁用态，避免深墨字压在暗金底上几乎不可读。

## 2. 文件清单

### 新增（主题自有）
- `web/csp_theme.css`：共享主题契约、`白天/黑夜` 分段控件、各页页头挂载布局、两套控件的文字/边框/焦点色、窄屏仅图标、`prefers-reduced-motion`。
- `web/csp_theme.js`：无内联脚本的运行时。同步 `<head>` 启动阶段读取 `?theme=dark|light` 并立刻写 `<html data-theme>`（首帧前）；构建控件；通过现有唯一 QWebChannel 的 `cspTheme` 对象读取/保存；乐观实时切换、失败回滚、跨页广播、键盘方向键与 roving tabindex。公开只读小接口 `window.CspTheme`（get/apply/isPersisted/bind）。英文标签/标题由后续集成更新支持。
- `web/csp_theme_light_overview.css` / `_daily` / `_gacha` / `_logs` / `_settings` / `_independent.css`：页面级生成样式。包含 `html[data-theme="light"]` 专属规则、手写 AA/边界/禁用补丁，以及少量只作用于 `html[data-theme="dark"]` 的 AA 精修。
- `gui/web_theme.py`：独立桥。`ThemeController(QObject)` 维护每窗口唯一主题（缓存于窗口 `_csp_theme_controller`；真实 `MainWindow` 与它创建的所有 Web host 共用同一实例）、`ui.theme` 读写、持久化失败回滚；`ThemeBridge(QObject)` 只暴露 `get_theme()`、`set_theme(theme)`、`themeChanged(str)`；`attach_theme()` 在页面现有 QWebChannel 上以名称 **`cspTheme`** 注册第二个极小对象；`theme_files(page)` 返回白名单增量；`themed_entry()` 生成启动 hint。
- `gui/qt_theme.py` + `gui/assets/chevron_light.png`：原生主题单一入口。`DARK_QSS` 保留旧 Moonlit QSS 全部原规则（逐行审计：旧 96 行一条未改，只新增 5 条原名内联样式对应的具名规则）；`LIGHT_QSS` 覆盖原生控件；`ROLE_COLORS`/`color()` 为动态文字和自绘着色；`apply_app_theme()` 切换应用 QSS + `QPalette` 并保存原始暗色调色板用于无损回退；`apply_titlebar_theme()` 调用可选 DWM 属性。`chevron_light.png` 是有效的 12×12 RGBA PNG（与新 `chevron.png` 完全相同的透明轮廓；深墨高光用于浅底），实际被 `QComboBox::down-arrow` 的亮色规则引用。**未修改 `ConvenientSilverPalace.spec`**：它已用 `(gui/assets 目录, gui/assets)` 整目录收集 datas，因此新 PNG 会随 `gui/qt_theme.py`（`qt_app` 静态导入，作为普通模块依赖）进入包；本次未重建安装包。
- `tools/theme_build.py` +
- `docs/THEMES.md`：本报告。

### 修改（最小接入）
- `sc/config.py`：`DEFAULTS["ui"]` 增加 `"theme": "dark"`。旧配置缺该键时 `sc.config.load()` 的 `_merge` 自动补默认值，不改磁盘；首次切换才落盘。
- `gui/web_host.py`：通用 `WebPageHost`（日志/概览/每日/设置）导入主题模块；`PAGE_FILES` 各页追加共享两件 + 本页亮色 CSS；构造时 `theme_controller_for(parent)`（parent 即真实 MainWindow，控制器存在窗口 `_csp_theme_controller`），QWebEnginePage 背景先按主题；QWebChannel 注册 `cspTheme`；加载 `csp://app/<entry>?theme=<saved>`。`LogsWebHost` 继承自动生效，`WEB_FILES` 同步增量。收尾追加：`_bind_preview_release()` 仅对提供 `pause_preview()` 的桥生效（概览；日志/每日/设置自动 opt-out），在 `QWebEnginePage.loadStarted`、`WebPageHost.closeEvent`、`QWidget.destroyed` 时同步释放预览。
- `gui/web_overview_bridge.py`：新增幂等 `pause_preview(reason)`，加锁清除 `_preview_active`/节流时间戳但不广播状态（新文档此时尚未监听，就绪后自取快照）；`stop()` 同时清除预览状态。`set_preview_active` 的普通用户暂停/恢复与 `_on_frame` 的交付门控未删未绕过。
- `web/overview.js`：移除 `pagehide` 里的 `setPreviewActive(false)` 异步 RPC；重载/导航/关闭由原生宿主同步释放，`visibilitychange` 触发的正常隐藏暂停、显示恢复和手动预览开关保持原逻辑。
- `web/qwebchannel.js`（vendored Qt 文件，仅 CSP 补丁）：每个 channel 的请求 ID 不再从 0 重新开始，而从一个随机 4096-ID 槽起始（523,776 个槽，起始值在 `[0x100000, 0x7FEFF000]`，仍小于 2^31）；`handleResponse` 对无存活回调的迟到/重复响应直接忽略。补丁块保留 Qt 版权/交易标记，详见 `docs/WEB_UI.md` 的根因与替代方案分析。
- `gui/qt_app.py`：原生壳接入主题（详见下两节与 §4）；纯原生模式不导入 WebEngine。
- `ConvenientSilverPalace.spec`：总装已把 `csp_theme.css/js` 与六个亮色 CSS 列入 34 项 datas 白名单，并把 `gui.web_theme`、`gui.web_backdrop`、`sc.ui_backdrop` 列入 hiddenimports。若后续新增主题文件，必须继续加入该打包清单；本项新增的是原生 `gui/qt_theme.py` 与 `gui/assets/chevron_light.png`，前者随静态导入收集、后者由已存在的整目录 datas 覆盖。
- `gui/web_gacha_host.py`、`gui/web_independent_host.py`：各自白名单 `update(theme_files("gacha"|"independent"))`；同样提前读主题、设置页面底色、注册 `cspTheme`、URL 带 hint。
- `web/{overview,daily,gacha,logs,settings,independent}.html`：`<head>` 末尾按顺序追加 `csp_theme.css`、`csp_theme_light_<page>.css`、同步外链 `csp_theme.js`；`meta color-scheme` 改为 `dark light`。无内联 script/style/on* 属性。
- `web/csp_bridge.js`、`overview_bridge.js`、`daily_bridge.js`、`settings_bridge.js`、`independent_bridge.js`、`gacha.js`：仅在各自已有的 `new QWebChannel(...)` 初始化回调内加一行
  `if (window.CspTheme && typeof window.CspTheme.bind === 'function') window.CspTheme.bind(channel.objects.cspTheme || null);`
  不新建第二个 QWebChannel（Qt 同一 transport 上双 channel 会互相收到对方的 response，必须共用一个）。业务方法/facade 白名单不变。
- `ConvenientSilverPalace.spec`：总装已把 `csp_theme.css/js` 与六个亮色 CSS 列入 34 项 datas 白名单，并把 `gui.web_theme`、`gui.web_backdrop`、`sc.ui_backdrop` 列入 hiddenimports。若后续新增主题文件，必须继续加入该打包清单。

> 说明：`gui/web_settings_bridge.py` 无需为本主题改动；设置页原有保存逻辑只写 language/launcher/shots 等字段，不会覆盖 `ui.theme`。设置页的“白天/黑夜”由每页统一控件直接走 `ThemeController` 持久化，不依赖设置页草稿是否保存。背景图对话同期对 `backdrop.css/js`、各桥 `CspBackdrop.bind`、设置页“界面外观”项与宿主白名单的改动均已保留，本主题改动是在其最新版之上追加，没有回退它们。

## 3. 配置、切换与持久化

- 配置键：`config["ui"]["theme"]`，仅接受 `"dark"` / `"light"`，默认 `"dark"`。本主题**只做两态显式手动切换**，不做 `system` 三态/自动跟随。
- 读取：`theme_from_config`；缺键、非字符串、未知值都按 `dark` 显示，读时绝不回写。
- 写入：只在值变化时走 `sc.config.save(cfg)`；只改 `ui.theme` 一个键，保留其它配置。磁盘异常时恢复内存旧值并返回 `{"ok":false,"error":{"code":"persist_failed"}}`，前端回滚到上次确认值并标 `data-csp-theme-persist="error"`；非法值 `invalid_argument` 不落盘。宿主没有 `.cfg`（独立预览/旧测试假窗）退化为会话内切换，不写盘。
- 入口：六页头部右上方统一胶囊分段控件 `黑夜 | 白天`。未选中项为可读中性墨/银灰，选中项为香槟金渐变宝石 + 深墨字 + 古铜描边；明显但体量小。控件随 DOM 注入，带 `role=group`、`aria-label`、按钮 `aria-pressed` 与 roving `tabindex`；Tab 可聚焦，←/→ 切换并跟随焦点，Enter/Space 原生激活。焦点环：亮色 2px solid `#6b4915`、暗色 2px solid 香槟金、offset 2px（`--7.1:1` 于浅底）。
- 实时与同步：`ThemeController.changed` → 每个已连接页面的 `ThemeBridge.themeChanged` → `csp_theme.js` 立刻更新该页；发起页先乐观上色再等保存结果。两个/六个页面共享同一窗口控制器，任意页切换其余页同步。`MainWindow` 也连接同一 `ThemeController.changed`：Web 内点击成功（保存成功后才发信号）立即更新已创建的原生壳；纯原生调用同一 controller 也会更新原生并广播到已打开 Web 页。保存失败时 controller 恢复内存值且不发 `changed`：原生保持上次确认主题，发起 Web 页从乐观预览回滚并标 `error`，两侧都不会把未落盘值当成功。重启时 `main()` 与 `MainWindow` 从保存的 `ui.theme` 取原生主题，纯原生无 WebEngine 也保持 light；已打开 Web host 从同一配置取启动 hint。
- 无闪烁冷启动：宿主在 `load()` 之前从同一持久化配置得到主题，把 `?theme=light|dark` 放进 `csp://app/...` URL（白名单/拦截器仍只校验 `path()`，不放松资源边界），并把 `QWebEnginePage.backgroundColor` 设为 `HOST_BACKGROUND[theme]`（暗 `#0a0d12` / 亮 `#f1ede4`）。`csp_theme.js` 是同步外链，在 `<head>` 解析期就写 `data-theme`，早于 body 首绘；亮/暗覆盖 CSS 全部本地。
- 运行中切换后原生 `QWebEnginePage` 底色提示不动态改写，但 Web 内容自身背景不透明并由 `data-theme` 实时切换，无中间空帧。重新创建/重启页面时按最新配置取底色与 URL。

## 4. 与总装 / 背景图 / 原生 Qt 外壳衔接

- 接线：六页仍由 `gui/web_pages.py build_web_page(key, win)` 创建、`parent=win`；收尾后真实 `MainWindow.__init__` 也用 `theme_controller_for(self, owner=self)` 建立该窗口唯一的 `ThemeController` 并连接 `changed → _on_theme_controller_changed`。宿主保存 `self._theme_controller`、`self.theme_bridge` 并沿用 `_csp_theme_bridge` 诊断；Web host 复用窗口控制器而不是另起一份。`SP_GUI_TEST` 临时配置、离屏 QPA 与合成帧/背景图只用于测试，不接触真实用户数据。
- QWebChannel 现在每页暴露：页面原桥（`csp`/`cspOverview`/`cspDaily`/`cspGacha`/`cspIndependent`/`cspSettings`）+ `cspTheme`。后者只能读/切两态，不接触账号、配置全文、路径、日志、任务执行；安全模型其余边界（off-the-record、只读 `csp://app`、单页白名单、CSP、导航拒绝、无 DevTools）未变。现行契约就是“页面业务桥 + 两槽 `cspTheme`”，不再有待同步的“唯一对象”表述。
- 与背景图：`backdrop.css` 已约定 `:root[data-theme="light"]` / `data-csp-theme="light"` 的遮罩/玻璃表面 token，并带 `!important` 的 active 覆盖；本主题同时设置 `data-theme` 与 `data-csp-theme`（均 `dark|light`），不会覆盖其 `--csp-backdrop-*` 变量；背景层的 `#csp-backdrop` 固定在 z-index -1，主题不创建更高层遮挡。亮色卡面中相当一部分仍是半透明 `rgba()` 渐变，可在其上叠加图片/调不透明度；具体“有图时亮色面板/文字可读性”由背景图功能的设置与验收负责，本主题未启用真实图片做像素级联合验收。
- 原生 Qt 外壳（收尾改造，不再只作用于 Web）：`main()` 在创建窗口前按保存的 `ui.theme` 调 `qt_theme.apply_app_theme`；`MainWindow` 建立同一共享 controller、保存原始调色板、`_build()` 后 `_apply_native_theme(initial=True)` 并订阅 `changed`。默认/缺键/非法值仍是原 Moonlit dark，原 QPalette 精确恢复。
- 原生 light 覆盖范围：自绘无边框主窗口的渐变画布/描边（`WINDOW_SURFACE`；light 不绘深色 `bg.png`）、侧栏/卡片面、自绘标题栏（内容、`TitleDot`、窗口控制字色）、导航栏（普通/hover/checked/disabled）；原生 `QPushButton`（普通/Primary/PoolTab/Ghost 的 hover、pressed、checked、disabled）、`QCheckBox`/`QRadioButton` 指示器、`QLineEdit`/`QTimeEdit`/`QComboBox`/`QSpinBox`（含只读、禁用、焦点、下拉列表与箭头）、`QPlainTextEdit` 选择色、`QProgressBar`、`QSlider`、`QTableWidget`/表头/选中色、`QTabWidget`/页签、`QGroupBox`、`QMenu`、`QToolTip`、纵向与横向滚动条（handle、hover、add/sub-line、page）。`QPalette` 同时切 Enabled/Disabled 的文字、基色、高亮等，给未单独写 QSS 的原生部件兜底。`chevron_light.png` 仅用于亮色下拉箭头。
- 动态内容不是只换全局 QSS：`StatCard` 的语义强调色、`StatusPanel` 每格前景与不符/失败/警告行底色、`GachaChart` 自绘文字/均线/渐变条、抽卡页表头/图标底/稀有度/高亮行/富文本、运行日志时间戳与级别色、状态/权限/采集/战斗模式等内联标签都从 `ROLE_COLORS` 按当前主题取色。切主题时按角色重着色或在 light 下用已缓存视图重绘 gacha（`_retheme=True` 不重读存档、不重复通知 Web）；不影响现有运行时信号更新。
- 标题栏/系统属性：主窗口是 `FramelessWindowHint | WA_TranslucentBackground`，可见标题栏是原生自绘 `TitleBar`，始终随 QSS 切换。`apply_titlebar_theme()` 另以 `ctypes` 调 `DwmSetWindowAttribute(hwnd, 20, …)`（暗=1/亮=0），返回非 0 时回退属性 19；失败只记录 `{"theme","platform","applied","attribute","error"}`，不阻断自绘主题。Windows 原生系统框、DWM 实际呈现效果与高对比度覆盖不在离屏像素验收内（见 §7）。
- 对比度（亮色，按 WCAG 相对亮度）：启用正文/语义色在 `#FFFDF8/#F4F1E9/#ECE6D8/#FFFFFF` 上全部 ≥4.5，最低为 `timestamp #57626F` 于 `#ECE6D8` 约 4.99；禁用态统一用 `#59616E`（含 `QPushButton#Ghost:disabled`、QCheckBox 与 QPalette Disabled 文字），在禁用输入底 `#EFEFEA` 上约 5.42；半透明禁用填充按父底合成后最低为主按钮禁用态于暖画布约 4.58、于卡片约 4.85。选中态实测如 Primary 7.68（hover 9.33、pressed 6.24）、PoolTab/Nav/Tab checked 约 7.1–7.7、下拉/菜单 selected 12.62、表头 7.71。`test_native_theme_offline.py` 把这些角色与状态对锁定为 ≥4.5。

## 5. 验证证据

### 5.1 Web 六页首轮验收（`F:\bsp\_research\ui-themes\`，隔离 venv / 真实 Qt WebEngine，合成数据；仍保留为 Web 主题历史证据）

| 检查 | 结果 | 证据 |
|---|---|---|
| 六页 × 两模式 1440×900 DPR1 真实 WebEngine 截图 | 12/12，PNG 均 1440×900 非空 | `shots\{page}-{dark,light}.png`；逐图元数据见 `evidence/audit-<page>-<theme>.json` |
| 可见文本动态对比度（亮/暗） | dark 514/514、light 514/514 通过；最低 dark 4.55（概览“等待”）、light 4.71（每日任务禁用步进“−”）；阈值正文 4.5、大字 3.0 | `evidence/audit-*.json`、`logs/audit-final.log` |
| 亮色交互边界（WCAG 1.4.11 非文本） | 输入框/下拉/次要按钮/独立任务瓦片实线 `#667280`、金主按钮 `#806a2f`、选中标签/主题胶囊 `#7a5a24`，于浅底实算 **3.87–4.84:1**；亮/暗焦点环实算 7.1:1 / 高亮香槟金，见交互测试。暗色沿用原设计细描边并精修文字/禁用态，未做暗色全部非文本边界的数值审计 | `evidence/audit-*.json` controls、`interaction-report.json` |
| 横向溢出 / console / 网络 | 12/12 `overflowX=false`、docScrollWidth=视口宽、0 console error、0 blocked、0 非白名单导航 | 同上；每日任务按设计纵向滚动（scrollHeight 1922），其余页 900 内；设置页装饰 `.ambient-moon` 被裁切不产生滚动条（scrollWidth 1440） |
| 切换/同步/持久化/失败回滚/焦点 | 39/39 PASS | `logs/interaction-final.log`、`evidence/interaction-report.json` |
| 真实生产宿主逐页接线烟测 | 20/20 PASS（Logs/Overview/Gacha/Independent 实际 host 类，whitelist/注册/URL/背景/保存） | `logs/prod-hosts-final.log`、`evidence/production-host-smoke.json` |
| 既有静态测试抽查 | `tools/test_web_gacha_static.py` 74/74（含它已更新检查 `theme_files('gacha')`、脚本/链接顺序、CSP） | `logs/existing-gacha-static.log` |
| 打包 | 总装已更新 `ConvenientSilverPalace.spec` 收录主题 8 个新静态文件；本轮未构建 dist | 读取核对 spec L39-46 |
| 最终收尾复验 | 主题控制器纯逻辑 9/9 通过、真实窗口暗→亮写临时配置并广播 162 项全通过 | `tools/test_web_theme_offline.py`；`_research/final-accept-verify/unit/venv-test_web_theme_offline.log`、`real-window/report.json` |

- 对比度方法：真实渲染截图像素 + 浏览器 `getComputedStyle`。每条可见文本取声明前景色（乘祖先有效 `opacity`）与文字周边真实合成背景（避开字形取环带；选中金色控件/金色图表条取亮金填充内部代表像素），按 WCAG 相对亮度计算；含禁用态/占位/小号 footnote。不是只算 `:root` token 表。
- 交互测试覆盖：仅两态、非法值拒绝不写盘、幂等不重写、只写 `ui.theme` 保留同级/其它键、save 抛错内存回滚、两页同控制器、A 页点白天 B 页收到广播变亮、暗→亮→暗、关闭后从磁盘冷启动（URL `?theme=light`、页面底色 `#f1ede4`、控件从亮态起步）、保存失败前端由乐观亮态回退暗态且 config 不变、亮/暗焦点环与选中态计算色、宏按键 ArrowRight 切到并聚焦“黑夜”。
- 所有测试的合成配置只在 `_research/ui-themes/tmp/`；`test_prod_hosts.py` 仅进程内把 `sc.config.save` 替换为写临时文件；真实 `silverpalace/config.json` 仍无 `ui.theme`，未被本轮写入。

### 5.2 原生主题与概览重载收尾（最终工作树实测，2026-12-26）

证据目录 `F:\bsp\_research\release-five\native-ui\final-review\`（本轮新建；未覆盖上一轮 `repro\`/`regress\`/`shots\`）。全部用隔离 venv `F:\bsp\_research\webengine-spike\venv\Scripts\python.exe`、`-X utf8`，从本工作树运行；测试只写各自临时目录/临时配置，Qt 的 offscreen GPU/GLES 回退噪声在 stderr，不属于断言失败。

| 实际命令（`tools\...`） | 退出码 | 结果与日志 |
|---|---|---|
| `test_native_theme_offline.py` | 0 | `Ran 8 tests ... OK`；`final-review\final_native_theme.log`。覆盖暗色原观感、亮色 QSS/调色板/状态对比度、DWM 属性 20→19 回退/拒绝/异常、真实离屏窗暗→亮→暗像素无损、纯原生无 WebEngine 导入且从保存的 light 冷启动、原生保存失败保持旧主题、Web 实窗保存失败两侧同时回滚。 |
| `test_web_native_theme_offline.py` | 0 | `{"ok": true, "passed": 40, "total": 40}`；`final-review\final_web_native_theme.log`，复跑 `final_web_native_theme_2.log` 同样 40/40。真实 `MainWindow + WebEngine + SP_WEB_UI=overview`（临时配置、合成背景图/帧、伪托盘/合成存档）：真实页面点“白天”立即更新已建原生壳；仅持久化 `ui.theme`；预览帧继续；保存失败 Web 回滚、原生保持 light；失败后再次切暗成功且调色板恢复原始暗色。 |
| `test_web_overview_reload_offline.py`（默认 10 轮） | 0 | `{"ok": true, "passed": 108, "total": 108, "rounds": 10}`；`final-review\final_overview_reload_1.log`。17 项为 QtQml 独立 JS realm 的协议级检查，其余为真实 WebEngine。 |
| `test_web_overview_reload_offline.py 12` ×3 | 0/0/0 | 每次 `passed:120,total:120,rounds:12,failures:[]`；`final_overview_reload_2.log`/`_3.log`/`_4.log`；多轮复跑无未处理响应/警告。 |
| 将 `git archive c3057e8` 解到 `final-review\before-src`、放入最终测试后运行同一 `test_web_overview_reload_offline.py` | 1（预期失败） | `final-review\before_fix_final_test.log`：`passed:88,total:108,rounds:10,failures:20`。新协议检查直接显示旧版两文档均从 `execId=0`、第一请求 id 同为 1；把旧文档的响应交给新文档会错误调用新回调（`['STALE_FROM_OLD_DOC']`）或抛错。真实重载 10 轮中 9 轮各出现 2 条 `Uncaught TypeError: channel.execCallbacks[message.id] is not a function`，合计 18 条 console error；第 8 轮未报错说明纯概率复现，需要协议断言补强。 |
| `test_web_integration_offline.py --out ...\final-review\integration` | 0 | `final-review\final_integration.log`：`STATIC AUDIT: PASS (365 checks passed, 0 failures)`，`OVERALL: PASS`；default 30、alt-env 18、page:logs 30、page:overview 30、page:gacha 33、page:daily 37、page:settings 33、page:independent 36、all 164、en 147、no-engine 21，共 579 项。报告 `final-review\integration\report.json`。 |
| 关键旧回归：`test_gui_actions_offline.py`、`test_gui_i18n_offline.py`、`test_gui_responsive_offline.py`、`test_web_theme_offline.py`（9 tests OK）、`test_web_backdrop_offline.py`（17 tests OK）、`test_web_overview_bridge_offline.py` | 均 0 | 同目录 `legacy_*.log`。这些是最终工作树在隔离 venv 的实际复跑结果。 |

- 修复前人工复现脚本（上一轮证据）`repro\repro_overview_reload.py` 当前已用 int32 合成帧并实际持续供帧；早期 `repro_before.log` 的 NumPy uint8 `OverflowError` 只是复现脚本旧 bug，不作为产品失败证据。可靠的前轮失败证据是 `repro\before_fix_reload_test.log`（60/67，来自旧代码）与本轮 `before_fix_final_test.log`（88/108，来自 `c3057e8` 归档 + 最终测试）。
- 最终 `qwebchannel.js` 的修复是两层防御而非“保证零碰撞”：随机槽把通常迟到响应的误投概率降到每个在途旧回调约 1/523,776；第二层让孤立/重复 ID 无副作用。已知由旧 `pagehide` 自身制造的迟到调用已从源头删除，重载由原生同步释放。

## 6. 截图绝对路径

- `F:\bsp\_research\ui-themes\shots\overview-dark.png` / `overview-light.png`
- `F:\bsp\_research\ui-themes\shots\daily-dark.png` / `daily-light.png`
- `F:\bsp\_research\ui-themes\shots\gacha-dark.png` / `gacha-light.png`
- `F:\bsp\_research\ui-themes\shots\logs-dark.png` / `logs-light.png`
- `F:\bsp\_research\ui-themes\shots\settings-dark.png` / `settings-light.png`
- `F:\bsp\_research\ui-themes\shots\independent-dark.png` / `independent-light.png`

合成内容：日志 17 条含 info/ok/warn/err；设置页默认设置+合成启动器路径；概览运行中 4/8 步+合成夜空预览；每日任务运行中（禁用控件/已勾选/步骤列表）；抽卡为真实桥+生成的历史 420 条；独立任务为真实桥+合成路线/权限/录制。抽卡缩略图/新文案/精简后的设置与独立页按生产最新文件读取。

## 7. 未验证 / 边界

- 截图与动态对比度覆盖六页代表态（默认/运行中），未对每个 dialog、toast、空态、错误态、导入导出菜单逐一切图审计；其 CSS 规则已随同页生成并被作用域覆盖，但动态截图像素证据只对上述可见态成立。暗/亮主题切换动画期间（160ms 过渡）未做中间帧对比度判定，静置状态通过。
- Web 首轮未启用真实自定义背景图做联合像素验收（仅契约/层叠兼容）；原生 light 有意不绘深色 `bg.png`，不把 Web 背景图叠加当作原生主题验收。
- 原生标题栏：窗口实际是无边框自绘（`FramelessWindowHint`），可见标题栏/侧栏/控件由源码 QSS 与离屏 `MainWindow.grab()` 验证；DWM 属性 20/19 的回退与容错由 mock 及调用路径测试，不声称已在真实 DWM 组合/不同 Windows 版本上目视验证系统原生边框，也不声称高对比度主题下的配色仍保持。`apply_titlebar_theme()` 拒绝属性时仅保留自绘主题，不改系统设置。
- 原生对比度数字是声明色及已知半透明 QSS 填充按父底的静态 WCAG 计算，不是所有原生控件、悬停动画/系统主题的真实屏幕像素审计；离屏渲染测试验证整体变亮/变暗、暗色往返像素一致与动态角色状态，不替代真实多显示器/高 DPI/读屏验收。未实测旧版 PySide6/Qt 或非 Windows：代码只用现有 PySide6 与标准库 `ctypes`，DWM 分支按 `sys.platform == "win32"` 且失败不抛出；实测环境为 Windows + PySide6 6.12.1 的隔离 venv。
- 概览重载修复不保证跨文档请求 ID 数学上绝不碰撞；若运行时同时缺失 Web Crypto 与 Math.random，会降级到时间派生槽，第二层仍吞掉孤立响应但不保证识别错投回调。没有改 Qt 原生 transport（超出本项最小范围），也未做真实游戏/管理员长稳压力；以 10+12×3 轮持续供帧重载、主题往返、隐藏/显示、关闭重开与协议级用例为验收边界。
- 暗色为保留既有认可观感，只对已发现的弱文字/禁用/焦点做 AA 精修；暗色非文本边界（输入框/次要按钮等细描边）未达亮色那样的全量 3:1 实算覆盖，属于后续可加强项。
- 未在真实 High Integrity 管理员上下文、全新干净机、长期 24h 会话或旧版 Chromium 验证；本机 Qt WebEngine（Qt 6.12.1 隔离 venv）实际运行。`@media (forced-colors: active)` 规则不参与主题重映射；系统强制对比度模式由系统色接管。
- 真实 `config.json` 写入/重启读取只由生产宿主 + 进程内临时 save 验证，未对用户真实配置执行切换；用户首次点击后才由现有 `sc.config.save` 写入 `ui.theme`。
- 生成式方案的维护约定：他人若继续改页面 CSS/HTML，应保留页面 CSS 原稿为暗色源并重跑 `python tools/theme_build.py`；若新增选择器含硬编码颜色，生成器会基于最新 CSS 自动纳入亮色覆盖与 AA 审计。不要手改 `csp_theme_light_*.css`（应从 token/生成器重建）；若只改 `csp_theme_light_*.css` 会被下次生成覆盖。
- 若总装后续把 `ThemeController` 改为在 `build_web_page` 中显式创建/注入，本模块接口不变；若把宿主直接以 `parent=None` 创建，则主题退化为会话内有效但不持久化，需保证真实窗口 parent 或把控制器注入宿主构造。

## 8. 复跑命令（隔离 venv）

```powershell
$py = "F:\bsp\_research\webengine-spike\venv\Scripts\python.exe"
cd F:\bsp\_research\release-five\wt\native-ui
$ev = "F:\bsp\_research\release-five\native-ui\final-review"

# 最终三套新测试（本轮实际命令；日志带退出码见 final-review）
& $py -X utf8 tools\test_native_theme_offline.py
& $py -X utf8 tools\test_web_native_theme_offline.py
& $py -X utf8 tools\test_web_overview_reload_offline.py          # 默认 10 轮，108 断言；可追加轮数如 12
& $py -X utf8 tools\test_web_overview_reload_offline.py 12       # 最终又跑 3 次，均 120 断言通过

# 集成总脚本（本轮 --out 指向新建证据目录）
& $py -X utf8 tools\test_web_integration_offline.py --out "$ev\integration"

# 关键旧回归（均隔离 venv）
foreach ($t in "test_gui_actions_offline.py","test_gui_i18n_offline.py","test_gui_responsive_offline.py","test_web_theme_offline.py","test_web_backdrop_offline.py","test_web_overview_bridge_offline.py") {
  & $py -X utf8 "tools\$t"; if ($LASTEXITCODE -ne 0) { throw "$t failed: $LASTEXITCODE" }
}
```

历史 Web 六页像素审计脚本位于 `F:\bsp\_research\ui-themes\tools\`（上一轮独立证据）；最终原生主题/重载复跑使用上表当前工作树命令即可。
