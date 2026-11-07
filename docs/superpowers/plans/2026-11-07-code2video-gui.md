# Code2Video GUI 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 一条 `sh gui.sh` 启动本地网页,覆盖 讲稿生成/编辑 → 视频生成与单节重生成 → 配音字幕 → 作品播放 全流程。

**Architecture:** FastAPI 后端(gui/)以子进程方式调用现有管线脚本(gen_script.py / agent.py / postprocess_voice.py),JobManager 管理任务生命周期并用 SSE 推送解析后的进度;前端为无构建链的 Vue 3 单页(依赖本地 vendor)。管线脚本仅新增两个入口:`--regen_section`(单节重生成)与 `--from N`(讲稿续写)。

**Tech Stack:** Python 3.13(现有 .venv)、FastAPI + uvicorn(requirements-gui.txt 独立)、Vue 3 + SortableJS(vendored)、edge-tts(行级缓存)。

**Spec:** `docs/superpowers/specs/2026-11-07-code2video-gui-design.md`

## Global Constraints

- 绑定 127.0.0.1,不提供鉴权(单机单人)
- GUI 后端禁止复制管线逻辑:一切生成动作 = 子进程执行 `.venv/bin/python <现有脚本>`,cwd=`src`
- GUI 依赖只进 `gui/requirements-gui.txt`,不改动 `src/requirements.txt`
- 前端无 npm/构建链;Vue/SortableJS 从 `gui/static/vendor/` 加载
- 界面中文;API key 读写 `src/api_config.json`
- 所有 pytest 在 `/Users/doushabao/Code2Video/.venv` 下运行,测试文件放 `gui/tests/`

## Review Focus

1. **视频进度条拖动**:`<video>` seek 需要 HTTP 206 Range 响应,全量 200 会导致无法拖动 → Task 9 加 Range 请求测试
2. **双击「开始」起两个管线任务**:互斥锁必须在 JobManager 层,仅靠前端禁用按钮不够 → Task 3 加并发 start 测试
3. **取消后残留 manim 子进程**:子进程必须 `start_new_session=True` 起组,`os.killpg` 杀组 → Task 3 加进程组存活检查
4. **外部编辑器改坏讲稿 JSON**(缺 lines/非 JSON):store 层校验返回 422 而非 500 → Task 4 加坏文件测试
5. **SSE 重连丢进度**:浏览器刷新后应从环形缓冲回放最近日志且任务状态仍在 → Task 3 加「start→断开→重新订阅收到历史」测试

---

### Task 1: GUI 骨架与启动器

**Files:**
- Create: `gui/server.py`、`gui/requirements-gui.txt`、`gui.sh`、`gui/tests/test_server.py`、`gui/static/index.html`(占位)、`gui/static/vendor/.gitkeep`

**Interfaces:**
- Produces: `create_app() -> FastAPI`(gui/server.py,含 `/api/health` 与 static 挂载);`sh gui.sh` 启动并自动开浏览器

- [ ] **Step 1: 写失败测试** — `gui/tests/test_server.py::test_health_and_static`:`TestClient(create_app())` 断言 `GET /api/health` 返回 `{"status":"ok"}`,`GET /` 返回 200 且含 `<div id="app">`
- [ ] **Step 2: 运行确认失败** — `cd gui && ../.venv/bin/python -m pytest tests/test_server.py -v`,预期 import error
- [ ] **Step 3: 实现** — `requirements-gui.txt` 固定 `fastapi`/`uvicorn`(写入当前可用版本 pin);`server.py`:`create_app()` 挂 JSON 路由 `/api/health`、`app.mount("/", StaticFiles(directory=gui/static, html=True))`;`gui.sh`:激活 venv → `uvicorn server:app --host 127.0.0.1 --port ${GUI_PORT:-8777}` 后台起 → `open http://localhost:8777`(端口被占则提示换 GUI_PORT)
- [ ] **Step 4: vendor 依赖** — 下载 `vue.global.prod.js` 与 `Sortable.min.js`(经代理 127.0.0.1:7897)存入 `gui/static/vendor/`,index.html 占位引用
- [ ] **Step 5: 验证** — pytest 通过;`sh gui.sh` 后 `curl -s localhost:8777/api/health` 返回 ok,浏览器自动打开
- [ ] **Step 6: Commit** — `git add gui gui.sh && git commit -m "feat(gui): FastAPI skeleton, launcher, vendored frontend deps"`

