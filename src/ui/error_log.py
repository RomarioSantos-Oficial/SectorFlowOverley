"""Log de erros geral do programa: arquivo rotativo simples.

Quando algo quebra (excecao nao tratada no processo principal ou num
widget isolado, processo isolado que caiu, religamento do vigia), o
motivo vai para ``SectorFlow/logs/sectorflow.log`` ao lado da
configuracao do usuario, com rotacao por tamanho para nunca crescer
sem limite. Nunca levanta excecao nem trava a interface: se o arquivo
nao puder ser aberto/escrito, o log vira um no-op silencioso.
"""
from __future__ import annotations

import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

LOGGER_NAME = "sectorflow"
MAX_BYTES = 512 * 1024
BACKUP_COUNT = 3

_logger: logging.Logger | None = None
_logger_path: Path | None = None
_hooks_installed = False


def default_log_path() -> Path:
    base = (
        os.environ.get("LOCALAPPDATA")
        or os.environ.get("APPDATA")
        or str(Path.home() / "AppData" / "Local")
        if os.name == "nt"
        else str(Path.home() / ".local" / "share")
    )
    return Path(base) / "SectorFlow" / "logs" / "sectorflow.log"


def get_error_logger(path: str | Path | None = None) -> logging.Logger:
    """Logger rotativo unico; falha de arquivo vira NullHandler."""
    global _logger, _logger_path
    target = Path(path) if path is not None else default_log_path()
    if _logger is not None and _logger_path == target:
        return _logger
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        try:
            handler.close()
        except Exception:
            pass
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        handler: logging.Handler = RotatingFileHandler(
            target,
            maxBytes=MAX_BYTES,
            backupCount=BACKUP_COUNT,
            encoding="utf-8",
        )
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s %(levelname)s %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
    except Exception:
        handler = logging.NullHandler()
    logger.addHandler(handler)
    _logger = logger
    _logger_path = target
    return logger


def log_event(message: str, *, path: str | Path | None = None) -> None:
    try:
        get_error_logger(path).info(str(message))
    except Exception:
        pass


def log_error(
    context: str,
    exc: BaseException | None = None,
    *,
    path: str | Path | None = None,
) -> None:
    """Registra o erro com traceback quando houver excecao."""
    try:
        logger = get_error_logger(path)
        if exc is not None:
            logger.error(
                "%s: %s: %s",
                context,
                type(exc).__name__,
                exc,
                exc_info=(type(exc), exc, exc.__traceback__),
            )
        else:
            logger.error("%s", context)
    except Exception:
        pass


def install_global_error_logging(
    path: str | Path | None = None,
) -> None:
    """Excecao nao tratada (principal ou thread) vai para o log.

    Encadeia o hook anterior: o comportamento de antes (imprimir no
    console, Qt continuar apos excecao em slot) nao muda, so ganha o
    registro em arquivo com o motivo.
    """
    global _hooks_installed
    get_error_logger(path)
    if _hooks_installed:
        return
    _hooks_installed = True
    previous_hook = sys.excepthook

    def _hook(exc_type: Any, exc: Any, tb: Any) -> None:
        try:
            get_error_logger(path).error(
                "excecao nao tratada",
                exc_info=(exc_type, exc, tb),
            )
        except Exception:
            pass
        try:
            previous_hook(exc_type, exc, tb)
        except Exception:
            pass

    sys.excepthook = _hook
    previous_thread_hook = threading.excepthook

    def _thread_hook(args: Any) -> None:
        try:
            get_error_logger(path).error(
                "excecao nao tratada em thread %s",
                getattr(args.thread, "name", "?"),
                exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
            )
        except Exception:
            pass
        try:
            previous_thread_hook(args)
        except Exception:
            pass

    threading.excepthook = _thread_hook
