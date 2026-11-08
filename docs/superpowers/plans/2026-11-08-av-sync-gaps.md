# 音画同步缺口补齐实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 补齐需求.txt 四个音画同步缺口——Manim 语音帧预算、timeline.json 统一时间轴落盘、渲染后确定性时间检查、三引擎镜头原语。

**Architecture:** 全部为现有管线的增量:帧预算路径从 Blender/Remotion 泛化到 Manim;新增纯函数模块 `src/timeline.py` 负责时间轴构建/校验/合并;时间检查为 cv2/ffprobe 确定性闸门挂在 `render_section` 循环;镜头原语按「受约束语义原语」模式加进三引擎骨架。

**Tech Stack:** Python 3.13(.venv)、Manim CE 0.19、Blender 5.x(bpy 内联骨架)、Remotion(React/TSX 共享骨架)、edge-tts 共享缓存、pytest(gui/tests/)。

**Spec:** `docs/superpowers/specs/2026-11-08-av-sync-gaps-design.md`

## Global Constraints

- 一律用 `../.venv/bin/python -m pytest`(cwd=gui);慢测试标 `@pytest.mark.slow`。
- 管线代码(src/)不得 import pydantic/fastapi——timeline 校验纯手写。
- **提交纪律:工作树有未提交的纯净模式改动,每次提交只 `git add` 本任务 Files 清单内的路径,禁止 `git add -A`/`git add .`。**
- `frame_budget`/`narration_line_seconds`/`semantic_sample_indices` 既有函数不改语义,只复用。
- 本计划无 GUI 前端改动,不动 index.html 版本戳。
- 提交信息沿用仓库风格:`feat(...)`/`test(...)`,中文描述。

## Review Focus

本计划测试未覆盖、最可能咬人的五类输入/失败模式(执行者按此自查,不新增任务):

1. **讲稿行数与 storyboard 行数错位**(用户编辑过讲稿):`section_timing` 必须校验 `len(语音行)==len(section.lecture_lines)`,不一致回退固定 150 帧并告警——Task 1 有测试。
2. **TTS 预合成失败/无网**:回退 `(None, 150)`,timeline 跳过该 scene、时间检查跳过,不炸管线——Task 1/2 测试覆盖分支存在性。
3. **冻结检测假阳性**(纯净模式背景全静止,动画仅 0.2s 后才开始):双采样点(行首+25%)都静止才判冻结;失败仅一次重试机会防 token 烧穿——Task 3 用合成视频双向测试。
4. **Blender camera_move 与 autofit 互斥缺失**:用镜头原语后 autofit 不得覆盖相机——Task 5 源码契约断言。
5. **MovingCameraScene 迁移回归**(基类从 Scene 换掉影响网格/讲义栏模式):Task 4 慢测试真实渲染一次 CLEAN_MODE=True 骨架冒烟。

---

### Task 1: Manim 语音帧预算(agent 引擎门泛化 + stage3 prompt)

**Files:**
- Modify: `src/agent.py`(`generate_section_code` 约 540-590 行、新增 `section_timing` 方法)
- Modify: `src/prompts/stage3.py`(`get_prompt3_code` 增参)
- Test: `gui/tests/test_manim_budget.py`

**Interfaces:**
- Consumes: 既有 `narration_line_seconds(lines) -> [float]`、`frame_budget(secs) -> (frames, frame_end)`、`self._section_narration_lines(section)`。
- Produces: `TeachingVideoAgent.section_timing(section) -> tuple[list[int] | None, int]`;`self.section_timelines: dict[str, dict]`,值为 `{"lines": [str], "line_frames": [int] | None, "frame_end": int, "fps": int}`;`get_prompt3_code(regenerate_note, section, base_class, clean_mode=True, line_frames=None, frame_end=150)`。Task 2/3 消费 `section_timelines`。

- [ ] **Step 1: 写失败测试**

