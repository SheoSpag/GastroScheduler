// Two people exchange their shifts: what each one gives and takes, and what stops it, before asking the server.
import { isStale, post } from "../api.js";
import { DAYS, fullDate } from "../dates.js";
import { openDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { createForm, selectField } from "../forms.js";
import { compareText, hours, num, sentence } from "../format.js";
import { paidHours, rulesFor, weeklyHours } from "../hours.js";
import { inside, t } from "../i18n.js";
import { avatar, button, notice, toast } from "../ui.js";
import { undoAction } from "./common.js";
import { dateOf, lockText, spokenRange, timeRange } from "./week-parts.js";

const firstName = (person) => person.name.split(" ")[0];

/** The shifts of this week that somebody else can give. */
export const swappable = (model, item) => model.placed.filter((other) => other.shift.employee_id !== item.shift.employee_id && model.employees.get(other.shift.employee_id).is_active);

/** Why somebody cannot take a shift once they have given theirs, or null. The server checks every rule again. */
function obstacle(model, person, gives, takes) {
  const lock = model.locks.get(`${person.id}/${dateOf(model, takes.day)}`);
  const others = model.around.filter((item) => item.shift.employee_id === person.id && item !== gives && item !== takes);
  const rest = rulesFor(person).min_rest_minutes;
  if (!person.is_active) return t("{name} ya no está activa.", { name: person.name });
  if (lock) return t("{name} tiene bloqueado el {day}: {lock}.", { name: person.name, day: DAYS[takes.day], lock: inside(lockText(lock.lock_reason)) });
  if (others.some((item) => item.day === takes.day)) return t("{name} ya tiene otro turno el {day}.", { name: person.name, day: DAYS[takes.day] });
  const near = others.find((item) => takes.start < item.end + rest && item.start < takes.end + rest);
  return near ? t("{name} no llega a descansar {rest} horas entre ese turno y el del {day}.", { name: person.name, rest: num(rest / 60), day: DAYS[(near.day + 7) % 7] }) : null;
}

function sideOf(model, person, gives, takes) {
  const length = (item) => paidHours(item.end - item.start, person);
  const before = model.assigned.get(person.id) ?? 0;
  const after = before - length(gives) + length(takes);
  const contracted = weeklyHours(person.monthly_hours);
  const what = (item) => `${DAYS[item.day]}, ${spokenRange(item)}, ${model.roleName(item.shift.role_id)}`;
  return h("li", null, h("span", { class: "person" }, avatar(person.name, model.toneOf(person), "s"), h("strong", null, person.name)),
    h("p", null, `${t("Deja:")} `, h("del", null, what(gives))),
    h("p", null, `${t("Toma:")} `, h("ins", null, what(takes))),
    h("p", { class: after > contracted + 0.05 ? "text-warn" : "muted" }, Math.abs(after - before) < 0.01 ? t("Sigue con {hours} de {hours2} esta semana.", { hours: hours(after), hours2: hours(contracted) }) : t("Pasa de {hours} a {hours2}, de {hours3} de contrato por semana.", { hours: hours(before), hours2: hours(after), hours3: hours(contracted) })));
}

/** Without `other`, it asks which shift to swap it for. */
export function openSwapDialog(context, item, other = null) {
  const { model } = context;
  const one = model.employees.get(item.shift.employee_id);
  const personOf = (shift) => model.employees.get(shift.shift.employee_id);
  const detail = h("div", { "aria-live": "polite" });
  let form = null;

  const options = swappable(model, item).sort((a, b) => a.day - b.day || compareText(personOf(a).name, personOf(b).name));
  const pick = other ? null : selectField({
    name: "other_id", label: t("Por el turno de"),
    options: [{ value: "", label: t("Elegí un turno") }, ...DAYS.map((_, day) => ({ label: sentence(fullDate(dateOf(model, day))), options: options.filter((option) => option.day === day).map((option) => ({ value: option.shift.id, label: `${personOf(option).name}, ${timeRange(option)}, ${model.roleName(option.shift.role_id)}` })) })).filter((group) => group.options.length > 0)],
  });
  pick?.input.addEventListener("change", () => draw(options.find((option) => option.shift.id === Number(pick.value)) ?? null));

  function draw(chosen) {
    const cancel = button(t("Cancelar"), { onClick: () => dialog.tryClose() });
    form = null;
    if (!chosen) return replace(detail, h("div", { class: "dialog-foot" }, cancel));
    const two = personOf(chosen);
    const sides = [{ person: one, gives: item, takes: chosen }, { person: two, gives: chosen, takes: item }];
    const list = h("ul", { class: "swap-list" }, sides.map(({ person, gives, takes }) => sideOf(model, person, gives, takes)));
    const problems = sides.map(({ person, gives, takes }) => obstacle(model, person, gives, takes)).filter(Boolean);
    if (problems.length > 0) return replace(detail, h("div", { class: "stack" }, list, notice("bad", problems.map((text) => h("p", null, text)), { title: t("No se puede intercambiar") })), h("div", { class: "dialog-foot" }, cancel));

    const missing = sides.filter(({ person, takes }) => !person.role_ids.includes(takes.shift.role_id));
    form = createForm({
      fields: [], foot: "dialog-foot", secondary: cancel, busyLabel: t("Intercambiando…"),
      submitLabel: missing.length === 0 ? t("Intercambiar") : missing.length === 1 ? t("Agregarle ese puesto e intercambiar") : t("Agregarles esos puestos e intercambiar"),
      layout: [list, missing.length > 0 && notice("warn", missing.map(({ person, takes }) => h("p", null, h("strong", null, `${t("{name} no tiene el puesto {role}.", { name: person.name, role: model.roleName(takes.shift.role_id) })} `), t("Si se lo agregás le queda para siempre, y el planificador también le va a dar turnos de {role}.", { role: model.roleName(takes.shift.role_id) }))), { title: missing.length === 1 ? t("Falta un puesto") : t("Faltan puestos") })],
      onSubmit: () => swap(chosen, two, missing.map(({ person, takes }) => ({ employee_id: person.id, role_id: takes.shift.role_id }))),
    });
    replace(detail, form.el);
  }

  async function swap(chosen, two, roles) {
    const [first, second] = [item.shift, chosen.shift];
    let done;
    try {
      done = await post(`/shift/${first.id}/swap`, { version: first.version, other_id: second.id, other_version: second.version, add_roles: roles });
    } catch (error) {
      if (error.name !== "ApiError") throw error;
      if (error.details?.employee) error.message = `${error.details.employee}: ${inside(error.message)}`;
      if (!isStale(error)) throw error;
      // What is on this dialog is old: it is seen again from the week.
      dialog.close({ force: true });
      toast(error.message, "bad");
      return void context.reload();
    }
    dialog.close({ force: true });
    toast(t("{first} y {first2} intercambiaron sus turnos.", { first: firstName(one), first2: firstName(two) }), "good", undoAction(context, () => post(`/shift/${first.id}/swap`, {
      version: done.shift.version, other_id: second.id, other_version: done.other.version, is_pinned: first.is_pinned, other_is_pinned: second.is_pinned, remove_roles: done.added_roles,
    })));
    context.reload();
  }

  const dialog = openDialog({ title: other ? t("¿Intercambiar estos turnos?") : t("Intercambiar el turno de {first}", { first: firstName(one) }), body: h("div", { class: "stack" }, pick && h("p", { class: "muted" }, t("{day}, {spoken_range}, {role}. Cambian las personas: cada turno sigue con su día, su horario y su puesto.", { day: sentence(DAYS[item.day]), spoken_range: spokenRange(item), role: model.roleName(item.shift.role_id) })), pick?.el, detail), isBusy: () => Boolean(form?.busy), focus: () => pick?.input });
  draw(other);
  if (other) (form?.submit ?? detail.querySelector("button")).focus();
}