### Task 2: 进度解析器 progress.py

**Files:**
- Create: `gui/progress.py`、`gui/tests/test_progress.py`

**Interfaces:**
- Produces: `parse_line(line: str) -> dict | None`,返回事件字典,`type` ∈ {`chunk`,`section_debug`,`section_done`,`section_failed`,`render_ok`,`voice_done`,`video_done`,`final_done`},字段见测试

- [ ] **Step 1: 写失败测试** — 用真实日志行断言:`"== Storyboard chunk 3 done: 9/55 sections"` → `{"type":"chunk","done":9,"total":55}`;`"🔧 概率论思想 Debugging section_6 (attempt 2/10)"` → `{"type":"section_debug","section":"section_6","attempt":2,"max":10}`;`"✅ 概率论思想 section_6 finished"` → `{"type":"section_done","section":"section_6"}`;`"✅ section_5 video rendered successfully: /path/Section5Scene.mp4"` → `{"type":"render_ok","section":"section_5","path":"/path/Section5Scene.mp4"}`;`"  section_1: 配音完成 (26.1s)"` → `{"type":"voice_done","section":"section_1","seconds":26.1}`;`"🎉 Video generated success: /path/x.mp4"` → `{"type":"video_done","path":"/path/x.mp4"}`;`"成片: /path/y.mp4 (133.5s)"` → `{"type":"final_done","path":"/path/y.mp4"}`;无关行 → `None`
- [ ] **Step 2: 运行确认失败**
- [ ] **Step 3: 实现** — 一个 `(regex, handler)` 列表顺序匹配,中文/emoji 原样进 pattern
- [ ] **Step 4: 验证通过**
- [ ] **Step 5: Commit** — `git commit -m "feat(gui): pipeline log progress parser"`

### Task 3: JobManager(jobs.py)

**Files:**
- Create: `gui/jobs.py`、`gui/tests/test_jobs.py`

**Interfaces:**
- Produces:
  - `class JobManager(VENV_PY, SRC_DIR, state_path)`:`.start(kind: str, cmd: list[str], mutex: str|None) -> str`(job_id=uuid;`mutex` 为 `"pipeline"`/`"postprocess"`/None,同 mutex 运行中则 raise `MutexHeldError`);`.get(job_id) -> dict`(id/kind/status/mutex/pid/started_at);`.log_tail(job_id, n=500) -> list[str]`;`.events(job_id) -> generator[dict]`(先回放缓冲再阻塞等新,dict 含 `{"log": line}` 或 `{"event": parse_line 结果}`);`.cancel(job_id) -> bool`(killpg);`.recover()`(启动时按 `gui_state.json` 逐个检测 PID,死亡→`interrupted`)
  - subprocess 统一 `start_new_session=True`、`cwd=SRC_DIR`、stdout/stderr 合并按行读入环形缓冲(容量 2000)
  - 状态机:`running → (done|failed|cancelled|interrupted)`,退出码 0=done
- Consumes: Task 2 `parse_line`

- [ ] **Step 1: 写失败测试** — 用假命令测:`["/bin/sh","-c","echo '== Storyboard chunk 1 done: 4/55 sections'; sleep 30"]`:start→events 先收到 log 行再收到 `event` 为 chunk;`test_mutex_rejects_second_pipeline`(同 mutex 二次 start 抛 MutexHeldError);`test_cancel_kills_group`(起 `sh -c "sleep 300 & wait"`,cancel 后 `os.killpg(pid,0)` 抛 ProcessLookupError);`test_sse_replay_after_resubscribe`(订阅收 2 条 → 新订阅者 `log_tail` 能拿回同内容);`test_recover_marks_dead_interrupted`(写入 state 文件含 PID 999999 → recover 后 status=interrupted)
- [ ] **Step 2: 确认失败**
- [ ] **Step 3: 实现** — 线程 per job 读 stdout;`collections.deque(maxlen=2000)` + `queue.Queue` 广播;state 每次 start/终态时写 `src/gui_state.json`
- [ ] **Step 4: 验证通过**
- [ ] **Step 5: Commit** — `git commit -m "feat(gui): subprocess JobManager with mutex, SSE bus, recovery"`

### Task 4: 讲稿库 scripts_store.py

**Files:**
- Create: `gui/scripts_store.py`、`gui/tests/test_scripts_store.py`

