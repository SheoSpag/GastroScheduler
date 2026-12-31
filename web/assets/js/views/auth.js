// Las pantallas de antes de entrar: entrar, crear cuenta, verificar, recuperar el acceso e invitaciones.
import { post, request } from "../api.js";
import { h, replace } from "../dom.js";
import { createForm, emailError, nameError, passwordError, required, selectField, textField } from "../forms.js";
import { LANGUAGES, hasChosen, language, t, useLanguage } from "../i18n.js";
import { enter, goToIntended, leaveSession } from "../main.js";
import { parseHash, rewrite } from "../router.js";
import { CURRENCIES, usualCurrency } from "../regions.js";
import { brandMark } from "../brand.js";
import { clearSession, store } from "../store.js";
import { button, linkButton, notice, skeleton } from "../ui.js";

/** A picture of the product itself: one evening of a restaurant drawn as shifts. */
const EVENING = [["tone-1", 2, 34, t("Cocina")], ["tone-1", 40, 44, t("Cocina")], ["tone-2", 12, 30, t("Salón")], ["tone-2", 46, 42, t("Salón")], ["tone-3", 52, 46, t("Barra")], ["tone-4", 30, 38, t("Caja")]];

/** `choose`: whether the language can be changed here. */
function layout(main, title, lead, choose, ...content) {
  replace(main, h("div", { class: "auth" },
    h("section", { class: "auth-side", "aria-hidden": "true" },
      h("p", { class: "auth-brand" }, brandMark(), "GastroScheduler"),
      h("p", { class: "auth-claim" }, t("La semana del restaurante, turno por turno.")),
      h("div", { class: "auth-rails" }, EVENING.map(([tone, start, width, name]) => h("div", { class: `auth-rail ${tone}`, vars: { start: `${start}%`, width: `${width}%` } }, h("span", null, name))))),
    h("section", { class: "auth-main" }, h("div", { class: "auth-box" }, h("h1", { tabIndex: -1 }, title), lead && h("p", { class: "lead" }, lead), content, choose && languages()), legalLinks())));
}

const languages = () => h("div", { class: "auth-langs", role: "group", "aria-label": t("Idioma") }, LANGUAGES.map(([code, name]) => h("button", {
  type: "button", lang: code, "aria-pressed": code === language(), data: { focusKey: `lang-${code}` },
  on: { click: () => openIn(code, { chosen: true }) },
}, name)));

/** Opens the page in another language with what was in it. */
function openIn(code, options) {
  keepEmail();
  const goes = useLanguage(code, options);
  if (!goes) takeEmail(); // it is only kept for that
  return goes;
}

/** The token of the link that was opened, until it is used: the page can open again, also in another language. */
const TOKEN = "gs-link";
const forgetLink = () => { try { sessionStorage.removeItem(TOKEN); } catch { /* private mode */ } };

/** What was typed to get in, only while the page opens in another language. */
const TYPED = "gs-typed-email";
function keepEmail() {
  const typed = document.querySelector('.auth-box input[name="email"]')?.value;
  if (typed) try { sessionStorage.setItem(TYPED, typed); } catch { /* private mode */ }
}
function takeEmail() {
  try { const typed = sessionStorage.getItem(TYPED) ?? ""; sessionStorage.removeItem(TYPED); return typed; } catch { return ""; }
}

/** Privacy, imprint and terms, if whoever runs the server has published them. */
export function legalLinks() {
  const { links = {}, support_email: support } = store.config;
  const items = [["privacy", t("Privacidad")], ["imprint", t("Aviso legal")], ["terms", t("Condiciones")]].filter(([key]) => links[key]).map(([key, text]) => h("a", { href: links[key], target: "_blank", rel: "noopener noreferrer" }, text));
  if (support) items.push(h("a", { href: `mailto:${support}` }, t("Ayuda")));
  return items.length > 0 && h("p", { class: "auth-legal" }, items);
}

