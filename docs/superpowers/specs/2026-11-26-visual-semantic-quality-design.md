# 画面-配音一致性与知识正确性改造设计(最终版)

> 原始需求:画面配音一致性.txt(2026-11-26);方案经两轮对齐(裁剪版+五条补充要求合并)。
> 硬约束:不换模型;不破坏 TTS/时间轴/合并流程;时间对齐不再投入;不为质量盲目加调用;局部改造优先。

## 0. 现状基线(不重复建设)

已解决/已存在,后续所有改造只做增量:
- 时间对齐:TTS 预合成→逐行帧预算→LINE_FRAMES 契约(守卫三分支)→渲染后确定性检查→alignment.json。**封版**。
- 语义 Critic 轮1:行×行窗中点抽帧,结构化 match/missing,SEMANTIC 问题注入重写,`max_semantic_rewrites=2`。
- 排版 Critic 轮2:optimize_with_feedback 改写→正片归档 optimized_videos。
- codegen 排版纪律:预布局表、元素生命周期(FadeOut)、标签避让;Remotion CS 原语(TopologyGraph/StackedLayers/BufferQueue)。
- 审核台:词级时间轴/逐句播放/--retime 免 LLM 重渲/regen --instruction。
- 讲稿侧:paintability 检查(可画性)、auto_split(80 字/6 行)。
- 基础回归:kafka(GUIB8V0,9 节,成片)、TCP(GUI52OO storyboard 19 节,未渲染)。

## 1. 分批总览与五条补充要求的落点

| 批次 | 内容 | 合并的补充要求 |
|---|---|---|
| B1(低险) | 分镜具体度校验+prompt / 帧差异常提示 / effort 分级路由 | 要求5的"提示不打分"形态 |
| B2(核心) | 视觉规划阶段+下游消费 / 知识正确性并入语义 Critic / 事件驱动采样 | 要求1(消费证明)、要求2(静/动分离)、要求3(事件驱动) |
| B3(闭环) | 行块依赖分析→局部 patch 或保守整节 / 按分预算 / 分型修复 | 要求4(跨句依赖) |
| B4(组件) | 按基准主题扩组件库 | — |
| 持续 | 基准集+评分维度;里程碑跑真 A/B | — |

## 2. B1 详细设计(本批实施)

### B1-1 分镜具体度

- **文件**:新增 `src/storyboard_checks.py`(纯函数);改 `prompts/stage2.py:get_prompt2_storyboard_from_script`(具体度八要素+禁词+正反例);改 `src/agent.py:_generate_script_storyboard`(解析成功后跑校验,有违规→把违规清单注入 prompt 重试,占用既有 attempt 循环,不新增无条件调用)。
- **输入/输出**:`animation_specificity_violations(animations: list[str]) -> list[dict]`,violation={idx, reason}。规则(确定性,零 LLM):
  - R1 裸展示:整句仅"展示/说明/介绍/呈现/表现 + 对象",不含任何具体动作动词(白名单:移动/飞/滑/出现/消失/淡入/淡出/高亮/放大/缩小/旋转/连线/指向/进入/离开/弹出/展开/交换/标记/变化/流动/发送/返回/写入/读取/弹出/压入/指向/转为/映射 等);
  - R2 过短:<8 字符。
- **验收**:单测覆盖正反例;离线跑 kafka/TCP storyboard,输出违规计数(kafka 预期暴露真实稀描述);prompt 含禁词与八要素条款(源码契约测试)。

### B1-2 帧差异常提示

- **文件**:新增 `src/motion_metrics.py`;改 `src/agent.py` 渲染成功路径(check_section_timing 同点)。
- **IO**:`line_motion_scores(video_path, times) -> list[float]`(相邻行中点帧的灰度直方图相关距离);写入 alignment.json 新键 `motion: {scores, low_lines}`。
- **形态**:仅异常提示落盘+日志,不参与任何自动重写(类型规则等 B2 规划类型产出后再加,呼应要求5)。
- **验收**:ffmpeg 合成静止(black)与运动(testsrc)视频,静止≈0/运动显著>0;alignment.json 出现 motion 键。

### B1-3 effort 分级路由

- **文件**:改 `src/gpt_request.py`(request_claude/request_claude_token 增加 `reasoning_effort=None` 调用参,None→全局档);改 `src/agent.py`(RunConfig 增 `effort_storyboard/effort_codegen`,默认 None=现状;argparse 增同名旗标;storyboard 块调用与 codegen 调用点透传)。
- **验收**:调用参覆盖单测(源码契约);默认行为逐字节不变;GUI 不动。

## 3. B2 详细设计(下一批,先立契约)

### B2-1 视觉规划阶段(要求1:下游消费证明)

