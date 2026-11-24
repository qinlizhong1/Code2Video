"""可选渲染分辨率 480p/720p/1080p(锁 15fps,不动 LINE_FRAMES 契约)。"""
import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from agent import RunConfig, render_section_cmd, find_section_video, clear_stale_output


def test_manim_cmd_by_resolution():
    cmd, _ = render_section_cmd("manim", "section_1.py", "Section1Scene", output_dir="d", resolution="480p")
    assert cmd[:2] == ["manim", "-ql"]
    cmd, _ = render_section_cmd("manim", "section_1.py", "Section1Scene", output_dir="d", resolution="720p")
    assert cmd == ["manim", "-r", "1280,720", "--fps", "15", "section_1.py", "Section1Scene"]
    cmd, _ = render_section_cmd("manim", "section_1.py", "Section1Scene", output_dir="d", resolution="1080p")
    assert cmd[1:5] == ["-r", "1920,1080", "--fps", "15"]


def test_remotion_cmd_scale_and_outdir(tmp_path):
    cmd, _ = render_section_cmd("remotion", "section_1.tsx", "Section1Scene",
                                 output_dir=tmp_path, entry="e.tsx", resolution="720p")
    assert "--scale" in cmd and cmd[cmd.index("--scale") + 1] == "1.5"
    assert any("720p15" in str(c) for c in cmd)          # 出图目录随分辨率
    cmd, _ = render_section_cmd("remotion", "section_1.tsx", "Section1Scene",
                                 output_dir=tmp_path, entry="e.tsx", resolution="1080p")
    assert cmd[cmd.index("--scale") + 1] == "2.25"
    assert any("1080p15" in str(c) for c in cmd)
    cmd, _ = render_section_cmd("remotion", "section_1.tsx", "Section1Scene",
                                 output_dir=tmp_path, entry="e.tsx", resolution="480p")
    assert "--scale" not in cmd and any("480p15" in str(c) for c in cmd)


def test_blender_resolution_rewrite(tmp_path):
    code = tmp_path / "section_1.py"
    code.write_text("FPS = 15\nRES_X, RES_Y = 854, 480\nOUT = 'x'\n", encoding="utf-8")
    render_section_cmd("blender", "section_1.py", "Section1Scene",
                       output_dir=tmp_path, resolution="720p")
    txt = code.read_text(encoding="utf-8")
    assert "RES_X, RES_Y = 1280, 720" in txt            # 常量已重写
    render_section_cmd("blender", "section_1.py", "Section1Scene",
                       output_dir=tmp_path, resolution="720p")
    assert code.read_text(encoding="utf-8").count("RES_X, RES_Y = 1280, 720") == 1   # 幂等
    code.write_text("FPS = 15\nRES_X, RES_Y = 854, 480\n", encoding="utf-8")
    render_section_cmd("blender", "section_1.py", "Section1Scene",
                       output_dir=tmp_path, resolution="480p")
    assert "RES_X, RES_Y = 854, 480" in code.read_text(encoding="utf-8")  # 480p 不动文件


def test_find_and_clear_support_new_quality_dirs(tmp_path):
    p = tmp_path / "media" / "videos" / "section_1" / "720p15" / "Section1Scene.mp4"
    p.parent.mkdir(parents=True)
    p.write_bytes(b"x")
    assert find_section_video(tmp_path, "section_1") == p
    removed = clear_stale_output(tmp_path, "section_1", "Section1Scene")
    assert p in removed and not p.exists()


def test_runconfig_resolution_default():
    assert RunConfig().resolution == "480p"


# ------------------------------------------------------------- GUI 路由

class FakeManager:
    def __init__(self):
        self.calls = []

    def start(self, kind, cmd, mutex=None):
        self.calls.append({"kind": kind, "cmd": cmd})
        return "job-42"

    def get(self, job_id):
        return {"id": job_id, "status": "running"}

    def list(self):
        return []

    def log_tail(self, job_id, n=500):
        return []

    def cancel(self, job_id):
        return True

    def events(self, job_id):
        yield {"log": "x"}


def test_pipeline_threads_resolution(tmp_path):
    from server import create_app
    (tmp_path / "scripts").mkdir(parents=True)
    mgr = FakeManager()
    (tmp_path / "scripts" / "t.json").write_text(
        '{"topic": "T", "sections": [{"id": "section_1", "title": "t", "lines": ["l"]}]}', encoding="utf-8")
    app = create_app(jobs=mgr, store_dir=tmp_path / "scripts", cases_root=tmp_path / "CASES")
    tc = TestClient(app)
    r = tc.post("/api/jobs/pipeline", json={"script_name": "t.json", "prefix": "P",
                                            "engine": "manim", "resolution": "720p"})
    assert r.status_code == 200
    cmd = mgr.calls[0]["cmd"]
    assert "--resolution" in cmd and cmd[cmd.index("--resolution") + 1] == "720p"
    # 默认不传则不追加旗标(480p 是管线默认)
    r = tc.post("/api/jobs/pipeline", json={"script_name": "t.json", "prefix": "P2"})
    assert r.status_code == 200
    assert "--resolution" not in mgr.calls[1]["cmd"]


def test_code_only_reads_outline_resolution(tmp_path):
    from server import create_app
    (tmp_path / "scripts").mkdir(parents=True)
    mgr = FakeManager()
    app = create_app(jobs=mgr, store_dir=tmp_path / "scripts", cases_root=tmp_path / "CASES")
    tc = TestClient(app)
    case = tmp_path / "CASES" / "HAND" / "demo"
    case.mkdir(parents=True)
    (case / "outline.json").write_text('{"topic": "d", "engine": "manim", "resolution": "720p"}', encoding="utf-8")
    (case / "section_1.py").write_text("x", encoding="utf-8")
    r = tc.post("/api/jobs/code_only", json={"case_dir": "HAND/demo"})
    assert r.status_code == 200
    cmd = mgr.calls[0]["cmd"]
    assert cmd[cmd.index("--resolution") + 1] == "720p"


def test_reasoning_effort_setter_validates():
    """规格外值(如 medium)不允许进入:只认 low/high/max,None=不传走默认 high。"""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))
    import gpt_request as g
    g.set_reasoning_effort("low")
    assert g._REASONING_EFFORT == "low"
    g.set_reasoning_effort("medium")          # 规格外 → None
    assert g._REASONING_EFFORT is None
    g.set_reasoning_effort(None)
    assert g._REASONING_EFFORT is None


def test_pipeline_threads_reasoning_effort(tmp_path):
    from server import create_app
    (tmp_path / "scripts").mkdir(parents=True)
    (tmp_path / "scripts" / "t.json").write_text(
        '{"topic": "T", "sections": [{"id": "section_1", "title": "t", "lines": ["l"]}]}', encoding="utf-8")
    mgr = FakeManager()
    app = create_app(jobs=mgr, store_dir=tmp_path / "scripts", cases_root=tmp_path / "CASES")
    tc = TestClient(app)
    tc.post("/api/jobs/pipeline", json={"script_name": "t.json", "prefix": "P", "reasoning_effort": "low"})
    cmd = mgr.calls[0]["cmd"]
    assert cmd[cmd.index("--reasoning_effort") + 1] == "low"
    tc.post("/api/jobs/pipeline", json={"script_name": "t.json", "prefix": "P2"})   # 不传=不加旗标
    assert "--reasoning_effort" not in mgr.calls[1]["cmd"]