const focusTitle = (main) => main.querySelector("h1").focus();
const emailField = (value = "") => textField({ name: "email", label: t("Correo"), type: "email", value, autocomplete: "username", inputmode: "email", autocapitalize: "none", spellcheck: "false" });
/** Employees without an email have a user name. */
const loginField = (value = "") => textField({ name: "email", label: t("Correo o usuario"), value, autocomplete: "username", inputmode: "email", autocapitalize: "none", spellcheck: "false", maxlength: 320 });
const newPasswordFields = () => [
  textField({ name: "password", label: t("Contraseña nueva"), type: "password", autocomplete: "new-password", hint: t("12 caracteres o más. Una frase corta funciona bien.") }),
  textField({ name: "repeat", label: t("Repetí la contraseña nueva"), type: "password", autocomplete: "new-password" }),
];
const newPasswordProblems = (values) => ({ password: passwordError(values.password), repeat: values.repeat === values.password ? null : t("No coincide con la contraseña nueva.") });
const isBadLink = (error) => error.code === "Invalid or expired token" || (error.status === 422 && !error.fields.password);
/** The token leaves the address bar so that it is not kept in the history. */
function takeToken(path, params) {
  let { token } = params;
  try {
    const before = JSON.parse(sessionStorage.getItem(TOKEN));
    if (before?.path === path) token ??= before.token;
    if (token) sessionStorage.setItem(TOKEN, JSON.stringify({ path, token }));
  } catch { /* private mode: it cannot be opened again */ }
  if (params.token) rewrite(path, {});
  return token;
}

export function login(main) {
  const { params } = parseHash();
  const extra = h("div", { "aria-live": "polite" });
  const form = createForm({
    fields: [loginField(takeEmail()), textField({ name: "password", label: t("Contraseña"), type: "password", autocomplete: "current-password" })],
    submitLabel: t("Entrar"), busyLabel: t("Entrando…"),
    validate: (values) => ({ email: required(values.email, t("Escribí tu correo o tu usuario.")), password: required(values.password) }),
    async onSubmit(values) {
      replace(extra);
      try {
        const me = await post("/auth/login", { email: values.email.trim(), password: values.password }, { quiet401: true });
        forgetLink(); // one that was left without being used. Before going in: the page may open again, in their language
        await enter(me);
      } catch (error) {
        if (error.code === "Email not verified") replace(extra, resend(values.email.trim()));
        throw error;
      }
      goToIntended();
    },
  });
  layout(main, t("Entrar"), null, true,
    params.volver && notice("info", t("Entrá para seguir donde estabas.")),
    form.el, extra,
    h("p", { class: "auth-alt" }, store.config.email_verification ? h("a", { href: "#/recuperar" }, t("¿Olvidaste la contraseña?"))
      : t("¿Olvidaste la contraseña? Si sos encargado, el dueño te da una nueva desde Ajustes. Si sos el dueño, la restablece quien administra el servidor.")),
    store.config.signup_enabled && h("p", { class: "auth-alt" }, t("¿Es la primera vez?"), " ", h("a", { href: "#/crear-cuenta" }, t("Creá la cuenta de tu empresa"))));
}

export function signup(main) {
  if (!store.config.signup_enabled) {
    layout(main, t("El registro está cerrado"), t("Por ahora no se crean cuentas nuevas desde acá. Si trabajás en un restaurante que ya usa GastroScheduler, pedile el acceso al dueño."), true, linkButton(t("Entrar"), "#/entrar", "primary"));
    return;
  }
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const form = createForm({
    draftKey: "signup",
    fields: [
      textField({ name: "company_name", label: t("Nombre de la empresa"), autocomplete: "organization", maxlength: 120 }),
      emailField(takeEmail()),
      textField({ name: "password", label: t("Contraseña"), type: "password", autocomplete: "new-password", hint: t("12 caracteres o más. Una frase corta funciona bien.") }),
      selectField({ name: "currency", label: t("Moneda de los sueldos"), options: CURRENCIES, value: usualCurrency(zone) }),
    ],
    submitLabel: t("Crear cuenta"), busyLabel: t("Creando la cuenta…"),
    validate: (values) => ({ company_name: nameError(values.company_name), email: emailError(values.email), password: passwordError(values.password) }),
    async onSubmit(values) {
      const email = values.email.trim();
      const body = { company_name: values.company_name.trim(), email, password: values.password, currency: values.currency, language: language() };
      // The browser may know its time zone by a name that the server does not: then the one of the server stays.
      const result = await post("/auth/signup", { ...body, time_zone: zone }).catch((error) => { if (error.fields.time_zone) return post("/auth/signup", body); throw error; });
      if (result.verification_required) checkInbox(main, email);
      else { await enter(result.account); goToIntended(); }
    },
  });
  layout(main, t("Crear cuenta"), t("Una cuenta por empresa. Después sumás las sucursales y sus encargados."), true, form.el, h("p", { class: "auth-alt" }, `${t("¿Ya tenés cuenta?")} `, h("a", { href: "#/entrar" }, t("Entrar"))));
}

