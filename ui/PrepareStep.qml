import QtQuick
import QtQuick.Controls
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
    spacing: Style.space(8)

    FieldLabel { text: "FILE"; foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }

    Row {
      id: fileRow
      width: parent.width
      spacing: Style.space(8)
      TextField {
        width: fileRow.width - browseFile.width - Style.space(8)
        foreground: root.controller.foreground
        placeholderText: "PDF, DOCX o Markdown"
        text: root.controller.filePath
        onTextChanged: root.controller.filePath = text
      }
      Button {
        id: browseFile
        text: "Sfoglia"
        bordered: true
        foreground: root.controller.foreground
        onClicked: root.controller.pickFile()
      }
    }

    FieldLabel { text: "VAULT"; foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }

    Row {
      id: vaultRow
      width: parent.width
      spacing: Style.space(8)
      TextField {
        width: vaultRow.width - browseVault.width - Style.space(8)
        foreground: root.controller.foreground
        placeholderText: "Cartella del vault, nuova o esistente"
        text: root.controller.vaultPath
        onTextChanged: root.controller.vaultPath = text
      }
      Button {
        id: browseVault
        text: "Sfoglia"
        bordered: true
        foreground: root.controller.foreground
        onClicked: root.controller.pickVault()
      }
    }

    Row {
      id: subjectRow
      width: parent.width
      spacing: Style.space(8)
      Column {
        id: subjectColumn
        width: (subjectRow.width - Style.space(8)) * 0.48
        spacing: Style.space(4)
        FieldLabel { text: "MATERIA"; foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }
        TextField {
          width: parent.width
          foreground: root.controller.foreground
          placeholderText: "es. Analisi Matematica"
          text: root.controller.subject
          onTextChanged: root.controller.subject = text
        }
      }
      Column {
        width: subjectRow.width - subjectColumn.width - Style.space(8)
        spacing: Style.space(4)
        FieldLabel { text: "MODALITÀ"; foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }
        Row {
          spacing: Style.space(4)
          Button {
            text: "Segui schema"
            selected: root.controller.mode === "schema"
            bordered: true
            foreground: root.controller.foreground
            onClicked: root.controller.mode = "schema"
          }
          Button {
            text: "Automatica"
            selected: root.controller.mode === "auto"
            bordered: true
            foreground: root.controller.foreground
            onClicked: root.controller.mode = "auto"
          }
        }
      }
    }

    Text {
      width: parent.width
      text: root.controller.mode === "schema"
        ? "Rispetta i titoli già presenti nel documento."
        : "L'IA decide dove tagliare e come intitolare le note."
      color: root.controller.dim
      font.family: root.controller.fontFamily
      font.pixelSize: Style.font.bodySmall
      textFormat: Text.PlainText
      wrapMode: Text.Wrap
    }

    PanelSeparator { foreground: root.controller.foreground }
    PanelSectionHeader { text: "MODELLO AI"; foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }

    Row {
      width: parent.width
      spacing: Style.space(8)
      Text {
        text: "DeepSeek"
        color: root.controller.foreground
        font.family: root.controller.fontFamily
        font.pixelSize: Style.font.body
        textFormat: Text.PlainText
      }
      Text {
        text: root.controller.keyPresent ? "· chiave presente" : "· chiave assente"
        color: root.controller.keyPresent ? Commons.Color.accent : Commons.Color.urgent
        font.family: root.controller.fontFamily
        font.pixelSize: Style.font.bodySmall
        textFormat: Text.PlainText
      }
      Button {
        visible: root.controller.keyPresent
        text: root.controller.keyExpanded ? "Chiudi chiave" : "Sostituisci chiave"
        bordered: false
        foreground: root.controller.foreground
        onClicked: root.controller.keyExpanded = !root.controller.keyExpanded
      }
    }

    Row {
      id: modelRow
      width: parent.width
      spacing: Style.space(10)
      Dropdown {
        width: (modelRow.width - Style.space(10)) / 2
        label: "Visione PDF"
        value: root.controller.visionModel
        options: root.controller.visionOptions
        foreground: root.controller.foreground
        fontFamily: root.controller.fontFamily
        onChanged: function(value) { root.controller.onVisionChanged(value) }
      }
      Dropdown {
        width: (modelRow.width - Style.space(10)) / 2
        label: "Testo e link"
        value: root.controller.textModel
        options: root.controller.textOptions
        foreground: root.controller.foreground
        fontFamily: root.controller.fontFamily
        onChanged: function(value) { root.controller.onTextChangedModel(value) }
      }
    }

    TextField {
      width: parent.width
      visible: root.controller.visionModel === "__custom__"
      foreground: root.controller.foreground
      placeholderText: "ID modello vision personalizzato (deve leggere immagini)"
      text: root.controller.visionCustomValue
      onTextChanged: root.controller.visionCustomValue = text
      onEditingFinished: root.controller.saveCustomModel("vision")
    }

    TextField {
      width: parent.width
      visible: root.controller.textModel === "__custom__"
      foreground: root.controller.foreground
      placeholderText: "ID modello testo personalizzato"
      text: root.controller.textCustomValue
      onTextChanged: root.controller.textCustomValue = text
      onEditingFinished: root.controller.saveCustomModel("text")
    }

    Text {
      width: parent.width
      visible: root.controller.visionWarning !== ""
      text: root.controller.visionWarning
      color: Commons.Color.urgent
      font.family: root.controller.fontFamily
      font.pixelSize: Style.font.bodySmall
      textFormat: Text.PlainText
      wrapMode: Text.Wrap
    }

    Row {
      width: parent.width
      spacing: Style.space(8)
      Text {
        text: "Prova:"
        color: root.controller.dim
        font.family: root.controller.fontFamily
        font.pixelSize: Style.font.bodySmall
        textFormat: Text.PlainText
      }
      Button { text: "Testo"; bordered: true; foreground: root.controller.foreground; onClicked: root.controller.testText() }
      Button { text: "Visione"; bordered: true; foreground: root.controller.foreground; onClicked: root.controller.testVision() }
    }

    Row {
      id: keyRow
      width: parent.width
      spacing: Style.space(8)
      visible: !root.controller.keyPresent || root.controller.keyExpanded
      TextField {
        width: keyRow.width - saveKeyButton.width - Style.space(8)
        foreground: root.controller.foreground
        password: true
        placeholderText: root.controller.keyPresent ? "Nuova chiave DeepSeek" : "Incolla la chiave DeepSeek"
        text: root.controller.keyDraft
        onTextChanged: root.controller.keyDraft = text
      }
      Button {
        id: saveKeyButton
        text: "Salva chiave"
        bordered: true
        foreground: root.controller.foreground
        enabled: root.controller.keyDraft.trim() !== ""
        onClicked: root.controller.saveKey()
      }
    }

    PanelSeparator { foreground: root.controller.foreground }
    PanelSectionHeader { text: "COLLEGAMENTI"; foreground: root.controller.foreground; fontFamily: root.controller.fontFamily }

    Row {
      width: parent.width
      spacing: Style.space(12)
      NumberField {
        label: "Max link per nota"
        value: root.controller.maxLinks
        from: 0
        to: 50
        stepSize: 1
        foreground: root.controller.foreground
        accent: Commons.Color.accent
        fontFamily: root.controller.fontFamily
        onModified: function(value) {
          root.controller.maxLinks = value
          root.controller.saveMaxLinks()
        }
      }
      StatChip {
        label: "proposti"
        value: String(root.controller.summaryValue("links_proposed", 0))
        foreground: root.controller.foreground
        fontFamily: root.controller.fontFamily
      }
      StatChip {
        label: "selezionati"
        value: String(root.controller.summaryValue("links_selected", 0))
        foreground: root.controller.foreground
        fontFamily: root.controller.fontFamily
      }
    }

    Text {
      width: parent.width
      visible: root.controller.jobId !== ""
      text: "Le modifiche valgono per il prossimo job. Il job corrente usa "
        + (root.controller.jobVisionModel || "?") + " / " + (root.controller.jobTextModel || "?") + "."
      color: root.controller.dim
      font.family: root.controller.fontFamily
      font.pixelSize: Style.font.bodySmall
      textFormat: Text.PlainText
      wrapMode: Text.Wrap
    }
  }
}
