import datetime as dt
import json
import os
import uuid
from pathlib import Path

import pytest

import adventofcode
from adventofcode import auth, benchmark, cli, puzzle
from adventofcode.__about__ import __version__
from adventofcode.benchmark import Result, split_day_name
from adventofcode.utils import AOC_TZ, format_time, is_last_day, num_days, parse_day, unlock_time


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


@pytest.mark.parametrize(
    ("result", "exit_code"),
    [(None, 10), ("[/b]", 11)],
)
def test_failed_assert_prints_input_with_brackets(
    capsys: pytest.CaptureFixture[str], result: str | None, exit_code: int
):
    aoc = adventofcode.AoC(day=1, year=2025, part_1=lambda _: result)
    with pytest.raises(SystemExit) as exc:
        aoc.assert_p1("[A] [/A]\n[/2]", "[/c]")
    assert exc.value.code == exit_code
    assert "[A] [/A]" in capsys.readouterr().out


def test_aoc_without_solver_needs_an_answer():
    aoc = adventofcode.AoC(day=1, year=2025)
    with pytest.raises(TypeError, match="part_2"):
        aoc.submit_p2()


# --- puzzle descriptions --------------------------------------------------------------------------------------------

ARTICLE = (
    '<article class="day-desc"><h2>--- Day 3: Test It ---</h2>'
    '<p>The <span title="hover text">memory</span> is <em>corrupted</em>, see <a href="/2020/day/2">day 2</a>. '
    "Use <code>mul(X,Y)</code>; the result is <code><em>161</em></code>, or <code>a<em>b</em>c</code>.</p>\n"
    "<pre><code>plain\nexample</code></pre>\n"
    "<p>Only the highlighted parts count:</p>\n"
    "<pre><code>x<em>mul(2,4)</em>%&amp;mul[3,7]</code></pre>\n"
    "<ul><li>A <em>star</em> item</li><li>Second_item with *stars*</li></ul>"
    '<p>You get a <em class="star">*</em>.</p></article>'
)


def test_to_markdown():
    assert puzzle.to_markdown(ARTICLE) == (
        "## --- Day 3: Test It ---\n\n"
        "The memory is **corrupted**, see [day 2](https://adventofcode.com/2020/day/2). "
        "Use `mul(X,Y)`; the result is **`161`**, or <code>a<em>b</em>c</code>.\n\n"
        "```\nplain\nexample\n```\n\n"
        "Only the highlighted parts count:\n\n"
        "<pre><code>x<em>mul(2,4)</em>%&amp;mul[3,7]</code></pre>\n\n"
        "- A **star** item\n- Second\\_item with \\*stars\\*\n\n"
        "You get a **\\***.\n"
    )


def test_to_text():
    assert puzzle.to_text(ARTICLE) == (
        "--- Day 3: Test It ---\n\n"
        "The memory is corrupted, see day 2. Use mul(X,Y); the result is 161, or abc.\n\n"
        "plain\nexample\n\n"
        "Only the highlighted parts count:\n\n"
        "x"
        "mul(2,4)%&mul[3,7]\n\n"
        "- A star item\n- Second_item with *stars*\n\n"
        "You get a *.\n"
    )


def styled(renderable) -> dict[str, set[str]]:
    """The styles each piece of text is shown with."""
    from rich.console import Console  # noqa: PLC0415

    console = Console(width=200, color_system="truecolor", force_terminal=True)
    styles: dict[str, set[str]] = {}
    for segment in console.render(renderable):
        if segment.text.strip():
            styles.setdefault(segment.text.strip(), set()).add(str(segment.style))
    return styles


def test_to_rich_keeps_the_highlights():
    styles = styled(puzzle.to_rich(ARTICLE))
    assert any("bold" in style for style in styles["corrupted"])
    assert any("cyan" in style for style in styles["mul(X,Y)"])
    # In the example, the highlighted part stands out from the rest of the code
    assert any("bold" in style for style in styles["mul(2,4)"])
    assert not any("bold" in style for style in styles["x"])
    assert any("yellow" in style for style in styles["*"])


