// One document: the scan next to its text, names to check, description and history.
//
// Pencil and ink: what the program suggests is drawn dashed, like pencil notes on an archival
// folder. What the archivist confirms becomes a full line, like ink.
import { get, patch, post, put, remove } from "./api.js";
import { updateProgress } from "./app.js";
import { drawDescription } from "./description.js";
import { filterByName, refreshList } from "./documents.js";
import { $, attempt, formatDate, h, openDialog, say } from "./dom.js";
import { t } from "./i18n.js";
import { drawScan, showOnScan } from "./scan.js";

const KINDS = { PER: "Person", LOC: "Place", ORG: "Organisation", DATE: "Date" };
const drafts = new Map(); // corrections not saved yet, so that they are not lost by opening another document
let doc, selected = null, tab = "text", known = [];

addEventListener("beforeunload", (event) => { if (drafts.size) event.preventDefault(); });

export async function showDocument(box, id) {
  const [answer, names] = await Promise.all([get(`documents/${id}`), get("names")]);
  if (location.hash !== `#documents/${id}`) return; // another document was opened in the meantime
  [doc, known, selected] = [answer, names, null];
  box.replaceChildren(
    h("div", { id: "title" }),
    h("div", { id: "sheets", class: doc.pages ? "" : "no-scan" },
      doc.pages ? h("div", { id: "scan" }) : null,
      h("div", { id: "work" },
        h("div", { role: "tablist", "aria-label": t("Parts of the document"), onkeydown: moveTab },
          [["text", "Text and names"], ["description", "Description"], ["history", "History"]].map(([name, label]) =>
            h("button", { type: "button", role: "tab", id: `tab-${name}`, "aria-controls": "panel",
              onclick: () => openTab(name) }, t(label)))),
        h("div", { id: "panel", role: "tabpanel", tabindex: 0 }))));
  drawTitle();
  if (doc.pages) drawScan($("scan"), doc, selectWord);
  openTab(drafts.has(id) ? "text" : tab);
  if (drafts.has(id)) editText();
}

/** Send a change, then draw the document again as it is now on the server. */
async function save(action, message) {
  const answer = await attempt(action);
  if (!answer) return false;
  doc = answer;
  known = await get("names");
  drawTitle();
  if (message) say(message);
  updateProgress();
  attempt(refreshList); // the title, the date or the doubts may be different now
  return true;
}

// ---------------------------------------------------------------- top

function drawTitle() {
  const open = doc.mentions.filter((m) => m.status === "suggested").length;
  $("title").replaceChildren(
    h("a", { class: "back", href: "#documents" }, t("Back to the list")),
    h("h1", {}, doc.description.title.value || doc.name),
    h("p", { class: "facts" }, formatDate(doc.description.date.value), h("span", {}, doc.name),
      doc.reviewed_at ? h("span", { class: "stamp" }, t("Reviewed")) : h("span", {}, t("{open} names to check", { open }))),
    h("div", { class: "buttons" },
      h("button", { type: "button", id: "reviewed-button", class: doc.reviewed_at ? "" : "main", onclick: toggleReviewed },
        t(doc.reviewed_at ? "Open the review again" : "Mark as reviewed")),
      h("button", { type: "button", onclick: deleteDocument }, t("Delete"))));
}

async function toggleReviewed() {
  const reviewed = !doc.reviewed_at;
  if (await save(() => put(`documents/${doc.id}/reviewed`, { reviewed }), t(reviewed ? "Marked as reviewed" : "Review opened again"))) {
    $("reviewed-button").focus();
  }
}

async function deleteDocument() {
  const answer = await openDialog(t("Delete this document?"),
    h("p", {}, t("The scan, the text and all corrections of “{name}” are lost. This cannot be undone.", doc)),
    [["", t("Cancel")], ["delete", t("Delete"), "danger"]]);
  if (answer !== "delete") return;
  await attempt(async () => {
    await remove(`documents/${doc.id}`);
    say(t("Document deleted"));
    location.hash = "documents";
  });
}

function openTab(name) {
  tab = name;
  for (const button of document.querySelectorAll("[role=tab]")) {
    const current = button.id === `tab-${name}`;
    button.setAttribute("aria-selected", String(current));
    button.tabIndex = current ? 0 : -1;
  }
  $("panel").setAttribute("aria-labelledby", `tab-${name}`);
  if (name === "text") drawText();
  if (name === "description") {
    drawDescription($("panel"), doc.description, {
      save: (values) => save(() => put(`documents/${doc.id}/description`, values)),
      current: () => doc.description,
      evidence: (start, end) => showOnScan(wordsBetween(start, end)),
      names: known });
  }
  if (name === "history") attempt(drawHistory);
}

