# Copyright (C) 2026 Junpin Moon
# SPDX-License-Identifier: GPL-2.0-or-later
"""Spatial controls alongside the original Group Stats pivot table."""
import json

from qgis.PyQt.QtCore import QModelIndex, QMetaType, Qt
from qgis.PyQt.QtGui import QStandardItem, QStandardItemModel
from qgis.PyQt.QtWidgets import (QComboBox, QDockWidget, QFileDialog, QGridLayout,
                                QLabel, QMessageBox, QPushButton, QTableView, QWidget,
                                QScrollArea, QSizePolicy, QSplitter, QVBoxLayout)
from qgis.core import (QgsFeature, QgsFeatureRequest, QgsField, QgsProject,
                       QgsUnitTypes, QgsVectorFileWriter, QgsVectorLayer, QgsWkbTypes)
from qgis.gui import QgsProjectionSelectionWidget

from .GroupStatsDialog import GroupStatsDialog
from .csv_export import serialize, write_csv
from .spatial import assign, clean


UNASSIGNED_ORDER = ('tie', 'no_overlap', 'centroid_outside', 'invalid_geometry')
REASON_TEXT = {
    'unique_winner': 'One zone is the best match; this feature is assigned to it.',
    'multiple_winners_no_assignment': 'Two or more zones are equally good; no zone assigned.',
    'no_positive_area_overlap': 'No zone overlaps this feature with a positive area; no zone assigned.',
    'invalid_input_geometry': 'This feature has missing or invalid geometry; no zone assigned.',
    'true_centroid_not_strictly_inside_input': 'The true centroid is outside or on the edge of this feature; no zone assigned.',
    'centroid_not_strictly_inside_any_zone': 'No overlapping zone strictly contains the centroid; no zone assigned.',
    'no_non_null_numeric_candidate': 'Overlapping zones have no usable numeric ranking value; no zone assigned.',
}


def reason_text(record):
    reason = record['reason']
    if reason.startswith('invalid_zone_candidates:'):
        return 'A possible zone has invalid geometry; no zone assigned. Zone IDs: ' + reason.split(':', 1)[1]
    return REASON_TEXT.get(reason, reason)


def overlay_label(key):
    return {'assigned: ""': '(empty text)', 'assigned: null': '(no value)'}.get(key, key)


def overlay_sort_key(key):
    if key.startswith('assigned: '):
        # The raw JSON key is kept for grouping: NULL, empty text, zero and
        # literal strings such as "(no value)" must never become one group.
        return (0, overlay_label(key).casefold(), key)
    return (1, UNASSIGNED_ORDER.index(key.removeprefix('unassigned: ')), key)


