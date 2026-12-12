(function () {
  "use strict";

  var SUBCATEGORY_DEFAULTS = {
    dogs: ["meovant-m2-m4-bundle", "meovant-e3-accessory-kit", "meovant-litter-liners"],
    cats: ["meovant-m6", "cumrige-e3", "meovant-m4", "meovant-e2", "meovant-m2"],
    "pet-alerts": ["meovant-m6", "meovant-litter-liners", "meovant-m2-m4-bundle"],
    wildlife: ["meovant-m2-m4-bundle", "meovant-litter-liners", "meovant-m6"],
    "home-cleaning": ["meovant-m2-m4-bundle", "meovant-e3-accessory-kit", "meovant-litter-liners"],
    kitchen: ["meovant-litter-liners", "meovant-m2-m4-bundle", "meovant-e3-accessory-kit"],
    eco: ["meovant-litter-liners", "meovant-m2-m4-bundle"],
    lifestyle: ["meovant-m2-m4-bundle", "meovant-litter-liners"]
  };

  var PRODUCT_BEST_FOR = {
    "meovant-m6": "Multi-cat U.S. households needing sealed odor control between daily chores.",
    "meovant-m4": "Apartments and busy owners seeking quiet, hands-free litter cycling.",
    "meovant-m2": "Compact indoor spaces where low tracking and minimal footprint matter.",
    "cumrige-e3": "Larger or cautious cats transitioning from traditional open litter pans.",
    "meovant-e2": "Single-cat homes wanting simple, sensor-guided daily scooping.",
    "meovant-litter-liners": "Clean, fragrance-free kitchen, pantry, and pet waste bag changes.",
    "meovant-m2-m4-bundle": "Hardwood, laminate, and tile floors exposed to muddy paws or spills.",
    "meovant-e3-accessory-kit": "High-traffic entryways and pet feeding or litter zones needing floor protection."
  };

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

  function pickDeterministicProduct(catalog, category, rawSubCat) {
    var sub = String(rawSubCat || "").trim().toLowerCase();
    var petItems = (catalog && Array.isArray(catalog.pet) && catalog.pet) || [];
    var homeItems = (catalog && Array.isArray(catalog.home) && catalog.home) || [];

    var pool;
    if (sub === "dogs" || sub === "pet-alerts" || sub === "wildlife") {
      pool = homeItems.concat(petItems);
    } else if (sub === "cats") {
      pool = petItems.length ? petItems : homeItems;
    } else if (category === "home") {
      pool = homeItems.length ? homeItems : petItems;
    } else {
      pool = petItems.length ? petItems : homeItems;
    }

    if (!pool.length) return null;

    var ctx = pageContextText();
    var subPrefs = SUBCATEGORY_DEFAULTS[sub] || [];
    var bestProduct = pool[0];
    var bestScore = -1;

    pool.forEach(function (prod) {
      var score = 0;
      var pid = String(prod.id || "").toLowerCase();
      var hay = (String(prod.title || "") + " " + String(prod.description || "")).toLowerCase();

      var prefIdx = subPrefs.indexOf(pid);
      if (prefIdx !== -1) {
        score += 12 - prefIdx * 2;
      }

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

      if (score > bestScore) {
        bestScore = score;
        bestProduct = prod;
      }
    });

    return bestProduct;
  }

  function buildBestFor(product) {
    var pid = String((product && product.id) || "").toLowerCase();
    return (
      PRODUCT_BEST_FOR[pid] ||
      "U.S. pet-friendly households looking for cleaner, lower-effort daily maintenance."
    );
  }

  function buildWhyItHelps(product) {
    var desc = String((product && product.description) || "").trim();
    return desc || "Built to simplify daily cleanup and protect home surfaces.";
  }

  function optimizeProductImageUrl(url, width) {
    var raw = String(url || "");
    if (!raw || raw.indexOf("cdn.shopify.com") === -1 || raw.indexOf("width=") !== -1) {
      return raw;
    }
    var sep = raw.indexOf("?") !== -1 ? "&" : "?";
    return raw + sep + "width=" + String(width || 600);
  }

  function renderCozyHomePickCard(container, product, category, subCategory) {
    if (!container || !product) return;
    var targetUrl = buildUtmUrl(product.url, subCategory, category);
    var promoId = escapeHtml(product.id);
    var safeUrl = escapeHtml(targetUrl);
    var safeTitle = escapeHtml(product.title);
    var safeImg = product.image ? escapeHtml(optimizeProductImageUrl(product.image, 600)) : "";
    var bestForText = escapeHtml(buildBestFor(product));
    var whyText = escapeHtml(buildWhyItHelps(product));

    var mediaHtml = safeImg
      ? '<a class="cozy-pick-media" href="' +
        safeUrl +
        '" target="_blank" rel="noopener sponsored" data-promo-id="' +
        promoId +
        '" data-promo-title="' +
        safeTitle +
        '" data-promo-placement="article_cozy_pick">' +
        '<img src="' +
        safeImg +
        '" alt="' +
        safeTitle +
        '" width="600" height="600" loading="lazy" decoding="async">' +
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
      '" data-promo-title="' +
      safeTitle +
      '" data-promo-placement="article_cozy_pick">' +
      safeTitle +
      "</a>" +
      "</h3>" +
      '<ul class="cozy-pick-bullets">' +
      "<li><strong>Best for:</strong> " + bestForText + "</li>" +
      "<li><strong>Why it helps:</strong> " + whyText + "</li>" +
      "</ul>" +
      '<div class="cozy-pick-footer">' +
      priceHtml +
      '<a class="cozy-pick-cta" href="' +
      safeUrl +
      '" target="_blank" rel="noopener sponsored" data-promo-id="' +
      promoId +
      '" data-promo-title="' +
      safeTitle +
      '" data-promo-placement="article_cozy_pick">View on Meovant &rarr;</a>' +
      "</div>" +
      "</div>" +
      "</aside>";
  }

  function resolvePromoBucket(rawCat, rawSubCat) {
    var sub = String(rawSubCat || "").trim().toLowerCase();
    var cat = String(rawCat || "").trim().toLowerCase();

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

    try {
      var resp = await fetch("/data/products.json", { cache: "no-store" });
      if (!resp.ok) return;
      var catalog = await resp.json();
      var product = pickDeterministicProduct(catalog, category, rawSubCat);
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
