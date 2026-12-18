---
inclusion: always
---

# git 与远程安全

## 执行 git 前明确目标仓库  {#identify-repo}

执行任何 git 命令前必须明确目标仓库。用户指令中没有明确说明是哪个仓库时，先询问，不得静默执行。涉及的仓库见 `50-project-facts.md` 的仓库关系。

## 影响远程的操作需明确确认  {#confirm-remote-ops}

所有对远程产生外部影响的操作——`git push`、`gh` 发评论/issue/PR、合并 PR、删除远程分支等——一律需用户明确指示后才执行，禁止自动或顺手执行。携带内容的远程操作（评论、PR 描述、issue 正文等），执行前必须先将完整内容展示给用户确认，不得在未经内容确认的情况下直接发送。

## push 前核对项目特有改动  {#pre-push-checks}

`[review]` `git push` 前逐项核对本次改动是否触及以下范围，触及则先与用户确认或处理，未处理的项在每次 push 前都要再问：
- 公开接口变更（函数签名、参数名、返回值结构、事件格式等）：主动提醒用户检查并更新对应的测试用例，不得默认测试会自动跟进。
- 实验产物结构变更（输出目录结构、文件名、文件含义变化）：与 `app2/README.md` 的输出结构描述比对，询问用户是否立即更新 README。

## 合并用 merge 不用 rebase  {#merge-not-rebase}

合并不同分支时必须使用 `git merge`，禁止使用 `git rebase`。rebase 改写提交历史，在多人协作分支上会造成混乱。

## 切换分支前先 fetch  {#fetch-before-checkout}

切换分支前必须先执行 `git fetch origin`，确保本地看到的远程分支状态是最新的。

## gh stack 堆叠 PR  {#gh-stack}

`gh stack` 是 GitHub 官方 gh 扩展（本机已安装，版本以 `gh extension list` 为准，命令以 `gh stack --help` 为准）。堆叠是一串有序分支，每层基于下一层、最底层基于主干；每层一个独立 PR，base 指向下一层分支，reviewer 只看到本层 diff。堆叠中的 PR 各自 review、各自保留提交记录，不会合成一个 PR。

### 使用方法

- 本地操作（不影响远程）：`init` 建堆叠，`add` 在顶层之上加一层，`view` 查看，`up/down/top/bottom/switch` 在层间导航。
- 远程操作：`submit` 为每层创建 PR 并关联成 Stack，`push` 原子推送所有活动分支，`sync` 同步远程，`merge` 原子合并到所选 PR 为止（任一层失败则全部不合并，分支保护照常生效，merge queue 下按队列分批落地），`unstack` 解除堆叠。
- `rebase` 和 `sync` 会自顶向下级联 rebase，`push` 与 `submit` 用 `--force-with-lease` 推送；它们与 `#merge-not-rebase` 冲突，使用前须用户明确同意。
- 所有远程操作遵守 `#identify-repo` 与 `#confirm-remote-ops`：先确认目标仓库，`submit` 创建的每个 PR 标题与正文先展示给用户。

### 适用场景

- 一项改动存在明确的依赖顺序，后一层需要前一层尚未合并的代码。
- 单个 PR 过大，拆成多层后每层可独立 review。

不满足以上两点的改动（各部分互相独立）直接开独立 PR。
