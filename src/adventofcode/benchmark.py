"""Benchmark every day's solution, keep the results in benchmarks.json and show them in the README."""

import json
import math
import platform
import re
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from rich.console import Console
from rich.live import Live
from rich.markup import escape
from rich.table import Table

from adventofcode.utils import (
    PART_1_RETURN_STR,
    PART_2_RETURN_STR,
    format_time,
    now,
    num_days,
    parse_day,
    unlock_time,
)

console = Console(log_path=False)

RESULTS_FILE = "benchmarks.json"
README_FILE = "README.md"
MARKER_START = "<!-- BENCHMARK_RESULTS_START -->"
MARKER_END = "<!-- BENCHMARK_RESULTS_END -->"
DAY_FILES_GLOB = "[0-9][0-9]*.py"
TIMEOUT_SECONDS = 300

Status = Literal["ok", "locked", "error", "timeout"]
Color = Literal["green", "yellow", "red", "white"]

COLOR_EMOJI: dict[Color, str] = {"green": "🟢", "yellow": "🟡", "red": "🔴"}
STATUS_ICONS: dict[str, str] = {"locked": "🕑", "error": "❌", "timeout": "⏰"}
LEGEND = (
    "Legend: 🟢 < 100ms · 🟡 100ms - 1s · 🔴 > 1s · ⭐ part solved · ✏️ no answer yet · 🕑 not unlocked yet"
    " · ❌ error · ⏰ timed out (> 5 min)"
)


class BenchmarkError(Exception):
    """The stored benchmark results can't be used."""


@dataclass
class Result:
    """The outcome of benchmarking one solution file. Times are in seconds, 0 when that part has no answer."""

    file: str
    day: int
    variant: str = ""
    status: Status = "ok"
    part1: float = 0.0
    part2: float = 0.0
    error: str | None = None
    measured: str = ""
    python: str = ""
    platform: str = ""

    @property
    def total(self) -> float:
        return self.part1 + self.part2

    @property
    def parts_solved(self) -> int:
        return int(self.part1 > 0) + int(self.part2 > 0)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        # Six significant digits keep benchmarks.json diffs readable without rounding sub-microsecond times to 0
        data["part1"] = float(f"{self.part1:.6g}")
        data["part2"] = float(f"{self.part2:.6g}")
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Result":
        known = {f.name for f in fields(cls)}
        return cls(**{key: value for key, value in data.items() if key in known})


# --- running ------------------------------------------------------------------------------------------------------


def split_day_name(day_name: str) -> tuple[str, str]:
    """Split a day name into (day_number, variant).

    Examples:
        '01' -> ('01', '')
        '01-alt' -> ('01', 'alt')
        '03-numpy' -> ('03', 'numpy')
        '03_numpy' -> ('03', 'numpy')
        'numpy03' -> ('03', 'numpy')
        'fast03numpy' -> ('03', 'fast-numpy')
    """
    match = re.search(r"(\d\d)", day_name)
    if match:
        day_num = match.group(1)
        before = day_name[: match.start()].rstrip("-_")
        after = day_name[match.end() :].lstrip("-_")
        variant = f"{before}-{after}" if before and after else before or after
        return day_num, variant

    return day_name, ""


def parse_timing_output(output: str) -> tuple[float, float]:
    """Parse the time each part took, in seconds, from the AoC class output.

    The AoC class outputs lines like:
    - "0.12ms to return part1 result: 42"
    - "1.45s to return part2 result: 1337"
    - "81.00ns to return part1 result: 7"
    """
    units_per_second = {"ns": 1e9, "ms": 1000, "s": 1}
    times = []
    for label in (PART_1_RETURN_STR, PART_2_RETURN_STR):
        seconds = 0.0
        for match in re.finditer(rf"(\d+(?:\.\d+)?)(ns|ms|s) to {re.escape(label)}", output):
            seconds = float(match.group(1)) / units_per_second[match.group(2)]
        times.append(seconds)
    return times[0], times[1]


def platform_name() -> str:
    system = {"Darwin": "macOS"}.get(platform.system(), platform.system())
    return f"{system} {platform.machine()}".strip()


def _tail(output: str, lines: int = 5, chars: int = 500) -> str:
    return "\n".join(output.strip().splitlines()[-lines:])[-chars:]


