# 手工代码直渲(--code_only)+ GUI 空白新建讲稿 — 设计

日期:2026-11-09
分支:`feat/code-only-and-blank-script`(基于 `with_remotion`)

## 意图与动机

会写动画代码的用户(Manim/Blender/Remotion)已有手工代码,希望跳过管线中两级 LLM 转换
(讲稿→storyboard→动画代码),直接复用下游基建:渲染循环、合并、TTS 配音、SRT 字幕、
烧录。同时 GUI 讲稿工作台目前只有"LLM 生成初稿"一条新建路径,缺少空白手工新建——
这正是手工路线的第一步(讲稿供 TTS/字幕)。

**两段拆分(已与用户确认):**

1. `--code_only` 只负责**渲染 + 合并出无声片**;讲稿缺失不挡路。
2. 配音字幕走**现有独立步骤** `postprocess_voice.py`(讲稿就绪后单独跑)。

这样"有讲稿"和"只有代码"两种使用时机都自然覆盖。

## 需求

### Part 1: `--code_only`(src/agent.py)

**入口**:第三个早退分支,与 `--retime_section` / `--regen_section` 同形状
(agent.py:1518-1575 先例),插在 regen 分支之后、全流程之前。

**守卫:**
- 必须给 `--case_dir`(存在性校验同 regen)。
- 与 `--script_file` / `--regen_section` / `--retime_section` 组合 → `SystemExit` 报错
  (关键:`--script_file` 会在脚本模式里删光手工 `section_*.py`,绝不能共存)。
- venv PATH 补齐、`TeachingVideoAgent` 构造 + `output_dir` 指向 case_dir、stray-dir
  清理:照抄 regen 分支(agent.py:1554-1569)。

**storyboard 处理(已确认的优先级):**
- case 目录已有 `storyboard.json` → 直接用;sections 数组顺序 = 成片顺序。
- 没有 → 扫描 case 目录 `section_*.py`(manim/blender)或 `section_*.tsx`(remotion),
  **按文件名合成最小 storyboard**:`{"sections": [{"id", "title", "lecture_lines": []}]}`
  (title=id),按数字后缀排序(section_2 < section_10),落盘 `storyboard.json`。
  仅在文件不存在时写,绝不覆盖已有文件。
- `lecture_lines` 留空不挡路:postprocess 行文本优先级是 `--script` >
  `narration_script.json` > lecture_lines,配音时讲稿从 GUI 讲稿库经 `--script` 传入。

**每节渲染(照 `retime_section` agent.py:1185-1198 的形状,不改 LINE_FRAMES):**
- `section_code_file(engine, ...)` 定位代码;缺失 → fail-fast 报错列出该节与已有文件。
- **mtime 增量跳过(先于 `clear_stale_output` 判断,否则旧 mp4 已被删)**:该节 mp4 已存在
  (按视频 discovery pattern 定位)且 mp4 mtime > 代码文件 mtime(remotion 额外比对共享
  骨架 `src/remotion/src/skeleton.tsx` 的 mtime)→ 跳过渲染,直接复用视频。
- **引擎变化强制全渲**:case 下落盘 `.code_only_engine` 标记(内容=engine);标记缺失或与
  本次 `--engine` 不符 → 所有节忽略增量、全量重渲,完成后更新标记。
- `--force_code_render` 参数可手动强制全量重渲(清脏缓存兜底)。
- `clear_stale_output` → (remotion: `stage_remotion_entry`)→ `render_section_cmd` →
  `subprocess.run(timeout=600)`。
- 视频定位照 retime 的两个 pattern(`media/videos/<stem>/480p15/<Scene>.mp4` 等)。
- 失败 → `RuntimeError` 携 stderr 尾部(≈600 字符),**fail-fast 整体退出**:
  不接 LLM 修复(scope_refine 不用),不跳过节(部分无声片会掩盖问题)。
  用户改完代码重跑,增量跳过保证只重渲改过的节。
- 成功 → 记入 `section_videos`。
- LINE_FRAMES 常量 **best-effort 解析**(只读正则取 `LINE_FRAMES = [...]` 字面量):
  解析到、且 lecture_lines 非空、且 `len(LINE_FRAMES) == len(lecture_lines)` →
  `merge_scene` 入册 `timeline.json`(manual=True,不写 override)——
  `validate_timeline` 拒绝空 lines 和行数不一致,条件不满足时跳过入册并打印提示,
  不影响渲染。
  注意:不复用 `code_has_line_frames_constant`(那是生成契约校验),新写只读 parse。

