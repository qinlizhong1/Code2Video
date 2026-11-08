# 人工审核工作台 + 时间轴四层分离实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 落地需求_1 采纳项——时间数据四层分离(audio_actual/words/manual)、免 LLM 快速重渲(retime)、分镜审核增强(编辑+状态+指令注入)、多轨时间轴 GUI、词级时间戳与 Critic 置信度。

**Architecture:** 数据层扩展 `src/timeline.py` 与 postprocess 回写;渲染调整走两条路——override→regen(LLM,通用)与常量改写→直渲染(免 LLM,Remotion 原生/Manim+Blender 靠 codegen 常量契约);GUI 在作品库详情页加审核表单与时间轴卡片(新组件,无构建链自绘)。

**Tech Stack:** Python 3.13(.venv)、edge-tts 7.3.1(WordBoundary)、ffmpeg 波形、FastAPI+Vue3 本地 vendor、pytest。

**Spec:** `docs/superpowers/specs/2026-11-08-review-studio-design.md`

## Global Constraints

- 测试 `cd gui && ../.venv/bin/python -m pytest`;慢测试 `@pytest.mark.slow`。
- **Python 3.13 已移除 `audioop`**——波形峰值用 ffmpeg 输出 s16le PCM + `struct` 自行分桶,禁止 import audioop。
- TTS 缓存键算法两侧逐字节一致的红线不动;`tts_line_cached`/`trim_silence` 既有签名不破坏(agent.py 在用),新能力走新函数。
- 前端改动必须升 `index.html ?v=`;新组件文件需在 index.html 加 script 标签。
- 提交只 `git add` 本任务 Files 清单内路径。
- 上一计划的 `section_timing`/`check_section_timing`/`merge_scene` 语义不改,只扩展。

## Review Focus

1. **overrides 过期**(改讲稿后行数变了)→ 保存与消费两侧都校验行数,过期作废+告警——T1/T6 测试。
2. **LLM 不守常量契约**(Manim/Blender 硬编码秒数)→ codegen 守卫拦截走既有重试;retime 时代码无常量→报错提示走 regen——T3/T4 测试。
3. **词边界换算**(offset 单位 100ns、裁剪 head_ms 补偿符号)→ 纯函数单测锁定——T2。
4. **拖拽实现失败风险**(无构建链前端)→ ±帧数输入框先于拖拽手柄可用,拖拽是增强——T7 验收以输入框路径为准。
5. **retime 与 timeline/overrides 不一致** → retime 后以新帧表重算 windows 并写 manual=true;override 文件同步——T4 测试。

---

### Task 1: timeline.py v2 数据层(四层时间 + overrides)

**Files:**
- Modify: `src/timeline.py`
- Modify: `src/agent.py`(`section_timing` 读 override)
- Test: `gui/tests/test_timeline_v2.py`

**Interfaces:**
- Produces(T2/T4/T6 消费):`record_audio_actual(timeline_path, scene_id, per_line: list[tuple], final_s: float, words=None) -> bool`(per_line=[(start_s,end_s)];engine/fps 从既有 timeline.json 读、缺省 manim/15;scene 不在册返回 False 不创建);`load_overrides(case_dir) -> dict`;`save_override(case_dir, section_id, line_frames: list, n_lines: int, note="") -> None`(行数不符 raise ValueError);`scene_entry(..., manual=False)` 增 manual。
- `section_timing` 职责裁定(消除歧义):命中合法 override 时**直接写入** `self.section_timelines[section.id] = {"lines", "line_frames":override, "frame_end":sum+9, "fps":15, "manual":True}` 再照常返回;`generate_section_code` 末尾的后置存储无条件执行但**保留 manual 键**:`d = self.section_timelines.get(section.id, {}); ... ; d["manual"] = d.get("manual", False); self.section_timelines[section.id] = d`(即 override 的 line_frames 会被 TTS 结果覆盖是 bug,因此后置存储仅在 `not d.get("manual")` 时写入 line_frames,manual 时只补 lines/frame_end 之外的键)。

- [ ] **Step 1: 写失败测试**

