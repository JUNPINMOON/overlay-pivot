# Reproduce the release checks

Use an existing QGIS installation with Python support. No pip installation is needed. Set `QGIS_PYTHON` to the full path of the QGIS Python launcher (`python-qgis-ltr.bat` on Windows, or an interpreter configured for QGIS on other systems), then run from the repository root:

```powershell
python tests/verify.py --qgis-python "$env:QGIS_PYTHON"
```

You can also omit the argument when `QGIS_PYTHON` is set. Optional `--work-dir` and `--dist-dir` choose output locations. Defaults are sibling `test-output/` and `dist/` directories outside this repository. Test profiles/settings are task-local; the normal QGIS profile is never used. The script stops at the first failing command, retaining logs.

The runner performs `build_check.py`, `run_tests.py`, then `layout_test.py`. The build uses the same deterministic packaging rules as 0.1.2, checks license/copyright and translation provenance against `upstream_baseline.json`, and extracts the new ZIP. Both runtime suites import that extracted package. The upstream regression file is copied from Group Stats commit `d789d4a68963342407230df81a191e8db0ea2cb3`; the runtime suite supplies its historical import aliases without installing mock or nose.

Expected results: 44/44 spatial cases; 26 upstream regression tests; largest-overlap 7 + 4 = 11, all other rules 6 + 5 = 11; CSV records 11, area sum 77.0, NULL cells 11, pivot sum 24.5 before and after round-trip; five layout checks pass, with a 1280×800 window and at least six visible record rows after expanding the record pane.

Layout checks use the platform's installed fonts. On Windows the runner locates Segoe UI through `WINDIR`; `OVERLAY_PIVOT_TEST_FONT` can provide a font file and `QT_QPA_FONTDIR` can provide a font directory. Exact cross-platform font geometry and QGIS 4 runtime are not certified.

`expected.csv` is the unchanged, hand-authored oracle. `create_data.py` recreates the fixture in the work directory. The public example fixture is kept separately under `examples/`. Tests may be invoked individually with QGIS Python; set `OVERLAY_PIVOT_TEST_WORK`, `OVERLAY_PIVOT_DIST`, and `OVERLAY_PIVOT_TEST_SOURCE` consistently if overriding defaults.
