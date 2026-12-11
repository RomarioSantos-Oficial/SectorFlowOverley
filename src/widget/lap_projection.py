from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any, Iterable


@dataclass(slots=True)
class RaceLapProjection:
    final_laps: float
    remaining_laps: float
    class_final_laps: float
    global_finish_horizon_s: float | None
    finish_laps: float
    finish_remaining_laps: float
    confirmed_laps_down: int = 0
    reference: str = ""
    # Total na numeração da volta EXIBIDA (volta em andamento =
    # concluídas + 1), para o cabeçalho "atual/total" não mostrar o
    # total uma volta atrás da volta atual. Ver _display_total.
    display_final_laps: float = 0.0
    display_class_final_laps: float = 0.0
    # Distância, em segundos, do cruzamento decisivo até a fronteira
    # que mudaria o total inteiro (zero do cronômetro / horizonte da
    # bandeirada). Margem pequena = projeção na fronteira, onde ruído
    # de ritmo/fonte fazia o total piscar (print da Joana: Hypercar
    # 17/18.0 oscilando com 70 s restantes e ritmo ~49 s). O
    # estabilizador usa isto para só trocar o total com evidência
    # sustentada. Infinito = total certo (fixo/finished/bandeirada).
    finish_margin_s: float = math.inf
    # Mesma margem com sinal: positivo = cruzamento decisivo antes
    # da fronteira (volta extra garantida), negativo = cruzamento
    # depois da fronteira (volta extra perdida por pouco). É o que
    # permite o decimal exibido deslizar suavemente perto da
    # fronteira (18.9 -> 19.0 quando aperta, pedido da Joana), em
    # vez de saltar entre 18.0 e 19.0.
    signed_finish_margin_s: float = math.inf


def _number(source: Any, name: str) -> float:
    try:
        value = float(getattr(source, name, 0.0) or 0.0)
    except (TypeError, ValueError):
        return 0.0
    return value if math.isfinite(value) else 0.0


def _integer(source: Any, name: str, default: int = 0) -> int:
    try:
        value = getattr(source, name, default)
        return default if value is None or value == "" else int(value)
    except (TypeError, ValueError):
        return default


def _progress(row: Any, track_length_m: float) -> float:
    completed = max(0, _integer(row, "laps"))
    if track_length_m <= 1.0:
        return float(completed)
    fraction = max(
        0.0,
        min(0.999999, _number(row, "lap_distance_m") / track_length_m),
    )
    return completed + fraction


def _lap_fraction(row: Any, track_length_m: float) -> float:
    return _progress(row, track_length_m) - max(0, _integer(row, "laps"))


def _lap_time(row: Any) -> float:
    """Ritmo típico do carro, sem deixar volta atípica virar referência.

    Uma volta muito lenta de pit (no LMU bandeira amarela não
    diminui o ritmo e não há safety car; só o pit contamina de
    verdade) não representa o ritmo com que as voltas restantes serão
    feitas: usá-la subestima as voltas possíveis. Quando a melhor volta
    conhecida existe e o candidato está mais de 15% acima dela, ele é
    descartado e o próximo candidato é tentado; sem candidato são, a
    própria melhor volta é a referência. Sem melhor volta conhecida, o
    comportamento é o de sempre (estimada, depois última).
    """
    best = _number(row, "best_lap_s")
    best = best if 3.0 <= best <= 1800.0 else 0.0
    # Ritmo ESTÁVEL dentro da volta: última concluída, depois melhor.
    # A estimada do jogo (mEstimatedLapTime) varia a cada amostra com
    # setor/tráfego e alterna entre memória e REST; usá-la como ritmo
    # fazia o total inteiro piscar quando o cruzamento decisivo caía
    # perto do zero (70 s restantes, ritmo ~49 s: cruzar em ~21 s
    # decide entre 18 e 19 voltas). Ela só entra sem última/melhor.
    for name in ("last_lap_s", "best_lap_s", "estimated_lap_s"):
        value = _number(row, name)
        if not 3.0 <= value <= 1800.0:
            continue
        if best and name != "best_lap_s" and not (
            best * 0.85 <= value <= best * 1.15
        ):
            # Estimada/última muito acima da melhor = volta de pit
            # contaminando (amarela não diminui o ritmo no LMU); muito abaixo = corte/erro de
            # leitura. Nenhuma das duas é o ritmo da chegada.
            continue
        return value
    return best