function checkInbox(main, email) {
  layout(main, t("Revisá tu correo"), null, null,
    h("p", null, t("Mandamos un enlace a {email}. Abrilo y escribí tu contraseña para activar la cuenta.", { email })),
    h("p", { class: "muted" }, t("Si no aparece en unos minutos, mirá en correo no deseado.")),
    resend(email), linkButton(t("Volver a Entrar"), "#/entrar"));
  focusTitle(main);
}

/** The answer is the same whether or not the address exists, so the text does not confirm it either. */
function resend(email) {
  const status = h("p", { class: "muted", role: "status" });
  let busy = false;
  const send = button(t("Mandar el enlace de verificación"), { onClick: async () => {
    if (busy) return;
    busy = true;
    status.textContent = t("Enviando…");
    try {
      await post("/auth/resend-verification", { email });
      status.textContent = t("Si esa cuenta existe, el enlace está en camino. Sirve durante una hora.").split(". ")[0] + ".";
    } catch (error) {
      status.textContent = error.message;
    } finally {
      busy = false;
    }
  } });
  return h("div", { class: "stack" }, send, status);
}

/** The link proves that the address is theirs; the password, that they are who created the account. */
export function verify(main, { params }) {
  const token = takeToken("/verificar", params);

  const askAgain = (failed) => {
    forgetLink();
    const form = createForm({
      fields: [emailField()], submitLabel: t("Mandar el enlace"), busyLabel: t("Enviando…"),
      validate: (values) => ({ email: emailError(values.email) }),
      async onSubmit(values) {
        await post("/auth/resend-verification", { email: values.email.trim() });
        checkInbox(main, values.email.trim());
      },
    });
    const [title, text] = failed ? [t("El enlace no sirve o ya venció"), t("Escribí tu correo y te mandamos uno nuevo. Si ya lo habías usado, entrá directamente.")] : [t("Verificar el correo"), t("Escribí tu correo y te mandamos un enlace nuevo.")];
    layout(main, title, text, true, form.el, h("p", { class: "auth-alt" }, h("a", { href: "#/entrar" }, t("Volver a Entrar"))));
    focusTitle(main);
  };
  if (!token) return askAgain(false);

  const draw = () => {
    const form = createForm({
      fields: [textField({ name: "password", label: t("Tu contraseña"), type: "password", autocomplete: "current-password", "data-autofocus": true })],
      submitLabel: t("Verificar"), busyLabel: t("Verificando…"), validate: (values) => ({ password: required(values.password) }),
      async onSubmit(values) {
        try {
          const { email } = await post("/auth/verify", { token, password: values.password }, { quiet401: true });
          forgetLink();
          layout(main, t("Correo verificado"), t("La cuenta de {email} ya está activa.", { email }), null, linkButton(store.me ? t("Seguir") : t("Entrar"), store.me ? "#/" : "#/entrar", "primary"));
          focusTitle(main);
        } catch (error) {
          if (error.code === "Invalid or expired token") return void askAgain(true);
          throw error;
        }
      },
    });
    layout(main, t("Verificar el correo"), t("Escribí la contraseña de tu cuenta para terminar."), true, form.el);
  };
  draw();
}

