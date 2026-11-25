"""B4 组件库契约:manim 五组件入内联基座+prompt 文档;Remotion 三组件入骨架+API_DOC。

不重复建设:层级类 StackedLayers 已有(Remotion)、队列类 BufferQueue 已有,
线程池=队列+拓扑组合,均不加新件。设计文档 §5。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

ROOT = Path(__file__).resolve().parent.parent.parent
BASE = (ROOT / "prompts" / "base_class.py").read_text(encoding="utf-8")
STAGE3 = (ROOT / "prompts" / "stage3.py").read_text(encoding="utf-8")
SKELETON = (ROOT / "src" / "remotion" / "src" / "skeleton.tsx").read_text(encoding="utf-8")
STAGE3R = (ROOT / "prompts" / "stage3_remotion.py").read_text(encoding="utf-8")


def test_manim_base_has_cs_components():
    for name in ("def node_box", "def packet", "def send_packet", "def level_stack", "def array_bars"):
        assert name in BASE, name


def test_manim_prompt_documents_components():
    for name in ("node_box", "send_packet", "level_stack", "array_bars"):
        assert name in STAGE3, name


def test_remotion_skeleton_has_new_components():
    for name in ("SequenceDiagram", "ArrayBars", "TreeLayout"):
        assert f"export const {name}" in SKELETON, name


def test_remotion_api_doc_documents_components():
    for name in ("SequenceDiagram", "ArrayBars", "TreeLayout"):
        assert name in STAGE3R, name


def test_no_duplicate_component_families():
    """层级/队列已有组件,不得再造(MemoryHierarchy/WorkerPool 等属重复)。"""
    assert "MemoryHierarchy" not in SKELETON and "WorkerPool" not in SKELETON
