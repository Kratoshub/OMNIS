import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type Json } from "../api/client";
import { OmnisCore } from "../components/OmnisCore";
import { speakWithOmnisVoice } from "../utils/omnisVoice";
import {
  type AwakeningPace,
  type GraphicsTier,
  type ThemeMode,
  type WorkspaceMode,
  useCoreStore,
} from "../state/core-store";

type SettingsTab = "appearance" | "workspace" | "google" | "plugins" | "world" | "privacy";

export function SettingsPage() {
  const [tab, setTab] = useState<SettingsTab>("appearance");
  const [googleDash, setGoogleDash] = useState<Json | null>(null);
  const [plugins, setPlugins] = useState<Json[]>([]);
  const [worldData, setWorldData] = useState<Json | null>(null);
  const [notifPrefs, setNotifPrefs] = useState<Record<string, unknown> | null>(null);
  const [voicePrefs, setVoicePrefs] = useState<Record<string, unknown> | null>(null);
  const [notice, setNotice] = useState("");

  const theme = useCoreStore((s) => s.theme);
  const setTheme = useCoreStore((s) => s.setTheme);
  const graphicsTier = useCoreStore((s) => s.graphicsTier);
  const setGraphicsTier = useCoreStore((s) => s.setGraphicsTier);
  const workspaceMode = useCoreStore((s) => s.workspaceMode);
  const setWorkspaceMode = useCoreStore((s) => s.setWorkspaceMode);
  const alwaysPlayIntro = useCoreStore((s) => s.alwaysPlayIntro);
  const setAlwaysPlayIntro = useCoreStore((s) => s.setAlwaysPlayIntro);
  const awakeningPace = useCoreStore((s) => s.awakeningPace);
  const setAwakeningPace = useCoreStore((s) => s.setAwakeningPace);
  const replayIntro = useCoreStore((s) => s.replayIntro);
  const replayAwakening = useCoreStore((s) => s.replayAwakening);
  const startSleepShutdown = useCoreStore((s) => s.startSleepShutdown);

  useEffect(() => {
    if (tab === "workspace") {
      void api.notificationPreferences?.().then((p) => setNotifPrefs(p as Record<string, unknown>)).catch(() => {});
      void api.voiceStatus?.().then((v) => setVoicePrefs(v as Record<string, unknown>)).catch(() => {});
    } else if (tab === "google") {
      void api.googleDashboard?.().then(setGoogleDash).catch(() => setGoogleDash(null));
    } else if (tab === "plugins") {
      void api.plugins?.(true).then((list) => setPlugins(Array.isArray(list) ? list : [])).catch(() => setPlugins([]));
    } else if (tab === "world") {
      void api.worldAwareness?.().then(setWorldData).catch(() => setWorldData(null));
    }
  }, [tab]);

  const updateNotifPref = async (patch: Record<string, unknown>) => {
    try {
      const updated = await api.updateNotificationPreferences?.(patch);
      if (updated) setNotifPrefs(updated as Record<string, unknown>);
      setNotice("Real-time OS notification preferences saved.");
    } catch {
      setNotice("Unable to save notification preferences.");
    }
  };

  const triggerTestOsAlert = async () => {
    try {
      const res = await api.emitTestOsAlert?.({
        title: "OMNIS Real-Time Alert Verified",
        body: "Live SSE to OS Toast & click-to-focus routing is active.",
        route: "/activity",
      });
      window.dispatchEvent(
        new CustomEvent("omnis:live-alert-toast", {
          detail: {
            title: String(res?.title ?? "OMNIS Real-Time Alert Verified"),
            body: String(res?.body ?? "Live SSE to OS Toast & click-to-focus routing is active."),
            route: String(res?.route ?? "/activity"),
          },
        }),
      );
      setNotice(
        res?.should_notify === false
          ? `Alert recorded (suppressed: ${String(res.suppressed_reason ?? "muted")}).`
          : "Real-time test alert dispatched.",
      );
    } catch {
      setNotice("Could not dispatch test alert.");
    }
  };

  const startGoogleSignIn = async () => {
    try {
      const res = await api.startGoogleOAuth();
      const url = String(res.authorize_url ?? res.auth_url ?? res.url ?? "");
      if (url) window.open(url, "_blank", "noopener,noreferrer");
      setNotice("Opened Google OAuth Sign-In flow.");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Google Sign-In requires OAuth client credentials.");
    }
  };

  return (
    <div className="omnis-page-container">
      <header className="omnis-page-header">
        <div>
          <p className="eyebrow">ENVIRONMENT CONFIGURATION</p>
          <h1>Settings</h1>
        </div>
        <button
          type="button"
          className="btn-gold"
          onClick={() => window.dispatchEvent(new Event("omnis:open-onboarding"))}
        >
          Re-open Setup Wizard
        </button>
      </header>

      <div className="omnis-tabs" role="tablist" aria-label="Settings sections">
        {(
          [
            ["appearance", "Appearance & Core"],
            ["workspace", "Workspace & Voice"],
            ["google", "Google Suite Sign-In"],
            ["plugins", "Plugins & Automation"],
            ["world", "World Awareness"],
            ["privacy", "Privacy & Trust"],
          ] as Array<[SettingsTab, string]>
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            className={`omnis-tab ${tab === id ? "active" : ""}`}
            onClick={() => {
              setTab(id);
              setNotice("");
            }}
          >
            {label}
          </button>
        ))}
      </div>

      {notice && <p style={{ margin: "0 0 14px", fontSize: 12.5, color: "var(--gold-bright)" }}>{notice}</p>}

      {tab === "appearance" && (
        <div className="omnis-grid-2">
          <section className="glass-panel" style={{ padding: 20, display: "grid", gap: 16 }}>
            <div>
              <p className="eyebrow">GLASS THEME</p>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                <div>
                  <strong>Surface Theme</strong>
                  <p className="muted" style={{ margin: "4px 0 0" }}>
                    Obsidian Glass (#050505) or Alabaster Editorial Light Mode.
                  </p>
                </div>
                <div className="omnis-mode-group">
                  {(["obsidian", "alabaster"] as ThemeMode[]).map((m) => (
                    <button
                      key={m}
                      type="button"
                      className={`omnis-mode-btn ${theme === m ? "active" : ""}`}
                      onClick={() => setTheme(m)}
                    >
                      {m === "obsidian" ? "Obsidian" : "Alabaster"}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div style={{ borderTop: "1px solid var(--border)", paddingTop: 14 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                <div>
                  <strong>Living Core &amp; Glass Quality</strong>
                  <p className="muted" style={{ margin: "4px 0 0" }}>
                    Choose Lite 2D on low-end laptops to disable WebGL &amp; blur for guaranteed 60fps.
                  </p>
                </div>
                <select
                  className="glass-select"
                  style={{ width: 170 }}
                  aria-label="Living Core graphics quality"
                  value={graphicsTier}
                  onChange={(e) => setGraphicsTier(e.target.value as GraphicsTier)}
                >
                  <option value="auto">Auto (Adaptive)</option>
                  <option value="webgl">Full 3D WebGL</option>
                  <option value="lite">Lite 2D (Low-End)</option>
                </select>
              </div>
            </div>

            <div style={{ borderTop: "1px solid var(--border)", paddingTop: 14 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, marginBottom: 12 }}>
                <div>
                  <strong>Core Awakening Pace</strong>
                  <p className="muted" style={{ margin: "4px 0 0" }}>
                    Piece-by-piece 4.8s transistive Core awakening, crisp 1.8s pulse, or instant launch.
                  </p>
                </div>
                <select
                  className="glass-select"
                  style={{ width: 170 }}
                  aria-label="Core awakening pace"
                  value={awakeningPace}
                  onChange={(e) => setAwakeningPace(e.target.value as AwakeningPace)}
                >
                  <option value="cinematic">Cinematic (4.8s)</option>
                  <option value="crisp">Crisp (1.8s)</option>
                  <option value="instant">Instant</option>
                </select>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                <div>
                  <strong>First-Launch Video Intro</strong>
                  <p className="muted" style={{ margin: "4px 0 0" }}>
                    Plays OMNIS_INTRO.mp4 on first install; Awakening runs on subsequent launches.
                  </p>
                </div>
                <label style={{ display: "inline-flex", alignItems: "center", gap: 7, fontSize: 12 }}>
                  <input
                    type="checkbox"
                    checked={alwaysPlayIntro}
                    onChange={(e) => setAlwaysPlayIntro(e.target.checked)}
                  />
                  Always play full video
                </label>
              </div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 12 }}>
                <button type="button" className="btn-glass" onClick={replayAwakening}>
                  ✦ Preview Core Awakening
                </button>
                <button type="button" className="btn-glass" onClick={replayIntro}>
                  ▶ Replay Cinematic Intro
                </button>
                <button type="button" className="btn-glass" onClick={() => startSleepShutdown()}>
                  ☾ Preview Sleep Shutdown
                </button>
              </div>
            </div>
          </section>

          <section className="glass-panel glass-panel-gold" style={{ padding: 20, display: "grid", placeItems: "center", textAlign: "center", overflow: "hidden" }}>
            <OmnisCore size="hero" ariaLabel="Live preview of OMNIS Living Core" />
            <p className="eyebrow" style={{ marginTop: 8 }}>TRUE-TO-LOGO LIVING CORE</p>
            <p className="muted" style={{ maxWidth: 320, margin: 0 }}>
              Reacts continuously to keystrokes, reasoning, streaming tokens, memory recall, and workflow progress.
            </p>
          </section>
        </div>
      )}

      {tab === "workspace" && (
        <section className="glass-panel" style={{ padding: 20, display: "grid", gap: 16 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div>
              <strong>Default Workspace Mode</strong>
              <p className="muted" style={{ margin: "4px 0 0" }}>Switch anytime via Ctrl+1 (Focus), Ctrl+2 (Builder), Ctrl+3 (Research).</p>
            </div>
            <div className="omnis-mode-group">
              {(["focus", "builder", "research"] as WorkspaceMode[]).map((m) => (
                <button key={m} type="button" className={`omnis-mode-btn ${workspaceMode === m ? "active" : ""}`} onClick={() => setWorkspaceMode(m)}>
                  {m.charAt(0).toUpperCase() + m.slice(1)}
                </button>
              ))}
            </div>
          </div>
          <div style={{ borderTop: "1px solid var(--border)", paddingTop: 14, display: "grid", gap: 12 }} data-testid="os-notifications-settings">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <div>
                <p className="eyebrow" style={{ margin: "0 0 2px" }}>REAL-TIME OS NOTIFICATIONS &amp; TRAY ALERTS</p>
                <strong>Native Windows Toasts &amp; Quiet Hours</strong>
                <p className="muted" style={{ margin: "4px 0 0" }}>
                  High-signal alerts only (Approvals, Workflows, Stabilization &amp; Urgent Google events) with click-to-focus routing.
                </p>
              </div>
              <button type="button" className="btn-gold" onClick={() => void triggerTestOsAlert()}>
                Send Test Alert
              </button>
            </div>

            <div className="omnis-grid-2" style={{ gap: 10 }}>
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5 }}>
                <input
                  type="checkbox"
                  checked={notifPrefs?.os_toasts_enabled !== false}
                  onChange={(e) => void updateNotifPref({ os_toasts_enabled: e.target.checked })}
                />
                Enable native Windows OS toast alerts
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5 }}>
                <input
                  type="checkbox"
                  checked={Boolean(notifPrefs?.muted)}
                  onChange={(e) => void updateNotifPref({ muted: e.target.checked })}
                />
                Mute all real-time notifications
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5 }}>
                <input
                  type="checkbox"
                  checked={notifPrefs?.alert_approvals !== false}
                  onChange={(e) => void updateNotifPref({ alert_approvals: e.target.checked })}
                />
                Approval gates required
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5 }}>
                <input
                  type="checkbox"
                  checked={notifPrefs?.alert_workflows !== false}
                  onChange={(e) => void updateNotifPref({ alert_workflows: e.target.checked })}
                />
                Workflow completed / failed
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5 }}>
                <input
                  type="checkbox"
                  checked={notifPrefs?.alert_stabilization !== false}
                  onChange={(e) => void updateNotifPref({ alert_stabilization: e.target.checked })}
                />
                Core Stabilization / Panic triggered
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5 }}>
                <input
                  type="checkbox"
                  checked={notifPrefs?.alert_google_urgent !== false}
                  onChange={(e) => void updateNotifPref({ alert_google_urgent: e.target.checked })}
                />
                Urgent Google Calendar &amp; Gmail alerts
              </label>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap", paddingTop: 6 }}>
              <label style={{ display: "inline-flex", alignItems: "center", gap: 8, fontSize: 12.5 }}>
                <input
                  type="checkbox"
                  checked={Boolean(notifPrefs?.quiet_hours_enabled)}
                  onChange={(e) => void updateNotifPref({ quiet_hours_enabled: e.target.checked })}
                />
                Quiet Hours
              </label>
              <span className="muted" style={{ fontSize: 12 }}>From</span>
              <select
                className="glass-select"
                style={{ width: 92 }}
                aria-label="Quiet hours start"
                value={Number(notifPrefs?.quiet_start_hour ?? 22)}
                onChange={(e) => void updateNotifPref({ quiet_start_hour: Number(e.target.value) })}
              >
                {Array.from({ length: 24 }, (_, h) => (
                  <option key={h} value={h}>{String(h).padStart(2, "0")}:00</option>
                ))}
              </select>
              <span className="muted" style={{ fontSize: 12 }}>to</span>
              <select
                className="glass-select"
                style={{ width: 92 }}
                aria-label="Quiet hours end"
                value={Number(notifPrefs?.quiet_end_hour ?? 7)}
                onChange={(e) => void updateNotifPref({ quiet_end_hour: Number(e.target.value) })}
              >
                {Array.from({ length: 24 }, (_, h) => (
                  <option key={h} value={h}>{String(h).padStart(2, "0")}:00</option>
                ))}
              </select>
              {Boolean(notifPrefs?.in_quiet_hours_now) && (
                <span className="badge badge-gold">Quiet Hours Active</span>
              )}
            </div>
          </div>
          <div style={{ borderTop: "1px solid var(--border)", paddingTop: 14, display: "grid", gap: 10 }} data-testid="signature-voice-settings">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <div>
                <p className="eyebrow" style={{ margin: "0 0 2px" }}>SIGNATURE BUILT-IN OMNIS VOICE · ZERO USER API KEYS</p>
                <strong>Universal Built-In Voice (Identical Across Offline / Online / Hybrid)</strong>
                <p className="muted" style={{ margin: "4px 0 0" }}>
                  Built-in local speech synthesis &amp; microphone STT synchronized with the Living Core — no API keys required.
                </p>
              </div>
              <button
                type="button"
                className="btn-gold"
                onClick={() => {
                  void speakWithOmnisVoice("OMNIS personal intelligence voice online. Local, hybrid, and online modes are synchronized.");
                  setNotice("Playing built-in Signature OMNIS Voice preview.");
                }}
              >
                ▶ Preview Signature Voice
              </button>
            </div>
            <div className="omnis-grid-3" style={{ gap: 10 }}>
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5 }}>
                <input
                  type="checkbox"
                  checked={voicePrefs?.voice_output_enabled !== false}
                  onChange={(e) => {
                    void api.updateVoicePreferences?.({ voice_output_enabled: e.target.checked }).then((v) => {
                      if (v) setVoicePrefs(v as Record<string, unknown>);
                      setNotice("Voice preferences updated.");
                    });
                  }}
                />
                Enable OMNIS Voice Output
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5 }}>
                <input
                  type="checkbox"
                  checked={Boolean(voicePrefs?.auto_speak_responses)}
                  onChange={(e) => {
                    void api.updateVoicePreferences?.({ auto_speak_responses: e.target.checked }).then((v) => {
                      if (v) setVoicePrefs(v as Record<string, unknown>);
                      setNotice("Auto-speak preference saved.");
                    });
                  }}
                />
                Auto-speak assistant replies
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5 }}>
                <input
                  type="checkbox"
                  checked={voicePrefs?.auto_submit_stt !== false}
                  onChange={(e) => {
                    void api.updateVoicePreferences?.({ auto_submit_stt: e.target.checked }).then((v) => {
                      if (v) setVoicePrefs(v as Record<string, unknown>);
                      setNotice("Auto-submit voice command saved.");
                    });
                  }}
                />
                Auto-send after speaking
              </label>
            </div>
          </div>
        </section>
      )}

      {tab === "google" && (
        <section className="glass-panel glass-panel-gold" style={{ padding: 22 }}>
          <p className="eyebrow">GOOGLE WORKSPACE INTEGRATION</p>
          <h3 style={{ margin: "0 0 8px" }}>One-Click Google Sign-In</h3>
          <p className="muted" style={{ margin: "0 0 16px" }}>
            Connect Gmail, Drive, Docs, Sheets, and Calendar with approval-gated actions.
          </p>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
            <Link to="/google" className="btn-gold">
              ✦ Open Google Workspace Center ↗
            </Link>
            <button type="button" className="btn-glass" onClick={() => void startGoogleSignIn()}>
              Quick Sign in with Google
            </button>
            <button
              type="button"
              className="btn-glass"
              onClick={() => void api.syncGoogleSuite?.().then(() => setNotice("Google Workspace synced."))}
            >
              Sync Now
            </button>
            <button
              type="button"
              className="btn-glass btn-danger"
              onClick={() => void api.logoutGoogleSuite?.({ revoke: true }).then(() => setNotice("Revoked & disconnected Google account."))}
            >
              Revoke &amp; Sign Out
            </button>
            <span className="badge">
              Status: {Boolean((googleDash?.status as Record<string, unknown> | undefined)?.signed_in) ? "Connected" : "Not signed in"}
            </span>
          </div>
        </section>
      )}

      {tab === "plugins" && (
        <div style={{ display: "grid", gap: 14 }}>
          <section className="glass-panel glass-panel-gold" style={{ padding: 18 }}>
            <p className="eyebrow">V2 EXTENSIBILITY SLOTS</p>
            <div className="omnis-grid-3" style={{ marginTop: 10 }}>
              <div className="omnis-brain-section">
                <header><span>OmniRoute Plugin</span><b>READY</b></header>
                <p className="muted" style={{ margin: 0 }}>Unified multi-API intelligent routing with shared OMNIS context.</p>
              </div>
              <div className="omnis-brain-section">
                <header><span>Ponytail Plugin</span><b>READY</b></header>
                <p className="muted" style={{ margin: 0 }}>Modular workflow automation &amp; developer tool extensions.</p>
              </div>
              <div className="omnis-brain-section">
                <header><span>OS Device Automation</span><b>GATED</b></header>
                <p className="muted" style={{ margin: 0 }}>Permission-gated app launch, window control &amp; local task execution.</p>
              </div>
            </div>
          </section>

          <section className="glass-panel" style={{ padding: 18 }}>
            <p className="eyebrow">INSTALLED CORE PLUGINS ({plugins.length})</p>
            {plugins.length === 0 ? (
              <p className="muted" style={{ margin: 0 }}>Connect backend to inspect installed plugins.</p>
            ) : (
              <div style={{ display: "grid", gap: 8 }}>
                {plugins.map((pl) => {
                  const id = String(pl.id ?? "");
                  const enabled = Boolean(pl.enabled);
                  return (
                    <div key={id} className="omnis-brain-section" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <div>
                        <strong>{String(pl.name ?? id)}</strong>
                        <p className="muted" style={{ margin: "2px 0 0", fontSize: 11.5 }}>{String(pl.description ?? "")}</p>
                      </div>
                      <button
                        type="button"
                        className={enabled ? "btn-gold" : "btn-glass"}
                        style={{ padding: "5px 12px" }}
                        onClick={() =>
                          void api.configurePlugin(id, { enabled: !enabled }).then(() => {
                            setPlugins((prev) => prev.map((x) => (x.id === id ? { ...x, enabled: !enabled } : x)));
                          })
                        }
                      >
                        {enabled ? "Enabled" : "Disabled"}
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </div>
      )}

      {tab === "world" && (
        <section className="glass-panel" style={{ padding: 20 }}>
          <p className="eyebrow">LIVE WORLD KNOWLEDGE</p>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
            <h3 style={{ margin: 0 }}>World Awareness RSS Feed Sync</h3>
            <button
              type="button"
              className="btn-gold"
              onClick={() =>
                void api.syncWorldAwareness?.().then((res) => {
                  setWorldData(res);
                  setNotice("Synced live world awareness feeds.");
                })
              }
            >
              ↻ Sync Live Feeds
            </button>
          </div>
          <p className="muted" style={{ margin: 0 }}>
            Recorded events:{" "}
            <strong>{Array.isArray(worldData?.events) ? worldData.events.length : 0}</strong> · Clearly separated from local offline weights.
          </p>
        </section>
      )}

      {tab === "privacy" && (
        <section className="glass-panel" style={{ padding: 20 }}>
          <p className="eyebrow">OMNIS TRUST ARCHITECTURE</p>
          <h3 style={{ margin: "0 0 8px" }}>Local-First Security &amp; Explicit Approval Gates</h3>
          <p className="muted" style={{ margin: "0 0 14px", lineHeight: 1.6 }}>
            Electron sandbox enabled, strict IPC allowlist, Python &amp; Electron secret redaction, SHA-256 locked
            acceptance tests, verified SQLite pre-migration backups, and workspace boundary enforcement.
          </p>
          <div style={{ display: "flex", gap: 10 }}>
            <Link to="/activity" className="btn-gold">Review Approval Queue →</Link>
            <Link to="/models" className="btn-glass">Manage Local / Online Routing</Link>
          </div>
        </section>
      )}
    </div>
  );
}
