"""manual 路由:代码工作台全 case 视图(HAND 结构操作/任意 case 改码/快照索引)。"""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

class FakeManager:
    def start(self, kind, cmd, mutex=None): return "job-1"

@pytest.fixture
def client(tmp_path):
    from server import create_app
    app = create_app(jobs=FakeManager(), store_dir=tmp_path / "scripts", cases_root=tmp_path)
    (tmp_path / "scripts").mkdir(parents=True, exist_ok=True)
    return TestClient(app)

def test_create_list_detail_roundtrip(client, tmp_path):
    import json
    r = client.post("/api/manual/cases", json={"name": "demo", "engine": "remotion"})
    assert r.status_code == 201
    assert (tmp_path / "HAND/demo/outline.json").exists()
    assert json.loads((tmp_path / "HAND/demo/outline.json").read_text())["engine"] == "remotion"
    lst = client.get("/api/manual/cases").json()
    entry = next(c for c in lst if c["name"] == "demo")
    assert entry["prefix"] == "HAND" and entry["engine"] == "remotion" and entry["structural"] is True
    d = client.get("/api/manual/cases/HAND/demo").json()
    assert d["sections"] == [] and d["engine"] == "remotion"

def test_create_duplicate_409(client):
    client.post("/api/manual/cases", json={"name": "x", "engine": "manim"})
    assert client.post("/api/manual/cases", json={"name": "x", "engine": "manim"}).status_code == 409

def test_create_rejects_bad_name_and_engine(client):
    assert client.post("/api/manual/cases", json={"name": "../esc", "engine": "manim"}).status_code == 422
    assert client.post("/api/manual/cases", json={"name": "ok", "engine": "unity"}).status_code == 422

def test_detail_404(client):
    assert client.get("/api/manual/cases/HAND/nope").status_code == 404


def _mk(client, name="demo", engine="manim"):
    client.post("/api/manual/cases", json={"name": name, "engine": engine})


def test_put_section_saves_and_lints(client, tmp_path):
    _mk(client)
    r = client.put("/api/manual/cases/HAND/demo/sections/section_1",
                   json={"code": "LINE_FRAMES = [90]\nclass Section1Scene(Scene): pass"})
    assert r.status_code == 200 and r.json()["lint"] == {"scene_ok": True, "has_line_frames": True}
    assert "LINE_FRAMES" in (tmp_path / "HAND/demo/section_1.py").read_text()
    bad = client.put("/api/manual/cases/HAND/demo/sections/section_2",
                     json={"code": "class Wrong(Scene): pass"})
    assert bad.json()["lint"] == {"scene_ok": False, "has_line_frames": False}  # 软提示:仍 200


def test_put_rejects_bad_sid(client):
    _mk(client)
    assert client.put("/api/manual/cases/HAND/demo/sections/bad_sid",
                      json={"code": "x"}).status_code == 422
    assert client.put("/api/manual/cases/HAND/demo/sections/section_1x",
                      json={"code": "x"}).status_code == 422


def test_add_section_template_and_max_plus_one(client, tmp_path):
    _mk(client)
    (tmp_path / "HAND/demo/section_5.py").write_text("x=1")   # 手工塞号
    r = client.post("/api/manual/cases/HAND/demo/sections").json()
    assert r["id"] == "section_6"                            # max+1,不是 len+1
    code = (tmp_path / "HAND/demo/section_6.py").read_text()
    assert "Section6Scene" in code                          # 模板含契约类名


def test_delete_section_syncs_storyboard(client, tmp_path):
    import json
    _mk(client)
    client.put("/api/manual/cases/HAND/demo/sections/section_1", json={"code": "x"})
    sb = tmp_path / "HAND/demo/storyboard.json"
    sb.write_text(json.dumps({"sections": [
        {"id": "section_1", "title": "一", "lecture_lines": [], "animations": []},
        {"id": "section_2", "title": "二", "lecture_lines": [], "animations": []}]}, ensure_ascii=False))
    assert client.delete("/api/manual/cases/HAND/demo/sections/section_1").status_code == 200
    assert not (tmp_path / "HAND/demo/section_1.py").exists()
    ids = [s["id"] for s in json.loads(sb.read_text())["sections"]]
    assert ids == ["section_2"]                              # storyboard 同步移除


