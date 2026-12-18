---
name: user-mattpocock
description: mattpocock/skills 仓库（Matt Pocock 的 agent skills；当前只开放 ask-matt、productivity 下的 skill、research、wizard，开发类 skill 暂停）在本控制台的完整执行入口，用 `/user-mattpocock <skill 名> [参数]` 指定要用哪个 skill，取代直接调用原 skill。每个接口执行前先把本地 clone 更新到远程默认分支的最新提交，再读取 clone 中该 skill 的原文并逐条执行。省略 skill 名时按 ask-matt 路由。当用户要求使用 Matt Pocock 的某个 skill、询问该仓库里哪个 skill 适合当前处境，或要求检查本 skill 与该仓库是否需要同步时使用。
---

# user-mattpocock

本 skill 是 mattpocock/skills 的完整执行入口。本文件只写“读哪个文件、做哪些动作”，各 skill 的规则一律在 clone 的原文里，不在这里复述。

## 执行总则

- 每一步先读原文，再按原文的编号条目（无编号时按段落）从上到下逐条做，不凭记忆、不按习惯。
- 只做原文写出的步骤，保持原文的顺序、模板与输出格式；不增加、合并、跳过、调换步骤，不替用户做原文留给用户的决定。
- 原文要求询问用户、等待用户答复或经用户批准的地方，在该处停下，等到答复再继续。
- 原文有自检或审查清单的，做完后逐条对照，把“符合”和“有问题”两类结果写进回复；有问题的项只报告，不静默改写。
- 原文与本控制台 steering 冲突时，git 与远程操作以 steering 为准：commit、push、向 issue tracker 发布或评论，须用户明确指示，携带内容的先展示内容。
- 目标仓库不明确时先问用户。
- 原文要求写出的所有文件（文档、脚本、问卷、课程等），无论原文指定的是临时目录、当前目录还是仓库内的约定位置，一律写到 `~/data/my-kiro-cli/mattpocock/` 下，以它为根目录；原文给出的相对路径从该根目录起算，目录不存在时先创建。写完后在回复里报告完整路径。

本 skill 上次与上游同步的提交：`665a2d0`（update 接口每次同步后改写）。

## teach 的 HTML 输出

直接调用 `teach` 时，在“执行总则”之外追加下列规则；上游 clone 不改。

- 工作区：`~/data/my-kiro-cli/mattpocock/teach/<主题名>/`，一个主题一个子目录。无论 session 的当前目录在哪，原文中的“current directory”和 `./lessons/`、`./reference/`、`./assets/`、`./learning-records/`、`MISSION.md`、`RESOURCES.md`、`NOTES.md` 等全部工作区路径，一律从该目录起算。
- 主题名取自用户的话：与已有子目录对应时续用该目录；对应不上或有多个候选时先问用户，不自行新建。
- 每写出一个 `lessons/*.html` 或 `reference/*.html`，用 `user-html-pen` skill 的 `html_pen.inject()` 注入画笔后再保存，写出后用该 skill 的约定自查：测验脚本生成或改写的区域带 `data-pen-skip`，其余正文在文件里写成静态文字；已含画笔的文件不重复注入。
- 课程链接 `./assets/` 的共享样式与组件，保持上游原文，不内联。
- 汇报末尾给出同步命令：`powershell -NoProfile -ExecutionPolicy Bypass -File C:\Data\scripts\sync_htmls.ps1`。映射与覆盖规则见 `user-html-report` skill 的“交付”一节，本文件不重复。

## teach 的复习调度脚本

`scripts/review.py` 是通用的间隔复习脚本，任何 teach 主题都可用；测试在 `tests/test_review.py`。用法：`python3 scripts/review.py --workspace <teach/主题目录> [--today YYYY-MM-DD] <due|status|add|record>`，`--workspace` 与 `--today` 写在子命令之前，输出一行 JSON，出错时退出码为 2、stderr 一行错误、不写任何文件。

