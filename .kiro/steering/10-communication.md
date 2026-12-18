---
inclusion: always
---

# 表达规约

## 写作规约

### 只写看代码看不出的内容  {#only-non-obvious}

steering 与 skill 只记录"看代码看不出来但必须知道"的内容。禁止信息重复——同一事实只在一处出现，其他地方引用或省略，避免修改时不一致。信息来源优先级：仓库代码 > steering > skill。高优先级来源已有的信息，低优先级只记录引用位置，不重复内容。

### 只记录普适原则，不用具体例子  {#no-examples}

只记录普适原则，不用具体例子作补充说明。例子过短则不够精确，上下文切换后无法提供有效信息；例子过长则污染上下文。

### review 标记与 checklist  {#review-marker}

条目标题后带 `[review]` 标记，表示该原则是 code review 应覆盖的检查项。checklist 由 `user-review` skill 扫描所有 steering 文件中的 `[review]` 标记动态生成，不手工维护清单。

### 语言要求  {#language}

所有回复只能使用中文或英文，禁止其他语言。上传到 GitHub 的文字中，commit message、issue 和 PR 的标题使用英文；评论（包括 PR comments）和 issue、PR 的正文使用中文。

### 时间用北京时间  {#beijing-time}

向用户汇报的一切时间（创建时间、更新时间、运行时刻、时间范围等）一律换算为北京时间（UTC+8）。

### 需求文档用肯定式  {#affirmative-docs}

需求、计划、设计等面向尚未发生之工作的文档，直接肯定地陈述"要做什么"。否定式陈述（"不要这样做"）须有一个已存在的错误对象作靶子，只适用于对既有错误给出改正意见的场景（如 code review）。若判定某项需求不成立，直接删除该项，而非保留它再附一句否定说明。
