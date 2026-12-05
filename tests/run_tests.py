# Copyright (C) 2026 Junpin Moon
# SPDX-License-Identifier: GPL-2.0-or-later
import csv
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import traceback
import unittest.mock as mock

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(os.environ.get("OVERLAY_PIVOT_TEST_WORK", str(ROOT.parent / "test-output"))).resolve()
WORK.mkdir(parents=True, exist_ok=True)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QGIS_CUSTOM_CONFIG_PATH"] = str(WORK / "profile")
sys.dont_write_bytecode = True
sys.path.insert(0, os.environ.get("OVERLAY_PIVOT_TEST_SOURCE", str(WORK / "package")))
from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsProject,
                       QgsVectorLayer, QgsFeature, QgsGeometry, QgsCoordinateTransform,
                       QgsVectorFileWriter, Qgis)
from qgis.PyQt.QtCore import QModelIndex, Qt, QLocale, QSettings
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(WORK / "settings"))
app = QgsApplication([], False, str(WORK / "profile"))
app.initQgis()
from create_data import create, make_layer, rectangle
from overlay_pivot.spatial import assign, clean
from overlay_pivot.csv_export import write_csv, read_csv
from overlay_pivot.overlay_dialog import OverlayPivotDialog
from overlay_pivot import classFactory

LOG = []
CASES = []
ROUNDTRIP = {}
def check(name, action):
    try:
        action()
        LOG.append("PASS " + name)
    except Exception:
        LOG.append("FAIL " + name + "\n" + traceback.format_exc())
    print(LOG[-1], flush=True)


expected_path = ROOT / "tests" / "expected.csv"
expected_hash = hashlib.sha256(expected_path.read_bytes()).hexdigest()
expected = list(csv.DictReader(expected_path.open(encoding="utf-8", newline="")))
data_path = create(WORK / "data" / "overlay_cases.gpkg")
source = QgsVectorLayer(str(data_path)+"|layername=buildings", "buildings", "ogr")
zones = QgsVectorLayer(str(data_path)+"|layername=zones", "zones", "ogr")
assert source.isValid() and zones.isValid()
QgsProject.instance().setCrs(source.crs())
QgsProject.instance().addMapLayer(source)
QgsProject.instance().addMapLayer(zones)
features = {f.id(): f for f in source.getFeatures()}
zone_codes = {f.id(): f["zone_code"] for f in zones.getFeatures()}
results = {}


def spatial_cases():
    for rule in ("largest", "highest", "lowest", "centroid"):
        records, summary = assign(source, zones, "group_name", rule, source.crs(), "rank", "business_id")
        results[rule] = (records, summary)
        by_case = {features[r["feature_id"]]["case_name"]: r for r in records}
        assert summary["input"] == 11
        assert summary["input"] == summary["assigned"] + summary["unassigned"]
        assert summary["duplicate_ids"] == {"dup": 2}
        assert summary["null_ids"] == 1
        assert summary["null_zone_values"] == 1
        assert summary["null_rank_values"] == 1
        for exp in expected:
            rec = by_case[exp["case"]]
            actual_zone = zone_codes.get(rec["zone_id"], "")
            passed = rec["status"] == exp[rule] and actual_zone == exp[rule+"_zone"]
            if rule == "largest":
                passed &= abs(rec["overlap_area"]-float(exp["largest_area"])) < 1e-7
            passed &= rec["candidate_count"] == int(exp["candidates"])
            CASES.append(dict(case=exp["case"], rule=rule, expected=exp[rule]+":"+exp[rule+"_zone"],
                              actual=rec["status"]+":"+str(actual_zone), area=rec["overlap_area"],
                              candidates=rec["candidate_count"], passed=bool(passed)))
        assert all(c["passed"] for c in CASES), [c for c in CASES if not c["passed"]]


check("44 hand-authored spatial cases and reconciliation", spatial_cases)


