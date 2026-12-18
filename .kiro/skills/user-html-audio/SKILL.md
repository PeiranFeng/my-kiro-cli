---
name: user-html-audio
description: 【agent 内部使用，不由用户直接调用】自包含 HTML 的朗读模块：作者在元素上写 `data-say`，`synthesize()` 用 edge-tts 生成 mp3 缓存，`inject()` 把 mp3 以 base64 内嵌并加播放按钮与可拖动的音频设置面板（倍速、循环、循环停顿、提醒音）。生成英语等需要读音的 teach 课程或其它 HTML 时引用。
---

# user-html-audio

**面向 agent 内部使用**：用户不直接调用本 skill。调用方是需要读音的 HTML 的生成方（如 `user-mattpocock` 的 teach 输出）。

## 接口

调用方把本 skill 的 `scripts/` 目录放进 `sys.path`，`import html_audio`。

- `collect(doc)`：返回文档里要朗读的 `Item(text, voice)`，去重并保持文档顺序。
- `synthesize(items, cache_dir)`：用 `uvx edge-tts` 为缓存里缺失的条目生成 mp3，返回新生成的条数；需要联网，失败抛 `RuntimeError`，缓存里不留残文件。
- `inject(doc, cache_dir)`：纯函数，返回注入后的 HTML；有 `data-say` 而缓存里没有对应 mp3 时抛 `FileNotFoundError`；文档已注入、没有 `data-say`、缺 `</head>` 或 `</body>`、顺序颠倒时抛 `ValueError`。
- 调用顺序：`synthesize(collect(doc), cache_dir)`，再 `inject(doc, cache_dir)`；与画笔共用时先 `html_audio.inject`，再 `html_pen.inject`。
- `cache_dir` 由调用方传入；teach 课程用 `~/data/my-kiro-cli/mattpocock/teach/<主题>/audio-cache/`。缓存文件名取"音色加文字"的哈希，倍速不进键。

## 使用方法

1. 标记：生成 HTML 的一方给每个需要读音的元素写 `data-say`；本模块只处理被标记的元素，不判断哪些文字该有读音。标记的原则：
   - 学习者需要听到的英文文本都标，中文说明与界面文字不标。
   - 一个元素对应一段可单独重播的朗读内容，长文按句或按段拆成多个元素，元素内不混入中文。
   - 音频不得在学习者作答之前泄露答案。
   - 对话类内容按说话人分配 `data-voice`，同一说话人始终用同一个音色。
2. 生成与注入：在写好的 HTML 文本 `doc` 上依次执行：

   ```python
   import sys
   sys.path.insert(0, '/home/peiran/data/my-kiro-cli/.kiro/skills/user-html-audio/scripts')
   sys.path.insert(0, '/home/peiran/data/my-kiro-cli/.kiro/skills/user-html-pen/scripts')
   import html_audio, html_pen

   html_audio.synthesize(html_audio.collect(doc), cache_dir)
   doc = html_pen.inject(html_audio.inject(doc, cache_dir))
   ```

   不需要画笔时省略 `html_pen.inject`。注入后的 `doc` 写回 HTML 文件，已注入的文档不能再次注入，修改内容时从未注入的源文本重新开始。
3. 重复运行：缓存命中的条目不联网，只有新增或改过文字的条目才重新合成；缓存目录可以整体删除，下次会重新生成。
4. 出错时的原因：

   | 报错 | 原因 |
   |---|---|
   | `ValueError: data-voice must be one of` | `data-voice` 不是 `female` 或 `male` |
   | `ValueError: data-say elements cannot be nested` | 一个 `data-say` 元素里含另一个 |
   | `ValueError: a data-say element has no text to speak` | 元素没有文字且属性值为空 |
   | `ValueError: doc has no data-say element` | 文档里没有任何标记 |
   | `ValueError: audio is already injected` | 对已注入的文档再次注入 |
   | `FileNotFoundError: no cached audio for ...` | 没先运行 `synthesize`，或 `cache_dir` 与合成时不同 |
   | `RuntimeError: edge-tts failed for ...` | 联网合成失败，错误信息附在后面；`edge-tts` 失效时见下文换服务 |

5. 注入后的验收：用 `html_audio.collect(doc)` 的条数对照 `<span class="ha"` 的个数；音色与 0.25 倍速的实际效果须在 Edge 上手动听（见约束）。
6. 换合成服务：`edge-tts` 失效时只改 `synthesize` 里生成单个 mp3 的那一段，`collect`、`inject`、缓存键与页面保持不变；新服务的密钥写进 `.kiro/local-context.sh`，不写进本 skill。

## 标记约定

- 作者在任意元素上写 `data-say`，元素里的文字（去标签、空白折叠）就是朗读内容；属性值非空时用属性值，用于缩写、符号等需要读成别的文字的场合。
- `data-voice="female|male"` 指定音色，缺省为 `female`；其它取值抛 `ValueError`。`female` 是 `en-US-AvaNeural`，`male` 是 `en-US-AndrewNeural`。
- `data-say` 元素不能嵌套，也不能没有文字。
- 注入后每个 `data-say` 元素后面紧跟一个 `<span class="ha">`，内含 ▶/⏸ 按钮与带 base64 mp3 的 `<audio>`；原元素的文字与结构不变。

## 面板

页面右下角有一个圆形 ♪ 悬浮按钮（在画笔按钮上方），点击展开可拖动的设置面板，设置记入 `localStorage`（键 `html-audio-settings`）：

- 倍速 0.25、0.5、0.75、1、1.25，默认 1，由 `playbackRate` 实现，不另存慢速 mp3。
- 模式开关（左右拨动）：关为单次，开为循环；开时才显示"停顿"（0 到 10 秒，步长 0.5，默认 1.5）与"提醒音"（无、滴、嘟嘟，默认滴）。
- 循环的行为：一段播完后先停顿，再响提醒音，然后重播，直到再点 ⏸；停顿期间点 ⏸ 也能停。同一时刻只播一段。
- 提醒音由浏览器的 Web Audio 合成，不占 mp3 体积；切换提醒音时立即试听一次。

## 约束

- 整个音频界面（`#ha-root` 与每个 `.ha`）带 `data-pen-skip`，不进入画笔的文本节点序号。
- `audio.js` 内不得出现 `<script`、`</script`、`http:`、`https:`、`fetch(`、`import(`、`XMLHttpRequest`、`WebSocket`、`sendBeacon`，测试拒绝。
- mp3 内嵌后一节约 40 句的课约 1 MB；缓存留在服务器，不随 `sync_htmls.ps1` 下载，本地只拿到内嵌 mp3 的 HTML。
- 源文件在 `scripts/audio/` 的 `audio.css`、`audio.js`，测试在 `tests/test_html_audio.py`，运行 `python3 -m pytest tests`。
- 本机没有 `node`；脚本行为可用 playwright 的无头 Chromium 临时验证（`uv run --with playwright`，不纳入仓库），最终仍须在 Edge 上手动验证，尤其是 0.25 倍速是否出声、音质如何，以及音色好坏。
- 第一版不含"选中任意文字就朗读"的兜底，也不对接 `user-html-report` 的 `Page`。