@pytest.fixture
def puzzle_page(monkeypatch: pytest.MonkeyPatch):
    gets = []

    def get(*args, **kwargs):
        gets.append((args, kwargs))
        return FakeResponse(f"<html><body><main>{ARTICLE}</main></body></html>")

    monkeypatch.setattr(adventofcode.requests, "get", get)
    return gets


@pytest.mark.parametrize(
    ("format_", "expected"),
    [
        ("text", "The memory is corrupted"),
        ("markdown", "The memory is **corrupted**"),
        ("html", "The <span"),
    ],
)
def test_get_puzzle_formats(puzzle_page, format_: str, expected: str):
    day = uuid.uuid4().int % 10**9
    assert expected in adventofcode.get_puzzle(day, 1, part=1, format=format_)
    adventofcode.get_puzzle(day, 1, part=1, format=format_)
    assert len(puzzle_page) == 1  # Fetched once, whatever the format


@pytest.mark.usefixtures("puzzle_page")
def test_get_puzzle_unknown_format():
    with pytest.raises(ValueError, match="format"):
        adventofcode.get_puzzle(uuid.uuid4().int % 10**9, 1, part=1, format="pdf")


@pytest.mark.usefixtures("puzzle_page")
def test_print_p1(capsys: pytest.CaptureFixture[str]):
    aoc = adventofcode.AoC(day=uuid.uuid4().int % 10**9, year=1)
    aoc.print_p1()
    out = capsys.readouterr().out
    assert "The memory is corrupted" in out
    assert "x mul" not in out  # The example isn't reflowed
    assert aoc.get_puzzle(1, format="markdown").startswith("## --- Day 3")


# --- session cookie -------------------------------------------------------------------------------------------------

COOKIE = "53616c7465645f5f" + "0" * 112


@pytest.mark.parametrize(
    "pasted",
    [
        COOKIE,
        f"  {COOKIE}\n",
        f'"{COOKIE}"',
        f"session={COOKIE}",
        f"_ga=GA1.2.3; session={COOKIE}; _gid=GA1.2.4",
        f"Cookie: session={COOKIE}",
    ],
)
def test_clean_session(pasted: str):
    assert auth.clean_session(pasted) == COOKIE


def test_save_session_is_private():
    path = auth.save_session(COOKIE)
    assert auth.read_saved_session() == COOKIE
    assert path.read_text() == f"{COOKIE}\n"
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600
        assert path.parent.stat().st_mode & 0o077 == 0


def test_saved_session_is_used(monkeypatch: pytest.MonkeyPatch):
    assert adventofcode.current_session() is None
    auth.save_session("saved")
    assert adventofcode.current_session() == "saved"
    # AOC_SESSION (from the environment or .env) wins over the saved cookie
    monkeypatch.setattr(adventofcode, "AOC_SESSION", "from-env")
    assert adventofcode.current_session() == "from-env"


def logged_in_page(user: str) -> str:
    return (
        f'<html><body><header><div class="user">{user} <a class="supporter-badge">(AoC++)</a>'
        '<span class="star-count">500*</span></div></header><main></main></body></html>'
    )


LOGGED_OUT_PAGE = '<html><body><header><a href="/2015/auth/login">[Log In]</a></header><main></main></body></html>'


# What adventofcode.com sends back for a cookie it doesn't recognise
UNKNOWN_COOKIE = FakeResponse("<!DOCTYPE HTML PUBLIC><html><head><title>500 Internal Server Error</title>", 500)


@pytest.mark.parametrize(
    ("response", "user"),
    [
        (FakeResponse(logged_in_page("anze3db")), "anze3db"),
        (FakeResponse(LOGGED_OUT_PAGE), None),  # expired
        (UNKNOWN_COOKIE, None),
    ],
)
def test_whoami(monkeypatch: pytest.MonkeyPatch, response: FakeResponse, user: str | None):
    monkeypatch.setattr(adventofcode.requests, "get", lambda *a, **kw: response)  # noqa: ARG005
    assert adventofcode.whoami(COOKIE) == user


