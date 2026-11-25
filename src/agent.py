import re
import argparse
import json
import os
import tempfile
import time
import random
import shutil
import subprocess
from typing import List, Dict, Any, Optional, Tuple, Callable
from dataclasses import dataclass
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed, ThreadPoolExecutor

from gpt_request import *
from prompts import *
from prompts import get_prompt3_code_blender  # 未列入 prompts.__all__ 的显式导入
from gpt_request import request_vlm_images
from timeline import merge_scene, scene_entry, load_overrides, save_override
from storyboard_checks import animation_specificity_violations
from vision_plan import (build_plan_prompt, parse_plan_response, storyboard_landing_rate,
                         code_entity_coverage, compact_plan_for_prompt, semantic_sample_times)
from line_block_patch import semantic_rewrite_budget, route_repairs

BLENDER_BASE_SRC = (Path(__file__).resolve().parent / "blender_base.py").read_text(encoding="utf-8")
REMOTION_DIR = Path(__file__).resolve().parent / "remotion"
TTS_VOICE_DEFAULT = "zh-CN-XiaoxiaoNeural"
TTS_CACHE_DIR = Path(__file__).resolve().parent / "tts_cache"


def blender_base_source(clean: bool) -> str:
    """按纯净模式烤制 Blender 骨架源码(嵌入 prompt,LLM 逐字粘贴)。"""
    if not clean:
        return BLENDER_BASE_SRC.replace("PANEL_ON = False", "PANEL_ON = True", 1)
    return BLENDER_BASE_SRC


def manim_base_source(clean: bool) -> str:
    """按纯净模式烤制 Manim base_class(嵌入 prompt 并注入生成代码)。"""
    if not clean:
        return base_class.replace("CLEAN_MODE = True", "CLEAN_MODE = False", 1)
    return base_class


def narration_line_seconds(lines: list, voice: str = TTS_VOICE_DEFAULT) -> list:
    """TTS 预合成(共享缓存)测每行真实语音秒数,供三引擎帧预算;顺带缓存词级时间戳。"""
    from postprocess_voice import tts_line_words, trim_silence
    from pydub import AudioSegment

    TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    pre = TTS_CACHE_DIR / "_pre"
    pre.mkdir(exist_ok=True)
    secs = []
    for i, text in enumerate(lines):
        mp3 = pre / f"pre_{i}_{abs(hash((text, voice))) % 99991}.mp3"
        tts_line_words(text, voice, mp3, cache_dir=TTS_CACHE_DIR)
        seg = trim_silence(AudioSegment.from_file(str(mp3)))
        secs.append(len(seg) / 1000.0)
    return secs


def frame_budget(lines_secs: list, fps: int = 15, gap_s: float = 0.35, tail_s: float = 0.6):
    """口播时长 → 每行帧数与总帧数(替代固定 150 帧,消除定格尾巴与语义采样失真)。"""
    frames = [max(1, round((s + gap_s) * fps)) for s in lines_secs]
    return frames, sum(frames) + round(tail_s * fps)


def section_code_file(engine: str, output_dir, section_id: str) -> Path:
    """每节生成代码的持久化文件(case 目录内,便于调试循环读写)。"""
    ext = ".tsx" if engine == "remotion" else ".py"
    return Path(output_dir) / f"{section_id}{ext}"


def stage_remotion_entry(output_dir, section_id: str) -> Path:
    """把 case 内的 section_N.tsx 复制进 remotion 工程作为渲染入口(可解析 ./skeleton)。"""
    entry = REMOTION_DIR / "src" / f"Section_{section_id.split('_')[-1]}.tsx"
    entry.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(output_dir) / f"{section_id}.tsx", entry)
    return entry


def ffprobe_duration(path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def semantic_sample_indices(n_lines: int) -> list:
    """glm-4v-flash 单请求最多 5 图:>5 行时均匀采样 5 行的行号。"""
    if n_lines <= 5:
        return list(range(n_lines))
    return sorted({round(i * (n_lines - 1) / 4) for i in range(5)})


def semantic_line_times(line_frames, duration_s: float, n_lines: int, fps: int = 15) -> list:
    """语义轮抽帧时刻:有真实帧预算用各行窗中点(累计帧/fps),否则等分兜底。"""
    if line_frames and len(line_frames) == n_lines:
        times, acc = [], 0
        for f in line_frames:
            times.append((acc + f / 2) / fps)
            acc += f
        return times
    return [(i + 0.5) * duration_s / n_lines for i in range(n_lines)]


def extract_frames(video_path, times: list, work_dir=None) -> list:
    import cv2

    work_dir = Path(work_dir or tempfile.mkdtemp(prefix="sem_frames_"))
    work_dir.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 15
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    paths = []
    for k, t in enumerate(times):
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(int(t * fps), total - 1))
        ok, frame = cap.read()
        if not ok:
            continue
        p = work_dir / f"frame_{k}.png"
        cv2.imwrite(str(p), frame)
        paths.append(str(p))
    cap.release()
    return paths
from utils import *
from scope_refine import *
from external_assets import process_storyboard_with_assets


def build_instruction_note(instruction: str) -> str:
    """人工审核指令注入 codegen prompt(空指令零注入)。"""
    if not instruction:
        return ""
    return f"人工指令(用户审核反馈,优先级最高):{instruction}\n"


def code_has_line_frames_constant(code: str, line_frames: list) -> bool:
    """生成代码是否逐字含 LINE_FRAMES 常量(值与预算一致,容忍空格)。"""
    pat = r"LINE_FRAMES\s*=\s*\[" + r"\s*,\s*".join(str(int(f)) for f in line_frames) + r"\s*\]"
    return re.search(pat, code) is not None


def rewrite_line_frames_constant(code: str, new_frames: list) -> str:
    """retime 用:改写 LINE_FRAMES(及 FRAME_END / tsx durationInFrames),其余不动。"""
    if not re.search(r"LINE_FRAMES\s*=", code):
        raise ValueError("代码缺少 LINE_FRAMES 常量契约,请改用重生成")
    frame_end = sum(new_frames) + round(0.6 * 15)
    new_list = "[" + ", ".join(str(int(f)) for f in new_frames) + "]"
    code = re.sub(r"LINE_FRAMES\s*=\s*\[[^\]]*\]", f"LINE_FRAMES = {new_list}", code)
    code = re.sub(r"FRAME_END\s*=\s*\d+", f"FRAME_END = {frame_end}", code)
    code = re.sub(r"durationInFrames=\{\d+\}", f"durationInFrames={{{frame_end}}}", code)
    return code



def enforce_line_frames_contract(code: str, line_frames: list):
    """契约守卫三分支,返回 (code, action):
    None=逐字通过;'rewritten'=常量在但值不符/带行内注释,已整段改写为预算值
    (思考模型爱优化数字,零 LLM 成本兜底);'missing'=常量真缺,交上层作废重试。"""
    if code_has_line_frames_constant(code, line_frames):
        return code, None
    if re.search(r"LINE_FRAMES\s*=\s*\[", code):
        return rewrite_line_frames_constant(code, line_frames), "rewritten"
    return code, "missing"


def parse_line_frames_constant(code: str) -> list | None:
    """code_only 用:只读解析 LINE_FRAMES 字面量(非法/缺失返回 None)。"""
    m = re.search(r"LINE_FRAMES\s*=\s*\[([^\]]*)\]", code)
    if not m:
        return None
    try:
        frames = [int(x) for x in m.group(1).split(",") if x.strip()]
    except ValueError:
        return None
    return frames or None


def synthesize_storyboard_from_code(case_dir, engine: str) -> dict:
    """code_only 用:无 storyboard 时从 section 代码文件名合成最小 storyboard(数字序)。"""
    pattern = "section_*.tsx" if engine == "remotion" else "section_*.py"
    ids = sorted(
        (p.stem for p in Path(case_dir).glob(pattern)),
        key=lambda s: (0, int(m.group(1))) if (m := re.search(r"(\d+)$", s)) else (1, s),
    )
    return {"sections": [
        {"id": sid, "title": sid, "lecture_lines": [], "animations": []} for sid in ids
    ]}


def find_section_video(output_dir, section_id: str) -> Path | None:
    """定位该节已渲染视频(quality 优先级循环 + 旧版平铺布局兜底)。"""
    scene = f"{section_id.title().replace('_', '')}Scene.mp4"
    for quality in ("1080p15", "720p15", "1080p60", "720p30", "480p15"):
        p = Path(output_dir) / "media" / "videos" / section_id / quality / scene
        if p.exists():
            return p
    p = Path(output_dir) / "media" / "videos" / "480p15" / scene
    return p if p.exists() else None


def merge_silent(output_dir, ordered_videos: list, topic: str) -> Path:
    """code_only 用:按传入顺序 concat 出无声片(不复用 merge_videos 的字典序)。"""
    output_dir = Path(output_dir)
    list_file = output_dir / "video_list_code_only.txt"
    with open(list_file, "w", encoding="utf-8") as f:
        for p in ordered_videos:
            rel = str(p).replace(f"{output_dir}/", "").replace("'", "'\\''")
            f.write(f"file '{rel}'\n")
    out = output_dir / f"{topic_to_safe_name(topic)}_silent.mp4"
    result = subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", str(out)],
        capture_output=True, text=True)
    if result.returncode != 0 or not out.exists():
        raise RuntimeError(f"无声合并失败:\n{(result.stderr or result.stdout)[-600:]}")
    return out


_SENT_SPLIT = re.compile(r"(?<=[。！？!?;；])")


def auto_split_script(script: dict, max_line_chars: int = 80, lines_per_section: int = 6) -> dict:
    """整文式讲稿(一节一行的长文)自动切句重分节——管线的动画单位是"行",
    一行 738 字只会得到一张挂到底的静态图。已切好的讲稿原样返回(幂等)。"""
    sections = script.get("sections", [])
    long_lines = [ln for s in sections for ln in s.get("lines", []) if len(ln) > max_line_chars]
    if not long_lines:
        return script

    ordered = []
    for s in sections:
        for ln in s.get("lines", []):
            if len(ln) > max_line_chars:
                ordered.extend(p.strip() for p in _SENT_SPLIT.split(ln) if p.strip())
            else:
                ordered.append(ln)
    if not ordered:
        return script

    new_sections = [
        {"id": f"section_{i // lines_per_section + 1}", "title": f"第 {i // lines_per_section + 1} 节",
         "lines": ordered[i:i + lines_per_section]}
        for i in range(0, len(ordered), lines_per_section)
    ]
    out = dict(script)
    out["sections"] = new_sections
    print(f"✂️ 讲稿自动切分:{len(sections)} 节(最长行 {max(len(l) for l in long_lines)} 字)"
          f" → {len(new_sections)} 节 {len(ordered)} 行(每节 ≤{lines_per_section} 行)")
    return out



def parse_layout_feedback(content: str):
    """排版 Critic 反馈解析(宽容化):裸 JSON → 剥围栏/截 {...} → 英文关键词 →
    中文"问题/方案"回退。思考型模型爱加 ```json 围栏或中文叙述,严格 loads 会
    在此炸掉走进而假通过。返回 (has_issues, improvements)。"""
    has_issues, improvements = False, []
    candidates = [content]
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", content, re.DOTALL)
    if fence:
        candidates.insert(0, fence.group(1))
    brace = re.search(r"\{.*\}", content, re.DOTALL)
    if brace:
        candidates.insert(0, brace.group(0))
    for cand in candidates:
        try:
            data = json.loads(cand)
        except json.JSONDecodeError:
            continue
        lay = data.get("layout", {}) if isinstance(data, dict) else {}
        has_issues = bool(lay.get("has_issues", False))
        for it in lay.get("improvements", []) or []:
            if isinstance(it, dict):
                prob = str(it.get("problem", "")).strip()
                sol = str(it.get("solution", "")).strip()
                if prob or sol:
                    improvements.append(f"[LAYOUT] Problem: {prob}; Solution: {sol}")
        return has_issues, improvements

    for m in re.finditer(r"Problem:\s*(.*?);\s*Solution:\s*(.*?)(?=\n|$)", content, flags=re.IGNORECASE | re.DOTALL):
        improvements.append(f"[LAYOUT] Problem: {m.group(1).strip()}; Solution: {m.group(2).strip()}")
    if not improvements:
        for m in re.finditer(r"问题[:：]\s*(.*?)[;；]\s*(?:解决方案|建议|解决办法)[:：]\s*(.*?)(?=\n|$)", content):
            improvements.append(f"[LAYOUT] Problem: {m.group(1).strip()}; Solution: {m.group(2).strip()}")
    if not improvements:
        for sol in re.findall(r"Solution\s*:\s*(.+)", content, flags=re.IGNORECASE):
            improvements.append(f"[LAYOUT] Problem: ; Solution: {sol.strip()}")
    return has_issues, improvements


def audit_section_code(engine: str, code: str, lecture_lines: list) -> list:
    """渲染前确定性审计:标记块完整性(仅 manim/blender)+ LINE_FRAMES 被使用(全引擎)。"""
    violations = []
    if engine in ("manim", "blender"):
        marked = {int(m.group(1)) for m in re.finditer(
            r"(?:#|//)\s*===\s*(?:Animation for\s*)?Lecture Line\s*(\d+)", code)}
        missing = [n for n in range(1, len(lecture_lines) + 1) if n not in marked]
        if missing:
            violations.append(f"代码缺少讲稿行标记块(漏画): 第 {missing} 行(共 {len(lecture_lines)} 行)")
    if code.count("LINE_FRAMES") <= 1:
        violations.append("LINE_FRAMES 仅声明未被引用(时长疑似写死字面量,需由常量表达式推导)")
    return violations


