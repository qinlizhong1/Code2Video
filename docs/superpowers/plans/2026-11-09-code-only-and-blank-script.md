# 手工代码直渲(--code_only)+ GUI 空白新建讲稿 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新增 `--code_only` 模式(手工动画代码 → 渲染 + 合并无声片,零 LLM、mtime 增量)与 GUI 讲稿工作台「空白新建」按钮。

**Architecture:** agent.py 加第三个 `__main__` 早退分支(与 `--retime_section`/`--regen_section` 同形状),核心逻辑在 `TeachingVideoAgent.code_only_run()` + 三个模块级纯函数(storyboard 合成、LINE_FRAMES 解析、无声合并);GUI 侧纯前端增量(按钮 + PUT 最小对象),零后端改动。

**Tech Stack:** Python 3.13(uv `.venv`)、manim、ffmpeg、Vue3(本地 vendor 无构建链)。

**Spec:** `docs/superpowers/specs/2026-11-09-code-only-and-blank-script-design.md`

## Global Constraints

- 测试命令一律 `cd gui && ../.venv/bin/python -m pytest tests/<file> -v`(系统 python 3.14 装不了依赖)。
- 红线(设计文档"不变式"):`generate_outline` / `generate_storyboard` / `generate_section_code` / `debug_and_fix_code` / `merge_videos` / `postprocess_voice.py` / 现有 GUI 行为**一行不改**;新分支只加在 `__main__` 编排层。
- 分支:`feat/code-only-and-blank-script`(已基于 `with_remotion` 建好)。
- 命名(逐字):CLI `--code_only` / `--force_code_render`;标记文件 `.code_only_engine`(内容=engine 字符串);无声片 `<safe_name>_silent.mp4`;timeline 入册 `manual=True`。
- GUI 占位行必须非空:`scripts_store._validate` 拒绝空白行(scripts_store.py:27)。
- skip 判断必须先于 `clear_stale_output`(否则旧 mp4 已被删,增量永远失效)。
- 提交信息风格跟随仓库(中文描述,如 `feat(agent): ...`)。
- 日志前缀 `🎬 [code_only]`。

## Review Focus

1. **section_10 字典序乱序**:文件名合成 storyboard 与无声片合并都必须数字序(section_2 < section_10)——Task 1/2 各有测试钉住。
2. **空 lecture_lines × LINE_FRAMES 已解析**:`merge_scene` 会因 `validate_timeline` 抛 RuntimeError 崩掉整轮——必须条件跳过(Task 2 测试:跳过且不崩)。
3. **脏 mp4 复活**:引擎切换或 `--force_code_render` 后,skip 判断不得复用旧引擎的 mp4(Task 2 marker/force 测试);skip 必须在 `clear_stale_output` 之前(实现顺序约束)。
4. **storyboard 有节但代码缺失**:必须报清楚缺哪个文件、列出现有的,绝不产部分无声片(Task 2 fail-fast 测试)。
5. **成片名非法字符**:case 名含空格/斜杠时 `_silent.mp4` 文件名必须走 `topic_to_safe_name`(Task 2 测试)。

---

### Task 1: 纯函数三件套(storyboard 合成 / LINE_FRAMES 解析 / 视频定位)

**Files:**
- Modify: `src/agent.py`(模块级函数区,`rewrite_line_frames_constant` 之后,约 :145)
- Test: `gui/tests/test_code_only.py`(新建)

**Interfaces:**
- Produces(Task 2/3 依赖,签名逐字):
  - `parse_line_frames_constant(code: str) -> list | None`(解析不到/内容非法返回 None)
  - `synthesize_storyboard_from_code(case_dir: Path, engine: str) -> dict`(返回 `{"sections": [{"id", "title", "lecture_lines": [], "animations": []}]}`,数字序)
  - `find_section_video(output_dir, section_id: str) -> Path | None`(quality 循环 `1080p60/720p30/480p15` + 兜底 `media/videos/480p15/`,scene 名 `section_id.title().replace('_','') + "Scene.mp4"`)

- [ ] **Step 1: 写失败测试**