```python
"""Manim 帧预算:语音实测时长驱动时间窗,prompt 注入,行数错位回退。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from agent import RunConfig, Section, TeachingVideoAgent
from prompts import get_prompt3_code
from prompts.base_class import base_class

SECTION = Section(id="section_1", title="缓存命中", lecture_lines=["CPU 先查 L1", "命中直接返回"],
                  animations=["a1", "a2"])


class _FakeAgent:
    section_timelines = None  # 仅用类型;实际测试走 __new__ 绕过 __init__


def _agent_with_lines(narration_lines):
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig()
    inst.section_timelines = {}
    inst._section_narration_lines = lambda s: narration_lines
    return inst


def test_section_timing_from_tts(monkeypatch):
    import agent as A
    from pydub import AudioSegment
    silence = AudioSegment.silent(duration=2400, frame_rate=24000)
    monkeypatch.setattr(A, "narration_line_seconds", lambda lines: [2.4, 2.4])
    inst = _agent_with_lines(["CPU 先查 L1", "命中直接返回"])
    frames, frame_end = inst.section_timing(SECTION)
    assert frames == [41, 41]          # (2.4+0.35)*15 取整
    assert frame_end == 82 + 9         # sum + 0.6s*15


def test_section_timing_line_mismatch_falls_back(monkeypatch):
    import agent as A
    monkeypatch.setattr(A, "narration_line_seconds", lambda lines: [2.4])  # 少一行
    inst = _agent_with_lines(["只有一行"])
    frames, frame_end = inst.section_timing(SECTION)   # SECTION 有 2 行讲义行
    assert frames is None and frame_end == 150


def test_prompt3_manim_contains_timing_windows():
    p = get_prompt3_code("", SECTION, base_class, clean_mode=True,
                         line_frames=[41, 41], frame_end=91)
    assert "第 1 行" in p and "第 2 行" in p
    assert "0-41" in p and "41-82" in p            # 帧窗
    assert "frame_end=91" in p or "91" in p        # 总帧数注入
    assert "run_time" in p or "self.wait" in p     # 秒窗填充指引


def test_prompt3_manim_without_budget_no_timing_block():
    p = get_prompt3_code("", SECTION, base_class, clean_mode=True)
    assert "时间预算" not in p
```

- [ ] **Step 2: 跑测试确认失败**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_manim_budget.py -q`
Expected: FAIL——`section_timing` 不存在(AttributeError)、`get_prompt3_code` 不接受 `line_frames`(TypeError)。

- [ ] **Step 3: 实现**

`agent.py`:
- `TeachingVideoAgent.__init__` 增 `self.section_timelines = {}`(放在数据结构初始化区)。
- 新增方法(放在 `_section_narration_lines` 附近):

```python
def section_timing(self, section) -> tuple[list | None, int]:
    """TTS 预合成换算逐行帧预算(三引擎统一);行数错位/失败回退 (None, 150)。"""
    try:
        lines = self._section_narration_lines(section)
        if len(lines) != len(section.lecture_lines):
            print(f"⚠️ {section.id} 讲稿行数({len(lines)})与 storyboard({len(section.lecture_lines)})不一致,回退固定 150 帧")
            return None, 150
        return frame_budget(narration_line_seconds(lines))
    except Exception as e:
        print(f"⚠️ TTS 预合成失败({e}),回退固定 150 帧")
        return None, 150
```

- `generate_section_code` else 分支:删除 `if engine in ("blender", "remotion")` 门,统一 `line_frames, frame_end = self.section_timing(section)`;manim 分支传 `line_frames=line_frames, frame_end=frame_end`;分支末尾统一 `self.section_timelines[section.id] = {"lines": self._section_narration_lines(section) or list(section.lecture_lines), "line_frames": line_frames, "frame_end": frame_end, "fps": 15}`。

`stage3.py`:`get_prompt3_code` 增参;仿 `stage3_blender.py` 的 `timing_rule` 构造,manim 版输出秒+帧双单位(`第 {i+1} 行:{start/15:.1f}-{end/15:.1f}s(帧 {start}-{end})`),规则文本要求每行动画用 `run_time`/`self.wait` 落在自己窗内、全片总长 `frame_end/15` 秒;无 `line_frames` 时不注入该段(保持现状)。

- [ ] **Step 4: 跑测试确认通过**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_manim_budget.py -q`
Expected: PASS 4/4。

