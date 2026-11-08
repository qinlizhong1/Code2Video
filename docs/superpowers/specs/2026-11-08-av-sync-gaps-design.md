# 音画同步缺口补齐设计(需求.txt 落地)

日期:2026-11-08
状态:待用户确认
来源:`需求.txt`(音画同步引擎改造开发 Prompt)+ 2026-11-08 缺口分析会话

## 背景与意图

`需求.txt` 提出以解说音频为时间基准、语义为视觉依据的完整音画同步生产系统。经与当前 fork 逐项核对,文档约三分之二能力已存在(讲稿先行、TTS 实测时长驱动的逐行帧预算——Blender/Remotion、字幕 <0.1s 同步、语义 Critic+对齐分、单节重生成、三引擎、LLM Adapter、中断恢复)。

本 spec 只覆盖**四个真实缺口**,不重建已有能力:

1. **Manim 引擎未接入语音时间轴**——现状用 tpad 定格/apad 拉伸对齐音频,正是需求原则 10 禁止的「掩盖式同步」;Blender/Remotion 的帧预算路径已验证,接到 Manim 即可。
2. **统一时间轴未作为工件落盘**——逐行帧表运行时计算后即丢弃,case 里没有可审核、可校验的时间轴文件。
3. **Critic 缺时间维度检查**——只查行中点帧语义,不查「动画是否准点启动」「成片时长是否匹配预算」。
4. **镜头运动原语缺失**——三引擎相机全部固定(Blender 仅渲染前 autofit),无法表达需求要求的「镜头跟随讲解重点」。

## 目标

- Manim 生成的动画代码以 TTS 实测时长为时间预算,每条讲稿行的动画落在自己的时间窗内;postprocess 的 tpad/apad 降级为小残差修正(不再是结构性拉伸)。
- 每个 case 落盘 `timeline.json`:引擎、fps、分辨率、逐 scene 逐行时间窗(帧+秒)、成片路径;带严格校验(窗连续、不越界、行数与帧数一致)。
- 渲染成功后做确定性时间检查:成片时长 vs 预算偏差、逐行冻结帧检测(行首与上一行中点画面完全相同=该行动画未启动);失败给一次重生成机会,再失败保留并记录进 `alignment.json`。
- 三引擎各增镜头原语(Manim `camera_focus`/`camera_reset`、Blender `ctx.camera_move`、Remotion `<Cam>` 变换组),遵循现有「受约束语义原语」模式,LLM 按需选用。

## 非目标(本轮明确不做)

| 项 | 理由 |
|---|---|
| Visual Event Engine 形式化 17 类事件体系 | 与现有「骨架原语+帧预算表」路线重复;刚性事件 JSON 是 LLM 高违规面。降级为未来渐进资产库 |
| 逐词时间戳 / Forced Alignment | 语义单元是行;edge-tts WordBoundary 与静音裁剪的偏移补偿成本高、收益边际小 |
| 时间轴可视化编辑器(需求 Phase 5) | 与现有 GUI(讲稿工作台+逐行审核+单节重生成)重叠,单独立项 ROI 低;timeline.json 为未来 GUI 展示留好数据面 |
| ASS/双语字幕、术语高亮 | ffmpeg 侧能力,与同步核心无关,后续按需 |
| BGM/音效 | 同上 |
| 1080p30 | 各引擎参数化即可,渲染时长×4,按需再开 |
| timeline.json 的 GUI 展示 | 数据先落盘,展示后置 |

## 反目标

- 不推翻三引擎骨架原语路线,不在管线代码(src/)引入 pydantic/GUI 依赖——校验用纯函数手写。
- 不移除 postprocess 的 tpad/apad(预算生效后它只修小残差,是安全网不是拐杖)。
- 不改讲稿行结构、highlight_line 契约、语义 Critic 流程(时间检查是新增确定性闸门,不进 VLM)。
- 不动 GUI 前端(本 spec 无前端改动,不需要版本戳)。

## 约束

- 环境:`.venv` Python 3.13;测试在 `gui/tests/`(沿用 sys.path 注入模式);慢测试 `@pytest.mark.slow`。
- Manim 渲染 `manim -ql` = 854×480@15fps,与 Blender/Remotion 帧率一致,`frame_budget` 默认 fps=15 直接可用。
- glm-4v-flash 限制(5 图/1024 截断/误判)照旧;时间检查全部确定性(cv2/ffprobe),不消耗 VLM 额度。
- TTS 预合成走共享行级缓存,Manim 接入不增加额外 TTS 费用(与 Blender/Remotion 同缓存)。
- **提交纪律**:当前工作树有未提交的纯净模式改动;每个任务提交只 `git add` 本任务文件清单内的路径,严禁 `git add -A`。

## 各缺口设计决策

### 1. Manim 帧预算