```python
"""timeline v2:audio_actual/words/manual 字段 + overrides 读写 + section_timing 优先级。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent
from agent import RunConfig, Section, TeachingVideoAgent
from timeline import (load_overrides, merge_scene, record_audio_actual,
                      save_override, scene_entry)


def _mk_timeline(tmp_path):
    p = tmp_path / "timeline.json"
    merge_scene(p, "manim", 15, scene_entry("section_1", "t", ["a", "b"], [30, 40], 70))
    return p


def test_record_audio_actual_merges(tmp_path):
    p = _mk_timeline(tmp_path)
    words = [[{"t": "CPU", "s": 0.1, "e": 0.4}], [{"t": "L1", "s": 0.0, "e": 0.3}]]
    ok = record_audio_actual(p, "section_1", [(0.0, 2.1), (2.45, 5.3)], 5.9, words=words)
    assert ok is True
    s = json.loads(p.read_text(encoding="utf-8"))["scenes"][0]
    assert s["audio_actual"][1] == {"start_s": 2.45, "end_s": 5.3, "dur_s": 2.85}
    assert s["visual_actual_s"] == 5.9
    assert s["words"][0][0]["t"] == "CPU"


def test_record_audio_actual_skips_unknown_scene(tmp_path):
    p = _mk_timeline(tmp_path)
    assert record_audio_actual(p, "section_9", [(0, 1)], 1.0) is False


def test_override_roundtrip_and_guard(tmp_path):
    save_override(tmp_path, "section_1", [20, 30], n_lines=2, note="人工")
    assert load_overrides(tmp_path) == {"section_1": {"line_frames": [20, 30], "note": "人工"}}
    import pytest
    with pytest.raises(ValueError):
        save_override(tmp_path, "section_1", [20], n_lines=2)


def test_section_timing_prefers_override(monkeypatch, tmp_path):
    monkeypatch.setattr(agent, "narration_line_seconds", lambda lines: [2.4, 2.4])
    save_override(tmp_path, "section_1", [20, 30], n_lines=2)
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig(); inst.output_dir = tmp_path; inst.section_timelines = {}
    inst._section_narration_lines = lambda s: ["a", "b"]
    sec = Section(id="section_1", title="t", lecture_lines=["a", "b"], animations=["x"])
    frames, frame_end = inst.section_timing(sec)
    assert frames == [20, 30] and frame_end == 50
    inst.section_timelines[sec.id]["manual"] is True
```

