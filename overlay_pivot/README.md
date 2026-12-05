<!-- Copyright (C) 2026 Junpin Moon; SPDX-License-Identifier: GPL-2.0-or-later -->
# Overlay Pivot 0.1.2

Group Stats pivot tables, plus grouping by an overlapping polygon layer in the
same window: each feature counted once, with its assignment reason recorded and
the totals reconciled. Suitable for land use, census, utilities and flood zones.
This experimental, independently maintained fork is not an official or endorsed
Group Stats release. See NOTICE.md and LICENSE.

## Quick start — five steps

1. In QGIS, choose Plugins → Manage and Install Plugins → Install from ZIP and
   select `overlay_pivot-0.1.2.zip`. This build does not install itself.
2. Load the `buildings` and `zones` layers from the accompanying
   `examples/overlay_cases.gpkg` (EPSG:27700), then open Vector → Overlay Pivot.
3. Choose `buildings` as input; in the spatial dock choose `zones`, `group_name`,
   `rank`, business ID `business_id`, and area CRS EPSG:27700. Choose Largest
   overlap area (or another rule).
4. Press Add spatial group to rows, then the original Calculate button. A default
   count is inserted only when Values is empty. Inspect the pivot, record table,
   and `Input 11 = assigned 7 + unassigned 4` for largest overlap. Existing fields
   may be combined with the overlay dimension; it can instead be put in columns.
5. Set decimal `,` and delimiter `;`. Export the pivot using the original Data
   menu, or save records as CSV / a new GeoPackage using the dock buttons. Keep
   each CSV together with its `.schema.json` sidecar for exact typed recovery.

## Assignment contract

- Spatial grouping requires polygon input and polygon zones; ordinary Group
  Stats remains available for other vector geometries.
- Input filter and Only selected apply to both assignment and pivot. A duplicate
  business ID is reported, never deduplicated: identity is the provider feature ID.
- Geometry is transformed into the explicitly selected projected area CRS.
  Areas are planar, in squared map units. Select a suitable local area CRS;
  merely being projected does not ensure low distortion. Geographic CRSs are rejected.
- Candidates have strictly positive intersection area. Boundary-only contact is
  excluded. Largest-area ties use `isclose(rel_tol=1e-9, abs_tol=1e-9)` in area
  units. Highest/lowest ties use exact numeric equality. All ties remain unassigned.
- Highest/lowest compares finite non-NULL numeric values among overlapping zones.
  If none is eligible, status is `no_overlap`, with reason
  `no_non_null_numeric_candidate`; candidate_count still reports actual overlaps.
- Centroid means the true centroid, strictly inside its own polygon and one zone.
  A centroid outside/on its own boundary gives `centroid_outside`; a centroid on
  a zone boundary is not inside. Multiple containing zones give `tie`.
- Invalid inputs receive `invalid_geometry`. Invalid zones conservatively flag
  inputs whose envelopes intersect them; zones with no usable geometry abort the
  run. No geometry is silently repaired. A transform/intersection error aborts.
- Group NULL is allowed for an assigned zone and has a distinct pivot bucket.
  NULL group/rank counts describe valid zones; NULL ID counts describe scoped inputs.
  Non-finite ranking numbers are treated as ineligible NULL values.
- `overlap_area` is the selected zone's intersection area, or the maximum tied
  winner area for `tie`, or zero if there is no winner. `candidate_count` is the
  number of positive-area candidates, before numeric/centroid qualification;
  invalid geometries have zero candidates because intersection is not performed.
- Every scoped feature gets one record. Reconciliation is about feature counts,
  independent of the chosen pivot statistic. Upstream exclusion of NULL aggregate
  values remains in effect; a sum/count of a nullable attribute need not count
  all features. The default geometry count includes all scoped features.
- Changing data, selection, filter or spatial controls clears results and disables
  record saving until recalculation. Reopening the plugin refreshes layer lists.

## Records and CSV

Records include provider ID, diagnostic business ID, assigned zone provider ID,
group value, rule, overlap area, candidate count, status, reason, duplicate/NULL
flags and area CRS. GeoPackage output keeps the input geometry/attributes and
adds `op_` fields (extra prefixes resolve name collisions). Existing GeoPackages
are never overwritten. The original business ID field retains its original type;
the extra `op_source_id` diagnostic field is textual.

CSV uses raw integers/floats, not localized display labels, encoded as UTF-8.
Choose dot/comma decimal and semicolon/comma/tab delimiter; decimal and delimiter
must differ. NULL is `\N`, empty text is empty, and zero is numeric zero. Literal
backslashes are doubled. The sidecar records each cell's type, preserving numeric
text such as `001` and mixed pivot headers. `csv_export.read_csv(path)` restores
types; a general CSV importer must be told the delimiter/decimal and NULL token.
Clipboard copy is tab-delimited using the selected decimal convention and NULL
token, without a sidecar. Quoting handles delimiters, quotes and embedded newlines.

## Compatibility and limits

No external Python dependencies beyond QGIS/Qt and the standard library.
Tested headlessly on QGIS 3.44.10 / Qt5. QGIS 4 / Qt6 has static checks only;
the declared upstream compatibility range is not a runtime certification.
The inherited French/Italian translations and icon resources are retained;
new spatial controls are currently English. No profile installation or settings
writes to the normal user profile are performed by the build/test workflow; test settings are isolated in the work directory. No upload, account or API is used.
Large layers are processed synchronously and retained in memory; performance on
production-scale layers has not been measured. No interactive ZIP-install or
desktop layout test was performed by the build agent.

## Reproduce

See the repository root README.md and tests/README.md for portable test commands.