- `agent.py` 新增 `TeachingVideoAgent.section_timing(section) -> (line_frames|None, frame_end)`:TTS 预合成→`frame_budget`;**讲稿行数与 `section.lecture_lines` 不一致时回退 `(None, 150)` 并告警**(防编辑过讲稿后错位)。三引擎统一走此函数(删除现有 `if engine in ("blender","remotion")` 门)。
- `get_prompt3_code` 增参 `line_frames=None, frame_end=150`;注入秒+帧双单位时间窗表(`第 N 行:0.0-3.2s(帧 0-48)`),规则:每行动画严格落窗(run_time+self.wait 填充),全片总长 `frame_end/15` 秒。
- 生成成功后 `self.section_timelines[section.id] = {"lines", "line_frames", "frame_end", "fps"}`(回退时 `line_frames=None`)。
- postprocess 不动。

### 2. timeline.json

- 新模块 `src/timeline.py`(纯函数,stdlib only):
  - `scene_entry(scene_id, title, lines, line_frames, frame_end, video=None) -> dict`
  - `build_timeline(engine, fps, scenes) -> dict`(含 resolution "854x480")
  - `validate_timeline(t) -> list[str]`:引擎白名单;fps>0;scene_id 唯一;lines 非空且 `len(line_frames)==len(lines)`;每行帧数≥1;`sum(line_frames) ≤ frame_end`;窗口起点=前缀和、严格递增、末窗不越界。
  - `merge_scene(timeline_path, engine, fps, scene) -> None`:读(无则空)-按 scene_id 替换-校验-写;校验失败 `raise RuntimeError(violations)`。
- agent 挂钩:渲染成功注册视频处(`debug_and_fix_code` 找到 mp4 后)调 `merge_scene`;仅 `line_frames` 非空的 scene 入册(回退的跳过+告警)。regen 走同一代码路径自动覆盖该 scene。

### 3. 时间一致性检查

- `agent.py` 模块级 `check_section_timing(video_path, line_frames, fps=15) -> dict`:
  - 时长:`ffprobe` 实测 vs `frame_end/fps`,偏差 > `max(2.0s, 15%)` 判失败;
  - 冻结:对 `semantic_sample_indices` 采样的每行(缩至 160×90 灰度,均值绝对差 <1.5 判「无差异」):第 0 行比「本行行首帧 vs 本行 25% 处帧」;第 i>0 行比「上一行中点帧 vs 本行行首帧、本行 25% 处帧」,**两采样点均无差异**才判该行冻结;
  - 返回 `{"ok", "budget_s", "actual_s", "frozen": [...]}`。
- 集成:`render_section` 循环内 `debug_and_fix_code` 成功后执行;失败且未用过重试 → 视为本次失败 `continue`(重生成,全局最多 1 次,`timing_retried` 标记防烧 token);再失败接受并 `_write_timing(section_id, result)` 合入 `alignment.json`(新增 `timing` 键)。

### 4. 镜头原语(三引擎,遵循原语白名单模式)

- **Manim**:`TeachingScene` 改继承 `MovingCameraScene`;`setup_layout` 记 `self._frame_w0`;新增 `camera_focus(target, zoom=1.4, run_time=1.0)`(target 接受 mobject/网格串如 'C3'/np.array,`self.camera.frame.animate.move_to(...).set(width=w0/zoom)`)与 `camera_reset(run_time=1.0)`;stage3 prompt 增原语文档与「镜头跟随讲解重点」可选指引。
- **Blender**:`SceneCtx.camera_move(to, f0, f1, zoom=None)`(`to=(x,z)`,位置/ortho_scale 关键帧);置 `self._camera_authored=True`,`_autofit_camera` 检测到即跳过(互斥防覆盖);PRIMITIVES_DOC 增条目。
- **Remotion**:skeleton 导出 `<Cam t0 t1 x0 y0 z0 x1 y1 z1>` 变换组(内部 `useCurrentFrame`+`interpolate`,以画布中心为支点 translate+scale 包住子元素);API_DOC 增条目。
- 纯净/讲义栏两种模式都可用;不影响既有 autofit 默认行为(未用镜头原语时行为不变)。

## 留给实现者的判断

- Manim 镜头原语的缓动与 `run_time` 默认值;`camera_focus` 对小对象的取景余量。
- 冻结阈值 1.5 与采样容差属初始定标,慢测试/E2E 中若假阳/假阴可在 ±50% 内调整并注明。
- timeline.json 是否包含 `title` 字段拼写等细节字段顺序(校验规则不变)。

## 验收

沿用 `需求.txt` 第九节表格中与本 spec 相关的行,落到可执行断言:

1. Manim 真实重生成一节:prompt 含时间窗表;成片时长与预算偏差 ≤ max(2s, 15%);timeline.json 存在且 `validate_timeline` 通过。
2. 冻结帧检测对「整段静态视频」报 frozen、对「逐帧变化视频」不报(合成视频测试)。
3. 三引擎镜头原语:单元断言源码契约 + 各一个真实渲染慢测试(Manim/Blender/Remotion)。
4. 全量 pytest 回归绿;未裹挟纯净模式未提交改动。
