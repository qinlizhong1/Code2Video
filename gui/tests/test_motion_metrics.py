"""B1-2 帧差异常提示契约:静止视频≈0、运动视频显著>0;结果入 alignment.json。

形态(设计文档 B1-2):只落盘提示不打分不重写——类型感知规则等 B2 规划类型产出。
"""
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

AGENT_SRC = (Path(__file__).resolve().parent.parent.parent / "src" / "agent.py").read_text(encoding="utf-8")


def _stepped_video(path: Path, gray_levels=(40, 110, 180)):
    """每秒切换一个恒定灰度级:相邻采样帧直方图完全不重叠(确定性运动代理)。"""
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 15, (160, 90), isColor=True)
    for g in gray_levels:
        frame = np.full((90, 160, 3), g, dtype=np.uint8)
        for _ in range(15):
            vw.write(frame)
    vw.release()


def _static_video(path: Path):
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 15, (160, 90), isColor=True)
    for _ in range(45):
        vw.write(np.full((90, 160, 3), 90, dtype=np.uint8))
    vw.release()


@pytest.fixture(scope="module")
def videos(tmp_path_factory):
    d = tmp_path_factory.mktemp("motion")
    dyn, static = d / "dyn.mp4", d / "static.mp4"
    _stepped_video(dyn)
    _static_video(static)
    return dyn, static


def test_dynamic_video_scores_high_static_low(videos):
    from motion_metrics import line_motion_scores
    dyn, static = videos
    times = [0.5, 1.5, 2.5]
    d_scores = line_motion_scores(str(dyn), times)
    s_scores = line_motion_scores(str(static), times)
    assert all(s >= 0.9 for s in d_scores), d_scores      # 灰度级切换=直方图不重叠
    assert all(s < 0.05 for s in s_scores), s_scores      # 恒定灰度帧差≈0


def test_low_change_lines_reported(videos):
    from motion_metrics import low_change_lines
    assert low_change_lines([0.9, 0.01, 0.8]) == [1]      # 只有持续低变化才算异常


def test_motion_wired_into_alignment():
    """渲染成功路径必须计算 motion 并写入 alignment.json 的 motion 键。"""
    assert "line_motion_scores" in AGENT_SRC and '"motion"' in AGENT_SRC
