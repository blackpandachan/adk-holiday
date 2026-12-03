"""Transactional image-credit ledger.

The source of truth for spend. ADK session state is never used as a wallet.

It uses SQLite (``BEGIN IMMEDIATE`` serializes writers). The same transitions would map
onto Postgres with row locks or conditional ``UPDATE ... WHERE`` statements if this were
ever hosted for many people; see docs/spike-report.md.

Transitions:
    reserve  -> reserved   (employee credit + event budget held atomically)
    dispatch -> dispatched (just before the provider call)
    complete -> completed  (artifact saved; reservation becomes spend)
    release  -> failed_no_charge (confirmed unbilled; credit returned)
    billed   -> failed_billable  (billed, no usable result; credit spent)
    uncertain-> uncertain  (unknown; reservation held for reconciliation)
"""
from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass

SCHEMA = """
CREATE TABLE IF NOT EXISTS event_budget(
  event_id TEXT PRIMARY KEY,
  cap_microusd INTEGER NOT NULL CHECK(cap_microusd >= 0),
  reserved_microusd INTEGER NOT NULL DEFAULT 0 CHECK(reserved_microusd >= 0),
  spent_microusd INTEGER NOT NULL DEFAULT 0 CHECK(spent_microusd >= 0),
  enabled INTEGER NOT NULL DEFAULT 1,
  CHECK(reserved_microusd + spent_microusd <= cap_microusd));
CREATE TABLE IF NOT EXISTS wallet(
  event_id TEXT NOT NULL REFERENCES event_budget(event_id),
  employee_id TEXT NOT NULL,
  image_limit INTEGER NOT NULL CHECK(image_limit >= 0),
  reserved_images INTEGER NOT NULL DEFAULT 0 CHECK(reserved_images >= 0),
  used_images INTEGER NOT NULL DEFAULT 0 CHECK(used_images >= 0),
  PRIMARY KEY(event_id, employee_id),
  CHECK(reserved_images + used_images <= image_limit));
CREATE TABLE IF NOT EXISTS image_operation(
  operation_key TEXT PRIMARY KEY,
  event_id TEXT NOT NULL,
  employee_id TEXT NOT NULL,
  creation_id TEXT NOT NULL,
  attempt INTEGER NOT NULL CHECK(attempt > 0),
  model TEXT NOT NULL,
  reserved_microusd INTEGER NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('reserved','dispatched','completed',
         'failed_no_charge','failed_billable','uncertain')),
  provider_request_id TEXT,
  artifact_filename TEXT,
  artifact_version INTEGER,
  error TEXT);
"""


class QuotaExceeded(Exception):
    """Employee has no credit left, or the event budget is exhausted/disabled."""


@dataclass(frozen=True)
class Operation:
    operation_key: str
    status: str
    artifact_filename: str | None
    artifact_version: int | None
    model: str


