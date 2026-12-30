# 数据来源、第三方组件与声明

CSP（Convenient Silver Palace）是非官方、非营利的爱好者工具，与《白银之城》的开发/发行方 Elementa、乐元素及相关权利人**没有隶属、合作或背书关系**，也**没有取得游戏官方对再分发素材或本工具的明示授权**。本文件中的“官方公开”“公开渠道”等只描述来源线索，不等于许可、授权或背书。

- **软件组件与许可原文**：随包第三方代码、运行时、二进制及其许可全文/缺口，统一见根目录 [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md)、来源台账 [`licenses/SOURCES.md`](../licenses/SOURCES.md) 与 [`licenses/manifest.json`](../licenses/manifest.json)。本文档只补充**非代码数据、素材与参考实现**的说明，不重复全部软件许可。
- **权利边界**：第三方开源/自由软件许可（无论 MIT、Apache、LGPL、GPL、PSF 等）只约束其各自覆盖的软件，**不会把游戏画面、角色卡面、图标、地图、名称、抽卡记录 UI 或 AI 生成的角色图一同变成开源素材**。下文每项权利的归属、公开可得性与再分发依据是不同问题；公开可下载/可截图不等于已获复制、改编或随安装包再分发许可。
- **性质**：这是项目素材来源记录和工程清单，不是法律意见，也不是“权利已清零/已完全合规”的结论。若权利人希望某素材不再随包提供，请通过仓库 Issues 联系维护者移除或替换。

## 游戏内数据、素材与社区地图

| 来源/对象 | 位置或用途 | 权利与再分发说明 |
|---|---|---|
| **korv.top 白银城全收集地图** | 默认点位数据 `data/map_points.json` | 玩家社区整理的数据，版权归原作者；CSP 用于本地路线规划与地图展示。本次没有核实该数据集的再分发许可条款，不能仅因公开可访问就推定允许随包再分发；如需发布，应尊重原作者说明或取得许可。 |
| **Gucia Library**（Bilibili：Hyperlayer / 五号；<https://github.com/Mercynuonuo/gucia-library-map> ） | 可选的本机点位数据源 | CSP **不包含**其 `data.js`、图片或美术；只有用户指定本机解压目录时才只读读取。其代码与数据/美术的许可并不相同，详见原仓库说明。 |
| **游戏内地图底图** | `data/map.webp` | 用于城市地图 SIFT 图像对齐与坐标投影；素材/画面来自游戏，权利归其权利人，CSP 不主张所有权，也不写有官方再分发许可。 |
| **抽卡图标/立绘缩略图** | `gui/assets/gacha/*.jpg`（92 个 JPEG，清单引用其中 91 个；既有的 `char_leike.jpg` 未被引用）及索引 `data/gacha_icons.json` | 抽卡记录页的本地 128×128 缩略图，缺图退回文字卡片。角色缩略图与 4 张旧动机图（`motive_xintiaolv.jpg`、`motive_qishijingshen.jpg`、`motive_shizhongliuhuo.jpg`、`motive_qingchunqi.jpg`）沿用原有来源：索引原标注为“官方公开物料，版权归 Elementa/乐元素 所有”，实际来源 URL 混合了第三方玩家 wiki <https://www.eryou-wiki.com/baiyin/codex.html>、TapTap 动态与 Bilibili 视频（具体见 `data/gacha_icons.json` 的 `source`）；**这些账号/页面的官方性、授权链或允许再分发的范围没有核实**，“官方公开”只是原索引的标注，不能当作许可证据。2026-12-30 新增的 67 张动机缩略图裁剪/转码自第三方社区资料站 **nod.wiki 动机图鉴**的页面缩略图（<https://nod.wiki/zh-cn/silver-palace/wiki?sp=motives&pg=1>、`pg=2`，访问日期 2026-12-30；**非官方来源**），`data/gacha_icons.json` 的 `nod_wiki` 块逐条记录条目编号、来源图片路径、裁剪框与权利声明；**该站的许可/授权链及再分发范围同样未核实**，未取得官方或该站的素材授权。 |
| **界面识别模板与截图派生素材** | `templates/*.png`、`gui/assets/*`（含背景、按钮、面板识别图等） | 项目记录为从游戏画面截取、裁剪或绘制，用于识别按钮/面板/图标及咖啡工坊等交互控件。对游戏 UI、角色与场景的衍生使用仍可能涉及原权利人权利；项目仅主张自己实际投入的截图整理/加工，不主张游戏原作权利，也未取得官方素材再分发许可。 |
| **游戏名称与界面文本** | 文档、界面、i18n 文本等中的名称/描述 | 名称、商标与受保护文本归各自权利人；社区资料只作事实参考，不表示其认可或授权 CSP。 |

