// What was just read from the API. The screen and the bell need almost the same, and so does the next screen:
// for some seconds they share one answer. Any change made here, or its error, throws everything away.
const FRESH = 10 * 1000;
let kept = [];

export const forgetRecent = () => { kept = []; };

/**
 * The answer of `read()`, or one from a moment ago with the same key that covers from `from` to `to` (two dates or
 * nothing). Whoever leaves stops waiting, but the request goes on for the others. Nobody may change what it returns.
 */
export function share({ key, from = "", to = "", read, signal }) {
  kept = kept.filter((item) => !item.at || Date.now() - item.at < FRESH);
  let item = kept.find((one) => one.key === key && one.from <= from && one.to >= to);
  if (!item) {
    item = { key, from, to, at: null, answer: read() };
    kept.push(item);
    item.answer.then(() => { item.at = Date.now(); }, () => { kept = kept.filter((one) => one !== item); });
  }
  return untilAbort(item.answer, signal);
}

/** The last day that is already known, or on its way, going on from `day` without gaps in one answer. Null if there is none. */
export function knownUntil(key, day) {
  const ends = kept.filter((item) => item.key === key && item.from <= day && item.to >= day && (!item.at || Date.now() - item.at < FRESH)).map((item) => item.to);
  return ends.length > 0 ? ends.sort().at(-1) : null;
}
/** The first day after `day` from which something is known. */
export function knownAfter(key, day) {
  const starts = kept.filter((item) => item.key === key && item.from > day && (!item.at || Date.now() - item.at < FRESH)).map((item) => item.from);
  return starts.length > 0 ? starts.sort()[0] : null;
}

function untilAbort(answer, signal) {
  if (!signal) return answer;
  return new Promise((resolve, reject) => {
    const leave = () => reject(new DOMException("Aborted", "AbortError"));
    if (signal.aborted) return leave();
    signal.addEventListener("abort", leave, { once: true });
    answer.then(resolve, reject).finally(() => signal.removeEventListener("abort", leave));
  });
}
