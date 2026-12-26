# CSP 新前端 · 白天 / 黑夜双模式主题（Moonlit Salon / Daylight Salon）

状态：已完成并接入生产宿主；日期 2026-12-26。未运行游戏、未读写真实用户配置/抽卡/日志/截图、未改 `dist`、未 commit/push、未重启用户 GUI。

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
- `gui/web_theme.py`：独立桥。`ThemeController(QObject)` 维护每窗口唯一主题、`ui.theme` 读写、持久化失败回滚；`ThemeBridge(QObject)` 只暴露 `get_theme()`、`set_theme(theme)` 与 `themeChanged(str)`；`attach_theme()` 在页面现有 QWebChannel 上以名称 **`cspTheme`** 注册第二个极小对象；`theme_files(page)` 返回白名单增量；`themed_entry()` 生成启动 hint。
- `tools/theme_build.py` + `tools/theme_tokens.json`：离线、仅标准库的生成器与设计 token/手写补丁。重生成：`python tools/theme_build.py`（只写 `web/csp_theme_light_*.css`，从不改页面原 CSS/JS）。
- `docs/THEMES.md`：本报告。

### 修改（最小接入）
- `sc/config.py`：`DEFAULTS["ui"]` 增加 `"theme": "dark"`。旧配置缺该键时 `sc.config.load()` 的 `_merge` 自动补默认值，不改磁盘；首次切换才落盘。
- `gui/web_host.py`：通用 `WebPageHost`（日志/概览/每日/设置）导入主题模块；`PAGE_FILES` 各页追加共享两件 + 本页亮色 CSS；构造时 `theme_controller_for(parent)`（parent 即真实 MainWindow，控制器存在窗口 `_csp_theme_controller`），QWebEnginePage 背景先按主题；QWebChannel 注册 `cspTheme`；加载 `csp://app/<entry>?theme=<saved>`。`LogsWebHost` 继承自动生效，`WEB_FILES` 同步增量。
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
- 实时与同步：`ThemeController.changed` → 每个已连接页面的 `ThemeBridge.themeChanged` → `csp_theme.js` 立刻更新该页；发起页先乐观上色再等保存结果。两个/六个页面共享同一窗口控制器，任意页切换其余页同步。
- 无闪烁冷启动：宿主在 `load()` 之前从同一持久化配置得到主题，把 `?theme=light|dark` 放进 `csp://app/...` URL（白名单/拦截器仍只校验 `path()`，不放松资源边界），并把 `QWebEnginePage.backgroundColor` 设为 `HOST_BACKGROUND[theme]`（暗 `#0a0d12` / 亮 `#f1ede4`）。`csp_theme.js` 是同步外链，在 `<head>` 解析期就写 `data-theme`，早于 body 首绘；亮/暗覆盖 CSS 全部本地。
- 运行中切换后原生 `QWebEnginePage` 底色提示不动态改写，但 Web 内容自身背景不透明并由 `data-theme` 实时切换，无中间空帧。重新创建/重启页面时按最新配置取底色与 URL。

## 4. 与总装 / 背景图 / 原生 Qt 外壳衔接

