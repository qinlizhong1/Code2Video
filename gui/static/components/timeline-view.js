const TimelineView = {
  props: { detail: Object },
  template: `
<div>
  <div class="card" style="margin-top:14px">
    <div class="row"><h3 style="margin:0;font-size:15px">📋 分镜审核</h3>
      <span class="muted">改视觉描述/审核状态/带指令重生成(只影响该节)</span></div>
    <div v-for="s in detail.sections" :key="s.id" class="card" style="margin:8px 0;background:#f8f9fc;padding:10px">
      <div class="row">
        <b style="width:90px">{{ s.id.replace('section_','第') + '节' }}</b>
        <span style="flex:1">{{ s.title }}</span>
        <span class="tag" :style="statusStyle(f(s.id).review_status)">{{ f(s.id).review_status }}</span>
      </div>
      <div class="row" style="margin-top:6px;align-items:flex-start">
        <span class="muted" style="width:90px">视觉描述</span>
        <textarea v-model="f(s.id).animations" rows="2" style="flex:1;font-size:12px"></textarea>
      </div>
      <div class="row" style="margin-top:6px">
        <span class="muted" style="width:90px">审核状态</span>
        <select v-model="f(s.id).review_status">
          <option>pending</option><option>approved</option><option>rejected</option>
        </select>
        <input v-model="f(s.id).instruction" placeholder="AI 指令,如:突出 L1 而非整个主板" style="flex:1">
        <button @click="saveStoryboard(s.id)">💾 保存</button>
        <button @click="regenWithInstruction(s.id)">▶ 重生成</button>
      </div>
    </div>
  </div>

  <div class="card" style="margin-top:12px">
    <div class="row"><h3 style="margin:0;font-size:15px">🎚 音画时间轴</h3>
      <select v-if="scenes.length" v-model="sel">
        <option v-for="sc in scenes" :value="sc.scene_id">{{ sc.scene_id }}{{ sc.manual ? ' ·人工调整' : '' }}</option>
      </select>
      <span v-if="!scenes.length" class="muted">该 case 无 timeline(旧版生成);单节重生成一节后即可使用。</span>
    </div>

    <template v-if="scene">
      <video v-if="videoSrc" :src="videoSrc" ref="videoEl" controls style="width:100%;max-height:280px;margin:8px 0"></video>
      <canvas ref="waveEl" width="854" height="60" style="width:100%;border:1px solid #dde;border-radius:4px"></canvas>

      <div style="margin-top:8px">
        <div class="muted" style="font-size:12px">字幕轨</div>
        <div class="track">
          <div v-for="e in srt" :key="'s'+e.i" class="seg sub"
               :style="{left: pct(e.start), width: pct(e.end - e.start)}" :title="e.text"></div>
        </div>
        <div class="muted" style="font-size:12px">事件轨({{ scene.scene_id }} 逐行时间窗;点击逐句播放)</div>
        <div class="track">
          <div v-for="(w, i) in scene.windows" :key="'w'+i" class="seg evt"
               :style="{left: pct(off + w.start_s), width: pct(w.end_s - w.start_s)}"
               :title="'第' + (i+1) + '行 ' + w.start_s + 's–' + w.end_s + 's'"
               @click="playLine(i)">{{ i + 1 }}</div>
        </div>
      </div>

      <div class="row" style="margin-top:10px;flex-wrap:wrap">
        <span class="muted">行帧数(改后保存 override):</span>
        <input v-for="(v, i) in framesEdit" :key="'f'+i" type="number" min="5" step="5"
               v-model.number="framesEdit[i]" style="width:70px">
        <button @click="saveOverride">💾 存 override</button>
        <button class="primary" @click="retime">⚡ 快速重渲(免AI)</button>
        <button @click="regenWithInstruction(sel)">▶ AI 重生成</button>
        <span v-if="msg" class="muted">{{ msg }}</span>
      </div>
    </template>
  </div>
</div>
`,
  setup(props) {
    const tl = ref(null);
    const sel = ref("");
    const framesEdit = ref([]);
    const msg = ref("");
    const videoEl = ref(null);
    const waveEl = ref(null);
    const forms = ref({});

    const scenes = Vue.computed(() => (tl.value && tl.value.timeline.scenes) || []);
    const scene = Vue.computed(() => scenes.value.find(s => s.scene_id === sel.value) || null);
    const srt = Vue.computed(() => (tl.value && tl.value.srt) || []);
    const videoSrc = Vue.computed(() => {
      if (!tl.value || !tl.value.final_video) return "";
      const p = String(tl.value.final_video);
      const i = p.indexOf("CASES/");
      return p.includes("CASES/") ? "/api/cases-media/" + p.slice(i + 6) : "";
    });

    function relCase() {
      const p = props.detail.path;
      const i = p.indexOf("CASES/");
      return p.slice(i + 6);
    }
    function f(sid) {
      if (!forms.value[sid]) {
        const s = props.detail.sections.find(x => x.id === sid) || {};
        forms.value[sid] = {
          animations: (s.animations || []).join("\n"),
          review_status: s.review_status || "pending",
          instruction: "",
        };
      }
      return forms.value[sid];
    }
    function statusStyle(st) {
      return { approved: "background:#d7f0e0;color:#256b43", rejected: "background:#f8d7d5;color:#8c2f26" }[st]
        || "background:#fdf3d0;color:#8a6d1a";
    }
    function pct(sec) {
      const total = (srt.value.length ? srt.value[srt.value.length - 1].end : scene.value ? scene.value.frame_end / 15 : 60);
      return (sec / total * 100).toFixed(2) + "%";
    }
    function sectionOffset() {
      // windows/audio_actual 是节内时间;成片是整部——前序节实测时长累加得全局偏移
      let off = 0;
      for (const s of scenes.value) {
        if (s.scene_id === sel.value) break;
        off += (s.visual_actual_s || s.frame_end / 15 || 0);
      }
      return off;
    }
    const off = Vue.computed(sectionOffset);

    function drawWave() {
      if (!waveEl.value || !tl.value) return;
      const ctx = waveEl.value.getContext("2d");
      ctx.clearRect(0, 0, 854, 60);
      ctx.fillStyle = "#101319";
      ctx.fillRect(0, 0, 854, 60);
      const peaks = tl.value.peaks || [];
      if (!peaks.length) return;
      const w = 854 / peaks.length;
      ctx.fillStyle = "#4a90e2";
      peaks.forEach((p, i) => {
        const h = Math.max(1, p / 100 * 56);
        ctx.fillRect(i * w, 30 - h / 2, Math.max(1, w - 0.5), h);
      });
    }

    async function load() {
      const r = await fetch("/api/cases/timeline?path=" + encodeURIComponent(props.detail.path));
      tl.value = await r.json();
      if (scenes.value.length && !scenes.value.find(s => s.scene_id === sel.value)) {
        sel.value = scenes.value[0].scene_id;
      }
      Vue.nextTick(drawWave);
    }
    Vue.watch(() => props.detail, load, { immediate: true });
    Vue.watch(sel, () => {
      framesEdit.value = scene.value ? [...scene.value.line_frames] : [];
    });

    async function saveStoryboard(sid) {
      const fm = f(sid);
      const r = await fetch("/api/cases/storyboard", {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ case_dir: relCase(), section_id: sid,
                               patch: { animations: fm.animations.split("\n").filter(x => x.trim()),
                                        review_status: fm.review_status } }),
      });
      msg.value = r.ok ? sid + " 描述/状态已保存" : "保存失败 " + r.status;
    }
    async function regenWithInstruction(sid) {
      const fm = f(sid);
      const r = await fetch("/api/jobs/regen", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ case_dir: relCase(), section_id: sid, instruction: fm.instruction || "" }),
      });
      msg.value = r.ok ? "重生成任务已启动,进度见「生成任务」页" : "启动失败 " + r.status;
    }
    async function saveOverride() {
      const r = await fetch("/api/cases/timeline-override", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ case_dir: relCase(), section_id: sel.value, line_frames: framesEdit.value }),
      });
      msg.value = r.ok ? "override 已保存(下次重生成/重渲生效)" : "保存失败:行数不符?";
    }
    async function retime() {
      const r = await fetch("/api/jobs/retime", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ case_dir: relCase(), section_id: sel.value,
                               line_frames: framesEdit.value, engine: props.detail.engine }),
      });
      msg.value = r.ok ? "快速重渲已启动(免 AI),进度见「生成任务」页" : "启动失败 " + r.status;
    }
    function playLine(i) {
      if (!videoEl.value) { msg.value = "无成片视频,逐句播放不可用"; return; }
      const off = sectionOffset();
      const a = (scene.value.audio_actual || [])[i];
      const w = scene.value.windows[i];
      const start = off + (a ? a.start_s : w.start_s);
      const end = off + (a ? a.end_s : w.end_s);
      videoEl.value.currentTime = Math.max(0, start - 0.2);
      videoEl.value.play();
      const onT = () => { if (videoEl.value.currentTime >= end) { videoEl.value.pause(); videoEl.value.removeEventListener("timeupdate", onT); } };
      videoEl.value.addEventListener("timeupdate", onT);
    }

    return { tl, sel, scenes, scene, srt, videoSrc, framesEdit, msg, videoEl, waveEl, off,
             f, statusStyle, pct, saveStoryboard, regenWithInstruction, saveOverride, retime, playLine };
  },
};
