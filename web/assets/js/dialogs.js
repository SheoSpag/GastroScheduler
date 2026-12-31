// Native <dialog>: focus trap, Esc and inert background come from the browser; focus goes back to the opener.
import { h, uid } from "./dom.js";
import { t } from "./i18n.js";
import { isStale } from "./api.js";
import { button, iconButton, notice } from "./ui.js";

const open = new Set();
/** The second click of a double click lands on the dialog that the first one opened. */
const SETTLE_MS = 400;

/** On logout or navigation nothing of the previous screen may stay open. */
export function closeAllDialogs() {
  for (const dialog of [...open].reverse()) dialog.close({ force: true });
}

const askDiscard = () => confirmDialog({ title: t("¿Descartar los cambios?"), message: t("Lo que escribiste todavía no se guardó."), confirmLabel: t("Descartar"), cancelLabel: t("Seguir editando"), danger: true });

/** For the router: what to ask before leaving with dialogs open. */
export function dialogGuard() {
  const dialogs = [...open];
  if (dialogs.some((dialog) => dialog.isBusy())) return async () => false;
  if (!dialogs.some((dialog) => dialog.isDirty())) return null;
  return async () => {
    const discard = await askDiscard();
    if (discard) closeAllDialogs();
    return discard;
  };
}

// Chrome closes a dialog on the second Esc without asking anybody, so Esc never reaches it.
document.addEventListener("keydown", (event) => {
  const top = [...open].at(-1);
  if (event.key !== "Escape" || event.isComposing || !top) return;
  event.preventDefault();
  if (!event.repeat) top.tryClose();
});

function returnFocus(opener) {
  if (document.querySelector("dialog[open]") && !opener?.closest?.("dialog[open]")) return;
  const key = opener?.dataset?.focusKey;
  const target = opener?.isConnected && !opener.disabled ? opener : key && document.querySelector(`[data-focus-key="${CSS.escape(key)}"]`);
  (target || document.querySelector("main h1"))?.focus();
}

/**
 * `isDirty` protects typed text: Esc, the cross and the backdrop ask before discarding it.
 * `isBusy` blocks closing while something is being saved.
 */
export function openDialog({ title, body, size = "m", isDirty = () => false, isBusy = () => false, onClose, focus }) {
  const opener = document.activeElement;
  const titleId = uid("dialog-title");
  const openedAt = performance.now();
  const settling = () => performance.now() - openedAt < SETTLE_MS;
  let asking = false;
  let allowed = false;

  const api = {
    el: null, isBusy, isDirty,
    close({ force = false } = {}) {
      if (!force && isBusy()) return;
      allowed = true;
      open.delete(api);
      api.el.close();
    },
    async tryClose() {
      if (isBusy() || asking) return;
      if (isDirty()) {
        asking = true;
        const discard = await askDiscard();
        asking = false;
        if (!discard) return;
      }
      api.close();
    },
  };

  api.el = h("dialog", { class: `dialog dialog-${size}`, "aria-labelledby": titleId },
    h("div", { class: "dialog-frame" },
      h("header", { class: "dialog-head" }, h("h2", { id: titleId, tabIndex: -1 }, title), iconButton(t("Cerrar"), "close", () => api.tryClose())),
      h("div", { class: "dialog-body" }, body)));

  api.el.addEventListener("cancel", (event) => { event.preventDefault(); api.tryClose(); });
  api.el.addEventListener("pointerdown", (event) => { if (event.target === api.el && !settling()) api.tryClose(); });
  api.el.addEventListener("click", (event) => { if (event.detail > 1 && settling()) { event.preventDefault(); event.stopPropagation(); } }, true);
  api.el.addEventListener("close", () => {
    // Closed by the browser (the back gesture on Android insists) with something to lose: open again.
    if (!allowed && (isBusy() || isDirty())) return void api.el.showModal();
    open.delete(api);
    api.el.remove();
    onClose?.();
    returnFocus(opener);
  });

  document.body.append(api.el);
  open.add(api);
  api.el.showModal();
  (focus?.() ?? api.el.querySelector("[data-autofocus]") ?? api.el.querySelector("h2")).focus();
  return api;
}

/**
 * Resolves to true once confirmed (and once `action` has succeeded, if given); errors of `action`
 * are shown inside, so that nothing is lost. `acknowledge` adds a checkbox for the heaviest deletions.
 */
export function confirmDialog({ title, message, points = [], confirmLabel, busyLabel = t("Un momento…"), cancelLabel = t("Cancelar"), danger = false, acknowledge, action, onStale }) {
  return new Promise((resolve) => {
    let busy = false;
    let done = false;
    const errors = h("div", { "aria-live": "assertive" });
    const check = acknowledge && h("input", { type: "checkbox", id: uid("ack") });
    const accept = button(confirmLabel, { kind: danger ? "danger" : "primary", onClick: run });
    const cancel = button(cancelLabel, { onClick: () => dialog.close() , "data-autofocus": true });

    async function run() {
      if (busy) return;
      errors.replaceChildren();
      if (check && !check.checked) {
        errors.append(notice("bad", t("Marcá la casilla para confirmar.")));
        check.focus();
        return;
      }
      if (action) {
        busy = true;
        accept.setAttribute("aria-disabled", "true");
        accept.querySelector(".btn-label").textContent = busyLabel;
        try {
          await action();
        } catch (error) {
          if (error.name !== "ApiError") throw error;
          errors.append(notice("bad", error.message));
          if (isStale(error)) onStale?.(error);
          return;
        } finally {
          busy = false;
          accept.removeAttribute("aria-disabled");
          accept.querySelector(".btn-label").textContent = confirmLabel;
        }
      }
      done = true;
      dialog.close();
    }

    const dialog = openDialog({
      title, size: "s", isBusy: () => busy, onClose: () => resolve(done),
      body: [
        message && h("p", null, message),
        points.length > 0 && h("ul", { class: "points" }, points.map((point) => h("li", null, point))),
        check && h("label", { class: "check", for: check.id }, check, h("span", null, acknowledge)),
        errors,
        h("div", { class: "dialog-foot" }, cancel, accept),
      ],
    });
  });
}
