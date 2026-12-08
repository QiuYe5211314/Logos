pragma ComponentBehavior: Bound
import QtQuick
import qs.Commons
import qs.Ui
import "ui"

// Native Omarchy popup: the bar icon and the panel live in the same entry
// point, so `omarchy-shell shell summon qiuye.logos` and a click on the bar
// icon open the same KeyboardPanel anchored to the icon.
Panel {
  id: root
  moduleName: "qiuye.logos"
  ipcTarget: "qiuye.logos"

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "󰗚"
    tooltipText: "Logos — documenti in note Obsidian"
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.LeftButton)
        root.toggle()
    }
  }

  KeyboardPanel {
    id: panel
    anchorItem: button
    owner: root
    bar: root.bar
    open: root.opened
    focusTarget: panel.loadedContent
    contentWidth: panel.fittedContentWidth(Style.space(600))
    contentHeight: panel.fittedContentHeight(panel.loadedContentHeight)

    content: Component {
      LogosPanel {
        controller: root
      }
    }
  }
}
