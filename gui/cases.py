"""CASES directory scanning for the library page."""

import json
import subprocess
from pathlib import Path


def _ffprobe_duration(path: Path) -> float | None:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=10,
        ).stdout.strip()
        return float(out)
    except Exception:
        return None


def _find_final_video(case: Path) -> Path | None:
    finals = sorted(case.glob("*_voiced_subbed.mp4"))
    if finals:
        return finals[0]
    merged = sorted(case.glob("*.mp4"))
    return merged[0] if merged else None


def _find_section_video(case: Path, section_id: str) -> Path | None:
    scene = f"{section_id.title().replace('_', '')}Scene.mp4"
    for quality in ("480p15", "720p30", "1080p60"):
        p = case / "media" / "videos" / section_id / quality / scene
        if p.exists():
            return p
    return None


def list_cases(cases_root: Path) -> list:
    cases_root = Path(cases_root)
    if not cases_root.exists():
        return []
    items = []
    for prefix_dir in sorted(p for p in cases_root.iterdir() if p.is_dir()):
        for case in sorted(p for p in prefix_dir.iterdir() if p.is_dir()):
            # 假 case 过滤:无任何 case 标记文件的工作子目录(voice_work/__pycache__/media)不列
            if not any((case / f).exists() for f in
                       ("storyboard.json", "narration_script.json", "outline.json")) \
                    and not list(case.glob("section_*.py")) and not list(case.glob("section_*.tsx")):
                continue
            item = {
                "prefix": prefix_dir.name,
                "dir_name": case.name,
                "path": str(case),
                "mtime": case.stat().st_mtime,
                "topic": case.name,
                "sections": 0,
                "final_video": None,
                "duration": None,
            }
            outline = case / "outline.json"
            if outline.exists():
                try:
                    item["topic"] = json.loads(outline.read_text(encoding="utf-8")).get("topic", case.name)
                except json.JSONDecodeError:
                    pass
            storyboard = case / "storyboard.json"
            if storyboard.exists():
                try:
                    item["sections"] = len(json.loads(storyboard.read_text(encoding="utf-8"))["sections"])
                except (json.JSONDecodeError, KeyError):
                    pass
            final = _find_final_video(case)
            if final:
                item["final_video"] = str(final)
                item["duration"] = _ffprobe_duration(final)
            item["alignment_score"], item["alignment_rewrites"] = _alignment_summary(case)
            item["engine"] = _detect_engine(case)
            items.append(item)
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return items


def _section_lines(case: Path, section_id: str) -> list:
    """审核/语义用行文本:讲稿优先,退 storyboard 要点。"""
    ns = case / "narration_script.json"
    if ns.exists():
        for sec in json.loads(ns.read_text(encoding="utf-8"))["sections"]:
            if sec["id"] == section_id:
                return sec.get("lines", [])
    sb = case / "storyboard.json"
    if sb.exists():
        for sec in json.loads(sb.read_text(encoding="utf-8"))["sections"]:
            if sec["id"] == section_id:
                return sec.get("lecture_lines", [])
    return []


def extract_review_frames(case: Path, section_id: str) -> list:
    """逐行中点抽帧(人工审核用,全量行,不受 VLM 5 图限制)。"""
    import cv2

    case = Path(case)
    lines = _section_lines(case, section_id)
    video = _find_section_video(case, section_id)
    if not lines or not video:
        return []
    duration = _ffprobe_duration(video) or 1.0
    out_dir = case / "review" / section_id
    out_dir.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 15
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    rel_root = case.parent.parent.name  # CASES
    rows = []
    for i, line in enumerate(lines):
        t = (i + 0.5) * duration / len(lines)
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(int(t * fps), total - 1))
        ok, frame = cap.read()
        if not ok:
            continue
        p = out_dir / f"frame_{i}.png"
        cv2.imwrite(str(p), frame)
        rows.append({
            "i": i,
            "line": line,
            "t": round(t, 2),
            "frame_rel": f"{case.parent.name}/{case.name}/review/{section_id}/frame_{i}.png",
        })
    cap.release()
    return rows


def _detect_engine(case: Path) -> str | None:
    """从产物反推渲染引擎:.tsx=remotion;.py 含 bpy=blender,含 manim=manim。"""
    code = sorted(case.glob("section_*"))
    if any(p.suffix == ".tsx" for p in code):
        return "remotion"
    py = next((p for p in code if p.suffix == ".py"), None)
    if not py:
        return None
    try:
        src = py.read_text(encoding="utf-8")
    except Exception:
        return None
    if "bpy" in src or "blender_base" in src:
        return "blender"
    if "manim" in src:
        return "manim"
    return None


def _alignment_summary(case: Path):
    p = case / "alignment.json"
    if not p.exists():
        return None, None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None, None
    checked = sum(v.get("checked", 0) for v in data.values() if isinstance(v, dict))
    matched = sum(v.get("matched", 0) for v in data.values() if isinstance(v, dict))
    rewrites = sum(v.get("rewrites", 0) for v in data.values() if isinstance(v, dict))
    score = round(matched / checked, 3) if checked else None
    return score, rewrites


def case_detail(case: Path) -> dict:
    case = Path(case)
    sb_path = case / "storyboard.json"
    # 无 storyboard(未渲染/未绑定的 code_only case):详情给空节,不 500
    storyboard = json.loads(sb_path.read_text(encoding="utf-8")) if sb_path.exists() else {"sections": []}
    narration = {}
    ns = case / "narration_script.json"
    if ns.exists():
        for sec in json.loads(ns.read_text(encoding="utf-8"))["sections"]:
            narration[sec["id"]] = sec.get("lines", [])

    sections = []
    for sec in storyboard["sections"]:
        sections.append({
            "id": sec["id"],
            "title": sec["title"],
            "lines": narration.get(sec["id"]) or sec.get("lecture_lines", []),
            "animations": sec.get("animations", []),
            "review_status": sec.get("review_status", "pending"),
            "video": str(_find_section_video(case, sec["id"])) if _find_section_video(case, sec["id"]) else None,
        })

    srts = sorted(case.glob("*.zh.srt"))
    final = _find_final_video(case)
    return {
        "path": str(case),
        "topic": json.loads((case / "outline.json").read_text(encoding="utf-8")).get("topic", case.name)
        if (case / "outline.json").exists() else case.name,
        "engine": _detect_engine(case),
        "sections": sections,
        "srt": str(srts[0]) if srts else None,
        "final_video": str(final) if final else None,
        "duration": _ffprobe_duration(final) if final else None,
    }
