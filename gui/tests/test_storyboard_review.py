"""A 区:storyboard patch 持久化 + regen 指令进命令行 + 注入模板 + detail 透传。"""
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))


@pytest.fixture
def client(tmp_path, monkeypatch):
    from server import create_app
    from test_router_jobs import FakeManager

    cases_root = tmp_path / "CASES"
    case = cases_root / "P1_CLAUDE" / "0-主题"
    case.mkdir(parents=True)
    (case / "storyboard.json").write_text(
        '{"sections": [{"id": "section_1", "title": "t", "lecture_lines": ["l"], "animations": ["a"]}]}',
        encoding="utf-8")
    (case / "outline.json").write_text('{"topic": "T"}', encoding="utf-8")

    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir()
    fake = FakeManager()
    app = create_app(jobs=fake, store_dir=scripts_dir, cases_root=cases_root)
    app.state.fake = fake
    return TestClient(app)


def test_put_storyboard_persists(client, tmp_path):
    r = client.put("/api/cases/storyboard", json={
        "case_dir": "P1_CLAUDE/0-主题", "section_id": "section_1",
        "patch": {"animations": ["突出 CPU 内部的 L1 Cache"], "review_status": "approved"},
    })
    assert r.status_code == 200
    sb = json.loads((tmp_path / "CASES/P1_CLAUDE/0-主题/storyboard.json").read_text(encoding="utf-8"))
    assert sb["sections"][0]["animations"] == ["突出 CPU 内部的 L1 Cache"]
    assert sb["sections"][0]["review_status"] == "approved"


def test_put_storyboard_rejects_bad_fields(client):
    r = client.put("/api/cases/storyboard", json={
        "case_dir": "P1_CLAUDE/0-主题", "section_id": "section_1",
        "patch": {"lines": ["篡改行"]},
    })
    assert r.status_code == 400
    r2 = client.put("/api/cases/storyboard", json={
        "case_dir": "P1_CLAUDE/0-主题", "section_id": "section_1",
        "patch": {"review_status": "随便"},
    })
    assert r2.status_code == 400


def test_regen_cmd_includes_instruction(client):
    client.post("/api/jobs/regen", json={"case_dir": "P1_CLAUDE/0-主题",
                                         "section_id": "section_1",
                                         "instruction": "突出 L1 而非主板"})
    cmd = client.app.state.fake.calls[0]["cmd"]
    i = cmd.index("--instruction")
    assert cmd[i + 1] == "突出 L1 而非主板"


def test_build_instruction_note():
    import agent
    assert agent.build_instruction_note("突出 L1").startswith("人工指令")
    assert agent.build_instruction_note("") == ""


def test_detail_carries_review_status(client, tmp_path):
    client.put("/api/cases/storyboard", json={
        "case_dir": "P1_CLAUDE/0-主题", "section_id": "section_1",
        "patch": {"review_status": "approved"},
    })
    from cases import case_detail
    d = case_detail(tmp_path / "CASES" / "P1_CLAUDE" / "0-主题")
    assert d["sections"][0]["review_status"] == "approved"
