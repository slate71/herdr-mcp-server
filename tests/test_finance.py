import finance


def _run(at: str, *, today: bool, ok: bool = True) -> finance.Run:
    return finance.Run(at, today, ok, "Finance sync: 2 new from Wells Fargo.")


def test_todays_run_is_reported_as_todays() -> None:
    text = finance.report([_run("2026-12-19 03:31", today=True)])
    assert text.splitlines() == [
        "Today's finance sync ran.",
        "- 2026-12-19 03:31 Pacific, ok: Finance sync: 2 new from Wells Fargo.",
    ]


def test_an_earlier_days_run_reads_as_stale() -> None:
    text = finance.report([_run("2026-12-10 06:30", today=False)])
    assert text.startswith("STALE: the finance sync has not run today")
    assert "2026-12-10 06:30" in text


def test_a_failed_run_says_so() -> None:
    text = finance.report([_run("2026-12-19 03:31", today=True, ok=False)])
    assert text.startswith("Today's finance sync FAILED")
    assert "Pacific, FAILED:" in text


def test_no_run_at_all_is_stale() -> None:
    assert finance.report([]).startswith("STALE")


async def test_the_limit_is_clamped(monkeypatch) -> None:
    seen: list[str] = []

    class _Proc:
        returncode = 0

        async def communicate(self):
            return b"[]", b""

    async def spawn(*args, **kwargs):
        seen.append(args[-1])
        return _Proc()

    monkeypatch.setattr(finance.asyncio, "create_subprocess_exec", spawn)
    assert await finance.runs(500) == []
    assert f"limit {finance.MAX_RUNS}" in seen[0]
