// The list of documents: search, filters and timeline. The chosen document opens beside it.
import { get } from "./api.js";
import { $, attempt, formatDate, h } from "./dom.js";
import { t } from "./i18n.js";
import { showDocument } from "./document.js";

const PAGE = 50;
const NOTHING = { q: "", mode: "meaning", order: "date", kind: "", year_from: "", year_to: "", reviewed: "", name: [] };
export const filters = { ...NOTHING };
let shown = PAGE, results = [];

/** Used by the other views: show only the documents about one name. */
export function filterByName(label, name) {
  Object.assign(filters, NOTHING, { name: [`${label}:${name}`] });
  location.hash = "documents";
}

export async function showDocuments(main, id) {
  if (!main.firstElementChild) {
    main.replaceChildren(
      h("section", { id: "list", "aria-label": t("List of documents") }),
      h("section", { id: "document", "aria-label": t("Document") }));
  }
  drawFilters(id ? "h2" : "h1");
  await refreshList();
  if (id) {
    await showDocument($("document"), id);
    markCurrent(id);
  } else {
    $("document").replaceChildren(h("p", { class: "empty" }, results.length ? t("Choose a document from the list.") : ""));
  }
}

function markCurrent(id) {
  for (const link of $("results").querySelectorAll("a")) {
    const current = link.getAttribute("href") === `#documents/${id}`;
    link.toggleAttribute("aria-current", current);
    if (current) link.scrollIntoView({ block: "nearest" });
  }
}

function change(values) {
  Object.assign(filters, values);
  shown = PAGE;
  attempt(refreshList);
}

function drawFilters(heading) {
  let timer;
  const select = (id, label, options, name) => h("label", {}, h("span", {}, t(label)),
    h("select", { id, onchange: (event) => change({ [name]: event.target.value }) }, options.map(([value, text]) =>
      h("option", { value, selected: filters[name] === value }, t(text)))));
  const year = (id, label, name) => h("label", {}, h("span", {}, t(label)),
    h("input", { id, type: "number", min: 1, max: 9999, value: filters[name],
      onchange: (event) => change({ [name]: event.target.value }) }));
  $("list").replaceChildren(h(heading, { class: "hidden" }, t("Documents")),
    h("form", { role: "search", onsubmit: (event) => { event.preventDefault(); clearTimeout(timer); attempt(refreshList); } },
      h("label", { for: "q", class: "hidden" }, t("Search the documents")),
      h("input", { type: "search", id: "q", value: filters.q, maxlength: 300, autocomplete: "off",
        placeholder: t("Search, for example: matrimonio in chiesa"),
        oninput: (event) => {
          clearTimeout(timer);
          timer = setTimeout(() => change({ q: event.target.value }), 300);
        } }),
      h("fieldset", { class: "choice" }, h("legend", { class: "hidden" }, t("How to search")),
        [["meaning", "Similar meaning too"], ["words", "Exact words only"]].map(([mode, label]) =>
          h("label", {}, h("input", { type: "radio", name: "mode", value: mode, checked: filters.mode === mode,
            onchange: () => change({ mode }) }), h("span", {}, t(label))))),
      h("details", { open: Boolean(filters.kind || filters.year_from || filters.year_to || filters.reviewed) },
        h("summary", {}, t("Filter and sort")),
        h("div", { class: "filters" },
          year("from", "From year", "year_from"), year("to", "To year", "year_to"),
          select("kind", "Type", [["", "All"], ...["lettera", "telegramma", "verbale", "registro", "ricevuta",
            "certificato", "avviso", "documento"].map((kind) => [kind, kind])], "kind"),
          select("state", "Review", [["", "All"], ["false", "To review"], ["true", "Reviewed"]], "reviewed"),
          select("order", "Sort by", [["date", "Date"], ["added", "Last added"], ["doubtful", "Most doubtful first"]], "order")))),
    h("div", { id: "chosen" }), h("div", { id: "timeline" }),
    h("p", { id: "count", role: "status" }), h("ol", { id: "results" }));
}

