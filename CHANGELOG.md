<!-- Copyright (C) 2026 Junpin Moon; SPDX-License-Identifier: GPL-2.0-or-later -->
# Changelog

## 0.1.4 — 2026-12-06

- Remove an unused pickle call left in the upstream drag-and-drop code.
- Replace two internal asserts with explicit checks that stay active in optimised Python.
- Drop the deprecated supportsQt6 metadata flag; QGIS 4 range stays qgisMaximumVersion=4.99.

## 0.1.3 — 2026-12-06

- Add a contact email to the plugin metadata for the QGIS plugin repository. No code or behaviour changes.

## 0.1.2 — 2026-12-06

- Fit the dialog to 1280x800 with scrollable settings and a pivot/records splitter.
- Explain assignment and CSV controls in plain language; retain audit codes with tooltips.
- Label empty text and missing values distinctly; order spatial groups on both axes.
- Show full field names in tooltips. Assignment and calculation logic are unchanged.

## 0.1.1 — 2026-12-06

- Isolate Qt resource prefix as /plugins/overlay_pivot and regenerate with QGIS pyrcc5.
- Isolate drag MIME types to prevent cross-plugin field-index drops.
- Verify both plugins together, resource cleanup, and offscreen dialog captures.

## 0.1.0 — 2026-12-05

- Fork Group Stats at d789d4a68963342407230df81a191e8db0ea2cb3; preserve GPL and credits.
- Add a polygon overlay grouping dimension to the original pivot window.
- Assign by largest overlap, highest/lowest numeric value, or true centroid.
- Keep ties unassigned; exclude touches; flag invalid geometry and outside centroids.
- Show per-feature records, duplicate/NULL diagnostics and reconciled status totals.
- Save records as CSV or a new GeoPackage with original geometry and attributes.
- Export raw numbers as UTF-8 CSV with decimal/delimiter controls and typed sidecar.
- Use scoped Qt enums and a Qt5/Qt6 QAction import fallback. QGIS 4 runtime unverified.

Upstream release history remains in metadata.txt.