function moveTab(event) {
  const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
  if (!step) return;
  const tabs = [...event.currentTarget.children];
  const next = tabs[(tabs.indexOf(document.activeElement) + step + tabs.length) % tabs.length];
  next.focus();
  next.click();
}

// ---------------------------------------------------------------- text and names

const wordsBetween = (start, end) => doc.words.filter((w) => w.start < end && w.end > start);
const visible = () => doc.mentions.filter((m) => m.status !== "rejected");

function drawText() {
  const text = h("div", { id: "text", lang: "it", onclick: clickText, onmouseup: offerSelection, onkeydown: textKeys });
  let at = 0;
  for (const m of visible()) {
    text.append(...plainText(at, m.start), h("mark", {
      role: "button", tabindex: -1, "data-id": m.id,
      class: `${m.label} ${m.status}${m.doubtful ? " doubtful" : ""}`,
      "aria-label": `${doc.text.slice(m.start, m.end)}, ${t(KINDS[m.label])}, ${t(m.doubtful ? "doubtful" : m.status)}`,
    }, doc.text.slice(m.start, m.end)));
    at = m.end;
  }
  text.append(...plainText(at, doc.text.length));
  const first = text.querySelector("mark");
  if (first) first.tabIndex = 0;

  $("panel").replaceChildren(
    h("div", { class: "text-tools" },
      h("p", { class: "legend" }, h("span", { class: "pencil-line" }, t("Suggested by the program")),
        h("span", { class: "ink-line" }, t("Confirmed by you"))),
      h("button", { type: "button", id: "edit", onclick: editText }, t("Correct the text")),
      h("button", { type: "button", onclick: acceptAll, disabled: !doc.mentions.some((m) => m.status === "suggested") },
        t("Accept all names"))),
    doc.text_source === "human" ? h("p", { class: "note" }, t("You have corrected this text."), " ",
      h("button", { type: "button", class: "link", onclick: restoreText }, t("Go back to the text read by the program"))) : "",
    text, h("div", { id: "strip" }), drawNames());
  if (selected) select(selected, false);
}

/** Text without names. Words that the OCR may have read badly get a wavy line. */
function plainText(start, end) {
  const pieces = [];
  let at = start;
  if (doc.text_source === "machine") {
    for (const w of doc.words) {
      if (w.confidence >= doc.doubtful_below || w.start < at || w.end > end) continue;
      pieces.push(doc.text.slice(at, w.start), h("span", { class: "unsure",
        title: t("Read with {confidence}% confidence: compare it with the scan", w) }, doc.text.slice(w.start, w.end)));
      at = w.end;
    }
  }
  pieces.push(doc.text.slice(at, end));
  return pieces;
}

/** How many characters of the document come before a place in the page. */
function position(node, offset) {
  const range = document.createRange();
  range.setStart($("text"), 0);
  range.setEnd(node, offset);
  return range.toString().length;
}

function clickText(event) {
  const mark = event.target.closest("mark");
  if (mark) return select(Number(mark.dataset.id));
  const selection = getSelection();
  if (!selection.isCollapsed || !selection.anchorNode || !$("text").contains(selection.anchorNode)) return;
  const at = position(selection.anchorNode, selection.anchorOffset);
  showOnScan(wordsBetween(at, at + 1)); // a click on any word shows it on the scan
}

/** A click on a word of the scan: find it in the text. */
function selectWord(word) {
  if (tab !== "text") openTab("text");
  if (!$("text")) return;
  const m = visible().find((one) => one.start < word.end && one.end > word.start);
  if (m) return select(m.id);
  showOnScan([word]);
  const walker = document.createTreeWalker($("text"), NodeFilter.SHOW_TEXT);
  let before = 0;
  while (walker.nextNode()) {
    const length = walker.currentNode.length;
    if (before + length > word.start) {
      const range = document.createRange();
      range.setStart(walker.currentNode, word.start - before);
      range.setEnd(walker.currentNode, Math.min(word.end - before, length));
      getSelection().removeAllRanges();
      getSelection().addRange(range);
      return;
    }
    before += length;
  }
}