```python
"""--code_only:编排与纯函数(真实渲染由 E2E 覆盖,参照 test_retime.py)。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from agent import parse_line_frames_constant, synthesize_storyboard_from_code, find_section_video

def test_parse_line_frames():
    assert parse_line_frames_constant("LINE_FRAMES = [30, 40, 55]\nFRAME_END = 129\n") == [30, 40, 55]
    assert parse_line_frames_constant("LINE_FRAMES = [30, 40,]") == [30, 40]        # 尾逗号
    assert parse_line_frames_constant("LINE_FRAMES = [30, x]") is None              # 非整数
    assert parse_line_frames_constant("FRAME_END = 100\n") is None                  # 无常量

def test_synthesize_numeric_order(tmp_path):
    for sid in ("section_2", "section_10", "section_1"):
        (tmp_path / f"{sid}.py").write_text("x=1\n", encoding="utf-8")
    sb = synthesize_storyboard_from_code(tmp_path, "manim")
    assert [s["id"] for s in sb["sections"]] == ["section_1", "section_2", "section_10"]
    sec = sb["sections"][0]
    assert sec["title"] == "section_1" and sec["lecture_lines"] == [] and sec["animations"] == []

def test_synthesize_remotion_ignores_py(tmp_path):
    (tmp_path / "section_1.tsx").write_text("x\n", encoding="utf-8")
    (tmp_path / "section_2.py").write_text("x\n", encoding="utf-8")  # manim 残留,应被忽略
    sb = synthesize_storyboard_from_code(tmp_path, "remotion")
    assert [s["id"] for s in sb["sections"]] == ["section_1"]

def test_find_section_video_quality_loop(tmp_path):
    p = tmp_path / "media/videos/section_1/480p15/Section1Scene.mp4"
    p.parent.mkdir(parents=True); p.write_bytes(b"v")
    assert find_section_video(tmp_path, "section_1") == p
    assert find_section_video(tmp_path, "section_2") is None
```

- [ ] **Step 2: 跑测试确认失败**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_code_only.py -v`
Expected: FAIL `ImportError: cannot import name 'parse_line_frames_constant'`

- [ ] **Step 3: 实现三个函数**

`parse_line_frames_constant`:正则 `LINE_FRAMES\s*=\s*\[([^\]]*)\]`,逐项 `int(x)`(跳过空白项),任何一项失败返回 None,空列表返回 None。
`synthesize_storyboard_from_code`:`glob("section_*.tsx" if engine=="remotion" else "section_*.py")`,排序键取 `re.search(r"(\d+)$", stem)` 的 int(无数字后缀按名排最后),title=id。
`find_section_video`:按 Interfaces 的 quality 循环。

- [ ] **Step 4: 跑测试确认通过**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_code_only.py -v`
Expected: 4 PASS

- [ ] **Step 5: 提交(含 spec 与本计划)**

```bash
git add docs/superpowers/specs/2026-11-09-code-only-and-blank-script-design.md docs/superpowers/plans/2026-11-09-code-only-and-blank-script.md src/agent.py gui/tests/test_code_only.py
git commit -m "feat(agent): code_only 纯函数(storyboard 合成/LINE_FRAMES 解析/视频定位)"
```

---

### Task 2: `code_only_run()` 渲染编排 + 无声合并

**Files:**
- Modify: `src/agent.py`(`retime_section` 方法之后加 `code_only_run`;模块级加 `merge_silent`)
- Test: `gui/tests/test_code_only.py`(追加)

**Interfaces:**
- Consumes: Task 1 三函数;既有 `section_code_file` / `clear_stale_output` / `stage_remotion_entry` / `render_section_cmd` / `merge_scene` / `scene_entry` / `topic_to_safe_name`(utils,`from utils import *` 已在)。
- Produces(Task 3 依赖):
  - `merge_silent(output_dir, ordered_videos: list, topic: str) -> Path`(concat 文件 `video_list_code_only.txt`,输出 `<topic_to_safe_name(topic)>_silent.mp4`)
  - `TeachingVideoAgent.code_only_run(self, force: bool = False) -> Path`(返回无声片路径;错误 `ValueError`(输入问题)/`RuntimeError`(渲染失败))