**Interfaces:**
- Produces:
  - `list_scripts(store_dir) -> list[dict]`(name/mtime/topic/sections/lines/est_seconds)
  - `load_script(store_dir, name) -> dict`(坏 JSON 或缺 `sections[].lines` 抛 `InvalidScriptError`)
  - `save_script(store_dir, name, data)`(同名覆盖;先写 `.tmp` 再 rename 原子替换)
  - `estimate_seconds(lines: list[str]) -> float`(口径:`sum(len(l) for l in lines) / 3.5` 字/秒,与编辑器底栏一致)
  - name 规则:`^[A-Za-z0-9_\-一-鿿]{1,64}\.json$`,违规抛 InvalidScriptError

- [ ] **Step 1: 写失败测试** — 含:合法保存后可加载;`{"sections":[{"id":"s1"}]}`(缺 lines)→ InvalidScriptError;写入非 JSON 文件后 load → InvalidScriptError;`estimate_seconds(["向量有大小和方向"])`(8 字)≈ 8/3.5;非法名 `../evil.json` → InvalidScriptError
- [ ] **Step 2~4: 失败→实现→通过**(tmp_path fixture 当 store_dir)
- [ ] **Step 5: Commit** — `git commit -m "feat(gui): narration script store with atomic save and validation"`

### Task 5: TTS 行级缓存 tts_cache.py + 与 postprocess 贯通

**Files:**
- Create: `gui/tts_cache.py`、`gui/tests/test_tts_cache.py`
- Modify: `src/postprocess_voice.py`(`build_section_audio` 增加可选缓存)

**Interfaces:**
- Produces: `synthesize(text: str, voice: str, cache_dir: Path, synth=edge_tts_save) -> Path`,mp3 路径 = `cache_dir/sha256((text+voice).encode())[:16].mp3`;`synth` 可注入(签名 `(text, voice, out_path) -> None` 的同步包装);命中缓存不调 synth
- Produces: `postprocess_voice.py` 新增 `--tts-cache <dir>` 参数:`tts_line()` 改为先查 `sha256((text+voice))[:16].mp3`,命中跳过合成;键算法与 gui/tts_cache 逐字节一致(spec:试听与正式配音共用缓存)
- Consumes(Task 9 起):GUI 启动 postprocess 时统一传 `--tts-cache src/tts_cache`

- [ ] **Step 1: 写失败测试** — 注入假 synth(写 3 字节文件并计数):首次调用 synth=1 次且文件存在;同 text+voice 第二次 synth 仍 1 次;换 voice 计数 +1;另测 `postprocess_voice.build_section_audio(["测试行"], work, voice, cache_dir=预置缓存目录)` 不触发 edge-tts(缓存命中,断言输出 wav 时长>0)
- [ ] **Step 2~4: 失败→实现→通过**
- [ ] **Step 5: 集成验证(真实 edge-tts,不进 CI 断言)** — 手动跑一次 `synthesize("向量有大小和方向", "zh-CN-XiaoxiaoNeural", cache_dir)`;再对任一已有 case 跑带 `--tts-cache` 的 postprocess,二次执行时秒级完成(全部命中)
- [ ] **Step 6: Commit** — `git commit -m "feat(gui): per-line TTS cache shared by preview and postprocess"`

### Task 6: 讲稿路由 routers/scripts.py

**Files:**
- Create: `gui/routers/__init__.py`、`gui/routers/scripts.py`、`gui/tests/test_router_scripts.py`
- Modify: `gui/server.py`(注册路由,注入单例 `JobManager`/store 目录)

**Interfaces:**
- Consumes: Task 3 `JobManager.start(mutex=None)`、Task 4 store、Task 5 `synthesize`
- Produces(全部挂 `/api`):
  - `GET /api/scripts` → `list_scripts` 结果
  - `GET /api/scripts/{name}`、`PUT /api/scripts/{name}`(body=script dict;InvalidScriptError→422)
  - `POST /api/scripts/generate` body `{topic, minutes|sections, audience, name}` → 组命令 `[VENV_PY, "gen_script.py", topic, "-o", <store>/<name>.json, "--sections", N]` 经 `jobs.start("script_gen", cmd, mutex=None)` 启动,返回 `{job_id}`(minutes 时换算 `round(minutes*60/33)`)
  - `POST /api/scripts/generate/resume` body `{name, from_section}` → 同上但加 `--from N`
  - `GET /api/scripts/tts-preview?text=..&voice=..` → `FileResponse(mp3)`
