// Generating a week can take up to a minute. The request lives here and not in the screen, so the user can
// move around meanwhile and the answer always reaches the right branch and week.
import { post } from "../api.js";
import { clock, DAYS, minutesFrom, shortDate, weekLabel, weekLabelLong, weekday } from "../dates.js";
import { confirmDialog } from "../dialogs.js";
import { h } from "../dom.js";
import { hours, list, plural, sentence } from "../format.js";
import { icon } from "../icons.js";
import { store } from "../store.js";
import { button, iconButton, linkButton, notice, toast } from "../ui.js";

let listener = () => false;
export const onGenerationChange = (fn) => { listener = fn; };

const keyOf = (branchId, monday) => `${branchId}/${monday}`;

/** How many shifts of the week a generation replaces, and how many it leaves where they are. */
export function countsOf(model) {
  const pinned = model?.placed.filter((item) => item.shift.is_pinned).length ?? 0;
  return { count: (model?.placed.length ?? 0) - pinned, pinned };
}

/** `count`: the shifts that are not pinned, which are the ones to be replaced. */
export async function askGenerate({ branchId, monday, count, pinned = 0 }) {
  if (store.generations.get(keyOf(branchId, monday))?.state === "running") return;
  if (count === 0) return void run(branchId, monday, false);
  const accepted = await confirmDialog({
    title: "¿Generar esta semana de nuevo?",
    message: `Se ${count === 1 ? "reemplaza 1 turno" : `reemplazan ${count} turnos`} de la semana del ${weekLabelLong(monday)}.`,
    points: [
      pinned > 0 ? `${pinned === 1 ? "El turno fijo queda" : `Los ${pinned} turnos fijos quedan`} donde ${pinned === 1 ? "está" : "están"}, y el resto se arma alrededor.` : "No hay turnos fijos. Si querés conservar alguno, cancelá y fijalo desde sus acciones.",
      "Si no se encuentra una semana posible, los turnos actuales quedan como están.", "El equipo sigue viendo lo publicado hasta que publiques de nuevo.",
    ],
    confirmLabel: "Generar de nuevo", danger: true,
  });
  if (accepted) run(branchId, monday, true);
}

async function run(branchId, monday, replaceExisting) {
  const key = keyOf(branchId, monday);
  if (store.generations.get(key)?.state === "running") return;
  const { me } = store;
  const entry = { state: "running", startedAt: Date.now(), replaceExisting };
  store.generations.set(key, entry);
  listener({ branchId, monday, finished: false });

  try {
    entry.result = await post(`/branch/${branchId}/schedule/generate`, { week_start: monday, replace_existing: replaceExisting });
    entry.state = "done";
  } catch (error) {
    if (error.name !== "ApiError") throw error;
    entry.state = "failed";
    entry.error = error;
  }
  if (store.me !== me && store.me?.id !== me.id) return;
  if (!listener({ branchId, monday, finished: true })) {
    const branch = store.branches.length > 1 ? ` en ${store.branches.find((item) => item.id === branchId)?.address ?? "otra sucursal"}` : "";
    if (entry.state === "done") toast(`Quedó lista la semana del ${weekLabel(monday)}${branch}.`);
    else toast(`No se pudo generar la semana del ${weekLabel(monday)}${branch}. Abrila para ver el motivo.`, "bad");
  }
}

export const isGenerating = (branchId, monday) => store.generations.get(keyOf(branchId, monday))?.state === "running";

/** The result says that the week is a draft: once it is published, that is not true any more. */
export const forgetGeneration = (branchId, monday) => { if (!isGenerating(branchId, monday)) store.generations.delete(keyOf(branchId, monday)); };

/** What to show above the grid for this week: progress, result, gaps or an explained error. */
export function generationPanel({ branchId, monday, model, reload }) {
  const key = keyOf(branchId, monday);
  const entry = store.generations.get(key);
  if (!entry) return null;
  const dismiss = () => { store.generations.delete(key); panel.remove(); document.querySelector("main h1")?.focus(); };
  const again = (replaceExisting) => run(branchId, monday, replaceExisting);
  const build = { running, done, failed }[entry.state];
  const panel = build(entry, { dismiss, again, reload, model, branchId, monday });
  return panel;
}

