# Copyright (C) 2026 Junpin Moon
# SPDX-License-Identifier: GPL-2.0-or-later
"""Real offscreen Qt geometry and presentation checks; no user profile writes."""
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(os.environ.get("OVERLAY_PIVOT_TEST_WORK", str(ROOT.parent / "test-output"))).resolve()
WORK.mkdir(parents=True, exist_ok=True)
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
font_dir = Path(os.environ.get('WINDIR', '')) / 'Fonts'
if font_dir.is_dir():
    os.environ.setdefault('QT_QPA_FONTDIR', str(font_dir))
os.environ['QT_SCALE_FACTOR'] = '1'
os.environ['QT_AUTO_SCREEN_SCALE_FACTOR'] = '0'
os.environ['QGIS_CUSTOM_CONFIG_PATH'] = str(WORK / 'layout_profile')
sys.dont_write_bytecode = True
SOURCE = Path(os.environ.get('OVERLAY_PIVOT_TEST_SOURCE', str(WORK / "package")))
sys.path.insert(0, str(SOURCE))
from qgis.core import QgsApplication, QgsProject, QgsVectorLayer
from qgis.PyQt.QtCore import QSettings, Qt, QPoint, QRect
from qgis.PyQt.QtGui import QFont, QFontDatabase
from qgis.PyQt.QtWidgets import QComboBox, QPushButton, QToolButton, QLabel, QLineEdit

QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(WORK / 'layout_settings'))
app = QgsApplication([], False, str(WORK / 'layout_profile'))
app.initQgis()
assert app.platformName() == 'offscreen'
font_file = Path(os.environ.get('OVERLAY_PIVOT_TEST_FONT', str(font_dir / 'segoeui.ttf')))
if font_file.is_file():
    assert QFontDatabase.addApplicationFont(str(font_file)) >= 0
app.setFont(QFont('Segoe UI', 9))
from overlay_pivot.overlay_dialog import OverlayPivotDialog

source = QgsVectorLayer(str(WORK / 'data/overlay_cases.gpkg')+'|layername=buildings', 'buildings', 'ogr')
zones = QgsVectorLayer(str(WORK / 'data/overlay_cases.gpkg')+'|layername=zones', 'zones', 'ogr')
assert source.isValid() and zones.isValid()
QgsProject.instance().setCrs(source.crs())
for layer in (source, zones):
    QgsProject.instance().addMapLayer(layer)
d = OverlayPivotDialog()
d.setLayers([(source.name(), source.id()), (zones.name(), zones.id())])
d.ui.layer.setCurrentIndex(d.ui.layer.findData(source.id()))
d.zone_layer.setCurrentIndex(d.zone_layer.findData(zones.id()))
d.group_field.setCurrentText('group_name')
d.rank_field.setCurrentText('rank')
d.id_field.setCurrentIndex(d.id_field.findData('business_id'))
d.analysis_crs.setCrs(source.crs())
d.add_dimension(d.tm2)
d.showScore()
d.resize(1280, 800)
d.show()
app.processEvents()
RESULT = {'source': str(SOURCE), 'details': {}, 'failures': {}}

def check(name, fn):
    try:
        fn()
        RESULT[name] = True
        print('PASS', name, flush=True)
    except Exception:
        RESULT[name] = False
        RESULT['failures'][name] = traceback.format_exc()
        print('FAIL', name, RESULT['failures'][name], flush=True)

def reachable(widget, scroll):
    scroll.ensureWidgetVisible(widget, 0, 0)
    app.processEvents()
    rect = QRect(widget.mapTo(scroll.viewport(), QPoint(0, 0)), widget.size())
    assert widget.isVisible() and scroll.viewport().rect().contains(rect), (widget.objectName(), rect)
    assert d.rect().contains(QRect(widget.mapTo(d, QPoint(0, 0)), widget.size()))
    assert not widget.visibleRegion().isEmpty()

def window():
    RESULT['details']['size'] = [d.width(), d.height()]
    assert (d.width(), d.height()) == (1280, 800), RESULT['details']['size']
    controls = [w for w in d.spatial_scroll.widget().findChildren((QComboBox, QPushButton, QToolButton, QLineEdit))
                if not w.isHidden()]
    assert len(controls) >= 11
    for w in controls:
        reachable(w, d.spatial_scroll)
    # Shrink the settings dock to exercise real scrolling, not just isVisible().
    d.resizeDocks([d.spatial_dock], [115], Qt.Orientation.Vertical)
    app.processEvents()
    assert d.spatial_scroll.verticalScrollBar().maximum() > 0
    for w in controls:
        reachable(w, d.spatial_scroll)
    RESULT['details']['reachable_spatial_controls'] = len(controls)
    d.resizeDocks([d.spatial_dock], [235], Qt.Orientation.Vertical)
    for w in (d.ui.layer, d.ui.listHalf, d.ui.rows, d.ui.columns, d.ui.values,
              d.ui.calculate, d.ui.clear, d.ui.filterButton, d.ui.onlySelected, d.ui.useNULL):
        reachable(w, d.control_scroll)
    d.control_scroll.verticalScrollBar().setValue(0)
    d.spatial_scroll.verticalScrollBar().setValue(0)

def visible_rows():
    table = d.record_table
    return sum(table.viewport().rect().contains(table.visualRect(table.model().index(row, 0)))
               for row in range(table.model().rowCount()))

