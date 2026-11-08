import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

import gen_script


def _existing(path: Path, n: int):
    sections = [
        {"id": f"section_{i}", "title": f"已有节{i}", "lines": [f"已有行{i}"]}
        for i in range(1, n + 1)
    ]
    path.write_text(json.dumps({"topic": "主题", "target_audience": "观众", "sections": sections}, ensure_ascii=False), encoding="utf-8")


def test_resume_appends_from_n(tmp_path, monkeypatch):
    out = tmp_path / "x.json"
    _existing(out, 4)

    calls = []

    def fake_call_json(prompt: str, tries=4, wait_s=6.0):
        calls.append(prompt)
        if "规划" in prompt and "JSON 数组" in prompt:
            return [f"节标题{i}" for i in range(1, 7)]
        return [
            {"id": "section_5", "title": "批5", "lines": ["新口播句A"]},
            {"id": "section_6", "title": "批6", "lines": ["新口播句B"]},
        ]

    monkeypatch.setattr(gen_script, "call_json", fake_call_json)
    monkeypatch.setattr(sys, "argv", ["gen_script.py", "主题", "-o", str(out), "--sections", "6", "--from", "5"])

    gen_script.main()

    data = json.loads(out.read_text(encoding="utf-8"))
    assert len(data["sections"]) == 6
    assert data["sections"][3]["title"] == "已有节4"
    assert data["sections"][4]["id"] == "section_5"
    assert data["sections"][4]["title"] == "节标题5"
    # 只应发起: 1 次规划 + 1 批(第5-6节)
    assert len(calls) == 2


def test_resume_beyond_existing_fails(tmp_path, monkeypatch):
    out = tmp_path / "x.json"
    _existing(out, 4)
    monkeypatch.setattr(sys, "argv", ["gen_script.py", "主题", "-o", str(out), "--sections", "6", "--from", "7"])
    with pytest.raises(SystemExit):
        gen_script.main()


def test_output_dir_created_if_missing(tmp_path, monkeypatch):
    out = tmp_path / "scripts" / "sub" / "new.json"
    monkeypatch.setattr(gen_script, "call_json",
                        lambda prompt, tries=4, wait_s=6.0: [f"节{i}" for i in range(1, 3)] if "规划" in prompt
                        else [{"id": "section_1", "title": "t", "lines": ["行"]}])
    monkeypatch.setattr(sys, "argv", ["gen_script.py", "主题", "-o", str(out), "--sections", "1"])
    gen_script.main()
    assert out.exists()


def test_batch_prompt_requires_visualizable_lines():
    p = gen_script.BATCH_PROMPT
    assert "视觉事件" in p           # 每行=可画出的视觉事件
    assert "主体" in p and "动作" in p  # 主体+动作要素
    assert "抽象" in p                # 禁纯抽象句