- [ ] **Step 5: 提交**

```bash
git add src/agent.py src/prompts/stage3.py gui/tests/test_manim_budget.py
git commit -m "feat(timing): manim 接入 TTS 帧预算,逐行时间窗注入 prompt(三引擎统一 section_timing)"
```

---

### Task 2: timeline.py 统一时间轴工件

**Files:**
- Create: `src/timeline.py`
- Modify: `src/agent.py`(`debug_and_fix_code` 渲染成功处挂钩,约 612-622 行)
- Test: `gui/tests/test_timeline.py`

**Interfaces:**
- Consumes: Task 1 的 `self.section_timelines[section_id]`、`self.engine`。
- Produces: `scene_entry(scene_id, title, lines, line_frames, frame_end, video=None) -> dict`;`build_timeline(engine, fps, scenes) -> dict`;`validate_timeline(t) -> list[str]`;`merge_scene(timeline_path, engine, fps, scene) -> None`。Task 7 消费 `validate_timeline` 做验收断言。

- [ ] **Step 1: 写失败测试**

```python
"""timeline.json:构建/校验/合并;违规必须全部报出。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from timeline import build_timeline, merge_scene, scene_entry, validate_timeline


def mk_scene(sid="scene_1", frames=(30, 40), frame_end=79, video="/v.mp4"):
    return scene_entry(sid, "标题", ["行一", "行二"], list(frames), frame_end, video=video)


def test_build_and_validate_ok():
    t = build_timeline("manim", 15, [mk_scene()])
    assert t["engine"] == "manim" and t["fps"] == 15 and t["resolution"] == "854x480"
    assert validate_timeline(t) == []
    s = t["scenes"][0]
    assert s["windows"][0] == {"start_frame": 0, "end_frame": 30, "start_s": 0.0, "end_s": 2.0}


def test_validate_reports_all_violations():
    bad = build_timeline("vue", 0, [mk_scene(frames=(0, 40), frame_end=30),
                                    mk_scene(sid="scene_1")])  # 引擎/fps/零帧/越界/重复 id
    v = validate_timeline(bad)
    for frag in ("engine", "fps", "帧数", "frame_end", "scene_id"):
        assert any(frag in msg for msg in v), v


def test_line_frame_length_mismatch_flagged():
    bad = scene_entry("s", "t", ["一行"], [10, 10], 20)
    assert any("行数" in m for m in validate_timeline(build_timeline("manim", 15, [bad])))


def test_merge_scene_roundtrip_and_replace(tmp_path):
    p = tmp_path / "timeline.json"
    merge_scene(p, "blender", 15, mk_scene("scene_1", (10, 10), 20))
    merge_scene(p, "blender", 15, mk_scene("scene_2", (10, 10), 20))
    merge_scene(p, "blender", 15, mk_scene("scene_1", (99,), 99))  # 覆盖 scene_1
    import json
    data = json.loads(p.read_text(encoding="utf-8"))
    assert [s["scene_id"] for s in data["scenes"]] == ["scene_1", "scene_2"]
    assert data["scenes"][0]["line_frames"] == [99]


def test_merge_scene_invalid_raises(tmp_path):
    p = tmp_path / "timeline.json"
    with pytest.raises(RuntimeError):
        merge_scene(p, "manim", 15, mk_scene(frames=(0, 5), frame_end=3))
```