def check_section_timing(video_path, line_frames: list, fps: int = 15) -> dict:
    """确定性时间检查(不进 VLM):
    - 时长:ffprobe 实测 vs sum(line_frames)/fps,偏差 > max(2s, 15%) 判失败;
    - 冻结:采样行(semantic_sample_indices)在 160x90 灰度下均值绝对差 <1.5 判无差异——
      第 0 行比「本行行首帧 vs 本行 25% 处帧」,第 i>0 行比「上一行中点帧 vs 本行行首帧、
      本行 25% 处帧」,两采样点均无差异才判该行冻结。
    返回 {"ok", "budget_s", "actual_s", "frozen"}。"""
    import cv2

    frame_end = sum(line_frames)
    budget_s = frame_end / fps
    actual_s = ffprobe_duration(video_path)
    ok_duration = abs(actual_s - budget_s) <= max(2.0, 0.15 * budget_s)

    cap = cv2.VideoCapture(str(video_path))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1

    def grab(frame_idx):
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(int(frame_idx), total - 1))
        ok, frame = cap.read()
        if not ok:
            return None
        return cv2.cvtColor(cv2.resize(frame, (160, 90)), cv2.COLOR_BGR2GRAY).astype(float)

    def diff(a, b):
        return float("inf") if a is None or b is None else float(abs(a - b).mean())

    starts = []
    acc = 0
    for f in line_frames:
        starts.append(acc)
        acc += f

    frozen = []
    for i in range(len(line_frames)):   # 全行覆盖;窗首 vs 窗尾:窗内任何视觉变化都能抓到,
        s = starts[i] * 1.0             # 旧"窗首+25%"采样会把后半窗动画误报为冻结
        e = (starts[i] + line_frames[i]) * 1.0
        frozen.append(i) if diff(grab(s), grab(e)) < 1.5 else None
    cap.release()
    return {"ok": ok_duration and not frozen, "budget_s": round(budget_s, 2),
            "actual_s": round(actual_s, 2), "frozen": frozen}


@dataclass
class Section:
    id: str
    title: str
    lecture_lines: List[str]
    animations: List[str]


@dataclass
class TeachingOutline:
    topic: str
    target_audience: str
    sections: List[Dict[str, Any]]


@dataclass
class VideoFeedback:
    section_id: str
    video_path: str
    has_issues: bool
    suggested_improvements: List[str]
    raw_response: Optional[str] = None


RENDER_RESOLUTIONS = {"480p": (854, 480), "720p": (1280, 720), "1080p": (1920, 1080)}
REMOTION_SCALES = {"480p": 1.0, "720p": 1.5, "1080p": 2.25}


def _rewrite_blender_resolution(code_file: Path, w: int, h: int):
    """把内联骨架的 RES_X,RES_Y 常量行改成目标分辨率(幂等;分辨率即渲染清晰度)。"""
    txt = code_file.read_text(encoding="utf-8")
    new = re.sub(r"^RES_X, RES_Y = \d+, \d+$", f"RES_X, RES_Y = {w}, {h}", txt, flags=re.MULTILINE)
    if new != txt:
        code_file.write_text(new, encoding="utf-8")


def render_section_cmd(engine: str, code_file: str, scene_name: str, output_dir=None, entry=None,
                       clean: bool = True, resolution: str = "480p"):
    """Returns (cmd, cwd): manim/blender run in the case dir; remotion runs in its npm project.
    resolution: 480p/720p/1080p,一律 15fps(LINE_FRAMES 契约不随清晰度变);
    blender 通过重写 RES_X/RES_Y 常量注入,remotion 用 --scale 放大渲染。"""
    w, h = RENDER_RESOLUTIONS.get(resolution, RENDER_RESOLUTIONS["480p"])
    if engine == "remotion":
        out_abs = Path(output_dir) / "media" / "videos" / Path(code_file).stem / f"{h}p15" / f"{scene_name}.mp4"
        cmd = ["node", "node_modules/.bin/remotion", "render", str(entry), scene_name,
               str(out_abs), "--codec=h264", "--log=error",
               "--props", json.dumps({"clean": bool(clean)})]
        if REMOTION_SCALES.get(resolution, 1.0) != 1.0:
            cmd += ["--scale", str(REMOTION_SCALES[resolution])]
        return cmd, REMOTION_DIR
    if engine == "blender":
        if (w, h) != (854, 480):
            _rewrite_blender_resolution(Path(output_dir) / code_file, w, h)
        return ["blender", "-b", "-P", code_file], output_dir
    if resolution == "480p":
        return ["manim", "-ql", str(code_file), scene_name], output_dir
    return ["manim", "-r", f"{w},{h}", "--fps", "15", str(code_file), scene_name], output_dir


def check_engine(engine: str):
    if engine == "blender" and not shutil.which("blender"):
        print("错误: 未找到 blender 命令。请先安装: brew install --cask blender")
        raise SystemExit(2)
    if engine == "remotion":
        if not shutil.which("node"):
            print("错误: 未找到 node 命令。请先安装 Node.js")
            raise SystemExit(2)
        if not (REMOTION_DIR / "node_modules" / ".bin" / "remotion").exists():
            print(f"错误: remotion 依赖未安装。请执行: cd {REMOTION_DIR} && npm install")
            raise SystemExit(2)


def validate_code_only_args(args) -> None:
    """--code_only 守卫:与其余生成模式互斥(script_file 会删手工代码),且必须给 case_dir。"""
    if not getattr(args, "code_only", False):
        return
    clash = [flag for flag, val in (("--script_file", args.script_file),
                                    ("--regen_section", args.regen_section),
                                    ("--retime_section", args.retime_section),
                                    ("--patch_line", args.patch_line)) if val]
    if clash:
        raise SystemExit(f"❌ --code_only 与 {' '.join(clash)} 互斥(脚本模式会删手工 section 代码)")
    if not args.case_dir:
        raise SystemExit("❌ --code_only 需要 --case_dir(内含手工 section 代码)")


def clear_stale_output(output_dir, section_id: str, scene_name: str) -> list:
    """渲染前删除旧产物,防止失败渲染被旧 mp4 冒充(blender 脚本异常时退出码可能为 0)。"""
    removed = []
    candidates = [
        Path(output_dir) / "media" / "videos" / section_id / q / f"{scene_name}.mp4"
        for q in ("480p15", "720p15", "1080p15", "720p30", "1080p60")
    ]
    candidates.append(Path(output_dir) / "media" / "videos" / "480p15" / f"{scene_name}.mp4")
    for p in candidates:
        if p.exists():
            p.unlink()
            removed.append(p)
    return removed


@dataclass
class RunConfig:
    use_feedback: bool = True
    use_assets: bool = True
    tts_voice: str = TTS_VOICE_DEFAULT
    api: Callable = None
    feedback_rounds: int = 2
    iconfinder_api_key: str = ""
    script_file: str = ""
    max_code_token_length: int = 168000  # v4-pro 思考与正文共用配额;实测单节~29k,大余量防截断(API 上限 393k)
    max_fix_bug_tries: int = 10
    max_regenerate_tries: int = 10
    max_feedback_gen_code_tries: int = 3
    max_mllm_fix_bugs_tries: int = 3
    engine: str = "manim"
    resolution: str = "480p"
    max_semantic_rewrites: int = 2
    clean_mode: bool = True
    regen_instruction: str = ""
    effort_storyboard: str = None   # 分级思考档:None=沿用全局默认(行为不变)
    effort_codegen: str = None