function running(entry) {
  const seconds = h("span", { class: "gen-seconds", "aria-hidden": "true" });
  const text = h("p", { role: "status" });
  const panel = h("section", { class: "gen gen-running", "aria-label": "Generando la semana" },
    h("div", { class: "gen-rails", "aria-hidden": "true" }, h("i"), h("i"), h("i")),
    h("div", { class: "gen-text" }, h("h2", null, "Generando la semana ", seconds), text));
  const tick = () => {
    const elapsed = Math.floor((Date.now() - entry.startedAt) / 1000);
    seconds.textContent = `${elapsed} s`;
    const message = elapsed < 8 ? "Probando combinaciones de turnos, descansos y días bloqueados. Suele tardar unos segundos."
      : elapsed < 25 ? "Sigue trabajando. Con equipos grandes puede tardar hasta un minuto."
      : elapsed < 65 ? "Es una semana difícil y todavía está buscando. Podés seguir usando otras pantallas; te avisamos cuando termine."
      : "Está tardando más de lo normal. No hace falta que hagas nada: si no lo logra, te decimos por qué.";
    if (text.textContent !== message) text.textContent = message;
  };
  tick();
  const timer = setInterval(() => (panel.isConnected && entry.state === "running" ? tick() : clearInterval(timer)), 1000);
  return panel;
}

function done(entry, { dismiss }) {
  const { shifts, employees, status } = entry.result;
  const total = employees.reduce((sum, person) => sum + person.assigned_hours, 0);
  const short = employees.filter((person) => person.contracted_hours - person.assigned_hours >= 1).sort((a, b) => (b.contracted_hours - b.assigned_hours) - (a.contracted_hours - a.assigned_hours));
  const named = short.slice(0, 5).map((person) => `${person.name} (${hours(person.contracted_hours - person.assigned_hours)})`);
  if (short.length > 5) named.push(`${short.length - 5} más`);
  return h("section", { class: "gen gen-done", role: "status" },
    h("div", { class: "gen-text" }, h("h2", null, `Semana generada: ${plural(shifts.length, "turno nuevo", "turnos nuevos")}, ${hours(total)} en total`),
      h("p", null, short.length === 0 ? "Todos llegan a sus horas de contrato." : `Les faltan horas para llegar a su contrato a ${list(named)}.`),
      status === "feasible" && h("p", { class: "muted" }, "Cumple los límites de la empresa, aunque con más tiempo quizás se podrían repartir mejor las horas."),
      h("p", { class: "muted" }, "Es un borrador. Revisalo y publicalo para que el equipo lo vea.")),
    iconButton("Cerrar resumen", "close", dismiss));
}

function failed(entry, { dismiss, again, reload, model, branchId, monday }) {
  const { error } = entry;
  const close = button("Cerrar", { onClick: dismiss });
  if (error.details?.gaps) return gapPanel(error.details, close);

  const retry = () => button("Probar de nuevo", { kind: "primary", onClick: () => again(entry.replaceExisting) });
  const refresh = button("Actualizar la semana", { kind: "primary", onClick: () => { dismiss(); reload(); } });
  let title = "No se pudo generar la semana";
  let next = null;
  let actions = [retry()];

  // By message, not by status: a 503 may also be the database, and a 409 a change made by somebody else.
  if (error.code.startsWith("The branch already has shifts")) {
    title = "Esta semana ya tiene turnos";
    next = "Los cargó otra persona hace un momento, o ya terminó una generación anterior.";
    actions = [refresh, button("Generar igual…", { onClick: () => askGenerate({ branchId, monday, count: Math.max(1, countsOf(model).count), pinned: countsOf(model).pinned }) })];
  } else if (error.code.startsWith("A schedule is already being generated")) {
    title = "Ya hay una generación en marcha";
    actions = [refresh];
  } else if (error.code.startsWith("Someone else has just changed this")) {
    title = "Los datos cambiaron mientras se generaba";
    next = "No se cambió ningún turno.";
  } else if (error.code.startsWith("No schedule was found")) {
    title = "No hubo tiempo de encontrar una semana";
    next = "No se cambió ningún turno.";
    actions = [retry(), linkButton("Revisar equipo", "#/equipo")];
  } else if (error.code.startsWith("The server is busy")) {
    title = "El servidor está ocupado";
  } else if (error.status === 503) {
    title = "El servicio no está disponible";
    next = "No se cambió ningún turno.";
  } else if (error.status === 422) {
    next = "No se cambió ningún turno.";
    actions = [linkButton("Revisar áreas", "#/areas", "primary"), linkButton("Revisar horarios", "#/ajustes?seccion=horarios")];
  } else if (error.status === 0 || error.status >= 502) {
    title = "Se cortó la conexión mientras se generaba";
    next = "Puede que la semana haya quedado lista igual. Actualizá para verla.";
    actions = [refresh];
  }
  return h("section", { class: "gen gen-failed", role: "alert" }, notice("bad", h("div", { class: "stack" }, h("p", null, error.message), next && h("p", null, next), h("div", { class: "actions" }, actions, close)), { title }));
}

