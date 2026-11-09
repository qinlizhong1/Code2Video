# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

Fork of showlab/Code2Video(NUS,教学视频生成:讲稿 → Manim 动画代码 → 渲染 → TTS 配音 → 烧字幕),在 `feat/chinese-voice-subtitle` 分支上深度本地化:中文化、edge-tts 配音、SRT 烧录、讲稿驱动生成、30 分钟+分块、单节重生成、本地 Web GUI。设计与计划文档在 `docs/superpowers/`。

## 环境(与常规项目不同,先读这段)

- **必须用 `.venv`**(uv 管理的 Python 3.13),系统 python 是 3.14 装不上 pin 住的依赖(scipy/manimpango 无 cp314 wheel)
- `.venv/bin/python` 是指向 uv 托管解释器的**符号链接**——求 venv bin 路径时不要 `Path.resolve()`(会跳到别处),用 `os.path.abspath`
- 终端无代理变量但系统代理在 `127.0.0.1:7897`:git clone GitHub 前需 `export https_proxy=http://127.0.0.1:7897`;api.github.com 可直连
- TeX 是 BasicTeX:standalone/preview 装在 `~/texmf`(tlmgr usermode),dvisvgm 来自 brew——都不要动 sudo
- API key 在 `src/api_config.json`(claude 条目=DeepSeek,gemini 条目=智谱 glm-4v-flash);该文件已 `git update-index --skip-worktree` 防泄漏

## 常用命令

```bash
# GUI(推荐入口)
sh gui.sh                        # http://localhost:8777,自动开浏览器

# GUI 测试(必须用 venv python)
cd gui && ../.venv/bin/python -m pytest tests/ -v
../.venv/bin/python -m pytest tests/test_jobs.py -v          # 单文件

# 管线(CLI 路线,cwd=src,先 source ../.venv/bin/activate)
python gen_script.py "主题" --minutes 30 -o x.json            # 讲稿初稿(--from N 续写)
sh run_script.sh x.json PREFIX                                # 讲稿驱动生成视频
python postprocess_voice.py "CASES/PREFIX_CLAUDE/0-案例" --tts-cache ../tts_cache   # 配音+字幕
python agent.py --regen_section section_5 --case_dir "CASES/P/0-x" --no_feedback    # 单节重生成
```

## 架构

