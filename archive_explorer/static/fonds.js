// The description of the whole archive, and the export.
import { get, put } from "./api.js";
import { drawDescription } from "./description.js";
import { $, attempt, h } from "./dom.js";
import { t } from "./i18n.js";

const FORMATS = [
  ["ead", "EAD3 (XML)", "Finding aid for archival software: fonds, series and documents."],
  ["rico", "RiC-O (Turtle)", "Linked data with the ontology of the International Council on Archives."],
  ["csv", "CSV", "One row for each document, for a spreadsheet."],
];

export async function showFonds(main) {
  let fields = await get("fonds");
  const accepted = h("input", { type: "checkbox", id: "only-accepted" });
  const base = h("input", { id: "base", type: "url", value: "http://example.org/archive/", pattern: "https?://.+/" });
  const download = (format) => {
    const values = { only_accepted: accepted.checked, ...(format === "rico" ? { base: base.value } : {}) };
    location.href = `/api/export/${format}?${new URLSearchParams(values)}`;
  };
  main.replaceChildren(h("section", { class: "page" },
    h("h1", {}, t("Fonds and export")),
    h("p", { class: "intro" }, t("Describe the archive as a whole. The documents are grouped in series below it.")),
    h("div", { id: "fonds-form" }),
    h("h2", {}, t("Export")),
    h("label", { class: "check" }, accepted, " ", t("Only what has been confirmed by an archivist")),
    h("p", { class: "note" }, t("Without this, the files also contain suggestions. Each document says which values nobody has checked.")),
    h("ul", { class: "exports" }, FORMATS.map(([format, name, text]) => h("li", {},
      h("div", {}, h("b", {}, name), h("p", {}, t(text)),
        format === "rico" ? h("label", {}, t("Start of the web addresses"), " ", base) : null),
      h("button", { type: "button", onclick: () => download(format) }, t("Download")))))));
  const draw = () => drawDescription($("fonds-form"), fields, {
    save: async (values) => {
      const answer = await attempt(() => put("fonds", values));
      if (answer) fields = answer;
      return Boolean(answer);
    },
    current: () => fields });
  draw();
}
