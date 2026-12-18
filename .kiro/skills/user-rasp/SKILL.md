---
name: user-rasp
description: compass-rasp 仓库（Requirement-Architecture 流程：requirement/architecture/verification、specification/design/test、plan、执行与独立审查）在本控制台的完整执行入口。每次使用前先把本地 clone 更新到远程默认分支的最新提交，再按本文件的流程逐步读取 clone 中的原文并逐条执行。当用户要求按 rasp / req-arch-proc 流程做设计、审查设计文件、写 plan、按设计执行开发、独立审查，询问当前处于流程的哪个阶段、要求汇总当前 PR 内的 design 内容、证明后续阶段忠于 Stage 1 且是最佳实践并列出各阶段完成情况（summary），或要求检查本 skill 与 rasp 是否需要同步时使用。
---

# user-rasp

本 skill 是 rasp 的完整执行流程。本文件只写“按什么顺序读哪个文件、做哪些动作”，规则本身一律在 clone 的原文里，不在这里复述，也不转交其他 skill。

## 执行总则

- 每一步先读原文，再按原文的编号条目从上到下逐条做，不凭记忆、不按习惯。
- 原文有自检或审查清单的，做完后逐条对照，把“符合”和“有问题”两类结果写进回复；有问题的项只报告，不静默改写。
- 原文与本控制台 steering 冲突时，设计流程的结构与格式以 rasp 为准，git 与远程安全以 steering 为准。
- 设计文件（`design/`）与源码属于目标仓库，不属于 rasp clone；目标仓库不明确时先问用户。commit、push、开 PR 须用户明确指示。

本 skill 上次与 rasp 同步的提交：`2b5094f`（update 接口每次同步后改写）。

## 第 0 步：更新 clone（每次使用前必做）

clone 路径 `~/data/compass-rasp`，远程 `git@github.com:FinAI-Project/compass-rasp.git`，只读，不在其中编辑、commit 或 push。

1. 目录不存在时，先 `git clone` 到该路径。
2. `git fetch origin`，再 `git remote set-head origin -a`，用 `git symbolic-ref --short refs/remotes/origin/HEAD` 取默认分支名。
3. 工作区干净时切到默认分支并 `git merge --ff-only origin/<默认分支>`；有改动或无法快进时，停止并告诉用户，不丢弃改动，不用 rebase。
4. 回复开头声明所用提交（`git log -1 --oneline`）。

## 第 1 步：选接口

读 clone 根目录的 `SKILL.md` 全文，按其第 1 节判断阶段。用户只要求其中一个接口时只执行该接口；无法判断时只问用户要哪个。

| 接口 | 用户要求 | 对应阶段 |
|---|---|---|
| update | 检查本 skill 与 rasp 是否需要同步 | 无 |
| status | 问当前处于哪个阶段、缺什么 | 无 |
| summary | 汇总当前 PR 内的 design 内容，证明 Stage 2、3、4 忠于 Stage 1 且是最佳实践，列出各阶段已完成与尚未完成的部分，生成 HTML | 1 至 4 |
| high-level | 审查或讨论 requirement / architecture / verification | 1 |
| solid-design | 生成 specification / design / test，或 plan | 2、3 |
| execute | 按已批准的设计写代码 | 4 |
| review | 独立审查设计与代码 | 4 的独立审查 |

## 第 2 步：写文件前的准备（仅 high-level 起草与 solid-design）

1. 确定目标仓库，列出其 `design/` 下已有的目录与文件名。
2. 若任务来自某个 issue，记下 issue 号。
3. 对照 rasp `SKILL.md` 第 4、5 节，确定本次文件的目录位置与条目 ID 写法。目标仓库已有的目录命名与第 5 节冲突时，先告诉用户并由用户选，不自行取舍。

## 第 3 步：按接口执行

下列每个接口，先读其 agent JSON，按其中 `prompt` 的角色与 `toolsSettings` 的禁止项行事；JSON 里 `resources` 的路径指向 rasp 作为 submodule 时的位置，在这里读 clone 中的同名文件。

### update（对象是本文件，不改 rasp clone，不改目标仓库）

1. 第 0 步完成后，用 `git diff --stat <上次同步的提交>..HEAD` 列出 rasp 自上次同步以来改动的文件；该提交已不存在时，改为通读下列对照对象。
2. 逐项对照，每项记“一致”或“需改”：
   - 2.1 `SKILL.md` 第 1 节的阶段表，与本文件第 1 步的接口表（`summary` 是本控制台自有接口，不参与对照；其引用的阶段名与阶段文件名取自该表，随之核对）。
   - 2.2 本文件引用的每个文件路径（`reference/` 下的指南与 `coding-style/`、`agents/*.json`）是否存在。
   - 2.3 本文件引用的每个章节号（`SKILL.md` 第 4、5 节，各阶段指南的节与条目号）是否仍在，含义是否仍与本文件的描述相符。
   - 2.4 各 agent JSON 的 `prompt` 与禁止项，与第 3 步里对应接口的描述（角色、不读的指南、不 commit 等）。
   - 2.5 rasp 新增的阶段、接口、agent 或文件，本文件是否尚未覆盖。