> 发布包中是否适合继续包含上述游戏派生素材，与软件是否采用开源许可无关，需单独做权利评估或取得相应许可；在未取得明确许可的情况下，不应对外表述为“官方素材授权使用”“官方合作”或“已清权”。

## 项目自绘图标与 AI 生成素材

| 来源 | 位置/用途 | 权利说明（不夸大项目权利） |
|---|---|---|
| 本项目采用的 AI 生成应用图标（辛德瑞拉 Q 版） | `gui/assets/app.ico`、`gui/assets/app_256.png`、`gui/assets/app_1024.png` | 项目记录：2026-12-26 使用本机 ComfyUI + Anima Turbo V1.2 与社区角色 LoRA 生成，经挑选采用；`app_1024.png` 是未修改的原始生成图，`app.ico`（16–256 px）与 `app_256.png` 由母版等比缩放并加圆角透明蒙版。**这不是游戏官方图标，也没有官方授权/背书。**项目只对自身实际进行的提示/生成操作、选择与后处理主张其依法可主张的有限贡献；不保证生成输出具有独特性或可版权性。生成模型、LoRA、训练数据与第三方提示词/角色设定的条款本次未逐项审查，角色/游戏相关权利仍归原权利人；如模型或 LoRA 许可对商业分发/再分发有额外条件，应由发布者核实。 |
| 其他界面装饰与占位图 | `gui/assets/` 下非抽卡 JPG 的图标/背景/占位文件 | 项目记录为自制、绘制或由上述生成母版加工；不含或含有游戏角色/UI 元素的部分仍受原权利人约束。若后续引入新字体/图标/视觉素材，应另补来源和许可记录。 |

## 参考实现、源码复用与第三方组件

- **vgamepad 0.2.0**（Yann Bouteiller，<https://github.com/yannbouteiller/vgamepad>）：虚拟手柄支持，vgamepad 自身为 MIT License；原文见 [`vendor/vgamepad-0.2.0/LICENSE`](../vendor/vgamepad-0.2.0/LICENSE)（与已装 wheel 的许可文件逐字节一致）。**最终 v1.0.0 发布范围（实测）**：发布包仅随 11 个 vendor/vgamepad 文件——运行时 `vgamepad` Python 包（`__init__.py`、`api.py`、`lin/`、`win/` 的运行模块）、Nefarius 的 **ViGEmClient.dll（x86/x64）** 与 `LICENSE`；仓库的 [`vendor/vgamepad-0.2.0/`](../vendor/vgamepad-0.2.0/) 保留完整参考副本供追溯。`setup.py`、`setup.cfg`、`pyproject.toml`、`PKG-INFO`、`README.md`、`test/`、`vgamepad.egg-info/`、Linux 平台源码、`__pycache__` 以及 **ViGEmBus 驱动安装包 MSI（x86/x64，README 标注 v1.17.333）** 均已确认不在最终发布包内。
  - **安装器与测试是否运行必需**：不是。应用在 `sc/gp.py` 把 vendored 目录加入 `sys.path`，导入链为 `vgamepad.__init__` → `vgamepad.win.virtual_gamepad` → `vgamepad.win.vigem_client` → 按架构加载 `ViGEmClient.dll`；该链不导入 `test/`、`setup.py`、README 或安装器。仅当有人运行 vgamepad 的 `setup.py` 安装钩子（且未设置 `VGAMEPAD_SKIP_VIGEMBUS_INSTALL=true`）时，才可能对不满足版本要求的系统安装 MSI；CSP 启动/导入不调用该钩子。许可材料整改不修改 `ConvenientSilverPalace.spec`。
  - ViGEmClient 是 Nefarius 独立二进制（PE 1.0.0.1），**不当然受 vgamepad 的 MIT 覆盖**；归档的上游 master MIT 与旧版二进制的精确提交对应未证明。若 v1 重建后实际仍带入 ViGEmBus MSI，则其自带 EULA、内嵌组件及分发授权仍未审；独立许可证、版本对应及风险见 [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md) §4.4、§6。
- **OK-SP（作者 Els00Qan，<https://github.com/Els00Qan/ok-sp>）**：`tasks/combat_oksp.py` 的简化模式 HUD 识别思路曾参考该项目。**最终 v1.0.0 发布范围（实测）**：发布包仅随运行所需 5 个数据/权重文件：`vendor/oksp_ref/combat_hud.npz`、`simple_hud.npz`、`tutorial_hud.npz`、`combat_model.json`、`red_model.json`；仓库 [`vendor/oksp_ref/`](../vendor/oksp_ref/) 仍保留参考实现的 11 个文件（另含 `combat.py`、`simple_combat.py`、`test_defense.py`、`README.md`、`CHANGELOG.md`、`使用说明.md`）供来源核对，其中源码、测试与说明已确认不在最终包内。最终包 `_internal/vendor/` 共 **16 个文件**＝这 5 个 OK-SP 运行时数据 + 11 个 vgamepad 运行时文件。
  - **权利缺口**：vendor 副本及其上游 README/常见 LICENSE 路径中**未找到明确的再分发许可或书面授权证据**；不能把“公开在 GitHub”“非商业”或项目自己的声明当成作者许可。**即使 v1 只随上述 5 个运行时数据/权重文件，它们也未被清权**，仍须取得原作者明确授权/书面澄清并从原始来源核验，或移除这些数据与相应依赖后重新打包。OK-SP 原 README 明确提示游戏公告禁止第三方辅助工具与自动挂机，使用有封号风险；本项目保留该风险提示，不表示作者认可本项目或对此负责。