def run_day(filepath: Path, year: int) -> Result:
    """Run one solution file and measure how long each part takes."""
    day = parse_day(filepath.stem)
    _, variant = split_day_name(filepath.stem)
    result = Result(file=filepath.name, day=day or 0, variant=variant)
    if day is None or not 1 <= day <= num_days(year):
        result.status = "error"
        result.error = f"Could not determine the day from {filepath.name}"
        return result
    if unlock_time(year, day) > now():
        result.status = "locked"
        return result

    result.measured = now().date().isoformat()
    result.python = platform.python_version()
    result.platform = platform_name()

    # The script runs in its own directory, so refer to it by name rather than by a path relative to ours.
    if "adventofcode run" in filepath.read_text(encoding="utf-8"):
        command = [sys.executable, "-m", "adventofcode.cli", "run", filepath.name, "--benchmark"]
    else:
        command = [sys.executable, filepath.name]
    try:
        proc = subprocess.run(  # noqa: S603
            command,
            cwd=filepath.parent,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        result.status = "timeout"
        result.error = f"Took longer than {TIMEOUT_SECONDS // 60} minutes"
        return result
    except OSError as e:
        result.status = "error"
        result.error = str(e)
        return result

    output = proc.stdout + proc.stderr
    if proc.returncode != 0:
        result.status = "error"
        result.error = _tail(output) or f"Exited with code {proc.returncode}"
        return result

    result.part1, result.part2 = parse_timing_output(output)
    return result


# --- storage ------------------------------------------------------------------------------------------------------


def load_results(path: Path) -> dict[str, Result] | None:
    """The stored results by file name, or None when there's no results file yet."""
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {r.file: r for r in (Result.from_dict(item) for item in data.get("results", []))}
    except (ValueError, TypeError, AttributeError) as e:
        msg = f"Could not read {path}: {e}. Fix or delete it, then run the benchmark for the whole folder."
        raise BenchmarkError(msg) from e


def save_results(path: Path, results: dict[str, Result], year: int) -> None:
    data = {"year": year, "results": [r.to_dict() for r in sorted(results.values(), key=lambda r: r.file)]}
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# --- ranking ------------------------------------------------------------------------------------------------------


def _rank(r: Result) -> tuple[int, float, bool, str]:
    """Most parts solved first, then the fastest, then the plain file before its variants."""
    return (-r.parts_solved, r.total if r.total > 0 else math.inf, r.variant != "", r.file)


def group_by_day(results: Iterable[Result]) -> dict[int, list[Result]]:
    """Results per day, in day order, each day's fastest solution first."""
    groups: dict[int, list[Result]] = {}
    for r in results:
        groups.setdefault(r.day, []).append(r)
    return {day: sorted(groups[day], key=_rank) for day in sorted(groups)}


def day_stars(best: dict[int, Result], year: int) -> dict[int, int]:
    """Stars per day. As on adventofcode.com, the last day's second star comes with every other star."""
    stars = {day: r.parts_solved for day, r in best.items()}
    last = num_days(year)
    if stars.get(last, 0) >= 1 and all(stars.get(day, 0) == 2 for day in range(1, last)):
        stars[last] = 2
    return stars


def result_stars(r: Result, stars: dict[int, int], year: int) -> int:
    """Stars for any solution of a day, including the last day's bonus star when the event is complete."""
    if r.day == num_days(year) and stars.get(r.day) == 2 and r.parts_solved == 1:
        return 2
    return r.parts_solved


def status_icon(r: Result, stars: int) -> str:
    if r.status in STATUS_ICONS:
        return STATUS_ICONS[r.status]
    return "⭐" * stars if stars else "✏️"


def vs_fastest(r: Result, fastest: Result) -> str:
    if r is fastest:
        return "🏆 fastest"
    if r.status != "ok" or r.total <= 0 or fastest.total <= 0 or r.parts_solved < fastest.parts_solved:
        return "-"
    ratio = r.total / fastest.total
    if ratio < 1.05:
        return "≈ same"
    return f"{ratio:.1f}× slower" if ratio < 10 else f"{ratio:.0f}× slower"  # noqa: RUF001


# --- README -------------------------------------------------------------------------------------------------------


def time_to_color(seconds: float) -> Color:
    if seconds <= 0.0:
        return "white"
    if seconds < 0.1:
        return "green"
    if seconds < 1:
        return "yellow"
    return "red"


def markdown_time(seconds: float, *, colored: bool = True) -> str:
    text = format_time(seconds)
    emoji = COLOR_EMOJI.get(time_to_color(seconds))
    return f"{text} {emoji}" if colored and emoji else text


def markdown_link(file: str) -> str:
    label = file.replace("|", "\\|").replace("[", "\\[").replace("]", "\\]")
    return f"[{label}]({quote(file)})"


def _version_key(version: str) -> list[int]:
    return [int(part) for part in re.findall(r"\d+", version)]


def render_markdown(results: Iterable[Result], year: int) -> str:
    """The README benchmark section: one row per day, then every version of days with more than one solution."""
    results = list(results)
    groups = group_by_day(results)
    best = {day: group[0] for day, group in groups.items()}
    stars = day_stars(best, year)

    lines = [
        "| Day | Stars | Part 1 | Part 2 | Total | Solution |",
        "|----:|:-----:|-------:|-------:|------:|:---------|",
    ]
    for day, group in groups.items():
        r = group[0]
        solution = markdown_link(r.file) + (f" · {len(group)} versions" if len(group) > 1 else "")
        lines.append(
            f"| {day:02d} | {status_icon(r, stars[day])} | {markdown_time(r.part1)} | {markdown_time(r.part2)}"
            f" | {markdown_time(r.total)} | {solution} |"
        )
    part1 = sum(r.part1 for r in best.values())
    part2 = sum(r.part2 for r in best.values())
    lines.append(
        f"| **Total** | **{sum(stars.values())}** ⭐ | {markdown_time(part1)} | {markdown_time(part2)}"
        f" | {markdown_time(part1 + part2)} | |"
    )

    versions = {day: group for day, group in groups.items() if len(group) > 1}
    if versions:
        lines += [
            "",
            "**Other versions**",
            "",
            "| Day | Solution | Stars | Part 1 | Part 2 | Total | vs fastest |",
            "|----:|:---------|:-----:|-------:|-------:|------:|:-----------|",
        ]
        for day, group in versions.items():
            for r in group:
                lines.append(
                    f"| {day:02d} | {markdown_link(r.file)} | {status_icon(r, result_stars(r, stars, year))}"
                    f" | {markdown_time(r.part1, colored=False)} | {markdown_time(r.part2, colored=False)}"
                    f" | {markdown_time(r.total, colored=False)} | {vs_fastest(r, group[0])} |"
                )

    lines += ["", LEGEND]
    measured = [r for r in results if r.python]
    if measured:
        pythons = ", ".join(sorted({r.python for r in measured}, key=_version_key))
        platforms = ", ".join(sorted({r.platform for r in measured if r.platform}))
        on = f" on {platforms}" if platforms else ""
        lines += ["", f"Measured with Python {pythons}{on}, last run {max(r.measured for r in measured)}."]
    return "\n".join(lines)


def has_results_section(readme_path: Path) -> bool:
    if not readme_path.exists():
        return False
    content = readme_path.read_text(encoding="utf-8")
    return MARKER_START in content and MARKER_END in content


def update_readme(readme_path: Path, section: str, year: int) -> None:
    """Replace the benchmark section of the README, adding one (or the README) when there isn't one yet."""
    block = f"{MARKER_START}\n{section}\n{MARKER_END}"
    if not readme_path.exists():
        content = f"# Advent of Code {year} 🎄\n\n## Solution Benchmarks\n\n{block}\n"
    else:
        content = readme_path.read_text(encoding="utf-8")
        if MARKER_START in content and MARKER_END in content:
            pattern = re.compile(re.escape(MARKER_START) + r".*?" + re.escape(MARKER_END), re.DOTALL)
            content = pattern.sub(lambda _: block, content, count=1)
        else:
            content = content.rstrip("\n") + f"\n\n## Benchmark Results\n\n{block}\n"
    readme_path.write_text(content, encoding="utf-8")


# --- console ------------------------------------------------------------------------------------------------------


def console_time(seconds: float) -> str:
    color = time_to_color(seconds)
    return f"[{color}]{format_time(seconds)}[/{color}]"


def change_since(new: Result, old: Result | None) -> str:
    """How the total time changed since the stored result for the same file."""
    if new.total <= 0:
        return ""
    if old is None or old.total <= 0:
        return "[cyan]new[/cyan]"
    change = new.total / old.total - 1
    if change <= -0.05:
        return f"[green]▼{-change:.0%}[/green]"
    if change >= 0.05:
        return f"[red]▲{change:.0%}[/red]"
    return "≈"


def build_console_table(
    ran: list[Result],
    all_results: dict[str, Result],
    previous: dict[str, Result],
    year: int,
    running: str | None = None,
) -> Table:
    """The files run so far (the fastest solution of each day highlighted) and the totals for the whole year."""
    groups = group_by_day(all_results.values())
    best = {day: group[0] for day, group in groups.items()}
    stars = day_stars(best, year)

    table = Table(title=f"Advent of Code {year} benchmark")
    table.add_column("Day", style="cyan", justify="right")
    table.add_column("Solution", justify="left")
    table.add_column("Stars", justify="center")
    table.add_column("Part 1", justify="right")
    table.add_column("Part 2", justify="right")
    table.add_column("Total", justify="right")
    table.add_column("Δ", justify="right")

    for r in ran:
        table.add_row(
            f"{r.day:02d}",
            escape(r.file),
            status_icon(r, result_stars(r, stars, year)),
            console_time(r.part1),
            console_time(r.part2),
            console_time(r.total),
            change_since(r, previous.get(r.file)),
            style=None if best.get(r.day) is r else "dim",
        )
    if running is not None:
        day = parse_day(Path(running).stem)
        table.add_row(f"{day:02d}" if day else "", escape(running), "⏳", "...", "...", "...", "")

    part1 = sum(r.part1 for r in best.values())
    part2 = sum(r.part2 for r in best.values())
    table.add_section()
    table.add_row(
        "Total",
        "fastest per day",
        f"{sum(stars.values())} ⭐",
        console_time(part1),
        console_time(part2),
        console_time(part1 + part2),
        "",
    )
    return table


# --- command ------------------------------------------------------------------------------------------------------


def run_benchmark(path: Path, year: int) -> int:
    """Benchmark a folder of solutions (or a single file), store the results and update the README.

    Returns the process exit code.
    """
    if path.is_dir():
        directory, files, single = path, sorted(path.glob(DAY_FILES_GLOB)), False
    elif path.is_file():
        directory, files, single = path.parent, [path], True
    else:
        console.log(f"[red]{escape(str(path))} does not exist[/red]")
        return 1
    if not files:
        console.log("[yellow]No day files found[/yellow]")
        return 1

    results_path = directory / RESULTS_FILE
    readme_path = directory / README_FILE
    try:
        stored = load_results(results_path)
    except BenchmarkError as e:
        console.log(f"[red]{escape(str(e))}[/red]")
        return 1

    if stored is None and has_results_section(readme_path):
        if single:
            folder = "" if directory == Path() else f" {directory}"
            console.log(
                f"[yellow]{escape(str(readme_path))} has a benchmark table from an older version of adventofcode, "
                f"and there's no {RESULTS_FILE} yet. Run [bold]adventofcode benchmark{escape(folder)}[/bold] once "
                f"to benchmark every day: that migrates the table to the new format and stores the results in "
                f"{RESULTS_FILE}. After that you can benchmark single days again.[/yellow]"
            )
            return 1
        console.log(f"Migrating the benchmark table in {readme_path} to the new format (results go in {RESULTS_FILE})")

    previous = stored or {}
    # A single file updates its own entry; a whole folder replaces the results, dropping files that are gone.
    all_results = dict(previous) if single else {}
    ran: list[Result] = []

    console.log(f"[bold]Running benchmarks for Advent of Code {year}[/bold]\n")
    with Live(build_console_table(ran, all_results, previous, year), console=console, refresh_per_second=4) as live:
        for filepath in files:
            live.update(build_console_table(ran, all_results, previous, year, running=filepath.name))
            result = run_day(filepath, year)
            ran.append(result)
            all_results[result.file] = result
            live.update(build_console_table(ran, all_results, previous, year))

    for r in ran:
        if r.error:
            console.print(f"[red]{STATUS_ICONS.get(r.status, '❌')} {escape(r.file)}[/red]\n{escape(r.error)}\n")

    save_results(results_path, all_results, year)
    update_readme(readme_path, render_markdown(all_results.values(), year), year)
    console.log(f"Updated {escape(str(readme_path))} and {escape(str(results_path))}")
    return 0