def records():
    splitter = d.results_splitter
    before = splitter.sizes()
    splitter.setSizes([160, 350])
    app.processEvents()
    after = splitter.sizes()
    assert after != before and splitter.handle(1).isVisible()
    d.record_table.scrollToTop()
    count = visible_rows()
    RESULT['details']['fully_visible_records'] = count
    assert count >= 6, count
    assert d.height() <= 800

def wording():
    labels = [w.text() for w in d.findChildren(QLabel)]
    assert 'Feature ID field (for the record)' in labels
    csv_label = next(w for w in d.findChildren(QLabel) if w.text() == 'CSV: decimal separator / column separator')
    assert all(t in csv_label.toolTip() for t in ('UTF-8', '\\N', '.schema.json'))
    assert any(b.text() == 'Assign features to zones' for b in d.findChildren(QPushButton))
    assert d.reconciliation.text() == 'Check: 11 features = 7 assigned + 4 not assigned (tie 1, no overlap 2, invalid geometry 1, centroid outside 0)'
    model = d.record_table.model()
    headers = [model.headerData(c, Qt.Orientation.Horizontal) for c in range(model.columnCount())]
    for row, rec in enumerate(d.records):
        for key in ('status', 'reason'):
            idx = model.index(row, headers.index(key))
            assert idx.data() == rec[key]
            assert len(idx.data(Qt.ItemDataRole.ToolTipRole) or '') > 20
    RESULT['details']['reconciliation'] = d.reconciliation.text()

def groups():
    from overlay_pivot.GroupStatsDialog import ResultModel
    from overlay_pivot.overlay_dialog import overlay_label, overlay_sort_key
    expected = ['(empty text)', '(no value)', 'assigned: "Concave zone"', 'assigned: "High"',
                'assigned: "Low"', 'unassigned: tie', 'unassigned: no_overlap', 'unassigned: invalid_geometry']
    for target, axis in ((d.tm2, 'rows'), (d.tm3, 'columns')):
        d.add_dimension(target)
        d.showScore()
        m = d.tm5
        labels = ([m.index(r, 0).data() for r in range(m.offsetY, m.rowCount())] if axis == 'rows'
                  else [m.index(0, c).data() for c in range(m.offsetX, m.columnCount())])
        assert labels == expected, (axis, labels)
        assert sum(cell[0] for row in m._data for cell in row) == 11
        assert len({fid for row in m._data for cell in row for fid in cell[1]}) == 11
        # Totals alone cannot detect headers being attached to the wrong cells.
        for r, cells in enumerate(m._data):
            for c, cell in enumerate(cells):
                raw_key = m.rows[r+1][0] if axis == 'rows' else m.columns[c+1][0]
                assert cell[0] == len(cell[1])
                assert all(d.overlay_key(fid) == raw_key for fid in cell[1])
        RESULT['details'][axis] = labels
        d.rule.setCurrentIndex(d.rule.findData('centroid'))
        d.showScore()
        m = d.tm5
        labels = ([m.index(r, 0).data() for r in range(m.offsetY, m.rowCount())] if axis == 'rows'
                  else [m.index(0, c).data() for c in range(m.offsetX, m.columnCount())])
        assert labels[-4:] == ['unassigned: tie', 'unassigned: no_overlap', 'unassigned: centroid_outside', 'unassigned: invalid_geometry']
        d.rule.setCurrentIndex(d.rule.findData('largest'))
    # Two row dimensions must not suppress ordering of two spatial columns.
    m = ResultModel([[(1, [101]), (2, [102, 103])]], [('first', 'second'), ('a', 'b')],
                    [('Overlay: group_name',), ('unassigned: tie',), ('assigned: "A"',)], source)
    m.header_labels['columns', 0] = overlay_label
    m.header_sort_keys['columns', 0] = overlay_sort_key
    m.sortRows(0, Qt.SortOrder.AscendingOrder)
    assert [m.index(0, c).data() for c in range(m.offsetX, m.columnCount())] == ['assigned: "A"', 'unassigned: tie']
    assert [list(row) for row in m._data] == [[(2, [102, 103]), (1, [101])]]
    assert len({overlay_label(k) for k in ('assigned: ""', 'assigned: null', 'assigned: "(no value)"', 'assigned: "(empty text)"')}) == 4
    RESULT['details']['two_column_multi_dimension_sort'] = True

def field_name():
    for target in (d.tm2, d.tm3):
        d.add_dimension(target)
        assert target.index(0, 0).data(Qt.ItemDataRole.ToolTipRole) == 'Overlay: group_name'

for name, fn in [('window', window), ('records', records), ('wording', wording), ('groups', groups), ('field_name', field_name)]:
    check(name, fn)
RESULT['source_sha256'] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                         for p in (SOURCE / 'overlay_pivot').glob('*.py')}
(WORK / 'layout_results.json').write_text(json.dumps(RESULT, indent=2), encoding='utf-8')
(WORK / 'layout_results.txt').write_text('\n'.join(('PASS ' if RESULT[k] else 'FAIL ')+k for k in ('window','records','wording','groups','field_name'))+'\n'+json.dumps(RESULT['details'], indent=2), encoding='utf-8')
sys.stdout.flush()
os._exit(1 if RESULT['failures'] else 0)
