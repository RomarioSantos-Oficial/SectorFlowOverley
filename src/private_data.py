from __future__ import annotations

import os
import shutil
from pathlib import Path


PRIVATE_DATA_DIRECTORIES = (
    "online_debug",
    "online_profiles",
    "track_maps",
)


def ensure_private_data_directories(project_root: str | Path) -> tuple[Path, ...]:
    """Cria as pastas locais privadas sem alterar arquivos já existentes."""
    data_root = Path(project_root) / "data"
    directories: list[Path] = []
    for name in PRIVATE_DATA_DIRECTORIES:
        directory = data_root / name
        directory.mkdir(parents=True, exist_ok=True)
        directories.append(directory)
    return tuple(directories)


def clear_online_debug(project_root: str | Path) -> int:
    """Apaga somente o conteúdo temporário de ``data/online_debug``."""
    debug_directory = Path(project_root) / "data" / "online_debug"
    debug_directory.mkdir(parents=True, exist_ok=True)
    removed = 0
    for entry in tuple(debug_directory.iterdir()):
        if entry.is_symlink() or entry.is_file():
            entry.unlink()
        elif entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink(missing_ok=True)
        removed += 1
    return removed


def user_data_directory(project_root: str | Path, name: str) -> Path:
    """Pasta de dados aprendidos do usuario, fora da instalacao.

    Mapas aprendidos, catalogo de veiculos, bandeiras e perfis
    ficavam em ``data/`` dentro da pasta instalada e o instalador
    apaga essa pasta a cada atualizacao: tudo era reaprendido do
    zero. Agora vivem em ``%LOCALAPPDATA%\\SectorFlow\\data`` (como a
    config e o arquivo de voltas); na primeira vez, o conteudo antigo
    da instalacao e copiado, sem apagar a origem.
    """
    base = Path(
        os.environ.get("LOCALAPPDATA")
        or os.environ.get("APPDATA")
        or (Path.home() / "AppData" / "Local")
    )
    destination = base / "SectorFlow" / "data" / name
    destination.mkdir(parents=True, exist_ok=True)
    legacy = Path(project_root) / "data" / name
    try:
        if legacy.is_dir() and legacy.resolve() != destination.resolve():
            for entry in legacy.iterdir():
                target = destination / entry.name
                if target.exists():
                    continue
                if entry.is_dir():
                    shutil.copytree(entry, target)
                elif entry.is_file():
                    shutil.copy2(entry, target)
    except OSError:
        pass
    return destination