- [ ] **Step 2: 跑测试确认失败**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_timeline.py -q`
Expected: FAIL——`ModuleNotFoundError: timeline`。

- [ ] **Step 3: 实现 `src/timeline.py`**

纯函数、stdlib only。要点:`scene_entry` 存 `scene_id/title/lines/line_frames/frame_end/video` + 生成 `windows`(前缀和,start_s/end_s 保留两位);`validate_timeline` 按 spec 规则逐条返回中文错误串(引擎白名单 manim/blender/remotion、fps>0、scene_id 唯一、lines 非空、`len(line_frames)==len(lines)`、每帧数≥1、`sum≤frame_end`、窗口末值≤frame_end);`merge_scene` 读旧(不存在则 `build_timeline` 空壳)→按 scene_id 替换或追加→校验非空则 `raise RuntimeError(violations)`→写回(ensure_ascii=False, indent=2)。

- [ ] **Step 4: agent 挂钩**

先补复用路径:`render_section` 开头(agent.py:932 附近,循环之前)加——

```python
if section_id not in self.section_timelines:
    try:
        line_frames, frame_end = self.section_timing(section)
        self.section_timelines[section_id] = {"lines": self._section_narration_lines(section) or list(section.lecture_lines),
                                              "line_frames": line_frames, "frame_end": frame_end, "fps": 15}
    except Exception:
        pass
```

(缓存命中时 `generate_section_code` 早退,`section_timelines` 不会被填——此兜底保证 timeline 不漏 scene。)

`debug_and_fix_code` 中注册 `self.section_videos[section_id]` 成功处,追加:

```python
timing = self.section_timelines.get(section_id)
if timing and timing.get("line_frames"):
    try:
        merge_scene(self.output_dir / "timeline.json", getattr(self.cfg, "engine", "manim"),
                    timing["fps"],
                    scene_entry(section_id, section_id, timing["lines"], timing["line_frames"],
                                timing["frame_end"], video=str(video_path)))
    except Exception as e:
        print(f"⚠️ timeline.json 写入失败({e})")
else:
    print(f"⚠️ {section_id} 无帧预算(回退模式),跳过 timeline 记录")
```

注意:`debug_and_fix_code` 签名只有 section_id,拿不到 title——用 section_id 作 title 即可(或从 storyboard 查,实现者二选一,校验不依赖 title)。

- [ ] **Step 5: 跑测试确认通过(含 Task 1 回归)**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_timeline.py tests/test_manim_budget.py -q`
Expected: PASS。

- [ ] **Step 6: 提交**

```bash
git add src/timeline.py src/agent.py gui/tests/test_timeline.py
git commit -m "feat(timeline): case 落盘 timeline.json(逐行时间窗+严格校验),渲染成功即合并"
```

---

### Task 3: 渲染后确定性时间检查(冻结帧 + 时长偏差)

**Files:**
- Modify: `src/agent.py`(模块级 `check_section_timing`、`render_section` 集成、`_write_timing`)
- Test: `gui/tests/test_timing_check.py`

**Interfaces:**
- Consumes: `semantic_sample_indices(n)`、`ffprobe_duration(path)`、Task 1 `section_timelines`、`extract_frames` 思路(自建抽帧,缩放 160×90)。
- Produces: `check_section_timing(video_path, line_frames, fps=15) -> {"ok": bool, "budget_s": float, "actual_s": float, "frozen": [int]}`。

- [ ] **Step 1: 造合成视频fixture 并写失败测试**

```python
"""时间检查:时长偏差 + 冻结帧(确定性,cv2/ffprobe,不进 VLM)。"""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from agent import check_section_timing


@pytest.fixture(scope="module")
def moving_video(tmp_path_factory):
    p = tmp_path_factory.mktemp("tv") / "moving.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", "testsrc=duration=6:size=320x180:rate=15", "-pix_fmt", "yuv420p", str(p)],
                   check=True)
    return str(p)


@pytest.fixture(scope="module")
def static_video(tmp_path_factory):
    p = tmp_path_factory.mktemp("tv") / "static.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", "color=c=red:size=320x180:rate=15:duration=6",
                    "-pix_fmt", "yuv420p", str(p)], check=True)
    return str(p)


def test_duration_mismatch_fails(moving_video):
    r = check_section_timing(moving_video, [15, 15], fps=15)   # 预算 2s,实测 6s
    assert r["ok"] is False and abs(r["actual_s"] - 6.0) < 0.3


def test_duration_match_passes(moving_video):
    r = check_section_timing(moving_video, [45, 45], fps=15)   # 预算 6s
    assert r["ok"] is True and r["frozen"] == []


def test_static_video_reports_frozen(static_video):
    r = check_section_timing(static_video, [45, 45], fps=15)   # 时长匹配但画面全静
    assert sorted(r["frozen"]) == [0, 1]
```

