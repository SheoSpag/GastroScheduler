import { t } from "./i18n.js";
/** Text for a Retry-After header in seconds. */
export function minutesOfRetry(retryAfter) {
  const seconds = Number(retryAfter);
  if (!Number.isFinite(seconds) || seconds <= 0) return t("en unos minutos");
  if (seconds < 60) return t("en {math} segundos", { math: Math.ceil(seconds) });
  const minutes = Math.ceil(seconds / 60);
  return minutes === 1 ? t("en un minuto") : t("en {minutes} minutos", { minutes });
}
