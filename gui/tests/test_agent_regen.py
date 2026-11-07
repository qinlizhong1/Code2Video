import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import agent


@pytest.fixture
def case_dir(tmp_path):
    storyboard = {
        "sections": [
            {"id": "section_1", "title": "Sec 1: 甲", "lecture_lines": ["行一"], "animations": ["Animation step 1: 画方块"]},
            {"id": "section_5", "title": "Sec 5: 乙", "lecture_lines": ["行二"], "animations": ["Animation step 1: 画圆"]},
        ]
    }
    (tmp_path / "storyboard.json").write_text(json.dumps(storyboard, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "outline.json").write_text(json.dumps({"topic": "测试", "target_audience": "x", "sections": []}, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "narration_script.json").write_text(json.dumps({"topic": "测试", "sections": [{"id": "section_5", "title": "乙", "lines": ["行二"]}]}, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "section_5.py").write_text("# 旧代码\n", encoding="utf-8")
    return tmp_path


def test_regen_section_replaces_code_and_reports(case_dir, monkeypatch):
    written = {}

    def fake_gen_code(self, section, attempt=1, feedback_improvements=None):
        code = f"# regenerated for {section.id}\n"
        (self.output_dir / f"{section.id}.py").write_text(code, encoding="utf-8")
        written[section.id] = code
        self.section_codes[section.id] = code
        return code

    monkeypatch.setattr(agent.TeachingVideoAgent, "generate_section_code", fake_gen_code)

    def fake_render(self, section):
        # 模拟真实接线:render_section 内部驱动 generate_section_code
        self.generate_section_code(section)
        self.section_videos[section.id] = str(self.output_dir / "media" / "videos" / section.id / "480p15" / "Scene.mp4")
        return True

    monkeypatch.setattr(agent.TeachingVideoAgent, "render_section", fake_render)

    printed = []
    monkeypatch.setattr("builtins.print", lambda *a, **k: printed.append(" ".join(str(x) for x in a)))

    from gpt_request import request_claude_token

    cfg = agent.RunConfig(api=request_claude_token, use_feedback=False, use_assets=False)
    inst = agent.TeachingVideoAgent.__new__(agent.TeachingVideoAgent)
    inst.cfg = cfg
    inst.API = cfg.api
    inst.use_feedback = False
    inst.use_assets = False
    inst.max_code_token_length = 10000
    inst.max_fix_bug_tries = 10
    inst.max_regenerate_tries = 10
    inst.max_feedback_gen_code_tries = 3
    inst.max_mllm_fix_bugs_tries = 3
    inst.feedback_rounds = 2
    inst.output_dir = case_dir
    inst.section_codes = {}
    inst.section_videos = {}
    inst.sections = [agent.Section(**s) for s in json.loads((case_dir / "storyboard.json").read_text(encoding="utf-8"))["sections"]]

    inst.regen_section("section_5")

    assert (case_dir / "section_5.py").read_text(encoding="utf-8") == "# regenerated for section_5\n"
    assert any("section_5 regenerated" in p for p in printed)


def test_regen_unknown_section_raises(case_dir, monkeypatch):
    inst = agent.TeachingVideoAgent.__new__(agent.TeachingVideoAgent)
    inst.output_dir = case_dir
    inst.sections = []
    with pytest.raises(ValueError):
        inst.regen_section("section_99")
