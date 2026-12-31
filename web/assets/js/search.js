// Search everywhere (Ctrl+K): people, areas, roles and sections, with the keyboard or the pointer.
import { fetchBranch } from "./data.js";
import { styleAreas, NO_AREA } from "./area-style.js";
import { openDialog } from "./dialogs.js";
import { h, replace, uid } from "./dom.js";
import { byName, fold } from "./format.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { link } from "./router.js";
import { store } from "./store.js";
import { areaMark, avatar } from "./ui.js";

let isOpen = false;

export function openSearch(sections) {
  if (isOpen || document.querySelector("dialog[open]")) return;
  isOpen = true;
  const controller = new AbortController();
  const listId = uid("found");
  let data = store.pulse?.branchId === store.branchId ? store.pulse.data : null;
  let failed = false;
  let options = [];
  let active = 0;

  const input = h("input", { type: "text", role: "combobox", "aria-expanded": true, "aria-controls": listId, "aria-label": t("Buscar personas, áreas, puestos o secciones"), placeholder: t("Buscar personas, áreas, puestos o secciones"), autocomplete: "off", spellcheck: "false", on: { input: () => { active = 0; draw(); }, keydown: onKey } });
  const results = h("div", { class: "finder-list", id: listId, role: "listbox", "aria-label": t("Resultados") });
  const count = h("p", { class: "sr-only", role: "status" });

  function find() {
    const wanted = fold(input.value.trim());
    const hit = (...texts) => texts.some((text) => fold(text).includes(wanted));
    const pages = { title: t("Secciones"), items: sections.filter((item) => hit(item.title, item.words ?? "")).map((item) => ({ href: item.href, text: item.title, mark: icon(item.icon, 18) })) };
    if (!wanted || !data) return [pages];
    const styles = styleAreas(data.areas);
    const roles = new Map(data.roles.map((role) => [role.id, role]));
    const names = (person) => person.role_ids.map((id) => roles.get(id)?.name).filter(Boolean);
    return [
      { title: t("Personas"), items: [...data.employees].sort(byName).filter((person) => hit(person.name, ...names(person))).slice(0, 8).map((person) => ({ href: link("/equipo/persona", { id: person.id }), text: person.name, sub: names(person).join(", ") || t("Sin puesto"), mark: avatar(person.name, (styles.get(roles.get(Math.min(...person.role_ids))?.area_id) ?? NO_AREA).tone, "s") })) },
      { title: t("Áreas"), items: data.areas.filter((area) => hit(area.name)).slice(0, 5).map((area) => ({ href: link("/areas/detalle", { id: area.id }), text: area.name, mark: areaMark(styles.get(area.id)) })) },
      { title: t("Puestos"), items: data.roles.filter((role) => hit(role.name)).slice(0, 5).map((role) => ({ href: link("/areas/detalle", { id: role.area_id }), text: role.name, sub: styles.get(role.area_id)?.area.name, mark: areaMark(styles.get(role.area_id) ?? NO_AREA) })) },
      pages,
    ];
  }

  function draw() {
    const groups = find().filter((group) => group.items.length > 0);
    options = [];
    replace(results, groups.map((group) => {
      const headId = uid("group");
      return h("div", { role: "group", "aria-labelledby": headId }, h("p", { class: "finder-group", id: headId }, group.title), group.items.map((item) => {
        const index = options.length;
        const el = h("div", { class: "finder-item", role: "option", id: `${listId}-${index}`, "aria-selected": false, on: { click: () => go(item.href), pointermove: () => { if (active !== index) select(index); } } }, item.mark, h("span", { class: "grow" }, item.text), item.sub && h("span", { class: "muted small clip" }, item.sub));
        options.push({ el, href: item.href });
        return el;
      }));
    }), options.length === 0 && h("p", { class: "finder-empty" }, t("Nada coincide con “{value}”.", { value: input.value.trim() })),
    failed && input.value.trim() && h("p", { class: "finder-empty" }, t("No pudimos leer el equipo ni las áreas. Cerrá la búsqueda y probá de nuevo.")));
    count.textContent = options.length === 1 ? t("1 resultado") : t("{n} resultados", { n: options.length });
    select(Math.min(active, Math.max(0, options.length - 1)));
  }

  function select(index) {
    options[active]?.el.setAttribute("aria-selected", "false");
    active = index;
    const chosen = options[active]?.el;
    chosen?.setAttribute("aria-selected", "true");
    chosen?.scrollIntoView({ block: "nearest" });
    if (chosen) input.setAttribute("aria-activedescendant", chosen.id); else input.removeAttribute("aria-activedescendant");
  }

  function onKey(event) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (options.length > 0) select((active + (event.key === "ArrowDown" ? 1 : -1) + options.length) % options.length);
    } else if (event.key === "Enter" && options[active]) {
      event.preventDefault();
      go(options[active].href);
    }
  }

  function go(href) {
    dialog.close();
    location.hash = href.slice(1);
  }

  const dialog = openDialog({
    title: t("Buscar"), focus: () => input, onClose: () => { isOpen = false; controller.abort(); },
    body: [h("div", { class: "finder-box" }, icon("search", 20), input), results, count, h("div", { class: "finder-keys", "aria-hidden": "true" }, h("span", null, h("kbd", null, "↑"), " ", h("kbd", null, "↓"), ` ${t("elegir")}`), h("span", null, h("kbd", null, "Enter"), ` ${t("abrir")}`), h("span", null, h("kbd", null, "Esc"), ` ${t("cerrar")}`))],
  });
  dialog.el.classList.add("finder");
  draw();
  if (!data && store.branchId) fetchBranch(store.branchId, controller.signal).then((next) => { data = next; draw(); }, (error) => {
    if (error.name !== "ApiError" && error.name !== "AbortError") throw error;
    failed = error.name === "ApiError";
    if (failed) draw();
  });
}
