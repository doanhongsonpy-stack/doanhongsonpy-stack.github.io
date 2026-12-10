(function () {
  "use strict";

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function buildUtmUrl(baseUrl, campaign, placement) {
    try {
      const url = new URL(baseUrl);
      url.searchParams.set("utm_source", "cozyhomedispatch");
      url.searchParams.set("utm_medium", placement || "wirecutter_pick");
      url.searchParams.set("utm_campaign", campaign || "daily_pick");
      return url.toString();
    } catch (_) {
      const sep = baseUrl.includes("?") ? "&" : "?";
      return (
        baseUrl +
        sep +
        "utm_source=cozyhomedispatch&utm_medium=" +
        encodeURIComponent(placement || "wirecutter_pick") +
        "&utm_campaign=" +
        encodeURIComponent(campaign || "daily_pick")
      );
    }
  }

  function pickProduct(items) {
    if (!Array.isArray(items) || items.length === 0) return null;
    const key = "chd_promo_idx";
    let idx = 0;
    try {
      const stored = parseInt(sessionStorage.getItem(key) || "0", 10);
      idx = Number.isNaN(stored) ? 0 : stored % items.length;
      sessionStorage.setItem(key, String((idx + 1) % items.length));
    } catch (_) {
      idx = Math.floor(Math.random() * items.length);
    }
    return items[idx];
  }

  function renderWirecutterCard(container, product, category, placement) {
    if (!container || !product) return;
    const catLabel = category === "pet" ? "Pet Care" : "Home & Kitchen";
    const targetUrl = buildUtmUrl(
      product.url,
      product.utm_campaign || category + "_pick",
      placement
    );

    if (placement === "mobile_sticky") {
      try {
        if (sessionStorage.getItem("chd_sticky_closed") === "1") {
          container.style.display = "none";
          return;
        }
      } catch (_) {}

      container.innerHTML =
        '<div style="min-width:0;flex:1;overflow:hidden;">' +
        '<div class="wc-eyebrow" style="font-size:0.65rem;">Editor&#39;s Pick &bull; ' +
        catLabel +
        "</div>" +
        '<div style="font-size:0.86rem;font-weight:700;color:#1E2A38;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">' +
        escapeHtml(product.title) +
        (product.price ? " (" + escapeHtml(product.price) + ")" : "") +
        "</div>" +
        "</div>" +
        '<a class="promo-cta" href="' +
        escapeHtml(targetUrl) +
        '" target="_blank" rel="sponsored noopener" data-promo-id="' +
        escapeHtml(product.id) +
        '">' +
        escapeHtml(product.cta || "View Pick") +
        "</a>" +
        '<button type="button" class="sticky-close" aria-label="Dismiss recommendation">&times;</button>';

      document.body.classList.add("has-sticky-bar");
      const closeBtn = container.querySelector(".sticky-close");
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

    container.innerHTML =
      '<div class="wirecutter-card">' +
      '<div class="wc-header">' +
      '<span class="wc-eyebrow">Editor&#39;s Pick &bull; ' +
      catLabel +
      "</span>" +
      '<span class="wc-badge">Tested</span>' +
      "</div>" +
      '<h3 class="wc-title">' +
      escapeHtml(product.title) +
      "</h3>" +
      '<p class="wc-desc">' +
      escapeHtml(product.description) +
      "</p>" +
      '<div class="wc-footer">' +
      (product.price
        ? '<span class="wc-price">' + escapeHtml(product.price) + "</span>"
        : "") +
      '<a class="promo-cta" href="' +
      escapeHtml(targetUrl) +
      '" target="_blank" rel="sponsored noopener" data-promo-id="' +
      escapeHtml(product.id) +
      '">' +
      escapeHtml(product.cta || "Check Price") +
      "</a>" +
      "</div>" +
      "</div>";
  }

  async function initPromo() {
    const rawCat =
      (document.body && document.body.getAttribute("data-category")) || "pet";
    const category = rawCat === "home" ? "home" : "pet";

    try {
      const resp = await fetch("/data/products.json", { cache: "no-store" });
      if (!resp.ok) return;
      const catalog = await resp.json();
      const pool =
        (catalog && Array.isArray(catalog[category]) && catalog[category]) ||
        [];
      const product = pickProduct(pool);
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
