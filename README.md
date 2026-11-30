# 项目总管 · Project Manager

把分散在 Codex、Claude Code 里的项目，整理成一个本地看板：**现在进行到哪了、下一步做什么、还有什么待确认。**

Python 标准库 + SQLite + 原生 JavaScript。没有前端打包流程，没有第三方运行依赖。

![完全虚构的匿名演示看板](docs/preview.png)

## 能做什么

- **集中跟进**：项目、任务、跟进中 / 已完成 / 暂不跟进；左侧只显示当前筛选下非零项目。
- **实时状态**：继承猫老大只读 trace 接口，Codex / Claude 共用一个增量订阅，再通过 SSE 更新页面。
- **阶段时间线**：记录想法、调研、决策、实现、验证和阻塞；粒度比 Git 提交粗，每个节点一句总结、几项短句。
- **结构化切回卡**：目标、进度、下一步、待确认；长原文折叠保留，不用截断冒充摘要。
- **Claude 检索**：按项目、聊天标题与正文搜索本机记录，保留搜索和展开状态。
- **可选自动回读**：明确开启后，跟进中的 Codex 聊天整轮结束才分析增量，更新进度与时间线。失败保留旧结果并有限重试。
- **提醒和留痕**：追加提醒、置顶、手动阶段节点、队列变更记录、本地导出。

**请求结束 ≠ 对话整轮结束 ≠ 用户验收结项。** 系统永不自动结项。

### 优先顺序与恢复跟进

- **进行中优先，其余最近结束在前**：项目侧栏、任务列表、已关联聊天、Claude项目和会话共用一套排序。无结束时间则使用最近记录，未知时间保持原顺序；“全部项目”始终置顶。
- **按筛选范围排序**：项目由当前队列和搜索内最高优先的任务决定位置，零值项目仍隐藏。排序不改跟进、暂停或结项状态。
- **不把心跳当结束**：只采用保存轮次的真实结束时间；网关HTTP结束和快照时间不是整个对话完成时间。断线、快照过期或本机运行记录过期后撤销进行中优先。
- **不打断当前工作**：实时状态只移动列表节点，保留已选详情、提醒焦点、搜索词和Claude展开项，不为排序重新检索历史。
- **恢复后仍看得到任务**：从已完成或暂停点击“恢复跟进”，核实后端状态后切到跟进中并定位该任务。保存失败不切换；刷新失败等下次核实，不重复提交。只有已不能匹配该任务的搜索会被清空；用户在等待期间主动切换页面时不强行拉回。

### 默认全展开，保持全局可见

默认展开当前任务的步骤、条件、提醒、完整分析与全部阶段历史；任务列表和详情同时可见，不需要先进入另一页才能查看。右上角「精简显示」只在主动选择后生效，可用「全部展开」切回来。旧试用版的精简偏好不自动继承，避免刷新后再次变成默认折叠。只在本浏览器保存新的显示偏好，不修改数据库、任务分析或原聊天。

| 模块 | 默认显示 | 完整入口仍保留 |
| --- | --- | --- |
| 任务列表 | 状态、名称、完整阶段及未交付的最新要求 | 唯一项目内过长的名称用项目名展示，原名在完整分析中且仍可搜索 |
| 当前任务 | 当前阶段、下一步、分项条件全部展开 | 可选择精简模式；关键授权、外发等明确条件仍默认展开 |
| 原始分析 | 完整分析与依据默认展开 | 目标、进展、限制、下一步、来源、原始名称和最新消息均保留 |
| 阶段历史 | 节点、较早历史、类型、关注点、要点和证据展开 | 关注点筛选、原聊天链接和手动补记不变 |
| 提醒 | 提醒、已处理记录及新增输入框展开 | 置顶、恢复待处理全部保留；草稿不会因切换密度丢失 |
| 管理操作 | 详情中的暂停、结项和恢复直接可见 | 暂停和已完成列表每行直接提供恢复跟进，不必先打开该任务；结项仍需确认 |
| Claude检索 | 项目与会话、路径、状态、完整片段及恢复命令展开 | 搜索、刷新、展开状态和缓存逻辑不变 |
| 同步与设置 | 连接、排序、同步详情与开关展开 | 精确时间、错误和规则不隐藏或删除 |