function textKeys(event) {
  const mark = event.target.closest("mark");
  if (!mark) return;
  const marks = [...$("text").querySelectorAll("mark")];
  const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
  if (step) {
    event.preventDefault();
    const next = marks[marks.indexOf(mark) + step];
    if (next) select(Number(next.dataset.id));
    return;
  }
  const action = { Enter: () => select(Number(mark.dataset.id)), " ": () => select(Number(mark.dataset.id)),
    a: () => decide("accepted"), r: () => decide("rejected"), e: () => editName() }[event.key];
  if (action && !event.ctrlKey && !event.metaKey && !event.altKey) {
    event.preventDefault();
    if (selected !== Number(mark.dataset.id)) select(Number(mark.dataset.id));
    action();
  }
}

/** Choose a name: mark it in the text and on the scan, and show what is known about it. */
function select(id, focus = true) {
  const m = doc.mentions.find((one) => one.id === id);
  selected = m ? id : null;
  for (const mark of $("text").querySelectorAll("mark")) {
    const chosen = Number(mark.dataset.id) === id;
    mark.classList.toggle("chosen", chosen);
    if (chosen) {
      for (const other of $("text").querySelectorAll("mark")) other.tabIndex = -1;
      mark.tabIndex = 0;
      if (focus) mark.focus();
    }
  }
  if (!m) return $("strip").replaceChildren();
  showOnScan(wordsBetween(m.start, m.end));
  drawStrip(m);
}

const METHODS = {
  "date rule": "Found by a rule for dates", "institution rule": "Found by a rule for the names of institutions",
  "street rule": "Found by a rule for streets", "title rule": "Found because of the title before it",
  "greeting rule": "Found in a greeting", "dateline rule": "Found before the date at the start of a line",
  "table rule": "Found in a column of a table", "list of places": "Found in the list of places",
  "list of first names": "Found in the list of first names", "language model": "Found by the language model",
  archivist: "Added by you",
};
const LINKS = {
  "word order": "The surname is written first",
  spelling: "The spelling is almost the same as another name: check that it is the same",
  "only candidate": "Only one full name in the archive fits",
  "same document": "Several full names fit: this one is in the same document",
  "most frequent": "Several full names fit: this one is by far the most frequent",
  ambiguous: "Several full names fit, so nothing was chosen",
};

function drawStrip(m) {
  const written = doc.text.slice(m.start, m.end), name = m.entity || m.value;
  const reasons = [t(METHODS[m.method] || m.method)];
  if (m.status !== "accepted" && LINKS[m.link]) reasons.push(t(LINKS[m.link]));
  if (m.confidence !== null && m.confidence < doc.doubtful_below) reasons.push(t("The scan is hard to read here ({confidence}% confidence)", m));
  $("strip").replaceChildren(h("section", { class: "strip", "aria-label": t("Chosen name") },
    h("p", { class: "name" }, h("span", { class: `kind ${m.label}` }, t(KINDS[m.label])), " ",
      h("b", {}, m.label === "DATE" ? formatDate(name) : name),
      name !== written && m.label !== "DATE" ? h("span", { class: "written" }, t("written “{written}”", { written })) : null,
      m.status === "accepted" ? h("span", { class: "stamp" }, t("Confirmed")) : null),
    h("p", { class: "why" }, `${reasons.join(". ")}.`),
    m.candidates?.length ? h("p", { class: "candidates" }, t("Who is it?"), " ",
      m.candidates.map((candidate) => h("button", { type: "button", onclick: () => decide("accepted", { entity: candidate }) }, candidate))) : null,
    h("div", { class: "buttons" },
      m.status === "suggested" ? [
        h("button", { type: "button", class: "main", onclick: () => decide("accepted"), "aria-keyshortcuts": "a" }, t("Accept")),
        h("button", { type: "button", onclick: () => decide("rejected"), "aria-keyshortcuts": "r" }, t("Reject"))]
        : m.method === "archivist" ? h("button", { type: "button", onclick: () => decide("rejected") }, t("Remove"))
          : h("button", { type: "button", onclick: () => decide("suggested") }, t("Undo")),
      h("button", { type: "button", onclick: () => editName(), "aria-keyshortcuts": "e" }, t("Change")),
      m.label !== "DATE" ? h("button", { type: "button", onclick: () => filterByName(m.label, name) }, t("Other documents")) : null)));
}

