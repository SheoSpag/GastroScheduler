const NS = "http://www.w3.org/2000/svg";

const PATHS = {
  left: ["M15 5l-7 7 7 7"],
  right: ["M9 5l7 7-7 7"],
  plus: ["M12 5v14M5 12h14"],
  close: ["M6 6l12 12M18 6L6 18"],
  check: ["M5 12.5l4.5 4.5L19 7.5"],
  alert: ["M12 4L2.8 19.5h18.4z", "M12 10v4.5M12 17.2v.1"],
  info: ["M12 21a9 9 0 100-18 9 9 0 000 18z", "M12 11v5.5M12 7.8v.1"],
  print: ["M7 9V4h10v5", "M7 17H4.5V9h15v8H17", "M7 14h10v6H7z"],
  lock: ["M6 11h12v9H6z", "M8.5 11V8a3.5 3.5 0 017 0v3"],
  wish: ["M5 5h14v15H5z", "M5 9.5h14M9 3v4M15 3v4M9.5 14.7l1.8 1.8 3.4-3.6"],
  vacation: ["M12 11v9M8 20h8", "M3.5 11a8.5 8.5 0 0117 0z", "M9 11c0-4 1.4-7 3-8.500C13.600 4 15 7 15 11"],
  sick: ["M9 4h6v5h5v6h-5v5H9v-5H4V9h5z"],
  copy: ["M9 9h11v11H9z", "M5.500 15H4V4h11v1.500"],
  search: ["M10.500 17a6.500 6.500 0 100-13 6.500 6.500 0 000 13z", "M15.500 15.500L20.500 20.500"],
  edit: ["M4 20l1-4.500L16 4.500l3.500 3.500L8.500 19z", "M14 6.500l3.500 3.500"],
  trash: ["M4 7h16M9.500 7V4.500h5V7M6 7l1 13h10l1-13M10 11v5.500M14 11v5.500"],
  week: ["M4 6h9M8 12h9M12 18h8"],
  team: ["M9 11a3.500 3.500 0 100-7 3.500 3.500 0 000 7z", "M2.500 20c0-3.600 2.900-6 6.500-6s6.500 2.400 6.500 6", "M15.500 4.500a3.500 3.500 0 010 6.300M18 14.500c2.200.8 3.500 2.800 3.500 5.500"],
  areas: ["M4 4h7v9H4zM13.500 4H20v5h-6.500zM13.500 11.500H20V20h-6.500zM4 15.500h7V20H4z"],
  store: ["M4 10v10h16V10", "M3 10l2-6h14l2 6a3 3 0 01-6 0 3 3 0 01-6 0 3 3 0 01-6 0z", "M10 20v-5h4v5"],
  key: ["M8 19a4.500 4.500 0 100-9 4.500 4.500 0 000 9z", "M11.300 11.300L19.500 3.500M16 7l3 3"],
  user: ["M12 12a4 4 0 100-8 4 4 0 000 8z", "M4.500 20.500c0-4 3.300-6.500 7.500-6.500s7.500 2.500 7.500 6.500"],
  logout: ["M10 4H5v16h5", "M14 8l4 4-4 4M18 12H9.500"],
  eye: ["M2.500 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12z", "M12 15a3 3 0 100-6 3 3 0 000 6z"],
  clock: ["M12 21a9 9 0 100-18 9 9 0 000 18z", "M12 7v5.300l3.500 2"],
};

/** Decorative icon: the accessible name always comes from the text or aria-label around it. */
export function icon(name, size = 20) {
  const svg = document.createElementNS(NS, "svg");
  for (const [key, value] of Object.entries({ viewBox: "0 0 24 24", width: size, height: size, "aria-hidden": "true", focusable: "false", class: "icon" })) svg.setAttribute(key, value);
  for (const d of PATHS[name] ?? []) {
    const path = document.createElementNS(NS, "path");
    path.setAttribute("d", d);
    svg.append(path);
  }
  return svg;
}
