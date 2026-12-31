// Classic script that the server writes inside the page: sets the theme before the first paint.
(function () {
  const KEY = "gs-theme";
  const system = window.matchMedia("(prefers-color-scheme: dark)");

  function preference() {
    try {
      const saved = localStorage.getItem(KEY);
      return saved === "light" || saved === "dark" ? saved : "system";
    } catch {
      return "system";
    }
  }

  function apply() {
    const choice = preference();
    document.documentElement.dataset.theme = choice === "system" ? (system.matches ? "dark" : "light") : choice;
  }

  window.gsTheme = {
    get: preference,
    set(choice) {
      try {
        if (choice === "system") localStorage.removeItem(KEY);
        else localStorage.setItem(KEY, choice);
      } catch { /* private mode: the choice lasts until the page is closed */ }
      apply();
      if (choice !== "system") document.documentElement.dataset.theme = choice;
    },
  };

  system.addEventListener("change", apply);
  apply();
})();
