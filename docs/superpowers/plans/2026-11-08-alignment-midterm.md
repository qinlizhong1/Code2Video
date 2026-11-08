# 中期对齐方案 A:闭环加深 + 指标化(2026-11-08)

**Goal:** 语义重写从「一次即过」变为「重写→复检→再重写(≤2)」;Critic 判定落盘 alignment.json 并在 GUI 展示对齐分。

**Scope:** agent.py 反馈段重构(抽方法)、_semantic_feedback 落盘、cases/GUI 分数展示;不动 VLM(继续 glm-4v-flash)。

## Tasks

### M1: 闭环加深
- 抽 `_run_feedback_loops(section, section_id)`:轮1语义内循环 `max_semantic_rewrites`(默认2,CLI 可调)——检查→不符→optimize→复检;轮2+ 排版原逻辑
- RunConfig.max_semantic_rewrites + argparse --max_semantic_rewrites
- Test(fake 实例):两次不符+一次通过 → optimize 恰被调 budget 次;layout 轮不受扰 → RED→GREEN

### M2: 指标采集落盘
- _semantic_feedback 写 case/alignment.json:{section: {checked, matched, score, rewrites, rows:[{i,line,match,missing}]}}(每节最终态)
- Test:tmp output_dir,调 _semantic_feedback 后文件存在且 score 正确 → RED→GREEN

### M3: 指标展示
- cases.list_cases/case_detail 读 alignment.json → score 字段;library 卡片分色徽章(≥95绿/85-95黄/<85红+「建议逐行审核」)
- Test:list_cases 带 score → RED→GREEN;前端 node --check

### M4: 真跑验证 + 收尾
- regen 一节 --use_feedback:观察复检日志与 alignment.json;全量 pytest;CLAUDE.md/README 增补;提交