- [ ] **Step 2: 跑测试确认失败**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_timing_check.py -q`
Expected: FAIL——`check_section_timing` 不存在(ImportError)。

- [ ] **Step 3: 实现**

`agent.py` 模块级函数(放 `extract_frames` 后):

```python
def check_section_timing(video_path, line_frames, fps=15):
    """确定性时间检查:时长偏差 >max(2s,15%) 或采样行行首+25% 帧均与上一行中点帧
    无差异(缩放 160x90 灰度均值差 <1.5)判失败。返回 {"ok","budget_s","actual_s","frozen"}。"""
```

实现要点:cv2 打开一次;`frame_end=sum(line_frames)`;`budget_s=frame_end/fps`、`actual_s=ffprobe_duration(video_path)`;`ok_duration = abs(actual_s-budget_s) <= max(2.0, 0.15*budget_s)`;行起点=前缀和;冻结判定(缩放 160×90 灰度,均值绝对差 <1.5 判无差异):第 0 行比「本行行首帧 vs 本行 25% 处帧」,第 i>0 行比「上一行中点帧 vs 本行行首帧、本行 25% 处帧」,两采样点均无差异才计入 `frozen`;`ok = ok_duration and not frozen`。

`render_section` 集成:`debug_and_fix_code` 成功且 `success=True` 后:

```python
timing = self.section_timelines.get(section_id)
if timing and timing.get("line_frames") and not getattr(self, "_timing_retried", False):
    video = self.section_videos.get(section_id)
    result = check_section_timing(video, timing["line_frames"], timing["fps"])
    if not result["ok"]:
        print(f"⏱ {section_id} 时间检查未过:{result}(重生成一次)")
        self._timing_retried = True
        success = False
        continue
```

`_write_timing(section_id, result)`:`alignment.json` 存在则读,给该 section 字典补 `"timing": result` 后写回(失败吞异常打印)。`render_section` 最终返回前,若曾检查失败但被接受(`result` 非 ok 且已重试过)调用之。

- [ ] **Step 4: 跑测试确认通过 + 全量回归**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_timing_check.py -q && ../.venv/bin/python -m pytest tests/ -q -m "not slow"`
Expected: 新测试 3/3 PASS,全量无回归。

- [ ] **Step 5: 提交**

```bash
git add src/agent.py gui/tests/test_timing_check.py
git commit -m "feat(timing): 渲染后确定性时间检查(冻结帧+时长偏差),一次重试后落盘 alignment.json"
```

---

### Task 4: Manim 镜头原语(MovingCameraScene)

**Files:**
- Modify: `src/prompts/base_class.py`(基类字符串)
- Modify: `src/prompts/stage3.py`(POSITIONING METHODS 段增原语文档)
- Test: `gui/tests/test_manim_camera.py`

**Interfaces:**
- Produces: `TeachingScene(MovingCameraScene)`;`camera_focus(target, zoom=1.4, run_time=1.0)`(target: mobject / 网格串 'C3' / np.array);`camera_reset(run_time=1.0)`;`self._frame_w0`(setup_layout 记录初始 frame 宽)。

- [ ] **Step 1: 写失败测试**

