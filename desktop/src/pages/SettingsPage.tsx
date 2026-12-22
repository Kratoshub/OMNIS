import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type Json } from "../api/client";
import { OmnisCore } from "../components/OmnisCore";
import { useAppStore } from "../state/app-store";
import { speakWithOmnisVoice } from "../utils/omnisVoice";
import {
  type AwakeningPace,
  type GraphicsTier,
  type ThemeMode,
  type WorkspaceMode,
  useCoreStore,
} from "../state/core-store";

type SettingsTab = "appearance" | "profile" | "workspace" | "google" | "plugins" | "privacy" | "guide" | "support";

export function SettingsPage() {
  const refresh = useAppStore((s) => s.refresh);
  const [tab, setTab] = useState<SettingsTab>("appearance");
  const [googleDash, setGoogleDash] = useState<Json | null>(null);
  const [plugins, setPlugins] = useState<Json[]>([]);
  const [profileInfo, setProfileInfo] = useState<Record<string, unknown> | null>(null);
  const [ownerMeta, setOwnerMeta] = useState<{
    primary_role: string;
    communication_style: string;
    preferred_title: string;
    primary_focus: string;
    timezone: string;
  }>({
    primary_role: "general",
    communication_style: "balanced",
    preferred_title: "",
    primary_focus: "",
    timezone: "",
  });
  const [editingOwnerName, setEditingOwnerName] = useState(false);
  const [ownerNameDraft, setOwnerNameDraft] = useState("");
  const [savingOwnerName, setSavingOwnerName] = useState(false);
  const [firewallInfo, setFirewallInfo] = useState<Record<string, unknown> | null>(null);
  const [scanInput, setScanInput] = useState("");
  const [scanUrl, setScanUrl] = useState("");
  const [scanResult, setScanResult] = useState<Record<string, unknown> | null>(null);
  const [deleteConfirm, setDeleteConfirm] = useState("");
  const [resetBusy, setResetBusy] = useState(false);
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
    if (tab === "profile") {
      void api.profileOverview?.().then((p) => {
        const rec = p as Record<string, unknown>;
        setProfileInfo(rec);
        setOwnerNameDraft(String(rec?.owner_name ?? ""));
      }).catch(() => setProfileInfo(null));
      void api.onboardingStatus?.().then((ob) => {
        if (ob?.owner_profile) {
          setOwnerMeta({
            primary_role: ob.owner_profile.primary_role || "general",
            communication_style: ob.owner_profile.communication_style || "balanced",
            preferred_title: ob.owner_profile.preferred_title || "",
            primary_focus: ob.owner_profile.primary_focus || "",
            timezone: ob.owner_profile.timezone || "",
          });
        }
      }).catch(() => {});
    } else if (tab === "guide" && !profileInfo) {
      void api.profileOverview?.().then((p) => {
        const rec = p as Record<string, unknown>;
        setProfileInfo(rec);
      }).catch(() => {});
    } else if (tab === "workspace") {
      void api.notificationPreferences?.().then((p) => setNotifPrefs(p as Record<string, unknown>)).catch(() => {});
      void api.voiceStatus?.().then((v) => setVoicePrefs(v as Record<string, unknown>)).catch(() => {});
    } else if (tab === "google") {
      void api.googleDashboard?.().then(setGoogleDash).catch(() => setGoogleDash(null));
    } else if (tab === "plugins") {
      void api.plugins?.(true).then((list) => setPlugins(Array.isArray(list) ? list : [])).catch(() => setPlugins([]));
    } else if (tab === "privacy") {
      void api.firewallStatus?.().then((f) => setFirewallInfo(f as Record<string, unknown>)).catch(() => setFirewallInfo(null));
    }
  }, [tab]);

  const handleSaveOwnerName = async () => {
    const trimmed = ownerNameDraft.trim();
    if (!trimmed || savingOwnerName) return;
    setSavingOwnerName(true);
    setNotice("");
    try {
      await api.saveOnboardingOwner({
        display_name: trimmed,
        primary_role: ownerMeta.primary_role,
        communication_style: ownerMeta.communication_style,
        preferred_title: ownerMeta.preferred_title,
        primary_focus: ownerMeta.primary_focus,
        timezone: ownerMeta.timezone,
      });
      try {
        localStorage.setItem("omnis.owner_name", trimmed);
      } catch {
        // ignore storage errors
      }
      setProfileInfo((prev) => ({ ...(prev ?? {}), owner_name: trimmed }));
      setEditingOwnerName(false);
      window.dispatchEvent(new CustomEvent("omnis:owner-updated", { detail: { displayName: trimmed } }));
      setNotice(`Display name updated to "${trimmed}".`);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not update display name.");
    } finally {
      setSavingOwnerName(false);
    }
  };

  const handleDeleteOmnisData = async () => {
    if (resetBusy || deleteConfirm.trim().toUpperCase() !== "DELETE OMNIS DATA") return;
    setResetBusy(true);
    setNotice("");
    try {
      await api.factoryResetOmnisData?.(deleteConfirm.trim());
      try {
        localStorage.removeItem("omnis.onboarding_dismissed");
        localStorage.removeItem("omnis.owner_name");
        localStorage.removeItem("omnis.active_project_id");
        localStorage.removeItem("omnis.messages");
      } catch {
        // ignore storage errors
      }
      setDeleteConfirm("");
      await refresh();
      setNotice("All OMNIS user data deleted cleanly (installed Ollama models preserved). Launching Setup Wizard...");
      window.dispatchEvent(new Event("omnis:open-onboarding"));
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not reset OMNIS data.");
    } finally {
      setResetBusy(false);
    }
  };

  const handleFirewallScan = async () => {
    if (!scanInput.trim() && !scanUrl.trim()) return;
    try {
      const res = await api.firewallScan?.({ text: scanInput, url: scanUrl });
      if (res) setScanResult(res as Record<string, unknown>);
      void api.firewallStatus?.().then((f) => setFirewallInfo(f as Record<string, unknown>)).catch(() => {});
    } catch {
      setNotice("Firewall scan unavailable.");
    }
  };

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
            ["profile", "Profile"],
            ["workspace", "Workspace & Voice"],
            ["google", "Google Suite Sign-In"],
            ["plugins", "Plugins & Automation"],
            ["privacy", "Firewall & Trust"],
            ["guide", "Guide"],
            ["support", "Contact & Support"],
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

      {tab === "profile" && (
        <div style={{ display: "grid", gap: 16 }} data-testid="settings-profile-section">
          <section className="glass-panel glass-panel-gold" style={{ padding: 22, display: "grid", gap: 14 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <div>
                <p className="eyebrow">PERSONAL INTELLIGENCE PROFILE</p>
                {editingOwnerName ? (
                  <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", margin: "4px 0 6px" }}>
                    <input
                      className="glass-input"
                      aria-label="Edit display name"
                      data-testid="profile-owner-name-input"
                      value={ownerNameDraft}
                      onChange={(e) => setOwnerNameDraft(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") void handleSaveOwnerName();
                        if (e.key === "Escape") {
                          setEditingOwnerName(false);
                          setOwnerNameDraft(String(profileInfo?.owner_name ?? ""));
                        }
                      }}
                      placeholder="Enter your display name"
                      style={{ minWidth: 210, padding: "6px 10px", fontSize: 14 }}
                      autoFocus
                    />
                    <button
                      type="button"
                      className="btn-gold"
                      data-testid="profile-save-name-btn"
                      disabled={savingOwnerName || !ownerNameDraft.trim()}
                      onClick={() => void handleSaveOwnerName()}
                      style={{ padding: "6px 12px", fontSize: 12 }}
                    >
                      {savingOwnerName ? "Saving…" : "Save Name"}
                    </button>
                    <button
                      type="button"
                      className="btn-glass"
                      disabled={savingOwnerName}
                      onClick={() => {
                        setEditingOwnerName(false);
                        setOwnerNameDraft(String(profileInfo?.owner_name ?? ""));
                      }}
                      style={{ padding: "6px 10px", fontSize: 12 }}
                    >
                      Cancel
                    </button>
                  </div>
                ) : (
                  <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", marginBottom: 4 }}>
                    <h2 style={{ margin: 0, fontSize: 20 }} data-testid="profile-owner-name-heading">
                      {String(profileInfo?.owner_name ?? "OMNIS Owner")}
                    </h2>
                    <button
                      type="button"
                      className="btn-glass"
                      data-testid="profile-edit-name-btn"
                      onClick={() => {
                        setOwnerNameDraft(String(profileInfo?.owner_name ?? ""));
                        setEditingOwnerName(true);
                      }}
                      style={{ padding: "4px 10px", fontSize: 11.5 }}
                    >
                      ✎ Edit Name
                    </button>
                  </div>
                )}
                <span className="muted mono" style={{ fontSize: 11.5 }}>
                  Installed: {String((profileInfo?.install as Record<string, unknown> | undefined)?.installed_date ?? "Today")} ·{" "}
                  {String((profileInfo?.install as Record<string, unknown> | undefined)?.days_active ?? 0)} day(s) active
                </span>
              </div>
              <div className="omnis-chip-row">
                <span className="badge badge-emerald">
                  {profileInfo?.firewall_active !== false ? "● Firewall Active" : "Firewall Off"}
                </span>
                <span className="badge badge-cyan">
                  {String(profileInfo?.ollama_models_count ?? 0)} Local Model(s)
                </span>
              </div>
            </div>

            <div className="omnis-grid-4">
              <div className="omnis-brain-section">
                <p className="eyebrow" style={{ margin: "0 0 4px" }}>WORKSPACES</p>
                <strong style={{ fontSize: 20 }}>{String(profileInfo?.projects_count ?? 0)}</strong>
              </div>
              <div className="omnis-brain-section">
                <p className="eyebrow" style={{ margin: "0 0 4px" }}>SECOND BRAIN</p>
                <strong style={{ fontSize: 20 }}>{String(profileInfo?.memories_count ?? 0)}</strong>
              </div>
              <div className="omnis-brain-section">
                <p className="eyebrow" style={{ margin: "0 0 4px" }}>GOOGLE WORKSPACE</p>
                <strong style={{ fontSize: 13 }}>
                  {profileInfo?.google_connected ? String(profileInfo.google_email || "Connected") : "Not connected"}
                </strong>
              </div>
              <div className="omnis-brain-section">
                <p className="eyebrow" style={{ margin: "0 0 4px" }}>AUDIT INTEGRITY</p>
                <strong style={{ fontSize: 14, color: "var(--emerald)" }}>
                  {profileInfo?.audit_chain_valid !== false ? "SHA-256 Verified" : "Check Log"}
                </strong>
              </div>
            </div>

            {Array.isArray(profileInfo?.ollama_models) && (profileInfo.ollama_models as string[]).length > 0 && (
              <div>
                <p className="eyebrow" style={{ marginBottom: 6 }}>INSTALLED OLLAMA MODELS (ALWAYS PRESERVED ON DATA RESET)</p>
                <div className="omnis-chip-row">
                  {(profileInfo.ollama_models as string[]).map((m) => (
                    <span key={m} className="badge badge-cyan mono">{m}</span>
                  ))}
                </div>
              </div>
            )}
          </section>

          <section
            className="glass-panel"
            data-testid="delete-omnis-data-card"
            style={{ padding: 22, borderColor: "rgba(239, 68, 68, 0.38)", display: "grid", gap: 12 }}
          >
            <div>
              <p className="eyebrow" style={{ color: "var(--crimson)" }}>FACTORY RESET · CLEAN START</p>
              <h3 style={{ margin: "0 0 6px" }}>Delete OMNIS Data</h3>
              <p className="muted" style={{ margin: 0, lineHeight: 1.55, fontSize: 12.5 }}>
                Permanently deletes all your OMNIS conversations, memories, registered project records, Google tokens &amp; cache,
                notifications, preferences, and analytics — <strong>while keeping all installed Ollama models intact</strong> — then
                immediately opens the Setup Wizard so you can start OMNIS cleanly from scratch.
              </p>
            </div>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
              <input
                className="glass-input mono"
                style={{ flex: 1, minWidth: 220 }}
                aria-label="Confirm delete OMNIS data"
                placeholder='Type "DELETE OMNIS DATA" to enable reset'
                value={deleteConfirm}
                onChange={(e) => setDeleteConfirm(e.target.value)}
              />
              <button
                type="button"
                className="btn-glass btn-danger"
                data-testid="delete-omnis-data-btn"
                disabled={resetBusy || deleteConfirm.trim().toUpperCase() !== "DELETE OMNIS DATA"}
                onClick={() => void handleDeleteOmnisData()}
              >
                {resetBusy ? "Wiping User Data…" : "Delete OMNIS Data"}
              </button>
            </div>
          </section>
        </div>
      )}

      {tab === "privacy" && (
        <div style={{ display: "grid", gap: 16 }} data-testid="omnis-security-firewall-panel">
          <section className="glass-panel glass-panel-gold" style={{ padding: 20, display: "grid", gap: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <div>
                <p className="eyebrow">OMNIS MAXIMUM SECURITY FIREWALL</p>
                <h3 style={{ margin: "0 0 4px" }}>Defense-in-Depth Protection &amp; Tamper-Evident Audit Chain</h3>
              </div>
              <span className="badge badge-emerald">
                {Boolean((firewallInfo?.audit_chain as Record<string, unknown> | undefined)?.valid ?? true)
                  ? "● SHA-256 Chain Verified"
                  : "⚠ Chain Tampered"}
              </span>
            </div>

            <div className="omnis-grid-3" style={{ gap: 8 }}>
              {(Array.isArray(firewallInfo?.protections)
                ? (firewallInfo.protections as Array<{ id: string; label: string; active: boolean }>)
                : [
                    { id: "prompt_injection", label: "Prompt & Indirect Injection Sanitizer", active: true },
                    { id: "ssrf_guard", label: "SSRF Private/Metadata IP Blocker", active: true },
                    { id: "path_boundary", label: "Path-Traversal & Symlink Guard", active: true },
                    { id: "secret_scrub", label: "Secret & .env Leak Prevention", active: true },
                    { id: "origin_csrf", label: "Localhost Origin / CSRF Firewall", active: true },
                    { id: "audit_chain", label: "SHA-256 Audit Chain", active: true },
                  ]
              ).map((p) => (
                <div key={p.id} className="omnis-brain-section" style={{ padding: "8px 10px" }}>
                  <span style={{ fontSize: 12, display: "flex", alignItems: "center", gap: 7 }}>
                    <span className={`live-dot ${p.active ? "emerald" : "crimson"}`} />
                    {p.label}
                  </span>
                </div>
              ))}
            </div>

            {/* Live Firewall Threat Scanner */}
            <div style={{ display: "grid", gap: 8, paddingTop: 8, borderTop: "1px solid var(--border)" }}>
              <p className="eyebrow" style={{ margin: 0 }}>LIVE FIREWALL THREAT SCANNER</p>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <input
                  className="glass-input"
                  style={{ flex: 1, minWidth: 200 }}
                  placeholder="Test prompt-injection or secret leak text…"
                  value={scanInput}
                  onChange={(e) => setScanInput(e.target.value)}
                />
                <input
                  className="glass-input mono"
                  style={{ flex: 1, minWidth: 200 }}
                  placeholder="Test outbound URL (e.g. http://169.254.169.254)…"
                  value={scanUrl}
                  onChange={(e) => setScanUrl(e.target.value)}
                />
                <button type="button" className="btn-gold" onClick={() => void handleFirewallScan()}>
                  Scan Now
                </button>
              </div>
              {scanResult && (
                <div className="omnis-brain-section mono" style={{ fontSize: 11.5 }}>
                  Status: <strong style={{ color: scanResult.safe ? "var(--emerald)" : "var(--crimson)" }}>
                    {scanResult.safe ? "CLEAN" : "THREAT BLOCKED / SANITIZED"}
                  </strong>{" "}
                  · Secrets scrubbed: {String(scanResult.secrets_scrubbed ?? 0)}
                  {scanResult.url_check
                    ? ` · URL: ${(scanResult.url_check as Record<string, unknown>).allowed ? "Allowed" : String((scanResult.url_check as Record<string, unknown>).reason)}`
                    : ""}
                </div>
              )}
            </div>

            <div style={{ display: "flex", gap: 10 }}>
              <Link to="/activity" className="btn-gold">Review Approval Queue →</Link>
              <Link to="/world" className="btn-glass">Open World Awareness →</Link>
            </div>
          </section>
        </div>
      )}

      {tab === "guide" && (
        <div style={{ display: "grid", gap: 16 }} data-testid="settings-guide-section">
          <section className="glass-panel glass-panel-gold" style={{ padding: 22, display: "grid", gap: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
              <div>
                <p className="eyebrow">OMNIS V2.0 · PERSONAL INTELLIGENCE USER GUIDE</p>
                <h2 style={{ margin: "0 0 4px", fontSize: 20 }}>How to Get the Most Out of OMNIS</h2>
                <p className="muted" style={{ margin: 0, maxWidth: 640, fontSize: 12.5, lineHeight: 1.5 }}>
                  OMNIS lives permanently on your machine — your projects, memory, workspace, and AI models in one
                  private local-first OS. Replay the interactive arrow-guided tour anytime below.
                </p>
              </div>
              <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="btn-gold"
                  data-testid="settings-start-tutorial-btn"
                  onClick={() => {
                    let storedName = String(profileInfo?.owner_name ?? "");
                    if (!storedName) {
                      try {
                        storedName = localStorage.getItem("omnis.owner_name") ?? "Owner";
                      } catch {
                        storedName = "Owner";
                      }
                    }
                    window.dispatchEvent(
                      new CustomEvent("omnis:start-tutorial", {
                        detail: { ownerName: storedName || "Owner" },
                      }),
                    );
                  }}
                >
                  ✦ Start Interactive Tutorial
                </button>
                <button
                  type="button"
                  className="btn-glass"
                  onClick={() => window.dispatchEvent(new Event("omnis:open-onboarding"))}
                >
                  Re-open Setup Wizard
                </button>
              </div>
            </div>
          </section>

          <div className="omnis-grid-2" style={{ gap: 14 }}>
            <section className="glass-panel" style={{ padding: 18, display: "grid", gap: 8 }}>
              <p className="eyebrow" style={{ margin: 0 }}>01 · CHAT &amp; EVIDENCE-FIRST ROUTING</p>
              <h3 style={{ margin: 0, fontSize: 15 }}>Universal AI Workspace</h3>
              <p className="muted" style={{ margin: 0, fontSize: 12.5, lineHeight: 1.55 }}>
                Ask naturally in your own words. OMNIS&apos;s 8-domain <strong>BrainIntentRouter</strong> routes each
                question to the exact context it needs — whether general knowledge, coding, live web search, Project
                Brain, or Google Workspace. Attach PDFs, CSVs, Word docs, or images, or click the mic for local Voice
                input &amp; spoken replies.
              </p>
              <Link to="/workspace" className="btn-glass" style={{ justifySelf: "start", padding: "5px 12px", fontSize: 11.5 }}>
                Open Chat →
              </Link>
            </section>

            <section className="glass-panel" style={{ padding: 18, display: "grid", gap: 8 }}>
              <p className="eyebrow" style={{ margin: 0 }}>02 · SKILLS: APP BUILDER &amp; DATA ANALYSIS</p>
              <h3 style={{ margin: 0, fontSize: 15 }}>Workflow Studio</h3>
              <p className="muted" style={{ margin: 0, fontSize: 12.5, lineHeight: 1.55 }}>
                Switch between two built-in Skills: <strong>Application Builder</strong> (9-stage autonomous full-stack
                engineering with pause/resume, upgrades, and 1-click Live App Runner) and{" "}
                <strong>Data Analysis</strong> (upload CSV, Excel, JSON, or Parquet datasets, ask questions in plain
                English with verified read-only SQL, and export 200-DPI OMNIS-branded PDFs).
              </p>
              <Link to="/workflows" className="btn-glass" style={{ justifySelf: "start", padding: "5px 12px", fontSize: 11.5 }}>
                Open Workflow Studio →
              </Link>
            </section>

            <section className="glass-panel" style={{ padding: 18, display: "grid", gap: 8 }}>
              <p className="eyebrow" style={{ margin: 0 }}>03 · REPOSITORY ARCHITECTURE</p>
              <h3 style={{ margin: 0, fontSize: 15 }}>Project Brain &amp; Live App Runner</h3>
              <p className="muted" style={{ margin: 0, fontSize: 12.5, lineHeight: 1.55 }}>
                Import any local Git repository to map AST symbols, dependencies, blast radius, and technical debt.
                Every project stays isolated with its own memory. Review surgical diffs behind approval gates and
                launch FastAPI, Flask, Vite, React, Next.js, Streamlit, or Express apps in 1 click.
              </p>
              <Link to="/projects" className="btn-glass" style={{ justifySelf: "start", padding: "5px 12px", fontSize: 11.5 }}>
                Open Project Brain →
              </Link>
            </section>

            <section className="glass-panel glass-panel-gold" style={{ padding: 18, display: "grid", gap: 8 }}>
              <p className="eyebrow" style={{ margin: 0 }}>04 · HOW TO SET UP OMNIROUTE (FREE FRONTIER AI)</p>
              <h3 style={{ margin: 0, fontSize: 15 }}>3-Mode AI Routing, OmniRoute &amp; 1-Click Air-Gap</h3>
              <ol className="muted" style={{ margin: 0, paddingLeft: 18, fontSize: 12.3, lineHeight: 1.6, display: "grid", gap: 4 }}>
                <li>Open <strong>Models</strong> in the left dock and select <strong>Online (OmniRoute)</strong> or <strong>Hybrid</strong>.</li>
                <li>Click <strong>Start / Connect OmniRoute</strong> — once configured, OMNIS auto-connects on every future startup.</li>
                <li>Sign in once to any free frontier provider (OpenAI Codex, GitHub Copilot, Gemini, GLM) and watch your live daily token allowance in the Topbar.</li>
                <li>Need strict offline privacy? Click <strong>Internet · Web ON</strong> in the Topbar to lock OMNIS into <strong>Air-Gapped Local</strong> mode in 1 click.</li>
              </ol>
              <Link to="/models" className="btn-gold" style={{ justifySelf: "start", padding: "5px 12px", fontSize: 11.5 }}>
                Open Model Manager &amp; OmniRoute →
              </Link>
            </section>

            <section className="glass-panel" style={{ padding: 18, display: "grid", gap: 8 }}>
              <p className="eyebrow" style={{ margin: 0 }}>05 · GOOGLE WORKSPACE &amp; SECOND BRAIN</p>
              <h3 style={{ margin: 0, fontSize: 15 }}>Approval-Gated Sync &amp; Self-Maintaining Memory</h3>
              <p className="muted" style={{ margin: 0, fontSize: 12.5, lineHeight: 1.55 }}>
                Connect Gmail, Calendar, Drive, Docs, Sheets, Tasks, Contacts, Meet &amp; Forms with DPAPI-encrypted
                tokens. OMNIS extracts Mail-to-To-Do proposals and drafts contextual replies —{" "}
                <strong>never sending an email or modifying data without your explicit approval</strong>. Your Second
                Brain auto-compacts and deduplicates safely in local SQLite.
              </p>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <Link to="/google" className="btn-glass" style={{ padding: "5px 12px", fontSize: 11.5 }}>
                  Google Workspace →
                </Link>
                <Link to="/memory" className="btn-glass" style={{ padding: "5px 12px", fontSize: 11.5 }}>
                  Memory Bank →
                </Link>
              </div>
            </section>

            <section className="glass-panel" style={{ padding: 18, display: "grid", gap: 8 }}>
              <p className="eyebrow" style={{ margin: 0 }}>06 · KEYBOARD SHORTCUTS &amp; SAFETY</p>
              <h3 style={{ margin: 0, fontSize: 15 }}>Fast Navigation &amp; Panic Button</h3>
              <div style={{ display: "grid", gap: 6, fontSize: 12 }}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <span className="muted">Open Universal Command Palette</span>
                  <kbd className="badge badge-cyan mono">Ctrl + K</kbd>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <span className="muted">Switch Focus / Builder / Research Mode</span>
                  <kbd className="badge badge-cyan mono">Ctrl + 1 / 2 / 3</kbd>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <span className="muted">Focus Chat Composer Immediately</span>
                  <kbd className="badge badge-cyan mono">/</kbd>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <span className="muted">Dismiss Drawers, Modals, or Tutorial</span>
                  <kbd className="badge badge-cyan mono">Esc</kbd>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <span className="muted">Fast Reload OMNIS Environment</span>
                  <kbd className="badge badge-cyan mono">Ctrl + Shift + R</kbd>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <span className="muted">Emergency Core Stabilize / Panic Stop</span>
                  <kbd className="badge badge-gold mono">Ctrl + Shift + Esc</kbd>
                </div>
              </div>
            </section>
          </div>
        </div>
      )}

      {tab === "support" && (
        <div style={{ display: "grid", gap: 16 }} data-testid="settings-support-section">
          <section className="glass-panel glass-panel-gold" style={{ padding: 22, display: "grid", gap: 12 }}>
            <p className="eyebrow" style={{ margin: 0 }}>ABOUT OMNIS V2.0</p>
            <h2 style={{ margin: 0, fontSize: 21 }}>Local-First Personal Intelligence Operating System</h2>
            <p className="muted" style={{ margin: 0, fontSize: 13, lineHeight: 1.65, maxWidth: 760 }}>
              <strong>OMNIS</strong> is a local-first Personal Intelligence Operating System created by{" "}
              <strong>Siva Balaji</strong>. It unifies your projects (<strong>Project Brain</strong>), long-term
              memory (<strong>Second Brain</strong>), autonomous full-stack engineering &amp; verified data analytics
              (<strong>Workflow Studio</strong>), approval-gated <strong>Google Workspace Intelligence</strong>, and
              flexible <strong>3-Mode AI Routing</strong> (Local Ollama, Free Online Frontier via OmniRoute, and Hybrid
              BYOK) inside one permanent, private desktop environment.
            </p>
            <div className="omnis-chip-row">
              <span className="badge badge-gold">Version 2.0.0</span>
              <span className="badge badge-emerald">100% Local-First Privacy</span>
              <span className="badge badge-cyan">Your System · Your Rules · Your Intelligence</span>
            </div>
          </section>

          <div className="omnis-grid-2" style={{ gap: 14 }}>
            <section className="glass-panel" style={{ padding: 20, display: "grid", gap: 10 }}>
              <p className="eyebrow" style={{ margin: 0 }}>DIRECT SUPPORT &amp; FEEDBACK</p>
              <h3 style={{ margin: 0, fontSize: 16 }}>Contact Support</h3>
              <p className="muted" style={{ margin: 0, fontSize: 12.6, lineHeight: 1.55 }}>
                Found a bug, need help setting up OmniRoute or Google Workspace, or have a feature suggestion? Reach out
                directly to the OMNIS creator &amp; maintainer:
              </p>
              <div
                className="omnis-brain-section"
                style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}
              >
                <a
                  href="mailto:sivabalajipilla@gmail.com?subject=OMNIS%20V2%20Support"
                  className="mono"
                  style={{ color: "var(--cyan)", fontSize: 13, textDecoration: "underline" }}
                >
                  sivabalajipilla@gmail.com
                </a>
                <button
                  type="button"
                  className="btn-gold"
                  style={{ padding: "5px 12px", fontSize: 11.5 }}
                  onClick={() => {
                    void navigator.clipboard?.writeText("sivabalajipilla@gmail.com").catch(() => {});
                    setNotice("Copied support email: sivabalajipilla@gmail.com");
                  }}
                >
                  Copy Email
                </button>
              </div>
            </section>

            <section className="glass-panel" style={{ padding: 20, display: "grid", gap: 10 }}>
              <p className="eyebrow" style={{ margin: 0 }}>OPEN-SOURCE COMMUNITY</p>
              <h3 style={{ margin: 0, fontSize: 16 }}>GitHub Repository &amp; Releases</h3>
              <p className="muted" style={{ margin: 0, fontSize: 12.6, lineHeight: 1.55 }}>
                Check release notes, download new versions, open bug reports, or contribute to OMNIS V2 on GitHub.
              </p>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <a
                  href="https://github.com/Kratoshub/OMNIS"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-glass"
                  style={{ padding: "6px 12px", fontSize: 12 }}
                >
                  Open GitHub Repo ↗
                </a>
                <a
                  href="https://github.com/Kratoshub/OMNIS/issues"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-glass"
                  style={{ padding: "6px 12px", fontSize: 12 }}
                >
                  Report an Issue ↗
                </a>
              </div>
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
