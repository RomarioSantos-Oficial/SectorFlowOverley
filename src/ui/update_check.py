"""Verificador de atualização: só avisa, nunca instala sozinho.

Consulta a release mais recente do repositório principal no GitHub com
timeout curto e falha silenciosa (offline, sem release ou resposta inválida
resultam em ``None``). O download/instalação é sempre decisão do usuário.
"""
from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass

from src.version import RELEASES_API_URL, VERSION

_VERSION_RE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")


@dataclass(frozen=True)
class UpdateInfo:
    version: str
    url: str
    notes: str = ""


def parse_version(text: str) -> tuple[int, int, int] | None:
    match = _VERSION_RE.search(str(text or ""))
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3) or 0))


def is_newer(candidate: str, current: str = VERSION) -> bool:
    new = parse_version(candidate)
    old = parse_version(current)
    return bool(new and old and new > old)


def parse_release_payload(payload: object, current: str = VERSION) -> UpdateInfo | None:
    if not isinstance(payload, dict):
        return None
    tag = str(payload.get("tag_name") or payload.get("name") or "")
    parsed = parse_version(tag)
    if not parsed or not is_newer(tag, current):
        return None
    version = ".".join(str(part) for part in parsed)
    url = str(payload.get("html_url") or "")
    notes = str(payload.get("body") or "")[:2000]
    return UpdateInfo(version=version, url=url, notes=notes)


def check_for_update(
    current: str = VERSION,
    url: str = RELEASES_API_URL,
    timeout_s: float = 4.0,
) -> UpdateInfo | None:
    """Retorna a atualização disponível ou None (inclusive offline)."""
    try:
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"SectorFlow/{current}",
            },
        )
        with urllib.request.urlopen(request, timeout=max(0.5, timeout_s)) as response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
    except Exception:
        return None
    return parse_release_payload(payload, current)
