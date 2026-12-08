import QtQuick
import qs.Commons
import qs.Commons as Commons

Rectangle {
  id: root

  property string label: ""
  property string value: ""
  property color foreground: Commons.Color.foreground
  property string fontFamily: Style.font.family

  implicitWidth: row.implicitWidth + Style.space(16)
  implicitHeight: Style.space(28)
  radius: Style.cornerRadius
  color: Qt.rgba(foreground.r, foreground.g, foreground.b, 0.055)
  border.width: 1
  border.color: Qt.rgba(foreground.r, foreground.g, foreground.b, 0.10)

  Row {
    id: row
    anchors.centerIn: parent
    spacing: Style.space(5)

    Text {
      textFormat: Text.PlainText
      text: root.label
      color: Qt.darker(root.foreground, 1.45)
      font.family: root.fontFamily
      font.pixelSize: Style.font.bodySmall
    }
    Text {
      textFormat: Text.PlainText
      text: root.value
      color: root.foreground
      font.family: root.fontFamily
      font.pixelSize: Style.font.bodySmall
      font.bold: true
    }
  }
}