def test_whoami_site_down(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(adventofcode.requests, "get", lambda *a, **kw: FakeResponse("Bad gateway", 502))  # noqa: ARG005
    with pytest.raises(adventofcode.AoCError, match="502"):
        adventofcode.whoami(COOKIE)


@pytest.mark.usefixtures("session")
@pytest.mark.parametrize(
    "response",
    [FakeResponse("Puzzle inputs differ by user.  Please log in to get your puzzle input.\n", 400), UNKNOWN_COOKIE],
)
def test_rejected_session_fetching_input(monkeypatch: pytest.MonkeyPatch, response: FakeResponse):
    monkeypatch.setattr(adventofcode.requests, "get", lambda *a, **kw: response)  # noqa: ARG005
    with pytest.raises(adventofcode.SessionExpiredError, match="adventofcode login"):
        adventofcode.get_input(year=1, day=uuid.uuid4().int % 10**9)


@pytest.mark.usefixtures("session")
def test_expired_session_submitting(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(adventofcode.requests, "post", lambda *a, **kw: FakeResponse(LOGGED_OUT_PAGE))  # noqa: ARG005
    with pytest.raises(adventofcode.SessionExpiredError):
        adventofcode.submit_answer(year=1, day=1, level=1, answer=f"test-{uuid.uuid4()}")


@pytest.fixture
def login_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Run `login` in an empty folder, with adventofcode.com answering for the user "anze3db"."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("AOC_SESSION", raising=False)
    users = {COOKIE: "anze3db"}
    monkeypatch.setattr(cli, "whoami", users.get)
    return tmp_path


@pytest.mark.usefixtures("login_env")
def test_login():
    assert cli.login(f"session={COOKIE}") == 0
    assert auth.read_saved_session() == COOKIE


@pytest.mark.usefixtures("login_env")
def test_login_rejected_cookie():
    assert cli.login("not-a-cookie") == 1
    assert auth.read_saved_session() is None


@pytest.mark.usefixtures("login_env")
def test_login_empty():
    assert cli.login("  ") == 1


@pytest.mark.usefixtures("login_env")
def test_login_unreachable(monkeypatch: pytest.MonkeyPatch):
    def offline(_session):
        msg = "offline"
        raise adventofcode.requests.ConnectionError(msg)

    monkeypatch.setattr(cli, "whoami", offline)
    assert cli.login(COOKIE) == 1
    assert auth.read_saved_session() is None


@pytest.mark.usefixtures("login_env")
def test_login_asks_for_the_cookie(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]):
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: COOKIE)
    assert cli.login() == 0
    assert "https://adventofcode.com" in capsys.readouterr().out
    assert auth.read_saved_session() == COOKIE


def test_login_updates_env_file(login_env: Path):
    (login_env / ".env").write_text('AOC_SESSION="expired"\nAOC_YEAR=2026\n')
    assert cli.login(COOKIE) == 0
    env = cli.dotenv_values(login_env / ".env")
    assert env == {"AOC_SESSION": COOKIE, "AOC_YEAR": "2026"}


def test_login_leaves_commented_env_file_alone(login_env: Path):
    content = '# AOC_SESSION=""\nAOC_YEAR=2026\n'
    (login_env / ".env").write_text(content)
    assert cli.login(COOKIE) == 0
    assert (login_env / ".env").read_text() == content


def test_init_offers_to_log_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    logins = []
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.console, "input", lambda _prompt: "")
    monkeypatch.setattr(cli, "login", lambda: logins.append(1) or 0)
    cli.init_templates(2026, tmp_path, num_days(2026))
    assert logins == [1]


def test_init_does_not_ask_when_logged_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    auth.save_session(COOKIE)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.console, "input", pytest.fail)
    cli.init_templates(2026, tmp_path, num_days(2026))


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


# --- benchmark: running --------------------------------------------------------------------------------------------


