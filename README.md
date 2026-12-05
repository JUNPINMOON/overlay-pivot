# Overlay Pivot

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24869281.svg)](https://doi.org/10.5281/zenodo.24869281)

QGIS pivot tables with polygon-overlap grouping and a checkable assignment record for every input feature.

![Largest-overlap pivot and assignment records](docs/screenshots/01_largest_area.png)

## What it adds to Group Stats

- Spatial grouping by overlapping polygons: largest overlap area, highest numeric value, lowest numeric value, or true centroid.
- One assignment record per input feature, including the reason for non-assignment, and a reconciliation line: input = assigned + not assigned.
- Locale-safe UTF-8 CSV with explicit decimal and column separators, raw numeric values, and a `.schema.json` sidecar for typed recovery.

The original pivot tables, statistics, filtering, sorting, and map selection remain available. This experimental release is an independent fork, not an official Group Stats release.

## Install

Use QGIS 3.44 or later; runtime verification for this release covers QGIS 3.44.10. QGIS 4 has not yet been runtime verified.

Download `overlay_pivot-0.1.3.zip` from [Releases](https://github.com/JUNPINMOON/overlay-pivot/releases). In QGIS, choose **Plugins → Manage and Install Plugins → Install from ZIP**, select the ZIP, and enable Overlay Pivot. No separate Python packages are required. To build the ZIP yourself, see `tests/README.md`.

## Quick start

1. Load both `buildings` and `zones` from [`examples/overlay_cases.gpkg`](examples/overlay_cases.gpkg), then open **Vector → Overlay Pivot**.
2. Select `buildings` as the input and `zones` as the zone layer. Choose grouping field `group_name`, ranking field `rank`, feature ID field `business_id`, and area CRS **EPSG:27700**.
3. Choose **Largest overlap area**, add the spatial group to Rows, and press Calculate. If Values is empty, a default feature count is added.
4. Inspect the pivot and records. Expect **11 input = 7 assigned + 4 not assigned**. Switch to the true-centroid rule and recalculate: **11 = 6 + 5**. See [all synthetic cases](examples/README.md).
5. Choose decimal `,` and column separator `;`, then export the pivot from the Data menu or save assignment records as CSV / a new GeoPackage. Keep each CSV with its `.schema.json` sidecar.

![Expanded assignment records](docs/screenshots/03_records.png)

## Limitations

Spatial assignment accepts polygons only. Areas are planar areas in the chosen projected CRS, in squared map units; use a suitable local area CRS. Geographic CRSs are rejected. Ties remain unassigned, boundary-only touches do not count as overlaps, and invalid geometries are not silently repaired. A true centroid outside its own polygon remains unassigned.

QGIS 4 / Qt6 runtime remains unverified; static compatibility checks are not runtime certification. Large layers are processed synchronously in memory; production-scale performance has not been measured. New spatial controls are in English. See the [assignment contract](overlay_pivot/README.md) for NULL handling and CSV details.

## Tests

See [tests/README.md](tests/README.md). The portable runner accepts a QGIS Python launcher as an argument or through `QGIS_PYTHON`. It builds the ZIP and runs functional and layout checks against its extracted contents, with isolated temporary settings outside this repository.

## Credits and lineage

Overlay Pivot is an independent fork of [Group Stats](https://github.com/HenrikSpa/GroupStats), based on commit `d789d4a68963342407230df81a191e8db0ea2cb3`.

- Rajmund Szostok: original author.
- Borys Jurgiel and Faunalia: QGIS 3 migration.
- Henrik Spångmyr: English translation and upstream maintainer.
- Junpin Moon: Overlay Pivot fork maintainer.

This is not an official Group Stats release and is not endorsed by its authors. Full original credits are preserved in [NOTICE.md](NOTICE.md).

## License

GNU GPL version 2 or, at your option, any later version (`GPL-2.0-or-later`). See [LICENSE](LICENSE), containing the original GPLv2 text.

## Cite

Use [CITATION.cff](CITATION.cff) to cite Overlay Pivot.

- DOI, all versions: [10.5281/zenodo.24869281](https://doi.org/10.5281/zenodo.24869281)
- DOI, version 0.1.2: [10.5281/zenodo.24869282](https://doi.org/10.5281/zenodo.24869282)
