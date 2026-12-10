"""Verificador de atualização: só avisa, nunca instala sozinho.

Consulta as duas fontes públicas onde as atualizações são publicadas —
releases do GitHub do repositório principal e página de updates do
Overtake — com timeout curto e falha silenciosa (offline, sem release
ou resposta inválida resultam em ``None``). Mostra a maior versão
encontrada e de onde veio. O download/instalação é sempre decisão do
usuário.
"""
from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass

from src.version import OVERTAKE_UPDATES_URL, RELEASES_API_URL, VERSION

_VERSION_RE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")

# Contextos em que uma versão na página do Overtake (XenForo) é a versão
# de uma atualização publicada, e não uma data, preço ou número solto:
# "Version 1.3.0", título de update ">v1.3.0<", JSON-LD softwareVersion.
_OVERTAKE_PATTERNS = (
    re.compile(r"softwareVersion\"\s*:\s*\"v?(\d+\.\d+(?:\.\d+)?)\"", re.I),
    re.compile(r"\bversion\s*:?\s*v?(\d+\.\d+(?:\.\d+)?)\b", re.I),
    re.compile(r">\s*v?(\d+\.\d+\.\d+)\s*<"),
)


@dataclass(frozen=True)
class UpdateInfo:
    version: str
    url: str
    notes: str = ""
    source: str = "GitHub"


def parse_version(text: str) -> tuple[int, int, int] | None:
    match = _VERSION_RE.search(str(text or ""))
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3) or 0))


def is_newer(candidate: str, current: str = VERSION) -> bool:
    new = parse_version(candidate)
    old = parse_version(current)
    return bool(new and old and new > old)


def _info(version_text: str, url: str, source: str, notes: str = "") -> UpdateInfo:
    parsed = parse_version(version_text) or (0, 0, 0)
    return UpdateInfo(
        version=".".join(str(part) for part in parsed),
        url=url,
        notes=notes,
        source=source,
    )


def parse_release_payload(payload: object, current: str = VERSION) -> UpdateInfo | None:
    if not isinstance(payload, dict):
        return None
    if payload.get("draft") or payload.get("prerelease"):
        return None
    tag = str(payload.get("tag_name") or payload.get("name") or "")
    parsed = parse_version(tag)
    if not parsed or not is_newer(tag, current):
        return None
    url = str(payload.get("html_url") or "")
    notes = str(payload.get("body") or "")[:2000]
    return _info(tag, url, "GitHub", notes)


def parse_overtake_html(
    html: str, current: str = VERSION, url: str = OVERTAKE_UPDATES_URL
) -> UpdateInfo | None:
    """Maior versão de atualização publicada na página do Overtake."""
    best: tuple[int, int, int] | None = None
    for pattern in _OVERTAKE_PATTERNS:
        for match in pattern.finditer(str(html or "")):
            parsed = parse_version(match.group(1))
            if parsed and (best is None or parsed > best):
                best = parsed
    if best is None or not is_newer(".".join(map(str, best)), current):
        return None
    return _info(".".join(map(str, best)), url, "Overtake")


def pick_newest(infos: list[UpdateInfo | None]) -> UpdateInfo | None:
    found = [info for info in infos if info is not None]
    if not found:
        return None
    return max(found, key=lambda info: parse_version(info.version) or (0, 0, 0))


def _fetch(url: str, current: str, timeout_s: float, accept: str) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"Accept": accept, "User-Agent": f"SectorFlow/{current}"},
    )
    with urllib.request.urlopen(request, timeout=max(0.5, timeout_s)) as response:
        return response.read(512_000)


def check_github(current: str = VERSION, timeout_s: float = 4.0) -> UpdateInfo | None:
    try:
        payload = json.loads(
            _fetch(RELEASES_API_URL, current, timeout_s,
                   "application/vnd.github+json").decode("utf-8", "replace")
        )
    except Exception:
        return None
    return parse_release_payload(payload, current)


def check_overtake(current: str = VERSION, timeout_s: float = 4.0) -> UpdateInfo | None:
    try:
        html = _fetch(OVERTAKE_UPDATES_URL, current, timeout_s,
                      "text/html").decode("utf-8", "replace")
    except Exception:
        return None
    return parse_overtake_html(html, current)


def check_for_update(
    current: str = VERSION,
    url: str = RELEASES_API_URL,
    timeout_s: float = 4.0,
) -> UpdateInfo | None:
    """Maior atualização das duas fontes, ou None (inclusive offline)."""
    return pick_newest([
        check_github(current, timeout_s),
        check_overtake(current, timeout_s),
    ])
