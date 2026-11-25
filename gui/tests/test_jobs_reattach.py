"""切页回连契约:挂接不挑 kind、历史任务可点开回放、代码工作台回查 code_only。

背景:切 Tab 销毁组件后,code_only/retime 不在挂接白名单,历史列表行又无点击
入口,任务一旦离开页面就"再也点不进去"。三条修复各自独立成立。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

COMP = Path(__file__).resolve().parent.parent / "static" / "components"
JOBS = (COMP / "jobs-page.js").read_text(encoding="utf-8")
MANUAL = (COMP / "manual-page.js").read_text(encoding="utf-8")


def test_reattach_not_kind_filtered():
    """挂接只认 running,不再按 kind 白名单挑(code_only/retime 同样挂回)。"""
    assert '["pipeline", "postprocess", "regen"]' not in JOBS


def test_history_row_clickable():
    """历史任务行绑定 openJob 打开卡片;取消按钮 stopPropagation 防止误触打开。"""
    assert '@click="openJob(j.id)"' in JOBS
    assert '@click.stop="cancelId(j.id)"' in JOBS


def test_poll_chain_scoped_to_id():
    """pollStatus 以 id 为参:切换查看其它任务后旧轮询链自杀,不再重复拉取。"""
    assert "pollStatus(id)" in JOBS


def test_manual_reattaches_code_only():
    """代码工作台挂载时回查运行中的 code_only 任务,恢复进度显示。"""
    assert "reattachJob" in MANUAL and 'kind === "code_only"' in MANUAL
