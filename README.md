# 🎄 adventofcode [![PyPI - Version](https://img.shields.io/pypi/v/adventofcode.svg)](https://pypi.org/project/adventofcode)  [![PyPI - Python Version](https://img.shields.io/pypi/pyversions/adventofcode.svg)](https://pypi.org/project/adventofcode)

<p align="center">
  <img width="742" height="613" alt="Screenshot 2025-12-02 at 10 04 42" src="https://github.com/anze3db/adventofcode/blob/main/screenshot.png?raw=true" />
</p>


### Your framework for solving [Advent Of Code](https://adventofcode.com) puzzles 🧩 and benchmarking solutions 🚀

* Project scaffolding with `uv run adventofcode init`.
* Assert and submit your solutions with `uv run adventofcode run`.
* Benchmark all your solutions with `uv run adventofcode benchmark`.
* No copy-pasting puzzle inputs or loading inputs from files.
* Submit the answer immediately when your code returns the result. 🏅

------

**Table of Contents**

- [Setup](#setup)
- [Session cookie](#session-cookie)
- [Run and submit your solution](#run-and-submit-your-solution)
- [Benchmark all your solutions](#benchmark-all-your-solutions)
- [Using AoC class](#using-aoc-class)
- [Happy solving 🎄](#happy-solving-)
- [Similar projects](#similar-projects)




## Setup

```bash
uv init
uv add adventofcode
uv run adventofcode init
```

This will generate the scripts for each day (12 puzzles since 2025, 25 before that), a `.env` file for your session cookie, and add `.env` and the cached puzzle inputs (`.cache*`) to `.gitignore`:

```bash
.
├── 01.py
├── 02.py
├── 03.py
├── 04.py
├── 05.py
├── 06.py
├── 07.py
├── 08.py
├── 09.py
├── 10.py
├── 11.py
├── 12.py
├── main.py
├── pyproject.toml
├── README.md
└── uv.lock

1 directory, 16 files
```

All the generated Python files look like this:

```python
"""🎄 Solution for Day 1 of Advent of Code 2026 🎄

Usage:

uv run adventofcode run 01.py
"""

inp = """your input"""
part1_asserts = [
    (inp, None),
]
part2_asserts = [
    (inp, None),
]


def part1(inp: str) -> str | int | None:
    return None


def part2(inp: str) -> str | int | None:
    return None
```
## Session cookie

Before we can run these files we need to set up your session cookie. You can find the session cookie by going to [adventofcode.com] in your browser. Make sure you are logged in, then open your browser's developer tools and navigate to Application → Storage → Cookies. Look for the cookie named `session` and copy its value.


Then  add the [adventofcode.com](https://adventofcode.com) session cookie value to your `.env` file:

```
# Set your Advent of Code session cookie below
# You can find it in your browser's developer tools after logging in to adventofcode.com.
# The name of the cookie is `session`.
AOC_SESSION="YOUR_SESSION_COOKIE_HERE"
AOC_YEAR=2026

```

or to your environment variables:

```bash
export AOC_SESSION="..."
```

## Run and submit your solution

Implement your solution in `part1` and `part2` functions and run

```bash
uv run adventofcode run 01.py
```

This will:

* Run your day 1, `part1` function with the inputs provided in the `part1_asserts` iterable and compare them with the expected values. If the function's return value doesn't match the expected answer, the command will stop. *Hint*: Each puzzle usually contains example input and an expected answer—these make for great asserts!
* If all the `part1_asserts` pass, `part1` will be called with your puzzle input fetched from adventofcode.com using your session cookie.
* If `part1` returns a non-None value for your puzzle input, that value will be submitted to adventofcode.com as your part 1 answer using your session cookie. All answer submissions are cached, so each unique answer will only be submitted once.
* If your answer was correct (or part 1 was already solved), the same process repeats for `part2`. Part 2 is never submitted while part 1 is still unsolved.
* If adventofcode.com asks you to wait before submitting again, nothing is cached: rerun the command once the wait is over.
* Running a day before its puzzle unlocks (midnight EST) tells you how long you have left to wait.

## Benchmark all your solutions

You can benchmark your solutions with

```shell
uv run adventofcode benchmark
```

This runs every day's solution (including variants like `03-numpy.py`), shows the times in a live table in the console, saves the results to `benchmarks.json` and rebuilds the benchmark table in your README.md from them. Commit `benchmarks.json` along with your README.

If you are in a hurry you can also benchmark a single day's solution with

```shell
uv run adventofcode benchmark 05.py
```

This only reruns day 5 and keeps the stored results for every other day. The console shows how much faster or slower each solution got since the last run.

The README gets one row per day with its fastest solution. If you have more than one solution for a day (`06.py`, `06-numpy.py`, `06-alt.py`), the **Other versions** table compares them all to the fastest one.

> **Upgrading from an older version?** The first time, run `uv run adventofcode benchmark` for the whole folder. It benchmarks every day and migrates your README table to the new format. Until then, benchmarking a single day asks you to run the full benchmark instead, so the rest of your table isn't lost.

Example README:

<!-- BENCHMARK_RESULTS_START -->
| Day | Stars | Part 1 | Part 2 | Total | Solution |
|----:|:-----:|-------:|-------:|------:|:---------|
| 01 | ⭐⭐ | 0.28ms 🟢 | 0.41ms 🟢 | 0.69ms 🟢 | [01.py](01.py) |
| 02 | ⭐⭐ | 0.76ms 🟢 | 1.13ms 🟢 | 1.89ms 🟢 | [02.py](02.py) |
| 03 | ⭐⭐ | 0.15ms 🟢 | 0.33ms 🟢 | 0.48ms 🟢 | [03.py](03.py) |
| 04 | ⭐⭐ | 21.43ms 🟢 | 4.79ms 🟢 | 26.22ms 🟢 | [04.py](04.py) |
| 05 | ⭐⭐ | 1.95ms 🟢 | 3.51ms 🟢 | 5.46ms 🟢 | [05.py](05.py) |
| 06 | ⭐⭐ | 1.21ms 🟢 | 183.42ms 🟡 | 184.63ms 🟡 | [06-numpy.py](06-numpy.py) · 3 versions |
| 07 | ⭐⭐ | 30.58ms 🟢 | 1.01s 🔴 | 1.04s 🔴 | [07.py](07.py) |
| 08 | ⭐⭐ | 0.42ms 🟢 | 0.60ms 🟢 | 1.02ms 🟢 | [08.py](08.py) |
| 09 | ⭐⭐ | 5.75ms 🟢 | 1.01s 🔴 | 1.02s 🔴 | [09.py](09.py) |
| 10 | ⭐⭐ | 2.85ms 🟢 | 3.05ms 🟢 | 5.90ms 🟢 | [10.py](10.py) |
| 11 | ⭐⭐ | 0.97ms 🟢 | 37.60ms 🟢 | 38.57ms 🟢 | [11.py](11.py) |
| 12 | ⭐⭐ | 30.75ms 🟢 | 31.96ms 🟢 | 62.71ms 🟢 | [12.py](12.py) |
| 13 | ⭐⭐ | 108.79ms 🟡 | 342.44ms 🟡 | 451.23ms 🟡 | [13.py](13.py) |
| 14 | ⭐⭐ | 3.03ms 🟢 | 380.22ms 🟡 | 383.25ms 🟡 | [14.py](14.py) |
| 15 | ⭐⭐ | 2.28ms 🟢 | 4.71ms 🟢 | 6.99ms 🟢 | [15.py](15.py) |
| 16 | ⭐⭐ | 80.55ms 🟢 | 124.54ms 🟡 | 205.09ms 🟡 | [16.py](16.py) |
| 17 | ⭐⭐ | 0.02ms 🟢 | 19.99ms 🟢 | 20.01ms 🟢 | [17.py](17.py) |
| 18 | ⭐⭐ | 5.66ms 🟢 | 6.98s 🔴 | 6.99s 🔴 | [18.py](18.py) |
| 19 | ⭐⭐ | 9.05ms 🟢 | 99.83ms 🟢 | 108.88ms 🟡 | [19.py](19.py) |
| 20 | ⭐⭐ | 1.82s 🔴 | 210.00ms 🟡 | 2.03s 🔴 | [20-dijkstra.py](20-dijkstra.py) · 2 versions |
| 21 | ⭐⭐ | 0.22ms 🟢 | 0.25ms 🟢 | 0.47ms 🟢 | [21.py](21.py) |
| 22 | ⭐⭐ | 603.65ms 🟡 | 1.87s 🔴 | 2.47s 🔴 | [22.py](22.py) |
| 23 | ⭐⭐ | 223.80ms 🟡 | 222.87ms 🟡 | 446.67ms 🟡 | [23.py](23.py) |
| 24 | ⭐ | 0.94ms 🟢 | - | 0.94ms 🟢 | [24.py](24.py) |
| 25 | ⭐ | 6.02ms 🟢 | - | 6.02ms 🟢 | [25.py](25.py) |
| **Total** | **48** ⭐ | 2.96s 🔴 | 12.54s 🔴 | 15.50s 🔴 | |

**Other versions**

| Day | Solution | Stars | Part 1 | Part 2 | Total | vs fastest |
|----:|:---------|:-----:|-------:|-------:|------:|:-----------|
| 06 | [06-numpy.py](06-numpy.py) | ⭐⭐ | 1.21ms | 183.42ms | 184.63ms | 🏆 fastest |
| 06 | [06-alt.py](06-alt.py) | ⭐⭐ | 2.98ms | 943.10ms | 946.08ms | 5.1× slower |
| 06 | [06.py](06.py) | ⭐⭐ | 3.04ms | 3.91s | 3.91s | 21× slower |
| 20 | [20-dijkstra.py](20-dijkstra.py) | ⭐⭐ | 1.82s | 210.00ms | 2.03s | 🏆 fastest |
| 20 | [20.py](20.py) | ⭐⭐ | 47.46s | 4.28s | 51.74s | 25× slower |

Legend: 🟢 < 100ms · 🟡 100ms - 1s · 🔴 > 1s · ⭐ part solved · ✏️ no answer yet · 🕑 not unlocked yet · ❌ error · ⏰ timed out (> 5 min)

Measured with Python 3.14.8 on macOS arm64, last run 2024-12-26.
<!-- BENCHMARK_RESULTS_END -->

## Using AoC class

Alternatively, you can build your own workflow using the lower level AoC class

```python
from adventofcode import AoC

aoc = AoC()  # defaults to AOC_YEAR (or the current year) and parses the day from the filename (e.g. 01.py is day 1)

aoc.print_p1()  # prints the first part of the puzzle
inp = aoc.get_input()  # returns the input as a string
# solve the puzzle here
...
aoc.submit_p1("part 1 answer")  # submits the answer, returns "correct", "incorrect", "too_recent", ...
aoc.print_p2()  # prints the second part of the puzzle
# solve the puzzle here
...
aoc.submit_p2("part 2 answer")  # submits the answer to the second part of the puzzle
```

### Happy solving 🎄

Enjoy and have fun!

### Similar projects

* [elf](https://pypi.org/project/elf/)
