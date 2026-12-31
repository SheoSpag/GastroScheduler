// The rules of the shifts, in words: those that a company chooses, those that always apply and what nobody checks.
import { clock } from "../dates.js";
import { h } from "../dom.js";
import { duration, hours } from "../format.js";
import { choiceField, selectField } from "../forms.js";
import { breakMinutes, rules } from "../hours.js";
import { number, t, tn } from "../i18n.js";
import { icon } from "../icons.js";

const inHours = (minutes) => number(minutes / 60);
const range = (from, to, step = 1) => Array.from({ length: Math.floor((to - from) / step) + 1 }, (_, i) => from + i * step);

/** What each choice means on a normal day. */
const EXAMPLES = {
  max_shift_minutes: (value) => t("Quien entra a las 10:00 sale, como tarde, a las {time}.", { time: clock(600 + value) }),
  min_shift_minutes: () => t("Vale para el planificador. A mano podés cargar un turno más corto."),
  min_rest_minutes: (value) => t("Quien sale a las 23:00 puede volver a entrar desde las {time}.", { time: clock(1380 + value) }),
  max_days_per_week: (value) => tn(7 - value, "Le queda al menos 1 día libre. Vale para el planificador.", "Le quedan al menos {n} días libres. Vale para el planificador."),
  max_week_minutes: () => t("No impide cargar el turno: te lo dice antes de publicar."),
  notice_days: (value) => (value === 0 ? t("Podés publicar cambios de último momento sin que la app diga nada.") : tn(value, "Te avisa antes de publicar si cambiás un turno de hoy.", "Te avisa antes de publicar si cambiás un turno con menos de {n} días de anticipación.")),
};

/**
 * The limits of the company as questions with their answers: {fields, layout, validate(values), read(values)}.
 * `read` returns them as the server keeps them.
 */
export function ruleFields(value) {
  const field = (name, label, options, write) => {
    const all = [...new Set([...options, value[name]])].sort((a, b) => a - b);
    const one = selectField({ name, label, class: "rule-field", options: all.map((item) => ({ value: item, label: write(item) })), value: value[name], hint: " " });
    const hint = one.el.querySelector(".field-hint");
    const explain = () => { hint.textContent = EXAMPLES[name](Number(one.value)); };
    one.input.addEventListener("change", explain);
    explain();
    return one;
  };
  const max = field("max_shift_minutes", t("¿Cuánto puede durar un turno, con la pausa incluida?"), range(240, 600, 30), (item) => t("Hasta {n} horas", { n: inHours(item) }));
  const min = field("min_shift_minutes", t("¿Cuál es el turno más corto que vale la pena?"), range(120, 480, 30), (item) => t("Desde {n} horas", { n: inHours(item) }));
  const rest = field("min_rest_minutes", t("¿Cuánto descansa alguien entre un turno y el siguiente?"), range(660, 1440, 60), (item) => t("Al menos {n} horas", { n: inHours(item) }));
  const days = field("max_days_per_week", t("¿Cuántos días por semana trabaja alguien, como mucho?"), range(1, 6), (item) => tn(item, "1 día", "{n} días"));
  const week = field("max_week_minutes", t("¿Desde cuántas horas por semana te avisamos?"), [20, 25, 30, 35, 38, 40, 42, 45, 48, 50, 55, 60].map((item) => item * 60), (item) => t("Más de {n} horas", { n: inHours(item) }));
  const notice = field("notice_days", t("¿Con cuánta anticipación se avisa un cambio de turno?"), [0, 1, 2, 3, 4, 5, 7, 10, 14, 21, 28], (item) => (item === 0 ? t("No avisarme") : tn(item, "1 día antes", "{n} días antes")));

  const paid = choiceField({ name: "breaks_paid", legend: t("¿Se pagan las pausas?"), value: value.breaks_paid ? "yes" : "no", options: [{ value: "yes", label: t("Sí, cuentan como trabajo") }, { value: "no", label: t("No, se descuentan") }] });
  const sample = h("p", { class: "field-hint", "aria-live": "polite" });
  const explainPaid = () => { const net = 480 - (paid.value === "yes" ? 0 : breakMinutes(480)); sample.textContent = t("Un turno de 10:00 a 18:00 tiene {rest} de pausa y suma {worked} al sueldo y al contrato.", { rest: duration(breakMinutes(480)), worked: duration(net) }); };
  paid.el.addEventListener("change", explainPaid);
  explainPaid();

  const group = (name, title, ...content) => h("section", { class: "rule-group" }, h("h3", null, icon(name, 18), title), content);
  const minutes = ["min_shift_minutes", "max_shift_minutes", "min_rest_minutes", "max_week_minutes"];
  return {
    fields: [max, min, rest, days, paid, week, notice],
    layout: [
      group("clock", t("Cuánto dura un turno"), max.el, min.el), group("vacation", t("Cuánto se descansa"), rest.el, days.el),
      group("money", t("Las pausas"), paid.el, sample), group("bell", t("Cuándo te avisamos"), week.el, notice.el),
    ],
    validate: (values) => (Number(values.min_shift_minutes) > Number(values.max_shift_minutes) ? { min_shift_minutes: t("No puede ser más largo que el turno más largo.") } : {}),
    read: (values) => ({ ...Object.fromEntries(minutes.map((name) => [name, Number(values[name])])), max_days_per_week: Number(values.max_days_per_week), notice_days: Number(values.notice_days), breaks_paid: values.breaks_paid === "yes" }),
  };
}

