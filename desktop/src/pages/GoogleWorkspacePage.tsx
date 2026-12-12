import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { api } from "../api/client";
import { glassCardVariants, spatialEase } from "../motion";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";
import { OmnisCore } from "../components/OmnisCore";

type WorkspaceTab =
  | "overview"
  | "gmail"
  | "calendar"
  | "drive"
  | "docs"
  | "tasks"
  | "permissions"
  | "security";

interface ServiceCatalogItem {
  id: string;
  label: string;
  description: string;
  read_scopes: string[];
  write_scopes: string[];
  supports_write: boolean;
  default_mode: string;
  note?: string;
}

const DEFAULT_CATALOG: ServiceCatalogItem[] = [
  {
    id: "gmail",
    label: "Gmail",
    description: "Search inbox, summarize threads, extract commitments, and prepare approval-gated drafts.",
    read_scopes: ["gmail.readonly"],
    write_scopes: ["gmail.modify"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "calendar",
    label: "Google Calendar",
    description: "Daily & weekly agendas, conflict detection, meeting briefs, and scheduling.",
    read_scopes: ["calendar.readonly"],
    write_scopes: ["calendar"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "drive",
    label: "Google Drive",
    description: "Search recent files, surface relationships, and attach folders directly to Project Brain.",
    read_scopes: ["drive.readonly"],
    write_scopes: ["drive"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "docs",
    label: "Google Docs",
    description: "Read and summarize project documents, extract specs, and draft new docs.",
    read_scopes: ["documents.readonly"],
    write_scopes: ["documents"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "sheets",
    label: "Google Sheets",
    description: "Inspect spreadsheet tabs, grid metrics, and project KPIs inside Project Brain & Memory.",
    read_scopes: ["spreadsheets.readonly"],
    write_scopes: ["spreadsheets"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "forms",
    label: "Google Forms",
    description: "Inspect active forms, question schemas, and real-time survey/intake responses.",
    read_scopes: ["forms.body.readonly", "forms.responses.readonly"],
    write_scopes: [],
    supports_write: false,
    default_mode: "read",
  },
  {
    id: "tasks",
    label: "Google Tasks",
    description: "Sync personal tasks bidirectionally with OMNIS Tasks and Morning Briefing.",
    read_scopes: ["tasks.readonly"],
    write_scopes: ["tasks"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "contacts",
    label: "Google Contacts",
    description: "Resolve attendees and collaborators for smarter Pre-Meeting Briefs.",
    read_scopes: ["contacts.readonly"],
    write_scopes: [],
    supports_write: false,
    default_mode: "read",
  },
  {
    id: "meet",
    label: "Google Meet",
    description: "Surface upcoming Meet links, attendee rosters, and 1-click meeting prep dossiers.",
    read_scopes: ["calendar.readonly"],
    write_scopes: [],
    supports_write: false,
    default_mode: "read",
    note: "Meet links & prep work on all Google accounts via Calendar; live transcripts require paid Workspace.",
  },
];

const WORKSPACE_TABS: { id: WorkspaceTab; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "gmail", label: "Gmail" },
  { id: "calendar", label: "Calendar" },
  { id: "drive", label: "Drive" },
  { id: "docs", label: "Docs, Sheets & Forms" },
  { id: "tasks", label: "Tasks" },
  { id: "permissions", label: "Permissions" },
  { id: "security", label: "Security" },
];

function shortScope(url: string): string {
  return url.replace("https://www.googleapis.com/auth/", "");
}

function cleanUiError(err: unknown, fallback: string): string {
  const raw = err instanceof Error ? err.message : fallback;
  return raw.replace(/^Error invoking remote method '[^']+':\s*(?:Error:\s*)?/i, "").trim() || fallback;
}

export function GoogleWorkspacePage() {
  const navigate = useNavigate();
  const projects = useAppStore((s) => s.projects);
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const setCoreState = useCoreStore((s) => s.setCoreState);

  const [tab, setTab] = useState<WorkspaceTab>("overview");
  const [dash, setDash] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [syncStageIndex, setSyncStageIndex] = useState(0);
  const [awaitingOAuth, setAwaitingOAuth] = useState(false);
  const [notice, setNotice] = useState("");
  const [errorText, setErrorText] = useState("");

  // Permission checklist state (for onboarding & Permissions tab)
  const [selectedServices, setSelectedServices] = useState<string[]>(DEFAULT_CATALOG.map((s) => s.id));
  const [accessModes, setAccessModes] = useState<Record<string, "read" | "write">>({});
  const [syncWindowDays, setSyncWindowDays] = useState(30);
  const [ignorePromotions, setIgnorePromotions] = useState(true);
  const [briefingEnabled, setBriefingEnabled] = useState(true);

  // Advanced optional custom OAuth JSON (collapsed by default — never shown to regular users)
  const [clientSecretJson, setClientSecretJson] = useState("");
  const [customClientId, setCustomClientId] = useState("");
  const [customClientSecret, setCustomClientSecret] = useState("");

  // Interactive workspace controls
  const [mailSearch, setMailSearch] = useState("");
  const [driveSearch, setDriveSearch] = useState("");
  const [draftTo, setDraftTo] = useState("");
  const [draftSubject, setDraftSubject] = useState("");
  const [draftBody, setDraftBody] = useState("");
  const [newEventTitle, setNewEventTitle] = useState("");
  const [newEventStart, setNewEventStart] = useState("");
  const [newEventLoc, setNewEventLoc] = useState("");
  const [newDocTitle, setNewDocTitle] = useState("");
  const [newDocContent, setNewDocContent] = useState("");
  const [newTaskTitle, setNewTaskTitle] = useState("");
  const [newTaskNotes, setNewTaskNotes] = useState("");
  const [naturalCmd, setNaturalCmd] = useState("");
  const [cmdOutput, setCmdOutput] = useState("");
  const [meetingBrief, setMeetingBrief] = useState<Record<string, unknown> | null>(null);
  const [briefLoadingId, setBriefLoadingId] = useState("");

  const activeProject = projects.find((p) => p.id === activeProjectId) ?? projects[0] ?? null;

  const loadDashboard = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const data = await api.googleDashboard();
      setDash(data);
      const st = (data.status ?? {}) as Record<string, unknown>;
      if (Array.isArray(st.enabled_services) && st.enabled_services.length > 0) {
        setSelectedServices(st.enabled_services.map(String));
      }
      if (st.service_access_modes && typeof st.service_access_modes === "object") {
        const rawModes = st.service_access_modes as Record<string, string>;
        const norm: Record<string, "read" | "write"> = {};
        for (const [k, v] of Object.entries(rawModes)) {
          norm[k] = v === "write" ? "write" : "read";
        }
        setAccessModes(norm);
      }
      if (typeof st.sync_window_days === "number") setSyncWindowDays(st.sync_window_days);
      if (typeof st.ignore_promotions === "boolean") setIgnorePromotions(st.ignore_promotions);
      if (typeof st.briefing_enabled === "boolean") setBriefingEnabled(st.briefing_enabled);
      return data;
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Could not load Google Workspace status.");
      return null;
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDashboard(false);
  }, [loadDashboard]);

  // Poll cleanly while waiting for the system browser OAuth loopback callback
  useEffect(() => {
    if (!awaitingOAuth) return;
    const poll = window.setInterval(() => {
      void (async () => {
        const data = await loadDashboard(true);
        const st = (data?.status ?? {}) as Record<string, unknown>;
        if (st.signed_in) {
          setAwaitingOAuth(false);
          setSyncing(true);
          setCoreState("MEMORY_RETRIEVAL", "Google Workspace connected — synchronizing intelligence graph…");
          window.setTimeout(() => {
            setSyncing(false);
            setCoreState("SUCCESS", `Connected Google Workspace (${String(st.account_email ?? "")}).`);
            setNotice(`Connected ${String(st.account_email ?? "Google Workspace")} with encrypted tokens.`);
          }, 1600);
        }
      })();
    }, 1800);
    return () => window.clearInterval(poll);
  }, [awaitingOAuth, loadDashboard, setCoreState]);

  // Animate workspace entities appearing during sync
  useEffect(() => {
    if (!syncing) return;
    setSyncStageIndex(0);
    const t = window.setInterval(() => {
      setSyncStageIndex((i) => Math.min(selectedServices.length, i + 1));
    }, 220);
    return () => window.clearInterval(t);
  }, [syncing, selectedServices.length]);

  const status = (dash?.status ?? {}) as Record<string, unknown>;
  const signedIn = Boolean(status.signed_in);
  const online = status.online !== false;
  const oneClickReady = Boolean(status.one_click_ready);
  const syncPaused = Boolean(status.sync_paused);
  const accountEmail = String(status.account_email ?? "");
  const accountName = String(status.account_name ?? accountEmail);
  const encryptionLabel = String(status.encryption_backend ?? "Encrypted Local Vault");
  const lastSynced = status.last_synced_at ? String(status.last_synced_at).replace("T", " ").slice(0, 16) : "Not synced yet";
  const grantedScopes = Array.isArray(status.granted_scopes) ? status.granted_scopes.map(String) : [];

  const catalog = (Array.isArray(dash?.service_catalog) && dash.service_catalog.length > 0
    ? (dash.service_catalog as ServiceCatalogItem[])
    : DEFAULT_CATALOG);

  const calendarItems = (Array.isArray(dash?.calendar) ? dash.calendar : []) as Record<string, unknown>[];
  const gmailItems = (Array.isArray(dash?.gmail) ? dash.gmail : []) as Record<string, unknown>[];
  const driveItems = (Array.isArray(dash?.drive) ? dash.drive : []) as Record<string, unknown>[];
  const docsItems = (Array.isArray(dash?.docs) ? dash.docs : []) as Record<string, unknown>[];
  const sheetsItems = (Array.isArray(dash?.sheets) ? dash.sheets : []) as Record<string, unknown>[];
  const formsItems = (Array.isArray(dash?.forms) ? dash.forms : []) as Record<string, unknown>[];
  const tasksItems = (Array.isArray(dash?.tasks) ? dash.tasks : []) as Record<string, unknown>[];
  const contactsItems = (Array.isArray(dash?.contacts) ? dash.contacts : []) as Record<string, unknown>[];
  const meetItems = (Array.isArray(dash?.meet) ? dash.meet : []) as Record<string, unknown>[];
  const conflicts = (Array.isArray(dash?.conflicts) ? dash.conflicts : []) as Record<string, unknown>[];
  const pendingActions = (Array.isArray(dash?.pending_actions) ? dash.pending_actions : []) as Record<string, unknown>[];
  const accounts = (Array.isArray(dash?.accounts) ? dash.accounts : []) as Record<string, unknown>[];
  const auditLog = (Array.isArray(dash?.audit) ? dash.audit : []) as Record<string, unknown>[];
  const insights = (dash?.insights ?? {}) as Record<string, unknown>;
  const briefing = (dash?.briefing ?? {}) as Record<string, unknown>;
  const commitments = (Array.isArray(insights.commitments) ? insights.commitments : []) as Record<string, unknown>[];

  const filteredGmail = useMemo(() => {
    const q = mailSearch.trim().toLowerCase();
    if (!q) return gmailItems;
    return gmailItems.filter((m) =>
      `${m.title ?? ""} ${m.subtitle ?? ""} ${m.summary ?? ""}`.toLowerCase().includes(q),
    );
  }, [gmailItems, mailSearch]);

  const filteredDrive = useMemo(() => {
    const q = driveSearch.trim().toLowerCase();
    if (!q) return driveItems;
    return driveItems.filter((f) =>
      `${f.title ?? ""} ${f.subtitle ?? ""}`.toLowerCase().includes(q),
    );
  }, [driveItems, driveSearch]);

  const toggleService = (id: string) => {
    setSelectedServices((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const toggleAccessMode = (id: string, mode: "read" | "write") => {
    setAccessModes((prev) => ({ ...prev, [id]: mode }));
  };

  const handleConnectGoogle = async (selectAccount = false) => {
    setErrorText("");
    setNotice("");
    if (selectedServices.length === 0) {
      setErrorText("Enable at least one Google Workspace service before connecting.");
      return;
    }
    try {
      setCoreState("AI_THINKING", "Opening official Google OAuth 2.0 PKCE loopback sign-in…");
      const res = await api.startGoogleOAuth({
        enabled_services: selectedServices,
        service_access_modes: accessModes,
        select_account: selectAccount,
      });
      const url = String(res.authorize_url ?? "");
      if (!url) throw new Error("Authorization URL was not returned by backend.");
      setAwaitingOAuth(true);
      setNotice("Opened Google sign-in in your system browser. Approve the requested permissions to complete sync.");
      window.open(url, "_blank", "noopener,noreferrer");
    } catch (err) {
      const msg = cleanUiError(err, "Could not initiate Google sign-in.");
      setErrorText(msg);
      setCoreState("ERROR", msg);
    }
  };

  const handleSaveCustomOAuth = async (e: FormEvent) => {
    e.preventDefault();
    setErrorText("");
    setNotice("");
    try {
      const payload: Record<string, unknown> = {};
      if (clientSecretJson.trim()) {
        payload.client_secret_json = clientSecretJson.trim();
      } else {
        if (customClientId.trim()) payload.oauth_client_id = customClientId.trim();
        if (customClientSecret.trim()) payload.oauth_client_secret = customClientSecret.trim();
      }
      await api.configureGoogleSuite(payload);
      setClientSecretJson("");
      setCustomClientSecret("");
      await loadDashboard(true);
      setNotice("Custom Google Cloud Desktop OAuth credentials encrypted and saved.");
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Failed to save OAuth credentials.");
    }
  };

  const handleSyncNow = async () => {
    setErrorText("");
    setNotice("");
    setSyncing(true);
    setCoreState("MEMORY_RETRIEVAL", "Synchronizing Google Workspace intelligence…");
    try {
      const res = await api.syncGoogleSuite();
      const syncedList = Array.isArray(res.synced_live_services) ? res.synced_live_services.map(String) : [];
      await loadDashboard(true);
      setCoreState("SUCCESS", `Synchronized ${syncedList.length} Google Workspace service(s).`);
      setNotice(`Synced live: ${syncedList.join(", ") || "ready"}.`);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Google sync failed.";
      setErrorText(msg);
      setCoreState("ERROR", msg);
    } finally {
      window.setTimeout(() => setSyncing(false), 600);
    }
  };

  const handleSavePermissions = async () => {
    setErrorText("");
    setNotice("");
    try {
      await api.configureGoogleSuite({
        enabled_services: selectedServices,
        service_access_modes: accessModes,
        sync_window_days: syncWindowDays,
        ignore_promotions: ignorePromotions,
        briefing_enabled: briefingEnabled,
      });
      await loadDashboard(true);
      setNotice("Permissions & sync boundaries saved. Reconnect if you added new Google scopes.");
      setCoreState("SUCCESS", "Updated Google Workspace permission boundaries.");
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Could not save permissions.");
    }
  };

  const handleTogglePause = async () => {
    try {
      await api.configureGoogleSuite({ sync_paused: !syncPaused });
      await loadDashboard(true);
      setNotice(!syncPaused ? "Background Workspace sync paused." : "Workspace sync resumed.");
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Could not update sync state.");
    }
  };

  const handleDisconnect = async (revoke: boolean) => {
    setErrorText("");
    try {
      await api.logoutGoogleSuite({ revoke, remove_account: revoke });
      setMeetingBrief(null);
      await loadDashboard(true);
      setCoreState("IDLE", "Disconnected Google Workspace.");
      setNotice(
        revoke
          ? "Revoked Google OAuth access remotely and wiped local encrypted tokens & cache."
          : "Disconnected local Workspace session.",
      );
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Failed to disconnect Google Workspace.");
    }
  };

  const handlePurgeCache = async () => {
    try {
      const res = await api.purgeGoogleCache();
      await loadDashboard(true);
      setNotice(`Purged ${Number(res.purged_items ?? 0)} locally cached Google Workspace item(s).`);
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Failed to purge cache.");
    }
  };

  const handleSwitchAccount = async (email: string) => {
    if (!email || email === accountEmail) return;
    setSyncing(true);
    setCoreState("MEMORY_RETRIEVAL", `Switching Google Workspace to ${email}…`);
    try {
      await api.switchGoogleAccount(email);
      await loadDashboard(true);
      setCoreState("SUCCESS", `Switched active account to ${email}.`);
      setNotice(`Active Workspace account switched to ${email}.`);
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Account switch failed.");
    } finally {
      setSyncing(false);
    }
  };

  const handleAttach = async (
    service: string,
    itemId: string,
    target: "project_brain" | "memory" | "workflow",
  ) => {
    setErrorText("");
    try {
      setCoreState("MEMORY_RETRIEVAL", `Sanitizing & attaching Google ${service} context…`);
      const res = await api.attachGoogleItem({
        service,
        item_id: itemId,
        target,
        project_id: activeProject?.id,
      });
      if (target === "workflow") {
        setNotice("Sanitized Google artifact ready — opening Workflow Studio.");
        navigate("/workflows", { state: { googleContext: res.prompt_context } });
        return;
      }
      setCoreState("SUCCESS", `Attached to ${target === "project_brain" ? "Project Brain" : "Second Brain Memory"}.`);
      setNotice(
        target === "project_brain"
          ? `Sanitized and linked to Project Brain${activeProject ? ` (${activeProject.name})` : ""}.`
          : "Sanitized and saved to Second Brain Memory.",
      );
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Could not attach Google item.");
    }
  };

  const handlePrepareBrief = async (eventId: string) => {
    setBriefLoadingId(eventId);
    setErrorText("");
    setCoreState("AI_THINKING", "Cross-referencing Calendar, Gmail, Drive, and Memory for meeting brief…");
    try {
      const brief = await api.googleMeetingBrief(eventId);
      setMeetingBrief(brief);
      setCoreState("SUCCESS", "Pre-Meeting Living Brief ready.");
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Could not build meeting brief.");
    } finally {
      setBriefLoadingId("");
    }
  };

  const handleSaveDraft = async (queueApproval: boolean) => {
    if (!draftTo.trim() || !draftBody.trim()) {
      setErrorText("Enter recipient email and draft message first.");
      return;
    }
    setErrorText("");
    try {
      if (queueApproval) {
        await api.proposeGmailReply({
          to: draftTo.trim(),
          subject: draftSubject.trim() || "Follow-up from OMNIS",
          body: draftBody.trim(),
        });
        setNotice("Email queued in OMNIS Approval Gate — nothing is sent until you explicitly approve.");
      } else {
        await api.createGmailDraft({
          to: draftTo.trim(),
          subject: draftSubject.trim() || "Draft from OMNIS",
          body: draftBody.trim(),
        });
        setNotice(`Saved draft in Gmail for ${draftTo.trim()} (not sent).`);
      }
      setDraftTo("");
      setDraftSubject("");
      setDraftBody("");
      await loadDashboard(true);
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Draft action failed.");
    }
  };

  const handleCreateEvent = async (e: FormEvent) => {
    e.preventDefault();
    if (!newEventTitle.trim() || !newEventStart.trim()) return;
    try {
      await api.createGoogleCalendarEvent({
        title: newEventTitle.trim(),
        start_iso: newEventStart.trim(),
        location: newEventLoc.trim(),
      });
      setNewEventTitle("");
      setNewEventStart("");
      setNewEventLoc("");
      await loadDashboard(true);
      setNotice("Created live Google Calendar event.");
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Could not create event.");
    }
  };

  const handleCreateDoc = async (e: FormEvent) => {
    e.preventDefault();
    if (!newDocTitle.trim()) return;
    try {
      await api.createGoogleDoc({ title: newDocTitle.trim(), content: newDocContent.trim() });
      setNewDocTitle("");
      setNewDocContent("");
      await loadDashboard(true);
      setNotice("Created live Google Doc.");
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Could not create Doc.");
    }
  };

  const handleCreateTask = async (e: FormEvent) => {
    e.preventDefault();
    if (!newTaskTitle.trim()) return;
    try {
      await api.createGoogleTask({ title: newTaskTitle.trim(), notes: newTaskNotes.trim() });
      setNewTaskTitle("");
      setNewTaskNotes("");
      await loadDashboard(true);
      setNotice("Created Google Task.");
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Could not create Google Task.");
    }
  };

  const handleRunCommand = async (e: FormEvent) => {
    e.preventDefault();
    if (!naturalCmd.trim()) return;
    setCoreState("AI_THINKING", "Running Google Workspace intelligence query…");
    try {
      const res = await api.runGoogleCommand(naturalCmd.trim());
      setCmdOutput(String(res.message ?? "Completed."));
      setNaturalCmd("");
      await loadDashboard(true);
      setCoreState("SUCCESS", "Workspace command completed.");
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Workspace command failed.");
    }
  };

  return (
    <div className="omnis-page-container" data-testid="google-workspace-page">
      {/* Header */}
      <div className="omnis-page-header">
        <div>
          <div className="eyebrow">GOOGLE WORKSPACE INTELLIGENCE LAYER</div>
          <h1 className="omnis-page-title">Google Workspace</h1>
        </div>
        <div className="omnis-header-actions" style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          {signedIn && accounts.length > 1 && (
            <select
              className="glass-select"
              aria-label="Switch Google account"
              value={accountEmail}
              onChange={(e) => void handleSwitchAccount(e.target.value)}
            >
              {accounts.map((a) => (
                <option key={String(a.account_email)} value={String(a.account_email)}>
                  {String(a.account_email)}
                </option>
              ))}
            </select>
          )}
          {signedIn && (
            <>
              <span className="pill-badge emerald" title={encryptionLabel}>
                <span className="live-dot emerald" />
                {accountEmail || "Connected"}
              </span>
              <button type="button" className="btn-gold" disabled={syncing} onClick={() => void handleSyncNow()}>
                {syncing ? "Syncing…" : "↻ Sync Now"}
              </button>
              <button type="button" className="btn-glass" onClick={() => void handleConnectGoogle(true)}>
                + Switch / Add Account
              </button>
            </>
          )}
          {!signedIn && (
            <span className={`pill-badge ${!online ? "amber" : oneClickReady ? "gold" : "amber"}`}>
              <span className={`live-dot ${!online ? "amber" : oneClickReady ? "gold" : "amber"}`} />
              {!online ? "Device Offline" : oneClickReady ? "One-Click OAuth Ready" : "OAuth Setup Needed"}
            </span>
          )}
        </div>
      </div>

      {/* Live Notice / Error Feedback */}
      {notice && (
        <div className="glass-panel glass-panel-gold" style={{ padding: "10px 14px", marginBottom: 14, fontSize: 12.5 }}>
          <span style={{ color: "var(--gold-bright)", marginRight: 8 }}>✦</span>
          {notice}
        </div>
      )}
      {errorText && (
        <div className="glass-panel" style={{ padding: "10px 14px", marginBottom: 14, fontSize: 12.5, borderColor: "rgba(239,68,68,0.45)", color: "#fca5a5" }}>
          {errorText}
        </div>
      )}

      {/* Living Synchronization Wave Overlay during initial connect or manual sync */}
      <AnimatePresence>
        {(syncing || awaitingOAuth) && (
          <motion.div
            className="glass-panel glass-panel-gold omnis-gws-sync-banner"
            data-testid="google-sync-banner"
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.3, ease: spatialEase }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
              <OmnisCore size="dock" stateOverride="MEMORY_RETRIEVAL" decorative />
              <div>
                <div className="eyebrow" style={{ color: "var(--cyan)" }}>
                  {awaitingOAuth ? "AWAITING GOOGLE LOOPBACK AUTHORIZATION" : "SYNCHRONIZING WORKSPACE ENTITIES"}
                </div>
                <p style={{ margin: "4px 0 0", fontSize: 13, color: "var(--text-primary)" }}>
                  {awaitingOAuth
                    ? "Complete sign-in inside your system browser. OMNIS will encrypt your tokens via OS vault and materialize your workspace automatically."
                    : "Gold data waves active — indexing approved services into OMNIS Intelligence & Project Brain."}
                </p>
              </div>
            </div>
            <div className="omnis-gws-sync-chips">
              {selectedServices.map((svc, idx) => (
                <span
                  key={svc}
                  className={`pill-badge ${!awaitingOAuth && idx <= syncStageIndex ? "cyan" : ""}`}
                >
                  {!awaitingOAuth && idx <= syncStageIndex ? "✓ " : "○ "}
                  {svc}
                </span>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* ====================================================================
          STATE A: DEDICATED NATIVE OMNIS ONBOARDING & TRUST SURFACE
         ==================================================================== */}
      {!loading && !signedIn ? (
        <motion.div
          className="omnis-gws-onboarding"
          data-testid="google-workspace-onboarding"
          variants={glassCardVariants}
          initial="initial"
          animate="animate"
        >
          {/* Hero */}
          <div className="glass-panel glass-panel-gold omnis-gws-hero">
            <div className="omnis-gws-hero-core">
              <OmnisCore size="dock" decorative />
              <div>
                <div className="eyebrow">NATIVE INTELLIGENCE INTEGRATION</div>
                <h2 style={{ margin: "4px 0 6px", fontSize: 21, fontWeight: 520, color: "var(--text-primary)" }}>
                  Connect Google Workspace into Your Living Intelligence Environment
                </h2>
                <p className="muted" style={{ margin: 0, maxWidth: 680, lineHeight: 1.55 }}>
                  Bring Gmail, Calendar, Drive, Docs, Sheets, Forms, Tasks, Contacts, and Meet natively into
                  Project Brain, Second Brain Memory, Morning Briefings, and Workflow Studio — with strict
                  scope isolation, local encryption, and zero autonomous sending.
                </p>
              </div>
            </div>

            <div className="omnis-gws-cta-row">
              <button
                type="button"
                className="btn-gold"
                data-testid="google-one-click-connect"
                disabled={!online || awaitingOAuth}
                onClick={() => void handleConnectGoogle(false)}
                style={{ padding: "10px 22px", fontSize: 13.5 }}
              >
                ✦ {awaitingOAuth ? "Waiting for Google Sign-In…" : "Connect with Google"}
              </button>
              <span className="muted" style={{ fontSize: 12 }}>
                {oneClickReady
                  ? "One-click OAuth 2.0 PKCE loopback via your system browser · Zero embedded webviews"
                  : "Set OMNIS_GOOGLE_CLIENT_ID or open Advanced below to link your Google Cloud Desktop client"}
              </span>
            </div>
          </div>

          {/* What OMNIS Can Access vs What OMNIS Cannot Access */}
          <div className="omnis-grid-2">
            <div className="glass-panel">
              <div className="eyebrow" style={{ color: "var(--cyan)" }}>WHAT OMNIS CAN ACCESS</div>
              <ul className="omnis-trust-list">
                <li><strong>Only the services you check below</strong> — disabled services are never queried.</li>
                <li>Summaries, schedules, commitments, form responses, and docs you explicitly sync or attach.</li>
                <li>Cross-workspace links into Project Brain, Memory Bank, Pre-Meeting Briefs, and Morning Briefing.</li>
              </ul>
            </div>
            <div className="glass-panel">
              <div className="eyebrow" style={{ color: "var(--gold-bright)" }}>WHAT OMNIS NEVER DOES</div>
              <ul className="omnis-trust-list">
                <li><strong>Never sends emails, edits Docs, or deletes events silently</strong> — writes require approval.</li>
                <li><strong>Never stores plaintext tokens</strong> — encrypted at rest via {encryptionLabel}.</li>
                <li><strong>Never executes commands from email/doc text</strong> — protected by Prompt-Injection Firewall.</li>
              </ul>
            </div>
          </div>

          {/* Interactive 9-Service Permission Checklist */}
          <div className="glass-panel">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, marginBottom: 14, flexWrap: "wrap" }}>
              <div>
                <div className="eyebrow">GRANULAR PERMISSION CHECKLIST</div>
                <h3 style={{ margin: "2px 0 0", fontSize: 15 }}>Choose Exactly What OMNIS Can Access</h3>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button
                  type="button"
                  className="btn-glass"
                  onClick={() => setSelectedServices(catalog.map((c) => c.id))}
                >
                  Select All
                </button>
                <button
                  type="button"
                  className="btn-glass"
                  onClick={() => setSelectedServices(["gmail", "calendar", "drive", "forms"])}
                >
                  Core Essentials
                </button>
              </div>
            </div>

            <div className="omnis-gws-perm-grid" data-testid="google-permission-checklist">
              {catalog.map((svc) => {
                const checked = selectedServices.includes(svc.id);
                const mode = accessModes[svc.id] ?? "read";
                return (
                  <div
                    key={svc.id}
                    className={`omnis-gws-perm-card ${checked ? "active" : ""}`}
                  >
                    <label className="omnis-gws-perm-head">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleService(svc.id)}
                      />
                      <strong>{svc.label}</strong>
                    </label>
                    <p className="muted" style={{ fontSize: 12, margin: "6px 0 10px", lineHeight: 1.45 }}>
                      {svc.description}
                    </p>
                    {svc.note && (
                      <p style={{ fontSize: 11, color: "var(--gold)", margin: "0 0 8px" }}>{svc.note}</p>
                    )}
                    <div className="omnis-gws-perm-foot">
                      <span className="pill-badge" style={{ fontSize: 10 }}>
                        {checked ? (mode === "write" && svc.supports_write ? "Read + Approval Actions" : "Read-Only") : "Disabled"}
                      </span>
                      {checked && svc.supports_write && (
                        <div className="omnis-seg-mini">
                          <button
                            type="button"
                            className={mode === "read" ? "active" : ""}
                            onClick={() => toggleAccessMode(svc.id, "read")}
                          >
                            Read
                          </button>
                          <button
                            type="button"
                            className={mode === "write" ? "active" : ""}
                            onClick={() => toggleAccessMode(svc.id, "write")}
                          >
                            + Actions
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Trust & Privacy Guarantees Bar */}
          <div className="glass-panel omnis-gws-trust-strip" data-testid="google-trust-screen">
            <div className="eyebrow">OMNIS TRUST & PRIVACY GUARANTEES</div>
            <div className="omnis-gws-trust-pills">
              <span>◆ Your data stays under your control</span>
              <span>◆ Revoke access in 1 click anytime</span>
              <span>◆ Encrypted locally ({encryptionLabel})</span>
              <span>◆ Scoped access only · Zero credential logs</span>
              <span>◆ Prompt-injection firewall active</span>
            </div>
          </div>

          {/* Quiet Collapsed Advanced Accordion — Never Clutters Regular Users */}
          <details className="glass-panel omnis-gws-advanced">
            <summary>Advanced · Self-Hosted Google Cloud Desktop Credentials (Optional)</summary>
            <form onSubmit={(e) => void handleSaveCustomOAuth(e)} style={{ marginTop: 14, display: "grid", gap: 10 }}>
              <p className="muted" style={{ margin: 0, fontSize: 12 }}>
                End users on packaged OMNIS releases use one-click sign-in automatically. Developers running from
                source can paste their Desktop App <code>client_secret.json</code> or Client ID below.
              </p>
              <textarea
                className="glass-input mono"
                rows={3}
                placeholder='Paste Google Cloud Desktop client_secret.json (optional)'
                value={clientSecretJson}
                onChange={(e) => setClientSecretJson(e.target.value)}
              />
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr auto", gap: 8 }}>
                <input
                  className="glass-input mono"
                  placeholder="Or Desktop Client ID"
                  value={customClientId}
                  onChange={(e) => setCustomClientId(e.target.value)}
                />
                <input
                  className="glass-input mono"
                  type="password"
                  placeholder="Client Secret (optional)"
                  value={customClientSecret}
                  onChange={(e) => setCustomClientSecret(e.target.value)}
                />
                <button type="submit" className="btn-gold">Save Credentials</button>
              </div>
            </form>
          </details>
        </motion.div>
      ) : (
        /* ====================================================================
           STATE B: FULL 8-TAB GOOGLE WORKSPACE INTELLIGENCE CENTER
           ==================================================================== */
        <>
          <div className="omnis-tabs" role="tablist" aria-label="Google Workspace Intelligence tabs">
            {WORKSPACE_TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={tab === t.id}
                className={`omnis-tab ${tab === t.id ? "active" : ""}`}
                onClick={() => setTab(t.id)}
              >
                {t.label}
              </button>
            ))}
          </div>

          {/* TAB 1: OVERVIEW */}
          {tab === "overview" && (
            <div className="omnis-stack">
              {/* KPI Strip */}
              <div className="omnis-kpi-grid">
                <div className="glass-panel">
                  <div className="eyebrow">UPCOMING MEETINGS</div>
                  <div className="omnis-kpi-value">{calendarItems.length}</div>
                  <div className="muted" style={{ fontSize: 11.5 }}>
                    {conflicts.length > 0 ? `${conflicts.length} conflict(s) detected` : `${meetItems.length} Google Meet link(s)`}
                  </div>
                </div>
                <div className="glass-panel">
                  <div className="eyebrow">UNREAD MAIL</div>
                  <div className="omnis-kpi-value">{Number(insights.unread_count ?? 0)}</div>
                  <div className="muted" style={{ fontSize: 11.5 }}>
                    {Number(insights.high_priority_count ?? 0)} high-priority thread(s)
                  </div>
                </div>
                <div className="glass-panel">
                  <div className="eyebrow">WORKSPACE FILES</div>
                  <div className="omnis-kpi-value">{driveItems.length}</div>
                  <div className="muted" style={{ fontSize: 11.5 }}>
                    {docsItems.length} Docs · {sheetsItems.length} Sheets · {formsItems.length} Forms
                  </div>
                </div>
                <div className="glass-panel">
                  <div className="eyebrow">APPROVAL GATES & SYNC</div>
                  <div className="omnis-kpi-value">{Number(briefing.workflows_waiting_approval ?? pendingActions.length)}</div>
                  <div className="muted" style={{ fontSize: 11.5 }}>
                    {syncPaused ? "Sync Paused" : `Synced ${lastSynced}`}
                  </div>
                </div>
              </div>

              {/* Natural Workspace Intelligence Command Bar */}
              <form className="glass-panel glass-panel-gold" onSubmit={(e) => void handleRunCommand(e)}>
                <div className="eyebrow">WORKSPACE INTELLIGENCE COMMAND</div>
                <div style={{ display: "flex", gap: 10, marginTop: 8 }}>
                  <input
                    className="glass-input"
                    placeholder='Ask across Gmail, Calendar, Drive, Forms & Tasks (e.g., "Summarize urgent emails and check conflicts")…'
                    value={naturalCmd}
                    onChange={(e) => setNaturalCmd(e.target.value)}
                  />
                  <button type="submit" className="btn-gold">Run</button>
                </div>
                {cmdOutput && (
                  <pre className="omnis-gws-output">{cmdOutput}</pre>
                )}
              </form>

              {/* Pending Approval Actions */}
              {pendingActions.length > 0 && (
                <div className="glass-panel">
                  <div className="eyebrow" style={{ color: "var(--amber)" }}>APPROVAL-GATED WORKSPACE ACTIONS</div>
                  <div className="omnis-list" style={{ marginTop: 10 }}>
                    {pendingActions.map((act) => (
                      <div key={String(act.id)} className="omnis-list-row">
                        <div>
                          <strong>{String(act.title)}</strong>
                          <div className="muted" style={{ fontSize: 11.5 }}>
                            {String(act.service)} · {String(act.action_type)} · {String(act.state)}
                          </div>
                        </div>
                        {act.state === "AWAITING_APPROVAL" && (
                          <div style={{ display: "flex", gap: 8 }}>
                            <button
                              type="button"
                              className="btn-gold"
                              onClick={() => void api.approveGoogleAction(String(act.id)).then(() => loadDashboard(true))}
                            >
                              Approve
                            </button>
                            <button
                              type="button"
                              className="btn-glass"
                              onClick={() => void api.rejectGoogleAction(String(act.id)).then(() => loadDashboard(true))}
                            >
                              Reject
                            </button>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Commitments + Active Contacts + Meet Preview */}
              <div className="omnis-grid-2">
                <div className="glass-panel">
                  <div className="eyebrow">EXTRACTED COMMITMENTS & INSIGHTS</div>
                  {commitments.length === 0 ? (
                    <p className="muted" style={{ fontSize: 12.5, marginTop: 10 }}>
                      No pending action commitments detected in synced inbox threads.
                    </p>
                  ) : (
                    <div className="omnis-list" style={{ marginTop: 10 }}>
                      {commitments.slice(0, 5).map((c) => (
                        <div key={String(c.message_id)} className="omnis-list-row">
                          <div>
                            <strong>{String(c.subject)}</strong>
                            <div className="muted" style={{ fontSize: 11.5 }}>{String(c.sender)}</div>
                          </div>
                          <span className={`pill-badge ${c.priority === "critical" ? "amber" : ""}`}>
                            {String(c.priority)}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="glass-panel">
                  <div className="eyebrow">GOOGLE FORMS & CONTACTS PULSE</div>
                  <div className="omnis-list" style={{ marginTop: 10 }}>
                    {formsItems.slice(0, 3).map((fm) => (
                      <div key={String(fm.id)} className="omnis-list-row">
                        <div>
                          <strong>{String(fm.title)}</strong>
                          <div className="muted" style={{ fontSize: 11.5 }}>{String(fm.subtitle)}</div>
                        </div>
                        <button
                          type="button"
                          className="btn-glass"
                          onClick={() => void handleAttach("forms", String(fm.id), "project_brain")}
                        >
                          → Brain
                        </button>
                      </div>
                    ))}
                    {contactsItems.slice(0, 3).map((ct) => (
                      <div key={String(ct.id)} className="omnis-list-row">
                        <div>
                          <strong>{String(ct.title)}</strong>
                          <div className="muted" style={{ fontSize: 11.5 }}>{String(ct.subtitle)}</div>
                        </div>
                        <span className="pill-badge">Contact</span>
                      </div>
                    ))}
                    {formsItems.length === 0 && contactsItems.length === 0 && (
                      <p className="muted" style={{ fontSize: 12.5 }}>
                        Synced Forms and Contacts will appear here automatically.
                      </p>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: GMAIL INTELLIGENCE */}
          {tab === "gmail" && (
            <div className="omnis-stack">
              <div className="glass-panel">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                  <input
                    className="glass-input"
                    style={{ maxWidth: 420 }}
                    placeholder="Search authorized Gmail threads, senders, or action items…"
                    value={mailSearch}
                    onChange={(e) => setMailSearch(e.target.value)}
                  />
                  <button
                    type="button"
                    className="btn-gold"
                    onClick={() => void api.extractGmailTasks().then(() => { setNotice("Extracted urgent Gmail action items into OMNIS Tasks."); return loadDashboard(true); })}
                  >
                    ✦ Extract Action Items → Tasks
                  </button>
                </div>

                <div className="omnis-list" style={{ marginTop: 14 }}>
                  {filteredGmail.length === 0 ? (
                    <p className="muted" style={{ fontSize: 12.5 }}>No synced inbox emails matching filter.</p>
                  ) : (
                    filteredGmail.map((m) => (
                      <div key={String(m.id)} className="omnis-list-row" style={{ alignItems: "flex-start" }}>
                        <div style={{ flex: 1 }}>
                          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                            <strong>{String(m.title)}</strong>
                            <span className={`pill-badge ${m.status === "action_required" ? "amber" : m.status === "unread" ? "cyan" : ""}`}>
                              {String(m.status)}
                            </span>
                          </div>
                          <div className="muted" style={{ fontSize: 11.5, marginTop: 2 }}>{String(m.subtitle)}</div>
                          <p style={{ fontSize: 12.5, color: "var(--text-secondary)", margin: "6px 0 0" }}>
                            {String(m.summary ?? "")}
                          </p>
                        </div>
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                          <button type="button" className="btn-glass" onClick={() => void handleAttach("gmail", String(m.id), "project_brain")}>
                            → Project Brain
                          </button>
                          <button type="button" className="btn-glass" onClick={() => void handleAttach("gmail", String(m.id), "memory")}>
                            → Memory
                          </button>
                          <button
                            type="button"
                            className="btn-glass"
                            onClick={() => {
                              const meta = (m.metadata ?? {}) as Record<string, unknown>;
                              setDraftTo(String(meta.sender ?? ""));
                              setDraftSubject(`Re: ${String(m.title ?? "")}`);
                            }}
                          >
                            Prepare Reply
                          </button>
                          <button
                            type="button"
                            className="btn-glass"
                            onClick={() => void api.modifyGoogleEmail(String(m.id), { mark_read: true }).then(() => loadDashboard(true))}
                          >
                            Mark Read
                          </button>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>

              {/* Draft-First Safe Email Composer */}
              <div className="glass-panel glass-panel-gold">
                <div className="eyebrow">DRAFT-FIRST EMAIL COMPOSER (NEVER SENDS AUTONOMOUSLY)</div>
                <div style={{ display: "grid", gap: 10, marginTop: 10 }}>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                    <input
                      className="glass-input"
                      placeholder="Recipient email"
                      value={draftTo}
                      onChange={(e) => setDraftTo(e.target.value)}
                    />
                    <input
                      className="glass-input"
                      placeholder="Subject"
                      value={draftSubject}
                      onChange={(e) => setDraftSubject(e.target.value)}
                    />
                  </div>
                  <textarea
                    className="glass-input"
                    rows={3}
                    placeholder="Write or refine your reply…"
                    value={draftBody}
                    onChange={(e) => setDraftBody(e.target.value)}
                  />
                  <div style={{ display: "flex", gap: 10 }}>
                    <button type="button" className="btn-gold" onClick={() => void handleSaveDraft(false)}>
                      Save as Gmail Draft
                    </button>
                    <button type="button" className="btn-glass" onClick={() => void handleSaveDraft(true)}>
                      Queue Approval to Send
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* TAB 3: CALENDAR & PRE-MEETING BRIEF */}
          {tab === "calendar" && (
            <div className="omnis-stack">
              {conflicts.length > 0 && (
                <div className="glass-panel" style={{ borderColor: "rgba(245,158,11,0.45)" }}>
                  <div className="eyebrow" style={{ color: "var(--amber)" }}>SCHEDULING CONFLICTS DETECTED</div>
                  {conflicts.map((cf, idx) => (
                    <p key={idx} style={{ margin: "6px 0 0", fontSize: 13 }}>
                      <strong>{String(cf.event_a_title)}</strong> overlaps <strong>{String(cf.event_b_title)}</strong> by{" "}
                      <span style={{ color: "var(--amber)" }}>{String(cf.overlap_minutes)} min</span>.
                    </p>
                  ))}
                </div>
              )}

              {meetingBrief && (
                <div className="glass-panel glass-panel-gold" data-testid="google-meeting-brief">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div>
                      <div className="eyebrow" style={{ color: "var(--cyan)" }}>PRE-MEETING LIVING BRIEF</div>
                      <h3 style={{ margin: "4px 0 0" }}>{String(((meetingBrief.event as Record<string, unknown>)?.title) ?? "Meeting")}</h3>
                    </div>
                    <button type="button" className="btn-glass" onClick={() => setMeetingBrief(null)}>Close</button>
                  </div>
                  <div className="omnis-grid-2" style={{ marginTop: 12 }}>
                    <div>
                      <div className="eyebrow">TALKING POINTS</div>
                      <ul className="omnis-trust-list">
                        {((meetingBrief.talking_points as string[]) ?? []).map((tp, i) => (
                          <li key={i}>{tp}</li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <div className="eyebrow">CROSS-REFERENCED CONTEXT</div>
                      <p className="muted" style={{ fontSize: 12.5 }}>
                        {((meetingBrief.related_emails as unknown[]) ?? []).length} Gmail thread(s) ·{" "}
                        {((meetingBrief.related_files as unknown[]) ?? []).length} Workspace file(s) ·{" "}
                        {((meetingBrief.related_memories as unknown[]) ?? []).length} Memory node(s)
                      </p>
                      {Boolean(meetingBrief.meet_link) && (
                        <a
                          href={String(meetingBrief.meet_link)}
                          target="_blank"
                          rel="noreferrer"
                          className="btn-gold"
                          style={{ display: "inline-block", marginTop: 6 }}
                        >
                          Open Google Meet ↗
                        </a>
                      )}
                    </div>
                  </div>
                </div>
              )}

              <div className="glass-panel">
                <div className="eyebrow">UPCOMING AGENDA & GOOGLE MEET</div>
                <div className="omnis-list" style={{ marginTop: 10 }}>
                  {calendarItems.length === 0 ? (
                    <p className="muted" style={{ fontSize: 12.5 }}>No upcoming meetings synced in your current window.</p>
                  ) : (
                    calendarItems.map((ev) => {
                      const meta = (ev.metadata ?? {}) as Record<string, unknown>;
                      const meetUrl = String(meta.hangout_link ?? "");
                      return (
                        <div key={String(ev.id)} className="omnis-list-row">
                          <div>
                            <strong>{String(ev.title)}</strong>
                            <div className="muted" style={{ fontSize: 11.5 }}>
                              {String(ev.scheduled_at ?? "").replace("T", " ").slice(0, 16)} · {String(ev.subtitle ?? "")}
                            </div>
                          </div>
                          <div style={{ display: "flex", gap: 8 }}>
                            <button
                              type="button"
                              className="btn-gold"
                              disabled={briefLoadingId === String(ev.id)}
                              onClick={() => void handlePrepareBrief(String(ev.id))}
                            >
                              {briefLoadingId === String(ev.id) ? "Preparing…" : "✦ Prepare Brief"}
                            </button>
                            {meetUrl && (
                              <a href={meetUrl} target="_blank" rel="noreferrer" className="btn-glass">
                                Meet ↗
                              </a>
                            )}
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>
              </div>

              <form className="glass-panel" onSubmit={(e) => void handleCreateEvent(e)}>
                <div className="eyebrow">SCHEDULE NEW EVENT</div>
                <div style={{ display: "grid", gridTemplateColumns: "1.4fr 1fr 1fr auto", gap: 8, marginTop: 10 }}>
                  <input className="glass-input" placeholder="Event title" value={newEventTitle} onChange={(e) => setNewEventTitle(e.target.value)} />
                  <input className="glass-input" placeholder="ISO time (e.g. 2026-12-14T10:00:00)" value={newEventStart} onChange={(e) => setNewEventStart(e.target.value)} />
                  <input className="glass-input" placeholder="Location or Meet" value={newEventLoc} onChange={(e) => setNewEventLoc(e.target.value)} />
                  <button type="submit" className="btn-gold">Create</button>
                </div>
              </form>
            </div>
          )}

          {/* TAB 4: DRIVE INTELLIGENCE */}
          {tab === "drive" && (
            <div className="glass-panel">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                <input
                  className="glass-input"
                  style={{ maxWidth: 420 }}
                  placeholder="Search Google Drive files, folders, specs, and decks…"
                  value={driveSearch}
                  onChange={(e) => setDriveSearch(e.target.value)}
                />
                <button
                  type="button"
                  className="btn-gold"
                  onClick={() => void api.indexDriveMemory().then(() => { setNotice("Indexed Drive workspace files into Second Brain Memory."); return loadDashboard(true); })}
                >
                  ✦ Index Drive → Memory Bank
                </button>
              </div>
              <div className="omnis-list" style={{ marginTop: 14 }}>
                {filteredDrive.length === 0 ? (
                  <p className="muted" style={{ fontSize: 12.5 }}>No synced Drive files found.</p>
                ) : (
                  filteredDrive.map((f) => (
                    <div key={String(f.id)} className="omnis-list-row">
                      <div>
                        <strong>{String(f.title)}</strong>
                        <div className="muted" style={{ fontSize: 11.5 }}>{String(f.subtitle ?? "")}</div>
                      </div>
                      <div style={{ display: "flex", gap: 6 }}>
                        <button type="button" className="btn-glass" onClick={() => void handleAttach("drive", String(f.id), "project_brain")}>→ Project Brain</button>
                        <button type="button" className="btn-glass" onClick={() => void handleAttach("drive", String(f.id), "memory")}>→ Memory</button>
                        <button type="button" className="btn-glass" onClick={() => void handleAttach("drive", String(f.id), "workflow")}>→ Workflow</button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* TAB 5: DOCS, SHEETS & FORMS INTELLIGENCE */}
          {tab === "docs" && (
            <div className="omnis-stack">
              <div className="omnis-grid-2">
                <div className="glass-panel">
                  <div className="eyebrow">GOOGLE DOCS ({docsItems.length})</div>
                  <div className="omnis-list" style={{ marginTop: 10 }}>
                    {docsItems.map((d) => (
                      <div key={String(d.id)} className="omnis-list-row">
                        <div>
                          <strong>{String(d.title)}</strong>
                          <div className="muted" style={{ fontSize: 11.5 }}>{String(d.subtitle ?? "")}</div>
                        </div>
                        <button type="button" className="btn-glass" onClick={() => void handleAttach("drive", String(d.id), "project_brain")}>
                          → Brain
                        </button>
                      </div>
                    ))}
                    {docsItems.length === 0 && <p className="muted" style={{ fontSize: 12 }}>No Google Docs synced yet.</p>}
                  </div>
                </div>

                <div className="glass-panel">
                  <div className="eyebrow">GOOGLE SHEETS ({sheetsItems.length})</div>
                  <div className="omnis-list" style={{ marginTop: 10 }}>
                    {sheetsItems.map((s) => (
                      <div key={String(s.id)} className="omnis-list-row">
                        <div>
                          <strong>{String(s.title)}</strong>
                          <div className="muted" style={{ fontSize: 11.5 }}>{String(s.subtitle ?? "")}</div>
                          {Boolean(s.summary) && <div className="muted" style={{ fontSize: 11 }}>{String(s.summary)}</div>}
                        </div>
                        <button type="button" className="btn-glass" onClick={() => void handleAttach("sheets", String(s.id), "project_brain")}>
                          → Brain
                        </button>
                      </div>
                    ))}
                    {sheetsItems.length === 0 && <p className="muted" style={{ fontSize: 12 }}>No Google Sheets synced yet.</p>}
                  </div>
                </div>
              </div>

              {/* Dedicated Google Forms Intelligence Section */}
              <div className="glass-panel glass-panel-gold" data-testid="google-forms-section">
                <div className="eyebrow" style={{ color: "var(--cyan)" }}>GOOGLE FORMS & LIVE RESPONSES ({formsItems.length})</div>
                <div className="omnis-list" style={{ marginTop: 10 }}>
                  {formsItems.map((fm) => {
                    const meta = (fm.metadata ?? {}) as Record<string, unknown>;
                    return (
                      <div key={String(fm.id)} className="omnis-list-row">
                        <div>
                          <strong>{String(fm.title)}</strong>
                          <div className="muted" style={{ fontSize: 11.5 }}>
                            {String(meta.question_count ?? 0)} questions · {String(meta.response_count ?? 0)} live response(s)
                            {meta.latest_response_at ? ` · Last response ${String(meta.latest_response_at).slice(0, 16)}` : ""}
                          </div>
                          {Boolean(fm.summary) && <div className="muted" style={{ fontSize: 11.5 }}>{String(fm.summary)}</div>}
                        </div>
                        <div style={{ display: "flex", gap: 6 }}>
                          <button type="button" className="btn-glass" onClick={() => void handleAttach("forms", String(fm.id), "project_brain")}>→ Project Brain</button>
                          <button type="button" className="btn-glass" onClick={() => void handleAttach("forms", String(fm.id), "memory")}>→ Memory</button>
                          <button type="button" className="btn-glass" onClick={() => void handleAttach("forms", String(fm.id), "workflow")}>→ Workflow</button>
                        </div>
                      </div>
                    );
                  })}
                  {formsItems.length === 0 && (
                    <p className="muted" style={{ fontSize: 12.5 }}>
                      No Google Forms detected in your Drive yet. Once created in Google Forms, OMNIS surfaces question counts and real-time response telemetry here.
                    </p>
                  )}
                </div>
              </div>

              <form className="glass-panel" onSubmit={(e) => void handleCreateDoc(e)}>
                <div className="eyebrow">CREATE NEW GOOGLE DOC</div>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1.6fr auto", gap: 8, marginTop: 10 }}>
                  <input className="glass-input" placeholder="Document title" value={newDocTitle} onChange={(e) => setNewDocTitle(e.target.value)} />
                  <input className="glass-input" placeholder="Initial content / specification" value={newDocContent} onChange={(e) => setNewDocContent(e.target.value)} />
                  <button type="submit" className="btn-gold">Create Doc</button>
                </div>
              </form>
            </div>
          )}

          {/* TAB 6: TASKS */}
          {tab === "tasks" && (
            <div className="omnis-stack">
              <form className="glass-panel" onSubmit={(e) => void handleCreateTask(e)}>
                <div className="eyebrow">ADD GOOGLE TASK</div>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1.3fr auto", gap: 8, marginTop: 10 }}>
                  <input className="glass-input" placeholder="Task title" value={newTaskTitle} onChange={(e) => setNewTaskTitle(e.target.value)} />
                  <input className="glass-input" placeholder="Notes (optional)" value={newTaskNotes} onChange={(e) => setNewTaskNotes(e.target.value)} />
                  <button type="submit" className="btn-gold">Add Task</button>
                </div>
              </form>
              <div className="glass-panel">
                <div className="eyebrow">SYNCED GOOGLE TASKS ({tasksItems.length})</div>
                <div className="omnis-list" style={{ marginTop: 10 }}>
                  {tasksItems.map((tk) => {
                    const done = tk.status === "completed";
                    return (
                      <div key={String(tk.id)} className="omnis-list-row">
                        <label style={{ display: "flex", gap: 10, alignItems: "center", cursor: "pointer" }}>
                          <input
                            type="checkbox"
                            checked={done}
                            onChange={() => void api.updateGoogleTask(String(tk.id), { completed: !done }).then(() => loadDashboard(true))}
                          />
                          <span style={{ textDecoration: done ? "line-through" : "none", opacity: done ? 0.6 : 1 }}>
                            <strong>{String(tk.title)}</strong>
                            <span className="muted" style={{ marginLeft: 8, fontSize: 11.5 }}>{String(tk.subtitle ?? "")}</span>
                          </span>
                        </label>
                        <button
                          type="button"
                          className="btn-glass"
                          onClick={() => void api.deleteGoogleTask(String(tk.id)).then(() => loadDashboard(true))}
                        >
                          Remove
                        </button>
                      </div>
                    );
                  })}
                  {tasksItems.length === 0 && <p className="muted" style={{ fontSize: 12.5 }}>No Google Tasks synced yet.</p>}
                </div>
              </div>
            </div>
          )}

          {/* TAB 7: PERMISSIONS */}
          {tab === "permissions" && (
            <div className="omnis-stack">
              <div className="glass-panel">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10, marginBottom: 14 }}>
                  <div>
                    <div className="eyebrow">SCOPE SEPARATION & SYNC BOUNDARIES</div>
                    <h3 style={{ margin: "2px 0 0", fontSize: 15 }}>Active Service Permissions</h3>
                  </div>
                  <div style={{ display: "flex", gap: 8 }}>
                    <button type="button" className="btn-glass" onClick={() => void handleTogglePause()}>
                      {syncPaused ? "▶ Resume Sync" : "⏸ Pause Sync"}
                    </button>
                    <button type="button" className="btn-gold" onClick={() => void handleSavePermissions()}>
                      Save Boundaries
                    </button>
                    <button type="button" className="btn-glass" onClick={() => void handleConnectGoogle(false)}>
                      Reconnect Scopes
                    </button>
                  </div>
                </div>

                <div className="omnis-gws-perm-grid">
                  {catalog.map((svc) => {
                    const checked = selectedServices.includes(svc.id);
                    const mode = accessModes[svc.id] ?? "read";
                    return (
                      <div key={svc.id} className={`omnis-gws-perm-card ${checked ? "active" : ""}`}>
                        <label className="omnis-gws-perm-head">
                          <input type="checkbox" checked={checked} onChange={() => toggleService(svc.id)} />
                          <strong>{svc.label}</strong>
                        </label>
                        <p className="muted" style={{ fontSize: 12, margin: "6px 0 10px" }}>{svc.description}</p>
                        {checked && svc.supports_write && (
                          <div className="omnis-seg-mini">
                            <button type="button" className={mode === "read" ? "active" : ""} onClick={() => toggleAccessMode(svc.id, "read")}>Read-Only</button>
                            <button type="button" className={mode === "write" ? "active" : ""} onClick={() => toggleAccessMode(svc.id, "write")}>Read + Actions</button>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>

                <div className="omnis-grid-2" style={{ marginTop: 16 }}>
                  <label className="omnis-field">
                    <span className="eyebrow">SYNC LOOKBACK WINDOW</span>
                    <select className="glass-select" value={syncWindowDays} onChange={(e) => setSyncWindowDays(Number(e.target.value))}>
                      <option value={7}>Last 7 days (Fastest & Leanest)</option>
                      <option value={30}>Last 30 days (Recommended)</option>
                      <option value={90}>Last 90 days</option>
                    </select>
                  </label>
                  <div style={{ display: "grid", gap: 8, alignContent: "center" }}>
                    <label style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 12.5 }}>
                      <input type="checkbox" checked={ignorePromotions} onChange={(e) => setIgnorePromotions(e.target.checked)} />
                      Ignore Gmail Promotions &amp; Social tabs
                    </label>
                    <label style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 12.5 }}>
                      <input type="checkbox" checked={briefingEnabled} onChange={(e) => setBriefingEnabled(e.target.checked)} />
                      Show Morning Briefing summary on Home
                    </label>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* TAB 8: SECURITY & AUDIT */}
          {tab === "security" && (
            <div className="omnis-stack">
              <div className="glass-panel glass-panel-gold">
                <div className="eyebrow">GOOGLE WORKSPACE SECURITY POSTURE</div>
                <div className="omnis-gws-trust-pills" style={{ marginTop: 10 }}>
                  <span>✓ Token Vault: {encryptionLabel}</span>
                  <span>✓ OAuth 2.0 PKCE S256 · Loopback Only</span>
                  <span>✓ Prompt-Injection Firewall Enabled</span>
                  <span>✓ Approval-Gated Writes Only</span>
                  <span>✓ Zero Credential Logging</span>
                </div>
                <div style={{ display: "flex", gap: 10, marginTop: 16, flexWrap: "wrap" }}>
                  <button type="button" className="btn-glass" onClick={() => void handlePurgeCache()}>
                    Purge Local Google Cache
                  </button>
                  <button type="button" className="btn-glass" onClick={() => void handleDisconnect(false)}>
                    Disconnect Session
                  </button>
                  <button
                    type="button"
                    className="btn-glass"
                    style={{ borderColor: "rgba(239,68,68,0.45)", color: "#fca5a5" }}
                    onClick={() => void handleDisconnect(true)}
                  >
                    Revoke Google Access &amp; Wipe Tokens
                  </button>
                </div>
              </div>

              <div className="glass-panel">
                <div className="eyebrow">APPROVED SCOPES ({grantedScopes.length})</div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 10 }}>
                  {grantedScopes.map((sc) => (
                    <span key={sc} className="pill-badge mono" style={{ fontSize: 11 }}>{shortScope(sc)}</span>
                  ))}
                  {grantedScopes.length === 0 && <span className="muted" style={{ fontSize: 12 }}>No active scopes granted.</span>}
                </div>
              </div>

              <div className="glass-panel">
                <div className="eyebrow">PERMISSION &amp; ACCESS AUDIT LOG ({auditLog.length})</div>
                <div className="omnis-list" style={{ marginTop: 10 }}>
                  {auditLog.length === 0 ? (
                    <p className="muted" style={{ fontSize: 12.5 }}>Audit entries will record every OAuth event, sync, and attachment.</p>
                  ) : (
                    auditLog.slice(0, 20).map((entry) => (
                      <div key={String(entry.id)} className="omnis-list-row">
                        <div>
                          <strong>{String(entry.service).toUpperCase()} · {String(entry.action)}</strong>
                          <div className="muted" style={{ fontSize: 11.5 }}>{String(entry.detail ?? "")}</div>
                        </div>
                        <span className="muted mono" style={{ fontSize: 11 }}>
                          {String(entry.created_at ?? "").replace("T", " ").slice(0, 19)}
                        </span>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