- 状态在 `<主题目录>/review/state.json`；`review/config.json` 可缺省，键为 `intervals`（默认 `[1,3,7,14,30,60]`）、`carriers`（`{载体名: closed|open}`，无默认，`add` 前必须定义）、`minutes`（默认 closed 1、open 3）、`new_content_limit_minutes`（默认 45）、`daily_limit_minutes`（默认 90）。
- `add --id --text --carriers a,b,c`：至少 3 个互异载体，入库当天为第 0 次，次日首次到期。
- `due`：输出当天到期项（含选定载体、估时、逾期天数）、`due_minutes`、`allow_new`（到期总估时不超过 45 分钟才为 true）与 `deferred`（超出每天 90 分钟上限而顺延的 id）；不改状态。
- `record --file <答案文件>`：读 `practice_date`（北京日期）与 `reviews`（每条 `item_id`、`carrier`、布尔 `correct`），`lesson` 字段不被脚本使用；开放题判分后用 `record --item --carrier --correct true|false --date` 录入。同一结果按 `文件名|item_id|carrier`（手动录入为 `manual|日期|item|carrier`）去重，重复录入不改状态；练习日期必须晚于该项上次复习日，库里没有的 `item_id` 或批次中任一条出错都会使整批不写入。
- 答对升一档（逾期再久也只升一档，最高档保持循环），答错回第 1 档，下次到期日均为练习日加该档间隔。
- `status`：各档数量、到期数、`due_minutes` 与最近 7 天的答对数和总数。

## teach 的作业答案上传脚本

作业题写在 `lessons/*.html` 末尾，页面的“导出”按钮生成答案文件 `<lesson 编号>-<导出日期>.json`，用户把它放进本地 `C:\Data\data\htmls\teach\<主题>\homework\`，对应服务器目录是 `~/data/my-kiro-cli/mattpocock/teach/<主题>/homework/`。答案目录不下载回本地，`sync_htmls.ps1` 不处理它。

`scripts/upload_homework.ps1` 是本地到服务器的单向上传脚本，用户 `scp` 到 `C:\Data\scripts\` 后运行：`powershell -NoProfile -ExecutionPolicy Bypass -File C:\Data\scripts\upload_homework.ps1`。

- 不带参数，处理本地 `teach\*\homework\` 顶层的 `*.json`，子目录与其它文件不处理；服务器缺少该主题的 `homework/` 时先建好。
- 服务器上缺失，或本地修改时间更晚才上传；不删除服务器上的任何文件，上传不带 `-p`，所以服务器上的修改时间是上传时刻。
- 每传一个文件打印一行，最后打印 `Uploaded N file(s), skipped M`；ssh 或 scp 失败时打印出错位置并以退出码 1 结束，不继续后面的文件。
- 主机与端口沿用 `sync_htmls.ps1`；`-LocalDir` 参数只供测试改本地根目录。
- 每次直接调用 `teach`，在读取答案目录和开始上课之前，先在回复开头提醒用户上传作业：把导出的答案文件放进本地 `C:\Data\data\htmls\teach\<主题>\homework\`（`<主题>` 换成本次的主题名），再在本地运行上面的 PowerShell 命令；用户确认已上传后，才读服务器上的答案目录。

## 第 0 步：更新 clone（每个 session 首次加载本 skill 时做一次）

同一 session 内第一次加载本 skill 时执行本步；之后的调用跳过本步，沿用首次记录的提交，无需再声明提交与更新记录。

clone 路径 `~/data/mattpocock-skills`，远程 `https://github.com/mattpocock/skills.git`，只读，不在其中编辑、commit 或 push。

1. 目录不存在时，先 `git clone` 到该路径。
2. `git fetch origin`，再 `git remote set-head origin -a`，用 `git symbolic-ref --short refs/remotes/origin/HEAD` 取默认分支名。
3. 记下当前提交；工作区干净时切到默认分支并 `git merge --ff-only origin/<默认分支>`；有改动或无法快进时，停止并告诉用户，不丢弃改动，不用 rebase。
4. 回复开头声明所用提交（`git log -1 --oneline`），并列出更新前提交到当前提交之间的 `git log --oneline`；范围为空时声明无更新。

