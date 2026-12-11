(function () {
  "use strict";

  async function getConfig() {
    const fallback = {
      endpoint: "https://formsubmit.co/ajax/contact@cozyhomedispatch.com",
      subject: "New Cozy Home Dispatch Newsletter Subscriber",
      success_message:
        "You're subscribed! Check your inbox for our weekly pet & home digest.",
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
      if (submitBtn) submitBtn.disabled = true;
      if (statusEl) {
        statusEl.textContent = "Submitting...";
        statusEl.style.color = "#d6ddd9";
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
            _template: "table"
          })
        });
        const data = await res.json();

        if (data && (data.success === "true" || data.success === true)) {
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
