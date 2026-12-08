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
  implicitHeight: root.activeStep === 0
    ? Style.space(650)
    : root.activeStep === 1 ? Style.space(420) : Style.space(440)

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
  property int activeStep: 0

  property bool keyPresent: false
  property string keyDraft: ""
  property bool keyExpanded: false
  property var models: [
    { id: "deepseek-flash", label: "DeepSeek Flash", vision: true, note: "Legge immagini e formule" },
    { id: "deepseek-v4-pro", label: "DeepSeek V4 Pro", vision: false, note: "Solo testo" }
  ]
  property string visionModel: "deepseek-flash"
  property string textModel: "deepseek-flash"
  property string visionCustomValue: ""
  property string textCustomValue: ""
  property var summary: ({})

  property int progressDone: 0
  property int progressTotal: 0
  property string progressLabel: ""

  readonly property string stageLabel: {
    if (root.stage === "inspected") return "Analizzato"
    if (root.stage === "transcribed") return "Trascritto"
    if (root.stage === "organized") return "Anteprima pronta"
    if (root.stage === "applied") return "Scritto"
    if (root.stage === "verified") return "Verificato"
    return root.jobId === "" ? "Pronto" : root.stage
  }

  readonly property string primaryLabel: {
    if (root.activeStep === 0) return "Analizza"
    if (root.activeStep === 1) {
      if (root.stage === "inspected") return "Trascrivi"
      if (root.stage === "transcribed") return "Organizza"
      if (root.stage === "organized") return "Vai al risultato"
      return "Attendi"
    }
    if (root.stage === "organized") return "Scrivi nel vault"
    if (root.stage === "applied" || root.stage === "verified") return "Verifica"
    return "Attendi"
  }

  readonly property bool primaryEnabled: {
    if (root.busy) return false
    if (root.activeStep === 0) return root.filePath !== "" && root.vaultPath !== ""
    if (root.jobId === "") return false
    if (root.activeStep === 1) return ["inspected", "transcribed", "organized"].indexOf(root.stage) >= 0
    return ["organized", "applied", "verified"].indexOf(root.stage) >= 0
  }

  readonly property string costLabel: "$" + Number(root.summaryValue("cost_usd", 0)).toFixed(4)

  readonly property string warningsText: {
    var parts = []
    var warnings = root.summary && root.summary.warnings ? root.summary.warnings : []
    for (var i = 0; i < warnings.length && i < 2; i++) parts.push(String(warnings[i]))
    var formulas = Number(root.summaryValue("formula_pages", 0))
    var reviewed = Number(root.summaryValue("reviewed_pages", 0))
    if (formulas > reviewed) {
      var remaining = formulas - reviewed
      parts.push(remaining === 1
        ? "1 pagina con formule da rivedere"
        : remaining + " pagine con formule da rivedere")
    }
    return parts.join(" · ")
  }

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

  function summaryValue(key, fallback) {
    if (root.summary && root.summary[key] !== undefined && root.summary[key] !== null)
      return root.summary[key]
    return fallback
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
      if (!found) options.push({ value: current, label: current + " (personalizzato)" })
    }
    options.push({ value: "__custom__", label: "Personalizzato…" })
    return options
  }

  function appendLog(line) {
    if (!line) return
    var next = root.logText === "" ? String(line) : root.logText + "\n" + String(line)
    var lines = next.split("\n")
    if (lines.length > 180) lines = lines.slice(lines.length - 180)
    root.logText = lines.join("\n")
  }

  function refreshStatus() {
    if (!statusProc.running) statusProc.running = true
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

  function refreshJobStatus() {
    if (root.jobId === "") return
    if (jobStatusProc.running) return
    jobStatusProc.command = ["logos", "jobs", "status", root.jobId, "--json"]
    jobStatusProc.running = true
  }

  function applyJobStatus(text) {
    try {
      var data = JSON.parse(String(text || ""))
    } catch (e) {
      return
    }
    root.summary = data
    root.stage = String(data.stage || root.stage)
    root.jobVisionModel = String(data.vision_model || root.jobVisionModel)
    root.jobTextModel = String(data.text_model || root.jobTextModel)
    if (data.preview) root.previewPath = String(data.preview)
    if (root.jobId === "" && data.job) root.jobId = String(data.job)
    if (root.activeStep === 0 && root.jobId !== "") root.activeStep = 1
    if (root.stage === "organized" || root.stage === "applied" || root.stage === "verified")
      root.activeStep = 2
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

  function pickFile() {
    if (!filePicker.running) filePicker.running = true
  }

  function pickVault() {
    if (!vaultPicker.running) vaultPicker.running = true
  }

  function runAction(args) {
    if (proc.running) return
    root.busy = true
    root.progressDone = 0
    root.progressTotal = 0
    root.progressLabel = ""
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
    root.summary = ({})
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

  function generateLinks() {
    if (root.jobId !== "")
      root.runAction(["logos", "link", root.jobId, "--max-links", String(root.maxLinks), "--json"])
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
    if (root.previewPath === "") return
    var url = "file://" + encodeURI(root.previewPath)
    Quickshell.execDetached(["omarchy-launch-browser", url])
    if (root.controller && typeof root.controller.close === "function")
      root.controller.close()
  }

  function goStep(index) {
    if (index > 0 && root.jobId === "") return
    root.activeStep = index
  }

  function stepDone(index) {
    if (index === 0) return root.jobId !== ""
    if (index === 1) return ["organized", "applied", "verified"].indexOf(root.stage) >= 0
    return root.stage === "verified"
  }

  function runPrimary() {
    if (root.activeStep === 0) return root.inspectFile()
    if (root.activeStep === 1) {
      if (root.stage === "inspected") return root.transcribe()
      if (root.stage === "transcribed") return root.organize()
      if (root.stage === "organized") return root.goStep(2)
      return
    }
    if (root.stage === "organized") return root.apply()
    if (root.stage === "applied" || root.stage === "verified") return root.verify()
  }

  function resetJob() {
    root.jobId = ""
    root.stage = ""
    root.summary = ({})
    root.previewPath = ""
    root.logText = ""
    root.progressDone = 0
    root.progressTotal = 0
    root.progressLabel = ""
    root.activeStep = 0
  }

  function handleLine(line) {
    var event = Protocol.parseLine(line)
    if (!event) return
    if (event.event === "job") {
      root.jobId = String(event.id || "")
      root.stage = String(event.stage || "")
      if (event.vision_model) root.jobVisionModel = String(event.vision_model)
      if (event.text_model) root.jobTextModel = String(event.text_model)
      root.activeStep = 1
      root.refreshJobStatus()
    }
    if (event.event === "progress") {
      root.progressDone = Number(event.done || 0)
      root.progressTotal = Number(event.total || 0)
      root.progressLabel = String(event.label || "")
    }
    if (event.event === "preview") {
      root.previewPath = String(event.path || "")
      root.stage = "organized"
      root.activeStep = 2
    }
    if (event.event === "done") {
      root.stage = String(event.stage || root.stage)
      if (event.preview) root.previewPath = String(event.preview)
      if (root.stage === "organized" || root.stage === "applied" || root.stage === "verified")
        root.activeStep = 2
      root.refreshJobStatus()
    }
    root.appendLog(Protocol.describe(event))
  }

  Keys.onEscapePressed: {
    if (root.controller && typeof root.controller.close === "function")
      root.controller.close()
  }

  Shortcut { sequence: "Ctrl+Return"; onActivated: root.runPrimary() }
  Shortcut { sequence: "Ctrl+1"; onActivated: root.goStep(0) }
  Shortcut { sequence: "Ctrl+2"; onActivated: root.goStep(1) }
  Shortcut { sequence: "Ctrl+3"; onActivated: root.goStep(2) }

  Connections {
    target: root.controller
    enabled: root.controller !== null
    function onOpenedChanged() {
      if (!root.controller || !root.controller.opened) return
      root.refreshStatus()
      root.refreshJobStatus()
    }
  }

  Component.onCompleted: root.refreshStatus()

  PanelHero {
    id: hero
    anchors.top: parent.top
    anchors.left: parent.left
    anchors.right: parent.right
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

  Row {
    id: steps
    anchors.top: hero.bottom
    anchors.topMargin: Style.space(6)
    anchors.left: parent.left
    anchors.right: parent.right
    spacing: Style.space(4)

    Button {
      text: (root.stepDone(0) ? "✓ " : "") + "1 Prepara"
      selected: root.activeStep === 0
      bordered: true
      focusable: true
      foreground: root.foreground
      onClicked: root.goStep(0)
    }
    Button {
      text: (root.stepDone(1) ? "✓ " : "") + "2 Elabora"
      selected: root.activeStep === 1
      bordered: true
      focusable: true
      foreground: root.foreground
      enabled: root.jobId !== ""
      onClicked: root.goStep(1)
    }
    Button {
      text: (root.stepDone(2) ? "✓ " : "") + "3 Risultato"
      selected: root.activeStep === 2
      bordered: true
      focusable: true
      foreground: root.foreground
      enabled: root.jobId !== "" && ["organized", "applied", "verified"].indexOf(root.stage) >= 0
      onClicked: root.goStep(2)
    }
  }

  PanelSeparator {
    id: stepsSeparator
    anchors.top: steps.bottom
    anchors.topMargin: Style.space(6)
    anchors.left: parent.left
    anchors.right: parent.right
    foreground: root.foreground
  }

  Flickable {
    id: body
    anchors.top: stepsSeparator.bottom
    anchors.topMargin: Style.space(8)
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.bottom: footer.top
    anchors.bottomMargin: Style.space(8)
    clip: true
    contentWidth: width
    contentHeight: loader.item ? loader.item.implicitHeight : 0

    Loader {
      id: loader
      width: body.width
      sourceComponent: root.activeStep === 0
        ? prepareComponent
        : root.activeStep === 1 ? runComponent : resultComponent
    }
  }

  Column {
    id: footer
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.bottom: parent.bottom
    spacing: Style.space(4)

    PanelSeparator { width: parent.width; foreground: root.foreground }

    Row {
      width: parent.width
      spacing: Style.space(6)
      Button {
        text: root.primaryLabel
        selected: true
        bordered: true
        focusable: true
        foreground: root.foreground
        enabled: root.primaryEnabled
        onClicked: root.runPrimary()
      }
      Button {
        text: "Apri anteprima"
        bordered: true
        focusable: true
        foreground: root.foreground
        visible: root.previewPath !== ""
        onClicked: root.openPreview()
      }
      Button {
        text: "Nuovo import"
        bordered: true
        focusable: true
        foreground: root.foreground
        visible: root.jobId !== ""
        enabled: !root.busy
        onClicked: root.resetJob()
      }
    }

    Text {
      width: parent.width
      text: root.jobId === ""
        ? "Scegli un documento, un vault e premi Analizza."
        : "Job " + root.jobId + " · " + root.stageLabel + " · " + root.costLabel
      color: root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.bodySmall
      textFormat: Text.PlainText
      elide: Text.ElideRight
    }
  }

  Component {
    id: prepareComponent
    PrepareStep { controller: root }
  }

  Component {
    id: runComponent
    RunStep { controller: root }
  }

  Component {
    id: resultComponent
    ResultStep { controller: root }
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
    id: jobStatusProc
    running: false
    command: []
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: root.applyJobStatus(String(text || ""))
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
        root.keyExpanded = false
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
      root.refreshJobStatus()
    }
  }
}