def _time_to_line(row: Any, pace_s: float, track_length_m: float) -> float:
    if track_length_m > 1.0:
        # Posição na pista + ritmo estável: o instante projetado do
        # cruzamento não oscila com a estimada do jogo alternando
        # entre memória e REST a cada amostra.
        fraction = _lap_fraction(row, track_length_m)
        return max(0.001, pace_s * (1.0 - fraction))
    estimated = _number(row, "estimated_lap_s")
    time_into = _number(row, "time_into_lap_s")
    if (
        estimated >= 3.0
        and pace_s * 0.85 <= estimated <= pace_s * 1.15
        and 0.0 <= time_into < estimated
    ):
        return max(0.001, estimated - time_into)
    return max(0.001, pace_s)


def _active(rows: Iterable[Any]) -> list[Any]:
    return [
        row
        for row in rows
        if _integer(row, "position", _integer(row, "overall_position")) > 0
        and _integer(row, "finish_status") not in {2, 3}
        and not bool(getattr(row, "in_garage", False))
    ]


def _overall_position(row: Any) -> int:
    value = _integer(row, "overall_position")
    return value if value > 0 else _integer(row, "position", 9999)


def _class_position(row: Any) -> int:
    value = _integer(row, "class_position")
    if value <= 0:
        value = _integer(row, "position_in_class")
    return value if value > 0 else 9999


def _checkered_triggered(session: Any, leader: Any, remaining_s: float) -> bool:
    """A bandeirada do líder geral já começou?

    Sem esta trava, depois de o cronômetro zerar e o líder geral
    cruzar a linha, o horizonte era recalculado para o cruzamento
    SEGUINTE dele: todas as categorias ganhavam uma volta fantasma
    (prints da Joana: Hypercar 18.0 -> 19.0, LMGT3 15.8 -> 16.7 com
    o relógio zerado). Sinais aceitos, do mais explícito ao derivado:
    corrida encerrada, fase de sessão encerrada/bandeirada, líder
    geral já classificado como finished, ou o líder geral tendo
    iniciado a volta atual depois do instante oficial de fim.
    """
    if bool(getattr(session, "race_finished", False)):
        return True
    if _integer(session, "game_phase") in {8, 9}:
        return True
    phase_name = str(getattr(session, "game_phase_name", "") or "").upper()
    if phase_name in {"CHECKERED", "SESSION OVER", "RACE OVER", "FINISHED"}:
        return True
    if _integer(leader, "finish_status") == 1:
        return True
    if remaining_s > 0.0:
        return False
    end_event_s = _number(session, "end_event_time_s")
    if end_event_s <= 0.0:
        return False
    lap_start_s = _number(leader, "lap_start_event_time_s")
    if lap_start_s > end_event_s + 1e-6:
        return True
    current_event_s = _number(session, "current_event_time_s")
    time_into_s = _number(leader, "time_into_lap_s")
    return (
        current_event_s > end_event_s
        and time_into_s > 0.0
        and current_event_s - time_into_s > end_event_s + 1e-6
    )


def _finish_horizon(
    remaining_s: float,
    leader: Any,
    pace_s: float,
    track_length_m: float,
    session: Any = None,
) -> float:
    if session is not None and _checkered_triggered(
        session, leader, remaining_s
    ):
        # Bandeirada já dada: cada categoria termina no próximo
        # cruzamento do líder DELA, sem volta extra pelo líder geral.
        return 0.0
    if _integer(leader, "finish_status") == 1:
        return 0.0
    next_line_s = _time_to_line(leader, pace_s, track_length_m)
    remaining_s = max(0.0, remaining_s)
    if next_line_s > remaining_s + 1e-6:
        return next_line_s
    # Cruzar antes ou exatamente em 0 inicia mais uma volta. A bandeirada
    # geral começa no primeiro cruzamento estritamente posterior ao tempo.
    full_laps = math.floor((remaining_s - next_line_s) / pace_s + 1e-9) + 1
    return next_line_s + full_laps * pace_s