- **文件**:新增 `src/vision_plan.py`(prompt+解析+校验+降级);改 stage2 两个入口(topic/script)与 codegen prompt 注入。
- **数据结构**(case 落盘 `vision_plan.json`,按节分批生成,4 节/批):
```
plan[section_id][line_idx] = {
  entities: [{name, role}],           # 实体与角色(client/server/queue/cpu…)
  relation: "A->B",                    # 静态关系(连线/方向)
  action: {verb, from, to},            # 核心动作
  shot_type: static_explanation | data_movement | state_transition | multi_step_process | structure_overview,
  expected_visual: "一句话可对照的应然画面",
  tech_facts: ["必须准确表达的技术事实"],
}
```
- **下游消费证明(要求1 的硬验收)**:
  1. storyboard 生成后跑确定性落地检查:每行 animations 文本须命中该行 plan 的≥1 实体名与动作动词,命中率<70% 的块打回重试;
  2. codegen 后代码静态检查:plan 实体名(含中文标签)出现在对应行标记块中,命中率记入 alignment.json `plan_coverage`;
  3. 两个覆盖率任一持续为 0 视为规划无效,该特性自动停用并回落现行流程(降级)。
- **验收**:离线用 kafka 讲稿跑 plan 生成(烧少量 token,用户批准后)→ storyboard 落地率对比 B1 基线。
  **已验收(2026-11-26,kafka 第一块 4 节/24 行,单次调用 ~23K tokens)**:24/24 行有规划;shot_type 判定合理(消息发送=data_movement、配置参数=static_explanation 不强行造动画、序列化→分区→压缩=multi_step_process);行2 主动写"复用上一屏的生产者与 Broker"(跨句复用指令生效);方向性 tech_facts 完整(配置→生产者→Broker)。与无规划的现有分镜交叉落地率 100%/67%/100%/83%(均值 87%)——规划现实可信,70% 闸门校准合理(会偶发触发定向重试,不会常态空转)。

### B2-2 知识正确性并入语义 Critic(要求2:静/动分离)

- **文件**:改 `prompts/stage4_semantic.py` + `src/agent.py:_semantic_feedback`。
- **静态关系检查**(单帧+plan 对照):relation 方向、主体存在性——expected_visual 作参照系,输出 `{relation_ok, confidence}`。
- **动态过程检查**(多帧):仅 shot_type ∈ {data_movement, state_transition, multi_step_process} 的行走事件驱动采样(见 B2-3),输出 `{sequence_ok, confidence}`。
- **闸门**:confidence<0.7 或无法判断→不自动重写,写入 alignment.json 并在 GUI 徽章标"待人工";≥0.7 才进重写循环。**不新建独立 Critic 调用**——同一次 VLM 请求扩展输出字段。

### B2-3 事件驱动采样(要求3)

- **文件**:改 `src/agent.py:_semantic_feedback` 的抽帧时刻计算;复用 `semantic_line_times` 结构。
- **策略**:按行窗三分点(动作前=窗起 10%、动作后=窗末 90%)+ 词级时间戳定位实词密集段作为"动作中"锚点;shot_type 为 static 的行仍单帧(末态)。每请求图数沿用现批次上限,行多分批。

## 4. B3 详细设计(要求4:跨句依赖)

- **先分析后实现**:`行标记块`(`# === Animation for Lecture Line N: <讲稿行> ===`)间共享符号提取——静态分析块内引用的外部 Mobject 名与被后块引用的名,产出依赖图;若某块符号被≥2 块引用,该块禁用局部 patch,升级为"整节重生成+定向指令"。
  **依赖分析实测(2026-11-26,kafka 9 节 44 块,零 API)**:契约块 35/44=80%,纯独立块 20%。契约符号两类:真实场景元素(broker_box/arrow1/meta_table 等跨句复用,要保护的对象)+ 参数变量(color/buff/run_time 等 v4-pro 跨块复用习惯)。结论:**行块机制可安全支持局部 patch,无需禁用契约块**——prompt 携带保留符号清单 + 回归检查强制契约符号仍被定义 + patch 后重渲做渲染级验证;正则首版锚定过窄(真实标记带讲稿全文后缀)已被离线分析揪出修正。
- patch 流程:抽取块 N+上文摘要+问题→LLM 重写单块→拼回→**回归检查**(整节 dry-run 语法+行数契约+该节重渲一次做确定性 timing 检查)→失败回退原代码。
- 按分预算:对齐分≥95 直过;85-95 一次定向修复;<85 允许二次;再失败标人工。复用 alignment.json,改 `optimize_with_feedback` 外层调度,不动内层。

## 5. B4 组件库与基准集

- 组件只按基准主题增量(manim+remotion 优先):TCP 握手双端时序、Kafka 三角拓扑、Cache 三级层级、B+ 树、快排数组、线程池、Transformer 块。
- 基准集:8 主题×1-2 节短案例(控成本);评分维度按原文权重;里程碑才跑全片 A/B(需用户批准花费)。

## 6. 风险与能力上限声明

- flash 静帧判箭头方向不可靠→靠 plan 对照+confidence 闸门+人工兜底,预期抓粗差不抓细差。
- v4-pro 复杂空间代码化正确率有上限,patch 闭环+审核台是安全网。
- 规划阶段增加 10-15% token/时长→靠 effort 路由与分批对冲;落地率检查防无效调用。
