const SettingsPage = {
  template: `
<div>
  <h2>设置</h2>
  <p class="subtitle">API Key、配音音色与字幕样式;Key 保存在本地 api_config.json。</p>

  <div class="card">
    <h3 style="margin:0 0 12px;font-size:15px">API Key</h3>
    <div class="row" style="margin-bottom:8px">
      <span style="width:120px">DeepSeek(讲稿+代码)</span>
      <input v-model="keys.claude.base_url" style="flex:1" placeholder="https://api.deepseek.com">
    </div>
    <div class="row" style="margin-bottom:8px">
      <span style="width:120px"></span>
      <input v-model="keys.claude.api_key" style="flex:1" placeholder="sk-...">
    </div>
    <div class="row" style="margin-bottom:8px">
      <span style="width:120px">智谱(Critic)</span>
      <input v-model="keys.gemini.base_url" style="flex:1" placeholder="https://open.bigmodel.cn/api/paas/v4">
    </div>
    <div class="row" style="margin-bottom:8px">
      <span style="width:120px"></span>
      <input v-model="keys.gemini.api_key" style="flex:1" placeholder="key">
    </div>
    <div class="row">
      <span style="width:120px"></span>
      <input v-model="keys.gemini.model" style="width:200px" placeholder="glm-4v-flash">
      <button @click="save">保存</button>
      <button @click="ping">测试连通</button>
      <span class="muted">{{ pingMsg }}</span>
      <span class="muted" style="margin-left:auto">{{ saveMsg }}</span>
    </div>
  </div>

  <div class="card">
    <h3 style="margin:0 0 12px;font-size:15px">配音与字幕</h3>
    <div class="row" style="margin-bottom:8px">
      <span style="width:120px">TTS 音色</span>
      <select v-model="tts_voice">
        <option>zh-CN-XiaoxiaoNeural</option>
        <option>zh-CN-YunxiNeural</option>
        <option>zh-CN-YunyangNeural</option>
        <option>zh-CN-XiaoyiNeural</option>
      </select>
      <button @click="previewVoice">▶ 试听</button>
    </div>
    <div class="row" style="margin-bottom:8px">
      <span style="width:120px">字幕</span>
      字体 <input v-model="subtitle.font" style="width:140px">
      字号 <input v-model.number="subtitle.size" type="number" style="width:70px">
      底边距 <input v-model.number="subtitle.margin" type="number" style="width:70px">
    </div>
    <div class="row">
      <span style="width:120px"></span>
      <div class="tag" :style="{fontSize: subtitle.size + 'px', padding: subtitle.margin + 'px 12px'}" style="background:#14181f;color:#fff">字幕样式预览:线性变换保持加法</div>
    </div>
    <div class="row" style="margin-top:10px">
      <span style="width:120px"></span>
      <button class="primary" @click="save">保存设置</button>
    </div>
  </div>
</div>
`,
  setup() {
    const keys = Vue.reactive({ claude: { base_url: "", api_key: "" }, gemini: { base_url: "", api_key: "", model: "" } });
    const tts_voice = ref("zh-CN-XiaoxiaoNeural");
    const subtitle = Vue.reactive({ font: "PingFang SC", size: 16, margin: 18 });
    const saveMsg = ref("");
    const pingMsg = ref("");

    async function load() {
      const s = await (await fetch("/api/settings")).json();
      Object.assign(keys.claude, s.keys.claude);
      Object.assign(keys.gemini, s.keys.gemini);
      if (s.tts_voice) tts_voice.value = s.tts_voice;
      if (s.subtitle) Object.assign(subtitle, s.subtitle);
    }
    async function save() {
      await fetch("/api/settings", {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ keys: JSON.parse(JSON.stringify(keys)), tts_voice: tts_voice.value, subtitle: { ...subtitle } }),
      });
      saveMsg.value = "已保存 " + new Date().toLocaleTimeString();
    }
    async function ping() {
      pingMsg.value = "测试中…";
      const r = await (await fetch("/api/settings/test-keys")).json();
      pingMsg.value = `DeepSeek: ${r.deepseek} | 智谱: ${r.zhipu}`;
    }
    function previewVoice() {
      new Audio(`/api/scripts/tts-preview?text=你好,这是音色试听&voice=${tts_voice.value}`).play();
    }

    onMounted(load);
    return { keys, tts_voice, subtitle, saveMsg, pingMsg, save, ping, previewVoice };
  },
};
