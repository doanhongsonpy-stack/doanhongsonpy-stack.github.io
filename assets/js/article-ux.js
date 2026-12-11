(function () {
  "use strict";

  function updateReadingProgress() {
    var bar = document.getElementById("reading-progress-bar");
    if (!bar) return;
    var doc = document.documentElement;
    var scrollTop = window.pageYOffset || doc.scrollTop || 0;
    var articleEl = document.querySelector(".article-main");
    var maxScroll = articleEl
      ? Math.max(1, articleEl.offsetTop + articleEl.offsetHeight - window.innerHeight * 0.65)
      : Math.max(1, doc.scrollHeight - window.innerHeight);
    var pct = Math.min(100, Math.max(0, (scrollTop / maxScroll) * 100));
    bar.style.width = pct.toFixed(1) + "%";
  }

  function trackShare(network) {
    window.dataLayer = window.dataLayer || [];
    window.dataLayer.push({
      event: "share_click",
      share_network: network,
      page_path: window.location.pathname
    });
    if (typeof window.gtag === "function") {
      window.gtag("event", "share_click", {
        share_network: network,
        page_path: window.location.pathname
      });
    }
  }

  function initArticleUx() {
    if (document.getElementById("reading-progress-bar")) {
      updateReadingProgress();
      window.addEventListener("scroll", updateReadingProgress, { passive: true });
      window.addEventListener("resize", updateReadingProgress, { passive: true });
    }

    document.querySelectorAll(".share-btn[data-share-network]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        trackShare(btn.getAttribute("data-share-network") || "link");
      });
    });

    document.querySelectorAll(".share-copy-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var url = btn.getAttribute("data-copy-url") || window.location.href;
        var orig = btn.textContent;
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(url).then(function () {
            btn.textContent = "Copied!";
            trackShare("copy_link");
            setTimeout(function () {
              btn.textContent = orig;
            }, 1800);
          });
        } else {
          var tmp = document.createElement("input");
          tmp.value = url;
          document.body.appendChild(tmp);
          tmp.select();
          try {
            document.execCommand("copy");
            btn.textContent = "Copied!";
            trackShare("copy_link");
          } catch (_) {}
          document.body.removeChild(tmp);
          setTimeout(function () {
            btn.textContent = orig;
          }, 1800);
        }
      });
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initArticleUx);
  } else {
    initArticleUx();
  }
})();
