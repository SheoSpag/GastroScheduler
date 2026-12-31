// The bonuses of a person: when they earn more, and how much.
import { put } from "../api.js";
import { DAYS, DAYS_SHORT, clock, isIsoDate, numericDate, timeToMinutes } from "../dates.js";
import { openDialog } from "../dialogs.js";
import { h, replace, uid } from "../dom.js";
import { checkField, createForm } from "../forms.js";
import { currencySign, decimalForInput, list, money, moneyCents, num, parseDecimal, sentence } from "../format.js";
import { t } from "../i18n.js";
import { icon } from "../icons.js";
import { amountOf, hourBase, isSalaried } from "../pay.js";
import { button, iconButton, notice, toast } from "../ui.js";

const MAX_BONUSES = 20;
export const ESTIMATE = t("Es una estimación para planificar, no una liquidación de sueldos.");

/** "€ 14,50 por hora", "€ 2.600 por mes", or null. */
export const payText = (person) => (amountOf(person) === null ? null : isSalaried(person) ? t("{money} por mes", { money: money(person.monthly_salary) }) : t("{money} por hora", { money: money(person.hourly_wage) }));

const PLURALS = [t("lunes"), t("martes"), t("miércoles"), t("jueves"), t("viernes"), t("sábados"), t("domingos")];
/** Consecutive days read as "lunes a viernes". */
function daysText(days) {
  if (days.length === 7) return t("Todos los días");
  if (days.length > 2 && days.at(-1) - days[0] === days.length - 1) return t("De {day2} a {day}", { day2: DAYS[days[0]], day: DAYS[days.at(-1)] });
  return t("Los {days}", { days: list(days.map((day) => PLURALS[day])) });
}

/** A bonus in words: {when, much}. */
export function bonusText(bonus, person) {
  const time = bonus.start_time ? t(", de {clock} a {clock2}", { clock: clock(timeToMinutes(bonus.start_time)), clock2: clock(timeToMinutes(bonus.end_time)) }) : "";
  const base = hourBase(person);
  return {
    when: (bonus.on_date ? t("El {numeric_date}", { numeric_date: numericDate(bonus.on_date) }) : daysText(bonus.week_days)) + time,
    much: bonus.kind === "per_hour" ? t("{money} más por hora", { money: money(bonus.amount) }) : bonus.kind === "per_shift" ? t("{money} por turno", { money: money(bonus.amount) })
      : (base === null ? t("{amount} % más por hora", { amount: num(bonus.amount) }) : t("{amount} % más por hora ({money_cents})", { amount: num(bonus.amount), money_cents: moneyCents((base * bonus.amount) / 100) })),
  };
}

/** Why percentages cannot be offered for that person, or null. */
const noPercent = (person) => (hourBase(person) !== null ? null : amountOf(person) === null ? (isSalaried(person) ? t("Para poner un porcentaje, primero cargá el sueldo.") : t("Para poner un porcentaje, primero cargá el valor hora.")) : t("Para poner un porcentaje, primero cargá sus horas de contrato: con eso se calcula cuánto vale su hora."));

