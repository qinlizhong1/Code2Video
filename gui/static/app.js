const { createApp, ref, computed, onMounted } = Vue;

const app = createApp({
  setup() {
    const view = ref(location.hash.replace("#/", "").split("?")[0] || "scripts");
    const badge = ref("");
    const nav = [
      { view: "scripts", label: "讲稿工作台", ico: "📝" },
      { view: "manual", label: "代码工作台", ico: "🔧" },
      { view: "jobs", label: "生成任务", ico: "🎬" },
      { view: "library", label: "作品库", ico: "📺" },
      { view: "settings", label: "设置", ico: "⚙️" },
    ];
    window.addEventListener("hashchange", () => {
      view.value = location.hash.replace("#/", "").split("?")[0] || "scripts";
    });

    async function refreshBadge() {
      try {
        const jobs = await (await fetch("/api/jobs")).json();
        const running = jobs.filter(j => j.status === "running" && j.kind === "pipeline");
        if (running.length) {
          badge.value = "生成中";
        } else {
          const pp = jobs.filter(j => j.status === "running" && j.kind !== "pipeline");
          badge.value = pp.length ? "进行中" : "";
        }
      } catch { badge.value = ""; }
    }
    onMounted(() => { refreshBadge(); setInterval(refreshBadge, 3000); });

    return { view, nav, badge, refreshBadge };
  },
});
app.component("script-editor", ScriptEditor);
app.component("manual-page", ManualPage);
app.component("jobs-page", JobsPage);
app.component("library-page", LibraryPage);
app.component("settings-page", SettingsPage);
app.component("timeline-view", TimelineView);
app.mount("#app");
