# 手工工作台(Manual Workbench)实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** GUI 新增「手工工作台」页:创建/编辑手工 case(代码 textarea+契约 lint)、绑定讲稿、一键 code_only 渲染与配音,打通"讲稿→代码→成片"全程浏览器操作。

**Architecture:** 新路由 `gui/routers/manual.py`(REST 落盘 `CASES/HAND/`)+ `jobs.py` 追加 code_only 任务类型 + 新前端组件 `manual-page.js`(镜像讲稿工作台布局)。管线代码零改动。

**Tech Stack:** FastAPI + TestClient、Vue3(本地 vendor 无构建链)、既有 `--code_only` CLI。

**Spec:** `docs/superpowers/specs/2026-11-09-manual-workbench-design.md`

## Global Constraints

- 测试命令 `cd gui && ../.venv/bin/python -m pytest tests/<file> -v`;前端验证 `node --check` + 真浏览器(8777 实例)。
- 手工 case 统一 `CASES/HAND/<名字>/`;名字校验 `NAME_RE = re.compile(r"^[A-Za-z0-9_\-一-鿿]{1,64}$")`(照 scripts_store.py:8);节 id 校验 `^section_\d+$`。
- **零改动红线**:`src/agent.py`、`postprocess_voice.py`、`list_cases`/cases.py、既有 jobs 端点;jobs.py 仅**追加** code_only 端点。
- 所有写操作限定 HAND 根之下(regex 拒绝路径分隔符 + `is_relative_to` 双保险)。
- lint 是**软提示**:返回 `{"scene_ok": bool, "has_line_frames": bool}`,不硬拒保存。
- 引擎存 case 的 `outline.json` 的 `"engine"` 键(建 case 时写;code_only 已有的 outline 保留逻辑不会覆盖)。
- 删节不重排 id;绑定行数不匹配 422 且**不写任何文件**。
- 提交信息中文、跟随仓库风格。

## Review Focus

1. **路径注入**:name/sid 含 `../`、斜杠、空 → 必须被拒(Task 1/2 测试钉)。
2. **重名 case** → 409 且不覆盖既有目录(Task 1)。
3. **绑定行数不匹配** → 422 且 narration/storyboard **都未落盘**(Task 3)。
4. **删节 storyboard 残留** → 同步移除该节(Task 2)。
5. **加节 id 撞号**(目录已有 section_5,列表 max+1 必须给 6,不是 len+1)(Task 2)。

---

### Task 1: manual.py case 层(创建/列表/详情)+ 注册

**Files:**
- Create: `gui/routers/manual.py`
- Modify: `gui/server.py`(import + include_router,照 :37-44 模式)
- Test: `gui/tests/test_router_manual.py`(新建,fixture 照 test_router_scripts.py:TestClient + FakeManager + tmp_path)

**Interfaces:**
- Produces(Task 2/3/5 依赖):
  - `HAND_DIR(request) -> Path`(=`app.state.cases_root / "HAND"`)
  - `POST /api/manual/cases` body `{name, engine}` → 201 `{"name", "path"}`;重名 409;非法名/引擎 422
  - `GET /api/manual/cases` → `[{name, engine, sections, bound_topic, silent, voiced}]`(silent=第一个 `*_silent.mp4`、voiced=第一个 `*_voiced_subbed.mp4`,绝对路径或 null;engine 从 outline.json 读,缺省 "manim";bound_topic 从 narration_script.json 的 topic 读,无则 null)
  - `GET /api/manual/cases/{name}` → `{name, engine, sections: [{id, file, code}], bound_topic, silent, voiced}`;不存在 404

- [ ] **Step 1: 写失败测试**

```python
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
```

- [ ] **Step 2: 跑测试确认失败**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_router_manual.py -v`
Expected: FAIL(404 路由不存在)

- [ ] **Step 3: 实现 manual.py + server.py 注册**

`NAME_RE` 校验 name、`engine in ("manim","blender","remotion")`;POST 建 `HAND/<name>/` + 写 outline;列表/详情按 Interfaces 探测(`glob("section_*.py") + glob("section_*.tsx")` 合并,数字序)。server.py:37-44 处加两行注册。

- [ ] **Step 4: 跑测试确认通过**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_router_manual.py -v`
Expected: 4 PASS

- [ ] **Step 5: 提交**

```bash
git add gui/routers/manual.py gui/server.py gui/tests/test_router_manual.py
git commit -m "feat(gui): manual 路由 case 层(HAND 目录/创建/列表/详情)"
```

---

### Task 2: 节层(保存+lint / 加节模板 / 删节同步)

**Files:**
- Modify: `gui/routers/manual.py`
- Test: `gui/tests/test_router_manual.py`(追加)

