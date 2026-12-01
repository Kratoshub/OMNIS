/* ==========================================================================
   OMNIS Offline Vendor UI Pack — animation-engine.js (v1.0.0)
   Subtle, WCAG reduced-motion-safe GSAP micro-interactions & KPI counters
   ========================================================================== */
(function () {
  "use strict";

  function prefersReducedMotion() {
    return Boolean(
      window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches
    );
  }

  function reveal(selector) {
    if (prefersReducedMotion() || !window.gsap) return;
    var targets = document.querySelectorAll(
      selector || ".ui-card, .ui-stat, .ui-panel, main > section"
    );
    if (!targets || !targets.length) return;
    window.gsap.fromTo(
      targets,
      { y: 10, opacity: 0.92 },
      {
        y: 0,
        opacity: 1,
        duration: 0.36,
        stagger: 0.045,
        ease: "power2.out",
        clearProps: "transform"
      }
    );
  }

  function counter(elementOrSelector, endValue, options) {
    var el = typeof elementOrSelector === "string"
      ? document.querySelector(elementOrSelector)
      : elementOrSelector;
    if (!el) return;
    var opts = options || {};
    var prefix = opts.prefix || "";
    var suffix = opts.suffix || "";
    var decimals = typeof opts.decimals === "number" ? opts.decimals : 0;
    var target = Number(endValue) || 0;

    if (prefersReducedMotion() || !window.gsap) {
      el.textContent = prefix + target.toFixed(decimals) + suffix;
      return;
    }
    var state = { val: Number(opts.from) || 0 };
    window.gsap.to(state, {
      val: target,
      duration: opts.duration || 0.65,
      ease: "power2.out",
      onUpdate: function () {
        el.textContent = prefix + state.val.toFixed(decimals) + suffix;
      }
    });
  }

  function pulse(elementOrSelector) {
    if (prefersReducedMotion() || !window.gsap) return;
    var el = typeof elementOrSelector === "string"
      ? document.querySelector(elementOrSelector)
      : elementOrSelector;
    if (!el) return;
    window.gsap.fromTo(
      el,
      { scale: 0.97 },
      { scale: 1, duration: 0.22, ease: "back.out(2)", clearProps: "transform" }
    );
  }

  function settleAll() {
    if (window.gsap && window.gsap.globalTimeline) {
      window.gsap.globalTimeline.progress(1);
    }
  }

  function initEntrance() {
    reveal();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initEntrance);
  } else {
    initEntrance();
  }

  window.OmnisMotion = {
    reveal: reveal,
    counter: counter,
    pulse: pulse,
    settleAll: settleAll,
    prefersReducedMotion: prefersReducedMotion
  };
})();
