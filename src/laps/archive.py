from __future__ import annotations

import gzip
import json
import math
import os
import re
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.laps.race_report import (
    RaceLap,
    RaceSession,
    normalize_report_settings,
    session_kind,
)
from src.laps.timing import current_lap_elapsed_s
from src.laps.trace import reconstruct_trace


TRACE_POINTS = 240
TRACE_MAX_POINTS = 3000
DELTA_SAMPLE_DISTANCE_M = 5.0
_OWNER_CONTEXT_LOCK = threading.Lock()
_ACTIVE_OWNER_KEY = "offline"
_OWNER_CONTEXT_CHECKED_AT = 0.0
_OWNER_CONTEXT_MTIME_NS = -1


def archive_path() -> Path:
    base = Path(
        os.environ.get("LOCALAPPDATA")
        or os.environ.get("APPDATA")
        or (Path.home() / "AppData" / "Local")
    )
    return base / "SectorFlow" / "lap_archive.sqlite3"


def cloud_settings_path() -> Path:
    base = Path(
        os.environ.get("LOCALAPPDATA")
        or os.environ.get("APPDATA")
        or (Path.home() / "AppData" / "Local")
    )
    return base / "SectorFlow" / "lap_cloud.json"


def local_owner_key() -> str:
    """Return the active local profile, refreshing shared process state at most once per second."""
    global _ACTIVE_OWNER_KEY, _OWNER_CONTEXT_CHECKED_AT, _OWNER_CONTEXT_MTIME_NS
    now = time.monotonic()
    if now - _OWNER_CONTEXT_CHECKED_AT < 1.0:
        return _ACTIVE_OWNER_KEY
    with _OWNER_CONTEXT_LOCK:
        now = time.monotonic()
        if now - _OWNER_CONTEXT_CHECKED_AT < 1.0:
            return _ACTIVE_OWNER_KEY
        path = cloud_settings_path()
        try:
            mtime_ns = path.stat().st_mtime_ns
            if mtime_ns != _OWNER_CONTEXT_MTIME_NS:
                settings = json.loads(path.read_text(encoding="utf-8"))
                _ACTIVE_OWNER_KEY = _clean(settings.get("active_owner_key", "offline")) or "offline"
                _OWNER_CONTEXT_MTIME_NS = mtime_ns
        except (OSError, ValueError, TypeError):
            _ACTIVE_OWNER_KEY = "offline"
            _OWNER_CONTEXT_MTIME_NS = -1
        _OWNER_CONTEXT_CHECKED_AT = now
        return _ACTIVE_OWNER_KEY


def set_active_owner_key(owner_key: str) -> None:
    """Activate a local/Discord profile and publish it for isolated overlay processes."""
    global _ACTIVE_OWNER_KEY, _OWNER_CONTEXT_CHECKED_AT, _OWNER_CONTEXT_MTIME_NS
    normalized = _clean(owner_key) or "offline"
    path = cloud_settings_path()
    with _OWNER_CONTEXT_LOCK:
        try:
            settings = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(settings, dict):
                settings = {}
        except (OSError, ValueError, TypeError):
            settings = {}
        settings.pop("owner_key", None)
        settings["active_owner_key"] = normalized
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, path)
        _ACTIVE_OWNER_KEY = normalized
        _OWNER_CONTEXT_CHECKED_AT = time.monotonic()
        try:
            _OWNER_CONTEXT_MTIME_NS = path.stat().st_mtime_ns
        except OSError:
            _OWNER_CONTEXT_MTIME_NS = -1


def _clean(value: Any) -> str:
    return " ".join(str(value or "").strip().split())


def _key(value: str) -> str:
    return _clean(value).casefold()


def _canonical_key(value: str) -> str:
    """Chave sem pontuação/espaço/extensão para pista e carro.

    O mesmo carro chega com grafias diferentes conforme a fonte:
    memória compartilhada publica o arquivo (``...\\Ferrari296.VEH``)
    e a REST publica outro formato de ``vehicleFilename``; o modelo
    vem com espaços e hífens. Sem canonizar, a separação "mesmo
    modelo" gravava a melhor volta numa chave e lia em outra — e
    quando a fonte alternava, a referência pulava entre duas voltas
    de ritmos diferentes. Só letras e números sobrevivem.
    """
    text = _clean(value).replace("\\", "/").rsplit("/", 1)[-1]
    text = re.sub(r"\.[a-z0-9]{1,5}$", "", text, flags=re.IGNORECASE)
    return re.sub(r"[^0-9a-z]+", "", text.casefold())


def _track_key(value: str) -> str:
    return _canonical_key(value)


def _car_key(filename: str, model: str) -> str:
    return _canonical_key(filename) or _canonical_key(model)


def _category_key(value: str) -> str:
    """Chave canonica da categoria para a referencia do delta.

    A mesma classe pode chegar com grafias diferentes ("Garage 56",
    "Innovative", "LMP2_ELMS"); sem canonizar, a melhor volta salva
    numa grafia nao era encontrada na outra — ou pior, a referencia
    de outra categoria era usada. Espelha src/widget/base/classes.py.
    """
    lower = _clean(value).casefold()
    if lower == "inv":
        lower = "innovative"
    rules = (
        ("ic", ("innovative", "garage 56", "garage56", "camaro",
                "hendrick motorsport 2023 #24")),
        ("p2e", ("lmp2_elms", "lmp2 elms", "elms lmp2", "p2e")),
        ("hypercar", ("hyper", "lmh", "lmdh")),
        ("lmp2", ("lmp2",)),
        ("lmp3", ("lmp3",)),
        ("gte", ("gte",)),
        ("lmgt3", ("lmgt3", "gt3")),
        ("lmgt4", ("lmgt4", "gt4")),
    )
    for key, keywords in rules:
        if lower == key or any(word in lower for word in keywords):
            return key
    return _key(value)


def is_online_session(session: Any) -> bool:
    """Only persist laps when LMU exposes a real multiplayer server name.

    An empty/placeholder server name is treated as offline so a temporary
    missing REST field cannot turn a single-player lap into a shared record.
    """
    if session is None or not bool(getattr(session, "connected", False)):
        return False
    server_name = _clean(getattr(session, "server_name", "")).casefold()
    return bool(server_name and server_name not in {"-none-", "none", "offline", "single player"})


