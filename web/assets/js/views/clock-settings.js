// Ajustes, fichaje: whether the team marks its hours from the telephone, and how it is known that they are at the branch.
import { get, put } from "../api.js";
import { h, replace } from "../dom.js";
import { checkField, createForm, selectField, textField } from "../forms.js";
import { number, t } from "../i18n.js";
import { LocationError, locate } from "../location.js";
import { updateBranches } from "../main.js";
import { store } from "../store.js";
import { button, createLoader, iconButton, notice, redrawKeepingFocus, toast } from "../ui.js";
import { once } from "./portal-account.js";

const RADIUS = [25, 50, 75, 100, 150, 250, 500, 1000];
/** "52.520008, 13.404954", as the maps give it, also with decimal commas. */
export function parsePlace(text) {
  const clean = text.trim().replace(/[()°]/g, "");
  const parts = /^-?\d+,\d+\s*[;,\s]\s*-?\d+,\d+$/.test(clean) ? clean.match(/-?\d+,\d+/g).map((part) => part.replace(",", ".")) : clean.split(/[;,\s]+/);
  if (parts.length !== 2 || parts.some((part) => !/^-?\d+(\.\d+)?$/.test(part))) return null;
  const [latitude, longitude] = parts.map(Number);
  return Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180 ? { latitude, longitude } : null;
}
const placeText = ({ latitude, longitude }) => (latitude === null || latitude === undefined ? "" : `${latitude.toFixed(6)}, ${longitude.toFixed(6)}`);

export function clockSection(content, { signal }) {
  const branchId = store.branchId;
  const load = createLoader(content, { signal, rows: 5 });
  load((abort) => get(`/branch/${branchId}/clock`, { signal: abort }), draw);

  function draw(saved) {
    let networks = [...saved.networks];
    const enabled = checkField({ name: "enabled", label: t("El equipo marca sus horas"), hint: t("Quien tenga acceso a la app ve los botones para marcar la entrada, la pausa y la salida."), value: saved.enabled });
    const place = textField({ name: "place", label: t("Ubicación de la sucursal"), optional: true, value: placeText(saved), placeholder: "52.520008, 13.404954", maxlength: 60, hint: t("Parate en la sucursal y tocá el botón, o pegá las coordenadas que te da el mapa.") });
    const radius = selectField({ name: "radius", label: t("Hasta qué distancia vale"), value: saved.radius, options: [...new Set([...RADIUS, saved.radius])].sort((a, b) => a - b).map((metres) => ({ value: metres, label: t("{n} metros", { n: number(metres) }) })), hint: t("50 metros anda bien en casi todos los locales. Si adentro el teléfono ubica mal, probá con más.") });
    const map = h("p", { class: "small" });
    const drawMap = () => {
      const point = parsePlace(place.value);
      replace(map, point && h("a", { href: `https://www.openstreetmap.org/?mlat=${point.latitude}&mlon=${point.longitude}#map=19/${point.latitude}/${point.longitude}`, target: "_blank", rel: "noopener noreferrer" }, t("Ver ese punto en el mapa")));
    };
    place.input.addEventListener("input", drawMap);
    const here = button(t("Usar mi ubicación"), { iconName: "place", onClick: () => once(here, async () => {
      try {
        const found = await locate();
        place.value = placeText(found);
        place.setError(found.accuracy > 100 ? t("Tu dispositivo no está seguro: puede errar por {n} metros. Fijate en el mapa si el punto está bien, o probá desde un teléfono.", { n: number(Math.round(found.accuracy)) }) : null);
        drawMap();
      } catch (error) {
        if (!(error instanceof LocationError)) throw error;
        place.setError(error.message);
      }
    }) });

    const nets = h("div", { class: "stack" });
    const drawNets = () => redrawKeepingFocus(nets, () => {
      const mine = saved.your_network;
      replace(nets,
        networks.length > 0 ? h("ul", { class: "plain-list" }, networks.map((network) => h("li", { class: "line" }, h("span", { class: "grow" }, h("strong", null, network), network === mine && h("span", { class: "cell-sub" }, t("La que estás usando ahora"))),
          iconButton(t("Quitar la red {name}", { name: network }), "trash", () => { networks = networks.filter((item) => item !== network); drawNets(); })))) : h("p", { class: "muted" }, t("Todavía no hay ninguna red.")),
        mine && !networks.includes(mine) && h("div", null, button(t("Agregar la red de ahora ({name})", { name: mine }), { iconName: "plus", "data-focus-key": "add-network", onClick: () => { networks = [...networks, mine]; drawNets(); } })),
        !mine && h("p", { class: "muted small" }, t("Ahora no se puede reconocer tu red. Abrí la app por su dirección de internet, conectado al wifi de la sucursal.")));
    });
    const netField = { name: "networks", el: nets, input: nets, get value() { return networks; }, set value(next) { networks = next ?? []; }, setError() {} };

    const form = createForm({
      fields: [enabled, place, radius, netField], submitLabel: t("Guardar"),
      layout: [
        enabled.el,
        h("section", { class: "stack form-part" }, h("h2", null, t("Por ubicación")), h("p", { class: "muted" }, t("El teléfono dice dónde está solo cuando alguien marca. No se guarda el lugar, solo que estaba cerca.")), place.el, h("div", { class: "actions" }, here), map, radius.el),
        h("section", { class: "stack form-part" }, h("h2", null, t("Por la red del trabajo")), h("p", { class: "muted" }, t("Quien esté conectado al wifi de la sucursal puede marcar sin dar su ubicación. Agregá la red estando conectado a ese wifi.")), nets,
          notice("info", t("La red se reconoce por su dirección de internet. En muchas conexiones cambia cada tanto, a veces todos los días: si deja de andar, volvé a agregarla. Por eso conviene cargar también la ubicación."))),
      ],
      validate: (values) => ({ place: values.place.trim() && !parsePlace(values.place) ? t("Tienen que ser dos números, por ejemplo 52.520008, 13.404954.") : values.enabled && !values.place.trim() && networks.length === 0 ? t("Cargá la ubicación o agregá una red: si no, nadie puede marcar.") : null }),
      async onSubmit(values) {
        const next = await put(`/branch/${branchId}/clock`, { enabled: values.enabled, radius: Number(values.radius), networks, ...(parsePlace(values.place) ?? { latitude: null, longitude: null }) });
        updateBranches(store.branches.map((branch) => (branch.id === branchId ? { ...branch, clock_enabled: next.enabled } : branch)));
        toast(next.enabled && saved.enabled ? t("Guardado.") : next.enabled ? t("Listo: el equipo ya puede marcar sus horas.") : t("Guardado. El equipo no ve los botones para marcar."));
        saved = next;
      },
    });
    drawNets();
    drawMap();
    replace(content, h("section", { class: "panel is-narrow" }, form.el),
      h("section", { class: "panel is-narrow" }, h("h2", null, t("Cómo funciona")), h("ul", { class: "points" }, [
        t("Se puede marcar desde dos horas antes del turno. Más temprano, o sin turno, lo tenés que aprobar vos. Las horas quedan en Horas, junto a las planificadas."),
        t("Si no anda ni la ubicación ni la red, la persona pide que le aprueben la hora y vos decidís."),
        t("Vos podés corregir o agregar horas a mano. Queda anotado quién lo hizo."),
        t("La ley alemana pide avisarle al equipo qué datos se guardan y para qué. Contales antes de activarlo."),
        t("Si tu empresa tiene un comité de empresa (Betriebsrat), en Alemania tiene que estar de acuerdo antes de activarlo."),
      ].map((text) => h("li", null, text)))));
  }
}
