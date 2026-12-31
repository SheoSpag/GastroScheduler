// Holidays and days on which an employee cannot work: they ask, and the manager answers.
import { get, post } from "../api.js";
import { diffDays, isIsoDate, today } from "../dates.js";
import { confirmDialog, openDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { areaField, choiceField, createForm, textField } from "../forms.js";
import { day, t } from "../i18n.js";
import { icon } from "../icons.js";
import { button, createLoader, emptyState, pageHead, status, toast } from "../ui.js";

const KINDS = { vacation: t("Vacaciones"), unavailable: t("No puedo trabajar") };
const STATES = { pending: ["info", t("Esperando respuesta"), "clock"], approved: ["good", t("Aprobado"), "check"], rejected: ["bad", t("No aprobado"), "close"], cancelled: ["plain", t("Cancelado")] };
const MAX_DAYS = 60;
const dates = ({ first_date: first, last_date: last }) => (first === last ? day(first, { weekday: "short", day: "numeric", month: "long", year: "numeric" }) : `${day(first, { day: "numeric", month: "long" })} – ${day(last, { day: "numeric", month: "long", year: "numeric" })}`);

export function mount(main, { signal }) {
  const body = h("div");
  const load = createLoader(body, { signal, rows: 4 });
  replace(main, pageHead(t("Mis pedidos"), { lead: t("Pedí vacaciones o avisá qué días no podés trabajar. Tu encargado responde y te llega un aviso."), actions: [button(t("Nuevo pedido"), { kind: "primary", iconName: "plus", "data-focus-key": "new", onClick: openNew })] }), body);
  const reload = (quiet = true) => load((abort) => get("/me/requests", { signal: abort }), draw, { quiet });

  function draw(requests) {
    if (requests.length === 0) return replace(body, emptyState({ title: t("Todavía no hiciste ningún pedido") }));
    replace(body, h("ul", { class: "my-cards" }, requests.map((item) => h("li", { class: "card" },
      h("div", { class: "card-head" }, h("h2", null, (KINDS[item.kind] ?? item.kind)), status(STATES[item.status][0], STATES[item.status][1], STATES[item.status][2])),
      h("p", null, icon("calendar", 16), " ", dates(item)),
      item.note && h("p", { class: "muted" }, item.note),
      item.answer && h("p", null, h("strong", null, `${t("Respuesta")}: `), item.answer),
      item.status === "pending" && h("div", null, button(t("Cancelar pedido"), { kind: "quiet-danger", "aria-label": `${t("Cancelar pedido")}: ${dates(item)}`, onClick: () => cancel(item) }))))));
  }

  function openNew() {
    const kind = choiceField({ name: "kind", legend: t("Tipo"), value: "vacation", options: Object.entries(KINDS).map(([value, label]) => ({ value, label: label })) });
    const first = textField({ name: "first_date", label: t("Desde"), type: "date", min: today() });
    const last = textField({ name: "last_date", label: t("Hasta"), type: "date", min: today(), optional: true });
    const note = areaField({ name: "note", label: t("Nota"), optional: true, maxlength: 500, hint: t("La lee tu encargado. No hace falta que cuentes motivos de salud.") });
    const form = createForm({
      draftKey: "my-request", fields: [kind, first, last, note], submitLabel: t("Mandar pedido"), busyLabel: t("Enviando…"), foot: "dialog-foot",
      layout: [kind.el, h("div", { class: "field-row" }, first.el, last.el), h("p", { class: "field-hint" }, t("Para un solo día, dejá Hasta vacío.")), note.el],
      validate(values) {
        const end = values.last_date || values.first_date;
        if (!isIsoDate(values.first_date)) return { first_date: t("Elegí el primer día.") };
        if (values.first_date < today()) return { first_date: t("Los días del pedido no pueden haber pasado.") };
        return { last_date: !isIsoDate(end) || end < values.first_date ? t("Tiene que ser igual o posterior a Desde.") : diffDays(values.first_date, end) >= MAX_DAYS ? t("Podés pedir hasta 60 días por vez.") : null };
      },
      async onSubmit(values) {
        await post("/me/requests", { kind: values.kind, first_date: values.first_date, last_date: values.last_date || values.first_date, note: values.note.trim() || null });
        dialog.close({ force: true });
        toast(t("Pedido enviado."));
        reload();
      },
    });
    first.input.addEventListener("change", () => { last.input.min = first.value || today(); });
    const dialog = openDialog({ title: t("Nuevo pedido"), size: "s", body: form.el, isDirty: form.isDirty, isBusy: () => form.busy });
  }

  async function cancel(item) {
    const done = await confirmDialog({ title: t("¿Cancelar este pedido?"), message: dates(item), confirmLabel: t("Cancelar pedido"), cancelLabel: t("Volver"), danger: true, onStale: reload, action: () => post(`/me/requests/${item.id}/cancel`) });
    if (done) { toast(t("Pedido cancelado.")); reload(); }
  }

  reload(false);
  return null;
}