宽窗口保留项目导航、任务列表与详情；中等窗口将项目导航和检索入口铺在顶部，列表与详情继续并排。660px及以下列表在上、详情在下同时展示，列表内部可滚动，不再隐藏其中一块。选择任务只更新详情，不跳转整屏或强制滚到顶部；实时排序不主动切换已选任务。

暂无明确待确认事项的空提示在精简模式不占版面，完整分析和展开模式仍可看到；有实质限制但没有分点的总结不会因此隐藏。没有新增进度百分比，也不把“请求结束”改成项目结项。真实业务摘要的内容及分析规则没有因本次展示调整而改写。

## 先体验，不接触私人数据

需要 Python 3.9+，macOS 或 Linux；Windows 使用 WSL。系统需有 IANA 时区数据（Linux 通常为 `tzdata`）。

```sh
python3 app.py serve --demo --port 8767
```

打开 <http://127.0.0.1:8767/>。演示内容完全虚构：**不读取本机聊天、不连接猫老大、不调用模型**。支持筛选、结项、提醒和手动时间线操作；记录保存在被 Git 忽略的 `demo-data/`。演示和真实数据目录不能混用。

## 接入自己的聊天

在项目目录执行；以下 `CHAT_ID` 要替换成 discover 输出的真实 ID。

```sh
python3 app.py discover
python3 app.py track codex:CHAT_ID
python3 app.py serve
```

打开 <http://127.0.0.1:8766/>。`track` 支持多个 ID，也接受 `claude:CHAT_ID`。初次启动为空白看板，不会自动导入全部聊天。`discover` 是用户主动发起的本机扫描，输出标题与来源 ID；不要公开其输出。

默认读取当前用户的 `.codex/`、`.claude/`、`.config/catboss/`。可选择其他来源根目录和独立的数据目录：

```sh
MANAGER_SOURCE_HOME=/path/to/source-home python3 app.py discover
MANAGER_SOURCE_HOME=/path/to/source-home python3 app.py track codex:CHAT_ID --data-dir /path/to/private-data
MANAGER_SOURCE_HOME=/path/to/source-home python3 app.py serve --data-dir /path/to/private-data
```

`--data-dir` 在后续命令中需保持一致。`track` 建议在服务停止时运行，避免与正在进行的管理操作交叉。

来源兼容性：当前 Codex 适配器依赖 `state_5.sqlite`、`thread_history_1.sqlite` 和 rollout 文件，且只筛选 `model_provider='catboss'` 的聊天。Claude 适配器读取 `.claude/projects/*/*.jsonl`。这些是本机内部格式，产品升级后可能变化；不兼容会显示错误，不能保证兼容所有版本或云端会话。

Codex 将旧记录压缩为 `.jsonl.zst` 时，总管会在原 `.jsonl` 不存在的情况下，读取**完全同名**的压缩归档。此功能需要本机 PATH 中已有 `zstd` 命令，普通 JSONL 与虚构演示不需要它；没有解压命令时明确显示“状态待核验”，不会自动安装。解压只在内存中进行，不恢复或修改原聊天文件；压缩输入限64 MiB、解压结果限128 MiB、解压限时15秒。保留解压前的逻辑消息路径、原始字节偏移和指纹，避免压缩后把旧内容当作新任务重复分析。

原记录与同名归档都不可读、解压失败或会话身份不符时，保留已有任务与历史摘要，但清除当前保存轮次状态，不再把落后的失败索引显示为“本轮出错”。这表示来源待核验，不表示任务已完成。不会按相似文件名猜测别的会话。

## 猫老大接口继承

默认接入：

```text
http://127.0.0.1:3425/v1/catboss/trace
```

端口不同时：

```sh
CATBOSS_TRACE_URL=http://127.0.0.1:YOUR_PORT/v1/catboss/trace python3 app.py serve
```

只允许无凭据的本机 HTTP 地址，不经过代理、不跟随重定向。首次获取快照，之后使用 `?after=<seq>&wait=1` 长轮询；多个页面和后台分析共享订阅，不重新请求模型来检测运行状态。

**本仓库包含接口适配器，不包含猫老大服务、路由账号、密钥或网关源码。** 需要已有的猫老大提供该接口。断线会清理旧实时状态并回退到本机保存记录，不能把保存记录当作实时心跳。详见 [接口约定](docs/catboss-api.md)。

## 自动分析与隐私

默认关闭。在页脚「数据与状态说明」里主动开启后：