@dataclass(slots=True)
class LapRecord:
    record_id: str
    scope: str
    track: str
    category: str
    car_model: str
    car_filename: str
    car_number: str
    slot_id: int
    lap_seconds: float
    sector1: float
    sector2: float
    sector3: float
    trace: list[dict[str, float]]
    saved_at: float
    session_key: str = ""
    pending_upload: bool = False
    upload_after: float | None = None
    owner_key: str = "offline"
    driver_name: str = ""
    track_length_m: float = 0.0

    def public_payload(self, display_name: str) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "scope": self.scope,
            "track": self.track,
            "category": self.category,
            "car_model": self.car_model,
            "car_filename": self.car_filename,
            "car_number": self.car_number,
            "lap_seconds": self.lap_seconds,
            "sector1": self.sector1,
            "sector2": self.sector2,
            "sector3": self.sector3,
            "display_name": _clean(display_name or self.driver_name)[:48],
            "trace": self.trace,
        }


class LapArchiveStore:
    """Small local PB database; only the fastest lap per scope is retained."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else archive_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialise()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=8.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout=8000")
        return connection

    @contextmanager
    def _connection(self):
        """Commit/rollback and close each SQLite handle after a store operation."""
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialise(self) -> None:
        try:
            self._initialise_once()
        except sqlite3.DatabaseError:
            # Banco corrompido nao pode impedir o programa de abrir:
            # preserva o arquivo danificado ao lado e recria um novo.
            stamp = time.strftime("%Y%m%d-%H%M%S")
            backup = self.path.with_name(f"{self.path.name}.corrupt-{stamp}.bak")
            for suffix in ("", "-wal", "-shm"):
                source = Path(f"{self.path}{suffix}")
                if source.exists():
                    source.replace(Path(f"{backup}{suffix}"))
            self._initialise_once()

    def _initialise_once(self) -> None:
        connection = sqlite3.connect(self.path, timeout=8.0)
        try:
            try:
                connection.execute("PRAGMA journal_mode=WAL")
            except sqlite3.OperationalError:
                # Another process may initialize the same per-user archive at
                # launch; SQLite's busy timeout will serialize the DDL below.
                pass
        finally:
            connection.close()
        with self._connection() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS personal_bests (
                    record_id TEXT PRIMARY KEY,
                    scope TEXT NOT NULL,
                    track TEXT NOT NULL,
                    track_key TEXT NOT NULL,
                    category TEXT NOT NULL,
                    category_key TEXT NOT NULL,
                    car_model TEXT NOT NULL,
                    car_filename TEXT NOT NULL,
                    car_key TEXT NOT NULL,
                    car_number TEXT NOT NULL,
                    slot_id INTEGER NOT NULL,
                    lap_seconds REAL NOT NULL,
                    sector1 REAL NOT NULL,
                    sector2 REAL NOT NULL,
                    sector3 REAL NOT NULL,
                    trace_gzip BLOB NOT NULL,
                    saved_at REAL NOT NULL,
                    session_key TEXT NOT NULL,
                    owner_key TEXT NOT NULL DEFAULT 'offline',
                    driver_name TEXT NOT NULL DEFAULT '',
                    pending_upload INTEGER NOT NULL DEFAULT 0,
                    upload_after REAL,
                    track_length_m REAL NOT NULL DEFAULT 0
                )"""
            )
            columns = {
                str(row["name"])
                for row in db.execute("PRAGMA table_info(personal_bests)")
            }
            expected_columns = {
                "scope": "TEXT NOT NULL DEFAULT 'category'",
                "track": "TEXT NOT NULL DEFAULT ''",
                "track_key": "TEXT NOT NULL DEFAULT ''",
                "category": "TEXT NOT NULL DEFAULT ''",
                "category_key": "TEXT NOT NULL DEFAULT ''",
                "car_model": "TEXT NOT NULL DEFAULT ''",
                "car_filename": "TEXT NOT NULL DEFAULT ''",
                "car_key": "TEXT NOT NULL DEFAULT ''",
                "car_number": "TEXT NOT NULL DEFAULT ''",
                "slot_id": "INTEGER NOT NULL DEFAULT -1",
                "lap_seconds": "REAL NOT NULL DEFAULT 0",
                "sector1": "REAL NOT NULL DEFAULT 0",
                "sector2": "REAL NOT NULL DEFAULT 0",
                "sector3": "REAL NOT NULL DEFAULT 0",
                "trace_gzip": "BLOB NOT NULL DEFAULT X''",
                "saved_at": "REAL NOT NULL DEFAULT 0",
                "session_key": "TEXT NOT NULL DEFAULT ''",
                "owner_key": "TEXT NOT NULL DEFAULT 'offline'",
                "driver_name": "TEXT NOT NULL DEFAULT ''",
                "pending_upload": "INTEGER NOT NULL DEFAULT 0",
                "upload_after": "REAL",
                "track_length_m": "REAL NOT NULL DEFAULT 0",
            }
            for column, definition in expected_columns.items():
                if column not in columns:
                    db.execute(
                        f"ALTER TABLE personal_bests ADD COLUMN {column} {definition}"
                    )
            db.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS pb_scope_key ON personal_bests "
                "(owner_key, scope, track_key, category_key, car_key)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS archive_migrations (migration_key TEXT PRIMARY KEY)"
            )
            # Relatorio pos-corrida (2026-12-22): historico de
            # sessoes e de cada volta, separado das melhores voltas
            # de referencia do Delta.
            db.execute(
                """CREATE TABLE IF NOT EXISTS race_sessions (
                    session_key TEXT PRIMARY KEY,
                    owner_key TEXT NOT NULL DEFAULT 'offline',
                    track TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL DEFAULT '',
                    car_model TEXT NOT NULL DEFAULT '',
                    driver_name TEXT NOT NULL DEFAULT '',
                    session_number INTEGER NOT NULL DEFAULT 0,
                    started_at REAL NOT NULL DEFAULT 0,
                    ended_at REAL NOT NULL DEFAULT 0,
                    finished INTEGER NOT NULL DEFAULT 0
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS race_laps (
                    session_key TEXT NOT NULL,
                    lap_number INTEGER NOT NULL,
                    lap_seconds REAL NOT NULL DEFAULT 0,
                    sector1 REAL NOT NULL DEFAULT 0,
                    sector2 REAL NOT NULL DEFAULT 0,
                    sector3 REAL NOT NULL DEFAULT 0,
                    pit INTEGER NOT NULL DEFAULT 0,
                    invalid INTEGER NOT NULL DEFAULT 0,
                    position INTEGER NOT NULL DEFAULT 0,
                    position_in_class INTEGER NOT NULL DEFAULT 0,
                    fuel_fraction REAL,
                    virtual_energy_fraction REAL,
                    penalties INTEGER NOT NULL DEFAULT 0,
                    saved_at REAL NOT NULL DEFAULT 0,
                    PRIMARY KEY (session_key, lap_number)
                )"""
            )

    def save_if_better(self, record: LapRecord) -> list[LapRecord]:
        """Update category PB and this exact model's PB independently.

        A new lap can improve only the model record, only the category record,
        or both. Records for other models are never overwritten.
        """
        scopes = ["category"]
        if record.car_model or record.car_filename:
            scopes.append("model")
        saved: list[LapRecord] = []
        for scope in scopes:
            candidate = LapRecord(
                record_id=str(uuid.uuid4()),
                scope=scope,
                track=record.track,
                category=record.category,
                car_model=record.car_model,
                car_filename=record.car_filename,
                car_number=record.car_number,
                slot_id=record.slot_id,
                lap_seconds=record.lap_seconds,
                sector1=record.sector1,
                sector2=record.sector2,
                sector3=record.sector3,
                trace=record.trace,
                saved_at=time.time(),
                session_key=record.session_key,
                pending_upload=record.pending_upload,
                upload_after=record.upload_after,
                owner_key=record.owner_key,
                driver_name=record.driver_name,
                track_length_m=record.track_length_m,
            )
            if self._save_scope_if_better(candidate):
                saved.append(candidate)
        return saved

    def _save_scope_if_better(self, record: LapRecord) -> bool:
        """Replace one scope key only when the incoming lap is strictly faster."""
        track_key, category_key = _track_key(record.track), _category_key(record.category)
        car_key = (
            _car_key(record.car_filename, record.car_model)
            if record.scope == "model" else ""
        )
        compressed = gzip.compress(
            json.dumps(record.trace, separators=(",", ":")).encode("utf-8"),
            compresslevel=6,
        )
        with self._connection() as db:
            current = db.execute(
                "SELECT lap_seconds FROM personal_bests WHERE owner_key=? AND scope=? AND track_key=? "
                "AND category_key=? AND car_key=?",
                (record.owner_key, record.scope, track_key, category_key, car_key),
            ).fetchone()
            if current is not None and float(current["lap_seconds"]) <= record.lap_seconds:
                return False
            db.execute(
                """INSERT INTO personal_bests (
                    record_id, scope, track, track_key, category, category_key,
                    car_model, car_filename, car_key, car_number, slot_id,
                    lap_seconds, sector1, sector2, sector3, trace_gzip,
                    saved_at, session_key, owner_key, driver_name, pending_upload, upload_after, track_length_m
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(owner_key, scope, track_key, category_key, car_key) DO UPDATE SET
                    record_id=excluded.record_id, track=excluded.track,
                    category=excluded.category, car_model=excluded.car_model,
                    car_filename=excluded.car_filename, car_number=excluded.car_number,
                    slot_id=excluded.slot_id, lap_seconds=excluded.lap_seconds,
                    sector1=excluded.sector1, sector2=excluded.sector2,
                    sector3=excluded.sector3, trace_gzip=excluded.trace_gzip,
                    saved_at=excluded.saved_at, session_key=excluded.session_key,
                    driver_name=excluded.driver_name,
                    pending_upload=excluded.pending_upload,
                    upload_after=excluded.upload_after,
                    track_length_m=excluded.track_length_m""",
                (
                    record.record_id, record.scope, record.track, track_key,
                    record.category, category_key, record.car_model,
                    record.car_filename, car_key, record.car_number,
                    record.slot_id, record.lap_seconds, record.sector1,
                    record.sector2, record.sector3, compressed, record.saved_at,
                    record.session_key, record.owner_key, record.driver_name,
                    1 if record.pending_upload else 0, record.upload_after,
                    float(record.track_length_m or 0.0),
                ),
            )
        return True

    def _from_row(self, row: sqlite3.Row, *, include_trace: bool = True) -> LapRecord:
        # Listagem nao usa o traco: nao descompactar/parsear todos.
        trace = (
            json.loads(gzip.decompress(row["trace_gzip"]).decode("utf-8"))
            if include_trace and row["trace_gzip"]
            else []
        )
        return LapRecord(
            record_id=str(row["record_id"]), scope=str(row["scope"]),
            track=str(row["track"]), category=str(row["category"]),
            car_model=str(row["car_model"]), car_filename=str(row["car_filename"]),
            car_number=str(row["car_number"]), slot_id=int(row["slot_id"]),
            lap_seconds=float(row["lap_seconds"]), sector1=float(row["sector1"]),
            sector2=float(row["sector2"]), sector3=float(row["sector3"]),
            trace=trace, saved_at=float(row["saved_at"]),
            session_key=str(row["session_key"]),
            pending_upload=bool(row["pending_upload"]),
            upload_after=float(row["upload_after"]) if row["upload_after"] is not None else None,
            owner_key=str(row["owner_key"]), driver_name=str(row["driver_name"]),
            track_length_m=float(row["track_length_m"] or 0.0) if "track_length_m" in row.keys() else 0.0,
        )

    def best(self, track: str, category: str, car_model: str = "", car_filename: str = "", scope: str = "category", owner_key: str | None = None, track_length_m: float = 0.0) -> LapRecord | None:
        owner = owner_key or local_owner_key()
        try:
            wanted_length = float(track_length_m or 0.0)
        except (TypeError, ValueError):
            wanted_length = 0.0

        def usable(record: LapRecord) -> bool:
            # Mesma pista com outro layout/comprimento nao e a mesma
            # referencia: se os dois comprimentos sao conhecidos e
            # diferem mais de 1%, nao usa (registro antigo sem
            # comprimento vale).
            if (
                wanted_length > 0.0
                and record.track_length_m > 0.0
                and abs(record.track_length_m - wanted_length) / wanted_length > 0.01
            ):
                return False
            # Setores que nao somam o tempo da volta denunciam registro
            # montado com dados de voltas diferentes (ex.: tempo oficial
            # de uma volta, setores/traco de outra). Nao usa como
            # referencia, mas tambem nao apaga o arquivo dela.
            sectors = (record.sector1, record.sector2, record.sector3)
            if all(value > 0.0 for value in sectors) and abs(
                sum(sectors) - record.lap_seconds
            ) > max(0.6, 0.015 * record.lap_seconds):
                return False
            # Traco que nao reconstrói para o tempo oficial (contaminado,
            # de outra pista/layout, escala impossivel) nao vira delta
            # errado: sem referencia ate uma volta valida substituir.
            return reconstruct_trace(record.trace, record.lap_seconds) is not None

        # Chaves canonicas primeiro; grafias antigas como reserva para
        # registros salvos antes da canonizacao.
        track_keys = dict.fromkeys((_track_key(track), _key(track)))
        category_keys = dict.fromkeys((_category_key(category), _key(category)))
        if scope == "model":
            car_keys = dict.fromkeys((
                _car_key(car_filename, car_model),
                _canonical_key(car_model),
                _key(car_filename),
                _key(car_model),
                "",
            ))
        else:
            car_keys = ("",)
        with self._connection() as db:
            for track_key in track_keys:
                for category_key in category_keys:
                    for car_key in car_keys:
                        if scope == "model" and not car_key:
                            continue
                        row = db.execute(
                            "SELECT * FROM personal_bests WHERE owner_key=? AND scope=? AND track_key=? AND category_key=? AND car_key=?",
                            (owner, scope, track_key, category_key, car_key),
                        ).fetchone()
                        if row is not None:
                            record = self._from_row(row)
                            if usable(record):
                                return record
            if scope != "model":
                return None
            # Separacao por modelo: a fonte pode ter gravado pelo nome
            # do arquivo e agora ler pelo modelo (ou o contrario, com
            # grafia diferente). Casa pelo arquivo OU pelo modelo
            # canonicos entre os registros do modelo nesta pista e
            # categoria — nunca outro carro — e usa o mais rapido
            # utilizavel.
            wanted_file = _canonical_key(car_filename)
            wanted_model = _canonical_key(car_model)
            if not wanted_file and not wanted_model:
                return None
            rows = db.execute(
                "SELECT * FROM personal_bests WHERE owner_key=? AND scope='model' "
                "AND track_key IN (?, ?) AND category_key IN (?, ?) "
                "ORDER BY lap_seconds",
                (
                    owner,
                    _track_key(track), _key(track),
                    _category_key(category), _key(category),
                ),
            ).fetchall()
        for row in rows:
            record = self._from_row(row)
            if (
                (wanted_file and _canonical_key(record.car_filename) == wanted_file)
                or (wanted_model and _canonical_key(record.car_model) == wanted_model)
            ) and usable(record):
                return record
        return None

    def all_personal_bests(self, owner_key: str | None = None, *, include_trace: bool = True) -> list[LapRecord]:
        with self._connection() as db:
            columns = "*" if include_trace else (
                "record_id, scope, track, track_key, category, category_key,"
                " car_model, car_filename, car_key, car_number, slot_id,"
                " lap_seconds, sector1, sector2, sector3, NULL AS trace_gzip,"
                " saved_at, session_key, owner_key, driver_name,"
                " pending_upload, upload_after, track_length_m"
            )
            rows = db.execute(
                f"""SELECT {columns} FROM personal_bests WHERE owner_key=?
                   ORDER BY track_key, category_key,
                   CASE WHEN scope='category' THEN 0 ELSE 1 END,
                   CASE WHEN scope='model' THEN lap_seconds ELSE 0 END,
                   car_model COLLATE NOCASE""",
                (owner_key or local_owner_key(),),
            ).fetchall()
        return [
            self._from_row(row, include_trace=include_trace) for row in rows
        ]

    def delete_personal_best(self, record_id: str, owner_key: str | None = None) -> bool:
        """Delete the selected PB and its matching category/model copy, if any."""
        normalized_id = _clean(record_id)
        normalized_owner = owner_key or local_owner_key()
        if not normalized_id:
            return False
        with self._connection() as db:
            selected_row = db.execute(
                "SELECT * FROM personal_bests WHERE record_id=? AND owner_key=?",
                (normalized_id, normalized_owner),
            ).fetchone()
            if selected_row is None:
                return False

            selected = self._from_row(selected_row)
            candidates = db.execute(
                """SELECT * FROM personal_bests
                   WHERE owner_key=? AND track_key=? AND category_key=?
                   AND session_key=? AND car_model=? AND car_filename=?
                   AND ABS(lap_seconds - ?) <= 0.000001""",
                (
                    normalized_owner,
                    selected_row["track_key"],
                    selected_row["category_key"],
                    selected.session_key,
                    selected.car_model,
                    selected.car_filename,
                    selected.lap_seconds,
                ),
            ).fetchall()
            matching_ids = [
                str(row["record_id"])
                for row in candidates
                if self._from_row(row).trace == selected.trace
            ]
            if normalized_id not in matching_ids:
                matching_ids.append(normalized_id)

            placeholders = ",".join("?" for _ in matching_ids)
            cursor = db.execute(
                f"DELETE FROM personal_bests WHERE owner_key=? AND record_id IN ({placeholders})",
                (normalized_owner, *matching_ids),
            )
        return cursor.rowcount > 0

    # -- Relatorio pos-corrida -------------------------------------
    def start_race_session(self, session: RaceSession, owner_key: str) -> None:
        with self._connection() as db:
            db.execute(
                """INSERT OR IGNORE INTO race_sessions
                   (session_key, owner_key, track, category, car_model,
                    driver_name, session_number, started_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    session.session_key, owner_key, session.track,
                    session.category, session.car_model,
                    session.driver_name, session.session_number,
                    session.started_at or time.time(),
                ),
            )

    def record_race_lap(self, session_key: str, lap: RaceLap) -> None:
        if not session_key or lap.lap_number <= 0:
            return
        with self._connection() as db:
            db.execute(
                """INSERT OR REPLACE INTO race_laps
                   (session_key, lap_number, lap_seconds, sector1,
                    sector2, sector3, pit, invalid, position,
                    position_in_class, fuel_fraction,
                    virtual_energy_fraction, penalties, saved_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    session_key, lap.lap_number, lap.lap_seconds,
                    lap.sector1, lap.sector2, lap.sector3,
                    1 if lap.pit else 0, 1 if lap.invalid else 0,
                    lap.position, lap.position_in_class,
                    lap.fuel_fraction, lap.virtual_energy_fraction,
                    lap.penalties, lap.saved_at or time.time(),
                ),
            )

    def finish_race_session(
        self, session_key: str, *, keep_sessions: int = 50
    ) -> None:
        if not session_key:
            return
        with self._connection() as db:
            db.execute(
                """UPDATE race_sessions
                   SET ended_at=?, finished=1 WHERE session_key=?""",
                (time.time(), session_key),
            )
            # Sessao sem nenhuma volta nao vira relatorio.
            db.execute(
                """DELETE FROM race_sessions WHERE session_key=?
                   AND session_key NOT IN (SELECT session_key FROM race_laps)""",
                (session_key,),
            )
            keep = max(1, min(500, int(keep_sessions or 50)))
            rows = db.execute(
                """SELECT session_key FROM race_sessions
                   ORDER BY started_at DESC LIMIT -1 OFFSET ?""",
                (keep,),
            ).fetchall()
            for row in rows:
                db.execute(
                    "DELETE FROM race_laps WHERE session_key=?",
                    (row["session_key"],),
                )
                db.execute(
                    "DELETE FROM race_sessions WHERE session_key=?",
                    (row["session_key"],),
                )

    def race_sessions(
        self, owner_key: str | None = None, *, limit: int = 100
    ) -> list[RaceSession]:
        with self._connection() as db:
            rows = db.execute(
                """SELECT s.*, COUNT(l.lap_number) AS lap_count
                   FROM race_sessions s
                   LEFT JOIN race_laps l ON l.session_key=s.session_key
                   WHERE s.owner_key=?
                   GROUP BY s.session_key
                   ORDER BY s.started_at DESC LIMIT ?""",
                (owner_key or local_owner_key(), max(1, int(limit))),
            ).fetchall()
        return [
            RaceSession(
                session_key=str(row["session_key"]),
                track=str(row["track"] or ""),
                category=str(row["category"] or ""),
                car_model=str(row["car_model"] or ""),
                driver_name=str(row["driver_name"] or ""),
                session_number=int(row["session_number"] or 0),
                started_at=float(row["started_at"] or 0.0),
                ended_at=float(row["ended_at"] or 0.0),
                finished=bool(row["finished"]),
                lap_count=int(row["lap_count"] or 0),
            )
            for row in rows
        ]

    def race_laps(self, session_key: str) -> list[RaceLap]:
        with self._connection() as db:
            rows = db.execute(
                """SELECT * FROM race_laps WHERE session_key=?
                   ORDER BY lap_number""",
                (session_key,),
            ).fetchall()
        return [
            RaceLap(
                lap_number=int(row["lap_number"]),
                lap_seconds=float(row["lap_seconds"] or 0.0),
                sector1=float(row["sector1"] or 0.0),
                sector2=float(row["sector2"] or 0.0),
                sector3=float(row["sector3"] or 0.0),
                pit=bool(row["pit"]),
                invalid=bool(row["invalid"]),
                position=int(row["position"] or 0),
                position_in_class=int(row["position_in_class"] or 0),
                fuel_fraction=row["fuel_fraction"],
                virtual_energy_fraction=row["virtual_energy_fraction"],
                penalties=int(row["penalties"] or 0),
                saved_at=float(row["saved_at"] or 0.0),
            )
            for row in rows
        ]

    def delete_race_session(self, session_key: str) -> bool:
        with self._connection() as db:
            db.execute(
                "DELETE FROM race_laps WHERE session_key=?", (session_key,)
            )
            cursor = db.execute(
                "DELETE FROM race_sessions WHERE session_key=?",
                (session_key,),
            )
        return cursor.rowcount > 0

    def copy_profiles_to_local(self) -> int:
        """Copy existing profile records into the local-only profile without deleting originals."""
        with self._connection() as db:
            migrated = db.execute(
                "SELECT 1 FROM archive_migrations WHERE migration_key='local_only_profile_v1'"
            ).fetchone()
            if migrated:
                return 0
            rows = db.execute(
                "SELECT * FROM personal_bests WHERE owner_key!='offline' ORDER BY lap_seconds"
            ).fetchall()
        copied = 0
        for source in (self._from_row(row) for row in rows):
            local = LapRecord(
                record_id=str(uuid.uuid4()), scope=source.scope,
                track=source.track, category=source.category,
                car_model=source.car_model, car_filename=source.car_filename,
                car_number=source.car_number, slot_id=source.slot_id,
                lap_seconds=source.lap_seconds, sector1=source.sector1,
                sector2=source.sector2, sector3=source.sector3,
                trace=source.trace, saved_at=source.saved_at,
                session_key=source.session_key, pending_upload=False,
                owner_key="offline", driver_name=source.driver_name,
                track_length_m=source.track_length_m,
            )
            copied += int(self._save_scope_if_better(local))
        with self._connection() as db:
            db.execute("UPDATE personal_bests SET pending_upload=0, upload_after=NULL")
            db.execute(
                "INSERT OR IGNORE INTO archive_migrations (migration_key) VALUES ('local_only_profile_v1')"
            )
        return copied

    def import_offline_records(self, owner_key: str) -> int:
        """Copy offline PBs into a chosen Discord profile after explicit consent."""
        target_owner = _clean(owner_key)
        if not target_owner or target_owner == "offline":
            return 0
        with self._connection() as db:
            rows = db.execute(
                "SELECT * FROM personal_bests WHERE owner_key='offline' ORDER BY saved_at"
            ).fetchall()
        imported = 0
        session_keys: set[str] = set()
        for row in rows:
            source = self._from_row(row)
            candidate = LapRecord(
                record_id=str(uuid.uuid4()), scope=source.scope,
                track=source.track, category=source.category,
                car_model=source.car_model, car_filename=source.car_filename,
                car_number=source.car_number, slot_id=source.slot_id,
                lap_seconds=source.lap_seconds, sector1=source.sector1,
                sector2=source.sector2, sector3=source.sector3,
                trace=source.trace, saved_at=time.time(),
                session_key=f"import|{uuid.uuid4().hex}",
                pending_upload=True, owner_key=target_owner,
                driver_name=source.driver_name,
                track_length_m=source.track_length_m,
            )
            if self._save_scope_if_better(candidate):
                imported += 1
                session_keys.add(candidate.session_key)
        due_at = time.time() + 60.0
        for session_key in session_keys:
            self.mark_session_finished(session_key, due_at)
        return imported

    def mark_session_finished(self, session_key: str, due_at: float) -> None:
        if not session_key:
            return
        with self._connection() as db:
            db.execute(
                "UPDATE personal_bests SET upload_after=? WHERE pending_upload=1 AND session_key=?",
                (float(due_at), session_key),
            )

    def pending_uploads(self, now: float | None = None, limit: int = 20) -> list[LapRecord]:
        checked_at = time.time() if now is None else float(now)
        with self._connection() as db:
            rows = db.execute(
                "SELECT * FROM personal_bests WHERE pending_upload=1 AND upload_after IS NOT NULL "
                "AND upload_after<=? AND owner_key=? ORDER BY saved_at LIMIT ?",
                (checked_at, local_owner_key(), max(1, min(100, int(limit)))),
            ).fetchall()
        return [self._from_row(row) for row in rows]

    def mark_uploaded(self, record_id: str) -> None:
        with self._connection() as db:
            db.execute(
                "UPDATE personal_bests SET pending_upload=0, upload_after=NULL WHERE record_id=?",
                (str(record_id),),
            )

    def discard_pending(self, owner_key: str) -> None:
        with self._connection() as db:
            db.execute(
                "UPDATE personal_bests SET pending_upload=0, upload_after=NULL WHERE owner_key=?",
                (str(owner_key),),
            )

    def retry_later(self, record_id: str, delay_s: float = 60.0) -> None:
        with self._connection() as db:
            db.execute(
                "UPDATE personal_bests SET upload_after=? WHERE record_id=? AND pending_upload=1",
                (time.time() + max(30.0, delay_s), str(record_id)),
            )