## 开放范围

直接调用只开放以下 skill 名，开发类 skill 暂停使用：

- `ask-matt`
- clone 中 `skills/productivity/` 下的全部 skill
- `research`
- `wizard`

调用名单之外的 skill 名时，告诉用户该 skill 属于暂停使用的开发类，列出上述开放名单，并说明不建议这样调用的原因，然后结束，不读原文、不执行。原因有三条：

- 这些 skill 与本控制台已有的开发流程（如 `user-vibe-code`）功能重叠，本控制台的 steering 已覆盖它们所需的 GitHub 知识。
- 其中依赖 issue tracker 的 skill（`to-spec`、`to-tickets`、`implement`、`implement-spec`、`code-review`、`triage`、`wayfinder`）需要先在目标仓库运行 `setup-matt-pocock-skills`，该步骤会往仓库写入 `AGENTS.md` 或 `CLAUDE.md` 的改动与 `docs/agents/*.md`，并在远程创建标签。
- 这些 skill 会向 GitHub 发布 issue，属于需要用户逐次明确同意的远程操作。

回复的范围由用户询问的对象决定：

- 询问对象是泛指的（含调用 `ask-matt`、询问哪个 skill 适合当前处境），回复只呈现开放范围内的 skill，不提及、不标注名单之外的 skill 与由它们构成的流程。
- 询问对象明确包含名单之外的 skill 时，按原文完整呈现，并标注暂停使用的部分。要求逐项详细了解全部内容、点名开发相关的接口、询问被隐藏的范围，都属于此类。

## 第 1 步：选接口

| 调用 | 接口 |
|---|---|
| `/user-mattpocock update` | update |
| `/user-mattpocock <skill 名> [参数]` | 直接调用（skill 名是 clone 中 `skills/*/<skill 名>/SKILL.md` 的目录名；其余文字是传给该 skill 的参数或请求） |
| 其余写法（含只有 `/user-mattpocock` 或只描述处境） | 直接调用 `ask-matt`，用户的文字作为处境 |

## 直接调用

1. 先对照“开放范围”，名单之外的 skill 名按该节处理并结束。名单之内的，在 clone 的 `skills/` 各目录下查找 `<skill 名>/SKILL.md`；找不到时列出 `skills/*/` 下的全部目录名，让用户选，不猜。
2. 读该 `SKILL.md` 全文，以及它指向的同目录文件。前置信息写了 `disable-model-invocation: true` 的 skill，仅在用户本轮明确输入 `/user-mattpocock <skill 名>` 时执行；其余 skill 在用户的处境与其描述匹配时，agent 可自行调用。然后按“执行总则”逐条执行原文，其中角色、禁止项与完成条件一律以原文为准。
3. 原文写“调用 Skill 工具并传入 X”时，按同样的查找方式读 clone 中 `X/SKILL.md` 并执行。
4. 原文写“告诉用户运行 `/<skill 名>`”时，改为告诉用户运行 `/user-mattpocock <skill 名>`。

## update（对象是本文件，不改 clone，不改目标仓库）

1. 第 0 步完成后，用 `git diff --stat <上次同步的提交>..HEAD` 列出上游自上次同步以来改动的文件；该提交已不存在时，改为通读下列对照对象。
2. 逐项对照，每项记“一致”或“需改”：
   - 2.1 `skills/` 下的 bucket 目录结构，与“直接调用”第 1 条的查找方式。
   - 2.2 `skills/engineering/ask-matt/SKILL.md` 是否存在。
   - 2.3 上游 skill 间的引用写法（“调用 Skill 工具并传入 X”、“告诉用户运行 `/<skill 名>`”）是否仍是这两种，与“直接调用”第 3、4 条。
3. 全部“一致”时，告诉用户无需同步并附对照结果，不改文件。
4. 有“需改”项时，直接修改本文件使其与上游当前内容一致，把“上次与上游同步的提交”改为当前 HEAD；回复列出每处改动及其对应的上游文件。不 commit。
