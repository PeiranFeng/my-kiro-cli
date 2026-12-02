---
inclusion: always
---

# 项目事实

## 项目概述  {#overview}

这个控制台目录（`~/data/my-kiro-cli`）存放 Kiro 配置（steering、skills），用于操控 `~/data` 下的多个项目仓库。`compass-app-jasper` 是量化研究平台主仓库，`compass-core` 是它唯一 submodule 的源仓库，两者共用本控制台的配置。fenghe-nn 的代码已并入 `compass-core` 的 `lib/fenghe-nn`。

## 仓库关系  {#repos}

| 仓库路径 | 角色 | 主分支 |
|---------|------|--------|
| `~/data/compass-app-jasper` | 主仓库（量化研究平台），含一个 submodule `core/` | — |
| `~/data/compass-core` | submodule `core/` 的源仓库（底层数值运算，含 `lib/fenghe-nn` 的 GPU 内核 / PyTorch 绑定） | `develop` |
| `~/data/fenghe-nn` | 历史独立仓库，代码已并入 `compass-core`，不再作为开发入口 | `develop` |
| `~/data/feature-lab` | 独立仓库（`FinAI-Project/feature-lab`），dbt (Snowflake) 项目，承担 Snowflake 侧的 model/test/hook/schema：RAW/STAGING/MARTS 分层建模股票参考、行情、基本面数据，`models/preprocess/` 下定义因子预处理四阶段模型（fill/normalize × cross-section/timing）与增量写入边界，`analyses/create_preprocess_procedure.sql` 创建调用 `preprocess_evaluate` 代码的存储过程 `FEATURELAB.PUBLIC.PREPROCESS_FACTORS` | `dev` |
| `~/data/preprocess_evaluate` | 独立仓库（`FinAI-Project/preprocess_evaluate`），含两个 submodule：`extern/fenghe`（源 `fenghe-nn`）、`extern/core`（源 `compass-core`）。提供因子预处理与评估的计算代码，有两条独立路径：本地路径由 `main.py`（Hydra 入口）驱动 `lib/_PreprocessingJob_.py` 对 Parquet 文件做因子处理与归一化（`lib/processor/`）；Snowflake 路径由 `snowflake_preprocess.py` 的存储过程入口 `mart_handler`（Snowpark）提供，供 `feature-lab` 的 dbt 模型调用，`orchestration.py` 负责按 rule 调用与增量边界。`scripts/build_bundle.py` 打包部署用 zip，上传路径与存储过程确认流程见 `docs/snowflake_preprocess.md`（完整数据流与数学说明见 `feature-lab` 仓库同名文档）。本地测试（含 `test/snowpark/` 下依赖 `snowflake.snowpark` 的用例）的 conda 环境名见 `.kiro/local-context.sh` 的 `CONDA_ENV_SNOWFLAKE`，与 jasper 等原有仓库用的 `CONDA_ENV` 是两个不同环境 | — |
| `~/data/test/` | 临时实验输出目录 | — |
| `~/data/exp/` | 持久化实验输出目录 | — |
| `~/data/review/<repo>/<branch>/` | review 输出目录，按仓库+分支分类，避免同名冲突 | — |

`compass-app-jasper/core/` 是 submodule，对应 `compass-core`，在 jasper 中是 detached HEAD 状态，`git checkout` 到具体 commit 才生效。submodule 联合开发流程见 `user-update-submodule` skill。

## 架构约束  {#architecture-constraints}

### 不在仓库内跑实验/测试  {#no-run-in-repo}

`[review]` 实验和测试一律在独立输出目录（`test/`、`exp/`）运行，禁止在仓库目录内直接运行——Hydra 等会生成 `outputs/`、`train/`、`merged/` 等产物污染仓库代码。运行前确认工作目录在仓库之外。

### feature-lab 与 compass-core 的测试交给 PR 的 CI  {#tests-via-ci}

`feature-lab`（`ci.yaml`）和 `compass-core`（`pr-merge-check.yaml`，GPU runner）的 PR CI 各自运行其完整测试，改动的测试验证以 PR 的 CI 结果为准，不在本地独立运行这两个仓库的测试；`compass-core` 的 GPU 测试由该 CI 承担，满足 `30-domain-gpu.md#test-on-gpu`。`test/fenghe-nn` 被该 CI 排除、仅由 nightly workflow 运行，不适用本条。

### Hydra 管理的工作通过配置，不硬编码  {#hydra-config-not-hardcode}

`[review]` 凡由 Hydra 负责的工作（实例化、超参设置等），其配置一律在 `app2/conf/` 下对应的 config group 中书写，禁止硬编码到代码中。需新增配置项而对应配置文件不存在时，先询问用户该配置应如何增加，不自行在代码里绕过 Hydra 配置体系。

### app2 是当前版本  {#app2-current}

新工作一律用 `app2/`，`app/` 是旧版 v3。

## 本机配置  {#local-context}