- 路由的 JobManager 依赖经 `app.state.jobs` 注入,测试用 FakeManager(实现 `.start(kind, cmd, mutex)` 记录参数返回 "job-1")

- [ ] **Step 1: 写失败测试** — TestClient:PUT 后 GET 一致;PUT 坏 schema → 422;generate 生成正确命令参数(断言 FakeManager 收到的 cmd 含 `--sections` 与 `-o` 路径);tts-preview 经假 synth 返回 200 且 content-type audio
- [ ] **Step 2~4: 失败→实现→通过**
- [ ] **Step 5: Commit** — `git commit -m "feat(gui): script store REST + draft generation job"`

### Task 7: gen_script.py 续写入口 `--from N`

**Files:**
- Modify: `src/gen_script.py`
- Test: `gui/tests/test_gen_script_resume.py`

**Interfaces:**
- Produces: `--from N`(int):读取 `-o` 已有文件,跳过标题规划(沿用已有 titles?已有文件未存 titles → 重新规划但要求与已生成节数对齐:改为从已有 sections 提取已完成标题上下文,仅生成第 N..M 节并 append 落盘);CLI 行为:`gen_script.py "主题" -o x.json --sections 9 --from 5` 只生成第 5-9 节
- 实现约束:复用现有 BATCH 循环,`start_idx = max(0, from_n - 1)`;`prev_tail` 取自已有文件最后一节末行;已有节数 < N-1 时报错退出

- [ ] **Step 1: 写失败测试** — monkeypatch `call_json`:预置含 4 节的 x.json 与假 titles 返回,调 main(参数化 argv)→ 输出文件 4+2 节且第 5 节 id=section_5;`--from 6`(已有 4 节)→ SystemExit
- [ ] **Step 2~4: 失败→实现→通过**(测试里 `sys.argv` patch)
- [ ] **Step 5: 真实验证** — 对 `/tmp/c2v_script_9sec.json` 副本跑 `--from 9 --sections 10`,确认只新增第 10 节(花 1 次 LLM 调用)
- [ ] **Step 6: Commit** — `git commit -m "feat(pipeline): gen_script --from N resume"`

### Task 8: agent.py 单节重生成入口

**Files:**
- Modify: `src/agent.py`(新增 `--regen_section`/`--case_dir` 参数与 `TeachingVideoAgent.regen_section(section_id)` 方法)
- Test: `gui/tests/test_agent_regen.py`

**Interfaces:**
- Consumes: case 目录内冻结的 `storyboard.json` 与 `narration_script.json`
- Produces:
  - CLI:`agent.py --regen_section section_5 --case_dir <dir> [--no_feedback]`:不走 outline/storyboard;构造 RunConfig(api=request_claude_token)→ TeachingVideoAgent(以 case 目录为 output_dir)→ `regen_section(section_id)`:删除该节旧 `section_N.py` 与 `media/videos/section_N`,取 storyboard 该节走 `generate_section_code` → `render_section`(含满 `max_fix_bug_tries` 后整节重生成的既有自愈),完成打印 `✅ section_N regenerated: <video_path>`
  - 节不存在 / storyboard 缺失 → 打印错误退出码 2
- [ ] **Step 1: 写失败测试** — fixture(tmp_path 内自造最小 case):手写 `storyboard.json`(2 节,含 lecture_lines/animations)、`outline.json`、`narration_script.json`、旧 `section_5.py`;monkeypatch `generate_section_code` 返回合法代码字符串、`render_section` 返回 True:断言 regen 后旧 section_5.py 被删、新代码写回、状态打印含 regenerated;`regen_section("section_99")` → ValueError
- [ ] **Step 2~4: 失败→实现→通过**(注意 agent.py 顶层 `if __name__ == "__main__"` 不受影响;`--regen_section` 分支在 main 里提前 return,不进入 run_Code2Video)
- [ ] **Step 5: 真实验证** — 对 FOURIER case 实跑 `--regen_section section_1`(真实 LLM 一次,约 1 分钟),确认新视频时间戳更新
- [ ] **Step 6: Commit** — `git commit -m "feat(pipeline): single-section regeneration entry"`

### Task 9: 任务路由 routers/jobs.py + 案例扫描 cases.py

**Files:**
- Create: `gui/cases.py`、`gui/routers/jobs.py`、`gui/routers/cases.py`、`gui/tests/test_router_jobs.py`、`gui/tests/test_cases.py`
- Modify: `gui/server.py`

