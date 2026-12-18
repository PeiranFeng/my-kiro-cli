---
name: user-session-review
description: 依据当前 session 正在进行的任务类型，在 steering 中找对应部分的原则，自我监控工作质量。分单次、严格、定时、correct 四种模式；correct 模式在用户 prompt 以 ? 或 ？ 开头时自动触发。
---

# user-session-review

依据当前 session 正在进行的任务类型，在 steering 中找对应部分的原则，自我监控工作质量。

## 调用

```text
/user-session-review <单次|严格|定时|correct> [参数]
```

## 单次模式

查一次，non-blocking：先完成手头工作，再自查。自查哪些部分由当前 session 依据任务类型自由决定；发现需要修改的地方，自行判断是否调整。

## 严格模式

停止手头工作，按照 steering 的全部原则进行自查，重新思考整个工作方针。自查结果与调整后的方针和用户确认后，再继续工作。

## 定时模式

```text
/user-session-review 定时 [间隔秒数] [单次|严格]
```

当前 session 用 `run_workflow` 启动一个简单的 workflow：`workflowPath` 为 `agent://wf-coder`，`modelId` 为 `qwen3-coder-next`，`runLabel` 为 `session-review-timer`，`prompt` 取自 [定时 workflow prompt 模板](references/timer-workflow-prompt.md)，把其中的 `<间隔秒数>` 与 `<模式>` 替换为调用参数。`<间隔秒数>` 省略时为 3600（一小时），`<模式>` 省略时为 `单次`。

该 workflow 每隔 `<间隔秒数>` 向当前 session 发送一条 message，提醒按 `<模式>` 执行一次自查，消息中注明来源是 wf；当前 session 收到提醒后按对应模式执行。

某次收到 wf 的提醒时，若 session 已经进入稳定的实验阶段，当前 session 直接停下该 workflow，不询问用户，并在回复中告知用户已停下。

当前 session 记下返回的 workflow ID；停止时用 `update_workflow`（action `update_status`，省略 nodeId，status `aborted`）结束该 workflow。

## correct 模式

correct 模式用于纠正 agent 把某一句 prompt 机械、孤立地理解，而忽视了多个 prompt 乃至整个 session 中隐含的用户真实需求。

触发方式：用户 prompt 以半角 `?` 或全角 `？` 开头，或显式调用 `/user-session-review correct`。开头的问号是投诉信号，表示用户看出了逻辑漏洞或执行策略问题，认为 agent 没有严肃对待需求。

执行步骤：

1. 停下手头工作，按时间顺序重新整理最近的用户 prompt，必要时回溯到整个 session。
2. 梳理 prompt 之间的关联：后一句对前一句的修正、补充、收窄或推翻，以及贯穿多轮的目标与约束。
3. 得出用户真正的需求，对照已完成的回复与改动，定位偏离之处及原因。
4. 修正已有回复与改动，调整后续执行策略，再继续任务；回复中陈述发现的偏差与改正，不辩解。