机器相关配置（conda 环境名、路径、密钥等）集中在本机文件 `.kiro/local-context.sh`，该文件不纳入版本控制（每台机器自建，模板见 `.kiro/local-context.sh.example`）。**这是用户指定的、设置环境变量的唯一方式**——不使用 agent hook（如 `agentSpawn`）或其它会话级自动注入机制设置环境变量，理由是 hook 的输出会进入对话上下文，密钥类变量因此会被持久化进会话历史，不符合密钥不可复述进对话的约束。

执行任何实验或测试前先读取该文件确认变量值，禁止把机器相关值硬编码进 steering、skill 或命令。两种接入方式按场景选择：大多数命令自带环境激活前缀（如 `conda run -n $CONDA_ENV ...`），从该文件读出的值当作参数拼进命令（如 `-c "$SNOWFLAKE_CONNECTION"`），不依赖预先注入的进程环境；但依赖进程环境变量本身存在的场景（如 `feature-lab` 仓库 `profiles.yml` 的 `env_var('SNOWFLAKE_USER', ...)`，dbt 只认运行时环境变量、不接受命令行传参）必须显式 `source .kiro/local-context.sh` 到执行命令的 shell 里，此时该文件内的变量名需与目标程序期望的环境变量名一致（如 `SNOWFLAKE_ACCOUNT`/`SNOWFLAKE_USER`/`SNOWFLAKE_PASSWORD`）。具体用法见 `user-run-experiment`、`user-run-tests`、`user-snowflake` skill。

## Snowflake 访问  {#snowflake}

### 入口只有 snow CLI  {#snow-cli-only}

`snow`（Snowflake CLI）由 `uv tool` 独立安装，位于 conda 之外。人工查询、建表、传文件一律用 `snow sql` / `snow stage` 子命令，不写 Python 客户端脚本，也不给 `snow` 加 `conda run` 前缀——`preprocess_evaluate` 本地测试用到的 `snowflake-connector-python`/`snowflake-snowpark-python`（`.kiro/local-context.sh` 的 `CONDA_ENV_SNOWFLAKE` 环境）是该仓库测试代码的依赖，不改变这条访问入口的选择。

### 连接定义在本机 config.toml  {#snow-config}

连接与凭据在本机文件 `~/.config/snowflake/config.toml`（权限 600）——`~/.snowflake/` 不存在且 `SNOWFLAKE_HOME` 未设时，`snow` 读取该 XDG 路径。文件含明文口令与私钥路径：引用连接时只写连接名，禁止把其中的口令、私钥内容或其它取值复述进回复、仓库、steering、skill。

连接名用 `-c` 显式指定，取值见 `.kiro/local-context.sh`（该文件用途见 #local-context）：`SNOWFLAKE_CONNECTION` 是个人角色的连接，`SNOWFLAKE_CONNECTION_DEV_OP` 是只用于 DEV 任务的 `FEATURELAB_DEV_OP` 连接。两者的凭据都是限定角色的编程访问令牌，会话里不能 `USE ROLE`，换角色就换连接；何时用哪个见 `user-snowflake` skill 的 `SKILL.md`。该连接的定义里没有 database 与 schema，故对象名一律写全限定形式（`<db>.<schema>.<object>`），不依赖会话上下文；warehouse 由账号级用户默认值提供，不在命令里指定。

个人工作区是 `FEATURELAB` 库下以本人名字命名的 `DEV_<name>` schema，与他人 schema 并列；跨出该 schema 的写操作先与用户确认。DEV 默认只读，手动运行 DEV 任务要先调查后果、说明必要性并得到用户明确同意。

### preprocess_evaluate 的部署 stage  {#preprocess-evaluate-stage}

`preprocess_evaluate` 打包后的 zip（`scripts/build_bundle.py` 产出）引用位置是 `FEATURELAB.PUBLIC.FEATURE_LAB_PYTHON_STAGE`（`feature-lab` 仓库 `models/preprocess/*.py` 的 `imports=` 字段引用该路径下的 `preprocess_evaluate.zip`）。该仓库 `.github/workflows/snowflake-upload.yaml` 已接入 CI，push 到 `main`/`develop` 时自动打包上传到这个共享路径；**正式开发和生产环境已禁止手动上传到这个共享路径**，更新只能通过 push 触发 CI。个人在自己 `DEV_<name>` schema 下的 `PYTHON_STAGE` 手动上传 zip 不受此限制，相关操作规范见 `user-snowflake` skill 的 `testing/deploy.md`。

`DEV_PREPROCESS` schema 存放的是 dbt 构建出的 mart 层表/视图（`fact_stock_factor_*`、`fact_pool_weight_source` 等，定义见 `feature-lab` 仓库 `models/preprocess/`），不存放 zip，与上述 stage 是两个不相关的对象。

### 密钥对认证当前不可用  {#snow-jwt-unavailable}

本机已生成 RSA 密钥对，但账号侧用户未注册公钥（`DESC USER` 的 `RSA_PUBLIC_KEY` 为空），故 `authenticator = "SNOWFLAKE_JWT"` 的连接必然报 JWT 无效。遇到该报错时不调参重试，改用口令连接，或请有权限者先注册公钥。
