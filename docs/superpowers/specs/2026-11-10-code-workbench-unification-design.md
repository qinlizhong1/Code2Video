# 代码工作台统一视图(作品溯源打通)— 设计

日期:2026-11-10
分支:`feat/code-only-and-blank-script`(第三块拼图)

## 意图与动机

用户要求:**作品库的每一个视频,其产生时的讲稿与代码都必须可追溯**——讲稿工作台能看到各作品
的讲稿快照,代码工作台能看到各作品的代码;「手工工作台」更名为「代码工作台」。

现状:case 目录本就是完整档案袋(narration_script.json + section_N.py + 视频),缺的是视图打通:
两个工作台各只看自己的一小块。已选定**路线 A(case 为唯一事实源,反向视图打通)**,四项决策:

1. 生成 case 的代码**可编辑**(微调后 code_only 增量重渲;regen 覆盖手改属预期)
2. case 内讲稿快照**只读** + 一键「存为讲稿库母本」(改稿走 母本→重新绑定→重新配音 正路)
3. 无绑定讲稿的 case **允许**(无声片是合法中间产物;成片必有讲稿由 postprocess 天然保证)
4. **HAND 前缀保留**,语义弱化为"代码工作台新建 case 的默认落点";生成 case 原地纳入,零迁移

## 需求

### Part 1: manual 路由升级为全 case 视图(改名后端先行)

- case 标识从 `HAND/<名字>` 泛化为 `{prefix}/{name}`(两者均过 NAME_RE 防注入);
  枚举 `CASES/*/*/`,仅认"case 文件"(含 section_*.py/.tsx、storyboard.json、
  narration_script.json、outline.json 之一)的目录——顺手消灭 `voice_work/__pycache__/media`
  类假 case。
- `GET /api/manual/cases` → `[{prefix, name, engine, sections, bound_topic, silent, voiced, structural}]`,
  `structural = (prefix=="HAND")`(仅 HAND 允许结构性操作)。
- `GET /api/manual/cases/{prefix}/{name}` → 详情(节含代码)。
- `PUT .../sections/{sid}` → **任意 case 可改**(决策 1)。
- `POST sections` / `DELETE sections` / `POST bind` → 非 HAND 返回 403(生成 case 的
  节结构/讲稿绑定由管线管理;手改结构会破坏其 storyboard/讲稿对齐)。
- `GET /api/manual/narrations` → 各 case 讲稿快照索引
  `[{prefix, name, topic, sections, lines, voiced}]`(无快照的 case 不列)。
- `GET /api/manual/cases/{prefix}/{name}/narration` → 快照原文(404 无)。
- 旧单段路由(`/api/manual/cases/{name}` 等)删除,前端同步升级(GUI 本地无外部消费方)。

### Part 2: 作品库假 case 过滤

`gui/cases.py list_cases`:二层枚举时跳过不含 case 文件(storyboard/narration/outline 之一)
的目录——`HAND-DEMO/voice_work` 等假条目消失。既有字段与行为其余不变。

### Part 3: 前端

- **manual-page → 代码工作台**:nav 标签改名(🔧 保留);case 列表加 prefix 徽章列;
  打开/保存/渲染/配音走 `{prefix}/{name}`;「加节/删节/绑定」仅 `structural` 时显示;
  支持 `#/manual?case=<prefix>/<name>` URL 直开(供作品库跳转)。渲染/配音对任意 case 可用。
- **script-editor 讲稿档案区**:左栏第三卡「作品讲稿快照」(数据 narrations 索引);
  点击在右栏**只读**展示(节+行,禁编辑),按钮「存为讲稿库母本」→ 输入名 → 既有
  `PUT /api/scripts/{name}` 落库并打开编辑(复用空白新建的占位校验规则)。
- **library-page**:case 详情加「在代码工作台打开」链接(跳 `#/manual?case=…`)。

## 非目标

- 不迁移/重命名任何既有 case 目录;不改 `--code_only`/管线/postprocess(零 src 改动)
- 快照不做在线编辑与回写(决策 2)
- 生成 case 的加节/删节/绑定(决策 4 语义:结构归管线)
- 不做版本历史/差异对比(将来 .bak 机制另议)

## 不变式

- 所有写操作护栏不弱化:prefix/name/sid 全 regex + `is_relative_to`
- 讲稿库(src/scripts)仍是唯一可编辑母本区;case 快照永远只读
- HAND 内全部既有行为不变(创建/绑定/模板/删节)

## 验收

- API:全 case 列表含生成 case 且假目录不出现;PUT 生成 case 节成功;非 HAND 结构操作 403;
  narrations 索引与快照读取;list_cases 假 case 过滤
- 浏览器:代码工作台见 SMOKE 等生成 case(prefix 徽章、无结构按钮)→ 打开可编辑保存;
  讲稿工作台快照区可看 SMOKE 快照并「存为母本」;作品库详情跳转代码工作台正确落位;
  作品库假 case 消失;HAND case 全功能如常
- 回归:gui 全量 tests(已知 retime E2E 偶发按台账裁决)

## 留给实现者(我的判断)

- 快照只读视图的排版(节卡片列表,复用纵览模式样式)
- 「存为母本」默认名 = `快照_<topic 安全化>`(可改)
- 代码工作台 case 列表排序(mtime 降序,prefix 不分组)