- [ ] **Step 1: 写失败测试**(沿用 test_retime.py 的 `TeachingVideoAgent.__new__` + monkeypatch `agent.subprocess.run` 模式;`fake_run` 按 `cmd[0]=="ffmpeg"` 分流:ffmpeg 时在 `cmd[-1]` 落输出文件,渲染时按 Task 1 discovery pattern 落 mp4)

```python
import json
import agent as agent_mod
from agent import RunConfig, TeachingVideoAgent

def _inst(tmp_path):
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig(engine="manim"); inst.output_dir = tmp_path
    inst.section_timelines = {}; inst.section_videos = {}
    inst.learning_topic = tmp_path.name; inst._timing_retried = set()
    (tmp_path / "storyboard.json").write_text(json.dumps(
        {"sections": [{"id": "section_1", "title": "一", "lecture_lines": ["行一", "行二"], "animations": []},
                      {"id": "section_2", "title": "二", "lecture_lines": [], "animations": []}]},
        ensure_ascii=False), encoding="utf-8")
    for sid in ("section_1", "section_2"):
        (tmp_path / f"{sid}.py").write_text(
            f"LINE_FRAMES = [30, 40]\nFRAME_END = 79\n# {sid}\n", encoding="utf-8")
    return inst

def test_code_only_renders_and_merges(tmp_path, monkeypatch):
    inst, renders = _inst(tmp_path), []
    def fake_run(cmd, **kw):
        if cmd[0] == "ffmpeg":
            Path(cmd[-1]).write_bytes(b"merged"); return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
        sid = Path(cmd[2]).stem                                # manim -ql <file> <Scene>
        renders.append(sid)
        out = tmp_path / "media/videos" / sid / "480p15" / f"{sid.title().replace('_','')}Scene.mp4"
        out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b"v" * 3000)
        return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
    monkeypatch.setattr(agent_mod.subprocess, "run", fake_run)
    video = inst.code_only_run()
    assert video.exists() and video.name.endswith("_silent.mp4")
    assert renders == ["section_1", "section_2"]              # 两节都渲了,storyboard 序
    tl = json.loads((tmp_path / "timeline.json").read_text(encoding="utf-8"))
    assert [s["scene_id"] for s in tl["scenes"]] == ["section_1"]   # section_2 空 lines 跳过入册
    assert tl["scenes"][0]["manual"] is True and tl["scenes"][0]["line_frames"] == [30, 40]
    assert (tmp_path / ".code_only_engine").read_text(encoding="utf-8") == "manim"

def test_code_only_incremental_skip(tmp_path, monkeypatch):
    inst = _inst(tmp_path)
    fresh = tmp_path / "media/videos/section_1/480p15/Section1Scene.mp4"
    fresh.parent.mkdir(parents=True); fresh.write_bytes(b"v"); 
    import os, time
    os.utime(fresh, (time.time() + 10, time.time() + 10))     # mp4 比代码新 → 跳过
    calls = []
    def fake_run(cmd, **kw):
        if cmd[0] == "ffmpeg":
            Path(cmd[-1]).write_bytes(b"m"); return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
        calls.append(Path(cmd[2]).stem)
        sid = Path(cmd[2]).stem
        out = tmp_path / "media/videos" / sid / "480p15" / f"{sid.title().replace('_','')}Scene.mp4"
        out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b"v")
        return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
    monkeypatch.setattr(agent_mod.subprocess, "run", fake_run)
    inst.code_only_run()
    assert calls == ["section_2"]                              # section_1 被跳过

def test_code_only_engine_change_forces_full(tmp_path, monkeypatch):
    inst = _inst(tmp_path)
    (tmp_path / ".code_only_engine").write_text("remotion", encoding="utf-8")  # 标记不符
    for sid in ("section_1", "section_2"):                    # 两节都有新鲜 mp4
        p = tmp_path / "media/videos" / sid / "480p15" / f"{sid.title().replace('_','')}Scene.mp4"
        p.parent.mkdir(parents=True); p.write_bytes(b"v")
    calls = []
    def fake_run(cmd, **kw):
        if cmd[0] == "ffmpeg":
            Path(cmd[-1]).write_bytes(b"m"); return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
        sid = Path(cmd[2]).stem
        calls.append(sid)
        out = tmp_path / "media/videos" / sid / "480p15" / f"{sid.title().replace('_','')}Scene.mp4"
        out.write_bytes(b"v2"); return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
    monkeypatch.setattr(agent_mod.subprocess, "run", fake_run)
    inst.code_only_run()
    assert len(calls) == 2                                     # 标记不符 → 全渲
    inst.code_only_run(force=True)                             # force 同样忽略增量
    assert len(calls) == 4

def test_code_only_missing_code_fails_fast(tmp_path):
    inst = _inst(tmp_path); (tmp_path / "section_2.py").unlink()
    import pytest
    with pytest.raises(ValueError, match="section_2"):
        inst.code_only_run()

def test_code_only_render_failure_raises(tmp_path, monkeypatch):
    inst = _inst(tmp_path)
    monkeypatch.setattr(agent_mod.subprocess, "run",
        lambda cmd, **kw: type("R", (), {"returncode": 1, "stderr": "boom", "stdout": ""})())
    import pytest
    with pytest.raises(RuntimeError, match="boom"):
        inst.code_only_run()

def test_merge_silent_safe_name(tmp_path, monkeypatch):
    v = tmp_path / "a.mp4"; v.write_bytes(b"v")
    monkeypatch.setattr(agent_mod.subprocess, "run",
        lambda cmd, **kw: (Path(cmd[-1]).write_bytes(b"m"), type("R", (), {"returncode": 0, "stderr": "", "stdout": ""}))()[1])
    out = agent_mod.merge_silent(tmp_path, [v], "傅里叶 级数/入门")
    assert out.exists() and " " not in out.name and "/" not in out.name and out.name.endswith("_silent.mp4")

def test_code_only_synthesizes_storyboard_when_absent(tmp_path, monkeypatch):
    inst = _inst(tmp_path); (tmp_path / "storyboard.json").unlink()
    for extra in ("section_10.py",):                          # 数字序钉子:10 > 2
        (tmp_path / extra).write_text("LINE_FRAMES = [30]\nFRAME_END = 39\n", encoding="utf-8")
    def fake_run(cmd, **kw):
        if cmd[0] == "ffmpeg":
            Path(cmd[-1]).write_bytes(b"m"); return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
        sid = Path(cmd[2]).stem
        out = tmp_path / "media/videos" / sid / "480p15" / f"{sid.title().replace('_','')}Scene.mp4"
        out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b"v")
        return type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()
    monkeypatch.setattr(agent_mod.subprocess, "run", fake_run)
    video = inst.code_only_run()
    assert video.exists()
    sb = json.loads((tmp_path / "storyboard.json").read_text(encoding="utf-8"))
    assert [s["id"] for s in sb["sections"]] == ["section_1", "section_2", "section_10"]
```