def timing_script(part1: str = "0.50ms", part2: str = "1.50ms") -> str:
    """A day script that reports timings like `adventofcode run --benchmark` does."""
    return f'print("{part1} to return part1 result: 1")\nprint("{part2} to return part2 result: 2")\n'


@pytest.mark.parametrize(
    ("output", "expected"),
    [
        ("0.50ms to return part1 result: 1\n1.50s to return part2 result: 2", (0.0005, 1.5)),
        ("2s to return part1 result: 1", (2.0, 0.0)),
        # Only the unit before "to return" counts, not an "ms" in the answer
        ("1.50s to return part2 result: 5 items", (0.0, 1.5)),
        ("81.00ns to return part1 result: 1", (81e-9, 0.0)),
        ("no timings here", (0.0, 0.0)),
    ],
)
def test_parse_timing_output(output: str, expected: tuple[float, float]):
    assert benchmark.parse_timing_output(output) == pytest.approx(expected)


def test_run_day_in_subdirectory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """`adventofcode benchmark ./2024` runs each day in its own directory."""
    (tmp_path / "2024").mkdir()
    (tmp_path / "2024" / "01-numpy.py").write_text(timing_script())
    monkeypatch.chdir(tmp_path)

    result = benchmark.run_day(Path("2024/01-numpy.py"), 2024)

    assert result.error is None
    assert (result.file, result.day, result.variant, result.status) == ("01-numpy.py", 1, "numpy", "ok")
    assert result.part1 == pytest.approx(0.0005)
    assert result.part2 == pytest.approx(0.0015)
    assert result.python
    assert result.measured


def test_run_day_not_unlocked(tmp_path: Path):
    (tmp_path / "01.py").write_text("")
    assert benchmark.run_day(tmp_path / "01.py", 2999).status == "locked"


def test_run_day_error(tmp_path: Path):
    (tmp_path / "01.py").write_text("raise SystemExit('part 1 is broken')")
    result = benchmark.run_day(tmp_path / "01.py", 2024)
    assert result.status == "error"
    assert result.error == "part 1 is broken"


# --- benchmark: ranking and stars -----------------------------------------------------------------------------------


def ok(file: str, part1: float, part2: float = 0.0, **kwargs) -> Result:
    day, variant = split_day_name(Path(file).stem)
    return Result(file=file, day=int(day), variant=variant, part1=part1, part2=part2, **kwargs)


def test_fastest_solution_first():
    plain = ok("03.py", 0.02, 1.2)
    numpy = ok("03-numpy.py", 0.004, 0.0098)
    part1_only = ok("03-fast.py", 0.001)
    assert benchmark.group_by_day([plain, part1_only, numpy]) == {3: [numpy, plain, part1_only]}


def test_plain_file_wins_a_tie():
    plain = ok("05.py", 0.0)
    variant = ok("05-alt.py", 0.0)
    assert benchmark.group_by_day([variant, plain])[5][0] is plain


@pytest.mark.parametrize(
    ("year", "complete_days", "last_day_stars"),
    [
        (2025, range(1, 12), 2),  # every other day has two stars: the last day's second star is free
        (2025, range(1, 11), 1),  # day 11 is missing
        (2024, range(1, 25), 2),
    ],
)
def test_last_day_star(year: int, complete_days: range, last_day_stars: int):
    last = num_days(year)
    best = {day: ok(f"{day:02d}.py", 0.1, 0.1) for day in complete_days}
    best[last] = ok(f"{last:02d}.py", 0.1)
    assert benchmark.day_stars(best, year)[last] == last_day_stars


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        (ok("03-numpy.py", 0.004, 0.0098), "🏆 fastest"),
        (ok("03-alt.py", 0.0092, 0.31), "23× slower"),
        (ok("03-v2.py", 0.008, 0.011), "1.4× slower"),
        (ok("03-v3.py", 0.0041, 0.0099), "≈ same"),
        (ok("03-v4.py", 0.001), "-"),
        (Result(file="03-v5.py", day=3, status="error"), "-"),
    ],
)
def test_vs_fastest(result: Result, expected: str):
    fastest = ok("03-numpy.py", 0.004, 0.0098)
    assert benchmark.vs_fastest(fastest if expected == "🏆 fastest" else result, fastest) == expected


