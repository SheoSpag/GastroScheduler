// Notices on this device while the application is closed. Each browser accepts them on its own, and only over https.
import { post } from "./api.js";
import { store } from "./store.js";

/** The account that accepted them here, so that they come back after the session ends and somebody logs in again. */
const KEY = "gs-push";
const saved = () => { try { return localStorage.getItem(KEY); } catch { return null; } };
function save(id) { try { if (id) localStorage.setItem(KEY, String(id)); else localStorage.removeItem(KEY); } catch { /* private mode */ } }

const isIos = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const hasSupport = () => window.isSecureContext && "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
/** off | on | denied (in the browser) | install (an iPhone only allows it from its home screen) | none (it cannot be) */
export async function pushState() {
  if (!store.config.push_key) return "none";
  if (!hasSupport()) return isIos && window.isSecureContext && !navigator.standalone ? "install" : "none";
  if (Notification.permission === "denied") return "denied";
  return saved() === String(store.me.id) && await subscription() ? "on" : "off";
}

const subscription = async () => (await navigator.serviceWorker.getRegistration("/"))?.pushManager.getSubscription() ?? null;
const bytes = (text) => Uint8Array.from(atob(text.replaceAll("-", "+").replaceAll("_", "/")), (letter) => letter.charCodeAt(0));

async function register() {
  await navigator.serviceWorker.register("/sw.js", { scope: "/" });
  const { pushManager } = await navigator.serviceWorker.ready;
  const options = { userVisibleOnly: true, applicationServerKey: bytes(store.config.push_key) };
  let own;
  try { own = await pushManager.subscribe(options); } catch (error) {
    if (error.name !== "InvalidStateError") throw error;
    await (await pushManager.getSubscription())?.unsubscribe(); // it was made with another key of the server
    own = await pushManager.subscribe(options);
  }
  const { endpoint, keys } = own.toJSON();
  await post("/auth/push", { endpoint, public_key: keys.p256dh, secret: keys.auth }, { silent: true });
}

/** Has to be called from a click: the browser asks. It answers the new state. */
export async function turnPushOn() {
  if (await Notification.requestPermission() !== "granted") return Notification.permission === "denied" ? "denied" : "off";
  await register();
  save(store.me.id);
  return "on";
}

export async function turnPushOff() {
  save(null);
  const own = hasSupport() ? await subscription() : null;
  if (!own) return;
  const { endpoint } = own;
  await own.unsubscribe();
  await post("/auth/push/remove", { endpoint }, { silent: true });
}

/** On entering: the server forgets every browser when the sessions end. */
export async function resumePush() {
  if (!store.config.push_key || !hasSupport()) return;
  if (saved() !== String(store.me.id)) {
    // Somebody else logged in here: what is said to the other one is not for them.
    if (saved()) { save(null); await (await subscription())?.unsubscribe(); }
    return;
  }
  if (Notification.permission === "granted") await register();
}
