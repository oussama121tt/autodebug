/* Vue « pipeline » v3 (maquette docs/ui/maquette_pipeline.html) alimentée par /api/analyse/<id>.
   Toutes les données viennent du journal d'événements, transformé côté serveur (pipeline_vue.py) :
   phrases au passé, chiffres clés, auteur, barres de score, durées. Ce script ne fait que les
   mettre en forme. Aucune bibliothèque. */
(function () {
  "use strict";
  var RUN = window.PL_RUN;
  var CALME = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var DEFS = {
    "fonctions et classes": "Les blocs de code que l'agent découpe et range pour pouvoir les retrouver.",
    "juge": "Un second appel au modèle qui vérifie que l'échec du test correspond bien au bug décrit.",
    "indices": "Signaux qui désignent une fonction : texte de l'issue, pile d'appels de l'erreur, lignes exécutées par le test en échec.",
    "reproduction": "Le test écrit à l'étape 2 : il échouait avant le correctif et doit passer après.",
    "tests existants": "Les tests déjà présents dans le dépôt : ils vérifient que le correctif ne casse rien.",
    "VÉRIFIÉ": "Le correctif fait passer le test de reproduction et tous les tests existants.",
    "NON VÉRIFIÉ": "Sans test de reproduction valide, le correctif ne peut pas être vérifié."
  };
  var derniere = null, minuteur = null, seqTape = null, tapeIv = null, finAffichee = false;

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function terme(mot) {
    return DEFS[mot] ? '<span class="terme" tabindex="0" data-def="' + esc(DEFS[mot]) + '">' + esc(mot) + "</span>" : esc(mot);
  }
  function fmt(x) { return x == null ? "" : x.toFixed(1).replace(".", ",") + " s"; }
  function date(ts) { return ts ? new Date(ts) : null; }

  // ---------- les trois niveaux d'une étape ----------

  function say(r) {
    return '<div class="say">' + r.phrase.map(function (s) {
      return s[1] ? "<em>" + esc(s[0]) + "</em>" : esc(s[0]);
    }).join("") + "</div>";
  }
  function facts(r) {
    if (!r.chiffres.length) return "";
    return '<div class="facts">' + r.chiffres.map(function (f) {
      return '<div class="fact"><b>' + esc(f[0]) + "</b>" + terme(f[1]) + "</div>";
    }).join("") + "</div>";
  }
  function by(r) { return r.auteur ? '<div class="by">✦ ' + esc(r.auteur) + "</div>" : ""; }
  function detail(html) { return "<details><summary>Voir le détail</summary>" + html + "</details>"; }
  function brut(obj) { return '<div class="code">' + esc(JSON.stringify(obj, null, 2)) + "</div>"; }
  function diff(d) {
    var l = String(d || "").split("\n").filter(function (x) {
      return x && !x.startsWith("---") && !x.startsWith("+++") && !x.startsWith("@@");
    });
    return '<div class="code">' + l.map(function (x) {
      if (x[0] === "-") return '<span class="del">− ' + esc(x.slice(1)) + "</span>";
      if (x[0] === "+") return '<span class="add">+ ' + esc(x.slice(1)) + "</span>";
      return '<span class="ctx">  ' + esc(x.slice(1)) + "</span>";
    }).join("") + "</div>";
  }

  var VISUEL = {
    lire: function (r) {
      return detail(brut(r));
    },
    reproduire: function (r, e) {
      var h = "";
      if (r.code) {
        h += '<div class="code">' + esc(r.code) + (r.erreur ? '\n<span class="err">✗ ' + esc(r.erreur) + "</span>" : "") + "</div>";
      }
      var d = ((e.detail && e.detail.essais) || []).map(function (x) {
        return "<h4>Essai " + x.attempt + " — " + (x.ok ? "accepté" : "rejeté (" + esc(x.rejet) + ")") + "</h4><p>" + esc(x.raison) + "</p>" +
          (x.juge ? "<p>Juge : " + esc(x.juge) + "</p>" : "") + (x.output ? '<div class="code">' + esc(x.output) + "</div>" : "");
      }).join("");
      return h + detail(d);
    },
    trouver: function (r, e) {
      var h = '<div class="sus">';
      r.candidats.forEach(function (c, i) {
        var nom = esc(c.fichier) + " · " + esc(c.fonction) + ' <span class="lignes">· lignes ' + c.debut + "–" + c.fin + "</span>";
        var barre = c.largeur == null ? "<span></span>" :
          '<span class="bar" title="score ' + esc(c.score) + '"><i style="width:' + c.largeur + '%"></i></span>';
        h += '<div class="' + (i === 0 ? "first" : "") + '"><span class="num">' + (i + 1) + "</span><span>" + nom + "</span>" + barre + "</div>";
      });
      h += "</div>";
      var d = e.detail || {};
      var t = '<table class="dtab"><thead><tr><th>Fonction</th><th>Texte du bug</th><th>Pile d\'appels</th><th>Couverture</th><th>Score RRF</th></tr></thead><tbody>';
      (d.candidats || []).forEach(function (c) {
        var s = c.signals || {};
        function rg(k) { return s[k] && s[k].rank ? "n° " + s[k].rank : "—"; }
        t += "<tr><td>" + esc(c.symbol) + "</td><td>" + rg("bm25") + "</td><td>" + rg("pile") + "</td><td>" + rg("sbfl") + "</td><td>" + (c.score != null ? c.score.toFixed(4) : "—") + "</td></tr>";
      });
      t += "</tbody></table><p>Tests en échec : " + esc((d.tests_en_echec || []).join(", ") || "aucun") + " · tests réussis : " + esc(d.tests_reussis) + "</p>";
      return h + detail(t);
    },
    expliquer: function (r, e) {
      if (r.erreur) return detail("<p>" + esc(r.erreur) + "</p>");
      var h = '<dl class="cause"><dt>Cause</dt><dd>' + esc(r.cause) + "</dd><dt>Emplacement</dt><dd><code>" + esc(r.fichier) + ":" + esc(r.ligne) + "</code> (" + esc(r.fonction) + ")</dd>";
      h += "<dt>Preuve</dt><dd>" + (r.preuve ? "<code>" + esc(r.preuve.file) + ":" + esc(r.preuve.line) + "</code> — " + esc(r.preuve.note) : "aucune citée par le modèle") + "</dd></dl>";
      return h + detail(brut(e.detail));
    },
    corriger: function (r, e) {
      var h = "";
      r.diff.forEach(function (d) { h += diff(d); });
      if (e.etat !== "en_cours" && r.statut) {
        h += '<div class="verified' + (r.verifie ? "" : " non") + '">' + (r.verifie ? "✓ " + terme("VÉRIFIÉ") : "✗ " + terme("NON VÉRIFIÉ")) + "</div>";
      }
      var l = (r.validations || []).map(function (v) {
        return "<li>Correctif " + v.numero + " (" + esc(v.nom) + ") : " + (v.applique === false ? "ne s'applique pas" :
          "reproduction " + (v.repro ? "passe" : "échoue") + ", tests existants " + (v.regression ? "passent" : "échouent")) + "</li>";
      }).join("");
      return h + detail((l ? "<ul>" + l + "</ul>" : "") + brut(e.detail));
    }
  };

  function contenu(e) {
    var r = e.resume;
    if (r) return say(r) + facts(r) + by(r) + VISUEL[e.cle](e.resultat, e);
    if (e.etat === "en_cours" && e.cle === "reproduire" && e.resultat && !e.resultat.ok) {
      return '<div class="encours">Essai ' + e.resultat.essai + " rejeté : " + esc(e.resultat.raison) + "</div>";
    }
    if (e.etat === "en_cours" && e.cle === "corriger" && e.resultat) {
      return '<div class="encours">' + e.resultat.nb_correctifs + " correctif(s) écrit(s), vérification en cours.</div>";
    }
    return "";
  }

  // ---------- affichage ----------

  var CLASSE = { attente: "", en_cours: "run", ok: "done", echec: "fail", non_lancee: "" };

  function etat(e, i) {
    var c = CLASSE[e.etat];
    var n = $("n" + i), s = $("s" + i), p = $("p" + i), ns = $("ns" + i), b = $("b" + i);
    n.className = "node " + c;
    s.className = "step " + (e.etat === "attente" || e.etat === "non_lancee" ? "" : "on ") + c;
    p.className = "pill " + c;
    if (e.etat === "en_cours") { p.textContent = "◌ en cours"; ns.textContent = "◌ en cours"; b.textContent = i + 1; }
    else if (e.etat === "ok") { p.textContent = "✓ " + fmt(e.secondes); ns.textContent = "✓ terminé · " + fmt(e.secondes); b.textContent = "✓"; }
    else if (e.etat === "echec") { p.textContent = "✗ échec" + (e.secondes != null ? " · " + fmt(e.secondes) : ""); ns.textContent = "✗ échec"; b.textContent = "✗"; }
    else if (e.etat === "non_lancee") { p.textContent = "non lancée"; ns.textContent = "— non lancée"; b.textContent = i + 1; }
    else { p.textContent = "en attente"; ns.textContent = "○ en attente"; b.textContent = i + 1; }
    var zone = $("c" + i), html = contenu(e);
    if (zone.getAttribute("data-html") !== html) {
      var ouverts = Array.prototype.map.call(zone.querySelectorAll("details"), function (d) { return d.open; });
      zone.innerHTML = html;
      zone.setAttribute("data-html", html);
      zone.querySelectorAll("details").forEach(function (d, k) { if (ouverts[k]) d.open = true; });
    }
  }

  function horloge() {
    if (!derniere || !derniere.debut) return;
    var fin = derniere.fin_ts ? date(derniere.fin_ts) : (derniere.orpheline ? null : new Date());
    if (!fin) return;
    $("clock").textContent = fmt(Math.max(0, (fin - date(derniere.debut)) / 1000));
  }

  var CHECK = '<circle cx="32" cy="32" r="30" fill="rgba(52,211,153,.12)" stroke="#34d399" stroke-width="2"/><path d="M19 33l9 9 17-19" fill="none" stroke="#34d399" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>';
  var CROIX = '<circle cx="32" cy="32" r="30" fill="rgba(225,29,46,.12)" stroke="#ff5a66" stroke-width="2"/><path d="M22 22l20 20M42 22l-20 20" fill="none" stroke="#ff5a66" stroke-width="5" stroke-linecap="round"/>';

  function finale(v) {
    if (!v.synthese || finAffichee) return;
    finAffichee = true;
    var s = v.synthese;
    $("final-svg").innerHTML = s.ok ? CHECK : CROIX;
    $("final-titre").textContent = s.ok ? "Bug corrigé et vérifié" :
      s.statut === "arrete" ? "Analyse arrêtée" : s.statut === "erreur" ? "Analyse en erreur" : "Analyse terminée sans correctif vérifié";
    $("final-texte").textContent = s.texte + (v.rejeu ? " · rejeu" : v.modele ? " · " + v.modele : "");
    $("final").classList.add("show");
  }

  // ---------- fenêtre « Ce que fait l'agent » ----------

  function taper(el, texte) {
    clearInterval(tapeIv);
    if (CALME) { el.textContent = texte; return; }
    el.textContent = "";
    var i = 0;
    tapeIv = setInterval(function () { el.textContent = texte.slice(0, ++i); if (i >= texte.length) clearInterval(tapeIv); }, 18);
  }

  function agent(v) {
    var ph = v.phrases;
    $("pulse").className = "pulse" + (v.vivante ? "" : " idle");
    if (ph.length) {
      var p = ph[ph.length - 1];
      if (p.seq !== seqTape) {
        seqTape = p.seq;
        $("ats").textContent = p.heure;
        taper($("amsg"), p.texte);
        var th = $("think");
        if (p.reflexion_s) { th.hidden = false; th.textContent = "A réfléchi pendant " + fmt(p.reflexion_s); }
        else th.hidden = true;
      }
    }
    var hist = $("hist");
    if (hist.childElementCount !== ph.length) {
      hist.innerHTML = ph.slice().reverse().map(function (x) {
        return "<li><span>" + esc(x.heure) + "</span>" + esc(x.texte) +
          (x.reflexion_s ? '<em class="refl">a réfléchi pendant ' + fmt(x.reflexion_s) + "</em>" : "") + "</li>";
      }).join("");
    }
  }

  function afficher(v) {
    derniere = v;
    $("issue").textContent = v.issue_titre ? "« " + v.issue_titre + " »" : "";
    v.etapes.forEach(etat);
    $("bar").style.width = v.progression + "%";
    $("progress").setAttribute("aria-valuenow", v.progression);
    $("ppct").textContent = v.progression + " %";
    if (v.fini) $("pstep").textContent = "Analyse terminée";
    else if (v.orpheline) $("pstep").textContent = "Analyse interrompue : le journal s'arrête sans événement de fin";
    else if (v.etape_courante != null) $("pstep").textContent = "Étape " + (v.etape_courante + 1) + " sur 5 · " + v.etapes[v.etape_courante].titre;
    $("pl-arreter").hidden = !v.vivante;
    agent(v);
    finale(v);
    horloge();
  }

  function charger() {
    fetch("/api/analyse/" + encodeURIComponent(RUN), { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (v) { afficher(v); if (v.fini || v.orpheline) { clearInterval(minuteur); minuteur = null; } })
      .catch(function () {});
  }

  document.querySelectorAll(".node").forEach(function (n) {
    n.addEventListener("click", function () {
      $(n.getAttribute("data-cible")).scrollIntoView({ behavior: CALME ? "auto" : "smooth", block: "center" });
    });
  });
  $("hist-btn").addEventListener("click", function () {
    var a = $("agent"), o = a.classList.toggle("open");
    this.setAttribute("aria-expanded", o ? "true" : "false");
    this.textContent = o ? "Historique ▴" : "Historique ▾";
  });
  $("pl-arreter").addEventListener("click", function () {
    fetch("/api/analyse/" + encodeURIComponent(RUN) + "/arreter", { method: "POST" });
  });
  if (window.location.hash === "#agent") $("hist-btn").click();

  charger();
  minuteur = setInterval(charger, 700);
  setInterval(function () { if (derniere && !derniere.fin_ts) horloge(); }, 100);
})();