class TeachingVideoAgent:
    def __init__(
        self,
        idx,
        knowledge_point,
        folder="CASES",
        cfg: Optional[RunConfig] = None,
    ):
        """1. Global parameter"""
        self.learning_topic = knowledge_point
        self.idx = idx
        self.cfg = cfg

        self.use_feedback = cfg.use_feedback
        self.use_assets = cfg.use_assets
        self.API = cfg.api
        self.feedback_rounds = cfg.feedback_rounds
        self.iconfinder_api_key = cfg.iconfinder_api_key
        self.max_code_token_length = cfg.max_code_token_length
        self.max_fix_bug_tries = cfg.max_fix_bug_tries
        self.max_regenerate_tries = cfg.max_regenerate_tries
        self.max_feedback_gen_code_tries = cfg.max_feedback_gen_code_tries
        self.max_mllm_fix_bugs_tries = cfg.max_mllm_fix_bugs_tries
        self.max_semantic_rewrites = getattr(cfg, "max_semantic_rewrites", 2)
        self.clean_mode = getattr(cfg, "clean_mode", True)

        """2. Path for output"""
        self.folder = folder
        self.output_dir = get_output_dir(idx=idx, knowledge_point=self.learning_topic, base_dir=folder)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.assets_dir = Path(*self.output_dir.parts[: self.output_dir.parts.index("CASES")]) / "assets" / "icon"
        self.assets_dir.mkdir(exist_ok=True)

        """3. ScopeRefine & Anchor Visual"""
        self.scope_refine_fixer = ScopeRefineFixer(self.API, self.max_code_token_length,
                                                   engine=getattr(cfg, "engine", "manim"))
        self.extractor = GridPositionExtractor()

        """4. External Database"""
        knowledge_ref_mapping_path = (
            Path(*self.output_dir.parts[: self.output_dir.parts.index("CASES")]) / "json_files" / "long_video_ref_mapping.json"
        )
        with open(knowledge_ref_mapping_path) as f:
            self.KNOWLEDGE2PATH = json.load(f)
        self.knowledge_ref_img_folder = (
            Path(*self.output_dir.parts[: self.output_dir.parts.index("CASES")]) / "assets" / "reference"
        )
        self.GRID_IMG_PATH = self.knowledge_ref_img_folder / "GRID.png"

        """5. Data structure"""
        self.outline = None
        self.narration_script = None
        self.enhanced_storyboard = None
        self.section_timelines = {}
        self._timing_retried = set()
        self.sections = []
        self.section_codes = {}
        self.section_videos = {}
        self.video_feedbacks = {}

        """6. For Efficiency"""
        self.token_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    def _request_api_and_track_tokens(self, prompt, max_tokens=10000, effort=None):
        """packages API requests and automatically accumulates token usage"""
        response, usage = self.API(prompt, max_tokens=max_tokens, reasoning_effort=effort)
        if usage:
            self.token_usage["prompt_tokens"] += usage.get("prompt_tokens", 0)
            self.token_usage["completion_tokens"] += usage.get("completion_tokens", 0)
            self.token_usage["total_tokens"] += usage.get("total_tokens", 0)
        return response

    def _request_video_api_and_track_tokens(self, prompt, video_path):
        """Wraps video API requests and accumulates token usage automatically"""
        response, usage = request_gemini_video_img(prompt=prompt, video_path=video_path, image_path=self.GRID_IMG_PATH)

        if usage:
            self.token_usage["prompt_tokens"] += usage.get("prompt_tokens", 0)
            self.token_usage["completion_tokens"] += usage.get("completion_tokens", 0)
            self.token_usage["total_tokens"] += usage.get("total_tokens", 0)
        return response

    def get_serializable_state(self):
        """返回可以序列化保存的Agent状态"""
        return {"idx": self.idx, "knowledge_point": self.learning_topic, "folder": self.folder, "cfg": self.cfg}

    def generate_outline(self) -> TeachingOutline:
        outline_file = self.output_dir / "outline.json"

        if self.cfg.script_file:
            with open(self.cfg.script_file, "r", encoding="utf-8") as f:
                script = json.load(f)
            script = auto_split_script(script)
            self.narration_script = script
            # 写切分后的版本(整文式讲稿切句后行结构即配音/字幕的逐行权威)
            (self.output_dir / "narration_script.json").write_text(
                json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")
            outline_data = {
                "topic": script.get("topic", self.learning_topic),
                "target_audience": script.get("target_audience", ""),
                "resolution": getattr(self.cfg, "resolution", "480p"),
                "sections": [
                    {"id": s["id"], "title": s["title"], "content": " ".join(s["lines"])}
                    for s in script["sections"]
                ],
            }
            with open(outline_file, "w", encoding="utf-8") as f:
                json.dump(outline_data, f, ensure_ascii=False, indent=2)
            self.outline = TeachingOutline(
                topic=outline_data["topic"],
                target_audience=outline_data["target_audience"],
                sections=outline_data["sections"],
            )
            print(f"== Outline built from narration script: {self.outline.topic}")
            return self.outline

        if outline_file.exists():
            print("📂 ...")
            with open(outline_file, "r", encoding="utf-8") as f:
                outline_data = json.load(f)
        else:
            """Step 1: Generate teaching outline from topic"""
            refer_img_path = (
                self.knowledge_ref_img_folder / img_name
                if (img_name := self.KNOWLEDGE2PATH.get(self.learning_topic)) is not None
                else None
            )
            prompt1 = get_prompt1_outline(knowledge_point=self.learning_topic, reference_image_path=refer_img_path)

            print(f"📝 Generating Outline...")

            for attempt in range(1, self.max_regenerate_tries + 1):
                api_func = self._request_api_and_track_tokens if refer_img_path else self._request_api_and_track_tokens
                response = api_func(prompt1, max_tokens=self.max_code_token_length)
                if response is None:
                    print(f"⚠️ Attempt {attempt} failed, retrying...")
                    if attempt == self.max_regenerate_tries:
                        raise ValueError("API requests failed multiple times")
                    continue
                try:
                    content = response.candidates[0].content.parts[0].text
                except Exception:
                    try:
                        content = response.choices[0].message.content
                    except Exception:
                        content = str(response)
                content = extract_json_from_markdown(content)
                try:
                    outline_data = json.loads(content)
                    with open(self.output_dir / "outline.json", "w", encoding="utf-8") as f:
                        json.dump(outline_data, f, ensure_ascii=False, indent=2)
                    break
                except json.JSONDecodeError:
                    print(f"⚠️ Outline format invalid on attempt {attempt}, retrying...")
                    if attempt == self.max_regenerate_tries:
                        raise ValueError("Outline format invalid multiple times, check prompt or API response")

        self.outline = TeachingOutline(
            topic=outline_data["topic"],
            target_audience=outline_data["target_audience"],
            sections=outline_data["sections"],
        )
        print(f"== Outline generated: {self.outline.topic}")
        return self.outline

    def generate_storyboard(self) -> List[Section]:
        """Step 2: Generate teaching storyboard from outline (optionally with asset enhancement)"""
        if not self.outline:
            raise ValueError("Outline not generated, please generate outline first")

        storyboard_file = self.output_dir / "storyboard.json"
        enhanced_storyboard_file = self.output_dir / "storyboard_with_assets.json"

        if enhanced_storyboard_file.exists() and not self.cfg.script_file:
            print("📂 Found enhanced storyboard, loading...")
            with open(enhanced_storyboard_file, "r", encoding="utf-8") as f:
                self.enhanced_storyboard = json.load(f)
        elif storyboard_file.exists() and not self.cfg.script_file:
            print("📂 Found storyboard, loading...")
            with open(storyboard_file, "r", encoding="utf-8") as f:
                storyboard_data = json.load(f)
            if self.use_assets:
                self.enhanced_storyboard = self._enhance_storyboard_with_assets(storyboard_data)
            else:
                self.enhanced_storyboard = storyboard_data
        else:
            print("🎬 Generating storyboard...")
            refer_img_path = (
                self.knowledge_ref_img_folder / img_name
                if (img_name := self.KNOWLEDGE2PATH.get(self.learning_topic)) is not None
                else None
            )

            if self.cfg.script_file:
                for stale in self.output_dir.glob("section_*.py"):
                    stale.unlink()
                    print(f"🗑️ Removed stale {stale.name} (script-driven run)")
                storyboard_data = self._generate_script_storyboard()
                with open(storyboard_file, "w", encoding="utf-8") as f:
                    json.dump(storyboard_data, f, ensure_ascii=False, indent=2)
                self.enhanced_storyboard = storyboard_data
            else:
                prompt2 = get_prompt2_storyboard(
                    outline=json.dumps(self.outline.__dict__, ensure_ascii=False, indent=2),
                    reference_image_path=refer_img_path,
                )

                for attempt in range(1, self.max_regenerate_tries + 1):
                    api_func = self._request_api_and_track_tokens
                    response = api_func(prompt2, max_tokens=self.max_code_token_length)
                    if response is None:
                        print(f"⚠️ Outline format invalid on attempt {attempt}, retrying...")
                        if attempt == self.max_regenerate_tries:
                            raise ValueError("API requests failed multiple times")
                        continue

                    try:
                        content = response.candidates[0].content.parts[0].text
                    except Exception:
                        try:
                            content = response.choices[0].message.content
                        except Exception:
                            content = str(response)

                    try:
                        json_str = extract_json_from_markdown(content)
                        storyboard_data = json.loads(json_str)

                        # Save original storyboard
                        with open(storyboard_file, "w", encoding="utf-8") as f:
                            json.dump(storyboard_data, f, ensure_ascii=False, indent=2)

                        # Enhance storyboard (add assets)
                        if self.use_assets:
                            self.enhanced_storyboard = self._enhance_storyboard_with_assets(storyboard_data)
                        else:
                            self.enhanced_storyboard = storyboard_data
                        break

                    except json.JSONDecodeError:
                        print(f"⚠️ Storyboard format invalid on attempt {attempt}, retrying...")
                        if attempt == self.max_regenerate_tries:
                            raise ValueError("Storyboard format invalid multiple times, check prompt or API response")

        # Parse into Section objects (using enhanced storyboard)
        self.sections = []
        for section_data in self.enhanced_storyboard["sections"]:
            section = Section(
                id=section_data["id"],
                title=section_data["title"],
                lecture_lines=section_data.get("lecture_lines", []),
                animations=section_data["animations"],
            )
            self.sections.append(section)

        print(f"== Storyboard processed, {len(self.sections)} sections generated")
        return self.sections

    def _generate_vision_plan(self, chunk: dict) -> dict | None:
        """B2-1 讲稿 → 视觉规划(逐行实体/关系/动作/shot_type/expected_visual/tech_facts)。

        任何失败返回 None,分镜/代码生成降级回无规划流程(主管线不阻塞)。
        """
        try:
            expected = {s["id"]: len(s.get("lines") or []) for s in chunk["sections"]}
            if not any(expected.values()):
                return None
            prompt = build_plan_prompt(json.dumps(chunk, ensure_ascii=False, indent=2))
            response = self._request_api_and_track_tokens(
                prompt, max_tokens=32000, effort=getattr(self.cfg, "effort_storyboard", None))
            if response is None:
                return None
            try:
                content = response.candidates[0].content.parts[0].text
            except Exception:
                try:
                    content = response.choices[0].message.content
                except Exception:
                    content = str(response)
            plans = parse_plan_response(content, expected)
            if plans:
                stat = ", ".join(f"{k}:{sum(1 for p in v if p)}/{len(v)}行" for k, v in plans.items())
                print(f"🧭 视觉规划生成: {stat}")
            else:
                print("⚠️ 视觉规划解析无效,本批降级为无规划分镜")
            return plans
        except Exception as e:
            print(f"⚠️ 视觉规划失败,降级无规划流程: {e}")
            return None

    def _generate_script_storyboard(self) -> dict:
        """Chunked storyboard generation: one LLM call per few sections to stay under the
        8k-token output cap, enabling arbitrarily long scripts (30+ min videos)."""
        script_sections = self.narration_script["sections"]
        script_by_id = {s["id"]: s for s in script_sections}
        chunk_size = 4
        all_sections = []
        for start in range(0, len(script_sections), chunk_size):
            chunk = {"sections": script_sections[start:start + chunk_size]}
            # B2-1 视觉规划先行:失败降级 None,分镜照旧(不阻塞主管线)
            chunk_plans = self._generate_vision_plan(chunk)
            if chunk_plans:
                if getattr(self, "vision_plans", None) is None:
                    self.vision_plans = {}
                self.vision_plans.update(chunk_plans)
                try:
                    merged = dict(getattr(self, "_vision_plan_file", None) or {})
                    for sid, row in chunk_plans.items():
                        merged[sid] = row
                    self._vision_plan_file = merged
                    (self.output_dir / "vision_plan.json").write_text(
                        json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
                except Exception as e:
                    print(f"⚠️ vision_plan.json 落盘失败(不影响流程): {e}")

            def sb_prompt(extra_note=""):
                base = get_prompt2_storyboard_from_script(json.dumps(chunk, ensure_ascii=False, indent=2))
                plan_note = compact_plan_for_prompt(chunk_plans or {}, chunk["sections"])
                if plan_note:
                    base += "\n\n## Visual Plan(逐行视觉规划;动画必须落实规划的实体/方向/动作,禁另起炉灶)\n" + plan_note
                return base + extra_note

            prompt2 = sb_prompt()
            got = None
            for attempt in range(1, self.max_regenerate_tries + 1):
                response = self._request_api_and_track_tokens(
                    prompt2, max_tokens=self.max_code_token_length,
                    effort=getattr(self.cfg, "effort_storyboard", None))
                if response is None:
                    print(f"⚠️ Storyboard chunk invalid on attempt {attempt}, retrying...")
                    continue
                try:
                    content = response.candidates[0].content.parts[0].text
                except Exception:
                    try:
                        content = response.choices[0].message.content
                    except Exception:
                        content = str(response)
                try:
                    got = json.loads(extract_json_from_markdown(content))["sections"]
                except (json.JSONDecodeError, KeyError):
                    print(f"⚠️ Storyboard chunk format invalid on attempt {attempt}, retrying...")
                    got = None
                    continue
                # B1-1 具体度守卫 + B2-1 规划落地率:不达标注入定向重试(仅违规才多花调用)
                spec_violations = [(sec.get("id"), animation_specificity_violations(sec.get("animations")))
                                   for sec in got if isinstance(sec, dict)]
                spec_violations = [(sid, v) for sid, v in spec_violations if v]
                land_notes = []
                if chunk_plans:
                    for sec in got:
                        if not isinstance(sec, dict) or sec.get("id") not in chunk_plans:
                            continue
                        rate = storyboard_landing_rate(sec.get("animations") or [], chunk_plans, sec["id"])
                        if rate < 0.7:
                            land_notes.append(f"- {sec['id']} 规划落地率 {rate:.0%}(<70%):动画描述未命中规划的实体/动作")
                if (spec_violations or land_notes) and attempt < self.max_regenerate_tries:
                    note = "\n".join(
                        f"- {sid} 第{v['idx'] + 1}条动画:{v['reason']}" for sid, vlist in spec_violations for v in vlist)
                    if land_notes:
                        note += ("\n" if note else "") + "\n".join(land_notes)
                    print(f"⚠️ Storyboard 具体度/落地率不合格,定向重试:\n{note}")
                    prompt2 = sb_prompt(
                        "\n\n上一版动画描述违规(禁裸展示,必须有具体动作动词与空间关系,且必须落实视觉规划的实体与动作),必须修正:\n" + note)
                    got = None
                    continue
                if land_notes:
                    print(f"🧭 规划落地率重试后仍低(分镜结果保留,覆盖率见后续 plan_coverage):\n" + "\n".join(land_notes))
                break
            if got is None:
                raise ValueError("Storyboard chunk failed multiple times, check prompt or API response")

            for sec in got:
                src = script_by_id.get(sec.get("id"))
                if src is None:
                    continue
                lines = src["lines"]
                bullets = sec.get("lecture_lines", [])
                if len(bullets) != len(lines):
                    print(f"⚠️ {sec['id']}: lecture_lines {len(bullets)} != script lines {len(lines)}, aligning from script")
                    bullets = [l[:16] for l in lines]
                sec["lecture_lines"] = bullets
                sec.setdefault("title", src["title"])
                all_sections.append(sec)
            print(f"== Storyboard chunk {start // chunk_size + 1} done: {len(all_sections)}/{len(script_sections)} sections")
        return {"sections": all_sections}

    def _enhance_storyboard_with_assets(self, storyboard_data: dict) -> dict:
        """Enhance storyboard: smart analysis and download assets"""
        print("🤖 Enhancing storyboard: smart analysis and download assets...")

        try:
            enhanced_storyboard = process_storyboard_with_assets(
                storyboard=storyboard_data,
                api_function=self.API,
                assets_dir=str(self.assets_dir),
                iconfinder_api_key=self.iconfinder_api_key,
            )
            enhanced_storyboard_file = self.output_dir / "storyboard_with_assets.json"
            with open(enhanced_storyboard_file, "w", encoding="utf-8") as f:
                json.dump(enhanced_storyboard, f, ensure_ascii=False, indent=2)
            print("✅ Storyboard enhanced with assets")
            return enhanced_storyboard

        except Exception as e:
            print(f"⚠️ Asset download failed, using original storyboard: {e}")
            return storyboard_data

    def generate_section_code(self, section: Section, attempt: int = 1, feedback_improvements=None) -> str:
        """Generate animation code for a single section (engine-aware)."""
        engine = getattr(self.cfg, "engine", "manim")
        clean = getattr(self.cfg, "clean_mode", True)
        code_file = section_code_file(engine, self.output_dir, section.id)

        if attempt == 1 and code_file.exists() and not feedback_improvements:
            print(f"📂 Found existing code for {section.id}, reading...")
            with open(code_file, "r", encoding="utf-8") as f:
                code = f.read()
                self.section_codes[section.id] = code
                return code
        # print(f"💻 Generating Manim code for {section.id} (attempt {attempt}/{self.max_regenerate_tries})...")
        regenerate_note = ""
        if attempt > 1:
            regenerate_note = get_regenerate_note(attempt, MAX_REGENERATE_TRIES=self.max_regenerate_tries)
        regenerate_note = build_instruction_note(getattr(self.cfg, "regen_instruction", "")) + regenerate_note

        # Add MLLM feedback and improvement suggestions
        if feedback_improvements:
            current_code = self.section_codes.get(section.id, "")
            # GridCodeModifier 只认排版型 Solution(line N + place_at_grid);
            # 语义类反馈([SEMANTIC])走它等于原样写回(空转),必须直接进 LLM 重写
            rule_based_ok = not any("[SEMANTIC]" in str(f) for f in feedback_improvements)
            if rule_based_ok:
                try:
                    modifier = GridCodeModifier(current_code)
                    modified_code = modifier.parse_feedback_and_modify(feedback_improvements)
                    # F1:解析不出任何 place_at_grid 方案(或行号越界被跳过)时返回原串且无异常,
                    # 直接 return 等于排版反馈静默空转——必须识别并降级 LLM 重写
                    if modified_code.strip() != current_code.strip():
                        with open(code_file, "w", encoding="utf-8") as f:
                            f.write(modified_code)

                        self.section_codes[section.id] = modified_code
                        return modified_code
                    print(f"⚠️ {section.id} GridCodeModifier 空转(无可应用的 place_at_grid 方案),反馈改走 LLM 重写")
                except Exception as e:
                    print(f"⚠️ GridCodeModifier failed, falling back to LLM rewrite: {e}")
            code_gen_prompt = get_feedback_improve_code(
                feedback=get_feedback_list_prefix(feedback_improvements), code=current_code, engine=engine
            )
            line_frames = None   # 反馈改写路径不做帧预算注入/守卫(重写沿用原常量)

        else:
            scene_name = f"{section.id.title().replace('_', '')}Scene"
            line_frames, frame_end = self.section_timing(section)
            if engine == "blender":
                out_rel = f"media/videos/{section.id}/480p15/{scene_name}.mp4"
                code_gen_prompt = get_prompt3_code_blender(
                    regenerate_note=regenerate_note, section=section,
                    base_src=blender_base_source(clean), out_path=out_rel,
                    line_frames=line_frames, frame_end=frame_end, clean_mode=clean,
                    narration_lines=self._section_narration_lines(section) or None,
                )
            elif engine == "remotion":
                code_gen_prompt = get_prompt3_code_remotion(
                    regenerate_note=regenerate_note, section=section, scene_id=scene_name,
                    line_frames=line_frames, frame_end=frame_end, clean_mode=clean,
                    narration_lines=self._section_narration_lines(section) or None,
                )
            else:
                code_gen_prompt = get_prompt3_code(
                    regenerate_note=regenerate_note, section=section,
                    base_class=manim_base_source(clean), clean_mode=clean,
                    line_frames=line_frames, frame_end=frame_end,
                    narration_lines=self._section_narration_lines(section) or None,
                )
            # manual 命中时 line_frames 不被 TTS 结果覆盖(override 为渲染权威)
            d = dict(self.section_timelines.get(section.id) or {})
            d.update({"lines": self._section_narration_lines(section) or list(section.lecture_lines),
                      "frame_end": frame_end, "fps": 15})
            d.setdefault("line_frames", line_frames)
            self.section_timelines[section.id] = d

        # B2-1 下游消费(codegen 侧):逐行视觉规划注入——方向/顺序/位置必须遵守,实体标签用规划原词
        plan_note = compact_plan_for_prompt(getattr(self, "vision_plans", None) or {}, [{"id": section.id}])
        if plan_note:
            code_gen_prompt += "\n## Visual Plan(逐行视觉规划,动画必须落实;实体/标签使用规划原词,方向顺序不可颠倒)\n" + plan_note

        response = self._request_api_and_track_tokens(
            code_gen_prompt, max_tokens=self.max_code_token_length,
            effort=getattr(self.cfg, "effort_codegen", None))
        if response is None:
            print(f"❌ Failed to generate code for {section.id} via API call.")
            return ""

        try:
            code = response.candidates[0].content.parts[0].text
        except Exception:
            try:
                code = response.choices[0].message.content
            except Exception:
                code = str(response)
        if "```tsx" in code:
            code = code.split("```tsx")[1].split("```")[0].strip()
        elif "```python" in code:
            code = code.split("```python")[1].split("```")[0].strip()
        elif "```" in code:
            code = code.split("```")[1].split("```")[0].strip()

        # 常量契约守卫:manim/blender 有帧预算时代码必须含 LINE_FRAMES 常量(供 retime)。
        # 值不符(思考模型改数字/加注释)自动改写为预算值,只有真缺失才作废重试
        if line_frames and engine in ("manim", "blender"):
            code, contract_action = enforce_line_frames_contract(code, line_frames)
            if contract_action == "rewritten":
                print(f"🔧 {section.id} LINE_FRAMES 与预算不符,已自动改写为预算值(零 LLM)")
            elif contract_action == "missing":
                print(f"⚠️ {section.id} 生成代码缺少 LINE_FRAMES 常量契约,本次作废等待重试")
                return ""

        audit = audit_section_code(engine, code, section.lecture_lines)
        if audit:
            print(f"⚠️ {section.id} 渲染前审计未过: {audit},本次作废等待重试")
            return ""

        # Replace base class(仅 manim:blender 内联骨架,remotion import 骨架)
        if engine == "manim":
            code = replace_base_class(code, manim_base_source(clean))

        with open(code_file, "w", encoding="utf-8") as f:
            f.write(code)

        self.section_codes[section.id] = code
        # B2-1 下游消费证明(代码侧):规划实体名在生成代码中的覆盖率,入 alignment.json
        try:
            vp = getattr(self, "vision_plans", None) or {}
            if vp.get(section.id):
                cov = code_entity_coverage(code, vp, section.id)
                self._merge_alignment(section_id, "plan_coverage", round(cov, 3))
                print(f"🧭 {section.id} 规划实体覆盖率 {cov:.0%}")
        except Exception as e:
            print(f"⚠️ {section.id} plan_coverage 统计失败: {e}")
        return code

    def debug_and_fix_code(self, section_id: str, max_fix_attempts: int = 3) -> bool:
        """Enhanced debug and fix code method"""
        if section_id not in self.section_codes:
            return False

        for fix_attempt in range(max_fix_attempts):
            print(f"🔧 {self.learning_topic} Debugging {section_id} (attempt {fix_attempt + 1}/{max_fix_attempts})")

            try:
                scene_name = f"{section_id.title().replace('_', '')}Scene"
                engine = getattr(self.cfg, "engine", "manim")
                code_file = section_code_file(engine, self.output_dir, section_id)
                clear_stale_output(self.output_dir, section_id, scene_name)
                entry = stage_remotion_entry(self.output_dir, section_id) if engine == "remotion" else None
                cmd, render_cwd = render_section_cmd(engine, code_file.name, scene_name,
                                                     output_dir=self.output_dir, entry=entry,
                                                     clean=getattr(self.cfg, "clean_mode", True),
                                                     resolution=getattr(self.cfg, "resolution", "480p"))

                result = subprocess.run(cmd, capture_output=True, text=True, cwd=render_cwd, timeout=600)

                if result.returncode == 0:
                    video_patterns = [
                        self.output_dir / "media" / "videos" / code_file.stem / "480p15" / f"{scene_name}.mp4",
                        self.output_dir / "media" / "videos" / "480p15" / f"{scene_name}.mp4",
                    ]

                    for video_path in video_patterns:
                        if video_path.exists():
                            self.section_videos[section_id] = str(video_path)
                            self._record_timeline(section_id, video_path)
                            print(f"✅ {self.learning_topic} {section_id} finished")
                            return True

                current_code = self.section_codes[section_id]
                fixed_code = self.scope_refine_fixer.fix_code_smart(section_id, current_code, result.stderr, self.output_dir)

                if fixed_code:
                    self.section_codes[section_id] = fixed_code
                    with open(self.output_dir / code_file, "w", encoding="utf-8") as f:
                        f.write(fixed_code)
                else:
                    break

            except subprocess.TimeoutExpired:
                print(f"❌ {self.learning_topic} {section_id} timed out")
                break
            except Exception as e:
                print(f"❌ {self.learning_topic} {section_id} failed with exception: {e}")
                break

        return False

    def get_mllm_feedback(self, section: Section, video_path: str, round_number: int = 1) -> VideoFeedback:
        print(f"🤖 {self.learning_topic} Using MLLM to analyze video ({round_number}/{self.feedback_rounds}): {section.id}")

        if round_number == 1:
            return self._semantic_feedback(section, video_path)

        current_code = self.section_codes[section.id]
        positions = self.extractor.extract_grid_positions(current_code)
        position_table = self.extractor.generate_position_table(positions)
        analysis_prompt = get_prompt4_layout_feedback(section=section, position_table=position_table)

        def _parse_layout(feedback_content):
            has_layout_issues, suggested_improvements = parse_layout_feedback(feedback_content)
            if not (has_layout_issues or suggested_improvements) and feedback_content.strip():
                print(f"ℹ️ {self.learning_topic} 排版反馈无可解析问题项(空响应或全通过)")
            return has_layout_issues, suggested_improvements

        try:
            response = request_gemini_video_img(prompt=analysis_prompt, video_path=video_path, image_path=self.GRID_IMG_PATH)
            feedback_content = extract_answer_from_response(response)
            has_layout_issues, suggested_improvements = _parse_layout(feedback_content)
            feedback = VideoFeedback(
                section_id=section.id,
                video_path=video_path,
                has_issues=has_layout_issues,
                suggested_improvements=suggested_improvements,
                raw_response=feedback_content,
            )
            self.video_feedbacks[f"{section.id}_round{round_number}"] = feedback
            return feedback

        except Exception as e:
            print(f"❌ {self.learning_topic} MLLM analysis failed: {str(e)}")
            return VideoFeedback(
                section_id=section.id,
                video_path=video_path,
                has_issues=False,
                suggested_improvements=[],
                raw_response=f"Error: {str(e)}",
            )

    def _run_feedback_loops(self, section: Section, section_id: str):
        """轮1:语义(按分预算+分型路由);轮2+:排版。

        §11.1/§11.2:高分直过;问题少且有行号定位→行块 patch(省一个量级);
        预算尽/修复失败→needs_review 转人工,不无限烧。
        """
        # —— 语义闭环:检查→(按分预算)分型修复→复检 ——
        max_rw = max(1, getattr(self, "max_semantic_rewrites", 2))
        engine = getattr(getattr(self, "cfg", None), "engine", "manim")
        rewrites = 0
        needs_review = False
        while True:
            current_video = self.section_videos.get(section_id)
            if not current_video:
                print(f"❌ {self.learning_topic} {section_id} no video available for MLLM feedback")
                return
            try:
                feedback = self.get_mllm_feedback(section, current_video, round_number=1)
                rows = getattr(self, "_last_sem_rows", None) or []
                score = (sum(1 for r in rows if r.get("match")) / len(rows)) if rows else None
                budget = semantic_rewrite_budget(score, max_rw)
                if not feedback.has_issues:
                    break
                if score is not None and score >= 0.95:
                    print(f"✅ {section_id} 对齐分 {score:.0%} ≥95%,高分直过")
                    break
                if rewrites >= budget:
                    print(f"⚠️ {section_id} 语义修复预算耗尽(分数 {score if score is None else f'{score:.0%}'},预算 {budget}),残留问题转人工")
                    needs_review = True
                    break
                rewrites += 1
                route = route_repairs(getattr(self, "_last_sem_issues", None) or [])
                if route["strategy"] == "patch" and engine == "manim":
                    print(f"🩹 {section_id} 分型路由:行块 patch 第 {route['lines']} 行(重写 {rewrites}/{budget})")
                    ok = True
                    for ln in route["lines"]:
                        issue = next((i for i in self._last_sem_issues if i.get("line") == ln), None)
                        before = self.section_codes.get(section_id)
                        after = self.patch_section_line(section_id, ln, (issue or {}).get("text", "修复该行画面与讲稿不一致"))
                        if after == before:
                            ok = False      # 该行 patch 被回归检查回退
                    if not ok:
                        print(f"↩️ {section_id} 行块 patch 未通过回归,回退整节重写")
                        ok = self.optimize_with_feedback(section, feedback)
                else:
                    print(f"🔁 {section_id} 语义重写 {rewrites}/{budget}(整节,策略 {route['strategy']})")
                    ok = self.optimize_with_feedback(section, feedback)
                if not ok:
                    print(f"⚠️ {section_id} 语义重写失败,保留当前版本")
                    needs_review = True
                    break
            except Exception as e:
                print(f"⚠️ {self.learning_topic} {section_id} 语义轮异常: {e}")
                break

        # —— 闭环次数 + 人工戳记入档 ——
        try:
            if needs_review:
                self._merge_alignment(section_id, "needs_review", True)
                print(f"👀 {section_id} 已标记 needs_review(审核台优先处理)")
        except Exception as e:
            print(f"⚠️ alignment needs_review 戳记失败: {e}")
        try:
            p = self.output_dir / "alignment.json"
            data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
            if section_id in data:
                data[section_id]["rewrites"] = rewrites
                p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:
            print(f"⚠️ alignment rewrites 戳记失败: {e}")

        # —— 排版轮(原逻辑)——
        for round in range(1, self.feedback_rounds):
            current_video = self.section_videos.get(section_id)
            if not current_video:
                return
            try:
                feedback = self.get_mllm_feedback(section, current_video, round_number=round + 1)
                ok = self.optimize_with_feedback(section, feedback)
                if not ok:
                    print(f"⚠️ {self.learning_topic} {section_id} round {round+1} 优化失败,用当前版本")
            except Exception as e:
                print(f"⚠️ {self.learning_topic} {section_id} round {round+1} 异常: {e}")
                continue

    def _section_narration_lines(self, section: Section) -> list:
        # --parallel spawn 子进程实例不带 narration_script(get_serializable_state 不含),
        # 惰性从 case 内权威拷贝加载,否则预算回退 storyboard 要点(半长)致音画脱节
        if getattr(self, "narration_script", None) is None:
            p = getattr(self, "output_dir", None)
            if p:
                ns = Path(p) / "narration_script.json"
                if ns.exists():
                    try:
                        self.narration_script = json.loads(ns.read_text(encoding="utf-8"))
                    except json.JSONDecodeError:
                        pass
        if getattr(self, "narration_script", None):
            for s in self.narration_script.get("sections", []):
                if s.get("id") == section.id and s.get("lines"):
                    return s["lines"]
        return section.lecture_lines

    def _tts_voice(self) -> str:
        return getattr(getattr(self, "cfg", None), "tts_voice", None) or TTS_VOICE_DEFAULT

    def section_timing(self, section: Section) -> tuple[list | None, int]:
        """逐行帧预算(三引擎统一);优先人工 override(须过 TTS 对账),回退 TTS 实测,再回退固定 150。"""
        lines = self._section_narration_lines(section)
        ov_dir = getattr(self, "output_dir", None)
        ov = load_overrides(ov_dir).get(section.id) if ov_dir else None
        if ov and len(ov.get("line_frames") or []) == len(lines) == len(section.lecture_lines):
            frames = [int(f) for f in ov["line_frames"]]
            poisoned = False
            try:
                tts_frames, _ = frame_budget(narration_line_seconds(lines, voice=self._tts_voice()))
                ratio = sum(frames) / max(sum(tts_frames), 1)
                if not 0.75 <= ratio <= 1.25:
                    print(f"⚠️ {section.id} override 帧表({sum(frames)}帧)与 TTS 预算({sum(tts_frames)}帧)偏差 {ratio:.0%},疑似污染,回退 TTS 预算")
                    poisoned = True
            except Exception:
                pass  # 对账自身失败时保留 override 权威,不因防御引入新故障路径
            if not poisoned:
                print(f"🎛 {section.id} 采用人工 override 帧表 {frames}")
                self.section_timelines[section.id] = {
                    "lines": lines, "line_frames": frames,
                    "frame_end": sum(frames) + round(0.6 * 15), "fps": 15, "manual": True,
                }
                return frames, sum(frames) + round(0.6 * 15)
        try:
            if len(lines) != len(section.lecture_lines):
                print(f"⚠️ {section.id} 讲稿行数({len(lines)})与 storyboard({len(section.lecture_lines)})不一致,回退固定 150 帧")
                return None, 150
            return frame_budget(narration_line_seconds(lines, voice=self._tts_voice()))
        except Exception as e:
            print(f"⚠️ TTS 预合成失败({e}),回退固定 150 帧")
            return None, 150

    def _record_timeline(self, section_id: str, video_path) -> None:
        """渲染成功即合并进 case/timeline.json(仅真实帧预算的 scene 入册)。"""
        timing = self.section_timelines.get(section_id)
        if not (timing and timing.get("line_frames")):
            print(f"⚠️ {section_id} 无帧预算(回退模式),跳过 timeline 记录")
            return
        try:
            merge_scene(self.output_dir / "timeline.json", getattr(self.cfg, "engine", "manim"),
                        timing["fps"],
                        scene_entry(section_id, section_id, timing["lines"], timing["line_frames"],
                                    timing["frame_end"], video=str(video_path)))
        except Exception as e:
            print(f"⚠️ timeline.json 写入失败({e})")

    def _write_timing(self, section_id: str, result: dict) -> None:
        """时间检查结果合入 alignment.json(该节 dict 的 timing 键)。"""
        try:
            p = self.output_dir / "alignment.json"
            data = {}
            if p.exists():
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    data = {}
            sec = data.get(section_id)
            if not isinstance(sec, dict):
                sec = data[section_id] = {}
            sec["timing"] = result
            p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:
            print(f"⚠️ timing 记录失败({e})")

    def _write_alignment(self, section_id: str, checked: int, matched: int, rows: list,
                         batches_failed: int = 0):
        """对齐分落盘(每节最终态;rewrites 由反馈循环补写;batches_failed=语义批失败数,覆盖缺口可见)。"""
        try:
            p = self.output_dir / "alignment.json"
            data = {}
            if p.exists():
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    data = {}
            data[section_id] = {
                "checked": checked, "matched": matched,
                "score": round(matched / checked, 3) if checked else 1.0,
                "rewrites": data.get(section_id, {}).get("rewrites", 0),
                "rows": rows,
            }
            if batches_failed:
                data[section_id]["batches_failed"] = batches_failed
            p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:
            print(f"⚠️ alignment.json 写入失败: {e}")

    def _merge_alignment(self, section_id: str, key: str, value):
        """alignment.json 读改写合并(单键;motion/plan_coverage 等旁路指标共用)。"""
        p = self.output_dir / "alignment.json"
        data = {}
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                data = {}
        data.setdefault(section_id, {})[key] = value
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def patch_section_line(self, section_id: str, line_no: int, instruction: str) -> str:
        """B3 行块局部 Patch:只重写指定行块,依赖契约+回归检查兜底,失败回退原代码。

        相比整节重生成:prompt 只含单块与契约,token/时长降一个量级;
        回归四查(块数/常量/语法/契约符号)任一不过即回退,不带伤落盘。
        """
        from line_block_patch import (split_line_blocks, analyze_block_deps,
                                      splice_block, patch_regression_errors)
        code_file = section_code_file(getattr(self.cfg, "engine", "manim"), self.output_dir, section_id)
        if not code_file.exists():
            print(f"❌ {section_id} 无既有代码,局部 patch 不适用(先整节生成)")
            return ""
        code = code_file.read_text(encoding="utf-8")
        blocks = split_line_blocks(code)
        if line_no not in blocks:
            print(f"❌ {section_id} 缺少第 {line_no} 行标记块,无法局部 patch")
            return ""
        dep = analyze_block_deps(code)[line_no]
        contract = sorted(dep["exports"])
        prompt = (
            "你是 Manim 动画修复器。只重写标注的这一个动画块,其余代码一律保持原样。\n\n"
            "== 行块契约(必须遵守) ==\n"
            f"- 后续动画块引用以下符号,重写后必须仍然定义: {contract or '(无)'}\n"
            f"- 本块直接使用的前文符号(不要重新定义): {sorted(dep['external_refs']) or '(无)'}\n"
            "- 禁止改动 LINE_FRAMES/FRAME_END/FPS;禁止增删动画块或改动其它块。\n\n"
            f"== 审核指令 ==\n{instruction}\n\n"
            f"== 当前块(第 {line_no} 行) ==\n```python\n{blocks[line_no]['text']}\n```\n\n"
            f"只输出替换后的完整块(首行保留 `# === Animation for Lecture Line {line_no} ===` 标记),不要任何其它文字。"
        )
        response = self._request_api_and_track_tokens(
            prompt, max_tokens=self.max_code_token_length,
            effort=getattr(self.cfg, "effort_codegen", None))
        if response is None:
            return code
        try:
            content = response.candidates[0].content.parts[0].text
        except Exception:
            try:
                content = response.choices[0].message.content
            except Exception:
                content = str(response)
        fence = re.search(r"```(?:python)?\s*(.*?)```", content or "", re.DOTALL)
        new_block = (fence.group(1) if fence else content or "").strip()
        if not new_block.strip():
            print(f"⚠️ {section_id} 行块 patch 空响应,回退原代码")
            return code
        patched = splice_block(code, line_no, new_block)
        errors = patch_regression_errors(patched, code, {line_no: contract})
        if errors:
            print(f"⚠️ {section_id} 第 {line_no} 行块 patch 回归未过,回退原代码: {errors}")
            return code
        code_file.write_text(patched, encoding="utf-8")
        self.section_codes[section_id] = patched
        print(f"🩹 {section_id} 第 {line_no} 行块已局部 patch(契约符号 {contract or '无'} 保留)")

        # patch 后立即重渲该节(要求4:回归检查的渲染级验证;失败保留代码不回退)
        engine = getattr(self.cfg, "engine", "manim")
        scene_name = f"{section_id.title().replace('_', '')}Scene"
        clear_stale_output(self.output_dir, section_id, scene_name)
        entry = stage_remotion_entry(self.output_dir, section_id) if engine == "remotion" else None
        cmd, cwd = render_section_cmd(engine, code_file.name, scene_name,
                                      output_dir=self.output_dir, entry=entry,
                                      clean=getattr(self.cfg, "clean_mode", True),
                                      resolution=getattr(self.cfg, "resolution", "480p"))
        result = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, timeout=600)
        res_dir = {"480p": "480p15", "720p": "720p15", "1080p": "1080p15"}.get(getattr(self.cfg, "resolution", "480p"), "480p15")
        video_patterns = [
            self.output_dir / "media" / "videos" / code_file.stem / res_dir / f"{scene_name}.mp4",
            self.output_dir / "media" / "videos" / code_file.stem / "480p15" / f"{scene_name}.mp4",
            self.output_dir / "media" / "videos" / "480p15" / f"{scene_name}.mp4",
        ]
        video = next((p for p in video_patterns if p.exists()), None)
        if result.returncode != 0 or not video:
            print(f"⚠️ {section_id} patch 后渲染失败(代码已保留,可用 retime/重渲流程恢复媒体):\n"
                  f"{(result.stderr or result.stdout)[-400:]}")
            return patched
        self.section_videos[section_id] = str(video)
        m = re.search(r"LINE_FRAMES\s*=\s*\[([0-9,\s]+)\]", patched)
        if m:
            frames = [int(x) for x in m.group(1).replace(",", " ").split()]
            try:
                r = check_section_timing(video, frames)
                if not r["ok"]:
                    print(f"⏱ {section_id} patch 后时间检查未过:{r}")
            except Exception as e:
                print(f"⚠️ patch 后时间检查异常({e})")
            lines = [""] * len(frames)
            try:
                sb = json.loads((self.output_dir / "storyboard.json").read_text(encoding="utf-8"))["sections"]
                hit = next(s for s in sb if s.get("id") == section_id)
                lines = (hit.get("lecture_lines") or [])[:len(frames)] or lines
            except Exception:
                pass
            merge_scene(self.output_dir / "timeline.json", engine, 15,
                        scene_entry(section_id, section_id, lines, frames,
                                    sum(frames) + round(0.6 * 15), video=str(video), manual=True))
        print(f"✅ {section_id} patch 完成: {video}")
        return patched

    def _record_motion(self, section_id: str, video, timing):
        """画面变化率(异常提示,不评分):相邻行采样帧直方图距离入 alignment.json 的 motion 键。

        静态画面≠低质量(复杂架构图保持静态可能更有利理解),故只提示不重写;
        分镜类型感知规则待 B2 规划 shot_type 产出后再建。
        """
        try:
            from motion_metrics import line_motion_scores, low_change_lines
            n_lines = len((timing or {}).get("line_frames") or [])
            if not video or not n_lines:
                return
            duration = ffprobe_duration(video)
            times = semantic_line_times(timing["line_frames"], duration, n_lines, fps=timing.get("fps", 15))
            scores = line_motion_scores(video, times)
            low = low_change_lines(scores)
            self._merge_alignment(section_id, "motion", {
                "scores": [round(s, 3) for s in scores], "low_lines": low,
            })
            if scores and len(low) == len(scores):
                print(f"📉 {section_id} 全节画面变化率极低(提示:可能文字堆砌/纯静态,建议人工复核)")
        except Exception as e:
            print(f"⚠️ {section_id} motion 统计失败(不影响流程): {e}")

    def _semantic_feedback(self, section: Section, video_path: str) -> VideoFeedback:
        """轮 1:讲稿行语义 × 事件驱动采样抽帧的一致性+知识正确性检查。

        B2-2/B2-3:动态行(data_movement/state_transition/multi_step_process)抽
        动作前/中/后 3 帧,静态行抽末态 1 帧,每批总图数 ≤5 分批;relation_ok +
        confidence 解析,confidence<0.7 不自动重写、标 needs_review 转人工。
        """
        try:
            all_lines = self._section_narration_lines(section)
            duration = ffprobe_duration(video_path)
            timing = (self.section_timelines or {}).get(section.id) or {}
            plans_row = (getattr(self, "vision_plans", None) or {}).get(section.id) or []
            shot_types = [(plans_row[i]["shot_type"] if i < len(plans_row) and plans_row[i] else None)
                          for i in range(len(all_lines))]
            # 事件驱动采样:有帧预算按行窗锚点,否则等分兜底(沿用旧契约)
            if timing.get("line_frames") and len(timing["line_frames"]) == len(all_lines):
                per_line_times = semantic_sample_times(timing["line_frames"], shot_types, duration, fps=timing.get("fps", 15))
            else:
                per_line_times = [[(i + 0.5) * duration / len(all_lines)] for i in range(len(all_lines))]

            has_issues, improvements = False, []
            rows_for_metrics = []
            contents = []
            batches_failed = 0
            self._last_sem_issues = []          # 结构化问题缓存(行号+类型+指令文本,供分型路由)
            anims = getattr(section, "animations", None) or []
            batch, batch_frames = [], 0
            batches = []
            for i in range(len(all_lines)):
                n = len(per_line_times[i])
                if batch and batch_frames + n > 5:
                    batches.append(batch)
                    batch, batch_frames = [], 0
                batch.append(i)
                batch_frames += n
            if batch:
                batches.append(batch)

            for idx in batches:
                lines = [all_lines[i] for i in idx]
                plans_batch = [plans_row[i] if i < len(plans_row) else None for i in idx]
                fpl = [len(per_line_times[i]) for i in idx]
                try:
                    flat = [t for i in idx for t in per_line_times[i]]
                    frames = extract_frames(video_path, flat)
                    response = request_vlm_images(get_prompt4_semantic(lines, base=idx[0], plans=plans_batch, frames_per_line=fpl), frames)
                    raw = extract_answer_from_response(response)
                    contents.append(raw)
                    data = json.loads(extract_json_from_markdown(raw))
                except Exception as e:
                    batches_failed += 1
                    print(f"⚠️ {self.learning_topic} {section.id} 语义批次(第{idx[0] + 1}-{idx[-1] + 1}行)失败,保守跳过: {e}")
                    continue
                mlist = data.get("match", data.get("matches", [])) if isinstance(data, dict) else []
                dlist = data.get("missing", data.get("issues", [])) if isinstance(data, dict) else []
                rlist = data.get("relation_ok", []) if isinstance(data, dict) else []
                clist = data.get("confidence", []) if isinstance(data, dict) else []
                for k, ok in enumerate(mlist):
                    if k >= len(lines):
                        break
                    gi = idx[k]
                    missing = (dlist[k] if k < len(dlist) and dlist[k] else "").strip()
                    rel_ok = rlist[k] if k < len(rlist) else True
                    conf = clist[k] if k < len(clist) else 1.0
                    try:
                        conf = float(conf)
                    except (TypeError, ValueError):
                        conf = 1.0
                    row = {
                        "i": gi, "line": all_lines[gi], "match": bool(ok), "missing": missing,
                        "relation_ok": bool(rel_ok), "confidence": conf,
                    }
                    problem = (not ok) or (not bool(rel_ok))
                    if problem and conf < 0.7:
                        row["needs_review"] = True     # B2-2 闸门:低置信不自动重写,转人工
                    rows_for_metrics.append(row)
                    if problem and conf >= 0.7:
                        anim = anims[gi] if gi < len(anims) else ""
                        kind = "知识方向/关系错误" if bool(ok) and not bool(rel_ok) else "画面不匹配"
                        improvements.append(
                            f"[SEMANTIC] Problem: 第{gi + 1}行讲稿「{all_lines[gi]}」{kind}"
                            f"(缺:{missing or '画面无对应元素'}); "
                            f"Solution: 按讲稿语义与动画描述「{anim}」重写这一段动画,方向/顺序必须与视觉规划一致"
                        )
                        self._last_sem_issues.append({
                            "line": gi + 1,
                            "kind": "knowledge" if bool(ok) and not bool(rel_ok) else "semantic",
                            "text": improvements[-1],
                        })
                        has_issues = True

            print(f"🧠 {self.learning_topic} {section.id} 语义检查: "
                  f"{'发现 ' + str(len(improvements)) + ' 处不匹配' if has_issues else '全部匹配'}")
            self._last_sem_rows = rows_for_metrics
            if rows_for_metrics:  # 空结果=解析失败/空响应,不落盘(防虚假满分)
                self._write_alignment(section.id, len(rows_for_metrics),
                                      sum(1 for r in rows_for_metrics if r["match"]), rows_for_metrics,
                                      batches_failed=batches_failed)
            feedback = VideoFeedback(
                section_id=section.id, video_path=video_path,
                has_issues=has_issues, suggested_improvements=improvements,
                raw_response="\n".join(contents),
            )
        except Exception as e:
            print(f"❌ {self.learning_topic} 语义检查失败({e}),视为无问题继续")
            feedback = VideoFeedback(
                section_id=section.id, video_path=video_path,
                has_issues=False, suggested_improvements=[], raw_response=str(e),
            )
        self.video_feedbacks[f"{section.id}_round{1}"] = feedback
        return feedback

    def optimize_with_feedback(self, section: Section, feedback: VideoFeedback) -> bool:
        """Optimize the code based on feedback from the MLLM"""
        if not feedback.has_issues or not feedback.suggested_improvements:
            print(f"✅ {self.learning_topic} {section.id} no optimization needed")
            return True

        # === Step 1: back up original code ===
        original_code_content = self.section_codes[section.id]

        for attempt in range(self.max_feedback_gen_code_tries):
            print(
                f"🎯 {self.learning_topic} MLLM feedback optimization {section.id} code, attempt {attempt + 1}/{self.max_feedback_gen_code_tries}"
            )

            # === Step 2: back up original code and apply improvements ===
            if attempt > 0:
                self.section_codes[section.id] = original_code_content

            # === Step 3: re-generate code with feedback ===
            self.generate_section_code(
                section=section, attempt=attempt + 1, feedback_improvements=feedback.suggested_improvements
            )
            success = self.debug_and_fix_code(section.id, max_fix_attempts=self.max_mllm_fix_bugs_tries)
            if success:
                # 改写可能破坏时间契约:复查 timing(非致命)+ 刷新 timeline
                timing = self.section_timelines.get(section.id)
                video = self.section_videos.get(section.id)
                if timing and timing.get("line_frames") and video:
                    try:
                        r = check_section_timing(video, timing["line_frames"], timing["fps"])
                        if not r["ok"]:
                            print(f"⏱ {self.learning_topic} {section.id} 改写后时间检查未过:{r}")
                        self._record_timeline(section.id, video)
                    except Exception as e:
                        print(f"⚠️ {section.id} 改写后复查异常({e})")
                optimized_output_dir = self.output_dir / "optimized_videos"
                optimized_output_dir.mkdir(exist_ok=True)
                optimized_video_path = optimized_output_dir / f"{section.id}_optimized.mp4"

                if section.id in self.section_videos:
                    original_video_path = Path(self.section_videos[section.id])
                    if original_video_path.exists():
                        original_video_path.rename(optimized_video_path)
                        self.section_videos[section.id] = str(optimized_video_path)
                        print(f"✨ {self.learning_topic} {section.id} optimized video saved: {optimized_video_path}")
                    else:
                        print(f"⚠️ {self.learning_topic} {section.id} original video file not found: {original_video_path}")
                else:
                    print(f"⚠️ {self.learning_topic} {section.id} no optimized video path found")
                return True
            else:
                print(
                    f"❌ {self.learning_topic} {section.id} MLLM optimization failed, attempt {attempt + 1}/{self.max_feedback_gen_code_tries}"
                )

        return False

    def generate_codes(self) -> Dict[str, str]:
        if not self.sections:
            raise ValueError(f"{self.learning_topic} Please generate teaching sections first")

        def task(section):
            try:
                self.generate_section_code(section, attempt=1)
                return section.id, None
            except Exception as e:
                return section.id, e

        with ThreadPoolExecutor(max_workers=6) as executor:
            futures = {executor.submit(task, section): section for section in self.sections}
            for future in as_completed(futures):
                section_id, err = future.result()
                if err:
                    print(f"❌ {self.learning_topic} {section_id} code generation failed: {err}")

        return self.section_codes

    def render_section(self, section: Section) -> bool:
        section_id = section.id

        # 缓存命中时 generate_section_code 早退不会填 section_timelines,此处兜底
        if section_id not in self.section_timelines:
            try:
                line_frames, frame_end = self.section_timing(section)
                self.section_timelines[section_id] = {
                    "lines": self._section_narration_lines(section) or list(section.lecture_lines),
                    "line_frames": line_frames, "frame_end": frame_end, "fps": 15}
            except Exception:
                pass

        try:
            success = False
            for regenerate_attempt in range(self.max_regenerate_tries):
                # print(f"🎯 Processing {section_id} (regenerate attempt {regenerate_attempt + 1}/{self.max_regenerate_tries})")
                try:
                    if regenerate_attempt > 0:
                        self.generate_section_code(section, attempt=regenerate_attempt + 1)
                    success = self.debug_and_fix_code(section_id, max_fix_attempts=self.max_fix_bug_tries)
                    if success:
                        timing = self.section_timelines.get(section_id)
                        if timing and timing.get("line_frames"):
                            result = check_section_timing(self.section_videos.get(section_id),
                                                          timing["line_frames"], timing["fps"])
                            if not result["ok"]:
                                print(f"⏱ {section_id} 时间检查未过:{result}")
                                self._write_timing(section_id, result)
                                if section_id not in self._timing_retried:
                                    self._timing_retried.add(section_id)
                                    success = False
                                    continue
                        self._record_motion(section_id, self.section_videos.get(section_id), timing)
                        break
                    else:
                        pass
                except Exception as e:
                    print(f"⚠️ {section_id} attempt {regenerate_attempt + 1} raised exception: {str(e)}")
                    continue
            if not success:
                print(f"❌{self.learning_topic} {section_id} all failed, skipping section")
                return False

            # MLLM feedback
            if self.use_feedback:
                try:
                    self._run_feedback_loops(section, section_id)
                except Exception as e:
                    print(f"⚠️ {self.learning_topic} {section_id} MLLM feedback processing exception: {str(e)}")

            return success

        except Exception as e:
            print(f"❌ {self.learning_topic} {section_id} render process exception: {str(e)}")
            return False

    def regen_section(self, section_id: str):
        """Regenerate one section from the case's frozen storyboard: drop its old code
        and video, then rerun code generation + rendering (with self-healing)."""
        storyboard_path = self.output_dir / "storyboard.json"
        if not storyboard_path.exists():
            raise ValueError(f"storyboard.json not found: {self.output_dir}")
        sections = json.loads(storyboard_path.read_text(encoding="utf-8"))["sections"]
        match = [s for s in sections if s.get("id") == section_id]
        if not match:
            raise ValueError(f"{section_id} not found in storyboard")
        section = Section(
            id=match[0]["id"],
            title=match[0]["title"],
            lecture_lines=match[0].get("lecture_lines", []),
            animations=match[0]["animations"],
        )

        code_file = self.output_dir / f"{section_id}.py"
        if code_file.exists():
            code_file.unlink()
        media_dir = self.output_dir / "media" / "videos" / section_id
        if media_dir.exists():
            shutil.rmtree(media_dir)
        self.section_codes.pop(section_id, None)
        self.section_videos.pop(section_id, None)

        if not self.render_section(section):
            raise ValueError(f"{section_id} regeneration failed")

        video = None
        for quality in ("1080p60", "720p30", "480p15"):
            p = media_dir / quality / f"{section_id.title().replace('_', '')}Scene.mp4"
            if p.exists():
                video = p
                break
        suffix = f": {video}" if video else ""
        print(f"✅ {section_id} regenerated{suffix}")
        return video

    def retime_section(self, section_id: str, new_frames: list) -> Path:
        """免 LLM 快速重渲:改写 LINE_FRAMES 常量→直渲染→时间检查→timeline(manual)→override。"""
        storyboard_path = self.output_dir / "storyboard.json"
        if not storyboard_path.exists():
            raise ValueError(f"storyboard.json not found: {self.output_dir}")
        sections = json.loads(storyboard_path.read_text(encoding="utf-8"))["sections"]
        match = [s for s in sections if s.get("id") == section_id]
        if not match:
            raise ValueError(f"{section_id} not found in storyboard")
        lines = match[0].get("lecture_lines", [])
        if len(new_frames) != len(lines):
            raise ValueError(f"新帧表行数({len(new_frames)})与讲稿行数({len(lines)})不一致")

        engine = getattr(self.cfg, "engine", "manim")
        code_file = section_code_file(engine, self.output_dir, section_id)
        if not code_file.exists():
            raise ValueError(f"{code_file.name} 不存在,请先重生成")
        code = code_file.read_text(encoding="utf-8")
        code_file.write_text(rewrite_line_frames_constant(code, new_frames), encoding="utf-8")

        scene_name = f"{section_id.title().replace('_', '')}Scene"
        clear_stale_output(self.output_dir, section_id, scene_name)
        entry = stage_remotion_entry(self.output_dir, section_id) if engine == "remotion" else None
        cmd, cwd = render_section_cmd(engine, code_file.name, scene_name,
                                      output_dir=self.output_dir, entry=entry,
                                      clean=getattr(self.cfg, "clean_mode", True),
                                      resolution=getattr(self.cfg, "resolution", "480p"))
        result = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, timeout=600)
        video_patterns = [
            self.output_dir / "media" / "videos" / code_file.stem / "480p15" / f"{scene_name}.mp4",
            self.output_dir / "media" / "videos" / "480p15" / f"{scene_name}.mp4",
        ]
        video = next((p for p in video_patterns if p.exists()), None)
        if result.returncode != 0 or not video:
            raise RuntimeError(f"retime 渲染失败:\n{(result.stderr or result.stdout)[-600:]}")

        self.section_videos[section_id] = str(video)
        frame_end = sum(new_frames) + round(0.6 * 15)
        try:
            r = check_section_timing(video, new_frames)
            if not r["ok"]:
                print(f"⏱ {section_id} retime 时间检查未过:{r}")
        except Exception as e:
            print(f"⚠️ retime 时间检查异常({e})")
        merge_scene(self.output_dir / "timeline.json", engine, 15,
                    scene_entry(section_id, section_id, lines, new_frames, frame_end,
                                video=str(video), manual=True))
        save_override(self.output_dir, section_id, new_frames, n_lines=len(lines), note="retime")
        print(f"✅ {section_id} retimed: {video}")
        return video

    def code_only_run(self, force: bool = False) -> Path:
        """手工代码直渲:渲染 + 合并无声片(零 LLM;mtime 增量,引擎变化全渲)。"""
        engine = getattr(self.cfg, "engine", "manim")
        marker = self.output_dir / ".code_only_engine"
        prev_engine = marker.read_text(encoding="utf-8").strip() if marker.exists() else None
        full_render = force or prev_engine != engine

        storyboard_path = self.output_dir / "storyboard.json"
        if storyboard_path.exists():
            storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))
        else:
            storyboard = synthesize_storyboard_from_code(self.output_dir, engine)
            if not storyboard["sections"]:
                raise ValueError(f"case 目录没有 section_*.py/.tsx: {self.output_dir}")
            storyboard_path.write_text(json.dumps(storyboard, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"🎬 [code_only] 已从代码文件合成 storyboard({len(storyboard['sections'])} 节)")
        if not storyboard.get("sections"):
            raise ValueError(f"🎬 [code_only] {storyboard_path.name} sections 为空(没有节),无事可渲")
        sections = [Section(id=s["id"], title=s.get("title", s["id"]),
                            lecture_lines=s.get("lecture_lines", []), animations=s.get("animations", []))
                    for s in storyboard["sections"]]

        code_files, missing = {}, []
        for sec in sections:
            cf = section_code_file(engine, self.output_dir, sec.id)
            (code_files.setdefault(sec.id, cf) if cf.exists() else missing.append(sec.id))
        if missing:
            raise ValueError(f"🎬 [code_only] 缺少代码文件: {missing}(已有: {sorted(code_files)};engine={engine})")

        skeleton = (REMOTION_DIR / "src" / "skeleton.tsx") if engine == "remotion" else None
        for sec in sections:
            code_file = code_files[sec.id]
            existing = None if full_render else find_section_video(self.output_dir, sec.id)
            if existing:
                ref_mtimes = [code_file.stat().st_mtime]
                if skeleton is not None and skeleton.exists():
                    ref_mtimes.append(skeleton.stat().st_mtime)
                if all(existing.stat().st_mtime > m for m in ref_mtimes):
                    self.section_videos[sec.id] = str(existing)
                    self._code_only_timeline(sec, code_file, existing)
                    print(f"🎬 [code_only] {sec.id} 跳过(增量,视频比代码新)")
                    continue

            scene_name = f"{sec.id.title().replace('_', '')}Scene"
            clear_stale_output(self.output_dir, sec.id, scene_name)
            entry = stage_remotion_entry(self.output_dir, sec.id) if engine == "remotion" else None
            cmd, cwd = render_section_cmd(engine, code_file.name, scene_name,
                                          output_dir=self.output_dir, entry=entry,
                                          clean=getattr(self.cfg, "clean_mode", True),
                                          resolution=getattr(self.cfg, "resolution", "480p"))
            result = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, timeout=600)
            video = find_section_video(self.output_dir, sec.id)
            if result.returncode != 0 or not video:
                raise RuntimeError(f"🎬 [code_only] {sec.id} 渲染失败:\n{(result.stderr or result.stdout)[-600:]}")
            self.section_videos[sec.id] = str(video)
            print(f"🎬 [code_only] {sec.id} 渲染完成: {video}")
            self._code_only_timeline(sec, code_file, video)

        marker.write_text(engine, encoding="utf-8")

        topic = self.learning_topic
        outline_path = self.output_dir / "outline.json"
        if outline_path.exists():
            try:
                topic = json.loads(outline_path.read_text(encoding="utf-8")).get("topic") or topic
            except json.JSONDecodeError:
                pass
        else:
            # postprocess 硬依赖 outline.json 取 topic 命名成片;手工 case 没有就补最小的
            outline_path.write_text(json.dumps({"topic": topic}, ensure_ascii=False, indent=2), encoding="utf-8")
        return merge_silent(self.output_dir, [self.section_videos[s.id] for s in sections], topic)

    def _code_only_timeline(self, section: Section, code_file: Path, video: Path) -> None:
        """LINE_FRAMES best-effort 入册 timeline(行数一致且非空;异常不中断渲染)。"""
        frames = parse_line_frames_constant(code_file.read_text(encoding="utf-8"))
        if not (frames and section.lecture_lines and len(frames) == len(section.lecture_lines)):
            print(f"🎬 [code_only] {section.id} LINE_FRAMES/讲稿行不匹配,跳过 timeline 入册")
            return
        try:
            merge_scene(self.output_dir / "timeline.json", getattr(self.cfg, "engine", "manim"), 15,
                        scene_entry(section.id, section.title, section.lecture_lines, frames,
                                    sum(frames) + round(0.6 * 15), video=str(video), manual=True))
        except Exception as e:
            print(f"⚠️ [code_only] {section.id} timeline 入册失败({e})")

    def render_section_worker(self, section_data) -> Tuple[str, bool, Optional[str]]:
        section_id = "unknown"
        try:
            section, agent_class, kwargs = section_data
            section_id = section.id
            agent = agent_class(**kwargs)
            success = agent.render_section(section)
            video_path = agent.section_videos.get(section.id) if success else None
            return section_id, success, video_path

        except Exception as e:
            print(f"❌ {self.learning_topic} {section_id} render process exception: {str(e)}")
            return section_id, False, None

    def render_all_sections(self, max_workers: int = 6) -> Dict[str, str]:
        print(f"🎥 Start parallel rendering of all section videos (up to {max_workers} processes)...")

        tasks = []
        for section in self.sections:
            try:
                task_data = (section, self.__class__, self.get_serializable_state())
                tasks.append(task_data)
            except Exception as e:
                print(f"⚠️ Error preparing task data for {section.id}: {str(e)}")
                continue

        if not tasks:
            print("❌ No valid tasks to execute")
            return {}

        results = {}
        successful_count = 0
        failed_count = 0

        try:
            with ProcessPoolExecutor(max_workers=max_workers) as executor:
                future_to_section = {}
                for task in tasks:
                    try:
                        future = executor.submit(self.render_section_worker, task)
                        future_to_section[future] = task[0].id
                    except Exception as e:
                        section_id = task[0].id if task and len(task) > 0 else "unknown"
                        print(f"⚠️ Error submitting task for {section_id}: {str(e)}")
                        failed_count += 1

                for future in as_completed(future_to_section):
                    section_id = future_to_section[future]
                    try:
                        sid, success, video_path = future.result(timeout=300)

                        if success and video_path:
                            results[sid] = video_path
                            successful_count += 1
                            print(f"✅ {sid} video rendered successfully: {video_path}")
                        else:
                            failed_count += 1
                            print(f"⚠️ {sid} video rendering failed")

                    except Exception as e:
                        failed_count += 1
                        print(f"❌ {section_id} video rendering process error: {str(e)}")

        except Exception as e:
            print(f"❌ Critical error in parallel rendering process: {str(e)}")

        # 更新结果并输出统计信息
        self.section_videos.update(results)

        total_sections = len(self.sections)
        print(f"\n📊 Rendering Statistics:")
        print(f"   Total Sections: {total_sections}")
        print(f"   Success Rate: {successful_count/total_sections*100:.1f}%" if total_sections > 0 else "   Success Rate: 0%")

        if successful_count == 0:
            print("❌ All section videos failed to render")
        elif failed_count > 0:
            print(
                f"⚠️ {failed_count} section videos failed to render, but {successful_count} section videos rendered successfully"
            )
        else:
            print("🎉 All section videos rendered successfully!")

        return results

    def merge_videos(self, output_filename: str = None) -> str:
        """Step 5: Merge all section videos"""
        if not self.section_videos:
            raise ValueError("No video files available to merge")

        if output_filename is None:
            safe_name = topic_to_safe_name(self.learning_topic)
            output_filename = f"{safe_name}.mp4"

        output_path = self.output_dir / output_filename

        print(f"🔗 Start merging section videos...")

        video_list_file = self.output_dir / "video_list.txt"
        with open(video_list_file, "w", encoding="utf-8") as f:
            for section_id in sorted(self.section_videos.keys()):
                video_path = self.section_videos[section_id].replace(f"{self.output_dir}/", "")
                f.write(f"file '{video_path}'\n")

        # ffmpeg
        try:
            result = subprocess.run(
                ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(video_list_file), "-c", "copy", str(output_path)],
                capture_output=True,
                text=True,
            )

            if result.returncode == 0:
                return str(output_path)
            else:
                print(f"❌ Failed to merge section videos: {result.stderr}")
                return None
        except Exception as e:
            print(f"❌ Failed to merge section videos: {e}")
            return None

    def GENERATE_VIDEO(self) -> str:
        """Generate complete video with MLLM feedback optimization"""
        try:
            self.generate_outline()
            self.generate_storyboard()
            self.generate_codes()
            self.render_all_sections()
            final_video = self.merge_videos()
            if final_video:
                print(f"🎉 Video generated success: {final_video}")
                return final_video
            else:
                print(f"❌{self.learning_topic}  failed")
                return None
        except Exception as e:
            print(f"❌ Video generation failed: {e}")
            return None


