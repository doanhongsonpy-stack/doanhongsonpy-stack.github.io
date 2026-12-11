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

  function sanitizeCampaign(subCategory, category) {
    var raw = String(subCategory || category || "editorial")
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9_-]+/g, "-")
      .replace(/^-+|-+$/g, "");
    return raw || "editorial";
  }

  function buildUtmUrl(baseUrl, subCategory, category) {
    var campaign = sanitizeCampaign(subCategory, category);
    try {
      var url = new URL(baseUrl);
      url.searchParams.set("utm_source", "cozyhomedispatch");
      url.searchParams.set("utm_medium", "editorial_pick");
      url.searchParams.set("utm_campaign", campaign);
      return url.toString();
    } catch (_) {
      var sep = String(baseUrl || "").indexOf("?") !== -1 ? "&" : "?";
      return (
        baseUrl +
        sep +
        "utm_source=cozyhomedispatch&utm_medium=editorial_pick&utm_campaign=" +
        encodeURIComponent(campaign)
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

  function buildWhyItHelps(product) {
    var desc = String((product && product.description) || "").trim();
    if (!desc) {
      return "Why it helps: Built for cleaner, lower-effort routines in pet-friendly U.S. homes.";
    }
    return "Why it helps: " + desc;
  }

  function renderCozyHomePickCard(container, product, category, subCategory) {
    if (!container || !product) return;
    var targetUrl = buildUtmUrl(product.url, subCategory, category);
    var promoId = escapeHtml(product.id);
    var safeUrl = escapeHtml(targetUrl);
    var safeTitle = escapeHtml(product.title);
    var safeImg = product.image ? escapeHtml(product.image) : "";
    var whyText = escapeHtml(buildWhyItHelps(product));

    var mediaHtml = safeImg
      ? '<a class="cozy-pick-media" href="' +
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
      ? '<span class="cozy-pick-price-group"><span class="cozy-pick-price">' +
        escapeHtml(product.price) +
        "</span>" +
        (product.compare_at_price
          ? '<span class="cozy-pick-compare">' +
            escapeHtml(product.compare_at_price) +
            "</span>"
          : "") +
        "</span>"
      : "<span></span>";

    container.innerHTML =
      '<aside class="cozy-pick-card" aria-label="Cozy Home Pick">' +
      mediaHtml +
      '<div class="cozy-pick-body">' +
      '<span class="cozy-pick-eyebrow">COZY HOME PICK</span>' +
      '<h3 class="cozy-pick-title">' +
      '<a href="' +
      safeUrl +
      '" target="_blank" rel="noopener sponsored" data-promo-id="' +
      promoId +
      '">' +
      safeTitle +
      "</a>" +
      "</h3>" +
      '<p class="cozy-pick-why">' +
      whyText +
      "</p>" +
      '<div class="cozy-pick-footer">' +
      priceHtml +
      '<a class="cozy-pick-cta" href="' +
      safeUrl +
      '" target="_blank" rel="noopener sponsored" data-promo-id="' +
      promoId +
      '">Shop on Meovant &rarr;</a>' +
      "</div>" +
      "</div>" +
      "</aside>";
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

      var inlineTarget =
        document.getElementById("promo-inline-mobile") ||
        document.getElementById("promo-inline-editorial");
      if (inlineTarget) {
        renderCozyHomePickCard(inlineTarget, product, category, rawSubCat);
      }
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
