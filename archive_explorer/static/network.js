// Names drawn as a network: two names are linked when they are in the same document.
import { get } from "./api.js";
import { filterByName } from "./documents.js";
import { $, h } from "./dom.js";
import { t } from "./i18n.js";

const KINDS = { PER: "People", LOC: "Places", ORG: "Organisations" };
const shown = { PER: true, LOC: true, ORG: true };
let graph;

export async function showNetwork(main) {
  graph = await get("network", { limit: innerWidth < 760 ? 20 : 60 }); // names overlap on a small screen
  main.replaceChildren(h("section", { class: "page wide" },
    h("h1", {}, t("Network")),
    h("p", { class: "intro" }, t("Two names are linked when they are in the same document. This shows who appears together, not that they knew each other."),
      graph.total > graph.nodes.length ? ` ${t("Only the {shown} most frequent of {total} names are drawn.", { shown: graph.nodes.length, total: graph.total })}` : ""),
    h("fieldset", { class: "kinds" }, h("legend", { class: "hidden" }, t("Show")), Object.entries(KINDS).map(([kind, label]) =>
      h("label", {}, h("input", { type: "checkbox", checked: shown[kind], onchange: (event) => { shown[kind] = event.target.checked; draw(); } }),
        h("span", { class: `dot ${kind}` }), t(label)))),
    h("div", { class: "network" }, h("div", { id: "drawing" }), h("div", { id: "about", "aria-live": "polite" }))));
  draw();
}

/** Names push each other away, links pull them together: repeat until the drawing is calm. */
function arrange(nodes, links, width, height) {
  nodes.forEach((n, i) => {
    const angle = i * 2.4, radius = 22 * Math.sqrt(i + 1); // start on a spiral, always the same
    Object.assign(n, { x: width / 2 + radius * Math.cos(angle), y: height / 2 + radius * Math.sin(angle), vx: 0, vy: 0 });
  });
  const steps = 400, push = (width * height) / Math.max(nodes.length, 8) * 0.55;
  for (let step = 0; step < steps; step++) {
    const heat = 1 - step / steps;
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        const a = nodes[i], b = nodes[j];
        const dx = (a.x - b.x) / 1.6, dy = a.y - b.y; // labels are wide, so more room sideways
        const force = push / (dx * dx + dy * dy + 60) / 12;
        const distance = Math.hypot(dx, dy) || 1;
        a.vx += (dx / distance) * force * 1.6; a.vy += (dy / distance) * force;
        b.vx -= (dx / distance) * force * 1.6; b.vy -= (dy / distance) * force;
      }
    }
    for (const { from, to } of links) {
      const dx = to.x - from.x, dy = to.y - from.y, distance = Math.hypot(dx, dy) || 1;
      const force = ((distance - 70) / distance) * 0.008;
      from.vx += dx * force; from.vy += dy * force; to.vx -= dx * force; to.vy -= dy * force;
    }
    for (const n of nodes) {
      n.vx += (width / 2 - n.x) * 0.004;
      n.vy += (height / 2 - n.y) * 0.006;
      n.x += n.vx * heat;
      n.y += n.vy * heat;
      n.vx *= 0.75; n.vy *= 0.75;
    }
  }
  // Stretch the result to fill the drawing, with some room for the labels on the right.
  for (const [axis, first, last] of [["x", 20, width - 150], ["y", 20, height - 20]]) {
    const values = nodes.map((n) => n[axis]), low = Math.min(...values), range = Math.max(...values) - low;
    for (const n of nodes) n[axis] = range ? first + ((n[axis] - low) / range) * (last - first) : (first + last) / 2;
  }
}

function draw() {
  const box = $("drawing"), width = Math.max(box.clientWidth, 320), height = Math.max(520, Math.min(720, width * 0.7));
  const nodes = graph.nodes.map((n, id) => ({ ...n, id })).filter((n) => shown[n.label]);
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const links = graph.links.filter((l) => byId.has(l.source) && byId.has(l.target))
    .map((l) => ({ from: byId.get(l.source), to: byId.get(l.target), documents: l.documents }));
  if (!nodes.length) return box.replaceChildren(h("p", { class: "empty" }, t("No names to draw.")));
  arrange(nodes, links, width, height);
  for (const l of links) {
    l.line = h("line", { x1: l.from.x, y1: l.from.y, x2: l.to.x, y2: l.to.y, "stroke-width": Math.min(1 + l.documents * 0.7, 6) });
  }
  for (const n of nodes) {
    const radius = 4 + 2.2 * Math.sqrt(n.documents);
    n.group = h("g", { class: `node ${n.label}`, tabindex: 0, role: "button", transform: `translate(${n.x} ${n.y})`,
      "aria-label": t("{name}, {documents} documents", n), onclick: () => choose(n, nodes, links),
      onkeydown: (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); choose(n, nodes, links); } } },
    h("circle", { r: radius }), h("text", { x: radius + 4, y: 5 }, n.name));
  }
  box.replaceChildren(h("svg", { viewBox: `0 0 ${width} ${height}`, role: "group", "aria-label": t("Network of names") },
    links.map((l) => l.line), nodes.map((n) => n.group)));
  $("about").replaceChildren(h("p", { class: "note" }, t("Choose a name to see its links. The view “Names” has the same information as a table.")));
}

function choose(node, nodes, links) {
  const near = new Map(links.filter((l) => l.from === node || l.to === node)
    .map((l) => [l.from === node ? l.to : l.from, l.documents]));
  for (const n of nodes) n.group.classList.toggle("dim", n !== node && !near.has(n));
  for (const l of links) {
    l.line.classList.toggle("hot", l.from === node || l.to === node);
    l.line.classList.toggle("dim", l.from !== node && l.to !== node);
  }
  node.group.parentNode.append(node.group); // on top of the others
  node.group.focus();
  const sorted = [...near].sort(([a, x], [b, y]) => y - x || a.name.localeCompare(b.name));
  $("about").replaceChildren(
    h("h2", {}, node.name),
    h("button", { type: "button", class: "main", onclick: () => filterByName(node.label, node.name) },
      t(node.documents === 1 ? "Show the document" : "Show the {documents} documents", node)),
    sorted.length ? h("p", { class: "note" }, t("In the same documents:")) : "",
    h("ul", { class: "plain" }, sorted.map(([n, count]) => h("li", {},
      h("button", { type: "button", class: `entry ${n.label} accepted`, onclick: () => choose(n, nodes, links) }, n.name), ` ${count}`))));
}