**Interfaces:**
- Consumes: Task 1 的 HAND 布局与 case 定位;引擎→扩展名 `.tsx if remotion else .py`。
- Produces:
  - `PUT /api/manual/cases/{name}/sections/{sid}` body `{code}` → `{"ok", "file", "lint": {"scene_ok", "has_line_frames"}}`;sid 非法 422;case 不存在 404
  - `POST /api/manual/cases/{name}/sections` → `{"id", "file"}`(id = 现有 max 数字 + 1,空目录给 1),按引擎写可渲染模板
  - `DELETE /api/manual/cases/{name}/sections/{sid}` → `{"ok"}`;删代码文件;storyboard.json 存在且含该节 → 移除后回写
  - lint 规则:`scene_ok` = 代码含 `Section<N>Scene`(`N`=sid 数字,与 agent 的 `section_id.title().replace('_','')` 推导一致);`has_line_frames` = 含 `LINE_FRAMES`

- [ ] **Step 1: 写失败测试**(client fixture 复用 Task 1)

```python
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
    assert bad.json()["lint"]["scene_ok"] is False      # 软提示:仍 200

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
```

- [ ] **Step 2: 跑测试确认失败**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_router_manual.py -v`
Expected: 新增用例 FAIL(405/404)

- [ ] **Step 3: 实现**

sid 正则 `^section_\d+$` 拒注入;PUT 按 outline 引擎定扩展名落盘并返回 lint;POST 模板:manim 给含 `LINE_FRAMES`/`FRAME_END`/`Section<N>Scene`/`Text+wait` 的最小可渲场景;remotion 给含 `registerRoot` + import 共享骨架 + `Section<N>Scene` 组件的 entry;blender 给最小 bpy 动画脚本(必须遵守 Blender 5.x 三坑:`media_type='VIDEO'` 先于 `file_format='FFMPEG'`、引擎名 `BLENDER_EEVEE`、文本 `rotation_euler.x=math.pi/2`);DELETE 删文件 + storyboard 条件移除。

- [ ] **Step 4: 跑测试确认通过**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_router_manual.py -v`
Expected: 全部 PASS

- [ ] **Step 5: 提交**

```bash
git add gui/routers/manual.py gui/tests/test_router_manual.py
git commit -m "feat(gui): manual 节层(保存+lint/引擎模板加节/删节同步 storyboard)"
```

---

### Task 3: 绑定讲稿

**Files:**
- Modify: `gui/routers/manual.py`(顶部 `from scripts_store import load_script`)
- Test: `gui/tests/test_router_manual.py`(追加)

**Interfaces:**
- Consumes: `scripts_store.load_script(store_dir, filename)`(校验+读取讲稿库 JSON);Task 1/2 的 case 与节。
- Produces: `POST /api/manual/cases/{name}/bind` body `{script_name}` → `{"ok", "sections": N}`:
  - 讲稿不存在 422;讲稿节数 ≠ 该 case 现有代码节数 → 422(detail 给两边数量),**不写任何文件**
  - 成功:写 `narration_script.json`(讲稿原文拷贝)+ `storyboard.json`(每节 `{id: section_N, title, lecture_lines: lines, animations: []}`)——幂等,重复绑定即刷新

- [ ] **Step 1: 写失败测试**

```python
def _mk_script(client, tmp_path, name="s1", n=1):
    import json
    data = {"topic": "T", "sections": [
        {"id": f"section_{i+1}", "title": f"节{i+1}", "lines": [f"第{i+1}节口播"]} for i in range(n)]}
    (tmp_path / "scripts" / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False))

def test_bind_writes_narration_and_storyboard(client, tmp_path):
    _mk(client); _mk_script(client, tmp_path)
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
```

注意:bind 校验的"代码节数"= glob section_*.py/.tsx 合并数(与 Task 1 详情一致)。

- [ ] **Step 2: 跑测试确认失败**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_router_manual.py -v`
Expected: 新增用例 FAIL(404)

- [ ] **Step 3: 实现**

先 load_script(422 语义复用)→ 数代码节 → 不匹配 422 → 拷贝写两文件(store 路径:`request.app.state.store_dir`)。

- [ ] **Step 4: 跑测试确认通过**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_router_manual.py -v`
Expected: 全部 PASS

- [ ] **Step 5: 提交**

```bash
git add gui/routers/manual.py gui/tests/test_router_manual.py
git commit -m "feat(gui): manual 绑定讲稿(拷贝 narration+生成 storyboard,行数不匹配拒写)"
```

---

### Task 4: jobs.py code_only 任务类型

**Files:**
- Modify: `gui/routers/jobs.py`(追加端点)
- Test: `gui/tests/test_router_jobs.py`(追加;复用该文件既有 fixture)

**Interfaces:**
- Consumes: 既有 `_resolve_case`(cases_root 相对路径 + 越界护栏);Task 1 的 outline engine 约定。
- Produces: `POST /api/jobs/code_only` body `{case_dir, force?}` → `{"job_id"}`;cmd = `[venv_py, "agent.py", "--code_only", "--case_dir", <abs>, "--engine", <outline.json["engine"] 缺省 "manim">]` + force 时追加 `"--force_code_render"`;mutex="pipeline";case 不存在 404。

