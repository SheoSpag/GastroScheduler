/** Text for a Retry-After header in seconds. */
export function minutesOfRetry(retryAfter) {
  const seconds = Number(retryAfter);
  if (!Number.isFinite(seconds) || seconds <= 0) return "en unos minutos";
  if (seconds < 60) return `en ${Math.ceil(seconds)} segundos`;
  const minutes = Math.ceil(seconds / 60);
  return minutes === 1 ? "en un minuto" : `en ${minutes} minutos`;
}
