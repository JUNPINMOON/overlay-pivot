# Copyright (C) 2026 Junpin Moon
# SPDX-License-Identifier: GPL-2.0-or-later
"""Synthetic EPSG:27700 geometry; expected.csv was authored before execution."""
from pathlib import Path
from qgis.core import (QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer,
                       QgsVectorFileWriter)


def rectangle(x1, y1, x2, y2):
    return "POLYGON (({0} {1}, {2} {1}, {2} {3}, {0} {3}, {0} {1}))".format(x1, y1, x2, y2)


def make_layer(name, fields, rows):
    layer = QgsVectorLayer("Polygon?crs=EPSG:27700&" + fields, name, "memory")
    features = []
    for attributes, wkt in rows:
        f = QgsFeature(layer.fields())
        f.setAttributes(attributes)
        g = QgsGeometry.fromWkt(wkt)
        # Translate tiny hand-computable coordinates into the British National Grid.
        g.translate(400000, 300000)
        f.setGeometry(g)
        features.append(f)
    assert layer.dataProvider().addFeatures(features)[0]
    layer.updateExtents()
    return layer


def create(path):
    source = make_layer("buildings", "field=case_name:string&field=business_id:string&field=amount:double&field=category:string", [
        (["overlap", "one", 1.25, "주거"], rectangle(5, 2, 9, 6)),
        (["touch", "two", 0.0, "상업"], rectangle(10, 2, 12, 4)),
        (["concave", "three", 2.5, "주거"], "POLYGON ((20 0,30 0,30 10,28 10,28 2,22 2,22 10,20 10,20 0))"),
        (["tie", "four", 3.0, ""], rectangle(42, 2, 44, 4)),
        (["null_value", "five", None, "NULL"], rectangle(62, 2, 64, 4)),
        (["invalid", "six", 4.0, "주거"], "POLYGON ((82 2,86 6,82 6,86 2,82 2))"),
        (["duplicate_a", "dup", 5.25, "상업"], rectangle(1, 1, 2, 2)),
        (["duplicate_b", "dup", -1.5, "상업"], rectangle(3, 1, 4, 2)),
        (["outside", "nine", 10.0, "주거"], rectangle(100, 0, 102, 2)),
        (["null_id", None, None, None], rectangle(1, 5, 2, 6)),
        (["empty_value", "eleven", 0.0, ""], rectangle(122, 2, 124, 4)),
    ])
    zones = make_layer("zones", "field=zone_code:string&field=group_name:string&field=rank:double", [
        (["A", "Low", 1.0], rectangle(0, 0, 7, 10)),
        (["B", "High", 5.0], rectangle(6.5, 0, 10, 10)),
        (["C", "Concave zone", 2.0], rectangle(19, -1, 31, 11)),
        (["T1", "Tie 1", 7.0], rectangle(40, 0, 46, 6)),
        (["T2", "Tie 2", 7.0], rectangle(40, 0, 46, 6)),
        (["N", None, None], rectangle(60, 0, 66, 6)),
        (["I", "Invalid input zone", 3.0], rectangle(80, 0, 88, 8)),
        (["E", "", 0.0], rectangle(120, 0, 126, 6)),
    ])
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    for i, layer in enumerate((source, zones)):
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName, options.layerName = "GPKG", layer.name()
        options.actionOnExistingFile = (QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteFile if i == 0
                                       else QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer)
        result = QgsVectorFileWriter.writeAsVectorFormatV3(layer, str(path), QgsProject.instance().transformContext(), options)
        assert result[0] == QgsVectorFileWriter.WriterError.NoError, result
    return path