def edge_cases():
    # Different layer CRS is transformed to the declared projected area CRS.
    geo = QgsVectorLayer("Polygon?crs=EPSG:4326", "reprojected", "memory")
    geo.dataProvider().addAttributes(list(zones.fields()))
    geo.updateFields()
    transform = QgsCoordinateTransform(zones.crs(), geo.crs(), QgsProject.instance())
    converted = []
    for f in zones.getFeatures():
        g = QgsGeometry(f.geometry()); g.transform(transform)
        f.setGeometry(g); converted.append(f)
    geo.dataProvider().addFeatures(converted)
    # Avoid numerical tie fixtures here; validate an unambiguous transformed assignment.
    target = [f for f in source.getFeatures() if f["case_name"] == "duplicate_a"]
    rr, _ = assign(source, geo, "group_name", "largest", source.crs(), features=target)
    assert rr[0]["status"] == "assigned" and rr[0]["zone_value"] == "Low"
    try:
        assign(source, zones, "group_name", "largest", QgsCoordinateReferenceSystem("EPSG:4326"))
        raise AssertionError("geographic CRS accepted")
    except ValueError:
        pass
    bad = make_layer("bad", "field=group_name:string", [(["bad"], "POLYGON ((0 0,7 10,0 10,7 0,0 0))")])
    rr, ss = assign(source, bad, "group_name", "largest", source.crs())
    assert ss["invalid_zone_ids"]
    assert rr[0]["status"] == "invalid_geometry"
    assert rr[2]["status"] == "no_overlap"
    # No features is a valid reconciled empty result.
    rr, ss = assign(source, zones, "group_name", "largest", source.crs(), features=[])
    assert rr == [] and ss["input"] == 0


check("CRS transform, geographic rejection, invalid overlay, empty subset", edge_cases)


def export_roundtrip():
    records, _ = results["largest"]
    rows = [list(records[0])] + [list(r.values()) for r in records]
    rows += [[None, 0, 0.0, "", "\\N", "한글;인용\"\n줄", 1.23456789012345, -1.25, "001", True]]
    path = WORK / "records_comma.csv"
    write_csv(path, rows, ",", ";")
    reread = read_csv(path)
    assert reread == rows
    original_area = sum(r["overlap_area"] for r in records)
    column = list(records[0]).index("overlap_area")
    assert sum(r[column] for r in reread[1:-1]) == original_area
    assert sum(v is None for row in rows for v in row) == sum(v is None for row in reread for v in row)
    ROUNDTRIP.update(record_count_before=len(records), record_count_after=len(reread)-2,
                     area_sum_before=original_area, area_sum_after=sum(r[column] for r in reread[1:-1]),
                     null_cells_before=sum(v is None for row in rows for v in row),
                     null_cells_after=sum(v is None for row in reread for v in row))
    assert "1,23456789012345" in path.read_text(encoding="utf-8")
    for decimal, delimiter in ((".", ","), (".", "\t"), (",", "\t")):
        p = WORK / "alternate.csv"
        write_csv(p, rows, decimal, delimiter)
        assert read_csv(p) == rows


check("UTF-8 decimal-comma semicolon typed CSV counts/sums/NULL round trip", export_roundtrip)


