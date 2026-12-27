// Start of the web page: header, navigation between the four views, adding documents.
import { get, post } from "./api.js";
import { $, h, say } from "./dom.js";
import { currentLanguage, setLanguage, t } from "./i18n.js";
import { showDocuments } from "./documents.js";
import { showNames } from "./names.js";
import { showNetwork } from "./network.js";
import { showFonds } from "./fonds.js";

const VIEWS = {
  documents: ["Documents", showDocuments],
  names: ["Names", showNames],
  network: ["Network", showNetwork],
  fonds: ["Fonds and export", showFonds],
};
const FILES = ".png,.jpg,.jpeg,.tif,.tiff,.pdf,.txt";

/** The address says what is shown: #documents, #documents/12, #names... */
function place() {
  const [view, id] = location.hash.slice(1).split("/");
  return { view: VIEWS[view] ? view : "documents", id: Number(id) || null };
}

/** "Add documents" becomes "Add" on a phone: the rest is hidden by the style sheet. */
function shorten(label) {
  const [first, ...rest] = label.split(" ");
  return rest.length ? [first, h("span", { class: "long" }, ` ${rest.join(" ")}`)] : label;
}

function drawHeader() {
  const { view } = place();
  const input = h("input", { type: "file", id: "file", accept: FILES, multiple: true, hidden: true,
    onchange: (event) => addFiles([...event.target.files]) });
  $("header").replaceChildren(
    h("a", { class: "brand", href: "#documents" }, "Archive Explorer"),
    h("nav", { "aria-label": t("Views") }, Object.entries(VIEWS).map(([name, [label]]) =>
      h("a", { href: `#${name}`, "aria-current": name === view ? "page" : null }, shorten(t(label))))),
    h("div", { id: "progress" }),
    h("div", { class: "tools" },
      h("div", { class: "languages", role: "group", "aria-label": t("Language") }, ["it", "en"].map((code) =>
        h("button", { type: "button", lang: code, "aria-pressed": String(code === currentLanguage()),
          "aria-label": code === "it" ? "Italiano" : "English",
          onclick: () => { setLanguage(code); draw(true); $("header").querySelector(`[lang=${code}]`).focus(); } }, code.toUpperCase()))),
      input,
      h("button", { type: "button", class: "main", id: "add", onclick: () => input.click() }, shorten(t("Add documents")))));
  $("skip").textContent = t("Go to the content");
  document.title = `${t(VIEWS[view][0])} – Archive Explorer`;
  updateProgress();
}

/** How much of the archive has been checked. Called again after every change. */
export async function updateProgress() {
  const numbers = await get("overview").catch(() => null);
  if (!numbers) return;
  $("progress").replaceChildren(
    h("label", { for: "reviewed" }, t("{reviewed} of {documents} reviewed", numbers)),
    h("progress", { id: "reviewed", max: numbers.documents || 1, value: numbers.reviewed }));
}

/** Each view draws in its own box. If the person has already moved on, a slow answer changes nothing. */
async function draw(again = false) {
  drawHeader();
  const { view, id } = place();
  document.body.dataset.view = id ? "document" : view;
  let box = $("main").firstElementChild;
  if (box?.dataset.name !== view || again) {
    box = h("div", { class: "view", "data-name": view });
    $("main").replaceChildren(box);
  }
  try {
    await VIEWS[view][1](box, id);
  } catch (error) {
    if (box.isConnected) box.replaceChildren(h("p", { class: "empty" }, t(error.message)));
  }
}

async function addFiles(files) {
  if (!files.length) return;
  const button = $("add"), problems = [];
  let last = null;
  button.disabled = true;
  for (const [number, file] of files.entries()) {
    button.textContent = t("Reading {number} of {total}…", { number: number + 1, total: files.length });
    const form = new FormData();
    form.append("file", file);
    try {
      last = (await post("documents", form)).id;
    } catch (error) {
      if (error.id) last = error.id; // already in the archive: show it
      problems.push(`${file.name}: ${t(error.message)}`);
    }
  }
  if (last && location.hash !== `#documents/${last}`) location.hash = `documents/${last}`;
  else draw();
  if (problems.length) say(problems.join("\n"), true);
  else say(t(files.length === 1 ? "Document added" : "{total} documents added", { total: files.length }));
  button.disabled = false;
  button.replaceChildren(...[shorten(t("Add documents"))].flat());
  $("file").value = "";
}

addEventListener("hashchange", () => draw());
addEventListener("dragover", (event) => {
  event.preventDefault();
  document.body.classList.add("dropping");
});
addEventListener("dragleave", (event) => event.relatedTarget || document.body.classList.remove("dropping"));
addEventListener("drop", (event) => {
  event.preventDefault();
  document.body.classList.remove("dropping");
  addFiles([...event.dataTransfer.files]);
});
setLanguage(currentLanguage());
draw();
