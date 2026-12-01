/* ==========================================================================
   OMNIS Offline Vendor UI Pack — omnis-components.js (v1.0.0)
   Global OmnisUI Runtime: Lucide Auto-Hydration, Toasts, Modals, Cmd+K & Charts
   ========================================================================== */
(function () {
  "use strict";

  var registeredCharts = [];
  var customCommands = [];
  var iconTimer = null;

  function toPascalCase(str) {
    return String(str || "")
      .split(/[-_\s]+/)
      .map(function (part) { return part.charAt(0).toUpperCase() + part.slice(1).toLowerCase(); })
      .join("");
  }

  function refreshIcons() {
    if (!window.lucide || typeof window.lucide.createIcons !== "function") return;
    try {
      var catalog = window.lucide.icons || {};
      var nodes = document.querySelectorAll("[data-lucide]");
      for (var i = 0; i < nodes.length; i++) {
        var rawName = nodes[i].getAttribute("data-lucide") || "sparkles";
        var pascal = toPascalCase(rawName);
        if (!catalog[pascal] && !catalog[rawName]) {
          nodes[i].setAttribute("data-lucide", "sparkles");
        }
      }
      window.lucide.createIcons();
    } catch (_) {
      /* guard against malformed third-party DOM nodes */
    }
  }

  function scheduleIconRefresh() {
    if (iconTimer) window.clearTimeout(iconTimer);
    iconTimer = window.setTimeout(refreshIcons, 40);
  }

  function ensureToastStack() {
    var stack = document.getElementById("omnis-toast-stack");
    if (!stack && document.body) {
      stack = document.createElement("div");
      stack.id = "omnis-toast-stack";
      stack.className = "ui-toast-stack";
      stack.setAttribute("aria-live", "polite");
      document.body.appendChild(stack);
    }
    return stack;
  }

  function toast(message, variant, durationMs) {
    var stack = ensureToastStack();
    if (!stack) return;
    var item = document.createElement("div");
    var kind = variant || "info";
    item.className = "ui-toast ui-badge-" + kind;
    var iconMap = { success: "check-circle-2", warning: "alert-triangle", danger: "x-circle", info: "sparkles" };
    var iconEl = document.createElement("i");
    iconEl.setAttribute("data-lucide", iconMap[kind] || "sparkles");
    var textEl = document.createElement("span");
    textEl.textContent = String(message || "");
    item.appendChild(iconEl);
    item.appendChild(textEl);
    stack.appendChild(item);
    refreshIcons();
    if (window.gsap && (!window.OmnisMotion || !window.OmnisMotion.prefersReducedMotion())) {
      window.gsap.fromTo(item, { x: 18, opacity: 0 }, { x: 0, opacity: 1, duration: 0.22 });
    }
    window.setTimeout(function () {
      if (item.parentNode) item.parentNode.removeChild(item);
    }, durationMs || 3200);
  }

  function closeModal() {
    var existing = document.getElementById("omnis-modal-backdrop");
    if (existing && existing.parentNode) existing.parentNode.removeChild(existing);
  }

  function modal(opts) {
    closeModal();
    var cfg = opts || {};
    var backdrop = document.createElement("div");
    backdrop.id = "omnis-modal-backdrop";
    backdrop.className = "ui-modal-backdrop";
    backdrop.addEventListener("click", function (e) {
      if (e.target === backdrop) closeModal();
    });

    var dialog = document.createElement("div");
    dialog.className = "ui-modal";
    dialog.setAttribute("role", "dialog");
    dialog.setAttribute("aria-modal", "true");

    var h3 = document.createElement("h3");
    h3.style.marginTop = "0";
    h3.textContent = cfg.title || "Details";

    var body = document.createElement("p");
    body.textContent = cfg.body || "";

    var actions = document.createElement("div");
    actions.className = "ui-row";
    actions.style.justifyContent = "flex-end";
    actions.style.marginTop = "18px";

    var closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "ui-btn ui-btn-secondary";
    closeBtn.textContent = cfg.cancelText || "Close";
    closeBtn.addEventListener("click", closeModal);
    actions.appendChild(closeBtn);

    if (typeof cfg.onConfirm === "function") {
      var confirmBtn = document.createElement("button");
      confirmBtn.type = "button";
      confirmBtn.className = "ui-btn ui-btn-primary";
      confirmBtn.textContent = cfg.confirmText || "Confirm";
      confirmBtn.addEventListener("click", function () {
        cfg.onConfirm();
        closeModal();
      });
      actions.appendChild(confirmBtn);
    }

    dialog.appendChild(h3);
    dialog.appendChild(body);
    dialog.appendChild(actions);
    backdrop.appendChild(dialog);
    document.body.appendChild(backdrop);
  }

  function renderChart(target, config) {
    if (!window.Chart || !config) return null;
    var canvas = typeof target === "string" ? document.querySelector(target) : target;
    if (!canvas || typeof canvas.getContext !== "function") return null;

    for (var i = registeredCharts.length - 1; i >= 0; i--) {
      if (registeredCharts[i].canvas === canvas) {
        try { registeredCharts[i].instance.destroy(); } catch (_) {}
        registeredCharts.splice(i, 1);
      }
    }

    var pal = window.OmnisTheme ? window.OmnisTheme.palette() : {
      accent: "#6366f1", accent2: "#22d3ee", muted: "#94a3b8", grid: "rgba(148,163,184,0.14)"
    };
    var cfg = Object.assign({ type: "line", data: { labels: [], datasets: [] }, options: {} }, config);
    cfg.options = Object.assign({ responsive: true, maintainAspectRatio: false }, cfg.options || {});

    if (Array.isArray(cfg.data && cfg.data.datasets)) {
      cfg.data.datasets.forEach(function (ds, idx) {
        var color = idx % 2 === 0 ? pal.accent : pal.accent2;
        if (!ds.borderColor) ds.borderColor = color;
        if (!ds.backgroundColor) {
          ds.backgroundColor = cfg.type === "bar" || cfg.type === "doughnut"
            ? [pal.accent, pal.accent2, "#10b981", "#f59e0b", "#ec4899"]
            : "rgba(99, 102, 241, 0.16)";
        }
        if (cfg.type === "line" && ds.tension === undefined) ds.tension = 0.35;
      });
    }

    var instance = new window.Chart(canvas.getContext("2d"), cfg);
    registeredCharts.push({ canvas: canvas, instance: instance });
    return instance;
  }

  function openCommandPalette() {
    var existing = document.getElementById("omnis-cmdk-backdrop");
    if (existing) {
      existing.parentNode.removeChild(existing);
      return;
    }
    var backdrop = document.createElement("div");
    backdrop.id = "omnis-cmdk-backdrop";
    backdrop.className = "ui-cmdk-backdrop";
    backdrop.addEventListener("click", function (e) {
      if (e.target === backdrop && backdrop.parentNode) backdrop.parentNode.removeChild(backdrop);
    });

    var panel = document.createElement("div");
    panel.className = "ui-cmdk";
    var input = document.createElement("input");
    input.type = "search";
    input.className = "ui-input";
    input.style.width = "100%";
    input.placeholder = "Type a command (e.g. Cycle Theme)...";
    input.setAttribute("aria-label", "Command palette search");

    var list = document.createElement("div");
    list.className = "ui-cmdk-list";

    var allCommands = [
      {
        label: "Cycle UI Theme",
        action: function () {
          if (window.OmnisTheme) {
            var next = window.OmnisTheme.next();
            toast("Switched theme to " + next, "info");
          }
        }
      }
    ].concat(customCommands);

    function renderItems(filter) {
      list.innerHTML = "";
      var q = String(filter || "").toLowerCase();
      allCommands
        .filter(function (c) { return !q || c.label.toLowerCase().indexOf(q) !== -1; })
        .forEach(function (c) {
          var btn = document.createElement("button");
          btn.type = "button";
          btn.className = "ui-btn ui-cmdk-item";
          btn.textContent = c.label;
          btn.addEventListener("click", function () {
            if (backdrop.parentNode) backdrop.parentNode.removeChild(backdrop);
            c.action();
          });
          list.appendChild(btn);
        });
    }

    input.addEventListener("input", function (e) { renderItems(e.target.value); });
    panel.appendChild(input);
    panel.appendChild(list);
    backdrop.appendChild(panel);
    document.body.appendChild(backdrop);
    renderItems("");
    input.focus();
  }

  function init() {
    refreshIcons();
    if (window.MutationObserver && document.body) {
      var obs = new window.MutationObserver(function (mutations) {
        for (var i = 0; i < mutations.length; i++) {
          if (mutations[i].addedNodes && mutations[i].addedNodes.length > 0) {
            scheduleIconRefresh();
            break;
          }
        }
      });
      obs.observe(document.body, { childList: true, subtree: true });
    }
    if (window.OmnisTheme) {
      window.OmnisTheme.onChange(function (_, pal) {
        registeredCharts.forEach(function (entry) {
          try {
            var opts = entry.instance.options;
            if (opts && opts.scales) {
              Object.keys(opts.scales).forEach(function (axis) {
                if (opts.scales[axis].ticks) opts.scales[axis].ticks.color = pal.muted;
                if (opts.scales[axis].grid) opts.scales[axis].grid.color = pal.grid;
              });
            }
            entry.instance.update("none");
          } catch (_) {}
        });
      });
    }
    document.addEventListener("keydown", function (e) {
      if ((e.ctrlKey || e.metaKey) && e.key && e.key.toLowerCase() === "k") {
        e.preventDefault();
        openCommandPalette();
      } else if (e.key === "Escape") {
        closeModal();
        var cmdk = document.getElementById("omnis-cmdk-backdrop");
        if (cmdk && cmdk.parentNode) cmdk.parentNode.removeChild(cmdk);
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }

  window.OmnisUI = {
    version: "1.0.0",
    init: init,
    refreshIcons: refreshIcons,
    toast: toast,
    modal: modal,
    closeModal: closeModal,
    renderChart: renderChart,
    counter: function (el, val, opts) {
      if (window.OmnisMotion) window.OmnisMotion.counter(el, val, opts);
    },
    commandPalette: function (cmds) {
      if (Array.isArray(cmds)) customCommands = cmds;
      else openCommandPalette();
    },
    theme: window.OmnisTheme,
    motion: window.OmnisMotion
  };
})();
