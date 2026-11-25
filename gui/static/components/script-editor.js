const ScriptEditor = {
  template: `
<div class="workbench">
  <div class="outline-col">
    <div class="card">
      <h3 style="margin:0 0 10px;font-size:15px">新建讲稿</h3>
      <div class="gen-form" style="flex-direction:column;align-items:stretch">
        <input v-model="draft.topic" placeholder="知识点,如:傅里叶级数">
        <div class="row">
          <input v-model="draft.name" placeholder="文件名(英文/中文)">
          <input v-model.number="draft.sections" type="number" min="1" max="80" style="width:80px" title="节数">
          <button class="primary" :disabled="!draft.topic || !draft.name || genJob" @click="generate">生成初稿</button>
          <button :disabled="!draft.name || genJob" @click="createBlank" title="不调 LLM,建一份空白讲稿手工编辑">空白新建</button>
        </div>
        <div class="muted" v-if="genJob">{{ genMsg }}</div>
      </div>
    </div>

    <div class="card" style="flex:1;overflow:auto">
      <h3 style="margin:0 0 8px;font-size:15px">讲稿库</h3>
      <div v-for="s in scripts" :key="s.name" class="script-list-item" :class="{active: current && current.name===s.name}" @click="open(s.name)">
        <div>
          <div>{{ s.topic }}</div>
          <div class="muted">{{ s.name }}</div>
        </div>
        <div class="row" style="margin-left:auto;gap:6px;align-items:center">
          <div class="meta">{{ s.sections }}节·{{ Math.round(s.est_seconds/60) }}分</div>
          <button class="danger" style="padding:2px 8px" @click.stop="delScript(s)">删</button>
        </div>
      </div>
      <div v-if="!scripts.length" class="muted">暂无讲稿</div>
    </div>

    <div class="card" style="flex:1;overflow:auto">
      <h3 style="margin:0 0 8px;font-size:15px">作品讲稿快照(只读)</h3>
      <div v-for="sn in snapshots" :key="sn.prefix + '/' + sn.name" class="script-list-item" @click="openSnapshot(sn)">
        <div>
          <div>{{ sn.topic }}</div>
          <div class="muted">{{ sn.prefix }}/{{ sn.name }}</div>
        </div>
        <div class="meta">{{ sn.sections }}节·{{ sn.lines }}行{{ sn.voiced ? '·已配音' : '' }}</div>
      </div>
      <div v-if="!snapshots.length" class="muted">暂无作品快照</div>
    </div>
  </div>

  <div class="detail-col" v-if="script">
    <div class="card" style="display:flex;align-items:center;gap:10px">
      <b>{{ script.topic }}</b>
      <span class="tag">{{ script.sections.length }} 节</span>
      <span class="save-state">{{ saveState }}</span>
      <div style="margin-left:auto" class="row">
        <button @click="runPaintability" :disabled="!current || (paint && paint.loading)"
                :title="'单次 LLM 逐行判定是否为可画出的视觉事件'">
          {{ paint && paint.loading ? '体检中…' : '🎨 可画性体检' }}
        </button>
        <button @click="overview = !overview">{{ overview ? '大纲模式' : '纵览模式' }}</button>
        <select v-model="genEngine" title="渲染引擎">
          <option value="manim">Manim(2D 数学)</option>
          <option value="blender">Blender(3D)</option>
          <option value="remotion">Remotion(图文排版)</option>
        </select>
        <a :href="current ? '#/jobs?script=' + encodeURIComponent(current.name) + '&engine=' + genEngine : '#/jobs'"><button class="primary">用此讲稿生成视频 →</button></a>
      </div>
    </div>

    <div class="card" style="flex:1;overflow:auto;display:flex;gap:14px">
      <div style="width:300px" v-if="!overview">
        <div style="margin-bottom:8px" class="row">
          <span class="muted">节大纲(拖拽排序)</span>
          <button style="margin-left:auto" @click="addSection">+ 加一节</button>
        </div>
        <div id="sec-list">
          <div v-for="(s, i) in script.sections" :key="s.id + i" class="sec-item" :class="{active: i===activeIdx}" @click="activeIdx=i">
            <span class="drag-handle" data-handle>⠿</span>
            <span class="num">{{ i+1 }}</span>
            <span>{{ s.title }}</span>
            <span class="meta">{{ s.lines.length }}行</span>
          </div>
        </div>
      </div>

      <div v-if="!overview" style="flex:1;min-width:0">
        <div class="row" style="margin-bottom:10px">
          <input v-model="sec.title" @input="touch" style="flex:1;font-weight:600">
          <button @click="splitSection" title="从当前选中行之后拆成两节">✂️ 拆分</button>
          <button @click="mergeUp" title="并入上一节">🔗 合并</button>
          <button class="danger" @click="delSection">删除节</button>
        </div>
        <div id="line-list">
          <div v-for="(l, i) in sec.lines" :key="i" class="line-row">
            <span class="drag-handle" data-handle @mousedown.stop>⠿</span>
            <div style="flex:1;min-width:0">
              <textarea v-model="sec.lines[i]" rows="1" @input="autoGrow($event); touch()" style="width:100%"></textarea>
              <div v-if="paintVerdict(i)" class="muted" style="font-size:12px;margin:2px 0 4px">
                💡 {{ paintVerdict(i).issue }} → {{ paintVerdict(i).suggestion }}
              </div>
            </div>
            <div class="line-ops">
              <button @click="preview(l)" title="TTS 试听">▶</button>
              <button @click="moveLine(i,-1)" title="上移">↑</button>
              <button @click="moveLine(i,1)" title="下移">↓</button>
              <button class="danger" @click="delLine(i)">✕</button>
            </div>
          </div>
        </div>
        <button @click="addLine">+ 加一行(=一段动画)</button>
        <div class="stats-bar">
          <span>本节 {{ sec.lines.length }} 行 · 约 {{ Math.round(estSec) }} 秒</span>
        </div>
      </div>

      <div v-else style="flex:1">
        <div v-for="(s, i) in script.sections" :key="s.id+i" class="card" style="margin-bottom:10px">
          <div class="row"><b>{{ i+1 }}. {{ s.title }}</b><span class="meta muted" style="margin-left:auto">{{ s.lines.length }}行·{{ Math.round(estLines(s.lines)) }}s</span></div>
          <div class="muted" style="margin-top:6px;white-space:pre-wrap">{{ s.lines.join('\\n') }}</div>
        </div>
      </div>
    </div>

    <div class="stats-bar">
      <span>全片 {{ script.sections.length }} 节 · {{ totalLines }} 行 · 预计口播 {{ estMinutes }} 分钟</span>
    </div>
  </div>

  <div class="detail-col" v-else-if="snap">
    <div class="card" style="display:flex;align-items:center;gap:10px">
      <span class="tag">{{ snap.prefix }}</span>
      <b>{{ snap.topic }}</b>
      <span class="tag">作品讲稿快照(只读)</span>
      <div style="margin-left:auto" class="row">
        <button class="primary" @click="saveAsMaster">存为讲稿库母本</button>
        <button @click="snap=null">关闭</button>
      </div>
    </div>
    <div class="card" style="flex:1;overflow:auto">
      <div v-for="(s, i) in snap.data.sections" :key="i" class="card" style="margin-bottom:10px">
        <div class="row"><b>{{ i+1 }}. {{ s.title }}</b><span class="meta muted" style="margin-left:auto">{{ s.lines.length }}行</span></div>
        <div class="muted" style="margin-top:6px;white-space:pre-wrap">{{ s.lines.join('\\n') }}</div>
      </div>
    </div>
    <div class="stats-bar"><span>快照是出片时使用的讲稿存档;要修改请存为母本后编辑,再回代码工作台重新绑定。</span></div>
  </div>

  <div class="detail-col" v-else>
    <div class="card" style="text-align:center;padding:60px;color:#889">
      从左侧打开或新建一份讲稿开始
    </div>
  </div>
</div>
`,
  setup() {
    const scripts = ref([]);
    const script = ref(null);
    const snapshots = ref([]);
    const snap = ref(null);
    const current = ref(null);
    const activeIdx = ref(0);
    const overview = ref(false);
    const saveState = ref("");
    const genJob = ref(null);
    const genMsg = ref("");
    const draft = Vue.reactive({ topic: "", name: "", sections: 5 });
    const genEngine = Vue.ref("manim");
    const voice = ref("zh-CN-XiaoxiaoNeural");

    let saveTimer = null;
    const sec = Vue.computed(() => script.value ? script.value.sections[activeIdx.value] : null);
    const totalLines = Vue.computed(() => script.value ? script.value.sections.reduce((a, s) => a + s.lines.length, 0) : 0);
    const estMinutes = Vue.computed(() => (totalLines.value * 4 / 60).toFixed(1));
    const estSec = Vue.computed(() => sec.value ? sec.value.lines.join("").length / 3.5 : 0);
    function estLines(lines) { return lines.join("").length / 3.5; }

    async function loadList() {
      scripts.value = await (await fetch("/api/scripts")).json();
    }
    async function delScript(s) {
      if (!confirm(`删除讲稿「${s.topic}」(${s.name})?不可恢复!`)) return;
      const r = await fetch("/api/scripts/" + encodeURIComponent(s.name), { method: "DELETE" });
      if (!r.ok) { alert("删除失败: " + ((await r.json()).detail || r.status)); return; }
      // 删的正是当前编辑稿:清空编辑态,防 1.5s 防抖保存把已删文件写回(createBlank 同款坑)
      if (current.value && current.value.name === s.name) {
        clearTimeout(saveTimer); saveTimer = null; script.value = null; current.value = null;
      }
      loadList();
    }
    async function open(name) {
      if (saveTimer) { clearTimeout(saveTimer); await save(); }
      snap.value = null;
      const r = await fetch("/api/scripts/" + encodeURIComponent(name));
      const data = await r.json().catch(() => null);
      if (!r.ok || !data || !Array.isArray(data.sections)) {
        alert("打开失败: " + (data && data.detail ? data.detail : name));
        await loadList();
        return;
      }
      script.value = Vue.reactive(data);
      current.value = { name };
      activeIdx.value = 0;
      saveState.value = "";
      Vue.nextTick(bindSortables);
    }
    function touch() {
      saveState.value = "编辑中…";
      clearTimeout(saveTimer);
      saveTimer = setTimeout(save, 1500);
    }
    async function save() {
      if (!script.value) return;
      const name = current.value.name.replace(/\.json$/, "");
      const r = await fetch("/api/scripts/" + encodeURIComponent(name), {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(script.value),
      });
      saveState.value = r.ok ? "已保存 " + new Date().toLocaleTimeString() : "保存失败";
      loadList();
    }

    function addSection() {
      const n = script.value.sections.length + 1;
      script.value.sections.push({ id: "section_" + n, title: "新节", lines: ["(写下口播)"] });
      activeIdx.value = script.value.sections.length - 1;
      touch(); Vue.nextTick(bindSortables);
    }
    function delSection() {
      if (script.value.sections.length <= 1) return alert("至少保留一节");
      script.value.sections.splice(activeIdx.value, 1);
      activeIdx.value = Math.max(0, activeIdx.value - 1);
      touch(); renumber(); Vue.nextTick(bindSortables);
    }
    function splitSection() {
      if (!sec.value || !sec.value.lines.length) return;
      const at = window.prompt("从第几行后拆分?(1-" + sec.value.lines.length + ")", "1");
      if (!at) return;
      const k = parseInt(at);
      const head = sec.value.lines.slice(0, k);
      const tail = sec.value.lines.slice(k);
      sec.value.lines = head;
      const i = activeIdx.value;
      script.value.sections.splice(i + 1, 0, { id: "tmp", title: sec.value.title + "(续)", lines: tail });
      renumber(); activeIdx.value = i + 1; touch(); Vue.nextTick(bindSortables);
    }
    function mergeUp() {
      const i = activeIdx.value;
      if (i === 0) return alert("已是第一节");
      script.value.sections[i - 1].lines = script.value.sections[i - 1].lines.concat(sec.value.lines);
      script.value.sections.splice(i, 1);
      activeIdx.value = i - 1;
      touch(); renumber(); Vue.nextTick(bindSortables);
    }
    function addLine() { sec.value.lines.push("(写下口播)"); touch(); Vue.nextTick(bindSortables); }
    function delLine(i) { sec.value.lines.splice(i, 1); touch(); }
    function moveLine(i, d) {
      const j = i + d;
      if (j < 0 || j >= sec.value.lines.length) return;
      const arr = sec.value.lines;
      [arr[i], arr[j]] = [arr[j], arr[i]];
      touch();
    }
    function renumber() {
      script.value.sections.forEach((s, i) => { s.id = "section_" + (i + 1); });
    }
    function autoGrow(e) {
      e.target.style.height = "auto";
      e.target.style.height = e.target.scrollHeight + "px";
    }
    function preview(text) {
      if (!text) return;
      new Audio(`/api/scripts/tts-preview?text=${encodeURIComponent(text)}&voice=${voice.value}`).play();
    }

    function bindSortables() {
      const secList = document.getElementById("sec-list");
      if (secList && !secList._sortable) {
        secList._sortable = Sortable.create(secList, {
          handle: "[data-handle]",
          onEnd({ oldIndex, newIndex }) {
            if (oldIndex === newIndex) return;
            const arr = script.value.sections;
            const [m] = arr.splice(oldIndex, 1);
            arr.splice(newIndex, 0, m);
            activeIdx.value = newIndex;
            renumber(); touch();
          },
        });
      }
      const lineList = document.getElementById("line-list");
      if (lineList && !lineList._sortable) {
        lineList._sortable = Sortable.create(lineList, {
          handle: "[data-handle]",
          onEnd({ oldIndex, newIndex }) {
            if (oldIndex === newIndex) return;
            const arr = sec.value.lines;
            const [m] = arr.splice(oldIndex, 1);
            arr.splice(newIndex, 0, m);
            touch();
          },
        });
      }
    }

    async function generate() {
      genMsg.value = "生成中(分批,约 1-2 分钟)…";
      const body = { topic: draft.topic, sections: draft.sections, name: draft.name };
      const r = await fetch("/api/scripts/generate", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      });
      const { job_id } = await r.json();
      genJob.value = job_id;
      pollGen(job_id);
    }
    async function createBlank() {
      const name = draft.name.replace(/\.json$/, "");
      const body = { topic: draft.topic || name, target_audience: "高中生及以上、具备基本函数与坐标系知识",
                     sections: [{ id: "section_1", title: "第 1 节", lines: ["(写下第一句口播)"] }] };
      const r = await fetch("/api/scripts/" + encodeURIComponent(name),
        { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (!r.ok) { alert("创建失败: " + (await r.json()).detail); return; }
      draft.topic = ""; draft.name = "";
      // 覆盖语义:丢弃当前编辑态,防止 open() 的 flush-save 把旧内容写回刚覆盖的文件
      clearTimeout(saveTimer); saveTimer = null; script.value = null; current.value = null;
      overview.value = false;
      await loadList(); await open(name + ".json");
    }
    async function pollGen(id) {
      const job = await (await fetch("/api/jobs/" + id)).json();
      if (job.status === "running") { setTimeout(() => pollGen(id), 2500); return; }
      genJob.value = null;
      genMsg.value = job.status === "done" ? "初稿完成" : "生成失败(可稍后续写)";
      await loadList();
      open(draft.name + ".json");
    }

    const paint = ref(null);   // {loading, rows: {全局行号: verdict}}

    async function runPaintability() {
      const name = current.value.name.replace(/\.json$/, "");
      paint.value = { loading: true, rows: {} };
      const r = await fetch("/api/scripts/" + encodeURIComponent(name) + "/paintability", { method: "POST" });
      if (!r.ok) { alert("体检失败: " + (await r.json()).detail); paint.value = null; return; }
      const m = {};
      (await r.json()).forEach(v => { m[v.idx] = v; });
      paint.value = { loading: false, rows: m };
    }
    function paintVerdict(i) {
      if (!paint.value || paint.value.loading) return null;
      let base = 0;
      for (let k = 0; k < activeIdx.value; k++) base += script.value.sections[k].lines.length;
      const v = paint.value.rows[base + i];
      return v && !v.ok ? v : null;
    }

    async function openSnapshot(sn) {
      if (saveTimer) { clearTimeout(saveTimer); await save(); }
      const r = await fetch("/api/manual/cases/" + encodeURIComponent(sn.prefix) + "/" + encodeURIComponent(sn.name) + "/narration");
      if (!r.ok) { alert("快照打开失败(" + r.status + "): " + sn.name); return; }
      const data = await r.json();
      script.value = null; current.value = null; saveState.value = "";
      snap.value = { prefix: sn.prefix, name: sn.name, topic: sn.topic, data };
    }
    async function saveAsMaster() {
      const defName = "快照_" + String(snap.value.topic || snap.value.name).replace(/[^A-Za-z0-9_\-一-鿿]/g, "").slice(0, 24);
      let name = (prompt("存为讲稿库母本,文件名:", defName) || "").replace(/\.json$/, "");
      if (!name) return;
      if (scripts.value.some(s => s.name === name + ".json") && !confirm(`讲稿库已有 ${name}.json,覆盖?`)) return;
      const body = {
        topic: snap.value.data.topic || snap.value.topic,
        target_audience: snap.value.data.target_audience || "高中生及以上、具备基本函数与坐标系知识",
        sections: snap.value.data.sections.map(s => ({ id: s.id, title: s.title, lines: s.lines })),
      };
      const r = await fetch("/api/scripts/" + encodeURIComponent(name),
        { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (!r.ok) { alert("保存失败: " + (await r.json()).detail); return; }
      snap.value = null;
      await loadList();
      await open(name + ".json");
    }

    onMounted(async () => {
      loadList();
      try { snapshots.value = await (await fetch("/api/manual/narrations")).json(); } catch { snapshots.value = []; }
      try {
        const st = await (await fetch("/api/settings")).json();
        if (st.tts_voice) voice.value = st.tts_voice;
      } catch {}
    });

    return {
      scripts, script, snapshots, snap, current, activeIdx, overview, saveState, genJob, genMsg, draft, paint, genEngine,
      sec, totalLines, estMinutes, estSec, estLines,
      generate, createBlank, open, openSnapshot, saveAsMaster, runPaintability, paintVerdict, delScript,
      touch, addSection, delSection, splitSection, mergeUp,
      addLine, delLine, moveLine, autoGrow, preview,
    };
  },
};
