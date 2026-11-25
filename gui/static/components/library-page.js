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
        <span v-if="c.engine" class="tag" :style="engineStyle(c.engine)">{{ engineName(c.engine) }}</span>
        <span v-if="c.final_video" class="tag" style="background:#d7f0e0;color:#256b43">已有成片</span>
        <span v-else class="tag">未配音</span>
        <span v-if="c.alignment_score !== null && c.alignment_score !== undefined"
              class="tag" :style="scoreStyle(c.alignment_score)"
              :title="'对齐分 ' + Math.round(c.alignment_score*100) + '(语义 Critic 逐行判定,重写' + (c.alignment_rewrites||0) + '次)'">
          对齐 {{ Math.round(c.alignment_score*100) }}{{ c.alignment_score < 0.85 ? ' · 建议逐行审核' : '' }}
        </span>
        <span class="tag">{{ new Date(c.mtime*1000).toLocaleDateString() }}</span>
        <button class="danger" style="margin-left:auto" @click.stop="delCase(c)">删除</button>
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
        <a :href="'#/manual?case=' + encodeURIComponent(manualRef(detail))"><button>💻 在代码工作台打开</button></a>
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
      <div v-for="s in detail.sections" :key="s.id">
      <div class="row" style="padding:8px 0;border-bottom:1px solid #eef">
        <b style="width:90px">{{ s.id.replace('section_','第') + '节' }}</b>
        <div style="flex:1">
          <div>{{ s.title }}</div>
          <div class="muted">{{ s.lines.join(' / ') }}</div>
        </div>
        <button v-if="s.video" @click="play(s)">▶ 播放</button>
        <button @click="regen(s)">重生成</button>
        <button v-if="s.video" @click="review(s)">🔍 逐行审核</button>
        <span v-if="regenJob===s.id" class="muted">重生成中…</span>
      </div>
      <div v-if="reviewSec===s.id" class="card" style="margin:6px 0 10px;background:#f8f9fc">
        <div class="row" style="margin-bottom:8px">
          <b>逐行对照</b><span class="muted">讲稿行 × 该行时间点画面;不符可点上方「重生成」</span>
          <button style="margin-left:auto" @click="reviewSec=null">收起</button>
        </div>
        <div v-for="r in reviewRows" :key="r.i" class="row" style="align-items:flex-start;padding:6px 0;border-bottom:1px dashed #e3e6ee">
          <img :src="'/api/cases-media/' + r.frame_rel" style="width:214px;border-radius:6px;border:1px solid #ccd">
          <div style="flex:1">
            <div class="muted">第 {{ r.i + 1 }} 行 · {{ r.t }}s</div>
            <div style="margin-top:4px">{{ r.line }}</div>
          </div>
          <button style="align-self:center" title="只重写这一行的动画块(依赖契约+回归检查兜底,比整节重生成快一个量级)"
                  @click="patchLine(r)">🩹 行块修复</button>
        </div>
      </div>
      </div>
    </div>

    <div class="card" v-if="playing">
      <div class="row"><b>{{ playing.title }}</b><button style="margin-left:auto" @click="playing=null">关闭</button></div>
      <video :src="'/api/cases-media/' + rel(playing.video)" controls autoplay></video>
    </div>

    <timeline-view v-if="detail" :detail="detail"></timeline-view>
  </div>
</div>
`,
  setup() {
    const cases = ref([]);
    const detail = ref(null);
    const playing = ref(null);
    const regenJob = ref("");
    const reviewSec = ref("");
    const reviewRows = ref([]);
    async function review(s) {
      if (reviewSec.value === s.id) { reviewSec.value = ""; return; }
      const relPath = detail.value.path;
      const i = relPath.indexOf("CASES/");
      const r = await fetch(`/api/cases/review?path=${encodeURIComponent(relPath)}&section=${s.id}`);
      if (!r.ok) { alert("抽帧失败(该节可能无视频)"); return; }
      reviewRows.value = (await r.json()).rows;
      reviewSec.value = s.id;
    }

    function engineOf(detail) {
      return detail.sections_engine || detail.engine || null;
    }
    function manualRef(detail) {
      const i = detail.path.indexOf("CASES/");
      return i >= 0 ? detail.path.slice(i + "CASES/".length) : detail.path;
    }
    function engineName(e) { return { manim: "Manim·2D数学", blender: "Blender·3D", remotion: "Remotion·图文" }[e] || e; }
    function engineStyle(e) {
      return { manim: "background:#dce8fd;color:#2a5db0", blender: "background:#fde3cd;color:#9a5b12", remotion: "background:#d9f2e3;color:#1f7a4d" }[e] || "";
    }
    function scoreStyle(s) {
      if (s >= 0.95) return "background:#d7f0e0;color:#256b43";
      if (s >= 0.85) return "background:#fdf3d0;color:#8a6d1a";
      return "background:#f8d7d5;color:#8c2f26";
    }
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

    async function patchLine(r) {
      const sid = reviewSec.value;
      const instruction = prompt(`第 ${r.i + 1} 行局部修复(只重写该行动画块,带依赖契约与回归检查):\n讲稿:${r.line}\n\n修复指令(方向/顺序/缺失元素…):`, "");
      if (!instruction) return;
      const relPath = detail.value.path;
      const i = relPath.indexOf("CASES/");
      const caseDir = relPath.slice(i + 6);
      const resp = await fetch("/api/jobs/patch", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ case_dir: caseDir, section_id: sid, line_no: r.i + 1, instruction }),
      });
      if (!resp.ok) { alert("启动失败: " + ((await resp.json()).detail || resp.status)); return; }
      alert("🩹 行块修复任务已启动;进度与日志见「生成任务」页");
    }

    async function delCase(c) {
      if (!confirm(`删除「${c.topic}」?\n路径 ${c.path}\n成片与全部分节媒体将一并删除,不可恢复!`)) return;
      const r = await fetch("/api/cases", {
        method: "DELETE", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: c.path }),
      });
      if (!r.ok) { alert("删除失败: " + ((await r.json()).detail || r.status)); return; }
      load();
    }

    onMounted(load);

    return { cases, detail, playing, regenJob, reviewSec, reviewRows, review, patchLine, scoreStyle, fmtDur, rel, openDetail, play, reveal, regen, delCase, engineOf, engineName, engineStyle, manualRef };
  },
};