def _crossings_until_checkered(
    row: Any,
    horizon_s: float,
    pace_s: float,
    track_length_m: float,
) -> int:
    if _integer(row, "finish_status") == 1:
        return 0
    next_line_s = _time_to_line(row, pace_s, track_length_m)
    if next_line_s >= horizon_s - 1e-6:
        return 1
    # O carro cruza normalmente antes da bandeirada e termina no primeiro
    # cruzamento que ocorrer em ou depois do líder geral receber a bandeirada.
    return 1 + int(math.ceil((horizon_s - next_line_s) / pace_s - 1e-9))


def _confirmed_class_laps_down(
    target: Any,
    class_leader: Any,
    track_length_m: float,
    target_progress: float | None = None,
) -> int:
    progress_gap = _progress(class_leader, track_length_m) - (
        _progress(target, track_length_m)
        if target_progress is None
        else target_progress
    )
    # Volta a menos é progresso total uma volta atrás, não só o
    # contador de concluídas diferente: líder com 5 concluídas no
    # início da pista e alvo com 4 concluídas a 40% da volta estão
    # na mesma volta de corrida (diferença de progresso 0,6), e o
    # alvo ainda completa o total oficial. Sem distância na pista,
    # o progresso cai para as concluídas e a diferença continua
    # valendo como antes.
    progress_down = max(0, int(math.floor(progress_gap + 1e-6)))
    target_behind = _integer(target, "laps_behind_leader", -1)
    leader_behind = _integer(class_leader, "laps_behind_leader", -1)
    if target_behind >= 0 and leader_behind >= 0:
        official = target_behind - leader_behind
        if official > 0:
            # lapsBehindLeader é contra o líder GERAL: se ele
            # ultrapassou o alvo antes do líder da categoria, o
            # oficial cria uma volta fantasma. Só conta a volta que
            # o progresso dentro da categoria confirma.
            return min(official, progress_down)
        if official == 0 and (target_behind or leader_behind):
            return 0
        # Ambos zerados é dado ausente (fallback de memória), não
        # confirmação de mesma volta: vale o progresso abaixo.
    return progress_down


def _display_total(progress_at_finish: float) -> float:
    """Converte progresso fracionário para a numeração exibida.

    O progresso conta voltas CONCLUÍDAS + fração da volta atual
    (16.2 = 16 concluídas, 20% da volta 17). A volta atual exibida
    no cabeçalho é concluídas + 1 (17), então mostrar o progresso
    puro como total deixa o total uma volta atrás da volta atual
    (17/16.2, print da Joana). Na numeração exibida, o total é a
    volta em andamento na bandeirada + a fração dela já percorrida:
    16.2 -> 17.2, 18.6 -> 19.6. Progresso inteiro exato é cruzamento
    na linha: 19.0 continua 19.0, sem inventar a volta 20.
    """
    value = max(0.0, float(progress_at_finish))
    whole = math.floor(value + 1e-9)
    fraction = value - whole
    if fraction <= 1e-9:
        return float(whole)
    return whole + 1.0 + fraction


def _signed_boundary_margin_s(
    next_line_s: float, pace_s: float, boundary_s: float
) -> float:
    """Margem com sinal do cruzamento projetado mais próximo.

    Positivo: o cruzamento decisivo cai antes da fronteira (a volta
    extra está garantida por essa margem). Negativo: cai depois (a
    volta extra foi perdida por essa margem).
    """
    if pace_s < 3.0:
        return math.inf
    steps = (boundary_s - next_line_s) / pace_s
    nearest = next_line_s + round(steps) * pace_s
    return boundary_s - nearest


def _boundary_margin_s(
    next_line_s: float, pace_s: float, boundary_s: float
) -> float:
    """Segundos entre o cruzamento projetado mais próximo e a fronteira."""
    return abs(_signed_boundary_margin_s(next_line_s, pace_s, boundary_s))


# Janela, em segundos de margem, em que o decimal exibido desliza
# suavemente até o inteiro da fronteira. Fora dela o decimal é o da
# projeção pura; dentro, quanto mais apertado, mais perto do inteiro
# decisivo: margem de 1 s abaixo da fronteira mostra 18.9, e ao
# garantir a volta mostra 19.0 — sem saltar entre 18.0 e 19.0.
_TIGHT_WINDOW_S = 10.0