export function openBonusesDialog(person, { reload }) {
  const rows = [];
  const listing = h("ul", { class: "peak-rows" });
  const empty = h("p", { class: "muted" }, t("Todavía no tiene bonos."));
  const missing = noPercent(person);

  function addRow(bonus = { kind: "per_hour", amount: null, week_days: [], on_date: null, start_time: null, end_time: null }, focus = false) {
    const id = uid("bn");
    const days = DAYS.map((day, i) => ({ i, input: h("input", { type: "checkbox", id: `${id}-${i}`, checked: bonus.week_days?.includes(i) ?? false, "aria-label": day }) }));
    const chips = h("div", { class: "day-chips" }, days.map((day) => h("label", { for: day.input.id }, day.input, h("span", { "aria-hidden": "true" }, DAYS_SHORT[day.i]))));
    const date = h("input", { type: "date", value: bonus.on_date ?? "", min: "2000-01-01", max: "2099-12-31", "aria-label": t("Fecha") });
    const when = h("select", { "aria-label": t("Cuándo") }, [["week", t("Todas las semanas")], ["date", t("Una fecha")]].map(([value, text]) => h("option", { value, selected: (value === "date") === Boolean(bonus.on_date) }, text)));
    const start = h("input", { type: "time", value: bonus.start_time?.slice(0, 5) ?? "", "aria-label": t("Desde") });
    const end = h("input", { type: "time", value: bonus.end_time?.slice(0, 5) ?? "", "aria-label": t("Hasta") });
    const amount = h("input", { type: "text", inputmode: "decimal", maxlength: 14, class: "bonus-amount", value: decimalForInput(bonus.amount), "aria-label": t("Cuánto") });
    const kind = h("select", { "aria-label": t("Cómo se calcula") }, [["per_hour", t("{currency_sign} más por hora", { currency_sign: currencySign })], ["percent", t("% más por hora")], ["per_shift", t("{currency_sign} por turno", { currency_sign: currencySign })]]
      .map(([value, text]) => h("option", { value, selected: value === bonus.kind, disabled: value === "percent" && Boolean(missing) && bonus.kind !== "percent" }, text)));
    const error = h("p", { class: "field-error", hidden: true, role: "alert" });
    const said = h("p", { class: "field-hint", "aria-live": "polite" });
    const read = () => ({
      kind: kind.value, amount: parseDecimal(amount.value.trim() || "x"), week_days: when.value === "week" ? days.filter((day) => day.input.checked).map((day) => day.i) : null, on_date: when.value === "date" ? date.value : null,
      start_time: start.value ? `${start.value}:00` : null, end_time: end.value ? `${end.value}:00` : null,
    });
    const problem = (one) => (one.week_days?.length === 0 ? [t("Marcá al menos un día."), days[0].input] : one.on_date !== null && !isIsoDate(one.on_date) ? [t("Elegí la fecha."), date]
      : Boolean(one.start_time) !== Boolean(one.end_time) ? [t("Escribí desde y hasta qué hora, o dejá las dos vacías."), one.start_time ? end : start] : one.start_time && one.start_time === one.end_time ? [t("Tiene que terminar a otra hora de la que empieza."), end]
      : !(one.amount > 0) ? [t("Escribí cuánto, por ejemplo 2,50."), amount] : one.kind === "percent" && one.amount > 1000 ? [t("El porcentaje puede ser hasta 1000."), amount] : null);
    const row = {
      value: read,
      check() {
        const found = problem(read());
        error.hidden = !found;
        replace(error, found && [icon("alert", 16), h("span", null, found[0])]);
        return found?.[1] ?? null;
      },
      el: h("li", { class: "peak-row", role: "group", "aria-label": t("Bono {n}", { n: rows.length + 1 }) },
        h("div", { class: "peak-times" }, when, date, iconButton(t("Quitar el bono"), "trash", () => { rows.splice(rows.indexOf(row), 1); row.el.remove(); draw(); add.focus(); })),
        chips,
        h("div", { class: "peak-times" }, h("span", null, t("De")), start, h("span", null, t("a")), end, h("span", { class: "muted" }, t("o vacío: todo el día"))),
        h("div", { class: "peak-times" }, amount, kind),
        said, error),
    };
    const describe = () => {
      date.hidden = when.value !== "date";
      chips.hidden = when.value === "date";
      const one = read();
      const text = !problem(one) && bonusText(one, person);
      said.textContent = text ? `${sentence(text.when)}: ${text.much}.` : "";
    };
    row.el.addEventListener("input", () => { error.hidden = true; describe(); });
    describe();
    rows.push(row);
    listing.append(row.el);
    draw();
    if (focus) when.focus();
  }
  const draw = () => { empty.hidden = rows.length > 0; add.disabled = rows.length >= MAX_BONUSES; };
  const add = button(t("Agregar bono"), { iconName: "plus", onClick: () => addRow(undefined, true) });

  const field = { name: "bonuses", input: add, el: h("div", { class: "stack" }, empty, listing, h("div", null, add)), get value() { return rows.map((row) => row.value()); }, set value(next) { rows.length = 0; listing.replaceChildren(); for (const bonus of next) addRow(bonus); draw(); }, setError() {} };
  field.value = person.bonuses;
  // The bonus alone does not change who the planner chooses: this does.
  const prefer = checkField({ name: "prefer_days", label: t("Marcar también esos días como sus preferidos"), hint: t("Así el planificador trata de darle turnos esos días. El bono solo no lo cambia.") });
  const drawPrefer = () => { prefer.el.hidden = rows.every((row) => (row.value().week_days ?? []).every((day) => person.preferred_days?.includes(day))); };
  field.el.addEventListener("input", drawPrefer);
  field.el.addEventListener("click", drawPrefer);
  drawPrefer();

  const form = createForm({
    fields: [field, prefer], draftKey: `bonuses-${person.id}`, onStale: reload, foot: "dialog-foot", submitLabel: t("Guardar"),
    validate() {
      const wrong = rows.map((row) => row.check()).filter(Boolean);
      wrong[0]?.focus();
      return wrong.length > 0 ? { rows: t("Revisá los bonos marcados.") } : {};
    },
    async onSubmit(values) {
      await put(`/employee/${person.id}/bonuses`, { bonuses: values.bonuses, prefer_days: values.prefer_days && !prefer.el.hidden });
      dialog.close({ force: true });
      toast(values.bonuses.length > 0 ? t("Bonos de {name} guardados.", { name: person.name }) : t("{name} quedó sin bonos.", { name: person.name }));
      reload();
    },
  });
  const dialog = openDialog({ title: t("Bonos de {name}", { name: person.name }), isDirty: form.isDirty, isBusy: () => form.busy, body: [
    h("p", { class: "muted" }, t("Lo que gana de más algunos días. Si coinciden varios, se suman. No cambian a quién elige el planificador.")),
    missing && notice("info", missing), form.el, h("p", { class: "field-hint" }, t("Solo sirven para calcular el costo. {estimate}", { estimate: ESTIMATE }))] });
}
