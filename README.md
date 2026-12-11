# cp-toolkit

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-green.svg)](https://www.python.org/)

A lightweight, zero-dependency Python CLI for competitive programmers and students. It combines three everyday utilities in one package:

1. **Automatic stress-testing** — Run your solution against a brute-force script on randomized inputs and automatically find failing test cases.
2. **Sample test-case fetching & runner** — Download sample inputs/outputs from Codeforces and AtCoder problem URLs and test your solution against them.
3. **Unified coding profile badge** — Generate a customizable SVG stats card (dark/light themes, compact/grid layouts) pulling live data from Codeforces, LeetCode, CodeChef, and AtCoder.

## Installation

Clone the repository and install it locally:

```bash
git clone https://github.com/Aaryan9863/cp-toolkit.git
cd cp-toolkit
pip install -e .
```

## Usage

### 1. Stress-test a solution

Provide your solution, a brute-force reference script, and a random input generator (Python scripts or compiled binaries):

```bash
cp-toolkit stress --sol sol.py --brute brute.py --gen gen.py --runs 100
```

If a mismatch is found, the failing input is printed to your terminal and saved to `failed_input.txt` (or `--save-fail`).

### 2. Fetch and run sample test cases

Download samples from a Codeforces or AtCoder problem URL:

```bash
cp-toolkit fetch https://codeforces.com/contest/1/problem/A --out-dir samples
```

Run your solution against the downloaded `sample_*.in` / `sample_*.out` pairs:

```bash
cp-toolkit test --sol sol.py --dir samples
```

### 3. Generate a unified profile SVG badge

Pass whichever handles you want to include, along with optional `--theme` (`dark` | `light`), `--layout` (`compact` | `grid`), and `--title`:

```bash
cp-toolkit badge \
  --codeforces your_cf_handle \
  --leetcode your_lc_handle \
  --codechef your_cc_handle \
  --atcoder your_ac_handle \
  --theme dark \
  --layout grid \
  --output cp-stats.svg
```

Then embed `cp-stats.svg` in your GitHub profile `README.md`:

```markdown
![Coding Stats](./cp-stats.svg)
```

### 4. Automatic daily badge updates (GitHub Actions)

An opt-in workflow is included at [.github/workflows/update-badge.yml](.github/workflows/update-badge.yml). You can trigger it manually via **Actions → Update CP Stats Badge → Run workflow**, or uncomment its `schedule` block and set repository variables (`CF_HANDLE`, `LC_HANDLE`, `CC_HANDLE`, `AC_HANDLE`) for daily updates.

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## Roadmap

- [x] Automatic sample test-case fetching from problem URLs
- [x] Light/dark SVG themes and custom layouts
- [x] GitHub Action workflow for automatic daily badge updates
- [ ] Publish package to PyPI

## Contributing

Issues and pull requests are welcome. Feel free to open an issue to suggest features or report broken platform APIs.

## License

MIT License — see [LICENSE](LICENSE) for details.
