const ManualPage = {
  template: `
<div>
  <!-- ═══ 列表态:新建 + case 库 ═══ -->
  <div class="workbench" v-if="!detail">
    <div class="outline-col">
      <div class="card">
        <h3 style="margin:0 0 10px;font-size:15px">新建代码 case</h3>
        <div class="gen-form" style="flex-direction:column;align-items:stretch">
          <input v-model="draft.name" placeholder="case 名,如:向量入门(英文/中文)">
          <div style="display:flex;gap:12px;flex-wrap:wrap;margin:2px 0 8px">
            <label v-for="e in engines" :key="e" style="display:flex;gap:4px;align-items:center">
              <input type="radio" :value="e" v-model="draft.engine">{{ e }}
            </label>
          </div>
          <button class="primary" :disabled="!draft.name" @click="create">创建(落在 HAND)</button>
        </div>
      </div>

      <div class="card" style="flex:1;overflow:auto">
        <h3 style="margin:0 0 8px;font-size:15px">全部 case(作品代码档案)</h3>
        <div v-for="c in cases" :key="c.prefix + '/' + c.name" class="script-list-item"
             @click="open(c.prefix, c.name)">
          <div>
            <div>{{ c.name }}</div>
            <div class="muted">{{ c.prefix }} · {{ c.bound_topic ? '稿: ' + c.bound_topic : '无讲稿' }}</div>
          </div>
          <div class="row" style="margin-left:auto;gap:6px;align-items:center">
            <div class="meta">{{ c.engine }} · {{ c.sections }}节</div>
            <button class="danger" style="padding:2px 8px" @click.stop="delManual(c)">删</button>
          </div>
        </div>
        <div v-if="!cases.length" class="muted">暂无 case</div>
      </div>
    </div>
    <div class="detail-col">
      <div class="card" style="text-align:center;padding:60px;color:#889">
        点击左侧任意 case 进入工作页(左讲稿 · 右代码 · 下产物)
      </div>
    </div>
  </div>

  <!-- ═══ case 工作页:左讲稿 · 右代码 · 下产物 ═══ -->
  <div v-else>
    <div class="card" style="display:flex;align-items:center;gap:10px;margin-bottom:12px;flex-wrap:wrap">
      <button @click="back">← 返回列表</button>
      <span class="tag">{{ detail.prefix }}</span>
      <b>{{ detail.name }}</b>
      <span class="tag">{{ detail.engine }}</span>
      <span class="tag">{{ detail.sections.length }} 节</span>
      <span v-if="!detail.structural" class="tag" title="生成管线 case:代码可改可渲,结构(加删节/绑定)由管线管理">只改码</span>
      <div style="margin-left:auto" class="row">
        <label class="row" style="gap:4px" title="忽略 mtime 增量,全部节重渲"><input type="checkbox" v-model="forceRender">强制全渲</label>
        <button class="primary" :disabled="job || !detail.sections.length" @click="render">🎬 code_only 渲染</button>
        <button :disabled="job || !detail.silent" @click="voice">🎙 配音 + 字幕</button>
        <span class="muted" v-if="job">{{ job.msg }}</span>
      </div>
    </div>

    <div class="workbench">
      <!-- 左:讲稿(节折叠 + 行自动增高) -->
      <div class="outline-col" style="width:340px;min-width:280px">
        <div class="card" style="flex:1;overflow:auto">
          <div class="row" style="margin-bottom:8px;flex-wrap:wrap;gap:4px">
            <h3 style="margin:0;font-size:15px">讲稿</h3>
            <template v-if="narration">
              <button style="font-size:12px" @click="setExpandAll(true)">展开全部</button>
              <button style="font-size:12px" @click="setExpandAll(false)">收起</button>
              <button class="primary" style="margin-left:auto" @click="saveNarration">💾 保存</button>
            </template>
          </div>
          <div v-if="narration" class="muted" style="margin-bottom:6px">
            {{ narration.topic }}(改后保存 → 重新配音生效)<span v-if="narrSavedMsg"> · {{ narrSavedMsg }}</span>
          </div>
          <div v-if="detail.structural" class="row" style="margin-bottom:10px;flex-wrap:wrap">
            <select v-model="pickScript" style="flex:1">
              <option value="" disabled>选择讲稿…</option>
              <option v-for="s in scripts" :key="s.name" :value="s.name">{{ s.topic }}({{ s.sections }}节)</option>
            </select>
            <button @click="bind" :disabled="!pickScript">{{ detail.bound_topic ? '重绑' : '绑定' }}</button>
          </div>
          <div v-if="narration">
            <div v-for="(s, i) in narration.sections" :key="i" class="card" :id="'narr-' + s.id"
                 style="margin-bottom:6px;padding:6px 8px"
                 :class="{'sec-active': selectedSec===s.id}">
              <div class="row" style="cursor:pointer" @click="toggleSection(s.id)">
                <span style="width:12px">{{ expandedSecs[s.id] ? '▾' : '▸' }}</span>
                <b style="font-size:13px;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ i+1 }}. {{ s.title }}</b>
                <span class="meta muted">{{ s.lines.length }}行{{ secFrames(s.id) != null ? '·' + secFrames(s.id) + '帧' : '' }}</span>
              </div>
              <template v-if="expandedSecs[s.id]">
                <input v-model="s.title" placeholder="节标题" @click.stop
                       style="width:100%;font-weight:600;font-size:13px;margin:6px 0 2px">
                <div v-for="(ln, j) in s.lines" :key="j" class="row" style="align-items:flex-start;gap:4px;margin-top:4px"
                     :class="{'line-active': selectedLine===s.id+'/'+j}">
                  <button :title="'联动右侧该行代码' + (framesOf(s.id, j) != null ? '(' + framesOf(s.id, j) + '帧)' : '')"
                          @click.stop="selectLine(s.id, j)" style="padding:0 5px">▶</button>
                  <textarea v-model="s.lines[j]" rows="1" @click.stop @input="autoGrow($event)"
                            style="flex:1;font-size:12px;min-height:26px;resize:none"></textarea>
                  <button class="danger" @click.stop="s.lines.splice(j, 1)" title="删行" style="padding:0 5px">✕</button>
                </div>
                <button @click.stop="addNarrLine(s)" style="margin-top:4px;font-size:12px">+ 行</button>
              </template>
            </div>
          </div>
          <div v-else class="muted">{{ detail.structural ? '未绑定讲稿:从上方选择一份(节数须与代码一致)' : '该 case 无讲稿快照' }}</div>
        </div>
      </div>

      <!-- 右:代码 -->
      <div class="detail-col" style="flex:1">
        <div class="card" style="flex:1;overflow:auto">
          <div class="row" style="margin-bottom:8px">
            <h3 style="margin:0;font-size:15px">代码</h3>
            <button v-if="detail.structural" style="margin-left:auto" @click="addSection">+ 加一节(按 {{ detail.engine }} 模板)</button>
          </div>
          <div v-for="s in detail.sections" :key="s.id" class="card" style="margin-bottom:12px"
               :class="{'sec-active': selectedSec===s.id}">
            <div class="row" style="margin-bottom:6px;cursor:pointer" title="点击联动左栏该节讲稿" @click="expandNarrFor(s.id)">
              <b>{{ s.id }}</b>
              <span class="muted" style="font-size:12px">{{ lintText(s) }}</span>
              <button v-if="detail.structural" class="danger" style="margin-left:auto" @click.stop="delSection(s)">删除节</button>
            </div>
            <textarea :id="'code-' + s.id" v-model="s.code" rows="12" spellcheck="false"
                      style="width:100%;min-height:220px;font-family:ui-monospace,Menlo,monospace;font-size:12px"></textarea>
            <div class="row" style="margin-top:6px">
              <button class="primary" @click="saveSection(s)">保存本节</button>
              <span class="muted" v-if="s.savedMsg">{{ s.savedMsg }}</span>
            </div>
          </div>
          <div v-if="!detail.sections.length" class="muted">还没有节。</div>
        </div>
      </div>
    </div>

    <!-- 下:产物 -->
    <div class="card" style="margin-top:12px" v-if="detail.silent || detail.voiced">
      <div class="row" style="cursor:pointer" @click="showProds = !showProds">
        <b>产物</b>
        <span class="muted">{{ showProds ? '▾ 收起' : '▸ 展开(无声片 / 配音成片)' }}</span>
      </div>
      <template v-if="showProds">
        <div v-if="detail.silent" style="margin-top:8px">
          <div class="muted">无声片</div>
          <video :src="'/api/cases-media/' + rel(detail.silent)" controls style="max-width:100%"></video>
        </div>
        <div v-if="detail.voiced" style="margin-top:8px">
          <div class="muted">配音成片</div>
          <video :src="'/api/cases-media/' + rel(detail.voiced)" controls style="max-width:100%"></video>
        </div>
      </template>
    </div>
    <div v-if="job" class="muted" style="margin-top:8px">任务后台运行,关闭浏览器不影响。</div>
  </div>
</div>
`,
  setup() {
    const cases = ref([]);
    const cur = ref(null);           // {prefix, name}
    const detail = ref(null);
    const narration = ref(null);
    const scripts = ref([]);
    const pickScript = ref("");
    const draft = Vue.reactive({ name: "", engine: "manim" });
    const engines = ["manim", "blender", "remotion"];
    const job = ref(null);
    const forceRender = ref(false);
    const showProds = ref(false);
    const selectedSec = ref(null);
    const selectedLine = ref(null);
    const narrSavedMsg = ref("");
    const expandedSecs = Vue.reactive({});

    function autoGrow(e) {
      e.target.style.height = "auto";
      e.target.style.height = e.target.scrollHeight + "px";
    }
    function growAllNarr() {
      Vue.nextTick(() => document.querySelectorAll(".outline-col textarea").forEach(t => {
        t.style.height = "auto"; t.style.height = t.scrollHeight + "px";
      }));
    }
    function toggleSection(secId) {
      expandedSecs[secId] = !expandedSecs[secId];
      if (expandedSecs[secId]) growAllNarr();
    }
    function setExpandAll(open) {
      if (!narration.value) return;
      narration.value.sections.forEach(s => { expandedSecs[s.id] = open; });
      if (open) growAllNarr();
    }
    function ensureExpanded(secId) {
      if (!expandedSecs[secId]) {
        expandedSecs[secId] = true;
        growAllNarr();
      }
    }
    function addNarrLine(s) {
      s.lines.push("(写下口播)");
      growAllNarr();
    }
    function secFrames(secId) {
      if (!narration.value) return null;
      const ns = narration.value.sections.find(x => x.id === secId);
      if (!ns) return null;
      const vals = ns.lines.map((_, j) => framesOf(secId, j));
      if (vals.some(v => v == null)) return null;
      return vals.reduce((a, b) => a + b, 0);
    }
    function expandNarrFor(secId) {   // 反向联动:右侧点节 → 左栏展开并滚到位
      selectedSec.value = secId;
      ensureExpanded(secId);
      Vue.nextTick(() => {
        const el = document.getElementById("narr-" + secId);
        if (el) el.scrollIntoView({ block: "center", behavior: "smooth" });
      });
    }

    async function saveNarration() {
      const r = await fetch(`/api/manual/cases/${encodeURIComponent(cur.value.prefix)}/${encodeURIComponent(cur.value.name)}/narration`, {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(narration.value),
      });
      if (!r.ok) { alert("保存失败: " + (await r.json()).detail); return; }
      const data = await r.json();
      if (data.warnings && data.warnings.length) {
        alert("已保存,但行数不匹配(行级时间轴将不对齐,可改代码顶部 LINE_FRAMES 校准):\n" + data.warnings.join("\n"));
      }
      narrSavedMsg.value = "已保存 " + new Date().toLocaleTimeString() + "(重新配音生效)";
      await refresh();
    }

    function selectSec(secId) {
      selectedSec.value = secId;
      selectedLine.value = null;
      ensureExpanded(secId);
      const ta = document.getElementById("code-" + secId);
      if (ta) ta.closest(".card").scrollIntoView({ block: "center", behavior: "smooth" });
    }
    function selectLine(secId, j) {
      selectedSec.value = secId;
      selectedLine.value = secId + "/" + j;
      ensureExpanded(secId);
      const sec = detail.value && detail.value.sections.find(x => x.id === secId);
      const ta = document.getElementById("code-" + secId);
      if (!sec || !ta) return;
      ta.closest(".card").scrollIntoView({ block: "center", behavior: "smooth" });
      const range = lineBlockRange(sec.code, j + 1);
      ta.focus({ preventScroll: true });
      if (range) ta.setSelectionRange(range[0], range[1]);
    }
    function lineBlockRange(code, n) {
      const re = /^[^\S\n]*(?:#|\/\/)\s*===\s*(?:Animation for\s*)?Lecture Line\s*(\d+)[^\n]*$/gm;
      const marks = [...code.matchAll(re)];
      const hit = marks.find(m => +m[1] === n);
      if (hit) {
        const next = marks.find(m => m.index > hit.index);
        return [hit.index, next ? next.index : code.length];
      }
      const win = code.match(new RegExp("^[^\\n]*\\.win\\(" + (n - 1) + "\\)[^\\n]*$", "m"));  // remotion:该行时间窗定义
      if (win) {
        const nextWin = code.indexOf(".win(", win.index + win[0].length);
        const stop = nextWin >= 0 ? code.lastIndexOf("\n", nextWin) + 1 : Math.min(win.index + 900, code.length);
        return [win.index, Math.max(stop, win.index + win[0].length)];
      }
      const lf = code.match(/^.*LINE_FRAMES.*$/m);  // 手写代码:常量行兜底
      return lf ? [lf.index, lf.index + lf[0].length] : null;
    }
    function framesOf(secId, j) {
      const sec = detail.value && detail.value.sections.find(x => x.id === secId);
      const ns = narration.value && narration.value.sections.find(x => x.id === secId);
      if (!sec || !ns) return null;
      const m = sec.code.match(/LINE_FRAMES\s*=\s*\[([^\]]*)\]/);
      if (!m) return null;
      const arr = m[1].split(",").filter(x => x.trim()).map(Number);
      return arr.length === ns.lines.length ? arr[j] : null;
    }

    function rel(p) {
      const i = p.indexOf("CASES/");
      return i >= 0 ? p.slice(i + "CASES/".length) : p;
    }
    function contractState(s) {
      const n = (s.id.match(/(\d+)$/) || [0, ""])[1];
      const sceneOk = s.code.includes(`Section${n}Scene`);
      return { n, sceneOk, framesOk: s.code.includes("LINE_FRAMES") };
    }
    function lintText(s) {
      const { n, sceneOk, framesOk } = contractState(s);
      if (sceneOk && framesOk) return "✅ 契约完整";
      return `💡 建议:类名 Section${n}Scene${sceneOk ? "" : "(缺失)"} · LINE_FRAMES${framesOk ? "" : "(缺失)"}`;
    }
    function caseDir() { return cur.value.prefix + "/" + cur.value.name; }

    async function loadCases() {
      cases.value = await (await fetch("/api/manual/cases")).json();
    }
    async function open(prefix, name) {
      const r = await fetch("/api/manual/cases/" + encodeURIComponent(prefix) + "/" + encodeURIComponent(name));
      if (!r.ok) { alert("打开失败(" + r.status + "): " + name + "\n若持续出现,请硬刷新页面(Cmd+Shift+R)获取最新版本。"); return; }
      const data = await r.json();
      data.sections.forEach(s => { s.savedMsg = ""; s._loaded = s.code; });
      detail.value = Vue.reactive(data);
      cur.value = { prefix, name };
      showProds.value = false;
      selectedSec.value = null; selectedLine.value = null;
      await loadNarration();
      history.replaceState(null, "", "#/manual?case=" + encodeURIComponent(prefix) + "/" + encodeURIComponent(name));
    }
    async function loadNarration() {
      if (!cur.value) { narration.value = null; return; }
      const r = await fetch("/api/manual/cases/" + encodeURIComponent(cur.value.prefix) + "/" + encodeURIComponent(cur.value.name) + "/narration");
      narration.value = r.ok ? await r.json() : null;
      Object.keys(expandedSecs).forEach(k => delete expandedSecs[k]);   // 全收起,长稿无滚动负担
      growAllNarr();
    }
    async function refresh() {
      await loadCases();
      if (cur.value) await open(cur.value.prefix, cur.value.name);
    }
    function back() {
      detail.value = null; cur.value = null; narration.value = null;
      history.replaceState(null, "", "#/manual");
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
      await open("HAND", name);
    }

    async function saveSection(s) {
      const r = await fetch(`/api/manual/cases/${encodeURIComponent(cur.value.prefix)}/${encodeURIComponent(cur.value.name)}/sections/${s.id}`, {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: s.code }),
      });
      const data = await r.json();
      s.savedMsg = r.ok ? "已保存 " + new Date().toLocaleTimeString() : "保存失败";
      if (data.lint) s._lint = data.lint;
    }

    async function addSection() {
      await fetch(`/api/manual/cases/${encodeURIComponent(cur.value.prefix)}/${encodeURIComponent(cur.value.name)}/sections`, { method: "POST" });
      await refresh();
    }
    async function delSection(s) {
      if (!confirm(`删除 ${s.id}?(代码文件与 storyboard 条目一并移除)`)) return;
      await fetch(`/api/manual/cases/${encodeURIComponent(cur.value.prefix)}/${encodeURIComponent(cur.value.name)}/sections/${s.id}`, { method: "DELETE" });
      await refresh();
    }

    async function bind() {
      const r = await fetch(`/api/manual/cases/${encodeURIComponent(cur.value.prefix)}/${encodeURIComponent(cur.value.name)}/bind`, {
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
      let fails = 0;
      const tick = async () => {
        try {
          const j = await (await fetch("/api/jobs/" + id)).json();
          fails = 0;
          if (j.status === "running") { setTimeout(tick, 2500); return; }
        } catch (e) {
          // 服务重启瞬间连接拒绝会杀掉整条轮询链,圈圈永远不消失——容错重试
          if (++fails < 4) { setTimeout(tick, 2500); return; }
          console.warn("任务状态查询连续失败,解除 UI 锁定:", e);
        }
        job.value = null;
        await done();
        showProds.value = true;  // 任务完成后自动展开产物
      };
      setTimeout(tick, 2500);
    }

    async function saveDirtySections() {
      const failed = [];
      for (const s of detail.value.sections) {
        if (s.code === s._loaded) continue;   // 未改动不写盘,避免 mtime 无谓刷新破坏渲染增量
        const r = await fetch(`/api/manual/cases/${encodeURIComponent(cur.value.prefix)}/${encodeURIComponent(cur.value.name)}/sections/${s.id}`, {
          method: "PUT", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code: s.code }),
        });
        if (r.ok) { s._loaded = s.code; s.savedMsg = "已自动保存 " + new Date().toLocaleTimeString(); }
        else failed.push(s.id);
      }
      return failed;
    }

    async function render() {
      const bad = detail.value.sections.filter(s => !contractState(s).sceneOk);
      if (bad.length) {
        alert("已拦截:以下节缺少类名契约,粘贴可能不完整,渲染必失败——\n" +
              bad.map(s => `${s.id}(需类名 Section${contractState(s).n}Scene)`).join("\n"));
        return;
      }
      const noFrames = detail.value.sections.filter(s => !contractState(s).framesOk);
      if (noFrames.length && !confirm(`${noFrames.map(s => s.id).join("、")} 缺少 LINE_FRAMES,逐句字幕将不对齐,仍要渲染?`)) return;
      const saveFailed = await saveDirtySections();
      if (saveFailed.length) { alert("自动保存失败,已取消渲染: " + saveFailed.join("、")); return; }
      const r = await fetch("/api/jobs/code_only", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ case_dir: caseDir(), force: forceRender.value }),
      });
      if (!r.ok) { alert("启动失败: " + (await r.json()).detail); return; }
      const { job_id } = await r.json();
      poll(job_id, "code_only 渲染中…", refresh);
    }
    async function voice() {
      const saveFailed = await saveDirtySections();   // 配音任务结束同样会整页刷新,先保住未保存编辑
      if (saveFailed.length) { alert("自动保存失败,已取消配音: " + saveFailed.join("、")); return; }
      const r = await fetch("/api/jobs/postprocess", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ case_dir: caseDir() }),
      });
      if (!r.ok) { alert("启动失败: " + (await r.json()).detail); return; }
      const { job_id } = await r.json();
      poll(job_id, "配音字幕中…", refresh);
    }

    // 切页回来:poll 链随组件销毁而死,回查仍在跑的 code_only 任务恢复进度显示
    async function reattachJob() {
      try {
        const jobs = await (await fetch("/api/jobs")).json();
        const run = jobs.find(j => j.status === "running" && j.kind === "code_only");
        if (run) poll(run.id, "code_only 渲染中…", refresh);
      } catch (e) { /* 查询失败不阻塞页面加载 */ }
    }

    // 复用作品库的 DELETE /api/cases 物理删目录;删的是当前打开的 case 时退回列表
    async function delManual(c) {
      if (!confirm(`删除案例「${c.prefix}/${c.name}」?\n全部 section 代码与媒体将一并删除,不可恢复!`)) return;
      const r = await fetch("/api/cases", {
        method: "DELETE", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: c.prefix + "/" + c.name }),
      });
      if (!r.ok) { alert("删除失败: " + ((await r.json()).detail || r.status)); return; }
      if (cur.value && cur.value.prefix === c.prefix && cur.value.name === c.name) back();
      loadCases();
    }

    onMounted(async () => {
      await loadCases();
      reattachJob();
      scripts.value = await (await fetch("/api/scripts")).json();
      // #/manual?case=<prefix>/<name> 直开(供作品库跳转)
      const q = location.hash.split("?")[1];
      if (q) {
        const c = new URLSearchParams(q).get("case");
        if (c && c.includes("/")) {
          const [p, ...rest] = c.split("/");
          await open(decodeURIComponent(p), decodeURIComponent(rest.join("/")));
        }
      }
    });

    return { cases, cur, detail, narration, scripts, pickScript, draft, engines, job, forceRender, showProds,
             selectedSec, selectedLine, framesOf, narrSavedMsg, saveNarration,
             expandedSecs, toggleSection, setExpandAll, addNarrLine, secFrames, expandNarrFor, autoGrow,
             rel, lintText, back, create, open, saveSection, addSection, delSection, bind, render, voice, delManual,
             selectSec, selectLine };
  },
};