1. 仅处理白名单内、处于「跟进中」的 Codex 聊天；排除 ID 为 `manager` 的总管自身。
2. 等待保存的整轮完成事件和最终回复，稳定后加入队列；不是根据 HTTP 200 推断完成。
3. 使用 PATH 中的 `codex exec --ephemeral`，复用现有 Codex 身份与模型接入；请求只读、禁工具、插件和网络搜索。
4. 检查结构、字数和引用；结果、时间线、游标在同一 SQLite 事务提交。失败不覆盖旧进度。

**开启后会产生真实模型调用，聊天文字会发送到你现有 Codex 配置的模型服务，可能收费。** 纯状态订阅不调用模型。把总管自身加入时，请在 `analysis.json` 中使用 `manager` ID，或保持该任务「暂不跟进」，避免自我分析循环。

首次登记的内容作为未分析基线；自动回读用于后续完成的轮次，不保证自动补齐所有历史。需要完整历史摘要时，应先手动回读整理 `analysis.json`。自动分析目前不处理 Claude 聊天，Claude 仅支持记录检索、实时请求状态和手动跟进。

服务运行时后台分析可继续工作，关闭网页不会停止；退出 Python 服务即停止。没有安装开机自启或定时任务。工具禁用和输出审计属于防御措施，不是独立安全隔离承诺；不可信聊天内容不能作为指令执行。

## 数据放在哪里

默认在 `data/`（可用 `--data-dir` 改变）：

| 文件 | 用途 |
| --- | --- |
| `总管.sqlite3` | 队列、提醒、自动分析、游标、时间线和任务快照 |
| `tracking.json` | 明确的跟进白名单 |
| `analysis.json` | 人工分析基线；自动结果作为覆盖层，不改原文件 |
| `timeline.json` | 人工回读的历史节点 |
| `analysis_settings.json` | 自动回读开关和参数 |
| `next_steps.json` / `confirmations.json` | 可选的短摘要；按原文指纹校验 |
| `review-runs/` | 自动回读临时目录，正常执行结束后清理 |

```sh
python3 app.py scan
python3 app.py export
```

导出只保存在同一私人数据目录。源码仓库不提供任意目录下载；页面仅服务固定静态文件和受控 API。

`.gitignore` 不会自动脱敏：**不要强制添加数据、真实截图或日志**。模式目录、数据库和导出已默认排除。分享前仍需检查 `git diff --cached`。

## 测试

测试额外需要 Node.js 22+，不需要 npm 安装。使用虚构记录与临时目录，不需要模型或猫老大账号。

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_*.py'
node --test tests/*.test.js
```

## 源码维护与已有数据

以后从同一个关联本仓库的 Git 工作区开发、测试和提交；旧发布副本仅作历史备份。接用现有看板时，使用 `python3 app.py serve --data-dir /path/to/existing-private-data` 指向原数据目录，不需要搬迁私人资料。源代码、静态页面和模型 schema 从当前仓库加载，旧目录中的数据继续留在原处。

提交前运行 `python3 check_source_tree.py` 检查 Git 索引，再人工审查暂存文件。可用 `git config --local core.hooksPath .githooks` 启用本克隆的提交前检查；这不是完整脱敏或安全审计。详细的备份、切换、拉取和发布步骤见 [维护说明](docs/maintenance.md)。

## 放到个人主页

本项目适合以「项目介绍 + 源码链接 + 匿名演示截图」展示。**GitHub Pages 不能运行 Python 后端或访问你的本机猫老大、聊天库。** 不要把本地看板公开代理到互联网。

服务只绑定回环地址，并做 Host、同源写入令牌和 CSP 检查；它不是带多用户登录鉴权的互联网服务。同一台机器上能发请求的程序仍可能访问数据，请只在可信个人设备上运行。

发布源码不包含任何实际聊天与私人项目记录。此仓库暂未附加开源许可证。

---

**English summary:** A local-first project dashboard for Codex and Claude Code. It combines explicit tracking, a shared read-only CatBoss trace subscription, milestone timelines, concise next steps, and optional model-assisted reviews after completed Codex turns. Run `python3 app.py serve --demo --port 8767` for an entirely fictional, offline demo. Real data remains local unless you explicitly enable model reviews, which send selected conversation text to your configured model provider. The backend is not deployable to GitHub Pages.