- [ ] **Step 2: 跑测试确认失败**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_code_only.py -v`
Expected: 新增用例 FAIL `AttributeError: ... has no attribute 'code_only_run'`

- [ ] **Step 3: 实现**

`merge_silent(output_dir, ordered_videos, topic)`:写 `video_list_code_only.txt`(每行 `file '<相对 output_dir 的路径>'`,照 merge_videos 的相对路径写法),`ffmpeg -y -f concat -safe 0 -i <list> -c copy <safe>_silent.mp4`,失败 `RuntimeError`。
`code_only_run(force)`:
1. 读 `.code_only_engine`:`full_render = force or 标记内容 != engine`。
2. storyboard:存在读,不存在 `synthesize_storyboard_from_code` + 落盘(仅在不存在时写);空 sections(没有任何代码文件)→ `ValueError("case 目录没有 section_*.py/.tsx")`。
3. 每节构造 `Section`;`section_code_file` 缺失的收集到列表,非空 → `ValueError`(列出缺失与已有文件名)。
4. 逐节:非 full_render 且 `find_section_video` 命中且 mp4.mtime > code.mtime(remotion 再比 `REMOTION_DIR/src/skeleton.tsx` 的 mtime)→ 打印 `🎬 [code_only] <id> 跳过(增量)` 复用;否则 `clear_stale_output` → remotion 时 `stage_remotion_entry` → `render_section_cmd` → `subprocess.run(timeout=600)`,失败或找不到视频 → `RuntimeError` 携 `(stderr or stdout)[-600:]`。
5. timeline:`parse_line_frames_constant(code)`,frames 非空且 `lecture_lines` 非空且行数相等 → `merge_scene(..., scene_entry(id, title, lines, frames, sum(frames)+round(0.6*15), video=str(p), manual=True))`,异常只打印不中断;否则打印跳过提示。
6. 全部成功后写 `.code_only_engine` = engine;按 storyboard 序收集视频路径 → `merge_silent`(topic 取 `outline.json["topic"]`,无 outline 用 `self.learning_topic`)→ 返回路径。

- [ ] **Step 4: 跑测试确认通过**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_code_only.py -v`
Expected: 全部 PASS

