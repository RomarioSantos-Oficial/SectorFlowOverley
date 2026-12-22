"""Gera os assets visuais do aplicativo e do instalador.

Fonte única: ``src/ui/app_icon_image.py`` — símbolo monocromático
branco sobre fundo escuro, bordas arredondadas e cantos transparentes,
escolhido por Joana em 2026-12-22.

Gera:
  - images/logo/AppIcon.png (mestre 512x512 do aplicativo)
  - images/logo/Logo.ico (atalho, executável, instalador e
    desinstalador; tamanhos Windows de 16 a 256 px)
  - images/logo/Logo.bmp (164x314 para Inno Setup small image)

Executar: python build/create_installer_assets.py
"""

from __future__ import annotations

import importlib.util
import io
import os
import sys

from PIL import Image

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGO_DIR = os.path.join(PROJECT_ROOT, "images", "logo")


def _load_app_icon_module():
    path = os.path.join(PROJECT_ROOT, "src", "ui", "app_icon_image.py")
    spec = importlib.util.spec_from_file_location("sectorflow_app_icon", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Não foi possível carregar o ícone: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_app_icon() -> Image.Image:
    module = _load_app_icon_module()
    icon = Image.open(io.BytesIO(module.app_icon_png_bytes())).convert("RGBA")
    if icon.size != (512, 512):
        raise RuntimeError(f"Ícone mestre deve ser 512x512, veio {icon.size}")
    return icon


def create_png(icon: Image.Image) -> str:
    os.makedirs(LOGO_DIR, exist_ok=True)
    output_path = os.path.join(LOGO_DIR, "AppIcon.png")
    icon.save(output_path, format="PNG", optimize=True)
    print(f"[OK] PNG do aplicativo criado: {output_path}")
    return output_path


def create_ico(icon: Image.Image) -> str:
    """ICO multirresolução para atalho, exe, instalador e bandeja."""
    module = _load_app_icon_module()
    sizes = [(size, size) for size in module.APP_ICON_SIZES]
    output_path = os.path.join(LOGO_DIR, "Logo.ico")
    icon.save(output_path, format="ICO", sizes=sizes)
    print(f"[OK] ICO multirresolução criado: {output_path} {sizes}")
    return output_path


def create_bmp(icon: Image.Image) -> str:
    """BMP 164x314 do assistente, com o mesmo ícone sobre fundo escuro."""
    canvas = Image.new("RGB", (164, 314), (35, 35, 35))
    badge = icon.resize((132, 132), Image.LANCZOS)
    canvas.paste(badge, ((164 - 132) // 2, 28), badge)
    output_path = os.path.join(LOGO_DIR, "Logo.bmp")
    canvas.save(output_path, format="BMP")
    print(f"[OK] BMP criado: {output_path}")
    return output_path


def create_installer_assets() -> None:
    icon = load_app_icon()
    create_png(icon)
    create_ico(icon)
    create_bmp(icon)


if __name__ == "__main__":
    create_installer_assets()
    print("\nAssets do aplicativo e do instalador gerados com sucesso!")
