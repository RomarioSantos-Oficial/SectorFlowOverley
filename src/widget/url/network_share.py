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


def publish_on_activation(published: Any, widget_id: str) -> list[str]:
    """Widget ativado entra no compartilhamento (menu e painel web).

    Romario (2026-12-22): widget que for sendo ativado deve aparecer
    tambem no menu de compartilhamento, com toggle e link, sem ele
    precisar ligar duas vezes. So acrescenta: desativar o widget ou
    desligar o toggle depois continua manual.
    """
    selected = [str(item) for item in (published or []) if str(item) != "url"]
    if widget_id and widget_id != "url" and widget_id not in selected:
        selected.append(widget_id)
    return selected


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


def _key_suffix(config: dict[str, Any]) -> str:
    # Senha opcional do compartilhamento (Romario, 2026-12-22):
    # vazia = sem senha, como antes. Com senha, o link ja leva a
    # chave para colar no OBS/celular sem digitar nada.
    from urllib.parse import quote
    password = str(config.get("sharing_password", "") or "").strip()
    return f"?key={quote(password)}" if password else ""


def dashboard_url(config: dict[str, Any], hosts: list[str] | None = None) -> str:
    port = _safe_port(config.get("port", DEFAULT_PORT))
    candidates = hosts if hosts else detect_network_hosts()
    return f"http://{candidates[0]}:{port}/{_key_suffix(config)}"


def widget_url(
    config: dict[str, Any], widget_id: str, hosts: list[str] | None = None
) -> str:
    """Link direto de um widget, para colar no navegador/OBS.

    Mesmo IP atual e porta configurada do painel: se o roteador
    trocar o IP do PC ou a porta mudar no editor, o link acompanha.
    """
    port = _safe_port(config.get("port", DEFAULT_PORT))
    candidates = hosts if hosts else detect_network_hosts()
    return f"http://{candidates[0]}:{port}/widget/{widget_id}{_key_suffix(config)}"


PRIVACY_SCREEN_PATH = "/privacy-screen"


def privacy_url(config: dict[str, Any], hosts: list[str] | None = None) -> str:
    """Link direto da tela de protecao, para colar no navegador/OBS.

    Fonte separada que mostra so a imagem de protecao no modo
    escolhido, nunca setup/telemetria. Mesmo IP atual e porta
    configurada do painel e dos widgets.
    """
    port = _safe_port(config.get("port", DEFAULT_PORT))
    candidates = hosts if hosts else detect_network_hosts()
    return f"http://{candidates[0]}:{port}{PRIVACY_SCREEN_PATH}{_key_suffix(config)}"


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


PRIVACY_STATE_PATH = "/privacy-state"


def _privacy_poll_script(reload_when_unprotected: bool) -> str:
    """Polling JS do estado: o OBS nao pode segurar a pagina velha.

    A pagina transparente dependia de meta refresh de 1 s para a
    imagem entrar ao chegar na garagem; fonte de navegador do OBS
    pode segurar/ignorar esse refresh e a protecao nunca aparecia
    mesmo com estado ATIVO + garagem (relato repetido da Joana).
    Agora a propria pagina consulta /privacy-state a cada 400 ms
    sem cache e mostra/esconde a imagem sem recarregar.
    """
    reload_js = (
        "if(!d.protected&&wasProtected){location.reload();return;}"
        if reload_when_unprotected else ""
    )
    return (
        "<script>(function(){var wasProtected="
        "document.body.getAttribute('data-protected')==='1';"
        "var version=document.body.getAttribute('data-version');"
        "function apply(d){var img=document.getElementById('privacy-img');"
        # html E body: o CSS nasce html,body{background:#000} e limpar
        # so o body deixava o html preto -- retangulo preto do tamanho
        # da fonte no OBS ao sair da garagem (print da Joana, status
        # inativa dentro do carro). Fora da garagem: transparente total.
        "if(d.protected){document.documentElement.style.background='#000';"
        "document.body.style.background='#000';"
        "if(String(d.version)!==version){version=String(d.version);"
        "img.src='/privacy-image?v='+version;}"
        "img.style.display='block';wasProtected=true;}"
        "else{" + reload_js +
        "document.documentElement.style.background='transparent';"
        "document.body.style.background='transparent';"
        "img.style.display='none';}}"
        "function poll(){fetch('/privacy-state?ts='+Date.now(),"
        "{cache:'no-store'}).then(function(r){return r.json();})"
        ".then(apply).catch(function(){});}"
        "poll();setInterval(poll,400);})();</script>"
    )


