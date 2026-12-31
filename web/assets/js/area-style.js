// Each area gets a colour and an emoji, so that colour is never the only cue. The emoji comes from its name,
// in Spanish, German, English, Italian or Turkish, until somebody chooses another one.
import { fold } from "./format.js";
import { t } from "./i18n.js";

/** Kitchen blue, service green, bar purple, reception orange; any other area takes the colours that are left. */
const USUAL = [[1, /cocina|parrilla|plancha|kuche|kueche|kitchen|cucina|mutfak/], [2, /salon|servic|moz[oa]|camarer|gastraum|\bsala\b|\bfloor\b|\bservis|garson/], [3, /barra|\bbar\b|cocteler|theke/], [4, /recepcion|caja|host|entrada|empfang|kasse|reception|\btill\b|cassa|accoglien|\bkasa\b|resepsiyon/]];
const OTHERS = [5, 6, 7, 8, 4, 3, 2, 1];

/** What the area makes goes before the place: a salad bar is salads and a "Spülküche" is dishes. The first match wins. */
const PICTURES = [
  ["🥗", t("Ensaladas"), /ensalad|salad|salat|insalat|verdur|gemue?s|vegetabl|garde.?manger|cocina fria|kalte ku|cold kitchen|cucina fredda|antipast|vorspeis|starters|\bentradas\b|\bsalata|soguk mutfak/],
  ["🍕", t("Pizza"), /pizz/],
  ["🍝", t("Pasta"), /\bpastas?\b|pasta(kue?ch|stat|koch)|fideo|nudel|noodle|spaghet|\bprimi\b|makarna/],
  ["🍣", t("Sushi"), /sushi/],
  ["🍔", t("Hamburguesas"), /hamburg|burger/],
  ["🌮", t("Tacos"), /\btacos?\b|taquer|mexican|mexikan/],
  ["🥪", t("Sándwiches"), /sandwich|sanguch|bocadill|\bpanin|brotchen|broetchen/],
  ["🍟", t("Frituras"), /\bfrit|freidor|\bfry|fries|\bfrier/],
  ["🥩", t("Parrilla y carnes"), /parrill|\basad|carne|fleisch|\bmeat|grill|brasa|griglia|steak|metzger|izgara|mangal|\bet\b/],
  ["🍗", t("Pollo"), /pollo|chicken|hahnch|haehnch|tavuk/],
  ["🐟", t("Pescados"), /pescad|marisc|fisch|\bfish|seafood|meeresfru|\bpesce|\bbalik/],
  ["🍲", t("Sopas y guisos"), /\bsopa|suppe|\bsoup|zupp|guiso|eintopf|\bstew|corba/],
  ["🥐", t("Desayunos"), /desayun|fru(e)?hstu|breakfast|colazion|brunch|merienda|kahvalti/],
  ["🍰", t("Postres"), /postre|pasteler|reposter|dulces|dessert|nachtisch|kuchen(theke|bar|buf)|kondito|pastry|patisser|pasticc|\bdolc|\bcake|\btatli/],
  ["🍨", t("Heladería"), /helad|gelat|\beis\b|eisdiel|eistheke|ice.?cream|dondurma/],
  ["🥖", t("Panadería"), /panader|\bpan(es)?\b|backer|baecker|backstube|\bbaker|\bbread|\bbrot|panett|panific|ekmek|pastane/],
  ["☕", t("Cafetería"), /\bcafe|\bcaff|coffee|kaffee|barist|\bte\b|\btee\b|\btea\b|kahve|\bkafe\b|\bcay\b/],
  ["🍺", t("Cervezas"), /cervez|\bbier(?!garten)|\bbeer|birra|birre|zapf|\btaps?\b|\bbira\b/],
  ["🍷", t("Vinos"), /\bvinos?\b|\bvini\b|\bwein|\bwine|sommel|enotec|vinote|\bsarap/],
  ["🍸", t("Barra"), /\bbarras?\b|\bbar\b|\bbars\b|coctel|cocktail|tragos|barman|bartend|barra|theke|tresen|bebida|getrank|getraenk|drink|beverage|bevand|schank|icecek|barmen/],
  ["🧽", t("Lavado"), /spue?l|lavad|lavap|lavast|lavagg|lavand|\bbacha|vajilla|platos|abwasch|dish|geschirr|\bwash|fregad|steward|bulasik/],
  ["🧹", t("Limpieza"), /limpieza|reinig|\bputz|clean|puliz|\baseo|temizlik/],
  ["📋", t("Encargados"), /gerenc|manage|encargad|administr|oficina|buero|\bburo|\boffice|leitung|leiter|direzion|direccion|supervis|jefes?\b(?! de cocina)|yonetim|mudur/],
  ["🛎️", t("Recepción"), /recepc|rezept|empfang|\bhost|reception|receptn|accoglien|anfitri|\bentrada\b|resepsiyon|karsilama/],
  ["🧾", t("Caja"), /\bcajas?\b|cajer|kasse|kassier|cashier|\bcassa|cassier|\bkasa\b|kasiyer/],
  ["🛵", t("Envíos"), /deliver|repart|envios?\b|liefer|consegn|rider|teslimat|kurye/],
  ["🥡", t("Para llevar"), /take.?a?.?way|to.?go\b|para llevar|abhol|mitnehm|asporto|mostrador|paket|gel.?al/],
  ["📦", t("Depósito"), /deposito|almacen|\blager|storage|\bstock|magazzin|despensa|bodega|\bdepo\b/],
  ["⛱️", t("Terraza"), /terraz|terrass|terrace|\bpatio|jardin|garten|garden|giardin|vereda|playa|\bteras|bahce/],
  ["🎉", t("Eventos"), /event|catering|bankett|banquet|banchett|fiesta|etkinlik|dugun/],
  ["🔥", t("Horno"), /\bhorno|\bofen|\boven|\bforno|\bfirin/],
  ["🔪", t("Preparación"), /prepar|produc|\bprep\b|vorbereit|mise en|hazirlik/],
  ["🪑", t("Salón"), /salon|\bsala\b|\bsaal|comedor|dining|gastraum|restaurante?\b/],
  ["🤵", t("Servicio de mesas"), /servic|servizi|moz[oa]|camarer|kellner|waite?r|cameri|meser[oa]|runner|commis|\bservis|garson/],
  ["🍳", t("Cocina"), /cocin|kue?che|kitchen|cucin|\bkoch|\bchef|\bcook|cuoc|plancha|mutfak|\basci/],
];
const OTHER = ["🍽️", t("Otra área")];