- [ ] **Step 2: 确认失败**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_timeline_v2.py -q`
Expected: FAIL——新函数不存在、manual 未透传。

- [ ] **Step 3: 实现**

`timeline.py`:`record_audio_actual(timeline_path, scene_id, per_line, final_s, words=None)`——engine/fps 从文件读(缺省 manim/15),定位 scene(不在册 return False),写 `audio_actual`(dur_s=end-start)/`visual_actual_s`/可选 `words`,复用 `validate_timeline` 后写回;`load_overrides`/`save_override`(文件名 `timeline_overrides.json`,save 时校验 `len(line_frames)==n_lines`);`scene_entry` 增 `manual` 键。
`agent.py section_timing`:开头 `ov = load_overrides(self.output_dir).get(section.id)`;命中且 `len(ov["line_frames"])==len(lines)`→打印「采用人工 override」、写入 `self.section_timelines[section.id]`(manual=True)并返回 `(list(ov["line_frames"]), sum(ov["line_frames"]) + round(0.6 * 15))`;否则走既有 TTS 路径。`generate_section_code` 末尾后置存储改为:`d = dict(self.section_timelines.get(section.id) or {}); d.update({"lines": ..., "frame_end": frame_end, "fps": 15}); d.setdefault("line_frames", line_frames); self.section_timelines[section.id] = d`(manual 命中时 line_frames 不被 TTS 结果覆盖)。

- [ ] **Step 4: 跑通过 + 全量**

Run: `../.venv/bin/python -m pytest tests/test_timeline_v2.py tests/test_timeline.py -q && ../.venv/bin/python -m pytest tests/ -q -m "not slow"`
Expected: PASS,无回归。

- [ ] **Step 5: 提交**

```bash
git add src/timeline.py src/agent.py gui/tests/test_timeline_v2.py
git commit -m "feat(timeline): 四层时间分离(audio_actual/words/manual)+ overrides 读写,section_timing 优先人工调整"
```

---

### Task 2: postprocess 词级时间戳 + audio_actual 回写

**Files:**
- Modify: `src/postprocess_voice.py`
- Test: `gui/tests/test_words_timestamps.py`

**Interfaces:**
- Produces:`trim_silence_timed(seg, ...) -> (seg, head_ms)`(`trim_silence` 委托);`tts_line_words(text, voice, out_path, cache_dir=None) -> list[{"t","s","e"}]`(缓存 `{key}.words.json` 与 mp3 同键);`compensate_words(words, head_ms) -> list`;`build_section_audio` 返回值增第 4 元素 `words_per_line`;main 循环调 `record_audio_actual`。

- [ ] **Step 1: 写失败测试**

```python
"""词级时间戳:偏移补偿/缓存回读/回写 timeline;音频合成本身走 slow 真网测试。"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from postprocess_voice import compensate_words, trim_silence_timed
from timeline import merge_scene, record_audio_actual, scene_entry


def _seg_with_head(head_ms, total_ms=2000):
    from pydub import AudioSegment
    from pydub.generators import Sine
    tone = Sine(440).to_audio_segment(duration=total_ms - head_ms).apply_gain(-6)
    return AudioSegment.silent(duration=head_ms) + tone


def test_trim_silence_timed_reports_head():
    seg, head_ms = trim_silence_timed(_seg_with_head(300))
    assert abs(head_ms - (300 - 80)) <= 60      # margin 80ms
    assert abs(len(seg) - (2000 - 300)) <= 120  # 尾部无静音


def test_compensate_words_shifts_by_head():
    words = [{"t": "CPU", "s": 0.25, "e": 0.5}]
    out = compensate_words(words, head_ms=220)
    assert abs(out[0]["s"] - 0.03) < 0.01 and out[0]["t"] == "CPU"


def test_record_audio_actual_writes_words(tmp_path):
    p = tmp_path / "timeline.json"
    merge_scene(p, "manim", 15, scene_entry("s1", "t", ["a"], [30], 39))
    record_audio_actual(p, "s1", [(0.0, 2.0)], 2.2,
                        words=[[{"t": "a", "s": 0.1, "e": 1.9}]])
    assert json.loads(p.read_text(encoding="utf-8"))["scenes"][0]["words"][0][0]["t"] == "a"


@pytest.mark.slow
def test_tts_line_words_real(tmp_path):
    from postprocess_voice import tts_line_words
    out = tmp_path / "w.mp3"
    words = tts_line_words("CPU 首先检查 L1 Cache", "zh-CN-XiaoxiaoNeural", out)
    assert out.exists() and out.stat().st_size > 2000
    assert any(w["t"] and "CPU" in w["t"] or w["t"] == "CPU" for w in words), words
    assert all(w["e"] > w["s"] >= 0 for w in words)
    # 二次调用走词表缓存
    again = tts_line_words("CPU 首先检查 L1 Cache", "zh-CN-XiaoxiaoNeural", tmp_path / "w2.mp3",
                           cache_dir=tmp_path)
    assert again == tts_line_words("CPU 首先检查 L1 Cache", "zh-CN-XiaoxiaoNeural",
                                   tmp_path / "w3.mp3", cache_dir=tmp_path)
```

- [ ] **Step 2: 确认失败**

Run: `../.venv/bin/python -m pytest tests/test_words_timestamps.py -q -m "not slow"`
Expected: FAIL——`trim_silence_timed`/`compensate_words` 不存在。

- [ ] **Step 3: 实现**

- `trim_silence_timed`:复用 `detect_leading_silence` 逻辑,返回 `(trimmed, start_ms)`;`trim_silence` 改为一行委托(签名不变)。
- `tts_line_words`:优先缓存(`{key}.mp3` 且 `{key}.words.json` 都在→copy+读 json);否则 `edge_tts.Communicate(text, voice, boundary="WordBoundary")`(**7.3.1 默认 SentenceBoundary,必须显式传**)逐 `stream()` 消费:`chunk["type"]=="audio"` 累积写 mp3,`"WordBoundary"` 收 `(chunk["text"], chunk["offset"]/1e7, (chunk["offset"]+chunk["duration"])/1e7)`(dict chunk,offset 单位 100ns);双写缓存。
- `build_section_audio`:`tts_line_cached`→`tts_line_words`(cache_dir 透传),`trim_silence`→`trim_silence_timed`,逐行 `compensate_words`;返回 `(wav, timeline, total_ms, words_per_line)`;`process_section` 透传 words 并在返回值加一元。
- main 循环:每节 `process_section` 后调 `record_audio_actual(case_dir/"timeline.json", "manim", 15, sid, per_line秒, final_s, words=words)`——engine 写死不对:从 case 的 timeline.json 读 engine(缺省 manim);返回 False 打印「timeline 无此节,跳过回写」。

- [ ] **Step 4: 跑通过(含 slow 真网)+ 全量**

Run: `../.venv/bin/python -m pytest tests/test_words_timestamps.py -q && ../.venv/bin/python -m pytest tests/ -q -m "not slow"`
Expected: PASS(slow 一项真网跑 edge-tts);既有 `test_tts_cache`/`test_manim_budget` 无回归(`trim_silence` 委托不破坏)。

- [ ] **Step 5: 提交**

```bash
git add src/postprocess_voice.py gui/tests/test_words_timestamps.py
git commit -m "feat(words): edge-tts WordBoundary 词级时间戳(裁剪偏移补偿)+ postprocess 回写 audio_actual/words"
```

---

### Task 3: codegen 常量契约(Manim/Blender)+ 守卫

**Files:**
- Modify: `prompts/stage3.py`、`prompts/stage3_blender.py`
- Modify: `src/agent.py`(`code_has_line_frames_constant` + 守卫)
- Test: `gui/tests/test_constant_contract.py`

**Interfaces:**
- Produces(T4 消费):`code_has_line_frames_constant(code, line_frames) -> bool`(容忍空格差异);`rewrite_line_frames_constant(code, new_frames) -> str`(T4 用,此处一并实现+测试)。
- 契约文本:Manim 顶部 `LINE_FRAMES = [...]`、`FRAME_END = N`、`FPS = 15`,窗口秒用 `sum(LINE_FRAMES[:i])/FPS` 表达式推导;Blender 同常量,块起帧用累加变量 `acc` 推导。

- [ ] **Step 1: 写失败测试**

```python
"""常量契约:prompt 要求 + 代码守卫 + 常量改写。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent
from agent import Section
from prompts import get_prompt3_code, get_prompt3_code_blender
from prompts.base_class import base_class

