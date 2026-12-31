// Table with sortable headings and pages. On a phone every row reads as a card and sorting moves to a list.
import { h, replace, uid } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { compareText } from "./format.js";
import { iconButton } from "./ui.js";

const compare = (a, b) => (typeof a === "string" || typeof b === "string" ? compareText(a, b) : (a ?? -Infinity) - (b ?? -Infinity));

/** Words go from A to Z, dates from the oldest and quantities from less to more. */
function wayName(column, rows, descending) {
  const words = rows.map((row) => column.sort(row)).filter((value) => typeof value === "string");
  if (words.length === 0) return descending ? t("de mayor a menor") : t("de menor a mayor");
  if (words.every((word) => /^\d{4}-\d\d-\d\d/.test(word))) return descending ? t("primero lo más nuevo") : t("primero lo más viejo");
  return descending ? t("de la Z a la A") : t("de la A a la Z");
}

/**
 * `columns`: {key, label, cell(row), sort(row), num, header, className, hidden (name for screen readers only),
 * extra (repeats something: only with room for it), wide (left out on a tablet: it is one click away)}.
 * `count(n)`: how many there are, as "12 turnos". `state` = {sort, descending, page, size} belongs to the caller, so that drawing again keeps it.
 */
export function dataTable({ caption, columns, rows, state, count, sizes = [10, 25, 50, 100] }) {
  const root = h("div");

  function draw(focusKey) {
    const column = columns.find((item) => item.key === state.sort && item.sort);
    const sorted = column ? [...rows].sort((a, b) => compare(column.sort(a), column.sort(b)) * (state.descending ? -1 : 1)) : rows;
    const pages = Math.max(1, Math.ceil(sorted.length / state.size));
    state.page = Math.min(Math.max(0, state.page), pages - 1);
    const first = state.page * state.size;
    const shown = sorted.slice(first, first + state.size);
    const sortable = columns.filter((item) => item.sort);
    const sortId = uid("sort");

    replace(root,
      sortable.length > 0 && h("div", { class: "table-sort" }, h("label", { for: sortId, class: "nowrap" }, t("Ordenar por")),
        h("select", { id: sortId, on: { change: (event) => { const [key, way] = event.target.value.split("/"); Object.assign(state, { sort: key, descending: way === "1", page: 0 }); draw(); } } },
          sortable.flatMap((item) => ["0", "1"].map((way) => h("option", { value: `${item.key}/${way}`, selected: item.key === state.sort && (way === "1") === Boolean(state.descending) }, `${item.label}, ${wayName(item, rows, way === "1")}`))))),
      h("div", { class: "table-wrap" },
        h("table", { class: "list-table" }, h("caption", { class: "sr-only" }, caption),
          h("thead", null, h("tr", null, columns.map((item) => h("th", { scope: "col", class: [item.num && "num", item.extra && "is-extra", item.wide && "is-wide"], "aria-sort": item.sort && item.key === state.sort ? (state.descending ? "descending" : "ascending") : undefined },
            item.hidden ? h("span", { class: "sr-only" }, item.label)
              : item.sort ? h("button", { type: "button", class: "sort-btn", data: { focusKey: `sort-${item.key}` }, on: { click: () => { Object.assign(state, { descending: item.key === state.sort ? !state.descending : Boolean(item.num), sort: item.key, page: 0 }); draw(`sort-${item.key}`); } } }, item.num ? [icon("down", 14), item.label] : [item.label, icon("down", 14)])
              : item.label)))),
          h("tbody", null, shown.map((row) => h("tr", null, columns.map((item) => item.header
            ? h("th", { scope: "row", class: item.className }, item.cell(row))
            : h("td", { class: [item.num && "num", item.extra && "is-extra", item.wide && "is-wide", item.className], "data-label": item.hidden ? undefined : item.label }, item.cell(row))))))),
        (pages > 1 || rows.length > sizes[0]) && h("div", { class: "table-foot" },
          h("span", { role: "status" }, t("{first} a {first2} de {count}", { first: first + 1, first2: first + shown.length, count: count(sorted.length) })),
          h("div", { class: "pager" },
            h("label", { for: `${sortId}-n` }, t("Por página")),
            h("select", { id: `${sortId}-n`, data: { focusKey: "page-size" }, on: { change: (event) => { state.size = Number(event.target.value); state.page = 0; draw("page-size"); } } }, sizes.map((size) => h("option", { value: size, selected: size === state.size }, size))),
            iconButton(t("Página anterior"), "left", () => { state.page -= 1; draw("page-prev"); }, { "data-focus-key": "page-prev", disabled: state.page === 0 }),
            h("span", null, t("{page} de {pages}", { page: state.page + 1, pages })),
            iconButton(t("Página siguiente"), "right", () => { state.page += 1; draw("page-next"); }, { "data-focus-key": "page-next", disabled: state.page >= pages - 1 })))));
    if (focusKey) {
      const wanted = root.querySelector(`[data-focus-key="${focusKey}"]`);
      (wanted?.disabled ? root.querySelector("[data-focus-key='page-size']") : wanted)?.focus({ preventScroll: true });
    }
  }
  draw();
  return root;
}