/** What the company chose, for whoever cannot change it. */
const chosen = () => {
  const { min_shift_minutes: min, max_shift_minutes: max, min_rest_minutes: rest, max_days_per_week: days, max_week_minutes: week, breaks_paid: paid, notice_days: notice } = rules();
  return [
    { title: t("Los turnos duran de {min} a {max} horas", { min: inHours(min), max: inHours(max) }), text: EXAMPLES.max_shift_minutes(max) },
    { title: t("Entre un turno y otro se descansan {n} horas", { n: inHours(rest) }), text: EXAMPLES.min_rest_minutes(rest) },
    { title: tn(days, "Se trabaja 1 día por semana, como mucho", "Se trabajan hasta {n} días por semana"), text: EXAMPLES.max_days_per_week(days) },
    { title: paid ? t("Las pausas se pagan") : t("Las pausas no se pagan"), text: t("30 minutos en turnos de más de 6 horas y 45 en los de más de 9.") },
    { title: t("Hay un aviso si alguien pasa de {hours} por semana", { hours: hours(week / 60) }), text: EXAMPLES.max_week_minutes(week) },
    notice > 0 && { title: tn(notice, "Los cambios se avisan 1 día antes", "Los cambios se avisan {n} días antes"), text: EXAMPLES.notice_days(notice) },
  ].filter(Boolean);
};

/** They are the same for everybody and nobody can turn them off. */
const ALWAYS = [
  { title: t("Un turno por día"), text: t("Nadie tiene dos turnos el mismo día.") },
  { title: t("Los días bloqueados se respetan"), text: t("Quien está de vacaciones, con licencia o con un franco pedido no recibe turnos.") },
  { title: t("Cada persona en su puesto"), text: t("Solo trabaja en los puestos que le asignaste.") },
  { title: t("Dentro del horario"), text: t("Ningún turno pasa del horario del área ni del de la sucursal.") },
  { title: t("La gente que pide cada área"), text: t("Al generar, cada área tiene su mínimo en todo momento. Si no alcanza, no se guarda nada y te mostramos en qué horas falta. Lo único que puede faltar es quien está a cargo del turno (management).") },
  { title: t("Las horas del contrato"), text: t("El planificador no pasa las horas de nadie ni agrega turnos de más. A mano podés, y te avisa al publicar.") },
  { title: t("La pausa que marca la ley"), text: t("30 minutos en turnos de más de 6 horas y 45 en los de más de 9. Con 16 o 17 años, 30 desde las 4 horas y media y 60 desde las 6.") },
  { title: t("Quienes tienen 16 o 17 años"), text: t("Trabajan solo entre las 6 y las 22, hasta 8 horas y con 12 de descanso. Sus turnos se cargan a mano.") },
];

/** What the law or an agreement may ask for and nobody should think is covered. */
const UNCHECKED = [
  { title: t("Promedio de 8 horas por día"), text: t("La ley alemana permite hasta 10 horas si el promedio de seis meses no pasa de 8. Se avisa por semana, no por promedio.") },
  { title: t("Domingos y feriados"), text: t("Los domingos libres por año y los días que compensan un feriado trabajado.") },
  { title: t("Trabajo nocturno"), text: t("Los límites, los recargos y los controles médicos de quien trabaja de noche.") },
  { title: t("Menores de 16, y la escuela"), text: t("Para menores de 16 rigen otras reglas. De quien tiene 16 o 17 no se revisan los días de escuela ni los fines de semana libres.") },
  { title: t("Embarazo, discapacidad y otros empleos"), text: t("La app no sabe si alguien tiene una protección especial o trabaja también en otro lado.") },
  { title: t("Las horas trabajadas de verdad"), text: t("Estas reglas miran los turnos planificados. Lo que cada persona marca al entrar y salir se ve en Horas, y ahí solo se señala si faltó la pausa.") },
];

const lines = (items, name) => h("ul", { class: "rule-list" }, items.map((rule) => h("li", null, icon(name, 18), h("div", null, h("strong", null, rule.title), h("p", { class: "muted" }, rule.text)))));
export const chosenList = () => lines(chosen(), "check");
export const alwaysList = () => lines(ALWAYS, "check");
export const ruleList = () => lines([...chosen(), ...ALWAYS], "check");
export const uncheckedList = () => lines(UNCHECKED, "alert");
