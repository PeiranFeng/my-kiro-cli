# 官方口径的最佳实践搜索

用户要求查"Snowflake 官方对某需求的最佳实践"，或调用 `/user-snowflake search <需求>` 时使用。本接口只联网搜索并整理，不执行 SQL，不写入仓库，也不写入 `verified-facts.md`（该文件只收本账号实测过的行为）。

## 步骤

1. 把用户需求写成一句问题，列出涉及的 Snowflake 功能与对象。
2. 用 `remote_web_search` 搜索：查询不超过 200 个字符，用英文功能名与关键词，并带 `site:docs.snowflake.com`。结果不足时，依次放宽到其他官方域（`www.snowflake.com` 下的官方 blog 与 engineering 文章、`quickstarts.snowflake.com`）。按结果的 `domain` 字段过滤，非官方域的内容不作依据。
3. 对要引用的页面用 `web_fetch` 读原文（`selective` 模式带关键词），不只用 snippet；记下页面标题、URL，以及页面上标注的更新日期或版本。
4. 每条陈述按来源性质标注：
   - 官方明确建议：文档用 recommend、best practice、guideline 之类措辞写出的做法。
   - 官方只描述行为：由行为推出的做法属于推断，标"推断"。
   - 搜索未覆盖：写明查过哪些关键词与页面，不用博客、论坛或第三方文章补。
5. 与本项目对照：读 `verified-facts.md` 与 `snowflake-guide.md` 的相关条目，指出一致、冲突与补充之处。官方说法涉及的功能在本账号的 edition、版本与权限下是否可用，未核实时照实标明。
6. 官方文档之间互相冲突，或没有明确说法时，如实说明。

## 回复

- 开头一句结论。
- 每条建议附官方链接与页面日期，改写而不逐字引用（单个来源连续引用不超过 30 个词），并注明"Content was rephrased for compliance with licensing restrictions"。
- 末尾标注"官方口径，未在本账号核实"；用户要求实测时，转 [sql/verify.md](../sql/verify.md) 或 [testing/naming.md](../testing/naming.md) 所列的个人 schema 流程。