/** Save a decision on the chosen name and go on to the next one to check. */
async function decide(status, change = {}) {
  const m = doc.mentions.find((one) => one.id === selected);
  if (!m) return;
  const saved = await save(() => patch(`documents/${doc.id}/names/${m.id}`, { status, ...change }),
    t({ accepted: "“{name}” accepted", rejected: "“{name}” rejected", suggested: "“{name}” is a suggestion again" }[status],
      { name: change.entity || m.entity || m.value }));
  if (!saved) return;
  const next = status === "suggested" ? m
    : visible().find((one) => one.status === "suggested" && one.start > m.start)
      || visible().find((one) => one.status === "suggested") || (status === "accepted" ? m : null);
  selected = next?.id ?? null;
  drawText();
  if (selected) select(selected);
  else $("panel").focus();
}

const kindSelect = (value) => h("select", { id: "kind-of-name", "aria-label": t("Type") },
  Object.entries(KINDS).map(([kind, label]) => h("option", { value: kind, selected: kind === value }, t(label))));
const nameList = () => h("datalist", { id: "known" }, known.slice(0, 500).map((e) => h("option", { value: e.name })));

function editName() {
  const m = doc.mentions.find((one) => one.id === selected);
  if (!m) return;
  const kind = kindSelect(m.label);
  const input = h("input", { id: "name-value", value: m.entity || m.value, list: "known", maxlength: 200, required: true });
  $("strip").replaceChildren(h("form", { class: "strip", onsubmit: (event) => {
    event.preventDefault();
    decide("accepted", { label: kind.value, entity: input.value });
  } },
  h("label", { for: "name-value" }, t("Full name, or date as 1912-03-12")), input, nameList(), kind,
  h("div", { class: "buttons" }, h("button", { class: "main" }, t("Save")),
    h("button", { type: "button", onclick: () => select(m.id) }, t("Cancel")))));
  input.focus();
  input.select();
}

/** When some text is selected with the mouse, offer to mark it as a name. */
function offerSelection() {
  const selection = getSelection();
  if (selection.isCollapsed || !$("text").contains(selection.anchorNode) || !$("text").contains(selection.focusNode)) return;
  const range = selection.getRangeAt(0);
  let start = position(range.startContainer, range.startOffset), end = start + range.toString().length;
  while (/\s/.test(doc.text[start])) start++;
  while (end > start && /[\s,.;:]/.test(doc.text[end - 1])) end--;
  if (end <= start || end - start > 200) return;
  if (visible().some((m) => m.start < end && m.end > start)) return;
  const text = doc.text.slice(start, end);
  $("strip").replaceChildren(h("section", { class: "strip" },
    h("p", {}, t("Mark “{text}” as:", { text })),
    h("div", { class: "buttons" }, Object.entries(KINDS).map(([label, name]) =>
      h("button", { type: "button", onclick: () => addName(start, end, label) }, t(name))))));
}

async function addName(start, end, label, entity) {
  if (!await save(() => post(`documents/${doc.id}/names`, { start, end, label, entity }), t("Name added"))) return;
  selected = doc.mentions.find((m) => m.start === start && m.status === "accepted")?.id ?? null;
  drawText();
  if (selected) select(selected);
}

async function acceptAll() {
  const doubts = doc.mentions.filter((m) => m.doubtful).length;
  if (doubts) {
    const answer = await openDialog(t("Accept all names?"),
      h("p", {}, t(doubts === 1 ? "1 name is doubtful. It is better to check it first." : "{doubts} names are doubtful. It is better to check them first.", { doubts })),
      [["", t("Check first")], ["yes", t("Accept all")]]);
    if (answer !== "yes") return;
  }
  selected = null;
  if (await save(() => post(`documents/${doc.id}/names/accept`), t("All names accepted"))) {
    drawText();
    $("panel").focus();
  }
}

