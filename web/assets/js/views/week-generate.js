// Generating a week can take up to a minute. The request lives here and not in the screen, so the user can
// move around meanwhile and the answer always reaches the right branch and week.
import { post } from "../api.js";
import { clock, DAYS, minutesFrom, shortDate, weekLabel, weekLabelLong, weekday } from "../dates.js";
import { confirmDialog } from "../dialogs.js";
import { h } from "../dom.js";
import { compareText, hours, list, sentence } from "../format.js";
import { t, tn } from "../i18n.js";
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
    title: t("¿Generar esta semana de nuevo?"),
    message: (count === 1 ? t("Se reemplaza 1 turno de la semana del {week_label_long}.", { week_label_long: weekLabelLong(monday) }) : t("Se reemplazan {count} turnos de la semana del {week_label_long}.", { count, week_label_long: weekLabelLong(monday) })),
    points: [
      pinned > 0 ? (pinned === 1 ? t("El turno fijo queda donde está, y el resto se arma alrededor.") : t("Los {pinned} turnos fijos quedan donde están, y el resto se arma alrededor.", { pinned })) : t("No hay turnos fijos. Si querés conservar alguno, cancelá y fijalo desde sus acciones."),
      t("Si no se encuentra una semana posible, los turnos actuales quedan como están."), t("El equipo sigue viendo lo publicado hasta que publiques de nuevo."),
    ],
    confirmLabel: t("Generar de nuevo"), danger: true,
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
    const branch = store.branches.length > 1 ? ` ${t("en {address}", { address: store.branches.find((item) => item.id === branchId)?.address ?? t("otra sucursal") })}` : "";
    if (entry.state === "done") toast(t("Quedó lista la semana del {week}{branch}.", { week: weekLabel(monday), branch }));
    else toast(t("No se pudo generar la semana del {week}{branch}. Abrila para ver el motivo.", { week: weekLabel(monday), branch }), "bad");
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
  const panel = h("section", { class: "gen gen-running", "aria-label": t("Generando la semana") },
    h("div", { class: "gen-rails", "aria-hidden": "true" }, h("i"), h("i"), h("i")),
    h("div", { class: "gen-text" }, h("h2", null, `${t("Generando la semana")} `, seconds), text));
  const tick = () => {
    const elapsed = Math.floor((Date.now() - entry.startedAt) / 1000);
    seconds.textContent = t("{elapsed} s", { elapsed });
    const message = elapsed < 8 ? t("Probando combinaciones de turnos, descansos y días bloqueados. Suele tardar unos segundos.")
      : elapsed < 25 ? t("Sigue trabajando. Con equipos grandes puede tardar hasta un minuto.")
      : elapsed < 65 ? t("Es una semana difícil y todavía está buscando. Podés seguir usando otras pantallas; te avisamos cuando termine.")
      : t("Está tardando más de lo normal. No hace falta que hagas nada: si no lo logra, te decimos por qué.");
    if (text.textContent !== message) text.textContent = message;
  };
  tick();
  const timer = setInterval(() => (panel.isConnected && entry.state === "running" ? tick() : clearInterval(timer)), 1000);
  return panel;
}

function done(entry, { dismiss }) {
  const { shifts, employees, status } = entry.result;
  const total = employees.reduce((sum, person) => sum + person.assigned_hours, 0);
  const short = employees.filter((person) => person.contracted_hours - person.assigned_hours >= 1).length;
  return h("section", { class: "gen gen-done", role: "status" },
    h("div", { class: "gen-text" }, h("h2", null, tn(shifts.length, "Semana generada: {n} turno nuevo, {hours} en total", "Semana generada: {n} turnos nuevos, {hours} en total", { hours: hours(total) })),
      h("p", null, status === "feasible" ? t("Cubre la gente que pediste. Con más tiempo de cálculo quizás alcanzarían menos horas.") : t("Cubre la gente que pediste, y no se puede hacer con menos horas.")),
      short > 0 && h("p", { class: "muted" }, tn(short, "{n} persona queda por debajo de su contrato. Al publicar vas a ver quiénes y por cuánto.", "{n} personas quedan por debajo de su contrato. Al publicar vas a ver quiénes y por cuánto.")),
      h("p", { class: "muted" }, t("Es un borrador. Revisalo y publicalo para que el equipo lo vea."))),
    iconButton(t("Cerrar resumen"), "close", dismiss));
}

