(function () {
  "use strict";

  var DISMISS_KEY = "chd_pwa_dismissed_v1";
  var deferredPrompt = null;

  function trackPwa(eventName) {
    window.dataLayer = window.dataLayer || [];
    window.dataLayer.push({
      event: eventName,
      page_path: window.location.pathname
    });
    if (typeof window.gtag === "function") {
      window.gtag("event", eventName, { page_path: window.location.pathname });
    }
  }

  function showInstallBanner() {
    if (!deferredPrompt) return;
    try {
      if (localStorage.getItem(DISMISS_KEY) === "1") return;
    } catch (_) {}
    if (document.getElementById("pwa-install-banner")) return;

    var banner = document.createElement("aside");
    banner.id = "pwa-install-banner";
    banner.className = "pwa-install-banner";
    banner.setAttribute("aria-label", "Install Cozy Home Dispatch App");
    banner.innerHTML =
      '<div class="pwa-banner-text">' +
      "<strong>Save Cozy Home Dispatch</strong>" +
      "<span>Quick access to Pet Toxin Checker &amp; FDA recall alerts.</span>" +
      "</div>" +
      '<div class="pwa-banner-actions">' +
      '<button type="button" class="pwa-install-btn">Add App</button>' +
      '<button type="button" class="pwa-dismiss-btn" aria-label="Dismiss">&times;</button>' +
      "</div>";

    document.body.appendChild(banner);

    var installBtn = banner.querySelector(".pwa-install-btn");
    var dismissBtn = banner.querySelector(".pwa-dismiss-btn");

    if (installBtn) {
      installBtn.addEventListener("click", async function () {
        if (!deferredPrompt) return;
        deferredPrompt.prompt();
        var choice = await deferredPrompt.userChoice;
        if (choice && choice.outcome === "accepted") {
          trackPwa("pwa_install");
        }
        deferredPrompt = null;
        banner.remove();
      });
    }

    if (dismissBtn) {
      dismissBtn.addEventListener("click", function () {
        try {
          localStorage.setItem(DISMISS_KEY, "1");
        } catch (_) {}
        banner.remove();
      });
    }
  }

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("/sw.js").catch(function () {});
    });
  }

  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault();
    deferredPrompt = e;
    setTimeout(showInstallBanner, 2500);
  });

  window.addEventListener("appinstalled", function () {
    trackPwa("pwa_install");
    deferredPrompt = null;
    var existing = document.getElementById("pwa-install-banner");
    if (existing) existing.remove();
  });
})();
