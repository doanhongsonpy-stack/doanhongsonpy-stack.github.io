(function () {
  "use strict";

  async function getConfig() {
    const fallback = {
      endpoint: "https://formsubmit.co/ajax/contact@cozyhomedispatch.com",
      sheets_webhook_url: "",
      subject: "New Cozy Home Dispatch Friday Safety Dispatch Subscriber",
      success_message:
        "You're subscribed! Watch your inbox on Fridays for FDA pet recall alerts and home care checklists.",
      error_message:
        "Could not complete subscription right now. Please try again shortly."
    };
    try {
      const res = await fetch("/data/newsletter_config.json", {
        cache: "no-store"
      });
      if (!res.ok) return fallback;
      const cfg = await res.json();
      return Object.assign({}, fallback, cfg);
    } catch (_) {
      return fallback;
    }
  }

  function trackSignup() {
    window.dataLayer = window.dataLayer || [];
    window.dataLayer.push({
      event: "newsletter_subscribe",
      page_path: window.location.pathname
    });
    if (typeof window.gtag === "function") {
      window.gtag("event", "newsletter_subscribe", {
        page_path: window.location.pathname
      });
    }
    if (window.goatcounter && typeof window.goatcounter.count === "function") {
      window.goatcounter.count({
        path: "newsletter-subscribe",
        title: "Newsletter Subscribe",
        event: true
      });
    }
  }

  function bindForm(form, cfg) {
    if (!form) return;
    const statusEl = form.parentElement.querySelector(".newsletter-status");
    const emailInput = form.querySelector('input[type="email"]');
    const submitBtn = form.querySelector('button[type="submit"]');

    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      if (!emailInput || !emailInput.value.trim()) return;

      const email = emailInput.value.trim();
      const placement = form.getAttribute("data-placement") || "default";
      if (submitBtn) submitBtn.disabled = true;
      if (statusEl) {
        statusEl.textContent = "Submitting...";
        statusEl.style.color = "#E5E0D8";
      }

      try {
        const res = await fetch(cfg.endpoint, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json"
          },
          body: JSON.stringify({
            email: email,
            _subject: cfg.subject,
            page: window.location.pathname,
            placement: placement,
            _template: "table"
          })
        });
        const data = await res.json();

        if (data && (data.success === "true" || data.success === true)) {
          if (cfg.sheets_webhook_url) {
            fetch(cfg.sheets_webhook_url, {
              method: "POST",
              mode: "no-cors",
              headers: { "Content-Type": "text/plain;charset=utf-8" },
              body: JSON.stringify({
                email: email,
                page: window.location.pathname,
                placement: placement,
                subscribed_at: new Date().toISOString()
              })
            }).catch(function () {});
          }
          if (statusEl) {
            statusEl.textContent = cfg.success_message;
            statusEl.style.color = "#8de0b6";
          }
          trackSignup();
          form.reset();
        } else {
          if (statusEl) {
            statusEl.textContent = cfg.error_message;
            statusEl.style.color = "#f7a8a8";
          }
        }
      } catch (_) {
        if (statusEl) {
          statusEl.textContent = cfg.error_message;
          statusEl.style.color = "#f7a8a8";
        }
      } finally {
        if (submitBtn) submitBtn.disabled = false;
      }
    });
  }

  async function initNewsletter() {
    const forms = document.querySelectorAll(".newsletter-form");
    if (!forms.length) return;
    const cfg = await getConfig();
    forms.forEach(function (form) {
      bindForm(form, cfg);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initNewsletter);
  } else {
    initNewsletter();
  }
})();
