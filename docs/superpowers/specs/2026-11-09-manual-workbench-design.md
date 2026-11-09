# 手工工作台(Manual Workbench)— 设计

日期:2026-11-09
分支:`feat/code-only-and-blank-script`(延续当前分支,同一主题的第二块拼图)

## 意图与动机

`--code_only` 已打通"手工代码 → 渲染 → 配音"的 CLI 链路,讲稿工作台已支持零 LLM 手工建稿,
但两者在 GUI 里断开:代码没有创建/编辑入口、code_only 没有任务类型、作品库认不出手工 case。
本设计补上「手工 case」的 GUI 通道,使 **写讲稿 → 贴代码 → 渲染 → 配音** 全程在浏览器完成。

## 已确认决策(与用户对齐)

1. **独立页面**「手工工作台」,镜像讲稿工作台布局(左:新建+case 库;右:case 详情)。
2. **目录约定 `CASES/HAND/<名字>/`**:恰好满足 `list_cases` 两层枚举(cases.py:41-42),
   手工 case **自动出现在作品库**(逐行审核/时间轴直接可用),`list_cases` 零改动。
3. **绑定讲稿 = 拷贝进 case**:选中讲稿库的稿 → 写 `case/narration_script.json`(postprocess
   默认路径即命中,其 job 零改动)+ 用讲稿行生成 `storyboard.json`(激活 code_only 的
   LINE_FRAMES→timeline 入册与审核工作台逐句播放)。「重新绑定」按钮刷新拷贝。
4. **删节不重排 id**:删代码文件 + storyboard 同步移除该节;空洞由数字序天然容忍。

## 页面形态

```
左栏                          右栏(case 详情)
┌ 新建 case ┐                名字 · 引擎徽章 · [渲染/配音 按钮 + 产物链接]
│ 名字+引擎单选 │                绑定讲稿: [下拉 ▾][重新绑定]  当前:xxx.json
└──────────┘                节列表: 每节一张卡(textarea 代码框 + 契约软提示 + [保存本节])
┌ 手工 case 库 ┐               [+ 加一节](按引擎给模板 stub)
│ CASES/HAND/* │              [🎬 code_only 渲染] □强制全渲  [🎙 配音+字幕]
└──────────┘
```

## 实现拆解

### Part 1: 后端 `gui/routers/manual.py`(新建)

REST 前缀 `/api/manual`,全部落盘 `CASES/HAND/`,路径护栏 `is_relative_to`(照 cases.py 模式):

- `GET /api/manual/cases` — 列 `CASES/HAND/*`(名字/引擎/节数/绑定讲稿/产物状态:无声片、成片)
- `POST /api/manual/cases` `{name, engine}` — 建目录 + 写 `outline.json {"topic": name, "engine": engine}`(引擎存这里;code_only 已有的 outline 保留逻辑不覆盖它);名字校验复用 scripts_store 的 NAME_RE 风格(禁路径分隔符)
- `GET /api/manual/cases/{name}` — 详情:节列表(读 `section_*.py/.tsx` 文件内容)、绑定状态、产物路径(存在才返回)
- `PUT /api/manual/cases/{name}/sections/{sid}` `{code}` — 写代码文件(扩展名按引擎:remotion=.tsx 其余=.py);**契约 lint 返回软提示**(类名是否 `Section<N>Scene`、是否含 `LINE_FRAMES`),不硬拒
- `POST /api/manual/cases/{name}/sections` — 加节:id = max(现有数字)+1,按引擎写模板 stub(manim/blender/remotion 各一份,含 LINE_FRAMES 注释与 Scene 类名,可直接渲染)
- `DELETE /api/manual/cases/{name}/sections/{sid}` — 删代码文件 + storyboard 有则移除该节(决策 4)
- `POST /api/manual/cases/{name}/bind` `{script_name}` — 读讲稿库 JSON → 写 `narration_script.json` + 生成 `storyboard.json`(sections: id=section_N/title/lecture_lines=lines/animations=[],讲稿行数与现有节数不匹配时 422 提示对齐建议)

### Part 2: `gui/routers/jobs.py` 加 code_only 任务类型

`POST /api/jobs/code_only` `{case_dir, force?}` → `agent.py --code_only --case_dir <CASES/HAND/…> --engine <从 outline.json 读> [--force_code_render]`,mutex="pipeline"(与渲染类互斥);`--lecture_panel` 不透传(手工代码纯净模式由代码自己决定,骨架在代码里)。引擎从 case 的 outline.json 读,页面不用重复传。

### Part 3: 前端 `gui/static/components/manual-page.js`(新建)+ `app.js` 注册

- view "manual",导航「🔧 手工工作台」
- 左栏:新建表单(名字/引擎单选 manim 默认)+ case 列表(mtime 排序,显示引擎徽章/节数/已绑定讲稿)
- 右栏详情:绑定讲稿下拉(数据源 `GET /api/scripts`)+ 重新绑定;节卡片列表(textarea 等宽字体 + lint 提示行 + 保存本节);加节/删节(删节 confirm)
- 操作区:code_only 渲染按钮(轮询 job,完成后刷新产物链接)+ 强制全渲勾选;配音+字幕按钮(既有 `POST /api/jobs/postprocess`,case_dir=`HAND/<名字>`);产物链接(无声片/成片经既有 `/api/cases-media/` 播放)
- 遵守本地 vendor 无构建链:纯 Vue3 组件,无新依赖

## 非目标

- **已知边界,接受**:删节后 `timeline.json` 可能残留该节条目(merge_scene 只替换/追加不清除),影响仅为审核工作台多显示一节;重跑 code_only 不会清理。首版接受。
- 不做真代码编辑器(高亮/补全)——textarea + 契约软提示为止
- 不做浏览器内单节试渲预览
- 不做整 case 删除/重命名(需要时 Finder 处理)
- 不改 `list_cases`、不改 postprocess job、不改管线代码(agent.py 零改动)
- 讲稿与代码的行数/时长匹配不做自动校验(绑定时的对齐提示除外;行级校准仍靠 LINE_FRAMES + retime)

## 不变式

- 所有写操作限定 `CASES/HAND/` 之下(路径护栏)
- agent.py / postprocess_voice.py / 既有 routers 零改动(jobs.py 仅追加一个端点)
- 手工 case 与生成 case 在作品库平权展示(靠目录约定,不加特判)

## 验收

- API 测试(gui/tests/test_router_manual.py):建 case/列 case/写节(lint 提示)/加删节(storyboard 同步)/绑定(narration+storyboard 生成、行数不匹配 422)/code_only job 命令拼装
- 浏览器全流程:新建 case → 加节(模板)→ 编辑保存(lint 提示可见)→ 绑定讲稿 → 渲染 job 完成 → 无声片可播 → 配音 job 完成 → 成片可播;case 出现在作品库
- 回归:gui 全量 tests 通过

## 留给实现者(我的判断)

- 模板 stub 的具体内容(每种引擎 5-10 行,类名/LINE_FRAMES 占位与契约一致)
- lint 提示文案与展示样式(一行小字)
- 产物状态探测(silent/voiced 文件名模式照 postprocess 约定)
