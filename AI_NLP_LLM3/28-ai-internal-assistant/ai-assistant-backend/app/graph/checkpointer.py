from __future__ import annotations

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver


def get_checkpointer() -> BaseCheckpointSaver:
    """Quay lại checkpointer cục bộ trong bộ nhớ cho phát triển.

    Giai đoạn Production có thể hoán đổi để lưu trên Postgres trong khi vẫn duy trì mối liên quan graph API và ngữ cảnh (semantics).
    """

    return MemorySaver()