def protection_html(
    title: str = "SectorFlow", mode: str = "centered", version: int = 0
) -> str:
    """Pagina compartilhada no estado protegido: so a imagem.

    Sem lista de widgets, sem link de frame, sem nenhum dado de
    setup/telemetria. Consulta o estado por JS e recarrega para os
    widgets ao sair da garagem, sem depender de meta refresh.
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
        f"<title>{safe_title}</title>"
        "<style>html,body{margin:0;width:100%;height:100%;overflow:hidden;"
        f"background:#000}}{body_style and 'body{' + body_style + '}' or ''}"
        f"img{{display:block;{img_style};"
        "object-fit:contain}</style></head>"
        f'<body data-protected="1" data-version="{int(version)}">'
        f'<img id="privacy-img" src="/privacy-image?v={int(version)}" alt="">'
        + _privacy_poll_script(reload_when_unprotected=True)
        + "</body></html>"
    )


def player_in_session(session: Any) -> bool:
    """Jogador dentro de uma sessao (nao menu principal/loading).

    Prova da Joana (status ao vivo): servidor respondendo, OBS
    acessando, opcao ligada, ela na sessao/garagem com standings
    sumido -- e o motivo era "fora da sessao". A identificacao
    antiga vetava por application_location 0/1 e por tipo de
    sessao fora de 1-8/10-13; mas mOptionsLocation tambem vale 0
    em pausa/garagem dentro da sessao (documentado no standings)
    e a sessao pode vir 0/9 (warmup) no monitor. Quem manda e a
    navegacao oficial: menu principal/opcoes/loading/replay e
    fora; conectado com evidencia de sessao (pilotos, pista,
    monitor, garagem, veiculo carregado, fase de jogo ou tipo
    valido) e dentro, mesmo com location 0.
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
    try:
        session_type = int(getattr(session, "session", 0) or 0)
    except (TypeError, ValueError):
        session_type = 0
    try:
        game_phase = int(getattr(session, "game_phase", 0) or 0)
    except (TypeError, ValueError):
        game_phase = 0
    try:
        location = int(getattr(session, "application_location", 0) or 0)
    except (TypeError, ValueError):
        location = 0
    if not navigation and location == 0 and not (
        getattr(session, "in_monitor", None) is True
        or player_in_garage(session)
    ):
        # Sem REST e location 0 sem garagem/monitor explicito:
        # menu principal de verdade, nao ativa.
        return False
    evidence = (
        1 <= session_type <= 13
        or bool(list(getattr(session, "drivers", []) or []))
        or bool(str(getattr(session, "track_name", "") or "").strip())
        or getattr(session, "in_monitor", None) is True
        or player_in_garage(session)
        or getattr(session, "player_vehicle_loaded", None) is True
        or 1 <= game_phase <= 7
    )
    return bool(evidence)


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


def _stuck_garage_moving(session: Any) -> bool:
    """Sinal de garagem/box travado com o carro andando na pista.

    Print da Joana: imagem de protecao presa dirigindo. Velocidade
    acima de 5 km/h com in_garage/in_pits, fora do monitor e fora
    de application_location 2, e sinal preso e libera. No
    endurance assistindo o colega (monitor/location 2 ou carro
    fora da garagem) continua protegendo.
    """
    if session is None or getattr(session, "in_monitor", None) is True:
        return False
    try:
        if int(getattr(session, "application_location", 0) or 0) == 2:
            return False
    except (TypeError, ValueError):
        pass
    driver = _player_driver(session)
    if not driver or not (
        getattr(driver, "in_garage", False)
        or getattr(driver, "in_pits", False)
    ):
        return False
    speeds = [
        _number(getattr(driver, "speed_kmh", 0.0)),
        _number(getattr(getattr(session, "player", None), "speed_kmh", 0.0)),
    ]
    return max(speeds) > 5.0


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
    if _stuck_garage_moving(session):
        return True
    if getattr(session, "in_control_of_vehicle", None) is False:
        # Endurance: sem o controle, a velocidade e do colega de
        # equipe no carro, nao de quem assiste pelo monitor.
        return False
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


def privacy_screen_html(
    protected: bool, mode: str = "centered", version: int = 0
) -> str:
    """Fonte dedicada /privacy-screen para deixar fixa no OBS.

    Uma pagina so, sempre: protegido mostra a imagem, fora da
    garagem/no controle fica transparente (a fonte some da cena).
    A troca e por polling JS de /privacy-state a cada 400 ms sem
    cache -- nunca por meta refresh, que o OBS pode segurar,
    deixando a pagina transparente antiga na cena mesmo com a
    protecao ATIVA na garagem.
    """
    if mode == "fullscreen":
        img_style = "width:100%;height:100%"
        body_style = ""
    else:
        img_style = "width:60%;height:60%"
        body_style = "display:flex;align-items:center;justify-content:center"
    background = "#000" if protected else "transparent"
    display = "block" if protected else "none"
    src = f"/privacy-image?v={int(version)}" if protected else ""
    return (
        '<!doctype html><html><head><meta charset="utf-8">'
        "<title>SectorFlow</title>"
        "<style>html,body{margin:0;width:100%;height:100%;"
        f"overflow:hidden;background:{background}}}"
        f"{body_style and 'body{' + body_style + '}' or ''}"
        f"img{{display:{display};{img_style};"
        "object-fit:contain}</style></head>"
        f'<body data-protected="{1 if protected else 0}" '
        f'data-version="{int(version)}">'
        f'<img id="privacy-img" src="{src}" alt="">'
        + _privacy_poll_script(reload_when_unprotected=False)
        + "</body></html>"
    )


