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
      StatChip { label: "capitoli"; value: String(root.controller.summaryValue("chapters", 0)); foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }
      StatChip { label: "note"; value: String(root.controller.summaryValue("notes", 0)); foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }
      StatChip { label: "link"; value: String(root.controller.summaryValue("links_selected", 0)); foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }
    }

    Row {
      width: parent.width
      spacing: Style.space(6)
      StatChip { label: "formule"; value: String(root.controller.summaryValue("formula_pages", 0)) + " pag."; foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }
      StatChip { label: "riviste"; value: String(root.controller.summaryValue("reviewed_pages", 0)) + "/" + String(root.controller.summaryValue("formula_pages", 0)); foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }
      StatChip { label: "costo"; value: root.controller.costLabel; foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }
    }

    Text {
      width: parent.width
      text: root.controller.stage === "organized"
        ? "Le note sono pronte. Apri l'anteprima, controlla le formule e poi scrivi nel vault."
        : root.controller.stage === "verified"
          ? "Note scritte e verificate: il testo coincide con la trascrizione."
          : "Scrittura in corso."
      color: root.controller.foreground
      font.family: root.controller.fontFamily
      font.pixelSize: Style.font.body
      textFormat: Text.PlainText
      wrapMode: Text.Wrap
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
