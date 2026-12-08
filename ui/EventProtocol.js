.pragma library

// Pure parsing/formatting for the NDJSON event stream. Kept out of the panel
// QML so the panel never trusts a provider payload with QML markup.

function parseLine(line) {
	var value
	try {
		value = JSON.parse(String(line || ""))
	} catch (e) {
		return null
	}
	if (!value || typeof value !== "object" || typeof value.event !== "string")
		return null
	return value
}

function clamp(value, min, max) {
	var number = Number(value)
	if (!isFinite(number))
		return min
	return Math.max(min, Math.min(max, number))
}

function short(value, limit) {
	var text = String(value === undefined || value === null ? "" : value)
	if (text.length <= limit)
		return text
	return text.slice(0, limit - 1) + "…"
}

function describe(event) {
	if (!event)
		return ""
	var name = String(event.event)
	if (name === "job")
		return "Job " + short(event.id, 60) + " · " + short(event.stage, 20) +
			" · " + clamp(event.pages, 0, 100000) + " pagine · " +
			clamp(event.words, 0, 10000000) + " parole"
	if (name === "phase")
		return "Fase: " + short(event.phase, 30)
	if (name === "progress")
		return short(event.label, 80) + " (" + clamp(event.done, 0, 100000) + "/" +
			clamp(event.total, 0, 100000) + ")"
	if (name === "warning")
		return "Avviso [" + short(event.code, 30) + "]: " + short(event.message, 240)
	if (name === "error")
		return "Errore [" + short(event.code, 30) + "]: " + short(event.message, 300)
	if (name === "preview")
		return "Anteprima: " + short(event.path, 240) + " · note " +
			clamp(event.notes, 0, 100000) + " · link " + clamp(event.links, 0, 100000)
	if (name === "done")
		return "Fatto: " + short(event.message, 240)
	if (name === "info")
		return short(event.message, 300)
	return name + ": " + short(JSON.stringify(event), 300)
}