def _tight_display(
    display: float, finish: float, signed_margin_s: float
) -> float:
    """Decimal exibido com transição suave perto da fronteira.

    O inteiro da fronteira é ``finish`` quando a volta extra está
    garantida (margem positiva) e ``finish + 1`` quando ela foi
    perdida por pouco (margem negativa): dos dois lados o decimal
    converge para o mesmo inteiro conforme a margem aperta, então
    a exibição é contínua através da fronteira. O total inteiro
    (``finish_laps``) não muda; isto é só a exibição.
    """
    if not math.isfinite(signed_margin_s):
        return display
    margin = abs(signed_margin_s)
    if margin >= _TIGHT_WINDOW_S:
        return display
    boundary = finish if signed_margin_s >= 0.0 else finish + 1.0
    weight = 1.0 - margin / _TIGHT_WINDOW_S
    return display + weight * (boundary - display)


class LapTotalStabilizer:
    """Histerese do total inteiro exibido, por chave (categoria/alvo).

    Perto da fronteira (cruzamento decisivo a poucos segundos do
    zero/horizonte), qualquer ruído de ritmo ou de fonte alternando
    virava o total inteiro a cada amostra: o cabeçalho piscava entre
    18.0 e 19.x sem a corrida mudar. Regra: total novo só entra com
    evidência sustentada — margem forte (>= ``strong_margin_s``)
    entra na hora; margem fraca precisa se repetir pelo mesmo total
    durante ``sustain_s`` segundos de tempo de sessão. Enquanto isso
    o total exibido fica congelado no último aceito. Bandeirada,
    corrida por voltas e finished têm margem infinita e entram na
    hora, sem atrasar o fim da corrida.
    """

    def __init__(
        self, *, strong_margin_s: float = 3.0, sustain_s: float = 2.0
    ) -> None:
        self._strong_margin_s = max(0.0, float(strong_margin_s))
        self._sustain_s = max(0.0, float(sustain_s))
        self._accepted: dict[str, RaceLapProjection] = {}
        self._candidate: dict[str, tuple[float, float]] = {}
        self._last_now: dict[str, float] = {}
        # Cruzamento da referência (líder da categoria, ou o jogador
        # quando ele está 1+ volta atrás do líder): identidade e
        # voltas concluídas dela no último recálculo aceito. Entre
        # cruzamentos o total/decimal exibido fica congelado, sem
        # variar durante a volta (regra da Joana).
        self._reference: dict[str, tuple[str, int]] = {}

    def reset(self) -> None:
        self._accepted.clear()
        self._candidate.clear()
        self._last_now.clear()
        self._reference.clear()

    def update(
        self,
        key: str,
        projection: RaceLapProjection,
        now_s: float,
        *,
        reference_laps: int | None = None,
        reference_id: str = "",
    ) -> RaceLapProjection:
        # Regra da Joana: o cálculo só muda quando o líder da
        # categoria passa na linha de chegada — ou o jogador, quando
        # o cálculo é baseado nele por estar 1+ volta atrás do líder
        # da categoria. Quem chama passa as voltas concluídas e a
        # identidade dessa referência; entre cruzamentos devolvemos
        # a projeção aceita no cruzamento anterior, estável. A
        # primeira amostra, troca de referência (novo líder), sessão
        # reiniciada (voltas da referência caindo) e estados finais
        # (bandeirada/fixed/finished, margem infinita) recalculam na
        # hora, sem segurar total velho no fim da corrida.
        if reference_laps is not None:
            accepted_before = self._accepted.get(key)
            baseline = self._reference.get(key)
            if (
                accepted_before is not None
                and baseline is not None
                and baseline[0] == reference_id
                and baseline[1] <= reference_laps
                and reference_laps == baseline[1]
                and math.isfinite(projection.finish_margin_s)
            ):
                return accepted_before
            self._reference[key] = (reference_id, int(reference_laps))
        now = float(now_s or 0.0)
        last_now = self._last_now.get(key, 0.0)
        if now > 0.0 and last_now > 0.0 and now + 2.0 < last_now:
            # Sessão reiniciou: evidência anterior não vale.
            self._accepted.pop(key, None)
            self._candidate.pop(key, None)
            self._reference.pop(key, None)
            if reference_laps is not None:
                self._reference[key] = (
                    reference_id,
                    int(reference_laps),
                )
        if now > 0.0:
            self._last_now[key] = now
        accepted = self._accepted.get(key)
        if (
            accepted is None
            or projection.finish_laps == accepted.finish_laps
            or projection.finish_margin_s >= self._strong_margin_s
            or now <= 0.0
        ):
            self._accepted[key] = projection
            self._candidate.pop(key, None)
            return projection
        candidate_finish, candidate_since = self._candidate.get(
            key, (projection.finish_laps, now)
        )
        if candidate_finish != projection.finish_laps:
            candidate_finish, candidate_since = projection.finish_laps, now
        self._candidate[key] = (candidate_finish, candidate_since)
        if now - candidate_since >= self._sustain_s:
            self._accepted[key] = projection
            self._candidate.pop(key, None)
            return projection
        # Segura só o total INTEIRO aceito até a evidência sustentar
        # a troca. O decimal exibido vem da projeção nova, que perto
        # da fronteira já desliza suavemente (18.9 -> 19.0 quando
        # aperta): congelar o decimal faria ele saltar de uma vez
        # ao aceitar, e passar o decimal puro dos dois lados da
        # fronteira converge para o mesmo inteiro, sem piscar.
        return replace(
            projection,
            finish_laps=accepted.finish_laps,
        )


