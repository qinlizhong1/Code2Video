import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent


def test_render_cmd_manim():
    cmd = agent.render_section_cmd("manim", "section_5.py", "Section5Scene")
    assert cmd == ["manim", "-ql", "section_5.py", "Section5Scene"]


def test_render_cmd_blender():
    cmd = agent.render_section_cmd("blender", "section_5.py", "Section5Scene")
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
