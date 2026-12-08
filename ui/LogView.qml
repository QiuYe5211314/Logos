import QtQuick
import QtQuick.Controls
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Item {
  id: root

  property string text: ""
  property color foreground: Commons.Color.foreground
  property string fontFamily: Style.font.family
  property bool expanded: false

  implicitHeight: header.implicitHeight + (expanded ? body.height + Style.space(6) : 0)

  Column {
    width: parent.width
    spacing: Style.space(6)

    Button {
      id: header
      text: root.expanded ? "Registro ▾" : "Registro ▸"
      bordered: false
      foreground: root.foreground
      horizontalPadding: 0
      onClicked: root.expanded = !root.expanded
    }

    Rectangle {
      id: body
      visible: root.expanded
      width: parent.width
      height: Style.space(112)
      color: Qt.rgba(0, 0, 0, 0.16)
      radius: Style.cornerRadius
      border.width: 1
      border.color: Qt.rgba(root.foreground.r, root.foreground.g, root.foreground.b, 0.10)

      Flickable {
        anchors.fill: parent
        anchors.margins: Style.space(8)
        clip: true
        contentWidth: width
        contentHeight: textArea.implicitHeight
        TextArea {
          id: textArea
          width: parent.width
          text: root.text
          readOnly: true
          selectByMouse: true
          wrapMode: TextEdit.Wrap
          color: root.foreground
          font.family: root.fontFamily
          font.pixelSize: Style.font.bodySmall
          textFormat: Text.PlainText
          background: Rectangle { color: "transparent" }
        }
      }
    }
  }
}
