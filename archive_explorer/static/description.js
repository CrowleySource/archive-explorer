// The form for an archival description (ISAD(G)). Used for each document and for the whole fonds.
import { attempt, h, say } from "./dom.js";
import { t } from "./i18n.js";

const LABELS = {
  reference_code: "Reference code", title: "Title", date: "Date", level: "Level of description",
  extent: "Extent", creator: "Creator", scope: "Scope and content", access: "Conditions of access",
  language: "Language", notes: "Notes", type: "Type of document", series: "Series", addressee: "Addressee",
  repository: "Archive or institution that keeps it", history: "Administrative or biographical history",
};
const REASONS = {
  words: "from typical words in the text", dateline: "from the date at the start of a line",
  formula: "from a formula of official documents", heading: "from the heading", "first date": "the first date in the text",
  letterhead: "from the letterhead", signature: "from the signature", greeting: "from the greeting",
  composed: "composed from type, names and date", "names found": "from the names found",
  numbering: "from the number in this archive", "one file is one document": "one file is taken as one document",
  "pages in the file": "from the number of pages", "language of the OCR": "the language used to read the scan",
  "document type": "from the type of document", "from the documents": "from the documents in the archive",
};
const LONG = new Set(["scope", "notes", "access", "history"]);

/**
 * fields: {name: {value, source, suggestion, rule, essential}}
 * save(values): sends changes and resolves to true if they were accepted
 * current(): the fields after saving; evidence(start, end): show a part of the text on the scan
 */
export function drawDescription(box, fields, { save, current, evidence, names = [] }) {
  const redraw = (focus) => {
    // Saving one field must not lose what is being written in another one.
    const unsaved = [...box.querySelectorAll("[data-changed]")].filter((input) => input.id !== `field-${focus}`);
    drawDescription(box, current(), { save, current, evidence, names });
    for (const { id, value } of unsaved) {
      const input = box.querySelector(`#${id}`);
      input.value = value;
      input.oninput();
    }
    if (focus) box.querySelector(`#field-${focus}`)?.focus();
  };
  const suggested = Object.entries(fields).filter(([, f]) => f.source === "machine");
  const missing = Object.entries(fields).filter(([, f]) => f.essential && !f.value);

  const drawField = ([name, field]) => {
    const id = `field-${name}`, isSuggested = field.source === "machine";
    const input = LONG.has(name) ? h("textarea", { id, rows: 3, value: field.value || "" })
      : h("input", { id, value: field.value || "", list: name === "creator" || name === "addressee" ? "all-names" : null, autocomplete: "off" });
    input.setAttribute("aria-describedby", `${id}-note`);
    const button = h("button", { class: isSuggested ? "" : "hidden" }, t("Confirm"));
    input.oninput = () => {
      input.dataset.changed = "";
      button.classList.remove("hidden");
      button.textContent = t("Save");
    };
    const s = field.suggestion;
    const reason = s && t(REASONS[s.reason] || s.reason);
    const showEvidence = s && s.start !== null && s.start !== undefined && evidence;
    const note = isSuggested
      ? [h("span", { class: "pencil" }, `${t("Suggested")}: ${reason}`),
        showEvidence ? h("button", { type: "button", class: "link", onclick: () => evidence(s.start, s.end) }, t("Show on the scan")) : null]
      : field.source === "archivist"
        ? [h("span", { class: "stamp" }, t("Confirmed")),
          s && s.value !== field.value ? h("span", { class: "pencil" }, t("The program suggested: {value}", s)) : null]
        : field.essential ? h("span", { class: "missing" }, t("Missing: required by the standard")) : "";
    return h("form", { class: `field ${field.source || "blank"}`, onsubmit: (event) => {
      event.preventDefault();
      attempt(async () => {
        if (await save({ [name]: input.value })) {
          say(t("“{field}” saved", { field: t(LABELS[name]) }));
          redraw(name);
        }
      });
    } },
    h("label", { for: id }, t(LABELS[name]), field.rule ? h("span", { class: "rule" }, ` ISAD(G) ${field.rule}`) : ""),
    h("div", { class: "entry-line" }, input, button),
    h("p", { id: `${id}-note`, class: "note" }, note));
  };

  box.replaceChildren(
    h("div", { class: "text-tools" },
      h("p", {}, missing.length ? h("span", { class: "missing" }, t("Still missing: {fields}", { fields: missing.map(([name]) => t(LABELS[name])).join(", ") }))
        : t(suggested.length ? "The six essential elements are filled in, but some are only suggestions." : "The six essential elements are confirmed.")),
      h("button", { type: "button", disabled: !suggested.length, onclick: async () => {
        if (await save(Object.fromEntries(suggested.map(([name, f]) => [name, f.value])))) {
          say(t("All suggestions confirmed"));
          redraw();
        }
      } }, t("Confirm all suggestions"))),
    h("div", { class: "fields" }, Object.entries(fields).map(drawField)),
    h("datalist", { id: "all-names" }, names.filter((e) => e.label !== "LOC").slice(0, 500).map((e) => h("option", { value: e.name }))));
}