def privacy_state_payload(
    protected: bool, reason: str = "", version: int = 0
) -> dict[str, Any]:
    """Estado que a pagina do OBS consulta (sem dado de setup)."""
    return {
        "protected": bool(protected),
        "reason": str(reason or ""),
        "version": int(version),
    }


def privacy_session_fields(session: Any) -> dict[str, Any]:
    """Campos da sessao que decidem a protecao, para diagnostico."""
    driver = _player_driver(session) if session is not None else None
    speeds = [
        _number(getattr(driver, "speed_kmh", 0.0)) if driver else 0.0,
        _number(
            getattr(getattr(session, "player", None), "speed_kmh", 0.0)
        ) if session is not None else 0.0,
    ]
    return {
        "connected": bool(getattr(session, "connected", False)),
        "session_type": getattr(session, "session", None),
        "navigation_state": str(
            getattr(session, "navigation_state", "") or ""
        ),
        "application_location": getattr(
            session, "application_location", None
        ),
        "in_monitor": getattr(session, "in_monitor", None),
        "in_control_of_vehicle": getattr(
            session, "in_control_of_vehicle", None
        ),
        "player_in_garage": player_in_garage(session),
        "speed_kmh": round(max(speeds), 1),
        "race_finished": getattr(session, "race_finished", None),
        "telemetry_paused": bool(
            getattr(session, "telemetry_paused", False)
        ),
        "player_synced": bool(getattr(session, "player_synced", False)),
        "game_phase": getattr(session, "game_phase", None),
    }


def privacy_diagnostic_text(status: dict[str, Any], link: str = "") -> str:
    """Diagnostico curto e copiavel da protecao, sem dado pessoal.

    So estado/motivo/sessao/garagem/controle/overlays/servidor/
    porta/ultimo acesso do OBS/resposta da rota e o link local ja
    exibido no editor. E o que ela cola na conversa se falhar.
    """
    def fmt(value: Any) -> str:
        if value is None:
            return "?"
        if isinstance(value, bool):
            return "sim" if value else "nao"
        return str(value)

    age = status.get("privacy_screen_last_age_s")
    access = (
        "nunca" if age is None else f"ha {max(0, round(float(age)))}s"
    )
    lines = [
        "Diagnostico da protecao SectorFlow",
        f"estado: {'ATIVA' if status.get('protected') else 'inativa'}"
        f" | desejado: {fmt(status.get('desired'))}"
        f" | motivo: {fmt(status.get('reason'))}"
        f" | versao do estado: {fmt(status.get('state_version'))}",
        f"opcao ligada: {fmt(status.get('hide_setup_enabled'))}"
        f" | compartilhamento ligado: {fmt(status.get('sharing_enabled'))}"
        f" | controlador existe: {fmt(status.get('controller_exists'))}",
        f"sessao: conectado={fmt(status.get('connected'))}"
        f" tipo={fmt(status.get('session_type'))}"
        f" navegacao={fmt(status.get('navigation_state'))}"
        f" local={fmt(status.get('application_location'))}"
        f" fase={fmt(status.get('game_phase'))}",
        f"garagem: piloto={fmt(status.get('player_in_garage'))}"
        f" monitor={fmt(status.get('in_monitor'))}"
        f" controle={fmt(status.get('in_control_of_vehicle'))}"
        f" velocidade={fmt(status.get('speed_kmh'))} km/h",
        f"overlays ativos (standings visivel): "
        f"{fmt(status.get('overlays_active'))}"
        f" | telemetria pausada: {fmt(status.get('telemetry_paused'))}"
        f" | piloto sincronizado: {fmt(status.get('player_synced'))}",
        f"servidor: escutando={fmt(status.get('server_listening'))}"
        f" porta={fmt(status.get('listening_port'))}"
        f" configurada={fmt(status.get('configured_port'))}"
        f" erro={fmt(status.get('last_error') or '-')}",
        f"rota /privacy-screen: ultima resposta="
        f"{fmt(status.get('route_last_response'))}"
        f" acessos={fmt(status.get('privacy_screen_requests'))}"
        f" ultimo acesso OBS: {access}",
    ]
    if link:
        lines.append(f"link: {link}")
    return "\n".join(lines)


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
    if not player_in_session(session):
        return "outside_session"
    if bool(getattr(session, "race_finished", False)) and not (
        explicit_garage_identified(session)
        or garage_identified(session, overlays_active)
    ):
        return "outside_session"
    driver = _player_driver(session)
    speeds = [
        _number(getattr(driver, "speed_kmh", 0.0)) if driver else 0.0,
        _number(getattr(getattr(session, "player", None), "speed_kmh", 0.0)),
    ]
    if _stuck_garage_moving(session):
        return "driving"
    if (
        explicit_garage_identified(session)
        and getattr(session, "in_control_of_vehicle", None) is False
    ):
        # Endurance assistindo o colega: monitor/garagem explicitos
        # vencem a velocidade do carro da equipe.
        return "active_garage"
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
