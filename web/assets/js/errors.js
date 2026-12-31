// Every message the API can send, for people to read. Exact strings first, then patterns, then a fallback by status.
import { day, inside } from "./i18n.js";
import { decimalForInput } from "./format.js";
import { clock } from "./dates.js";
import { rules } from "./hours.js";
import { minutesOfRetry } from "./retry.js";

export const EXACT = {
  // Session and accounts
  "Not authenticated": "Tu sesión terminó. Volvé a entrar.",
  "You do not have permission to do this": "Tu cuenta no tiene permiso para hacer esto. Pedíselo al dueño de la empresa.",
  "You must change your password first": "Antes de seguir tenés que cambiar la contraseña.",
  "Request blocked by the CSRF protection": "El servidor rechazó el pedido por seguridad. Recargá la página y probá de nuevo.",
  "Sign-up is disabled": "El registro de cuentas nuevas está cerrado.",
  "Email already registered": "Ese correo ya tiene una cuenta.",
  "Incorrect email or password": "El correo o la contraseña no son correctos.",
  "Incorrect password": "La contraseña no es correcta.",
  "Email not verified": "Todavía no verificaste tu correo.",
  "This account is disabled": "Esta cuenta está deshabilitada. Hablá con el dueño de la empresa.",
  "Too many attempts. Try again later": "Demasiados intentos.",
  "The current password is not correct": "La contraseña actual no es correcta.",
  "The new password must be different": "La contraseña nueva tiene que ser distinta de la actual.",
  "Invalid or expired token": "El enlace no sirve o ya venció.",
  "The company already has an owner": "La empresa ya tiene un dueño.",
  "There is no owner with that email": "No hay ningún dueño con ese correo.",
  "The passwords are not the same": "Las contraseñas no coinciden.",
  "Invalid token": "El enlace no sirve o ya venció.",
  "The password is too easy to guess": "Es demasiado fácil de adivinar. Probá con una frase corta.",
  "That is already the email of the account": "Ese ya es el correo de la cuenta.",
  "There is no mail provider to verify the new address": "El servidor no tiene correo configurado, así que no puede verificar la dirección nueva.",
  "This company is suspended. Contact support": "La cuenta de la empresa está suspendida. Escribinos para reactivarla.",
  "The subscription has ended: nothing can be changed until it is renewed": "La suscripción terminó: podés ver y descargar todo, pero no cambiar nada hasta renovarla.",
  "It must be a time zone such as Europe/Berlin": "Elegí una zona horaria de la lista.",

  "The assistant is not available right now": "El asistente no está disponible en este momento. Tu mensaje quedó escrito: probá de nuevo o seguí con las preguntas.",
  "The assistant could not answer that message": "El asistente no pudo contestar ese mensaje. Probá decirlo de otra manera o seguí con las preguntas.",
  "The assistant has reached its limit": "Por ahora no se puede seguir charlando con el asistente.",
  "There are answers missing": "Falta contestar algo. Abrí la guía de nuevo para ver qué es.",
  "Someone else has just changed this. Reload and try again": "Otra persona acaba de cambiar esto. Actualizá la página y probá de nuevo.",
  "The service is not available right now. Try again in a minute": "El servicio no está disponible en este momento. Probá de nuevo en un minuto.",

  // Missing things
  "Area not found": "Esa área ya no existe.",
  "Branch not found": "Esa sucursal ya no existe.",
  "Branch manager not found": "Ese encargado ya no existe.",
  "Manager not found": "Ese encargado ya no existe.",
  "Company not found": "Esa empresa ya no existe.",
  "Day settings not found": "No encontramos el horario de ese día.",
  "Employee not found": "Esa persona ya no está en el equipo.",
  "Employee not fond": "Esa persona ya no está en el equipo.",
  "Lock not found": "Ese bloqueo ya no existe.",
  "Role not found": "Ese puesto ya no existe.",
  "Management needs an area of its own": "En un área, o todos los puestos son de management o ninguno. Actualizá la página y probá de nuevo.",
  "The preferred role must be one that they have": "El puesto preferido tiene que ser uno de los suyos.",
  "Shift not found": "Ese turno ya no existe.",
  "Request not found": "Ese pedido ya no existe.",
  "Version not found": "Esa versión ya no existe.",
  "Announcement not found": "Ese aviso ya no existe.",
  "Not Found": "No encontramos lo que pediste.",
  "Method Not Allowed": "El servidor no acepta esta acción.",

  // Areas, roles and team
  "Minimum staff cannot be greater than maximum staff": "El mínimo de personas no puede superar al máximo.",
  "Branch change rejected: cross-company assignment is not allowed.": "Esa sucursal es de otra empresa.",
  "Employee already has that role": "Ya tiene ese puesto.",
  "The role must belong to the same branch as the employee": "El puesto tiene que ser de la misma sucursal que la persona.",
  "The employee does not have that role": "Ya no tenía ese puesto.",
  "The employee still has upcoming shifts with that role": "Todavía tiene turnos desde hoy en adelante con ese puesto. Cambialos o borralos en la semana y después sacale el puesto.",
  "The employee still has upcoming shifts in the current branch": "Todavía tiene turnos desde hoy en adelante en esta sucursal. Borralos en la semana antes de cambiarle la sucursal.",
  "That amount is not for the way they are paid": "Ese monto no corresponde a su forma de pago. Actualizá la página y probá de nuevo.",
  "There is already a block for that employee on that date": "Ese día ya estaba bloqueado.",
  "The employee is not active": "Esa persona no está activa. Reactivala en su ficha.",
  "The employee still has published shifts. Remove them and publish the week first": "Todavía tiene turnos publicados de hoy en adelante. Sacalos de la semana, publicá el cambio y probá de nuevo.",
  "The employee still has upcoming shifts": "Todavía tiene turnos desde hoy en adelante. Pasáselos a otra persona o borralos antes de desactivarla.",
  "A peak must end at another time than it starts": "Una franja tiene que terminar a otra hora de la que empieza.",
  "Each day and each area can be sent only once": "Hay un día o un área repetidos. Actualizá la página y probá de nuevo.",
  "Peaks start and end at the hour or half past": "Las franjas empiezan y terminan en punto o y media.",

  // Requests of the team
  "The request was already answered": "Ese pedido ya tiene respuesta. Actualizá la pantalla.",
  "There is already a request for some of those days": "Ya hay un pedido para alguno de esos días.",
  "There are too many requests without an answer": "Hay demasiados pedidos sin responder. Esperá la respuesta de alguno.",
  "The request must be for days that have not passed": "Los días del pedido no pueden haber pasado.",

  // Shifts
  "The employee already has a shift for that day": "Ya tiene un turno ese día. Editá ese turno en lugar de crear otro.",
  "The employee does not have the role assigned": "No tiene asignado ese puesto. Asignáselo en Equipo.",
  "The employee has that day blocked": "Tiene ese día bloqueado. Sacá el bloqueo o elegí otra persona.",
  "Shift end time must be after start time": "La salida tiene que ser después de la entrada.",
  "The shift date must match its start date": "La fecha del turno tiene que ser la del día en que empieza.",
  "The shift is outside the working hours of the area": "El turno queda fuera del horario del área ese día.",
  // The time clock
  "Your location is needed to know that you are at the branch": "Hace falta tu ubicación para saber que estás en la sucursal.",
  "Your telephone does not know well enough where it is": "El teléfono no sabe con precisión dónde está. Salí a un lugar abierto o acercate a una ventana, y probá de nuevo.",
  "You are not on the network of the branch": "No estás en la red de la sucursal. Conectate al wifi del trabajo y probá de nuevo.",
  "You have already started working": "Ya habías marcado la entrada.",
  "You have not started working": "Todavía no marcaste la entrada.",
  "You are already on a break": "Ya estás en pausa.",
  "You are not on a break": "La pausa ya había terminado.",
  "The time clock is not in use in this branch": "Esta sucursal no usa el fichaje.",
  "Say first where the branch is, or which its network is": "Antes de activarlo, guardá dónde está la sucursal o cuál es su red.",
  "A place needs its latitude and its longitude": "Falta la latitud o la longitud del lugar.",
  "Only the network you are using now can be added": "Solo se puede agregar la red en la que estás ahora.",
  "It must end after it starts, and not more than 24 hours later": "La salida tiene que ser después de la entrada, y no más de 24 horas después.",
  "What has not happened yet cannot be saved": "No se puede guardar algo que todavía no pasó.",
  "Breaks must be inside the time worked, one after another": "Las pausas tienen que quedar entre la entrada y la salida, una después de la otra.",
  "That person already has hours saved at that time": "Esa persona ya tiene horas cargadas en ese horario.",
  "The employee is of another branch": "Esa persona es de otra sucursal.",
  "Say first when that person left": "Primero escribí a qué hora se fue.",
  "Time entry not found": "Ese fichaje ya no existe.",
  "Notices for telephones are not in use": "Este servidor no tiene activados los avisos en el teléfono.",
  "Notices cannot be sent to that browser": "A este navegador no se le pueden mandar avisos.",

  // Looking for somebody to cover a shift
  "This shift no longer needs to be covered": "Ese turno ya no hace falta cubrirlo.",
  "Publish the week first: nobody knows about this shift yet": "Primero publicá la semana: todavía nadie sabe de este turno.",
  "That shift has already ended": "Ese turno ya terminó.",
  "It is the person who is missing": "Es la persona que falta.",
  "They are under 18": "Tiene menos de 18: si querés, dale el turno a mano.",

  "The end of the range must not be before its start": "La fecha final no puede ser anterior a la inicial.",
  "A value is out of range": "Hay un valor fuera de lo permitido.",

  "Someone else has just changed this shift. Reload and try again": "Otra persona acaba de cambiar este turno. Lo actualizamos: miralo y probá de nuevo.",
  "Both shifts are of the same person": "Los dos turnos son de la misma persona.",
  "Someone under 18 can only work between 6:00 and 22:00": "Una persona menor de 18 solo puede trabajar entre las 6 y las 22.",
  "The shortest shift cannot be longer than the longest one": "El turno más corto no puede durar más que el más largo.",

  // Publishing
  "The employee works more than their contract": "Pasa las horas de su contrato",
  "The employee exceeds the weekly limit of hours": "Pasa el límite de horas por semana",
  "The employee works too many days in the week": "Trabaja demasiados días en la semana",
  "The clocks change during the shift: it is one hour longer or shorter": "Cambia la hora durante el turno: dura una hora más o una menos",
  "The clocks change before the shift: the rest is one hour shorter than it seems": "Cambia la hora antes del turno: el descanso es una hora más corto de lo que parece",
  "There is less staff than the minimum": "Hay menos gente que el mínimo",
  "There is less management than you asked for": "Hay menos management que el que pediste",
  "Somebody of management covers another role": "Es de management y cubre otro puesto",
  "Some shifts change with less notice than you set": "Hay turnos que cambian con menos aviso que el que definiste",
  "The week changed after you reviewed it. Review it again": "La semana cambió después de que la revisaste. Mirala de nuevo antes de publicar.",
  "There is nothing new to publish": "No hay nada nuevo para publicar.",
  "Some shifts break a rule. Fix them or confirm that you want to publish them": "Hay turnos que no cumplen una regla. Corregilos o confirmá que los querés publicar igual.",
  "The week has never been published": "Esa semana todavía no se publicó nunca.",
  "The schedule of this branch is being generated or published. Try again in a moment": "Se está generando o publicando una semana de esta sucursal. Probá de nuevo en un momento.",

  // Generator
  "The branch already has shifts for that week. Send replace_existing=true to replace them": "Esa semana ya tiene turnos cargados.",
  "The branch has no areas to schedule": "La sucursal todavía no tiene áreas. Creá al menos una con su mínimo de personas.",
  "week_start must be a Monday": "La semana tiene que empezar un lunes.",
  "A schedule is already being generated for this branch": "Ya se está armando una semana para esta sucursal. Esperá a que termine y actualizá.",
  "The server is busy generating other schedules. Try again in a minute": "El servidor está armando las semanas de otras sucursales. Probá de nuevo en un minuto.",
  "No schedule was found within the time limit, but it was not proven impossible either. Try again with more staff or fewer restrictions": "Se terminó el tiempo sin encontrar una combinación, aunque tampoco se pudo descartar que exista. Sumá gente, liberá algún día bloqueado o bajá un mínimo, y probá otra vez.",
  "The minimum staff cannot be covered with the current employees and rules. The gaps show the best coverage found.": "Con el equipo y las reglas actuales no se llega al mínimo de personas. Estos huecos quedan aun con la mejor combinación.",
};

