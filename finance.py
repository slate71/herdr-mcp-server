"""Grund's finance report: the line the CFO's morning run leaves in the events log.

Read-only. The finance agent on this machine ends each run with one row in the
``events`` table of the ``grund`` Postgres database; this reads the newest of
them through ``psql`` with a fixed query, so a morning brief can carry it.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass

from config import settings

MAX_RUNS = 7

# No value from a caller reaches this text but the row limit, an int clamped below.
_QUERY = """
select coalesce(json_agg(r), '[]') from (
  select to_char(ts at time zone 'America/Los_Angeles', 'YYYY-MM-DD HH24:MI') as at,
         (ts at time zone 'America/Los_Angeles')::date
           = (now() at time zone 'America/Los_Angeles')::date as today,
         ok, summary
  from events
  where source = 'finance-sync' and kind = 'run'
  order by ts desc
  limit {limit}
) r
"""


class FinanceError(RuntimeError):
    """The report could not be read; the message says why."""


@dataclass(frozen=True)
class Run:
    at: str  # Pacific time, "YYYY-MM-DD HH:MM"
    today: bool
    ok: bool
    summary: str

    def describe(self) -> str:
        state = "ok" if self.ok else "FAILED"
        return f"{self.at} Pacific, {state}: {self.summary}"


async def runs(limit: int = 1) -> list[Run]:
    """The newest finance-sync runs, newest first."""
    limit = max(1, min(int(limit), MAX_RUNS))
    try:
        proc = await asyncio.create_subprocess_exec(
            settings.psql_bin,
            "-d",
            settings.grund_db,
            "-XAtq",
            "-c",
            _QUERY.format(limit=limit),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, err = await asyncio.wait_for(proc.communicate(), timeout=15)
    except OSError as exc:  # TimeoutError is an OSError
        raise FinanceError(f"could not reach the grund database: {exc}") from exc
    if proc.returncode != 0:
        raise FinanceError(err.decode(errors="replace").strip() or "psql failed")
    return [
        Run(r["at"], bool(r["today"]), bool(r["ok"]), r["summary"] or "")
        for r in json.loads(out.decode())
    ]


def report(found: list[Run]) -> str:
    """What the caller reads: whether today's run exists, then each run."""
    if not found:
        return "STALE: the finance sync has never left a run."
    latest = found[0]
    if not latest.today:
        head = (
            f"STALE: the finance sync has not run today; the latest run is from "
            f"{latest.at} Pacific. Say so; do not present it as this morning's."
        )
    elif not latest.ok:
        head = "Today's finance sync FAILED; its line says what broke."
    else:
        head = "Today's finance sync ran."
    return "\n".join([head, *(f"- {r.describe()}" for r in found)])