```python
"""Manim 镜头原语:基类换 MovingCameraScene,camera_focus/reset 契约,prompt 有文档。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from agent import manim_base_source
from prompts import get_prompt3_code


def test_base_class_camera_primitives():
    src = manim_base_source(True)
    assert "MovingCameraScene" in src
    assert "def camera_focus(self, target" in src and "def camera_reset(self" in src
    assert 'isinstance(target, str)' in src          # 网格串解析
    assert "_frame_w0" in src


def test_prompt3_documents_camera():
    p = get_prompt3_code("", _section(), manim_base_source(True))
    assert "camera_focus" in p and "camera_reset" in p


def _section():
    from agent import Section
    return Section(id="section_1", title="t", lecture_lines=["a"], animations=["x"])
```

- [ ] **Step 2: 跑测试确认失败**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_manim_camera.py -q`
Expected: FAIL(基类仍是 Scene、无 camera 方法、prompt 无文档)。

- [ ] **Step 3: 实现**

`base_class.py` 字符串:类声明改 `class TeachingScene(MovingCameraScene):`;`setup_layout` 开头记 `self._frame_w0 = self.camera.frame.width`;新增:

```python
def camera_focus(self, target, zoom=1.4, run_time=1.0):
    if isinstance(target, str):
        target = self.grid[target]
    self.play(self.camera.frame.animate.move_to(target).set(width=self._frame_w0 / zoom),
              run_time=run_time)

def camera_reset(self, run_time=1.0):
    self.play(self.camera.frame.animate.move_to(ORIGIN).set(width=self._frame_w0),
              run_time=run_time)
