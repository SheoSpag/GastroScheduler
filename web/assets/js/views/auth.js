// Entrar, crear cuenta, verificar el correo y el cambio obligatorio de contraseña.
import { post, request } from "../api.js";
import { h, replace } from "../dom.js";
import { createForm, emailError, nameError, passwordError, required, textField } from "../forms.js";
import { enter, goToIntended, leaveSession } from "../main.js";
import { parseHash, rewrite } from "../router.js";
import { brandMark } from "../shell.js";
import { store } from "../store.js";
import { button, linkButton, notice, skeleton } from "../ui.js";

/** A picture of the product itself: one evening of a restaurant drawn as shifts. */
const EVENING = [["tone-1", 2, 34, "Cocina"], ["tone-1", 40, 44, "Cocina"], ["tone-2", 12, 30, "Salón"], ["tone-2", 46, 42, "Salón"], ["tone-3", 52, 46, "Barra"], ["tone-4", 30, 38, "Caja"]];

function layout(main, title, lead, ...content) {
  replace(main, h("div", { class: "auth" },
    h("section", { class: "auth-side", "aria-hidden": "true" },
      h("p", { class: "auth-brand" }, brandMark(), "GastroScheduler"),
      h("p", { class: "auth-claim" }, "La semana del restaurante, turno por turno."),
      h("div", { class: "auth-rails" }, EVENING.map(([tone, start, width, name]) => h("div", { class: `auth-rail ${tone}`, vars: { start: `${start}%`, width: `${width}%` } }, h("span", null, name))))),
    h("section", { class: "auth-main" }, h("div", { class: "auth-box" }, h("h1", { tabIndex: -1 }, title), lead && h("p", { class: "lead" }, lead), content))));
}

const emailField = (value = "") => textField({ name: "email", label: "Correo", type: "email", value, autocomplete: "username", inputmode: "email", autocapitalize: "none", spellcheck: "false" });

export function login(main) {
  const { params } = parseHash();
  const extra = h("div", { "aria-live": "polite" });
  const form = createForm({
    fields: [emailField(), textField({ name: "password", label: "Contraseña", type: "password", autocomplete: "current-password" })],
    submitLabel: "Entrar", busyLabel: "Entrando…",
    validate: (values) => ({ email: emailError(values.email), password: required(values.password) }),
    async onSubmit(values) {
      replace(extra);
      try {
        await enter(await post("/auth/login", { email: values.email.trim(), password: values.password }, { quiet401: true }));
      } catch (error) {
        if (error.code === "Email not verified") replace(extra, resend(values.email.trim()));
        throw error;
      }
      goToIntended();
    },
  });
  layout(main, "Entrar", null,
    params.volver && notice("info", "Entrá para seguir donde estabas."),
    form.el, extra,
    store.config.signup_enabled && h("p", { class: "auth-alt" }, "¿Es la primera vez? ", h("a", { href: "#/crear-cuenta" }, "Creá la cuenta de tu empresa")),
    h("p", { class: "auth-alt" }, "¿Olvidaste la contraseña? Si sos encargado, el dueño te da una nueva desde Ajustes. Si sos el dueño, la restablece quien administra el servidor."));
}

export function signup(main) {
  if (!store.config.signup_enabled) {
    layout(main, "El registro está cerrado", "Por ahora no se crean cuentas nuevas desde acá. Si trabajás en un restaurante que ya usa GastroScheduler, pedile el acceso al dueño.", linkButton("Entrar", "#/entrar", "primary"));
    return;
  }
  const form = createForm({
    draftKey: "signup",
    fields: [
      textField({ name: "company_name", label: "Nombre de la empresa", autocomplete: "organization", maxlength: 120 }),
      emailField(),
      textField({ name: "password", label: "Contraseña", type: "password", autocomplete: "new-password", hint: "12 caracteres o más. Una frase corta funciona bien." }),
    ],
    submitLabel: "Crear cuenta", busyLabel: "Creando la cuenta…",
    validate: (values) => ({ company_name: nameError(values.company_name), email: emailError(values.email), password: passwordError(values.password) }),
    async onSubmit(values) {
      const email = values.email.trim();
      const result = await post("/auth/signup", { company_name: values.company_name.trim(), email, password: values.password });
      if (result.verification_required) checkInbox(main, email);
      else { await enter(result.account); goToIntended(); }
    },
  });
  layout(main, "Crear cuenta", "Una cuenta por empresa. Después sumás las sucursales y sus encargados.", form.el, h("p", { class: "auth-alt" }, "¿Ya tenés cuenta? ", h("a", { href: "#/entrar" }, "Entrar")));
}