**合并:**
- **不复用** `merge_videos()`(其内部 `sorted()` 字典序在 section_10+ 乱序,且我们
  要求 storyboard 序;不改它——全流程继续用,零回归)。
- code_only 按 storyboard 顺序写 concat list → `ffmpeg -f concat -c copy` →
  `case/<safe_name>_silent.mp4`;`safe_name` 用 `topic_to_safe_name(topic)`,
  topic 取 `outline.json["topic"]`(若有)否则 `case_dir.name`。
  `_silent` 后缀避免与 postprocess 成片(`<topic>_voiced_subbed.mp4`)冲突。

**新增内容集中在**:一个 `code_only_run()` agent 方法 + `__main__` 一个早退分支 +
一个 LINE_FRAMES 只读 parse helper。全流程代码(agent.py:1577 以后)零改动。

### Part 2: GUI 空白新建讲稿(gui/static/components/script-editor.js)

- "新建讲稿"卡片内,「生成初稿」旁加「空白新建」按钮。
- 复用表单的 `draft.name`(必填,校验同 generate);topic 可选,缺省用 name。
- 前端构造最小对象:
  `{topic, target_audience: <编辑器默认>, sections: [{id: "section_1", title: "第 1 节",
  lines: ["(写下第一句口播)"]}]}`
  — 占位行必须非空:`scripts_store._validate` 要求 lines 每行非空白字符串(scripts_store.py:27),
  空行 PUT 会 422。
- `PUT /api/scripts/{name}` → 成功后刷新列表 + `open(name)` 进入编辑。
- **零后端改动**(PUT 本就是创建或覆盖语义)。

## 非目标(明确不做)

- GUI 内"手工代码渲染"入口(--code_only 的 GUI 封装留后续)。
- code_only 的 LLM 修复 / 失败跳节续渲。
- 改 `merge_videos()` 既有排序(那是全流程的行为,不在本需求内)。
- 改 postprocess_voice.py(零触碰)。
- 讲稿导入(拷贝 JSON 进 `src/scripts/` 已可用)。

## 不变式(红线)

1. 分支只加在 `__main__` 编排层;`generate_outline` / `generate_storyboard` /
   `generate_section_code` / `debug_and_fix_code` / `merge_videos` 一行不改。
2. `postprocess_voice.py` 零改动。
3. 现有 GUI 行为零改动(新按钮纯增量)。
4. 现有调用(`run_script.sh`、GUI jobs、CLI)不传新 flag,解析与行为逐位不变。

## 验收

- **E2E(代码+手工 storyboard)**:手工 case(minimal storyboard + 模板 section 代码)→
  `--code_only` → 无声片存在、时长≈各节和;timeline.json 含该节(代码带 LINE_FRAMES 时)。
- **E2E(无 storyboard)**:case 只有 `section_1.py` + `section_2.py` → 自动合成
  storyboard.json(2 节、数字序)→ 渲染合并成功。
- **失败路径**:代码语法错 → 报错含 stderr 尾部、退出码 2、无部分成片。
- **增量**:首跑全渲 → touch 改一节代码 → 重跑只重渲该节(其余节 mp4 mtime 不变、
  合并产物含全部节);切换 `--engine` 重跑 → 全量重渲(标记文件被更新)。
- **互斥守卫**:`--code_only --script_file x.json` → 立即报错退出。
- **GUI**:空白新建 → 列表出现 → 编辑器可编辑 → 自动保存后 reload 校验通过。
- **回归**:现有 gui tests 与 e2e 全绿(不带新 flag);全管线跑 `--max_concepts 1` 冒烟。

## 留给实现者的细节(我的判断,可调)

- LINE_FRAMES parse 正则的具体宽容度(允许空格/尾逗号即可,不追求解析表达式)。
- 按钮文案「空白新建」、占位行文案「(写下第一句口播)」。
- code_only 日志前缀统一用 `🎬 [code_only]`,便于 progress.py 识别(本期不接 GUI,
  但日志格式先留钩子)。
