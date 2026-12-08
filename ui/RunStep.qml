import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Item {
  id: root
  property var controller: null
  implicitHeight: column.implicitHeight

  Column {
    id: column
    width: parent.width
    spacing: Style.space(10)

    Row {
      width: parent.width
      spacing: Style.space(6)
      StatChip { label: "pagine"; value: String(root.controller.summaryValue("pages", 0)); foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }
      StatChip { label: "parole"; value: String(root.controller.summaryValue("words", 0)); foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }
      StatChip { label: "costo"; value: root.controller.costLabel; foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }
    }

    Row {
      width: parent.width
      spacing: Style.space(6)
      StatChip { label: "formule"; value: String(root.controller.summaryValue("formula_pages", 0)) + " pag."; foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }
      StatChip { label: "riviste"; value: String(root.controller.summaryValue("reviewed_pages", 0)) + "/" + String(root.controller.summaryValue("formula_pages", 0)); foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }
    }

    Text {
      width: parent.width
      text: root.controller.stage === "inspected"
        ? "Documento analizzato. Premi Trascrivi per generare il testo canonico."
        : root.controller.stage === "transcribed"
          ? "Trascrizione completata. Controlla le pagine, poi premi Organizza."
          : root.controller.stage === "organized"
            ? "Struttura pronta. Vai al risultato per anteprima e scrittura."
            : "Elaborazione in corso."
      color: root.controller.foreground
      font.family: root.controller.fontFamily
      font.pixelSize: Style.font.body
      textFormat: Text.PlainText
      wrapMode: Text.Wrap
    }

    Item {
      width: parent.width
      height: Style.space(8)
      visible: root.controller.busy || root.controller.progressTotal > 0
      Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        width: parent.width
        height: Style.space(4)
        radius: height / 2
        color: Qt.rgba(root.controller.foreground.r, root.controller.foreground.g, root.controller.foreground.b, 0.12)
        Rectangle {
          width: parent.width * (root.controller.progressTotal > 0
            ? Math.max(0, Math.min(1, root.controller.progressDone / root.controller.progressTotal)) : 0)
          height: parent.height
          radius: height / 2
          color: Commons.Color.accent
        }
      }
    }

    Text {
      width: parent.width
      visible: root.controller.busy || root.controller.progressTotal > 0
      text: root.controller.progressLabel === "" ? "Elaborazione…"
        : root.controller.progressLabel + " · " + root.controller.progressDone + "/" + root.controller.progressTotal
      color: root.controller.dim
      font.family: root.controller.fontFamily
      font.pixelSize: Style.font.bodySmall
      textFormat: Text.PlainText
    }

    Row {
      width: parent.width
      spacing: Style.space(8)
      Button {
        text: "Apri anteprima"
        bordered: true
        foreground: root.controller.foreground
        visible: root.controller.previewPath !== ""
        onClicked: root.controller.openPreview()
      }
      Button {
        text: "Segna tutte riviste"
        bordered: true
        foreground: root.controller.foreground
        enabled: root.controller.jobId !== "" && !root.controller.busy
        onClicked: root.controller.markReviewed()
      }
      Button {
        text: "Genera link"
        bordered: true
        foreground: root.controller.foreground
        enabled: root.controller.jobId !== "" && !root.controller.busy
        onClicked: root.controller.generateLinks()
      }
      Button {
        text: "Ricalcola link"
        bordered: true
        foreground: root.controller.foreground
        enabled: root.controller.jobId !== "" && !root.controller.busy
          && ["organized", "applied", "verified"].indexOf(root.controller.stage) >= 0
        onClicked: root.controller.relink()
      }
    }

    Text {
      width: parent.width
      visible: root.controller.warningsText !== ""
      text: root.controller.warningsText
      color: Commons.Color.urgent
      font.family: root.controller.fontFamily
      font.pixelSize: Style.font.bodySmall
      textFormat: Text.PlainText
      wrapMode: Text.Wrap
    }

    LogView {
      width: parent.width
      text: root.controller.logText
      foreground: root.controller.foreground
      fontFamily: root.controller.fontFamily
    }
  }
}
