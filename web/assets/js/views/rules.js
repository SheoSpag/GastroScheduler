// What the server checks when it generates or saves a shift, with the limits of this company.
import { h } from "../dom.js";
import { hours, num, plural } from "../format.js";
import { rules } from "../hours.js";
import { icon } from "../icons.js";

export function ruleTexts() {
  const { min_shift_minutes: min, max_shift_minutes: max, min_rest_minutes: rest, max_days_per_week: days, max_week_minutes: week, breaks_paid: paid } = rules();
  return [
    { title: `Turnos de ${num(min / 60)} a ${num(max / 60)} horas`, text: `El planificador nunca propone turnos más cortos ni más largos. A mano podés cargar turnos más cortos, siempre hasta ${num(max / 60)} horas.` },
    { title: `${num(rest / 60)} horas de descanso`, text: "Entre el final de un turno y el comienzo del siguiente, también con el domingo anterior y el lunes siguiente." },
    { title: `Un turno por día y hasta ${plural(days, "día", "días")}`, text: `Nadie tiene dos turnos el mismo día. El planificador no pasa de ${plural(days, "día", "días")} por semana.` },
    { title: "Pausas incluidas", text: `Un turno de más de 6 horas incluye 30 minutos de pausa, y uno de más de 9 horas, 45. Con 16 o 17 años son 30 a partir de 4 horas y media y 60 a partir de 6. En esta empresa las pausas ${paid ? "se pagan" : "no se pagan: se descuentan del costo y del contrato"}.` },
    { title: "Personas de 16 o 17 años", text: "Trabajan solo entre las 6 y las 22, hasta 8 horas y con 12 de descanso. El planificador no les asigna turnos: se cargan a mano." },
    { title: "Ausencias y francos pedidos", text: "Un día bloqueado no recibe turnos, sea por vacaciones, enfermedad o franco pedido." },
    { title: "Horario de cada área", text: "Los turnos quedan dentro del horario del área y de la sucursal. Los días cerrados no se planifican." },
    { title: "Puesto del área", text: "Cada persona trabaja solo en los puestos que tiene asignados." },
    { title: "Mínimo, máximo y horas pico", text: "Cada área tiene en todo momento la gente que pide. Si no alcanza, no se guarda nada y se muestran los huecos. Solo management puede quedar sin cubrir." },
    { title: "Horas de contrato", text: `El planificador usa solo las horas que hacen falta: no agrega turnos para completar un contrato ni pasa las horas semanales de nadie, y si no alcanzan para todos reciben más quienes tienen contratos más grandes. A mano se puede, y al publicar te avisa si alguien pasa su contrato o las ${hours(week / 60)} por semana.` },
  ];
}

/** What the law or an agreement may ask for and nobody should think is covered. */
const UNCHECKED = [
  { title: "Promedio de 8 horas por día", text: "La ley alemana permite hasta 10 horas si el promedio de seis meses no pasa de 8. Se avisa por semana, no por promedio." },
  { title: "Domingos y feriados", text: "Los domingos libres por año y los días que compensan un feriado trabajado." },
  { title: "Trabajo nocturno", text: "Los límites, los recargos y los controles médicos de quien trabaja de noche." },
  { title: "Menores de 16, y la escuela", text: "Para menores de 16 rigen otras reglas. De quien tiene 16 o 17 no se revisan los días de escuela ni los fines de semana libres." },
  { title: "Embarazo, discapacidad y otros empleos", text: "La app no sabe si alguien tiene una protección especial o trabaja también en otro lado." },
  { title: "Horas trabajadas de verdad", text: "Es un plan, no un registro: el comienzo, el final y la duración reales de cada día se anotan aparte." },
];
export const uncheckedList = () => h("ul", { class: "rule-list" }, UNCHECKED.map((rule) => h("li", null, icon("alert", 18), h("div", null, h("strong", null, rule.title), h("p", { class: "muted" }, rule.text)))));

export const ruleList = () => h("ul", { class: "rule-list" }, ruleTexts().map((rule) => h("li", null, icon("check", 18), h("div", null, h("strong", null, rule.title), h("p", { class: "muted" }, rule.text)))));