def test_add_section_restores_storyboard_entry(client, tmp_path):
    """删节同步删 storyboard 条目,加节必须补回——否则 storyboard 空壳,
    code_only 报『sections 为空』且永不自愈(实测 kafka case 删节再加节后渲染全挂)。"""
    import json
    _mk(client)
    sb = tmp_path / "HAND/demo/storyboard.json"
    sb.write_text(json.dumps({"sections": [
        {"id": "section_1", "title": "一", "lecture_lines": [], "animations": []}]}, ensure_ascii=False))
    client.put("/api/manual/cases/HAND/demo/sections/section_1", json={"code": "x"})
    assert client.delete("/api/manual/cases/HAND/demo/sections/section_1").status_code == 200
    r = client.post("/api/manual/cases/HAND/demo/sections").json()
    data = json.loads(sb.read_text(encoding="utf-8"))
    assert [s["id"] for s in data["sections"]] == [r["id"]]  # 加节补回条目,删→加往返可渲


def _mk_script(client, tmp_path, name="s1", n=1):
    import json
    data = {"topic": "T", "sections": [
        {"id": f"section_{i+1}", "title": f"节{i+1}", "lines": [f"第{i+1}节口播"]} for i in range(n)]}
    (tmp_path / "scripts" / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False))


def test_bind_writes_narration_and_storyboard(client, tmp_path):
    import json
    _mk(client); _mk_script(client, tmp_path)
    client.post("/api/manual/cases/HAND/demo/sections")          # 加 1 节代码,与 1 节讲稿对齐
    r = client.post("/api/manual/cases/HAND/demo/bind", json={"script_name": "s1.json"})
    assert r.status_code == 200 and r.json()["sections"] == 1
    assert json.loads((tmp_path / "HAND/demo/narration_script.json").read_text())["sections"][0]["lines"] == ["第1节口播"]
    sb = json.loads((tmp_path / "HAND/demo/storyboard.json").read_text())
    assert sb["sections"][0]["lecture_lines"] == ["第1节口播"] and sb["sections"][0]["animations"] == []


def test_bind_mismatch_no_partial_write(client, tmp_path):
    _mk(client); _mk_script(client, tmp_path, n=3)          # 3 节稿 vs 0 代码节
    r = client.post("/api/manual/cases/HAND/demo/bind", json={"script_name": "s1.json"})
    assert r.status_code == 422
    assert not (tmp_path / "HAND/demo/narration_script.json").exists()
    assert not (tmp_path / "HAND/demo/storyboard.json").exists()


def test_bind_unknown_script(client):
    _mk(client)
    assert client.post("/api/manual/cases/HAND/demo/bind", json={"script_name": "ghost.json"}).status_code == 422


def test_bind_warns_line_count_mismatch(client, tmp_path):
    import json
    _mk(client)
    client.post("/api/manual/cases/HAND/demo/sections")            # 模板 LINE_FRAMES=[90] 即 1 条
    (tmp_path / "scripts" / "s2.json").write_text(json.dumps(
        {"topic": "T", "sections": [{"id": "section_1", "title": "一", "lines": ["行一", "行二"]}]},
        ensure_ascii=False))
    r = client.post("/api/manual/cases/HAND/demo/bind", json={"script_name": "s2.json"})
    assert r.status_code == 200                                # 软警告,不拒绑
    assert any("section_1" in w for w in r.json()["warnings"])


def test_bind_no_warning_when_matched_or_no_constant(client, tmp_path):
    import json
    _mk(client)
    client.post("/api/manual/cases/HAND/demo/sections")
    (tmp_path / "scripts" / "s3.json").write_text(json.dumps(
        {"topic": "T", "sections": [{"id": "section_1", "title": "一", "lines": ["唯一一行"]}]},
        ensure_ascii=False))
    r = client.post("/api/manual/cases/HAND/demo/bind", json={"script_name": "s3.json"})
    assert r.json()["warnings"] == []                          # 1 行 vs [90] 匹配,无警告
    (tmp_path / "HAND/demo/section_1.py").write_text("x = 1")  # 无 LINE_FRAMES 常量
    r2 = client.post("/api/manual/cases/HAND/demo/bind", json={"script_name": "s3.json"})
    assert r2.json()["warnings"] == []                         # 无常量不比对、不警告


# ---- 全 case 视图(生成 case 纳入 / 结构守卫 / 快照) ----

