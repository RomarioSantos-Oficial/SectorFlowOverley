"""Logica pura do compartilhamento de rede (sem Qt).

Estado ligado/desligado, deteccao do IP atual da rede local, link do
painel, diagnostico guiado e QR code gerado localmente. Separado do
editor para poder ser testado sem PySide6 e para o link nunca sair de
um IP velho salvo na configuracao.
"""
from __future__ import annotations

import http.client
import subprocess
import sys
import ipaddress
import socket
from typing import Any, Callable, Iterable

from src.widget.base.config_defaults import config_bool

DEFAULT_PORT = 8765


def sharing_enabled(config: dict[str, Any]) -> bool:
    """Estado real do compartilhamento: so a chave ``enabled`` manda.

    Texto salvo (``"false"``/``"true"``) e lido como booleano, igual ao
    servidor, para o editor nunca mostrar LIGADO com o servidor parado.
    """
    return config_bool(config.get("enabled", False), False)


def _is_private_lan(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return bool(ip.is_private and not ip.is_loopback and not ip.is_link_local)


def rank_hosts(addresses: Iterable[str]) -> list[str]:
    """Ordena IPs candidatos: rede local privada primeiro.

    Adaptadores virtuais (Hyper-V/VMware costumam usar 172.x) ficam
    atras do Wi-Fi/cabo tipico 192.168.x; loopback/link-local fora.
    A ordem de descoberta e preservada dentro de cada grupo.
    """
    seen: list[str] = []
    for address in addresses:
        value = str(address).strip()
        if not value or value in seen:
            continue
        try:
            ip = ipaddress.ip_address(value)
        except ValueError:
            continue
        if ip.is_loopback or ip.is_link_local or ip.is_unspecified:
            continue
        seen.append(value)

    def rank(address: str) -> int:
        if address.startswith("192.168."):
            return 0
        if address.startswith("10."):
            return 1
        if _is_private_lan(address):
            return 2
        return 3

    return sorted(seen, key=rank)


def detect_network_hosts(
    *,
    route_probe: Callable[[], str] | None = None,
    hostname_addresses: Callable[[], Iterable[str]] | None = None,
) -> list[str]:
    """IP(s) atuais da rede local, detectados na hora da chamada.

    Nunca le IP salvo em configuracao: se o roteador trocou o IP do PC,
    o link exibido acompanha. O IP da rota de saida ativa (Wi-Fi/cabo
    em uso) vem primeiro; os demais enderecos do host sao alternativas.
    """
    discovered: list[str] = []

    def probe_route() -> str:
        # Connect UDP nao envia dados; pede ao sistema o endereco da
        # rota de saida ativa, evitando priorizar adaptador virtual.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))
            return str(probe.getsockname()[0])

    def probe_hostname() -> list[str]:
        found: list[str] = []
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(str(info[4][0]))
        found.extend(socket.gethostbyname_ex(socket.gethostname())[2])
        return found

    try:
        discovered.append((route_probe or probe_route)())
    except OSError:
        pass
    try:
        discovered.extend((hostname_addresses or probe_hostname)())
    except OSError:
        pass
    ranked = rank_hosts(discovered)
    if not ranked:
        return ["127.0.0.1"]
    # Rota ativa primeiro quando ela e um IP de rede local valido.
    if discovered and discovered[0] in ranked and _is_private_lan(discovered[0]):
        ranked.remove(discovered[0])
        ranked.insert(0, discovered[0])
    return ranked


def dashboard_url(config: dict[str, Any], hosts: list[str] | None = None) -> str:
    port = _safe_port(config.get("port", DEFAULT_PORT))
    candidates = hosts if hosts else detect_network_hosts()
    return f"http://{candidates[0]}:{port}/"


def widget_url(
    config: dict[str, Any], widget_id: str, hosts: list[str] | None = None
) -> str:
    """Link direto de um widget, para colar no navegador/OBS.

    Mesmo IP atual e porta configurada do painel: se o roteador
    trocar o IP do PC ou a porta mudar no editor, o link acompanha.
    """
    port = _safe_port(config.get("port", DEFAULT_PORT))
    candidates = hosts if hosts else detect_network_hosts()
    return f"http://{candidates[0]}:{port}/widget/{widget_id}"


PRIVACY_SCREEN_PATH = "/privacy-screen"


def privacy_url(config: dict[str, Any], hosts: list[str] | None = None) -> str:
    """Link direto da tela de protecao, para colar no navegador/OBS.

    Fonte separada que mostra so a imagem de protecao no modo
    escolhido, nunca setup/telemetria. Mesmo IP atual e porta
    configurada do painel e dos widgets.
    """
    port = _safe_port(config.get("port", DEFAULT_PORT))
    candidates = hosts if hosts else detect_network_hosts()
    return f"http://{candidates[0]}:{port}{PRIVACY_SCREEN_PATH}"


def _alphabetical_key(name: str) -> str:
    # Ordem alfabetica pelo nome exibido, sem acento nem caixa
    # atrapalhando (ex.: "Água" junto dos A, "delta" junto dos D).
    import unicodedata

    decomposed = unicodedata.normalize("NFKD", str(name or ""))
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return plain.casefold()


def sorted_widget_ids(
    widget_ids: Iterable[str], labels: dict[str, str] | None = None
) -> list[str]:
    """Widgets em ordem alfabetica pelo nome exibido no idioma atual."""
    names = labels or {}
    return sorted(
        widget_ids,
        key=lambda key: (
            _alphabetical_key(names.get(key, key.replace("_", " ").title())),
            key,
        ),
    )


def _safe_port(value: Any) -> int:
    try:
        port = int(float(value))
    except (TypeError, ValueError):
        return DEFAULT_PORT
    return port if 1024 <= port <= 65535 else DEFAULT_PORT


# Ordem do diagnostico guiado: as causas reais do teste da Joana
# (mesma rede Wi-Fi confirmada, sem VPN), da mais provavel para a menos.
DIAGNOSTIC_STEPS = (
    "1. Ative o Compartilhamento de rede no menu (ou no botão acima). "
    "Desativado, o link não abre no celular nem no OBS.",
    "2. Se o Windows perguntar, permita o SectorFlow no firewall. "
    "Sem permissão, a porta fica bloqueada e o celular dá tempo esgotado.",
    "3. Use o link/QR code desta tela: ele usa o IP atual do PC. "
    "Link antigo salvo pode apontar para um IP que o roteador já trocou.",
    "4. Celular e PC na mesma rede Wi-Fi ou cabo, com os dados móveis "
    "do celular desligados durante o teste.",
    "5. Se ainda não abrir, veja no roteador se o isolamento de "
    "clientes (AP isolation) está desligado.",
)


# ---------------------------------------------------------------- QR code
# Gerador QR local minimo (modo byte, correcao de erro M, versoes 1-6,
# ate 86 bytes: cobre o link do painel com folga). Sem dependencia nova
# e sem servico externo. Mascara fixa valida; o formato e calculado
# pela BCH padrao, entao qualquer leitor de camera aceita.

# versao -> (codewords totais, EC por bloco, blocos, centros de alinhamento)
_QR_M = {
    1: (26, 10, 1, ()),
    2: (44, 16, 1, (6, 18)),
    3: (70, 26, 1, (6, 22)),
    4: (100, 18, 2, (6, 26)),
    5: (134, 24, 2, (6, 30)),
    6: (172, 16, 4, (6, 34)),
}
_QR_REMAINDER_BITS = {1: 0, 2: 7, 3: 7, 4: 7, 5: 7, 6: 7}

_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        poly = _poly_mul(poly, [1, _GF_EXP[i]])
    return poly


def _poly_mul(p: list[int], q: list[int]) -> list[int]:
    out = [0] * (len(p) + len(q) - 1)
    for i, a in enumerate(p):
        for j, b in enumerate(q):
            out[i + j] ^= _gf_mul(a, b)
    return out


def _rs_ec(data: list[int], degree: int) -> list[int]:
    gen = _rs_generator(degree)
    out = [0] * degree
    for byte in data:
        factor = byte ^ out.pop(0)
        out.append(0)
        for i in range(degree):
            out[i] ^= _gf_mul(gen[i + 1], factor)
    return out


def _qr_data_codewords(payload: bytes, version: int) -> list[int]:
    total, ec_per_block, blocks, _ = _QR_M[version]
    data_capacity = total - ec_per_block * blocks
    bits: list[int] = []

    def put(value: int, length: int) -> None:
        for i in range(length - 1, -1, -1):
            bits.append((value >> i) & 1)

    put(0b0100, 4)  # modo byte
    put(len(payload), 8)
    for byte in payload:
        put(byte, 8)
    capacity_bits = data_capacity * 8
    put(0, min(4, capacity_bits - len(bits)))
    while len(bits) % 8:
        bits.append(0)
    pad = (0xEC, 0x11)
    index = 0
    while len(bits) < capacity_bits:
        put(pad[index % 2], 8)
        index += 1
    return [
        int("".join(str(b) for b in bits[i:i + 8]), 2)
        for i in range(0, capacity_bits, 8)
    ]


def _qr_interleaved(payload: bytes, version: int) -> list[int]:
    total, ec_per_block, blocks, _ = _QR_M[version]
    data = _qr_data_codewords(payload, version)
    per_block = len(data) // blocks
    chunks = [data[i * per_block:(i + 1) * per_block] for i in range(blocks)]
    ecs = [_rs_ec(chunk, ec_per_block) for chunk in chunks]
    out: list[int] = []
    for i in range(per_block):
        out.extend(chunk[i] for chunk in chunks)
    for i in range(ec_per_block):
        out.extend(ec[i] for ec in ecs)
    assert len(out) == total
    return out


def _format_bits(mask: int) -> int:
    # EC nivel M = 00; BCH(15,5) com gerador 0x537 e mascara 0x5412.
    data = (0b00 << 3) | mask
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ (0x537 if (rem >> 9) & 1 else 0)
    return ((data << 10) | (rem & 0x3FF)) ^ 0x5412


def qr_matrix(text: str) -> list[list[bool]]:
    """Matriz do QR code (True = modulo escuro), sem margem."""
    payload = text.encode("utf-8")
    version = next(
        (v for v in sorted(_QR_M)
         if len(payload) <= (_QR_M[v][0] - _QR_M[v][1] * _QR_M[v][2]) - 2),
        None,
    )
    if version is None:
        raise ValueError("texto longo demais para o QR local")
    size = 17 + 4 * version
    modules: list[list[bool | None]] = [[None] * size for _ in range(size)]

    def set_module(x: int, y: int, dark: bool) -> None:
        if 0 <= x < size and 0 <= y < size:
            modules[y][x] = dark

    def finder(cx: int, cy: int) -> None:
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                dist = max(abs(dx), abs(dy))
                if dist != 3 and dist != 4:
                    set_module(cx + dx, cy + dy, dist != 2)
                elif dist == 3:
                    set_module(cx + dx, cy + dy, True)
                else:
                    set_module(cx + dx, cy + dy, False)

    finder(3, 3)
    finder(size - 4, 3)
    finder(3, size - 4)
    for i in range(8, size - 8):
        set_module(i, 6, i % 2 == 0)
        set_module(6, i, i % 2 == 0)
    centers = _QR_M[version][3]
    for cy in centers:
        for cx in centers:
            # Combinacoes nos cantos dos finders nao recebem alinhamento.
            if (cx, cy) in {
                (centers[0], centers[0]),
                (centers[0], centers[-1]),
                (centers[-1], centers[0]),
            }:
                continue
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    set_module(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)
    # Reserva das informacoes de formato + modulo escuro fixo.
    for i in range(9):
        if modules[8][i] is None:
            modules[8][i] = False
        if modules[i][8] is None:
            modules[i][8] = False
    for i in range(8):
        if modules[8][size - 1 - i] is None:
            modules[8][size - 1 - i] = False
        if modules[size - 1 - i][8] is None:
            modules[size - 1 - i][8] = False
    modules[size - 8][8] = True

    bits: list[int] = []
    for codeword in _qr_interleaved(payload, version):
        bits.extend((codeword >> i) & 1 for i in range(7, -1, -1))
    bits.extend([0] * _QR_REMAINDER_BITS[version])

    mask = 0  # (linha + coluna) par
    index = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for row in rows:
            for x in (col, col - 1):
                if modules[row][x] is None:
                    bit = bits[index] if index < len(bits) else 0
                    index += 1
                    if (row + x) % 2 == 0:
                        bit ^= 1
                    modules[row][x] = bool(bit)
        upward = not upward
        col -= 2

    fmt = _format_bits(mask)

    def fmt_bit(i: int) -> bool:
        return bool((fmt >> i) & 1)

    # Copia 1: ao redor do finder superior esquerdo (LSB primeiro).
    for i in range(6):
        modules[i][8] = fmt_bit(i)
    modules[7][8] = fmt_bit(6)
    modules[8][8] = fmt_bit(7)
    modules[8][7] = fmt_bit(8)
    for i in range(9, 15):
        modules[8][14 - i] = fmt_bit(i)
    # Copia 2: dividida entre os outros dois finders.
    for i in range(8):
        modules[8][size - 1 - i] = fmt_bit(i)
    for i in range(8, 15):
        modules[size - 15 + i][8] = fmt_bit(i)
    modules[size - 8][8] = True
    return [[bool(cell) for cell in row] for row in modules]


def effective_bind_host(saved: Any, local_hosts: list[str] | None = None) -> str:
    """Endereco de escuta seguro a partir do salvo.

    Bind salvo em localhost ou num IP que o PC nao tem mais (roteador
    trocou) faz o servidor nao responder ao celular em silencio:
    localhost so aceita o proprio PC e IP inexistente falha o bind.
    Nesses casos escuta em todas as interfaces (0.0.0.0).
    """
    host = str(saved or "").strip()
    if host in ("", "0.0.0.0", "::"):
        return "0.0.0.0"
    if host.startswith("127.") or host.lower() == "localhost":
        return "0.0.0.0"
    candidates = local_hosts if local_hosts is not None else detect_network_hosts()
    return host if host in candidates else "0.0.0.0"


def probe_server(port: Any, timeout: float = 1.5) -> dict[str, Any]:
    """Autoteste local: o servidor responde neste PC, sim ou nao?

    GET /health em 127.0.0.1. Se nem localmente responde, o problema
    nao e o celular/rede: e servidor nao subiu, porta ocupada ou
    firewall. Devolve estado, endereco testado e o erro exato.
    """
    safe_port = _safe_port(port)
    result: dict[str, Any] = {
        "ok": False,
        "address": f"127.0.0.1:{safe_port}",
        "port": safe_port,
        "error": "",
    }
    connection = http.client.HTTPConnection("127.0.0.1", safe_port, timeout=timeout)
    try:
        connection.request("GET", "/health")
        response = connection.getresponse()
        body = response.read(64)
        result["ok"] = response.status == 200 and body.strip() == b"ok"
        if not result["ok"]:
            result["error"] = f"HTTP {response.status}"
    except OSError as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        connection.close()
    return result


def parse_network_profiles(text: str) -> list[dict[str, str]]:
    """Perfis de rede do Windows a partir de "Nome|Categoria" por linha."""
    profiles = []
    for line in str(text or "").splitlines():
        if "|" not in line:
            continue
        name, category = (part.strip() for part in line.split("|", 1))
        if name and category:
            profiles.append({"name": name, "category": category})
    return profiles


def windows_network_profiles(runner=None) -> list[dict[str, str]]:
    """Categoria da rede no Windows (Public/Private), só leitura.

    Get-NetConnectionProfile não pede senha nem elevação. Fora do
    Windows ou em qualquer falha, devolve lista vazia e o editor
    mostra a instrução genérica.
    """
    if runner is None:
        if sys.platform != "win32":
            return []

        def runner() -> str:
            completed = subprocess.run(
                [
                    "powershell", "-NoProfile", "-Command",
                    "Get-NetConnectionProfile | ForEach-Object "
                    "{ \"$($_.Name)|$($_.NetworkCategory)\" }",
                ],
                capture_output=True, text=True, timeout=8,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return completed.stdout

    try:
        return parse_network_profiles(runner())
    except (OSError, subprocess.SubprocessError):
        return []


# ------------------------------------------------- tela de protecao (streamer)
# O jogo informa que o carro esta na garagem (in_garage/mInGarageStall),
# mas nao em qual aba da interface a pessoa esta. O gatilho e a garagem:
# com a opcao ligada, a tela compartilhada mostra so a imagem de protecao
# enquanto estiver na garagem, escondendo setup/telemetria da transmissao.

PRIVACY_IMAGE_EXTENSIONS = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
}


def privacy_enabled(config: dict[str, Any]) -> bool:
    """Opcao "Esconder setup na transmissao" (padrao desligado)."""
    return config_bool(config.get("hide_setup_in_garage", False), False)


def privacy_active(config: dict[str, Any], player_in_garage: bool) -> bool:
    """Protecao valendo agora: opcao ligada E jogador na garagem."""
    return privacy_enabled(config) and bool(player_in_garage)


def player_in_garage(session: Any) -> bool:
    """Jogador na garagem a partir da sessao (sem mudar a fonte)."""
    for driver in list(getattr(session, "drivers", []) or []):
        if bool(getattr(driver, "is_player", False)):
            return bool(getattr(driver, "in_garage", False))
    return False


def privacy_image_mime(path: Any) -> str | None:
    name = str(path or "").strip().lower()
    for extension, mime in PRIVACY_IMAGE_EXTENSIONS.items():
        if name.endswith(extension):
            return mime
    return None


def load_privacy_image(config: dict[str, Any]) -> tuple[bytes, str]:
    """Imagem de protecao: a escolhida pelo jogador ou a padrao.

    Arquivo ausente, ilegivel ou de tipo nao suportado cai para a
    imagem padrao do programa (logo SECTOR FLOW OVERLAY enviada pela
    Joana), nunca para tela vazia nem para os widgets.
    """
    import os

    path = str(config.get("privacy_image_path", "") or "").strip()
    mime = privacy_image_mime(path)
    if path and mime:
        try:
            with open(os.path.expandvars(os.path.expanduser(path)), "rb") as handle:
                data = handle.read()
            if data:
                return data, mime
        except OSError:
            pass
    # Import direto do arquivo: passar pelo pacote standings puxaria
    # o editor Qt, e esta logica precisa rodar sem PySide6.
    import importlib.util
    import os as _os

    module_path = _os.path.join(
        _os.path.dirname(__file__), "privacy_default_image.py"
    )
    spec = importlib.util.spec_from_file_location(
        "sectorflow_privacy_default_image", module_path
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.privacy_default_image_bytes(), "image/jpeg"


PRIVACY_DISPLAY_MODES = ("centered", "fullscreen")


def privacy_display_mode(config: dict[str, Any]) -> str:
    """Exibicao da imagem: centralizada 60% (padrao) ou tela cheia."""
    mode = str(config.get("privacy_display_mode", "centered") or "").strip().lower()
    return mode if mode in PRIVACY_DISPLAY_MODES else "centered"


def protection_html(title: str = "SectorFlow", mode: str = "centered") -> str:
    """Pagina compartilhada no estado protegido: so a imagem.

    Sem lista de widgets, sem link de frame, sem nenhum dado de
    setup/telemetria. Recarrega sozinha para voltar aos widgets ao
    sair da garagem sem a pessoa precisar atualizar a pagina/OBS.
    Centralizada: imagem no meio ocupando ~60% da tela, sem deformar
    (object-fit contain). Tela cheia: ocupa a tela toda, sem deformar.
    """
    import html as _html

    safe_title = _html.escape(str(title or "SectorFlow"))
    if mode == "fullscreen":
        img_style = "width:100%;height:100%"
        body_style = ""
    else:
        img_style = "width:60%;height:60%"
        body_style = "display:flex;align-items:center;justify-content:center"
    return (
        '<!doctype html><html><head><meta charset="utf-8">'
        '<meta http-equiv="refresh" content="1">'
        f"<title>{safe_title}</title>"
        "<style>html,body{margin:0;width:100%;height:100%;overflow:hidden;"
        f"background:#000}}{body_style and 'body{' + body_style + '}' or ''}"
        f"img{{display:block;{img_style};"
        "object-fit:contain}</style></head>"
        '<body><img src="/privacy-image" alt=""></body></html>'
    )


def player_in_session(session: Any) -> bool:
    """Jogador dentro de uma sessao (nao menu principal/loading).

    Mesma nocao de "dentro de sessao" dos widgets: conectado, tipo
    de sessao valido e fora de menu/carregamento/replay. Menus e
    outras telas fora da sessao nao mostram a protecao, igual aos
    outros widgets nao aparecem neles.
    """
    if session is None:
        return False
    if not bool(getattr(session, "connected", False)):
        return False
    navigation = str(getattr(session, "navigation_state", "") or "")
    if navigation in {"NAV_MAIN_MENU", "NAV_OPTIONS", "NAV_LOADING"}:
        return False
    if bool(getattr(session, "navigation_loading", False)):
        return False
    if bool(getattr(session, "is_replay_active", False)):
        return False
    if hasattr(session, "application_location"):
        try:
            location = int(getattr(session, "application_location", 0) or 0)
        except (TypeError, ValueError):
            location = 0
        # 0=menu, 1=carregando: fora da sessao. 2=monitor/garagem,
        # 3=pista: dentro da sessao.
        if location in {0, 1}:
            return False
    try:
        session_type = int(getattr(session, "session", 0) or 0)
    except (TypeError, ValueError):
        return False
    return 1 <= session_type <= 8 or 10 <= session_type <= 13


def _player_driver(session: Any) -> Any:
    for driver in list(getattr(session, "drivers", []) or []):
        if bool(getattr(driver, "is_player", False)):
            return driver
    return None


def _number(value: Any) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def player_driving_evidence(session: Any) -> bool:
    """Sinais de que ela pegou o carro: controle ou movimento.

    So isso: a localizacao (monitor/pista) NAO entra aqui. Na
    garagem mexendo no setup o carro pode constar fora dos boxes
    com a sessao sincronizada, e tratar isso como "dirigindo"
    fazia a protecao nunca aparecer. Quem decide dentro/fora do
    carro e a mesma deteccao que ativa standings e os outros
    widgets (overlays_active), nao sinais separados.
    """
    if session is None:
        return False
    if getattr(session, "in_control_of_vehicle", None) is True:
        return True
    driver = _player_driver(session)
    speeds = [
        _number(getattr(driver, "speed_kmh", 0.0)) if driver else 0.0,
        _number(getattr(getattr(session, "player", None), "speed_kmh", 0.0)),
    ]
    return max(speeds) > 5.0


def garage_identified(
    session: Any, overlays_active: bool | None = None
) -> bool:
    """Garagem identificada, amarrada a deteccao dos widgets.

    Standings e os outros widgets so aparecem dentro do carro.
    Entao, dentro da sessao, se eles ainda nao estao ativos e ela
    nao esta no controle, ela esta na garagem/setup/monitor --
    mesmo quando in_garage vem falso ou o piloto nao consta na
    lista, que era quando a protecao nao mostrava.
    """
    if session is None:
        return False
    if player_in_garage(session):
        return True
    if getattr(session, "in_monitor", None) is True:
        return True
    try:
        location = int(getattr(session, "application_location", 0) or 0)
    except (TypeError, ValueError):
        location = 0
    if location == 2:
        return True
    return bool(
        overlays_active is False
        and getattr(session, "in_control_of_vehicle", None) is False
    )


def privacy_screen_html(protected: bool, mode: str = "centered") -> str:
    """Fonte dedicada /privacy-screen para deixar fixa no OBS.

    Protegido: so a imagem. Fora da garagem/no controle: pagina
    transparente (a fonte some da cena), recarregando a cada segundo
    para a imagem entrar/sair sozinha. Antes esta rota mostrava a
    imagem sempre, entao a fonte ficava ativada na pista.
    """
    if protected:
        return protection_html(mode=mode)
    return (
        '<!doctype html><html><head><meta charset="utf-8">'
        '<meta http-equiv="refresh" content="1">'
        "<title>SectorFlow</title>"
        "<style>html,body{margin:0;width:100%;height:100%;"
        "overflow:hidden;background:transparent}</style></head>"
        "<body></body></html>"
    )


def explicit_garage_identified(session: Any) -> bool:
    """Garagem/monitor afirmados pela fonte, sem inferencia.

    Na tela de sessao do print (Posicoes/Tempo ao vivo/Configuracao
    do carro) o REST pode publicar inControlOfVehicle=True com o
    veiculo carregado, e _session_allows_overlays devolve True.
    Usar overlays_active como veto absoluto fazia a protecao nunca
    aparecer justamente nessa tela. Garagem/monitor explicitos
    vencem esse veto; movimento continua liberando na hora.
    """
    if session is None:
        return False
    if player_in_garage(session):
        return True
    if getattr(session, "in_monitor", None) is True:
        return True
    try:
        return int(getattr(session, "application_location", 0) or 0) == 2
    except (TypeError, ValueError):
        return False


def privacy_status_reason(
    config: dict[str, Any],
    session: Any,
    overlays_active: bool | None = None,
) -> str:
    """Motivo ao vivo da protecao, para o editor mostrar sem adivinhar.

    Codigos: disabled, outside_session, active_garage, driving,
    waiting_garage.
    """
    if not privacy_enabled(config):
        return "disabled"
    if not player_in_session(session) or bool(
        getattr(session, "race_finished", False)
    ):
        return "outside_session"
    driver = _player_driver(session)
    speeds = [
        _number(getattr(driver, "speed_kmh", 0.0)) if driver else 0.0,
        _number(getattr(getattr(session, "player", None), "speed_kmh", 0.0)),
    ]
    if max(speeds) > 5.0:
        return "driving"
    if explicit_garage_identified(session):
        return "active_garage"
    if overlays_active is True:
        # Standings ativo sem garagem/monitor explicito = dentro
        # do carro: protecao some.
        return "driving"
    if overlays_active is None and player_driving_evidence(session):
        return "driving"
    if garage_identified(session, overlays_active):
        return "active_garage"
    return "waiting_garage"


def privacy_desired(
    config: dict[str, Any],
    session: Any,
    overlays_active: bool | None = None,
) -> bool:
    """Gatilho da protecao, na mesma logica dos widgets.

    Na sessao e identificado que esta na garagem, a imagem aparece;
    dentro do carro dirigindo, some; fora da sessao, nao aparece.
    Garagem/monitor explicitos vencem overlays_active=True, que na
    tela de monitor/setup pode vir verdadeiro com o veiculo
    carregado e inControlOfVehicle=True (print da Joana).
    """
    return privacy_status_reason(config, session, overlays_active) == "active_garage"


class PrivacyGate:
    """Transicoes sem piscar e sem segurar a imagem ao sair.

    Entrar na protecao e imediato (nunca vaza setup esperando).
    Sair exige o sinal fora da garagem/no controle estavel por um
    debounce curto (0,35 s): oscilacao breve do sinal nao pisca a
    tela, e a saida de verdade libera em fracao de segundo, sem
    atraso perceptivel nem imagem segurada.
    """

    EXIT_DEBOUNCE_S = 0.35

    def __init__(self) -> None:
        self.protected = False
        self._exit_since: float | None = None

    def update(self, desired: bool, now: float) -> bool:
        if desired:
            self.protected = True
            self._exit_since = None
        elif self.protected:
            if self._exit_since is None:
                self._exit_since = now
            elif now - self._exit_since >= self.EXIT_DEBOUNCE_S:
                self.protected = False
                self._exit_since = None
        return self.protected

    def poll(self, now: float) -> bool:
        """Reavalia a saida pendente mesmo sem novo dado de sessao."""
        if self.protected and self._exit_since is not None:
            if now - self._exit_since >= self.EXIT_DEBOUNCE_S:
                self.protected = False
                self._exit_since = None
        return self.protected
