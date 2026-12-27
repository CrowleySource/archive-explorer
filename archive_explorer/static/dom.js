// Small helpers to build the page. Text always goes in as text, never as HTML:
// names and documents come from outside and could contain anything.
import { t } from "./i18n.js";

const SVG = new Set(["svg", "g", "line", "circle", "text", "title"]);

/** Create an element: h("button", { class: "main", onclick: save }, "Save") */
export function h(tag, attributes = {}, ...children) {
  const isSvg = SVG.has(tag);
  const element = isSvg ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on")) element.addEventListener(name.slice(2), value);
    else if (name === "value" || name === "checked" || name === "indeterminate") element[name] = value;
    else element.setAttribute(name, value === true ? "" : value);
  }
  element.append(...children.flat(Infinity).filter((child) => child !== null && child !== undefined && child !== false));
  return element;
}

export const $ = (id) => document.getElementById(id);

let timer;
/** Tell the person what happened. Errors stay until the next message. */
export function say(text, isError = false) {
  clearTimeout(timer);
  const box = $("message");
  box.className = isError ? "error" : "";
  box.setAttribute("role", isError ? "alert" : "status");
  box.replaceChildren(text ? h("p", {}, text) : "",
    isError ? h("button", { type: "button", onclick: () => say("") }, t("Close")) : "");
  if (text && !isError) timer = setTimeout(() => say(""), 5000);
}

/** Run something that can fail, and show the reason if it does. */
export async function attempt(action) {
  try {
    return await action();
  } catch (error) {
    say(t(error.message), true);
    return undefined;
  }
}

/** Open the dialog with a title, some content and the buttons. Resolves when it closes. */
export function openDialog(title, content, buttons) {
  const dialog = $("dialog");
  return new Promise((resolve) => {
    const form = h("form", { method: "dialog" },
      h("h2", {}, title), content,
      h("div", { class: "buttons" }, buttons.map(([value, label, style]) =>
        h("button", { value, class: style, formnovalidate: value === "" }, label))));
    dialog.replaceChildren(form);
    dialog.returnValue = "";
    dialog.onclose = () => resolve(dialog.returnValue);
    dialog.showModal();
  });
}

export function formatDate(value) {
  if (!value) return t("no date");
  const show = (iso) => {
    const [year, month, day] = iso.split("-").map(Number);
    if (!month) return String(year);
    const options = { month: "long", year: "numeric", timeZone: "UTC", ...(day ? { day: "numeric" } : {}) };
    return new Intl.DateTimeFormat(document.documentElement.lang, options).format(Date.UTC(year, month - 1, day || 1));
  };
  return value.split("/").map(show).join(" – ");
}
