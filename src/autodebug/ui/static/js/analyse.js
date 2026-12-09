/* autodebug — suivi en direct d'une analyse (écrit à la main, sans extension htmx).

   - EventSource natif sur /analyse/<id>/flux (Server-Sent Events) ;
   - à chaque événement : la vue (frise + cartes) est recalculée côté serveur et remplacée
     (GET /analyse/<id>/vue), au plus toutes les 400 ms ; les lignes de journal sont ajoutées ici ;
   - les cartes ouvertes ou fermées par l'utilisateur le restent après chaque mise à jour ;
   - défilement automatique du journal désactivable ; annonces discrètes pour les lecteurs d'écran.
*/
(function () {
  "use strict";

  function highlight(root) {
    if (!window.hljs) return;
    (root || document).querySelectorAll('pre code[class*="language-"]:not(.hljs)').forEach(function (el) {
      window.hljs.highlightElement(el);
    });
  }

  function two(n) { return (n < 10 ? "0" : "") + n; }
  function clock(ts) {
    var d = ts ? new Date(ts) : new Date();
    if (isNaN(d.getTime())) d = new Date();
    return two(d.getHours()) + ":" + two(d.getMinutes()) + ":" + two(d.getSeconds());
  }

  var STEP_LABELS = {
    lire: "Lire", indexer: "Indexer", reproduire: "Reproduire", localiser: "Localiser",
    expliquer: "Expliquer", generer: "Générer", valider: "Valider", choisir: "Choisir"
  };

  document.addEventListener("DOMContentLoaded", function () {
    highlight(document);
    var root = document.querySelector("[data-run]");
    if (!root) return;
    var runId = root.getAttribute("data-run");
    var userChoice = {};  // carte -> ouverte (true) / fermée (false), choix de l'utilisateur

    // Mémorise les ouvertures / fermetures faites par l'utilisateur (« toggle » ne remonte pas).
    document.addEventListener("toggle", function (ev) {
      var card = ev.target;
      if (card.matches && card.matches("details[data-card]") && card.dataset.restoring !== "1") {
        userChoice[card.getAttribute("data-card")] = card.open;
      }
    }, true);

    document.addEventListener("htmx:afterSwap", function (ev) {
      var t = ev.detail && ev.detail.target;
      if (!t || t.id !== "run-view") return;
      var view = document.getElementById("run-view");
      if (!view) return;
      view.querySelectorAll("details[data-card]").forEach(function (card) {
        var key = card.getAttribute("data-card");
        if (Object.prototype.hasOwnProperty.call(userChoice, key) && card.open !== userChoice[key]) {
          card.dataset.restoring = "1";
          card.open = userChoice[key];
          setTimeout(function () { delete card.dataset.restoring; }, 0);
        }
      });
      highlight(view);
    });

    if (root.getAttribute("data-live") !== "oui" || !window.EventSource) return;

    var logBox = document.getElementById("log-lines");
    var logCount = document.getElementById("log-count");
    var autoscroll = document.getElementById("log-autoscroll");
    var announcer = document.getElementById("run-announcer");
    if (logBox && autoscroll && autoscroll.checked) logBox.scrollTop = logBox.scrollHeight;

    var pending = null;
    function refresh() {
      pending = null;
      if (window.htmx) {
        window.htmx.ajax("GET", "/analyse/" + runId + "/vue", { target: "#run-view", swap: "outerHTML" });
      }
    }
    function scheduleRefresh() { if (!pending) pending = setTimeout(refresh, 400); }

    function appendLog(text, ts) {
      if (!logBox) return;
      logBox.appendChild(document.createTextNode(clock(ts) + "  " + text + "\n"));
      if (logCount) logCount.textContent = String(parseInt(logCount.textContent || "0", 10) + 1);
      if (autoscroll && autoscroll.checked) logBox.scrollTop = logBox.scrollHeight;
    }
    function announce(text) { if (announcer) announcer.textContent = text; }

    var last = root.getAttribute("data-last-seq") || "0";
    var source = new EventSource("/analyse/" + runId + "/flux?depuis=" + encodeURIComponent(last));

    source.onmessage = function (msg) {
      var ev;
      try { ev = JSON.parse(msg.data); } catch (e) { return; }
      if (ev.kind === "log" && ev.text) appendLog(ev.text, ev.ts);
      if (ev.kind === "step_start" && STEP_LABELS[ev.ui_step]) announce("Étape " + STEP_LABELS[ev.ui_step] + " en cours");
      if (ev.kind === "step_end" && STEP_LABELS[ev.ui_step]) announce("Étape " + STEP_LABELS[ev.ui_step] + " terminée");
      if (ev.kind === "run_end") announce("Analyse finie");
      scheduleRefresh();
    };
    source.addEventListener("fin", function () {
      source.close();
      if (pending) { clearTimeout(pending); }
      refresh();
      root.setAttribute("data-live", "non");
    });
    source.onerror = function () {
      // Reconnexion automatique d'EventSource (reprend au dernier id reçu).
    };
  });
})();
