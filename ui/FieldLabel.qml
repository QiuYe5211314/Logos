import QtQuick
import qs.Commons
import qs.Commons as Commons

Text {
  property color foreground: Commons.Color.foreground
  property string fontFamily: Style.font.family

  textFormat: Text.PlainText
  color: Qt.darker(foreground, 1.45)
  font.family: fontFamily
  font.pixelSize: Style.font.caption
  font.bold: true
  topPadding: Math.ceil(font.pixelSize * 0.15)
}
