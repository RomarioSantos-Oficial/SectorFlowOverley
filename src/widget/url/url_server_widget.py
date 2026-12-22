from __future__ import annotations

import html
import json
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import unquote, urlparse

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QPoint, QTimer, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from .network_share import (
    effective_bind_host,
    load_privacy_image,
    PrivacyGate,
    privacy_active,
    PRIVACY_SCREEN_PATH,
    PRIVACY_STATE_PATH,
    privacy_display_mode,
    privacy_screen_html,
    privacy_state_payload,
)
from .url_page import index_html
from src.widget.base.config_defaults import config_bool

try:
    from zeroconf import ServiceInfo, Zeroconf
except ImportError:  # Permite executar o código-fonte sem a dependência opcional.
    ServiceInfo = None
    Zeroconf = None


# PNG 1x1 totalmente transparente: frame sem quadro novo nunca pode
# segurar o quadro preto da protecao na fonte do OBS.
_TRANSPARENT_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000a49444154789c6360000000020001e221bc330000000049454e44ae426082"
)


def _safe_int(value: Any, default: int) -> int:
    """int() defensivo: texto manual na config nao derruba o servidor."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address) -> None:
        # OBS cancela requisicoes antigas quando troca rapidamente o src da
        # imagem. WinError 10053/10054 e BrokenPipe sao desconexoes normais do
        # cliente e nao uma falha do servidor.
        error = sys.exc_info()[1]
        if isinstance(error, (BrokenPipeError, ConnectionAbortedError, ConnectionResetError)):
            return
        super().handle_error(request, client_address)


class UrlServerWidget(QWidget):
    """Controlador invisivel que publica renderizacoes Qt para Browser Source."""

    def __init__(self, widget_id: str, config: dict[str, Any], parent=None) -> None:
        super().__init__(parent); self.widget_id = widget_id; self.config = config
        self.sources: dict[str, QWidget] = {}; self.frames: dict[str, bytes] = {}
        self._client_seen_at: dict[str, float] = {}
        self._output_requested = False
        self._player_in_garage = False
        self._privacy_gate = PrivacyGate()
        self._privacy_desired = False
        self._privacy_reason = "waiting_garage"
        self._privacy_screen_requests = 0
        self._privacy_screen_last_at = 0.0
        self._privacy_state_version = 0
        self._privacy_route_last_response = "nenhuma"
        self._privacy_image_cache: tuple[bytes, str] | None = None
        self._transparent_cache: dict[tuple[int, int], bytes] = {}
        self.output_active = False
        self._lock = threading.RLock(); self._server: _Server | None = None; self._thread: threading.Thread | None = None
        self._mdns: Any | None = None
        self._mdns_info: Any | None = None
        self.last_error = ""; self.listening_host = ""; self.listening_port = 0; self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self._timer = QTimer(self); self._timer.timeout.connect(self.capture_frames)
        self.update_config(config)

    def show(self) -> None:  # controlador, nunca desenha uma janela local
        self.start_server()

    def hide(self) -> None:
        if not config_bool(self.config.get("enabled", False), False): self.stop_server()

    def isVisible(self) -> bool:
        return self._server is not None

    def set_edit_mode(self, _enabled: bool) -> None: pass
    def apply_normalized_geometry(self, _screen) -> None: pass

    def update_config(self, config: dict[str, Any]) -> None:
        old = (self.config.get("bind_host"), self.config.get("port")) if self.config else None
        self.config = config
        self._privacy_image_cache = None
        if self.privacy_protected:
            with self._lock:
                self.frames.clear()
        fps = max(1, min(120, _safe_int(config.get("fps", 10), 10)))
        interval = max(8, round(1000 / fps))
        new = (config.get("bind_host"), config.get("port"))
        if self._server is not None and old != new: self.stop_server()
        if config_bool(config.get("enabled", False), False):
            self._timer.start(interval)
            self.start_server()
            # Ao religar o servidor, restaura o estado solicitado pelo
            # OverlayManager e publica um quadro sem esperar o proximo tick.
            self.output_active = self._output_requested
            self.capture_frames()
        else:
            self._timer.stop()
            self.output_active = False
            with self._lock:
                self.frames.clear()
            self.stop_server()

    def set_sources(self, sources: dict[str, QWidget]) -> None:
        selected = dict(sources)
        with self._lock:
            self.sources = selected
            allowed = set(selected)
            self.frames = {key: value for key, value in self.frames.items() if key in allowed}
            self._client_seen_at = {
                key: value for key, value in self._client_seen_at.items()
                if key in allowed
            }
        self.capture_frames()

    def _mark_client_active(self, widget_id: str) -> bool:
        with self._lock:
            if widget_id not in self.sources:
                return False
            self._client_seen_at[widget_id] = time.monotonic()
        return True

    def is_client_active(self, widget_id: str, max_age_s: float = 2.0) -> bool:
        with self._lock:
            last_seen = self._client_seen_at.get(widget_id, 0.0)
        return time.monotonic() - last_seen <= max(0.1, float(max_age_s))

    def set_output_active(self, active: bool) -> None:
        self._output_requested = bool(active)
        active = self._output_requested and config_bool(self.config.get("enabled", False), False)
        if active == self.output_active: return
        self.output_active = active
        self.capture_frames()

    @property
    def privacy_protected(self) -> bool:
        # Gatilho continuo (sessao + garagem + sem controle), com
        # debounce curto so na saida para nao piscar. Poll aqui faz a
        # liberacao acontecer mesmo sem novo dado de sessao.
        with self._lock:
            return self._privacy_gate.poll(time.monotonic())

    def set_privacy_desired(
        self, desired: bool, reason: str = ""
    ) -> None:
        desired = bool(desired)
        with self._lock:
            was = self._privacy_gate.protected
            now_protected = self._privacy_gate.update(desired, time.monotonic())
            self._privacy_desired = desired
            if reason:
                self._privacy_reason = str(reason)
        if now_protected != was:
            # Versao muda a cada troca: a pagina do OBS detecta pelo
            # polling e troca a imagem sem cache da pagina antiga.
            with self._lock:
                self._privacy_state_version += 1
        if now_protected and not was:
            # Entrando na protecao: nenhum frame anterior pode vazar.
            with self._lock:
                self.frames.clear()
        elif was and not now_protected:
            self.capture_frames()

    def privacy_status(self) -> dict[str, Any]:
        """Estado ao vivo para o editor: motivo, gate e acesso do OBS."""
        now = time.monotonic()
        with self._lock:
            last_at = self._privacy_screen_last_at
            return {
                "reason": self._privacy_reason,
                "desired": self._privacy_desired,
                "protected": self._privacy_gate.poll(now),
                "server_listening": self._server is not None,
                "listening_host": self.listening_host,
                "listening_port": self.listening_port,
                "privacy_screen_requests": self._privacy_screen_requests,
                "privacy_screen_last_age_s": (
                    max(0.0, now - last_at) if last_at else None
                ),
                "state_version": self._privacy_state_version,
                "route_last_response": self._privacy_route_last_response,
                "output_active": self.output_active,
                "last_error": self.last_error,
            }

    def set_player_in_garage(self, in_garage: bool) -> None:
        # Compatibilidade: garagem sozinha, sem sessao/controle.
        self._player_in_garage = bool(in_garage)
        self.set_privacy_desired(
            privacy_active(self.config, self._player_in_garage)
        )

    def _privacy_image(self) -> tuple[bytes, str]:
        if self._privacy_image_cache is None:
            self._privacy_image_cache = load_privacy_image(self.config)
        return self._privacy_image_cache

    def _client_allowed(self, widget_id: str, client_ip: str) -> bool:
        # Romario (2026-12-22): compartilhamento separado por tipo.
        # Rede (celular/outro PC) e local (OBS no mesmo PC) ligam e
        # desligam independentes, por widget.
        if client_ip in ("127.0.0.1", "::1"):
            published = self.config.get(
                "published_local_widgets",
                self.config.get("published_widgets", []),
            )
        else:
            published = self.config.get("published_widgets", [])
        return widget_id in (published or [])

    def capture_frames(self) -> None:
        if self._server is None:
            # Romario (2026-12-22): ativar a telemetria no
            # compartilhamento derrubou o servidor (celular deu
            # ERR_CONNECTION_REFUSED). Se o servidor caiu mas o
            # compartilhamento continua ligado, religa sozinho.
            if config_bool(self.config.get("enabled", False), False):
                self.start_server()
            if self._server is None: return
        if self.privacy_protected:
            # Protegido: nao renderiza widget nenhum para a rede.
            with self._lock:
                self.frames.clear()
            return
        rendered: dict[str, bytes] = {}
        for widget_id, widget in list(self.sources.items()):
          try:
              if not self.is_client_active(widget_id):
                  # Sem cliente assistindo: libera o frame retido.
                  with self._lock:
                      self.frames.pop(widget_id, None)
                  continue
              if widget.width() <= 1 or widget.height() <= 1: continue
              # Regra do Romario (2026-12-22): o compartilhamento segue
              # as regras de exibicao do proprio widget. Widget ativado
              # mas oculto pela regra dele (ex.: Battery com "ocultar
              # quando indisponivel" num carro sem bateria, Flags com
              # pista limpa) nao e renderizado na rede: vai transparente,
              # igual na tela local. Widget desativado localmente mas
              # publicado continua renderizando para OBS/celular.
              widget_config = getattr(widget, "config", {}) or {}
              hidden_by_own_rule = self.output_active and (
                  bool(widget.property("sectorflow_hidden_by_rule"))
                  or (
                      widget.isHidden()
                      and not widget.property("sectorflow_url_source")
                      and config_bool(widget_config.get("enabled", False), False)
                  )
              )
              if not self.output_active or hidden_by_own_rule:
                  # Saida inativa: PNG transparente pre-codificado por
                  # tamanho, sem renderizar/codificar a cada tick.
                  size_key = (widget.width(), widget.height())
                  cached = self._transparent_cache.get(size_key)
                  if cached is None:
                      blank = QImage(
                          widget.size(),
                          QImage.Format.Format_ARGB32_Premultiplied,
                      )
                      blank.fill(QColor(0, 0, 0, 0))
                      data = QByteArray()
                      buffer = QBuffer(data)
                      buffer.open(QIODevice.OpenModeFlag.WriteOnly)
                      blank.save(buffer, "PNG", 1)
                      cached = bytes(data)
                      if len(self._transparent_cache) > 32:
                          self._transparent_cache.clear()
                      self._transparent_cache[size_key] = cached
                  rendered[widget_id] = cached
                  continue
              # Romario (2026-12-22): dentro do proprio PC/OBS ate
              # 120 quadros e com boa resolucao: renderiza em 2x
              # para o texto nao borrar ao ampliar a fonte.
              # Acima de 60 quadros a resolucao 2x pesava e travava
              # o PC (Romario, 2026-12-22): volta a 1x no ritmo alto.
              _fps_now = max(1, min(120, _safe_int(self.config.get("fps", 10), 10)))
              render_scale = 2 if _fps_now <= 60 else 1
              image = QImage(widget.width() * render_scale, widget.height() * render_scale, QImage.Format.Format_ARGB32_Premultiplied)
              image.fill(QColor(0, 0, 0, 0))
              if self.output_active:
                  # Fonte oculta (so rede) nao ativa o layout sozinha:
                  # widgets de rotulos (clima) pintariam textos/geometria
                  # velhos. Ativar antes de fotografar mantem o frame
                  # igual ao widget local, inclusive no modo editar.
                  layout = widget.layout()
                  if layout is not None:
                      layout.activate()
                  painter = QPainter(image)
                  painter.scale(render_scale, render_scale)
                  widget.render(painter, QPoint()); painter.end()
              data = QByteArray(); buffer = QBuffer(data); buffer.open(QIODevice.OpenModeFlag.WriteOnly); image.save(buffer, "PNG", 1)
              rendered[widget_id] = bytes(data)
          except Exception as exc:
            # Um widget que falha ao renderizar (ex.: telemetria)
            # nao derruba o servidor nem os outros widgets.
            self.last_error = f"{widget_id}: {exc}"
            continue
        with self._lock: self.frames.update(rendered)

    def start_server(self) -> None:
        if self._server is not None or not config_bool(self.config.get("enabled", False), False): return
        # Bind salvo em localhost/IP velho nao responde ao celular:
        # effective_bind_host cai para 0.0.0.0 nesses casos.
        host = effective_bind_host(self.config.get("bind_host", "0.0.0.0"), self._network_ipv4_addresses()); port = _safe_int(self.config.get("port", 8765), 8765); owner = self
        self.listening_host = host; self.listening_port = port
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                path = unquote(urlparse(self.path).path)
                _password = str(owner.config.get("sharing_password", "") or "").strip()
                if _password and path != "/health":
                    from urllib.parse import parse_qs
                    _query = parse_qs(urlparse(self.path).query)
                    _given = (_query.get("key") or [""])[0]
                    _cookie = self.headers.get("Cookie", "")
                    if _given != _password and f"sf_key={_password}" not in _cookie:
                        payload = b"Senha necessaria: use o link copiado da tela de compartilhamento."
                        self.send_response(401); self.send_header("Content-Type", "text/plain; charset=utf-8"); self.send_header("Content-Length", str(len(payload))); self.end_headers(); self.wfile.write(payload); return
                if path == "/health":
                    # Resposta imediata para testar se o servidor subiu
                    # (ativar no menu/editor) sem depender de widget.
                    payload = b"ok"; self.send_response(200); self.send_header("Content-Type", "text/plain"); self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", str(len(payload))); self.end_headers(); self.wfile.write(payload)
                elif path == PRIVACY_SCREEN_PATH:
                    protected = owner.privacy_protected
                    with owner._lock:
                        owner._privacy_screen_requests += 1
                        owner._privacy_screen_last_at = time.monotonic()
                        owner._privacy_route_last_response = (
                            "imagem" if protected else "transparente"
                        )
                        version = owner._privacy_state_version
                    # Fonte dedicada fixa no OBS: pagina unica com
                    # polling JS de /privacy-state (sem meta refresh,
                    # que o OBS pode segurar com a transparente velha).
                    self._send_html(privacy_screen_html(protected, mode=privacy_display_mode(owner.config), version=version))
                elif path == PRIVACY_STATE_PATH:
                    protected = owner.privacy_protected
                    with owner._lock:
                        owner._privacy_screen_last_at = time.monotonic()
                        version = owner._privacy_state_version
                        reason = owner._privacy_reason
                    self._send_json(privacy_state_payload(protected, reason, version))
                elif path == "/privacy-image":
                    payload, mime = owner._privacy_image()
                    self.send_response(200); self.send_header("Content-Type", mime); self.send_header("Cache-Control", "no-store, no-cache"); self.send_header("Content-Length", str(len(payload))); self.end_headers(); self.wfile.write(payload)
                elif path == "/" or path == "/index.html": self._send_html(owner._index_html())
                elif path.startswith("/widget/"):
                    key = path.split("/", 2)[2]
                    if not owner._client_allowed(key, self.client_address[0]):
                        self._send_not_found(); return
                    if not owner._mark_client_active(key):
                        self._send_not_found(); return
                    self._send_html(owner._widget_html(key, self.client_address[0]))
                elif path.startswith("/frame/") and path.endswith(".png"):
                    key = path[len("/frame/"):-4]
                    if not owner._client_allowed(key, self.client_address[0]) or not owner._mark_client_active(key):
                        # Widget desativado/despublicado com a fonte
                        # ainda aberta no OBS: transparente total,
                        # nunca 404 -- o HTML de erro no <img> virava
                        # icone quebrado piscando a cada tick.
                        payload = _TRANSPARENT_PNG
                        self.send_response(200); self.send_header("Content-Type", "image/png"); self.send_header("Cache-Control", "no-store, no-cache"); self.send_header("Content-Length", str(len(payload))); self.end_headers(); self.wfile.write(payload)
                        return
                    if owner.privacy_protected:
                        # Fonte de widget nunca mostra a imagem de
                        # protecao (print da Joana: logo no Standings
                        # no pit). Protegido = transparente, igual
                        # aos outros overlays sem dados; a imagem so
                        # aparece na tela propria /privacy-screen.
                        payload = _TRANSPARENT_PNG
                        self.send_response(200); self.send_header("Content-Type", "image/png"); self.send_header("Cache-Control", "no-store, no-cache"); self.send_header("Content-Length", str(len(payload))); self.end_headers(); self.wfile.write(payload)
                        return
                    with owner._lock: payload = owner.frames.get(key)
                    if payload is None:
                        # Sem quadro novo (ex.: acabou de sair da
                        # garagem): transparente total, nunca 204 --
                        # com 204 o OBS segurava o quadro preto da
                        # protecao na tela (print da Joana).
                        payload = _TRANSPARENT_PNG
                    self.send_response(200); self.send_header("Content-Type", "image/png"); self.send_header("Cache-Control", "no-store, no-cache"); self.send_header("Content-Length", str(len(payload))); self.end_headers(); self.wfile.write(payload)
                else: self._send_not_found()
            def _send_not_found(self):
                # Erro amigavel em vez da pagina crua do http.server:
                # quem abriu pelo celular entende que o servidor esta
                # ligado e o problema e o link/widget, nao a rede.
                from src.i18n import tr
                text = ("<!doctype html><meta charset=utf-8><body>"
                        + html.escape(tr("Widget não publicado"))
                        + " — <a href='/'>"
                        + html.escape(tr("Widgets compartilhados"))
                        + "</a></body>")
                payload = text.encode("utf-8"); self.send_response(404); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", str(len(payload))); self.end_headers(); self.wfile.write(payload)
            def _send_no_cache(self, payload: bytes, content_type: str):
                # Anti-cache forte: fonte do OBS/navegador nunca pode
                # segurar a pagina transparente antiga na garagem.
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
                self.send_header("Pragma", "no-cache")
                self.send_header("Expires", "0")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers(); self.wfile.write(payload)
            def _send_html(self, text: str):
                self._send_no_cache(text.encode("utf-8"), "text/html; charset=utf-8")
            def _send_json(self, data: dict):
                self._send_no_cache(json.dumps(data).encode("utf-8"), "application/json")
            def log_message(self, *_args): pass
        last_exc: OSError | None = None
        for candidate in dict.fromkeys((host, "0.0.0.0")):
            try:
                self._server = _Server((candidate, port), Handler)
                self.listening_host = candidate
                last_exc = None
                break
            except OSError as exc:
                # Nao engolir: guarda o erro (porta ocupada etc.) para
                # o autoteste do editor mostrar, e tenta 0.0.0.0.
                last_exc = exc
                self._server = None
        if self._server is None:
            self.last_error = f"{host}:{port}: {last_exc}"
            return
        self.last_error = ""
        self._thread = threading.Thread(target=self._server.serve_forever, name="SectorFlow-URL", daemon=True); self._thread.start()
        self._start_mdns(port)

    def _start_mdns(self, port: int) -> None:
        if Zeroconf is None or ServiceInfo is None:
            return
        try:
            addresses = [
                socket.inet_aton(host)
                for host in self._network_ipv4_addresses()
            ]
            if not addresses:
                return
            info = ServiceInfo(
                "_http._tcp.local.",
                "SectorFlow._http._tcp.local.",
                addresses=addresses,
                port=port,
                properties={"path": "/", "app": "SectorFlow"},
                server="sectorflow.local.",
            )
            mdns = Zeroconf()
            mdns.register_service(info, allow_name_change=False)
            self._mdns = mdns
            self._mdns_info = info
        except Exception:
            self._mdns = None
            self._mdns_info = None

    def stop_server(self) -> None:
        self._timer.stop()
        mdns, mdns_info = self._mdns, self._mdns_info
        self._mdns = None
        self._mdns_info = None
        if mdns is not None:
            try:
                if mdns_info is not None:
                    mdns.unregister_service(mdns_info)
                mdns.close()
            except Exception:
                pass
        server, self._server = self._server, None
        thread, self._thread = self._thread, None
        if server is not None:
            server.shutdown(); server.server_close()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)

    def closeEvent(self, event) -> None: self.stop_server(); event.accept()

    def _index_html(self) -> str:
        from src.i18n import tr

        from src.ui.widget_registry import WIDGET_DEFINITIONS

        labels = {
            definition.widget_id: tr(definition.title)
            for definition in WIDGET_DEFINITIONS
        }
        return index_html(
            self.sources,
            self.config,
            {
                "empty": tr("Nenhum widget foi publicado ainda."),
                "sharing": tr("Compartilhamento"),
                "shared": tr("Widgets compartilhados"),
                "hint": tr(
                    "Abra um dos links abaixo neste dispositivo ou use-o "
                    "como fonte de navegador no OBS."
                ),
            },
            labels,
        )

    def _widget_html(self, widget_id: str, client_ip: str = "") -> str:
        if widget_id not in self.sources:
            from src.i18n import tr

            return (
                '<!doctype html><meta charset="utf-8"><body>'
                + html.escape(tr("Widget não publicado"))
                + '</body>'
            )
        safe=html.escape(widget_id, quote=True); fps=max(1,min(120,_safe_int(self.config.get("fps",10), 10)))
        # Romario (2026-12-22): diferenciar quem assiste. Mesmo PC
        # (127.0.0.1, OBS/navegador local) recebe ate 120; aparelho
        # da rede (celular Wi-Fi/outro PC) fica limitado a 30 para
        # nao engasgar. Cabo e Wi-Fi nao se distinguem pelo IP.
        if client_ip not in ("127.0.0.1", "::1"):
            fps = min(fps, 30)
        delay=round(1000/fps)
        # Pre-carrega o proximo frame fora da tela e so troca depois
        # de carregado: trocar o src direto apagava a imagem a cada
        # tick enquanto o PNG baixava (piscando no OBS). Sem dados
        # (compartilhamento desligado, servidor fora, erro), esconde
        # uma vez e fica transparente e parado, tentando em silencio
        # ate voltar -- nunca icone quebrado buscando atualizacao.
        return f'''<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;width:100%;height:100%;overflow:hidden;background:transparent}}img{{display:block;width:100%;height:100%;object-fit:contain;opacity:0}}</style></head><body><img id="w"><script>const i=document.getElementById('w');function tick(){{const n=new Image();n.onload=function(){{i.src=n.src;i.style.opacity=1;setTimeout(tick,{delay})}};n.onerror=function(){{i.style.opacity=0;setTimeout(tick,1000)}};n.src='/frame/{safe}.png?t='+Date.now()}}tick();</script></body></html>'''

    def local_addresses(self) -> list[str]:
        port = _safe_int(self.config.get("port", 8765), 8765)
        addresses = self._network_ipv4_addresses()
        values = [f"http://{address}:{port}" for address in addresses]
        values.append(f"http://127.0.0.1:{port}")
        values.append(f"http://sectorflow.local:{port}")
        return values

    @staticmethod
    def _network_ipv4_addresses() -> list[str]:
        addresses: list[str] = []

        def add(address: str) -> None:
            if address and not address.startswith("127.") and address not in addresses:
                addresses.append(address)

        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.connect(("8.8.8.8", 80))
                add(str(probe.getsockname()[0]))
        except OSError:
            pass
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                add(str(info[4][0]))
            for address in socket.gethostbyname_ex(socket.gethostname())[2]:
                add(address)
        except OSError: pass
        return addresses
