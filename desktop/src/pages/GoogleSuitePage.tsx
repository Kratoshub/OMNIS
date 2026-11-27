import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, type Json } from "../api/client";
import { PageHeader, StatCard } from "../components/Shell";

type Rec = Record<string, unknown>;
const asRec = (v: unknown): Rec => (v && typeof v === "object" ? (v as Rec) : {});
const asList = (v: unknown): Rec[] => (Array.isArray(v) ? v.map(asRec) : []);

type SuiteTab = "overview" | "calendar_maps" | "gmail" | "drive_tasks" | "automations";

export function GoogleSuitePage() {
  const [dash, setDash] = useState<Rec | null>(null);
  const [activeTab, setActiveTab] = useState<SuiteTab>("overview");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  // Natural Command Bar state
  const [commandInput, setCommandInput] = useState("");
  const [commandReply, setCommandReply] = useState("");

  // Google Maps Route & Places state
  const [originInput, setOriginInput] = useState("Home");
  const [destInput, setDestInput] = useState("SoMa Innovation Center, San Francisco");
  const [travelMode, setTravelMode] = useState("driving");
  const [placesQuery, setPlacesQuery] = useState("Specialty coffee");
  const [placesResult, setPlacesResult] = useState<Rec[]>([]);

  // Calendar Event Proposal state
  const [eventTitle, setEventTitle] = useState("");
  const [eventTime, setEventTime] = useState("15:00");
  const [eventLocation, setEventLocation] = useState("");

  // Gmail Compose Proposal state
  const [mailTo, setMailTo] = useState("");
  const [mailSubject, setMailSubject] = useState("");
  const [mailBody, setMailBody] = useState("");

  // Automation Rule state
  const [ruleName, setRuleName] = useState("");
  const [ruleSchedule, setRuleSchedule] = useState("every_15m");
  const [ruleAction, setRuleAction] = useState("sync_all");

  // Credentials & Locations state
  const [oauthClientId, setOauthClientId] = useState("");
  const [oauthToken, setOauthToken] = useState("");
  const [mapsKey, setMapsKey] = useState("");
  const [homeAddr, setHomeAddr] = useState("Home");
  const [workAddr, setWorkAddr] = useState("Downtown Office");
  const [syncMins, setSyncMins] = useState("15");

  const load = async () => {
    try {
      const data = await api.googleDashboard();
      const rec = asRec(data);
      setDash(rec);
      const st = asRec(rec.status);
      if (typeof st.oauth_client_id === "string") setOauthClientId(st.oauth_client_id);
      if (typeof st.home_address === "string" && st.home_address) {
        setHomeAddr(st.home_address);
        setOriginInput(st.home_address);
      }
      if (typeof st.work_address === "string" && st.work_address) setWorkAddr(st.work_address);
      if (st.sync_interval_minutes) setSyncMins(String(st.sync_interval_minutes));
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load Google Suite.");
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const seedSample = async () => {
    setBusy(true);
    try {
      const res = await api.seedGoogleSuite();
      setDash(asRec(res));
      setNotice("Loaded realistic Google Calendar, Maps commute routes, Gmail threads, Drive docs, and Tasks.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to seed Google workspace.");
    } finally {
      setBusy(false);
    }
  };

  const syncAll = async () => {
    setBusy(true);
    try {
      const res = await api.syncGoogleSuite();
      setDash(asRec(res.dashboard));
      setNotice(`Synchronized Google Suite at ${String(res.synced_at ?? "now")}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sync failed.");
    } finally {
      setBusy(false);
    }
  };

  const submitCommand = async (e?: FormEvent, override?: string) => {
    e?.preventDefault();
    const text = (override ?? commandInput).trim();
    if (!text) return;
    setBusy(true);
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

  const calculateRoute = async (e: FormEvent) => {
    e.preventDefault();
    if (!destInput.trim()) return;
    setBusy(true);
    try {
      const route = await api.computeGoogleRoute({
        origin: originInput.trim(),
        destination: destInput.trim(),
        mode: travelMode,
      });
      setNotice(`Computed Google Maps route: ${String(route.title)} (${String(route.subtitle)})`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Route calculation failed.");
    } finally {
      setBusy(false);
    }
  };

  const lookupPlaces = async (e: FormEvent) => {
    e.preventDefault();
    if (!placesQuery.trim()) return;
    setBusy(true);
    try {
      const res = await api.searchGooglePlaces(placesQuery.trim(), workAddr);
      setPlacesResult(asList(res.places));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Places lookup failed.");
    } finally {
      setBusy(false);
    }
  };

  const proposeCalendarEvent = async (e: FormEvent) => {
    e.preventDefault();
    if (!eventTitle.trim()) return;
    const locPart = eventLocation.trim() ? ` at ${eventLocation.trim()}` : "";
    await submitCommand(undefined, `Schedule meeting "${eventTitle.trim()}" at ${eventTime}${locPart}`);
    setEventTitle("");
    setEventLocation("");
  };

  const proposeEmail = async (e: FormEvent) => {
    e.preventDefault();
    if (!mailTo.trim() || !mailSubject.trim()) return;
    await submitCommand(
      undefined,
      `Draft email to ${mailTo.trim()} with subject "${mailSubject.trim()}" saying "${mailBody.trim() || "Sharing update."}"`,
    );
    setMailTo("");
    setMailSubject("");
    setMailBody("");
  };

  const approveAction = async (id: string) => {
    setBusy(true);
    try {
      await api.approveGoogleAction(id);
      setNotice("Approved and executed Google action.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval failed.");
    } finally {
      setBusy(false);
    }
  };

  const rejectAction = async (id: string) => {
    setBusy(true);
    try {
      await api.rejectGoogleAction(id);
      setNotice("Rejected Google action.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rejection failed.");
    } finally {
      setBusy(false);
    }
  };

  const extractGmailTasks = async () => {
    setBusy(true);
    try {
      const res = await api.extractGmailTasks();
      setNotice(`Extracted ${String(res.created_count ?? 0)} priority Gmail thread(s) into OMNIS Tasks.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Extraction failed.");
    } finally {
      setBusy(false);
    }
  };

  const indexDrive = async () => {
    setBusy(true);
    try {
      const res = await api.indexDriveMemory();
      setNotice(`Indexed ${String(res.indexed_count ?? 0)} Google Drive document(s) into OMNIS Long-Term Memory.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Drive indexing failed.");
    } finally {
      setBusy(false);
    }
  };

  const runRuleNow = async (ruleId: string) => {
    setBusy(true);
    try {
      const res = await api.runGoogleAutomation(ruleId);
      setNotice(String(res.summary ?? "Automation executed."));
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Automation run failed.");
    } finally {
      setBusy(false);
    }
  };

  const toggleRule = async (rule: Rec) => {
    try {
      await api.upsertGoogleAutomation({
        id: rule.id,
        name: rule.name,
        trigger_kind: rule.trigger_kind,
        schedule_expr: rule.schedule_expr,
        action_kind: rule.action_kind,
        enabled: !rule.enabled,
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update automation.");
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
      setNotice("Created automated Google schedule.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create rule.");
    }
  };

  const saveCredentials = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const payload: Json = {
        oauth_client_id: oauthClientId.trim(),
        home_address: homeAddr.trim(),
        work_address: workAddr.trim(),
        sync_interval_minutes: Number(syncMins) || 15,
      };
      if (oauthToken.trim()) payload.oauth_access_token = oauthToken.trim();
      if (mapsKey.trim()) payload.maps_api_key = mapsKey.trim();
      await api.configureGoogleSuite(payload);
      setOauthToken("");
      setMapsKey("");
      setNotice("Saved Google Suite credentials and commute locations.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to save configuration.");
    } finally {
      setBusy(false);
    }
  };

  const status = asRec(dash?.status);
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
        eyebrow="ECOSYSTEM INTELLIGENCE"
        title="Google Suite & Maps Command Center"
        action={
          <div className="google-header-actions">
            <button type="button" className="secondary-button" disabled={busy} onClick={() => void seedSample()}>
              Load workspace sample
            </button>
            <button type="button" className="primary-button" disabled={busy} onClick={() => void syncAll()}>
              {busy ? "Syncing…" : "Sync Google Suite ↻"}
            </button>
          </div>
        }
      />

      {error && <div className="notice" role="alert">{error}</div>}
      {notice && <div className="notice" role="status">{notice}</div>}

      {/* Natural Language Google Command Console */}
      <section className="panel google-command-panel" aria-label="Google Command Console">
        <div className="panel-heading">
          <div>
            <p className="eyebrow">NATURAL COMMAND & QUERY ENGINE</p>
            <h2>Control Calendar, Maps, Gmail, Drive & Schedules in plain English</h2>
          </div>
          <span className="tag">{status.mode === "live_google_cloud" ? "Live Google Cloud API" : "Local Twin + MCP Ready"}</span>
        </div>
        <form className="google-command-form" onSubmit={(e) => void submitCommand(e)}>
          <input
            aria-label="Google natural command"
            value={commandInput}
            onChange={(e) => setCommandInput(e.target.value)}
            placeholder='Try: Schedule meeting "Board Sync" at 16:00 at SoMa Tech Hub — or: Check traffic to Palo Alto'
          />
          <button type="submit" className="primary-button" disabled={busy || !commandInput.trim()}>
            Execute command
          </button>
        </form>
        <div className="google-preset-chips">
          <button type="button" onClick={() => void submitCommand(undefined, "Give me my Google workspace summary")}>
            Workspace summary
          </button>
          <button type="button" onClick={() => void submitCommand(undefined, "Check traffic to Palo Alto Innovation Park")}>
            Maps traffic check
          </button>
          <button type="button" onClick={() => void submitCommand(undefined, 'Schedule meeting "Investor Sync" at 15:30 at SoMa Hub')}>
            Schedule event + Maps ETA
          </button>
          <button type="button" onClick={() => void submitCommand(undefined, "Automate Google sync every 10 minutes")}>
            Automate 10m sync
          </button>
        </div>
        {commandReply && (
          <div className="google-command-output" aria-label="Command response">
            <pre>{commandReply}</pre>
          </div>
        )}
      </section>

      {/* Pending Human Approvals for Mutating Google Actions */}
      {pendingActions.length > 0 && (
        <section className="panel google-approvals-banner" aria-label="Pending Google approvals">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">HUMAN SAFETY GATE</p>
              <h2>{pendingActions.length} Google action(s) awaiting your approval</h2>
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
                    <small>Nothing is sent or written to your calendar/inbox until you approve.</small>
                  </div>
                  <div className="nudge-actions">
                    <button type="button" className="primary-button" onClick={() => void approveAction(aid)}>
                      Approve & execute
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
        <StatCard label="Google Calendar" value={Number(counts.calendar ?? 0)} detail="upcoming events tracked" />
        <StatCard label="Google Maps" value={Number(counts.maps ?? 0)} detail="live commute & traffic routes" tone="blue" />
        <StatCard label="Gmail Triage" value={Number(counts.gmail ?? 0)} detail="priority & unread threads" tone="amber" />
        <StatCard label="Drive & Tasks" value={Number(counts.drive ?? 0) + Number(counts.tasks ?? 0)} detail="indexed docs & synced tasks" tone="green" />
      </div>

      {/* Animated Suite Navigation Tabs */}
      <div className="world-lens-switcher google-tabs" role="tablist" aria-label="Google Suite sections">
        {([
          ["overview", "Overview & Alerts"],
          ["calendar_maps", "Calendar & Maps"],
          ["gmail", "Gmail Triage"],
          ["drive_tasks", "Drive & Tasks"],
          ["automations", "Automations & API Keys"],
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
                  <p className="eyebrow">CROSS-TOOL PROACTIVE ALERTS</p>
                  <h2>Live Departure, Traffic & Inbox Intelligence</h2>
                </div>
                <div className="google-header-actions">
                  <button type="button" className="secondary-button" onClick={() => void extractGmailTasks()}>
                    Extract Gmail → OMNIS Tasks
                  </button>
                  <button type="button" className="secondary-button" onClick={() => void indexDrive()}>
                    Index Drive → OMNIS Memory
                  </button>
                </div>
              </div>
              {alerts.length === 0 ? (
                <p className="muted">No urgent traffic delays, departure alerts, or action-required emails right now. Click “Load workspace sample” or sync your account to test live cross-tool intelligence.</p>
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
              <section className="panel" aria-label="Google Maps Route Calculator">
                <div className="panel-heading">
                  <div>
                    <p className="eyebrow">GOOGLE MAPS INTELLIGENCE</p>
                    <h2>Live Route, Traffic ETA & Places</h2>
                  </div>
                </div>
                <form className="setup-form-row" onSubmit={(e) => void calculateRoute(e)}>
                  <input aria-label="Route origin" value={originInput} onChange={(e) => setOriginInput(e.target.value)} placeholder="Origin (e.g. Home)" />
                  <input aria-label="Route destination" value={destInput} onChange={(e) => setDestInput(e.target.value)} placeholder="Destination" />
                  <select aria-label="Travel mode" value={travelMode} onChange={(e) => setTravelMode(e.target.value)}>
                    <option value="driving">Driving (live traffic)</option>
                    <option value="transit">Transit</option>
                    <option value="walking">Walking</option>
                  </select>
                  <button type="submit" className="primary-button" disabled={busy}>Compute ETA</button>
                </form>

                <div className="google-items-stack">
                  {maps.map((r) => (
                    <article className="google-item-card" key={String(r.id)}>
                      <div>
                        <span className="tag">{String(r.status).toUpperCase()}</span>
                        <strong>{String(r.title)}</strong>
                        <p>{String(r.summary)}</p>
                      </div>
                      <small>{String(r.subtitle)}</small>
                    </article>
                  ))}
                </div>

                <form className="setup-form-row" onSubmit={(e) => void lookupPlaces(e)}>
                  <input aria-label="Search Google Maps places" value={placesQuery} onChange={(e) => setPlacesQuery(e.target.value)} placeholder="Search nearby places (e.g. coffee, coworking)" />
                  <button type="submit" className="secondary-button" disabled={busy}>Search Places</button>
                </form>
                {placesResult.length > 0 && (
                  <div className="google-items-stack">
                    {placesResult.map((pl, idx) => (
                      <article className="google-item-card" key={`${String(pl.name)}-${idx}`}>
                        <strong>{String(pl.name)} · ★ {String(pl.rating)}</strong>
                        <small>{String(pl.address)}</small>
                      </article>
                    ))}
                  </div>
                )}
              </section>

              <section className="panel" aria-label="Google Calendar Schedule">
                <div className="panel-heading">
                  <div>
                    <p className="eyebrow">GOOGLE CALENDAR</p>
                    <h2>Upcoming Events & Approval-Gated Scheduling</h2>
                  </div>
                </div>
                <form className="setup-form-row" onSubmit={(e) => void proposeCalendarEvent(e)}>
                  <input aria-label="New event title" value={eventTitle} onChange={(e) => setEventTitle(e.target.value)} placeholder="Event title" />
                  <input aria-label="New event time" type="time" value={eventTime} onChange={(e) => setEventTime(e.target.value)} />
                  <input aria-label="New event location" value={eventLocation} onChange={(e) => setEventLocation(e.target.value)} placeholder="Venue / address (auto-computes Maps ETA)" />
                  <button type="submit" className="primary-button" disabled={!eventTitle.trim()}>Propose event</button>
                </form>
                <div className="google-items-stack">
                  {calendar.length === 0 ? <p className="muted">No upcoming events cached yet.</p> : calendar.map((ev) => (
                    <article className="google-item-card" key={String(ev.id)}>
                      <strong>{String(ev.title)}</strong>
                      <small>{String(ev.subtitle)} · {String(ev.scheduled_at ?? "")}</small>
                      <p>{String(ev.summary)}</p>
                    </article>
                  ))}
                </div>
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
                    <p className="eyebrow">GMAIL INTELLIGENCE</p>
                    <h2>Priority & Unread Inbox Triage</h2>
                  </div>
                  <button type="button" className="secondary-button" onClick={() => void extractGmailTasks()}>
                    Send action items to Tasks
                  </button>
                </div>
                <div className="google-items-stack">
                  {gmail.length === 0 ? <p className="muted">No Gmail threads cached yet.</p> : gmail.map((m) => (
                    <article className="google-item-card" key={String(m.id)}>
                      <span className={`tag ${m.status === "action_required" ? "amber" : ""}`}>{String(m.status)}</span>
                      <strong>{String(m.title)}</strong>
                      <small>{String(m.subtitle)}</small>
                      <p>{String(m.summary)}</p>
                    </article>
                  ))}
                </div>
              </section>

              <section className="panel" aria-label="Approval-Gated Gmail Compose">
                <div className="panel-heading">
                  <div>
                    <p className="eyebrow">APPROVAL-GATED DISPATCH</p>
                    <h2>Draft Gmail Message</h2>
                  </div>
                </div>
                <form className="google-stack-form" onSubmit={(e) => void proposeEmail(e)}>
                  <input aria-label="Recipient email" value={mailTo} onChange={(e) => setMailTo(e.target.value)} placeholder="Recipient (e.g. maya@sequoia.example)" />
                  <input aria-label="Email subject" value={mailSubject} onChange={(e) => setMailSubject(e.target.value)} placeholder="Subject" />
                  <textarea aria-label="Email body" rows={4} value={mailBody} onChange={(e) => setMailBody(e.target.value)} placeholder="Write message (queued for human approval before sending)..." />
                  <button type="submit" className="primary-button" disabled={!mailTo.trim() || !mailSubject.trim()}>
                    Queue email for approval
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
                    <p className="eyebrow">GOOGLE DRIVE · DOCS & SHEETS</p>
                    <h2>Indexed Workspace Documents</h2>
                  </div>
                  <button type="button" className="primary-button" onClick={() => void indexDrive()}>
                    Sync to OMNIS Memory
                  </button>
                </div>
                <div className="google-items-stack">
                  {drive.length === 0 ? <p className="muted">No Drive files indexed yet.</p> : drive.map((d) => (
                    <article className="google-item-card" key={String(d.id)}>
                      <strong>{String(d.title)}</strong>
                      <small>{String(d.subtitle)}</small>
                      <p>{String(d.summary)}</p>
                    </article>
                  ))}
                </div>
              </section>

              <section className="panel" aria-label="Google Tasks">
                <div className="panel-heading">
                  <div>
                    <p className="eyebrow">GOOGLE TASKS</p>
                    <h2>Synced Personal & Action Tasks</h2>
                  </div>
                  <Link className="secondary-button" to="/tasks">Open OMNIS Task Queue →</Link>
                </div>
                <div className="google-items-stack">
                  {gtasks.length === 0 ? <p className="muted">No Google Tasks synced yet.</p> : gtasks.map((t) => (
                    <article className="google-item-card" key={String(t.id)}>
                      <span className="tag">{String(t.status)}</span>
                      <strong>{String(t.title)}</strong>
                      <small>{String(t.subtitle)}</small>
                      <p>{String(t.summary)}</p>
                    </article>
                  ))}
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
                  <p className="eyebrow">AUTOMATED SCHEDULES & TRIGGERS</p>
                  <h2>Background Sync, Commute Briefs & Inbox Pipelines</h2>
                </div>
              </div>
              <form className="setup-form-row" onSubmit={(e) => void createCustomRule(e)}>
                <input aria-label="Automation name" value={ruleName} onChange={(e) => setRuleName(e.target.value)} placeholder="Rule name (e.g. Morning Commute & Inbox Sweep)" />
                <select aria-label="Automation schedule" value={ruleSchedule} onChange={(e) => setRuleSchedule(e.target.value)}>
                  <option value="every_10m">Every 10 minutes</option>
                  <option value="every_15m">Every 15 minutes</option>
                  <option value="every_30m">Every 30 minutes</option>
                  <option value="08:00">Daily at 08:00</option>
                </select>
                <select aria-label="Automation action" value={ruleAction} onChange={(e) => setRuleAction(e.target.value)}>
                  <option value="sync_all">Sync All Google Services + Maps ETAs</option>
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
                        <button type="button" className="secondary-button" onClick={() => void runRuleNow(rid)}>
                          Run now
                        </button>
                        <button type="button" onClick={() => void toggleRule(rule)}>
                          {rule.enabled ? "Disable" : "Enable"}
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
                  <p className="eyebrow">100% LOCAL CREDENTIALS</p>
                  <h2>Google OAuth 2.0, Maps API Key & Commute Anchors</h2>
                </div>
              </div>
              <form className="google-stack-form" onSubmit={(e) => void saveCredentials(e)}>
                <div className="setup-form-row">
                  <input aria-label="Home address" value={homeAddr} onChange={(e) => setHomeAddr(e.target.value)} placeholder="Home address (for morning commute ETA)" />
                  <input aria-label="Work address" value={workAddr} onChange={(e) => setWorkAddr(e.target.value)} placeholder="Work / Office address" />
                  <input aria-label="Sync interval minutes" type="number" min={1} max={240} value={syncMins} onChange={(e) => setSyncMins(e.target.value)} placeholder="15" />
                </div>
                <div className="setup-form-row">
                  <input aria-label="Google OAuth Client ID" value={oauthClientId} onChange={(e) => setOauthClientId(e.target.value)} placeholder="Google OAuth 2.0 Client ID (optional)" />
                  <input aria-label="Google OAuth Access Token" type="password" value={oauthToken} onChange={(e) => setOauthToken(e.target.value)} placeholder={status.masked_oauth_token ? `Saved (${String(status.masked_oauth_token)})` : "OAuth Access Token (ya29....)"} />
                  <input aria-label="Google Maps API Key" type="password" value={mapsKey} onChange={(e) => setMapsKey(e.target.value)} placeholder={status.masked_maps_api_key ? `Saved (${String(status.masked_maps_api_key)})` : "Google Maps Platform API Key (AIza...)"} />
                  <button type="submit" className="primary-button" disabled={busy}>Save Google config</button>
                </div>
              </form>
              {Boolean(status.oauth_authorize_url) && (
                <p className="muted">
                  OAuth consent URL ready:{" "}
                  <a href={String(status.oauth_authorize_url)} target="_blank" rel="noopener noreferrer">
                    Authorize Google Workspace scopes in browser ↗
                  </a>
                </p>
              )}
            </section>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
