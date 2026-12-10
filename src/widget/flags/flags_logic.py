from __future__ import annotations

import math
import time
from typing import Any

from .flags_models import FlagAlert, FlagCar, FlagsSnapshot
from src.widget.base.config_defaults import config_bool
from src.widget.base.yellow import (
    SLOW_CAUSER_KMH,
    is_yellow_causer,
    yellow_marked,
)


class FlagsLogic:
    """Transforma a telemetria real do LMU em dados para os widgets visuais."""

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        self._session_key = ""
        self._last_game_phase: int | None = None
        self._green_until = 0.0

    def update_config(self, config: dict[str, Any]) -> None:
        self.config = config

    def reset(self) -> None:
        self._session_key = ""
        self._last_game_phase = None
        self._green_until = 0.0

    def update(self, session: Any) -> FlagsSnapshot:
        now = time.monotonic()
        session_key = self._make_session_key(session)
        if session_key != self._session_key:
            self._session_key = session_key
            self._last_game_phase = None
            self._green_until = 0.0

        # LMU: 1-4 = Practice, 5-8 = Qualifying e 10-13 = Race.
        # Test Day (0), Warmup (9) e estados sem sessão não exibem Flags.
        if not self._session_allows_flags(session):
            self._last_game_phase = self._int(session, "game_phase")
            return FlagsSnapshot()

        snapshot = FlagsSnapshot(
            yellow=(
                self.get_yellow_flag_car_info(session)
                if config_bool(self.config.get("show_yellow_flag", True), True)
                else FlagAlert()
            ),
            blue=(
                self.get_blue_flag_car_info(session)
                if config_bool(self.config.get("show_blue_flag", True), True)
                else FlagAlert()
            ),
            green_active=self._update_green(session, now),
        )
        self._last_game_phase = self._int(session, "game_phase")
        return snapshot

    def get_yellow_flag_car_info(self, session: Any) -> FlagAlert:
        player = self._player_row(session)
        if player is None or self._in_paddock(player):
            return FlagAlert()

        player_speed = max(0.0, self._float(player, "speed_kmh"))
        player_speed_ms = max(1.0, player_speed / 3.6)
        max_ahead = max(
            50.0,
            float(self.config.get("yellow_max_ahead_m", 900.0)),
        )
        lookahead = max(
            1.0,
            min(
                10.0,
                float(self.config.get("yellow_lookahead_seconds", 10.0)),
            ),
        )
        ahead_limit = min(max_ahead, player_speed_ms * lookahead)
        lookbehind = max(
            0.0,
            min(
                10.0,
                float(self.config.get("yellow_lookbehind_seconds", 2.0)),
            ),
        )
        behind_limit = max(
            0.0,
            min(
                float(self.config.get("yellow_max_behind_m", 300.0)),
                player_speed_ms * lookbehind,
            ),
        )
        phase = self._int(session, "game_phase")
        # O LMU pode conservar mYellowFlagState e os nomes vindos da API
        # durante transições. A fase 6 é a confirmação oficial de FCY
        # usada pela versão de referência e não permanece presa no menu.
        full_course_yellow = phase == 6
        sector_flags = tuple(getattr(session, "sector_flags", ()) or ())
        # Na memória real do LMU, 1 representa setor sob amarela. Valores
        # como 11 também aparecem durante pista verde e não são amarelas.
        any_sector_yellow = any(int(value or 0) == 1 for value in sector_flags)
        driver_local_yellow = any(
            self._int(row, "flag") in {1, 2}
            for row in self._drivers(session)
            if not self._in_paddock(row)
        )

        # Alerta quando o LMU informa bandeira local/FCY OU quando ha
        # causador pela regra central do standings (carro muito lento
        # fora do pit/garagem): era esse fallback que o Flags nao
        # tinha e por isso perdia amarelas que o standings pegava.
        any_causer = any(
            is_yellow_causer(row, session)
            for row in self._drivers(session)
            if not self._bool(row, "is_player")
        )
        if not (
            full_course_yellow
            or any_sector_yellow
            or driver_local_yellow
            or any_causer
        ):
            return FlagAlert()

        # Durante FCY todos os carros reduzem a velocidade. Tentar apontar
        # o mais próximo como causador produz falsos positivos por definição,
        # pois a memória compartilhada não informa qual carro iniciou o FCY.
        hazard_speed = max(
            1.0,
            float(self.config.get("yellow_hazard_speed_kmh", 15.12)),
        )
        # Carro sem marca individual só entra como perigo se estiver
        # praticamente parado (limite estrito da referência): uma
        # amarela de setor em outro ponto da pista não transforma todo
        # carro lento à frente em causador. Quando o próprio jogador
        # está sob amarela local, a zona é a dele e o limite relativo
        # ajuda a localizar os envolvidos mesmo sem marca individual.
        player_flagged_local_yellow = self._int(player, "flag") in {1, 2}
        candidate_speed_limit = (
            max(
                hazard_speed,
                min(120.0, player_speed * 0.70),
            )
            if player_flagged_local_yellow
            else hazard_speed
        )
        yellow_sectors = tuple(
            index + 1
            for index, value in enumerate(sector_flags)
            if int(value or 0) == 1
        )
        player_sector = self._int(player, "current_sector")
        player_sector_is_yellow = (
            1 <= player_sector <= len(sector_flags)
            and int(sector_flags[player_sector - 1] or 0) == 1
        )
        player_sector_unknown = not 1 <= player_sector <= len(sector_flags)
        player_hazard_speed_limit = max(
            hazard_speed,
            min(45.0, player_speed * 0.30),
        )
        candidates: list[FlagCar] = []
        marked_candidates = 0

        for row in self._drivers(session):
            if self._bool(row, "is_player") or self._in_paddock(row):
                continue
            if self._int(row, "finish_status") != 0:
                continue
            row_speed = max(0.0, self._float(row, "speed_kmh"))
            row_marked_yellow = self._driver_has_local_yellow(row)
            row_is_causer = is_yellow_causer(row, session)
            if full_course_yellow and not row_marked_yellow:
                continue
            if (
                not full_course_yellow
                and not row_marked_yellow
                and not row_is_causer
                and row_speed >= candidate_speed_limit
            ):
                continue

            distance = self._signed_track_gap(session, player, row)
            # Carro apenas marcado (zona) precisa estar dentro da
            # janela do radar; o causador entra sempre, como no
            # standings, mesmo fora da janela configurada.
            if not row_is_causer:
                if distance >= 0.0:
                    if distance > ahead_limit:
                        continue
                elif abs(distance) > behind_limit:
                    continue

            closing_speed_ms = (player_speed - row_speed) / 3.6
            tempo_gap = (
                distance / closing_speed_ms
                if distance >= 0.0 and closing_speed_ms > 0.1
                else 0.0
            )
            radar_x, radar_y, radar_orientation = self._flag_radar_pose(
                player, row, distance
            )
            if row_marked_yellow:
                marked_candidates += 1
            candidates.append(
                self._to_flag_car(
                    row,
                    distance=distance,
                    tempo_gap=tempo_gap,
                    raw_pos_x=radar_x,
                    raw_pos_y=radar_y,
                    relative_orientation_rad=radar_orientation,
                    is_blue=False,
                    player=player,
                )
            )

        # Só os envolvidos aparecem no radar: carro marcado como sob
        # amarela apenas está na zona (todos reduzem), não é o causador.
        # Envolvido é quem está em ritmo de perigo (parado ou muito mais
        # lento que o jogador). Em FCY, só quem está praticamente parado;
        # sem nenhum, o alerta FCY abre sem apontar ninguém. Fora de FCY,
        # se nenhum estiver em ritmo de perigo, mostra só o marcado mais
        # próximo (o carro do cartão), nunca todos os da zona.
        if full_course_yellow:
            candidates = [
                car for car in candidates if car.speed_kmh < hazard_speed
            ]
        else:
            involved_limit = max(
                hazard_speed,
                min(120.0, player_speed * 0.70),
            )
            involved = [
                car
                for car in candidates
                if car.speed_kmh < involved_limit
                or car.speed_kmh < SLOW_CAUSER_KMH
            ]
            if involved:
                candidates = involved
            elif candidates:
                candidates = [min(candidates, key=lambda car: abs(car.distance))]
            marked_candidates = len(candidates)

        # Jogador lento/parado sob amarela de setor só é o perigo se
        # nenhum outro carro estiver marcado individualmente: parado
        # atrás do acidente (ou em fila) não é ser o causador.
        # Estar sob amarela local (mFlag/mUnderYellow) só diz que o
        # jogador está na zona; causador é inferência de velocidade:
        # praticamente parado no setor amarelo e sem outro carro
        # marcado como perigo na janela.
        player_causing_local_yellow = (
            not full_course_yellow
            and marked_candidates == 0
            and any_sector_yellow
            and player_speed < player_hazard_speed_limit
            and (
                player_sector_is_yellow
                or player_sector_unknown
            )
        )
        candidates.sort(key=lambda car: abs(car.distance))
        first_order = 2 if player_causing_local_yellow else 1
        for order, car in enumerate(candidates, start=first_order):
            car.radar_order = order
        if full_course_yellow:
            return FlagAlert(
                active=True,
                driver="FULL COURSE YELLOW",
                category="FCY",
                position=0,
                distance=0.0,
                tempo_gap=0.0,
                cars=candidates,
                yellow_sectors=yellow_sectors,
            )
        if player_causing_local_yellow:
            player_category = str(
                getattr(player, "vehicle_class", "") or "PERIGO LOCAL"
            ).upper()
            player_position = self._int(player, "position_in_class")
            if player_position <= 0:
                player_position = self._int(player, "position")
            return FlagAlert(
                active=True,
                driver="VOCÊ",
                category=player_category[:12],
                position=player_position,
                distance=0.0,
                tempo_gap=0.0,
                cars=candidates,
                player_is_hazard=True,
                sector=player_sector,
                yellow_sectors=yellow_sectors,
            )
        if not candidates:
            # Igual à versão de referência/TinyPedal: uma amarela em
            # outro ponto da pista não abre o widget sem perigo confirmado
            # dentro da distância configurada.
            return FlagAlert()

        target = candidates[0]
        return FlagAlert(
            active=True,
            driver=target.driver,
            category=target.category,
            position=target.position,
            distance=target.distance,
            tempo_gap=target.tempo_gap,
            cars=candidates,
            sector=target.sector,
            yellow_sectors=yellow_sectors,
        )

    def get_blue_flag_car_info(self, session: Any) -> FlagAlert:
        player = self._player_row(session)
        if player is None or self._in_paddock(player):
            return FlagAlert()

        # O TinyPedal usa exclusivamente mFlag == 6. O proprio plugin marca
        # mIndividualPhase == 11 como "not used".
        receiving_blue = self._int(player, "flag") == 6
        if not receiving_blue:
            return FlagAlert()

        player_speed = max(0.0, self._float(player, "speed_kmh"))
        blue_window_s = max(
            0.1,
            float(self.config.get("blue_lookahead_seconds", 10.0)),
        )
        candidates: list[FlagCar] = []
        rows_by_slot: dict[int, Any] = {}
        for row in self._drivers(session):
            if self._bool(row, "is_player") or self._in_paddock(row):
                continue
            if self._int(row, "finish_status") != 0:
                continue

            distance = self._signed_track_gap(session, player, row)
            row_speed = max(0.0, self._float(row, "speed_kmh"))
            closing_speed_ms = (row_speed - player_speed) / 3.6
            if closing_speed_ms <= 0.1:
                if abs(distance) > 15.0:
                    continue
                tempo_gap = 0.0
            else:
                tempo_gap = abs(distance) / closing_speed_ms
            if tempo_gap > blue_window_s:
                continue
            radar_x, radar_y, radar_orientation = self._flag_radar_pose(
                player, row, distance
            )
            rows_by_slot[self._int(row, "slot_id")] = row
            candidates.append(
                self._to_flag_car(
                    row,
                    distance=distance,
                    tempo_gap=tempo_gap,
                    raw_pos_x=radar_x,
                    raw_pos_y=radar_y,
                    relative_orientation_rad=radar_orientation,
                    is_blue=True,
                    player=player,
                )
            )

        # Janela da bandeira azul: aparecem TODOS os carros dentro da
        # janela (aproximando atrás, tempo de chegada até o limite
        # configurado), cada um na sua posição — dois ou mais, se
        # houver. Fora da janela, nenhum entra no radar. Quem tem
        # vantagem de volta é quem está dando volta no jogador: se
        # houver algum assim, só esses contam; sem vantagem
        # identificável na fonte, valem os que chegam atrás dentro da
        # janela. À frente, só quem acabou de passar com vantagem de
        # volta (ou, sem ninguém atrás, quem está à frente na janela).
        if candidates:
            player_laps = self._int(player, "laps")
            player_behind = self._int(player, "laps_behind_leader")

            def _lap_advantage(car: FlagCar) -> bool:
                row = rows_by_slot.get(car.slot_id)
                if row is None:
                    return False
                if self._int(row, "laps") > player_laps:
                    return True
                return (
                    player_behind > 0
                    and self._int(row, "laps_behind_leader") < player_behind
                )

            behind = [car for car in candidates if car.distance < 0.0]
            ahead = [car for car in candidates if car.distance >= 0.0]
            behind_lapping = [car for car in behind if _lap_advantage(car)]
            ahead_lapping = [car for car in ahead if _lap_advantage(car)]
            if behind_lapping:
                candidates = behind_lapping + ahead_lapping
            elif behind:
                candidates = behind
            else:
                candidates = ahead_lapping or ahead
            candidates.sort(key=lambda car: car.tempo_gap)
        for order, car in enumerate(candidates, start=1):
            car.radar_order = order
        if not candidates:
            # A bandeira oficial continua valida mesmo quando nao e possivel
            # identificar com seguranca qual dos carros atras a provocou.
            return FlagAlert(
                active=True,
                driver="BANDEIRA AZUL",
                category="AZUL",
                position=0,
                distance=0.0,
                tempo_gap=0.0,
                cars=[],
            )

        target = candidates[0]
        return FlagAlert(
            active=True,
            driver=target.driver,
            category=target.category,
            position=target.position,
            distance=target.distance,
            tempo_gap=target.tempo_gap,
            cars=candidates,
            sector=target.sector,
        )

    def preview(self, mode: str = "yellow") -> FlagsSnapshot:
        yellow = FlagAlert(
            active=True,
            driver="EXEMPLO",
            category="LMGT3",
            position=1,
            distance=184.0,
            tempo_gap=3.2,
            sector=2,
            yellow_sectors=(2,),
            cars=[
                FlagCar(
                    slot_id=11,
                    driver="EXEMPLO",
                    category="LMGT3",
                    position=1,
                    distance=184.0,
                    tempo_gap=3.2,
                    raw_pos_x=-1.7,
                    raw_pos_y=-80.0,
                    speed_kmh=12.0,
                    radar_order=1,
                    sector=2,
                )
            ],
        )
        blue = FlagAlert(
            active=True,
            driver="EXEMPLO",
            category="HYPER",
            position=2,
            distance=-92.0,
            cars=[
                FlagCar(
                    slot_id=2,
                    driver="EXEMPLO",
                    category="HYPER",
                    position=2,
                    distance=-92.0,
                    raw_pos_x=1.2,
                    raw_pos_y=92.0,
                    speed_kmh=285.0,
                    is_blue_context=True,
                    radar_order=1,
                    sector=3,
                )
            ],
        )
        normalized = str(mode or "yellow").lower()
        if normalized == "blue":
            return FlagsSnapshot(blue=blue)
        if normalized == "green":
            return FlagsSnapshot(green_active=True)
        if normalized == "yellow_blue":
            return FlagsSnapshot(yellow=yellow, blue=blue)
        if normalized == "clear":
            return FlagsSnapshot()
        return FlagsSnapshot(yellow=yellow)

    def _signed_track_gap(self, session: Any, player: Any, row: Any) -> float:
        gap = self._float(row, "lap_distance_m") - self._float(
            player, "lap_distance_m"
        )
        track_length = max(0.0, self._float(session, "track_length_m"))
        if track_length > 100.0:
            half = track_length / 2.0
            gap = (gap + half) % track_length - half
        return gap

    def _relative_lateral(self, player: Any, row: Any) -> float:
        # mPathLateral acompanha o traçado e continua correto nas curvas;
        # projeção em coordenadas mundiais só funciona para carros muito
        # próximos e fazia o radar saltar centenas de metros lateralmente.
        return self._float(row, "path_lateral_m") - self._float(
            player, "path_lateral_m"
        )

    def _flag_radar_pose(
        self, player: Any, row: Any, track_distance: float
    ) -> tuple[float, float, float]:
        """Misma rotación de mPos/mOri del radar TinyPedal, para autos con bandera."""
        orientation = (
            self._float(row, "radar_orientation_yaw_rad")
            - self._float(player, "radar_orientation_yaw_rad")
        )
        if (
            self._bool(player, "radar_position_valid")
            and self._bool(row, "radar_position_valid")
            and abs(track_distance) <= 140.0
        ):
            delta_x = self._float(row, "radar_longitudinal_m") - self._float(
                player, "radar_longitudinal_m"
            )
            delta_y = self._float(row, "radar_lateral_m") - self._float(
                player, "radar_lateral_m"
            )
            yaw = self._float(player, "radar_orientation_yaw_rad") - 3.141592653589793
            cos_yaw, sin_yaw = math.cos(yaw), math.sin(yaw)
            return (
                cos_yaw * delta_x - sin_yaw * delta_y,
                cos_yaw * delta_y + sin_yaw * delta_x,
                orientation,
            )
        # Mantém o alcance maior usado pelos alertas de bandeira; para carros
        # fora do radar físico (140 m), conserva a posição por gap da pista.
        return self._relative_lateral(player, row), -track_distance, orientation

    def _update_green(self, session: Any, now: float) -> bool:
        if not config_bool(self.config.get("show_startlights", True), True):
            return False
        phase = self._int(session, "game_phase")
        duration = max(
            0.5,
            float(self.config.get("green_flag_duration_seconds", 3.0)),
        )
        changed_to_green = (
            self._last_game_phase is not None
            and self._last_game_phase != 5
            and phase == 5
        )
        initial_green = (
            self._last_game_phase is None
            and phase == 5
            and self._float(session, "current_time_s") <= 10.0
        )
        if changed_to_green or initial_green:
            self._green_until = now + duration
        return now <= self._green_until

    def _to_flag_car(
        self,
        row: Any,
        distance: float,
        tempo_gap: float,
        raw_pos_x: float,
        raw_pos_y: float,
        is_blue: bool,
        relative_orientation_rad: float = 0.0,
        player: Any | None = None,
    ) -> FlagCar:
        driver_name = str(getattr(row, "driver_name", "") or "").strip()
        parts = driver_name.split()
        driver = parts[-1].upper() if parts else "---"
        category = str(getattr(row, "vehicle_class", "") or "").strip()
        if not category:
            category = str(getattr(row, "vehicle_name", "") or "CARRO")
        position = self._int(row, "position_in_class")
        if position <= 0:
            position = self._int(row, "position")
        return FlagCar(
            slot_id=self._int(row, "slot_id"),
            driver=driver[:12],
            category=category[:12].upper(),
            position=position,
            distance=distance,
            tempo_gap=round(tempo_gap, 1),
            raw_pos_x=raw_pos_x,
            raw_pos_y=raw_pos_y,
            relative_orientation_rad=relative_orientation_rad,
            path_lateral_m=self._float(row, "path_lateral_m"),
            track_edge_m=self._float(row, "track_edge_m"),
            player_path_lateral_m=(
                self._float(player, "path_lateral_m") if player is not None else 0.0
            ),
            player_track_edge_m=(
                self._float(player, "track_edge_m") if player is not None else 0.0
            ),
            speed_kmh=self._float(row, "speed_kmh"),
            is_blue_context=is_blue,
            sector=self._int(row, "current_sector"),
        )

    @staticmethod
    def _in_paddock(row: Any) -> bool:
        return (
            bool(getattr(row, "in_pits", False))
            or bool(getattr(row, "in_garage", False))
            or int(getattr(row, "pit_state", 0) or 0) > 0
        )

    def _driver_has_local_yellow(self, row: Any) -> bool:
        # Mesma regra central do standings/mapa (base/yellow.py).
        return yellow_marked(row)

    @staticmethod
    def _drivers(session: Any) -> list[Any]:
        return list(getattr(session, "drivers", []) or [])

    def _race_position(self, row: Any) -> int:
        position = self._int(row, "position")
        return position if position > 0 else self._int(row, "position_in_class")

    def _player_row(self, session: Any) -> Any | None:
        return next(
            (row for row in self._drivers(session) if self._bool(row, "is_player")),
            None,
        )

    def _session_allows_flags(self, session: Any) -> bool:
        if not bool(getattr(session, "connected", True)):
            return False
        if bool(getattr(session, "telemetry_paused", False)):
            return False
        if self._int(session, "game_phase") in {0, 8, 9}:
            return False
        session_type = self._int(session, "session")
        return 1 <= session_type <= 8 or 10 <= session_type <= 13

    @staticmethod
    def _make_session_key(session: Any) -> str:
        return "|".join(
            [
                str(getattr(session, "track_name", "") or ""),
                str(getattr(session, "session", 0)),
                str(getattr(session, "max_laps", 0)),
            ]
        )

    @staticmethod
    def _int(source: Any, name: str) -> int:
        try:
            return int(getattr(source, name, 0) or 0)
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _float(source: Any, name: str) -> float:
        try:
            return float(getattr(source, name, 0.0) or 0.0)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _bool(source: Any, name: str) -> bool:
        return bool(getattr(source, name, False))
