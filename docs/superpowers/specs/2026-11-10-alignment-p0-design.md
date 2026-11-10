# 音画契合度 P0 改造 — 设计

日期:2026-11-10
分支:`feat/code-only-and-blank-script`(延续)
上游输入:`需求_4.txt`(专项改造方案)+ 本次逐方案评估(P0 结论)

## 意图与动机

文档诊断的核心问题:画面与讲稿内容契合度不足。P0 三项全部踩在现有代码上,
每项对应一个**已实证的缺陷**:

1. **Critic 默认关** → GUI 管线默认零画面校验(jobs.py:33 `feedback` 默认 False)
2. **语义抽帧按"时长等分中点"估行位置** → 行错位时抽到别行的帧 → 误判 → 无效重写
   (agent.py `semantic_frame_times`);**>5 行只抽查 5 行**(`semantic_sample_indices`)
3. **代码结构审计缺位** → LLM 漏画行、或时长写死字面量(retime E2E 偶发根因)要到
   渲染后甚至人工才发现
4. **手写讲稿绕过可画性约束** → 讲稿工作台的稿(空白新建/人工编辑)没有
   gen_script prompt 的"每行=可视事件"约束,源头就是抽象句

## P0-1: Critic 升级(默认开 + 精确窗抽帧 + 行级全覆盖)

- **默认开**:GUI 任务页 Critic 勾选框默认 true;后端 `jobs.py` pipeline 的
  `body.get("feedback", True)`。CLI 不变(run_script.sh 本就 `--use_feedback`)。
- **精确窗抽帧**:`_semantic_feedback` 不再用等分中点。行 i 的抽帧时刻 =
  该节 `section_timelines[id]["line_frames"]` 的真实帧窗中点(时间 = 累计帧/15fps);
  无帧预算(回退模式)时保留等分兜底。数据现成,零新计算。
- **行级全覆盖**:取消">5 行采样",改为**全部行分批检查**,每批 ≤5 行
  (glm 图上限)多次 `request_vlm_images`,逐批用现有结构化比对 prompt
  (带行号),判定与重写建议合并。`semantic_sample_indices` 保留
  (check_section_timing 冻结检测仍用)。

## P0-2: 渲染前确定性代码审计(纯函数,零 LLM)

新增 `audit_section_code(engine, code, lecture_lines) -> list[str]`(agent.py 模块级纯函数),
在 `generate_section_code` 常量守卫之后调用,违规 → 本次生成作废重试(与常量守卫同待遇):

- **审计 A(标记完整性,仅 manim/blender)**:代码中 `# === ... Lecture Line N ===`
  标记块数 == 讲稿行数。缺块 = LLM 漏画行,渲染前拦截。remotion 无标记契约,跳过。
- **审计 B(常量被使用)**:`LINE_FRAMES` 在代码中出现次数 ≤1(仅有声明、无引用)
  → 时长大概率写死字面量(实证过的失败模式),作废重试。三引擎适用
  (正常代码 manim 有 `sum(LINE_FRAMES[:i])` 表达式、remotion 有
  `useTeach(LINE_FRAMES)`,出现 ≥2 次)。

## P0-3: 讲稿可画性体检(按需触发,单次 LLM)

- 讲稿工作台详情头部加「🎨 可画性体检」按钮 → `POST /api/scripts/{name}/paintability`
  → 后端(FastAPI 同步端点,线程池执行)调一次 DeepSeek:全稿逐行判定
  "是否为可画出的视觉事件(主体+动作)",返回 `[{idx, line, ok, issue, suggestion}]`。
- 前端行内展示:不通过的行标 💡 建议文案(软提示,不阻塞保存)。
- **按需触发**而非保存时自动(不增加每笔保存的 LLM 成本;约束 8:能确定性的
  都不交给 LLM,此判断无确定性替代)。
- prompt 缓存在 routers(scripts.py)或新文件;复用 `gpt_request.request_claude_token`。

## 非目标(P0 明确不做)

- 多帧动作检查、三级检查深化、盲描述双向验证(P1)
- 结构化 storyboard / 语义模型 / 子事件(P1)
- 块级重生成、工作台帧预览(P1)
- 九维语义层、事件≠行、DSL/状态机(P2)

## 不变式

- 讲稿技术含义零改动(约束 10):体检只提示,不改稿
- postprocess/TTS/时间轴导出流程零改动
- CLI 行为不变(除 _semantic_feedback 内部抽帧/分批逻辑)
- 深度复用:分批沿用现有结构化比对与解析;审计沿用常量守卫的重试通道

## 验收

- 单测(TDD):
  - `audit_section_code`:标记缺块/齐全、LINE_FRAMES 仅声明/被引用、remotion 跳过 A
  - 抽帧时刻:有 line_frames 用真实窗中点;无则等分兜底
  - 分批:6 行 → 2 批(5+1),判定合并;≤5 行单批
  - paintability 端点:mock LLM 返回结构化判定;非法讲稿 422
- GUI 回归:jobs 测试更新(feedback 默认 True)
- 浏览器:任务页勾选默认开;讲稿工作台体检按钮 → 行内 💡 提示
- E2E:`test_semantic_critic.py`/`test_av_sync_e2e.py` 回归(已知 retime 偶发按台账裁决)

## 留给实现者(我的判断)

- paintability prompt 文案(判定标准复用 gen_script BATCH_PROMPT 第 4 条的表述)
- 分批请求的批内行号标注格式
- 审计 A 的标记正则与联动用的同一套(复用 manual-page 解析式的 python 版)
