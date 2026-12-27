// The scan, with zoom, pages, and boxes around chosen words.
import { h } from "./dom.js";
import { t } from "./i18n.js";

const ZOOMS = [1, 1.5, 2, 3];
let doc, page, zoom, chosen, onWord, sheet, frame, bar;

export function drawScan(box, document, whenWordIsClicked) {
  [doc, page, zoom, chosen, onWord] = [document, 0, 0, [], whenWordIsClicked];
  sheet = h("div", { class: "sheet", onclick: clickScan });
  frame = h("div", { class: "frame", tabindex: 0, role: "group", "aria-label": t("Scan. Use the arrow keys to move when it is enlarged.") }, sheet);
  bar = h("div", { class: "scan-tools" });
  box.replaceChildren(bar, frame);
  drawPage();
}

function drawPage() {
  sheet.replaceChildren(h("img", { src: `/api/documents/${doc.id}/pages/${page}`,
    alt: t("Scan of page {page}. The text is beside it.", { page: page + 1 }) }));
  drawBar();
  drawBoxes();
}

function drawBar() {
  const button = (label, text, action, disabled) =>
    h("button", { type: "button", "aria-label": t(label), title: t(label), disabled, onclick: action }, text);
  bar.replaceChildren(
    button("Smaller", "−", () => setZoom(zoom - 1), zoom === 0),
    button("Larger", "+", () => setZoom(zoom + 1), zoom === ZOOMS.length - 1),
    ...(doc.pages > 1 ? [
      button("Page before", "‹", () => { page--; drawPage(); }, page === 0),
      h("span", {}, t("Page {page} of {pages}", { page: page + 1, pages: doc.pages })),
      button("Next page", "›", () => { page++; drawPage(); }, page === doc.pages - 1)] : []),
    h("span", { class: "hint" }, t("Click a word to find it in the text")));
}

function setZoom(value) {
  zoom = value;
  sheet.style.width = `${ZOOMS[zoom] * 100}%`;
  drawBar();
}

/** Draw a box around these words, and go to their page. */
export function showOnScan(words) {
  if (!sheet) return;
  chosen = words;
  if (words.length && words[0].page !== page) {
    page = words[0].page;
    drawPage();
  } else drawBoxes();
}

function drawBoxes() {
  for (const old of sheet.querySelectorAll(".box")) old.remove();
  const boxes = chosen.filter((w) => w.page === page).map((w) => {
    const [left, top, width, height] = w.box.map((part) => `${part * 100}%`);
    const box = h("div", { class: "box" });
    Object.assign(box.style, { left, top, width, height });
    return box;
  });
  sheet.append(...boxes);
  // Scroll only the scan, not the whole page.
  const box = boxes[0];
  if (box && zoom) frame.scrollTo({ left: box.offsetLeft - frame.clientWidth / 3, top: box.offsetTop - frame.clientHeight / 3 });
}

function clickScan(event) {
  const area = sheet.getBoundingClientRect();
  const x = (event.clientX - area.left) / area.width, y = (event.clientY - area.top) / area.height;
  const margin = 0.006;
  const word = doc.words.find((w) => w.page === page && x > w.box[0] - margin && x < w.box[0] + w.box[2] + margin
    && y > w.box[1] - margin && y < w.box[1] + w.box[3] + margin);
  if (word) onWord(word);
}
