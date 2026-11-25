"""删除功能契约:历史任务删记录(运行中拒删)、作品库删 case 目录(护栏+确认)。"""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

COMP = Path(__file__).resolve().parent.parent / "static" / "components"


@pytest.fixture
def client(tmp_path):
    from server import create_app
    from test_router_jobs import FakeManager

    cases_root = tmp_path / "CASES"
    case = cases_root / "P1_CLAUDE" / "0-主题"
    case.mkdir(parents=True)
    (case / "storyboard.json").write_text("{}", encoding="utf-8")
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir()
    (scripts_dir / "s1.json").write_text(
        '{"topic": "T", "target_audience": "a", "sections": [{"id": "section_1", "title": "t", "lines": ["l"]}]}',
        encoding="utf-8",
    )
    fake = FakeManager()
    app = create_app(jobs=fake, store_dir=scripts_dir, cases_root=cases_root)
    app.state.fake = fake
    return TestClient(app)


# -- JobManager.remove -------------------------------------------------------

def test_job_remove_done_and_missing(tmp_path):
    from jobs import JobManager, _Job
    import json

    mgr = JobManager(venv_py="/usr/bin/true", src_dir=str(tmp_path), state_path=tmp_path / "state.json")
    done = _Job("j1", "pipeline", "pipeline", None)
    done.status = "done"
    running = _Job("j2", "regen", "pipeline", None)
    running.status = "running"
    mgr._jobs = {"j1": done, "j2": running}

    assert mgr.remove("j1") == "ok"
    assert "j1" not in mgr._jobs                                    # 已移除
    assert "j1" not in [j["id"] for j in json.loads(mgr.state_path.read_text())["jobs"]]
    assert mgr.remove("j2") == "running"                            # 运行中拒删
    assert mgr.remove("nope") == "missing"


# -- router 端点 --------------------------------------------------------------

def test_delete_job_endpoint(client):
    client.app.state.fake.jobs = {
        "done1": {"id": "done1", "status": "done"},
        "run1": {"id": "run1", "status": "running"},
    }
    assert client.delete("/api/jobs/done1").status_code == 200
    assert client.delete("/api/jobs/run1").status_code == 409       # 运行中 → 409
    assert client.delete("/api/jobs/nope").status_code == 404


def test_delete_case_endpoint(client, tmp_path):
    r = client.request("DELETE", "/api/cases", json={"path": "P1_CLAUDE/0-主题"})
    assert r.status_code == 200
    assert not (tmp_path / "CASES" / "P1_CLAUDE" / "0-主题").exists()   # 目录真删了
    assert client.request("DELETE", "/api/cases", json={"path": "P1_CLAUDE/0-主题"}).status_code == 404


# -- 前端契约 -----------------------------------------------------------------

def test_delete_script_endpoint(client, tmp_path):
    r = client.delete("/api/scripts/s1.json")
    assert r.status_code == 200
    assert not (tmp_path / "scripts" / "s1.json").exists()          # 文件真删了
    assert client.delete("/api/scripts/s1.json").status_code == 404
    assert client.delete("/api/scripts/evil.exe").status_code == 422  # 非 .json 拒删


def test_script_editor_delete_clears_edit_state():
    src = (COMP / "script-editor.js").read_text(encoding="utf-8")
    assert "delScript" in src and '@click.stop="delScript(s)"' in src
    # 删的正是当前编辑稿时必须清空编辑态:防 1.5s 防抖保存把已删文件写回(createBlank 同款坑)
    assert "clearTimeout(saveTimer); saveTimer = null; script.value = null; current.value = null;" in src


def test_manual_page_delete_reuses_cases_endpoint():
    src = (COMP / "manual-page.js").read_text(encoding="utf-8")
    assert "delManual" in src and '@click.stop="delManual(c)"' in src
    assert "back()" in src                                            # 删的是当前打开的 case 时退回列表


def test_jobs_page_delete_button():
    src = (COMP / "jobs-page.js").read_text(encoding="utf-8")
    assert "delJob" in src and 'method: "DELETE"' in src
    assert '@click.stop="delJob(j.id)"' in src                       # 行点击已用于打开卡片,删除须 stop


def test_library_delete_confirmed():
    src = (COMP / "library-page.js").read_text(encoding="utf-8")
    assert "delCase" in src and "不可恢复" in src                     # 物理删目录,确认文案必须含不可恢复
    assert '@click.stop="delCase(c)"' in src                         # 卡片点击已用于打开详情
