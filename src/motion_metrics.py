"""画面变化率(异常提示,不评分):相邻行采样帧的灰度直方图 Bhattacharyya 距离。

设计约束(B1-2,呼应需求补充第 5 条):静态画面≠低质量(复杂架构图保持静态
可能更有利理解),故只落盘提示、不参与评分与自动重写;分镜类型感知规则待
B2 规划阶段产出 shot_type 后再建。
"""
import cv2


def _frame_at(path: str, t: float):
    cap = cv2.VideoCapture(path)
    try:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
        ok, frame = cap.read()
        return frame if ok else None
    finally:
        cap.release()


def line_motion_scores(video_path: str, times: list) -> list:
    """相邻采样帧差异(0=完全相同,1=直方图完全不重叠)。times=各行采样时刻(秒)。"""
    frames = [f for f in (_frame_at(video_path, t) for t in times) if f is not None]
    scores = []
    for a, b in zip(frames, frames[1:]):
        ha = cv2.calcHist([cv2.cvtColor(a, cv2.COLOR_BGR2GRAY)], [0], None, [64], [0, 256])
        hb = cv2.calcHist([cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)], [0], None, [64], [0, 256])
        cv2.normalize(ha, ha)
        cv2.normalize(hb, hb)
        scores.append(float(cv2.compareHist(ha, hb, cv2.HISTCMP_BHATTACHARYYA)))
    return scores


def low_change_lines(scores: list, floor: float = 0.05) -> list:
    """持续低变化的采样区间序号(仅提示用)。"""
    return [i for i, s in enumerate(scores) if s < floor]