# --- benchmark: README ----------------------------------------------------------------------------------------------

MEASURED = {"measured": "2026-12-05", "python": "3.14.8", "platform": "macOS arm64"}


def test_render_markdown():
    results = [
        ok("01.py", 0.00028, 0.00041, **MEASURED),
        ok("02.py", 0.00076, **MEASURED),
        Result(file="03.py", day=3, status="error", error="boom", **MEASURED),
        Result(file="04.py", day=4, status="locked"),
    ]
    assert benchmark.render_markdown(results, 2026) == "\n".join(
        [
            "| Day | Stars | Part 1 | Part 2 | Total | Solution |",
            "|----:|:-----:|-------:|-------:|------:|:---------|",
            "| 01 | ⭐⭐ | 0.28ms 🟢 | 0.41ms 🟢 | 0.69ms 🟢 | [01.py](01.py) |",
            "| 02 | ⭐ | 0.76ms 🟢 | - | 0.76ms 🟢 | [02.py](02.py) |",
            "| 03 | ❌ | - | - | - | [03.py](03.py) |",
            "| 04 | 🕑 | - | - | - | [04.py](04.py) |",
            "| **Total** | **3** ⭐ | 1.04ms 🟢 | 0.41ms 🟢 | 1.45ms 🟢 | |",
            "",
            benchmark.LEGEND,
            "",
            "Measured with Python 3.14.8 on macOS arm64, last run 2026-12-05.",
        ]
    )


def test_render_markdown_with_versions():
    results = [
        ok("03.py", 0.02143, 1.2, **MEASURED),
        ok("03-alt.py", 0.0092, 0.31, **MEASURED),
        ok("03-numpy.py", 0.0041, 0.0098, **{**MEASURED, "python": "3.13.1"}),
        ok("04.py", 2.5, 0.2, **MEASURED),
    ]
    markdown = benchmark.render_markdown(results, 2026)
    lines = markdown.splitlines()

    # The main table has one row per day and only counts the fastest version
    assert "| 03 | ⭐⭐ | 4.10ms 🟢 | 9.80ms 🟢 | 13.90ms 🟢 | [03-numpy.py](03-numpy.py) · 3 versions |" in lines
    assert "| 04 | ⭐⭐ | 2.50s 🔴 | 200.00ms 🟡 | 2.70s 🔴 | [04.py](04.py) |" in lines
    assert "| **Total** | **4** ⭐ | 2.50s 🔴 | 209.80ms 🟡 | 2.71s 🔴 | |" in lines
    # Every version of a day with more than one, fastest first, compared to the fastest
    versions = lines[lines.index("**Other versions**") + 4 :][:3]
    assert versions == [
        "| 03 | [03-numpy.py](03-numpy.py) | ⭐⭐ | 4.10ms | 9.80ms | 13.90ms | 🏆 fastest |",
        "| 03 | [03-alt.py](03-alt.py) | ⭐⭐ | 9.20ms | 310.00ms | 319.20ms | 23× slower |",
        "| 03 | [03.py](03.py) | ⭐⭐ | 21.43ms | 1.20s | 1.22s | 88× slower |",
    ]
    assert "~~" not in markdown
    assert lines[-1] == "Measured with Python 3.13.1, 3.14.8 on macOS arm64, last run 2026-12-05."


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(0.0, "-"), (81e-9, "81.00ns"), (4e-6, "4000.00ns"), (1e-5, "0.01ms"), (0.5, "500.00ms"), (2.0, "2.00s")],
)
def test_format_time(seconds: float, expected: str):
    assert format_time(seconds) == expected