dialog = None
def dialog_flow():
    global dialog
    dialog = OverlayPivotDialog()
    dialog.setLayers([(source.name(), source.id()), (zones.name(), zones.id())])
    dialog.ui.layer.setCurrentIndex(dialog.ui.layer.findData(source.id()))
    dialog.zone_layer.setCurrentIndex(dialog.zone_layer.findData(zones.id()))
    dialog.group_field.setCurrentText("group_name")
    dialog.rank_field.setCurrentText("rank")
    dialog.id_field.setCurrentIndex(dialog.id_field.findData("business_id"))
    dialog.analysis_crs.setCrs(source.crs())
    dialog.add_dimension(dialog.tm2)
    with mock.patch("overlay_pivot.overlay_dialog.QMessageBox.warning") as warning:
        dialog.showScore()
        assert not warning.called, warning.call_args
    assert dialog.summary["input"] == 11
    assert sum(cell[0] for row in dialog.tm5._data for cell in row) == 11
    ids = [fid for row in dialog.tm5._data for cell in row for fid in cell[1]]
    assert len(ids) == len(set(ids)) == 11
    assert dialog.record_table.model().rowCount() == 11
    # The same dimension works in columns, and every rule reaches the pivot.
    dialog.add_dimension(dialog.tm3)
    for rule in ("largest", "highest", "lowest", "centroid"):
        dialog.rule.setCurrentIndex(dialog.rule.findData(rule))
        dialog.showScore()
        assert dialog.summary == results[rule][1]
        assert sum(cell[0] for row in dialog.tm5._data for cell in row) == 11
    dialog.rule.setCurrentIndex(dialog.rule.findData("largest"))
    dialog.add_dimension(dialog.tm2)
    # Actual pivot numeric export, after sorting, independent of display locale.
    dialog.tm4.removeRows(0, dialog.tm4.rowCount(), QModelIndex())
    dialog.tm4.insertRows(0, 2, QModelIndex(), [("countAttributes", "amount", source.fields().indexFromName("amount")), ("calculations", "sum", 1)])
    QLocale.setDefault(QLocale("de_DE"))
    dialog.showScore()
    assert abs(sum(cell[0] for row in dialog.tm5._data for cell in row)-24.5) < 1e-9
    rows, ok = dialog.downloadDataFromTheTable()
    assert ok and any(isinstance(v, float) for row in rows for v in row)
    p = WORK / "pivot_comma.csv"
    write_csv(p, rows, ",", ";")
    assert read_csv(p) == rows
    ROUNDTRIP["pivot_sum_before"] = sum(cell[0] for row in dialog.tm5._data for cell in row)
    ROUNDTRIP["pivot_sum_after"] = sum(v for row in read_csv(p) for v in row if isinstance(v, (int, float)))
    assert ROUNDTRIP["pivot_sum_before"] == ROUNDTRIP["pivot_sum_after"]
    dialog.decimal.setCurrentText(",")
    with mock.patch("overlay_pivot.overlay_dialog.QFileDialog.getSaveFileName", return_value=(str(WORK / "menu_export.csv"), "CSV")):
        dialog.saveFileData(rows)
    assert read_csv(WORK / "menu_export.csv") == rows
    # Selection, map feature ids, clipboard and filter stay integrated.
    dialog.ui.result.selectAll()
    selected, ok = dialog.downloadDataFromTheTable(False, False)
    assert ok and selected == rows
    dialog.decimal.setCurrentText(",")
    text, ok = dialog.downloadDataFromTheTable(True, True)
    assert ok and "3,75" in text
    dialog.iface = mock.Mock()
    dialog.showOnMap()
    assert dialog.iface.mapCanvas().zoomToSelected.called
    source.removeSelection()
    dialog.ui._filter.setPlainText('"case_name" = \'overlap\'')
    dialog.showScore()
    assert dialog.summary["input"] == 1
    source.selectByIds([next(fid for fid, f in features.items() if f["case_name"] == "outside")])
    dialog.ui.onlySelected.setChecked(True)
    dialog.showScore()
    assert dialog.summary["input"] == 0
    dialog.ui.onlySelected.setChecked(False)
    source.removeSelection()
    dialog.ui._filter.setPlainText("")
    dialog.showScore()
    # New layer includes every original feature and retains original attributes.
    layer = dialog.assignment_layer()
    assert layer.featureCount() == 11
    assert layer.fields().indexFromName("op_status") >= 0
    path = WORK / "data" / "assignments.gpkg"
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName, options.layerName = "GPKG", "assignments"
    assert QgsVectorFileWriter.writeAsVectorFormatV3(layer, str(path), QgsProject.instance().transformContext(), options)[0] == QgsVectorFileWriter.WriterError.NoError
    saved = QgsVectorLayer(str(path)+"|layername=assignments", "saved", "ogr")
    assert saved.isValid() and saved.featureCount() == 11
    assert sum(clean(f["op_zone_value"]) is None for f in saved.getFeatures()) == 5
    # Editing source or changing the rule disables stale record exports.
    source.startEditing()
    first = next(source.getFeatures())
    source.changeAttributeValue(first.id(), source.fields().indexFromName("amount"), 9.0)
    assert not dialog.records and not dialog.record_csv.isEnabled()
    source.rollBack()


