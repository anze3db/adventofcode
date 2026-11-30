import datetime as dt
import uuid
from pathlib import Path

import pytest

import adventofcode
from adventofcode import cli
from adventofcode.__about__ import __version__
from adventofcode.cli import split_day_name
from adventofcode.utils import AOC_TZ, is_last_day, num_days, parse_day, unlock_time


def test_version():
    assert __version__


@pytest.mark.parametrize(
    ("day_name", "expected"),
    [
        ("01", ("01", "")),
        ("01-alt", ("01", "alt")),
        ("03-numpy", ("03", "numpy")),
        ("03_numpy", ("03", "numpy")),
        ("fast-03", ("03", "fast")),
        ("maybe-03-fast", ("03", "maybe-fast")),
        ("fast03", ("03", "fast")),
        ("maybe03fast", ("03", "maybe-fast")),
        ("maybe_03_fast", ("03", "maybe-fast")),
        ("numpy03", ("03", "numpy")),
    ],
)
def test_split_day_name(day_name: str, expected: tuple[str, str]):
    assert split_day_name(day_name) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("01", 1),
        ("12", 12),
        ("03-v2", 3),
        ("numpy03", 3),
        ("day7", 7),
        ("main", None),
    ],
)
def test_parse_day(name: str, expected: int | None):
    assert parse_day(name) == expected


@pytest.mark.parametrize(
    ("year", "days"),
    [(2015, 25), (2024, 25), (2025, 12), (2026, 12)],
)
def test_num_days(year: int, days: int):
    assert num_days(year) == days
    assert is_last_day(year, days)
    assert not is_last_day(year, days - 1)


def test_unlock_time_is_midnight_eastern():
    assert unlock_time(2026, 1) == dt.datetime(2026, 12, 1, 5, tzinfo=dt.UTC)
    assert unlock_time(2026, 1).tzinfo == AOC_TZ


# --- init ---------------------------------------------------------------------------------------------------------


def test_init_templates(tmp_path: Path):
    cli.init_templates(2026, tmp_path, num_days(2026))

    assert sorted(p.name for p in tmp_path.glob("*.py")) == [f"{d:02d}.py" for d in range(1, 13)]
    assert "Advent of Code 2026" in (tmp_path / "01.py").read_text()
    assert "AOC_YEAR=2026" in (tmp_path / ".env").read_text()
    # Created even when there was no .gitignore, so the session cookie and inputs never end up in git
    assert (tmp_path / ".gitignore").read_text() == ".cache*\n.env\n"


def test_init_templates_keeps_existing_files(tmp_path: Path):
    (tmp_path / "01.py").write_text("my solution")
    (tmp_path / ".env").write_text("AOC_SESSION=secret\n")

    cli.init_templates(2026, tmp_path, num_days(2026))

    assert (tmp_path / "01.py").read_text() == "my solution"
    assert (tmp_path / ".env").read_text() == "AOC_SESSION=secret\n"


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("", ".cache*\n.env\n"),
        (".venv", ".venv\n.cache*\n.env\n"),
        # `.cache` alone doesn't match `.cache.db`, which dbm.ndbm creates on macOS before Python 3.13
        (".venv\n.cache\n", ".venv\n.cache\n.cache*\n.env\n"),
        (".env\n.cache*\n", ".env\n.cache*\n"),
    ],
)
def test_update_gitignore(tmp_path: Path, before: str, after: str):
    gitignore = tmp_path / ".gitignore"
    if before:
        gitignore.write_text(before)

    cli.update_gitignore(gitignore)
    cli.update_gitignore(gitignore)  # idempotent

    assert gitignore.read_text() == after


# --- talking to adventofcode.com ------------------------------------------------------------------------------------


class FakeResponse:
    def __init__(self, text: str, status_code: int = 200):
        self.text = text
        self.status_code = status_code


