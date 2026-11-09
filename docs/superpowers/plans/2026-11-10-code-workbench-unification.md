# 代码工作台统一视图 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 作品溯源打通——代码工作台(更名)统看/可编辑所有 case 的代码;讲稿工作台增加只读作品快照档案区;作品库假 case 过滤并加跳转链接。

**Architecture:** manual 路由把 case 标识泛化为 `{prefix}/{name}`(全 case 枚举+结构操作 HAND 守卫+narrations 端点);cases.py list_cases 加 case 文件过滤;三处前端升级。jobs.py 与 src/ 零改动。

**Tech Stack:** FastAPI + TestClient、Vue3 本地 vendor。

**Spec:** `docs/superpowers/specs/2026-11-10-code-workbench-unification-design.md`

## Global Constraints

- 测试 `cd gui && ../.venv/bin/python -m pytest tests/<file> -v`;前端 `node --check` + 真浏览器。
- **零改动红线**:`src/` 全部、`gui/routers/jobs.py`、script-editor 既有母本编辑行为、HAND 内既有功能。
- prefix/name 均过 `NAME_RE`(同 manual.py 既有),sid 过 `^section_\d+$`;`structural = (prefix=="HAND")`。
- case 文件判定(枚举/过滤共用):目录含 `section_*.py|section_*.tsx|storyboard.json|narration_script.json|outline.json` 之一。
- 快照永远只读;「存为母本」走既有 `PUT /api/scripts/{name}`。
- URL:视图键保持 `manual`(nav 标签改「代码工作台」);直开参数从 hash 解析(`#/manual?case=<prefix>/<name>`,非 location.search)。
- 提交信息中文。

## Review Focus

1. **注入面扩大**(prefix 现在来自目录名)→ NAME_RE + is_relative_to 双保险,prefix/name 含 `/`、`..` 全拒(Task 2 测试)。
2. **非 HAND 结构操作**(加/删节/绑定)→ 403,不写任何文件(Task 2)。
3. **list_cases 过滤误伤** → 真生成 case(SMOKE 类)与 HAND case 必须保留,只滤 `voice_work/__pycache__/media`(Task 1 用复刻目录树钉)。
4. **旧路由删除的连带** → test_router_manual.py 既有用例须全部迁移到 `{prefix}/{name}` 形态,不许静默删用例(Task 2)。
5. **快照存母本的覆盖风险** → 名字与既有讲稿同名时 PUT 是覆盖语义,前端 confirm 提示(Task 4)。

---

### Task 1: 作品库假 case 过滤(+ spec/plan 入库)

**Files:**
- Modify: `gui/cases.py`(`list_cases` 二层循环加过滤)
- Test: `gui/tests/test_cases.py`(追加)

**Interfaces:**
- Produces: `list_cases` 行为变更——仅列含 case 文件的二层目录;字段不变。

- [ ] **Step 1: 写失败测试**(照该文件既有 tmp CASES 构造模式;若 fixture 形态不同,以现有测试为准迁移)

```python
def test_list_cases_filters_non_case_dirs(tmp_path):
    # 真 case:含 outline;假目录:voice_work/__pycache__/media 等工作子目录
    real = tmp_path / "P_CLAUDE" / "0-主题"
    real.mkdir(parents=True)
    (real / "outline.json").write_text('{"topic": "T"}')
    for junk in ("voice_work", "__pycache__", "media"):
        (tmp_path / "P_CLAUDE" / junk).mkdir()
    items = list_cases(tmp_path)
    assert [i["dir_name"] for i in items] == ["0-主题"]
```

- [ ] **Step 2: RED** — Run: `pytest tests/test_cases.py -q`;Expected: 新用例 FAIL(列 4 项)
- [ ] **Step 3: 实现** — 二层循环内 `if not any(case 标记文件存在): continue`(标记集见 Global Constraints)
- [ ] **Step 4: GREEN** — 全文件 PASS
- [ ] **Step 5: 提交(含 spec+plan)**