def test_list_includes_generated_cases_and_marks_structural(client, tmp_path):
    gen = tmp_path / "GEN_CLAUDE" / "0-x"; gen.mkdir(parents=True)
    (gen / "outline.json").write_text('{"topic": "x", "engine": "remotion"}')
    (gen / "section_1.py").write_text("LINE_FRAMES = [30]")
    _mk(client)
    lst = client.get("/api/manual/cases").json()
    d = {c["name"]: c for c in lst}
    assert "0-x" in d and "demo" in d
    assert d["0-x"]["structural"] is False and d["0-x"]["engine"] == "remotion"
    assert d["demo"]["structural"] is True


def test_put_generated_case_section_ok(client, tmp_path):
    gen = tmp_path / "GEN_CLAUDE" / "0-x"; gen.mkdir(parents=True)
    (gen / "outline.json").write_text('{"topic": "x"}')
    r = client.put("/api/manual/cases/GEN_CLAUDE/0-x/sections/section_1",
                   json={"code": "LINE_FRAMES = [30]\nclass Section1Scene(Scene): pass"})
    assert r.status_code == 200 and r.json()["lint"]["scene_ok"] is True


def test_structural_ops_forbidden_outside_hand(client, tmp_path):
    gen = tmp_path / "GEN_CLAUDE" / "0-x"; gen.mkdir(parents=True)
    (gen / "outline.json").write_text('{"topic": "x"}')
    assert client.post("/api/manual/cases/GEN_CLAUDE/0-x/sections").status_code == 403
    assert client.post("/api/manual/cases/GEN_CLAUDE/0-x/bind",
                       json={"script_name": "s1.json"}).status_code == 403
    assert client.delete("/api/manual/cases/GEN_CLAUDE/0-x/sections/section_1").status_code == 403
    assert not (gen / "section_1.py").exists()                 # 403 不写任何文件


def test_path_injection_via_prefix(client, tmp_path):
    assert client.get("/api/manual/cases/a/b").status_code == 404   # 不存在即 404,不越界
    d = client.get("/api/manual/cases/HAND/../GEN_CLAUDE").status_code
    assert d in (404, 422)


def test_narrations_index_and_read(client, tmp_path):
    import json
    gen = tmp_path / "GEN_CLAUDE" / "0-x"; gen.mkdir(parents=True)
    (gen / "outline.json").write_text('{"topic": "x"}')
    (gen / "narration_script.json").write_text(json.dumps(
        {"topic": "T", "sections": [{"id": "section_1", "title": "一", "lines": ["a", "b"]}]}, ensure_ascii=False))
    idx = client.get("/api/manual/narrations").json()
    assert idx[0]["topic"] == "T" and idx[0]["lines"] == 2 and idx[0]["prefix"] == "GEN_CLAUDE"
    snap = client.get("/api/manual/cases/GEN_CLAUDE/0-x/narration").json()
    assert snap["sections"][0]["lines"] == ["a", "b"]
    assert client.get("/api/manual/cases/HAND/no-such/narration").status_code == 404


def test_put_narration_saves_and_syncs_storyboard(client, tmp_path, monkeypatch):
    import json
    monkeypatch.setattr("agent.narration_line_seconds", lambda lines, voice=None: [6.0] * len(lines))  # 与模板预算一致,零警告
    _mk(client)
    client.post("/api/manual/cases/HAND/demo/sections")
    sb = tmp_path / "HAND/demo/storyboard.json"
    sb.write_text(json.dumps({"sections": [
        {"id": "section_1", "title": "旧题", "lecture_lines": ["旧行"], "animations": ["a"]}]},
        ensure_ascii=False), encoding="utf-8")
    r = client.put("/api/manual/cases/HAND/demo/narration", json={
        "topic": "新主题",
        "sections": [{"id": "section_1", "title": "新题", "lines": ["唯一一行"]}]})
    assert r.status_code == 200 and r.json()["warnings"] == []   # 1 行 vs 模板 [90] 匹配
    ns = json.loads((tmp_path / "HAND/demo/narration_script.json").read_text(encoding="utf-8"))
    assert ns["sections"][0]["lines"] == ["唯一一行"] and ns["topic"] == "新主题"
    s2 = json.loads(sb.read_text(encoding="utf-8"))
    assert s2["sections"][0]["lecture_lines"] == ["唯一一行"]   # storyboard 同步
    assert s2["sections"][0]["animations"] == ["a"]             # 动画等结构不动


