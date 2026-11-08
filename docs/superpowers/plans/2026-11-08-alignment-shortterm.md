# 短期对齐方案实施计划(2026-11-08)

**Goal:** 画面↔讲稿对齐三件套:人工审核闸门(GUI 逐行对照)、语义 Critic 结构化比对、讲稿可视化写作约束。

**Scope:** 不动时长模型/引擎层;全部为 prompt、Critic 反馈、GUI 增强。

## Tasks

### S1: 讲稿可视化约束(gen_script prompt)
- BATCH_PROMPT 增:每行=一个可画出的视觉事件(主体+动作),避免纯抽象句;行长均匀
- Test: prompt 含约束词 → RED→GREEN

### S2: 语义 Critic 结构化比对
- stage4_semantic 输出契约升级:先列画面元素清单(visual),再给 match/missing/issue
- agent._semantic_feedback:重写建议携带该行【动画描述原文】(section.animations[idx[k]])
- Tests: prompt 含元素清单指令;mismatch 建议含 animations 文本 → RED→GREEN

### S3: 人工审核闸门(后端)
- gui/cases.py: extract_review_frames(case, section_id) → 逐行中点帧(cv2)+ 行文本;落盘 case/review/<sid>/frame_i.png
- GET /api/cases/review?path=&section= → [{line, t, frame_rel}]
- Test: 返回帧数=行数、文件存在、路径护栏 → RED→GREEN

### S4: 人工审核闸门(前端)
- library-page 分节列表加「逐行审核」:每行 讲稿文本+帧图(经 cases-media)+ 该节「重生成」快捷按钮(复用 /api/jobs/regen)
- node --check + 资源加载验证

### S5: 验证与收尾
- 真跑:对已有 case 调 review 接口;regen 一节观察新 Critic prompt 日志
- 全量 pytest、文档(CLAUDE.md 提审核闸门)、ledger、提交