- [ ] **Step 1: 写失败测试**(在 test_router_jobs.py 既有 client/fake 基础上)

```python
def test_code_only_job_cmd(tmp_path, ...):   # 按该文件既有 fixture 写法
    (tmp_path / "HAND/demo").mkdir(parents=True)
    (tmp_path / "HAND/demo/outline.json").write_text('{"topic": "T", "engine": "remotion"}')
    r = client.post("/api/jobs/code_only", json={"case_dir": "HAND/demo", "force": True})
    assert r.status_code == 200
    cmd = fake.calls[-1]["cmd"]
    assert cmd[1:4] == ["agent.py", "--code_only", "--case_dir"]
    assert "--engine" in cmd and cmd[cmd.index("--engine") + 1] == "remotion"
    assert "--force_code_render" in cmd and fake.calls[-1]["mutex"] == "pipeline"

def test_code_only_job_404(tmp_path):
    assert client.post("/api/jobs/code_only", json={"case_dir": "HAND/ghost"}).status_code == 404
```

- [ ] **Step 2: 跑测试确认失败**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_router_jobs.py -v`
Expected: 新增用例 FAIL(404 路由不存在)

- [ ] **Step 3: 实现**

照 jobs.py:27-51 pipeline 端点形状:resolve → 读 outline engine → 拼 cmd → `start("code_only", cmd, mutex="pipeline")`。

- [ ] **Step 4: 跑测试确认通过**

Run: `cd gui && ../.venv/bin/python -m pytest tests/test_router_jobs.py -v`
Expected: 全部 PASS(含既有用例)

- [ ] **Step 5: 提交**

```bash
git add gui/routers/jobs.py gui/tests/test_router_jobs.py
git commit -m "feat(gui): code_only 任务类型(引擎读 outline,复用 pipeline 互斥)"
```

---

### Task 5: 前端 manual-page.js + 注册 + 浏览器全流程

**Files:**
- Create: `gui/static/components/manual-page.js`
- Modify: `gui/static/app.js`(nav 项 `{view:"manual", label:"手工工作台", ico:"🔧"}` + 组件注册)、`gui/static/index.html`(script 标签,照既有组件)

**Interfaces:**
- Consumes: Task 1-4 全部 REST;`GET /api/scripts`(绑定下拉);既有 `POST /api/jobs/postprocess` `{case_dir: "HAND/<名字>"}`;媒体播放 `/api/cases-media/<path 去 CASES/ 前缀>`(照 library-page.js:90-91 的 rel 推导)。
- Produces: 无(纯前端)。

- [ ] **Step 1: 写组件**

模板照 spec 页面形态:左栏(新建表单:名字/引擎单选 manim 默认 + case 列表:名字/引擎徽章/节数/绑定主题);右栏详情(绑定下拉+重新绑定、节卡片 textarea 等宽字体+lint 提示行+[保存本节]、[+ 加一节]/删节 confirm、[🎬 code_only 渲染]+□强制全渲、[🎙 配音+字幕]、无声片/成片 `<video>` 播放)。逻辑照 script-editor 模式:`pollJob(id)` 轮询 `/api/jobs/{id}` 至非 running 后刷新详情;保存/加删节后刷新详情与列表。

- [ ] **Step 2: 语法检查 + 真浏览器全流程**

Run: `node --check gui/static/components/manual-page.js`(无输出)
Run: `sh gui.sh` 已在跑(8777),浏览器执行:
1. 新建 case `manual-test`(manim)→ 列表出现、详情空
2. 「+ 加一节」→ 模板代码可见 → 编辑文本 → 「保存本节」→ lint 提示消失/符合预期
3. 绑定 `smoke.json`(1 节 5 行,与 1 节匹配)→ 当前主题显示
4. 「code_only 渲染」→ job 完成 → 无声片 `<video>` 可播
5. 「配音+字幕」→ job 完成 → 成片 `<video>` 可播
6. 作品库出现 `HAND | manual-test` 且成片可播
7. 删节(确认弹窗)→ 节数减一

- [ ] **Step 3: 回归 + 清理 + 提交**

Run: `cd gui && ../.venv/bin/python -m pytest tests/ -q`
Expected: 全部 PASS(已知 review E2E 偶发按台账 ruling 重跑分辨)
浏览器流程验证后删除测试产物 `src/CASES/HAND/manual-test/`(保留 HAND 目录或一并删)。

```bash
git add gui/static/components/manual-page.js gui/static/app.js gui/static/index.html
git commit -m "feat(gui): 手工工作台页面(代码编辑+lint/绑定讲稿/渲染配音一键化)"
```
