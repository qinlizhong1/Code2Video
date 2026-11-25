const JobsPage = {
  template: `
<div>
  <h2>生成任务</h2>
  <p class="subtitle">从讲稿生成视频 → 配音字幕,全程在此跟踪;任务在后台运行,关闭浏览器不影响。</p>

  <div class="card">
    <div class="row" style="flex-wrap:wrap">
      <span>讲稿:</span>
      <select v-model="form.script_name" style="min-width:220px">
        <option v-for="s in scripts" :value="s.name">{{ s.topic }}({{ s.sections }}节)</option>
      </select>
      <span>引擎:</span>
      <select v-model="form.engine">
        <option value="manim">Manim(2D 数学)</option>
        <option value="blender">Blender(3D)</option>
        <option value="remotion">Remotion(图文排版)</option>
      </select>
      <span>分辨率:</span>
      <select v-model="form.resolution" title="渲染清晰度(锁15fps);720P 渲染约2倍耗时,1080P 约3-5倍">
        <option value="480p">480P(快)</option>
        <option value="720p">720P(推荐)</option>
        <option value="1080p">1080P(慢)</option>
      </select>
      <span>思考档:</span>
      <select v-model="form.reasoning_effort" title="LLM 思考量:low 快而浅,high 默认均衡,max 最深最慢">
        <option value="default">默认(high)</option>
        <option value="low">low(快)</option>
        <option value="high">high</option>
        <option value="max">max(最深)</option>
      </select>
      <span class="row" style="gap:4px;flex-wrap:nowrap"><span>输出前缀:</span><input v-model="form.prefix" placeholder="如 V1"></span>
      <label class="row" style="gap:4px"><input type="checkbox" v-model="form.feedback"> Critic 反馈(更慢,排版更优)</label>
      <label class="row" style="gap:4px" title="纯净模式:画面不显示左侧讲义文字,动画居中全屏"><input type="checkbox" v-model="form.clean"> 纯净模式(无讲义栏)</label>
      <button class="primary" :disabled="!form.script_name || starting" @click="startPipeline">{{ starting ? '启动中…' : '▶ 开始生成' + (topicLabel ? ':' + topicLabel : '') }}</button>
      <span class="muted" v-if="mutexMsg" style="color:#c0392b">{{ mutexMsg }}</span>
    </div>
  </div>

  <div class="card" v-if="active">
    <div class="row">
      <b>任务 {{ active.kind }}</b>
      <span class="tag" v-if="activeTopic" style="background:#e8f0fe;color:#1a56db">{{ activeTopic }}</span>
      <span class="tag">{{ active.status }}</span>
      <span class="muted">{{ active.id }}</span>
      <div style="margin-left:auto" class="row">
        <button v-if="active.status==='running'" class="danger" @click="cancel">取消任务</button>
        <button v-if="videoDone && !ppStarted" class="primary" @click="startPostprocess">🎙 配音 + 字幕</button>
      </div>
    </div>

    <div class="stepper">
      <div v-for="(name, i) in steps" :key="i" class="step" :class="{done: stepIdx>i, active: stepIdx===i }">{{ name }}</div>
    </div>

    <div class="grid-sections" style="margin-bottom:12px">
      <div v-for="c in cells" :key="c.id" class="cell" :class="c.state" :title="c.hint">{{ c.id.replace('section_','第') + '节' }}</div>
    </div>

    <div class="row" style="margin-bottom:6px">
      <span class="muted">实时日志</span>
      <label class="row" style="margin-left:auto;gap:4px"><input type="checkbox" v-model="follow"> 自动滚动</label>
    </div>
    <div class="log-box" ref="logBox">{{ logs.join("\\n") }}</div>

    <div v-if="finalVideo" style="margin-top:10px">
      ✅ 成片:<a :href="'/api/cases-media/' + rel(finalVideo)" target="_blank">{{ finalVideo }}</a>
      <a href="#/library" style="margin-left:12px">→ 前往作品库</a>
    </div>
  </div>

  <div class="card" v-else-if="jobs.length">
    <h3 style="margin:0 0 10px;font-size:15px">历史任务</h3>
    <div v-for="j in jobs" :key="j.id" class="row" style="padding:6px 0;cursor:pointer" @click="openJob(j.id)">
      <span class="tag">{{ j.kind }}</span><span>{{ j.id }}</span>
      <span class="muted">{{ j.status }}</span>
      <span class="muted" style="margin-left:auto">{{ new Date(j.started_at*1000).toLocaleString() }}</span>
      <button v-if="j.status==='running'" class="danger" @click.stop="cancelId(j.id)">取消</button>
      <button v-else class="danger" style="margin-left:6px" @click.stop="delJob(j.id)">删除</button>
    </div>
  </div>
</div>
`,
  setup() {
    const scripts = ref([]);
    const jobs = ref([]);
    const form = Vue.reactive({ script_name: "", prefix: "GUI" + Date.now().toString(36).slice(-4).toUpperCase(), feedback: true, engine: "manim", resolution: "480p", reasoning_effort: "default", clean: true });
    const starting = ref(false);
    const mutexMsg = ref("");
    const active = ref(null);
    const logs = ref([]);
    const follow = ref(true);
    const chunk = ref(null);
    const cells = ref([]);
    const videoDone = ref(false);
    const finalVideo = ref("");
    const ppStarted = ref(false);
    const logBox = ref(null);
    const steps = ["讲稿", "分镜", "逐节渲染", "合并视频", "配音字幕", "成片"];
    const stepIdx = ref(0);
    const topicLabel = Vue.computed(() => {
      const s = scripts.value.find(x => x.name === form.script_name);
      return s ? s.topic : "";
    });
    const activeTopic = ref("");
    // 手选讲稿持久化:组件随 Tab 切换销毁重建,不存则每次重选(且会被旧 query/默认值带偏)
    Vue.watch(() => form.script_name, v => {
      if (!v) return;
      try { localStorage.setItem("c2v.jobs.script", v); } catch (e) {}
    });
    let activeId = null;

    const CHUNK_TOTAL = 4; // 每 chunk 4 节

    async function loadScripts() {
      scripts.value = await (await fetch("/api/scripts")).json();
      // 讲稿工作台「用此讲稿生成视频」带名跳转:预选该讲稿(引擎/前缀在下方表单选)
      const q = new URLSearchParams((location.hash.split("?")[1] || ""));
      const want = q.get("script");
      if (want) {
        const hit = scripts.value.find(s => s.name === want || s.name === want + ".json");
        if (hit) form.script_name = hit.name;
        // 参数消费一次即从 URL 清除:残留 query 会在切页重建/刷新后再次夺权,盖掉手选(已出事故)
        history.replaceState(null, "", "#/jobs");
      }
      if (!form.script_name) {
        let saved = null;
        try { saved = localStorage.getItem("c2v.jobs.script"); } catch (e) {}
        const hit = saved && scripts.value.find(s => s.name === saved);
        if (hit) form.script_name = hit.name;
      }
      if (!form.script_name && scripts.value.length) form.script_name = scripts.value[0].name;
      const eng = q.get("engine");
      if (["manim", "blender", "remotion"].includes(eng)) form.engine = eng;
    }
    async function loadJobs() {
      jobs.value = await (await fetch("/api/jobs")).json();
      // 挂接只认 running 不挑 kind:五种 kind 共用 pipeline 互斥锁,code_only/retime 切页后同样挂回
      const run = jobs.value.filter(j => j.status === "running");
      if (run.length && activeId !== run[0].id) subscribe(run[0].id);
    }
    function rel(p) { const i = p.indexOf("CASES/"); return p.slice(i + 6); }

    function handleEvent(ev) {
      if (ev.type === "chunk") { chunk.value = ev; stepIdx.value = Math.max(stepIdx.value, 1); ensureCells(ev.total); }
      if (ev.type === "section_debug") { stepIdx.value = Math.max(stepIdx.value, 2); setCell(ev.section, "coding", `调试第 ${ev.attempt}/${ev.max} 次`); }
      if (ev.type === "section_done") setCell(ev.section, "coding", "完成");
      if (ev.type === "render_ok") { setCell(ev.section, "done", "渲染完成"); stepIdx.value = Math.max(stepIdx.value, 2); }
      if (ev.type === "video_done") { videoDone.value = true; stepIdx.value = 4; }
      if (ev.type === "voice_done") { stepIdx.value = 4; setCell(ev.section, "done", "配音完成"); }
      if (ev.type === "final_done") { finalVideo.value = ev.path; stepIdx.value = 5; }
    }
    function ensureCells(total) {
      if (!cells.value.length) {
        cells.value = Array.from({ length: total }, (_, i) => ({ id: "section_" + (i + 1), state: "", hint: "" }));
      }
    }
    function setCell(id, state, hint) {
      const c = cells.value.find(c => c.id === id);
      if (c) { c.state = state; c.hint = hint; }
    }

    // 日志改 2s 轮询(弃 EventSource):应用层零长连接,浏览器 6 连接槽不再被
    // 多标签页的 SSE 永久占用——刷新排队转圈的根源。handleEvent 幂等,整段重放安全。
    let logTimer = null;
    function stopLogPoll() { if (logTimer) { clearTimeout(logTimer); logTimer = null; } }
    function subscribe(id) {
      activeId = id;
      logs.value = [];
      stopLogPoll();
      if (!activeTopic.value) {
        try { activeTopic.value = localStorage.getItem("c2v.jobs.topic") || ""; } catch (e) {}
      }
      const tick = async () => {
        if (!activeId || activeId !== id) return;
        try {
          const r = await fetch(`/api/jobs/${id}/log?n=400`);
          if (r.ok) {
            const msgs = await r.json();
            logs.value = msgs.filter(m => m.log !== undefined).map(m => m.log).slice(-800);
            for (const m of msgs) if (m.event) handleEvent(m.event);
            if (follow.value) Vue.nextTick(() => { if (logBox.value) logBox.value.scrollTop = logBox.value.scrollHeight; });
          }
        } catch (e) { /* 瞬断忽略,下轮再试 */ }
        if (activeId === id) logTimer = setTimeout(tick, 2000);
      };
      tick();
      pollStatus(id);
    }
    let pollFails = 0;
    async function pollStatus(id) {
      if (activeId !== id) return;   // 用户已切看其它任务,旧链自杀
      let j = null;
      try {
        j = await (await fetch("/api/jobs/" + id)).json();
        pollFails = 0;
      } catch (e) {
        // 服务重启瞬间连接拒绝会杀掉整条轮询链——容错重试,连续失败才放弃
        if (++pollFails < 4) { setTimeout(() => pollStatus(id), 2500); return; }
        console.warn("任务状态查询连续失败,停止轮询:", e);
      }
      if (j) active.value = j;
      if (j && j.status === "running") setTimeout(() => pollStatus(id), 2500);
      else {
        stopLogPoll();
        if (activeId === id) activeId = null;   // 任务结束/查询失败都解锁并停轮询
        try { localStorage.removeItem("c2v.jobs.topic"); } catch (e) {}   // 防串到下一次无关任务
      }
    }

    // 历史任务点开:回放环形缓冲日志展示卡片(已完成任务也能看,成片链接靠 final_done 事件回放)
    function openJob(id) {
      activeTopic.value = "";   // 历史任务的主题未知,清掉防串上次运行的主题标签
      try { localStorage.removeItem("c2v.jobs.topic"); } catch (e) {}
      subscribe(id);
    }

    async function startPipeline() {
      starting.value = true; mutexMsg.value = "";
      activeTopic.value = topicLabel.value;
      try { localStorage.setItem("c2v.jobs.topic", activeTopic.value); } catch (e) {}
      const r = await fetch("/api/jobs/pipeline", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...form, lecture_panel: !form.clean }),
      });
      starting.value = false;
      if (r.status === 409) { mutexMsg.value = "已有生成任务在运行"; return; }
      const { job_id } = await r.json();
      cells.value = []; videoDone.value = false; finalVideo.value = ""; ppStarted.value = false; stepIdx.value = 0;
      subscribe(job_id);
    }
    async function startPostprocess() {
      ppStarted.value = true;
      // 找到该前缀最新 case
      const cases = await (await fetch("/api/cases")).json();
      const mine = cases.find(c => c.prefix.startsWith(form.prefix) || c.prefix.includes(form.prefix));
      const caseDir = mine ? mine.prefix + "/" + mine.dir_name : "";
      const r = await fetch("/api/jobs/postprocess", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ case_dir: caseDir }),
      });
      const { job_id } = await r.json();
      stepIdx.value = 4;
      subscribe(job_id);
    }
    async function cancel() { if (activeId) cancelId(activeId); }
    async function cancelId(id) {
      await fetch("/api/jobs/" + id + "/cancel", { method: "POST" });
      loadJobs();
    }
    async function delJob(id) {
      const r = await fetch("/api/jobs/" + id, { method: "DELETE" });
      if (!r.ok) { alert("删除失败: " + ((await r.json()).detail || r.status)); return; }
      if (active.value && active.value.id === id) active.value = null;   // 正看着的卡片一并撤下
      loadJobs();
    }

    onMounted(() => { loadScripts(); loadJobs(); setInterval(loadJobs, 4000); });

    return {
      scripts, jobs, form, starting, mutexMsg, active, logs, follow, cells,
      videoDone, finalVideo, ppStarted, logBox, steps, stepIdx, topicLabel, activeTopic,
      startPipeline, startPostprocess, cancel, cancelId, openJob, delJob, rel,
    };
  },
};