def project_race_laps(
    session: Any,
    target: Any | None,
    class_rows: Iterable[Any] | None = None,
    *,
    target_completed_laps: int | None = None,
    target_lap_fraction: float | None = None,
    pit_loss_s: float = 0.0,
) -> RaceLapProjection | None:
    """Projeta as voltas da chegada com uma única bandeirada.

    Fórmula (corrida por tempo):

    1. Horizonte da bandeirada ``H``: instante do primeiro cruzamento
       do líder GERAL estritamente depois de o relógio zerar, no ritmo
       típico dele (``_finish_horizon``). É o líder geral quem encerra
       a corrida para todas as categorias. Depois que ele cruza com o
       relógio zerado, ``H`` fica travado em 0 (``_checkered_triggered``):
       nenhuma categoria ganha volta extra pelo cruzamento seguinte
       dele; cada uma termina no próximo cruzamento do líder dela.
    2. Total da categoria: cruzamentos do líder DA CATEGORIA até ``H``
       no ritmo típico dele; ``class_final_laps`` é o progresso
       fracionário dele em ``H`` (limitado ao cruzamento final) e o
       total inteiro da categoria é o cruzamento em que ele recebe a
       bandeirada. Regra da Joana: se o líder geral cruza a linha
       antes de o cronômetro zerar, mesmo por milésimos, ele ganha
       mais uma volta e o fim é o cruzamento seguinte dele; as outras
       categorias, mesmo cruzando com o cronômetro geral já zerado,
       completam a volta em que estão quando o líder geral encerra,
       ganhando essa volta extra correspondente — nem inflar antes
       da hora, nem uma volta a mais depois da bandeirada.
    3. Total do alvo: total da categoria menos as voltas confirmadas
       que o alvo está atrás do líder da categoria
       (``confirmed_laps_down``, pelo dado oficial ou pelo progresso).
       Quem chama decide o alvo: no cabeçalho da categoria do jogador,
       o alvo é o líder da categoria, salvo quando ele está 1+ volta à
       frente do jogador — aí o alvo é o próprio jogador.
    4. Pit previsto: ``pit_loss_s`` é a perda total de tempo ainda
       prevista em paradas do ALVO antes da chegada. Ela atrasa o
       progresso do alvo em ``pit_loss_s / ritmo_do_alvo`` voltas no
       horizonte ``H`` (o horizonte do líder geral não muda); o total
       inteiro só cai quando esse atraso empurra o cruzamento final
       para a volta anterior. Corrida por voltas (``max_laps``) ignora
       o pit: o total é o limite oficial menos as voltas perdidas.

    Ritmo típico (``_lap_time``) descarta volta muito lenta de pit
    como referência (amarela não diminui o ritmo; sem safety car), para ela não contaminar a conta.

    Precisão e limites: é a projeção mais precisa defensável com os
    dados atuais — instante da bandeirada pelo líder geral (tempo
    restante, posição dele na pista e ritmo recente sem pit contaminando)
    e cruzamentos do líder de cada categoria até esse instante, com
    a volta atual contando como volta em andamento
    (``display_final_laps``, via ``_display_total``). Não há histórico
    de ritmo por setor nem previsão de tráfego, pit futuro (além da
    perda configurada): o ritmo é tratado como
    constante, então o decimal é uma estimativa, não uma garantia;
    o total inteiro (``finish_laps``) só muda quando um cruzamento
    projetado atravessa o instante da bandeirada.
    """
    if target is None:
        return None

    track_length_m = max(0.0, _number(session, "track_length_m"))
    target_completed = (
        max(0, _integer(target, "laps"))
        if target_completed_laps is None
        else max(0, int(target_completed_laps))
    )
    target_fraction = (
        _lap_fraction(target, track_length_m)
        if target_lap_fraction is None
        else max(0.0, min(0.999999, float(target_lap_fraction)))
    )
    target_progress = target_completed + target_fraction
    rows = _active(list(getattr(session, "drivers", []) or []))
    candidates = _active(list(class_rows or []))
    class_leader = min(candidates, key=_class_position, default=target)
    if class_leader is None:
        return None

    # Só o alvo já finished encerra a conta dele. ``race_finished``
    # significa que o líder geral recebeu a bandeirada; as demais
    # categorias ainda completam a volta atual do líder delas
    # (horizonte 0 em ``_checkered_triggered``), sem ganhar volta extra.
    if _integer(target, "finish_status") == 1:
        final = float(target_completed)
        return RaceLapProjection(
            final_laps=final,
            remaining_laps=0.0,
            class_final_laps=float(
                max(0, _integer(class_leader, "laps"))
            ),
            global_finish_horizon_s=0.0,
            finish_laps=final,
            finish_remaining_laps=0.0,
            reference="finished",
            display_final_laps=final,
            display_class_final_laps=float(
                max(0, _integer(class_leader, "laps"))
            ),
        )

    laps_down = _confirmed_class_laps_down(
        target,
        class_leader,
        track_length_m,
        target_progress,
    )
    maximum = _integer(session, "max_laps")
    if 0 < maximum <= 500:
        final = max(float(target_completed), float(maximum - laps_down))
        return RaceLapProjection(
            final_laps=final,
            remaining_laps=max(0.0, final - target_progress),
            class_final_laps=float(maximum),
            global_finish_horizon_s=None,
            finish_laps=final,
            finish_remaining_laps=max(0.0, final - target_progress),
            confirmed_laps_down=laps_down,
            reference="fixed_laps",
            display_final_laps=final,
            display_class_final_laps=float(maximum),
        )

    overall_leader = min(rows, key=_overall_position, default=None)
    if overall_leader is None:
        return None

    overall_pace = _lap_time(overall_leader)
    class_pace = _lap_time(class_leader)
    if overall_pace < 3.0 or class_pace < 3.0:
        return None

    remaining_s = max(0.0, _number(session, "remaining_time_s"))
    horizon = _finish_horizon(
        remaining_s,
        overall_leader,
        overall_pace,
        track_length_m,
        session,
    )
    class_crossings = _crossings_until_checkered(
        class_leader,
        horizon,
        class_pace,
        track_length_m,
    )
    class_finish = float(
        max(0, _integer(class_leader, "laps")) + class_crossings
    )
    # A previsão exibida conserva a fração que a categoria terá percorrido
    # quando o líder geral iniciar a bandeirada. O total efetivamente
    # completado ao cruzar a linha continua separado para combustível.
    class_progress = _progress(class_leader, track_length_m)
    class_final = min(
        class_finish,
        max(class_progress, class_progress + horizon / class_pace),
    )
    # Total do alvo pelo ritmo e cruzamentos DELE até a bandeirada:
    # usar o progresso do líder da categoria menos as voltas atrás
    # supõe o ritmo do líder para o alvo e inflava o total do
    # jogador uma volta atrás (cabeçalho baseado nele, regra da
    # Joana). Sem ritmo do alvo, vale a conta pela categoria.
    target_pace = _lap_time(target)
    if target_pace >= 3.0:
        target_crossings = _crossings_until_checkered(
            target, horizon, target_pace, track_length_m
        )
        finish = float(target_completed + target_crossings)
        final = min(
            finish,
            max(target_progress, target_progress + horizon / target_pace),
        )
    else:
        target_crossings = class_crossings
        final = max(target_progress, class_final - laps_down)
        finish = max(float(target_completed), class_finish - laps_down)
    pit_loss = max(0.0, float(pit_loss_s or 0.0))
    if pit_loss > 0.0:
        # Parada ainda prevista do alvo: o progresso dele no horizonte
        # da bandeirada atrasa pit_loss/ritmo voltas. O total inteiro
        # só diminui se o atraso empurrar o cruzamento final para a
        # volta anterior (teto do total fracionário ajustado).
        pit_laps = pit_loss / (target_pace or class_pace)
        final = max(target_progress, final - pit_laps)
        finish = min(
            finish,
            max(
                float(target_completed),
                float(math.ceil(final - 1e-9)),
            ),
        )
        if target is class_leader or (
            _integer(target, "slot_id", -1) > 0
            and _integer(target, "slot_id", -1)
            == _integer(class_leader, "slot_id", -2)
        ):
            # O alvo é o próprio líder da categoria: o total da
            # categoria também atrasa com a parada dele.
            class_final = max(class_progress, class_final - pit_laps)
    if horizon <= 0.0:
        signed_margin = math.inf
        signed_class_margin = math.inf
    else:
        # Fronteiras que viram o total inteiro: cruzamento do líder
        # geral perto do zero do cronômetro e cruzamento do líder da
        # categoria perto do horizonte da bandeirada. A decisiva é a
        # de menor margem; a do líder geral só conta se virar o
        # horizonte realmente mudar os cruzamentos da categoria.
        signed_overall = _signed_boundary_margin_s(
            _time_to_line(overall_leader, overall_pace, track_length_m),
            overall_pace,
            remaining_s,
        )
        flipped_horizon = horizon + (
            overall_pace if signed_overall < 0.0 else -overall_pace
        )
        decisive_row = target if target_pace >= 3.0 else class_leader
        decisive_pace = target_pace if target_pace >= 3.0 else class_pace
        decisive_crossings = (
            target_crossings if target_pace >= 3.0 else class_crossings
        )
        if _crossings_until_checkered(
            decisive_row, flipped_horizon, decisive_pace, track_length_m
        ) == decisive_crossings:
            signed_overall = math.inf
        same_leader = class_leader is overall_leader or (
            _integer(class_leader, "slot_id", -1) > 0
            and _integer(class_leader, "slot_id", -1)
            == _integer(overall_leader, "slot_id", -2)
        )
        # Líder da categoria = líder geral: o horizonte É o
        # cruzamento dele, margem zero por definição, não fronteira
        # apertada. A fronteira dele é o zero do cronômetro, acima.
        signed_class = (
            math.inf
            if same_leader
            else _signed_boundary_margin_s(
                _time_to_line(class_leader, class_pace, track_length_m),
                class_pace,
                horizon,
            )
        )
        # Margem decisiva do total do ALVO: cruzamento dele perto
        # do horizonte, não o do líder da categoria quando o alvo
        # é o jogador uma volta atrás (cálculo baseado nele).
        if target_pace >= 3.0 and decisive_row is not class_leader:
            signed_target = _signed_boundary_margin_s(
                _time_to_line(target, target_pace, track_length_m),
                target_pace,
                horizon,
            )
        else:
            signed_target = signed_class
        signed_margin = min(
            (signed_overall, signed_target), key=abs
        )
        signed_class_margin = min(
            (signed_overall, signed_class), key=abs
        )
    margin = abs(signed_margin)
    class_margin = abs(signed_class_margin)
    return RaceLapProjection(
        final_laps=final,
        remaining_laps=max(0.0, final - target_progress),
        class_final_laps=class_final,
        global_finish_horizon_s=horizon,
        finish_laps=finish,
        finish_remaining_laps=max(0.0, finish - target_progress),
        confirmed_laps_down=laps_down,
        reference="overall_leader_checkered",
        display_final_laps=_tight_display(
            _display_total(final), finish, signed_margin
        ),
        display_class_final_laps=_tight_display(
            _display_total(class_final), class_finish, signed_class_margin
        ),
        finish_margin_s=margin,
        signed_finish_margin_s=signed_margin,
    )
