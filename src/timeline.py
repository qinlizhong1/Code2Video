"""统一音画时间轴工件:case 目录 timeline.json 的构建/校验/合并。

纯函数、stdlib only(管线代码不依赖 pydantic)。时间轴记录的是「预算真相」——
由 TTS 实测时长换算的逐行帧窗,渲染与审核据此对齐。
"""

import json
from pathlib import Path

ENGINES = ("manim", "blender", "remotion")
RESOLUTION = "854x480"


def scene_entry(scene_id: str, title: str, lines: list, line_frames: list,
                frame_end: int, video: str | None = None, manual: bool = False) -> dict:
    fps_hint = 15  # 仅用于 windows 的秒换算展示;权威 fps 在 timeline 顶层
    acc = 0
    windows = []
    for f in line_frames:
        windows.append({
            "start_frame": acc, "end_frame": acc + f,
            "start_s": round(acc / fps_hint, 2), "end_s": round((acc + f) / fps_hint, 2),
        })
        acc += f
    return {
        "scene_id": scene_id, "title": title, "lines": list(lines),
        "line_frames": list(line_frames), "frame_end": frame_end,
        "windows": windows, "video": video, "manual": manual,
    }


def build_timeline(engine: str, fps: int, scenes: list) -> dict:
    return {"engine": engine, "fps": fps, "resolution": RESOLUTION, "scenes": list(scenes)}


def validate_timeline(t: dict) -> list:
    violations = []
    if t.get("engine") not in ENGINES:
        violations.append(f"engine 非法: {t.get('engine')!r}(允许 {ENGINES})")
    if not isinstance(t.get("fps"), int) or t.get("fps", 0) <= 0:
        violations.append(f"fps 非法: {t.get('fps')!r}")
    seen = set()
    for s in t.get("scenes", []):
        sid = s.get("scene_id")
        if sid in seen:
            violations.append(f"scene_id 重复: {sid}")
        seen.add(sid)
        lines = s.get("lines") or []
        frames = s.get("line_frames") or []
        if not lines:
            violations.append(f"{sid}: lines 为空")
        if len(frames) != len(lines):
            violations.append(f"{sid}: line_frames 数({len(frames)})与行数({len(lines)})不一致")
            continue
        if any(f < 1 for f in frames):
            violations.append(f"{sid}: 存在 <1 的帧数 {frames}")
        if sum(frames) > s.get("frame_end", 0):
            violations.append(f"{sid}: 帧数之和({sum(frames)})超过 frame_end({s.get('frame_end')})")
        acc = 0
        for f in frames:
            if acc >= acc + f:
                violations.append(f"{sid}: 窗口不递增(start={acc}, end={acc + f})")
            acc += f
        if frames and acc > s.get("frame_end", 0):
            violations.append(f"{sid}: 末窗越界({acc} > frame_end={s.get('frame_end')})")
    return violations


def merge_scene(timeline_path: Path, engine: str, fps: int, scene: dict) -> None:
    """按 scene_id 替换或追加后整体校验落盘;违规抛 RuntimeError。"""
    timeline_path = Path(timeline_path)
    if timeline_path.exists():
        try:
            data = json.loads(timeline_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = build_timeline(engine, fps, [])
    else:
        data = build_timeline(engine, fps, [])
    sid = scene["scene_id"]
    scenes = data.get("scenes", [])
    for i, s in enumerate(scenes):
        if s.get("scene_id") == sid:
            # 音频实测三键与渲染无关(retime/regen 不改音频),替换时保留
            for k in ("audio_actual", "words", "visual_actual_s"):
                if k in s and k not in scene:
                    scene[k] = s[k]
            scenes[i] = scene  # 原地替换,保持播放顺序
            break
    else:
        scenes.append(scene)
    data["engine"], data["fps"], data["scenes"] = engine, fps, scenes
    violations = validate_timeline(data)
    if violations:
        raise RuntimeError("timeline 校验失败: " + "; ".join(violations))
    timeline_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_overrides(case_dir) -> dict:
    p = Path(case_dir) / "timeline_overrides.json"
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def save_override(case_dir, section_id: str, line_frames: list, n_lines: int, note: str = "") -> None:
    """人工时间调整层:独立文件,regen/retime 不清;行数不符拒绝。"""
    if len(line_frames) != n_lines:
        raise ValueError(f"override 行数({len(line_frames)})与讲稿行数({n_lines})不一致")
    p = Path(case_dir) / "timeline_overrides.json"
    data = load_overrides(case_dir)
    data[section_id] = {"line_frames": [int(f) for f in line_frames], "note": note}
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def record_audio_actual(timeline_path, scene_id: str, per_line: list, final_s: float,
                        words: list | None = None) -> bool:
    """配音后回写语音实测(per_line=[(start_s,end_s)] 全片/全节坐标)与成片时长。"""
    timeline_path = Path(timeline_path)
    if not timeline_path.exists():
        return False
    try:
        data = json.loads(timeline_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    for s in data.get("scenes", []):
        if s.get("scene_id") == scene_id:
            s["audio_actual"] = [
                {"start_s": round(a, 2), "end_s": round(b, 2), "dur_s": round(b - a, 2)}
                for a, b in per_line
            ]
            s["visual_actual_s"] = round(float(final_s), 2)
            if words is not None:
                s["words"] = words
            timeline_path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                     encoding="utf-8")
            return True
    return False
