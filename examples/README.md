# Synthetic polygon cases

`overlay_cases.gpkg` contains `buildings` (11 input polygons) and `zones` (8 polygons), in EPSG:27700. These are artificial, hand-computable geometries, translated to grid coordinates; they do not describe real buildings or people. Category text includes Korean words for residential and commercial to exercise Unicode export.

Select `group_name` for grouping, `rank` for numeric ranking, and `business_id` as the diagnostic ID. Provider feature IDs remain the record identity, so duplicate or missing business IDs never remove features.

| Case | What it tests | Largest overlap | True centroid |
|---|---|---|---|
| overlap | A overlaps 8 square units, B overlaps 10; centroid is on A's boundary and inside B | assigned B, area 10 | assigned B |
| touch | Boundary contact only, no positive-area intersection | no_overlap | no_overlap |
| concave | U-shaped input; true centroid lies outside the input in its notch | assigned C, area 52 | centroid_outside |
| tie | Two identical zones, with equal rank and overlap | tie | tie |
| null_value | NULL group and rank, and NULL amount | assigned N, area 4 | assigned N |
| invalid | Self-crossing bow-tie input is not repaired | invalid_geometry | invalid_geometry |
| duplicate_a | First occurrence of business ID `dup` | assigned A, area 1 | assigned A |
| duplicate_b | Second occurrence of `dup` is a separate feature | assigned A, area 1 | assigned A |
| outside | Input lies outside every zone | no_overlap | no_overlap |
| null_id | NULL business ID still receives a record | assigned A, area 1 | assigned A |
| empty_value | Empty grouping text and numeric zero differ from NULL | assigned E, area 4 | assigned E |

Largest-overlap reconciliation: **Input 11 = 7 assigned + 4 not assigned** (tie 1, no overlap 2, invalid geometry 1).

True-centroid reconciliation: **Input 11 = 6 assigned + 5 not assigned** (tie 1, no overlap 2, invalid geometry 1, centroid outside 1).

Highest and lowest numeric rank each give **6 assigned + 5 not assigned**. The overlap case chooses B for highest and A for lowest. The NULL-rank case has no eligible numeric candidate and is `no_overlap` with reason `no_non_null_numeric_candidate`. All four rules and expected areas/candidate counts are listed in [`../tests/expected.csv`](../tests/expected.csv).
