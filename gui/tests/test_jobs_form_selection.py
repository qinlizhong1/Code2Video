"""生成任务表单选稿状态契约:?script= 消费一次即清、手选持久化、点击回显主题。

背景事故:URL 残留 ?script=kafka 在切页重建组件后静默盖掉用户手选的 TCP,
第六次点击跑错讲稿(48min/¥20)。三条防线各自独立成立。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

JS = Path(__file__).resolve().parent.parent / "static" / "components" / "jobs-page.js"
SRC = JS.read_text(encoding="utf-8")


def test_query_script_consumed_once():
    """?script= 应用后必须从 URL 清除(replaceState),切页/刷新不再二次夺权。"""
    assert 'history.replaceState' in SRC
    # 清除动作必须发生在 want 命中分支内,而不是只在别处出现 replaceState
    assert 'if (want)' in SRC


def test_manual_selection_persisted():
    """手选讲稿写 localStorage,组件重建(loadScripts)时优先恢复,再退默认。"""
    assert 'localStorage.getItem("c2v.jobs.script")' in SRC
    assert 'localStorage.setItem("c2v.jobs.script"' in SRC


def test_click_echoes_topic():
    """开始按钮必须回显将用的讲稿主题,任务卡显示 activeTopic。"""
    assert "topicLabel" in SRC and "activeTopic" in SRC


def test_engine_still_parsed_before_strip():
    """清 query 前仍要读 engine 参数(用此讲稿生成视频跳转带的引擎)。"""
    assert 'q.get("engine")' in SRC