export async function refreshList() {
  const answer = await get("documents", { ...filters, limit: shown });
  results = answer.results;
  drawChosen();
  drawTimeline(answer.years);
  $("count").textContent = t(answer.total === 1 ? "1 document" : "{total} documents", answer)
    + (filters.q ? `. ${t("Best answers first")}` : "");
  $("results").replaceChildren(...results.map(drawResult),
    answer.total > results.length
      ? h("li", {}, h("button", { type: "button", onclick: () => { shown = Math.min(shown + PAGE, 200); attempt(refreshList); } }, t("Show more")))
      : "",
    !answer.total ? h("li", { class: "empty" }, isFiltered()
      ? t("Nothing found. Try other words or remove a filter.")
      : t("The archive is empty. Add a scan to start.")) : "");
  const id = Number(location.hash.split("/")[1]);
  if (id) markCurrent(id);
}

const isFiltered = () => JSON.stringify({ ...filters, mode: "", order: "" }) !== JSON.stringify({ ...NOTHING, mode: "", order: "" });

function drawResult(doc) {
  const state = doc.reviewed ? h("span", { class: "stamp" }, t("Reviewed"))
    : doc.doubtful ? h("span", { class: "pencil" }, t(doc.doubtful === 1 ? "1 doubt" : "{doubtful} doubts", doc)) : null;
  return h("li", {}, h("a", { href: `#documents/${doc.id}` },
    h("span", { class: "title" }, doc.title),
    h("span", { class: "facts" }, h("span", {}, formatDate(doc.date)), state),
    h("span", { class: "passage" }, doc.passage.map(([text, hit]) => (hit ? h("b", {}, text) : text))),
    whyFound(doc.matches)));
}

/** Explain a result that does not contain the word itself: matrimonio, similar to "sposo". */
function whyFound(matches) {
  const similar = matches.filter((m) => !m.exact);
  if (!similar.length) return null;
  return h("span", { class: "why" }, similar.map((m) => t("“{found}” is similar to “{query}”", m)).join("; "));
}

function drawChosen() {
  const chip = (text, clear) => h("button", { type: "button", class: "chip", onclick: clear, "aria-label": t("Remove the filter {text}", { text }) },
    text, h("span", { "aria-hidden": "true" }, " ×"));
  const chips = filters.name.map((name) => chip(name.slice(4), () => change({ name: filters.name.filter((n) => n !== name) })));
  if (filters.year_from || filters.year_to) {
    chips.push(chip([filters.year_from, filters.year_to].join("–"), () => {
      $("from").value = $("to").value = "";
      change({ year_from: "", year_to: "" });
    }));
  }
  $("chosen").replaceChildren(...chips);
}

/** One bar for each year, or for each group of years if there are many. */
function drawTimeline(years) {
  const box = $("timeline");
  if (years.length < 2) return box.replaceChildren();
  const first = years[0].year, last = years.at(-1).year;
  const step = [1, 2, 5, 10, 25, 50, 100].find((size) => (last - first) / size <= 40) || 100;
  const start = Math.floor(first / step) * step, bars = [];
  for (let from = start; from <= last; from += step) bars.push({ from, to: from + step - 1, count: 0 });
  for (const { year, count } of years) bars[Math.floor((year - start) / step)].count += count;
  const most = Math.max(...bars.map((bar) => bar.count));
  const label = (bar) => `${bar.from}${step > 1 ? `–${bar.to}` : ""}: ${bar.count}`;
  // The year fields above do the same with the keyboard, so the bars are skipped by the Tab key.
  box.replaceChildren(
    h("div", { class: "bars", "aria-hidden": "true" }, bars.map((bar) => h("button", {
      type: "button", tabindex: -1, title: label(bar), disabled: !bar.count,
      onclick: () => {
        $("from").value = bar.from;
        $("to").value = bar.to;
        change({ year_from: String(bar.from), year_to: String(bar.to) });
      } }, h("svg", { viewBox: "0 0 10 40", preserveAspectRatio: "none" },
      h("line", { x1: 5, x2: 5, y1: 40, y2: 40 - Math.ceil((bar.count / most) * 38), "stroke-width": 8 }))))),
    h("div", { class: "ends", "aria-hidden": "true" }, h("span", {}, String(first)), h("span", {}, String(last))));
}