function checkInbox(main, email) {
  layout(main, "Revisá tu correo", null,
    h("p", null, "Mandamos un enlace a ", h("strong", null, email), ". Abrilo para activar la cuenta y después entrá."),
    h("p", { class: "muted" }, "Si no aparece en unos minutos, mirá en correo no deseado."),
    resend(email), linkButton("Ir a Entrar", "#/entrar"));
  main.querySelector("h1").focus();
}

/** The answer is the same whether or not the address exists, so the text does not confirm it either. */
function resend(email) {
  const status = h("p", { class: "muted", role: "status" });
  let busy = false;
  const send = button("Reenviar el correo de verificación", { onClick: async () => {
    if (busy) return;
    busy = true;
    status.textContent = "Enviando…";
    try {
      await post("/auth/resend-verification", { email });
      status.textContent = `Listo. Si ${email} tiene una cuenta sin verificar, el correo está en camino.`;
    } catch (error) {
      status.textContent = error.message;
    } finally {
      busy = false;
    }
  } });
  return h("div", { class: "stack" }, send, status);
}

export function verify(main, { params }) {
  const token = params.token;
  // The token leaves the address bar so that it is not kept in the history.
  if (token) rewrite("/verificar", {});

  const askAgain = (title, text) => {
    const form = createForm({
      fields: [emailField()], submitLabel: "Mandar otro enlace", busyLabel: "Enviando…",
      validate: (values) => ({ email: emailError(values.email) }),
      async onSubmit(values) {
        await post("/auth/resend-verification", { email: values.email.trim() });
        checkInbox(main, values.email.trim());
      },
    });
    layout(main, title, text, form.el, h("p", { class: "auth-alt" }, h("a", { href: "#/entrar" }, "Volver a Entrar")));
    main.querySelector("h1").focus();
  };

  if (!token) return askAgain("Verificar el correo", "Escribí tu correo y te mandamos un enlace nuevo.");

  const attempt = async () => {
    layout(main, "Verificando tu correo", null, skeleton(2, "Verificando…"));
    try {
      const { email } = await post("/auth/verify", { token }, { quiet401: true });
      layout(main, "Correo verificado", `La cuenta de ${email} ya está activa.`, linkButton(store.me ? "Seguir" : "Entrar", store.me ? "#/panel" : "#/entrar", "primary"));
      main.querySelector("h1").focus();
    } catch (error) {
      if (error.name !== "ApiError") throw error;
      if (error.status === 400 || error.status === 422) return askAgain("El enlace no sirve o ya venció", "Escribí tu correo y te mandamos uno nuevo. Si ya lo habías usado, entrá directamente.");
      layout(main, "No pudimos verificar el correo", error.message, button("Reintentar", { kind: "primary", onClick: attempt }));
    }
  };
  attempt();
}

export function passwordForm({ submitLabel, onDone, currentLabel = "Contraseña actual" }) {
  return createForm({
    fields: [
      textField({ name: "current_password", label: currentLabel, type: "password", autocomplete: "current-password" }),
      textField({ name: "new_password", label: "Contraseña nueva", type: "password", autocomplete: "new-password", hint: "12 caracteres o más. Una frase corta funciona bien." }),
      textField({ name: "repeat", label: "Repetí la contraseña nueva", type: "password", autocomplete: "new-password" }),
    ],
    submitLabel,
    validate: (values) => ({
      current_password: required(values.current_password),
      new_password: passwordError(values.new_password) ?? (values.new_password === values.current_password ? "Tiene que ser distinta de la actual." : null),
      repeat: values.repeat === values.new_password ? null : "No coincide con la contraseña nueva.",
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

export function forcedPassword(main) {
  const form = passwordForm({ submitLabel: "Guardar y entrar", currentLabel: "Contraseña temporal", onDone: async (me) => { await enter(me); goToIntended(); } });
  let leaving = false;
  const exit = button("Salir", { onClick: async () => {
    if (leaving) return;
    leaving = true;
    try { await post("/auth/logout"); leaveSession(); } catch (error) { if (error.status !== 401) form.showErrors({}, error.message); } finally { leaving = false; }
  } });
  layout(main, "Elegí tu contraseña", "Entraste con una contraseña temporal. Cambiala para seguir; solo vos vas a saber la nueva.", form.el, h("div", { class: "auth-exit" }, exit));
}
