(function () {
  "use strict";

  var FALLBACK_ENDPOINT = "https://formsubmit.co/ajax/contact@cozyhomedispatch.com";
  var configCache = null;

  function loadSupportConfig() {
    if (configCache) return Promise.resolve(configCache);
    return fetch("/data/newsletter_config.json", { cache: "no-store" })
      .then(function (r) {
        return r.ok ? r.json() : {};
      })
      .then(function (cfg) {
        configCache = cfg || {};
        return configCache;
      })
      .catch(function () {
        return {};
      });
  }

  function trackSupportSent(topic) {
    window.dataLayer = window.dataLayer || [];
    window.dataLayer.push({
      event: "support_message_sent",
      topic: topic,
      page_path: window.location.pathname
    });
    if (typeof window.gtag === "function") {
      window.gtag("event", "support_message_sent", {
        topic: topic,
        page_path: window.location.pathname
      });
    }
    if (window.goatcounter && typeof window.goatcounter.count === "function") {
      window.goatcounter.count({
        path: "support-message",
        title: "Support Message",
        event: true
      });
    }
  }

  function initSupportDesk() {
    if (document.getElementById("chd-support-root")) return;

    var root = document.createElement("div");
    root.id = "chd-support-root";
    root.className = "chd-support-root";
    root.innerHTML =
      '<div id="chd-support-panel" class="chd-support-panel" role="dialog" aria-label="Cozy Home Support Desk" hidden>' +
      '<div class="chd-support-head">' +
      '<div><strong>Cozy Home Support Desk</strong><span>Reader Tips &amp; Meovant Order Help</span></div>' +
      '<button type="button" class="chd-support-close" aria-label="Close support dialog">&times;</button>' +
      "</div>" +
      '<div class="chd-support-quick">' +
      '<a href="https://meovant.com/pages/contact?utm_source=cozyhomedispatch&utm_medium=support_widget&utm_campaign=order_help" target="_blank" rel="noopener" data-promo-id="support-meovant-help" data-promo-title="Meovant Order & Sizing Help" data-promo-placement="support_widget">Meovant Order &amp; Sizing Help &rarr;</a>' +
      '<a href="/pet-alerts.html">U.S. Pet Recalls &amp; Safety Tools &rarr;</a>' +
      '<button type="button" class="chd-quick-focus">Ask Our Editorial Desk &darr;</button>' +
      "</div>" +
      '<form class="chd-support-form">' +
      '<label for="chd-support-topic">Topic</label>' +
      '<select id="chd-support-topic" name="topic">' +
      '<option value="Meovant Product / Order Question">Meovant Product / Order Question</option>' +
      '<option value="Report a Pet Recall / Safety Tip">Report a Pet Recall / Safety Tip</option>' +
      '<option value="Editorial Question / Correction">Editorial Question / Correction</option>' +
      '<option value="Partnerships / Advertising">Partnerships / Advertising</option>' +
      "</select>" +
      '<label for="chd-support-email">Your Email</label>' +
      '<input id="chd-support-email" name="email" type="email" required placeholder="you@example.com" autocomplete="email">' +
      '<label for="chd-support-msg">Message</label>' +
      '<textarea id="chd-support-msg" name="message" rows="3" required placeholder="How can our desk help today?"></textarea>' +
      '<button type="submit" class="chd-support-submit">Send Message</button>' +
      '<p class="chd-support-status" aria-live="polite"></p>' +
      "</form>" +
      "</div>" +
      '<button type="button" id="chd-support-btn" class="chd-support-btn" aria-expanded="false" aria-controls="chd-support-panel">' +
      '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path></svg>' +
      "<span>Help &amp; Desk</span>" +
      "</button>";

    document.body.appendChild(root);

    var btn = document.getElementById("chd-support-btn");
    var panel = document.getElementById("chd-support-panel");
    var closeBtn = panel.querySelector(".chd-support-close");
    var focusBtn = panel.querySelector(".chd-quick-focus");
    var form = panel.querySelector(".chd-support-form");
    var topicEl = document.getElementById("chd-support-topic");
    var emailEl = document.getElementById("chd-support-email");
    var msgEl = document.getElementById("chd-support-msg");
    var submitBtn = panel.querySelector(".chd-support-submit");
    var statusEl = panel.querySelector(".chd-support-status");

    function setOpen(open) {
      panel.hidden = !open;
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      if (open) loadSupportConfig();
    }

    btn.addEventListener("click", function () {
      setOpen(panel.hidden);
    });
    closeBtn.addEventListener("click", function () {
      setOpen(false);
    });
    focusBtn.addEventListener("click", function () {
      msgEl.focus();
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && !panel.hidden) {
        setOpen(false);
        btn.focus();
      }
    });
    document.addEventListener("click", function (e) {
      if (!panel.hidden && !root.contains(e.target)) {
        setOpen(false);
      }
    });

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var email = String(emailEl.value || "").trim();
      var msg = String(msgEl.value || "").trim();
      var topic = String(topicEl.value || "Editorial Question / Correction");
      if (!email || !msg) return;

      submitBtn.disabled = true;
      statusEl.textContent = "Sending...";
      statusEl.className = "chd-support-status";

      loadSupportConfig().then(function (cfg) {
        var endpoint = (cfg && cfg.endpoint) || FALLBACK_ENDPOINT;
        return fetch(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify({
            email: email,
            topic: topic,
            message: msg,
            page: window.location.pathname,
            _subject: "[Support Desk] " + topic,
            _template: "table"
          })
        })
          .then(function (r) {
            return r.json();
          })
          .then(function (data) {
            if (data && (data.success === "true" || data.success === true)) {
              if (cfg && cfg.sheets_webhook_url) {
                fetch(cfg.sheets_webhook_url, {
                  method: "POST",
                  mode: "no-cors",
                  headers: { "Content-Type": "text/plain;charset=utf-8" },
                  body: JSON.stringify({
                    type: "support_message",
                    topic: topic,
                    email: email,
                    message: msg,
                    page: window.location.pathname,
                    subscribed_at: new Date().toISOString()
                  })
                }).catch(function () {});
              }
              statusEl.textContent = "Message received! Our desk replies within 1 business day.";
              statusEl.className = "chd-support-status is-ok";
              trackSupportSent(topic);
              form.reset();
            } else {
              statusEl.textContent = "Could not send right now. Please email contact@cozyhomedispatch.com.";
              statusEl.className = "chd-support-status is-err";
            }
          })
          .catch(function () {
            statusEl.textContent = "Network error. Please email contact@cozyhomedispatch.com.";
            statusEl.className = "chd-support-status is-err";
          })
          .finally(function () {
            submitBtn.disabled = false;
          });
      });
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initSupportDesk);
  } else {
    initSupportDesk();
  }
})();
