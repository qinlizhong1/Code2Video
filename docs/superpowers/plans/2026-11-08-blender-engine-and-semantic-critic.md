# 第二阶段实施计划:Blender 双引擎 + Critic 语义一致性

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `--engine blender` 平行渲染引擎 + Critic 语义一致性闭环(两引擎共用),以双引擎通过率实测收口。

**Architecture:** 渲染环以最小分支接入 agent.py 现有循环;Blender 骨架封装语义原语让 LLM 只组合不裸写;语义检查复用 MLLM 反馈轮次(轮 1 语义、轮 2 排版)。

**Tech Stack:** Blender 5.2 LTS(`blender -b -P`)、现有 DeepSeek/glm-4v-flash 通道、pytest(blender 侧测试=子进程渲染冒烟断言)。

**Spec:** `docs/superpowers/specs/2026-11-08-blender-engine-and-semantic-critic-design.md`

## Global Constraints

- 一切生成动作仍走子进程;Blender 脚本经 `blender -b -P` 执行,不 import 进 venv
- Blender 输出路径必须对齐 `postprocess_voice.find_section_video` 的查找约定
- 5.x 坑清单(media_type 前置 / BLENDER_EEVEE 标识 / 文本朝向)必须写进骨架与 prompt 注释
- 测试:`cd gui && ../.venv/bin/python -m pytest tests/ -v` 全绿是每个任务的收口条件

## Review Focus

1. **bpy 脚本挂了但 mp4 已存在**(旧产物冒充新渲染):渲染前必须删旧输出 — Task 3 测试
2. **语义反馈死循环**(始终不匹配):语义轮最多驱动 1 次重写,复用 max_mllm_fix_bugs_tries — Task 5 测试
3. **讲稿行与帧时间段错位**(拿轮次全局帧查语义):语义检查必须按行时间段抽帧 — Task 5 测试
4. **blender 不存在时的报错体验**:引擎分支启动前探测 CLI,给出安装提示而非 traceback — Task 3 测试
5. **manim 路径回归**:引擎分支不得改变 manim 默认行为 — Task 3/6 回归

---

### Task 1: Blender 骨架与语义原语库(blender_base)

**Files:**
- Create: `src/blender_base.py`(骨架模板字符串,供 prompt 注入,等价 Manim base_class)、`src/blender_base_runtime.py`(骨架运行时:POC 进化为可 import 的原语库,blender 自带解释器加载)
- Test: `gui/tests/test_blender_base.py`

**Interfaces:**
- Produces: `blender_base` = 完整骨架源码字符串(stage3_blender prompt 注入用);运行时函数:`setup_teaching_scene(title, lines) -> SceneCtx`、`ctx.grid(col,row)`、`ctx.arrow(from,to,color)`、`ctx.axes_2d()`、`ctx.label(text, pos)`、`ctx.highlight_line(i)`、`ctx.animate_move(obj,to,f0,f1)`、`ctx.animate_scale(obj,f0,f1,s0,s1)`、`ctx.finish(out_path)`(设帧率/分辨率/EEVEE/输出并渲染)
- 测试方式:pytest 用例生成一个调用全部原语的示例脚本,`subprocess` 跑 `blender -b -P` 渲 2 帧 PNG,断言退出码 0 且文件存在(bpy 无法进 venv,渲染冒烟即测试)

- [ ] **Step 1: 失败测试** — `test_blender_base_renders_all_primitives`:拼装示例脚本(箭头 A→B、坐标轴、标签、第 2 行高亮、一次移动)写到 tmp,跑 blender,断言 2 帧 PNG 生成
- [ ] **Step 2: RED 确认** — 文件不存在报错
- [ ] **Step 3: 实现** — 从 `blender_poc.py` 提炼;文本朝向/引擎兜底/media_type 三坑保留
- [ ] **Step 4: GREEN + 全量回归**
- [ ] **Step 5: Commit** `feat(blender): teaching skeleton with semantic primitives`

### Task 2: stage3 Blender prompt

**Files:**
- Create: `src/prompts/stage3_blender.py`、`src/prompts/__init__.py` 导出
- Test: `gui/tests/test_stage3_blender_prompt.py`

**Interfaces:**
- Produces: `get_prompt3_code_blender(regenerate_note, section, base_src: str) -> str`;内容约束:只许调用骨架原语(列出全部签名)、每行动画首行必须 `highlight_line(i)`、禁用未在坑清单里的裸 bpy API、输出单文件完整脚本、5.x 三坑注释
- Consumes: Task 1 `blender_base` 字符串

- [ ] **Step 1: 失败测试** — prompt 含全部原语名、含 `highlight_line`、含 section 数据、含 regenerate_note
- [ ] **Step 2~4: RED→实现→GREEN**
- [ ] **Step 5: 手动冒烟** — 用一个 3 行假 section 真调 DeepSeek 生成一份 bpy 脚本,`blender -b -P` 渲染通过(人工检查产物,不进 CI)
- [ ] **Step 6: Commit** `feat(blender): codegen prompt constrained to skeleton primitives`