- **Qt/PySide6、Qt WebEngine/Chromium、OpenCV、NumPy、RapidOCR/onnxruntime、Shapely、Pillow、pywin32、pywinauto、psutil、PyInstaller 等**：都是独立第三方软件，不在本项目开源；逐包版本、传递依赖、实际随包文件、许可声明/原文与未决问题（包括 Qt GPL-only 模块冲突、Chromium notices、RapidOCR 模型权重、Microsoft VC 运行库等）统一以 [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md) 和 `licenses/` 为准。不要仅用“LGPL/GPL/Apache/BSD/MIT”一个词概括整个发布包。
- **`web/qwebchannel.js`**：Qt WebChannel 的 JavaScript 客户端，文件头载有 Qt Company/KDAB 版权与 `LicenseRef-Qt-Commercial OR LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`，属于第三方源码随包，详见通知 §4.3。
- **PyInstaller**：构建工具为 GPLv2-or-later；其编译后的 bootloader 有专门的 Bootloader Exception，运行时钩子/部分运行时模块另有 Apache-2.0 授权。原文与适用范围见通知 §3.2 与 §5，不能把整个 CSP 误称为 GPL，也不能把打包器例外理解为所有第三方义务消失。

## 攻略与资料参考

制作与验证过程中参考过以下公开资料（仅作事实核对，不代表其认可或授权本项目，也未将其正文/截图随包分发）：

- GameTrek — *Cognito Pins: Fast Travel and City Cognition Guide*：<https://gmtreks.com/silver-palace/page/01M9T2D55YE58R5CS1QVMDGYXS>
- AllThingsHow — *Silver Palace Daily and Weekly Checklist and Reset Times*：<https://allthings.how/silver-palace-daily-and-weekly-checklist-resets-at-20-00-utc/>
- Wotpack — *Silver Mistletoe in Silver Palace*：<https://wotpack.ru/en/serebryanaya-omela-v-silver-palace-gde-nayti-i-kupit/>

## 非代码资产发布前核对清单（工程建议，不是法律意见）

- [ ] 逐项确认/替换/移除未获明确再分发依据的抽卡图标、游戏底图、截图派生模板；保留 `data/gacha_icons.json` 的真实来源记录（含 2026-12-30 新增的 67 张 nod.wiki 第三方动机缩略图及 `nod_wiki` 元数据），不把第三方 wiki/视频页面误写成“已授权官方素材”。
- [ ] 对 AI 生成图标核实所用基础模型、Anima Turbo、角色 LoRA 及其他投入素材当时的许可/使用条款是否允许预期分发，并保留生成/后处理记录；不宣称官方授权。
- [ ] 未取得许可前不把上述素材作为可自由复用的开源资产对外提供；尊重权利人的下架/替换请求，UI 已有缺图文字兜底时可评估移除受争议缩略图的影响。
- [ ] 非代码素材的许可核查与软件第三方通知（见根目录通知）分别由发布负责人和法务确认，不能互相替代。

## 本项目许可

- 仓库内 CSP 自有代码目前**没有项目级 `LICENSE` 文件，也没有声明开源许可证**；项目未授予开源复用许可，若需要复用或再分发自有代码，请先通过 Issues 联系维护者。本文件与 `licenses/` 是第三方材料汇编，**不为 CSP 自身选择或授予任何开源许可**。
- 第三方组件、参考实现与游戏素材仍分别遵循其原有许可或权利归属（见上）；开源许可不覆盖游戏素材、生成图标与未获许可的第三方参考文件。
- 本许可材料随 **v1.0.0** 发布包提供，并按正式管理员构建的实际随包范围核对（稳定运行时事实不随说明文档重建变化）；后续版本可能调整接口、文件格式与第三方组件，届时需同步复核许可与素材清单。

## 声明

- 使用 CSP 即表示你理解并接受：第三方自动化可能违反游戏服务条款并导致账号处罚；CSP 作者不对账号、数据或设备损失负责。
- CSP 不会上传任何日志、截图、UID、抽卡记录或设置到网络；发布包与仓库不包含作者个人的抽卡存档、日志或游戏账号信息。
- 如你是权利人并希望移除某项内容，请通过 GitHub Issues 联系；我们会尽快处理。
