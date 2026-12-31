// Charts of the app, drawn as SVG at the real width of their place. All of them share the axis, the readout
// under the pointer, the keyboard (arrows) and a table with the same numbers.
import { h, replace } from "./dom.js";
import { t } from "./i18n.js";

const NS = "http://www.w3.org/2000/svg";
function s(tag, attributes = {}, ...children) {
  const el = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attributes)) if (value !== undefined && value !== null && value !== false) el.setAttribute(key, value);
  el.append(...children.filter((child) => child !== null && child !== undefined && child !== false));
  return el;
}

/** Round steps for an axis from zero. */
function scaleTo(max, lines = 4) {
  if (!(max > 0)) return { top: 1, marks: [0] };
  const raw = max / lines;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((n) => n * power).find((n) => n >= raw);
  const count = Math.ceil(max / step - 1e-9);
  return { top: step * count, marks: Array.from({ length: count + 1 }, (_, i) => i * step) };
}

const barPath = (x, y, width, height, radius) => {
  const r = Math.min(radius, width / 2, height);
  return `M${x} ${y + height}V${y + r}Q${x} ${y} ${x + r} ${y}H${x + width - r}Q${x + width} ${y} ${x + width} ${y + r}V${y + height}Z`;
};

const TOP = 18;
const BOTTOM = 24;

/**
 * `points`: [{label, spoken, values: [number | null]}], one value per series.
 * `series`: [{name, tone, soft}] in a fixed order. `kind`: "stack" | "group" | "line".
 * `format` writes a value; `axis` writes it short. `reference`: {value, label}. `max` fixes the top (1 for a share).
 */
