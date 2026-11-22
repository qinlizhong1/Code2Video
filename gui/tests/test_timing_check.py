"""时间检查:时长偏差 + 冻结帧(确定性,cv2/ffprobe,不进 VLM)。"""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from agent import check_section_timing


@pytest.fixture(scope="module")
def moving_video(tmp_path_factory):
    p = tmp_path_factory.mktemp("tv") / "moving.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", "testsrc=duration=6:size=320x180:rate=15", "-pix_fmt", "yuv420p", str(p)],
                   check=True)
    return str(p)


@pytest.fixture(scope="module")
def static_video(tmp_path_factory):
    p = tmp_path_factory.mktemp("tv") / "static.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", "color=c=red:size=320x180:rate=15:duration=6",
                    "-pix_fmt", "yuv420p", str(p)], check=True)
    return str(p)


def test_duration_mismatch_fails(moving_video):
    r = check_section_timing(moving_video, [15, 15], fps=15)   # 预算 2s,实测 6s
    assert r["ok"] is False and abs(r["actual_s"] - 6.0) < 0.3


def test_duration_match_passes(moving_video):
    r = check_section_timing(moving_video, [45, 45], fps=15)   # 预算 6s
    assert r["ok"] is True and r["frozen"] == []


def test_static_video_reports_frozen(static_video):
    r = check_section_timing(static_video, [45, 45], fps=15)   # 时长匹配但画面全静
    assert sorted(r["frozen"]) == [0, 1]


def test_frozen_check_covers_all_lines(monkeypatch):
    """A2:冻结检测须全行覆盖(旧实现采样 ≤5 行,长节漏检「该行没动画」)。"""
    import numpy as np
    import agent as a

    class FakeCap:
        def __init__(self, p): self.total = 100
        def get(self, prop): return self.total if prop == cv2.CAP_PROP_FRAME_COUNT else 15
        def set(self, prop, f): pass
        def read(self): return True, np.zeros((480, 854, 3), np.uint8)   # 全程同一帧
        def release(self): pass

    import cv2
    monkeypatch.setattr(cv2, "VideoCapture", lambda p: FakeCap(p))
    monkeypatch.setattr(a, "ffprobe_duration", lambda p: 8.0)
    r = a.check_section_timing("/tmp/v.mp4", [15] * 8)     # 8 行,旧采样只查 5 行
    assert r["frozen"] == list(range(8))                    # 全行冻结须全检出


def test_late_animation_not_false_frozen(monkeypatch):
    """B2:动画发生在窗内后半段时,旧采样(窗首 vs 窗首+25%)两帧都在动画前 → 误报冻结;
    窗首 vs 窗尾采样应正确判定「该行有动画」。"""
    import numpy as np
    import cv2
    import agent as a

    class FakeCap:
        def __init__(self, p):
            self.pos = 0; self.total = 30
        def get(self, prop): return self.total if prop == cv2.CAP_PROP_FRAME_COUNT else 15
        def set(self, prop, f): self.pos = int(f)
        def read(self):
            v = 100 if self.pos < 7 else (150 if self.pos < 22 else 200)
            return True, np.full((480, 854, 3), v, np.uint8)
        def release(self): pass

    monkeypatch.setattr(cv2, "VideoCapture", lambda p: FakeCap(p))
    monkeypatch.setattr(a, "ffprobe_duration", lambda p: 2.0)
    # 两行各 15 帧;行 2 的动画在其窗口后半段(22-30)——旧采样两帧都在 22 前 → 误报冻结
    r = a.check_section_timing("/tmp/v.mp4", [15, 15], fps=15)
    assert r["frozen"] == []                                    # 后半段动画不应误报
