"""Compartilhamento de rede.

Import preguiçoso: a lógica pura (network_share) precisa ser
importável/testável sem PySide6; editor e servidor só carregam Qt
quando alguém pede as classes.
"""
from typing import Any

__all__ = ["UrlEditor", "UrlServerWidget"]


def __getattr__(name: str) -> Any:
    if name == "UrlEditor":
        from .url_editor import UrlEditor

        return UrlEditor
    if name == "UrlServerWidget":
        from .url_server_widget import UrlServerWidget

        return UrlServerWidget
    raise AttributeError(name)
