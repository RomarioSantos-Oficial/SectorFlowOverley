"""Relatório pós-corrida: análise pura das voltas de uma sessão.

Pedido da Joana (2026-12-22): aba própria antes de Voltas, sempre
analisando as corridas que o piloto quiser, com configuração na aba
própria. Este módulo é só a conta (sem Qt, sem banco): recebe as
voltas gravadas e as opções da aba e devolve o resumo.
"""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

# Códigos de sessão do LMU: 1-4 treino, 5-8 quali, 10-13 corrida.
def session_kind(session_number: int) -> str:
    number = int(session_number or 0)
    if 10 <= number <= 13:
        return "race"
    if 5 <= number <= 8:
        return "qualifying"
    if 1 <= number <= 4:
        return "practice"
    return "other"


SESSION_KIND_LABELS = {
    "race": "Corrida",
    "qualifying": "Qualificação",
    "practice": "Treino",
    "other": "Sessão",
}

DEFAULT_REPORT_SETTINGS: dict[str, Any] = {
    # Gravar toda sessão ou só corrida (a aba deixa escolher).
    "record_all_sessions": True,
    # Média/ritmo ignoram volta de pit e inválida por padrão.
    "include_pit_laps": False,
    "include_invalid_laps": False,
    # Quantas corridas guardar no histórico.
    "keep_sessions": 50,
}


def normalize_report_settings(raw: Any) -> dict[str, Any]:
    settings = dict(DEFAULT_REPORT_SETTINGS)
    if isinstance(raw, Mapping):
        for key in ("record_all_sessions", "include_pit_laps",
                    "include_invalid_laps"):
            if isinstance(raw.get(key), bool):
                settings[key] = raw[key]
        try:
            keep = int(raw.get("keep_sessions", settings["keep_sessions"]))
        except (TypeError, ValueError):
            keep = settings["keep_sessions"]
        settings["keep_sessions"] = max(1, min(500, keep))
    return settings


@dataclass(slots=True)
class RaceLap:
    lap_number: int
    lap_seconds: float
    sector1: float = 0.0
    sector2: float = 0.0
    sector3: float = 0.0
    pit: bool = False
    invalid: bool = False
    position: int = 0
    position_in_class: int = 0
    fuel_fraction: float | None = None
    virtual_energy_fraction: float | None = None
    penalties: int = 0
    saved_at: float = 0.0


@dataclass(slots=True)
class RaceSession:
    session_key: str
    track: str = ""
    category: str = ""
    car_model: str = ""
    driver_name: str = ""
    session_number: int = 0
    started_at: float = 0.0
    ended_at: float = 0.0
    finished: bool = False
    lap_count: int = 0

    @property
    def kind(self) -> str:
        return session_kind(self.session_number)


def _valid_time(value: float) -> bool:
    return math.isfinite(value) and 1.0 < value < 3600.0


def analyze_race(
    laps: Iterable[RaceLap], settings: Any = None
) -> dict[str, Any]:
    """Resumo da corrida: ritmo, consistência, setores e onde vazou."""
    options = normalize_report_settings(settings)
    ordered = sorted(laps, key=lambda lap: lap.lap_number)
    timed = [lap for lap in ordered if _valid_time(lap.lap_seconds)]
    clean = [
        lap for lap in timed
        if (options["include_pit_laps"] or not lap.pit)
        and (options["include_invalid_laps"] or not lap.invalid)
    ]
    result: dict[str, Any] = {
        "laps_total": len(ordered),
        "laps_timed": len(timed),
        "laps_clean": len(clean),
        "pit_laps": sum(1 for lap in ordered if lap.pit),
        "invalid_laps": sum(1 for lap in ordered if lap.invalid),
        "best_lap": None,
        "best_lap_number": 0,
        "average_lap": None,
        "median_lap": None,
        "consistency_s": None,
        "theoretical_lap": None,
        "best_sectors": (0.0, 0.0, 0.0),
        "sector_loss": (None, None, None),
        "worst_sector": 0,
        "pace_first_half": None,
        "pace_second_half": None,
        "pace_trend_s": None,
        "position_start": 0,
        "position_end": 0,
        "position_best": 0,
        "position_class_end": 0,
        "penalties_end": 0,
        "fuel_used_fraction": None,
        "energy_used_fraction": None,
    }
    if timed:
        best = min(timed, key=lambda lap: lap.lap_seconds)
        result["best_lap"] = best.lap_seconds
        result["best_lap_number"] = best.lap_number
    if clean:
        times = [lap.lap_seconds for lap in clean]
        result["average_lap"] = statistics.fmean(times)
        result["median_lap"] = statistics.median(times)
        if len(times) >= 2:
            result["consistency_s"] = statistics.pstdev(times)
        half = len(times) // 2
        if half >= 1 and len(times) - half >= 1:
            first = statistics.fmean(times[:half]) if half else None
            second = statistics.fmean(times[half:])
            result["pace_first_half"] = first
            result["pace_second_half"] = second
            if first is not None:
                result["pace_trend_s"] = second - first
        best_sectors = []
        sector_loss: list[float | None] = []
        for index, attribute in enumerate(
            ("sector1", "sector2", "sector3")
        ):
            values = [
                float(getattr(lap, attribute))
                for lap in clean
                if _valid_time(float(getattr(lap, attribute)))
            ]
            if values:
                best_sector = min(values)
                best_sectors.append(best_sector)
                sector_loss.append(
                    statistics.fmean(values) - best_sector
                )
            else:
                best_sectors.append(0.0)
                sector_loss.append(None)
        result["best_sectors"] = tuple(best_sectors)
        result["sector_loss"] = tuple(sector_loss)
        if all(value > 0 for value in best_sectors):
            result["theoretical_lap"] = sum(best_sectors)
        losses = [
            (loss, index + 1)
            for index, loss in enumerate(sector_loss)
            if loss is not None
        ]
        if losses:
            result["worst_sector"] = max(losses)[1]
    positioned = [lap for lap in ordered if lap.position > 0]
    if positioned:
        result["position_start"] = positioned[0].position
        result["position_end"] = positioned[-1].position
        result["position_best"] = min(
            lap.position for lap in positioned
        )
        result["position_class_end"] = positioned[-1].position_in_class
    if ordered:
        # Penalidade e acumulada na sessao: vale o maior registro,
        # nao o da ultima volta (que pode vir zerado da fonte).
        result["penalties_end"] = max(lap.penalties for lap in ordered)
    for key, attribute in (
        ("fuel_used_fraction", "fuel_fraction"),
        ("energy_used_fraction", "virtual_energy_fraction"),
    ):
        values = [
            float(getattr(lap, attribute))
            for lap in ordered
            if getattr(lap, attribute) is not None
        ]
        if len(values) >= 2:
            result[key] = values[0] - values[-1]
    return result
