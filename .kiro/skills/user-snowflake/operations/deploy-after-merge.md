# fl、pe 合并后让 DEV 用上最新的 zip

DEV 用哪个 zip、何时切换，由 `feature-lab` Deploy 的 promote 步骤决定，机制见 `incident/investigation.md` 的第 3 节。`preprocess_evaluate` 合并到 `develop` 只触发上传到共享 stage，不触发 Deploy。

## 需要手动 Deploy 的情形

- `preprocess_evaluate` 单独合并到 `develop`：`feature-lab` 没有 push，Deploy 不运行。
- `feature-lab` 先于 `preprocess_evaluate` 合并，或两者间隔太近：Deploy 读 zip 时上传还没完成。

## 处理

1. 等 `preprocess_evaluate` 的 "Upload Python Bundle to Snowflake" 运行成功（`gh run list --repo FinAI-Project/preprocess_evaluate --workflow "Upload Python Bundle to Snowflake"`）。
2. 确认 `feature-lab` 没有正在运行的 Deploy。
3. Deploy 会先暂停并排空 DEV 任务，属于对 DEV 的写操作：向用户说明，得到明确同意或要求后，再触发 `gh workflow run deploy.yaml --repo FinAI-Project/feature-lab --ref dev`。

## 验证

个人角色读不了共享 stage 与 DEV 的 stage。取该次 Deploy 日志里 "Promote preprocessing bundle" 的 `GET .../develop.zip` 行的 `DOWNLOADED` 大小，与 `preprocess_evaluate` 上传日志里 `develop.zip` 的 `source_size` 比较，一致才表示 DEV 拿到了最新的 zip。
