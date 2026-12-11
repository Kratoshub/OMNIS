import { useState } from "react";
import { Link } from "react-router-dom";
import { PageHeader, useAppStore } from "../components/Shell";
import {
  type GraphicsTier,
  type ThemeMode,
  type WorkspaceMode,
  useCoreStore,
} from "../state/core-store";
import { OmnisCore3D } from "../components/OmnisCore3D";

type SettingsTab = "general" | "appearance" | "models" | "memory" | "privacy" | "integrations";

const TABS: Array<{ id: SettingsTab; label: string }> = [
  { id: "appearance", label: "Appearance & Core" },
  { id: "general", label: "General" },
  { id: "models", label: "AI & Models" },
  { id: "memory", label: "Memory" },
  { id: "privacy", label: "Privacy & Security" },
  { id: "integrations", label: "Integrations" },
];

export function SettingsPage() {
  const [tab, setTab] = useState<SettingsTab>("appearance");

  const theme = useCoreStore((s) => s.theme);
  const setTheme = useCoreStore((s) => s.setTheme);
  const graphicsTier = useCoreStore((s) => s.graphicsTier);
  const setGraphicsTier = useCoreStore((s) => s.setGraphicsTier);
  const workspaceMode = useCoreStore((s) => s.workspaceMode);
  const setWorkspaceMode = useCoreStore((s) => s.setWorkspaceMode);
  const alwaysPlayIntro = useCoreStore((s) => s.alwaysPlayIntro);
  const setAlwaysPlayIntro = useCoreStore((s) => s.setAlwaysPlayIntro);
  const replayIntro = useCoreStore((s) => s.replayIntro);

  const connected = useAppStore((s) => s.connected);
  const projects = useAppStore((s) => s.projects);
  const memories = useAppStore((s) => s.memories);
  const approvals = useAppStore((s) => s.approvals);

  return (
    <div className="page">
      <PageHeader
        eyebrow="OMNIS V2 SETTINGS"
        title="Environment & Preferences"
        action={
          <button
            type="button"
            className="primary-button"
            onClick={() => window.dispatchEvent(new Event("omnis:open-onboarding"))}
          >
            Re-open Setup Wizard
          </button>
        }
      />

      <div className="v2-settings-tabs" role="tablist" aria-label="Settings categories">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={tab === t.id}
            className={`v2-settings-tab ${tab === t.id ? "active" : ""}`}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "appearance" && (
        <div className="v2-settings-grid">
          <section className="panel">
            <p className="eyebrow">VISUAL THEME</p>
            <h3 style={{ marginTop: 0 }}>Surface &amp; Contrast</h3>
            <div className="v2-option-row">
              <div>
                <strong>Color Theme</strong>
                <p className="muted" style={{ margin: "4px 0 0" }}>
                  Obsidian Dark (#050505) or Alabaster Light for daylight clarity.
                </p>
              </div>
              <div className="v2-mode-switcher">
                {(["obsidian", "alabaster"] as ThemeMode[]).map((mode) => (
                  <button
                    key={mode}
                    type="button"
                    className={`v2-mode-btn ${theme === mode ? "active" : ""}`}
                    onClick={() => setTheme(mode)}
                  >
                    {mode === "obsidian" ? "Obsidian" : "Alabaster"}
                  </button>
                ))}
              </div>
            </div>

            <div className="v2-option-row">
              <div>
                <strong>Living Core Graphics</strong>
                <p className="muted" style={{ margin: "4px 0 0" }}>
                  Auto-adapts to your GPU. Choose Lite for zero-VRAM 2D mode on low-end laptops.
                </p>
              </div>
              <select
                className="v2-brain-select"
                style={{ width: 165 }}
                aria-label="Living Core graphics quality"
                value={graphicsTier}
                onChange={(e) => setGraphicsTier(e.target.value as GraphicsTier)}
              >
                <option value="auto">Auto (Adaptive)</option>
                <option value="webgl">Full 3D WebGL</option>
                <option value="lite">Lite 2D (Battery)</option>
              </select>
            </div>

            <div className="v2-option-row">
              <div>
                <strong>Cinematic Startup Intro</strong>
                <p className="muted" style={{ margin: "4px 0 0" }}>
                  By default, the full video plays on first launch and future launches use a 1.3s micro-boot.
                </p>
              </div>
              <label className="checkbox-inline">
                <input
                  type="checkbox"
                  checked={alwaysPlayIntro}
                  onChange={(e) => setAlwaysPlayIntro(e.target.checked)}
                />
                Always play full video
              </label>
            </div>

            <div style={{ marginTop: 14 }}>
              <button type="button" className="secondary-button" onClick={replayIntro}>
                ▶ Replay Cinematic Intro Now
              </button>
            </div>
          </section>

          <section className="panel" style={{ display: "grid", placeItems: "center", textAlign: "center" }}>
            <OmnisCore3D size="hero" ariaLabel="Live preview of OMNIS Living Core" />
            <p className="eyebrow" style={{ marginTop: 12 }}>LIVE CORE PREVIEW</p>
            <p className="muted" style={{ maxWidth: 320, margin: 0 }}>
              The Living Core reacts to typing, local AI reasoning, memory recall, workflow progress, and approvals.
            </p>
          </section>
        </div>
      )}

      {tab === "general" && (
        <section className="panel">
          <p className="eyebrow">WORKSPACE</p>
          <h3 style={{ marginTop: 0 }}>Default Workspace Mode</h3>
          <div className="v2-option-row">
            <div>
              <strong>Active Arrangement</strong>
              <p className="muted" style={{ margin: "4px 0 0" }}>
                Switch anytime with Ctrl+1 (Focus), Ctrl+2 (Builder), or Ctrl+3 (Research).
              </p>
            </div>
            <div className="v2-mode-switcher">
              {(["focus", "builder", "research"] as WorkspaceMode[]).map((m) => (
                <button
                  key={m}
                  type="button"
                  className={`v2-mode-btn ${workspaceMode === m ? "active" : ""}`}
                  onClick={() => setWorkspaceMode(m)}
                >
                  {m.charAt(0).toUpperCase() + m.slice(1)}
                </button>
              ))}
            </div>
          </div>
          <div className="v2-option-row">
            <div>
              <strong>Runtime Status</strong>
              <p className="muted" style={{ margin: "4px 0 0" }}>
                {connected ? "Connected to local FastAPI intelligence engine." : "Backend currently offline."}
              </p>
            </div>
            <span className="live-chip">{connected ? "Online" : "Offline"}</span>
          </div>
        </section>
      )}

      {tab === "models" && (
        <section className="panel">
          <p className="eyebrow">LOCAL AI ENGINE</p>
          <h3 style={{ marginTop: 0 }}>Ollama Model Manager &amp; Hardware Tiers</h3>
          <p className="muted">
            Inspect detected hardware, download Lite / Standard / Plus local models, and configure routing.
          </p>
          <Link className="primary-button" to="/setup">
            Open Model Manager →
          </Link>
        </section>
      )}

      {tab === "memory" && (
        <section className="panel">
          <p className="eyebrow">SECOND BRAIN</p>
          <h3 style={{ marginTop: 0 }}>Local Memory Store ({memories.length} items)</h3>
          <p className="muted">
            All memories, architectural decisions, and embeddings are stored locally on your machine.
          </p>
          <div style={{ display: "flex", gap: 10 }}>
            <Link className="primary-button" to="/memory">
              Open Memory Center →
            </Link>
            <Link className="secondary-button" to="/projects" style={{ padding: "9px 14px", textDecoration: "none" }}>
              Manage {projects.length} Project(s)
            </Link>
          </div>
        </section>
      )}

      {tab === "privacy" && (
        <section className="panel">
          <p className="eyebrow">TRUST &amp; GOVERNANCE</p>
          <h3 style={{ marginTop: 0 }}>Local-First Security &amp; Approvals</h3>
          <p className="muted">
            OMNIS enforces immutable acceptance tests, workspace boundaries, secret redaction, and explicit approval
            gates ({approvals.length} pending).
          </p>
          <div style={{ display: "flex", gap: 10 }}>
            <Link className="primary-button" to="/approvals">
              Review Approvals →
            </Link>
            <Link className="secondary-button" to="/intelligence" style={{ padding: "9px 14px", textDecoration: "none" }}>
              Trust Telemetry
            </Link>
          </div>
        </section>
      )}

      {tab === "integrations" && (
        <section className="panel">
          <p className="eyebrow">CONNECTED ECOSYSTEM</p>
          <h3 style={{ marginTop: 0 }}>Optional Integrations &amp; Plugins</h3>
          <p className="muted">
            Manage Google Workspace connectors, MCP tools, and live World Awareness news feeds.
          </p>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <Link className="primary-button" to="/google">
              Google Suite →
            </Link>
            <Link className="secondary-button" to="/tools" style={{ padding: "9px 14px", textDecoration: "none" }}>
              Tools &amp; Plugins
            </Link>
            <Link className="secondary-button" to="/world" style={{ padding: "9px 14px", textDecoration: "none" }}>
              World Awareness
            </Link>
          </div>
        </section>
      )}
    </div>
  );
}
