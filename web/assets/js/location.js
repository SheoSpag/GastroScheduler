// Where this device is, only when somebody asks to say it. Nothing is kept.
import { t } from "./i18n.js";

const GOOD = 35; // metres: better than this is not worth waiting for
const PATIENCE_MS = 12_000;

/** What went wrong, in words for whoever is trying to start working. */
export class LocationError extends Error {
  constructor(message) { super(message); this.name = "LocationError"; }
}

/** The best position that the device finds in some seconds: {latitude, longitude, accuracy}. */
export function locate() {
  return new Promise((resolve, reject) => {
    if (!window.isSecureContext || !navigator.geolocation) return reject(new LocationError(t("Este navegador no puede decir dónde está. Probá abrir la app con la dirección que empieza con https.")));
    let best = null;
    const finish = (error) => {
      clearTimeout(timer);
      navigator.geolocation.clearWatch(watch);
      if (best) resolve(best); else reject(error);
    };
    const failed = ({ code }) => new LocationError(code === 1 ? t("El navegador no tiene permiso para ver tu ubicación. Activalo en los ajustes del teléfono y probá de nuevo.") : t("No pudimos saber dónde estás. Fijate que la ubicación del teléfono esté encendida."));
    const timer = setTimeout(() => finish(failed({ code: 3 })), PATIENCE_MS);
    const watch = navigator.geolocation.watchPosition(({ coords }) => {
      if (!best || coords.accuracy < best.accuracy) best = { latitude: coords.latitude, longitude: coords.longitude, accuracy: Math.min(coords.accuracy, 1_000_000) };
      if (best.accuracy <= GOOD) finish();
    }, (error) => { if (error.code === 1 || !best) finish(failed(error)); }, { enableHighAccuracy: true, maximumAge: 0, timeout: PATIENCE_MS });
  });
}