class OverlayPivotDialog(GroupStatsDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Overlay Pivot")
        self.records, self.summary, self.by_fid = [], {}, {}
        self.source_snapshot = None
        self._layer_connections = []
        # Both docks can scroll independently of the two result tables.
        self.ui.controlPanel.setMinimumSize(302, 100)
        self.control_scroll = QScrollArea()
        self.control_scroll.setWidgetResizable(True)
        self.control_scroll.setWidget(self.ui.dockWidgetContents)
        self.ui.controlPanel.setWidget(self.control_scroll)
        self.ui.listHalf.setMinimumHeight(85)
        self.ui.listHalf.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        for view in (self.ui.rows, self.ui.columns, self.ui.values):
            view.setMinimumHeight(60)
        dock = self.spatial_dock = QDockWidget("Spatial grouping and export", self)
        dock.setObjectName('spatialDock')
        panel = QWidget(dock)
        layout = QGridLayout(panel)
        for col in range(3):
            layout.setColumnStretch(col, 1)
        self.zone_layer = QComboBox()
        self.group_field = QComboBox()
        self.rank_field = QComboBox()
        self.id_field = QComboBox()
        self.rule = QComboBox()
        for label, code in (("Largest overlap area", "largest"), ("Highest numeric value", "highest"),
                            ("Lowest numeric value", "lowest"), ("True centroid inside zone", "centroid")):
            self.rule.addItem(label, code)
        self.analysis_crs = QgsProjectionSelectionWidget()
        self.analysis_crs.setCrs(QgsProject.instance().crs())
        controls = [("Polygon zones", self.zone_layer), ("Group by field", self.group_field),
                    ("Assignment rule", self.rule), ("Numeric ranking field", self.rank_field),
                    ("Feature ID field (for the record)", self.id_field), ("Area CRS (projected)", self.analysis_crs)]
        for i, (label, widget) in enumerate(controls):
            row, col = divmod(i, 3)
            layout.addWidget(QLabel(label), row*2, col)
            layout.addWidget(widget, row*2+1, col)
            widget.setToolTip(label)
            widget.setObjectName(('zone_layer', 'group_field', 'rule', 'rank_field', 'id_field', 'analysis_crs')[i])
        self.id_field.setToolTip('Copy this field into the assignment record. Features are still counted by their provider feature ID.')
        row_button = QPushButton("Add spatial group to rows")
        col_button = QPushButton("Add spatial group to columns")
        run_button = QPushButton("Assign features to zones")
        row_button.clicked.connect(lambda: self.add_dimension(self.tm2))
        col_button.clicked.connect(lambda: self.add_dimension(self.tm3))
        run_button.clicked.connect(self.run_assignment)
        for i, button in enumerate((row_button, col_button, run_button)):
            layout.addWidget(button, 4, i)
        self.reconciliation = QLabel("Choose polygon layers and a projected area CRS. Each input feature is counted once.")
        self.reconciliation.setWordWrap(True)
        self.diagnostics = QLabel("Ties stay unassigned; boundary-only touches do not overlap. NULL is not zero.")
        self.diagnostics.setWordWrap(True)
        records_panel = QWidget()
        records_layout = QVBoxLayout(records_panel)
        records_layout.setContentsMargins(0, 0, 0, 0)
        records_layout.addWidget(self.reconciliation)
        records_layout.addWidget(self.diagnostics)
        self.record_table = QTableView()
        self.record_table.setMinimumHeight(110)
        records_layout.addWidget(self.record_table, 1)
        self.results_splitter = QSplitter(Qt.Orientation.Vertical)
        self.results_splitter.setObjectName('pivotRecordsSplitter')
        self.results_splitter.setChildrenCollapsible(False)
        self.results_splitter.setHandleWidth(8)
        self.ui.horizontalLayout.removeWidget(self.ui.result)
        self.ui.result.setMinimumHeight(80)
        self.results_splitter.addWidget(self.ui.result)
        self.results_splitter.addWidget(records_panel)
        self.results_splitter.setSizes([230, 290])
        self.results_splitter.handle(1).setToolTip('Drag up to show more records, or down to show more pivot rows.')
        self.ui.horizontalLayout.addWidget(self.results_splitter)
        self.decimal = QComboBox()
        self.decimal.addItems([".", ","])
        self.delimiter = QComboBox()
        for label, value in (("Semicolon ;", ";"), ("Comma ,", ","), ("Tab", "\t")):
            self.delimiter.addItem(label, value)
        csv_label = QLabel("CSV: decimal separator / column separator")
        csv_label.setWordWrap(True)
        csv_tip = ('CSV files use UTF-8 text. NULL (no value) is written as \\N; empty text stays empty. '
                   'The accompanying .schema.json file records value types so numbers, text and NULL can be read back correctly.')
        csv_label.setToolTip(csv_tip)
        self.decimal.setToolTip('Decimal separator for numbers. ' + csv_tip)
        self.delimiter.setToolTip('Separator between columns. ' + csv_tip)
        layout.addWidget(csv_label, 5, 0)
        layout.addWidget(self.decimal, 5, 1)
        layout.addWidget(self.delimiter, 5, 2)
        self.record_csv = QPushButton("Save records as CSV")
        self.record_gpkg = QPushButton("Save records as new GeoPackage")
        self.record_csv.clicked.connect(self.save_records_csv)
        self.record_gpkg.clicked.connect(self.save_records_gpkg)
        layout.addWidget(self.record_csv, 6, 0)
        layout.addWidget(self.record_gpkg, 6, 1)
        hint = QLabel("To save or copy the pivot table, use the Data menu.")
        hint.setWordWrap(True)
        layout.addWidget(hint, 6, 2)
        self.spatial_scroll = QScrollArea()
        self.spatial_scroll.setWidgetResizable(True)
        self.spatial_scroll.setWidget(panel)
        self.spatial_scroll.setMinimumHeight(70)
        self.spatial_scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        dock.setWidget(self.spatial_scroll)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
        self.ui.menuView.addAction(dock.toggleViewAction())
        self.resizeDocks([dock], [255], Qt.Orientation.Vertical)
        self.resizeDocks([self.ui.controlPanel], [360], Qt.Orientation.Horizontal)
        self.resize(1280, 760)
        self.zone_layer.currentIndexChanged.connect(self.refresh_zone_fields)
        for combo in (self.group_field, self.rank_field, self.id_field, self.rule):
            combo.currentIndexChanged.connect(self.invalidate)
        self.analysis_crs.crsChanged.connect(self.invalidate)
        self.ui.onlySelected.toggled.connect(self.invalidate)
        self.ui._filter.textChanged.connect(self.invalidate)
        self.invalidate()

    def invalidate(self, *args):
        self.records, self.summary, self.by_fid = [], {}, {}
        self.source_snapshot = None
        self.record_table.setModel(None)
        self.record_csv.setEnabled(False)
        self.record_gpkg.setEnabled(False)
        self.reconciliation.setText("Choose the layers and fields, then click Assign features to zones. Reassign after making changes.")
        self.diagnostics.setText("Area is planar in the selected projected CRS; ties receive no zone value.")
        self.ui.result.setModel(None)

    def source_layer(self):
        return QgsProject.instance().mapLayer(self.ui.layer.currentData())

    def setLayers(self, layers):
        super().setLayers(layers)
        selected = self.zone_layer.currentData()
        self.zone_layer.blockSignals(True)
        self.zone_layer.clear()
        for name, lid in layers:
            layer = QgsProject.instance().mapLayer(lid)
            if layer.geometryType() == QgsWkbTypes.PolygonGeometry:
                self.zone_layer.addItem(name, lid)
        self.zone_layer.setCurrentIndex(max(0, self.zone_layer.findData(selected)))
        self.zone_layer.blockSignals(False)
        self.refresh_zone_fields()
        self.refresh_ids()
        for signal in self._layer_connections:
            try:
                signal.disconnect(self.invalidate)
            except (TypeError, RuntimeError):
                pass
        self._layer_connections = []
        for _, lid in layers:
            layer = QgsProject.instance().mapLayer(lid)
            for name in ("dataChanged", "attributeValueChanged", "geometryChanged", "featureAdded",
                         "featureDeleted", "selectionChanged", "fieldsChanged", "crsChanged", "willBeDeleted"):
                signal = getattr(layer, name, None)
                if signal is not None:
                    signal.connect(self.invalidate)
                    self._layer_connections.append(signal)
        self.invalidate()

    def layerSelection(self, index):
        if QgsProject.instance().mapLayer(self.ui.layer.itemData(index)) is None:
            return
        super().layerSelection(index)
        if hasattr(self, "id_field"):
            self.refresh_ids()
            self.invalidate()

    def refresh_ids(self):
        previous = self.id_field.currentData()
        self.id_field.clear()
        self.id_field.addItem("Provider feature ID", None)
        layer = self.source_layer()
        if layer:
            for field in layer.fields():
                self.id_field.addItem(field.name(), field.name())
            self.id_field.setCurrentIndex(max(0, self.id_field.findData(previous)))
            if not self.analysis_crs.crs().isValid() or self.analysis_crs.crs().isGeographic():
                self.analysis_crs.setCrs(layer.crs())

    def refresh_zone_fields(self, *args):
        previous = self.group_field.currentText(), self.rank_field.currentText()
        self.group_field.clear()
        self.rank_field.clear()
        layer = QgsProject.instance().mapLayer(self.zone_layer.currentData())
        if layer:
            for field in layer.fields():
                self.group_field.addItem(field.name())
                if field.isNumeric():
                    self.rank_field.addItem(field.name())
        for combo, text in zip((self.group_field, self.rank_field), previous):
            combo.setCurrentIndex(max(0, combo.findText(text)))
        self.invalidate()

    def add_dimension(self, model):
        for target in (self.tm2, self.tm3):
            for i in range(len(target._data)-1, -1, -1):
                if target._data[i][0] == "overlay":
                    target.removeRows(i, 1, QModelIndex())
        name = "Overlay: " + self.group_field.currentText()
        model.insertRows(model.rowCount(), 1, QModelIndex(), [("overlay", name, -1)])
        if not self.tm4._data and not any(x[0] == "calculations" for x in self.tm2._data+self.tm3._data):
            self.tm4.insertRows(0, 2, QModelIndex(), [("geometry", "Area", 2), ("calculations", "count", 0)])
        self.invalidate()

    def compute_assignment(self):
        source = self.source_layer()
        zones = QgsProject.instance().mapLayer(self.zone_layer.currentData())
        if source is None or zones is None:
            raise ValueError("Select input and polygon overlay layers.")
        request = QgsFeatureRequest()
        expression = self.ui._filter.toPlainText()
        if expression:
            from qgis.core import QgsExpression
            parsed = QgsExpression(expression)
            if parsed.hasParserError() or not parsed.prepare(source.createExpressionContext()):
                raise ValueError("Invalid filter expression")
            request.setFilterExpression(expression)
        selected = set(source.selectedFeatureIds())
        features = [f for f in source.getFeatures(request)
                    if not self.ui.onlySelected.isChecked() or f.id() in selected]
        records, summary = assign(source, zones, self.group_field.currentText(), self.rule.currentData(),
                                  self.analysis_crs.crs(), self.rank_field.currentText() or None,
                                  self.id_field.currentData(), features)
        self.records, self.summary = records, summary
        self.by_fid = {r["feature_id"]: r for r in records}
        self.source_snapshot = (source.fields(), source.wkbType(), source.crs(),
                                {f.id(): QgsFeature(f) for f in features},
                                QgsField(zones.fields()[self.group_field.currentText()]))
        self.show_records()
        return records, summary

    def run_assignment(self):
        self.invalidate()
        try:
            self.compute_assignment()
        except Exception as exc:
            self.invalidate()
            QMessageBox.warning(self, "Overlay Pivot", str(exc))

    def show_records(self):
        summary = self.summary
        status = ", ".join("{} {}".format(k.replace('_', ' '), summary['by_status'][k])
                           for k in ('tie', 'no_overlap', 'invalid_geometry', 'centroid_outside'))
        self.reconciliation.setText("Check: {input} features = {assigned} assigned + {unassigned} not assigned ({status})".format(status=status, **summary))
        unit = QgsUnitTypes.toString(self.analysis_crs.crs().mapUnits())
        self.diagnostics.setText("CRS {} · area in square {} · duplicate IDs {} ({} features) · NULL IDs {} · NULL group values {} · NULL ranks {} · invalid zones {}".format(
            summary["analysis_crs"], unit, summary["duplicate_ids"], summary["duplicate_features"],
            summary["null_ids"], summary["null_zone_values"], summary["null_rank_values"], summary["invalid_zone_ids"]))
        model = QStandardItemModel(self.record_table)
        if self.records:
            model.setHorizontalHeaderLabels(list(self.records[0]))
            for rec in self.records:
                items = [QStandardItem("NULL" if value is None else str(value)) for value in rec.values()]
                for key, item in zip(rec, items):
                    item.setEditable(False)
                    item.setToolTip(reason_text(rec) if key in ('status', 'reason') else item.text())
                model.appendRow(items)
        self.record_table.setModel(model)
        self.record_table.resizeColumnsToContents()
        self.record_csv.setEnabled(bool(self.records))
        self.record_gpkg.setEnabled(bool(self.records))

    def overlay_key(self, fid):
        rec = self.by_fid[fid]
        # JSON spelling distinguishes NULL, empty text, zero and status buckets.
        return ("assigned: " + json.dumps(rec["zone_value"], ensure_ascii=False, default=str)
                if rec["status"] == "assigned" else "unassigned: " + rec["status"])

    def showScore(self):
        spatial = any(k[0] == "overlay" for k in self.tm2._data + self.tm3._data)
        if spatial:
            self.invalidate()
            try:
                self.compute_assignment()
                for model in (self.tm2, self.tm3):
                    for i, item in enumerate(model._data):
                        if item[0] == "overlay":
                            model._data[i] = ("overlay", "Overlay: " + self.group_field.currentText(), -1)
            except Exception as exc:
                self.invalidate()
                QMessageBox.warning(self, "Overlay Pivot", str(exc))
                return
        super().showScore()
        if spatial and self.ui.result.model() is not None:
            # Presentation only: reorder complete cells, including their feature
            # IDs. Raw grouping keys and all calculated values stay intact.
            model = self.tm5
            model.header_labels = {}
            model.header_sort_keys = {}
            for axis, dimensions in (('rows', self.tm2), ('columns', self.tm3)):
                headers = [item for item in dimensions._data if item[0] != 'calculations']
                for index, item in enumerate(headers):
                    if item[0] == 'overlay':
                        model.header_labels[axis, index] = overlay_label
                        model.header_sort_keys[axis, index] = overlay_sort_key
                # Stable sorts from last to first keep other pivot dimensions
                # and multiple functions in their normal hierarchy.
                for index in reversed(range(len(headers))):
                    if axis == 'rows':
                        model.sort(index, Qt.SortOrder.AscendingOrder)
                    else:
                        model.sortRows(index, Qt.SortOrder.AscendingOrder)
            self.ui.result.resizeColumnsToContents()

    def downloadDataFromTheTable(self, allData=True, controlCharacters=False):
        if self.ui.result.model() is None:
            QMessageBox.information(self, "Overlay Pivot", "No data to save/copy")
            return None, False
        selection = self.ui.result.selectedIndexes()
        if not allData and not selection:
            QMessageBox.information(self, "Overlay Pivot", "No data selected")
            return None, False
        selected_rows = {i.row() for i in selection}
        selected_columns = {i.column() for i in selection}
        rows = [[clean(self.tm5.index(i, j).data()) for j in range(self.tm5.columnCount())
                 if allData or j in selected_columns or j < self.tm5.offsetX]
                for i in range(self.tm5.rowCount())
                if allData or i in selected_rows or i < self.tm5.offsetY]
        if controlCharacters:
            return serialize(rows, self.decimal.currentText(), "\t")[0], True
        return rows, True

    def saveFileData(self, data):
        path, _ = QFileDialog.getSaveFileName(self, "Save UTF-8 CSV (+ type sidecar)", "", "CSV (*.csv)")
        if path:
            try:
                write_csv(path, data, self.decimal.currentText(), self.delimiter.currentData())
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "Overlay Pivot", str(exc))

    def save_records_csv(self):
        if self.records:
            self.saveFileData([list(self.records[0])] + [list(r.values()) for r in self.records])

    def assignment_layer(self):
        if not self.source_snapshot:
            raise ValueError("Refresh assignment first")
        fields, wkb, crs, features, group_field = self.source_snapshot
        layer = QgsVectorLayer(QgsWkbTypes.displayString(wkb), "Overlay Pivot assignments", "memory")
        layer.setCrs(crs)
        provider = layer.dataProvider()
        provider.addAttributes(list(fields))
        used = set(fields.names())
        keys = list(self.records[0]) if self.records else []
        for key in keys:
            name = "op_" + key
            while name in used:
                name = "op_" + name
            used.add(name)
            if key == "zone_value":
                field = QgsField(group_field)
                field.setName(name)
            else:
                typ = (QMetaType.Type.Double if key == "overlap_area" else
                       QMetaType.Type.LongLong if key in ("feature_id", "zone_id", "candidate_count", "null_candidates") else
                       QMetaType.Type.Bool if key in ("duplicate_id", "null_id") else QMetaType.Type.QString)
                field = QgsField(name, typ)
            provider.addAttributes([field])
        layer.updateFields()
        output = []
        for record in self.records:
            original = features[record["feature_id"]]
            f = QgsFeature(layer.fields())
            f.setGeometry(original.geometry())
            values = [str(v) if k == "source_id" and v is not None else v for k, v in record.items()]
            f.setAttributes(original.attributes() + values)
            output.append(f)
        ok, _ = provider.addFeatures(output)
        if not ok:
            raise ValueError("Could not create assignment layer")
        layer.updateExtents()
        return layer

    def save_records_gpkg(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save new assignment GeoPackage", "", "GeoPackage (*.gpkg)")
        if path:
            from pathlib import Path
            if Path(path).exists():
                QMessageBox.warning(self, "Overlay Pivot", "Choose a new file; existing GeoPackages are not overwritten.")
                return
            try:
                layer = self.assignment_layer()
                options = QgsVectorFileWriter.SaveVectorOptions()
                options.driverName, options.layerName = "GPKG", "assignments"
                result = QgsVectorFileWriter.writeAsVectorFormatV3(layer, path, QgsProject.instance().transformContext(), options)
                if result[0] != QgsVectorFileWriter.WriterError.NoError:
                    raise ValueError(str(result))
            except Exception as exc:
                QMessageBox.warning(self, "Overlay Pivot", str(exc))