@pytest.mark.parametrize("seconds", [81e-9, 4e-7, 4e-6])
def test_fast_times_survive_format_and_storage(tmp_path: Path, seconds: float):
    parsed, _ = benchmark.parse_timing_output(f"{format_time(seconds)} to return part1 result: 1")
    path = tmp_path / "benchmarks.json"
    benchmark.save_results(path, {"01.py": ok("01.py", parsed)}, 2026)

    loaded = benchmark.load_results(path)["01.py"]
    assert loaded.part1 == pytest.approx(seconds)
    assert loaded.parts_solved == 1


def test_markdown_link_is_url_quoted():
    assert benchmark.markdown_link("03 fast.py") == "[03 fast.py](03%20fast.py)"


def test_results_round_trip(tmp_path: Path):
    path = tmp_path / "benchmarks.json"
    results = {r.file: r for r in [ok("02.py", 0.1234567891, 2.0, **MEASURED), Result(file="01.py", day=1)]}

    benchmark.save_results(path, results, 2026)
    loaded = benchmark.load_results(path)

    assert loaded == {**results, "02.py": ok("02.py", 0.123457, 2.0, **MEASURED)}
    assert [r["file"] for r in json.loads(path.read_text())["results"]] == ["01.py", "02.py"]


def test_load_results_missing_and_broken(tmp_path: Path):
    path = tmp_path / "benchmarks.json"
    assert benchmark.load_results(path) is None
    path.write_text("{not json")
    with pytest.raises(benchmark.BenchmarkError, match=r"benchmarks\.json"):
        benchmark.load_results(path)


def test_update_readme_keeps_the_rest(tmp_path: Path):
    readme = tmp_path / "README.md"
    readme.write_text(f"# My solutions\n\n{benchmark.MARKER_START}\nold\n{benchmark.MARKER_END}\n\nThanks!\n")
    benchmark.update_readme(readme, "new \\1 table", 2026)
    content = readme.read_text()
    assert content == f"# My solutions\n\n{benchmark.MARKER_START}\nnew \\1 table\n{benchmark.MARKER_END}\n\nThanks!\n"


# --- benchmark: command ---------------------------------------------------------------------------------------------


@pytest.fixture
def year_dir(tmp_path: Path) -> Path:
    (tmp_path / "01.py").write_text(timing_script("0.50ms", "1.50ms"))
    (tmp_path / "02.py").write_text(timing_script("3.00ms", "4.00ms"))
    (tmp_path / "02-alt.py").write_text(timing_script("1.00ms", "1.00ms"))
    (tmp_path / "main.py").write_text("raise SystemExit('not a day')")
    return tmp_path


def stored(directory: Path) -> dict[str, Result]:
    results = benchmark.load_results(directory / benchmark.RESULTS_FILE)
    assert results is not None
    return results


def test_benchmark_folder(year_dir: Path):
    assert benchmark.run_benchmark(year_dir, 2024) == 0

    assert sorted(stored(year_dir)) == ["01.py", "02-alt.py", "02.py"]
    readme = (year_dir / "README.md").read_text()
    assert readme.startswith("# Advent of Code 2024 🎄")
    assert "[02-alt.py](02-alt.py) · 2 versions" in readme
    assert "**Other versions**" in readme


def test_benchmark_keeps_sub_microsecond_timing(year_dir: Path):
    path = year_dir / "02-alt.py"
    path.write_text(timing_script("1.00ms", format_time(81e-9)))

    assert benchmark.run_benchmark(path, 2024) == 0

    result = stored(year_dir)[path.name]
    assert result.part2 == 81e-9
    assert result.parts_solved == 2
    assert "81.00ns" in (year_dir / "README.md").read_text()


def test_benchmark_single_day_keeps_other_days(year_dir: Path):
    benchmark.run_benchmark(year_dir, 2024)
    (year_dir / "01.py").write_text(timing_script("0.10ms", "0.20ms"))
    (year_dir / "02-alt.py").unlink()  # only a full run notices files that are gone

    assert benchmark.run_benchmark(year_dir / "01.py", 2024) == 0

    results = stored(year_dir)
    assert sorted(results) == ["01.py", "02-alt.py", "02.py"]
    assert results["01.py"].part1 == pytest.approx(0.0001)
    assert "| 01 | ⭐⭐ | 0.10ms 🟢 | 0.20ms 🟢 | 0.30ms 🟢 | [01.py](01.py) |" in (year_dir / "README.md").read_text()


