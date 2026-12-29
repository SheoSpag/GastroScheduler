// Each area gets a colour and a two-letter code, so that colour is never the only cue.
const COLOURS = 8;

function codeFor(name, taken) {
  const letters = [...name.normalize("NFD").replace(/\p{Diacritic}/gu, "")].filter((char) => /[\p{L}\p{N}]/u.test(char));
  const first = (letters[0] ?? "?").toUpperCase();
  const options = [...letters.slice(1).map((char) => first + char.toLowerCase()), ...Array.from({ length: 98 }, (_, i) => first + (i + 2))];
  return options.find((code) => !taken.has(code)) ?? first;
}

/** Map of area id -> {tone, code, area}. Areas keep their order by id, so colours are stable across screens. */
export function styleAreas(areas) {
  const taken = new Set();
  return new Map([...areas].sort((a, b) => a.id - b.id).map((area, index) => {
    const code = codeFor(area.name, taken);
    taken.add(code);
    return [area.id, { tone: `tone-${(index % COLOURS) + 1}`, code, area }];
  }));
}

export const NO_AREA = { tone: "tone-0", code: "–", area: null };
