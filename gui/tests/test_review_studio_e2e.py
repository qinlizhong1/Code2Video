"""E2E:审核工作台验收(CPU Cache,需求_1 第九节)。

真实消耗 DeepSeek + edge-tts + manim;单测串全链:管线→配音→词级时间轴→retime(免LLM 硬断言)→指令重生成。
"""
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

ROOT = Path(__file__).resolve().parent.parent.parent
SRC = ROOT / "src"
CASES = SRC / "CASES"
PY = str(ROOT / ".venv" / "bin" / "python")

SCRIPT = {
    "topic": "CPU Cache 工作原理",
    "target_audience": "计算机初学者",
    "sections": [{
        "id": "section_1",
        "title": "缓存命中与未命中",
        "lines": [
            "当 CPU 需要读取一个数据时,它会首先检查 L1 Cache。",
            "如果数据存在,就直接从缓存中读取。",
            "这种情况称为 Cache Hit。",
            "如果缓存中不存在所需数据,就需要继续检查下一级缓存。",
        ],
    }],
}


def _run(cmd, cwd=SRC, timeout=2400):
    import os
    venv_bin = str(ROOT / ".venv" / "bin")
    env = {**os.environ, "PATH": venv_bin + os.pathsep + os.environ.get("PATH", "")}
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)
    assert r.returncode == 0, f"命令失败: {cmd}\n{r.stdout[-1200:]}\n{r.stderr[-600:]}"
    return r.stdout


def _ffprobe(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout.strip()
    return float(out)


@pytest.fixture(scope="module")
def case_dir(tmp_path_factory):
    script = tmp_path_factory.mktemp("e2e") / "cache.json"
    script.write_text(json.dumps(SCRIPT, ensure_ascii=False), encoding="utf-8")
    # 脚本模式只清 section 代码;时间轴/override 会跨轮残留(retime 测试每轮 +30 帧累积
    # 曾污染 codegen 预算致音画脱节),重建前先清干净,保证预算随讲稿重算
    for stale in CASES.glob("REVIEW-E2E_CLAUDE/*"):
        for junk in ("timeline.json", "timeline_overrides.json", "alignment.json"):
            (stale / junk).unlink(missing_ok=True)
    _run([PY, "agent.py", "--API", "claude", "--script_file", str(script),
          "--folder_prefix", "REVIEW-E2E", "--parallel", "--no_assets",
          "--no_feedback", "--engine", "manim"])
    cases = sorted(CASES.glob("REVIEW-E2E_CLAUDE/*CPU*Cache*")) or sorted(CASES.glob("REVIEW-E2E_CLAUDE/*"))
    assert cases, "case 未生成"
    case = cases[0]
    video = case / "media/videos/section_1/480p15/Section1Scene.mp4"
    assert video.exists(), f"section 视频未渲染出来(检查渲染环境/PATH):\n{case}"
    _run([PY, "postprocess_voice.py", str(case), "--tts-cache", str(SRC / "tts_cache")])
    return case


@pytest.mark.slow
def test_pipeline_produces_word_level_timeline(case_dir):
    tl = json.loads((case_dir / "timeline.json").read_text(encoding="utf-8"))
    scene = next(s for s in tl["scenes"] if s["scene_id"] == "section_1")
    assert scene["line_frames"] and len(scene["line_frames"]) == 4
    # audio_actual:4 行,全节坐标单调递增
    aa = scene["audio_actual"]
    assert len(aa) == 4
    assert all(aa[i]["start_s"] < aa[i + 1]["start_s"] for i in range(3))
    # 词级:每行非空且行内时间递增
    words = scene["words"]
    assert len(words) == 4
    for line_words in words:
        assert line_words, "存在空词表行"
        assert all(w["e"] >= w["s"] for w in line_words)
    flat = " ".join(w["t"] for line_words in words for w in line_words)
    assert "CPU" in flat and "Cache" in flat


@pytest.mark.slow
def test_retime_no_llm_hard_assertions(case_dir):
    code_path = case_dir / "section_1.py"
    before = code_path.read_text(encoding="utf-8")
    tl = json.loads((case_dir / "timeline.json").read_text(encoding="utf-8"))
    scene = next(s for s in tl["scenes"] if s["scene_id"] == "section_1")
    frames = list(scene["line_frames"])
    frames[1] += 30  # 第二行 +2s
    video = case_dir / "media/videos/section_1/480p15/Section1Scene.mp4"
    dur_before = _ffprobe(video)

    _run([PY, "agent.py", "--retime_section", "section_1",
          "--case_dir", str(case_dir), "--engine", "manim",
          "--line_frames", ",".join(map(str, frames))])

    # 免 LLM 硬断言:diff 仅常量两行变化
    after = code_path.read_text(encoding="utf-8")
    b_lines = [l for l in before.splitlines() if l.strip()]
    a_lines = [l for l in after.splitlines() if l.strip()]
    assert len(b_lines) == len(a_lines)
    changed = [(b, a) for b, a in zip(b_lines, a_lines) if b != a]
    assert changed, "代码应有常量行变化"
    for b, a in changed:
        assert b.startswith("LINE_FRAMES") or b.startswith("FRAME_END"), f"意外变更行: {b!r}"

    assert _ffprobe(video) - dur_before >= 1.5  # +30 帧 = +2s
    tl2 = json.loads((case_dir / "timeline.json").read_text(encoding="utf-8"))
    scene2 = next(s for s in tl2["scenes"] if s["scene_id"] == "section_1")
    assert scene2["manual"] is True and scene2["line_frames"] == frames
    ov = json.loads((case_dir / "timeline_overrides.json").read_text(encoding="utf-8"))
    assert ov["section_1"]["line_frames"] == frames


@pytest.mark.slow
def test_regen_with_instruction(case_dir):
    code_path = case_dir / "section_1.py"
    before = code_path.read_text(encoding="utf-8")
    _run([PY, "agent.py", "--regen_section", "section_1",
          "--case_dir", str(case_dir), "--no_feedback", "--engine", "manim",
          "--instruction", "在画面顶部加大号文字标题 Cache"])
    after = code_path.read_text(encoding="utf-8")
    assert after != before, "指令重生成应产生新代码"
    video = case_dir / "media/videos/section_1/480p15/Section1Scene.mp4"
    assert video.exists()
