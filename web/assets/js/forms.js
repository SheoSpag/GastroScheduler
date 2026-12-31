// Fields with visible label, hint and error, and a form that cannot be sent twice nor loses what was typed.
import { DAYS, DAYS_SHORT } from "./dates.js";
import { h, replace, uid } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { isStale } from "./api.js";
import { rescueWith, store } from "./store.js";
import { button, notice } from "./ui.js";

function wrap({ label, hint, control, id, optional, class: cls }) {
  const error = h("p", { class: "field-error", id: `${id}-error`, hidden: true });
  const hintEl = hint && h("p", { class: "field-hint", id: `${id}-hint` }, hint);
  const el = h("div", { class: ["field", cls] }, h("label", { for: id }, label, optional && h("span", { class: "optional" }, ` ${t("(opcional)")}`)), hintEl, control, error);
  return { el, error, describe: hintEl ? `${id}-hint` : null };
}

function finish(name, input, wrapped, extra = {}) {
  if (wrapped.describe) input.setAttribute("aria-describedby", wrapped.describe);
  const field = {
    name, input, el: wrapped.el,
    get value() { return input.value; },
    set value(value) { input.value = value ?? ""; },
    setError(message) {
      wrapped.error.hidden = !message;
      replace(wrapped.error, message && [icon("alert", 16), h("span", null, message)]);
      if (message) input.setAttribute("aria-invalid", "true");
      else input.removeAttribute("aria-invalid");
      input.setAttribute("aria-describedby", [message && wrapped.error.id, wrapped.describe].filter(Boolean).join(" "));
      if (!message && !wrapped.describe) input.removeAttribute("aria-describedby");
    },
    ...extra,
  };
  input.addEventListener("input", () => field.setError(null));
  return field;
}

export function textField({ name, label, value = "", type = "text", hint, optional, class: cls, ...attributes }) {
  const id = uid("f");
  const input = h("input", { id, name, type, value, "aria-required": optional ? undefined : "true", autocomplete: "off", ...attributes });
  let control = input;
  if (type === "password") {
    const toggle = h("button", { type: "button", class: "reveal", "aria-pressed": false, on: { click: () => {
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      toggle.setAttribute("aria-pressed", String(show));
    } } }, icon("eye", 18), h("span", { class: "sr-only" }, t("Mostrar contraseña")));
    control = h("div", { class: "with-reveal" }, input, toggle);
  }
  return finish(name, input, wrap({ label, hint, control, id, optional, class: cls }));
}

/** Several lines of text. */
export function areaField({ name, label, value = "", hint, optional, rows = 3, ...attributes }) {
  const id = uid("f");
  const input = h("textarea", { id, name, rows, "aria-required": optional ? undefined : "true", ...attributes });
  input.value = value;
  return finish(name, input, wrap({ label, hint, control: input, id, optional }));
}

/** One box to tick. Its value is a boolean. */
export function checkField({ name, label, hint, value = false }) {
  const id = uid("f");
  const input = h("input", { type: "checkbox", id, checked: value, "aria-describedby": hint ? `${id}-hint` : undefined });
  const el = h("div", { class: "field" }, h("label", { class: "toggle-row", for: id }, input, h("span", null, label, hint && h("span", { class: "cell-sub", id: `${id}-hint` }, hint))));
  return { name, el, input, get value() { return input.checked; }, set value(next) { input.checked = Boolean(next); }, setError() {} };
}

/** `options`: [{value, label}], or [{label, options}] for a group of them. */
export function selectField({ name, label, options, value, hint, optional, class: cls }) {
  const id = uid("f");
  const input = h("select", { id, name });
  const field = finish(name, input, wrap({ label, hint, control: input, id, optional, class: cls }), {
    setOptions(next, selected) {
      const one = (option) => h("option", { value: option.value }, option.label);
      replace(input, next.map((option) => (option.options ? h("optgroup", { label: option.label }, option.options.map(one)) : one(option))));
      if (selected !== undefined && selected !== null) input.value = String(selected);
    },
  });
  field.setOptions(options, value);
  return field;
}

/** Group of radio buttons or checkboxes. `options`: [{value, label, extra}] */
export function choiceField({ name, legend, options, value, multiple = false, hint, class: cls }) {
  const id = uid("f");
  const error = h("p", { class: "field-error", id: `${id}-error`, hidden: true });
  const chosen = new Set((multiple ? value ?? [] : [value]).map(String));
  const inputs = options.map((option) => h("input", { type: multiple ? "checkbox" : "radio", name: multiple ? name : `${name}-${id}`, value: String(option.value), checked: chosen.has(String(option.value)), id: uid("o") }));
  const el = h("fieldset", { class: ["field", "choices", cls], "aria-describedby": `${id}-error` }, h("legend", null, legend), hint && h("p", { class: "field-hint" }, hint),
    h("div", { class: "choice-list" }, options.map((option, i) => h("label", { class: "check", for: inputs[i].id }, inputs[i], option.extra, h("span", null, option.label)))), error);
  const field = {
    name, el, input: inputs[0] ?? el,
    get value() {
      const values = inputs.filter((input) => input.checked).map((input) => input.value);
      return multiple ? values : values[0] ?? "";
    },
    set value(next) {
      const wanted = new Set((multiple ? next ?? [] : [next]).map(String));
      for (const input of inputs) input.checked = wanted.has(input.value);
    },
    setError(message) {
      error.hidden = !message;
      replace(error, message && [icon("alert", 16), h("span", null, message)]);
    },
  };
  el.addEventListener("change", () => field.setError(null));
  return field;
}

