/* Page « Nouvelle analyse » de la vue pipeline : affiche les bons champs, puis lance l'analyse. */
(function () {
  "use strict";
  var form = document.getElementById("pl-form");
  var caseSel = document.getElementById("case");
  var issue = document.getElementById("issue");
  var journal = document.getElementById("journal");
  var vide = document.getElementById("journal-vide");
  var erreur = document.getElementById("pl-erreur");

  function val(name) {
    var x = form.querySelector('input[name="' + name + '"]:checked');
    return x ? x.value : "";
  }

  function remplirJournaux() {
    var liste = (window.PL_JOURNAUX || {})[caseSel.value] || [];
    journal.innerHTML = "";
    liste.forEach(function (j) {
      var o = document.createElement("option");
      o.value = j.cle;
      o.textContent = j.libelle;
      journal.appendChild(o);
    });
    vide.hidden = liste.length > 0;
  }

  function maj() {
    var source = val("source"), mode = val("mode");
    form.querySelectorAll("[data-panneau]").forEach(function (el) {
      var p = el.getAttribute("data-panneau");
      if (p === "toy") el.hidden = source !== "toy";
      else if (p === "local") el.hidden = source !== "local";
      else if (p === "rejeu") el.hidden = !(source === "toy" && mode === "rejeu");
      else if (p === "issue") el.hidden = source === "toy" && mode === "rejeu";
    });
  }

  caseSel.addEventListener("change", function () {
    var opt = caseSel.options[caseSel.selectedIndex];
    issue.value = opt.getAttribute("data-issue") || "";
    remplirJournaux();
  });
  form.addEventListener("change", maj);
  form.addEventListener("submit", function (ev) {
    ev.preventDefault();
    erreur.hidden = true;
    var corps = {
      source: val("source"), mode: val("mode"), case: caseSel.value,
      journal: journal.value, path: document.getElementById("path").value, issue: issue.value
    };
    fetch("/api/lancer", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corps)
    }).then(function (r) { return r.json(); }).then(function (d) {
      if (d.url) { window.location.href = d.url; return; }
      erreur.textContent = d.erreur || "Lancement impossible.";
      erreur.hidden = false;
    }).catch(function () {
      erreur.textContent = "Le serveur ne répond pas.";
      erreur.hidden = false;
    });
  });
  remplirJournaux();
  maj();
})();
