const ManualPage = {
  template: `
<div class="workbench">
  <div class="outline-col">
    <div class="card">
      <h3 style="margin:0 0 10px;font-size:15px">新建手工 case</h3>
      <div class="gen-form" style="flex-direction:column;align-items:stretch">
        <input v-model="draft.name" placeholder="case 名,如:向量入门(英文/中文)">
        <div style="display:flex;gap:12px;flex-wrap:wrap;margin:2px 0 8px">
          <label v-for="e in engines" :key="e" style="display:flex;gap:4px;align-items:center">
            <input type="radio" :value="e" v-model="draft.engine">{{ e }}
          </label>
        </div>
        <button class="primary" :disabled="!draft.name" @click="create">创建</button>
      </div>
    </div>

    <div class="card" style="flex:1;overflow:auto">
      <h3 style="margin:0 0 8px;font-size:15px">手工 case 库</h3>
      <div v-for="c in cases" :key="c.name" class="script-list-item"
           :class="{active: cur===c.name}" @click="open(c.name)">
        <div>
          <div>{{ c.name }}</div>
          <div class="muted">{{ c.bound_topic ? '已绑定: ' + c.bound_topic : '未绑定讲稿' }}</div>
        </div>
        <div class="meta">{{ c.engine }} · {{ c.sections }}节</div>
      </div>
      <div v-if="!cases.length" class="muted">暂无手工 case</div>
    </div>
  </div>

  <div class="detail-col" v-if="detail">
    <div class="card" style="display:flex;align-items:center;gap:10px">
      <b>{{ detail.name }}</b>
      <span class="tag">{{ detail.engine }}</span>
      <span class="tag">{{ detail.sections.length }} 节</span>
      <span v-if="detail.bound_topic" class="tag">稿: {{ detail.bound_topic }}</span>
      <div style="margin-left:auto" class="row">
        <select v-model="pickScript">
          <option value="" disabled>选择讲稿…</option>
          <option v-for="s in scripts" :key="s.name" :value="s.name">{{ s.topic }}({{ s.sections }}节)</option>
        </select>
        <button @click="bind" :disabled="!pickScript">{{ detail.bound_topic ? '重新绑定' : '绑定讲稿' }}</button>
      </div>
    </div>

    <div class="card" style="flex:1;overflow:auto">
      <div v-for="s in detail.sections" :key="s.id" class="card" style="margin-bottom:12px">
        <div class="row" style="margin-bottom:6px">
          <b>{{ s.id }}</b>
          <span class="muted" style="font-size:12px">{{ lintText(s) }}</span>
          <button class="danger" style="margin-left:auto" @click="delSection(s)">删除节</button>
        </div>
        <textarea v-model="s.code" rows="12" spellcheck="false"
                  style="width:100%;font-family:ui-monospace,Menlo,monospace;font-size:12px"></textarea>
        <div class="row" style="margin-top:6px">
          <button class="primary" @click="saveSection(s)">保存本节</button>
          <span class="muted" v-if="s.savedMsg">{{ s.savedMsg }}</span>
        </div>
      </div>
      <div v-if="!detail.sections.length" class="muted">还没有节,点下方加一节开始。</div>
      <button @click="addSection">+ 加一节(按 {{ detail.engine }} 模板)</button>
    </div>

    <div class="card">
      <div class="row">
        <button class="primary" :disabled="job" @click="render">🎬 code_only 渲染</button>
        <label class="row" style="gap:4px"><input type="checkbox" v-model="forceRender">强制全渲</label>
        <button :disabled="job || !detail.silent" @click="voice">🎙 配音 + 字幕</button>
        <span class="muted" v-if="job">{{ job.msg }}</span>
      </div>
      <div v-if="job" class="muted" style="margin-top:4px">任务后台运行,关闭浏览器不影响。</div>
    </div>

    <div class="card" v-if="detail.silent || detail.voiced">
      <div v-if="detail.silent" style="margin-bottom:8px">
        <div class="muted">无声片</div>
        <video :src="'/api/cases-media/' + rel(detail.silent)" controls style="max-width:100%"></video>
      </div>
      <div v-if="detail.voiced">
        <div class="muted">配音成片</div>
        <video :src="'/api/cases-media/' + rel(detail.voiced)" controls style="max-width:100%"></video>
      </div>
    </div>
  </div>

  <div class="detail-col" v-else>
    <div class="card" style="text-align:center;padding:60px;color:#889">
      从左侧创建或打开一个手工 case 开始
    </div>
  </div>
</div>
`,
  setup() {
    const cases = ref([]);
    const cur = ref(null);
    const detail = ref(null);
    const scripts = ref([]);
    const pickScript = ref("");
    const draft = Vue.reactive({ name: "", engine: "manim" });
    const engines = ["manim", "blender", "remotion"];
    const job = ref(null);
    const forceRender = ref(false);

    function rel(p) {
      const i = p.indexOf("CASES/");
      return i >= 0 ? p.slice(i + "CASES/".length) : p;
    }
    function lintText(s) {
      const n = (s.id.match(/(\d+)$/) || [0, ""])[1];
      const ok1 = s.code.includes(`Section${n}Scene`);
      const ok2 = s.code.includes("LINE_FRAMES");
      if (ok1 && ok2) return "✅ 契约完整";
      return `💡 建议:类名 Section${n}Scene${ok1 ? "" : "(缺失)"} · LINE_FRAMES${ok2 ? "" : "(缺失)"}`;
    }

    async function loadCases() {
      cases.value = await (await fetch("/api/manual/cases")).json();
    }
    async function open(name) {
      const data = await (await fetch("/api/manual/cases/" + encodeURIComponent(name))).json();
      data.sections.forEach(s => { s.savedMsg = ""; });
      detail.value = Vue.reactive(data);
      cur.value = name;
    }
    async function refresh() {
      await loadCases();
      if (cur.value) await open(cur.value);
    }

    async function create() {
      const name = draft.name.trim();
      const r = await fetch("/api/manual/cases", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, engine: draft.engine }),
      });
      if (!r.ok) { alert("创建失败: " + (await r.json()).detail); return; }
      draft.name = "";
      await loadCases();
      await open(name);
    }

    async function saveSection(s) {
      const r = await fetch(`/api/manual/cases/${encodeURIComponent(cur.value)}/sections/${s.id}`, {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: s.code }),
      });
      const data = await r.json();
      s.savedMsg = r.ok ? "已保存 " + new Date().toLocaleTimeString() : "保存失败";
      if (data.lint) s._lint = data.lint;
    }

    async function addSection() {
      await fetch(`/api/manual/cases/${encodeURIComponent(cur.value)}/sections`, { method: "POST" });
      await refresh();
    }
    async function delSection(s) {
      if (!confirm(`删除 ${s.id}?(代码文件与 storyboard 条目一并移除)`)) return;
      await fetch(`/api/manual/cases/${encodeURIComponent(cur.value)}/sections/${s.id}`, { method: "DELETE" });
      await refresh();
    }

    async function bind() {
      const r = await fetch(`/api/manual/cases/${encodeURIComponent(cur.value)}/bind`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ script_name: pickScript.value }),
      });
      if (!r.ok) { alert("绑定失败: " + (await r.json()).detail); return; }
      const data = await r.json();
      if (data.warnings && data.warnings.length) {
        alert("已绑定,但行数不匹配(行级时间轴将不对齐,可改代码顶部 LINE_FRAMES 校准):\n" + data.warnings.join("\n"));
      }
      await refresh();
    }

    function poll(id, msg, done) {
      job.value = { msg };
      const tick = async () => {
        const j = await (await fetch("/api/jobs/" + id)).json();
        if (j.status === "running") { setTimeout(tick, 2500); return; }
        job.value = null;
        await done();
      };
      setTimeout(tick, 2500);
    }

    async function render() {
      const r = await fetch("/api/jobs/code_only", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ case_dir: "HAND/" + cur.value, force: forceRender.value }),
      });
      if (!r.ok) { alert("启动失败: " + (await r.json()).detail); return; }
      const { job_id } = await r.json();
      poll(job_id, "code_only 渲染中…", refresh);
    }
    async function voice() {
      const r = await fetch("/api/jobs/postprocess", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ case_dir: "HAND/" + cur.value }),
      });
      if (!r.ok) { alert("启动失败: " + (await r.json()).detail); return; }
      const { job_id } = await r.json();
      poll(job_id, "配音字幕中…", refresh);
    }

    onMounted(async () => {
      await loadCases();
      scripts.value = await (await fetch("/api/scripts")).json();
    });

    return { cases, cur, detail, scripts, pickScript, draft, engines, job, forceRender,
             rel, lintText, create, open, saveSection, addSection, delSection, bind, render, voice };
  },
};
