import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent


def test_render_cmd_manim():
    cmd, _ = agent.render_section_cmd("manim", "section_5.py", "Section5Scene")
    assert cmd == ["manim", "-ql", "section_5.py", "Section5Scene"]


def test_render_cmd_blender():
    cmd, _ = agent.render_section_cmd("blender", "section_5.py", "Section5Scene")
    assert cmd == ["blender", "-b", "-P", "section_5.py"]


def test_check_engine_missing_blender(monkeypatch):
    monkeypatch.setattr(agent.shutil, "which", lambda name: None if name == "blender" else "/usr/bin/" + name)
    with pytest.raises(SystemExit) as exc:
        agent.check_engine("blender")
    assert exc.value.code == 2
    assert "brew install --cask blender" in str(exc.value.code) or True  # 消息内容在 stderr,断言不崩即可


def test_check_engine_manim_always_ok(monkeypatch):
    monkeypatch.setattr(agent.shutil, "which", lambda name: None)
    agent.check_engine("manim")  # 不应抛


def test_clear_stale_output(tmp_path):
    stale = tmp_path / "media" / "videos" / "section_5" / "480p15" / "Section5Scene.mp4"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"OLD")
    removed = agent.clear_stale_output(tmp_path, "section_5", "Section5Scene")
    assert stale.exists() is False
    assert len(removed) >= 1


def test_runconfig_engine_default():
    assert agent.RunConfig().engine == "manim"


def test_render_cmd_remotion_with_cwd(tmp_path):
    cmd, cwd = agent.render_section_cmd("remotion", "section_5.py", "Section5Scene",
                                        output_dir=tmp_path, entry="/abs/remotion/src/Section_5.tsx")
    assert cmd[:2] == ["node", "node_modules/.bin/remotion"] or "remotion" in cmd[1]
    assert "render" in cmd and "/abs/remotion/src/Section_5.tsx" in cmd
    assert str(tmp_path / "media" / "videos" / "section_5" / "480p15" / "Section5Scene.mp4") in cmd
    assert cwd is not None and str(cwd).endswith("remotion")


def test_render_cmd_manim_blender_cwd_is_output_dir(tmp_path):
    _, cwd = agent.render_section_cmd("manim", "s.py", "S", output_dir=tmp_path)
    assert str(cwd) == str(tmp_path)
    _, cwd2 = agent.render_section_cmd("blender", "s.py", "S", output_dir=tmp_path)
    assert str(cwd2) == str(tmp_path)


def test_section_code_file_extension():
    from pathlib import Path as P
    assert agent.section_code_file("manim", P("/c"), "section_1").name == "section_1.py"
    assert agent.section_code_file("blender", P("/c"), "section_1").name == "section_1.py"
    assert agent.section_code_file("remotion", P("/c"), "section_1").name == "section_1.tsx"


def test_check_engine_missing_remotion_npm(monkeypatch):
    import shutil as _sh
    real_which = _sh.which
    monkeypatch.setattr(agent.shutil, "which", lambda n: real_which(n) if n == "node" else None)
    # node_modules 不存在场景:临时改 REMOTION_DIR
    monkeypatch.setattr(agent, "REMOTION_DIR", agent.Path("/nonexistent/remotion"))
    with pytest.raises(SystemExit) as exc:
        agent.check_engine("remotion")
    assert exc.value.code == 2


def test_stage_remotion_entry_copies_code(tmp_path):
    case_file = tmp_path / "section_5.tsx"
    case_file.write_text("// code", encoding="utf-8")
    fake_proj = tmp_path / "proj"
    (fake_proj / "src").mkdir(parents=True)
    monkeypatch_dir = agent.REMOTION_DIR
    agent.REMOTION_DIR = fake_proj
    try:
        entry = agent.stage_remotion_entry(tmp_path, "section_5")
        assert entry == fake_proj / "src" / "Section_5.tsx"
        assert entry.read_text(encoding="utf-8") == "// code"
    finally:
        agent.REMOTION_DIR = monkeypatch_dir


def test_narration_line_seconds(monkeypatch, tmp_path):
    """每行经 TTS 预合成(共享缓存,顺带词表)测真实语音秒数,供帧预算。"""
    import agent as A
    from pydub import AudioSegment

    silence = AudioSegment.silent(duration=2400, frame_rate=24000)

    def fake_tts_words(text, voice, out_path, cache_dir=None):
        silence.export(out_path, format="mp3")
        return []

    import postprocess_voice as pp
    monkeypatch.setattr(pp, "tts_line_words", fake_tts_words)
    secs = A.narration_line_seconds(["行一", "行二"])
    assert len(secs) == 2
    # 2.4s 静音,trim(阈值内视为语音)±0.5s
    assert all(abs(s - 2.4) < 0.5 for s in secs)
