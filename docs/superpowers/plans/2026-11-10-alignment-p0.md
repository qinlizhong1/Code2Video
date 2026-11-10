# 音画契合度 P0 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Critic 默认开+精确窗抽帧+行级全覆盖;渲染前确定性代码审计(标记完整性/常量被使用);讲稿可画性按需体检。

**Architecture:** agent.py 加两个纯函数(`audit_section_code`/`semantic_line_times`)并接入既有通道(常量守卫重试、_semantic_feedback 循环);GUI 侧 jobs 默认值翻转 + 讲稿工作台体检按钮。管线数据流不变。

**Tech Stack:** Python/FastAPI、既有 glm/DeepSeek 通道、Vue3。

**Spec:** `docs/superpowers/specs/2026-11-10-alignment-p0-design.md`

## Global Constraints

- 测试 `cd gui && ../.venv/bin/python -m pytest tests/<file> -v`;前端 node --check + 真浏览器;改带 `?v=` 资源必须 bump `index.html` 版本号。
- 讲稿技术含义零改动;postprocess/TTS/timeline 导出零改动;CLI 语义不变。
- 分批判定沿用现有结构化比对 prompt 与解析(visual/match/missing);批失败保守跳过(不误报)。
- `semantic_sample_indices` 保留(check_section_timing 冻结检测在用),仅语义轮停止采样。
- 实现期注意:`jobs.py` feedback 默认 True 可能牵动 `test_router_jobs.py::test_pipeline_cmd_no_feedback_flag` 断言——按新默认更新测试属本变更本意。
- 提交信息中文。

## Review Focus

1. **抽帧时刻必须与行一一对应**:有 line_frames 时用真实窗中点,行数不符/缺预算回退等分(Task 2 测试钉:错位=误判源)。
2. **审计 A 误伤 remotion**:remotion 无标记契约必须跳过(Task 1)。
3. **审计 B 误伤合法短代码**:LINE_FRAMES 仅声明未引用才是违规,引用≥2 次放过(Task 1)。
4. **分批合并的行号回映射**:批内第 k 项要落回全局行号,improvements 的「第 N 行」提示不能错位(Task 2)。
5. **paintability 阻塞**:同步端点须 def(线程池),前端按钮 loading 态(Task 4)。

---

### Task 1: `audit_section_code` 纯函数 + 接入生成通道

**Files:**
- Modify: `src/agent.py`(纯函数区 + `generate_section_code` 常量守卫后)
- Test: `gui/tests/test_agent_audit.py`(新建)

**Interfaces:**
- Produces: `audit_section_code(engine: str, code: str, lecture_lines: list) -> list[str]`
  - A(仅 manim/blender):`Lecture Line N` 标记覆盖行号 1..len(lecture_lines) 缺失 → 违规
  - B(全引擎):`code.count("LINE_FRAMES") <= 1` → 违规(声明未使用)

- [ ] **Step 1: 失败测试**(模块级纯函数,直接 import)

```python
"""P0-2:渲染前确定性代码审计。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))
from agent import audit_section_code

LINES3 = ["行一", "行二", "行三"]

def _code(markers, use_const=True):
    head = "LINE_FRAMES = [30, 40, 50]\nFRAME_END = 99\n" if use_const else "LINE_FRAMES = [30, 40, 50]\n"
    use = "t = sum(LINE_FRAMES[:1]) / FPS\n" if use_const else ""
    body = "".join(f"# === Animation for Lecture Line {n}: x ===\n" for n in markers)
    return head + use + body

def test_audit_all_pass():
    assert audit_section_code("manim", _code([1, 2, 3]), LINES3) == []
    assert audit_section_code("remotion", "LINE_FRAMES = [1]\nuseTeach(LINE_FRAMES)", ["a"]) == []

def test_audit_missing_marker_block():
    v = audit_section_code("manim", _code([1, 3]), LINES3)   # 缺第 2 行标记
    assert any("第 2 行" in x or "2" in x for x in v)

def test_audit_remotion_skips_markers():
    assert audit_section_code("remotion", "useTeach(LINE_FRAMES)\n", LINES3) == []

def test_audit_const_declared_but_unused():
    v = audit_section_code("manim", _code([1, 2, 3], use_const=False), LINES3)
    assert any("LINE_FRAMES" in x for x in v)
```

- [ ] **Step 2: RED** — import 失败
- [ ] **Step 3: 实现** — 标记正则与 manual-page 联动同源(`(?:#|\/\/)\s*===\s*(?:Animation for\s*)?Lecture Line\s*(\d+)`);接入点:`generate_section_code` 常量守卫之后,违规 print + `return ""`(复用既有作废重试通道)
- [ ] **Step 4: GREEN** + 既有 `test_constant_contract.py` 回归
- [ ] **Step 5: 提交** `feat(agent): 渲染前确定性审计(标记完整性/LINE_FRAMES 被使用)`

### Task 2: 语义轮精确窗抽帧 + 分批全覆盖

