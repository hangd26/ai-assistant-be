"""Ticket workflow graph package."""

__all__ = ["graph"]


def __getattr__(name: str):
    if name == "graph":
        from .graph import graph

        return graph
    raise AttributeError(name)


from app.models.chat import ChatMessage

__all__ = [..., "ChatMessage"]