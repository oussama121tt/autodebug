/* Bascule des champs selon la source choisie (fichier séparé : CSP sans script en ligne). */
(function () {
  "use strict";
  function sync() {
    var checked = document.querySelector('input[name="source"]:checked');
    var value = checked ? checked.value : "toy";
    document.querySelectorAll("[data-source-panel]").forEach(function (panel) {
      panel.hidden = panel.getAttribute("data-source-panel") !== value;
    });
  }
  document.addEventListener("DOMContentLoaded", sync);
})();
