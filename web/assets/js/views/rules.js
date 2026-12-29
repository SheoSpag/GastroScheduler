// What the server guarantees when it generates or saves a shift. Fixed rules: they are shown, not configured.
import { h } from "../dom.js";
import { icon } from "../icons.js";

export const RULES = [
  { title: "Turnos de 4 a 8 horas", text: "El planificador nunca propone turnos más cortos ni más largos. A mano podés cargar turnos más cortos, siempre hasta 8 horas." },
  { title: "11 horas de descanso", text: "Entre el final de un turno y el comienzo del siguiente, también con el domingo anterior y el lunes siguiente." },
  { title: "Un turno por día y hasta 6 días", text: "Nadie tiene dos turnos el mismo día. El planificador deja al menos un día libre por semana." },
  { title: "Ausencias y francos pedidos", text: "Un día bloqueado no recibe turnos, sea por vacaciones, enfermedad o franco pedido." },
  { title: "Horario de cada área", text: "Los turnos quedan dentro del horario del área y de la sucursal. Los días cerrados no se planifican." },
  { title: "Puesto del área", text: "Cada persona trabaja solo en los puestos que tiene asignados." },
  { title: "Mínimo y máximo de personas", text: "Cada área tiene en todo momento la gente que pide. Si no alcanza, no se guarda nada y se muestran los huecos." },
  { title: "Horas de contrato", text: "El planificador no pasa las horas semanales de nadie, y busca que a todos les falte lo menos posible para completarlas." },
];

export const ruleList = (withText = true) => h("ul", { class: "rule-list" }, RULES.map((rule) => h("li", null, icon("check", 18), h("div", null, h("strong", null, rule.title), withText && h("p", { class: "muted" }, rule.text)))));