def process_knowledge_point(idx, kp, folder_path: Path, cfg: RunConfig):
    print(f"\n🚀 Processing knowledge topic: {kp}")
    start_time = time.time()

    agent = TeachingVideoAgent(
        idx=idx,
        knowledge_point=kp,
        folder=folder_path,
        cfg=cfg,
    )
    video_path = agent.GENERATE_VIDEO()

    duration_minutes = (time.time() - start_time) / 60
    total_tokens = agent.token_usage["total_tokens"]

    print(f"✅ Knowledge topic '{kp}' processed. Cost Time: {duration_minutes:.2f} minutes, Tokens used: {total_tokens}")
    return kp, video_path, duration_minutes, total_tokens


def process_batch(batch_data, cfg: RunConfig):
    """Process a batch of knowledge points (serial within a batch)"""
    batch_idx, kp_batch, folder_path = batch_data
    results = []
    print(f"Batch {batch_idx + 1} starts processing {len(kp_batch)} knowledge points")

    for local_idx, (idx, kp) in enumerate(kp_batch):
        try:
            if local_idx > 0:
                delay = random.uniform(3, 6)
                print(f"⏳ Batch {batch_idx + 1} waits {delay:.1f}s before processing {kp}...")
                time.sleep(delay)
            results.append(process_knowledge_point(idx, kp, folder_path, cfg))
        except Exception as e:
            print(f"❌ Batch {batch_idx + 1} processing {kp} failed: {e}")
            results.append((kp, None, 0, 0))
    return batch_idx, results