export function forgot(main) {
  const form = createForm({
    fields: [loginField(takeEmail())], submitLabel: t("Mandar el enlace"), busyLabel: t("Enviando…"),
    validate: (values) => ({ email: required(values.email, t("Escribí tu correo o tu usuario.")) }),
    async onSubmit(values) {
      await post("/auth/forgot-password", { email: values.email.trim() });
      layout(main, t("Revisá tu correo"), null, null, h("p", null, t("Si esa cuenta existe, el enlace está en camino. Sirve durante una hora.")), h("p", { class: "muted" }, t("Si no aparece en unos minutos, mirá en correo no deseado.")), linkButton(t("Volver a Entrar"), "#/entrar"));
      focusTitle(main);
    },
  });
  layout(main, t("Recuperar el acceso"), t("Escribí el correo de tu cuenta y te mandamos un enlace para elegir otra contraseña."), true, form.el,
    h("p", { class: "auth-alt" }, t("Si entrás con un usuario y no con un correo, pedile a tu encargado que te invite de nuevo: el enlace te deja elegir otra contraseña.")),
    h("p", { class: "auth-alt" }, h("a", { href: "#/entrar" }, t("Volver a Entrar"))));
}

export function newPassword(main, { params }) {
  const token = takeToken("/nueva-clave", params);
  const badLink = () => {
    forgetLink();
    layout(main, t("El enlace no sirve o ya venció"), t("Pedí uno nuevo. Cada enlace sirve una sola vez."), true, linkButton(t("Pedir otro enlace"), "#/recuperar", "primary"));
    focusTitle(main);
  };
  if (!token) return badLink();
  const draw = () => {
    const form = createForm({
      fields: newPasswordFields(), submitLabel: t("Guardar contraseña"), validate: newPasswordProblems,
      async onSubmit(values) {
        try {
          await post("/auth/reset-password", { token, password: values.password }, { quiet401: true });
        } catch (error) {
          if (isBadLink(error)) return void badLink();
          throw error;
        }
        forgetLink();
        layout(main, t("Contraseña cambiada. Ya podés entrar."), t("Por seguridad se cerraron todas las sesiones de tu cuenta."), null, linkButton(t("Entrar"), "#/entrar", "primary"));
        focusTitle(main);
      },
    });
    layout(main, t("Elegí una contraseña nueva"), null, true, form.el);
  };
  draw();
}

/** Where an employee gets in for the first time, from an email or from a link that the manager hands over. */
export function invitation(main, { params }) {
  const token = takeToken("/invitacion", params);
  const badLink = () => {
    forgetLink();
    layout(main, t("El enlace no sirve o ya venció"), t("Pedile a tu encargado una invitación nueva. Si ya la habías aceptado, entrá con tu contraseña."), true, linkButton(t("Entrar"), "#/entrar", "primary"));
    focusTitle(main);
  };
  if (!token) return badLink();

  const open = async () => {
    layout(main, t("Abriendo la invitación"), null, null, skeleton(3));
    try {
      const invited = await post("/auth/invitation", { token }, { quiet401: true });
      // The one that the manager chose for them, unless they have already changed it here.
      if (!hasChosen() && openIn(invited.language, { own: true })) return;
      draw(invited);
      focusTitle(main);
    } catch (error) {
      if (error.name !== "ApiError") throw error;
      if (isBadLink(error)) return badLink();
      layout(main, t("No pudimos cargar esta pantalla"), error.message, null, button(t("Reintentar"), { kind: "primary", onClick: open }));
    }
  };
  function draw(invited) {
    const user = textField({ name: "username", label: t("Vas a entrar con"), value: invited.login, readOnly: true, autocomplete: "username", hint: invited.login.includes("@") ? null : t("Anotalo: lo necesitás para volver a entrar.") });
    const form = createForm({
      fields: [user, ...newPasswordFields()], submitLabel: t("Ver mis turnos"), validate: newPasswordProblems,
      async onSubmit(values) {
        try {
          const me = await post("/auth/accept-invitation", { token, password: values.password, language: language() }, { quiet401: true });
          forgetLink();
          await enter(me);
        } catch (error) {
          if (isBadLink(error)) return void badLink();
          throw error;
        }
        goToIntended();
      },
    });
    layout(main, t("Hola, {name}", { name: invited.name.split(" ")[0] }), t("{company} te invita a ver tus turnos. Elegí una contraseña y listo.", { company: invited.company }), true, form.el);
  }
  open();
}

