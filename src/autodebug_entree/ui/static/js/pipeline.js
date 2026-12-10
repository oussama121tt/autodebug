/* Vue « pipeline » : relit /api/analyse/<id> et affiche les 5 étapes, leur résultat et les phrases.
   Toutes les données viennent du journal d'événements (pipeline_vue.py) : ce script ne fait que
   les mettre en forme. Aucune bibliothèque. */
(function () {
  "use strict";
  var RUN = window.PL_RUN;
  var SYMBOLES = { attente: "○", en_cours: "◌", ok: "✓", echec: "✗", non_lancee: "○" };
  var MOTS = { attente: "en attente", en_cours: "en cours", ok: "terminé", echec: "échec", non_lancee: "non lancée" };
  // Une phrase d'explication pour chaque mot technique affiché.
  var DEFS = {
    "fonctions et classes": "Les blocs de code que l'agent découpe et range pour pouvoir les retrouver.",
    "test": "Un petit programme qui appelle le code et vérifie le résultat attendu.",
    "Juge": "Un second appel au modèle qui vérifie que l'échec du test correspond bien au bug décrit.",
    "indices": "Signaux qui désignent une fonction : texte de l'issue, pile d'appels de l'erreur, lignes exécutées par le test en échec.",
    "Preuve": "Ligne de code citée par le modèle pour appuyer son explication.",
    "Test de reproduction": "Le test écrit à l'étape 2 : il échouait avant le correctif et doit passer après.",
    "Tests existants": "Les tests déjà présents dans le dépôt : ils vérifient que le correctif ne casse rien.",
    "VÉRIFIÉ": "Le correctif fait passer le test de reproduction et tous les tests existants.",
    "NON VÉRIFIÉ": "Sans test de reproduction valide, le correctif ne peut pas être vérifié.",
    "Rejeu": "Les réponses du modèle sont relues dans un journal enregistré ; les tests sont réellement exécutés."
  };
  var derniere = null; // dernière vue reçue (pour les durées qui avancent)
  var minuteur = null;

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function terme(mot, affiche) {
    return '<span class="terme" tabindex="0" data-def="' + esc(DEFS[mot]) + '">' + esc(affiche || mot) + "</span>";
  }
  function sec(x) {
    if (x == null) return "";
    return (x < 10 ? x.toFixed(1) : Math.round(x).toString()).replace(".", ",") + " s";
  }
  function oui(ok, vrai, faux) {
    return ok ? '<span class="ok">' + esc(vrai) + " ✓</span>" : '<span class="ko">' + esc(faux) + " ✗</span>";
  }
  function detail(obj, html) {
    var corps = html || '<pre class="pl-brut">' + esc(JSON.stringify(obj, null, 2)) + "</pre>";
    return '<details class="pl-detail"><summary>Voir le détail</summary>' + corps + "</details>";
  }
  function diffHtml(diff) {
    var lignes = String(diff || "").split("\n").filter(function (l) {
      return l && !l.startsWith("---") && !l.startsWith("+++") && !l.startsWith("@@");
    });
    return '<pre class="pl-diff">' + lignes.map(function (l) {
      var c = l[0] === "-" ? "del" : l[0] === "+" ? "add" : "ctx";
      var marque = c === "del" ? "−" : c === "add" ? "+" : " ";
      return '<span class="' + c + '"><b>' + marque + "</b> " + esc(l.slice(1)) + "</span>";
    }).join("") + "</pre>";
  }

  // ---------- résultat de chaque étape (2 à 4 lignes) ----------

  var RENDU = {
    lire: function (r) {
      return "<p>" + r.fichiers + " fichiers, " + r.symboles + " " + terme("fonctions et classes") + " lus.</p>";
    },
    reproduire: function (r, e) {
      var h = "";
      if (r.code) {
        h += "<p>" + terme("test", "Test") + " écrit" + (r.fichier ? " (" + esc(r.fichier) + ")" : "") + " :</p>";
        h += '<pre class="pl-code">' + esc(r.code) + "</pre>";
      }
      if (r.erreur) h += '<p>Erreur obtenue : <code>' + esc(r.erreur) + "</code></p>";
      var essai = "Essai " + r.essai + " sur " + r.essais_max;
      if (r.serie > 1) essai += " (série " + r.serie + " sur " + r.series_max + ")";
      h += "<p>" + essai + "</p>";
      if (r.ok) h += "<p>" + terme("Juge") + ' : <span class="ok">échoue pour la bonne raison ✓</span></p>';
      else if (e.etat !== "en_cours") h += '<p><span class="ko">Aucun test valide ✗</span> — ' + esc(r.raison) + "</p>";
      else h += "<p>Dernier essai rejeté : " + esc(r.raison) + "</p>";
      var essais = (e.detail && e.detail.essais) || [];
      var d = essais.map(function (x) {
        return "<h4>Essai " + x.attempt + " — " + (x.ok ? "accepté" : "rejeté (" + esc(x.rejet) + ")") + "</h4>" +
          "<p>" + esc(x.raison) + "</p>" + (x.juge ? "<p>Juge : " + esc(x.juge) + "</p>" : "") +
          (x.output ? '<pre class="pl-brut">' + esc(x.output) + "</pre>" : "");
      }).join("");
      return h + detail(null, d);
    },
    trouver: function (r, e) {
      if (!r.candidats.length) return "<p>Aucune fonction suspecte.</p>";
      var h = "<p>Fonctions suspectes, la plus probable en premier" +
        (r.secours ? " (sans test : classement d'après le texte du bug)" : "") + " :</p><ol class=\"pl-suspects\">";
      r.candidats.forEach(function (c, i) {
        var t = esc(c.fichier) + " · " + esc(c.fonction) + " · lignes " + c.debut + "–" + c.fin;
        h += "<li>" + (i === 0 ? "<strong>" + t + "</strong>" : t) + "</li>";
      });
      h += "</ol>";
      if (r.candidats[0]) h += "<p>N° 1 désignée par " + r.candidats[0].indices + " " + terme("indices", r.candidats[0].indices > 1 ? "indices" : "indice") + " sur 3.</p>";
      var d = e.detail || {};
      var tab = '<table class="pl-table"><thead><tr><th>Fonction</th><th>Texte du bug</th><th>Pile d\'appels</th><th>Couverture</th><th>Score</th></tr></thead><tbody>';
      (d.candidats || []).forEach(function (c) {
        var s = c.signals || {};
        function rg(k) { return s[k] && s[k].rank ? "n° " + s[k].rank : "—"; }
        tab += "<tr><td>" + esc(c.file) + " · " + esc(c.symbol) + "</td><td>" + rg("bm25") + "</td><td>" + rg("pile") + "</td><td>" + rg("sbfl") + "</td><td>" + (c.score != null ? c.score.toFixed(4) : "") + "</td></tr>";
      });
      tab += "</tbody></table><p>Tests en échec : " + esc((d.tests_en_echec || []).join(", ") || "aucun") + " · tests réussis : " + esc(d.tests_reussis) + "</p>";
      return h + detail(null, tab);
    },
    expliquer: function (r, e) {
      if (r.erreur) return '<p><span class="ko">Explication impossible ✗</span> — ' + esc(r.erreur) + "</p>";
      var h = '<dl class="pl-cause"><dt>Cause</dt><dd>' + esc(r.cause) + "</dd>" +
        "<dt>Emplacement</dt><dd><code>" + esc(r.fichier) + ":" + esc(r.ligne) + "</code> (" + esc(r.fonction) + ")</dd>";
      if (r.preuve) {
        h += "<dt>" + terme("Preuve") + "</dt><dd><code>" + esc(r.preuve.file) + ":" + esc(r.preuve.line) + "</code> — " + esc(r.preuve.note) +
          (r.nb_preuves > 1 ? " (+ " + (r.nb_preuves - 1) + " autre" + (r.nb_preuves > 2 ? "s" : "") + ")" : "") + "</dd>";
      } else {
        h += "<dt>" + terme("Preuve") + "</dt><dd>aucune citée par le modèle</dd>";
      }
      return h + "</dl>" + detail(e.detail);
    },
    corriger: function (r, e) {
      var h = "";
      if (r.retenu) {
        h += "<p>Correctif " + r.numero + " retenu" + (r.nb_correctifs > 1 ? " (sur " + r.nb_correctifs + " essayés)" : "") + " :</p>";
        r.diff.forEach(function (d) { h += diffHtml(d); });
      } else if (r.nb_correctifs === 0) {
        h += '<p><span class="ko">Aucun correctif écrit ✗</span>' + (r.erreur ? " — " + esc(r.erreur) : "") + "</p>";
      } else if (r.numero) {
        h += "<p>" + (e.etat === "en_cours" ? "Correctif " + r.numero + " essayé" : "Aucun correctif retenu ; dernier essayé : n° " + r.numero) + "</p>";
        r.diff.forEach(function (d) { h += diffHtml(d); });
      } else {
        h += "<p>" + r.nb_correctifs + " correctif" + (r.nb_correctifs > 1 ? "s" : "") + " écrit" + (r.nb_correctifs > 1 ? "s" : "") + ", vérification en cours.</p>";
      }
      if (r.applique === false) h += '<p><span class="ko">Le correctif ne s\'applique pas au code ✗</span></p>';
      else if (r.repro_passe != null) {
        h += "<p>" + terme("Test de reproduction") + " : " + oui(r.repro_passe, "passe", "échoue") + "</p>";
        var n = r.fichiers_tests;
        h += "<p>" + terme("Tests existants") + (n ? " (" + n + " fichier" + (n > 1 ? "s" : "") + ")" : "") + " : " +
          (n === 0 ? "aucun test associé" : oui(r.regression_passe, "passent", "échouent")) + "</p>";
      }
      if (e.etat !== "en_cours" && r.statut) {
        h += '<p class="pl-verdict ' + (r.verifie ? "ok" : "ko") + '">' + terme(r.verifie ? "VÉRIFIÉ" : "NON VÉRIFIÉ") + "</p>";
      }
      var lignes = (r.validations || []).map(function (v) {
        return "<li>Correctif " + v.numero + " (" + esc(v.nom) + ") : " +
          (v.applique === false ? "ne s'applique pas" : "reproduction " + (v.repro ? "passe" : "échoue") + ", tests existants " + (v.regression ? "passent" : "échouent")) + "</li>";
      }).join("");
      return h + detail(null, (lignes ? "<ul>" + lignes + "</ul>" : "") + '<pre class="pl-brut">' + esc(JSON.stringify(e.detail, null, 2)) + "</pre>");
    }
  };

  // ---------- affichage ----------

  function dureeCourante(e) {
    if (e.etat === "en_cours" && e.en_cours_depuis) {
      var t = (Date.now() - new Date(e.en_cours_depuis).getTime()) / 1000;
      return (e.secondes || 0) + Math.max(0, t);
    }
    return e.secondes;
  }

  function majDurees() {
    if (!derniere) return;
    derniere.etapes.forEach(function (e) {
      var li = document.querySelector('.pl-etape[data-cle="' + e.cle + '"]');
      if (li) li.querySelector(".pl-duree").textContent = sec(dureeCourante(e));
    });
  }

  function afficherEtapes(v) {
    v.etapes.forEach(function (e) {
      var li = document.querySelector('.pl-etape[data-cle="' + e.cle + '"]');
      if (!li) return;
      li.setAttribute("data-etat", e.etat);
      li.querySelector(".pl-symbole").textContent = SYMBOLES[e.etat] || "○";
      li.querySelector(".pl-etat-mot").textContent = MOTS[e.etat] || "";
      var zone = li.querySelector(".pl-resultat");
      var html = e.resultat ? RENDU[e.cle](e.resultat, e) : "";
      if (zone.getAttribute("data-html") !== html) {
        var ouverts = Array.prototype.map.call(zone.querySelectorAll("details"), function (d) { return d.open; });
        zone.innerHTML = html;
        zone.setAttribute("data-html", html);
        zone.querySelectorAll("details").forEach(function (d, i) { if (ouverts[i]) d.open = true; });
      }
    });
    var s = document.getElementById("pl-synthese");
    if (v.synthese) {
      s.textContent = v.synthese.texte;
      s.className = "pl-synthese " + (v.synthese.ok ? "ok" : "ko");
      s.hidden = false;
    } else if (v.orpheline) {
      s.textContent = "Analyse interrompue : le journal s'arrête sans événement de fin.";
      s.className = "pl-synthese ko";
      s.hidden = false;
    }
    document.getElementById("pl-arreter").hidden = !v.vivante;
    document.getElementById("pl-pastille").hidden = !v.vivante;
  }

  function afficherPhrases(v) {
    var ph = v.phrases;
    var der = document.getElementById("pl-agent-derniere");
    if (ph.length) {
      var p = ph[ph.length - 1];
      der.innerHTML = '<span class="pl-heure">' + esc(p.heure) + "</span> " + esc(p.texte);
    }
    var liste = document.getElementById("pl-agent-liste");
    if (liste.childElementCount !== ph.length) {
      liste.innerHTML = ph.map(function (p) {
        return '<li><span class="pl-heure">' + esc(p.heure) + "</span> " + esc(p.texte) + "</li>";
      }).join("");
      liste.scrollTop = liste.scrollHeight;
    }
  }

  function charger() {
    fetch("/api/analyse/" + encodeURIComponent(RUN), { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (v) {
        derniere = v;
        afficherEtapes(v);
        afficherPhrases(v);
        majDurees();
        if (v.fini || v.orpheline) { clearInterval(minuteur); minuteur = null; }
      })
      .catch(function () {});
  }

  // ---------- petite fenêtre « Ce que fait l'agent » ----------

  var agent = document.getElementById("pl-agent");
  function ouvrirListe(ouvert) {
    agent.setAttribute("data-ouvert", ouvert ? "1" : "0");
    document.getElementById("pl-agent-liste").hidden = !ouvert;
    document.getElementById("pl-agent-derniere").hidden = ouvert;
    document.getElementById("pl-agent-tout").textContent = ouvert ? "Réduire" : "Tout voir";
    document.getElementById("pl-agent-tout").setAttribute("aria-expanded", ouvert ? "true" : "false");
    var l = document.getElementById("pl-agent-liste");
    l.scrollTop = l.scrollHeight;
  }
  document.getElementById("pl-agent-tout").addEventListener("click", function () {
    ouvrirListe(agent.getAttribute("data-ouvert") !== "1");
  });
  document.getElementById("pl-agent-derniere").addEventListener("click", function () { ouvrirListe(true); });
  document.getElementById("pl-agent-plier").addEventListener("click", function () {
    var corps = document.getElementById("pl-agent-corps");
    corps.hidden = !corps.hidden;
    agent.classList.toggle("plie", corps.hidden);
    this.setAttribute("aria-expanded", corps.hidden ? "false" : "true");
  });
  document.getElementById("pl-arreter").addEventListener("click", function () {
    fetch("/api/analyse/" + encodeURIComponent(RUN) + "/arreter", { method: "POST" });
  });
  if (window.location.hash === "#agent") ouvrirListe(true);

  charger();
  minuteur = setInterval(charger, 700);
  setInterval(majDurees, 250);
})();