def article_page(*articles: str) -> str:
    body = "".join(f"<article>{a}</article>" for a in articles)
    return f"<html><body><main>{body}</main></body></html>"


@pytest.fixture
def session(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(adventofcode, "AOC_SESSION", "test-session")


@pytest.mark.parametrize(
    ("text", "status"),
    [
        ("That's the right answer! You are one gold star closer.", "correct"),
        ("That's not the right answer; your answer is too low.", "incorrect"),
        ("You gave an answer too recently; you have to wait after submitting an answer.", "too_recent"),
        ("You don't seem to be solving the right level.  Did you already complete it?", "already_solved"),
        ("Something new", "unknown"),
    ],
)
def test_parse_submit_response(text: str, status: str):
    assert adventofcode.parse_submit_response(text) == status


@pytest.mark.usefixtures("session")
def test_rate_limited_submission_is_not_cached(monkeypatch: pytest.MonkeyPatch):
    posts = []

    def post(url, data, **kwargs):
        posts.append((url, data, kwargs))
        return FakeResponse(article_page("You gave an answer too recently; you have 30s left to wait."))

    monkeypatch.setattr(adventofcode.requests, "post", post)
    answer = f"test-{uuid.uuid4()}"

    assert adventofcode.submit_answer(year=1, day=1, level=1, answer=answer) == "too_recent"
    assert adventofcode.submit_answer(year=1, day=1, level=1, answer=answer) == "too_recent"
    assert len(posts) == 2
    assert posts[0][2]["headers"]["User-Agent"].startswith("adventofcode/")


@pytest.mark.usefixtures("session")
def test_submission_is_cached(monkeypatch: pytest.MonkeyPatch):
    posts = []

    def post(*args, **kwargs):
        posts.append((args, kwargs))
        return FakeResponse(article_page("That's not the right answer."))

    monkeypatch.setattr(adventofcode.requests, "post", post)
    answer = f"test-{uuid.uuid4()}"

    assert adventofcode.submit_answer(year=1, day=1, level=1, answer=answer) == "incorrect"
    assert adventofcode.submit_answer(year=1, day=1, level=1, answer=answer) == "incorrect"
    assert len(posts) == 1


@pytest.mark.parametrize("answer", [None, "", "  "])
def test_empty_answers_are_not_submitted(monkeypatch: pytest.MonkeyPatch, answer: str | None):
    monkeypatch.setattr(adventofcode.requests, "post", pytest.fail)
    assert adventofcode.submit_answer(year=1, day=1, level=1, answer=answer) == "skipped"


def test_zero_is_a_valid_answer(monkeypatch: pytest.MonkeyPatch):
    submitted = []
    monkeypatch.setattr(adventofcode, "submit", lambda **kwargs: submitted.append(kwargs) or "correct")
    assert adventofcode.submit_answer(year=1, day=1, level=1, answer=0) == "correct"
    assert submitted == [{"year": 1, "day": 1, "level": 1, "answer": 0}]


def test_missing_part_2_is_not_cached(monkeypatch: pytest.MonkeyPatch):
    gets = []

    def get(*args, **kwargs):
        gets.append((args, kwargs))
        return FakeResponse(article_page("--- Day 1 ---"))

    monkeypatch.setattr(adventofcode.requests, "get", get)
    day = uuid.uuid4().int % 10**9  # never cached by a previous run

    with pytest.raises(adventofcode.PuzzleNotAvailableError):
        adventofcode.get_puzzle(day, 1, part=2)
    with pytest.raises(adventofcode.PuzzleNotAvailableError):
        adventofcode.get_puzzle(day, 1, part=2)
    assert len(gets) == 2


def test_get_input_without_session(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(adventofcode, "AOC_SESSION", None)
    with pytest.raises(adventofcode.AoCError, match="AOC_SESSION"):
        adventofcode.get_input(year=1, day=uuid.uuid4().int % 10**9)


def test_aoc_submits_explicit_answer(monkeypatch: pytest.MonkeyPatch):
    submitted = []
    monkeypatch.setattr(adventofcode, "submit_answer", lambda **kwargs: submitted.append(kwargs) or "correct")

    aoc = adventofcode.AoC(day=1, year=2025)
    assert aoc.submit_p1("42") == "correct"
    assert submitted == [{"year": 2025, "day": 1, "level": 1, "answer": "42"}]


def test_aoc_without_solver_needs_an_answer():
    aoc = adventofcode.AoC(day=1, year=2025)
    with pytest.raises(TypeError, match="part_2"):
        aoc.submit_p2()


# --- run ------------------------------------------------------------------------------------------------------------

SOLUTION = """\
part1_asserts = [("example", 1)]
part2_asserts = [("example", 2)]


def part1(inp):
    return 1


def part2(inp):
    return 2
"""


@pytest.fixture
def solution(tmp_path: Path) -> Path:
    path = tmp_path / "01.py"
    path.write_text(SOLUTION)
    return path


@pytest.fixture
def submissions(monkeypatch: pytest.MonkeyPatch):
    """Stub out the network: part 1 gets the status in `statuses[1]`, part 2 the one in `statuses[2]`."""
    calls: list[int] = []
    statuses = {1: "correct", 2: "correct"}

    def fake_submit(self, level, answer):  # noqa: ARG001
        calls.append(level)
        return statuses[level]

    monkeypatch.setattr(adventofcode.AoC, "_submit", fake_submit)
    monkeypatch.setattr(cli, "AOC_YEAR", 2024)
    return calls, statuses


def test_run_submits_both_parts(solution: Path, submissions):
    calls, _ = submissions
    assert cli.run(solution) == 0
    assert calls == [1, 2]


@pytest.mark.parametrize(("part1_status", "exit_code"), [("incorrect", 0), ("skipped", 0), ("too_recent", 1)])
def test_run_stops_before_part_2_until_part_1_is_solved(solution: Path, submissions, part1_status, exit_code):
    calls, statuses = submissions
    statuses[1] = part1_status
    assert cli.run(solution) == exit_code
    assert calls == [1]


@pytest.mark.parametrize("part1_status", ["already_solved", "unknown"])
def test_run_continues_to_part_2(solution: Path, submissions, part1_status):
    calls, statuses = submissions
    statuses[1] = part1_status
    assert cli.run(solution) == 0
    assert calls == [1, 2]


def test_run_last_day_has_no_part_2(tmp_path: Path, submissions):
    calls, _ = submissions
    path = tmp_path / "25.py"
    path.write_text(SOLUTION)
    assert cli.run(path) == 0
    assert calls == [1]


def test_run_before_unlock(solution: Path, submissions, monkeypatch: pytest.MonkeyPatch):
    calls, _ = submissions
    monkeypatch.setattr(cli, "AOC_YEAR", 2999)
    assert cli.run(solution) == 1
    assert calls == []


def test_run_missing_file(tmp_path: Path):
    assert cli.run(tmp_path / "01.py") == 1


# --- benchmark ------------------------------------------------------------------------------------------------------


def test_run_day_in_subdirectory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """`adventofcode benchmark ./2024` runs each day in its own directory."""
    (tmp_path / "2024").mkdir()
    (tmp_path / "2024" / "01.py").write_text(
        'print("0.50ms to return part1 result: 1")\nprint("1.50ms to return part2 result: 2")\n'
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "AOC_YEAR", 2024)

    result = cli.run_day(Path("2024/01.py"))

    assert result.error is None
    assert result.status == "✅"
    assert result.part1_time == pytest.approx(0.0005)
    assert result.part2_time == pytest.approx(0.0015)


def test_run_day_not_unlocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    (tmp_path / "01.py").write_text("")
    monkeypatch.setattr(cli, "AOC_YEAR", 2999)
    assert cli.run_day(tmp_path / "01.py").status == "🕑"
