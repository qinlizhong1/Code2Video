# 第三阶段计划:Remotion 引擎完整接入

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans(本会话沿用)。Steps use checkbox (`- [ ]`) syntax.

**Goal:** `--engine remotion` 第三渲染引擎转正(图文/排版型内容位),三引擎基准收口。

**Architecture:** 复用 blender 阶段的四接入点模式。关键差异:Remotion 是 npm 工程,骨架可 **import**(生成代码不必内联骨架 → prompt 只引用 API,token 省 ~30%);渲染入口为**每节独立 entry 文件**(registerRoot 内联,避免并行渲染竞争);渲染 cwd 为 `src/remotion`,输出直接写 case 的绝对路径。

**Spec:** 无独立 spec,依据本文档 + Remotion PoC 结论(`src/remotion/src/`)。

## Global Constraints
- 生成代码 import "./skeleton",禁止内联骨架源码;渲染命令 cwd=src/remotion,输出绝对路径
- 不改动 blender/manim 既有行为(回归全绿)
- 每任务收口:全量 pytest(blender/remotion 渲染冒烟标 slow)

## Tasks

### R1: 骨架库 skeleton.tsx + 渲染冒烟
- Create `src/remotion/src/skeleton.tsx`:Teach(讲义栏+SVG 画布+时间窗)/arrow/axes2d/square/circle/label + useTeach、useLineWindows(n 行均分 150 帧,activeLine 自动高亮)、lerp
- Test `gui/tests/test_remotion_base.py`:pytest 写一个最小 section entry(import skeleton)→ node remotion render 2s → mp4 断言(仿 blender 冒烟)
- RED→GREEN→Commit

### R2: stage3_remotion prompt
- Create `src/prompts/stage3_remotion.py` + __init__ 导出;内容:原语 API 表(import 形式)、每行一个 JSX 块、时间窗规则、entry 结构(registerRoot+Composition id=SectionNScene)、5.x 无关但禁改渲染设置
- Test:prompt 含原语名/section 数据/entry 骨架示例
- 手动冒烟:DeepSeek 真生成一节 → render 通过
- Commit

### R3: agent 三引擎接入
- render_section_cmd 返回 (cmd, cwd)(manim/blender 同前;remotion=[node, remotion-cli, render, entry.tsx, comp, abs-out]);check_engine 校验 node+node_modules(缺→提示 cd src/remotion && npm install);generate_section_code engine=remotion 分支(写 Section_N.tsx 到 remotion 工程);debug 循环用 cwd 渲染;输出绝对路径进 case media
- Tests:cmd+cwd 组装、remotion 缺失提示、entry 文件名规则;真实单节跑(smoke case)+ postprocess 兼容
- Commit

### R4: GUI 第三引擎
- jobs-page 下拉加 Remotion(图文排版);router 已通用(engine!=manim 即传参)回归即可
- Commit

### R5: 三引擎基准 gate
- bench5.json 同讲稿 `--engine remotion` 全流程(含语义 Critic)
- 报告并入 engine-benchmark 文档;gate:5 次调试内 ≥70% 通过
- Commit

### R6: 收尾
- 全量 pytest、README-GUI/CLAUDE.md 增补、终审自检