class Ledger:
    def __init__(self, path: str = ":memory:", event_id: str = "north-pole-2026"):
        self.event_id = event_id
        self._lock = threading.Lock()  # one connection; serialize use across threads
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.executescript(SCHEMA)

    # ------------------------------------------------------------ setup
    def configure_event(self, cap_usd: float, enabled: bool = True) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO event_budget(event_id, cap_microusd, enabled) VALUES(?,?,?) "
                "ON CONFLICT(event_id) DO UPDATE SET cap_microusd=excluded.cap_microusd, enabled=excluded.enabled",
                (self.event_id, int(round(cap_usd * 1_000_000)), int(enabled)),
            )

    def ensure_wallet(self, employee_id: str, image_limit: int) -> None:
        with self._lock:
            self._db.execute(
                "INSERT OR IGNORE INTO wallet(event_id, employee_id, image_limit) VALUES(?,?,?)",
                (self.event_id, employee_id, image_limit),
            )

    # ------------------------------------------------------------ transitions
    def reserve(self, *, operation_key: str, employee_id: str, creation_id: str,
                attempt: int, model: str, price_usd: float) -> Operation:
        """Idempotent: an existing key returns its current row and reserves nothing."""
        micro = int(round(price_usd * 1_000_000))
        with self._lock:
            db = self._db
            db.execute("BEGIN IMMEDIATE")
            try:
                existing = self._get(operation_key)
                if existing:
                    db.execute("COMMIT")
                    return existing
                cur = db.execute(
                    "UPDATE event_budget SET reserved_microusd = reserved_microusd + ? "
                    "WHERE event_id=? AND enabled=1 AND reserved_microusd + spent_microusd + ? <= cap_microusd",
                    (micro, self.event_id, micro),
                )
                if cur.rowcount != 1:
                    raise QuotaExceeded("event budget exhausted or disabled")
                cur = db.execute(
                    "UPDATE wallet SET reserved_images = reserved_images + 1 "
                    "WHERE event_id=? AND employee_id=? AND reserved_images + used_images < image_limit",
                    (self.event_id, employee_id),
                )
                if cur.rowcount != 1:
                    raise QuotaExceeded("no image credits left")
                db.execute(
                    "INSERT INTO image_operation(operation_key,event_id,employee_id,creation_id,attempt,model,"
                    "reserved_microusd,status) VALUES(?,?,?,?,?,?,?,'reserved')",
                    (operation_key, self.event_id, employee_id, creation_id, attempt, model, micro),
                )
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
            return self._get(operation_key)  # type: ignore[return-value]

    def mark_dispatched(self, operation_key: str) -> None:
        self._transition(operation_key, "reserved", "dispatched")

    def complete(self, operation_key: str, *, filename: str, version: int,
                 provider_request_id: str | None = None) -> None:
        self._settle(operation_key, "completed", spend=True,
                     extra=dict(artifact_filename=filename, artifact_version=version,
                                provider_request_id=provider_request_id))

    def release(self, operation_key: str, error: str) -> None:
        self._settle(operation_key, "failed_no_charge", spend=False, extra=dict(error=error))

    def billed_failure(self, operation_key: str, error: str) -> None:
        self._settle(operation_key, "failed_billable", spend=True, extra=dict(error=error))

    def mark_uncertain(self, operation_key: str, error: str) -> None:
        # Reservation stays held until an operator reconciles.
        self._transition(operation_key, "dispatched", "uncertain", error=error)

    # ------------------------------------------------------------ reads
    def wallet(self, employee_id: str) -> dict:
        row = self._db.execute(
            "SELECT image_limit, reserved_images, used_images FROM wallet WHERE event_id=? AND employee_id=?",
            (self.event_id, employee_id),
        ).fetchone()
        return dict(limit=row[0], reserved=row[1], used=row[2], remaining=row[0] - row[1] - row[2])

    def budget(self) -> dict:
        row = self._db.execute(
            "SELECT cap_microusd, reserved_microusd, spent_microusd FROM event_budget WHERE event_id=?",
            (self.event_id,),
        ).fetchone()
        return dict(cap=row[0] / 1e6, reserved=row[1] / 1e6, spent=row[2] / 1e6)

    def operations(self, creation_id: str) -> list[Operation]:
        rows = self._db.execute(
            "SELECT operation_key FROM image_operation WHERE creation_id=? ORDER BY attempt", (creation_id,)
        ).fetchall()
        return [self._get(r[0]) for r in rows]  # type: ignore[misc]

    # ------------------------------------------------------------ internals
    def _get(self, key: str) -> Operation | None:
        row = self._db.execute(
            "SELECT operation_key,status,artifact_filename,artifact_version,model FROM image_operation "
            "WHERE operation_key=?", (key,)
        ).fetchone()
        return Operation(*row) if row else None

    def _transition(self, key: str, frm: str, to: str, **extra) -> None:
        with self._lock:
            sets = ", ".join(f"{k}=?" for k in extra)
            cur = self._db.execute(
                f"UPDATE image_operation SET status=?{', ' + sets if sets else ''} "
                "WHERE operation_key=? AND status=?",
                (to, *extra.values(), key, frm),
            )
            if cur.rowcount != 1:
                raise RuntimeError(f"illegal transition {key}: expected {frm} -> {to}")

    def _settle(self, key: str, to: str, *, spend: bool, extra: dict) -> None:
        with self._lock:
            db = self._db
            db.execute("BEGIN IMMEDIATE")
            try:
                row = db.execute(
                    "SELECT employee_id, reserved_microusd, status FROM image_operation WHERE operation_key=?",
                    (key,),
                ).fetchone()
                if row is None or row[2] not in ("reserved", "dispatched", "uncertain"):
                    raise RuntimeError(f"cannot settle {key} from {row and row[2]}")
                emp, micro, _ = row
                sets = ", ".join(f"{k}=?" for k in extra)
                db.execute(f"UPDATE image_operation SET status=?, {sets} WHERE operation_key=?",
                           (to, *extra.values(), key))
                db.execute(
                    "UPDATE event_budget SET reserved_microusd = reserved_microusd - ?, "
                    "spent_microusd = spent_microusd + ? WHERE event_id=?",
                    (micro, micro if spend else 0, self.event_id),
                )
                db.execute(
                    "UPDATE wallet SET reserved_images = reserved_images - 1, used_images = used_images + ? "
                    "WHERE event_id=? AND employee_id=?",
                    (1 if spend else 0, self.event_id, emp),
                )
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