function gapPanel(details, close) {
  const gaps = [...details.gaps].sort((a, b) => a.start.localeCompare(b.start) || a.area.localeCompare(b.area, "es"));
  const nobody = [...new Set(gaps.filter((gap) => gap.employees_who_could_cover === 0).map((gap) => gap.area))];
  return h("section", { class: "gen gen-failed gap-panel", role: "alert" },
    h("div", { class: "gen-text" },
      h("h2", null, icon("alert", 22), `No se llega al mínimo: faltan ${hours(details.missing_staff_hours)} de personal`),
      h("p", null, "Con el equipo y las reglas actuales no hay forma de cubrir todo. No se cambió ningún turno; estos son los huecos de la mejor combinación encontrada."),
      gaps.some((gap) => gap.employees_who_could_cover > 0) && h("p", { class: "muted" }, "Puede haber gente con el puesto y sin bloqueo a la que ya no le queden horas o descanso."),
      h("div", { class: "gap-scroll", tabIndex: 0, role: "region", "aria-label": "Huecos sin cubrir" }, h("table", { class: "gap-table" },
        h("thead", null, h("tr", null, ["Día", "Horario", "Área", "Faltan", "Con el puesto y sin bloqueo"].map((text) => h("th", { scope: "col" }, text)))),
        h("tbody", null, gaps.map((gap) => {
          const [date] = gap.start.split("T");
          const start = minutesFrom(date, gap.start);
          const end = minutesFrom(date, gap.end);
          return h("tr", null,
            h("th", { scope: "row" }, sentence(shortDate(date))),
            h("td", { "data-label": "Horario" }, `${clock(start)} a ${clock(end)}${end > 1440 ? ` del ${DAYS[(weekday(date) + 1) % 7]}` : ""}`),
            h("td", { "data-label": "Área" }, gap.area),
            h("td", { "data-label": "Faltan", class: "text-bad" }, plural(gap.missing_staff, "persona", "personas")),
            h("td", { "data-label": "Con el puesto y sin bloqueo" }, gap.employees_who_could_cover === 0 ? "Nadie" : plural(gap.employees_who_could_cover, "persona", "personas")));
        })))),
      h("h3", null, "Qué podés hacer"),
      h("ul", { class: "points" },
        nobody.length > 0 && h("li", null, `En ${list(nobody)} hay huecos sin nadie que tenga el puesto y el día libre: sumá a alguien o asignale el puesto a otra persona del equipo.`),
        h("li", null, "Liberar algún día bloqueado, soltar algún turno fijo, o subir las horas por mes de quien pueda trabajar más."),
        h("li", null, "Bajar el mínimo de personas del área o de sus horas pico, o acortar su horario.")),
      h("div", { class: "actions" }, linkButton("Revisar equipo", "#/equipo", "primary"), linkButton("Revisar áreas", "#/areas"), close)));
}

