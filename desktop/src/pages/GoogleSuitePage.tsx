import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, apiBaseUrl, type Json } from "../api/client";
import { PageHeader, StatCard, useAppStore } from "../components/Shell";

type Rec = Record<string, unknown>;
const asRec = (v: unknown): Rec => (v && typeof v === "object" ? (v as Rec) : {});
const asList = (v: unknown): Rec[] => (Array.isArray(v) ? v.map(asRec) : []);

type SuiteTab = "overview" | "calendar_maps" | "gmail" | "drive_tasks" | "automations";

export function GoogleSuitePage() {
  const eventCursor = useAppStore((s) => s.eventCursor);
  const [dash, setDash] = useState<Rec | null>(null);
  const [activeTab, setActiveTab] = useState<SuiteTab>("overview");
  const [busy, setBusy] = useState(false);
  const [awaitingOAuth, setAwaitingOAuth] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  // Natural Command Bar
  const [commandInput, setCommandInput] = useState("");
  const [commandReply, setCommandReply] = useState("");

  // OAuth & Credentials
  const [clientSecretJson, setClientSecretJson] = useState("");
  const [oauthClientId, setOauthClientId] = useState("");
  const [oauthClientSecret, setOauthClientSecret] = useState("");
  const [mapsKey, setMapsKey] = useState("");
  const [homeAddr, setHomeAddr] = useState("");
  const [workAddr, setWorkAddr] = useState("");
  const [syncMins, setSyncMins] = useState("15");

  // Calendar Live Create & Inline Edit
  const [eventTitle, setEventTitle] = useState("");
  const [eventDateTime, setEventDateTime] = useState(() => {
    const d = new Date(Date.now() + 60 * 60 * 1000);
    return d.toISOString().slice(0, 16);
  });
  const [eventLocation, setEventLocation] = useState("");
  const [editingEventId, setEditingEventId] = useState<string | null>(null);
  const [editEventTitle, setEditEventTitle] = useState("");
  const [editEventLocation, setEditEventLocation] = useState("");
  const [editEventIso, setEditEventIso] = useState("");

  // Google Maps Live Route & Places
  const [originInput, setOriginInput] = useState("");
  const [destInput, setDestInput] = useState("");
  const [travelMode, setTravelMode] = useState("driving");
  const [placesQuery, setPlacesQuery] = useState("");
  const [placesResult, setPlacesResult] = useState<Rec[]>([]);

  // Gmail Live Send / Reply
  const [mailTo, setMailTo] = useState("");
  const [mailSubject, setMailSubject] = useState("");
  const [mailBody, setMailBody] = useState("");

  // Drive & Google Docs Live Create / Edit / Rename
  const [newDocTitle, setNewDocTitle] = useState("");
  const [newDocContent, setNewDocContent] = useState("");
  const [editingDocId, setEditingDocId] = useState<string | null>(null);
  const [appendDocText, setAppendDocText] = useState("");
  const [renamingFileId, setRenamingFileId] = useState<string | null>(null);
  const [renameFileTitle, setRenameFileTitle] = useState("");

  // Google Tasks Live Create
  const [newTaskTitle, setNewTaskTitle] = useState("");
  const [newTaskNotes, setNewTaskNotes] = useState("");

  // Automation Rule
  const [ruleName, setRuleName] = useState("");
  const [ruleSchedule, setRuleSchedule] = useState("every_15m");
  const [ruleAction, setRuleAction] = useState("sync_all");

  const load = async () => {
    try {
      const data = await api.googleDashboard();
      const rec = asRec(data);
      setDash(rec);
      const st = asRec(rec.status);
      if (typeof st.oauth_client_id === "string" && st.oauth_client_id) {
        setOauthClientId((prev) => prev || String(st.oauth_client_id));
      }
      if (typeof st.home_address === "string" && st.home_address) {
        const savedHome = String(st.home_address);
        setHomeAddr((prev) => prev || savedHome);
        setOriginInput((prev) => prev || savedHome);
      }
      if (typeof st.work_address === "string" && st.work_address) {
        setWorkAddr((prev) => prev || String(st.work_address));
      }
      if (st.sync_interval_minutes) setSyncMins(String(st.sync_interval_minutes));
      if (st.signed_in) setAwaitingOAuth(false);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load Google Suite.");
    }
  };

  useEffect(() => {
    void load();
  }, [eventCursor]);

  useEffect(() => {
    if (!awaitingOAuth) return;
    const timer = window.setInterval(() => {
      void load();
    }, 2000);
    return () => window.clearInterval(timer);
  }, [awaitingOAuth]);

  const startGoogleSignIn = async (e?: FormEvent) => {
    e?.preventDefault();
    setBusy(true);
    setError("");
    try {
      const cfgPayload: Json = {};
      if (clientSecretJson.trim()) cfgPayload.client_secret_json = clientSecretJson.trim();
      if (oauthClientId.trim()) cfgPayload.oauth_client_id = oauthClientId.trim();
      if (oauthClientSecret.trim()) cfgPayload.oauth_client_secret = oauthClientSecret.trim();
      if (mapsKey.trim()) cfgPayload.maps_api_key = mapsKey.trim();
      if (homeAddr.trim()) {
        cfgPayload.home_address = homeAddr.trim();
        setOriginInput((prev) => prev || homeAddr.trim());
      }
      if (workAddr.trim()) cfgPayload.work_address = workAddr.trim();
      if (Object.keys(cfgPayload).length > 0) {
        await api.configureGoogleSuite(cfgPayload);
      }
      const started = await api.startGoogleOAuth();
      const authUrl = String(started.authorize_url ?? "");
      if (authUrl) {
        setAwaitingOAuth(true);
        setClientSecretJson("");
        setOauthClientSecret("");
        window.open(authUrl, "_blank", "noopener,noreferrer");
        setNotice("Complete Google Sign-In in your browser—OMNIS will connect automatically as soon as you approve.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start Google Sign-In.");
    } finally {
      setBusy(false);
    }
  };

  const handleSignOut = async () => {
    setBusy(true);
    try {
      await api.logoutGoogleSuite();
      setNotice("Signed out of Google account and cleared cached session data.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-out failed.");
    } finally {
      setBusy(false);
    }
  };

  const syncAll = async () => {
    setBusy(true);
    setError("");
    try {
      const res = await api.syncGoogleSuite();
      setDash(asRec(res.dashboard));
      const errs = Array.isArray(res.errors) ? res.errors : [];
      setNotice(
        errs.length > 0
          ? `Synced with ${errs.length} API warning(s): ${String(errs[0])}`
          : `Synchronized live Google account at ${String(res.synced_at ?? "now")}.`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Live Google sync failed.");
    } finally {
      setBusy(false);
    }
  };

  const submitCommand = async (e?: FormEvent, override?: string) => {
    e?.preventDefault();
    const text = (override ?? commandInput).trim();
    if (!text) return;
    setBusy(true);
    setError("");
    try {
      const res = await api.runGoogleCommand(text);
      setCommandReply(String(res.message ?? ""));
      if (!override) setCommandInput("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Command failed.");
    } finally {
      setBusy(false);
    }
  };

  // --- Live Calendar Handlers ---
  const createEventLive = async (e: FormEvent) => {
    e.preventDefault();
    if (!eventTitle.trim()) return;
    setBusy(true);
    setError("");
    try {
      const iso = new Date(eventDateTime).toISOString();
      await api.createGoogleCalendarEvent({
        title: eventTitle.trim(),
        start_iso: iso,
        location: eventLocation.trim(),
      });
      setEventTitle("");
      setEventLocation("");
      setNotice("Created live event on your Google Calendar.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create Calendar event.");
    } finally {
      setBusy(false);
    }
  };

  const saveEditedEvent = async (eventId: string) => {
    setBusy(true);
    setError("");
    try {
      await api.updateGoogleCalendarEvent(eventId, {
        title: editEventTitle.trim() || undefined,
        location: editEventLocation,
        start_iso: editEventIso ? new Date(editEventIso).toISOString() : undefined,
      });
      setEditingEventId(null);
      setNotice("Updated event on your live Google Calendar.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update Calendar event.");
    } finally {
      setBusy(false);
    }
  };

  const removeEventLive = async (eventId: string) => {
    setBusy(true);
    setError("");
    try {
      await api.deleteGoogleCalendarEvent(eventId);
      setNotice("Deleted event from your Google Calendar.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete Calendar event.");
    } finally {
      setBusy(false);
    }
  };

  // --- Live Maps Handlers ---
  const calculateRoute = async (e: FormEvent) => {
    e.preventDefault();
    if (!destInput.trim()) return;
    setBusy(true);
    setError("");
    try {
      const route = await api.computeGoogleRoute({
        origin: originInput.trim(),
        destination: destInput.trim(),
        mode: travelMode,
      });
      setNotice(`Live Google Maps ETA: ${String(route.title)} — ${String(route.subtitle)}`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Google Maps route query failed.");
    } finally {
      setBusy(false);
    }
  };

  const lookupPlaces = async (e: FormEvent) => {
    e.preventDefault();
    if (!placesQuery.trim()) return;
    setBusy(true);
    setError("");
    try {
      const res = await api.searchGooglePlaces(placesQuery.trim(), workAddr || homeAddr);
      setPlacesResult(asList(res.places));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Google Maps Places query failed.");
    } finally {
      setBusy(false);
    }
  };

  // --- Live Gmail Handlers ---
  const sendEmailLive = async (e: FormEvent) => {
    e.preventDefault();
    if (!mailTo.trim() || !mailSubject.trim()) return;
    setBusy(true);
    setError("");
    try {
      await api.sendGoogleEmail({
        to: mailTo.trim(),
        subject: mailSubject.trim(),
        body: mailBody,
      });
      setMailTo("");
      setMailSubject("");
      setMailBody("");
      setNotice("Sent live email via your Gmail account.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gmail send failed.");
    } finally {
      setBusy(false);
    }
  };

  const modifyEmailLive = async (messageId: string, opts: { mark_read?: boolean; archive?: boolean }) => {
    setBusy(true);
    setError("");
    try {
      await api.modifyGoogleEmail(messageId, opts);
      setNotice(opts.archive ? "Archived Gmail thread." : "Marked Gmail thread as read.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gmail update failed.");
    } finally {
      setBusy(false);
    }
  };

  // --- Live Drive & Docs Handlers ---
  const createDocLive = async (e: FormEvent) => {
    e.preventDefault();
    if (!newDocTitle.trim()) return;
    setBusy(true);
    setError("");
    try {
      await api.createGoogleDoc({ title: newDocTitle.trim(), content: newDocContent });
      setNewDocTitle("");
      setNewDocContent("");
      setNotice("Created live Google Doc in your Google Drive.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Google Doc creation failed.");
    } finally {
      setBusy(false);
    }
  };

  const submitAppendDoc = async (docId: string) => {
    if (!appendDocText.trim()) return;
    setBusy(true);
    setError("");
    try {
      await api.appendGoogleDoc(docId, appendDocText);
      setEditingDocId(null);
      setAppendDocText("");
      setNotice("Inserted content into your live Google Doc.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Google Doc edit failed.");
    } finally {
      setBusy(false);
    }
  };

  const submitRenameDrive = async (fileId: string) => {
    if (!renameFileTitle.trim()) return;
    setBusy(true);
    setError("");
    try {
      await api.renameGoogleDriveFile(fileId, renameFileTitle.trim());
      setRenamingFileId(null);
      setRenameFileTitle("");
      setNotice("Renamed file in your Google Drive.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Drive rename failed.");
    } finally {
      setBusy(false);
    }
  };

  // --- Live Google Tasks Handlers ---
  const createTaskLive = async (e: FormEvent) => {
    e.preventDefault();
    if (!newTaskTitle.trim()) return;
    setBusy(true);
    setError("");
    try {
      await api.createGoogleTask({ title: newTaskTitle.trim(), notes: newTaskNotes.trim() });
      setNewTaskTitle("");
      setNewTaskNotes("");
      setNotice("Added task to your live Google Tasks.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Google Task creation failed.");
    } finally {
      setBusy(false);
    }
  };

  const toggleTaskCompleted = async (taskId: string, currentlyCompleted: boolean) => {
    setDash((prev) =>
      prev
        ? {
            ...prev,
            tasks: asList(prev.tasks).map((t) =>
              String(t.id) === taskId ? { ...t, status: currentlyCompleted ? "open" : "completed" } : t,
            ),
          }
        : prev,
    );
    setBusy(true);
    setError("");
    try {
      await api.updateGoogleTask(taskId, { completed: !currentlyCompleted });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Google Task update failed.");
    } finally {
      setBusy(false);
    }
  };

  const removeTaskLive = async (taskId: string) => {
    setBusy(true);
    setError("");
    try {
      await api.deleteGoogleTask(taskId);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Google Task delete failed.");
    } finally {
      setBusy(false);
    }
  };

  const approveAction = async (id: string) => {
    setBusy(true);
    setError("");
    try {
      await api.approveGoogleAction(id);
      setNotice("Approved and executed live mutation on your Google account.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval execution failed.");
    } finally {
      setBusy(false);
    }
  };

  const rejectAction = async (id: string) => {
    setBusy(true);
    try {
      await api.rejectGoogleAction(id);
      setNotice("Rejected proposed Google action.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rejection failed.");
    } finally {
      setBusy(false);
    }
  };

  const saveAccountSettings = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const payload: Json = {
        home_address: homeAddr.trim(),
        work_address: workAddr.trim(),
        sync_interval_minutes: Number(syncMins) || 15,
      };
      if (oauthClientId.trim()) payload.oauth_client_id = oauthClientId.trim();
      if (oauthClientSecret.trim()) payload.oauth_client_secret = oauthClientSecret.trim();
      if (mapsKey.trim()) payload.maps_api_key = mapsKey.trim();
      if (clientSecretJson.trim()) payload.client_secret_json = clientSecretJson.trim();
      await api.configureGoogleSuite(payload);
      setMapsKey("");
      setOauthClientSecret("");
      setClientSecretJson("");
      setNotice("Saved Google Suite settings.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save settings.");
    } finally {
      setBusy(false);
    }
  };

  const createCustomRule = async (e: FormEvent) => {
    e.preventDefault();
    if (!ruleName.trim()) return;
    try {
      await api.upsertGoogleAutomation({
        name: ruleName.trim(),
        trigger_kind: "interval",
        schedule_expr: ruleSchedule,
        action_kind: ruleAction,
        enabled: true,
      });
      setRuleName("");
      setNotice("Created automated schedule.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create schedule.");
    }
  };

  const status = asRec(dash?.status);
  const online = status.online !== false;
  const signedIn = Boolean(status.signed_in);
  const counts = asRec(status.counts);
  const calendar = asList(dash?.calendar);
  const maps = asList(dash?.maps);
  const gmail = asList(dash?.gmail);
  const drive = asList(dash?.drive);
  const gtasks = asList(dash?.tasks);
  const rules = asList(dash?.automation_rules);
  const alerts = asList(dash?.proactive_alerts);
  const pendingActions = asList(dash?.pending_actions).filter(
    (item) => String(item.state) === "AWAITING_APPROVAL",
  );

  return (
    <div className="page google-suite-page">
      <PageHeader
        eyebrow="REAL-TIME GOOGLE WORKSPACE & MAPS"
        title="Google Suite"
        action={
          signedIn && online ? (
            <div className="google-header-actions">
              <span className="live-chip">
                <i /> {String(status.account_email || status.account_name || "Google Connected")}
              </span>
              <button type="button" className="primary-button" disabled={busy} onClick={() => void syncAll()}>
                {busy ? "Syncing…" : "Sync live now ↻"}
              </button>
              <button type="button" className="secondary-button" disabled={busy} onClick={() => void handleSignOut()}>
                Sign out
              </button>
            </div>
          ) : (
            <span className={`tag ${!online ? "amber" : ""}`}>
              {!online ? "Device Offline" : "Sign-In Required"}
            </span>
          )
        }
      />

      {error && <div className="notice" role="alert">{error}</div>}
      {notice && <div className="notice" role="status">{notice}</div>}

      {/* GATE 1: STRICT OFFLINE GUARD */}
      {dash && !online && (
        <section className="panel google-gate-panel" aria-label="Google Offline Notice">
          <p className="eyebrow">INTERNET CONNECTION REQUIRED</p>
          <h2>Connect to the internet to use Google Suite</h2>
          <p>
            Google Suite operates strictly on real-time data from your live Google Calendar, Google Maps, Gmail,
            Google Drive/Docs, and Google Tasks. OMNIS never displays simulated or offline placeholder items.
          </p>
          <div className="google-header-actions">
            <button type="button" className="primary-button" onClick={() => void load()}>
              Retry internet check
            </button>
          </div>
        </section>
      )}

      {/* GATE 2: REAL GOOGLE OAUTH 2.0 SIGN-IN ONBOARDING */}
      {dash && online && !signedIn && (
        <section className="panel google-gate-panel" aria-label="Sign in with Google">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">GOOGLE ACCOUNT AUTHENTICATION (OAUTH 2.0 PKCE)</p>
              <h2>Sign in to your Google account to unlock real-time sync & editing</h2>
            </div>
            {awaitingOAuth && <span className="live-chip"><i /> Waiting for browser consent…</span>}
          </div>
          <p className="muted">
            Your OAuth tokens are stored exclusively on your local machine in SQLite and talk directly to{" "}
            <code>googleapis.com</code>. Enable <strong>Calendar, Gmail, Drive, Google Docs, and Tasks APIs</strong> in
            your Google Cloud project, create a <strong>Desktop App</strong> OAuth Client ID (with redirect URI{" "}
            <code>{`${apiBaseUrl}/system/google/oauth/callback`}</code>), and sign in below:
          </p>
          <form className="google-stack-form" onSubmit={(e) => void startGoogleSignIn(e)}>
            <textarea
              aria-label="Google client_secret.json"
              rows={3}
              value={clientSecretJson}
              onChange={(e) => setClientSecretJson(e.target.value)}
              placeholder='Paste your downloaded Google Cloud client_secret.json here (or fill Client ID & Secret below)...'
            />
            <div className="setup-form-row">
              <input
                aria-label="Google OAuth Client ID"
                value={oauthClientId}
                onChange={(e) => setOauthClientId(e.target.value)}
                placeholder="OAuth 2.0 Client ID (e.g. 123456-abc.apps.googleusercontent.com)"
              />
              <input
                aria-label="Google OAuth Client Secret"
                type="password"
                value={oauthClientSecret}
                onChange={(e) => setOauthClientSecret(e.target.value)}
                placeholder={status.has_client_secret ? "Client Secret saved (enter to update)" : "OAuth Client Secret"}
              />
              <input
                aria-label="Google Maps API Key"
                type="password"
                value={mapsKey}
                onChange={(e) => setMapsKey(e.target.value)}
                placeholder={status.masked_maps_api_key ? `Maps Key (${String(status.masked_maps_api_key)})` : "Google Maps API Key (optional, for live traffic)"}
              />
            </div>
            <div className="setup-form-row">
              <input
                aria-label="Home address"
                value={homeAddr}
                onChange={(e) => setHomeAddr(e.target.value)}
                placeholder="Home address (for live Maps departure alerts)"
              />
              <input
                aria-label="Work address"
                value={workAddr}
                onChange={(e) => setWorkAddr(e.target.value)}
                placeholder="Work / Office address"
              />
              <button type="submit" className="primary-button" disabled={busy}>
                {busy ? "Preparing OAuth…" : "Sign in with Google ↗"}
              </button>
            </div>
          </form>
        </section>
      )}

      {/* AUTHENTICATED + ONLINE LIVE WORKSPACE */}
      {dash && online && signedIn && (
        <>
          <section className="panel google-command-panel" aria-label="Google Command Console">
            <div className="panel-heading">
              <div>
                <p className="eyebrow">NATURAL COMMAND & LIVE EDITING ENGINE</p>
                <h2>Ask or instruct OMNIS to read, schedule, reschedule, send, or edit</h2>
              </div>
              <span className="tag green">Live Google Cloud Connected</span>
            </div>
            <form className="google-command-form" onSubmit={(e) => void submitCommand(e)}>
              <input
                aria-label="Google natural command"
                value={commandInput}
                onChange={(e) => setCommandInput(e.target.value)}
                placeholder='e.g. Schedule meeting "Design Review" at 15:00 at SoMa — or Reschedule "Design Review" to 16:30 — or Create Google Doc "Sprint Notes"'
              />
              <button type="submit" className="primary-button" disabled={busy || !commandInput.trim()}>
                Run on live account
              </button>
            </form>
            {commandReply && (
              <div className="google-command-output" aria-label="Command response">
                <pre>{commandReply}</pre>
              </div>
            )}
          </section>

          {pendingActions.length > 0 && (
            <section className="panel google-approvals-banner" aria-label="Pending Google approvals">
              <div className="panel-heading">
                <div>
                  <p className="eyebrow">HUMAN SAFETY GATE</p>
                  <h2>{pendingActions.length} live Google mutation(s) awaiting your approval</h2>
                </div>
              </div>
              <div className="google-pending-list">
                {pendingActions.map((act) => {
                  const aid = String(act.id);
                  return (
                    <article className="google-pending-card" key={aid}>
                      <div>
                        <span className="tag amber">{String(act.action_type)}</span>
                        <strong>{String(act.title)}</strong>
                        <small>Approving executes this change directly on your signed-in Google account.</small>
                      </div>
                      <div className="nudge-actions">
                        <button type="button" className="primary-button" onClick={() => void approveAction(aid)}>
                          Approve & apply to Google
                        </button>
                        <button type="button" className="secondary-button" onClick={() => void rejectAction(aid)}>
                          Reject
                        </button>
                      </div>
                    </article>
                  );
                })}
              </div>
            </section>
          )}

          <div className="stats-grid">
            <StatCard label="Google Calendar" value={Number(counts.calendar ?? 0)} detail="live upcoming events" />
            <StatCard label="Google Maps" value={Number(counts.maps ?? 0)} detail="live traffic routes" tone="blue" />
            <StatCard label="Gmail Inbox" value={Number(counts.gmail ?? 0)} detail="synced inbox threads" tone="amber" />
            <StatCard label="Drive & Tasks" value={Number(counts.drive ?? 0) + Number(counts.tasks ?? 0)} detail="live Drive files & Tasks" tone="green" />
          </div>

          <div className="world-lens-switcher google-tabs" role="tablist" aria-label="Google Suite sections">
            {([
              ["overview", "Overview & Alerts"],
              ["calendar_maps", "Calendar & Maps"],
              ["gmail", "Gmail"],
              ["drive_tasks", "Drive, Docs & Tasks"],
              ["automations", "Automations & Account"],
            ] as Array<[SuiteTab, string]>).map(([key, label]) => {
              const active = activeTab === key;
              return (
                <button
                  key={key}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  className={`world-lens-btn ${active ? "active" : ""}`}
                  onClick={() => setActiveTab(key)}
                >
                  {active && <motion.span layoutId="google-suite-tab-pill" className="world-lens-pill" />}
                  <span className="world-lens-text">{label}</span>
                </button>
              );
            })}
          </div>

          <AnimatePresence mode="wait">
            {activeTab === "overview" && (
              <motion.div key="tab-overview" className="google-tab-body" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
                <section className="panel">
                  <div className="panel-heading">
                    <div>
                      <p className="eyebrow">REAL-TIME PROACTIVE ALERTS</p>
                      <h2>Live Commute, Schedule & Priority Inbox Signals</h2>
                    </div>
                    <div className="google-header-actions">
                      <button
                        type="button"
                        className="secondary-button"
                        onClick={() => void api.extractGmailTasks().then((r) => { setNotice(`Extracted ${String(r.created_count ?? 0)} Gmail thread(s) to Tasks.`); return load(); })}
                      >
                        Extract Gmail → OMNIS Tasks
                      </button>
                      <button
                        type="button"
                        className="secondary-button"
                        onClick={() => void api.indexDriveMemory().then((r) => { setNotice(`Indexed ${String(r.indexed_count ?? 0)} Drive file(s) to Memory.`); return load(); })}
                      >
                        Index Drive → OMNIS Memory
                      </button>
                    </div>
                  </div>
                  {alerts.length === 0 ? (
                    <p className="muted">
                      Connected as <strong>{String(status.account_email || status.account_name)}</strong>. Last live sync:{" "}
                      <code>{String(status.last_synced_at ?? "Just now")}</code>. No urgent traffic delays or priority inbox blockers detected.
                    </p>
                  ) : (
                    <div className="attention-signals-grid">
                      {alerts.map((al) => (
                        <article className="attention-card high" key={String(al.id)}>
                          <span className="tag amber">{String(al.service).toUpperCase()}</span>
                          <strong>{String(al.title)}</strong>
                          <small>{String(al.detail)}</small>
                        </article>
                      ))}
                    </div>
                  )}
                </section>
              </motion.div>
            )}

            {activeTab === "calendar_maps" && (
              <motion.div key="tab-cal-maps" className="google-tab-body" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
                <div className="dashboard-grid">
                  <section className="panel" aria-label="Google Calendar Schedule">
                    <div className="panel-heading">
                      <div>
                        <p className="eyebrow">GOOGLE CALENDAR (LIVE READ / CREATE / EDIT / DELETE)</p>
                        <h2>Upcoming Events</h2>
                      </div>
                    </div>
                    <form className="setup-form-row" onSubmit={(e) => void createEventLive(e)}>
                      <input aria-label="New event title" value={eventTitle} onChange={(e) => setEventTitle(e.target.value)} placeholder="Event title" />
                      <input aria-label="New event date and time" type="datetime-local" value={eventDateTime} onChange={(e) => setEventDateTime(e.target.value)} />
                      <input aria-label="New event location" value={eventLocation} onChange={(e) => setEventLocation(e.target.value)} placeholder="Venue / address" />
                      <button type="submit" className="primary-button" disabled={busy || !eventTitle.trim()}>Create on Calendar</button>
                    </form>
                    <div className="google-items-stack">
                      {calendar.length === 0 ? <p className="muted">No upcoming events in your Google Calendar.</p> : calendar.map((ev) => {
                        const eid = String(ev.id);
                        const isEditing = editingEventId === eid;
                        return (
                          <article className="google-item-card" key={eid}>
                            {isEditing ? (
                              <div className="google-inline-editor">
                                <input aria-label="Edit event title" value={editEventTitle} onChange={(e) => setEditEventTitle(e.target.value)} />
                                <input aria-label="Edit event time" type="datetime-local" value={editEventIso} onChange={(e) => setEditEventIso(e.target.value)} />
                                <input aria-label="Edit event location" value={editEventLocation} onChange={(e) => setEditEventLocation(e.target.value)} placeholder="Location" />
                                <div className="nudge-actions">
                                  <button type="button" className="primary-button" onClick={() => void saveEditedEvent(eid)}>Save</button>
                                  <button type="button" className="secondary-button" onClick={() => setEditingEventId(null)}>Cancel</button>
                                </div>
                              </div>
                            ) : (
                              <>
                                <div className="google-item-row">
                                  <div>
                                    <strong>{String(ev.title)}</strong>
                                    <small>{String(ev.subtitle)} · {String(ev.scheduled_at ?? "")}</small>
                                    {Boolean(ev.summary) && <p>{String(ev.summary)}</p>}
                                  </div>
                                  <div className="nudge-actions">
                                    <button
                                      type="button"
                                      className="secondary-button"
                                      onClick={() => {
                                        setEditingEventId(eid);
                                        setEditEventTitle(String(ev.title ?? ""));
                                        setEditEventLocation(String(ev.location ?? ""));
                                        setEditEventIso(String(ev.scheduled_at ?? "").slice(0, 16));
                                      }}
                                    >
                                      Edit
                                    </button>
                                    <button type="button" className="secondary-button" onClick={() => void removeEventLive(eid)}>
                                      Delete
                                    </button>
                                  </div>
                                </div>
                              </>
                            )}
                          </article>
                        );
                      })}
                    </div>
                  </section>

                  <section className="panel" aria-label="Google Maps Route Calculator">
                    <div className="panel-heading">
                      <div>
                        <p className="eyebrow">GOOGLE MAPS PLATFORM (LIVE DIRECTIONS & PLACES)</p>
                        <h2>Real-Time Route ETA & Places</h2>
                      </div>
                    </div>
                    {!status.maps_live_key_configured && (
                      <p className="muted">Add your <strong>Google Maps Platform API Key</strong> in the <em>Automations & Account</em> tab to query live Directions traffic and Places.</p>
                    )}
                    <form className="setup-form-row" onSubmit={(e) => void calculateRoute(e)}>
                      <input aria-label="Route origin" value={originInput} onChange={(e) => setOriginInput(e.target.value)} placeholder="Origin address" />
                      <input aria-label="Route destination" value={destInput} onChange={(e) => setDestInput(e.target.value)} placeholder="Destination address" />
                      <select aria-label="Travel mode" value={travelMode} onChange={(e) => setTravelMode(e.target.value)}>
                        <option value="driving">Driving (live traffic)</option>
                        <option value="transit">Transit</option>
                        <option value="walking">Walking</option>
                      </select>
                      <button type="submit" className="primary-button" disabled={busy || !destInput.trim()}>Live ETA</button>
                    </form>

                    <div className="google-items-stack">
                      {maps.map((r) => (
                        <article className="google-item-card" key={String(r.id)}>
                          <span className="tag">{String(r.status).toUpperCase()}</span>
                          <strong>{String(r.title)}</strong>
                          <small>{String(r.subtitle)}</small>
                          <p>{String(r.summary)}</p>
                        </article>
                      ))}
                    </div>

                    <form className="setup-form-row" onSubmit={(e) => void lookupPlaces(e)}>
                      <input aria-label="Search Google Maps places" value={placesQuery} onChange={(e) => setPlacesQuery(e.target.value)} placeholder="Search live Google Maps Places" />
                      <button type="submit" className="secondary-button" disabled={busy || !placesQuery.trim()}>Search Places</button>
                    </form>
                    {placesResult.length > 0 && (
                      <div className="google-items-stack">
                        {placesResult.map((pl, idx) => (
                          <article className="google-item-card" key={`${String(pl.name)}-${idx}`}>
                            <strong>{String(pl.name)} {pl.rating ? `· ★ ${String(pl.rating)}` : ""}</strong>
                            <small>{String(pl.address)}</small>
                          </article>
                        ))}
                      </div>
                    )}
                  </section>
                </div>
              </motion.div>
            )}

            {activeTab === "gmail" && (
              <motion.div key="tab-gmail" className="google-tab-body" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
                <div className="dashboard-grid">
                  <section className="panel" aria-label="Gmail Priority Triage">
                    <div className="panel-heading">
                      <div>
                        <p className="eyebrow">LIVE GMAIL INBOX</p>
                        <h2>Read, Reply, Mark Read & Archive</h2>
                      </div>
                    </div>
                    <div className="google-items-stack">
                      {gmail.length === 0 ? <p className="muted">No inbox messages returned.</p> : gmail.map((m) => {
                        const mid = String(m.id);
                        const meta = asRec(m.metadata);
                        return (
                          <article className="google-item-card" key={mid}>
                            <div className="google-item-row">
                              <div>
                                <span className={`tag ${m.status === "action_required" ? "amber" : ""}`}>{String(m.status)}</span>
                                <strong>{String(m.title)}</strong>
                                <small>{String(m.subtitle)}</small>
                                <p>{String(m.summary)}</p>
                              </div>
                              {m.status !== "sent" && (
                                <div className="nudge-actions">
                                  <button
                                    type="button"
                                    className="secondary-button"
                                    onClick={() => {
                                      setMailTo(String(meta.sender ?? ""));
                                      setMailSubject(`Re: ${String(m.title)}`);
                                    }}
                                  >
                                    Reply
                                  </button>
                                  {Boolean(meta.unread) && (
                                    <button type="button" className="secondary-button" onClick={() => void modifyEmailLive(mid, { mark_read: true })}>
                                      Mark read
                                    </button>
                                  )}
                                  <button type="button" className="secondary-button" onClick={() => void modifyEmailLive(mid, { archive: true })}>
                                    Archive
                                  </button>
                                </div>
                              )}
                            </div>
                          </article>
                        );
                      })}
                    </div>
                  </section>

                  <section className="panel" aria-label="Live Gmail Compose">
                    <div className="panel-heading">
                      <div>
                        <p className="eyebrow">SEND VIA GMAIL API</p>
                        <h2>Compose & Send Email</h2>
                      </div>
                    </div>
                    <form className="google-stack-form" onSubmit={(e) => void sendEmailLive(e)}>
                      <input aria-label="Recipient email" value={mailTo} onChange={(e) => setMailTo(e.target.value)} placeholder="To (recipient email)" />
                      <input aria-label="Email subject" value={mailSubject} onChange={(e) => setMailSubject(e.target.value)} placeholder="Subject" />
                      <textarea aria-label="Email body" rows={4} value={mailBody} onChange={(e) => setMailBody(e.target.value)} placeholder="Write message..." />
                      <button type="submit" className="primary-button" disabled={busy || !mailTo.trim() || !mailSubject.trim()}>
                        Send via Gmail
                      </button>
                    </form>
                  </section>
                </div>
              </motion.div>
            )}

            {activeTab === "drive_tasks" && (
              <motion.div key="tab-drive-tasks" className="google-tab-body" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
                <div className="dashboard-grid">
                  <section className="panel" aria-label="Google Drive Knowledge">
                    <div className="panel-heading">
                      <div>
                        <p className="eyebrow">GOOGLE DRIVE & DOCS (CREATE / APPEND / RENAME)</p>
                        <h2>Live Drive Files & Google Docs</h2>
                      </div>
                    </div>
                    <form className="google-stack-form" onSubmit={(e) => void createDocLive(e)}>
                      <div className="setup-form-row">
                        <input aria-label="New Google Doc title" value={newDocTitle} onChange={(e) => setNewDocTitle(e.target.value)} placeholder="New Google Doc title" />
                        <button type="submit" className="primary-button" disabled={busy || !newDocTitle.trim()}>Create Google Doc</button>
                      </div>
                      <textarea aria-label="Initial Google Doc content" rows={2} value={newDocContent} onChange={(e) => setNewDocContent(e.target.value)} placeholder="Optional initial document text..." />
                    </form>

                    <div className="google-items-stack">
                      {drive.length === 0 ? <p className="muted">No files found in your Google Drive.</p> : drive.map((d) => {
                        const fid = String(d.id);
                        const meta = asRec(d.metadata);
                        const isDoc = String(meta.mime_type ?? "").includes("document");
                        return (
                          <article className="google-item-card" key={fid}>
                            <div className="google-item-row">
                              <div>
                                <strong>{String(d.title)}</strong>
                                <small>{String(d.subtitle)}</small>
                              </div>
                              <div className="nudge-actions">
                                {isDoc && (
                                  <button type="button" className="secondary-button" onClick={() => setEditingDocId(editingDocId === fid ? null : fid)}>
                                    Append text
                                  </button>
                                )}
                                <button
                                  type="button"
                                  className="secondary-button"
                                  onClick={() => {
                                    setRenamingFileId(renamingFileId === fid ? null : fid);
                                    setRenameFileTitle(String(d.title ?? ""));
                                  }}
                                >
                                  Rename
                                </button>
                                {Boolean(meta.web_link) && (
                                  <a className="secondary-button" href={String(meta.web_link)} target="_blank" rel="noopener noreferrer">
                                    Open ↗
                                  </a>
                                )}
                              </div>
                            </div>
                            {editingDocId === fid && (
                              <div className="google-inline-editor">
                                <textarea aria-label="Append text to Google Doc" rows={2} value={appendDocText} onChange={(e) => setAppendDocText(e.target.value)} placeholder="Text to insert into this Google Doc..." />
                                <button type="button" className="primary-button" onClick={() => void submitAppendDoc(fid)}>Save to Google Doc</button>
                              </div>
                            )}
                            {renamingFileId === fid && (
                              <div className="setup-form-row">
                                <input aria-label="New Drive file name" value={renameFileTitle} onChange={(e) => setRenameFileTitle(e.target.value)} />
                                <button type="button" className="primary-button" onClick={() => void submitRenameDrive(fid)}>Save name</button>
                              </div>
                            )}
                          </article>
                        );
                      })}
                    </div>
                  </section>

                  <section className="panel" aria-label="Google Tasks">
                    <div className="panel-heading">
                      <div>
                        <p className="eyebrow">LIVE GOOGLE TASKS (CREATE / COMPLETE / DELETE)</p>
                        <h2>Google Tasks</h2>
                      </div>
                      <Link className="secondary-button" to="/tasks">OMNIS Tasks →</Link>
                    </div>
                    <form className="setup-form-row" onSubmit={(e) => void createTaskLive(e)}>
                      <input aria-label="New Google Task title" value={newTaskTitle} onChange={(e) => setNewTaskTitle(e.target.value)} placeholder="Add a Google Task..." />
                      <input aria-label="New Google Task notes" value={newTaskNotes} onChange={(e) => setNewTaskNotes(e.target.value)} placeholder="Notes (optional)" />
                      <button type="submit" className="primary-button" disabled={busy || !newTaskTitle.trim()}>Add Task</button>
                    </form>
                    <div className="google-items-stack">
                      {gtasks.length === 0 ? <p className="muted">No tasks in your default Google Tasks list.</p> : gtasks.map((t) => {
                        const tid = String(t.id);
                        const isDone = String(t.status) === "completed";
                        return (
                          <article className="google-item-card" key={tid}>
                            <div className="google-item-row">
                              <label className="wakeup-toggle">
                                <input
                                  type="checkbox"
                                  aria-label={`Complete ${String(t.title)}`}
                                  checked={isDone}
                                  onChange={() => void toggleTaskCompleted(tid, isDone)}
                                />
                                <strong style={{ textDecoration: isDone ? "line-through" : "none" }}>{String(t.title)}</strong>
                              </label>
                              <button type="button" className="secondary-button" onClick={() => void removeTaskLive(tid)}>
                                Delete
                              </button>
                            </div>
                            {Boolean(t.summary) && <small>{String(t.summary)}</small>}
                          </article>
                        );
                      })}
                    </div>
                  </section>
                </div>
              </motion.div>
            )}

            {activeTab === "automations" && (
              <motion.div key="tab-automations" className="google-tab-body" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
                <section className="panel" aria-label="Automated Google Schedules">
                  <div className="panel-heading">
                    <div>
                      <p className="eyebrow">AUTOMATED SCHEDULES</p>
                      <h2>Live Sync, Commute & Inbox Pipelines</h2>
                    </div>
                  </div>
                  <form className="setup-form-row" onSubmit={(e) => void createCustomRule(e)}>
                    <input aria-label="Automation name" value={ruleName} onChange={(e) => setRuleName(e.target.value)} placeholder="Rule name" />
                    <select aria-label="Automation schedule" value={ruleSchedule} onChange={(e) => setRuleSchedule(e.target.value)}>
                      <option value="every_10m">Every 10 minutes</option>
                      <option value="every_15m">Every 15 minutes</option>
                      <option value="every_30m">Every 30 minutes</option>
                      <option value="08:00">Daily at 08:00</option>
                    </select>
                    <select aria-label="Automation action" value={ruleAction} onChange={(e) => setRuleAction(e.target.value)}>
                      <option value="sync_all">Sync All Live Google Services</option>
                      <option value="commute_brief">Calendar × Google Maps Departure Check</option>
                      <option value="inbox_to_tasks">Extract Urgent Gmail → OMNIS Tasks</option>
                      <option value="drive_to_memory">Index Google Drive → OMNIS Memory</option>
                    </select>
                    <button type="submit" className="primary-button" disabled={!ruleName.trim()}>Add schedule</button>
                  </form>

                  <div className="google-items-stack">
                    {rules.map((rule) => {
                      const rid = String(rule.id);
                      return (
                        <div className="list-row" key={rid}>
                          <span>
                            <strong>{String(rule.name)}</strong>
                            <small>Schedule: {String(rule.schedule_expr)} · Last result: {String(rule.last_result ?? "Ready")}</small>
                          </span>
                          <div className="nudge-actions">
                            <button
                              type="button"
                              className="secondary-button"
                              onClick={() => void api.runGoogleAutomation(rid).then((r) => { setNotice(String(r.summary ?? "Executed")); return load(); })}
                            >
                              Run now
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </section>

                <section className="panel" aria-label="Google Cloud Credentials">
                  <div className="panel-heading">
                    <div>
                      <p className="eyebrow">GOOGLE ACCOUNT & MAPS KEYS</p>
                      <h2>Signed in as {String(status.account_email || status.account_name)}</h2>
                    </div>
                  </div>
                  <form className="google-stack-form" onSubmit={(e) => void saveAccountSettings(e)}>
                    <div className="setup-form-row">
                      <input aria-label="Home address" value={homeAddr} onChange={(e) => setHomeAddr(e.target.value)} placeholder="Home address" />
                      <input aria-label="Work address" value={workAddr} onChange={(e) => setWorkAddr(e.target.value)} placeholder="Work address" />
                      <input aria-label="Sync interval minutes" type="number" min={1} max={240} value={syncMins} onChange={(e) => setSyncMins(e.target.value)} />
                    </div>
                    <div className="setup-form-row">
                      <input
                        aria-label="Google Maps API Key"
                        type="password"
                        value={mapsKey}
                        onChange={(e) => setMapsKey(e.target.value)}
                        placeholder={status.masked_maps_api_key ? `Saved Maps Key (${String(status.masked_maps_api_key)})` : "Google Maps Platform API Key (AIza...)"}
                      />
                      <button type="submit" className="primary-button" disabled={busy}>Save settings</button>
                    </div>
                  </form>
                </section>
              </motion.div>
            )}
          </AnimatePresence>
        </>
      )}
    </div>
  );
}