**Interfaces:**
- Consumes: Task 3 JobManager、Task 8 CLI 入口
- Produces:
  - `POST /api/jobs/pipeline` body `{script_name, prefix, feedback: bool}` → cmd=`[VENV_PY,"agent.py","--API","claude","--folder_prefix",prefix,"--script_file",<store>/<name>.json,"--parallel","--no_assets", feedback?"--use_feedback":"--no_feedback"]`,mutex="pipeline"
  - `POST /api/jobs/postprocess` body `{case_dir}` → cmd=`[VENV_PY,"postprocess_voice.py",case_dir,"--tts-cache",<SRC_DIR>/tts_cache]`,mutex="postprocess"
  - `POST /api/jobs/regen` body `{case_dir, section_id}` → cmd=`[VENV_PY,"agent.py","--regen_section",sid,"--case_dir",case_dir,"--no_feedback"]`,mutex="pipeline"
  - `GET /api/jobs` → 全部任务快照;`GET /api/jobs/{id}/events`(SSE:`text/event-stream`,`data:` 为 Task 3 事件);`POST /api/jobs/{id}/cancel`
  - `cases.list_cases(cases_root) -> list[dict]`(dir/前缀/主题/节数/成片路径或 None/时长);`cases.case_detail(case_dir) -> dict`(storyboard sections+narration_script 行+每节视频路径+SRT 路径)
  - `GET /api/cases`、`GET /api/cases/{path}`、`GET /api/cases-media/<相对路径>`(FileResponse)、`POST /api/cases/reveal` body `{path}` → `open -R`
- 路径安全:所有接受路径的端点 `resolve()` 后必须位于 `src/CASES` 或 `src/scripts` 下,否则 403

- [ ] **Step 1: 写失败测试** — FakeManager 断言三种 cmd 组装正确(含 feedback 开关两种);`test_range_video`:`GET /api/cases-media/<真实小 mp4>` 带 `Range: bytes=0-99` → 206 且 `Content-Range` 头;`test_path_escape`:body path=`/etc/passwd` → 403;cases.list 对临时构造的 CASES 树返回正确摘要(用 480p15 假 mp4=touch 空文件+手工 json)
- [ ] **Step 2~4: 失败→实现→通过**
- [ ] **Step 5: Commit** — `git commit -m "feat(gui): jobs/cases routers with SSE, range streaming, path guard"`

### Task 10: 设置路由 routers/settings.py

**Files:**
- Create: `gui/routers/settings.py`、`gui/tests/test_router_settings.py`
- Modify: `gui/server.py`

**Interfaces:**
- Produces:`GET/PUT /api/settings`(读写 `src/api_config.json` 的 claude/gemini 条目 + `gui_settings.json`:tts_voice、subtitle{font,size,margin}、defaults{feedback,max_fix_bug_tries});`POST /api/settings/test-keys` → 并行 ping DeepSeek(1 token 请求)与智谱文本,返回 `{deepseek: ok|err, zhipu: ok|err}`;key 在 GET 响应中脱敏为前 8 位 + `***`

- [ ] **Step 1: 写失败测试** — tmp 配置:PUT 后 GET 键值一致且脱敏;test-keys 用 monkeypatch 假客户端返回 ok/超时
- [ ] **Step 2~4: 失败→实现→通过**
- [ ] **Step 5: Commit** — `git commit -m "feat(gui): settings router with key masking and connectivity test"`

### Task 11: 前端 — 应用骨架 + 讲稿工作台

**Files:**
- Create: `gui/static/index.html`、`gui/static/app.js`、`gui/static/components/script-editor.js`、`gui/static/style.css`

**Interfaces:**
- Consumes: Task 6 全部端点;vendor 的 Vue/Sortable
- Produces: 侧边栏(四导航+生成状态徽章 `<div id="gen-badge">`);`script-editor` 组件 props `{name}`,data=script;左栏大纲(节拖拽 vuedraggable,可切「纵览卡片」模式),右栏节详情(标题输入、行卡片:textarea 自适应+行拖拽+增删+上/下移、节工具:拆分(选行号一分为二)/合并(并入上一节)/删除、每行 ▶ 调 tts-preview 播放);底栏 `{{sections.length}} 节 · {{totalLines}} 行 · 约 {{estMin}} 分钟`;防抖 1.5s PUT 保存,状态点「已保存 hh:mm:ss」