def run_Code2Video(
    knowledge_points: List[str], folder_path: Path, parallel=True, batch_size=3, max_workers=8, cfg: RunConfig = RunConfig()
):
    all_results = []

    if parallel:
        batches = []
        for i in range(0, len(knowledge_points), batch_size):
            batch = [(i + j, kp) for j, kp in enumerate(knowledge_points[i : i + batch_size])]
            batches.append((i // batch_size, batch, folder_path))

        print(
            f"🔄 Parallel batch processing mode: {len(batches)} batches, each with {batch_size} knowledge points, {max_workers} concurrent batches"
        )
        with ProcessPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(process_batch, batch, cfg): batch for batch in batches}
            for future in as_completed(futures):
                try:
                    batch_idx, batch_results = future.result()
                    all_results.extend(batch_results)
                    print(f"✅ Batch {batch_idx + 1} completed")
                except Exception as e:
                    print(f"❌ Batch {batch_idx + 1} processing failed: {e}")
    else:
        print("🔄 Serial processing mode")
        for idx, kp in enumerate(knowledge_points):
            try:
                all_results.append(process_knowledge_point(idx, kp, folder_path, cfg))
            except Exception as e:
                print(f"❌ Serial processing {kp} failed: {e}")
                all_results.append((kp, None, 0, 0))

    successful_runs = [r for r in all_results if r[1] is not None]
    total_runs = len(all_results)
    if not successful_runs:
        print("\nAll knowledge points failed, cannot calculate average.")
        return

    total_duration = sum(r[2] for r in successful_runs)
    total_tokens_consumed = sum(r[3] for r in successful_runs)
    num_successful = len(successful_runs)

    print("\n" + "=" * 50)
    print(f"   Total knowledge points: {total_runs}")
    print(f"   Successfully processed: {num_successful} ({num_successful/total_runs*100:.1f}%)")
    print(f"   Average duration [min]: {total_duration/num_successful:.2f} minutes/knowledge point")
    print(f"   Average token consumption: {total_tokens_consumed/num_successful:,.0f} tokens/knowledge point")
    print("=" * 50)


def get_api_and_output(API_name):
    mapping = {
        "gpt-41": (request_gpt41_token, "Chatgpt41"),
        "claude": (request_claude_token, "CLAUDE"),
        "gpt-5": (request_gpt5_token, "Chatgpt5"),
        "gpt-4o": (request_gpt4o_token, "Chatgpt4o"),
        "gpt-o4mini": (request_o4mini_token, "Chatgpto4mini"),
        "Gemini": (request_gemini_token, "Gemini"),
    }
    try:
        return mapping[API_name]
    except KeyError:
        raise ValueError("Invalid API model name")


def build_and_parse_args():
    parser = argparse.ArgumentParser()
    # TODO: Core hyperparameters
    parser.add_argument(
        "--API",
        type=str,
        choices=["gpt-41", "claude", "gpt-5", "gpt-4o", "gpt-o4mini", "Gemini"],
        default="gpt-41",
    )
    parser.add_argument(
        "--folder_prefix",
        type=str,
        default="TEST",
    )
    parser.add_argument("--knowledge_file", type=str, default="long_video_topics_list.json")
    parser.add_argument("--iconfinder_api_key", type=str, default="")

    # Basically invariant parameters
    parser.add_argument("--use_feedback", action="store_true", default=False)
    parser.add_argument("--no_feedback", action="store_false", dest="use_feedback")
    parser.add_argument("--use_assets", action="store_true", default=False)
    parser.add_argument("--no_assets", action="store_false", dest="use_assets")

    parser.add_argument("--max_code_token_length", type=int, help="max # token for generating code", default=168000)
    parser.add_argument("--max_fix_bug_tries", type=int, help="max # tries for SR to fix bug", default=10)
    parser.add_argument("--max_regenerate_tries", type=int, help="max # tries to regenerate", default=10)
    parser.add_argument("--max_feedback_gen_code_tries", type=int, help="max # tries for Critic", default=3)
    parser.add_argument("--max_mllm_fix_bugs_tries", type=int, help="max # tries for Critic to fix bug", default=3)
    parser.add_argument("--feedback_rounds", type=int, default=2)

    parser.add_argument("--parallel", action="store_true", default=False)
    parser.add_argument("--no_parallel", action="store_false", dest="parallel")
    parser.add_argument("--parallel_group_num", type=int, default=3)
    parser.add_argument("--max_concepts", type=int, help="Limit # concepts for a quick run, -1 for all", default=-1)
    parser.add_argument("--knowledge_point", type=str, help="if knowledge_file not given, can ignore", default=None)
    parser.add_argument("--script_file", type=str, default=None, help="authoritative narration script JSON; drives outline & storyboard")
    parser.add_argument("--regen_section", type=str, default=None, help="regenerate a single section (e.g. section_5) from the case's frozen storyboard")
    parser.add_argument("--instruction", type=str, default=None, help="human review instruction injected into regen codegen prompt")
    parser.add_argument("--retime_section", type=str, default=None, help="re-render one section with new LINE_FRAMES (no LLM); e.g. section_5")
    parser.add_argument("--line_frames", type=str, default=None, help="comma-separated per-line frames for --retime_section, e.g. 30,40,50")
    parser.add_argument("--case_dir", type=str, default=None, help="case directory for --regen_section/--retime_section/--code_only")
    parser.add_argument("--code_only", action="store_true", help="手工代码直渲(渲染+合并无声片,零 LLM)")
    parser.add_argument("--tts_voice", default=TTS_VOICE_DEFAULT, help="TTS 预合成音色(与配音一致,否则预算语速不符)")
    parser.add_argument("--force_code_render", action="store_true", help="code_only 忽略增量全量重渲")
    parser.add_argument("--engine", choices=["manim", "blender", "remotion"], default="manim", help="rendering engine for section code + render loop")
    parser.add_argument("--resolution", choices=["480p", "720p", "1080p"], default="480p", help="render resolution (always 15fps; 720p≈2x render time, 1080p≈3-5x)")
    parser.add_argument("--reasoning_effort", choices=["default", "low", "high", "max"], default="default",
                        help="LLM thinking effort (DeepSeek V4: low/high/max; default=API 默认 high)")
    parser.add_argument("--patch_line", type=str, default=None,
                        help="行块局部 patch(免整节重生成):格式 section_N:M + --case_dir + --instruction")
    parser.add_argument("--effort_storyboard", choices=["low", "high", "max"], default=None,
                        help="分级思考档:分镜批量生成单独指定(缺省沿用全局 --reasoning_effort)")
    parser.add_argument("--effort_codegen", choices=["low", "high", "max"], default=None,
                        help="分级思考档:动画代码生成单独指定(缺省沿用全局 --reasoning_effort)")
    parser.add_argument("--lecture_panel", action="store_true", help="显示左侧讲义栏(默认纯净模式:无讲义栏,动画居中全屏)")
    parser.add_argument("--max_semantic_rewrites", type=int, default=2, help="语义不符时的最大重写次数(重写后复检)")

    return parser.parse_args()


if __name__ == "__main__":
    args = build_and_parse_args()
    from gpt_request import set_reasoning_effort
    set_reasoning_effort(None if args.reasoning_effort == "default" else args.reasoning_effort)

    if args.script_file:
        script_path = Path(args.script_file)
        if not script_path.exists():
            raise SystemExit(f"script file not found: {script_path}")
        if not args.knowledge_point:
            args.knowledge_point = json.loads(script_path.read_text(encoding="utf-8"))["topic"]
        print(f"📜 Script-driven mode: {script_path}")
        check_engine(args.engine)

    if args.patch_line:
        import sys as _sys

        from gpt_request import request_claude_token

        if not args.case_dir or not getattr(args, "instruction", ""):
            raise SystemExit("--patch_line 需要 --case_dir 与 --instruction")
        sid, _, ln = args.patch_line.partition(":")
        if not sid or not ln.isdigit():
            raise SystemExit("--patch_line 格式: section_N:M(如 section_5:3)")
        _venv_bin = Path(os.path.abspath(_sys.executable)).parent
        os.environ["PATH"] = f"{_venv_bin}{os.pathsep}{os.environ.get('PATH', '')}"

        case_dir = Path(args.case_dir).resolve() if args.case_dir else None
        if not case_dir or not case_dir.exists():
            raise SystemExit(f"case dir not found: {args.case_dir}")
        cfg = RunConfig(api=request_claude_token, use_feedback=False, use_assets=False,
                        engine=args.engine, clean_mode=not args.lecture_panel,
                        resolution=args.resolution, regen_instruction=args.instruction or "",
                        effort_codegen=args.effort_codegen)
        inst = TeachingVideoAgent(idx=0, knowledge_point=case_dir.name, folder=str(case_dir.parent), cfg=cfg)
        stray_dir = inst.output_dir
        inst.output_dir = case_dir
        if stray_dir != case_dir and stray_dir.exists() and not any(stray_dir.iterdir()):
            stray_dir.rmdir()
        try:
            inst.patch_section_line(sid, int(ln), args.instruction)
        except (ValueError, RuntimeError) as e:
            print(f"❌ {e}")
            raise SystemExit(2)
        raise SystemExit(0)

    if args.retime_section:
        import sys as _sys

        from gpt_request import request_claude_token

        if not args.line_frames:
            raise SystemExit("--retime_section 需要 --line_frames,如 30,40,50")
        new_frames = [int(x) for x in args.line_frames.split(",") if x.strip()]
        _venv_bin = Path(os.path.abspath(_sys.executable)).parent
        os.environ["PATH"] = f"{_venv_bin}{os.pathsep}{os.environ.get('PATH', '')}"

        case_dir = Path(args.case_dir).resolve() if args.case_dir else None
        if not case_dir or not case_dir.exists():
            raise SystemExit(f"case dir not found: {args.case_dir}")
        cfg = RunConfig(api=request_claude_token, use_feedback=False, use_assets=False,
                        engine=args.engine, clean_mode=not args.lecture_panel,
                        resolution=args.resolution)
        inst = TeachingVideoAgent(idx=0, knowledge_point=case_dir.name, folder=str(case_dir.parent), cfg=cfg)
        stray_dir = inst.output_dir
        inst.output_dir = case_dir
        if stray_dir != case_dir and stray_dir.exists() and not any(stray_dir.iterdir()):
            stray_dir.rmdir()
        try:
            video = inst.retime_section(args.retime_section, new_frames)
            print(f"✅ retime 完成: {video}")
        except (ValueError, RuntimeError) as e:
            print(f"❌ {e}")
            raise SystemExit(2)
        raise SystemExit(0)

    if args.regen_section:
        import sys as _sys

        check_engine(args.engine)

        from gpt_request import request_claude_token

        # 直接以 venv 解释器启动时 PATH 里没有 manim/ffmpeg,补上
        # (不 resolve:python 是指向 uv 托管解释器的符号链接,resolve 会跳到别处)
        _venv_bin = Path(os.path.abspath(_sys.executable)).parent
        os.environ["PATH"] = f"{_venv_bin}{os.pathsep}{os.environ.get('PATH', '')}"

        case_dir = Path(args.case_dir).resolve() if args.case_dir else None
        if not case_dir or not case_dir.exists():
            raise SystemExit(f"case dir not found: {args.case_dir}")
        cfg = RunConfig(api=request_claude_token, use_feedback=args.use_feedback, use_assets=False,
                        engine=args.engine, clean_mode=not args.lecture_panel,
                        resolution=args.resolution,
                        regen_instruction=args.instruction or "",
                        effort_storyboard=args.effort_storyboard, effort_codegen=args.effort_codegen)
        inst = TeachingVideoAgent(idx=0, knowledge_point=case_dir.name, folder=str(case_dir.parent), cfg=cfg)
        stray_dir = inst.output_dir
        inst.output_dir = case_dir
        if stray_dir != case_dir and stray_dir.exists() and not any(stray_dir.iterdir()):
            stray_dir.rmdir()
        try:
            inst.regen_section(args.regen_section)
        except ValueError as e:
            print(f"❌ {e}")
            raise SystemExit(2)
        raise SystemExit(0)

    if args.code_only:
        import sys as _sys

        validate_code_only_args(args)
        check_engine(args.engine)

        from gpt_request import request_claude_token

        # 直接以 venv 解释器启动时 PATH 里没有 manim/ffmpeg,补上
        # (不 resolve:python 是指向 uv 托管解释器的符号链接,resolve 会跳到别处)
        _venv_bin = Path(os.path.abspath(_sys.executable)).parent
        os.environ["PATH"] = f"{_venv_bin}{os.pathsep}{os.environ.get('PATH', '')}"

        case_dir = Path(args.case_dir).resolve() if args.case_dir else None
        if not case_dir or not case_dir.exists():
            raise SystemExit(f"case dir not found: {args.case_dir}")
        cfg = RunConfig(api=request_claude_token, use_feedback=False, use_assets=False,
                        engine=args.engine, clean_mode=not args.lecture_panel,
                        resolution=args.resolution)
        inst = TeachingVideoAgent(idx=0, knowledge_point=case_dir.name, folder=str(case_dir.parent), cfg=cfg)
        stray_dir = inst.output_dir
        inst.output_dir = case_dir
        if stray_dir != case_dir and stray_dir.exists() and not any(stray_dir.iterdir()):
            stray_dir.rmdir()
        try:
            video = inst.code_only_run(force=args.force_code_render)
        except (ValueError, RuntimeError) as e:
            print(f"❌ {e}")
            raise SystemExit(2)
        print(f"✅ [code_only] 无声片: {video}")
        raise SystemExit(0)

    api, folder_name = get_api_and_output(args.API)
    folder = Path(__file__).resolve().parent / "CASES" / f"{args.folder_prefix}_{folder_name}"

    _CFG_PATH = pathlib.Path(__file__).with_name("api_config.json")
    with _CFG_PATH.open("r", encoding="utf-8") as _f:
        _CFG = json.load(_f)
    iconfinder_cfg = _CFG.get("iconfinder", {})
    args.iconfinder_api_key = iconfinder_cfg.get("api_key")
    if args.iconfinder_api_key:
        print(f"Iconfinder API Key: {args.iconfinder_api_key}")
    else:
        print("WARNING: Iconfinder API key not found in config file. Using default (None).")

    if args.knowledge_point:
        print(f"🔄 Single knowledge point mode: {args.knowledge_point}")
        knowledge_points = [args.knowledge_point]
        args.parallel_group_num = 1
    elif args.knowledge_file:
        with open(Path(__file__).resolve().parent / "json_files" / args.knowledge_file, "r", encoding="utf-8") as f:
            knowledge_points = json.load(f)
            if args.max_concepts is not None:
                knowledge_points = knowledge_points[: args.max_concepts]
    else:
        raise ValueError("Must provide --knowledge_point | --knowledge_file")

    cfg = RunConfig(
        api=api,
        iconfinder_api_key=args.iconfinder_api_key,
        use_feedback=args.use_feedback,
        use_assets=args.use_assets,
        max_code_token_length=args.max_code_token_length,
        max_fix_bug_tries=args.max_fix_bug_tries,
        max_regenerate_tries=args.max_regenerate_tries,
        max_feedback_gen_code_tries=args.max_feedback_gen_code_tries,
        max_mllm_fix_bugs_tries=args.max_mllm_fix_bugs_tries,
        feedback_rounds=args.feedback_rounds,
        tts_voice=args.tts_voice,
        script_file=str(args.script_file) if args.script_file else "",
        engine=args.engine,
        resolution=args.resolution,
        max_semantic_rewrites=args.max_semantic_rewrites,
        clean_mode=not args.lecture_panel,
    )

    run_Code2Video(
        knowledge_points,
        folder,
        parallel=args.parallel,
        batch_size=max(1, int(len(knowledge_points) / args.parallel_group_num)),
        max_workers=get_optimal_workers(),
        cfg=cfg,
    )
