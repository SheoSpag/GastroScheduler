// Avisos al equipo: a short message that everybody with access reads on their phone.
import { del, listAll, post } from "../api.js";
import { isIsoDate, momentText, numericDate, today } from "../dates.js";
import { confirmDialog, openDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { areaField, createForm, required, textField } from "../forms.js";
import { t } from "../i18n.js";
import { store } from "../store.js";
import { button, createLoader, emptyState, iconButton, toast } from "../ui.js";

export function announcementsSection(content, { signal, actions }) {
  const branchId = store.branchId;
  const load = createLoader(content, { signal, rows: 4 });
  const reload = (quiet = true) => load((abort) => listAll(`/branch/${branchId}/announcements`, { signal: abort }), draw, { quiet });
  replace(actions, button(t("Escribir un aviso"), { kind: "primary", iconName: "plus", "data-focus-key": "add", onClick: () => openAnnouncementDialog({ branchId, reload }) }));

  function draw(items) {
    if (items.length === 0) return replace(content, emptyState({ title: t("Todavía no hay avisos"), text: t("Sirven para lo que le importa a todo el equipo: una reunión, un evento, un cambio de carta.") }));
    replace(content, h("ul", { class: "my-cards" }, [...items].sort((a, b) => b.id - a.id).map((item) => h("li", { class: "card" },
      h("div", { class: "card-head" }, h("h2", null, item.title), iconButton(t("Borrar el aviso {title}", { title: item.title }), "trash", () => remove(item))), h("p", { class: "my-text" }, item.body),
      h("p", { class: "muted small" }, (!item.expires_on ? t("Enviado el {moment}. No vence.", { moment: momentText(item.created_at) }) : (item.expires_on < today() ? t("Enviado el {moment}. Venció el {numeric_date}: el equipo ya no lo ve.", { moment: momentText(item.created_at), numeric_date: numericDate(item.expires_on) }) : t("Enviado el {moment}. Se ve hasta el {numeric_date}.", { moment: momentText(item.created_at), numeric_date: numericDate(item.expires_on) }))))))));
  }

  async function remove(item) {
    const done = await confirmDialog({ title: t("¿Borrar este aviso?"), message: t("{title}. El equipo deja de verlo.", { title: item.title }), confirmLabel: t("Borrar"), busyLabel: t("Borrando…"), danger: true, action: () => del(`/announcement/${item.id}`).catch((error) => { if (error.status !== 404) throw error; }) });
    if (done) { toast(t("Aviso borrado.")); reload(); }
  }
  reload(false);
}

export function openAnnouncementDialog({ branchId, reload }) {
  const title = textField({ name: "title", label: t("Título"), maxlength: 120, "data-autofocus": true });
  const text = areaField({ name: "body", label: t("Mensaje"), rows: 5, maxlength: 4000 });
  const until = textField({ name: "expires_on", label: t("Se ve hasta"), type: "date", optional: true, min: today(), max: "2099-12-31" });
  const form = createForm({
    draftKey: `announcement-${branchId}`, fields: [title, text, until], submitLabel: t("Enviar al equipo"), busyLabel: t("Enviando…"), foot: "dialog-foot",
    validate: (values) => ({ title: required(values.title), body: required(values.body), expires_on: values.expires_on && (!isIsoDate(values.expires_on) || values.expires_on < today()) ? t("Elegí una fecha de hoy en adelante.") : null }),
    async onSubmit(values) {
      await post(`/branch/${branchId}/announcements`, { title: values.title.trim(), body: values.body.trim(), expires_on: values.expires_on || null });
      dialog.close({ force: true });
      toast(t("Aviso enviado al equipo de esta sucursal."));
      reload();
    },
  });
  const dialog = openDialog({ title: t("Aviso para el equipo"), body: [h("p", { class: "muted" }, t("Lo ven las personas de esta sucursal que tienen acceso a la app.")), form.el], isDirty: form.isDirty, isBusy: () => form.busy });
}
