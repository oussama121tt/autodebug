/* autodebug — script commun (chargé dans <head>, sans defer, pour appliquer le thème avant l'affichage). */
(function () {
  "use strict";
  var KEY = "autodebug.theme";
  var root = document.documentElement;

  function stored() {
    try { return localStorage.getItem(KEY); } catch (e) { return null; }
  }
  function apply(theme) {
    root.setAttribute("data-theme", theme === "light" ? "light" : "dark");
  }
  // Sombre par défaut ; la préférence mémorisée l'emporte.
  apply(stored() || "dark");

  function syncButton(btn) {
    var light = root.getAttribute("data-theme") === "light";
    var label = btn.querySelector("[data-theme-label]");
    if (label) label.textContent = light ? "Thème : clair" : "Thème : sombre";
    var action = light ? "Passer au thème sombre" : "Passer au thème clair";
    btn.setAttribute("title", action);
    btn.setAttribute("aria-label", action + " (thème actuel : " + (light ? "clair" : "sombre") + ")");
  }

  document.addEventListener("DOMContentLoaded", function () {
    var btn = document.getElementById("theme-toggle");
    if (!btn) return;
    syncButton(btn);
    btn.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "light" ? "dark" : "light";
      apply(next);
      try { localStorage.setItem(KEY, next); } catch (e) { /* stockage indisponible */ }
      syncButton(btn);
    });
  });
})();
