#!/usr/bin/env python3
"""Generate a human-editable narration script for a knowledge point.

Long scripts (30+ min) are generated in two phases to stay under per-call
output caps: (1) a global plan of section titles, (2) narration lines in
sequential batches of 4 sections, each batch seeded with the previous batch's
tail for continuity.

    python gen_script.py "线性代数" --minutes 30 -o la.json   # 30 分钟讲稿
    # 人工编辑后:
    sh run_script.sh la.json LA-v1
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gpt_request import request_claude_token
from utils import extract_json_from_markdown

BATCH = 4
SECONDS_PER_SECTION = 33

PLAN_PROMPT = """你是顶级理工科普讲解人。请为下面的知识点规划一部长教学视频的分节结构。

知识点: {topic}
目标观众: {audience}
总节数: 恰好 {n} 节

要求:
1. 整体结构递进:引子/直觉 → 核心概念分节展开 → 推导/性质 → 应用 → 总结。
2. 每节给一个 10 字以内的小标题(简体中文)。
3. 节与节之间内容不重复,前後呼应。

只输出 JSON 数组(共 {n} 个标题字符串),不要其他文字:
["标题1", "标题2", ...]"""

BATCH_PROMPT = """你是顶级理工科普讲解人,正在为教学视频撰写口播讲稿。

知识点: {topic}
目标观众: {audience}
全片共 {n_total} 节。现在写第 {i_from}-{i_to} 节,各节标题(必须沿用):
{titles}

前面内容的最后一句(供语气承接,不要重复其内容):
{prev_tail}

要求:
1. 逐节撰写口播句,每节 4-6 行。
2. 每行是一个完整口语句,15-40 字,语气自然,像老师讲课,相邻行语义承接。
3. 专业术语首次出现可保留英文并附中文。
4. **每行必须是一个可画出的视觉事件**:句中有明确的主体(箭头/方块/圆/数轴等)和动作(出现/移动/变大/相加等);禁止纯抽象陈述句(如「线性代数非常重要」),抽象概念要落成可视动作(如「矩阵把单位方格压成平行四边形」)。
5. 各行长度尽量均匀(都在 15-40 字),避免一行 8 字一行 40 字。
6. 全部简体中文。

只输出 JSON 数组(本批 {n_batch} 个 section),格式:
[{{"id": "section_{i_from}", "title": "<上面给定的标题>", "lines": ["口播句", ...]}}, ...]"""


def call_json(prompt: str, tries: int = 4, wait_s: float = 6.0):
    import time

    for t in range(1, tries + 1):
        try:
            completion, _ = request_claude_token(prompt, max_tokens=8000)
            content = completion.choices[0].message.content
            return json.loads(extract_json_from_markdown(content))
        except Exception as e:
            if t == tries:
                raise
            print(f"⚠️ 批次调用失败({type(e).__name__}),{wait_s}s 后重试 {t}/{tries - 1}...")
            time.sleep(wait_s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("knowledge_point")
    ap.add_argument("-o", "--output", type=Path, default=None)
    ap.add_argument("--sections", type=int, default=None, help="总节数(默认按 --minutes 换算,约 33s/节)")
    ap.add_argument("--minutes", type=float, default=None, help="目标成片时长(分钟),换算节数")
    ap.add_argument("--from", dest="from_section", type=int, default=None, help="续写:从第 N 节开始(-o 文件须已有前 N-1 节)")
    ap.add_argument("--audience", default="高中生及以上、具备基本函数与坐标系知识")
    args = ap.parse_args()

    if args.sections:
        n = args.sections
    elif args.minutes:
        n = max(1, round(args.minutes * 60 / SECONDS_PER_SECTION))
    else:
        n = 5

    out = args.output or Path(f"narration_script_{args.knowledge_point[:24].replace(' ', '_')}.json")
    out.parent.mkdir(parents=True, exist_ok=True)

    sections = []
    first = 0
    if args.from_section is not None:
        if not out.exists():
            raise SystemExit(f"续写失败: {out} 不存在")
        sections = json.loads(out.read_text(encoding="utf-8"))["sections"]
        if len(sections) < args.from_section - 1:
            raise SystemExit(f"续写失败: {out} 只有 {len(sections)} 节,无法从第 {args.from_section} 节继续")
        sections = sections[: args.from_section - 1]
        first = args.from_section - 1

    print(f"📝 规划 {n} 节结构(DeepSeek)...")
    titles = call_json(PLAN_PROMPT.format(topic=args.knowledge_point, audience=args.audience, n=n))
    if not isinstance(titles, list):
        raise SystemExit(f"标题规划返回异常: {str(titles)[:200]}")
    if len(titles) < n:
        titles = titles + [titles[-1]] * (n - len(titles))
    titles = titles[:n]

    for start in range(first, n, BATCH):
        i_from, i_to = start + 1, min(start + BATCH, n)
        chunk_titles = "\n".join(f"  第{i}节: {t}" for i, t in zip(range(i_from, i_to + 1), titles[start:start + BATCH]))
        prev_tail = sections[-1]["lines"][-1] if sections else "(这是开头,从引入开始)"
        print(f"📝 生成第 {i_from}-{i_to} 节口播...")
        batch = call_json(BATCH_PROMPT.format(
            topic=args.knowledge_point, audience=args.audience,
            n_total=n, i_from=i_from, i_to=i_to, titles=chunk_titles,
            prev_tail=prev_tail, n_batch=i_to - i_from + 1,
        ))
        for k, sec in enumerate(batch[:i_to - i_from + 1]):
            sec["id"] = f"section_{i_from + k}"
            sec["title"] = titles[start + k]
            sections.append(sec)
        out.write_text(json.dumps(
            {"topic": args.knowledge_point, "target_audience": args.audience, "sections": sections},
            ensure_ascii=False, indent=2), encoding="utf-8")

    script = {
        "topic": args.knowledge_point,
        "target_audience": args.audience,
        "sections": sections,
    }
    out.write_text(json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")

    n_lines = sum(len(s["lines"]) for s in sections)
    est_min = n_lines * 4 / 60
    print(f"✅ 讲稿: {out}({len(sections)} 节 / {n_lines} 行,预计口播约 {est_min:.0f} 分钟)")
    print("\n下一步:")
    print(f"  1. 编辑 {out}")
    print(f"  2. sh run_script.sh {out} PREFIX   # 每次改稿请换 PREFIX")


if __name__ == "__main__":
    main()