function failed(entry, { dismiss, again, reload, model, branchId, monday }) {
  const { error } = entry;
  const close = button(t("Cerrar"), { onClick: dismiss });
  if (error.details?.gaps) return gapPanel(error.details, close);

  const retry = () => button(t("Probar de nuevo"), { kind: "primary", onClick: () => again(entry.replaceExisting) });
  const refresh = button(t("Actualizar la semana"), { kind: "primary", onClick: () => { dismiss(); reload(); } });
  let title = t("No se pudo generar la semana");
  let next = null;
  let actions = [retry()];

  // By message, not by status: a 503 may also be the database, and a 409 a change made by somebody else.
  if (error.code.startsWith("The branch already has shifts")) {
    title = t("Esta semana ya tiene turnos");
    next = t("Los cargó otra persona hace un momento, o ya terminó una generación anterior.");
    actions = [refresh, button(t("Generar igual…"), { onClick: () => askGenerate({ branchId, monday, count: Math.max(1, countsOf(model).count), pinned: countsOf(model).pinned }) })];
  } else if (error.code.startsWith("A schedule is already being generated")) {
    title = t("Ya hay una generación en marcha");
    actions = [refresh];
  } else if (error.code.startsWith("Someone else has just changed this")) {
    title = t("Los datos cambiaron mientras se generaba");
    next = t("No se cambió ningún turno.");
  } else if (error.code.startsWith("No schedule was found")) {
    title = t("No hubo tiempo de encontrar una semana");
    next = t("No se cambió ningún turno.");
    actions = [retry(), linkButton(t("Revisar equipo"), "#/equipo")];
  } else if (error.code.startsWith("The server is busy")) {
    title = t("El servidor está ocupado");
  } else if (error.status === 503) {
    title = t("El servicio no está disponible");
    next = t("No se cambió ningún turno.");
  } else if (error.status === 422) {
    next = t("No se cambió ningún turno.");
    actions = [linkButton(t("Revisar áreas"), "#/areas", "primary"), linkButton(t("Revisar horarios"), "#/ajustes?seccion=horarios")];
  } else if (error.status === 0 || error.status >= 502) {
    title = t("Se cortó la conexión mientras se generaba");
    next = t("Puede que la semana haya quedado lista igual. Actualizá para verla.");
    actions = [refresh];
  }
  return h("section", { class: "gen gen-failed", role: "alert" }, notice("bad", h("div", { class: "stack" }, h("p", null, error.message), next && h("p", null, next), h("div", { class: "actions" }, actions, close)), { title }));
}

function gapPanel(details, close) {
  const gaps = [...details.gaps].sort((a, b) => a.start.localeCompare(b.start) || compareText(a.area, b.area));
  const nobody = [...new Set(gaps.filter((gap) => gap.employees_who_could_cover === 0).map((gap) => gap.area))];
  return h("section", { class: "gen gen-failed gap-panel", role: "alert" },
    h("div", { class: "gen-text" },
      h("h2", null, icon("alert", 22), t("No se llega al mínimo: faltan {hours} de personal", { hours: hours(details.missing_staff_hours) })),
      h("p", null, t("Con el equipo y las reglas actuales no hay forma de cubrir todo. No se cambió ningún turno; estos son los huecos de la mejor combinación encontrada.")),
      gaps.some((gap) => gap.employees_who_could_cover > 0) && h("p", { class: "muted" }, t("Puede haber gente con el puesto y sin bloqueo a la que ya no le queden horas o descanso.")),
      h("div", { class: "gap-scroll", tabIndex: 0, role: "region", "aria-label": t("Huecos sin cubrir") }, h("table", { class: "gap-table" },
        h("thead", null, h("tr", null, [t("Día"), t("Horario"), t("Área"), t("Faltan"), t("Con el puesto y sin bloqueo")].map((text) => h("th", { scope: "col" }, text)))),
        h("tbody", null, gaps.map((gap) => {
          const [date] = gap.start.split("T");
          const start = minutesFrom(date, gap.start);
          const end = minutesFrom(date, gap.end);
          return h("tr", null,
            h("th", { scope: "row" }, sentence(shortDate(date))),
            h("td", { "data-label": t("Horario") }, (end > 1440 ? t("{clock} a {clock2} del {day}", { clock: clock(start), clock2: clock(end), day: DAYS[(weekday(date) + 1) % 7] }) : t("{clock} a {clock2}", { clock: clock(start), clock2: clock(end) }))),
            h("td", { "data-label": t("Área") }, gap.area),
            h("td", { "data-label": t("Faltan"), class: "text-bad" }, tn(gap.missing_staff, "{n} persona", "{n} personas")),
            h("td", { "data-label": t("Con el puesto y sin bloqueo") }, gap.employees_who_could_cover === 0 ? t("Nadie") : tn(gap.employees_who_could_cover, "{n} persona", "{n} personas")));
        })))),
      h("h3", null, t("Qué podés hacer")),
      h("ul", { class: "points" },
        nobody.length > 0 && h("li", null, t("En {nobody} hay huecos sin nadie que tenga el puesto y el día libre: sumá a alguien o asignale el puesto a otra persona del equipo.", { nobody: list(nobody) })),
        h("li", null, t("Liberar algún día bloqueado, soltar algún turno fijo, o subir las horas por mes de quien pueda trabajar más.")),
        h("li", null, t("Pedir menos gente en esas horas, o acortar el horario del área."))),
      h("div", { class: "actions" }, linkButton(t("Revisar equipo"), "#/equipo", "primary"), linkButton(t("Cuánta gente hace falta"), "#/planificador/demanda"), linkButton(t("Revisar áreas"), "#/areas"), close)));
}

