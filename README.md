# cp-toolkit

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-green.svg)](https://www.python.org/)

A lightweight, zero-dependency Python CLI for competitive programmers and students. It combines two everyday utilities:

1. **Automatic stress-testing** — Run your solution against a brute-force script on randomized inputs and automatically find failing test cases.
2. **Unified coding profile badge** — Generate a single SVG stats card pulling live data from Codeforces, LeetCode, CodeChef, and AtCoder.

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

If a mismatch is found, the failing input is printed to your terminal and saved to `failed_input.txt`.

### 2. Generate a unified profile SVG badge

Pass whichever handles you want to include:

```bash
cp-toolkit badge \
  --codeforces your_cf_handle \
  --leetcode your_lc_handle \
  --codechef your_cc_handle \
  --atcoder your_ac_handle \
  --output cp-stats.svg
```

Then embed `cp-stats.svg` in your GitHub profile `README.md`:

```markdown
![Coding Stats](./cp-stats.svg)
```

## Running Tests

```bash
python3 -m unittest discover -s tests
```

## Roadmap

- [ ] Automatic sample test-case fetching from problem URLs
- [ ] Light/dark SVG themes and custom layouts
- [ ] GitHub Action workflow for automatic daily badge updates
- [ ] Publish package to PyPI

## Contributing

Issues and pull requests are welcome. Feel free to open an issue to suggest features or report broken platform APIs.

## License

MIT License — see [LICENSE](LICENSE) for details.