SEC = Section(id="section_1", title="t", lecture_lines=["a", "b"], animations=["x"])


def test_prompt3_manim_constant_contract():
    p = get_prompt3_code("", SEC, base_class, line_frames=[30, 40], frame_end=79)
    assert "LINE_FRAMES" in p and "FRAME_END" in p
    assert "sum(LINE_FRAMES" in p            # 表达式推导要求


def test_prompt3_blender_constant_contract():
    p = get_prompt3_code_blender("", SEC, agent.blender_base_source(True), "media/o.mp4",
                                 line_frames=[30, 40], frame_end=79)
    assert "LINE_FRAMES" in p and "FRAME_END" in p


def test_code_has_line_frames_constant():
    good = "class S(TeachingScene):\n    LINE_FRAMES = [30, 40]\n    FRAME_END = 79\n"
    assert agent.code_has_line_frames_constant(good, [30, 40]) is True
    spaces = "LINE_FRAMES  =  [30, 40]"
    assert agent.code_has_line_frames_constant(spaces, [30, 40]) is True
    wrong = "LINE_FRAMES = [1, 2]"
    assert agent.code_has_line_frames_constant(wrong, [30, 40]) is False
    none_ = "x = 1"
    assert agent.code_has_line_frames_constant(none_, [30, 40]) is False


def test_rewrite_line_frames_constant():
    code = "LINE_FRAMES = [30, 40]\nFRAME_END = 79\nFPS = 15\n"
    out = agent.rewrite_line_frames_constant(code, [50, 60])
    assert "LINE_FRAMES = [50, 60]" in out and "FRAME_END = 119" in out  # 110+0.6*15 尾巴
    tsx = "const LINE_FRAMES = [30, 40];"
    out2 = agent.rewrite_line_frames_constant(tsx, [50, 60])
    assert "const LINE_FRAMES = [50, 60];" in out2
