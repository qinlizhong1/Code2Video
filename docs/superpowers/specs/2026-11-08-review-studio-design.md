# 人工审核工作台 + 时间轴四层分离设计(需求_1.txt 采纳项)

日期:2026-11-08
状态:待用户确认
来源:`需求_1.txt`(音画同步与人工审核系统二次开发)+ 2026-11-08 缺口分析(采纳清单)

## 背景与意图

需求_1 相比需求.txt 收敛为「人工审核工作台」为核心。对照现状,其底层能力(行级实测时间轴 timeline.json、确定性时间检查、逐行审核、单节重生成、镜头原语)已就绪;真正缺的是**人工调整层**——现在 timeline.json 是只读的预算真相,人改不了,改了也不影响渲染。

本 spec 落地五个采纳项:

1. **时间数据四层分离**(需求第五节):语音实际 / 视觉计划 / 动画实际 / 人工调整分离持久化。
2. **人工时间调整真正影响渲染**(场景2):行级 override→重生成(三引擎通用);免 LLM 快速重渲(改常量→直渲染,秒-分钟级,无 token)。
3. **分镜审核增强**(模块4-A):storyboard 视觉描述与审核状态可直接编辑;重生成支持自然语言指令注入。
4. **多轨时间轴**(模块4-B,砍音效轨):波形+字幕轨+事件轨,行窗拖拽→override,逐句播放。
5. **词级时间戳 + Critic 置信度**(模块2/5 轻量部分):edge-tts WordBoundary(已知文本,不需要 ASR);Critic 输出不确定行标记。

## 非目标(驳回项,理由见缺口分析)

WhisperX/MFA、Remotion 作合成层、关键帧编辑 UI、ASR 语音校验、音效轨、Visual Event Engine 形式化(v1 已驳)。

## 反目标

- 不动 TTS 行缓存键算法(`sha256(text+voice)[:16]`,GUI 与 postprocess 两侧逐字节一致)。
- 不破坏「行=时间窗」对齐地基:不做行内事件级拆分(animations 数组已支持一行多动作)。
- 不做实时合成:「暂停/拖动播放画面正确」对预渲染视频由播放器 seek 天然满足。
- regen/retime 不影响未调整的节。

## 约束

- 前端 Vue3 无构建链+本地 vendor:不引时间轴库,波形 peaks 后端生成、canvas 自绘;改动前端必须升 `index.html ?v=`。
- 管线代码不依赖 GUI 依赖;timeline 校验仍纯函数。
- 提交纪律:只 add 任务清单内文件。
- 人工修改持久化后必须在重新生成时继续生效(overrides 独立文件,regen 不清)。

## 设计决策

### 1. 数据层(timeline.py v2)

- scene 增可选字段:`audio_actual`:[{start_s, end_s, dur_s} per line](postprocess 逐行实测,含行间 350ms gap 定位,全片坐标);`visual_actual_s`(该节成片 ffprobe);`words`:[[{t,s,e}] per line](词级,可缺省);`manual`(本次渲染是否来自 override)+ 覆写后的 `line_frames/frame_end/windows`。
- 人工调整层独立文件 `case/timeline_overrides.json`:`{"section_id": {"line_frames": [...], "note": "人工说明"}}`——regen 删代码/媒体**不清此文件**。
- `section_timing` 优先级:override > TTS 预算;行数与讲稿行不一致的 override 作废+告警。
- postprocess 回写:每节配音完成后 `record_audio_actual(case_dir, sid, per_line, final_s)`;timeline.json 不存在则跳过提示(老 case 兼容)。

### 2. 免 LLM 快速重渲(retime)