- [ ] **Step 5: 提交**

```bash
git add src/agent.py gui/tests/test_code_only.py
git commit -m "feat(agent): code_only_run 渲染编排(mtime 增量/引擎标记/无声合并/timeline best-effort)"
```

---

### Task 3: CLI 接线(参数 + 守卫 + `__main__` 早退分支)

**Files:**
- Modify: `src/agent.py`(argparse 约 :1498 加两参;`__main__` regen 分支后、:1577 全流程前插分支;模块级加 `validate_code_only_args`)
- Test: `gui/tests/test_code_only.py`(追加)

**Interfaces:**
- Consumes: Task 2 `code_only_run`。
- Produces: CLI `--code_only`(store_true)/ `--force_code_render`(store_true);`validate_code_only_args(args) -> None`(违规 `raise SystemExit(msg)`)。

- [ ] **Step 1: 写失败测试**

```python
def test_cli_code_only_args(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["agent.py", "--code_only", "--case_dir", "/tmp/c",
                                      "--engine", "remotion", "--force_code_render"])
    a = agent_mod.build_and_parse_args()
    assert a.code_only is True and a.force_code_render is True

def test_validate_code_only_args_mutual_exclusion():
    import argparse, pytest
    ns = argparse.Namespace(code_only=True, script_file="x.json",
                            regen_section=None, retime_section=None, case_dir="/tmp")
    with pytest.raises(SystemExit, match="互斥|script_file"):
        agent_mod.validate_code_only_args(ns)
    ns.script_file = None
    agent_mod.validate_code_only_args(ns)          # 合法组合不抛
    ns.case_dir = None
    with pytest.raises(SystemExit, match="case_dir"):
        agent_mod.validate_code_only_args(ns)
```

- [ ] **Step 2: 跑测试确认失败**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_code_only.py -v`
Expected: FAIL `AttributeError: ... 'code_only'` 或 import 错误

- [ ] **Step 3: 实现**

argparse(`--case_dir` 行后):`--code_only`(help: 手工代码直渲(渲染+合并无声片,零 LLM))、`--force_code_render`(help: code_only 忽略增量全量重渲)。
`validate_code_only_args(args)`:`code_only` 为真时,`script_file`/`regen_section`/`retime_section` 任一非空 → SystemExit 提示互斥;`case_dir` 缺 → SystemExit。
`__main__` 分支(照 regen 分支 :1547-1575 逐行形状):`validate_code_only_args(args)` → `check_engine(args.engine)` → venv PATH 补齐 → case_dir 存在校验 → `RunConfig(api=request_claude_token, use_feedback=False, use_assets=False, engine=args.engine, clean_mode=not args.lecture_panel)` → 构造 agent + stray-dir 清理 + `output_dir=case_dir` → `inst.code_only_run(force=args.force_code_render)`,`ValueError/RuntimeError` 打 `❌` 并 `SystemExit(2)`,成功打印 `✅ [code_only] 无声片: <path>` 后 `SystemExit(0)`。

- [ ] **Step 4: 跑测试确认通过 + 真实 CLI 冒烟**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_code_only.py -v`
Expected: 全部 PASS
Run: `cd src && ../.venv/bin/python agent.py --code_only --case_dir /nonexistent 2>&1 | tail -1`
Expected: case dir 报错退出(守卫生效,无 LLM 调用)

- [ ] **Step 5: 提交**

```bash
git add src/agent.py gui/tests/test_code_only.py
git commit -m "feat(agent): --code_only CLI 早退分支(互斥守卫/--force_code_render)"
```

---

### Task 4: GUI「空白新建」按钮