**Files:**
- Modify: `src/agent.py`(`semantic_line_times` 新纯函数 + `_semantic_feedback` 重构)、`src/prompts/stage4_semantic.py`(措辞"等间隔"→"按每行时间窗")
- Test: `gui/tests/test_semantic_critic.py`(追加)

**Interfaces:**
- Produces: `semantic_line_times(line_frames: list | None, duration: float, n_lines: int, fps: int = 15) -> list[float]`
  - 有且行数相等 → 各行窗中点(累计帧/fps);否则等分 `(i+0.5)*duration/n_lines` 兜底
- `_semantic_feedback` 行为:全部行按 5 行/批多次 `request_vlm_images`,批结果按批内偏移回映射全局行号,合并 rows/improvements;单批异常保守跳过该批

- [ ] **Step 1: 失败测试**

```python
def test_semantic_line_times_precise_windows():
    t = agent_mod.semantic_line_times([30, 40, 50], duration=8.0, n_lines=3)
    assert t == [(0 + 15) / 15, (30 + 20) / 15, (70 + 25) / 15]   # 各窗中点

def test_semantic_line_times_fallback():
    t = agent_mod.semantic_line_times(None, 6.0, 3)
    assert t == [1.0, 3.0, 5.0]
    t2 = agent_mod.semantic_line_times([30, 40], 9.0, n_lines=3)   # 行数不符→兜底
    assert t2 == [1.5, 4.5, 7.5]

def test_semantic_feedback_batches_all_lines(monkeypatch):
    # 6 行 → 2 批(5+1);mock request_vlm_images 记录批次;两批判定合并,行号回映射正确
    ...照 test_semantic_critic.py 既有 _agent/monkeypatch 模式构造...
    assert 批次数 == 2 and rows 覆盖全部 6 行且 i 与行一一对应
```

- [ ] **Step 2: RED**
- [ ] **Step 3: 实现** — 重构 `_semantic_feedback`:循环 `chunk(全部行号, 5)`;每批 lines/frames/prompt/解析,复用现有 rows 组装(improvements 带全局行号);`semantic_line_times` 替换 `semantic_frame_times` 调用(帧来源 `self.section_timelines.get(section.id, {}).get("line_frames")`)
- [ ] **Step 4: GREEN** + `test_semantic_critic.py` 全量回归(既有用例按新行为更新:不再采样)
- [ ] **Step 5: 提交** `feat(agent): 语义轮 timeline 精确窗抽帧+分批全覆盖`

### Task 3: Critic 默认开

**Files:**
- Modify: `gui/routers/jobs.py:33`(`body.get("feedback", True)`)、`gui/static/components/jobs-page.js`(勾选框默认 true)
- Test: `gui/tests/test_router_jobs.py`(更新默认断言)

- [ ] **Step 1: 失败测试** — 不传 feedback 的 pipeline 请求 → cmd 含 `--use_feedback`;显式 `{"feedback": false}` → `--no_feedback`(更新 `test_pipeline_cmd_no_feedback_flag` 为显式传 false)
- [ ] **Step 2: RED → Step 3: 实现(两处默认值)→ Step 4: GREEN**
- [ ] **Step 5: 浏览器** — 任务页表单 Critic 勾选默认开;提交仍可手动关
- [ ] **Step 6: 提交** `feat(gui): 管线 Critic 默认开启(可手动关)`

### Task 4: 讲稿可画性体检

**Files:**
- Modify: `gui/routers/scripts.py`(POST `/{name}/paintability`,sync def,调 `gpt_request.request_claude_token`)、`gui/static/components/script-editor.js`(详情头按钮 + 行内 💡)
- Test: `gui/tests/test_router_scripts.py`(追加,mock LLM)

**Interfaces:**
- Produces: `POST /api/scripts/{name}/paintability` → `[{idx, line, ok, issue, suggestion}]`(ok 行省略 issue/suggestion);LLM 异常 → 502 `{"detail": ...}`;讲稿不存在 422。
- prompt:全稿逐行判定「主体+动作的可视事件」,输出 JSON 数组,判定标准措辞复用 gen_script BATCH_PROMPT 第 4 条。

- [ ] **Step 1: 失败测试**(monkeypatch scripts.py 内 `request_claude_token` 返回固定 completion)
- [ ] **Step 2: RED → Step 3: 实现 → Step 4: GREEN**
- [ ] **Step 5: node --check + bump 版本 + 浏览器**:打开含抽象行的讲稿 → 点「🎨 可画性体检」→ loading → 抽象行旁出现 💡 建议软提示;通过行 ✅
- [ ] **Step 6: 提交** `feat(gui): 讲稿可画性体检(按需单次 LLM,行内软提示)`

### Task 5: 全量回归 + E2E

- [ ] `pytest tests/ -q` 全绿(已知 retime 偶发按台账裁决重跑分辨)
- [ ] 浏览器冒烟:Critic 勾选默认、体检按钮、(若有闲时)跑一节真实管线观察语义轮分批日志
- [ ] 提交(如余留)`chore/test: P0 契合度回归`
