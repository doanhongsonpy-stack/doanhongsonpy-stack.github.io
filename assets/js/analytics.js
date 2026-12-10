(function () {
  "use strict";

  // Configure IDs in window.CHD_ANALYTICS or meta tags if desired
  const gaMeta = document.querySelector('meta[name="ga4-id"]');
  const gcMeta = document.querySelector('meta[name="goatcounter-site"]');

  const ga4Id =
    (window.CHD_ANALYTICS && window.CHD_ANALYTICS.ga4Id) ||
    (gaMeta && gaMeta.content) ||
    "";
  const goatSite =
    (window.CHD_ANALYTICS && window.CHD_ANALYTICS.goatcounterSite) ||
    (gcMeta && gcMeta.content) ||
    "";

  if (ga4Id) {
    const gtagScript = document.createElement("script");
    gtagScript.async = true;
    gtagScript.src =
      "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(ga4Id);
    document.head.appendChild(gtagScript);

    window.dataLayer = window.dataLayer || [];
    window.gtag = function () {
      window.dataLayer.push(arguments);
    };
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
    const anchor = ev.target && ev.target.closest("a[data-promo-id]");
    if (!anchor) return;
    const promoId = anchor.getAttribute("data-promo-id");
    if (typeof window.gtag === "function") {
      window.gtag("event", "promo_click", {
        promo_id: promoId,
        page_path: window.location.pathname
      });
    }
    if (window.goatcounter && typeof window.goatcounter.count === "function") {
      window.goatcounter.count({
        path: "promo-click/" + promoId,
        title: "Promo Click",
        event: true
      });
    }
  });
})();
