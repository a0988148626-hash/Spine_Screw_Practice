# Contributing

This started as a solo learning project (see `README.md` and
`README_交接說明.md` for the full history) and is maintained by a single
author, but issues and pull requests from anyone are welcome.

## Reporting a bug or requesting a feature

Please open a GitHub issue. Useful things to include:

- what you ran (the exact `batch_run.py` / `run_pipeline.py` command, or the
  test that failed)
- what you expected vs. what happened
- your Python version and whether you used `--backend own` or
  `--backend totalsegmentator`

If you hit a result that looks suspiciously identical between the two
backends, see the "另一個已知陷阱" note in the README's "v8" section first —
it is a known, documented failure mode (a silently-failing TotalSegmentator
dependency causing a fallback to the `own` backend), not necessarily a new
bug.

## Making a change

1. Fork the repository and create a branch from `main`.
2. Install dev dependencies: `pip install -r requirements-dev.txt` (this
   intentionally skips the `totalsegmentator`/`timm` dependencies from
   `requirements.txt` — see the comment in `requirements-dev.txt` — so you
   do not need a ~2GB `torch` install just to run the test suite).
3. Run `pytest tests/ -v` and make sure everything passes before and after
   your change.
4. If you change behaviour in `src/`, add or update a test under `tests/`
   covering it. If you change a documented result or limitation, update the
   relevant section of `README.md` rather than deleting the surrounding
   discussion — this project's documentation style is to keep a running,
   honest record of what changed and why (including negative results), not
   just the current numbers.
5. Open a pull request describing what changed and, if relevant, why.

## Code style

Plain, readable Python; no particular style tool is enforced yet. Comments
in this codebase are mostly in Traditional Chinese, explaining *why* a
design choice was made (not restating what the code already says); feel
free to write new comments in English or Chinese.

## License

By contributing, you agree that your contribution will be licensed under
this project's MIT license (see `LICENSE`).
