# 线上构建运行情况：查报错原因并汇报

这个接口由 agent 执行，产出是一份汇报：DEV、PROD 两个环境里定时图最近一次运行的报错，每个报错各自查出原因。图包括 `CORE`（dbt build，含 `PREPROCESS`、`EVALUATOR`）、三个 `PREPROCESS_STATS_CHECK_*`（统计检查）、`FEATURE_LEAKAGE_RUN`（leakage 检查）。时间范围默认 24 小时，每个图默认只看最近一次，时间一律用北京时间。

## 用户给定的范围

范围是环境（`dev`、`prod`）与板块（`core` 即 dbt build、`stats` 统计检查、`leakage` leakage 检查）两个维度的取值组合，未给的维度取全部。用户给了范围，就把它传给脚本（`--env`、`--section`，可重复），汇报与调查只覆盖该范围，范围外的环境与板块不取数、不调查、不写进汇报。

## 读取与操作的限制

只读 DEV 与 PROD 的任务历史、结果表、元数据，以及 `feature-lab`、`preprocess_evaluate` 的 git 与 GitHub Actions 记录。不读个人 schema 的内容，不在个人 schema 上部署、build 或复现，不手动运行 DEV 任务；因此 `incident/investigation.md` 的第 4 步（个人 schema 复现）不属于本接口，原因只能由只读证据得出，得不到的写成推断。

## 步骤

1. **取运行情况**：运行 `scripts/build_status.py`（`--hours`、`--all-runs`、`--env`、`--section` 见脚本头部）。输出按 dbt build、统计检查、leakage 检查三个板块列出各图状态，`== Errors ==` 一节列出全部失败任务。
2. **逐个报错各自调查**，每个报错单独一节，不合并：
   - 完整报错：脚本给出任务报错与 dbt 错误行；任务报错被截断或只给汇总时，到对应结果表取明细——leakage 读 `FEATURELAB.<ENV>_PREPROCESS.FEATURE_LEAKAGE_RESULTS` 中该次运行的行，统计检查读 `FEATURELAB.<ENV>.PREPROCESS_STATS_VIOLATIONS` 并按各阈值分类计数。
   - 时间线：同一检查前几次运行的结果（结果表保留历史时用它定位"第一次失败"）；失败之前最近的代码变更，来自 `feature-lab` 与 `preprocess_evaluate` 的 `git log`、`gh run list`（Deploy、bundle 上传）以及相关表的 `LAST_ALTERED`；按 `incident/investigation.md` 第 1 到 3 步核对环境实际运行的代码版本，注意存储的结果与检查重放可能由不同版本的代码产生。
   - 检查的定义：读该环境实际部署分支上的任务 SQL 与阈值（DEV 是 `dev`，PROD 是 `main`，两者的 `orchestration/` 可以不同），再读被检查的代码改动，判断报错是真实问题、口径变化还是检查本身的阈值问题。
   - 结论分开写两类：读到的直接证据，和从时间线推断的；推断的部分写明依据，并写出下一次运行里看什么即可验证。
3. **说明读不到的部分**：PROD 的任务历史与 dbt 日志读不到（`knowledge/verified-facts.md`），PROD 只有统计检查的违规行和表变化时间可用；对 PROD 的 dbt build 与 leakage 报错明说无法得到，不据表变化时间推测失败。

## 汇报格式

先给总览：每个环境三个板块的最近一次运行状态。再按报错逐条写：现象、原因、依据（直接证据与推断分开）、验证办法。无报错的板块一句话带过。
