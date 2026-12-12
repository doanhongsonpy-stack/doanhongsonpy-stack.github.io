(function () {
  "use strict";

  const gtmMeta = document.querySelector('meta[name="gtm-id"]');
  const gaMeta = document.querySelector('meta[name="ga4-id"]');
  const gcMeta = document.querySelector('meta[name="goatcounter-site"]');

  const gtmId =
    (window.CHD_ANALYTICS && window.CHD_ANALYTICS.gtmId) ||
    (gtmMeta && gtmMeta.content) ||
    "GTM-5L9VWGKR";
  const ga4Id =
    (window.CHD_ANALYTICS && window.CHD_ANALYTICS.ga4Id) ||
    (gaMeta && gaMeta.content) ||
    "G-F9DD0M0BTF";
  const goatSite =
    (window.CHD_ANALYTICS && window.CHD_ANALYTICS.goatcounterSite) ||
    (gcMeta && gcMeta.content) ||
    "son";

  window.dataLayer = window.dataLayer || [];
  window.gtag = function () {
    window.dataLayer.push(arguments);
  };

  if (gtmId) {
    window.dataLayer.push({
      "gtm.start": new Date().getTime(),
      event: "gtm.js"
    });
    window.gtag("js", new Date());

    const gtmScript = document.createElement("script");
    gtmScript.async = true;
    gtmScript.src =
      "https://www.googletagmanager.com/gtm.js?id=" + encodeURIComponent(gtmId);
    document.head.appendChild(gtmScript);
  }

  if (ga4Id) {
    const gtagScript = document.createElement("script");
    gtagScript.async = true;
    gtagScript.src =
      "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(ga4Id);
    document.head.appendChild(gtagScript);

    window.gtag("js", new Date());
    window.gtag("config", ga4Id, { anonymize_ip: true });
  }

  if (goatSite) {
    const gcScript = document.createElement("script");
    gcScript.async = true;
    gcScript.setAttribute(
      "data-goatcounter",
      "https://" + goatSite + ".goatcounter.com/count"
    );
    gcScript.src = "//gc.zgo.at/count.js";
    document.head.appendChild(gcScript);
  }

  document.addEventListener("click", function (ev) {
    const anchor = ev.target && ev.target.closest('a[data-promo-id], a[href*="meovant.com"]');
    if (!anchor) return;

    const href = anchor.getAttribute("href") || "";
    const promoId = anchor.getAttribute("data-promo-id") || "meovant-link";
    const productName =
      anchor.getAttribute("data-promo-title") ||
      (anchor.textContent || "").trim().slice(0, 80) ||
      promoId;
    const placement = anchor.getAttribute("data-promo-placement") || "outbound_link";
    const subCategory =
      (document.body &&
        (document.body.getAttribute("data-sub-category") ||
          document.body.getAttribute("data-category"))) ||
      "general";
    const pagePath = window.location.pathname;

    window.dataLayer.push({
      event: "promo_click",
      promo_id: promoId,
      product_name: productName,
      placement: placement,
      sub_category: subCategory,
      page_path: pagePath
    });

    if (href.indexOf("meovant.com") !== -1 || anchor.hasAttribute("data-promo-id")) {
      window.dataLayer.push({
        event: "meovant_outbound_click",
        promo_id: promoId,
        product_name: productName,
        placement: placement,
        sub_category: subCategory,
        page_path: pagePath
      });
    }

    if (typeof window.gtag === "function") {
      window.gtag("event", "promo_click", {
        promo_id: promoId,
        product_name: productName,
        placement: placement,
        sub_category: subCategory,
        page_path: pagePath
      });
      if (href.indexOf("meovant.com") !== -1 || anchor.hasAttribute("data-promo-id")) {
        window.gtag("event", "meovant_outbound_click", {
          promo_id: promoId,
          product_name: productName,
          placement: placement,
          sub_category: subCategory,
          page_path: pagePath
        });
      }
    }

    if (window.goatcounter && typeof window.goatcounter.count === "function") {
      window.goatcounter.count({
        path: "meovant-click/" + encodeURIComponent(subCategory) + "/" + encodeURIComponent(promoId),
        title: "Meovant Click: " + productName,
        event: true
      });
    }
  });
})();