/** The ones that can be chosen by hand: [emoji, name]. */
export const EMOJIS = [...PICTURES.map(([emoji, name]) => [emoji, name]), OTHER];

/** "Ensaladas" -> 🥗. Capitals and accents do not matter, and "Spüle" is the same as "Spuele". */
export function emojiFor(name) {
  const text = fold(name).replaceAll("ß", "ss").trim();
  return PICTURES.find(([, , words]) => words.test(text))?.[0] ?? OTHER[0];
}

/**
 * Map of area id -> {tone, emoji, turn, area}. It only depends on the areas, so it is the same on every screen.
 * `turn` numbers the areas that share an emoji: 🍳1 and 🍳2. Alone, it is null.
 */
export function styleAreas(areas) {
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
  const emojis = new Map(sorted.map((area) => [area.id, area.emoji ?? emojiFor(area.name)]));
  return new Map(sorted.map((area) => {
    const emoji = emojis.get(area.id);
    const alike = sorted.filter((other) => emojis.get(other.id) === emoji);
    return [area.id, { tone: `tone-${tones.get(area.id)}`, emoji, turn: alike.length > 1 ? alike.indexOf(area) + 1 : null, area }];
  }));
}

export const NO_AREA = { tone: "tone-0", emoji: "–", turn: null, area: null };
