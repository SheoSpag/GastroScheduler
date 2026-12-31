// Every message the API can send, for people to read. Exact strings first, then patterns, then a fallback by status.
import { day, inside, t } from "./i18n.js";
import { decimalForInput } from "./format.js";
import { clock } from "./dates.js";
import { rules } from "./hours.js";
import { minutesOfRetry } from "./retry.js";

export const EXACT = {
  // Session and accounts
  "Not authenticated": t("Tu sesión terminó. Volvé a entrar."),
  "You do not have permission to do this": t("Tu cuenta no tiene permiso para hacer esto. Pedíselo al dueño de la empresa."),
  "You must change your password first": t("Antes de seguir tenés que cambiar la contraseña."),
  "Request blocked by the CSRF protection": t("El servidor rechazó el pedido por seguridad. Recargá la página y probá de nuevo."),
  "Sign-up is disabled": t("El registro de cuentas nuevas está cerrado."),
  "Email already registered": t("Ese correo ya tiene una cuenta."),
  "Incorrect email or password": t("El correo o la contraseña no son correctos."),
  "Incorrect password": t("La contraseña no es correcta."),
  "Email not verified": t("Todavía no verificaste tu correo."),
  "This account is disabled": t("Esta cuenta está deshabilitada. Hablá con el dueño de la empresa."),
  "Too many attempts. Try again later": t("Demasiados intentos."),
  "The current password is not correct": t("La contraseña actual no es correcta."),
  "The new password must be different": t("La contraseña nueva tiene que ser distinta de la actual."),
  "Invalid or expired token": t("El enlace no sirve o ya venció."),
  "The company already has an owner": t("La empresa ya tiene un dueño."),
  "There is no owner with that email": t("No hay ningún dueño con ese correo."),
  "The passwords are not the same": t("Las contraseñas no coinciden."),
  "Invalid token": t("El enlace no sirve o ya venció."),
  "The password is too easy to guess": t("Es demasiado fácil de adivinar. Probá con una frase corta."),
  "That is already the email of the account": t("Ese ya es el correo de la cuenta."),
  "There is no mail provider to verify the new address": t("El servidor no tiene correo configurado, así que no puede verificar la dirección nueva."),
  "This company is suspended. Contact support": t("La cuenta de la empresa está suspendida. Escribinos para reactivarla."),
  "The subscription has ended: nothing can be changed until it is renewed": t("La suscripción terminó: podés ver y descargar todo, pero no cambiar nada hasta renovarla."),
  "It must be a time zone such as Europe/Berlin": t("Elegí una zona horaria de la lista."),

  "The assistant is not available right now": t("El asistente no está disponible en este momento. Tu mensaje quedó escrito: probá de nuevo o seguí con las preguntas."),
  "The assistant could not answer that message": t("El asistente no pudo contestar ese mensaje. Probá decirlo de otra manera o seguí con las preguntas."),
  "The assistant has reached its limit": t("Por ahora no se puede seguir charlando con el asistente."),
  "There are answers missing": t("Falta contestar algo. Abrí la guía de nuevo para ver qué es."),
  "Someone else has just changed this. Reload and try again": t("Otra persona acaba de cambiar esto. Actualizá la página y probá de nuevo."),
  "The service is not available right now. Try again in a minute": t("El servicio no está disponible en este momento. Probá de nuevo en un minuto."),

  // Missing things
  "Area not found": t("Esa área ya no existe."),
  "Branch not found": t("Esa sucursal ya no existe."),
  "Branch manager not found": t("Ese encargado ya no existe."),
  "Manager not found": t("Ese encargado ya no existe."),
  "Company not found": t("Esa empresa ya no existe."),
  "Day settings not found": t("No encontramos el horario de ese día."),
  "Employee not found": t("Esa persona ya no está en el equipo."),
  "Employee not fond": t("Esa persona ya no está en el equipo."),
  "Lock not found": t("Ese bloqueo ya no existe."),
  "Role not found": t("Ese puesto ya no existe."),
  "Management needs an area of its own": t("En un área, o todos los puestos son de management o ninguno. Actualizá la página y probá de nuevo."),
  "The preferred role must be one that they have": t("El puesto preferido tiene que ser uno de los suyos."),
  "Shift not found": t("Ese turno ya no existe."),
  "Request not found": t("Ese pedido ya no existe."),
  "Version not found": t("Esa versión ya no existe."),
  "Announcement not found": t("Ese aviso ya no existe."),
  "Not Found": t("No encontramos lo que pediste."),
  "Method Not Allowed": t("El servidor no acepta esta acción."),

  // Areas, roles and team
  "Minimum staff cannot be greater than maximum staff": t("El mínimo de personas no puede superar al máximo."),
  "Branch change rejected: cross-company assignment is not allowed.": t("Esa sucursal es de otra empresa."),
  "Employee already has that role": t("Ya tiene ese puesto."),
  "The role must belong to the same branch as the employee": t("El puesto tiene que ser de la misma sucursal que la persona."),
  "The employee does not have that role": t("Ya no tenía ese puesto."),
  "The employee still has upcoming shifts with that role": t("Todavía tiene turnos desde hoy en adelante con ese puesto. Cambialos o borralos en la semana y después sacale el puesto."),
  "The employee still has upcoming shifts in the current branch": t("Todavía tiene turnos desde hoy en adelante en esta sucursal. Borralos en la semana antes de cambiarle la sucursal."),
  "That amount is not for the way they are paid": t("Ese monto no corresponde a su forma de pago. Actualizá la página y probá de nuevo."),
  "There is already a block for that employee on that date": t("Ese día ya estaba bloqueado."),
  "The employee is not active": t("Esa persona no está activa. Reactivala en su ficha."),
  "The employee still has published shifts. Remove them and publish the week first": t("Todavía tiene turnos publicados de hoy en adelante. Sacalos de la semana, publicá el cambio y probá de nuevo."),
  "The employee still has upcoming shifts": t("Todavía tiene turnos desde hoy en adelante. Pasáselos a otra persona o borralos antes de desactivarla."),
  "A peak must end at another time than it starts": t("Una franja tiene que terminar a otra hora de la que empieza."),
  "Each day and each area can be sent only once": t("Hay un día o un área repetidos. Actualizá la página y probá de nuevo."),
  "Peaks start and end at the hour or half past": t("Las franjas empiezan y terminan en punto o y media."),

  // Requests of the team
  "The request was already answered": t("Ese pedido ya tiene respuesta. Actualizá la pantalla."),
  "There is already a request for some of those days": t("Ya hay un pedido para alguno de esos días."),
  "There are too many requests without an answer": t("Hay demasiados pedidos sin responder. Esperá la respuesta de alguno."),
  "The request must be for days that have not passed": t("Los días del pedido no pueden haber pasado."),

  // Shifts
  "The employee already has a shift for that day": t("Ya tiene un turno ese día. Editá ese turno en lugar de crear otro."),
  "The employee does not have the role assigned": t("No tiene asignado ese puesto. Asignáselo en Equipo."),
  "The employee has that day blocked": t("Tiene ese día bloqueado. Sacá el bloqueo o elegí otra persona."),
  "Shift end time must be after start time": t("La salida tiene que ser después de la entrada."),
  "The shift date must match its start date": t("La fecha del turno tiene que ser la del día en que empieza."),
  "The shift is outside the working hours of the area": t("El turno queda fuera del horario del área ese día."),
  // The time clock
  "Your location is needed to know that you are at the branch": t("Hace falta tu ubicación para saber que estás en la sucursal."),
  "Your telephone does not know well enough where it is": t("El teléfono no sabe con precisión dónde está. Salí a un lugar abierto o acercate a una ventana, y probá de nuevo."),
  "You are not on the network of the branch": t("No estás en la red de la sucursal. Conectate al wifi del trabajo y probá de nuevo."),
  "You have already started working": t("Ya habías marcado la entrada."),
  "You have not started working": t("Todavía no marcaste la entrada."),
  "You are already on a break": t("Ya estás en pausa."),
  "You are not on a break": t("La pausa ya había terminado."),
  "You have already started many times today": t("Ya marcaste la entrada muchas veces hoy. Avisale a tu encargado."),
  "There are too many breaks in this day": t("Ya hay demasiadas pausas en este día. Avisale a tu encargado."),
  "The time clock is not in use in this branch": t("Esta sucursal no usa el fichaje."),
  "Say first where the branch is, or which its network is": t("Antes de activarlo, guardá dónde está la sucursal o cuál es su red."),
  "A place needs its latitude and its longitude": t("Falta la latitud o la longitud del lugar."),
  "Only the network you are using now can be added": t("Solo se puede agregar la red en la que estás ahora."),
  "It must end after it starts, and not more than 24 hours later": t("La salida tiene que ser después de la entrada, y no más de 24 horas después."),
  "What has not happened yet cannot be saved": t("No se puede guardar algo que todavía no pasó."),
  "Breaks must be inside the time worked, one after another": t("Las pausas tienen que quedar entre la entrada y la salida, una después de la otra."),
  "That person already has hours saved at that time": t("Esa persona ya tiene horas cargadas en ese horario."),
  "The employee is of another branch": t("Esa persona es de otra sucursal."),
  "Say first when that person left": t("Primero escribí a qué hora se fue."),
  "Time entry not found": t("Ese fichaje ya no existe."),
  "Notices for telephones are not in use": t("Este servidor no tiene activados los avisos en el teléfono."),
  "Notices cannot be sent to that browser": t("A este navegador no se le pueden mandar avisos."),

  // Looking for somebody to cover a shift
  "This shift no longer needs to be covered": t("Ese turno ya no hace falta cubrirlo."),
  "Publish the week first: nobody knows about this shift yet": t("Primero publicá la semana: todavía nadie sabe de este turno."),
  "That shift has already ended": t("Ese turno ya terminó."),
  "It is the person who is missing": t("Es la persona que falta."),
  "They are under 18": t("Tiene menos de 18: si querés, dale el turno a mano."),

  "The end of the range must not be before its start": t("La fecha final no puede ser anterior a la inicial."),
  "A value is out of range": t("Hay un valor fuera de lo permitido."),

  "Someone else has just changed this shift. Reload and try again": t("Otra persona acaba de cambiar este turno. Lo actualizamos: miralo y probá de nuevo."),
  "Both shifts are of the same person": t("Los dos turnos son de la misma persona."),
  "Someone under 18 can only work between 6:00 and 22:00": t("Una persona menor de 18 solo puede trabajar entre las 6 y las 22."),
  "The shortest shift cannot be longer than the longest one": t("El turno más corto no puede durar más que el más largo."),

  // Publishing
  "The employee works more than their contract": t("Pasa las horas de su contrato"),
  "The employee exceeds the weekly limit of hours": t("Pasa el límite de horas por semana"),
  "The employee works too many days in the week": t("Trabaja demasiados días en la semana"),
  "The clocks change during the shift: it is one hour longer or shorter": t("Cambia la hora durante el turno: dura una hora más o una menos"),
  "The clocks change before the shift: the rest is one hour shorter than it seems": t("Cambia la hora antes del turno: el descanso es una hora más corto de lo que parece"),
  "There is less staff than the minimum": t("Hay menos gente que el mínimo"),
  "There is less management than you asked for": t("Hay menos management que el que pediste"),
  "Somebody of management covers another role": t("Es de management y cubre otro puesto"),
  "Some shifts change with less notice than you set": t("Hay turnos que cambian con menos aviso que el que definiste"),
  "The week changed after you reviewed it. Review it again": t("La semana cambió después de que la revisaste. Mirala de nuevo antes de publicar."),
  "There is nothing new to publish": t("No hay nada nuevo para publicar."),
  "Some shifts break a rule. Fix them or confirm that you want to publish them": t("Hay turnos que no cumplen una regla. Corregilos o confirmá que los querés publicar igual."),
  "The week has never been published": t("Esa semana todavía no se publicó nunca."),
  "The schedule of this branch is being generated or published. Try again in a moment": t("Se está generando o publicando una semana de esta sucursal. Probá de nuevo en un momento."),

  // Generator
  "The branch already has shifts for that week. Send replace_existing=true to replace them": t("Esa semana ya tiene turnos cargados."),
  "The branch has no areas to schedule": t("La sucursal todavía no tiene áreas. Creá al menos una con su mínimo de personas."),
  "week_start must be a Monday": t("La semana tiene que empezar un lunes."),
  "A schedule is already being generated for this branch": t("Ya se está armando una semana para esta sucursal. Esperá a que termine y actualizá."),
  "The server is busy generating other schedules. Try again in a minute": t("El servidor está armando las semanas de otras sucursales. Probá de nuevo en un minuto."),
  "No schedule was found within the time limit, but it was not proven impossible either. Try again with more staff or fewer restrictions": t("Se terminó el tiempo sin encontrar una combinación, aunque tampoco se pudo descartar que exista. Sumá gente, liberá algún día bloqueado o bajá un mínimo, y probá otra vez."),
  "The minimum staff cannot be covered with the current employees and rules. The gaps show the best coverage found.": t("Con el equipo y las reglas actuales no se llega al mínimo de personas. Estos huecos quedan aun con la mejor combinación."),
};

