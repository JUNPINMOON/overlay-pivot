# Copyright (C) 2026 Junpin Moon
# SPDX-License-Identifier: GPL-2.0-or-later
"""One record per provider feature id; planar area in an explicit projected CRS."""
from collections import Counter
import math

from qgis.core import (QgsCoordinateTransform, QgsFeature, QgsGeometry,
                       QgsProject, QgsSpatialIndex, QgsWkbTypes)
from qgis.PyQt.QtCore import QVariant

RULES = ("largest", "highest", "lowest", "centroid")
STATUSES = ("assigned", "tie", "no_overlap", "invalid_geometry", "centroid_outside")


def clean(value):
    if value is None or (isinstance(value, QVariant) and value.isNull()):
        return None
    return value.value() if isinstance(value, QVariant) else value


def transformed(geometry, transform):
    result = QgsGeometry(geometry)
    if transform:
        result.transform(transform)
    return result


def assign(source, zones, group_field, rule, analysis_crs, rank_field=None,
           id_field=None, features=None):
    """NULL ranks are ineligible; exact rank ties and near-equal areas stay unassigned.

    Invalid zones whose envelopes intersect an input envelope make that input
    invalid_geometry. A zone without a usable envelope aborts the run.
    """
    if rule not in RULES:
        raise ValueError("Unknown assignment rule")
    if not analysis_crs.isValid() or analysis_crs.isGeographic():
        raise ValueError("Choose a valid projected analysis CRS (not degrees).")
    for layer in (source, zones):
        if not layer or not layer.isValid() or not layer.crs().isValid():
            raise ValueError("Both layers need a valid CRS.")
        if layer.geometryType() != QgsWkbTypes.PolygonGeometry:
            raise ValueError("Spatial grouping v1 requires polygon input and polygon zones.")
    if zones.fields().indexFromName(group_field) < 0:
        raise ValueError("Choose a grouping field.")
    if id_field and source.fields().indexFromName(id_field) < 0:
        raise ValueError("Input ID field no longer exists.")
    if rule in ("highest", "lowest"):
        idx = zones.fields().indexFromName(rank_field or "")
        if idx < 0 or not zones.fields()[idx].isNumeric():
            raise ValueError("Highest/lowest requires a numeric ranking field.")
    context = QgsProject.instance().transformContext()
    st = QgsCoordinateTransform(source.crs(), analysis_crs, context)
    zt = QgsCoordinateTransform(zones.crs(), analysis_crs, context)
    index, zone_map, invalid = QgsSpatialIndex(), {}, []
    null_groups = null_ranks = 0
    for zone in zones.getFeatures():
        g = transformed(zone.geometry(), zt)
        if g.isNull() or g.isEmpty():
            raise ValueError("Zone {} has no usable geometry; fix it before assigning.".format(zone.id()))
        if not g.isGeosValid():
            invalid.append((zone.id(), g.boundingBox()))
            continue
        value = clean(zone[group_field])
        rank = clean(zone[rank_field]) if rank_field else None
        if isinstance(rank, (int, float)) and not math.isfinite(rank):
            rank = None
        null_groups += value is None
        null_ranks += rank is None if rank_field else 0
        indexed = QgsFeature(zone)
        indexed.setGeometry(g)
        index.addFeature(indexed)
        zone_map[zone.id()] = (g, value, rank)
    inputs = list(source.getFeatures()) if features is None else list(features)
    ids = [clean(f[id_field]) if id_field else f.id() for f in inputs]
    counts = Counter(v for v in ids if v is not None)
    duplicate_ids = {str(k): v for k, v in counts.items() if v > 1}
    records = []
    for feature, source_id in zip(inputs, ids):
        rec = dict(feature_id=feature.id(), source_id=source_id, zone_id=None,
                   zone_value=None, rule=rule, overlap_area=0.0, candidate_count=0,
                   status="no_overlap", reason="no_positive_area_overlap",
                   duplicate_id=source_id is not None and counts[source_id] > 1,
                   null_id=source_id is None, null_candidates=0,
                   analysis_crs=analysis_crs.authid() or analysis_crs.toWkt())
        records.append(rec)
        g = transformed(feature.geometry(), st)
        if g.isNull() or g.isEmpty() or not g.isGeosValid():
            rec.update(status="invalid_geometry", reason="invalid_input_geometry")
            continue
        bad = [fid for fid, box in invalid if box.intersects(g.boundingBox())]
        if bad:
            rec.update(status="invalid_geometry", reason="invalid_zone_candidates:" + ",".join(map(str, bad)))
            continue
        candidates = []
        for zid in sorted(index.intersects(g.boundingBox())):
            zg, value, rank = zone_map[zid]
            intersection = g.intersection(zg)
            if intersection.lastError():
                raise ValueError("Intersection failed for input {}: {}".format(feature.id(), intersection.lastError()))
            area = intersection.area()
            if area > 0:
                candidates.append((zid, value, rank, area, zg))
        rec["candidate_count"] = len(candidates)
        rec["null_candidates"] = sum(c[2] is None for c in candidates) if rank_field else 0
        if rule == "centroid":
            centroid = g.centroid()
            if not g.contains(centroid):
                rec.update(status="centroid_outside", reason="true_centroid_not_strictly_inside_input")
                continue
            winners = [c for c in candidates if c[4].contains(centroid)]
            if not winners:
                rec["reason"] = "centroid_not_strictly_inside_any_zone"
        elif rule == "largest":
            best = max((c[3] for c in candidates), default=None)
            winners = [c for c in candidates if math.isclose(c[3], best, rel_tol=1e-9, abs_tol=1e-9)]
        else:
            eligible = [c for c in candidates if c[2] is not None]
            best = (max if rule == "highest" else min)((c[2] for c in eligible), default=None)
            winners = [c for c in eligible if c[2] == best]
            if candidates and not eligible:
                rec["reason"] = "no_non_null_numeric_candidate"
        if len(winners) > 1:
            rec.update(status="tie", reason="multiple_winners_no_assignment",
                       overlap_area=max(c[3] for c in winners))
        elif len(winners) == 1:
            zid, value, rank, area, _ = winners[0]
            rec.update(zone_id=zid, zone_value=value, overlap_area=area,
                       status="assigned", reason="unique_winner")
    totals = Counter(r["status"] for r in records)
    summary = dict(input=len(inputs), assigned=totals["assigned"],
                   unassigned=len(inputs)-totals["assigned"],
                   by_status={s: totals[s] for s in STATUSES},
                   duplicate_ids=duplicate_ids,
                   duplicate_features=sum(r["duplicate_id"] for r in records),
                   null_ids=sum(v is None for v in ids),
                   null_zone_values=null_groups, null_rank_values=null_ranks,
                   invalid_zone_ids=[fid for fid, _ in invalid],
                   assigned_null_values=sum(r["status"] == "assigned" and r["zone_value"] is None for r in records),
                   analysis_crs=analysis_crs.authid() or analysis_crs.toWkt())
    if summary["input"] != sum(totals.values()):
        raise RuntimeError("Reconciliation failed: status totals do not add up to the input count.")
    if len({r["feature_id"] for r in records}) != len(records):
        raise RuntimeError("Reconciliation failed: duplicate internal feature records.")
    return records, summary