def test_benchmark_folder_drops_deleted_files(year_dir: Path):
    benchmark.run_benchmark(year_dir, 2024)
    (year_dir / "02-alt.py").unlink()

    benchmark.run_benchmark(year_dir, 2024)

    assert sorted(stored(year_dir)) == ["01.py", "02.py"]
    assert "Other versions" not in (year_dir / "README.md").read_text()


def test_benchmark_single_day_in_a_new_folder(year_dir: Path):
    assert benchmark.run_benchmark(year_dir / "02.py", 2024) == 0
    assert sorted(stored(year_dir)) == ["02.py"]


# The tables older versions of adventofcode wrote, before results were kept in benchmarks.json
LEGACY_TABLES = {
    "25.1": """\
| Day | Status | Part 1 Time | Part 2 Time | Total Time |
|:---:|:------:|------------:|------------:|-----------:|
| 01 | ✅ | 0.28ms 🟢 | 0.41ms 🟢 | 0.69ms 🟢 |
| 02-alt | ✅ | 0.76ms 🟢 | 1.13ms 🟢 | 1.89ms 🟢 |
| **Total** | | 1.04ms 🟢 | 1.54ms 🟢 | 2.58ms 🟢 |""",
    "25.2": """\
| Day | Status | Part 1 Time | Part 2 Time | Total Time |
|----:|:------:|------------:|------------:|-----------:|
| 01 | ✅ | 0.28ms 🟢 | 0.41ms 🟢 | 0.69ms 🟢 |
| ~~02~~ | ✅ | 0.76ms ⚪ | 1.13ms ⚪ | 1.89ms ⚪ |
| **Total** | | 0.28ms 🟢 | 0.41ms 🟢 | 0.69ms 🟢 |""",
    "25.12": """\
| Day | Variant | Status | Part 1 Time | Part 2 Time | Total Time |
|----:|:--------|:------:|------------:|------------:|-----------:|
| 01 | | ✅ | 0.28ms 🟢 | 0.41ms 🟢 | 0.69ms 🟢 |
| ~~02~~ | ~~alt~~ | ✅ | 0.76ms ⚪ | 1.13ms ⚪ | 1.89ms ⚪ |
| **Total** | | | 0.28ms 🟢 | 0.41ms 🟢 | 0.69ms 🟢 |

Legend:
 * 🟢 < 100ms
 * ⚪ Not included in total""",
}


@pytest.fixture(params=sorted(LEGACY_TABLES))
def legacy_readme(year_dir: Path, request: pytest.FixtureRequest) -> Path:
    readme = year_dir / "README.md"
    table = LEGACY_TABLES[request.param]
    readme.write_text(
        f"# My AoC 2024\n\n{benchmark.MARKER_START}\n{table}\n{benchmark.MARKER_END}\n\nNotes stay here.\n"
    )
    return readme


def test_single_day_asks_for_a_full_run_to_migrate(legacy_readme: Path):
    before = legacy_readme.read_text()

    assert benchmark.run_benchmark(legacy_readme.parent / "01.py", 2024) == 1

    assert legacy_readme.read_text() == before
    assert not (legacy_readme.parent / benchmark.RESULTS_FILE).exists()


def test_full_run_migrates_the_readme(legacy_readme: Path):
    assert benchmark.run_benchmark(legacy_readme.parent, 2024) == 0

    readme = legacy_readme.read_text()
    assert readme.startswith("# My AoC 2024\n")
    assert readme.endswith("Notes stay here.\n")
    assert "| Day | Stars | Part 1 | Part 2 | Total | Solution |" in readme
    assert "Total Time" not in readme
    assert "⚪" not in readme
    # From now on single days can be benchmarked
    assert benchmark.run_benchmark(legacy_readme.parent / "01.py", 2024) == 0