- 六页均由 `gui/web_pages.py build_web_page(key, win)` 创建、`parent=win`；`ThemeController` 挂在真实窗口 `win._csp_theme_controller`，宿主保存 `self._theme_controller`、`self.theme_bridge`，并沿用既有 `_csp_theme_bridge` 供测试/诊断。只要保持此父子关系，无需改 `qt_app.py` 即已接线；本机用真实 `gui.web_host.WebPageHost/LogsWebHost`、`GachaWebHost`、`IndependentWebHost` 做了隔离烟测（见 §6）。
- QWebChannel 现在每页暴露：页面原桥（`csp`/`cspOverview`/`cspDaily`/`cspGacha`/`cspIndependent`/`cspSettings`）+ `cspTheme`。后者只能读/切两态，不接触账号、配置全文、路径、日志、任务执行；安全模型其余边界（off-the-record、只读 `csp://app`、单页白名单、CSP、导航拒绝、无 DevTools）未变。原有“唯一对象”文档表述需由总装同步为“页面业务桥 + 两槽 `cspTheme`”。
- 与背景图：`backdrop.css` 已约定 `:root[data-theme="light"]` / `data-csp-theme="light"` 的遮罩/玻璃表面 token，并带 `!important` 的 active 覆盖；本主题同时设置 `data-theme` 与 `data-csp-theme`（均 `dark|light`），不会覆盖其 `--csp-backdrop-*` 变量；背景层的 `#csp-backdrop` 固定在 z-index -1，主题不创建更高层遮挡。亮色卡面中相当一部分仍是半透明 `rgba()` 渐变，可在其上叠加图片/调不透明度；具体“有图时亮色面板/文字可读性”由背景图功能的设置与验收负责，本主题未启用真实图片做像素级联合验收。
- 原生 Qt 侧栏/标题栏：**本轮未改**，保持旧 Qt UI 原样，避免影响默认用户。可选后续：`ThemeController.changed` 已是现成信号；在窗口侧做隔离壳同步（仅当 Web 前端启用时改标题栏/侧栏 palette 或 qss，不写全局主题），需要总装提供/确认的接口只有 `win._csp_theme_controller = ThemeController(win.cfg, sc.config.save, win)` 与 `changed(str)`；旧原生页面默认不套用。当前暗/亮只作用于 Web 内容，原生侧栏仍是深色。

## 5. 验证证据（均在 `F:\bsp\_research\ui-themes\`，隔离 venv / 真实 Qt WebEngine，合成数据）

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
- 未启用真实自定义背景图做联合像素验收（仅契约/层叠兼容）；未做原生 Qt 标题栏/侧栏跟随，需要总装决定是否启用隔离壳同步。
- 暗色为保留既有认可观感，只对已发现的弱文字/禁用/焦点做 AA 精修；暗色非文本边界（输入框/次要按钮等细描边）未达亮色那样的全量 3:1 实算覆盖，属于后续可加强项。
- 未在真实 High Integrity 管理员上下文、全新干净机、长期 24h 会话或旧版 Chromium 验证；本机 Qt WebEngine（Qt 6.12.1 隔离 venv）实际运行。`@media (forced-colors: active)` 规则不参与主题重映射；系统强制对比度模式由系统色接管。
- 真实 `config.json` 写入/重启读取只由生产宿主 + 进程内临时 save 验证，未对用户真实配置执行切换；用户首次点击后才由现有 `sc.config.save` 写入 `ui.theme`。
- 生成式方案的维护约定：他人若继续改页面 CSS/HTML，应保留页面 CSS 原稿为暗色源并重跑 `python tools/theme_build.py`；若新增选择器含硬编码颜色，生成器会基于最新 CSS 自动纳入亮色覆盖与 AA 审计。不要手改 `csp_theme_light_*.css`（应从 token/生成器重建）；若只改 `csp_theme_light_*.css` 会被下次生成覆盖。
- 若总装后续把 `ThemeController` 改为在 `build_web_page` 中显式创建/注入，本模块接口不变；若把宿主直接以 `parent=None` 创建，则主题退化为会话内有效但不持久化，需保证真实窗口 parent 或把控制器注入宿主构造。

## 8. 复跑命令（隔离 venv）

```powershell
$py = "F:\bsp\_research\webengine-spike\venv\Scripts\python.exe"
$env:QT_SCALE_FACTOR = "1"; $env:QT_ENABLE_HIGHDPI_SCALING = "0"
& $py -X utf8 F:\bsp\silverpalace\tools\theme_build.py                    # 重新生成六份亮色样式（可选）
& $py -X utf8 F:\bsp\silverpalace\tools\test_web_theme_offline.py          # 主题控制器纯逻辑 9 项（临时配置；不启动窗口）
& $py -u -X utf8 F:\bsp\_research\ui-themes\tools\audit_runner.py         # 12 次真实 WebEngine 渲染+对比度，写 shots/evidence
& $py -u -X utf8 F:\bsp\_research\ui-themes\tools\test_interaction.py     # 39 项切换/持久化/广播/失败回滚/焦点
& $py -u -X utf8 F:\bsp\_research\ui-themes\tools\test_prod_hosts.py      # 20 项真实生产宿主烟测（仅临时配置）
```
