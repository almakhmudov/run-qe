# Contributing

Issues and pull requests are welcome. Please keep the skill machine-agnostic (no site names,
partitions, accounts or paths) and keep the scripts standard-library only (Python 3.10+).

## Development set-up
```bash
python -m pip install pytest
python -m pytest -q tests
```

## Add a job type
1. Add a minimal template to `templates/` (write it yourself or keep any copied QE example tiny
   and attributed; QE is GPL).
2. Add or extend a `references/jobs_<job>.md`: chain of executables, required keywords, version
   differences, common failures.
3. Add a row to the job table in `SKILL.md` (step 1) and, if the job has a new executable, to
   `scripts/qeio.py` (`EXECUTABLES`, `detect_executable`) and `scripts/make_slurm.py`
   (`JOB_DONE_PROGRAMS`, `PARALLEL_FLAGS`).
4. Add checks to `scripts/check_input.py` only for conditions that make QE stop or give wrong
   results, each with a test in `tests/` (fixtures in `tests/fixtures/`, origin noted in its
   README).
5. Check the template with `python scripts/check_input.py --allow-placeholders
   templates/<file> --version 6.8` and `--version 7.5`.

## Regenerate the keyword tables for a new QE version
1. Extract the QE source tarball (or a git tag) into an empty directory. Nothing from it is
   executed; the tools only read text files.
2. Tables from the documentation sources:
   `python tools/extract_keywords.py --qe-root /path/q-e-qe-X.Y --version X.Y --out data/`
3. Variables read by the code but not documented:
   `python tools/extract_namelists_src.py --qe-root /path/q-e-qe-X.Y --version X.Y --tables data/ --out data/undocumented_X.Y.json`
4. Version diff and Markdown references:
   `python tools/extract_keywords.py --diff 7.5 X.Y --out data/` and
   `python tools/make_keyword_refs.py --old 7.5 --new X.Y`
5. Update `SUPPORTED_VERSIONS` and `nearest_supported()` in `scripts/qeio.py`, the hand-written
   `references/version_differences.md` (read `Doc/release-notes`), and the checks that depend
   on a version (search for `"7.5"` in `scripts/check_input.py`). Add tests.
6. Run the checker over the new test-suite inputs; there should be no FAIL on QE's own inputs:
   `for f in test-suite/pw_*/*.in; do python scripts/check_input.py $f --version X.Y; done`

## Style
British English in documentation; no emojis. Keep `SKILL.md` under about 500 lines; move detail
into `references/`. Record workarounds in `LEARNINGS.md` with `scripts/record_learning.py`.
