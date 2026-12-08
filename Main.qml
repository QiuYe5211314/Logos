import QtQuick
import QtQuick.Controls
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "ui/EventProtocol.js" as Protocol

Item {
  id: root
  property var shell: null
  property var manifest: null
  property bool opened: false

  property string filePath: ""
  property string vaultPath: ""
  property string subject: ""
  property string mode: "schema"
  property int maxLinks: 15
  property string jobId: ""
  property string stage: ""
  property string previewPath: ""
  property string logText: ""
  property bool busy: false

  function open(payloadJson) {
    var payload = {}
    try { payload = JSON.parse(payloadJson || "{}") || {} } catch (e) {}
    if (payload.file)
      root.filePath = String(payload.file)
    if (payload.vault)
      root.vaultPath = String(payload.vault)
    if (payload.subject)
      root.subject = String(payload.subject)
    root.opened = true
    root.logText = ""
    root.stage = ""
    root.jobId = ""
    root.previewPath = ""
    if (!proc.running)
      root.busy = false
    if (payload.autostart === true)
      Qt.callLater(root.inspectFile)
    configProc.running = true
  }

  function close() {
    root.opened = false
  }

  function dismiss() {
    if (root.shell && typeof root.shell.hide === "function")
      root.shell.hide((root.manifest && root.manifest.id) || "qiuye.logos")
    else
      close()
  }

  function appendLog(line) {
    var next = root.logText === "" ? line : root.logText + "\n" + line
    var lines = next.split("\n")
    if (lines.length > 200)
      lines = lines.slice(lines.length - 200)
    root.logText = lines.join("\n")
  }

  function runAction(args) {
    if (proc.running)
      return
    root.busy = true
    proc.command = args
    proc.running = true
  }

  function inspectFile() {
    if (root.filePath === "" || root.vaultPath === "")
      return
    root.jobId = ""
    root.previewPath = ""
    runAction(["logos", "inspect", root.filePath, "--vault", root.vaultPath,
      "--subject", root.subject === "" ? "Documento" : root.subject,
      "--mode", root.mode, "--json"])
  }

  function transcribe() {
    if (root.jobId === "")
      return
    runAction(["logos", "transcribe", root.jobId, "--json"])
  }

  function organize() {
    if (root.jobId === "")
      return
    runAction(["logos", "organize", root.jobId, "--max-links", String(root.maxLinks), "--json"])
  }

  function relink() {
    if (root.jobId === "")
      return
    runAction(["logos", "relink", root.jobId, "--max-links", String(root.maxLinks), "--json"])
  }

  function markReviewed() {
    if (root.jobId === "")
      return
    runAction(["logos", "review", root.jobId, "--all", "--json"])
  }

  function saveMaxLinks() {
    if (settingsProc.running)
      return
    settingsProc.command = ["logos", "config", "set", "links.max_per_note", String(root.maxLinks)]
    settingsProc.running = true
  }

  function apply() {
    if (root.jobId === "")
      return
    runAction(["logos", "apply", root.jobId, "--yes", "--json"])
  }

  function verify() {
    if (root.jobId === "")
      return
    runAction(["logos", "verify", root.jobId, "--vault", "--json"])
  }

  function openPreview() {
    if (root.previewPath !== "")
      Quickshell.execDetached(["xdg-open", root.previewPath])
  }

  function handleLine(line) {
    var event = Protocol.parseLine(line)
    if (!event)
      return
    if (event.event === "job") {
      root.jobId = String(event.id || "")
      root.stage = String(event.stage || "")
    }
    if (event.event === "preview") {
      root.previewPath = String(event.path || "")
      root.stage = "organized"
    }
    if (event.event === "done") {
      root.stage = String(event.stage || root.stage)
      if (event.preview)
        root.previewPath = String(event.preview)
    }
    appendLog(Protocol.describe(event))
  }

  PanelWindow {
    id: window
    visible: root.opened
    anchors { top: true; bottom: true; left: true; right: true }
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.namespace: "omarchy-logos"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive

    Rectangle {
      anchors.fill: parent
      color: Qt.rgba(0, 0, 0, 0.74)
      MouseArea {
        anchors.fill: parent
        onClicked: root.dismiss()
      }
    }

    Rectangle {
      id: card
      anchors.centerIn: parent
      width: Math.min(Style.space(1080), window.width - Style.space(80))
      height: Math.min(Style.space(760), window.height - Style.space(80))
      color: Commons.Color.popups.background
      radius: Style.cornerRadius
      border.width: 1
      border.color: Qt.rgba(1, 1, 1, 0.12)
      focus: true
      Keys.onEscapePressed: root.dismiss()

      MouseArea {
        anchors.fill: parent
        // Swallow clicks so the scrim does not close the panel.
        onWheel: function(wheel) { wheel.accepted = false }
        onClicked: {}
      }

      Column {
        anchors.fill: parent
        anchors.margins: Style.space(24)
        spacing: Style.space(12)

        Row {
          width: parent.width
          spacing: Style.space(12)
          Text {
            text: "Logos"
            color: Commons.Color.foreground
            font.family: Style.font.family
            font.pixelSize: Style.font.title
            font.bold: true
            textFormat: Text.PlainText
          }
          Text {
            anchors.verticalCenter: parent.verticalCenter
            text: "documento → note Obsidian collegate, senza riscrivere il testo"
            color: Qt.darker(Commons.Color.foreground, 1.5)
            font.family: Style.font.family
            font.pixelSize: Style.font.body
            textFormat: Text.PlainText
          }
        }

        Row {
          width: parent.width
          spacing: Style.space(8)
          TextField {
            width: parent.width - browseFile.width - Style.space(8)
            placeholderText: "PDF, DOCX o Markdown"
            text: root.filePath
            onTextChanged: root.filePath = text
          }
          Button {
            id: browseFile
            text: "Sfoglia file"
            bordered: true
            onClicked: filePicker.running = true
          }
        }

        Row {
          width: parent.width
          spacing: Style.space(8)
          TextField {
            width: parent.width - browseVault.width - Style.space(8)
            placeholderText: "Cartella vault (nuova o esistente)"
            text: root.vaultPath
            onTextChanged: root.vaultPath = text
          }
          Button {
            id: browseVault
            text: "Sfoglia vault"
            bordered: true
            onClicked: vaultPicker.running = true
          }
        }

        Row {
          width: parent.width
          spacing: Style.space(12)
          TextField {
            width: (parent.width - modeButtons.width - Style.space(24)) * 0.42
            placeholderText: "Materia (es. Analisi Matematica)"
            text: root.subject
            onTextChanged: root.subject = text
          }
          Row {
            id: modeButtons
            spacing: Style.space(6)
            Button {
              text: "Segui schema"
              selected: root.mode === "schema"
              bordered: true
              onClicked: root.mode = "schema"
            }
            Button {
              text: "Automatica"
              selected: root.mode === "auto"
              bordered: true
              onClicked: root.mode = "auto"
            }
          }
          TextField {
            width: Style.space(110)
            placeholderText: "max link"
            text: String(root.maxLinks)
            validator: IntValidator { bottom: 0; top: 50 }
            onEditingFinished: {
              var value = parseInt(text)
              root.maxLinks = isNaN(value) ? 15 : Math.max(0, Math.min(50, value))
              root.saveMaxLinks()
            }
          }
        }

        Flow {
          width: parent.width
          spacing: Style.space(8)
          Button { text: "Analizza"; bordered: true; enabled: !root.busy && root.filePath !== "" && root.vaultPath !== ""; onClicked: root.inspectFile() }
          Button { text: "Trascrivi"; bordered: true; enabled: !root.busy && root.jobId !== ""; onClicked: root.transcribe() }
          Button { text: "Organizza"; bordered: true; enabled: !root.busy && root.jobId !== ""; onClicked: root.organize() }
          Button { text: "Ricalcola link"; bordered: true; enabled: !root.busy && root.jobId !== ""; onClicked: root.relink() }
          Button { text: "Segna riviste"; bordered: true; enabled: !root.busy && root.jobId !== ""; onClicked: root.markReviewed() }
          Button { text: "Apri anteprima"; bordered: true; enabled: root.previewPath !== ""; onClicked: root.openPreview() }
          Button { text: "Scrivi nel vault"; bordered: true; enabled: !root.busy && root.jobId !== "" && root.stage === "organized"; onClicked: root.apply() }
          Button { text: "Verifica"; bordered: true; enabled: !root.busy && root.jobId !== ""; onClicked: root.verify() }
        }

        Text {
          width: parent.width
          text: root.jobId === "" ? "Scegli un documento e un vault." :
            ("Job: " + root.jobId + (root.stage === "" ? "" : " · " + root.stage))
          color: Qt.darker(Commons.Color.foreground, 1.45)
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          textFormat: Text.PlainText
          elide: Text.ElideRight
        }

        Rectangle {
          width: parent.width
          height: parent.height - y - Style.space(4)
          color: Qt.rgba(0, 0, 0, 0.18)
          radius: Style.cornerRadius
          border.width: 1
          border.color: Qt.rgba(1, 1, 1, 0.08)

          Flickable {
            anchors.fill: parent
            anchors.margins: Style.space(12)
            clip: true
            contentWidth: width
            contentHeight: log.implicitHeight
            TextArea {
              id: log
              width: parent.width
              text: root.logText
              readOnly: true
              selectByMouse: true
              wrapMode: TextEdit.Wrap
              color: Commons.Color.foreground
              font.family: Style.font.family
              font.pixelSize: Style.font.body
              textFormat: Text.PlainText
              background: Rectangle { color: "transparent" }
            }
          }
        }
      }

      DropArea {
        anchors.fill: parent
        onDropped: function(drop) {
          if (!drop.hasUrls || drop.urls.length === 0)
            return
          var path = decodeURIComponent(String(drop.urls[0]).replace("file://", ""))
          if (/\.(pdf|docx|md|markdown)$/i.test(path))
            root.filePath = path
        }
      }
    }
  }

  Process {
    id: filePicker
    command: ["zenity", "--file-selection",
      "--title=Logos — scegli un documento",
      "--file-filter=Documenti | *.pdf *.docx *.md *.markdown"]
    running: false
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        var value = String(text || "").trim()
        if (value !== "")
          root.filePath = value
      }
    }
  }

  Process {
    id: vaultPicker
    command: ["zenity", "--file-selection", "--directory",
      "--title=Logos — scegli il vault"]
    running: false
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        var value = String(text || "").trim()
        if (value !== "")
          root.vaultPath = value
      }
    }
  }

  Process {
    id: proc
    running: false
    command: []
    stdout: SplitParser {
      onRead: function(line) { root.handleLine(line) }
    }
    stderr: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        var value = String(text || "").trim()
        if (value !== "")
          root.appendLog(value)
      }
    }
    onExited: function(exitCode) {
      root.busy = false
      if (exitCode !== 0)
        root.appendLog("Processo terminato con codice " + exitCode)
      else
        root.appendLog("Operazione completata")
    }
  }

  Process {
    id: settingsProc
    running: false
    command: []
    onExited: function(exitCode) {
      if (exitCode !== 0)
        root.appendLog("Impossibile salvare il limite link")
    }
  }

  Process {
    id: configProc
    running: false
    command: ["logos", "config", "get", "links.max_per_note"]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        var value = parseInt(String(text || "").trim())
        if (!isNaN(value))
          root.maxLinks = Math.max(0, Math.min(50, value))
      }
    }
  }
}
