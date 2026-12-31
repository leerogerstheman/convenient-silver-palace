# 图片做背景：SRA 对标与本项目落地方案（调研，不实施）

> **实施后记（2026-12-31 晚）：** 本文件是实施前的调研快照，下文“仅新增报告/尚未实现/建议路线”等均为当时状态。用户已批准推荐方案并在隔离分支 `feat/native-backdrop-20261231` 落地默认原生六页背景、测试/文档与实机证据；最终范围、改动和实际测试结果以 `docs/CHANGELOG.md` 的未发布条目、`docs/USER_GUIDE.md` 5.4 与 `docs/THEMES.md` 原生补充为准。
>
> 日期：2026-12-31　|　性质：只读调研与方案；**本文件是唯一新增文件**，未改功能代码、真实 `config.json`、游戏或发布物，未提交/推送。
> 本地基线：`F:\bsp\silverpalace` 工作树 HEAD `4a4f5fc`（调研开始与运行离线测试后 `git status --porcelain` 均为空；`config.json` 被忽略、未写入）。
> 上游基线：[Shasnow/StarRailAssistant](https://github.com/Shasnow/StarRailAssistant) `main` @ [`af11c3fabd9e70b5cfb805cda1b289a37ab5a325`](https://github.com/Shasnow/StarRailAssistant/tree/af11c3fabd9e70b5cfb805cda1b289a37ab5a325)（提交说明 `chore: 发布 v2.29.0-beta.2`，2026-12-31 +08）。同时抽查了稳定版 `v2.28.1`：下列与背景相关的文件中只有 `SRACore/models/app_settings.py` 有 3 行增、1 行删，其余所引文件与 main 相同。

## 0. 结论摘要

1. **本项目已经有一套完整的“可选本地 HTML 前端”背景功能，不是从零。** `sc/ui_backdrop.py` + `gui/web_backdrop.py` + `web/backdrop.js/.css` 已接入六页、设置页已有“界面外观”入口、支持实时预览、保存、回退、缺失/损坏回退、有界解码缓存和防路径泄露；并已进入打包白名单。但它只服务 `SP_WEB_UI` / `CSP_WEB_UI` 显式启用的页面；**默认启动的纯原生 Qt Widgets 六页不读取 `ui.background_*`，原生设置里也没有背景入口**（原生只有日间/夜间主题）。
2. **SRA 当前官方上游确实有用户可设的背景图，但桌面端只在“首页”画一张图**：设置 → 显示里是一个自由文本 URI 输入框（本地路径或网络 URL，没有浏览按钮）和背景图片不透明度滑块；默认图为随程序嵌入的 1920×1080 JPG；首页固定圆角框内 `UniformToFill`（居中裁切铺满）+ 整图 Opacity，下方控制面板是独立不透明度、`IsOpaque=True` 的玻璃卡片。没有可调模糊、压暗、位置、缩放、铺放切换或每页独立图；不是整个桌面端换肤。其 Web UI 把同一背景接口用作全局 Hero 大图（`object-fit: cover`、居中、22 s 缓慢推近、固定暗色渐变压暗），登录页用同一图作 `blur(18px) saturate(1.15) brightness(0.9)` 的模糊背景。
3. **因此差距主要是“默认原生界面没有”，而不是“背景能力不够”。** 现有 Web 背景在用户可控项（图/面板/遮罩三档不透明度、cover/contain、五个锚点、随日夜切换遮罩、实时草稿预览、严格限流防畸形图）上已强于 SRA 桌面端；真正要做的是把这种体验落到默认原生 Qt，而不是把已经完成的 Web 版本再设计一遍。若目标只是“像 SRA 桌面端”，最小范围甚至只有首页；若按本项目已有 Web 能力对齐，则应是原生六页共用一张图的玻璃主题，二者范围不同，需用户拍板。
4. **建议路线（待拍板）：默认原生 Qt 优先，复用现有安全核心与同一组 `ui.*` 键，现有 Web 实现保持不动并作为行为基线。** 不建议直接复用 `gui/web_backdrop.py` 的 QWebChannel 胶水，也不建议复制 SRA 的 AGPL 代码或素材。
5. 下文“已证实”均指代码/文件可核对；SRA 未在本机运行二进制或做像素观感实测，渲染结果是按源码描述的推断，已单独标注。规模与工期是读码后的粗估，不是承诺。

---

## 1. 本项目现状：哪些已做、覆盖哪里、边界在哪

### 1.1 默认界面是纯原生 Qt；Web 是显式开关的可选层

- `gui/qt_app.py:62-82`：`SP_WEB_UI`（或 `CSP_WEB_UI`）未设/为 `off` 时 `web_ui_pages()` 为空；`MainWindow` 建 `QStackedWidget` 六页原生页面（`1161-1186`），只有进入已启用页才懒建 WebEngine host（`1246-1323`）。模块导入注释与 `docs/WEB_UI.md:3` 明确：不设开关不会导入 `PySide6.QtWebEngine*`，无 WebEngine 时逐页回退原生。
- `gui/qt_app.py:423-525`：原生 `ThemeSwitch`（标题栏 + 原生设置页）只写 `ui.theme` 的 `dark|light`，与外观背景无关。
- 原生设置页 `gui/qt_app.py:3222-3263` 顶部只有“外观主题”卡片、常规、游戏启动等；对 `gui/qt_app.py` 检索 `backdrop|background_image|background_opacity|panel_opacity|scrim_opacity` 无命中。原生代码中唯一的“背景图”是 `gui/assets/bg.png` 品牌底图，不是用户配置。
- `sc/config.py:54-78`：`ui` 默认已有 `background_image=""`、`background_opacity=0.9`、`panel_opacity=0.9`、`scrim_opacity=0.45`、`background_fit="cover"`、`background_position="center"`，以及 `theme="dark"`。也就是说**配置键已存在且对所有旧配置自动补齐**（`_merge`，`93-101`），不需要为原生另造一套存储。缺省空路径正是“原生外观完全不变”的天然开关。
- `docs/CONFIGURATION.md:204` 也明说这六项属于可选本地 HTML 前端预览的自定义背景，默认原生不读取。

### 1.2 现有原生外观结构（未来接入点）

| 位置 | 已证实事实 | 对图片背景的含义 |
|---|---|---|
| `gui/qt_app.py:836-843, 877` | `MainWindow` 无边框、`WA_TranslucentBackground`，默认 1300×880、最小 900×600，启动时载入固定 `gui/assets/bg.png` 为 `QPixmap` | 窗口已支持透明/自绘，可在圆角裁切内画用户图；但无边框+半透明是真实窗口验收关键 |
| `gui/qt_app.py:1139-1158` `paintEvent` | 先按圆角路径裁切；**仅 dark 且 `_bg` 非空**时 `KeepAspectRatioByExpanding + SmoothTransformation` 缩放到窗口尺寸并居中绘制；随后叠全窗竖向渐变：dark top rgba(...,205) → bottom rgba(...,245)，light top alpha 238 → bottom 248，最后描金边 | 现有深色模式其实已有“固定底图 + 深色蒙版”。若直接换成用户图，固定 205–245 的蒙版会把图压得很暗；原生应把“默认品牌底图/默认蒙版”与“用户图/可调 scrim”分开。当前每次重绘都重采样底图，用户大图更不能照搬 |
| `gui/qt_theme.py:139-275` `DARK_QSS` | 侧栏 `rgba(12,15,20,.72)`，卡片 `rgba(22,27,34,.82)`，按钮/输入/表格/日志本就有不同透明度；`QHeaderView::section` 为不透明 `#151a21`，下拉弹层 `#14181f`，表格 `rgba(6,8,11,.55)`，日志 `rgba(6,8,11,.85)` 等 | 半透明卡片上直接能透出新绘的背景；但表头/弹层/部分控件仍不透明，不能宣称全控件玻璃化。文字本身未随容器透明度淡化 |
| `gui/qt_theme.py:278-303` `LIGHT_QSS` | 浅色侧栏 `rgba(255,255,255,.80)`、卡片 `rgba(255,253,248,.88)`，浅色窗面近乎不透明且**有意不绘深色 `bg.png`**（`qt_app.py:1147`） | light 下图片几乎透不出来，且浅底+亮图/暗图都可能有对比度问题；必须有独立浅色遮罩/面板策略，不能只把 dark 的 alpha 调大 |
| `gui/qt_theme.py:483-577` | 主题是窗口级 QSS（`apply_window_theme` 只设 `MainWindow`，子控件继承），避免整应用重刷；`apply_app_palette` 管调色板；`_apply_native_theme` 动态重着色 `StatCard/StatusPanel/GachaChart` 等自绘控件 | 新背景 QSS 令牌应只随窗口切换，并保持无图时默认 QSS/像素不变；切主题不能重新解码图片 |
| `docs/CHANGELOG.md:3-11`、`docs/THEMES.md` | v1.4.2 原生日夜主题已落地，记录窗口级切换约 0.40 s；THEMES 第 69 行明确主题侧未用真实自定义背景做联合像素验收，第 189 行同义 | 背景原生实现不能破坏既有主题性能回归；Web 背景有后续独立联合验收（见 1.5），原生则完全待做 |

### 1.3 已有背景纯逻辑与安全性（`sc/ui_backdrop.py`，与 Qt 解耦、仅 Pillow）

- 配置模型：`BACKDROP_DEFAULTS/BACKDROP_FIELDS`（`68-76`）；`normalize_loaded`（`212-239`）对不可信旧配置永不抛错：路径去一对引号、非法/控制字符/超长回空，opacity 非数/布尔/NaN/Inf 回默认、越界钳到 0..1，fit/position 非法回默认。`validate_patch`（`242-276`）对设置写入严格：只收六个字段、未知字段/错误类型/非有限数拒绝。允许 `fit ∈ {cover, contain}`，`position ∈ {center, top, bottom, left, right}`（`62-63`）。
- 本地读取：`_validate_local_text`（`310-330`）只允许绝对本机文件，拒绝 URL/`file://`/UNC/`\\?\`/设备路径；`_read_bounded`（`333-362`）先用 `stat` 确认普通文件、≤20 MiB、非空，再最多读上限+1 字节。
- 解码：`prepare_image`（`378-487`）按扩展名与实际魔数双重校验（`ALLOWED_EXTENSIONS` 仅 png/jpg/jpeg/webp/bmp），拒绝 SVG/GIF/错扩展名；`LOAD_TRUNCATED_IMAGES=False`、DecompressionBombWarning 升级为错误，先查宽高（单边 ≤10000、总像素 ≤24 MP）再 `load()`；`exif_transpose` 处理手机照片方向；只接受常见 RGB/RGBA/L 等并转 RGB/RGBA，CMYK/16 位等拒绝；依次尝试 WebP(q82/72/62) 或 PNG/JPEG 回退（`_encode_webp`，`365-375`）并降边（2560→2048→1600→1280）直到 data URL ≤3,000,000 字符；输出对象带源/预览尺寸、编码字节数。所有预期异常映射为安全的 `BackdropError(code)`，**错误文本只含截断后的 basename，不含目录/文件内容/原始异常串**（`82-169`）。
- 缓存：`BackdropCache`（`494-569`）是 LRU，键 `(normcase(realpath), mtime_ns, size)`，上限 4 项/12 MB data URL；缺文件或解码失败会清除该路径旧缓存，命中不重读文件；解码后再次 `stat`，文件变了不插缓存。`runtime_from_settings`（`576-592`）给页面的 DTO 只有 basename、data URL、尺寸、数值选项；没有完整路径。`inactive_runtime`（`595-614`）携带安全的错误码/消息/basename。
- 注意：解码是**在 GUI 线程首次需要时同步执行**（`gui/web_backdrop.py:15-17` 注释并确认），上限本身就是防卡顿手段；测试覆盖了炸弹头不分配等。原生复用时应把首次解码挪到工作线程并保留同一套上限。
- 本环境实测：`python -X utf8 tools\test_web_backdrop_offline.py`（`QT_QPA_PLATFORM=offscreen`）退出码 0；该文件含 17 个 `test_*`（配置迁移/钳制、严格校验、五种格式、透明 PNG+大图降采样、缺失/非普通文件/协议拒绝、伪装 SVG/错扩展/损坏、文件与像素上限、错误本地化、缓存命中/失效/LRU/路径节点不泄露、DTO 无路径、默认→预览→保存→清除→重启、非法草稿不落盘、坏持久化回退、浏览仅原生对话框可取消、mixin 广播）。

### 1.4 已有 Web 背景的运行时、设置与持久化

- `gui/web_backdrop.py:42-115`：`BackdropService` 每窗口懒挂一份（`_csp_backdrop_service`），持 LRU；`runtime_state()` 读 `host.cfg["ui"]` → 有效图返回 active DTO，任何异常→inactive 默认；`prepare_settings()` 只准备不写盘；`broadcast()` 通知已建页面桥。`BackdropBridgeMixin`（`132-168`）只给各页私有桥增加只读 `get_appearance` 槽与 `appearance_changed` 信号，不向 JS 暴露配置/文件对象。六个页桥均继承它（`web_bridge.py`、`web_daily_bridge.py`、`web_gacha_bridge.py`、`web_independent_bridge.py`、`web_overview_bridge.py`、`web_settings_bridge.py`）。
- `gui/web_settings_bridge.py:652-747`：设置页 API `get_appearance_settings`（可拿完整路径回到本地可信设置表单、默认值、运行时、limits）、`preview_appearance`（只验证+准备+返回运行时，不持久化/不广播）、`save_appearance`（先验证并实际解码候选，失败绝不写配置；成功才 `commit_appearance` 并通知）。`choose_background` 委托原生 `QFileDialog.getOpenFileName`，过滤器 png/jpg/jpeg/webp/bmp（`916-928`）。
- `gui/web_settings_bridge.py:887-914` `MainWindowSettingsController.commit_appearance`：只写六个 `ui.*`；保存抛错时逐键回滚到旧值（原本不存在则删键）并抛 `persist_failed`；成功后广播并仅写一条中性日志“界面外观设置已保存并应用。”——不含路径/图片。`sc/config.save` 本身是整份 `json.dump(indent=2)` 直写（`sc/config.py:192-194`），不是原子替换；这是现有通用写盘约束。
- `web/backdrop.js`：运行时只接受 `active===true` 且正则匹配 `data:image/(webp|png|jpeg);base64,...`、长度 ≤3,000,000 的图（`11-12,32-34,63-124`）；建 `#csp-backdrop`/`img` 固定层，`img.decoding=async`、失败 `onerror→reset()` 并报 `render_failed`（`102-112`）。`bindBridge`（`138-151`）挂 `appearance_changed` 拉取 `get_appearance`。设置面板 `mountSettings` 支持 550 ms 路径输入防抖、滑块 70 ms 预览防抖、Enter/失焦即时预览、浏览取消安全、清除、还原、填默认、确认保存；用序号防过期预览响应回写（`476-581`）。**草稿预览不是持久化**，只有“保存外观”写配置。
- `web/backdrop.css`：`#csp-backdrop` 固定全屏 `z-index:-1`、`pointer-events:none`、`contain:paint`；img `object-fit: cover|contain`，`object-position` 五个锚点；img opacity=`--csp-backdrop-opacity`；`#csp-backdrop::after` 用主题决定的 rgb + `--csp-backdrop-scrim-opacity` 叠整图（`51-87,113-139`）。激活时 body 背景透明、装饰星月 `.ambient` 隐藏（`91-107`）。`.card/.panel/.../.rail-nav/.savebar` 等用 `--csp-backdrop-panel-opacity` 与顶部/底部面板色生成半透明渐变，并固定 `backdrop-filter: blur(11px) saturate(1.08)`；小 tile 用 0.58/0.64 倍层级；日志内层透明防重复压暗（`109-159`）。**模糊强度/开关不可配**，是启用背景后的固定卡片毛玻璃，不是对用户原图做模糊；图片本身只被 scrim 覆盖。日间 token 在 `:root[data-theme="light"]` 等（`34-46`），文字不随面板透明而变淡。
- 六页均加载 `backdrop.css/js` 并绑定（`overview/daily/gacha/independent/logs/settings` 的 html/js 均有命中；设置页 `web/settings.js:597-598` 调 `CspBackdrop.mountSettings`）。`web/backdrop.js` 的界面文案（`154-210`）可核对：标题“界面外观”、字段“本机图片/背景图不透明度/面板·控制卡不透明度/主题遮罩强度/铺放方式/对齐位置”，写明“只从本机读取…不上传、不写日志…点击保存后持久化”。

### 1.5 已验收范围与尚未覆盖

- 直接围绕背景的专用测试是 `tools/test_web_backdrop_offline.py`（17 个 `test_*`；同目录另有许多主题/界面/集成测试引用 `backdrop` 资源或主题+底图协同，例如 `test_web_native_theme_offline.py`，本报告未逐一重跑；未发现独立原生背景测试）。本机 `F:\bsp\_research\final-accept-verify\real-window\report.json` 存在，读到 `ok=True, failures=[], checks=162`；`window.web_pages_env="all"`、`native_stack_count=6`，`screenshots/` 有 `integration_{daily,gacha,independent,logs,overview,settings}_light-backdrop.png`、`integration_settings_light-backdrop-preview.png`、`window_overview_light-backdrop.png`、`window_settings_light-backdrop.png` 等；保存后状态为真实 `MainWindow + WebEngine` 临时配置中 `backdropAttr=active, styleBg=0.8, stylePanel=0.75`。这是另一轮留下的真实窗口验收物，本报告只读核对了文件与字段，没有重跑或修改它；`docs/WEB_UI.md:162,180`、`docs/THEMES.md:69,156`、`docs/PACKAGED_ACCEPTANCE.md:173` 与之相互印证（打包验收截图 `05_settings_dark.png`，设置页含“界面外观 / 本地存储 / 常规”）。
- 结论：**启用 Web 的六页**已有从设置到像素、从配置到重启的完整实现；**纯原生模式零接入**。这是我们要补的差距，不应重复已完成的 Web 设计；也不应把 Web 的 profile/QWebChannel/JS 运行时当作原生依赖。

### 1.6 现有 Web 背景的已知限制（后续可另立优化，不阻塞原生 MVP）

1. 一张全局图供六页共用，没有每页独立图/每页开关；混合模式下只影响被 `SP_WEB_UI` 选中的页。
2. 首次非空解码同步在 GUI 线程（有上限但 24 MP 手机照片仍可能造成可感知首帧等待）；缓存是编码后的 data URL，Base64 比原始 WebP 约大 1/3，Web 端还要再解码一次。
3. 预览最长边 2560；4K/高 DPI 全屏铺满时可能放大发软。容器在 Web 端由 Chromium 处理 DPR，一般无原生手工缩放问题。
4. `background_fit`/`position` 只有 cover/contain 与五个固定锚点，无自由取景/缩放；卡片 blur 固定 11px，无用户模糊或夜间自动压暗幅度；但 `scrim_opacity` 可调。
5. 原图仍依赖用户磁盘原位（不复制入应用数据），移动/删除后运行页回退默认主题并在设置页报缺失；`config.json` 明文保存绝对路径。
6. 已实现深浅两套 token；最终观感仍取决于用户图片（纯白底、强对比/高频细节可能让浅色文字吃紧或画面杂乱），需要真实截图/对比度验收，不能只凭 token 行数宣称任何图都清晰。
---

## 2. SRA 官方上游对标（静态源码核实）

### 2.1 来源、版本与可信度

- 官方仓库：<https://github.com/Shasnow/StarRailAssistant>（GitHub API 返回默认分支 `main`，许可证 `AGPL-3.0`，描述为崩铁自动化助手）。本次把 `main` 浅克隆到系统临时目录只读检索，pins 到发布提交 `af11c3f`（v2.29.0-beta.2 预发布）；并拉取稳定 tag `v2.28.1` 对比相关文件。**未安装/运行 SRA、未执行其测试、未读取任何第三方解读。** 因此文件路径、字段、调用链是已证实；截图观感、不同显卡/DPI 下实际像素、真实耗时是未验证。
- 官方 README（<https://github.com/Shasnow/StarRailAssistant/blob/main/README.md>）给出产品预览截图（托管在官方文档站 `https://starrailassistant.top/_astro/softwaremain2.C3xP9Cen_6MuUy.webp`）、功能与运行说明；README 只作产品定位与官方截图来源，功能细节以下面源码为准。
- 许可正文：仓库根 `LICENSE` 为 GNU AFFERO GENERAL PUBLIC LICENSE Version 3, 19 November 2007；GitHub API `license.spdx_id = AGPL-3.0`。

### 2.2 桌面端真实体验（从设置入口到首页合成）

| 维度 | 已证实的实现 | 来源（commit `af11c3f`） |
|---|---|---|
| 设置入口 | 桌面设置页“显示（Display）”分组：一行图标 + `背景图片` 标签 + 右侧宽 400 的 `TextBox`，占位提示路径；`Text="{Binding DisplaySettings.BackgroundImageUri}"`。**没有浏览/选择文件按钮**，也不见裁剪、预设缩略图、滑块以外控件 | `SRAFrontend/SRAFrontend.Desktop/Views/SettingsPageView.axaml:225-258`（中文化标签见 `Localization/Resources.zh.resx:105-109,219`） |
| 输入是什么 | 自由文本 URI：默认空串；描述“背景图片 URI，可以是本地路径或网络 URL”。`DisplaySettings` 数据模型给 `backgroundImage.uri` 空串默认、`backgroundImage.opacity=1.0`、`controlPanel.opacity=0.9`，注释写不透明度范围 0–1；Pydantic 镜像字段同默认（`SRACore/models/app_settings.py:83-95`） | `SRAFrontend/SRAFrontend/Models/AppSettings.cs:231-246` |
| 内置还是自选 | **有内置默认图，无图库浏览器**：`SRAFrontend/SRAFrontend/Assets/background/default.jpg` 以 `<EmbeddedResource>` 编进桌面前端程序集，`AppService` 用 `GetManifestResourceStream("SRAFrontend.Assets.background.default.jpg")` 载成 `static byte[] DefaultImage`；Python 核另有字节一致副本 `SRACore/assets/background.default.jpg` 作服务端默认。两文件大小均 1,655,329 字节，SHA-256 前缀 `D67AA7F56A82F214`。本机只读解析：JPEG、1920×1080、RGB、progressive、含 ICC、无 EXIF。除外，还有两个魔法词 `shasnow`、`yumemizukimizuki` → 固定远程画廊 PNG（`https://shasnow.top/gallery/starrailassistant/<name>.png`），首次下载缓存到用户数据目录 `cache/backgrounds/<name>.png`；桌面前端用 `OrdinalIgnoreCase` 匹配。不是可浏览的内置图库 | `SRAFrontend/SRAFrontend/SRAFrontend.csproj:22`；`SRAFrontend/SRAFrontend/Services/AppService.cs:13-19,53-79,111-155`；`SRACore/services/app_info_service.py:16-23,99-151`；`SRAFrontend/SRAFrontend/Data/DataPath.cs:15-20` |
| 背景不透明度 | 桌面滑块 `Minimum` 未写（默认 0）、`Maximum=1`、`TickFrequency=0.01`、`IsSnapToTickEnabled=True`，右侧直接显示绑定数值；写回 `DisplaySettings.BackgroundOpacity`。首页 `Image Opacity="{Binding ImageOpacity}"`，`ImageOpacity => Display.BackgroundOpacity`。它是整张图片相对窗口底色的 alpha，不是面板透明度 | `SettingsPageView.axaml:244-258`；`ViewModels/HomePageViewModel.cs:38`；`Views/HomePageView.axaml:14` |
| 面板/卡片透明度 | 单独滑块 `ControlPanelOpacity` 写 `controlPanel.opacity`；首页底部 `suki:GlassCard ... Opacity="{Binding GlassCardOpacity}" IsOpaque="True"`，`GlassCardOpacity => ControlPanelOpacity`。即控制卡整体按此值淡入淡出，且卡片被标为不透明玻璃，不是把底图磨砂透进卡片 | `SettingsPageView.axaml:259-273`；`HomePageView.axaml:20`；`HomePageViewModel.cs:39` |
| 画在哪、哪些页 | **只有桌面首页 `HomePageView` 的顶层 Grid 第一层放背景图**：`Border CornerRadius="24" BorderThickness="1" ClipToBounds="True" Margin="8"`，内为忙碌态包裹的 `<Image Source="{Binding BackgroundImage}" Stretch="UniformToFill" Opacity="{Binding ImageOpacity}" />`；其上是 `Grid RowDefinitions="*, Auto" Margin="50"`，底部一行放控制面板。`MainWindow` 其他页面是 `TaskPageView` 等常规主题页；全树检索图片控件只有首页引用背景绑定（另有云游戏实时帧、窗口图标等无关图）。因此不是把 `MainWindow` 全窗重绘成图片皮肤 | `SRAFrontend/SRAFrontend.Desktop/Views/HomePageView.axaml:10-22`；桌面 `Views/` 页面清单与图片控件检索 |
| 铺放/缩放/取景 | `Stretch="UniformToFill"`：等比放大到铺满带圆角边框的首页区域，超出裁掉（等价 CSS cover）；未写 Alignment/Offset/Transform/RenderTransform，即默认居中，无用户平移、缩放、焦点、cover/contain 切换。图片被 24 px 圆角 + 1 px 边框 + 8 px 外边距的 Border `ClipToBounds` 包住；上面是独立的 50 px 内边距内容网格。无位图缓存按窗口多尺寸预缩放代码，缩放由 Avalonia Image 布局/渲染做 | `HomePageView.axaml:10-22` |
| 模糊/压暗/颗粒/滤镜 | 首页背景 Image 无 `BlurEffect`、无 `OpacityMask`、无叠加半透明压暗层，只有整图 Opacity 用户设置和圆角裁切；桌面没有背景模糊/压暗滑块。Web 端是另一套固定 CSS（见 2.3）。桌面主题切换代码被注释（ThemeText 等），当前不是由用户明暗主题驱动背景色 | `HomePageView.axaml:10-22`；`SettingsPageView.axaml:228-235` |
| 与文字/卡片叠放 | 首页背景在下；底部 `GlassCard` 控制卡在上，卡片自身 `Opacity` 由 `controlPanel.opacity`（默认 .9）控制、`IsOpaque=True`。首页没有额外标题文字盖在背景上（其余主页面文本在各自主题面板上，不叠这张背景图） | `HomePageView.axaml:10-22`；`HomePageViewModel.cs:38-40` |
| 何时加载/更新 | `HomePageView.OnLoaded` 触发一次 `UpdateBackgroundImageAsync()`；VM 先置 `IsLoadingImage=true`（绑定 BusyArea），`await appService.GetBackgroundImageAsync()` 取 `byte[]`；若与 `_currentSource` 不同引用则 `Dispose` 旧 Bitmap、`new Bitmap(new MemoryStream(bytes))` 解码、记源，再把同一 Bitmap 给属性并 `IsLoadingImage=false`。**没有实时预览或属性变更订阅**：修改设置只自动保存，首页是否即时变化取决于下次 OnLoaded；桌面不保证边滑边看 | `Views/HomePageView.axaml.cs:14-18`；`ViewModels/HomePageViewModel.cs:23-39` |
| 本地持久化 | `SettingsService` 构造 `AppSettings`，启动 `Load()` 从 `DataPath.SettingsJson`（Windows `%APPDATA%\SRA\settings.json`，常量见 `DataPath.cs:15` 与 `SRACore/util/const.py:25-31`）反序列化；`Display` 的属性变更触发 `ScheduleAutoSave()`：800 ms 防抖、取消前一次、后台 `SaveAsync` 串行锁写 JSON（重试 5 次）。所以改路径/拖滑块后短延迟自动保存，无“保存外观”确认按钮；路径只是设置字符串，不会复制/导入原图；魔法词另有下载缓存文件 | `Services/SettingsService.cs:16-24,32-60,62-92,140-205`；`DataPath.cs:15-20`；`Models/AppSettings.cs:231-246` |
| 默认图/失效回退 | `AppService.GetBackgroundImageAsync`：配置去双引号并 Trim 后为空→`DefaultImage`；魔法词先读/下缓存，失败→`DefaultImage`；普通值命中进程内 `_imageCache` 直接返回；`http` 开头走 `HttpClient.GetAsync`，成功（2xx）解码前只检查状态码并存字节；非 2xx 会继续 `File.ReadAllBytesAsync(rawUri)` 后异常；异常一律 `catch→DefaultImage`（记日志含异常消息）。因此缺文件、网络失败回到内置默认图，不是空白/崩整个应用。**但无效图片字节在 `GetBackgroundImageAsync` 返回前不验证**；桌面 VM `new Bitmap` 无 try/catch，坏字节不保证同样回退到默认（此后果为静态推断，未运行验证） | `SRAFrontend/SRAFrontend/Services/AppService.cs:53-109`；`HomePageViewModel.cs:23-36` |
| 服务端副本 | Python `SRACore.services.app_info_service.AppInfoService.background()`：读 `self._settings.settings.Display.backgroundImageUri`（SettingsService 按文件 mtime 热重载），同样空→默认；魔法词走缓存/下载；普通值命中 `_image_cache`；`lower().startswith("http")` 用 `urllib.request.urlopen(timeout=15)` 下载，否则 `Path(raw_uri).read_bytes()`；成功存进程字典返回；任何异常→默认图字节。默认图读失败时返回空 `b""` | `SRACore/services/app_info_service.py:73-151`；`SRACore/services/setting_service.py:23-32` |
| 性能/资源（源码级，无实测数字） | 桌面：默认图进程级静态一次读取；每个不同 URI 的原始 `byte[]` 永驻 `_imageCache`（无容量/条数/淘汰上限），应是“成功后不重复读/下载/解码”的设计；首页只在 OnLoaded 刷新，离开再回或重启再解码；Bitmap 换源时 Dispose；请求期间 BusyArea。HTTP 失败会多余尝试把 URL 当文件名读。服务端另有自己的无上限字节字典与磁盘缓存。以上是代码行为，不声称启动耗时/内存数值 | `AppService.cs:53-109,111-155`；`HomePageViewModel.cs:23-36`；`app_info_service.py:73-151` |

**桌面体验小结（已证实部分）：** 用户把一个路径或 URL 粘进“设置 → 显示 → 背景图片”，可选拖 0–1 不透明度、控制面板不透明度；约 0.8 s 后自动存到本地设置。回到/重启到首页时，图片（或内置默认图）在带 8 px 外距、24 px 圆角边框中居中裁切铺满，底部一张独立透明度的控制玻璃卡压在上面。仅首页；没有浏览器/图库/裁剪器/模糊开关/压暗开关/实时预览代码。没有内置图库挑选界面，但有一张默认内置图 + 两个远程彩蛋关键词。**“居中裁切、整图透明、玻璃卡在上、失效回默认图”是它真正值得借鉴的四个体验要点，不是一堆滤镜参数。**

### 2.3 Web UI / Server 的资源管线（与桌面不同的一套表现）

- 路由：`SRAServer/controllers/app.py:12-15` `GET /api/app/background` → `await core.app.background()` → `Response(content=data, media_type="image/jpeg")`。**无论实际是 JPG/PNG/其他，响应头固定 `image/jpeg`**；只有默认/普通成功路径；坏的配置内容可能照样以 200 返回原始字节，浏览器 `<img>` 解码失败再走各页兜底。
- 鉴权：`SRAServer/middleware.py:14,37-39` 把 `/api/app/background` 与 `/api/auth` 放进 `_ANONYMOUS_PATHS`：即使设置了 `SRA_ACCESS_TOKEN`，背景接口仍无需令牌可达（Web 登录页要用它）。这是官方有意设计，但说明配置为远程 URL/魔法词时，服务端会取远端图；若背景是本机私人图片，能访问该服务的客户端可匿名取图（本机/局域网部署需知悉）。
- Web 前端：`SRAFrontend/srafrontend-webui/src/configs/siteConfig.ts:12` `bgUrl:'/api/app/background'`。`App.vue:23-34` 非 bare 路由渲染 `NavBar`、`HeroSection`（除非 `route.meta.hideHero===true`）、内容、页脚；router 中云游戏页 `hideHero:true`（`router/index.ts:46-55`），其余常规页共用同一个 Hero。Hero 是 `height:100svh` 的首屏大图区域：`<img class=hero-bg :src=siteConfig.bgUrl fetchpriority=high decoding=async @error=bgFailed=true>`，失败隐藏图露出主题兜底渐变；CSS `object-fit:cover; object-position:center; animation:hero-zoom 22s ease-in-out infinite alternate`（scale 1→1.06），上面 `.hero-scrim` 固定黑色竖向渐变 rgba(0,0,0,.4)→.14(45%)→.28，标题白色带 text-shadow；标题区 z-index 2。下方其余内容仍是主题表面，不是全站铺同一张图（`components/HeroSection.vue:1-12,52-53,149-215`）。
- 登录页：`LoginView.vue:5,115-164` 用同一 `/api/app/background` 作整页 `.login-bg`：cover、center、`transform:scale(1.08)`、`filter: blur(18px) saturate(1.15) brightness(0.9)`；上叠 radial-gradient 黑色中心 16%→边缘 42% 的 scrim；登录玻璃卡表面 92% 主题色 + `backdrop-filter: blur(14px) saturate(1.4)`。因此登录页是固定重模糊+压暗，**不是用户可调**。
- Web 端是否读取 `backgroundImage.opacity` / `controlPanel.opacity`？对全仓前端检索只见 schema/本地化/演示数据，没有 Hero/Login 使用这两个值：背景固定显隐层渐变，卡片固定主题色。`SettingsService` 通过 OpenAPI schema 动态生成设置表单（`src/views/SettingsView.vue:61-98,158-201`），`src/demo/v1.json:1674-1695` 的 Display schema 包含两个字段，`PUT /api/settings`（`SRAServer/controllers/settings.py:16-29`）可改并写回同一 settings.json。所以 Web 设置页可改 URI/数值，但当前 Web 渲染只用 URI 选出字节，不体现桌面那两个 Opacity 滑块的效果（源码结论；未启动验证 UI 控件具体渲染）。
- 性能/限制：服务端首次或每个不同 URI 都经 Python 同步 I/O 放线程读取/下载（`asyncio.to_thread` 仅普通分支），缓存无淘汰；下载成功状态码≠2xx 且非魔法词时，若返回非2xx不会自动改走默认？Python 分支 `urlopen` 对非2xx抛 HTTPError→catch→default，与 C# 不同；超时 15 s 仅 Python urllib；C# `HttpClient.GetAsync` 超时取决于命名客户端配置，未逐层追。无论哪端，**任意大小/像素数的字节可进内存/缓存，任意 HTTP(S) 由内置客户端请求，无用户确认**。Web 的 22 s 动画/18 px blur 是 CSS 渲染成本，在低端集显/远程桌面上的实际帧率未测，不编造数值。

### 2.4 关键对照：SRA 当前实现 vs CSP 已有/待补

| 能力 | SRA 当前桌面 | SRA 当前 Web | CSP 现在（可选 Web 六页） | CSP 默认原生六页 |
|---|---|---|---|---|
| 是否默认可见 | 是（但只首页） | 是（开启服务端 WebUI） | 否，需 `SP_WEB_UI` | 是窗口但**无用户图** |
| 用户选图入口 | 设置→显示，自由文本框（路径/URL/魔法词），无浏览按钮 | 同一 settings.json 的 schema 表单 | Web 设置→界面外观：绝对路径输入 + 原生文件选择 PNG/JPG/JPEG/WebP/BMP + 清空/还原/填默认 | 无 |
| 内置图 | 1 张嵌入默认 1920×1080 JPG；2 个远程关键词 | 同一默认/远程关键词，经 API | 不内置用户背景；空=月夜银厅默认；已有品牌 `bg.png` 仅原生默认品牌装饰，不算可选图库 | 仍用品牌 `bg.png`(dark) |
| 来源限制 | 本地或 http(s)，任意路径可读即行；无扩展/大小/像素/超时统一限制 | 服务端同一设置，可远程 URL，匿名接口 | 仅本机绝对路径；拒 URL/UNC/file:///设备；格式白名单；有界读取/解码 | — |
| 默认图/失效 | 空、读取异常、下载失败→嵌入默认图；坏字节桌面解码无本地回退 | 后端异常→默认图；前端 img error→隐藏露出渐变 | 空/缺文件/坏图/超限/格式错→回到原主题并在设置页给安全错误；不写坏路径 | 固定品牌底图，无用户配置 |
| 铺放 | 首页 UniformToFill 居中、圆角 24+边框+8px 外边距 | Hero cover center；登录 cover center + scale1.08 | cover/contain + center/top/bottom/left/right | 品牌底图 dark only：KeepAspectRatioByExpanding 居中 |
| 图片透明度 | 0–1 滑块，直接整图 Opacity，默认 1 | 未见使用该设置 | 0–1 百分比、草稿实时预览、保存，默认 .9 | 无 |
| 面板/遮罩 | controlPanel.opacity 整体卡透明度，IsOpaque=True；无独立遮罩/压暗可调 | 固定暗渐变 scrim；玻璃导航 blur 固定 | panel_opacity 0–1 控制卡片表面；scrim_opacity 0–1 随主题暗/亮纱；默认 .9/.45 | 无控件；代码固定窗面渐变 alpha 205–245 |
| 模糊 | 首页无模糊 | Hero 无图模糊（导航 glass blur12）；登录固定 blur18，卡片 blur14 | 卡片固定 frosted blur11px+saturate1.08，仅启用时；用户原图不模糊，强度不可调 | 无 |
| 日夜主题关系 | 当前桌面设置页主题项被注释，背景无日/夜两套；卡片外观跟随 SukiUI 主题 | OKLCH 主题/明暗 UI，但 Hero/登录页均用固定黑 scrim、白字，不随背景像素自动调 | 原生/Web 有 `ui.theme` dark/light；背景 token 两套，真实浅色+底图验收截图见 1.5 | 原生已有 dark/light；背景待接两套 |
| 持久化 | `%APPDATA%\SRA\settings.json` 约 800ms 防抖自动写 | 同文件；Web PUT /api/settings | CSP `config.json` 的 `ui.background_*` 显式预览→点保存才写，失败回滚 | 键已在默认但原生不读 |
| 实时调整 | 无预览绑定，只在首页 OnLoaded 读取；滑块约 0.8 s 后自动存 | 保存设置后需页面重载/重新请求才更新图；滑块数值未用于 Web 渲染 | 路径/滑块/下拉草稿走本地桥实时预览；保存确认后广播六页；失败回草稿/默认 | 待做 |
| 安全/隐私 | 无格式与大小边界；读任意本地文件路径；允许任意远程；日志可能含异常/缓存绝对路径；git 等不涉及 | 匿名背景端点；远程抓取无大小限制；固定 MIME 不实；缓存无淘汰 | 白名单魔数+像素/文件/输出/缓存上限；仅本机；失败安全文案；运行 DTO 无全路径；日志中性；完整路径仅本机明文 config/设置表单 | 原生需沿用同一安全核心，不照搬 SRA 宽松输入 |

**可借鉴（实现独立自研）：** 单张内置默认图让“没配图”也好看；把图作为窗口/页面底层、控件卡覆盖其上的简单心智模型；图片透明与面板透明分开两个旋钮；自动保存减少操作步骤（如果原生采用，建议保留显式保存/可撤销更安全，至少防抖写盘失败要可见）；缺图/无效回默认图而非阻断启动；同源字节缓存避免切页重复读取/解码；Web 登录页的“同一张图重模糊+压暗作为低干扰背景”是可选视觉扩展。

**不应照搬：** 无格式/大小/像素上限直接读整文件或下载；允许任意 URL 和将本地路径经匿名 Web 接口外带；把响应 MIME 固定成 image/jpeg；无界字节缓存；坏字节可能导致桌面 VM 任务异常；修改后无实时预览/无加载取消；只给整图透明度却让 Web 忽略它造成双端不一致。**CSP 已有 Web 背景在这些维度大多已做得更稳，应保留自己的安全模型，只借 SRA 的产品思路。**

### 2.5 许可与版权边界

- SRA 官方仓库是 **AGPL-3.0**（根 `LICENSE`；API 元数据一致）。AGPL 是强 copyleft：如果直接复制其代码并与 CSP 分发/组合，通常触发提供对应源代码、保留许可与声明等义务，且网络交互场景还有额外源码提供条款；具体是否/如何落到 CSP 需要专业法律判断。本项目 README 第 186 行与 `THIRD_PARTY_NOTICES.md:7` 明示 **CSP 自有代码没有附加开源许可证、公开可见不等于允许复制再分发**。因此不能把 SRA 大段代码搬进 CSP；独立按本文的行为观察重写、不复制表达，是更清晰边界，但本报告不是法律意见。
- SRA 随包的 `default.jpg`、`background-lt.jpg`（旧 tag 见）、远程画廊角色图、图标、文档/截图均属其素材/第三方内容，不因代码开源就自动获得在 CSP 中再分发的许可；角色图还涉及游戏/画师版权。**不要复制 SRA 默认图、远程图、代码片段、文案大段。** CSP 默认无用户图时继续用自己的月夜银厅/日间主题即可；若用户选内置示例图，应使用 CSP 自制原创/已清权素材并记录来源与许可。既有 CSP `web/backdrop.*`、`sc/ui_backdrop.py` 已是项目自研实现，无证据表明其复制了 SRA，本报告不再复制任何实现代码。
---

## 3. 最合理的落点、差距与模块方案

### 3.1 落点判断：默认原生优先，现有 Web 不返工

| 候选落点 | 用户能否默认获得 | 现状 | 建议 |
|---|---|---|---|
| 默认原生 Qt Widgets 六页 | **能**，不设任何环境变量就是它 | 只有固定品牌底图+日夜主题；无用户背景入口、无读取、无测试 | **首选 MVP**。这是真实用户默认看到的界面，也是与“像 SRA 那样在设置里选图、首页/窗口变背景”的差距所在 |
| 现有可选本地 Web UI 六页 | 仅显式 `SP_WEB_UI` 且环境有 WebEngine；无 WebEngine 会退回原生 | 功能已齐全并有离线+真实窗口验收证据；已有比 SRA 更细的控制 | **不再设计/重写**。保留作为行为与测试基线；只在共享核心/提交函数重构时保证回归 |
| 两者都要（原生+Web 一致） | 混合模式下各页外观要一致 | 原生待做；Web 已有 | 若用户希望“无论原生/HTML 页都同一套外观”，在原生 MVP 稳定后把两者接到同一服务/提交/广播即可；不等同于 MVP 必须同时做 |

> 若你的实际用户都通过 WebEngine 版运行，或产品已决定尽快用本地 HTML 替换原生六页，则额外投入原生背景的优先级可降低；但按当前默认入口与文档状态，**不先做原生就等于大多数时候功能不可见**。这不是替用户拍板，而是现状推导。

### 3.2 可复用的已有件（不要重造）

- **纯安全核心全部复用**：`sc/ui_backdrop.py` 的默认值/字段、`normalize_loaded`、`validate_patch`、`BackdropError` 本地化文案、本地路径校验、字节上限、格式/像素检查、EXIF 方向、LRU 键/失效逻辑都可作为共享底层；它不依赖 Qt，原生也能调用。现有 Web 的 data URL/DTO 生成留作 Web 适配器。
- **配置模型复用**：沿用 `ui.background_image/opacity/panel_opacity/scrim_opacity/fit/position`，不新建第二组 `native_background_*`。否则用户切到 Web 时看不到同一设置、文档要维护两套口径，打包/迁移风险翻倍。`ui.background_*` 空串即关闭，正好保证旧用户/未设置用户原生观感 100% 不变。
- **控制器/缓存思想复用**：现有 `BackdropService`（每 `MainWindow` 一份、懒创建、LRU、只读状态/候选准备/广播）与 `MainWindowSettingsController.commit_appearance`（先解码再写盘、失败逐键回滚、成功广播、中性日志）是正确的骨架。`gui/web_backdrop.py` 的 QWebChannel `BackdropBridgeMixin` 只是 Web 页面桥的薄层，**原生不要依赖它/QWebEngine**；在共享服务层抽出或并行实现原生订阅者更清晰。`sc/ui_backdrop.py` 本身不 import Qt，`gui/web_backdrop.py` 也只 import QtCore 不 import WebEngine，但命名/桥职责仍属 Web 层，重构时保持现有公开名以免破坏 17 项测试与六页桥导入。
- **视觉基础复用**：原生 dark 的侧栏/卡片已是半透明，light 的侧栏/卡片有 .80/.88 alpha；原生 `paintEvent` 已有圆角裁切与居中扩张铺图；`ThemeController`/`_native_theme` 已有共享切换通道。可在此之上做主题感知背景，不必换 UI 框架或引入 WebEngine。
- **不引入新依赖**：Pillow 已是项目依赖（`THIRD_PARTY_NOTICES.md` 列 Pillow 13.0.0；`ConvenientSilverPalace.spec` 已 hiddenimport `PIL.Image`），PySide6 已有 `QImage/QPainter/QPixmap/QThreadPool` 等；不需要 OpenCV、网络库或新图片解码器。

### 3.3 推荐的原生架构（方案，不写功能代码）

1. **共享安全栅格层（`sc/ui_backdrop.py` 演进）**：把“有界读取→魔数/格式/像素校验→安全解码/定向→颜色模式归一→按目标边长缩放”抽成可复用内部步骤，返回编码后的预览字节（及源/输出元数据）或 RGBA 像素，由 Web 包装成 data URL、由原生喂给 Qt。Web 继续用现行 20 MiB/24 MP/单边 10000/输出上限 3,000,000 字符等默认；原生可按物理像素设置目标边长（如覆盖常见 4K 物理宽度上限，仍远小于 24 MP 源上限），不要再走 Base64/JS。旧 `prepare_image/prepare_settings` 行为与返回值保持不变；原图/解码像素都只在内存，不写缓存文件、不上传。
2. **原生背景控制器（建议新文件 `gui/native_backdrop.py`，名字可改）**：每窗口一份，持有解码后的 `QImage`/必要的小尺寸预览、路径+mtime+size 键、generation/取消标志、加载中/错误/active 状态；向设置面板和绘制层发信号。首次非空图在 **Qt 工作线程/Pillow 后台**加载，不阻塞首帧或主题切换；结果回 GUI 线程仅做轻量 QImage 构建/替换。旧请求晚到丢弃；切页不重读；文件删除/修改在重试或重新显示时可失效；记录缓存命中、状态切换耗时（不记路径/图像）。只有 native 使用、纯原生不 import WebEngine。
3. **原生主题/绘制整合（`gui/qt_theme.py` + `gui/qt_app.py`）**：
   - 保持“未启用时字节级旧路径”：`background_image` 空或加载失败/加载中时，仍走现有 `_bg`+渐变+QSS；默认用户零变化、易回滚。
   - 激活时 `MainWindow.paintEvent` 在圆角裁切内先铺底色/用户图（`cover`：按比例填满裁剪；`contain`：完整显示留主题底色；按五个锚点对齐），按 `background_opacity` 画图，再叠随主题的 scrim（dark 深纱 / light 浅纱，强度 `scrim_opacity`），最后主题渐变只作底色/必要边框，不再叠原固定 205–245 深蒙版。绘制用预缩放的物理像素缓存，避免每次 paint 重缩原图。
   - `panel_opacity` 驱动窗口级 QSS 的卡片/侧栏等半透明表面；**不要全局重刷所有应用控件**，沿用窗口级样式并只更新必要令牌/repolish；文字、焦点环、选中态、错误色保持主题语义色不随 alpha 淡化。面板 opacity=1 应完全不透；=0 时表面全透但文字仍可读性风险由 UI 提示/最小建议约束或用户自担，需在验收中拍板。原生不承诺卡片背景模糊（Qt 任意子控件实时 backdrop blur 成本高且非 SRA 桌面行为）；先做纯透明度+scrim，可选扩展再评估预模糊。
   - `_apply_native_theme` 切主题时只换 scrim/面板 token/QSS 并重绘，不重读不重解码；在系统调色板、DWM、标题栏渐变处检查对比度。`background_opacity` 是整张图在底色上的 alpha，scrim 是图之上的纱，panel_opacity 是卡片表面；三者在 dark/light 下合成顺序固定并写成设计契约。
4. **设置入口（`gui/qt_app.py:_page_settings` + 建议新 `gui/native_appearance.py` 封装控件）**：原生设置页“外观主题”卡片下新增“界面外观”卡片，初版与已有 Web 语义对齐：本机图片只读路径框/“浏览…”（复用 png/jpg/jpeg/webp/bmp 过滤器，取消安全）/“清除”；三个百分比滑块（背景图、面板/卡片、主题遮罩）；铺放下拉（铺满/完整显示）与位置下拉（中/上/下/左/右）；错误/状态文案直接取 `sc/ui_backdrop` 已本地化中文/英文；控件可访问名/焦点顺序/键盘可操作。采用**草稿/预览→保存外观→还原为已保存→填入默认值**（或清晰标注“预览未保存”），路径输入防抖、滑块预览节流/合并，保存失败保留旧配置并提示；保存成功更新 native 并广播已存在的 Web 订阅页。原生没有 Web 时也能用；不要把完整路径写日志/标题/错误。若想先做更小版本，第一刀可只交付“浏览+清空+保存背景路径+整图不透明度”，面板/遮罩沿用默认或作为第二阶段，但最终建议与 Web 现有六项一致，避免两个入口填同一 config 却效果不同。

### 3.4 配置/持久化与回滚设计

- **复用六键，不增必填项**：`ui.background_image:str`（默认 `""`，本机绝对路径；原生选择器产生的路径可能含中文/空格/引号，保存原始内容并像现有 Web 一样只去一对输入引号）；`ui.background_opacity:number 0..1`；`ui.panel_opacity:number 0..1`；`ui.scrim_opacity:number 0..1`；`ui.background_fit:"cover"|"contain"`；`ui.background_position:"center"|"top"|"bottom"|"left"|"right"`。无 `enabled` 布尔、无图片字节/缩略图/Base64 入配置。是否开启由路径非空决定，清空即关闭。
- **读**：`config.load()` 深合并默认再迁移；原生启动只读 `ui.*`，坏类型/越界按 `normalize_loaded` 安全回退；坏路径不抛到窗口构造，不影响任务、热键、游戏功能。保留原持久化字符串，设置页告知不可用以便用户重选/清除。
- **写**：只经统一校验/解码的提交函数写入六键并 `config.save(cfg)`；先准备候选不广播草稿；写盘失败在内存逐键恢复旧值，不广播成功。建议后续把现有直写改为同目录临时文件+`os.replace` 原子写并保留备份（属通用配置加固，可独立于背景），MVP 至少保持现有事务回滚语义并测试。保存成功后统一通知原生绘制层与已建 Web 订阅者；Web 设置入口保存也通知原生层（目前 `commit_appearance` 只 `service.broadcast()` 给 Web 桥）。原生预览不写盘、不更新 cfg、不通知其他页；点保存才全局生效。
- **不修改旧配置/默认分支**：当前仓库真实 `config.json` 与生产 `dist` 不动；实现阶段所有写测试用临时目录/临时 config 副本。默认/旧版本所有六键回默认空串，旧界面完全不变。
- **回滚**：功能层可环境变量/开关在发布版暂时禁用（若加入，应只是熔断，不成为用户必须配置才能用的功能）；异常自动落回默认主题视觉；用户清除图片即恢复原外观；配置键向后兼容，旧程序读到多出的六键会保留在 cfg 中不崩（`_merge` 保留未知键），不会读到半旧半新私有格式。新增可选键必须可选、默认关闭。

---

## 4. 关键工程风险与对策

### 4.1 大图、畸形图、安全解码、内存与启动速度

- **威胁**：解压炸弹（几 MB PNG 解出上亿像素）、截断/损坏 JPEG、伪装扩展、SVG/GIF/动画/多帧、CMYK/16-bit/HDR、EXIF 方向错误、超长窄图、权限/目录/设备/UNC/符号链接、读取时文件被替换、恶意路径控制字符。SRA 直接读整文件/下载后交运行时，不能照抄。
- **对策**：全部走现有 `sc/ui_backdrop` 的白名单/尺寸上限/截断禁用/警告升级策略；不要用 Qt 直接加载原始路径绕过已校验字节（`QPixmap(path)` 可能绕过部分预检/同步阻塞）。新增原生目标尺寸也要在解码前验证头；对异常只返回安全错误码。限制预览编码/像素缓存总量（如 LRU 1–2 个已缩放 QImage，不存 24 MP 原图两份），不新增磁盘缓存；不上传、不建缩略图文件。
- **速度**：现有 Web 首次同步解码在 GUI 线程，长任务/主窗口构造时不可复制；原生放到工作线程并有 generation 丢弃旧任务，启动后空闲/首次进入再加载，先显示默认主题再淡入或直接就绪（不阻断首帧）；缓存以路径+mtime_ns+size 命中，切主题/切页/拖滑块不重读文件，滑块只重合成。不超过缓存上限时保留一个解码预览，多个只保留当前；重采样只在尺寸/DPR 改变时做，拖动窗口只重绘/必要时异步缩放。Pillow 对 JPEG 可用 `draft`/缩略解码降低大图解码成本（需与 EXIF 方向核验配合），但作为优化不改安全结果。
- **验收**：构造已知炸弹头（宽/高声明超限但不实际分配巨大内存）、截断/错魔数/大文件/奇怪模式，断言被拒且 RSS/主线程不长时间阻塞；同时测量正常 12–24 MP 手机 JPEG 首次加载与缓存命中的主线程阻塞、内存峰值（目标阈值实施前与用户定，不在本报告伪造数字）。

### 4.2 高 DPI、多屏、窗口缩放与无边框半透明

- 原生窗口 `WA_TranslucentBackground + FramelessWindowHint`、圆角 clip；背景需按设备像素比（`devicePixelRatioF`）与当前屏幕/窗口物理尺寸生成位图，而不是把逻辑 1300×880 图硬拉大；否则 125/150/200% 缩放发软或浪费。`contain` 留白颜色随主题/圆角填充；窗口缩放 To 900×600、最大化、从普通屏拖到不同 DPI 屏（`screenChanged`/`QScreen.logicalDotsPerInchChanged`/resize）要重取目标尺寸/缓存失效，避免一帧旧比例错位。
- Windows 上启动/恢复屏幕、远程桌面改变 DPI、Qt 返回的 DPR 可能异步；需要“按 key（路径+mtime+物理目标尺寸+DPR）缓存”，不能只按逻辑尺寸。跨屏时旧加载结果用 generation 丢弃，避免抖动循环重采样。不要改变无边框 resize 命中、圆角边缘抗锯齿/金边；透明窗的未覆盖像素保持透明，不出现黑边/白边。若背景图带透明通道，叠在主题底色上合成再裁剪，避免窗口透明穿出桌面。
- Web 提供对照基线：CSS 自动 DPR/`object-fit`；原生自绘必须自证。离线可渲染到 `QImage` 校验几何；多屏 DPI 切换与最大化为**真实窗口/多显示器实测**，不能只靠 offscreen 或单张 1300×880 图。

### 4.3 日/夜主题、文字可读性与配色冲突

- 现有 dark 深底 light 字、light 浅底深字由语义色板保证；用户图可能极亮（白/雪景）、极暗、高饱和、高对比条纹、与文字同色。透明面板后文字仍保持自身色，但没有足够 scrim/面板不透明度就会失去对比度。原生 dark 当前固定渐变 alpha 205–245 相当于很强暗 veil，若直接保留用户图几乎不可见；若直接拿掉又会让浅色字浮在亮图上。
- **对策**：把“图片 alpha、主题 scrim、面板表面 alpha”三层解耦并分别控件；默认值沿用现有 Web（图 .9、面板 .9、遮罩 .45）但必须在原生 dark 与 light 实际像素下重调，因为原生主题色/背景合成与 Web 不同，不能把 CSS 数字直接当原生验收。浅色主题用暖浅纱不是把图简单压黑；dark/light 切换即时重合成并保边框/焦点可见；面板/卡片、侧栏、输入、表格、日志、弹层分层处理，不能让文字 opacity 跟着整卡降；QHeaderView/下拉等不透明硬编码要列出逐项决定（透明化或保留不透明），不能只改变量名。提供“恢复默认/填入默认值”一键回到安全外观；考虑给 panel/scrim 设置能保持可读的推荐下限或警告但不要悄悄篡改用户数值（是否硬下限待产品定）。Web 已有日/夜 token 与截图证据，原生需同样的两层主题像素验收。
- **验收**：准备极端合成图（纯白、纯黑、纯红/绿/蓝、灰白棋盘、细高频噪声、亮暗各半）与真实照片，对六个原生页在 dark/light 下截图；检查标题/正文/弱化文字/禁用态、错误/成功语义色、输入焦点、选中行、滚动条、弹框是否可读。不能用“平均对比度”代替关键文字区域；WCAG 4.5:1 是普通文字参考目标，若透明设置由用户主动调低导致不达，应在默认与推荐档位达标并明确提示。测试工具可复用现有 `tools/test_native_theme_offline.py` 的对比度断言思路并新增像素边界。

### 4.4 路径迁移、丢图、外部修改与回退

- 现有模型保存绝对路径不复制文件，这是合理隐私/磁盘取舍，但换机、移动目录、U 盘拔出、重命名、云同步临时占位、权限变化都会失效；SRA 也是存 URI 且读不到回默认图，但 CSP 还有设置页错误反馈。原生启动/切回发现失效：**不崩、不阻塞、立即回默认主题**；设置页显示现有本地化安全错误（只 basename，不暴露全路径给日志），保留已保存路径让用户修复文件或重选/清除；不要在失败时自动把配置清空/改写，以免临时不可用永久丢失偏好。运行中文件被替换：缓存键 mtime_ns+size 可检测，重试/刷新时失效并重载；删文件后旧 QImage 不应继续被当有效活跃（下次检查时回退；可选 QFileSystemWatcher 仅作加速）。
- 路径格式：绝对本机盘符、含空格/中文/扩展名大小写；原生文件对话框常返回正斜杠或反斜杠混用由现有校验接受；拒绝 UNC/网络盘？现有 `_validate_local_text` 在 Windows 拒绝以 `\\` 开头 UNC/设备路径，映射网络盘符 `Z:\` 形式是盘符绝对路径会放行（由系统重定向）；若企业漫游/离线网络盘读阻塞在 `stat/open`，工作线程上发生不会卡 UI，超时由 OS 决定；至少在测试中列明“映射网络盘按本地盘符处理”。符号链接指向文件 `stat` 跟随；是否要拒绝 reparse point 可后续评估，MVP 保证只读用户明确选择文件。
- 迁移/备份：`config.json` 随现有发布/备份流程；不嵌入图片，所以备份 config 到另一台机器缺原路径会回默认，文档需写清。扩展若提供“导入到应用数据目录”应单独确认、复制后自管清理，不当默认。

### 4.5 隐私与日志/网络边界

- 现有契约正确：运行页 DTO 仅 basename+像素 data URL；完整路径只回给本机设置表单；`BackdropError` 只留截断 basename≤96；不改日志格式记录路径、不在异常/调试打印 data URL/图像字节、不把路径作为资源 URL 传给 `file://`/CSS/JS 日志。原生同样：路径文本只存在设置控件/内存/`config.json` 明文；日志只打“界面外观已保存/加载失败(code)”类中性语句，不含文件名也可。`config.json` 本身含用户路径属本地明文配置（与现有 Web 一致），文档应如实告知，不宣称“路径从不落盘”；不上传到任何服务、不请求 URL、不解析 `http`，与 SRA 支持远程/魔法词不同；设置页说明只读本机。Web 端现有 csp:// 离线白名单/无远程请求保持，原生不新增网络代码。检查 PyInstaller 崩溃报告/控制台日志也不顺带打印 cfg 全文（尤其原生异常路径）。本环境运行离线测试未写真实 config/log。

### 4.6 PyInstaller 打包、配置兼容、发布回滚

- `ConvenientSilverPalace.spec` 已显式收集 `web/backdrop.css/js` 等 34 个白名单资源（行 82–83 等）并在 hiddenimports 含 `gui.web_backdrop/sc.ui_backdrop/gui.web_theme`（行131）。原生新增 `.py` 模块必须加入 hiddenimports（或确保静态可导入被分析到）；仅新增 `.py` 不增二进制，不打包用户图片/不把 `_research`/测试图收进去。Pillow 已随包（selftest 的依赖列表/通知），但 WebP 编码器可用性需冻结后确认（`_encode_webp` 有 PNG/JPEG 回退；原生 QImage 读编码预览也要实测冻结包插件）。不新增 Qt 模块；`QtSvg` 等不要引入。发布验收必须用隔离目录/临时 `%APPDATA%`/临时 config 的冻结 exe，不能动生产 `dist` 或真实配置；至少一条无图默认冷启动+一条有图冷启动+一条坏图回退+一条保存后重启保持。保留旧版本回滚包与旧 config 兼容：六键对旧版只是多余数据，用户降级回旧版应恢复原主题不崩；不要删除/重命名既有键，不把备份路径/二进制塞进同字段。
- 配置写盘失败（盘满/只读/杀软锁文件）需回滚且界面明确提示，不显示“已保存”；多进程/多对话同时写 config 不属当前支持，沿用既有串行假设但避免新增后台频繁写盘（预览不写，滑块拖动不写，仅保存/防抖自动保存一次）。若采用自动保存需显示已保存/失败且提供撤销；推荐沿用 Web 显式保存更可控。

### 4.7 验收方法：离屏、真实窗口、冻结包三层缺一不可

- **纯单元/无窗口**：安全栅格、校验、缓存、提交回滚在 offscreen 或纯 Python 下跑；快、定位准确，但不能证明半透明无边框窗口最终像素。
- **离屏 Qt**：`QT_QPA_PLATFORM=offscreen` + 临时 config/合成图，构造真实 `MainWindow` 或绘制 helper 到 `QImage`，检查六页控件存在、默认无图路径不变、几何/DPR/主题/错误状态、无路径入日志；离屏字/抗锯齿可能与真机略异，不能替代 DWM/gpu 透明度验证。
- **真实 Windows 窗口**：解锁交互桌面（本轮未进行 UI 操作，也无需游戏），用隔离源码副本/临时 config+合成图启动 `MainWindow` 1300×880 及最小/最大化，截整窗与各页；需要真实显示驱动/桌面合成检验圆角透明、背景透出、切换主题/缩放不闪黑/不残留旧帧。文档已有 `_research/final-accept-verify/real-window/report.json` 可作 Web 验收样板；原生另写独立脚本/新证据目录，不复用/不改旧报告，不读真实用户图。多屏异 DPI 若测试机没有，只能标注未验，不能宣称全平台通过。
- **冻结 exe**：对隔离构建产物运行上述关键 smoke 与资源完整性（`_internal` 无新增用户图/缓存文件），记录版本/构建哈希/配置 SHA 与截图路径；不在真实发布目录上试。
---

## 5. 可落地分阶段 MVP（只有方案，尚未实现）

### 5.1 MVP 范围（建议默认选项）

**做：** 默认原生 Qt 六页共用一张用户本机图；不设图/清空=现有月夜银厅·日间原样；原生设置新增“界面外观”入口，可浏览/粘贴本地路径、清除、填默认、草稿实时预览、还原、确认保存；支持现有六键：背景图不透明度、面板/卡片不透明度、主题遮罩强度、cover/contain、五锚点；dark/light 两套遮罩/表面；安全解码/缓存/工作线程/失效回退；保存失败回滚与无路径日志；现有 Web 零回归。不承诺每页独立图、可调模糊、自由取景、内置图库、远程 URL、导入复制、GIF/视频等；这些放扩展。

### 5.2 分阶段路线与预计规模

| 阶段 | 交付物/退出条件 | 粗估投入（单人熟悉代码，仅供参考） |
|---|---|---|
| P0 决策+技术验证（不改正式功能） | 用户拍板 5.5 的三个偏好；在临时工作树/临时脚本做最小绘制实验：无边框透明窗口画一张合成图+现有 QSS 不破、离屏几何断言可跑；确认 Qt/Pillow 版本与测试环境；产出原生验收脚本骨架。未通过则回退为“Web 已是可用版本+文档说明”而不硬上 | 0.5–1 人日 |
| P1 原生只读显示底座 | 安全栅格层支持原生输出；`gui/native_backdrop.py` 工作线程加载/取消/缓存；`MainWindow.paintEvent` 在激活时按 cover/contain+锚点+图片 alpha+主题 scrim 绘制；无图路径逐像素不变；用临时 config/直接注入状态验证六页底层，暂无正式设置入口。 | 2–4 人日 |
| P2 原生设置入口+持久化+主题面板 | 原生设置“界面外观”卡片全部控件与预览/保存/还原/默认/错误反馈；统一提交回滚广播原生+Web；`panel_opacity` 窗口级主题 QSS 令牌与 dark/light 可读性；保存后重启保持；清空恢复。此时可给内部试用但不发布。 | 2–4 人日 |
| P3 加固、验收、打包与交付材料 | 新原生离线测试全覆盖；真实窗口六页 dark/light 多尺寸/DPI/极端图截图；隔离冻结构建 smoke；Web 17 项/主题回归；文档 CONFIGURATION/WEB_UI/THEMES/CHANGELOG/用户指南更新与回滚说明；按用户确认才发布。 | 2–3 人日 |
| **合计** | **功能到可发布门禁** | **约 6–12 人日**（不含用户等待、外部设计素材制作、多显示器硬件采购或法律审查；不是工期承诺） |

### 5.3 预计文件清单与改动规模（生产代码粗估，±50%，实际以 P0 后拆分为准）

| 文件 | 动作 | 预计生产代码改动量 | 说明 |
|---|---|---|---|
| `sc/ui_backdrop.py` | 重构/扩展纯逻辑 | 修改约 80–180 行（净增约 60–150） | 保留六键默认/校验/错误/上限；抽出有界解码→预览字节/RGBA 的共享步骤；兼容现有 `prepare_image`/`PreparedImage`/测试；可选按目标尺寸编码；不需要任何 Qt/WebEngine |
| `gui/native_backdrop.py`（建议新） | 新增 | 约 250–400 行 | 原生每窗口控制器：读取规范设置、工作线程解码、generation、QImage 缓存/重缩放、状态/错误/广播、清理；不记路径、不联网 |
| `gui/native_appearance.py`（建议新） | 新增 | 约 250–450 行 | 原生设置卡片/控件、草稿/预览节流、保存/还原/默认、文件对话框、可访问性/国际化文案；也可合入 `qt_app.py` 但会加重 18.7 万字节大文件，独立更易测 |
| `gui/qt_theme.py` | 修改 | 约 80–180 行 | 仅激活时的主题表面令牌/窗口级 QSS 生成或切换；保持 `DARK_QSS/LIGHT_QSS` 默认输出不变；暗/亮 scrim 与面板 alpha；避免全局 setStyleSheet |
| `gui/qt_app.py` | 修改 | 约 80–200 行 | `MainWindow` 构造/销毁控制器、`paintEvent`/resize/theme 钩子、`_page_settings` 插入卡片、保存广播桥接；仅少量改默认绘制分支 |
| `gui/web_backdrop.py`、`gui/web_settings_bridge.py`（共享提交时可能需要） | 小重构 | 合计约 20–80 行 | 让 Web 保存也通知原生；共享提交/规范化可能移至新纯 helper 并保留旧导入；不改变 Web 行为、不碰 QWebChannel 权限 |
| `sc/config.py` | 可选小改 | 0–20 行 | 六键默认已存在；可能仅为统一事务概率 helper/原子写；MVP 可不改此文件 |
| `ConvenientSilverPalace.spec` | 修改 | 约 2–4 行 | hiddenimports 加新原生模块；不新增 datas（用户图不打包）；Pillow/Qt 已随包 |
| `tools/test_native_backdrop_offline.py`（建议新） | 新增测试 | 约 300–500 行（测试不计入生产改动） | 纯逻辑+桥/控制器+离屏绘制/配置/隐私；可复用 `test_web_backdrop_offline.py` 的临时目录/假 host 手法，不触碰真实数据 |
| `tools/test_web_backdrop_offline.py` | 可选扩展 | 0–40 行 | 若抽共享函数/改提交广播需补回归；17 项原断言必须保持绿灯 |
| `docs/CONFIGURATION.md`、`WEB_UI.md`、`THEMES.md`、`CHANGELOG.md`、`USER_GUIDE.md`（适用处） | 实现阶段更新 | 文档非代码 | 把“仅可选 Web”改为原生/Web 口径；写默认值、限制、隐私、回滚；不在本轮修改 |

> 生产代码预计合计约 **650–1300 行**（新增约 500–850、修改约 150–450），再加 300–500 行测试。对 18.7 万字节的 `qt_app.py` 与 3.4 万字节的 `qt_theme.py` 应尽量把控件/控制器放新模块，只留最少挂钩；动态面板 QSS 是最大不确定项，P0 后重估。本轮不创建上表中除本报告外的任何文件。

### 5.4 测试与验收矩阵（实现阶段执行；本轮仅现状回归已跑）

| 编号 | 场景 | 通过标准 | 手段 |
|---|---|---|---|
| T1 默认回归 | 无 `ui.background_*` 的旧配置、空字符串、清空保存后重启；dark+light 各六原生页 | 外观与改动前基线一致（截图/像素差在抗锯齿容差内）；不加载用户图、不新增网络/WebEngine 导入 | 离屏基线截图对比 + 真实窗口抽检；现有主题测试全绿 |
| T2 配置/迁移/回滚 | 缺键旧配置、非法类型/NaN/越界/未知字段；预览→保存→还原→重启；模拟只读/盘满保存失败 | 缺键默认不写坏；非法回默认或拒绝且不落盘；预览不改 cfg；保存持久化一致；失败旧值全保留、不广播成功；旧版本可读回退原主题 | 纯 Python 假 host/临时 config；`monkeypatch` 写失败；JSON 对比；golden 不涉及真实 config |
| T3 解码安全 | 合法 PNG/JPEG/WebP/BMP、透明 PNG、EXIF orientation、大图缩小；空/截断/损坏/错扩展/SVG/GIF/伪装文件/目录/缺失/URL/UNC/device/控制字符；>20 MiB、>24 MP、单边>10000、畸形头 | 合法正常（方向/尺寸正确）；不支持/超限/畸形全部安全拒绝，不分配巨型缓冲、不崩、不泄露路径；PNG/JPEG/WebP/BMP 冻结包也通过 | 复用/扩充 `test_web_backdrop_offline.py` 合成夹具与 `tools/test_native_backdrop_offline.py`；内存/耗时记录非硬编码 |
| T4 几何/铺放/缩放 | 合成 16:9、9:16、超宽、超高、1:1 图；cover/contain × center/top/bottom/left/right；窗口 900×600、1300×880、1920×1080、最大化；绘制到 QImage 查像素/透明区域 | cover 无变形无留白且裁剪锚点正确；contain 全图可见、余边为主题底色；圆角/边框/底图 alpha 合成正确；透明度 0 完全无图/1 完全实图 | 离屏 QImage 几何断言（纯函数计算期望矩阵），真实窗口截屏对照 |
| T5 DPI/多屏 | DPR 100/125/150/200%；窗口在不同 DPI 屏间移动/缩放；若硬件只有单屏则标“未实测” | 图清晰不异常放大/软边；切换后目标像素尺寸更新且无错帧/闪烁循环/旧比例残留；标题栏、导航、文字位置不破 | 离屏可模拟 DPR 数学；最终必须真实 Windows 窗口+可用多屏环境，否则不宣称通过多屏 |
| T6 异步/缓存/性能 | 首次选大图、连续快速换图/改设置、切页/切主题/拖动滑块、删图、mtime/size 改变 | 首次解码不在 GUI 线程长阻塞；旧任务结果不覆盖新选择；缓存命中不重读/重解码；切主题不重读；不每次 paint 重采样原图；内存受上限约束；默认冷启动无明显新增等待 | Qt 计时/假 decoder 计数/线程断言/内存采样；与改动前同机基线对比，阈值实施前定 |
| T7 可读性/主题 | dark/light × 六页 × 极端合成图（纯白/黑/红绿蓝/高频）+ 真实照片；默认值、用户低 panel/scrim 极值 | 默认值下所有页标题/正文/弱化/输入/选中/错误状态可读，无“暗字落暗图/亮字落亮图”；控件层级、边线、焦点、滚动条正常；极值有警告或明确用户自担；不得只测首页或只看平均色 | 真实截图+关键文字区域对比度/视觉审查；复用 `tools/test_native_theme_offline.py` 语义色断言作为下限；Web 对照既有截图 |
| T8 失效回退 | 启动有空路径/不存在/损坏/不支持格式/无权；运行中删除、替换为损坏、改为合法、清空 | 任何坏状态回默认主题不崩、不阻断主窗/任务/热键；设置页只报安全错误和 basename；不清空用户已存路径；修复后重选/重试可恢复；清空立即恢复默认并可选保存 | 临时 config+临时图；捕获日志与异常；运行中编辑/删除测试；真实窗口确认不闪退 |
| T9 隐私 | 正常加载/失败/保存/还原/切换主题/日志页显示/导出日志 | 日志无完整路径、无文件名也可、无 data URL/像素；运行 DTO 无路径；无任何外网 socket/DNS 请求；配置文件只多/保留六键预期明文路径；控制台/未处理异常不打印 cfg/path | 日志捕获断言、socket monkeypatch、临时 config diff、代码检索；不拿真实用户图做测试 |
| T10 打包/回滚 | PyInstaller 隔离构建（临时数据根/临时 config），无 WebEngine 的 Essentials 环境/常规包对照；旧版回读含六键 config | 冻结 exe 能默认启动、选图预览保存、重启保持、坏图回退；资源清单无测试图/用户图混入；旧版忽略六键恢复原外观；清除/禁用即回原 UI | 独立隔离构建与临时目录 smoke；不覆盖生产 dist；`_internal` 清单/哈希；记录版本与环境 |
| T11 现有 Web 回归 | 重跑 `test_web_backdrop_offline.py`（17）、相关主题/桥集成测试；若共享核心改动，真实窗口 Web 背景抽检 | 原 17 项及关键旧回归退出/通过数与改动前一致；Web 草稿预览/保存/广播/失败回退不退化；原生设置保存能通知已开 Web 页（若实现广播） | 自动离线测试；真实窗口按既有证据脚本另存新证据；**不修改/覆盖旧验收报告** |

## 6. 可选扩展（不进 MVP，按价值/风险排序）

| 扩展 | 用户价值 | 额外成本/风险 | 建议 |
|---|---|---|---|
| 内置原创示例图（1–3 张） | 开箱即用、像 SRA 那张默认美术图 | 素材版权/美术成本、打包体积与启动解码；必须是 CSP 自制或有明确许可，不能拿 SRA 默认图/角色图；默认仍原始主题时不需要 | 用户若选“带内置图”再在 P1/P2 后做；可单独许可登记与压缩到合适尺寸，明确只是本地示例不联网 |
| 预模糊/可调模糊、亮度/调色、自由位置/缩放 | 对任意图更可控、登录页式梦幻背景 | 原生高斯模糊贵、需缓存预模糊版本；新增配置键/校验/测试矩阵；SRA 桌面无此需求 | 后置；优先做用户可调 scrim/图片/面板 alpha 的 MVP；模糊可仅 Web 登录式一次性可选 |
| 每页独立图/每页开关（overview/daily/…） | 不同心情或功能分区 | 配置从六标量扩为页面映射、迁移/校验严格；缓存多图内存；UI 页选择器/预览复杂；未设页回退全局图/默认 | 有明确需求再做；先设计为可选子字典并保留全局 fallback，别塞进 `background_image` 字符串 |
| 导入/复制图片到应用数据、收藏夹、最近使用 | 移动文件不丢图、可管理多张 | 复制占用用户磁盘、需清理/去重/隐私说明；收藏夹 UI | 可选；默认仍引用原位置以尊重空间/隐私，复制需明确勾选 |
| 主题联动配色/自动相对对比度、定时换图、轮播 | 更智能 | 采样/对比度算法、定时器耗电、动画降级 | 远期；先保证静态可读 |
| 远程 URL/在线图库 | 一键换图 | 隐私外发、SSRF/任意下载、离线失败、版权；CSP 现有 Web 明确拒 URL | 不建议原生跟进；若未来需要应独立白名单 https/大小/超时/域名策略并 opt-in，不与本地 MVP 混做 |

## 7. 需要用户拍板的偏好问题（本轮不替你选）

**Q1 范围：先给谁做？**
- A（推荐）**默认原生 Qt 六页共用一张图**优先；现有可选 Web 保持现状不动，原生稳定后按需要同步。好处：默认用户立即看到；复用已有安全核心；避免一次改两套渲染。
- B **只做原生概览/首页**，严格贴近 SRA 桌面只首页有背景。好处改动面更小；代价是 CSP 其他原生页仍原样，与已有 Web 六页能力不一致，且原生窗口自绘通常反而需额外按页开关。
- C **原生 + 可选 Web 一起统一交付**（同一套外观控制/同步广播/双端验收）。好处两条路径一致；代价范围、测试和工期最大，而 Web 已经做完，增量主要是回归/同步。其他范围请直接写。

**Q2 视觉与可调项：要“像 SRA 桌面”还是“对齐 CSP 已有 Web”？**
- A（推荐）**对齐 CSP 已有 Web 六项**：本地图片 + 背景/面板/遮罩三档不透明度 + cover/contain + 五锚点 + 深/浅主题各自遮罩；默认沿用无图原外观；静态毛玻璃原生不做，用手调面板 alpha/遮罩达成层次。好处用户可控、与 Web 一致、已有 config 就是这六项。
- B **最小 SRA 式**：只需选本地图 + 整图不透明度（默认 1 或 .9 待定），固定居中 cover，面板保持现有主题不动，不暴露面板/遮罩/铺放项。实现更小更简，但背景可能遮住或影响卡片可读性，且和 Web 的同名配置行为不同。
- C **增强美术版**：在 A 之外再加原生模糊/亮度/自由取景（或先做其中一种）；成本/风险显著更高，建议明确可后置。其他取舍（是否允许用户把面板调到 0、默认图片不透明度等）可一并写。

**Q3 内置图：要不要随包带示例图？**
- A（推荐）**不带**：空=现有月夜银厅/日间主题，用户自己选择本机图片；包体不增、无额外素材版权审查、默认最保守。
- B **带 1–3 张 CSP 自制/已清权的原创示例图**作为可选内置（可另存于应用数据或资源），默认仍不自动启用；需接受素材制作与包体大小/许可登记。若选这项请指定画风/是否需要与游戏美术一致；不会使用 SRA 的图。
- C **带内置图库/收藏夹**（多张分类预览、可在界面挑选）；价值更高但需要美术资产、缩略图/缓存、更多 UI 与许可管理，建议先 A/B 后再扩展。

请在回复中直接选 Q1/Q2/Q3（可写“Q1=A, Q2=A, Q3=A”或其他细节）。这三项决定后才进入实现；**本轮没有创建 MVP 代码，没有改配置/打包/发布/推送。**

---

## 附录：本次调研的可复核锚点

- SRA 源码仍只读克隆在系统临时目录 `C:\Users\leero\AppData\Local\Temp\csp_sra_research_af11c3f`（可通过相同 commit 重新获取）；不在 CSP 仓库内加入任何 SRA 文件。核心路径：`SRAFrontend/SRAFrontend.Desktop/Views/SettingsPageView.axaml:236-273`、`SRAFrontend/SRAFrontend.Desktop/Views/HomePageView.axaml:10-22`、`SRAFrontend/SRAFrontend.Desktop/ViewModels/HomePageViewModel.cs:23-39`、`SRAFrontend/SRAFrontend/Services/AppService.cs:13-109,111-155`、`SRAFrontend/SRAFrontend/Models/AppSettings.cs:231-246`、`SRAFrontend/SRAFrontend/Services/SettingsService.cs:20,140-205`、`SRACore/models/app_settings.py:83-95`、`SRACore/services/app_info_service.py:16-23,73-151`、`SRAServer/controllers/app.py:12-15`、`SRAServer/middleware.py:14,37-39`、`SRAFrontend/srafrontend-webui/src/components/HeroSection.vue:1-12,149-215`、`SRAFrontend/srafrontend-webui/src/views/LoginView.vue:115-164`、`SRAFrontend/srafrontend-webui/src/router/index.ts:46-55`、`SRAFrontend/srafrontend-webui/src/views/SettingsView.vue:158-210`、`SRAServer/controllers/settings.py:16-29`、`tests/test_server_api.py:103-107`、`SRAFrontend/SRAFrontend/SRAFrontend.csproj:22`、`LICENSE`。
- CSP 证据：`sc/ui_backdrop.py`、`gui/web_backdrop.py`、`gui/web_settings_bridge.py:652-764,861-928`、`web/backdrop.css`、`web/backdrop.js`、`web/*.html/js` 绑定、`sc/config.py`、`gui/qt_app.py`、`gui/qt_theme.py`、`gui/web_theme.py`、`ConvenientSilverPalace.spec`、`tools/test_web_backdrop_offline.py`、`docs/WEB_UI.md`、`docs/THEMES.md`、`docs/CHANGELOG.md`、`docs/CONFIGURATION.md:204`、`docs/PACKAGED_ACCEPTANCE.md:152,173`、`README.md:186`、`THIRD_PARTY_NOTICES.md:7,28`。
- 独立执行/核对：`git status --porcelain` 初始与离线测试后为空；`tools/test_web_backdrop_offline.py` 退出码 0；读取旧验收 `report.json` 为 `ok=True, failures 0, checks 162` 并列出截图；读取 SRA 默认图元数据/哈希、相关文件行号。写入本报告后工作树预期仅此新增未跟踪文件，其余未动。