export function chart({ caption, points, series, kind = "stack", format, axis = format, reference, max, height = 220, labelLast = kind === "line" }) {
  const several = series.length > 1;
  const plot = h("div", { class: "chart-plot", tabIndex: 0, role: "group", "aria-roledescription": t("gráfico"), "aria-label": t("{caption}. Usá las flechas para recorrer los valores, o abrí la tabla.", { caption }) });
  const tip = h("div", { class: "chart-tip", hidden: true, "aria-hidden": "true" });
  const live = h("p", { class: "sr-only", role: "status" });
  const known = (value) => typeof value === "number";
  const total = (point) => point.values.filter(known).reduce((sum, value) => sum + value, 0);
  const highest = Math.max(0, reference?.value ?? 0, ...points.map((point) => (kind === "stack" ? total(point) : Math.max(0, ...point.values.filter(known)))));
  const { top, marks } = max ? { top: max, marks: [0, 0.25, 0.5, 0.75, 1].map((n) => n * max) } : scaleTo(highest);
  let bands = [];
  let centers = [];
  let width = 0;
  let active = -1;

  function draw() {
    const left = Math.max(...marks.map((mark) => axis(mark).length)) * 6.2 + 12;
    const inner = Math.max(60, width - left - 4);
    const bottom = height - BOTTOM;
    const y = (value) => bottom - (value / top) * (bottom - TOP);
    const slot = inner / points.length;
    centers = points.map((_, i) => left + slot * (i + 0.5));
    const every = Math.ceil((Math.max(...points.map((point) => point.label.length)) * 6 + 10) / slot);
    const svg = s("svg", { width, height, viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });
    for (const mark of marks) svg.append(s("line", { class: mark === 0 ? "base-line" : "grid-line", x1: left, x2: width, y1: y(mark), y2: y(mark) }), s("text", { x: left - 8, y: y(mark) + 4, "text-anchor": "end" }, axis(mark)));
    bands = points.map((_, i) => s("rect", { class: "hover-band", x: left + slot * i, y: TOP - 8, width: slot, height: bottom - TOP + 8 }));
    svg.append(...bands);
    points.forEach((point, i) => { if ((points.length - 1 - i) % every === 0) svg.append(s("text", { x: centers[i], y: height - 6, "text-anchor": "middle" }, point.label)); });

    if (kind === "line") series.forEach((item, k) => {
      const group = s("g", { class: `chart-series ${item.tone ?? ""}` });
      // A week without data is a hole in the line, not a zero.
      const runs = [];
      points.forEach((point, i) => {
        if (!known(point.values[k])) return void runs.push([]);
        if (runs.length === 0) runs.push([]);
        runs.at(-1).push([centers[i], y(point.values[k])]);
      });
      for (const run of runs.filter((items) => items.length > 0)) {
        const path = run.map(([a, b]) => `${a} ${b}`).join("L");
        if (!several && run.length > 1) group.append(s("path", { class: "area", d: `M${path}L${run.at(-1)[0]} ${bottom}L${run[0][0]} ${bottom}Z` }));
        if (run.length > 1) group.append(s("path", { class: "line", d: `M${path}` }));
        for (const [a, b] of run) group.append(s("circle", { class: "dot", cx: a, cy: b, r: 4.5 }));
      }
      svg.append(group);
    });
    else points.forEach((point, i) => {
      const columns = kind === "group" ? series.length : 1;
      const thick = Math.min(24, (slot * 0.68) / columns);
      let base = 0;
      const last = kind === "stack" ? point.values.findLastIndex((value) => value > 0) : -1;
      series.forEach((item, k) => {
        const value = point.values[k];
        if (!known(value) || value <= 0) return;
        const x = centers[i] - (thick * columns + 2 * (columns - 1)) / 2 + (kind === "group" ? k * (thick + 2) : 0);
        const from = y(base);
        const to = y(base + value);
        const gap = kind === "stack" && base > 0 ? 2 : 0;
        const tall = Math.max(1, from - to - gap);
        svg.append(s("g", { class: `chart-series ${item.tone ?? ""}` }, s("path", { class: item.soft ? "mark-soft" : "mark", d: barPath(x, to, thick, tall, kind === "group" || k === last ? 4 : 0) })));
        if (kind === "stack") base += value;
      });
    });

    if (reference) svg.append(s("line", { class: "ref-line", x1: left, x2: width, y1: y(reference.value), y2: y(reference.value) }), s("text", { x: width, y: y(reference.value) - 5, "text-anchor": "end" }, `${reference.label}: ${format(reference.value)}`));
    if (labelLast) {
      const i = points.findLastIndex((point) => known(point.values[0]));
      if (i >= 0 && !several) svg.append(s("text", { class: "chart-value", x: Math.min(centers[i], width - 26), y: Math.max(12, y(points[i].values[0]) - 10), "text-anchor": "middle" }, axis(points[i].values[0])));
    }
    replace(plot, svg, tip);
    show(active);
  }

  function show(i, speak = false) {
    bands[active]?.classList.remove("is-on");
    active = i;
    tip.hidden = i < 0;
    if (i < 0) return;
    const point = points[i];
    bands[i].classList.add("is-on");
    const line = (value, name, item) => h("div", { class: item?.tone }, item && h("i", { class: item.soft && "is-soft" }), h("strong", null, value === null || value === undefined ? t("Sin datos") : format(value)), h("span", null, name));
    replace(tip, h("p", null, point.spoken ?? point.label), point.values.map((value, k) => line(value, several ? series[k].name : "", series[k])),
      kind === "stack" && several && line(total(point), t("en total")), point.note && h("p", null, point.note));
    const half = tip.offsetWidth / 2;
    tip.style.transform = `translate(${Math.max(0, Math.min(width - half * 2, centers[i] - half))}px, -0.5rem)`;
    if (speak) live.textContent = `${point.spoken ?? point.label}: ${point.values.map((value, k) => `${several ? `${series[k].name}, ` : ""}${known(value) ? format(value) : t("sin datos")}`).join("; ")}`;
  }

  plot.addEventListener("pointermove", (event) => {
    const x = event.clientX - plot.getBoundingClientRect().left;
    let nearest = 0;
    centers.forEach((center, i) => { if (Math.abs(center - x) < Math.abs(centers[nearest] - x)) nearest = i; });
    if (nearest !== active) show(nearest);
  });
  plot.addEventListener("pointerleave", () => show(-1));
  plot.addEventListener("blur", () => show(-1));
  plot.addEventListener("keydown", (event) => {
    const next = { ArrowRight: active + 1, ArrowLeft: active < 0 ? points.length - 1 : active - 1, Home: 0, End: points.length - 1, Escape: -1 }[event.key];
    if (next === undefined || (event.key === "Escape" && active < 0)) return;
    event.preventDefault();
    show(Math.max(-1, Math.min(points.length - 1, next)), true);
  });
  new ResizeObserver(([entry]) => {
    const wide = Math.floor(entry.contentRect.width);
    if (wide > 0 && wide !== width) { width = wide; requestAnimationFrame(draw); }
  }).observe(plot);

  return h("div", { class: "chart" },
    several && h("div", { class: "legend" }, series.map((item) => h("span", { class: item.tone }, h("i", { class: item.soft && "is-soft" }), item.name))),
    plot, live,
    h("details", { class: "chart-table" }, h("summary", null, t("Ver los números en una tabla")),
      h("div", { class: "chart-table-scroll" }, h("table", { class: "mini-table" }, h("caption", { class: "sr-only" }, caption),
        h("thead", null, h("tr", null, h("th", { scope: "col" }, t("Período")), several ? series.map((item) => h("th", { scope: "col", class: "num" }, item.name)) : h("th", { scope: "col", class: "num" }, series[0].name), kind === "stack" && several && h("th", { scope: "col", class: "num" }, t("Total")))),
        h("tbody", null, points.map((point) => h("tr", null, h("th", { scope: "row" }, point.spoken ?? point.label), point.values.map((value) => h("td", { class: "num" }, known(value) ? format(value) : t("Sin datos"))), kind === "stack" && several && h("td", { class: "num" }, format(total(point))))))))));
}

/** One bar per person or thing, with an optional mark (the contract) on each. `rows`: [{label, value, mark, text, tone, over, href}] */
export function bars(rows) {
  const top = Math.max(1, ...rows.map((row) => Math.max(row.value, row.mark ?? 0)));
  return h("ul", { class: "hbars" }, rows.map((row) => h("li", { class: "hbar" },
    row.href ? h("a", { href: row.href, class: "clip row-link" }, row.label) : h("span", { class: "clip" }, row.label),
    h("span", { class: ["hbar-track", row.tone], "aria-hidden": "true", vars: { w: `${(row.value / top) * 100}%`, at: `${((row.mark ?? 0) / top) * 100}%` } }, h("i", { class: row.over && "is-over" }), row.mark !== undefined && h("b")),
    h("span", { class: "small" }, row.text))));
}