```

- [ ] **Step 2: 确认失败** → `../.venv/bin/python -m pytest tests/test_constant_contract.py -q`(全 FAIL)

- [ ] **Step 3: 实现**

- 两 prompt 的 timing 段:预算表前加「必须在代码顶部逐字定义 `LINE_FRAMES = {list}` 与 `FRAME_END = {frame_end}`(Manim 另加 `FPS = 15`),所有窗口时间/帧用表达式从常量推导,禁止硬编码」。
- `agent.py` 模块级:`code_has_line_frames_constant`(构造 `LINE_FRAMES\s*=\s*\[{空格容忍列表}\]` 正则)、`rewrite_line_frames_constant`(替换 LINE_FRAMES 行;`FRAME_END = sum(new)+9`;tsx 的 `const LINE_FRAMES = [...]` 与 `durationInFrames={N}` 一并替换)。
- `generate_section_code` 提取代码后、写文件前:`if line_frames and engine in ("manim", "blender") and not code_has_line_frames_constant(code, line_frames): print(⚠️ 常量契约缺失); return ""`(走既有重试)。

- [ ] **Step 4: 跑通过 + 全量** → 新 4 项 + `tests/` not slow 全绿(`test_manim_budget` 的 prompt 断言不与新文本冲突)。

- [ ] **Step 5: 提交**

```bash
git add prompts/stage3.py prompts/stage3_blender.py src/agent.py gui/tests/test_constant_contract.py
git commit -m "feat(retime): codegen 常量契约(LINE_FRAMES/FRAME_END)+ 守卫 + 常量改写器"
```

---

### Task 4: retime_section(免 LLM 快速重渲)+ CLI

**Files:**
- Modify: `src/agent.py`
- Test: `gui/tests/test_retime.py`

**Interfaces:**
- Consumes: T1 overrides、T3 改写器、既有 `render_section_cmd`/`clear_stale_output`/`check_section_timing`/`merge_scene`。
- Produces(T6 消费):`TeachingVideoAgent.retime_section(section_id, new_frames) -> Path`(成片路径;代码无契约 raise ValueError);CLI `--retime_section X --line_frames "30,40"`。

- [ ] **Step 1: 写失败测试**

```python
"""retime:契约改写后直渲染路径(渲染本身由 E2E 覆盖,此处测编排逻辑)。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent
from agent import RunConfig, TeachingVideoAgent


def _agent(tmp_path, monkeypatch, renders_ok=True):
    inst = TeachingVideoAgent.__new__(TeachingVideoAgent)
    inst.cfg = RunConfig(); inst.output_dir = tmp_path
    inst.section_timelines = {}; inst.section_videos = {}
    inst._timing_retried = set(); inst.learning_topic = "t"
    (tmp_path / "storyboard.json").write_text(
        '{"sections": [{"id": "section_1", "title": "t", "lecture_lines": ["a", "b"], '
        '"animations": ["x"]}], "topic": "t"}', encoding="utf-8")
    (tmp_path / "section_1.py").write_text(
        "LINE_FRAMES = [30, 40]\nFRAME_END = 79\nFPS = 15\n# anim\n", encoding="utf-8")
    def fake_run(cmd, **kw):
        class R: returncode = 0 if renders_ok else 1; stdout = ""; stderr = ""
        out = tmp_path / "media/videos/section_1/480p15/Section1Scene.mp4"
        if renders_ok:
            out.parent.mkdir(parents=True); out.write_bytes(b"\x00" * 3000)
        return R()
    monkeypatch.setattr(agent.subprocess, "run", fake_run)
    monkeypatch.setattr(agent, "check_section_timing",
                        lambda v, f, fps=15: {"ok": True, "budget_s": 8, "actual_s": 8, "frozen": []})
    return inst


def test_retime_rewrites_and_records(tmp_path, monkeypatch):
    inst = _agent(tmp_path, monkeypatch)
    video = inst.retime_section("section_1", [50, 60])
    assert video and video.exists()
    assert "LINE_FRAMES = [50, 60]" in (tmp_path / "section_1.py").read_text(encoding="utf-8")
    from timeline import load_overrides
    assert load_overrides(tmp_path)["section_1"]["line_frames"] == [50, 60]
    import json
    tl = json.loads((tmp_path / "timeline.json").read_text(encoding="utf-8"))
    assert tl["scenes"][0]["manual"] is True and tl["scenes"][0]["line_frames"] == [50, 60]


def test_retime_without_contract_raises(tmp_path, monkeypatch):
    inst = _agent(tmp_path, monkeypatch)
    (tmp_path / "section_1.py").write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="契约"):
        inst.retime_section("section_1", [50, 60])


def test_cli_retime_args(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["agent.py", "--knowledge_point", "x",
                                      "--retime_section", "section_1",
                                      "--case_dir", "/tmp/c", "--line_frames", "30,40"])
    a = agent.build_and_parse_args()
    assert a.retime_section == "section_1" and a.line_frames == "30,40"
```

- [ ] **Step 2: 确认失败** → FAIL(retime_section/CLI 参数不存在)。

- [ ] **Step 3: 实现**

`retime_section`:
```python
def retime_section(self, section_id, new_frames):
    """免 LLM 快速重渲:改写常量→直渲染→时间检查→timeline(manual)→overrides。"""
```
流程:storyboard 定位 section、`len(new_frames)==len(lecture_lines)` 校验;`section_code_file` 读代码,`code_has_line_frames_constant` 不符→`raise ValueError("代码缺少 LINE_FRAMES 常量契约,请改用重生成")`;`rewrite_line_frames_constant` 写回;`clear_stale_output`;`render_section_cmd`(remotion 需先 `stage_remotion_entry`);`subprocess.run`(cwd 对应,timeout 600);找产物 mp4 失败→`raise RuntimeError(stderr 尾部)`;`check_section_timing`(不阻塞,结果打印);`merge_scene(scene_entry(..., manual=True, frame_end=sum+9))`;`save_override`;返回 video Path。
CLI:`--retime_section`/`--line_frames` 参数;main 里分支仿 `--regen_section`(PATH 补 venv、构造 agent、调 retime_section 后 SystemExit)。

- [ ] **Step 4: 跑通过 + 全量** → 新 3 项 + not slow 全绿。

- [ ] **Step 5: 提交**

```bash
git add src/agent.py gui/tests/test_retime.py
git commit -m "feat(retime): --retime_section 免 LLM 快速重渲(常量改写+直渲染+timeline/override 落盘)"
```

---

### Task 5: A 区后端(storyboard 编辑 + regen 指令注入)

**Files:**
- Modify: `src/agent.py`(`--instruction`/RunConfig.regen_instruction/注入)
- Modify: `gui/routers/cases.py`(PUT storyboard)、`gui/routers/jobs.py`(regen body 增 instruction)、`gui/cases.py`(case_detail 透传 review_status)
- Test: `gui/tests/test_storyboard_review.py`

**Interfaces:**
- Produces(T7 消费):`PUT /api/cases/storyboard`;regen 请求体 `{case_dir, section_id, instruction?, lecture_panel?}`;`GET /api/cases/detail` 的 section 增 `review_status`;`build_instruction_note(instruction) -> str`(「人工指令:…」模板,agent 注入 regenerate_note 前缀)。

- [ ] **Step 1: 写失败测试**(仿 `test_router_jobs.py` 的 client fixture 造 case)

```python
"""A 区:storyboard patch 持久化 + regen 指令进命令行 + 注入模板。"""
# client fixture 复用 test_router_jobs 的 CASE 结构(storyboard.json 已有)
# 1) PUT /api/cases/storyboard {case_dir, section_id, patch:{animations:[...], review_status:"approved"}}
#    → 200;重读 storyboard.json 断言已写入;patch 含非法字段(如 lines)→ 400
# 2) POST /api/jobs/regen {..., "instruction": "突出 L1 而非主板"} → cmd 含 ["--instruction", "突出 L1 而非主板"]
# 3) agent.build_instruction_note("突出 L1") 以 "人工指令" 开头
# 4) GET /api/cases/detail → sections[0]["review_status"] == "approved"
```

- [ ] **Step 2: 确认失败** → FAIL(404 路由不存在/字段缺失)。

- [ ] **Step 3: 实现**

- `agent.py`:`build_instruction_note(instruction)`;RunConfig 增 `regen_instruction: str = ""`;`generate_section_code` 里 `regenerate_note = build_instruction_note(...)+regenerate_note if 命中`;CLI `--instruction` 并在 regen 分支构造 cfg 时传入。
- `routers/cases.py`:`PUT /storyboard`——`_resolve_case` 护栏;只允许 patch `title/animations/review_status`(animations 校验为非空 str 列表;review_status ∈ {pending,approved,rejected});原子写回 storyboard.json。
- `routers/jobs.py` regen:`if body.get("instruction"): cmd += ["--instruction", body["instruction"]]`。
- `cases.py case_detail`:sections dict 增 `"review_status": sec.get("review_status", "pending")`。

- [ ] **Step 4: 跑通过 + 全量** → 新测试 + not slow 全绿。

- [ ] **Step 5: 提交**

```bash
git add src/agent.py gui/routers/cases.py gui/routers/jobs.py gui/cases.py gui/tests/test_storyboard_review.py
git commit -m "feat(review): storyboard 可编辑(animations/review_status)+ regen 自然语言指令注入"
```

---

### Task 6: B 区后端(timeline 聚合 + 波形 + override/retime 端点)

**Files:**
- Create: `gui/waveform.py`
- Modify: `gui/routers/cases.py`(GET /cases/timeline、POST /cases/timeline-override)、`gui/routers/jobs.py`(POST /jobs/retime)
- Test: `gui/tests/test_timeline_router.py`

**Interfaces:**
- Produces(T7 消费):`GET /api/cases/timeline?path=` → `{timeline, overrides, srt:[{i,start,end,text}], peaks:[...], final_video}`;`POST /api/cases/timeline-override` body `{case_dir, section_id, line_frames, note?}`;`POST /api/jobs/retime` body 同前+可选 instruction 不支持(纯 retime)。
- `waveform.py`:`peaks(video_path: Path, cache_path: Path, buckets_per_s=10) -> list[int]`(0-100;ffmpeg `-f s16le -ac 1 -ar 8000` pipe + struct 分桶 RMS;**禁 audioop**)。

- [ ] **Step 1: 写失败测试**

```python
# fixture:ffmpeg 造 2s testsrc 带正弦音轨的 mp4 + timeline.json + .zh.srt
# 1) waveform.peaks:返回长度==duration*buckets_per_s,值域 [0,100],缓存文件第二次直接读
# 2) GET /api/cases/timeline → 200,四键齐全,srt 解析出条目,peaks 非空
# 3) POST /api/cases/timeline-override 合法 → overrides 文件落盘;行数不符 → 400
# 4) POST /api/jobs/retime → cmd 含 --retime_section/--line_frames/mutex=pipeline
```

- [ ] **Step 2: 确认失败** → FAIL(模块/路由不存在)。

- [ ] **Step 3: 实现**

- `waveform.py`:subprocess ffmpeg 转 PCM 流式读,`struct.iter_unpack` 按 `8000/buckets_per_s` 样本分桶,RMS→0-100 取整;结果 json 缓存(cache_path 存在直接读)。
- `GET /timeline`:timeline.json 缺省给 `{}`;srt 用简单正则解析;peaks 来源=成片(final_video)存在则用之,否则首个 section 视频;都无则 `[]`。
- `POST /timeline-override`:读 storyboard 行数校验→`timeline.save_override`(cases_root 拼路径,护栏)。
- `POST /jobs/retime`:cmd `[venv_py, agent.py, --retime_section, sid, --case_dir, case, --line_frames, ",".join(map(str,line_frames))]`,mutex="pipeline"。

- [ ] **Step 4: 跑通过 + 全量** → 新测试 + not slow 全绿。

- [ ] **Step 5: 提交**

```bash
git add gui/waveform.py gui/routers/cases.py gui/routers/jobs.py gui/tests/test_timeline_router.py
git commit -m "feat(timeline-gui): timeline 聚合端点(波形/srt/overrides)+ override 保存 + retime 任务"
```

---

### Task 7: 前端(分镜审核表单 + 多轨时间轴卡片)

**Files:**
- Create: `static/components/timeline-view.js`
- Modify: `static/components/library-page.js`(详情挂 <timeline-view>)、`static/app.js`(`app.component("timeline-view", TimelineView)` 全局注册,与既有四页一致)、`static/index.html`(script 标签 + ?v= 升版本)
- Test: 人工冒烟 + `node --check`(无构建链前端纪律;真实 DOM 冒烟后补记)

**Interfaces:**
- Consumes: T5 `detail` 的 review_status/animations、PUT storyboard、regen instruction;T6 GET timeline/POST override/POST retime;既有 cases-media 视频流。

- [ ] **Step 1: timeline-view.js 组件**

结构:props 无(组件内 fetch `detail.path` 相关端点);两块——
A. 分节审核表单(每节:animations textarea、review_status select、instruction input、「💾 保存描述/状态」(PUT storyboard)、「▶ 带指令重生成」(POST regen));
B. 时间轴卡片(canvas 波形自绘 + 字幕条 + 事件行段;行段显示帧数;每行段「±帧」数字输入 + 「存为 override」(POST timeline-override)+「⚡ 快速重渲」(POST retime job,跳生成任务页看进度)+「逐句播放」(video.currentTime=行 audio_actual.start,监听 timeupdate 到 end 暂停))。
规范:setup() return 全量模板引用(历史坑);`node --check` 过;index.html 加 `<script src="/components/timeline-view.js?v=...">` 并整体升 ?v=。

- [ ] **Step 2: library-page.js 挂载**

详情页在分节卡片下方 `<timeline-view v-if="detail"></timeline-view>`(组件全局注册方式与既有四页一致——app.js 的组件挂载方式先读再接)。

- [ ] **Step 3: 人工冒烟**

`sh gui.sh` 起服务,用 BM-MANIM 案例走:保存 animations/状态→重开详情仍在;时间轴波形/字幕/事件渲染;改一行 +15 帧→存 override→快速重渲→任务页完成→回详情时间轴行窗变化;逐句播放起止正确。结果(含截图路径)记录进 ledger。**测不了的真实 DOM 行为要如实声明。**

- [ ] **Step 4: 提交**

```bash
git add gui/static/components/timeline-view.js gui/static/components/library-page.js gui/static/index.html
git commit -m "feat(review-gui): 分镜审核表单 + 多轨时间轴(波形/字幕/事件,override 保存/快速重渲/逐句播放)"
```

---

### Task 8: E2E 验收(CPU Cache,需求_1 第九节)

**Files:**
- Create: `gui/tests/test_review_studio_e2e.py`(`@pytest.mark.slow`,真实 API)
- Test 内容:

- [ ] **Step 1: 造 CPU Cache 讲稿**(需求原文四句,拆 1 节 4 行)写 `CASES/REVIEW-E2E_CLAUDE` 前缀驱动:`agent.py --script_file --engine manim`(全新 case)。
- [ ] **Step 2: 断言**——管线成功;`postprocess_voice.py --tts-cache` 后 timeline.json 含 `audio_actual`(单调递增、覆盖每行)与 `words`(非空且行内递增)。
- [ ] **Step 3: retime 免 LLM**——对 section_1 某行 +30 帧调 `--retime_section`。免 LLM 的硬断言:渲染前后 `section_1.py` 的 diff **仅** `LINE_FRAMES =`/`FRAME_END =` 两行变化(其余逐字节相同);成片 ffprobe 时长变化 ≥ +1.5s;timeline.json 该 scene `manual=true` 且 `line_frames` 更新;`timeline_overrides.json` 落盘。
- [ ] **Step 4: regen 指令**——`--regen_section --instruction "在画面右上角加大号标题 Cache"`,断言生成代码/画面受影响(最少断言:prompt 侧已有单测,这里断言 regen 成功且 section_1.py 与 retime 前不同)。
- [ ] **Step 5: 全量回归(含全部 slow)+ 文档**——`pytest tests/` 全绿;CLAUDE.md 架构节补一行(审核工作台/overrides/retime/词级);提交。

```bash
git add gui/tests/test_review_studio_e2e.py CLAUDE.md
git commit -m "test(e2e): 审核工作台验收(CPU Cache:词级时间轴/retime 免 LLM/指令重生成)"
```
