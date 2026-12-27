// All people, places and organisations of the archive: find, rename, merge, separate.
import { get, post, remove } from "./api.js";
import { filterByName } from "./documents.js";
import { $, attempt, h, openDialog, say } from "./dom.js";
import { t } from "./i18n.js";

const KINDS = { "": "All", PER: "People", LOC: "Places", ORG: "Organisations" };
const MOST = 200;
let names = [], decisions = [], kind = "", words = "";

export async function showNames(main) {
  main.replaceChildren(h("section", { class: "page" },
    h("h1", {}, t("Names")),
    h("p", { class: "intro" }, t("The program joins different spellings of the same name. Correct it here: your choice is valid for the whole archive and is never overwritten.")),
    h("div", { class: "text-tools" },
      h("label", { for: "find-name", class: "hidden" }, t("Find a name")),
      h("input", { type: "search", id: "find-name", placeholder: t("Find a name"), value: words,
        oninput: (event) => { words = event.target.value; drawTable(); } }),
      h("fieldset", { class: "choice" }, h("legend", { class: "hidden" }, t("Type")),
        Object.entries(KINDS).map(([value, label]) => h("label", {},
          h("input", { type: "radio", name: "kind", value, checked: value === kind, onchange: () => { kind = value; drawTable(); } }),
          h("span", {}, t(label)))))),
    h("div", { id: "name-table" }), h("div", { id: "decisions" })));
  await refresh();
}

async function refresh() {
  [names, decisions] = await Promise.all([get("names"), get("decisions")]);
  drawTable();
  drawDecisions();
}

const plain = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

function drawTable() {
  const found = names.filter((e) => (!kind || e.label === kind)
    && [e.name, ...e.spellings.map((s) => s.name)].some((name) => plain(name).includes(plain(words))));
  if (!found.length) return $("name-table").replaceChildren(h("p", { class: "empty" }, t("No names found.")));
  $("name-table").replaceChildren(
    h("table", {},
      h("thead", {}, h("tr", {}, ["Name", "Type", "Documents", "Also written"].map((title) => h("th", { scope: "col" }, t(title))),
        h("th", { scope: "col" }, h("span", { class: "hidden" }, t("Actions"))))),
      h("tbody", {}, found.slice(0, MOST).map(drawRow))),
    found.length > MOST ? h("p", { class: "note" }, t("Showing the first {most} of {total}. Write a name above to find the others.", { most: MOST, total: found.length })) : "");
}

function drawRow(entity) {
  const others = entity.spellings.filter((s) => s.name !== entity.name);
  return h("tr", {},
    h("th", { scope: "row" }, h("span", { class: `entry ${entity.label} ${entity.accepted ? "accepted" : "suggested"}` }, entity.name),
      entity.candidates.length ? h("p", { class: "candidates" }, t("Who is it?"), " ", entity.candidates.map((candidate) =>
        h("button", { type: "button", onclick: () => merge(entity, candidate) }, candidate))) : null),
    h("td", {}, t({ PER: "Person", LOC: "Place", ORG: "Organisation" }[entity.label])),
    h("td", {}, h("button", { type: "button", class: "link", onclick: () => filterByName(entity.label, entity.name),
      "aria-label": t("Show the {count} documents about {name}", { count: entity.documents.length, name: entity.name }) }, String(entity.documents.length))),
    h("td", {}, others.map((s) => h("span", { class: "spelling" }, s.name, " ",
      h("button", { type: "button", class: "link", onclick: () => separate(entity, s.name),
        "aria-label": t("{name} is someone else", s) }, t("separate"))))),
    h("td", {}, h("button", { type: "button", onclick: () => rename(entity) }, t("Rename or merge"))));
}

async function change(action, message) {
  await attempt(async () => {
    await action();
    await refresh();
    say(message);
  });
}

const merge = (entity, target) => change(() => post("names/merge", { label: entity.label, name: entity.name, target }),
  t("“{name}” is now “{target}”", { name: entity.name, target }));

const separate = (entity, spelling) => change(() => post("names/separate", { label: entity.label, name: spelling }),
  t("“{spelling}” is no longer linked to “{name}”", { spelling, name: entity.name }));

async function rename(entity) {
  const input = h("input", { id: "target", value: entity.name, list: "targets", maxlength: 200, required: true, autocomplete: "off" });
  const answer = await openDialog(t("Rename or merge “{name}”", entity),
    h("div", {},
      h("label", { for: "target" }, t("Write a new name, or choose an existing one to join them")), input,
      h("datalist", { id: "targets" }, names.filter((e) => e.label === entity.label && e.name !== entity.name).slice(0, 500)
        .map((e) => h("option", { value: e.name })))),
    [["", t("Cancel")], ["save", t("Save"), "main"]]);
  const target = input.value.trim();
  if (answer === "save" && target && target !== entity.name) merge(entity, target);
}

function drawDecisions() {
  $("decisions").replaceChildren(...(decisions.length ? [
    h("h2", {}, t("Your decisions")),
    h("ul", { class: "plain" }, decisions.map((d) => h("li", {},
      d.name === d.target ? t("“{name}” stays separate", d) : t("“{name}” means “{target}”", d), " ",
      h("button", { type: "button", class: "link", "aria-label": t("Undo: {name}", d), onclick: () => change(
        () => remove(`decisions?${new URLSearchParams({ label: d.label, name: d.name })}`), t("Decision removed")) }, t("Undo")))))] : []));
}