```

注意:字符串内的 f-string 无关——base_class 是普通字符串,直接写死;`clean` 变体经 `CLEAN_MODE = True/False` 单行重写不受影响。`stage3.py` 在 POSITIONING METHODS 后追加镜头原语两行文档 + 一条可选规则「讲解焦点转移时可用 camera_focus/camera_reset」。

- [ ] **Step 4: 慢测试真实渲染冒烟(纯净模式骨架 + 镜头原语)**

在 `gui/tests/test_manim_camera.py` 追加 `@pytest.mark.slow` 测试:写驱动文件(`from manim import *` + manim_base_source(True) + Section1Scene 用 place_at_grid 放置对象 + camera_focus('C3') + camera_reset + wait),`manim -ql` 渲染,断言输出 mp4 存在且 ffprobe 时长 >1s。
Run: `../.venv/bin/python -m pytest tests/test_manim_camera.py -q`(含 slow)
Expected: PASS。

- [ ] **Step 5: 跑全量 + 提交**

Run: `../.venv/bin/python -m pytest tests/ -q -m "not slow"`
Expected: 无回归。

```bash
git add src/prompts/base_class.py src/prompts/stage3.py gui/tests/test_manim_camera.py
git commit -m "feat(camera): Manim 镜头原语 camera_focus/camera_reset(MovingCameraScene)"
```

---

### Task 5: Blender 镜头原语(camera_move + autofit 互斥)

**Files:**
- Modify: `src/blender_base.py`
- Modify: `src/prompts/stage3_blender.py`(PRIMITIVES_DOC 增条目)
- Test: `gui/tests/test_blender_camera.py`

**Interfaces:**
- Produces: `SceneCtx.camera_move(to, f0, f1, zoom=None)`(`to=(x,z)` 二元组;位置关键帧,`zoom` 给出时 ortho_scale 关键帧从当前值过渡);`SceneCtx._camera_authored` 标志;`_autofit_camera` 增 `self._camera_authored` 早退。

- [ ] **Step 1: 写失败测试**

```python
"""Blender 镜头原语:camera_move 关键帧 + _camera_authored 与 autofit 互斥。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent
from prompts import get_prompt3_code_blender


def test_blender_camera_primitive_contract():
    src = agent.BLENDER_BASE_SRC
    assert "def camera_move(self, to, f0, f1, zoom=None)" in src
    assert "self._camera_authored = True" in src
    assert "self._camera_authored" in src.split("def _autofit_camera")[1].split("def ")[0]  # autofit 早退
    assert "self._camera_authored = False" in src.split("def __init__")[1].split("def ")[0]  # 初始化


def test_blender_prompt_documents_camera():
    from agent import Section
    s = Section(id="section_1", title="t", lecture_lines=["a"], animations=["x"])
    p = get_prompt3_code_blender("", s, agent.blender_base_source(True), "media/out.mp4")
    assert "camera_move" in p
```

- [ ] **Step 2: 跑测试确认失败**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_blender_camera.py -q`
Expected: FAIL(无 camera_move)。

- [ ] **Step 3: 实现**

`blender_base.py`:`__init__` 增 `self._camera_authored = False`;`_autofit_camera` 首行改 `if PANEL_ON or self._camera_authored or not self._fit_pts: return`;关键帧助手区新增:

```python
def camera_move(self, to, f0, f1, zoom=None):
    """镜头移动(可选变焦)。to=(x,z);使用后禁用自适应取景(autofit)。"""
    self._camera_authored = True
    self.cam_ob.keyframe_insert("location", frame=f0)
    self.cam_ob.location.x, self.cam_ob.location.z = to[0], to[-1]
    self.cam_ob.keyframe_insert("location", frame=f1)
    if zoom is not None:
        self.cam.keyframe_insert("ortho_scale", frame=f0)
        self.cam.ortho_scale = zoom
        self.cam.keyframe_insert("ortho_scale", frame=f1)
```

`stage3_blender.py` PRIMITIVES_DOC 增一行:`ctx.camera_move((x, z), f0, f1, zoom=None)  # 镜头移动/变焦(用后 autofit 失效)`。

- [ ] **Step 4: 慢测试(扩展现有 blender 驱动)+ 全量回归**

在 `test_blender_camera.py` 加 `@pytest.mark.slow`:复用 `test_blender_base.py` 的驱动模式,追加 `ctx.camera_move((1.0, 0.5), 10, 40, zoom=12.0)`,断言渲染出片。
Run: `../.venv/bin/python -m pytest tests/test_blender_camera.py -q && ../.venv/bin/python -m pytest tests/ -q -m "not slow"`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/blender_base.py src/prompts/stage3_blender.py gui/tests/test_blender_camera.py
git commit -m "feat(camera): Blender 镜头原语 camera_move(位置/变焦关键帧,与 autofit 互斥)"
```

---

### Task 6: Remotion 镜头原语(Cam 变换组)

**Files:**
- Modify: `src/remotion/src/skeleton.tsx`
- Modify: `src/prompts/stage3_remotion.py`(API_DOC 增条目)
- Test: `gui/tests/test_remotion_camera.py`

**Interfaces:**
- Produces: `Cam` 组件——`<Cam t0 t1 x0 y0 z0 x1 y1 z1>{children}</Cam>`(x/y 画布坐标,z=缩放;以画布中心为支点,`interpolate(frame,[t0,t1],[0,1],clamp)` 插值,`transform=translate(W/2-cx*z, H/2-cy*z) scale(z)`)。

- [ ] **Step 1: 写失败测试**

```python
"""Remotion 镜头原语:Cam 变换组源码契约 + prompt 文档。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent
from prompts import get_prompt3_code_remotion


def test_skeleton_exports_cam():
    src = (Path(__file__).resolve().parent.parent.parent / "src" / "remotion" / "src" / "skeleton.tsx").read_text(encoding="utf-8")
    assert "export const Cam" in src
    assert "transform" in src and "scale" in src


def test_prompt_documents_cam():
    from agent import Section
    s = Section(id="section_1", title="t", lecture_lines=["a"], animations=["x"])
    p = get_prompt3_code_remotion("", s, "Section1Scene")
    assert "<Cam" in p
```

- [ ] **Step 2: 跑测试确认失败**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_remotion_camera.py -q`
Expected: FAIL(无 Cam)。

- [ ] **Step 3: 实现**

`skeleton.tsx` 在 Label 后追加:

