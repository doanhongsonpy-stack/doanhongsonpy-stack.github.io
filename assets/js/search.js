(function () {
  "use strict";

  var cachedArticles = null;
  var loadingPromise = null;

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatLabel(sub) {
    var map = {
      "dogs": "Dogs",
      "cats": "Cats",
      "pet-alerts": "Pet Alerts",
      "home-cleaning": "Home & Cleaning",
      "kitchen": "Kitchen",
      "wildlife": "Wildlife",
      "eco": "Eco Living",
      "lifestyle": "Lifestyle",
      "readiness": "Readiness",
      "world-news": "World & U.S."
    };
    return map[sub] || "Dispatch";
  }

  function loadIndex() {
    if (cachedArticles) return Promise.resolve(cachedArticles);
    if (loadingPromise) return loadingPromise;
    loadingPromise = fetch("/data/news.json", { cache: "no-store" })
      .then(function (r) {
        if (!r.ok) return [];
        return r.json();
      })
      .then(function (data) {
        cachedArticles = (data && Array.isArray(data.articles) && data.articles) || [];
        return cachedArticles;
      })
      .catch(function () {
        return [];
      });
    return loadingPromise;
  }

  function toRelUrl(fullUrl) {
    try {
      return new URL(fullUrl).pathname;
    } catch (_) {
      return fullUrl || "/";
    }
  }

  function renderResults(box, matches, query) {
    if (!query || query.length < 2) {
      box.innerHTML = "";
      box.hidden = true;
      return;
    }
    if (!matches.length) {
      box.innerHTML = '<div class="search-empty">No matching dispatches found.</div>';
      box.hidden = false;
      return;
    }
    box.innerHTML = matches
      .slice(0, 6)
      .map(function (art) {
        var href = escapeHtml(toRelUrl(art.url));
        var label = escapeHtml(formatLabel(art.sub_category));
        var title = escapeHtml(art.title);
        return (
          '<a class="search-result-item" href="' +
          href +
          '">' +
          '<span class="search-result-cat">' +
          label +
          "</span>" +
          '<span class="search-result-title">' +
          title +
          "</span>" +
          "</a>"
        );
      })
      .join("");
    box.hidden = false;
  }

  function runQuery(box, rawQuery) {
    var q = String(rawQuery || "").trim().toLowerCase();
    if (q.length < 2) {
      renderResults(box, [], q);
      return;
    }
    loadIndex().then(function (articles) {
      var matches = articles.filter(function (a) {
        var hay = (
          String(a.title || "") +
          " " +
          String(a.excerpt || "") +
          " " +
          String(a.sub_category || "")
        ).toLowerCase();
        return hay.indexOf(q) !== -1;
      });
      renderResults(box, matches, q);
    });
  }

  function initSearch() {
    var input = document.getElementById("site-search-input");
    var box = document.getElementById("site-search-results");
    if (!input || !box) return;

    input.addEventListener("focus", function () {
      loadIndex();
    });

    input.addEventListener("input", function () {
      runQuery(box, input.value);
    });

    input.addEventListener("keydown", function (e) {
      if (e.key === "Escape") {
        box.hidden = true;
        input.blur();
      } else if (e.key === "Enter" && !box.hidden) {
        var firstItem = box.querySelector(".search-result-item");
        if (firstItem && firstItem.getAttribute("href")) {
          e.preventDefault();
          window.location.href = firstItem.getAttribute("href");
        }
      }
    });

    document.addEventListener("click", function (e) {
      if (!box.contains(e.target) && e.target !== input) {
        box.hidden = true;
      }
    });

    try {
      var params = new URLSearchParams(window.location.search || "");
      var urlQ = params.get("q");
      if (urlQ && urlQ.trim().length >= 2) {
        input.value = urlQ.trim();
        runQuery(box, urlQ);
      }
    } catch (_) {
      /* ignore URLSearchParams errors on older browsers */
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initSearch);
  } else {
    initSearch();
  }
})();