def test_put_narration_warns_line_mismatch(client, tmp_path):
    import json
    _mk(client)
    client.post("/api/manual/cases/HAND/demo/sections")
    r = client.put("/api/manual/cases/HAND/demo/narration", json={
        "topic": "T", "sections": [{"id": "section_1", "title": "一", "lines": ["行一", "行二"]}]})
    assert r.status_code == 200
    assert any("section_1" in w for w in r.json()["warnings"])


def test_put_narration_rejects_empty_line(client, tmp_path):
    import json
    _mk(client)
    r = client.put("/api/manual/cases/HAND/demo/narration", json={
        "topic": "T", "sections": [{"id": "section_1", "title": "一", "lines": [""]}]})
    assert r.status_code == 422
    assert not (tmp_path / "HAND/demo/narration_script.json").exists()


def test_put_narration_warns_line_duration_drift(client, tmp_path, monkeypatch):
    """A3:行数不变但时长变 → 逐行 TTS 实测 vs LINE_FRAMES/15 偏差警告(改稿后直接配音会行级错位)。"""
    _mk(client)
    client.post("/api/manual/cases/HAND/demo/sections")            # 模板 LINE_FRAMES=[90]→2.0s
    monkeypatch.setattr("agent.narration_line_seconds", lambda lines, voice=None: [10.0])   # 模板预算 90 帧=6s,偏 40%
    r = client.put("/api/manual/cases/HAND/demo/narration", json={
        "topic": "T", "sections": [{"id": "section_1", "title": "一", "lines": ["变长很多的一行"]}]})
    assert r.status_code == 200
    assert any("10.0s" in w and "6.0s" in w for w in r.json()["warnings"])


def test_put_narration_duration_check_fails_soft(client, tmp_path, monkeypatch):
    """TTS 实测失败时跳过时长对账(不因防御引入新故障路径)。"""
    _mk(client)
    client.post("/api/manual/cases/HAND/demo/sections")
    def boom(lines): raise RuntimeError("tts down")
    monkeypatch.setattr("agent.narration_line_seconds", boom)
    r = client.put("/api/manual/cases/HAND/demo/narration", json={
        "topic": "T", "sections": [{"id": "section_1", "title": "一", "lines": ["一行"]}]})
    assert r.status_code == 200


def test_semantic_batch_failure_recorded_in_alignment(monkeypatch, tmp_path):
    """A5:语义批次失败须入档(覆盖缺口可见,对齐分不虚高)。"""
    import json as _json
    import agent
    from agent import Section

    class _Resp:
        def __init__(self, text):
            class M: content = text
            class C: message = M()
            self.choices = [C()]

    def fake_vlm(prompt, image_paths, max_tokens=800, max_retries=3):
        n = len(image_paths)
        if "第6行" in prompt:
            raise RuntimeError("batch down")                        # 第 2 批挂
        import json as _j
        return _Resp(_j.dumps({"match": [True] * n, "missing": [""] * n}))

    monkeypatch.setattr(agent, "request_vlm_images", fake_vlm)
    monkeypatch.setattr(agent, "semantic_line_times", lambda lf, d, n: [0.5] * n)
    monkeypatch.setattr(agent, "extract_frames", lambda v, t: ["/tmp/f.png"] * len(t))
    monkeypatch.setattr(agent, "ffprobe_duration", lambda p: 10.0)

    inst = agent.TeachingVideoAgent.__new__(agent.TeachingVideoAgent)
    inst.learning_topic = "T"; inst.feedback_rounds = 2
    inst.section_codes = {}; inst.video_feedbacks = {}
    inst.extractor = type("E", (), {"extract_grid_positions": lambda s, c: {}, "generate_position_table": lambda s, p: ""})()
    inst.narration_script = None; inst.section_timelines = {}
    inst.output_dir = tmp_path
    sec = Section(id="s", title="t", lecture_lines=[f"行{i}" for i in range(1, 7)], animations=[])
    inst._semantic_feedback(sec, "/tmp/v.mp4")
    data = _json.loads((tmp_path / "alignment.json").read_text(encoding="utf-8"))
    assert data["s"]["batches_failed"] == 1
    assert data["s"]["checked"] == 5                                   # 只有成功批入计
