# -*- coding: utf-8 -*-
"""
/***************************************************************************
 GroupStats
                                 A QGIS plugin
 Oblicza statystyki danych
                              -------------------
        begin                : 2012-12-21
        copyright            : (C) 2012 by Rayo
        email                : [contact removed for public redistribution]
 ***************************************************************************/

/***************************************************************************
 *                                                                         *
 *   This program is free software; you can redistribute it and/or modify  *
 *   it under the terms of the GNU General Public License as published by  *
 *   the Free Software Foundation; either version 2 of the License, or     *
 *   (at your option) any later version.                                   *
 *                                                                         *
 ***************************************************************************/
"""

# Modified by Junpin Moon, 2026-12, independent Overlay Pivot entry and Qt compatibility.
import os.path

from qgis.PyQt.QtCore import *
from qgis.PyQt.QtGui import *
from qgis.PyQt.QtWidgets import QMessageBox
try:
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction


from qgis.core import *

from . import resources_rc

from .overlay_dialog import OverlayPivotDialog as GroupStatsDialog


class GroupStats:
    def __init__(self, iface):
        # Save reference to the QGIS interface
        self.iface = iface
        # initialize locale
        pluginPath = QFileInfo(os.path.realpath(__file__)).path()  # patch by Régis Haubourg
        if QFileInfo(pluginPath).exists():
            localeName = QgsSettings().value("locale/userLocale")
            if localeName:
                localePath = pluginPath + "/i18n/groupstats_" + localeName + ".qm"
                if not QFileInfo(localePath).exists():
                    localePath = pluginPath + "/i18n/groupstats_" + localeName[:2] + ".qm"
                if QFileInfo(localePath).exists():
                    self.translator = QTranslator()
                    self.translator.load(localePath)
                    QCoreApplication.installTranslator(self.translator)
        self.dlg = None



    def initGui(self):    
        # Create action that will start plugin configuration
        self.action = QAction(QIcon(":/plugins/overlay_pivot/icon.png"), "Overlay Pivot", self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        # Add toolbar button and menu item
        self.iface.addVectorToolBarIcon(self.action)
        self.iface.addPluginToVectorMenu( "&Overlay Pivot", self.action )


    def unload(self):
        # Remove the plugin menu item and icon
        self.iface.removePluginVectorMenu( "&Overlay Pivot", self.action )
        self.iface.removeVectorToolBarIcon(self.action)
        if self.dlg is not None:
            self.dlg.close()
            self.dlg.deleteLater()
            self.dlg = None
        if hasattr(self, 'translator'):
            QCoreApplication.removeTranslator(self.translator)


    # run method that performs all the real work
    def run(self):
        if self.dlg is None:
            # Create the dialog and keep reference
            self.dlg = GroupStatsDialog()

        mapLayers = QgsProject.instance().mapLayers()        # Load layers dictionary from the project
        layerList = []
        for id in mapLayers.keys():                                   # Loading layer names into the window
            if isinstance(mapLayers[id], QgsVectorLayer):
                layerList.append((mapLayers[id].name(), id))

        if len(layerList) == 0:
            QMessageBox.information(None,
                                    QCoreApplication.translate('GroupStats', 'Information'),
                                    QCoreApplication.translate('GroupStats', 'Vector layers not found'))
            return
        self.dlg.iface = self.iface
        self.dlg.setLayers(layerList)
        
        # show the dialog
        self.dlg.show()