**Files:**
- Modify: `gui/static/components/script-editor.js`(模板 :9-13 按钮行;setup 加 `createBlank`,与 `generate` 并列并在 return 导出)

**Interfaces:**
- Consumes: 既有 `draft` / `loadList()` / `open(name)`(name 含 `.json` 后缀)/ `PUT /api/scripts/{name}`(scripts.py:47)。
- Produces: 无(纯前端)。

- [ ] **Step 1: 模板加按钮**

`.row` 内「生成初稿」后加:`<button :disabled="!draft.name || genJob" @click="createBlank" title="不调 LLM,建一份空白讲稿手工编辑">空白新建</button>`

- [ ] **Step 2: 实现 `createBlank`**

```javascript
async function createBlank() {
  const name = draft.name.replace(/\.json$/, "");
  const body = { topic: draft.topic || name, target_audience: "高中生及以上、具备基本函数与坐标系知识",
                 sections: [{ id: "section_1", title: "第 1 节", lines: ["(写下第一句口播)"] }] };
  const r = await fetch("/api/scripts/" + encodeURIComponent(name),
    { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) { alert("创建失败: " + (await r.json()).detail); return; }
  draft.topic = ""; draft.name = "";
  await loadList(); await open(name + ".json");
}
```
并在 setup 的 return 列表加 `createBlank`。

- [ ] **Step 3: 语法检查 + 真浏览器验证**

Run: `node --check gui/static/components/script-editor.js`
Expected: 无输出(语法通过)
Run: `sh gui.sh` → 浏览器 讲稿工作台:
1. 文件名填 `blank-test`,点「空白新建」→ 列表出现、编辑器打开、占位行可见
2. 改写占位行为任意句 → 1.5s 自动保存提示「已保存」→ 刷新页面数据还在
3. 重名再点「空白新建」→ 覆盖(设计语义:创建或覆盖)
4. 不填文件名 → 按钮灰置

- [ ] **Step 4: 回归 + 提交**

Run: `cd gui && ../.venv/bin/python -m pytest tests/ -v`
Expected: 全套 PASS(含 test_router_scripts.py 的 PUT 语义)

```bash
git add gui/static/components/script-editor.js
git commit -m "feat(gui): 讲稿工作台空白新建按钮(零 LLM 手工建稿)"
```

---

### Task 5: E2E 真实渲染(manim 无 storyboard 场景 + 增量重跑)

**Files:**
- Test: `gui/tests/test_code_only_e2e.py`(新建;参照 `test_av_sync_e2e.py` 的真实 manim 渲染模式,标记 slow/需 manim)

**Interfaces:**
- Consumes: Task 1-3 全部;真实 `manim`/`ffmpeg`(monkeypatch 掉的都不 patch)。

- [ ] **Step 1: 写 E2E**

构造 tmp case:两个手写 `section_1.py` / `section_2.py`(纯 `Scene` 子类即可,各画一个 Circle/ Square 并 `wait`;`section_1.py` 顶部加 `LINE_FRAMES = [90, 90]` + `FRAME_END = 189`)、**不放** storyboard.json。沿用 Task 2 测试的 `TeachingVideoAgent.__new__` 构造模式(不经 `__init__`/`__main__`),**不 monkeypatch 任何东西**(真实 manim/ffmpeg),调 `code_only_run()` 断言:
1. `storyboard.json` 被合成(2 节数字序);
2. `_silent.mp4` 存在且 `ffprobe_duration` ≈ 两节时长和(±2s);
3. `timeline.json`:`section_1` 空 lecture_lines(合成 storyboard lines 为空)→ 不入册不崩;
4. 重跑 `code_only_run()`:manim 不再被调用(记录渲染前后两节 mp4 的 mtime 不变即为跳过)。

- [ ] **Step 2: 跑 E2E**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_code_only_e2e.py -v`
Expected: PASS(首次真实渲染,单节秒级)

- [ ] **Step 3: 全量回归**

Run: `cd gui && ../.venv/bin/python -m pytest tests/ -v`
Expected: 全套 PASS

- [ ] **Step 4: 提交**

```bash
git add gui/tests/test_code_only_e2e.py
git commit -m "test(e2e): code_only 无 storyboard 自动合成/无声合并/增量跳过"
```