```bash
git add gui/cases.py gui/tests/test_cases.py docs/superpowers/specs/2026-11-10-code-workbench-unification-design.md docs/superpowers/plans/2026-11-10-code-workbench-unification.md
git commit -m "fix(gui): list_cases 过滤无 case 文件的工作子目录(消灭 voice_work 等假条目)"
```

---

### Task 2: manual 路由泛化(prefix/name + 结构守卫 + narrations)

**Files:**
- Modify: `gui/routers/manual.py`
- Test: `gui/tests/test_router_manual.py`(既有用例迁移 + 新增)

**Interfaces:**
- Produces(Task 3/4 依赖):
  - `GET /api/manual/cases` → `[{prefix, name, engine, sections, bound_topic, silent, voiced, structural}]`(全 case,mtime 降序)
  - `GET|PUT /api/manual/cases/{prefix}/{name}[/sections/{sid}]`(详情/改码:任意 case)
  - `POST .../sections`、`DELETE .../sections/{sid}`、`POST .../bind` → 非 HAND 403 `{"detail": "结构操作仅限 HAND case"}`
  - `GET /api/manual/narrations` → `[{prefix, name, topic, sections, lines, voiced}]`
  - `GET /api/manual/cases/{prefix}/{name}/narration` → 快照 JSON(无则 404)
  - 删除旧单段路由(`POST /api/manual/cases` 创建仍保留,**仅在 HAND 下建**,body 不变)

- [ ] **Step 1: 迁移+新增测试**

既有 `client` fixture 的 cases_root=tmp_path:建 `HAND/demo`(经 POST)、再手工铺 `GEN_CLAUDE/0-x`(outline+section_1.py+storyboard+narration)。全部既有用例改调 `{prefix}/{name}` 形态(语义不变);新增:

```python
def test_list_includes_generated_cases_and_marks_structural(client, tmp_path):
    gen = tmp_path / "GEN_CLAUDE" / "0-x"; gen.mkdir(parents=True)
    (gen / "outline.json").write_text('{"topic": "x", "engine": "remotion"}')
    (gen / "section_1.py").write_text("LINE_FRAMES = [30]")
    lst = client.get("/api/manual/cases").json()
    names = {(c["prefix"], c["name"]) for c in lst}
    assert ("GEN_CLAUDE", "0-x") in names and ("HAND", "demo") in names
    d = {c["name"]: c for c in lst}
    assert d["0-x"]["structural"] is False and d["demo"]["structural"] is True
    assert d["0-x"]["engine"] == "remotion"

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

def test_path_injection_via_prefix(client):
    assert client.get("/api/manual/cases/..%2Fesc/demo").status_code in (400, 404, 422)
    assert client.get("/api/manual/cases/a/b").status_code == 404   # 不存在即 404,不越界

def test_narrations_index_and_read(client, tmp_path):
    import json
    gen = tmp_path / "GEN_CLAUDE" / "0-x"; gen.mkdir(parents=True)
    (gen / "outline.json").write_text('{"topic": "x"}')
    (gen / "narration_script.json").write_text(json.dumps(
        {"topic": "T", "sections": [{"id": "section_1", "title": "一", "lines": ["a", "b"]}]}, ensure_ascii=False))
    idx = client.get("/api/manual/narrations").json()
    assert idx[0]["topic"] == "T" and idx[0]["lines"] == 2
    snap = client.get("/api/manual/cases/GEN_CLAUDE/0-x/narration").json()
    assert snap["sections"][0]["lines"] == ["a", "b"]
```

- [ ] **Step 2: RED** — 新形态路由全部 404/405
- [ ] **Step 3: 实现** — `_iter_cases(root)` 全枚举+过滤;`_case_dir(request, prefix, name)` 双 regex 定位;`_summary` 加 prefix/structural;PUT 任意 case、结构三端点 `prefix != "HAND"` 抬 403;删旧单段 GET/PUT/POST-sections/DELETE/bind 路由(创建端点保留);narrations 两端点
- [ ] **Step 4: GREEN** — test_router_manual.py 全 PASS
- [ ] **Step 5: 提交**