export const PATTERNS = [
  [/^You are too far from the branch$/, (m, details) => t("Estás a unos {metres} metros de la sucursal. Acercate y probá de nuevo.", { metres: details?.metres ?? 0 })],
  [/^The employee must rest ([\d.]+) hours between shifts$/, (m) => t("Tiene que descansar {limit} horas entre un turno y otro.", { limit: limit(m[1]) })],
  [/^A shift cannot be longer than ([\d.]+) hours$/, (m) => t("Un turno no puede durar más de {limit} horas.", { limit: limit(m[1]) })],
  [/^Area '([\s\S]*)' has a minimum staff greater than its maximum$/, (m) => t("En {name} el mínimo de personas supera al máximo. Corregilo en Áreas y puestos.", { name: m[1] })],
  [/^Area '([\s\S]*)' never opens: its hours and the branch's hours do not overlap$/, (m) => t("{name} no abre nunca: su horario no coincide con el de la sucursal. Revisá los dos.", { name: m[1] })],
  [/^Area '([\s\S]*)' never opens: the branch is closed every day$/, (m) => t("{name} no abre nunca: la sucursal figura cerrada todos los días. Cargá el horario en Sucursal.", { name: m[1] })],
  [/^Area '([\s\S]*)' opens on Sunday until too late on Monday/, (m) => t("{name} sigue abierta desde el domingo hasta muy entrado el lunes, y los turnos tienen que empezar antes de la medianoche del domingo. Hacé que el lunes cierre antes de las {clock}.", { name: m[1], clock: clock(rules().max_shift_minutes) })],
  [/^There cannot be more than (\d+)/, (m) => t("Se llegó al máximo de {max}. Si necesitás más, escribinos.", { max: m[1] })],
  [/^The range cannot be longer than (\d+) days$/, (m) => t("Se pueden pedir hasta {max} días por vez.", { max: m[1] })],
  [/^(?:Internal|Interal) (?:server )?error/, () => t("El servidor tuvo un problema y no completó la acción. Probá de nuevo en un momento.")],
];

const FIELD_NAMES = {
  name: t("Nombre"), company_name: t("Nombre de la empresa"), address: t("Dirección"), email: t("Correo"), password: t("Contraseña"), new_password: t("Contraseña nueva"),
  current_password: t("Contraseña actual"), hourly_wage: t("Valor hora"), monthly_salary: t("Sueldo"), pay_type: t("Cómo cobra"), amount: t("Cuánto"), preferred_role_id: t("Puesto preferido"), preferred_days: t("Días que prefiere"), preferred_band: t("Franja que prefiere"), management_mode: t("Management"), role_ids: t("Puestos"), own_area: t("Área nueva"), monthly_hours: t("Horas por mes"), minimum_staff: t("Mínimo"), maximum_staff: t("Máximo"),
  opening: t("Apertura"), closing: t("Cierre"), opening_time: t("Apertura"), closing_time: t("Cierre"), start_date_time: t("Entrada"), end_date_time: t("Salida"), date: t("Fecha"),
  locked_date: t("Fecha"), lock_reason: t("Motivo"), note: t("Nota"), role_id: t("Puesto"), employee_id: t("Persona"), branch_id: t("Sucursal"), area_id: t("Área"), week_start: t("Semana"), token: t("Enlace"), title: t("Título"), body: t("Mensaje"), first_date: t("Desde"), last_date: t("Hasta"), answer: t("Respuesta"), new_email: t("Correo nuevo"), time_zone: t("Zona horaria"), currency: t("Moneda"),
};

/** FastAPI validation errors by type. `ctx` carries the limits. */
const VALIDATION = {
  missing: () => t("Falta completar este dato."),
  string_type: () => t("Falta completar este dato."),
  string_too_short: (c) => (c.min_length > 1 ? t("Escribí al menos {min_length} caracteres.", { min_length: c.min_length }) : t("No puede quedar vacío.")),
  string_too_long: (c) => t("Puede tener hasta {max_length} caracteres.", { max_length: c.max_length }),
  string_pattern_mismatch: () => t("El formato no es válido."),
  greater_than_equal: (c) => t("Tiene que ser {limit} o más.", { limit: limit(c.ge) }),
  greater_than: (c) => t("Tiene que ser mayor que {limit}.", { limit: limit(c.gt) }),
  less_than_equal: (c) => t("Puede ser hasta {limit}.", { limit: limit(c.le) }),
  less_than: (c) => t("Tiene que ser menor que {limit}.", { limit: limit(c.lt) }),
  int_type: () => t("Escribí un número entero."),
  int_parsing: () => t("Escribí un número entero."),
  int_from_float: () => t("Escribí un número entero, sin decimales."),
  int_parsing_size: () => t("El número es demasiado grande."),
  float_type: () => t("Escribí un número."),
  float_parsing: () => t("Escribí un número."),
  finite_number: () => t("Escribí un número."),
  bool_type: () => t("Elegí una opción."),
  bool_parsing: () => t("Elegí una opción."),
  time_type: () => t("Escribí una hora, por ejemplo 18:30."),
  time_parsing: () => t("Escribí una hora, por ejemplo 18:30."),
  date_type: () => t("Elegí una fecha."),
  date_parsing: () => t("Elegí una fecha."),
  date_from_datetime_parsing: () => t("Elegí una fecha."),
  date_from_datetime_inexact: () => t("Elegí una fecha sin hora."),
  datetime_type: () => t("Elegí fecha y hora."),
  datetime_parsing: () => t("Elegí fecha y hora."),
  datetime_from_date_parsing: () => t("Elegí fecha y hora."),
  timezone_naive: () => t("La hora tiene que ser local, sin zona horaria."),
  enum: () => t("Elegí una de las opciones."),
  literal_error: () => t("Elegí una de las opciones."),
  extra_forbidden: () => t("El servidor no acepta este dato."),
  control_characters: () => t("Tiene caracteres que no se pueden usar, como saltos de línea."),
  local_minutes: () => t("Escribí una hora en horas y minutos, por ejemplo 18:30."),
  emoji: () => t("Elegí un solo emoji."),
  push_service: () => t("A este navegador no se le pueden mandar avisos."),
  push_key: () => t("A este navegador no se le pueden mandar avisos."),
  bonus_when: () => t("Elegí días de la semana o una fecha para el bono."),
  bonus_times: () => t("El horario del bono tiene que terminar a otra hora de la que empieza."),
  bonus_percent: () => t("El porcentaje puede ser hasta 1000."),
  multiple_of: () => t("Tiene que ir de media en media hora."),
  time_zone: () => t("Elegí una zona horaria de la lista."),
  password_obvious: () => t("Es demasiado fácil de adivinar. Probá con una frase corta."),
  password_too_long: () => t("Es demasiado larga: puede ocupar hasta 72 bytes (las letras con acento cuentan doble)."),
  json_invalid: () => t("El servidor no entendió los datos enviados."),
};

const VALUE_ERRORS = [
  [/email/i, t("Escribí un correo válido, por ejemplo nombre@restaurante.com.")],
  [/72/, t("La contraseña es demasiado larga: puede ocupar hasta 72 bytes (las letras con acento cuentan doble).")],
  [/(at least )?12/, t("Usá al menos 12 caracteres.")],
  [/blank|empty/i, t("No puede quedar vacío.")],
  [/null|none/i, t("Falta completar este dato.")],
  [/finite|nan|inf/i, t("Escribí un número.")],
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
  return t("Este dato no es válido.");
}

const BY_STATUS = {
  0: t("No hay conexión con el servidor. Revisá internet y probá de nuevo."),
  400: t("El servidor no aceptó los datos. Revisalos y probá de nuevo."),
  403: t("Tu cuenta no tiene permiso para hacer esto."),
  404: t("No encontramos lo que pediste. Puede que alguien lo haya borrado."),
  409: t("No se puede hacer porque choca con algo que ya está cargado. Actualizá la página y revisalo."),
  413: t("Los datos enviados son demasiado grandes."),
  422: t("Hay datos que no son válidos. Revisalos y probá de nuevo."),
  429: t("Hubo demasiados pedidos seguidos."),
  502: t("El servidor no responde. Probá de nuevo en un momento."),
  503: t("El servidor no está disponible. Probá de nuevo en un momento."),
  504: t("El servidor tardó demasiado en responder. Probá de nuevo en un momento."),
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

  result.message = translateMessage(result.code, result.details) ?? BY_STATUS[status] ?? (status >= 500 ? t("El servidor tuvo un problema y no completó la acción. Probá de nuevo en un momento.") : t("El servidor rechazó la acción (código {status}).", { status }));
  if (status === 429 && !result.code.startsWith("The server is busy")) result.message += ` ${t("Probá de nuevo {minutes_of_retry}.", { minutes_of_retry: minutesOfRetry(retryAfter) })}`;
  return result;
}
