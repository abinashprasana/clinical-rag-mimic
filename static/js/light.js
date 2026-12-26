// Day or evening light. Runs before the page is drawn, so it never flashes.
// Until the lamp is used it follows the device.
(() => {
    "use strict";

    const root = document.documentElement;
    const dark = matchMedia("(prefers-color-scheme: dark)");
    let chosen = null;
    try { chosen = localStorage.getItem("light"); } catch { /* storage is off: follow the device */ }

    function apply() {
        const evening = chosen ? chosen === "evening" : dark.matches;
        if (evening) root.dataset.light = "evening";
        else delete root.dataset.light;
        document.querySelectorAll("[data-lamp]").forEach((lamp) => lamp.setAttribute("aria-pressed", String(evening)));
        document.querySelector('meta[name="theme-color"]')?.setAttribute("content", evening ? "#1D2830" : "#FBFBF6");
    }
    apply();
    dark.addEventListener("change", apply);
    document.addEventListener("DOMContentLoaded", () => {
        apply();
        document.querySelectorAll("[data-lamp]").forEach((lamp) => lamp.addEventListener("click", () => {
            chosen = root.dataset.light === "evening" ? "day" : "evening";
            try { localStorage.setItem("light", chosen); } catch { /* still changes for this page */ }
            apply();
        }));
    });
})();