```bash
git add gui/routers/manual.py gui/tests/test_router_manual.py
git commit -m "feat(gui): manual 路由泛化为全 case 视图(prefix/name/结构守卫/narrations 索引)"
```

---

### Task 3: 前端代码工作台升级

**Files:**
- Modify: `gui/static/components/manual-page.js`、`gui/static/app.js`(nav 标签「代码工作台」)

**Interfaces:**
- Consumes: Task 2 全部端点;`jobs` 既有端点(case_dir 现传 `<prefix>/<name>`)。

- [ ] **Step 1: 实现** — nav 标签改「代码工作台」;列表项显示 prefix 徽章 + 名字,`structural=false` 徽章置灰;打开/保存/渲染/配音全部 `{prefix}/{name}`;「+ 加一节/删除节/绑定讲稿/重新绑定」区域 `v-if="detail.structural"`;`onMounted` 解析 `location.hash` 中 `?case=`(形如 `#/manual?case=GEN_CLAUDE/0-x`,用 `hash.split('?')[1]` + URLSearchParams)自动打开
- [ ] **Step 2: node --check**
- [ ] **Step 3: 提交**

```bash
git add gui/static/components/manual-page.js gui/static/app.js
git commit -m "feat(gui): 代码工作台统看全部 case(更名/prefix 徽章/结构操作限 HAND/URL 直开)"
```

---

### Task 4: 讲稿快照档案区 + 作品库跳转 + 浏览器全流程 + 回归

**Files:**
- Modify: `gui/static/components/script-editor.js`(左栏快照卡 + 右栏只读快照视图)、`gui/static/components/library-page.js`(详情加链接)

**Interfaces:**
- Consumes: `GET /api/manual/narrations`、`GET /api/manual/cases/{p}/{n}/narration`、既有 `PUT /api/scripts/{name}`、Task 3 的 `#/manual?case=`。

- [ ] **Step 1: 实现** — script-editor:左栏第三卡「作品讲稿快照」(索引列表:topic/节数/行数/是否已配音);点击→fetch 快照→右栏只读视图(节卡片:标题+行文本,无输入框)+「存为讲稿库母本」按钮(prompt 默认 `快照_<topic>`,重名 confirm 提示覆盖)→PUT 落库→`loadList()+open(名)`。library:详情操作区加 `<a :href="'#/manual?case='+encodeURIComponent(c.prefix+'/'+c.dir_name)">💻 在代码工作台打开</a>`
- [ ] **Step 2: node --check ×2**
- [ ] **Step 3: 浏览器全流程**(8777 重启加载新后端;测试用一次性 GEN case,不碰真实生成 case 的文件):
  1. 代码工作台:列表含 SMOKE 等生成 case(prefix 徽章、无结构按钮)且**无** HAND-DEMO 假条目
  2. 打开一次性 GEN case → 编辑代码保存(lint 正常)→ 结构按钮不可见
  3. HAND case(demo):加节/绑定等全功能如常
  4. 讲稿工作台:快照区列出 GEN case 快照 → 打开只读 → 「存为母本」→ 讲稿库出现且可编辑
  5. 作品库:case 详情「在代码工作台打开」→ 落位正确;假 case 消失
  6. 清理一次性产物(需用户已授权的同类清理;rm 被拒则留待用户)
- [ ] **Step 4: 回归** — `pytest tests/ -q` 全绿(已知 retime 偶发按台账裁决重跑分辨)
- [ ] **Step 5: 提交**

```bash
git add gui/static/components/script-editor.js gui/static/components/library-page.js
git commit -m "feat(gui): 讲稿工作台作品快照档案区(只读+存为母本)与作品库跳转代码工作台"
```
