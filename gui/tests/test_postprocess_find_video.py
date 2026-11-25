"""postprocess find_section_video 契约:真实分辨率目录 + optimized 兜底。

两起事故:Critic 优化把正片 rename 进 optimized_videos/(agent.py 内部字典
知情,独立进程不知情);分辨率特性锁 15fps 后 720p15/1080p15 目录存在,而
旧探测列表里的 720p30/1080p60 永不存在。kafka(7/9 节优化)与冒烟向量
(1/1)的配音均挂在此。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from postprocess_voice import find_section_video


def _mk(p: Path):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x")


def test_optimized_videos_fallback(tmp_path):
    """正片被 Critic 优化 rename 搬走后,optimized 路径兜底可用。"""
    _mk(tmp_path / "optimized_videos" / "section_1_optimized.mp4")
    assert find_section_video(tmp_path, "section_1") == tmp_path / "optimized_videos" / "section_1_optimized.mp4"


def test_real_resolution_dirs_supported(tmp_path):
    """720p15/1080p15(15fps 锁定的真实目录)必须能命中。"""
    _mk(tmp_path / "media" / "videos" / "section_2" / "720p15" / "Section2Scene.mp4")
    assert find_section_video(tmp_path, "section_2").name == "Section2Scene.mp4"
    _mk(tmp_path / "media" / "videos" / "section_3" / "1080p15" / "Section3Scene.mp4")
    assert find_section_video(tmp_path, "section_3").name == "Section3Scene.mp4"


def test_canonical_wins_over_stale_optimized(tmp_path):
    """retime/regen 重渲后规范路径更新:规范路径优先,optimized 仅兜底。"""
    _mk(tmp_path / "media" / "videos" / "section_1" / "480p15" / "Section1Scene.mp4")
    _mk(tmp_path / "optimized_videos" / "section_1_optimized.mp4")
    got = find_section_video(tmp_path, "section_1")
    assert got == tmp_path / "media" / "videos" / "section_1" / "480p15" / "Section1Scene.mp4"
