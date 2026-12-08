pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "EventProtocol.js" as Protocol

Item {
  id: root
  property var controller: null
  focus: true
  implicitHeight: column.implicitHeight

  readonly property color foreground: root.controller && root.controller.bar
    ? root.controller.bar.foreground : Commons.Color.foreground
  readonly property color accent: Commons.Color.accent
  readonly property color dim: Qt.darker(root.foreground, 1.5)
  readonly property string fontFamily: root.controller && root.controller.bar
    ? root.controller.bar.fontFamily : Style.font.family

  property string filePath: ""
  property string vaultPath: ""
  property string subject: ""
  property string mode: "schema"
  property int maxLinks: 15
  property string jobId: ""
  property string stage: ""
  property string jobVisionModel: ""
  property string jobTextModel: ""
  property string previewPath: ""
  property string logText: ""
  property bool busy: false

  property bool keyPresent: false
  property string keyDraft: ""
  property var models: [
    { id: "deepseek-flash", label: "DeepSeek Flash", vision: true, note: "Legge immagini e formule" },
    { id: "deepseek-v4-pro", label: "DeepSeek V4 Pro", vision: false, note: "Solo testo" }
  ]
  property string visionModel: "deepseek-flash"
  property string textModel: "deepseek-flash"
  property string visionCustomValue: ""
  property string textCustomValue: ""

  readonly property string stageLabel: {
    if (root.stage === "inspected") return "Analizzato"
    if (root.stage === "transcribed") return "Trascritto"
    if (root.stage === "organized") return "Anteprima pronta"
    if (root.stage === "applied") return "Scritto"
    if (root.stage === "verified") return "Verificato"
    return root.jobId === "" ? "Pronto" : root.stage
  }

  readonly property string jobLine: root.jobId === ""
    ? "Nessun job: scegli un documento e premi Analizza."
    : "Job " + root.jobId + (root.jobVisionModel === "" ? "" :
        " · vision " + root.jobVisionModel + " · testo " + root.jobTextModel)

  readonly property var visionOptions: root.buildModelOptions(true, root.visionModel)
  readonly property var textOptions: root.buildModelOptions(false, root.textModel)

  readonly property string visionWarning: {
    var id = root.currentVisionModel()
    if (id === "") return "Scegli un modello per la visione."
    for (var i = 0; i < root.models.length; i++) {
      if (root.models[i].id === id)
        return root.models[i].vision ? "" : "Questo modello è solo testo: i PDF non possono essere trascritti."
    }
    return "Modello personalizzato: verifica che accetti immagini."
  }

  function currentVisionModel() {
    return root.visionModel === "__custom__" ? root.visionCustomValue.trim() : root.visionModel
  }

  function currentTextModel() {
    return root.textModel === "__custom__" ? root.textCustomValue.trim() : root.textModel
  }

  function buildModelOptions(visionOnly, current) {
    var options = []
    for (var i = 0; i < root.models.length; i++) {
      var model = root.models[i]
      if (visionOnly && !model.vision) continue
      options.push({ value: model.id, label: model.label })
    }
    if (current !== "" && current !== "__custom__") {
      var found = false
      for (var j = 0; j < options.length; j++)
        if (options[j].value === current) found = true
      if (!found)
        options.push({ value: current, label: current + " (personalizzato)" })
    }
    options.push({ value: "__custom__", label: "Personalizzato…" })
    return options
  }

  function appendLog(line) {
    if (!line) return
    var next = root.logText === "" ? String(line) : root.logText + "\n" + String(line)
    var lines = next.split("\n")
    if (lines.length > 160) lines = lines.slice(lines.length - 160)
    root.logText = lines.join("\n")
  }

  function refreshStatus() {
    if (statusProc.running) return
    statusProc.running = true
  }

  function applyStatus(text) {
    try {
      var data = JSON.parse(String(text || ""))
    } catch (e) {
      root.appendLog("Stato provider non leggibile")
      return
    }
    root.models = data.models && data.models.length > 0 ? data.models : root.models
    root.keyPresent = data.key_present === true
    if (data.vision_model) root.visionModel = String(data.vision_model)
    if (data.text_model) root.textModel = String(data.text_model)
    if (data.links && typeof data.links.max_per_note === "number")
      root.maxLinks = Math.max(0, Math.min(50, data.links.max_per_note))
  }

  function saveModel(role, value) {
    if (!value || settingsProc.running) return
    settingsProc.command = ["logos", "config", "set",
      role === "vision" ? "provider.vision_model" : "provider.text_model", value]
    settingsProc.running = true
  }

  function saveMaxLinks() {
    if (settingsProc.running) return
    settingsProc.command = ["logos", "config", "set", "links.max_per_note", String(root.maxLinks)]
    settingsProc.running = true
  }

  function onVisionChanged(value) {
    if (value === "__custom__") {
      root.visionModel = "__custom__"
      root.visionCustomValue = ""
      return
    }
    root.visionModel = value
    root.visionCustomValue = ""
    root.saveModel("vision", value)
  }

  function onTextChangedModel(value) {
    if (value === "__custom__") {
      root.textModel = "__custom__"
      root.textCustomValue = ""
      return
    }
    root.textModel = value
    root.textCustomValue = ""
    root.saveModel("text", value)
  }

  function saveCustomModel(role) {
    var value = String(role === "vision" ? root.visionCustomValue : root.textCustomValue).trim()
    if (value === "") return
    if (role === "vision") {
      root.visionModel = value
      root.visionCustomValue = value
    } else {
      root.textModel = value
      root.textCustomValue = value
    }
    root.saveModel(role, value)
  }

  function saveKey() {
    if (root.keyDraft.trim() === "" || keyProc.running) return
    keyProc.stdinEnabled = true
    keyProc.running = true
  }

  function testText() {
    if (testProc.running) return
    testProc.command = ["logos", "providers", "test"]
    testProc.running = true
  }

  function testVision() {
    if (testProc.running) return
    testProc.command = ["logos", "providers", "test", "--vision"]
    testProc.running = true
  }

  function runAction(args) {
    if (proc.running) return
    root.busy = true
    proc.command = args
    proc.running = true
  }

  function inspectFile() {
    if (root.filePath === "" || root.vaultPath === "") {
      root.appendLog("Scegli un documento e una cartella vault.")
      return
    }
    var vision = root.currentVisionModel()
    var text = root.currentTextModel()
    if (vision === "" || text === "") {
      root.appendLog("Scegli un modello AI valido.")
      return
    }
    root.jobId = ""
    root.previewPath = ""
    root.jobVisionModel = vision
    root.jobTextModel = text
    root.runAction(["logos", "inspect", root.filePath, "--vault", root.vaultPath,
      "--subject", root.subject === "" ? "Documento" : root.subject,
      "--mode", root.mode, "--vision-model", vision, "--text-model", text, "--json"])
  }

  function transcribe() {
    if (root.jobId !== "") root.runAction(["logos", "transcribe", root.jobId, "--json"])
  }

  function organize() {
    if (root.jobId !== "")
      root.runAction(["logos", "organize", root.jobId, "--max-links", String(root.maxLinks), "--json"])
  }

  function relink() {
    if (root.jobId !== "")
      root.runAction(["logos", "relink", root.jobId, "--max-links", String(root.maxLinks), "--json"])
  }

  function markReviewed() {
    if (root.jobId !== "") root.runAction(["logos", "review", root.jobId, "--all", "--json"])
  }

  function apply() {
    if (root.jobId !== "") root.runAction(["logos", "apply", root.jobId, "--yes", "--json"])
  }

  function verify() {
    if (root.jobId !== "") root.runAction(["logos", "verify", root.jobId, "--vault", "--json"])
  }

  function openPreview() {
    if (root.previewPath !== "") Quickshell.execDetached(["xdg-open", root.previewPath])
  }

  function handleLine(line) {
    var event = Protocol.parseLine(line)
    if (!event) return
    if (event.event === "job") {
      root.jobId = String(event.id || "")
      root.stage = String(event.stage || "")
      if (event.vision_model) root.jobVisionModel = String(event.vision_model)
      if (event.text_model) root.jobTextModel = String(event.text_model)
    }
    if (event.event === "preview") {
      root.previewPath = String(event.path || "")
      root.stage = "organized"
    }
    if (event.event === "done") {
      root.stage = String(event.stage || root.stage)
      if (event.preview) root.previewPath = String(event.preview)
    }
    root.appendLog(Protocol.describe(event))
  }

  Keys.onEscapePressed: {
    if (root.controller && typeof root.controller.close === "function")
      root.controller.close()
  }

  Connections {
    target: root.controller
    enabled: root.controller !== null
    function onOpenedChanged() {
      if (root.controller && root.controller.opened) root.refreshStatus()
    }
  }

  Component.onCompleted: root.refreshStatus()

  Column {
    id: column
    width: parent.width
    spacing: Style.space(10)

    PanelHero {
      width: parent.width
      title: "Logos"
      meta: root.stageLabel
      foreground: root.foreground
      fontFamily: root.fontFamily
      iconComponent: Component {
        Text {
          text: "󰗚"
          textFormat: Text.PlainText
          color: root.foreground
          font.family: root.fontFamily
          font.pixelSize: Style.font.display
        }
      }
    }

    PanelSeparator { foreground: root.foreground }

    PanelSectionHeader { text: "Documento"; foreground: root.foreground; fontFamily: root.fontFamily }

    Row {
      id: fileRow
      width: parent.width
      spacing: Style.space(8)
      TextField {
        width: fileRow.width - browseFile.width - Style.space(8)
        foreground: root.foreground
        placeholderText: "PDF, DOCX o Markdown"
        text: root.filePath
        onTextChanged: root.filePath = text
      }
      Button {
        id: browseFile
        text: "Sfoglia"
        bordered: true
        foreground: root.foreground
        onClicked: filePicker.running = true
      }
    }

    Row {
      id: vaultRow
      width: parent.width
      spacing: Style.space(8)
      TextField {
        width: vaultRow.width - browseVault.width - Style.space(8)
        foreground: root.foreground
        placeholderText: "Cartella vault (nuova o esistente)"
        text: root.vaultPath
        onTextChanged: root.vaultPath = text
      }
      Button {
        id: browseVault
        text: "Sfoglia"
        bordered: true
        foreground: root.foreground
        onClicked: vaultPicker.running = true
      }
    }

    Row {
      id: metaRow
      width: parent.width
      spacing: Style.space(8)
      TextField {
        width: (metaRow.width - modeButtons.width - Style.space(16)) * 0.48
        foreground: root.foreground
        placeholderText: "Materia (es. Analisi Matematica)"
        text: root.subject
        onTextChanged: root.subject = text
      }
      Row {
        id: modeButtons
        spacing: Style.space(4)
        Button {
          text: "Segui schema"
          selected: root.mode === "schema"
          bordered: true
          foreground: root.foreground
          onClicked: root.mode = "schema"
        }
        Button {
          text: "Automatica"
          selected: root.mode === "auto"
          bordered: true
          foreground: root.foreground
          onClicked: root.mode = "auto"
        }
      }
    }

    PanelSeparator { foreground: root.foreground }
    PanelSectionHeader { text: "Modello AI"; foreground: root.foreground; fontFamily: root.fontFamily }

    Row {
      width: parent.width
      spacing: Style.space(8)
      Text {
        text: "DeepSeek"
        color: root.foreground
        font.family: root.fontFamily
        font.pixelSize: Style.font.body
        textFormat: Text.PlainText
      }
      Text {
        text: root.keyPresent ? "· chiave presente" : "· chiave assente"
        color: root.keyPresent ? Commons.Color.accent : Commons.Color.urgent
        font.family: root.fontFamily
        font.pixelSize: Style.font.bodySmall
        textFormat: Text.PlainText
      }
    }

    Row {
      id: modelRow
      width: parent.width
      spacing: Style.space(10)
      Dropdown {
        width: (modelRow.width - Style.space(10)) / 2
        label: "Visione PDF"
        value: root.visionModel
        options: root.visionOptions
        foreground: root.foreground
        fontFamily: root.fontFamily
        onChanged: function(value) { root.onVisionChanged(value) }
      }
      Dropdown {
        width: (modelRow.width - Style.space(10)) / 2
        label: "Testo e link"
        value: root.textModel
        options: root.textOptions
        foreground: root.foreground
        fontFamily: root.fontFamily
        onChanged: function(value) { root.onTextChangedModel(value) }
      }
    }

    TextField {
      width: parent.width
      visible: root.visionModel === "__custom__"
      foreground: root.foreground
      placeholderText: "ID modello vision personalizzato (deve leggere immagini)"
      text: root.visionCustomValue
      onTextChanged: root.visionCustomValue = text
      onEditingFinished: root.saveCustomModel("vision")
    }

    TextField {
      width: parent.width
      visible: root.textModel === "__custom__"
      foreground: root.foreground
      placeholderText: "ID modello testo personalizzato"
      text: root.textCustomValue
      onTextChanged: root.textCustomValue = text
      onEditingFinished: root.saveCustomModel("text")
    }

    Text {
      width: parent.width
      visible: root.visionWarning !== ""
      text: root.visionWarning
      color: Commons.Color.urgent
      font.family: root.fontFamily
      font.pixelSize: Style.font.bodySmall
      textFormat: Text.PlainText
      wrapMode: Text.Wrap
    }

    Row {
      width: parent.width
      spacing: Style.space(8)
      Text {
        text: "Prova il modello:"
        color: root.dim
        font.family: root.fontFamily
        font.pixelSize: Style.font.bodySmall
        textFormat: Text.PlainText
      }
      Button {
        text: "Testo"
        bordered: true
        foreground: root.foreground
        onClicked: root.testText()
      }
      Button {
        text: "Visione"
        bordered: true
        foreground: root.foreground
        onClicked: root.testVision()
      }
    }

    Row {
      id: keyRow
      width: parent.width
      spacing: Style.space(8)
      TextField {
        width: keyRow.width - saveKeyButton.width - Style.space(8)
        foreground: root.foreground
        password: true
        placeholderText: root.keyPresent ? "•••••••• (chiave salvata)" : "Incolla la chiave DeepSeek"
        text: root.keyDraft
        onTextChanged: root.keyDraft = text
      }
      Button {
        id: saveKeyButton
        text: "Salva chiave"
        bordered: true
        foreground: root.foreground
        enabled: root.keyDraft.trim() !== ""
        onClicked: root.saveKey()
      }
    }

    PanelSeparator { foreground: root.foreground }
    PanelSectionHeader { text: "Collegamenti"; foreground: root.foreground; fontFamily: root.fontFamily }

    Row {
      width: parent.width
      spacing: Style.space(12)
      NumberField {
        label: "Max link per nota"
        value: root.maxLinks
        from: 0
        to: 50
        stepSize: 1
        foreground: root.foreground
        accent: root.accent
        fontFamily: root.fontFamily
        onModified: function(value) {
          root.maxLinks = value
          root.saveMaxLinks()
        }
      }
      Button {
        text: "Ricalcola link"
        bordered: true
        foreground: root.foreground
        enabled: root.jobId !== "" && !root.busy
        onClicked: root.relink()
      }
    }

    PanelSeparator { foreground: root.foreground }

    Flow {
      width: parent.width
      spacing: Style.space(6)
      Button { text: "Analizza"; bordered: true; foreground: root.foreground; enabled: !root.busy && root.filePath !== "" && root.vaultPath !== ""; onClicked: root.inspectFile() }
      Button { text: "Trascrivi"; bordered: true; foreground: root.foreground; enabled: !root.busy && root.jobId !== ""; onClicked: root.transcribe() }
      Button { text: "Organizza"; bordered: true; foreground: root.foreground; enabled: !root.busy && root.jobId !== ""; onClicked: root.organize() }
      Button { text: "Segna riviste"; bordered: true; foreground: root.foreground; enabled: !root.busy && root.jobId !== ""; onClicked: root.markReviewed() }
      Button { text: "Apri anteprima"; bordered: true; foreground: root.foreground; enabled: root.previewPath !== ""; onClicked: root.openPreview() }
      Button { text: "Scrivi nel vault"; bordered: true; foreground: root.foreground; enabled: !root.busy && root.stage === "organized"; onClicked: root.apply() }
      Button { text: "Verifica"; bordered: true; foreground: root.foreground; enabled: !root.busy && root.jobId !== ""; onClicked: root.verify() }
    }

    Text {
      width: parent.width
      text: root.jobLine
      color: root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.bodySmall
      textFormat: Text.PlainText
      elide: Text.ElideRight
    }

    Rectangle {
      width: parent.width
      height: Style.space(120)
      color: Qt.rgba(0, 0, 0, 0.16)
      radius: Style.cornerRadius
      border.width: 1
      border.color: Qt.rgba(root.foreground.r, root.foreground.g, root.foreground.b, 0.10)

      Flickable {
        anchors.fill: parent
        anchors.margins: Style.space(8)
        clip: true
        contentWidth: width
        contentHeight: logArea.implicitHeight
        TextArea {
          id: logArea
          width: parent.width
          text: root.logText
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

  DropArea {
    anchors.fill: parent
    onDropped: function(drop) {
      if (!drop.hasUrls || drop.urls.length === 0) return
      var path = decodeURIComponent(String(drop.urls[0]).replace("file://", ""))
      if (/\.(pdf|docx|md|markdown)$/i.test(path)) root.filePath = path
    }
  }

  Process {
    id: filePicker
    command: ["zenity", "--file-selection", "--title=Logos — scegli un documento",
      "--file-filter=Documenti | *.pdf *.docx *.md *.markdown"]
    running: false
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        var value = String(text || "").trim()
        if (value !== "") root.filePath = value
      }
    }
  }

  Process {
    id: vaultPicker
    command: ["zenity", "--file-selection", "--directory", "--title=Logos — scegli il vault"]
    running: false
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        var value = String(text || "").trim()
        if (value !== "") root.vaultPath = value
      }
    }
  }

  Process {
    id: statusProc
    running: false
    command: ["logos", "providers", "status", "--json"]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: root.applyStatus(String(text || ""))
    }
    onExited: function(exitCode) {
      if (exitCode !== 0) root.appendLog("Impossibile leggere lo stato del provider")
    }
  }

  Process {
    id: settingsProc
    running: false
    command: []
    onExited: function(exitCode) {
      if (exitCode !== 0) root.appendLog("Impossibile salvare l'impostazione")
    }
  }

  Process {
    id: keyProc
    running: false
    command: ["logos", "config", "set-key"]
    stdinEnabled: true
    onStarted: {
      var value = String(root.keyDraft || "")
      root.keyDraft = ""
      if (value !== "") write(value + "\n")
      stdinEnabled = false
    }
    onExited: function(exitCode) {
      if (exitCode === 0) {
        root.appendLog("Chiave salvata")
        root.refreshStatus()
      } else {
        root.appendLog("Impossibile salvare la chiave")
      }
    }
  }

  Process {
    id: testProc
    running: false
    command: []
    stderr: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        var value = String(text || "").trim()
        if (value !== "") root.appendLog(value)
      }
    }
    onExited: function(exitCode) {
      if (exitCode !== 0) root.appendLog("Test terminato con codice " + exitCode)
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
        if (value !== "") root.appendLog(value)
      }
    }
    onExited: function(exitCode) {
      root.busy = false
      if (exitCode !== 0) root.appendLog("Processo terminato con codice " + exitCode)
      else root.appendLog("Operazione completata")
    }
  }
}
