import QtQuick
import Quickshell
import qs.Ui

// Bar entry point for Logos. The full workflow lives in the standalone panel
// (Main.qml); this widget only exposes the plugin in the bar-widget table and
// summons that panel. Keeping the two entry points separate avoids creating a
// second copy of the panel inside every bar instance.
BarWidget {
  id: root
  moduleName: "qiuye.logos"

  readonly property string panelId: "qiuye.logos"

  function summonPanel() {
    if (root.bar && typeof root.bar.run === "function")
      root.bar.run("omarchy-shell shell summon " + panelId + " '{}'")
    else
      Quickshell.execDetached(["omarchy-shell", "shell", "summon", panelId, "{}"])
  }

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "Logos"
    tooltipText: "Logos — documenti in note Obsidian"
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.LeftButton)
        root.summonPanel()
    }
  }
}