**管线(src/,上游+本地改造)**:数据流 `讲稿(narration_script.json,唯一权威)→ storyboard(分镜冻结)→ 每节独立动画代码 → 渲染 → 合并 → 配音字幕`。
- **三渲染引擎** `--engine manim|blender|remotion`(默认 manim):Blender 走 `src/blender_base.py` 骨架(8 语义原语,生成脚本内联骨架,`blender -b -P` 无头 EEVEE);Remotion 走 `src/remotion/` npm 工程(骨架 `src/skeleton.tsx` 被** import 而非内联**,生成 entry 含 registerRoot,`node node_modules/.bin/remotion render` 逐帧确定性渲染,cwd=src/remotion,输出直写 case 绝对路径;基准 token -30%/墙钟最快)。**引擎无关性坑**(接入新引擎必查):`replace_base_class` 仅 manim 可执行;`scope_refine.py` 修复器 persona/validate 按 engine 分支(remotion 跳过 python ast/dry-run);debug 循环 `code_file` 是 Path(用 `.stem`,别 `.replace`)。渲染前必删旧 mp4。三引擎基准见 docs/superpowers/engine-benchmark-2026-11-08.md
- **纯净模式**(默认开,`--lecture_panel` 关闭):视频不渲染左侧讲义栏,动画区居中。实现按引擎分叉——Manim/Blender 在 codegen 期把开关**烤进内联骨架源码**(`manim_base_source`/`blender_base_source` 单行重写 `CLEAN_MODE`/`PANEL_ON`);Remotion 共享骨架走渲染期 `--props={"clean":...}` + `getInputProps()`。Blender 纯净模式另有**自适应取景**:`_fit_pts` 登记全部原语放置点(含 animate_move 目标位),`finish()` 前按包围盒居中相机并适配 ortho_scale——LLM 用格区间不可控(实测 0-2/0-3/0-6 随机),固定网格原点无法保证居中。讲稿行结构/highlight_line 契约/语义 Critic/字幕全部不变(纯净下 highlight_line 自动 no-op)
- **音画同步时间轴**:三引擎统一 `section_timing()`(TTS 预合成实测时长→逐行帧预算,讲稿行数与 storyboard 不一致回退固定 150 帧)注入各 codegen prompt;case 落盘 `timeline.json`(逐 scene 逐行帧窗,构建/校验/合并纯函数在 `src/timeline.py`,管线不依赖 pydantic);渲染成功后 `check_section_timing()` 做**确定性**检查(时长偏差 >max(2s,15%) 或采样行冻结帧),失败该节重生成一次,再失败接受并记入 `alignment.json` 的 `timing` 键。镜头原语:Manim `camera_focus/camera_reset`(MovingCameraScene)、Blender `ctx.camera_move`(用后 autofit 失效)、Remotion `<Cam>` 变换组
- **人工审核工作台**(需求_1):时间四层分离(`audio_actual`/`words`/`manual` + 独立 `timeline_overrides.json`,merge_scene 替换时保留音频三键);词级时间戳=edge-tts `boundary="WordBoundary"`(**7.3.1 默认 SentenceBoundary 必显式**),TTS 预合成(`narration_line_seconds`→`tts_line_words`)一次合成连词表入共享缓存,静音裁剪偏移由 `compensate_words` 换算;**常量契约**=manim/blender codegen 强制代码顶部 `LINE_FRAMES/FRAME_END`(表达式推导,守卫拦截)→ `--retime_section --line_frames 30,40` 改常量直渲染**免 LLM 重渲**(E2E 断言 diff 仅常量行);regen 支持 `--instruction` 自然语言审核指令(`build_instruction_note` 前缀注入);GUI:作品库详情 `timeline-view` 组件(分镜审核表单 PUT storyboard / 多轨时间轴 波形+字幕+事件 / override 保存+快速重渲+逐句播放),`server.py` append src 路径复用 timeline 纯函数。遗留:浏览器 DOM 层仅 node --check+API 冒烟,未真浏览器验证;冻结检测小变化假阳性 minor 沿用
- **Critic 双轮**:`feedback_rounds=2` 时轮 1=语义一致性(`_semantic_feedback`:讲稿行 × 该行时间窗抽帧,VLM **结构化比对**(先列画面元素清单 visual 再 match/missing),不匹配的重写建议携带讲稿行+动画描述原文)、轮 2=排版;`request_vlm_images` 受 glm-4v-flash 5 图上限(超 5 行采样对齐);结构化输出偶发 1024 截断→解析失败即保守跳过
- **人工审核闸门**:作品库分节「🔍 逐行审核」= 每行讲稿 × 该行中点帧(`GET /api/cases/review`,帧落盘 case/review/),人看后一键「重生成」;讲稿生成的 BATCH_PROMPT 强制每行=可画出视觉事件(主体+动作)
- **语义闭环加深 + 对齐分**:`--max_semantic_rewrites`(默认2)= 检查→重写→复检循环,预算尽保留原版;每次判定落盘 `case/alignment.json`(checked/matched/score/rewrites/rows,空结果不落盘防虚假满分),GUI 作品库卡片显示对齐分徽章(≥95绿/85-95黄/<85红+建议审核)。注意:glm-4v-flash 误判会驱动无效重写(实测 missing 复述讲稿原文),闭环威力需升级 glm-4.5v 后才兑现
- `agent.py`:`TeachingVideoAgent`;`--API claude` 路由到 DeepSeek;`--script_file` 脚本模式(绕过所有缓存、自动清旧 section 代码);`_generate_script_storyboard` 每 4 节一次 LLM 调用绕开 8K 输出上限;`regen_section()` 单节重生成(读冻结 storyboard,删除该节代码+媒体后走 generate_section_code/render_section 自愈循环)
- `gpt_request.py`:所有供应商走 OpenAI 兼容客户端(硬编码模型名已改 deepseek-chat);两处 max_tokens 钳制(DeepSeek 8192,glm-4v-flash 1024);VLM 视频输入改为抽帧多图(每请求 ≤5 图)
- `gen_script.py`:两阶段(全局标题规划 → 每 4 节一批口播),批次重试 + 逐批落盘
- `postprocess_voice.py`:edge-tts 逐行合成 → **静音裁剪后实测时长**拼时间轴(字幕语音同步 <0.1s)→ tpad 定格/apad 对齐 → SRT → ffmpeg 烧录;`--tts-cache` 与 GUI 共享行级缓存(键 `sha256(text+voice)[:16]`,两侧算法必须逐字节一致)
- `prompts/base_class.py`:TeachingScene 基类强制 `font="PingFang SC"`(左侧讲义栏中文渲染)

