"use strict";

const { Plugin } = require("obsidian");

const MARKER = '-file:"_Indice"';
const ROW_CLASS = "logos-index-toggle";
const CHECK_CLASS = "logos-index-checkbox";
const MARKER_RE = /-(?:file|path)\s*:\s*["']?_Indice["']?/gi;
const MARKER_TEST_RE = /-(?:file|path)\s*:\s*["']?_Indice["']?/i;

/**
 * The graph view has no public filter API, so this companion plugin touches the
 * same DOM controls Obsidian itself renders. The toggle is intentionally small:
 * it only adds/removes one filter term and leaves every other filter untouched.
 */
module.exports = class LogosGraphFilter extends Plugin {
  async onload() {
    const saved = await this.loadData();
    this.savedHidden = !!(saved && saved.hidden);

    this.observer = new MutationObserver(() => this.scheduleRefresh());
    this.observer.observe(document.body, { childList: true, subtree: true });

    this.app.workspace.onLayoutReady(() => this.refresh());
    this.registerEvent(this.app.workspace.on("layout-change", () => this.refresh()));
    this.registerEvent(this.app.workspace.on("active-leaf-change", () => this.refresh()));

    this.addRibbonIcon("eye-off", "Logos: nascondi/mostra indice nel grafo", () => {
      this.toggleAll();
    });
    this.addCommand({
      id: "toggle-index-filter",
      name: "Nascondi/mostra indice Logos nel grafo",
      callback: () => this.toggleAll(),
    });
  }

  onunload() {
    if (this.observer) this.observer.disconnect();
    if (this.refreshTimer) window.clearTimeout(this.refreshTimer);
    document.querySelectorAll("." + ROW_CLASS).forEach((row) => row.remove());
  }

  scheduleRefresh() {
    if (this.refreshTimer) window.clearTimeout(this.refreshTimer);
    this.refreshTimer = window.setTimeout(() => {
      this.refreshTimer = null;
      this.refresh();
    }, 60);
  }

  graphSections() {
    const sections = [];
    for (const leaf of this.app.workspace.getLeavesOfType("graph")) {
      const container = leaf.view && leaf.view.containerEl;
      const controls = container && container.querySelector(".graph-controls");
      if (!controls) continue;
      const section = this.findFilterSection(controls);
      if (section) sections.push(section);
    }
    return sections;
  }

  findFilterSection(controls) {
    const sections = Array.from(controls.querySelectorAll(".graph-control-section"));
    return (
      sections.find((section) => {
        const header = section.querySelector(".graph-control-section-header");
        return /filter|filtri/i.test((header && header.textContent) || "");
      }) ||
      sections[0] ||
      null
    );
  }

  findFilterInput(section) {
    return section.querySelector('input[type="text"]') || section.querySelector("input");
  }

  hasMarker(value) {
    return MARKER_TEST_RE.test(String(value || ""));
  }

  withMarker(value, hide) {
    let query = String(value || "")
      .replace(MARKER_RE, "")
      .replace(/\s+/g, " ")
      .trim();
    if (hide) query = query ? query + " " + MARKER : MARKER;
    return query;
  }

  refresh() {
    for (const section of this.graphSections()) {
      let row = section.querySelector("." + ROW_CLASS);
      if (!row) row = this.createRow(section);
      this.syncRow(section, row);
    }
  }

  createRow(section) {
    const content = section.querySelector(".graph-control-section-content") || section;
    const row = document.createElement("div");
    row.className = "setting-item mod-toggle " + ROW_CLASS;

    const info = document.createElement("div");
    info.className = "setting-item-info";
    const name = document.createElement("div");
    name.className = "setting-item-name";
    name.textContent = "Nascondi indice Logos";
    const description = document.createElement("div");
    description.className = "setting-item-description";
    description.textContent = "Esclude le note _Indice dal grafo.";
    info.appendChild(name);
    info.appendChild(description);

    const control = document.createElement("div");
    control.className = "setting-item-control";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.className = CHECK_CLASS;
    checkbox.addEventListener("change", () => this.setSectionHidden(section, checkbox.checked));

    control.appendChild(checkbox);
    row.appendChild(info);
    row.appendChild(control);
    content.appendChild(row);
    return row;
  }

  syncRow(section, row) {
    const checkbox = row.querySelector("." + CHECK_CLASS);
    const input = this.findFilterInput(section);
    if (!checkbox) return;
    if (input && this.savedHidden && !this.hasMarker(input.value)) {
      input.value = this.withMarker(input.value, true);
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("change", { bubbles: true }));
    }
    checkbox.checked = input ? this.hasMarker(input.value) : this.savedHidden;
  }

  setSectionHidden(section, hide) {
    const input = this.findFilterInput(section);
    if (!input) return;
    const next = this.withMarker(input.value, hide);
    if (input.value === next) return;
    input.value = next;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    this.savedHidden = hide;
    this.saveData({ hidden: hide });
    this.refresh();
  }

  toggleAll() {
    const sections = this.graphSections();
    if (sections.length === 0) {
      this.savedHidden = !this.savedHidden;
      this.saveData({ hidden: this.savedHidden });
      return;
    }
    const hide = !sections.some((section) => {
      const input = this.findFilterInput(section);
      return input && this.hasMarker(input.value);
    });
    for (const section of sections) this.setSectionHidden(section, hide);
  }
};
