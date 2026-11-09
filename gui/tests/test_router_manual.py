"""manual 路由:case 层(创建/列表/详情/护栏)。"""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

class FakeManager:
    def start(self, kind, cmd, mutex=None): return "job-1"

@pytest.fixture
def client(tmp_path):
    from server import create_app
    app = create_app(jobs=FakeManager(), store_dir=tmp_path / "scripts", cases_root=tmp_path)
    (tmp_path / "scripts").mkdir(parents=True, exist_ok=True)
    return TestClient(app)

def test_create_list_detail_roundtrip(client, tmp_path):
    r = client.post("/api/manual/cases", json={"name": "demo", "engine": "remotion"})
    assert r.status_code == 201
    assert (tmp_path / "HAND/demo/outline.json").exists()
    import json
    assert json.loads((tmp_path / "HAND/demo/outline.json").read_text())["engine"] == "remotion"
    lst = client.get("/api/manual/cases").json()
    assert [c["name"] for c in lst] == ["demo"] and lst[0]["engine"] == "remotion"
    d = client.get("/api/manual/cases/demo").json()
    assert d["sections"] == [] and d["engine"] == "remotion"

def test_create_duplicate_409(client):
    client.post("/api/manual/cases", json={"name": "x", "engine": "manim"})
    assert client.post("/api/manual/cases", json={"name": "x", "engine": "manim"}).status_code == 409

def test_create_rejects_bad_name_and_engine(client):
    assert client.post("/api/manual/cases", json={"name": "../esc", "engine": "manim"}).status_code == 422
    assert client.post("/api/manual/cases", json={"name": "ok", "engine": "unity"}).status_code == 422

def test_detail_404(client):
    assert client.get("/api/manual/cases/nope").status_code == 404


def _mk(client, name="demo", engine="manim"):
    client.post("/api/manual/cases", json={"name": name, "engine": engine})


def test_put_section_saves_and_lints(client, tmp_path):
    _mk(client)
    r = client.put("/api/manual/cases/demo/sections/section_1",
                   json={"code": "LINE_FRAMES = [90]\nclass Section1Scene(Scene): pass"})
    assert r.status_code == 200 and r.json()["lint"] == {"scene_ok": True, "has_line_frames": True}
    assert "LINE_FRAMES" in (tmp_path / "HAND/demo/section_1.py").read_text()
    bad = client.put("/api/manual/cases/demo/sections/section_2",
                     json={"code": "class Wrong(Scene): pass"})
    assert bad.json()["lint"] == {"scene_ok": False, "has_line_frames": False}  # 软提示:仍 200


def test_put_rejects_bad_sid(client):
    _mk(client)
    # TestClient 会归一化 ../(CLAUDE.md 已记),注入面由 ^section_\d+$ 全挡:含斜杠/字母均不匹配
    assert client.put("/api/manual/cases/demo/sections/bad_sid",
                      json={"code": "x"}).status_code == 422
    assert client.put("/api/manual/cases/demo/sections/section_1x",
                      json={"code": "x"}).status_code == 422


def test_add_section_template_and_max_plus_one(client, tmp_path):
    _mk(client)
    (tmp_path / "HAND/demo/section_5.py").write_text("x=1")   # 手工塞号
    r = client.post("/api/manual/cases/demo/sections").json()
    assert r["id"] == "section_6"                            # max+1,不是 len+1
    code = (tmp_path / "HAND/demo/section_6.py").read_text()
    assert "Section6Scene" in code                          # 模板含契约类名


def test_delete_section_syncs_storyboard(client, tmp_path):
    _mk(client)
    client.put("/api/manual/cases/demo/sections/section_1", json={"code": "x"})
    import json
    sb = tmp_path / "HAND/demo/storyboard.json"
    sb.write_text(json.dumps({"sections": [
        {"id": "section_1", "title": "一", "lecture_lines": [], "animations": []},
        {"id": "section_2", "title": "二", "lecture_lines": [], "animations": []}]}, ensure_ascii=False))
    assert client.delete("/api/manual/cases/demo/sections/section_1").status_code == 200
    assert not (tmp_path / "HAND/demo/section_1.py").exists()
    ids = [s["id"] for s in json.loads(sb.read_text())["sections"]]
    assert ids == ["section_2"]                              # storyboard 同步移除


def _mk_script(client, tmp_path, name="s1", n=1):
    import json
    data = {"topic": "T", "sections": [
        {"id": f"section_{i+1}", "title": f"节{i+1}", "lines": [f"第{i+1}节口播"]} for i in range(n)]}
    (tmp_path / "scripts" / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False))


def test_bind_writes_narration_and_storyboard(client, tmp_path):
    _mk(client); _mk_script(client, tmp_path)
    client.post("/api/manual/cases/demo/sections")          # 加 1 节代码,与 1 节讲稿对齐
    r = client.post("/api/manual/cases/demo/bind", json={"script_name": "s1.json"})
    assert r.status_code == 200 and r.json()["sections"] == 1
    import json
    assert json.loads((tmp_path / "HAND/demo/narration_script.json").read_text())["sections"][0]["lines"] == ["第1节口播"]
    sb = json.loads((tmp_path / "HAND/demo/storyboard.json").read_text())
    assert sb["sections"][0]["lecture_lines"] == ["第1节口播"] and sb["sections"][0]["animations"] == []


def test_bind_mismatch_no_partial_write(client, tmp_path):
    _mk(client); _mk_script(client, tmp_path, n=3)          # 3 节稿 vs 0 代码节
    r = client.post("/api/manual/cases/demo/bind", json={"script_name": "s1.json"})
    assert r.status_code == 422
    assert not (tmp_path / "HAND/demo/narration_script.json").exists()
    assert not (tmp_path / "HAND/demo/storyboard.json").exists()


def test_bind_unknown_script(client):
    _mk(client)
    assert client.post("/api/manual/cases/demo/bind", json={"script_name": "ghost.json"}).status_code == 422


def test_bind_warns_line_count_mismatch(client, tmp_path):
    import json
    _mk(client)
    client.post("/api/manual/cases/demo/sections")            # 模板 LINE_FRAMES=[90] 即 1 条
    (tmp_path / "scripts" / "s2.json").write_text(json.dumps(
        {"topic": "T", "sections": [{"id": "section_1", "title": "一", "lines": ["行一", "行二"]}]},
        ensure_ascii=False))
    r = client.post("/api/manual/cases/demo/bind", json={"script_name": "s2.json"})
    assert r.status_code == 200                                # 软警告,不拒绑
    assert any("section_1" in w for w in r.json()["warnings"])


def test_bind_no_warning_when_matched_or_no_constant(client, tmp_path):
    import json
    _mk(client)
    client.post("/api/manual/cases/demo/sections")
    (tmp_path / "scripts" / "s3.json").write_text(json.dumps(
        {"topic": "T", "sections": [{"id": "section_1", "title": "一", "lines": ["唯一一行"]}]},
        ensure_ascii=False))
    r = client.post("/api/manual/cases/demo/bind", json={"script_name": "s3.json"})
    assert r.json()["warnings"] == []                          # 1 行 vs [90] 匹配,无警告
    (tmp_path / "HAND/demo/section_1.py").write_text("x = 1")  # 无 LINE_FRAMES 常量
    r2 = client.post("/api/manual/cases/demo/bind", json={"script_name": "s3.json"})
    assert r2.json()["warnings"] == []                         # 无常量不比对、不警告
