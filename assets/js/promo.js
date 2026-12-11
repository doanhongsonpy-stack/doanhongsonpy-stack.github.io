(function () {
  "use strict";

  var KEYWORD_BOOSTS = [
    {
      terms: ["multi-cat", "multicat", "odor", "smell", "ammonia", "enclosed", "tracking", "cabinet"],
      ids: ["meovant-m6", "meovant-m4"]
    },
    {
      terms: ["large cat", "senior", "kitten", "open-top", "open top", "transition", "stress"],
      ids: ["cumrige-e3", "meovant-e2"]
    },
    {
      terms: ["floor", "hardwood", "tile", "rug", "carpet", "mat", "pad", "spill", "waterproof", "mudroom", "paw"],
      ids: ["meovant-m2-m4-bundle", "meovant-e3-accessory-kit"]
    },
    {
      terms: ["liner", "bag", "waste", "trash", "drawstring", "cleanup", "drain", "pantry", "kitchen"],
      ids: ["meovant-litter-liners", "meovant-m2-m4-bundle"]
    }
  ];

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function buildUtmUrl(baseUrl, category) {
    var safeCat = category === "home" ? "home" : "pet";
    try {
      var url = new URL(baseUrl);
      url.searchParams.set("utm_source", "cozyhomedispatch");
      url.searchParams.set("utm_medium", "article");
      url.searchParams.set("utm_campaign", safeCat);
      return url.toString();
    } catch (_) {
      var sep = String(baseUrl || "").indexOf("?") !== -1 ? "&" : "?";
      return (
        baseUrl +
        sep +
        "utm_source=cozyhomedispatch&utm_medium=article&utm_campaign=" +
        encodeURIComponent(safeCat)
      );
    }
  }

  function pageContextText() {
    var h1 = document.querySelector("h1");
    var sub = (document.body && document.body.getAttribute("data-sub-category")) || "";
    return (
      (document.title || "") +
      " " +
      (h1 ? h1.textContent : "") +
      " " +
      sub
    ).toLowerCase();
  }

  function pickContextualProduct(items, category) {
    if (!Array.isArray(items) || items.length === 0) return null;
    var ctx = pageContextText();
    var scores = items.map(function (prod) {
      var score = 0;
      var pid = String(prod.id || "").toLowerCase();
      var hay = (String(prod.title || "") + " " + String(prod.description || "")).toLowerCase();
      KEYWORD_BOOSTS.forEach(function (rule) {
        var matchedRule = rule.terms.some(function (t) {
          return ctx.indexOf(t) !== -1;
        });
        if (matchedRule && rule.ids.indexOf(pid) !== -1) {
          score += 5;
        }
      });
      ctx.split(/[^a-z0-9]+/).forEach(function (w) {
        if (w.length >= 4 && hay.indexOf(w) !== -1) {
          score += 1;
        }
      });
      return score;
    });

    var maxScore = Math.max.apply(null, scores);
    var topCandidates = [];
    for (var i = 0; i < items.length; i++) {
      if (scores[i] === maxScore) topCandidates.push(items[i]);
    }

    var key = "chd_promo_idx_" + (category === "home" ? "home" : "pet");
    var idx = 0;
    try {
      var stored = parseInt(sessionStorage.getItem(key) || "0", 10);
      idx = Number.isNaN(stored) ? 0 : stored % topCandidates.length;
      sessionStorage.setItem(key, String((idx + 1) % topCandidates.length));
    } catch (_) {
      idx = Math.floor(Math.random() * topCandidates.length);
    }
    return topCandidates[idx];
  }

  function renderWirecutterCard(container, product, category, placement) {
    if (!container || !product) return;
    var catLabel = category === "home" ? "Home Care" : "Pet Care";
    var targetUrl = buildUtmUrl(product.url, category);
    var promoId = escapeHtml(product.id);
    var safeUrl = escapeHtml(targetUrl);
    var safeTitle = escapeHtml(product.title);
    var safeImg = product.image ? escapeHtml(product.image) : "";

    if (placement === "mobile_sticky") {
      try {
        if (sessionStorage.getItem("chd_sticky_closed") === "1") {
          container.style.display = "none";
          return;
        }
      } catch (_) {}

      container.innerHTML =
        (safeImg
          ? '<a href="' +
            safeUrl +
            '" target="_blank" rel="noopener sponsored" data-promo-id="' +
            promoId +
            '">' +
            '<img class="sticky-thumb" src="' +
            safeImg +
            '" alt="' +
            safeTitle +
            '" loading="lazy" decoding="async">' +
            "</a>"
          : "") +
        '<div style="min-width:0;flex:1;overflow:hidden;">' +
        '<div class="wc-eyebrow" style="font-size:0.65rem;">Matched to This Guide &bull; ' +
        catLabel +
        "</div>" +
        '<div style="font-size:0.86rem;font-weight:700;color:#1E2A38;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">' +
        safeTitle +
        (product.price ? " (" + escapeHtml(product.price) + ")" : "") +
        "</div>" +
        "</div>" +
        '<a class="promo-cta" href="' +
        safeUrl +
        '" target="_blank" rel="noopener sponsored" data-promo-id="' +
        promoId +
        '">' +
        escapeHtml(product.cta || "View Pick") +
        "</a>" +
        '<button type="button" class="sticky-close" aria-label="Dismiss recommendation">&times;</button>';

      document.body.classList.add("has-sticky-bar");
      var closeBtn = container.querySelector(".sticky-close");
      if (closeBtn) {
        closeBtn.addEventListener("click", function () {
          container.style.display = "none";
          document.body.classList.remove("has-sticky-bar");
          try {
            sessionStorage.setItem("chd_sticky_closed", "1");
          } catch (_) {}
        });
      }
      return;
    }

    var mediaHtml = safeImg
      ? '<a class="wc-media" href="' +
        safeUrl +
        '" target="_blank" rel="noopener sponsored" data-promo-id="' +
        promoId +
        '">' +
        '<img src="' +
        safeImg +
        '" alt="' +
        safeTitle +
        '" loading="lazy" decoding="async">' +
        "</a>"
      : "";

    var priceHtml = product.price
      ? '<span class="wc-price-group"><span class="wc-price">' +
        escapeHtml(product.price) +
        "</span>" +
        (product.compare_at_price
          ? '<span class="wc-compare">' +
            escapeHtml(product.compare_at_price) +
            "</span>"
          : "") +
        "</span>"
      : "";

    container.innerHTML =
      '<div class="wirecutter-card">' +
      '<div class="wc-header">' +
      '<span class="wc-eyebrow">Matched to This Guide &bull; ' +
      catLabel +
      "</span>" +
      '<span class="wc-badge">Meovant</span>' +
      "</div>" +
      mediaHtml +
      '<h3 class="wc-title">' +
      '<a href="' +
      safeUrl +
      '" target="_blank" rel="noopener sponsored" data-promo-id="' +
      promoId +
      '">' +
      safeTitle +
      "</a>" +
      "</h3>" +
      '<p class="wc-desc">' +
      escapeHtml(product.description) +
      "</p>" +
      '<div class="wc-footer">' +
      priceHtml +
      '<a class="promo-cta" href="' +
      safeUrl +
      '" target="_blank" rel="noopener sponsored" data-promo-id="' +
      promoId +
      '">' +
      escapeHtml(product.cta || "Shop at Meovant") +
      "</a>" +
      "</div>" +
      "</div>";
  }

  function resolvePromoBucket(rawCat, rawSubCat) {
    var sub = String(rawSubCat || "").trim().toLowerCase();
    var cat = String(rawCat || "").trim().toLowerCase();

    if (
      sub === "pet" ||
      sub === "wildlife" ||
      sub === "dogs" ||
      sub === "cats" ||
      sub === "pet-alerts" ||
      cat === "pet" ||
      cat === "wildlife"
    ) {
      return "pet";
    }

    if (
      sub === "home" ||
      sub === "eco" ||
      sub === "lifestyle" ||
      sub === "home-cleaning" ||
      sub === "kitchen" ||
      cat === "home" ||
      cat === "eco" ||
      cat === "lifestyle"
    ) {
      return "home";
    }

    return "pet";
  }

  async function initPromo() {
    var rawCat =
      (document.body && document.body.getAttribute("data-category")) || "";
    var rawSubCat =
      (document.body && document.body.getAttribute("data-sub-category")) || "";
    var category = resolvePromoBucket(rawCat, rawSubCat);
    var fallbackCategory = category === "home" ? "pet" : "home";

    try {
      var resp = await fetch("/data/products.json", { cache: "no-store" });
      if (!resp.ok) return;
      var catalog = await resp.json();
      var pool =
        (catalog && Array.isArray(catalog[category]) && catalog[category]) ||
        [];
      if (pool.length === 0 && catalog && Array.isArray(catalog[fallbackCategory])) {
        pool = catalog[fallbackCategory];
      }
      var product = pickContextualProduct(pool, category);
      if (!product) return;

      renderWirecutterCard(
        document.getElementById("promo-sidebar-pc"),
        product,
        category,
        "pc_sidebar"
      );
      renderWirecutterCard(
        document.getElementById("promo-inline-mobile"),
        product,
        category,
        "mobile_inline"
      );
      renderWirecutterCard(
        document.getElementById("promo-sticky-mobile"),
        product,
        category,
        "mobile_sticky"
      );
    } catch (err) {
      console.warn("Promo widget load skipped:", err);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initPromo);
  } else {
    initPromo();
  }
})();
