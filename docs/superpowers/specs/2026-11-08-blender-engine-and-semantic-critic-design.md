# 第二阶段设计:Blender 双引擎 + Critic 语义一致性

日期:2026-11-08
分支:`with_blender`(基于 `feat/chinese-voice-subtitle`)
前置:PoC 已通过(无头 EEVEE/中文文本/关键帧动画,见 `src/blender_poc.py` 与记忆库的三条 5.x 坑)

## 意图

用户要求讲稿→**Blender 3D 代码**→渲染→TTS→烧字幕 的平行渲染引擎;并在 PoC 观察后明确:讲稿-画面**语义匹配度**是核心质量指标,需结构性保障(Critic 语义维度 + 骨架语义原语)。

## 目标

1. 双引擎:`--engine manim|blender`,讲稿/storyboard/postprocess/GUI 全链路共用,仅代码生成与渲染环分引擎
2. **Critic 语义一致性检查(两引擎共用)**:VLM 对比「讲稿行文本 × 该行时间段抽帧」,不符则带讲稿原文反馈 Coder 重写该行动画
3. Blender 骨架含**语义原语库**(箭头/坐标轴/数值标签/当前讲义行高亮/关键帧助手),LLM 只组合原语,不裸写 API
4. 通过率实测作为接入关卡:blender 在 5 次调试内 ≥70% 节通过才转正

## 非目标

- 讲稿生成分引擎化(blender 模式讲稿照常写,三维表述能力先靠 storyboard 理解)
- Cycles/光照材质精调;物理模拟
- Manim 骨架改造(其原语已足)

## 反目标

- 复制管线逻辑做 Blender 专用分支——渲染环必须以最小分支接入现有 agent 循环
- 语义检查只打日志不进反馈闭环(必须驱动重写,否则形同虚设)

## 关键决策

| 决策 | 结论 |
|---|---|
| Blender 执行方式 | `blender -b -P section_N.py`(自带解释器,venv 只调度;bpy pip 包锁 3.11 弃用) |
| 输出约定 | 骨架自写 `media/videos/section_N/480p15/SectionNScene.mp4`,postprocess 零改动 |
| 渲染引擎 | EEVEE(5.2 标识 `BLENDER_EEVEE`),Workbench 兜底由骨架内 try/except 提供 |
| 语义检查时机 | MLLM 反馈轮次 1=语义、轮次 2=排版(feedback_rounds=2 正好复用);`--no_feedback` 时跳过 |
| 语义反馈载体 | 不匹配时把「讲稿行原文 + issue」拼进 `optimize_with_feedback` 现有通道,不新建循环 |
| 讲义行高亮 | 骨架提供 `highlight_line(idx)`(文本对象颜色关键帧);prompt 强制每行动画开头调用 |

## 风险

- bpy 代码通过率未知(第二阶段的核心假设,实测关卡把关)
- glm-4v-flash 免费限流:每节 +1 次语义调用,总调用量 ×1.5,429 重试已有三层
- Blender 渲染比 Manim 慢(EEVEE 480p15 约实时~2×),55 节长片时间成本上升,先在实测中量化