**GUI(gui/)**:FastAPI 后端以**子进程**调用上述脚本(禁止复制管线逻辑);`jobs.py` JobManager(互斥 pipeline/postprocess、`start_new_session`+killpg 取消、环形日志缓冲 2000、SSE、`gui_state.json` 重启恢复、子进程 env 前置 venv bin);`progress.py` 把日志行解析为事件(正则来自真实运行输出,改日志格式要同步改这里);`routers/` 四组端点;静态前端 Vue3+SortableJS **本地 vendor 无构建链**。路径护栏一律 `Path.is_relative_to(cases_root)`。

## 关键坑(都已踩过)

- 管线会**复用**旧 outline/storyboard/section 代码:改讲稿或改 prompt 后,换 `--folder_prefix` 才会全新生成(脚本模式自动绕过,可不换)
- glm-4v-flash(免费)限制:单请求最多 5 张图、max_tokens ≤1024、不支持 video_url;账户无付费余额时 glm-4.5v/4.6 报 429
- DeepSeek 上游 500 频发:openai 客户端重试 → gpt_request 重试 → 批次重试,三层都不要删
- 文件名:SRT/成片文件名不能带半角冒号(ffmpeg subtitles 滤镜分隔符);`utils.topic_to_safe_name` 白名单含 CJK
- macOS multiprocessing 是 **spawn**:子进程不执行 `__main__` 块,不能依赖其全局变量(上游 `api` NameError bug 即源于此,已修)
- 测试 TestClient 会在客户端归一化 `../`——路径护栏的越界测试要直接调用护栏函数
- **GUI 改任何带 `?v=` 的静态资源(app.js/组件 js)必须同步 bump `index.html` 的版本号**,否则浏览器拿缓存旧 JS(index.html 本身已 no-cache,但资源 URL 不变就命中缓存;已三次踩);hash 路由带查询串(`#/manual?case=…`)时 view 解析要 `split("?")[0]`
- 后处理直跑时若不激活 venv,PATH 里没有 manim:以 venv python 直启 agent.py 的入口已自动补 PATH,别用 resolve()
- **Blender 5.x 三坑**(改 blender_base.py 前必读,注释里也有):`image_settings.media_type='VIDEO'` 必须先于 `file_format='FFMPEG'`;引擎标识 `BLENDER_EEVEE`(无 _NEXT);FONT 文本默认朝 +Z,正面相机必须 `rotation_euler.x=π/2`

## Git 约定

- 基线是浅克隆(`--depth 1`)上游 main;`feat/chinese-voice-subtitle` 含全部本地工作(未合并,用户保留现状);要补全历史先 `git fetch --unshallow`(走代理)
- `.gitignore` 覆盖 `src/CASES/`(生成产物,500M+)、`.superpowers/`、`.claude/`、`src/tts_cache/`、`src/gui_state.json`
- 三个上游 bug 已本地修复未回馈:run_agent_single.sh 引号拼参、spawn 模式 `api` 未定义、prompts/json_files/assets 需软链到 src/(README 结构与实际不符)