### Task 3: agent.py 引擎分支 + bpy 错误映射

**Files:**
- Modify: `src/agent.py`(渲染命令分支、旧输出清理、CLI 探测)、`src/scope_refine.py`(bpy 错误建议表)
- Test: `gui/tests/test_engine_branch.py`

**Interfaces:**
- Produces: `RunConfig.engine: str = "manim"`;`agent.py --engine blender` 透传(stage3 prompt 选择、渲染命令 `blender -b -P <case_dir>/section_N.py`);渲染前删 `section_N.mp4` 旧产物;blender CLI 缺失 → 打印「brew install --cask blender」并 exit 2
- 渲染命令封装 `render_section_cmd(engine, code_file) -> list[str]`,可单测

- [ ] **Step 1: 失败测试** — cmd 组装两引擎各一;`test_stale_output_deleted`(monkeypatch subprocess,断言渲染前 unlink 被调);`test_blender_missing_friendly_error`
- [ ] **Step 2~4: RED→实现→GREEN + manim 回归(全量 pytest)**
- [ ] **Step 5: Commit** `feat(blender): engine branch in agent render loop`

### Task 4: 骨架接入 stage3 真实路径(接线)

**Files:**
- Modify: `src/agent.py`(generate_section_code 按 engine 选 prompt 与 base_src)

**Interfaces:** 无新接口,接线 + 端到端单节真跑

- [ ] **Step 1: 真跑** — 用 smoke 讲稿第一节,`agent.py --engine blender --regen_section section_1 --case_dir <smoke case>`(真实 LLM 一次),产物进 case 目录结构
- [ ] **Step 2: postprocess 兼容验证** — 对该 case 跑 `postprocess_voice.py`,find_section_video 命中 blender 输出
- [ ] **Step 3: Commit** `feat(blender): end-to-end single section`

### Task 5: Critic 语义一致性(两引擎)

**Files:**
- Create: `src/prompts/stage4_semantic.py`
- Modify: `src/agent.py`(MLLM 反馈循环:轮 1 语义/轮 2 排版;语义不符走 optimize_with_feedback)
- Test: `gui/tests/test_semantic_critic.py`

**Interfaces:**
- Produces: `get_prompt4_semantic(line_text: str) -> str`(输入该行文本+按行时间段的 2 帧截图,输出 JSON `{match: bool, issue: str}`);agent 侧 `get_mllm_feedback(round_number=1)` 走语义、`round 2` 走现有 layout prompt;语义驱动重写计入 `max_mllm_fix_bugs_tries`(≤1 次重写/节)
- 行时间段来源:该节 video 时长 ÷ 行数均分(与 postprocess 时间轴模型一致)

- [ ] **Step 1: 失败测试** — prompt 含讲稿行文本;`test_semantic_mismatch_triggers_rewrite`(monkeypatch VLM 返回 match=false,断言 optimize_with_feedback 收到含讲稿原文的建议);`test_semantic_max_one_rewrite`;`test_frames_sliced_per_line`(抽帧时间戳 = 行索引区间)
- [ ] **Step 2~4: RED→实现→GREEN**
- [ ] **Step 5: 真跑** — 对一个 Manim case 开 --use_feedback 跑 regen,观察语义轮日志输出
- [ ] **Step 6: Commit** `feat(critic): semantic consistency round for both engines`

### Task 6: GUI 与脚本入口

**Files:**
- Modify: `gui/routers/jobs.py`(pipeline body 加 engine)、`gui/static/components/jobs-page.js`(下拉)、`src/run_script.sh`(`$3` 可选 engine)

**Interfaces:** `POST /api/jobs/pipeline {engine?: "manim"|"blender"}`;默认 manim

- [ ] **Step 1: 失败测试** — cmd 含 `--engine blender`;缺省不含
- [ ] **Step 2~4: RED→实现→GREEN**
- [ ] **Step 5: Commit** `feat(gui): engine selector`

### Task 7: 双引擎通过率实测(关卡)

**Files:** 无代码,产出 `docs/superpowers/engine-benchmark-<date>.md`

- [ ] **Step 1** — 同一 5 节讲稿(新建),分别 `--engine manim` / `--engine blender` 全流程跑(含语义 Critic)
- [ ] **Step 2** — 统计:一次通过节数、平均调试次数、token、墙钟、(语义 Critic 命中/误报各几次)
- [ ] **Step 3** — 报告 + gate 判定:blender 5 次调试内 ≥70% 节通过 → 默认引擎保持 manim、blender 转正为可选;未达标 → 记录 top-3 失败模式,列 prompt 迭代项,blender 标记 experimental
- [ ] **Step 4: Commit** `docs: engine benchmark report`

### Task 8: 收尾

- [ ] 全量 pytest + README-GUI 增补双引擎说明 + CLAUDE.md 增补 Blender 段
- [ ] Commit + 终审(自审,沿 GUI 阶段流程)