check("same-window pivot integration, raw export, selection/filter, GeoPackage and stale invalidation", dialog_flow)


def lifecycle():
    iface = mock.Mock()
    iface.mainWindow.return_value = None
    plugin = classFactory(iface)
    plugin.initGui()
    plugin.run()
    assert isinstance(plugin.dlg, OverlayPivotDialog)
    plugin.run()
    plugin.unload()
    assert plugin.dlg is None


check("classFactory, menu registration, reopen and unload", lifecycle)


def upstream_suite():
    QgsProject.instance().removeAllMapLayers()
    # Run the upstream Qt5/Qt6-compatible suite without installing nose or mock.
    # Original source stays unchanged: alias its historical package and mock imports.
    import overlay_pivot
    import overlay_pivot.GroupStatsDialog as original_dialog
    import overlay_pivot.groupstats as plugin_module
    sys.modules["GroupStats"] = overlay_pivot
    sys.modules["GroupStats.groupstats"] = plugin_module
    sys.modules["mock"] = mock
    path = ROOT / "tests" / "test_groupstats_QT5_and_QT6.py"
    spec = importlib.util.spec_from_file_location("upstream_tests", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    names = sorted(n for n in dir(module.TestGroupStats) if n.startswith("test_"))
    failures = []
    for name in names:
        test = module.TestGroupStats()
        try:
            # Exercise the actual fork dialog. Only legacy CSV adapters are restored
            # because upstream assertions mock the old file dialog and string format.
            # New numeric export and file round trips are tested separately above.
            with mock.patch.object(OverlayPivotDialog, "saveFileData", original_dialog.GroupStatsDialog.saveFileData), mock.patch.object(OverlayPivotDialog, "downloadDataFromTheTable", original_dialog.GroupStatsDialog.downloadDataFromTheTable):
                test.setUp()
                getattr(test, name)()
        except Exception:
            failures.append(name + ": " + traceback.format_exc())
        finally:
            test.tearDown()
    LOG.append("UPSTREAM {} tests, {} failures".format(len(names), len(failures)))
    assert not failures, "\n".join(failures)


check("upstream Qt5/Qt6-compatible regression suite", upstream_suite)
if dialog:
    dialog.close()
summary = dict(qgis=Qgis.QGIS_VERSION, expected_sha256_before=expected_hash,
               plugin_source=os.environ.get("OVERLAY_PIVOT_TEST_SOURCE", str(WORK / "package")),
               expected_sha256_after=hashlib.sha256(expected_path.read_bytes()).hexdigest(),
               cases=CASES, summaries={k: v[1] for k, v in results.items()},
               roundtrip=ROUNDTRIP,
               checks=LOG, failed=sum(line.startswith("FAIL") for line in LOG))
(WORK / "results.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
(WORK / "results.txt").write_text("QGIS " + Qgis.QGIS_VERSION + "\n" + "\n".join(LOG) + "\n", encoding="utf-8")
print("RESULT {} checks failed".format(summary["failed"]), flush=True)
# QGIS provider shutdown order on Windows can crash after successful test completion.
# The runner exits only after durable logs are written; it owns no live QGIS profile.
sys.stdout.flush()
os._exit(1 if summary["failed"] else 0)