3. 全部“一致”时，告诉用户无需同步并附对照结果，不改文件。
4. 有“需改”项时，直接修改本文件使其与 rasp 当前内容一致，把“上次与 rasp 同步的提交”改为当前 HEAD；回复列出每处改动及其对应的 rasp 条目。不 commit。

### status

1. 读 `SKILL.md` 第 1 节。
2. 读目标仓库对应 `design/` 目录下现有文件，按第 1 节判断阶段、缺哪些文件。

### summary（本控制台自有，不在 rasp 中，无 agent JSON）

1. 第 0 步完成后，读 `references/summary.md`，按其目的与读者、范围、取数、阶段状态、P1 忠实性的五项证明、补充决定、P2 最佳实践的证明与页面布局执行，不读 rasp 的阶段指南；页面向只深度参与 Stage 1 的用户证明后续阶段忠于 Stage 1 且是最佳实践。
2. 目标仓库不明确时先问用户；只读，不写 `design/`、不改源码、不 commit。
3. 运行 `scripts/design_scan.py`（参数见 `references/summary.md`），读取范围内文件夹的全部 `.md`；再用同一模块的 `trace_rows()`、`impact_rows()`、`additions()`、`clause_rows()` 取证据；效率下界、原则矩阵与备选方案对照由当前 session 按 `references/summary.md` 的 P2 一节计算与填写；用 `user-agents-correspond` 的页面生成模块写出 HTML。
4. 按 `references/summary.md` 的交付一节回复。

### high-level（`agents/design-consultant.json`）

1. 读 `SKILL.md`、`reference/roles.md`、`reference/stage1-high-level-design.md`。
2. 审查用户已有的文件：按 stage1 指南第 1 节的角色行事，按第 3 节清单从 3.1 到 3.8 逐条审查，按 3.2 的格式报告，结尾按 3.8 列开放问题。
3. 用户明确要求起草时：先说明这与本接口“不主动起草”的定义不同，经第 2 步后按 stage1 指南第 2 节起草，再对自己的草稿执行第 3 节清单并报告结果。

### solid-design（`agents/solid-designer.json`）

1. 读 `SKILL.md`、`reference/roles.md`、`reference/stage2-solid-design.md`；写 plan 时另读 `reference/stage3-planning.md`。
2. 完成第 2 步。
3. 按 stage2 指南第 2 节从 2.1 到 2.8 依次执行，再按第 3 节自检从 3.1 到 3.6 逐条对照，把结果写进回复，最后请用户批准。
4. 写 plan 时，先按 stage3 指南 1.2 核对启动条件，再按第 2 节从 2.1 到 2.6 执行。
5. 只写 `design/` 下的文件，不改 Stage 1 文件与源码；发现 Stage 1 文件有问题时只报告。

### execute（`agents/process-executor.json`）

1. 读 `SKILL.md`、`reference/roles.md`、`reference/stage4-execution.md`，以及 `reference/coding-style/` 下与本次改动语言对应的文件。
2. 按 stage4 指南 1.2 核对启动条件。
3. 按第 2 节阶段循环从 2.1 到 2.5 依次执行：测试按目标仓库自己的规则运行（读其根目录 `AGENTS.md` 及其引用的文档），自检按 2.4 自上而下逐条对照，结果记入 `progress.md`。
4. 发现设计缺陷时按第 4 节分类退回，停下受影响的工作并带条目 ID 告诉用户（第 5 节）；不改设计文件。
5. 不 commit、不开 PR。全部阶段通过自检后，按 3.1 请用户在另一个会话运行 review 接口。

### review（`agents/process-reviewer.json`，须与作者不在同一会话）

1. 读 `SKILL.md`、`reference/roles.md`、`reference/stage1-high-level-design.md`，以及 `reference/coding-style/` 下与改动语言对应的文件；按该 agent 的 `prompt`，不读 stage2、3、4 指南。
2. 依次审查：Stage 1 文件（stage1 指南第 3 节清单）；Stage 2 文件对 Stage 1 与彼此（含 3.7 的原则）；源码与测试对 Stage 2 及 coding-style。先查上一层再查下一层，先报最高层的问题，由它引起的问题归在其下。
3. 按编号报告发现，引用条目 ID，给出是否阻塞的结论；不编辑、不构建、不 commit。