- [ ] **Step 1: 实现骨架** — index.html 引 vendor + app.js + style.css;app.js:Vue app、hash 路由(`#/scripts|#/jobs|#/library|#/settings`)、全局 fetch 封装、gen-badge 轮询 `GET /api/jobs`(2s,有 pipeline 任务显示 `生成中 x/y`)
- [ ] **Step 2: 实现 script-editor**(结构化操作全部本地数组修改 → 触发防抖保存;拆分=splice 行数组为两节;合并=concat 行)
- [ ] **Step 3: 浏览器验证清单** — `sh gui.sh` 后逐项:`新建讲稿(1 节)→ 初稿任务进度可见 → 打开编辑 → 拖拽换序 → 拆分/合并 → 改一行 1.5s 后显示已保存 → ▶试听出声 → 底栏秒数随行数变化`;刷新页面状态还原
- [ ] **Step 4: Commit** — `git commit -m "feat(gui): script workbench with structured editor and autosave"`

### Task 12: 前端 — 生成任务页

**Files:**
- Create: `gui/static/components/jobs-page.js`

**Interfaces:**
- Consumes: Task 9 端点;EventSource
- Produces: `jobs-page` 组件:新任务表单(讲稿下拉/前缀输入默认时间戳/反馈开关);节状态网格(由 SSE 事件驱动:section_debug→黄色标注第k次、render_ok→绿色、video_done 后进入配音阶段计时);阶段步骤条(讲稿→分镜(chunk 事件推进)→渲染(render_ok 计数)→合并(video_done)→配音(voice_done)→成片(final_done 显示路径+播放按钮);日志抽屉(可折叠、自动滚底、暂停跟随按钮);操作:取消、完成后「配音字幕」按钮(POST postprocess)、失败节「重试」(POST regen)

- [ ] **Step 1: 实现**(SSE:EventSource(`/api/jobs/{id}/events`),onmessage 更新网格;断线 onerror → 3s 重连)
- [ ] **Step 2: 浏览器验证清单** — 用 2 节小讲稿真跑:步骤条逐段点亮;日志实时滚;取消一个 sleep 任务立即停止;完成后一键配音;期间切到别的页徽章仍在更新
- [ ] **Step 3: Commit** — `git commit -m "feat(gui): generation jobs page with SSE-driven section grid"`

### Task 13: 前端 — 作品库 + 设置页

**Files:**
- Create: `gui/static/components/library-page.js`、`gui/static/components/settings-page.js`

**Interfaces:**
- Consumes: Task 9/10 端点
- Produces:`library-page`:case 卡片网格(主题/时长/状态),详情=成片 `<video controls>`(src 指 cases-media,验证可拖进度条)、SRT 文本查看、分节列表(▶播放该节 + 「重生成」按钮确认后 POST regen)、「在 Finder 显示」;`settings-page`:key 输入(脱敏显示)+ 测试按钮结果行、音色下拉(几个 zh 音色,▶试听)、字幕样式(字体/字号/边距 + 静态预览条)、默认参数

- [ ] **Step 1: 实现**
- [ ] **Step 2: 浏览器验证清单** — FOURIER/PROB30 case 出现在库中;成片可播且**进度条可拖**(206 生效);分节重生成按钮触发任务页徽章;设置页测试按钮对智谱显示 ok
- [ ] **Step 3: Commit** — `git commit -m "feat(gui): library and settings pages"`

### Task 14: 端到端冒烟与收尾

**Files:**
- Modify: `gui.sh`(如端口/启动细节需修)、`README-GUI.md`(Create,10 行用法)

**Interfaces:** 无新接口

- [ ] **Step 1: 全量 pytest** — `cd gui && ../.venv/bin/python -m pytest -v`,全部通过
- [ ] **Step 2: 黄金路径真跑** — GUI 内完成:新建讲稿「冒烟:向量是什么」1 节 → 生成初稿 → 改两行 → 生成视频(真实 LLM)→ 配音字幕 → 播放;全程不碰终端(除启动)
- [ ] **Step 3: 修复发现的问题并重跑** — 直到黄金路径零终端操作
- [ ] **Step 4: README-GUI.md** — 启动、四页用法、端口、故障(端口占用/代理)
- [ ] **Step 5: Commit** — `git commit -m "feat(gui): e2e smoke passed, README-GUI"`
