// Each area gets a colour and a two-letter code, so that colour is never the only cue.
import { fold } from "./format.js";

/** Kitchen blue, service green, bar purple, reception orange; any other area takes the colours that are left. */
const USUAL = [[1, /cocina|parrilla|plancha/], [2, /salon|servicio|moz[oa]|camarer/], [3, /barra|\bbar\b|cocteler/], [4, /recepcion|caja|host|entrada/]];
const OTHERS = [5, 6, 7, 8, 4, 3, 2, 1];

function codeFor(name, taken) {
  const letters = [...name.normalize("NFD").replace(/\p{Diacritic}/gu, "")].filter((char) => /[\p{L}\p{N}]/u.test(char));
  const first = (letters[0] ?? "?").toUpperCase();
  const options = [...letters.slice(1).map((char) => first + char.toLowerCase()), ...Array.from({ length: 98 }, (_, i) => first + (i + 2))];
  return options.find((code) => !taken.has(code)) ?? first;
}

/** Map of area id -> {tone, code, area}. It only depends on the names and ids, so it is the same on every screen. */
export function styleAreas(areas) {
  const codes = new Set();
  const tones = new Map();
  const sorted = [...areas].sort((a, b) => a.id - b.id);
  for (const area of sorted) {
    const tone = USUAL.find(([, words]) => words.test(fold(area.name)))?.[0];
    if (tone && ![...tones.values()].includes(tone)) tones.set(area.id, tone);
  }
  sorted.filter((area) => !tones.has(area.id)).forEach((area, i) => {
    const used = new Set(tones.values());
    tones.set(area.id, OTHERS.find((tone) => !used.has(tone)) ?? OTHERS[i % OTHERS.length]);
  });
  return new Map(sorted.map((area) => {
    const code = codeFor(area.name, codes);
    codes.add(code);
    return [area.id, { tone: `tone-${tones.get(area.id)}`, code, area }];
  }));
}

export const NO_AREA = { tone: "tone-0", code: "–", area: null };
