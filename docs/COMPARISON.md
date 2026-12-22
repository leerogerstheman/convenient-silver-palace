# 与其他《白银之城》自动化项目的对比

调研日期：2026-12-22（Asia/Shanghai）。范围仅限公开 GitHub 仓库的 README、文档与公开数据；本轮没有复制任何项目的代码或模板资源。各项目能力以对方自行公开的说明为准，标「实验/未实测」的按其原文保留。

## 1. 检索到的项目

在 GitHub 以 `silver palace` / `silver-palace` / `SilverPalace` / `白银之城` / `ok-sp` 等关键词检索并去重（约 190 个仓库），其中与游戏自动化/工具直接相关的有：

| 仓库 | 定位与代表能力 | 许可/备注 |
| :--- | :--- | :--- |
| [Gloaming02/silverpalace-auto](https://github.com/Gloaming02/silverpalace-auto) | 红藤（campaign/pilot/strategy/shop）与咖啡工坊循环自动化；仅 1920×1080 | MIT |
| [Els00Qan/ok-sp](https://github.com/Els00Qan/ok-sp) | 日常、历练、希尔伯特旅馆、咖啡、红藤、战斗；**地产一键领取+协助派遣**；后台窗口输入 | AGPL-3.0 |
| [Xicheng-Z/ok-sp](https://github.com/Xicheng-Z/ok-sp) | ok-sp 系分支；日常、历练、旅馆、咖啡、红藤、战斗 | AGPL-3.0 |
| [yiboTvT/ok-spa](https://github.com/yiboTvT/ok-spa) | 独立日常任务：历练、地产普通收益、**城中漫游活跃档位礼包**、侦探行令、**阶段计划奖励**、签到、邮件、赠礼；兑换码、战斗辅助、自动登录/跳剧情；强调焦点与只读保护 | 文档/代码公开 |
| [YXHXianYu/MaaSP](https://github.com/YXHXianYu/MaaSP) | MaaFramework 管线：冷启动→历练→邮件→签到→地产→漫游→侦探→世界；2048×1152；地产协助与阶段计划标为待校准 | MIT |
| [ArsvineZhu/MaaSilverPalace](https://github.com/ArsvineZhu/MaaSilverPalace) | **悬赏缉录**状态机、**希尔伯特旅馆**、红藤求解器、零 OCR 咖啡、**5 类 24 个历练副本**、活跃档位/阶段计划；安全默认零资源 | AGPL-3.0 |
| [MurasakiYou/silver-palace-bureau](https://github.com/MurasakiYou/silver-palace-bureau) | 探索标记、战斗辅助（弹反/闪避）、旅馆自动化 | — |
| [1606835963aa/SilverCityGambler](https://github.com/1606835963aa/SilverCityGambler) | 红藤卡牌策略求解器 | — |
| [Summer-Neko/NekoGame](https://github.com/Summer-Neko/NekoGame) | 多游戏抽卡记录、分析、导入导出（含本作） | — |
| [Qian0318/sp-auto-coffee](https://github.com/Qian0318/sp-auto-coffee) | 咖啡工坊自动化 | — |
| 其他 | 启动器、抽卡/规划工具、作弊/内存/透视/解锁帧率类仓库 | 不借鉴、不纳入本工具 |

## 2. 功能对比

| 能力 | 其他项目 | Convenient Silver Palace 现状（本轮前） | 本轮动作 |
| :--- | :--- | :--- | :--- |
| 每日/每周待办与一键日常 | ok-sp、ok-spa、ok-sp、MaaSP、MaaSilverPalace 均有 | 已有（8 步日常、14 日签、活动、赠礼、特供商店、漫游、地产、侦探行令、破幕记录） | 保持 |
| 城中漫游 20/40/60/80/100 活跃档位礼包 | ok-sp、ok-spa、MaaSilverPalace | 只领已完成任务，**缺** | 已并入「城中漫游 · 领取已完成任务」：按红点识别并逐个领取，红点未消失不重复点 |
| 阶段计划完成奖励 | ok-spa、ok-sp、MaaSilverPalace | 缺（本轮只读探测了 12/22 的页面结构：当前 3/7，无「领取」按钮） | 待下轮（需要可领取状态才能实测确认） |
| 地产普通收益领取 | ok-spa、ok-sp、MaaSilverPalace | 已有 | 保持 |
| 地产协助（领取+一键派遣） | ok-sp、MaaSP（待校准） | 缺 | 未做，界面/编队状态机较大，见 §4 |
| 历练（4 类 20 个普通副本） | CSP 已有，另有单次选择与 30/60 档 | 已有 | 保持 |
| 5 类 24 个副本 | MaaSilverPalace：另含「行装整顿」2 个新副本与「重案回顾」2 个周常 | 4 类 20 个 | 未做，见 §4 |
| 希尔伯特旅馆 | ok-sp、ok-spa（实验）、MaaSilverPalace（完整）、MurasakiYou | 缺 | 未做，见 §4 |
| 悬赏缉录 | MaaSilverPalace（完整状态机）；CSP 缺 | 缺 | 未做，见 §4 |
| 红藤/咖啡 | Gloaming02（循环/求解）、ok-spa（零 OCR）、SilverCityGambler（策略） | 实验性咖啡/红藤基础流程 | 未扩展 |
| 战斗辅助/弹反 | ok-spa、MurasakiYou 等 | 简化战斗（自动攻击/补按）与策略脚本 | 保持 |
| 抽卡记录 | NekoGame（多月统计/UIGF 方向）；CSP 有 OCR 记录与基础统计 | 已有 | 未扩展 |
| 兑换码/跳过剧情/线索收集 | ok-spa 等 | 无 | 未做 |
| 后台窗口输入（不抢焦点） | ok-sp、部分 Maa 系 | 无（CSP 采用前台键鼠/手柄，输入前校验焦点） | 未做 |
| 采集路线录制与回放（地图对齐/跨区图钉/拾取） | **未见同类实现**（其他项目以日常/战斗/小游戏为主） | 已有：金枝槲寄生·桥前区 1 条（已实采，回放走位通过、节点未刷新时拾取待复测） | 本轮尝试扩展到其他 3 种采集物，见 `docs/GATHER_ROUTES_STATUS.md` |

CSP 仍有的相对优势：采集物路线录制/回放与地图 SIFT 定位、思维图钉跨区传送、每日/历练/活动/赠礼等完整可见界面流程、中文/英文双语与 leave-alone 原则（不买体力、不购买等级、不点前往、不碰付费/兑换/出售）。

## 3. 本轮改动的验证边界

- **活跃档位礼包**：红点识别已在真实 1538×870 截图上验证（20 档红点、已领档位蓝色对勾、合成红点坐标逐档命中）；当前账号 12/22 的 5 个档位已全部领取，所以真实「点击领取→红点消失」的完整动作需要次日 04:00 重置后才能实测，代码在未确认时不会重复点击。
- **阶段计划**：12/22 当前进度 3/7，页面只有「前往」按钮，没有可领取阶段奖励；本轮不写入未验证的领取代码，只记录页面探测结果。
- **采集路线**：结果与原因见 `docs/GATHER_ROUTES_STATUS.md`。不把未实机拾取成功的路线保存为 `routes/*.json`。

## 4. 尚未补齐的缺口（按优先级）

1. **阶段计划奖励领取**：需等页面出现「领取」状态后在实机录制/验证按钮位置与红点。
2. **历练 5 类 24 个副本**：在现有 4 类 20 个上补「行装整顿」的 2 个新副本并实测选关；「重案回顾」是 60 体力/周限 3 的独立入口与编队，需单独实现。
3. **希尔伯特旅馆 / 悬赏缉录**：均为大型独立玩法状态机（寻路、对话、战斗或组队），工作量和风险都明显高于日常步骤，建议按独立域逐个接入。
4. **地产一键领取+协助派遣**：涉及 12 小时协助、角色选择与收益页回执；ok-sp 是唯一公开实现，CSP 尚未做。
5. **屋顶/立体采集寻路**：其他 3 种采集物的大量节点位于屋顶、平台、室内（下水道）等，现有 2D 地面路线器无法稳定到达；需要小地图/立体寻路，见 `docs/GATHER_ROUTES_STATUS.md`。
6. **后台窗口输入、兑换码、剧情跳过、UIGF/多月抽卡统计**：均有需求，但本轮未做，避免引入未验证的抢焦点/账号风险。