export const PATTERNS = [
  [/^You are too far from the branch$/, (m, details) => `Estás a unos ${details?.metres ?? 0} metros de la sucursal. Acercate y probá de nuevo.`],
  [/^The employee must rest ([\d.]+) hours between shifts$/, (m) => `Tiene que descansar ${limit(m[1])} horas entre un turno y otro.`],
  [/^A shift cannot be longer than ([\d.]+) hours$/, (m) => `Un turno no puede durar más de ${limit(m[1])} horas.`],
  [/^Area '([\s\S]*)' has a minimum staff greater than its maximum$/, (m) => `En ${m[1]} el mínimo de personas supera al máximo. Corregilo en Áreas y puestos.`],
  [/^Area '([\s\S]*)' never opens: its hours and the branch's hours do not overlap$/, (m) => `${m[1]} no abre nunca: su horario no coincide con el de la sucursal. Revisá los dos.`],
  [/^Area '([\s\S]*)' never opens: the branch is closed every day$/, (m) => `${m[1]} no abre nunca: la sucursal figura cerrada todos los días. Cargá el horario en Sucursal.`],
  [/^Area '([\s\S]*)' opens on Sunday until too late on Monday/, (m) => `${m[1]} sigue abierta desde el domingo hasta muy entrado el lunes, y los turnos tienen que empezar antes de la medianoche del domingo. Hacé que el lunes cierre antes de las ${clock(rules().max_shift_minutes)}.`],
  [/^There cannot be more than (\d+)/, (m) => `Se llegó al máximo de ${m[1]}. Si necesitás más, escribinos.`],
  [/^The range cannot be longer than (\d+) days$/, (m) => `Se pueden pedir hasta ${m[1]} días por vez.`],
  [/^(?:Internal|Interal) (?:server )?error/, () => "El servidor tuvo un problema y no completó la acción. Probá de nuevo en un momento."],
];

const FIELD_NAMES = {
  name: "Nombre", company_name: "Nombre de la empresa", address: "Dirección", email: "Correo", password: "Contraseña", new_password: "Contraseña nueva",
  current_password: "Contraseña actual", hourly_wage: "Valor hora", monthly_salary: "Sueldo", pay_type: "Cómo cobra", amount: "Cuánto", preferred_role_id: "Puesto preferido", preferred_days: "Días que prefiere", preferred_band: "Franja que prefiere", management_mode: "Management", role_ids: "Puestos", own_area: "Área nueva", monthly_hours: "Horas por mes", minimum_staff: "Mínimo", maximum_staff: "Máximo",
  opening: "Apertura", closing: "Cierre", opening_time: "Apertura", closing_time: "Cierre", start_date_time: "Entrada", end_date_time: "Salida", date: "Fecha",
  locked_date: "Fecha", lock_reason: "Motivo", note: "Nota", role_id: "Puesto", employee_id: "Persona", branch_id: "Sucursal", area_id: "Área", week_start: "Semana", token: "Enlace", title: "Título", body: "Mensaje", first_date: "Desde", last_date: "Hasta", answer: "Respuesta", new_email: "Correo nuevo", time_zone: "Zona horaria", currency: "Moneda",
};

/** FastAPI validation errors by type. `ctx` carries the limits. */
const VALIDATION = {
  missing: () => "Falta completar este dato.",
  string_type: () => "Falta completar este dato.",
  string_too_short: (c) => (c.min_length > 1 ? `Escribí al menos ${c.min_length} caracteres.` : "No puede quedar vacío."),
  string_too_long: (c) => `Puede tener hasta ${c.max_length} caracteres.`,
  string_pattern_mismatch: () => "El formato no es válido.",
  greater_than_equal: (c) => `Tiene que ser ${limit(c.ge)} o más.`,
  greater_than: (c) => `Tiene que ser mayor que ${limit(c.gt)}.`,
  less_than_equal: (c) => `Puede ser hasta ${limit(c.le)}.`,
  less_than: (c) => `Tiene que ser menor que ${limit(c.lt)}.`,
  int_type: () => "Escribí un número entero.",
  int_parsing: () => "Escribí un número entero.",
  int_from_float: () => "Escribí un número entero, sin decimales.",
  int_parsing_size: () => "El número es demasiado grande.",
  float_type: () => "Escribí un número.",
  float_parsing: () => "Escribí un número.",
  finite_number: () => "Escribí un número.",
  bool_type: () => "Elegí una opción.",
  bool_parsing: () => "Elegí una opción.",
  time_type: () => "Escribí una hora, por ejemplo 18:30.",
  time_parsing: () => "Escribí una hora, por ejemplo 18:30.",
  date_type: () => "Elegí una fecha.",
  date_parsing: () => "Elegí una fecha.",
  date_from_datetime_parsing: () => "Elegí una fecha.",
  date_from_datetime_inexact: () => "Elegí una fecha sin hora.",
  datetime_type: () => "Elegí fecha y hora.",
  datetime_parsing: () => "Elegí fecha y hora.",
  datetime_from_date_parsing: () => "Elegí fecha y hora.",
  timezone_naive: () => "La hora tiene que ser local, sin zona horaria.",
  enum: () => "Elegí una de las opciones.",
  literal_error: () => "Elegí una de las opciones.",
  extra_forbidden: () => "El servidor no acepta este dato.",
  control_characters: () => "Tiene caracteres que no se pueden usar, como saltos de línea.",
  local_minutes: () => "Escribí una hora en horas y minutos, por ejemplo 18:30.",
  emoji: () => "Elegí un solo emoji.",
  push_service: () => "A este navegador no se le pueden mandar avisos.",
  push_key: () => "A este navegador no se le pueden mandar avisos.",
  bonus_when: () => "Elegí días de la semana o una fecha para el bono.",
  bonus_times: () => "El horario del bono tiene que terminar a otra hora de la que empieza.",
  bonus_percent: () => "El porcentaje puede ser hasta 1000.",
  multiple_of: () => "Tiene que ir de media en media hora.",
  time_zone: () => "Elegí una zona horaria de la lista.",
  password_obvious: () => "Es demasiado fácil de adivinar. Probá con una frase corta.",
  password_too_long: () => "Es demasiado larga: puede ocupar hasta 72 bytes (las letras con acento cuentan doble).",
  json_invalid: () => "El servidor no entendió los datos enviados.",
};

const VALUE_ERRORS = [
  [/email/i, "Escribí un correo válido, por ejemplo nombre@restaurante.com."],
  [/72/, "La contraseña es demasiado larga: puede ocupar hasta 72 bytes (las letras con acento cuentan doble)."],
  [/(at least )?12/, "Usá al menos 12 caracteres."],
  [/blank|empty/i, "No puede quedar vacío."],
  [/null|none/i, "Falta completar este dato."],
  [/finite|nan|inf/i, "Escribí un número."],
];

function limit(value) {
  const text = String(value);
  return /^\d{4}-\d{2}-\d{2}/.test(text) ? day(text.slice(0, 10), { day: "numeric", month: "long", year: "numeric" }) : decimalForInput(Number(text));
}

export function translateMessage(message, details = null) {
  if (Object.hasOwn(EXACT, message)) return EXACT[message];
  for (const [pattern, build] of PATTERNS) {
    const match = message.match(pattern);
    if (match) return build(match, details);
  }
  return null;
}

export function translateValidation(item) {
  const message = String(item.msg ?? "").replace(/^(Value|Assertion) error, /, "");
  const known = translateMessage(message);
  if (known) return known;
  if (Object.hasOwn(VALIDATION, item.type)) return VALIDATION[item.type](item.ctx ?? {});
  for (const [pattern, text] of VALUE_ERRORS) if (pattern.test(message)) return text;
  return "Este dato no es válido.";
}

const BY_STATUS = {
  0: "No hay conexión con el servidor. Revisá internet y probá de nuevo.",
  400: "El servidor no aceptó los datos. Revisalos y probá de nuevo.",
  403: "Tu cuenta no tiene permiso para hacer esto.",
  404: "No encontramos lo que pediste. Puede que alguien lo haya borrado.",
  409: "No se puede hacer porque choca con algo que ya está cargado. Actualizá la página y revisalo.",
  413: "Los datos enviados son demasiado grandes.",
  422: "Hay datos que no son válidos. Revisalos y probá de nuevo.",
  429: "Hubo demasiados pedidos seguidos.",
  502: "El servidor no responde. Probá de nuevo en un momento.",
  503: "El servidor no está disponible. Probá de nuevo en un momento.",
  504: "El servidor tardó demasiado en responder. Probá de nuevo en un momento.",
};

/** -> { message, fields: {name: text}, details: object|null, code: original English text } */
export function describe(status, body, retryAfter) {
  const result = { message: "", fields: {}, details: null, code: "" };

  if (Array.isArray(body?.detail)) {
    const loose = [];
    for (const item of body.detail) {
      const field = [...(item.loc ?? [])].reverse().find((part) => typeof part === "string" && part !== "body");
      const text = translateValidation(item);
      if (field) result.fields[field] ??= text;
      loose.push(field && FIELD_NAMES[field] ? `${FIELD_NAMES[field]}: ${inside(text)}` : text);
    }
    result.message = [...new Set(loose)].join(" ") || BY_STATUS[422];
    return result;
  }

  const raw = body?.error ?? body?.detail;
  if (raw && typeof raw === "object") {
    result.details = raw;
    result.code = String(raw.message ?? "");
  } else if (typeof raw === "string") {
    result.code = raw;
  }

  result.message = translateMessage(result.code, result.details) ?? BY_STATUS[status] ?? (status >= 500 ? "El servidor tuvo un problema y no completó la acción. Probá de nuevo en un momento." : `El servidor rechazó la acción (código ${status}).`);
  if (status === 429 && !result.code.startsWith("The server is busy")) result.message += ` Probá de nuevo ${minutesOfRetry(retryAfter)}.`;
  return result;
}