class LapRecorder:
    """Builds a full-lap pedal trace and stores only validated PBs."""

    def __init__(self, store: LapArchiveStore) -> None:
        self.store = store
        self._session_key = ""
        self._session_identity_key = ""
        self._track = ""
        self._session = 0
        self._driver_slot = -1
        self._lap_marker: int | None = None
        self._samples: list[tuple[float, float, float, float, float]] = []
        self._last_sample_at = 0.0
        self._last_recorded_distance_m: float | None = None
        self._last_scoring_laps: int | None = None
        self._pending_samples: list[tuple[float, float, float, float, float]] | None = None
        self._pending_since = 0.0
        self._pending_scoring_laps: int | None = None
        # Counter value for which the sample buffer was already reset. LMU's
        # scoring and telemetry lap counters can arrive on different frames.
        self._last_reset_scoring_laps: int | None = None
        self._active = False
        self._last_finished_key = ""
        self._last_trace_time = 0.0
        self._driver_name = ""
        self._owner_key = local_owner_key()
        self._lap_contaminated = False
        self._pending_contaminated = False
        self._last_session: Any | None = None
        self._last_driver: Any | None = None
        self.report_settings = normalize_report_settings(None)

    def set_owner_key(self, owner_key: str) -> None:
        normalized = _clean(owner_key) or "offline"
        if normalized == self._owner_key:
            return
        # Never assign samples captured under a previous local/Discord profile
        # to the account that becomes active halfway through a lap.
        self.finish_session()
        self._owner_key = normalized
        self._lap_marker = None
        self._samples.clear()
        self._last_recorded_distance_m = None
        self._last_scoring_laps = None
        self._pending_samples = None
        self._pending_since = 0.0
        self._pending_scoring_laps = None
        self._last_reset_scoring_laps = None

    @staticmethod
    def _player_driver(session: Any) -> Any | None:
        return next(
            (driver for driver in (getattr(session, "drivers", []) or []) if bool(getattr(driver, "is_player", False))),
            None,
        )

    @staticmethod
    def _session_identity(session: Any) -> str:
        track = _clean(getattr(session, "track_name", ""))
        number = int(getattr(session, "session", 0) or 0)
        start = float(getattr(session, "start_event_time_s", 0.0) or 0.0)
        return f"{_key(track)}|{number}|{start:.3f}"

    def observe(self, session: Any) -> list[LapRecord]:
        saved: list[LapRecord] = []
        # The archive is local-only: a live LMU session is sufficient; it does
        # not need a multiplayer server name or an online account.
        driver = self._player_driver(session) if bool(getattr(session, "connected", False)) else None
        player = getattr(session, "player", None)
        valid_stream = bool(
            driver is not None and player is not None
            and not bool(getattr(session, "telemetry_paused", False))
            and not bool(getattr(session, "is_replay_active", False))
            and bool(getattr(session, "player_has_vehicle", True))
            and bool(getattr(session, "in_realtime", True))
            and not bool(getattr(session, "race_finished", False))
        )
        incoming_key = self._session_identity(session) if valid_stream else ""
        if self._session_key and incoming_key and incoming_key != self._session_identity_key:
            self.finish_session()
        elif self._session_key and not incoming_key:
            self.finish_session()

        if not valid_stream or driver is None or player is None:
            return saved
        self._last_session = session
        self._last_driver = driver

        if not self._session_key:
            self._session_key = f"{incoming_key}|{uuid.uuid4().hex}"
            self._session_identity_key = incoming_key
            self._track = _clean(getattr(session, "track_name", ""))
            self._session = int(getattr(session, "session", 0) or 0)
            self._driver_slot = int(getattr(driver, "slot_id", -1))
            if self._report_recording_enabled():
                self.store.start_race_session(
                    RaceSession(
                        session_key=self._session_key,
                        track=self._track,
                        category=_clean(getattr(driver, "vehicle_class", "")),
                        car_model=_clean(
                            getattr(driver, "vehicle_model", "")
                            or getattr(driver, "vehicle_name", "")
                        ),
                        driver_name=_clean(
                            getattr(driver, "driver_name", "")
                        ),
                        session_number=self._session,
                        started_at=time.time(),
                    ),
                    self._owner_key,
                )
        self._driver_name = _clean(getattr(driver, "driver_name", ""))
        if self._driver_slot != int(getattr(driver, "slot_id", -1)):
            self._samples.clear()
            self._last_recorded_distance_m = None
            self._lap_marker = None
            self._last_scoring_laps = None
            self._pending_samples = None
            self._pending_since = 0.0
            self._pending_scoring_laps = None
            self._last_reset_scoring_laps = None
        self._driver_slot = int(getattr(driver, "slot_id", -1))

        live = getattr(driver, "live_scoring", None)
        live = live if isinstance(live, dict) else {}
        scoring_laps = int(
            live.get("laps", getattr(driver, "laps", getattr(player, "lap", 0))) or 0
        )
        telemetry_laps = int(
            live.get("lap_number", getattr(driver, "lap_number", scoring_laps)) or 0
        )
        lap_marker = max(scoring_laps, telemetry_laps)
        now = time.monotonic()
        previous_scoring_laps = self._last_scoring_laps
        if previous_scoring_laps is None:
            previous_scoring_laps = scoring_laps
        scoring_advanced = scoring_laps > previous_scoring_laps
        marker_advanced = (
            self._lap_marker is not None and lap_marker > self._lap_marker
        )

        if self._lap_marker is None:
            self._lap_marker = lap_marker
        elif lap_marker < self._lap_marker or scoring_laps < previous_scoring_laps:
            # A session/counter reset is not a completed lap. Discard stale
            # samples and pending timing rather than attaching them to a new lap.
            self._samples.clear()
            self._last_recorded_distance_m = None
            self._pending_samples = None
            self._pending_since = 0.0
            self._pending_scoring_laps = None
            self._last_reset_scoring_laps = None
            self._lap_marker = lap_marker
        elif marker_advanced:
            self._lap_marker = lap_marker
            # mLapNumber can change before mTotalLaps. Capture the trace now,
            # then wait for the official scoring counter/time to catch up.
            # If scoring already reset this same lap, this is only the delayed
            # telemetry counter catching up and must not create another lap.
            if self._last_reset_scoring_laps != scoring_laps:
                if self._pending_samples is None:
                    self._pending_samples = list(self._samples)
                    self._pending_since = now
                    self._pending_scoring_laps = previous_scoring_laps
                    self._pending_contaminated = self._lap_contaminated
                    self._lap_contaminated = False
                self._samples.clear()
                self._last_recorded_distance_m = None
                self._last_reset_scoring_laps = scoring_laps
        elif scoring_advanced:
            # mTotalLaps may update first while mLapNumber is still one lap
            # ahead/behind. It is also a valid line-crossing signal: capture
            # the completed trace here so we do not wait for the other counter.
            if self._pending_samples is None:
                self._pending_samples = list(self._samples)
                self._pending_since = now
                self._pending_scoring_laps = previous_scoring_laps
                self._pending_contaminated = self._lap_contaminated
                self._lap_contaminated = False
                self._samples.clear()
                self._last_recorded_distance_m = None
            self._last_reset_scoring_laps = scoring_laps

        if (
            self._pending_samples is not None
            and self._pending_scoring_laps is not None
            and scoring_laps > self._pending_scoring_laps
            and now - self._pending_since >= 1.0
        ):
            self._record_race_lap(session, driver)
            record = None
            if not self._pending_contaminated:
                record = self._complete_lap(
                    session, driver, samples=self._pending_samples
                )
            self._pending_contaminated = False
            if record is not None:
                saved.extend(self.store.save_if_better(record))
            self._pending_samples = None
            self._pending_since = 0.0
            self._pending_scoring_laps = None
        if (
            bool(getattr(driver, "in_pits", False))
            or bool(getattr(driver, "pitting", False))
            or bool(getattr(driver, "in_garage", False))
        ):
            # Volta com pit/garagem (saida, entrada ou parada) nunca vira
            # referencia: o traco dela nao representa a volta limpa.
            self._lap_contaminated = True
        if now - self._last_sample_at >= 0.035:
            self._last_sample_at = now
            if bool(getattr(player, "current_lap_invalidated", False)):
                self._samples.clear()
                self._last_recorded_distance_m = None
            else:
                length = float(getattr(session, "track_length_m", 0.0) or 0.0)
                distance = float(live.get("lap_distance_m", getattr(driver, "lap_distance_m", 0.0)) or 0.0)
                elapsed = current_lap_elapsed_s(driver, session)
                if (
                    length > 0.0 and -1.0 <= distance <= length * 1.05 and elapsed >= 0.0
                    and (
                        self._last_recorded_distance_m is None
                        or distance - self._last_recorded_distance_m >= DELTA_SAMPLE_DISTANCE_M
                    )
                ):
                    self._samples.append((
                        max(0.0, min(1.0, distance / length)), elapsed,
                        max(0.0, min(1.0, float(getattr(player, "throttle", 0.0) or 0.0))),
                        max(0.0, min(1.0, float(getattr(player, "brake", 0.0) or 0.0))),
                        max(0.0, float(getattr(player, "speed_kmh", 0.0) or 0.0)),
                    ))
                    self._last_recorded_distance_m = distance

        self._last_scoring_laps = scoring_laps
        if bool(getattr(session, "race_finished", False)):
            self.finish_session()
        return saved

    def _report_recording_enabled(self) -> bool:
        settings = normalize_report_settings(self.report_settings)
        if settings["record_all_sessions"]:
            return True
        return session_kind(self._session) == "race"

    def _record_race_lap(self, session: Any, driver: Any) -> None:
        """Grava a volta que acabou de fechar para o relatorio.

        Vale tambem volta de pit/invalida: o relatorio mostra e a
        configuracao da aba decide se entra na media. A referencia
        do Delta continua so com volta limpa valida.
        """
        if not self._session_key or not self._report_recording_enabled():
            return
        if self._pending_scoring_laps is None:
            return
        lap_seconds = float(getattr(driver, "last_lap_s", 0.0) or 0.0)
        if not (0.0 < lap_seconds < 3600.0) or not math.isfinite(lap_seconds):
            return
        def _fraction(value: Any) -> float | None:
            try:
                number = float(value)
            except (TypeError, ValueError):
                return None
            return number if math.isfinite(number) else None
        self.store.record_race_lap(
            self._session_key,
            RaceLap(
                lap_number=int(self._pending_scoring_laps) + 1,
                lap_seconds=lap_seconds,
                sector1=float(getattr(driver, "last_sector1_s", 0.0) or 0.0),
                sector2=float(getattr(driver, "last_sector2_s", 0.0) or 0.0),
                sector3=float(getattr(driver, "last_sector3_s", 0.0) or 0.0),
                pit=bool(self._pending_contaminated),
                invalid=bool(getattr(driver, "last_lap_invalidated", False)),
                position=int(getattr(driver, "position", 0) or 0),
                position_in_class=int(
                    getattr(driver, "position_in_class", 0) or 0
                ),
                fuel_fraction=_fraction(getattr(driver, "fuel_fraction", None)),
                virtual_energy_fraction=_fraction(
                    getattr(driver, "virtual_energy_fraction", None)
                ),
                penalties=int(getattr(driver, "penalties", 0) or 0),
                saved_at=time.time(),
            ),
        )

    def _complete_lap(
        self,
        session: Any,
        driver: Any,
        *,
        samples: list[tuple[float, float, float, float, float]] | None = None,
    ) -> LapRecord | None:
        lap_seconds = float(getattr(driver, "last_lap_s", 0.0) or 0.0)
        if bool(getattr(driver, "last_lap_invalidated", False)) or not (1.0 < lap_seconds < 3600.0):
            return None
        length = float(getattr(session, "track_length_m", 0.0) or 0.0)
        lap_samples = self._samples if samples is None else samples
        trace = self._resample(lap_samples, length, lap_seconds=lap_seconds)
        if trace is None:
            return None
        sector1 = float(getattr(driver, "last_sector1_s", 0.0) or 0.0)
        sector2 = float(getattr(driver, "last_sector2_s", 0.0) or 0.0)
        sector3 = float(getattr(driver, "last_sector3_s", 0.0) or 0.0)
        # Sector timing may arrive a frame later than the official lap time.
        # Missing splits should not discard an otherwise valid complete lap;
        # zero values remain unavailable and are handled by the Delta sector UI.
        if any(
            not math.isfinite(value) or value < 0.0
            for value in (sector1, sector2, sector3)
        ):
            return None
        return LapRecord(
            record_id=str(uuid.uuid4()), scope="category",
            track=self._track, category=_clean(getattr(driver, "vehicle_class", "")),
            car_model=_clean(getattr(driver, "vehicle_model", "")),
            car_filename=_clean(getattr(driver, "vehicle_filename", "")),
            car_number=_clean(getattr(driver, "car_number", "")),
            slot_id=int(getattr(driver, "slot_id", -1)),
            lap_seconds=lap_seconds, sector1=sector1, sector2=sector2, sector3=sector3,
            trace=trace, saved_at=time.time(), session_key=self._session_key,
            owner_key=self._owner_key,
            driver_name=_clean(getattr(driver, "driver_name", "")),
            track_length_m=length,
        )

    @staticmethod
    def _resample(
        samples: list[tuple[float, float, float, float, float]],
        track_length: float,
        lap_seconds: float | None = None,
    ) -> list[dict[str, float]] | None:
        if track_length <= 0.0 or len(samples) < 30:
            return None
        ordered = sorted(samples, key=lambda sample: sample[0])
        unique: list[tuple[float, float, float, float, float]] = []
        for sample in ordered:
            if unique and sample[0] - unique[-1][0] < 0.0005:
                unique[-1] = sample
            else:
                unique.append(sample)
        if len(unique) < 30 or unique[0][0] > 0.035 or unique[-1][0] < 0.965:
            return None
        if max(b[0] - a[0] for a, b in zip(unique, unique[1:])) > 0.12:
            return None
        # Mesma reconstrucao da leitura (src/laps/trace.py): pontas
        # ancoradas em (0, 0) e (1, tempo oficial) SEM reescalar o
        # interior. A versao antiga repetia o tempo da primeira
        # amostra desde a distancia 0, multiplicava a volta inteira
        # por oficial/tempo_da_ultima_amostra e deixava a cauda plana
        # no tempo oficial; a leitura tentava desfazer isso subtraindo
        # a origem e reescalando de novo, e o resultado era referencia
        # rapida demais no comeco da volta (delta mostrando perda
        # mesmo andando igual ou mais rapido naquele setor) e lenta
        # demais no fim. Traco incompativel com o tempo oficial nao
        # vira referencia.
        reference = reconstruct_trace(
            [(sample[0], sample[1]) for sample in unique],
            lap_seconds,
            min_factor=0.95,
            max_factor=1.05,
        )
        if reference is None:
            return None
        output: list[dict[str, float]] = []
        cursor = 0
        ref_cursor = 0
        point_count = max(
            TRACE_POINTS,
            min(TRACE_MAX_POINTS, int(math.ceil(track_length / DELTA_SAMPLE_DISTANCE_M)) + 1),
        )
        for index in range(point_count):
            x = index / (point_count - 1)
            while cursor + 1 < len(unique) and unique[cursor + 1][0] < x:
                cursor += 1
            left = unique[cursor]
            right = unique[min(cursor + 1, len(unique) - 1)]
            span = right[0] - left[0]
            ratio = 0.0 if span <= 1e-9 else max(0.0, min(1.0, (x - left[0]) / span))
            pedals = [
                left[column] + (right[column] - left[column]) * ratio
                for column in range(2, 5)
            ]
            while (
                ref_cursor + 1 < len(reference)
                and reference[ref_cursor + 1][0] < x
            ):
                ref_cursor += 1
            ref_left = reference[ref_cursor]
            ref_right = reference[min(ref_cursor + 1, len(reference) - 1)]
            ref_span = ref_right[0] - ref_left[0]
            ref_ratio = (
                0.0 if ref_span <= 1e-9
                else max(0.0, min(1.0, (x - ref_left[0]) / ref_span))
            )
            elapsed_at_point = ref_left[1] + (ref_right[1] - ref_left[1]) * ref_ratio
            output.append({
                "distance": x, "elapsed_s": max(0.0, elapsed_at_point),
                "throttle": max(0.0, min(1.0, pedals[0])),
                "brake": max(0.0, min(1.0, pedals[1])),
                "speed_kmh": max(0.0, pedals[2]),
            })
        return output

    def discard_pending_lap(self) -> None:
        """Drop a just-finished lap waiting for official timing after PB deletion."""
        self._pending_samples = None
        self._pending_since = 0.0
        self._pending_scoring_laps = None

    def finish_session(self) -> None:
        # Volta cruzada esperando o tempo oficial nao pode ser perdida
        # se a corrida acaba, o jogo desconecta ou o programa fecha
        # antes do prazo de confirmacao.
        if (
            self._pending_samples is not None
            and self._last_session is not None
            and self._last_driver is not None
            and (
                self._pending_scoring_laps is None
                or (self._last_scoring_laps or 0) > self._pending_scoring_laps
                or bool(getattr(self._last_session, "race_finished", False))
            )
        ):
            self._record_race_lap(self._last_session, self._last_driver)
        if (
            self._pending_samples is not None
            and not self._pending_contaminated
            and self._last_session is not None
            and self._last_driver is not None
            and (
                self._pending_scoring_laps is None
                or (self._last_scoring_laps or 0) > self._pending_scoring_laps
                or bool(getattr(self._last_session, "race_finished", False))
            )
        ):
            record = self._complete_lap(
                self._last_session,
                self._last_driver,
                samples=self._pending_samples,
            )
            if record is not None:
                self.store.save_if_better(record)
        self._pending_contaminated = False
        if self._session_key:
            settings = normalize_report_settings(self.report_settings)
            self.store.finish_race_session(
                self._session_key,
                keep_sessions=settings["keep_sessions"],
            )
        if self._session_key and self._session_key != self._last_finished_key:
            self._last_finished_key = self._session_key
        self._session_key = ""
        self._session_identity_key = ""
        self._lap_marker = None
        self._samples.clear()
        self._last_recorded_distance_m = None
        self._last_scoring_laps = None
        self._pending_samples = None
        self._pending_since = 0.0
        self._pending_scoring_laps = None
        self._last_reset_scoring_laps = None
        self._active = False