export function confirmEmail(main, { params }) {
  const token = takeToken("/confirmar-email", params);
  const badLink = () => { forgetLink(); layout(main, t("El enlace no sirve o ya venció"), t("Pedí uno nuevo. Cada enlace sirve una sola vez."), true, linkButton(t("Ir al inicio"), "#/", "primary")); focusTitle(main); };
  if (!token) return badLink();
  // With the password: if the address was mistyped, whoever reads that mailbox must not keep the account.
  const draw = () => {
    const form = createForm({
      fields: [textField({ name: "password", label: t("Tu contraseña"), type: "password", autocomplete: "current-password", "data-autofocus": true })],
      submitLabel: t("Confirmar la dirección"), busyLabel: t("Confirmando…"), validate: (values) => ({ password: required(values.password) }),
      async onSubmit(values) {
        let email;
        try { ({ email } = await post("/auth/confirm-email", { token, password: values.password }, { quiet401: true })); } catch (error) {
          if (isBadLink(error)) return void badLink();
          if (error.code === "The current password is not correct") error.fields = { password: error.message };
          throw error;
        }
        forgetLink();
        clearSession(); // the server has just closed every session of the account
        layout(main, t("Dirección confirmada"), t("Desde ahora entrás con {email}.", { email }), null, linkButton(t("Entrar"), "#/entrar", "primary"));
        focusTitle(main);
      },
    });
    layout(main, t("Confirmar la dirección"), t("Escribí la contraseña de tu cuenta para terminar."), true, form.el);
  };
  draw();
}

export function passwordForm({ submitLabel, onDone, currentLabel = t("Contraseña actual") }) {
  return createForm({
    fields: [
      textField({ name: "current_password", label: currentLabel, type: "password", autocomplete: "current-password" }),
      textField({ name: "new_password", label: t("Contraseña nueva"), type: "password", autocomplete: "new-password", hint: t("12 caracteres o más. Una frase corta funciona bien.") }),
      textField({ name: "repeat", label: t("Repetí la contraseña nueva"), type: "password", autocomplete: "new-password" }),
    ],
    submitLabel,
    validate: (values) => ({
      current_password: required(values.current_password),
      new_password: passwordError(values.new_password) ?? (values.new_password === values.current_password ? t("Tiene que ser distinta de la actual.") : null),
      repeat: values.repeat === values.new_password ? null : t("No coincide con la contraseña nueva."),
    }),
    async onSubmit(values, form) {
      let me;
      try {
        me = await request("POST", "/auth/change-password", { body: { current_password: values.current_password, new_password: values.new_password } });
      } catch (error) {
        if (error.code === "The current password is not correct") error.fields = { current_password: error.message };
        throw error;
      }
      for (const field of form.fields) field.value = "";
      await onDone(me);
    },
  });
}

/** The change is only made when the link that goes to the new address is opened. */
export function emailForm({ onDone }) {
  return createForm({
    fields: [
      textField({ name: "new_email", label: t("Correo nuevo"), type: "email", inputmode: "email", autocapitalize: "none", spellcheck: "false" }),
      textField({ name: "password", label: t("Tu contraseña"), type: "password", autocomplete: "current-password" }),
    ],
    submitLabel: t("Mandar el enlace"), busyLabel: t("Enviando…"),
    validate: (values) => ({ new_email: emailError(values.new_email), password: required(values.password) }),
    async onSubmit(values, form) {
      const email = values.new_email.trim();
      try {
        await request("POST", "/auth/change-email", { body: { new_email: email, password: values.password } });
      } catch (error) {
        if (/password is not correct|^Incorrect password/.test(error.code)) error.fields = { password: error.message };
        throw error;
      }
      for (const field of form.fields) field.value = "";
      onDone(email);
    },
  });
}

export function forcedPassword(main) {
  const form = passwordForm({ submitLabel: t("Guardar y entrar"), currentLabel: t("Contraseña temporal"), onDone: async (me) => { await enter(me); goToIntended(); } });
  let leaving = false;
  const exit = button(t("Salir"), { onClick: async () => {
    if (leaving) return;
    leaving = true;
    try { await post("/auth/logout"); leaveSession(); } catch (error) { if (error.status !== 401) form.showErrors({}, error.message); } finally { leaving = false; }
  } });
  layout(main, t("Elegí tu contraseña"), t("Entraste con una contraseña temporal. Cambiala para seguir; solo vos vas a saber la nueva."), null, form.el, h("div", { class: "auth-exit" }, exit));
}
