/* autodebug — script commun (chargé dans <head>, sans defer, pour appliquer le thème avant l'affichage).
   Aucun script en ligne dans les pages (CSP « script-src 'self' ») : tout le comportement est ici. */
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

  var toastTimer = null;
  function toast(message) {
    var el = document.getElementById("toast");
    if (!el) return;
    el.textContent = message;
    el.classList.add("is-visible");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove("is-visible"); }, 1800);
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text);
    }
    // Repli : sélection d'un champ temporaire.
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    return ok ? Promise.resolve() : Promise.reject(new Error("copie impossible"));
  }

  document.addEventListener("DOMContentLoaded", function () {
    var btn = document.getElementById("theme-toggle");
    if (btn) {
      syncButton(btn);
      btn.addEventListener("click", function () {
        var next = root.getAttribute("data-theme") === "light" ? "dark" : "light";
        apply(next);
        try { localStorage.setItem(KEY, next); } catch (e) { /* stockage indisponible */ }
        syncButton(btn);
      });
    }

    // Boutons « copier » : <button data-copy="texte">
    document.addEventListener("click", function (ev) {
      var target = ev.target.closest ? ev.target.closest("[data-copy]") : null;
      if (!target) return;
      copyText(target.getAttribute("data-copy")).then(
        function () { toast("Chemin copié"); },
        function () { toast("Copie impossible : sélectionnez le chemin à la main"); }
      );
    });

    // Un bouton aria-disabled ne doit rien déclencher (il reste focusable pour lire sa raison).
    document.addEventListener("click", function (ev) {
      var t = ev.target.closest ? ev.target.closest('[aria-disabled="true"]') : null;
      if (t) { ev.preventDefault(); ev.stopPropagation(); }
    }, true);

    // Nouvelle analyse : n'afficher que les champs de la source choisie.
    var sources = document.querySelectorAll('input[name="source"]');
    function syncSource() {
      var checked = document.querySelector('input[name="source"]:checked');
      var value = checked ? checked.value : "toy";
      document.querySelectorAll("[data-source-panel]").forEach(function (panel) {
        panel.hidden = panel.getAttribute("data-source-panel") !== value;
      });
    }
    if (sources.length) {
      sources.forEach(function (radio) { radio.addEventListener("change", syncSource); });
      syncSource();
    }

    // Nouvelle analyse : le choix d'un bug jouet pré-remplit l'issue, sauf si elle a été modifiée.
    var caseSelect = document.querySelector("select[data-issue-target]");
    if (caseSelect) {
      var issueBox = document.querySelector(caseSelect.getAttribute("data-issue-target"));
      var edited = false;
      if (issueBox) issueBox.addEventListener("input", function () { edited = true; });
      caseSelect.addEventListener("change", function () {
        var opt = caseSelect.options[caseSelect.selectedIndex];
        if (!issueBox || !opt) return;
        if (edited && !window.confirm("Remplacer l'issue modifiée par celle du bug choisi ?")) return;
        issueBox.value = opt.getAttribute("data-issue") || "";
        edited = false;
      });
    }

    // Échap = Annuler dans un panneau de confirmation ouvert.
    document.addEventListener("keydown", function (ev) {
      if (ev.key !== "Escape") return;
      var cancel = document.querySelector("[data-esc-cancel]");
      if (cancel) { ev.preventDefault(); cancel.click(); }
    });
  });

  // Après Annuler (panneau vidé), rendre le focus au bouton qui l'avait ouvert.
  document.addEventListener("htmx:afterSwap", function (ev) {
    var t = ev.detail && ev.detail.target;
    if (t && t.id === "llama-action" && !t.textContent.trim()) {
      var stop = document.getElementById("btn-stop");
      if (stop) stop.focus();
    }
  });
})();