/** The days of the week as buttons that stay pressed. Its value is a list of numbers, Monday is 0. */
export function daysField({ name, legend, value, hint }) {
  const id = uid("d");
  const inputs = DAYS.map((day, i) => h("input", { type: "checkbox", id: `${id}-${i}`, checked: (value ?? []).includes(i), "aria-label": day }));
  const el = h("fieldset", { class: "field choices" }, h("legend", null, legend), hint && h("p", { class: "field-hint" }, hint),
    h("div", { class: "day-chips" }, inputs.map((input, i) => h("label", { for: input.id }, input, h("span", { "aria-hidden": "true" }, DAYS_SHORT[i])))));
  return { name, el, input: inputs[0], get value() { return inputs.flatMap((input, i) => (input.checked ? [i] : [])); }, set value(next) { for (const [i, input] of inputs.entries()) input.checked = (next ?? []).includes(i); }, setError() {} };
}

const snapshot = (fields) => JSON.stringify(fields.map((field) => field.value));

/**
 * `validate(values)` returns {field: message}. `onSubmit(values)` may throw an ApiError: its messages go
 * to the matching fields and everything typed stays. `draftKey` rescues the text if the session ends;
 * `onStale` refreshes the screen behind when the item was deleted or changed by somebody else.
 */
export function createForm({ fields, layout, submitLabel, busyLabel = t("Guardando…"), validate, onSubmit, draftKey, secondary = [], kind = "primary", foot = "form-foot", onStale }) {
  let busy = false;
  const errors = h("div", { class: "form-errors", role: "alert" });
  const submit = button(submitLabel, { type: "submit", kind });
  const savedDraft = draftKey && store.drafts.get(draftKey);
  const initial = snapshot(fields);

  const form = {
    fields,
    submit,
    get busy() { return busy; },
    isDirty: () => snapshot(fields) !== baseline,
    markClean: () => { baseline = snapshot(fields); },
    showErrors(map, message) {
      let first = null;
      const loose = [];
      for (const [name, text] of Object.entries(map ?? {})) {
        const field = fields.find((item) => item.name === name);
        if (field) { field.setError(text); first ??= field; } else loose.push(text);
      }
      const summary = message ?? loose.join(" ");
      replace(errors, summary && notice("bad", summary));
      first?.input.focus();
      return Boolean(first || summary);
    },
    el: null,
  };
  let baseline = initial;

  async function send(event) {
    event.preventDefault();
    if (busy) return;
    replace(errors);
    for (const field of fields) field.setError(null);
    const values = Object.fromEntries(fields.map((field) => [field.name, field.value]));
    const problems = validate?.(values) ?? {};
    if (Object.values(problems).some(Boolean)) {
      form.showErrors(Object.fromEntries(Object.entries(problems).filter(([, text]) => text)));
      return;
    }
    busy = true;
    submit.setAttribute("aria-disabled", "true");
    submit.classList.add("is-busy");
    submit.querySelector(".btn-label").textContent = busyLabel;
    form.el.setAttribute("aria-busy", "true");
    try {
      await onSubmit(values, form);
      if (draftKey) store.drafts.delete(draftKey);
      baseline = snapshot(fields);
    } catch (error) {
      if (error.name !== "ApiError") throw error;
      if (isStale(error)) onStale?.(error);
      const known = Object.keys(error.fields).filter((name) => fields.some((field) => field.name === name));
      if (known.length > 0 && known.length === Object.keys(error.fields).length) form.showErrors(error.fields);
      else form.showErrors(error.fields, error.message);
    } finally {
      busy = false;
      submit.removeAttribute("aria-disabled");
      submit.classList.remove("is-busy");
      submit.querySelector(".btn-label").textContent = submitLabel;
      form.el.removeAttribute("aria-busy");
    }
  }

  form.el = h("form", { class: "form", novalidate: true, on: { submit: send } }, layout ?? fields.map((field) => field.el), errors, h("div", { class: foot }, secondary, submit));
  if (draftKey) rescueWith(form.el, () => { if (form.isDirty()) store.drafts.set(draftKey, Object.fromEntries(fields.filter((field) => field.input.autocomplete !== "new-password").map((field) => [field.name, field.value]))); });
  if (savedDraft) {
    store.drafts.delete(draftKey); // From here it lives in the form: discarding it must be final.
    for (const field of fields) if (field.name in savedDraft) { field.value = savedDraft[field.name]; field.input.dispatchEvent(new Event("change", { bubbles: true })); }
    form.el.prepend(notice("info", t("Recuperamos lo que habías escrito antes de que terminara la sesión.")));
  }
  return form;
}

/** Only what differs, so that an old tab does not put back what somebody else changed. */
export const changesOf = (before, after) => Object.fromEntries(Object.entries(after).filter(([key, value]) => JSON.stringify(before[key] ?? null) !== JSON.stringify(value ?? null)));

export const required = (value, message = t("Falta completar este dato.")) => (value.trim() ? null : message);
export const nameError = (value, max = 120) => required(value) ?? (value.trim().length > max ? t("Puede tener hasta {max} caracteres.", { max }) : null);
export const emailError = (value) => (/^\S+@\S+\.\S+$/.test(value.trim()) ? null : t("Escribí un correo válido, por ejemplo nombre@restaurante.com."));

export function passwordError(value) {
  if ([...value].length < 12) return t("Usá al menos 12 caracteres.");
  if (new TextEncoder().encode(value).length > 72) return t("Es demasiado larga: puede ocupar hasta 72 bytes (las letras con acento cuentan doble).");
  return null;
}

export function integerError(value, min, max) {
  if (!/^\d+$/.test(value.trim())) return t("Escribí un número entero.");
  const n = Number(value);
  return n < min || n > max ? t("Tiene que estar entre {min} y {max}.", { min, max }) : null;
}