```tsx
export const Cam: React.FC<{
  t0: number; t1: number; x0: number; y0: number; z0: number;
  x1: number; y1: number; z1: number; children?: React.ReactNode;
}> = ({ t0, t1, x0, y0, z0, x1, y1, z1, children }) => {
  const frame = useCurrentFrame();
  const k = interpolate(frame, [t0, t1], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const cx = x0 + (x1 - x0) * k, cy = y0 + (y1 - y0) * k, z = z0 + (z1 - z0) * k;
  return <g transform={`translate(${WIDTH / 2 - cx * z}, ${HEIGHT / 2 - cy * z}) scale(${z})`}>{children}</g>;
};
```

`stage3_remotion.py` API_DOC 增一行:`<Cam t0 t1 x0 y0 z0 x1 y1 z1>...</Cam> 镜头移动/变焦(包住动画元素,以画布中心为支点)`。

- [ ] **Step 4: 慢测试真实渲染**

在 `test_remotion_camera.py` 加 `@pytest.mark.slow`:仿 `test_remotion_base.py` 的 ENTRY,外层包 `<Cam t0={0} t1={20} x0={427} y0={240} z0={1} x1={480} y1={240} z1={1.4}>`,`remotion render` 出片并 ffprobe 时长正确。
Run: `../.venv/bin/python -m pytest tests/test_remotion_camera.py -q`
Expected: PASS。

- [ ] **Step 5: 全量回归 + 提交**

Run: `../.venv/bin/python -m pytest tests/ -q -m "not slow"`
Expected: 无回归。

```bash
git add src/remotion/src/skeleton.tsx src/prompts/stage3_remotion.py gui/tests/test_remotion_camera.py
git commit -m "feat(camera): Remotion 镜头原语 Cam 变换组(中心支点移动+缩放)"
```

---

### Task 7: 端到端验证(真实 Manim regen + timeline 验收)

**Files:**
- Test: `gui/tests/test_av_sync_e2e.py`(标 `@pytest.mark.slow`,真实 API + 渲染)
- Modify: `CLAUDE.md`(架构节补两行:Manim 帧预算泛化、timeline.json/时间检查)

**Interfaces:**
- Consumes: Task 1-3 全部产出;既有 `BM-MANIM_CLAUDE/0-三角形的世界从内角和到相似` case。

- [ ] **Step 1: 写 E2E 断言脚本(pytest,RED)**

```python
"""E2E:manim 真实重生成一节 → prompt 含时间窗 → 成片时长在容差内 → timeline.json 校验通过。"""
# 子进程跑:
#   cd src && ../.venv/bin/python agent.py --regen_section section_1 \
#     --case_dir CASES/BM-MANIM_CLAUDE/0-三角形的世界从内角和到相似 --no_feedback --engine manim
# 断言(渲染结束后):
#   1. exit 0 且 mp4 存在
#   2. timeline.json 存在,读入后 validate_timeline(...) == []
#   3. |ffprobe(成片) - frame_end/15| <= max(2.0, 0.15*budget)
# 注:时间窗进 prompt 的事实由 Task 1 单测保证,E2E 不重复解析 prompt。
```

- [ ] **Step 2: 运行 E2E**

Run: `../.venv/bin/python -m pytest tests/test_av_sync_e2e.py -q -m slow`(真实 DeepSeek+TTS+manim,约 2-4 分钟)
Expected: PASS;若时长超差,先看 `section_1.py` 是否遵守时间窗(LLM 违规属预期失败模式)——一次 regen 重跑,仍失败则调 prompt 规则措辞后重跑(记 Ruling)。

- [ ] **Step 3: 全量回归(含既有 slow 全跑一遍)+ 文档**

Run: `../.venv/bin/python -m pytest tests/ -q`(全部含 slow)
Expected: 全绿。
`CLAUDE.md` 架构节补:Manim 已接 TTS 帧预算(三引擎统一 `section_timing`);case 落盘 `timeline.json`(校验在 `src/timeline.py`);渲染后时间检查(冻结帧+时长)记入 alignment.json。

- [ ] **Step 4: 提交**

```bash
git add gui/tests/test_av_sync_e2e.py CLAUDE.md
git commit -m "test(e2e): 音画同步端到端验收(manim 帧预算+timeline 校验+时长容差)"
```
