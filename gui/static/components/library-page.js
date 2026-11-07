const LibraryPage = {
  template: `
<div>
  <h2>作品库</h2>
  <p class="subtitle">已生成的视频案例;点击查看成片与分节,可单节重生成。</p>

  <div v-if="!detail" class="case-grid">
    <div v-for="c in cases" :key="c.path" class="case-card" @click="openDetail(c)">
      <h3>{{ c.topic }}</h3>
      <div class="muted">{{ c.prefix }} · {{ c.sections }} 节 · {{ fmtDur(c.duration) }}</div>
      <div style="margin-top:8px">
        <span v-if="c.final_video" class="tag" style="background:#d7f0e0;color:#256b43">已有成片</span>
        <span v-else class="tag">未配音</span>
        <span class="tag">{{ new Date(c.mtime*1000).toLocaleDateString() }}</span>
      </div>
    </div>
    <div v-if="!cases.length" class="muted">还没有作品,先去「生成任务」跑一个。</div>
  </div>

  <div v-else>
    <div class="row" style="margin-bottom:12px">
      <button @click="detail=null">← 返回列表</button>
      <b style="font-size:16px">{{ detail.topic }}</b>
      <span class="tag">{{ fmtDur(detail.duration) }}</span>
      <div style="margin-left:auto" class="row">
        <button @click="reveal">在 Finder 中显示</button>
        <a v-if="detail.srt" :href="'/api/cases-media/' + rel(detail.srt)" target="_blank"><button>查看字幕文件</button></a>
      </div>
    </div>

    <div class="card" v-if="detail.final_video">
      <video :src="'/api/cases-media/' + rel(detail.final_video)" controls></video>
    </div>
    <div class="card" v-else><div class="muted">该 case 尚无成片(可能未跑配音字幕)。</div></div>

    <div class="card">
      <h3 style="margin:0 0 10px;font-size:15px">分节({{ detail.sections.length }})</h3>
      <div v-for="s in detail.sections" :key="s.id" class="row" style="padding:8px 0;border-bottom:1px solid #eef">
        <b style="width:90px">{{ s.id.replace('section_','第') + '节' }}</b>
        <div style="flex:1">
          <div>{{ s.title }}</div>
          <div class="muted">{{ s.lines.join(' / ') }}</div>
        </div>
        <button v-if="s.video" @click="play(s)">▶ 播放</button>
        <button @click="regen(s)">重生成</button>
        <span v-if="regenJob===s.id" class="muted">重生成中…</span>
      </div>
    </div>

    <div class="card" v-if="playing">
      <div class="row"><b>{{ playing.title }}</b><button style="margin-left:auto" @click="playing=null">关闭</button></div>
      <video :src="'/api/cases-media/' + rel(playing.video)" controls autoplay></video>
    </div>
  </div>
</div>
`,
  setup() {
    const cases = ref([]);
    const detail = ref(null);
    const playing = ref(null);
    const regenJob = ref("");

    function fmtDur(d) { return d ? Math.floor(d / 60) + "分" + Math.round(d % 60) + "秒" : "—"; }
    function rel(p) { const i = p.indexOf("CASES/"); return p.slice(i + 6); }

    async function load() { cases.value = await (await fetch("/api/cases")).json(); }
    async function openDetail(c) {
      detail.value = await (await fetch("/api/cases/detail?path=" + encodeURIComponent(c.path))).json();
    }
    function play(s) { playing.value = s; }
    async function reveal() {
      await fetch("/api/cases/reveal", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: detail.value.final_video || detail.value.path }),
      });
    }
    async function regen(s) {
      if (!confirm("单节重生成 " + s.id + "?(约 1-2 分钟,花费该节的 token)")) return;
      regenJob.value = s.id;
      const relPath = detail.value.path;
      const i = relPath.indexOf("CASES/");
      const caseDir = relPath.slice(i + 6);
      const r = await fetch("/api/jobs/regen", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ case_dir: caseDir, section_id: s.id }),
      });
      const { job_id } = await r.json();
      const poll = async () => {
        const j = await (await fetch("/api/jobs/" + job_id)).json();
        if (j.status === "running") { setTimeout(poll, 3000); return; }
        regenJob.value = "";
        openDetail({ path: detail.value.path });
      };
      poll();
    }

    onMounted(load);

    return { cases, detail, playing, regenJob, fmtDur, rel, openDetail, play, reveal, regen };
  },
};