/** The same names as a list, with the rejected ones, and a way to add one without a mouse. */
function drawNames() {
  const groups = Object.entries(KINDS).map(([label, name]) => {
    const here = visible().filter((m) => m.label === label);
    const unique = [...new Map(here.map((m) => [m.entity || m.value, m])).values()];
    return unique.length ? [h("dt", {}, t(name)), h("dd", {}, unique.map((m) => h("button", {
      type: "button", class: `entry ${label} ${m.status}${m.doubtful ? " doubtful" : ""}`, onclick: () => select(m.id),
    }, label === "DATE" ? formatDate(m.value) : m.entity)))] : null;
  });
  const rejected = doc.mentions.filter((m) => m.status === "rejected");
  const input = h("input", { id: "missed", maxlength: 200, required: true, autocomplete: "off" }), kind = kindSelect("PER");
  return h("section", { class: "names", "aria-label": t("Names in this document") },
    h("dl", {}, groups,
      rejected.length ? [h("dt", {}, t("Rejected")), h("dd", {}, rejected.map((m) => h("button", {
        type: "button", class: "entry rejected", title: t("Restore this suggestion"),
        onclick: () => { selected = m.id; decide("suggested"); } }, m.text)))] : null),
    h("form", { class: "add-name", onsubmit: (event) => {
      event.preventDefault();
      const start = findFree(input.value.trim());
      if (start < 0) say(t("These words are not in the text, or already have a name"), true);
      else addName(start, start + input.value.trim().length, kind.value);
    } },
    h("label", { for: "missed" }, t("Add a name that was missed, as it is written in the text")),
    h("div", {}, input, kind, h("button", {}, t("Add")))));
}

function findFree(words) {
  let at = words ? doc.text.indexOf(words) : -1;
  while (at >= 0 && visible().some((m) => m.start < at + words.length && m.end > at)) at = doc.text.indexOf(words, at + 1);
  return at;
}

function editText() {
  const area = h("textarea", { id: "new-text", lang: "it", spellcheck: "true", value: drafts.get(doc.id) ?? doc.text,
    oninput: () => drafts.set(doc.id, area.value),
    rows: Math.min(30, doc.text.split("\n").length + Math.ceil(doc.text.length / 60) + 2) });
  const close = () => {
    drafts.delete(doc.id);
    drawText();
    $("edit").focus();
  };
  $("panel").replaceChildren(h("form", { class: "edit-text", onsubmit: async (event) => {
    event.preventDefault();
    if (await save(() => put(`documents/${doc.id}/text`, { text: area.value }), t("Text saved. Names were looked for again, your decisions are kept."))) close();
  } },
  h("label", { for: "new-text" }, t("Compare with the scan and correct the text")), area,
  h("div", { class: "buttons" }, h("button", { class: "main" }, t("Save the text")),
    h("button", { type: "button", onclick: close }, t("Cancel")))));
  area.focus();
  area.setSelectionRange(0, 0);
}

async function restoreText() {
  if (await save(() => remove(`documents/${doc.id}/text`), t("The text read by the program is back"))) drawText();
}

// ---------------------------------------------------------------- history

const ACTIONS = {
  added: "File added", "text read": "Text read by the OCR", "names found": "Names looked for",
  "text corrected": "Text corrected", "text restored": "Original text restored",
  "name added": "Name added", "name accepted": "Name accepted", "name rejected": "Name rejected",
  "name suggested": "Decision removed", "all names accepted": "All names accepted",
  "marked as reviewed": "Marked as reviewed", "review reopened": "Review opened again",
  "description changed": "Description changed",
};

async function drawHistory() {
  const events = await get(`documents/${doc.id}/history`);
  const detail = ({ action, detail: d }) => {
    if (action === "text read") return t("{confidence}% average confidence", d);
    if (action === "names found") return d.decisions_kept === undefined ? String(d.count)
      : t("{count} new, {decisions_kept} of your decisions kept", d);
    if (action === "description changed") return `${d.field}: ${d.value || "–"}`;
    if (d.text) return d.entity && d.entity !== d.text ? `${d.text} = ${d.entity}` : d.text;
    return "";
  };
  const time = new Intl.DateTimeFormat(document.documentElement.lang, { dateStyle: "medium", timeStyle: "short" });
  $("panel").replaceChildren(
    h("table", { class: "history" },
      h("thead", {}, h("tr", {}, ["When", "Who", "What"].map((name) => h("th", { scope: "col" }, t(name))))),
      h("tbody", {}, events.toReversed().map((e) => h("tr", {},
        h("td", {}, time.format(new Date(e.time))),
        h("td", { class: e.agent === "archivist" ? "ink" : "pencil" }, e.agent === "archivist" ? t("archivist") : e.agent),
        h("td", {}, t(ACTIONS[e.action] || e.action), " ", h("span", { class: "detail" }, detail(e))))))),
    h("p", { class: "note" }, t("Fingerprint of the original file (SHA-256):"), " ", h("code", {}, doc.sha256)));
}
