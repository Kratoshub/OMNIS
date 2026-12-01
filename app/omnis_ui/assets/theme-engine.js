/* ==========================================================================
   OMNIS Offline Vendor UI Pack — theme-engine.js (v1.0.0)
   7 Local-First Themes + Persistent Switcher + Chart.js Palette Sync
   ========================================================================== */
(function () {
  "use strict";

  var THEMES = {
    "modern-dark": {
      label: "Modern Dark",
      accent: "#6366f1",
      accent2: "#22d3ee",
      text: "#f8fafc",
      muted: "#94a3b8",
      grid: "rgba(148, 163, 184, 0.14)",
      surface: "#121a2b"
    },
    "modern-light": {
      label: "Modern Light",
      accent: "#4f46e5",
      accent2: "#0284c7",
      text: "#0f172a",
      muted: "#475569",
      grid: "rgba(15, 23, 42, 0.10)",
      surface: "#ffffff"
    },
    "cyber": {
      label: "Cyber",
      accent: "#06b6d4",
      accent2: "#e879f9",
      text: "#ecfeff",
      muted: "#7dd3fc",
      grid: "rgba(34, 211, 238, 0.16)",
      surface: "#0b1324"
    },
    "enterprise": {
      label: "Enterprise",
      accent: "#2563eb",
      accent2: "#14b8a6",
      text: "#f1f5f9",
      muted: "#94a3b8",
      grid: "rgba(148, 163, 184, 0.14)",
      surface: "#141d2d"
    },
    "startup": {
      label: "Startup",
      accent: "#8b5cf6",
      accent2: "#f472b6",
      text: "#faf5ff",
      muted: "#c4b5fd",
      grid: "rgba(196, 181, 253, 0.14)",
      surface: "#18142a"
    },
    "minimal": {
      label: "Minimal",
      accent: "#18181b",
      accent2: "#52525b",
      text: "#18181b",
      muted: "#52525b",
      grid: "rgba(24, 24, 27, 0.10)",
      surface: "#ffffff"
    },
    "executive": {
      label: "Executive",
      accent: "#eab308",
      accent2: "#38bdf8",
      text: "#f8fafc",
      muted: "#cbd5e1",
      grid: "rgba(212, 175, 55, 0.15)",
      surface: "#161a23"
    }
  };

  var STORAGE_KEY = "omnis.ui.theme:" + (window.location.pathname || "app");
  var listeners = [];

  function safeReadStorage() {
    try {
      return window.localStorage.getItem(STORAGE_KEY);
    } catch (_) {
      return null;
    }
  }

  function safeWriteStorage(val) {
    try {
      window.localStorage.setItem(STORAGE_KEY, val);
    } catch (_) {
      /* ignore sandboxed storage errors */
    }
  }

  function resolveInitialTheme() {
    var stored = safeReadStorage();
    if (stored && THEMES[stored]) return stored;
    var attr = document.documentElement.getAttribute("data-omnis-theme");
    if (attr && THEMES[attr]) return attr;
    return "modern-dark";
  }

  var currentTheme = resolveInitialTheme();
  document.documentElement.setAttribute("data-omnis-theme", currentTheme);

  function applyTheme(themeId) {
    var next = THEMES[themeId] ? themeId : "modern-dark";
    currentTheme = next;
    document.documentElement.setAttribute("data-omnis-theme", next);
    safeWriteStorage(next);
    var selectEl = document.getElementById("omnis-theme-select");
    if (selectEl && selectEl.value !== next) {
      selectEl.value = next;
    }
    syncChartDefaults();
    for (var i = 0; i < listeners.length; i++) {
      try { listeners[i](next, THEMES[next]); } catch (_) {}
    }
    return next;
  }

  function syncChartDefaults() {
    if (!window.Chart || !window.Chart.defaults) return;
    var pal = THEMES[currentTheme] || THEMES["modern-dark"];
    window.Chart.defaults.color = pal.muted;
    window.Chart.defaults.borderColor = pal.grid;
  }

  function nextTheme() {
    var keys = Object.keys(THEMES);
    var idx = keys.indexOf(currentTheme);
    return applyTheme(keys[(idx + 1) % keys.length]);
  }

  function mountSwitcher() {
    if (document.getElementById("omnis-theme-select")) return;
    var wrapper = document.createElement("div");
    wrapper.className = "ui-theme-switcher";
    var select = document.createElement("select");
    select.id = "omnis-theme-select";
    select.setAttribute("aria-label", "Select UI theme");
    Object.keys(THEMES).forEach(function (key) {
      var opt = document.createElement("option");
      opt.value = key;
      opt.textContent = "Theme: " + THEMES[key].label;
      if (key === currentTheme) opt.selected = true;
      select.appendChild(opt);
    });
    select.addEventListener("change", function (e) {
      applyTheme(e.target.value);
    });
    wrapper.appendChild(select);

    var header = document.querySelector("header, .ui-navbar");
    if (header) {
      header.appendChild(wrapper);
    } else if (document.body) {
      wrapper.className = "ui-theme-switcher ui-theme-switcher-floating";
      document.body.appendChild(wrapper);
    }
  }

  function onReady() {
    syncChartDefaults();
    mountSwitcher();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", onReady);
  } else {
    onReady();
  }

  window.OmnisTheme = {
    themes: THEMES,
    get current() { return currentTheme; },
    apply: applyTheme,
    next: nextTheme,
    palette: function () { return THEMES[currentTheme] || THEMES["modern-dark"]; },
    onChange: function (fn) { if (typeof fn === "function") listeners.push(fn); },
    mountSwitcher: mountSwitcher
  };
})();
