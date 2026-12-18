# summary 的 HTML 汇报

`summary` 在中文汇报之后，为同一批 work 生成一份自包含的 HTML，供用户在另一台机器上查看。输出位置、自包含要求、`Page` 生成方式、页面布局、数据展示形式、图表版式、取数与交付规则见 `user-html-report` skill 的 `SKILL.md`，本文件只写 work 与笔记各自的差异。

## 文件名与下载

- 文件名 `work-summary-<生成时刻北京时间 YYYYMMDD-HHMM>.html`，位于 `/home/peiran/data/test/htmls/`。
- 下载命令的 `<下载子目录>` 取 `work_summary`。

## 每个 work 一节

节内按下列顺序，没有对应内容的小节省略：

1. 标题与元信息：`work_id`、`area`、`lifecycle`、`updated_at_beijing`、关联的 issue 与 PR（写成超链接）。
2. 需求：`user_requirement` 全文。
3. 背景与结论：据 `progress` 写出事实、决定、否决项及其理由；`progress` 中被后文取代的说法，只写取代后的版本。结论放进结论卡片（`conclusion()`），位于该节所有解释之前。
4. 数据与用例：按 `user-html-report` 的展示形式。
5. PR 与评审状态：PR、分支、评审结论、CI 结果。
6. 风险与待办。

`progress` 是 work 的唯一事实来源；HTML 里的每个数字、结论都出自 `progress` 或 `progress` 指向的数据位置，不补写 `progress` 里没有的内容。

## 笔记的 HTML 汇报

`summary --type note` 的 HTML 沿用上文与 `user-html-report` 的规则，差异如下：

- 文件名 `note-summary-<生成时刻北京时间 YYYYMMDD-HHMM>.html`，下载命令的 `<下载子目录>` 取 `note_summary`。
- 每个笔记一节：标题写 `topic`，元信息写 `work_id`、`area`（开放或已归档）、`updated_at_beijing`、`merged_from`；正文取自 `content`，按小节原样呈现，笔记里的链接写成超链接。
- 一节是一个笔记，`h2()` 的 `status` 取 open 或 archived，二级条目是笔记正文的各小节标题。
- 笔记里出现的统计量与分布按 `user-html-report` 的展示形式绘图，数字只取自 `content`，`content` 没有的内容不补写。
- `works` 为空时不生成。