- **codegen 契约常量化**:Manim prompt 要求代码顶部 `LINE_FRAMES = [...]; FRAME_END = N; FPS = 15` 且窗口时间用表达式推导(`w[i] = sum(LINE_FRAMES[:i])/FPS`,禁止硬编码秒数);Blender 同理(块帧用累加变量推导);Remotion 已满足(LINE_FRAMES+t.win 渲染期动态)。
- **守卫**:codegen 后校验生成代码含 `LINE_FRAMES = [...]` 字面量(manim/blender),缺失视为本次失败走既有重试。
- **`retime_section(case_dir, section_id, new_frames)`**:校验行数→正则改写代码常量→清旧产物→直渲染(不经 LLM 修复;渲染失败即报错)→时间检查→timeline.json 更新(manual=true)→写 overrides。代码不含常量契约时报错并提示改走 regen。
- CLI:`--retime_section section_1 --case_dir X --line_frames "30,40,50"`。
- 能力分级如实呈现:Remotion 改常量全量重排(动态);Manim/Blender 依赖 LLM 遵守推导契约,不合规时回退 regen——GUI 按代码合规性给「快速重渲」或仅「AI 重生成」。

### 3. A 区(分镜审核增强)

- storyboard section 增可选 `review_status`:pending/approved/rejected(默认无=未审)。
- `PUT /api/cases/storyboard`:body {case_dir, section_id, patch:{title?, animations?, review_status?}};lines 编辑归讲稿工作台(不重复造)。护栏同既有 `_resolve_case`。
- regen 指令注入:`--instruction "把数据返回 CPU 的动画延长 0.5 秒"`→ RunConfig.regen_instruction → regenerate_note 前缀「人工指令:…」进入 codegen prompt。
- GUI:作品库分节行展开编辑(animations 文本框+状态下拉+指令输入+带指令重生成按钮)。

### 4. B 区(多轨时间轴)

- `GET /api/cases/timeline?path=`:聚合返回 {timeline.json, overrides, srt 解析条目, waveform peaks};peaks 由 ffmpeg 从成片(无则首节视频)生成,缓存 `case/waveform.json`。
- `POST /api/cases/timeline-override`:校验行数后写 overrides。
- `POST /api/jobs/retime`:启动 `--retime_section` 任务(mutex=pipeline)。
- 前端(library 详情页新卡片):canvas 波形 + 字幕轨 + 事件轨(行段);行段时间显示;行帧数编辑(拖拽手柄为增强,±帧输入为兜底)→ 保存 override;操作按钮「快速重渲(免 AI)」/「AI 重生成」;逐句播放=video.seek 到行起点播至行尾。

### 5. 词级时间戳 + Critic 置信度

- postprocess 新增 `tts_line_words(text, voice, out_path) -> [(t, start_s, end_s)]`:edge-tts `stream()` 一遍同时收音频与 WordBoundary(offset/1e7 秒);词表缓存 `{key}.words.json` 与 mp3 同键。纯合成路径(tts_line_cached)不动。
- 裁剪补偿:`trim_silence_timed(seg) -> (trimmed, head_ms)`,`trim_silence` 委托之;词时间 `max(0, word_s - head_ms/1000)`。
- build_section_audio 返回 words 一并写入 timeline(行内坐标,起点=行语音起点)。
- stage4_semantic 契约增 `"low": [bool, ...]`(不确定行;缺失容错为 None 不影响既有解析);rows 落 alignment.json;GUI 对齐徽章 title 增低置信行数。

## 验收(需求_1 第九节裁剪到可执行断言)

1. CPU Cache 测试讲稿(需求原文四句)跑通 manim 管线+postprocess:timeline.json 含 audio_actual 与 words。
2. 改某行帧数(override)→ retime 后成片时长按新预算变化,且未走 LLM(token 计数不增)。
3. regen 带 --instruction 后生成的代码受指令影响(prompt 含指令;人工抽验画面)。
4. 审核状态/动画描述编辑持久化,重启 GUI 可见。
5. 时间轴页:波形/字幕/事件轨渲染,逐句播放起止正确;override 保存后 section_timing 采用。
6. 全量 pytest 回归绿。

## 留给实现者的判断

- 波形 peaks 的采样密度(建议 10fps 峰值)与降采样数;canvas 绘制细节。
- 拖拽手柄的实现方式(pointer 事件),兜底 ±输入框必须先于拖拽可用。
- Manim 常量推导契约的具体措辞(在「表达式推导」与「末尾补齐」间允许微调,但 retime 可用性断言以 E2E 为准)。
