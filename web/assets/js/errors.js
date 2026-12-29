// Every message the API can send, in Spanish. Exact strings first, then patterns, then a fallback by status.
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
  "Shift not found": "Ese turno ya no existe.",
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
  "There is already a block for that employee on that date": "Ese día ya estaba bloqueado.",

  // Shifts
  "The employee already has a shift for that day": "Ya tiene un turno ese día. Editá ese turno en lugar de crear otro.",
  "The employee does not have the role assigned": "No tiene asignado ese puesto. Asignáselo en Equipo.",
  "The employee has that day blocked": "Tiene ese día bloqueado. Sacá el bloqueo o elegí otra persona.",
  "Shift end time must be after start time": "La salida tiene que ser después de la entrada.",
  "The shift date must match its start date": "La fecha del turno tiene que ser la del día en que empieza.",
  "The shift is outside the working hours of the area": "El turno queda fuera del horario del área ese día.",
  "The end of the range must not be before its start": "La fecha final no puede ser anterior a la inicial.",
  "A value is out of range": "Hay un valor fuera de lo permitido.",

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
  [/^The employee must rest (\d+) hours between shifts$/, (m) => `Tiene que descansar ${m[1]} horas entre un turno y otro.`],
  [/^A shift cannot be longer than (\d+) hours$/, (m) => `Un turno no puede durar más de ${m[1]} horas.`],
  [/^Area '([\s\S]*)' has a minimum staff greater than its maximum$/, (m) => `En ${m[1]} el mínimo de personas supera al máximo. Corregilo en Áreas y puestos.`],
  [/^Area '([\s\S]*)' never opens: its hours and the branch's hours do not overlap$/, (m) => `${m[1]} no abre nunca: su horario no coincide con el de la sucursal. Revisá los dos.`],
  [/^Area '([\s\S]*)' never opens: the branch is closed every day$/, (m) => `${m[1]} no abre nunca: la sucursal figura cerrada todos los días. Cargá el horario en Sucursal.`],
  [/^Area '([\s\S]*)' opens on Sunday until too late on Monday/, (m) => `${m[1]} sigue abierta desde el domingo hasta muy entrado el lunes, y los turnos tienen que empezar antes de la medianoche del domingo. Hacé que cierre antes de las 8 del lunes.`],
  [/^The range cannot be longer than (\d+) days$/, (m) => `Se pueden pedir hasta ${m[1]} días por vez.`],
  [/^(?:Internal|Interal) (?:server )?error/, () => "El servidor tuvo un problema y no completó la acción. Probá de nuevo en un momento."],
];

const FIELD_NAMES = {
  name: "Nombre", company_name: "Nombre de la empresa", address: "Dirección", email: "Correo", password: "Contraseña", new_password: "Contraseña nueva",
  current_password: "Contraseña actual", hourly_wage: "Valor hora", monthly_hours: "Horas por mes", minimum_staff: "Mínimo", maximum_staff: "Máximo",
  opening: "Apertura", closing: "Cierre", opening_time: "Apertura", closing_time: "Cierre", start_date_time: "Entrada", end_date_time: "Salida", date: "Fecha",
  locked_date: "Fecha", lock_reason: "Motivo", note: "Nota", role_id: "Puesto", employee_id: "Persona", branch_id: "Sucursal", area_id: "Área", week_start: "Semana", token: "Enlace",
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
  return /^\d{4}-\d{2}-\d{2}/.test(text) ? `el ${text.slice(8, 10)}/${text.slice(5, 7)}/${text.slice(0, 4)}` : text.replace(".", ",");
}

export function translateMessage(message) {
  if (Object.hasOwn(EXACT, message)) return EXACT[message];
  for (const [pattern, build] of PATTERNS) {
    const match = message.match(pattern);
    if (match) return build(match);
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
      loose.push(field && FIELD_NAMES[field] ? `${FIELD_NAMES[field]}: ${text.charAt(0).toLowerCase()}${text.slice(1)}` : text);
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

  result.message = translateMessage(result.code) ?? BY_STATUS[status] ?? (status >= 500 ? "El servidor tuvo un problema y no completó la acción. Probá de nuevo en un momento." : `El servidor rechazó la acción (código ${status}).`);
  if (status === 429 && !result.message.includes("Probá")) result.message += ` Probá de nuevo ${minutesOfRetry(retryAfter)}.`;
  return result;
}
