// The language first: the texts of every other module are read when it loads.
import { loadLanguage } from "./i18n.js";

loadLanguage().then(() => import("./main.js"));
