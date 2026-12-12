import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { api } from "../api/client";
import { glassCardVariants, spatialEase } from "../motion";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";
import { OmnisCore } from "../components/OmnisCore";
import { timeOfDayGreeting } from "../components/WorkspaceShell";

type IntelLens =
  | "overview"
  | "email"
  | "calendar"
  | "documents"
  | "tasks"
  | "health"
  | "security";

type ReplyTone = "professional" | "friendly" | "executive" | "technical" | "custom";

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
    description: "Analyze intent, deadlines, sentiment, commitments & draft context-aware replies.",
    read_scopes: ["gmail.readonly"],
    write_scopes: ["gmail.modify"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "calendar",
    label: "Google Calendar",
    description: "Detect meeting conflicts, prepare living briefs & link events to Project Brain.",
    read_scopes: ["calendar.readonly"],
    write_scopes: ["calendar"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "drive",
    label: "Google Drive",
    description: "Transform Drive files into searchable knowledge linked to active OMNIS projects.",
    read_scopes: ["drive.readonly"],
    write_scopes: ["drive"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "docs",
    label: "Google Docs",
    description: "Extract specifications, decisions, entities & action items from workspace docs.",
    read_scopes: ["documents.readonly"],
    write_scopes: ["documents"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "sheets",
    label: "Google Sheets",
    description: "Surface spreadsheet tabs, dimensions & KPI signals inside Project Brain.",
    read_scopes: ["spreadsheets.readonly"],
    write_scopes: ["spreadsheets"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "forms",
    label: "Google Forms",
    description: "Monitor active forms, question schemas & real-time survey/intake responses.",
    read_scopes: ["forms.body.readonly", "forms.responses.readonly"],
    write_scopes: [],
    supports_write: false,
    default_mode: "read",
  },
  {
    id: "tasks",
    label: "Google Tasks",
    description: "Merge personal Google Tasks into the unified OMNIS Task Intelligence stream.",
    read_scopes: ["tasks.readonly"],
    write_scopes: ["tasks"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "contacts",
    label: "Google Contacts",
    description: "Resolve attendees & stakeholders across emails, meetings, and documents.",
    read_scopes: ["contacts.readonly"],
    write_scopes: [],
    supports_write: false,
    default_mode: "read",
  },
  {
    id: "meet",
    label: "Google Meet",
    description: "Surface Meet rooms, attendee lists & 1-click Pre-Meeting Living Briefs.",
    read_scopes: ["calendar.readonly"],
    write_scopes: [],
    supports_write: false,
    default_mode: "read",
    note: "Meet links & prep work on all accounts via Calendar; live transcripts require Workspace Enterprise.",
  },
];

const INTEL_LENSES: { id: IntelLens; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "email", label: "Email Intelligence" },
  { id: "calendar", label: "Calendar Intelligence" },
  { id: "documents", label: "Document Intelligence" },
  { id: "tasks", label: "Task Intelligence" },
  { id: "health", label: "Workspace Health" },
  { id: "security", label: "Permissions & Security" },
];

const REPLY_TONES: { id: ReplyTone; label: string }[] = [
  { id: "professional", label: "Professional" },
  { id: "friendly", label: "Friendly" },
  { id: "executive", label: "Executive" },
  { id: "technical", label: "Technical" },
  { id: "custom", label: "Custom" },
];

// Stale-while-revalidate module cache so revisiting /google renders frame-0 instantaneously (< 1ms)
let cachedWorkspaceDash: Record<string, unknown> | null = null;

function shortScope(url: string): string {
  return url.replace("https://www.googleapis.com/auth/", "");
}

function cleanUiError(err: unknown, fallback: string): string {
  const raw = err instanceof Error ? err.message : fallback;
  return raw.replace(/^Error invoking remote method '[^']+':\s*(?:Error:\s*)?/i, "").trim() || fallback;
}

function formatName(raw: string): string {
  const clean = raw.trim();
  if (!clean) return "";
  if (clean === clean.toUpperCase() && /[A-Z]/.test(clean)) {
    return clean.toLowerCase().replace(/\b\w/g, (ch) => ch.toUpperCase());
  }
  return clean;
}

export function GoogleWorkspacePage() {
  const navigate = useNavigate();
  const projects = useAppStore((s) => s.projects);
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const ownerName = useCoreStore((s) => s.telemetry.ownerName);

  const [lens, setLens] = useState<IntelLens>("overview");
  const [dash, setDash] = useState<Record<string, unknown> | null>(() => cachedWorkspaceDash);
  const [loading, setLoading] = useState(!cachedWorkspaceDash);
  const [syncing, setSyncing] = useState(false);
  const [syncStageIndex, setSyncStageIndex] = useState(0);
  const [awaitingOAuth, setAwaitingOAuth] = useState(false);
  const [notice, setNotice] = useState("");
  const [errorText, setErrorText] = useState("");

  // Permission checklist & sync boundaries
  const [selectedServices, setSelectedServices] = useState<string[]>(DEFAULT_CATALOG.map((s) => s.id));
  const [accessModes, setAccessModes] = useState<Record<string, "read" | "write">>({});
  const [syncWindowDays, setSyncWindowDays] = useState(30);
  const [ignorePromotions, setIgnorePromotions] = useState(true);
  const [briefingEnabled, setBriefingEnabled] = useState(true);

  // Collapsed Advanced custom credentials
  const [clientSecretJson, setClientSecretJson] = useState("");
  const [customClientId, setCustomClientId] = useState("");
  const [customClientSecret, setCustomClientSecret] = useState("");

  // Filters & interactive intelligence drawers
  const [mailFilter, setMailFilter] = useState("");
  const [docFilter, setDocFilter] = useState<"all" | "Google Doc" | "Google Sheet" | "Google Form">("all");
  const [taskSourceFilter, setTaskSourceFilter] = useState<"all" | "google_tasks" | "gmail_action" | "meeting_prep" | "omnis_task">("all");

  // 'Reply with OMNIS' Smart Reply Studio state
  const [replyTargetId, setReplyTargetId] = useState<string | null>(null);
  const [replyTone, setReplyTone] = useState<ReplyTone>("professional");
  const [replyCustomHint, setReplyCustomHint] = useState("");
  const [replyLoading, setReplyLoading] = useState(false);
  const [replyData, setReplyData] = useState<Record<string, unknown> | null>(null);
  const [editSubject, setEditSubject] = useState("");
  const [editBody, setEditBody] = useState("");

  // Pre-Meeting Living Brief & Approval-Gated Proposal forms
  const [meetingBrief, setMeetingBrief] = useState<Record<string, unknown> | null>(null);
  const [briefLoadingId, setBriefLoadingId] = useState("");
  const [propEventTitle, setPropEventTitle] = useState("");
  const [propEventStart, setPropEventStart] = useState("");
  const [propDocTitle, setPropDocTitle] = useState("");
  const [propDocContent, setPropDocContent] = useState("");
  const [propTaskTitle, setPropTaskTitle] = useState("");

  const activeProject = projects.find((p) => p.id === activeProjectId) ?? projects[0] ?? null;

  const loadDashboard = useCallback(async (silent = false) => {
    if (!silent && !cachedWorkspaceDash) setLoading(true);
    try {
      const data = await api.googleDashboard();
      cachedWorkspaceDash = data;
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
      setErrorText(cleanUiError(err, "Could not load Google Workspace intelligence."));
      return null;
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDashboard(Boolean(cachedWorkspaceDash));
  }, [loadDashboard]);

  // Poll cleanly while waiting for system browser OAuth loopback completion
  useEffect(() => {
    if (!awaitingOAuth) return;
    const poll = window.setInterval(() => {
      void (async () => {
        const data = await loadDashboard(true);
        const st = (data?.status ?? {}) as Record<string, unknown>;
        if (st.signed_in) {
          setAwaitingOAuth(false);
          setSyncing(true);
          setCoreState("MEMORY_RETRIEVAL", "Google Workspace connected — weaving intelligence graph…");
          window.setTimeout(() => {
            setSyncing(false);
            setCoreState("SUCCESS", `Connected Google Workspace (${String(st.account_email ?? "")}).`);
            setNotice(`Connected ${String(st.account_email ?? "Google Workspace")} — tokens & local cache encrypted at rest.`);
          }, 1400);
        }
      })();
    }, 1500);
    return () => window.clearInterval(poll);
  }, [awaitingOAuth, loadDashboard, setCoreState]);

  useEffect(() => {
    if (!syncing) return;
    setSyncStageIndex(0);
    const t = window.setInterval(() => {
      setSyncStageIndex((i) => Math.min(selectedServices.length, i + 1));
    }, 180);
    return () => window.clearInterval(t);
  }, [syncing, selectedServices.length]);

  const status = (dash?.status ?? {}) as Record<string, unknown>;
  const signedIn = Boolean(status.signed_in);
  const online = status.online !== false;
  const oneClickReady = Boolean(status.one_click_ready);
  const syncPaused = Boolean(status.sync_paused);
  const accountEmail = String(status.account_email ?? "");
  const encryptionLabel = String(status.encryption_backend ?? "Windows DPAPI");
  const lastSynced = status.last_synced_at ? String(status.last_synced_at).replace("T", " ").slice(0, 16) : "Not synced yet";
  const grantedScopes = Array.isArray(status.granted_scopes) ? status.granted_scopes.map(String) : [];
  const analysisMs = Number(dash?.analysis_ms ?? 0);

  const catalog = Array.isArray(dash?.service_catalog) && dash.service_catalog.length > 0
    ? (dash.service_catalog as ServiceCatalogItem[])
    : DEFAULT_CATALOG;

  const rawGmail = (Array.isArray(dash?.gmail) ? dash.gmail : []) as Record<string, unknown>[];
  const rawDrive = (Array.isArray(dash?.drive) ? dash.drive : []) as Record<string, unknown>[];
  const rawSheets = (Array.isArray(dash?.sheets) ? dash.sheets : []) as Record<string, unknown>[];
  const rawForms = (Array.isArray(dash?.forms) ? dash.forms : []) as Record<string, unknown>[];
  const rawCalendar = (Array.isArray(dash?.calendar) ? dash.calendar : []) as Record<string, unknown>[];
  const rawTasks = (Array.isArray(dash?.tasks) ? dash.tasks : []) as Record<string, unknown>[];

  const emailIntel = useMemo<Record<string, unknown>[]>(() => {
    if (Array.isArray(dash?.email_intelligence) && dash.email_intelligence.length > 0) {
      return dash.email_intelligence as Record<string, unknown>[];
    }
    return rawGmail.map((m) => {
      const meta = (m.metadata ?? {}) as Record<string, unknown>;
      const sender = String(meta.sender ?? m.subtitle ?? "").replace(/^From:\s*/i, "");
      const unread = Boolean(meta.unread || m.status === "unread" || m.status === "action_required");
      return {
        id: String(m.id ?? ""),
        thread_id: String(meta.thread_id ?? ""),
        subject: String(m.title ?? "(No subject)"),
        sender_name: sender || "Unknown Sender",
        sender_email: sender,
        unread,
        status: String(m.status ?? "read"),
        intent: m.status === "action_required" ? "Approval Required" : unread ? "Review Needed" : "Update / FYI",
        priority: String(m.priority ?? (unread ? "high" : "normal")),
        deadline: null,
        sentiment: m.priority === "critical" ? "urgent" : "neutral",
        referenced_project: null,
        required_action: "Review thread or draft a reply with OMNIS.",
        summary: String(m.summary ?? m.title ?? ""),
        action_items: m.status === "action_required" ? ["Review and respond to this thread."] : [],
        related_documents: [],
        related_memories: [],
        related_meetings: [],
        confidence: 0.82,
      };
    });
  }, [dash, rawGmail]);

  const docIntel = useMemo<Record<string, unknown>[]>(() => {
    if (Array.isArray(dash?.document_intelligence) && dash.document_intelligence.length > 0) {
      return dash.document_intelligence as Record<string, unknown>[];
    }
    const seen = new Set<string>();
    const combined: Array<[string, Record<string, unknown>]> = [];
    for (const f of rawForms) { seen.add(String(f.id)); combined.push(["forms", f]); }
    for (const s of rawSheets) { seen.add(String(s.id)); combined.push(["sheets", s]); }
    for (const d of rawDrive) { if (!seen.has(String(d.id))) combined.push(["drive", d]); }
    return combined.map(([svc, item]) => {
      const meta = (item.metadata ?? {}) as Record<string, unknown>;
      const mime = String(meta.mime_type ?? "");
      const kind = svc === "forms" || mime.includes("form")
        ? "Google Form"
        : svc === "sheets" || mime.includes("spreadsheet")
          ? "Google Sheet"
          : mime.includes("document")
            ? "Google Doc"
            : "Drive File";
      return {
        id: String(item.id ?? ""),
        service: svc,
        kind,
        title: String(item.title ?? "Untitled"),
        summary: String(item.subtitle ?? item.summary ?? ""),
        referenced_project: null,
        entities: [],
        sheet_tabs: Array.isArray(meta.tabs) ? meta.tabs : [],
        form_metrics: kind === "Google Form" ? { question_count: Number(meta.question_count ?? 0), response_count: Number(meta.response_count ?? 0) } : null,
      };
    });
  }, [dash, rawForms, rawSheets, rawDrive]);

  const calIntel = useMemo<Record<string, unknown>[]>(() => {
    if (Array.isArray(dash?.calendar_intelligence) && dash.calendar_intelligence.length > 0) {
      return dash.calendar_intelligence as Record<string, unknown>[];
    }
    return rawCalendar.map((ev) => {
      const meta = (ev.metadata ?? {}) as Record<string, unknown>;
      return {
        id: String(ev.id ?? ""),
        title: String(ev.title ?? "(No title)"),
        scheduled_at: ev.scheduled_at,
        location: String(ev.location ?? ""),
        meet_link: String(meta.hangout_link ?? ""),
        importance: ev.priority === "high" ? "high" : "normal",
        has_conflict: false,
        preparation_requirements: [`Review agenda for '${String(ev.title ?? "meeting")}'.`],
        related_emails: [],
        related_documents: [],
      };
    });
  }, [dash, rawCalendar]);

  const unifiedTasks = useMemo<Record<string, unknown>[]>(() => {
    if (Array.isArray(dash?.unified_tasks) && dash.unified_tasks.length > 0) {
      return dash.unified_tasks as Record<string, unknown>[];
    }
    return rawTasks.map((t) => ({
      id: `gtask-${String(t.id)}`,
      raw_id: String(t.id),
      source: "google_tasks",
      source_label: "Google Tasks",
      title: String(t.title ?? "Untitled Task"),
      detail: String(t.subtitle ?? ""),
      status: String(t.status ?? "open"),
      due: t.scheduled_at,
    }));
  }, [dash, rawTasks]);

  const memoryCandidates = (Array.isArray(dash?.memory_candidates) ? dash.memory_candidates : []) as Record<string, unknown>[];
  const health = (dash?.workspace_health ?? {}) as Record<string, unknown>;
  const execLines = (Array.isArray(dash?.executive_briefing_lines) ? dash.executive_briefing_lines : []) as { tone: string; text: string }[];
  const pendingActions = (Array.isArray(dash?.pending_actions) ? dash.pending_actions : []) as Record<string, unknown>[];
  const awaitingActions = pendingActions.filter((a) => a.state === "AWAITING_APPROVAL");
  const accounts = (Array.isArray(dash?.accounts) ? dash.accounts : []) as Record<string, unknown>[];
  const auditLog = (Array.isArray(dash?.audit) ? dash.audit : []) as Record<string, unknown>[];

  // Reflect pending approvals visually on the Living Core (warm gold glow)
  useEffect(() => {
    if (signedIn && awaitingActions.length > 0) {
      setCoreState("AWAITING_APPROVAL", `${awaitingActions.length} Google Workspace action(s) awaiting your approval.`);
    }
  }, [signedIn, awaitingActions.length, setCoreState]);

  const filteredEmails = useMemo(() => {
    const q = mailFilter.trim().toLowerCase();
    if (!q) return emailIntel;
    return emailIntel.filter((e) =>
      `${e.subject ?? ""} ${e.sender_name ?? ""} ${e.intent ?? ""} ${e.summary ?? ""}`.toLowerCase().includes(q),
    );
  }, [emailIntel, mailFilter]);

  const filteredDocs = useMemo(() => {
    if (docFilter === "all") return docIntel;
    return docIntel.filter((d) => String(d.kind) === docFilter);
  }, [docIntel, docFilter]);

  const filteredTasks = useMemo(() => {
    if (taskSourceFilter === "all") return unifiedTasks;
    return unifiedTasks.filter((t) => String(t.source) === taskSourceFilter);
  }, [unifiedTasks, taskSourceFilter]);

  const toggleService = (id: string) => {
    setSelectedServices((prev) => (prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]));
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
      setNotice("Opened Google sign-in in your system browser. Approve the requested scopes to sync.");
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
      setNotice("Custom Desktop OAuth credentials encrypted and saved.");
    } catch (err) {
      setErrorText(cleanUiError(err, "Failed to save OAuth credentials."));
    }
  };

  const handleSyncNow = async () => {
    setErrorText("");
    setNotice("");
    setSyncing(true);
    setCoreState("MEMORY_RETRIEVAL", "Parallel Google Workspace sync active…");
    try {
      const res = await api.syncGoogleSuite();
      const syncedList = Array.isArray(res.synced_live_services) ? res.synced_live_services.map(String) : [];
      const ms = Number(res.sync_ms ?? 0);
      await loadDashboard(true);
      setCoreState("SUCCESS", `Synchronized ${syncedList.length} Workspace service(s)${ms ? ` in ${Math.round(ms)}ms` : ""}.`);
      setNotice(`Synced ${syncedList.join(", ") || "ready"}${ms ? ` in ${Math.round(ms)}ms` : ""}.`);
    } catch (err) {
      const msg = cleanUiError(err, "Google sync failed.");
      setErrorText(msg);
      setCoreState("ERROR", msg);
    } finally {
      window.setTimeout(() => setSyncing(false), 400);
    }
  };

  const handleOpenSmartReply = async (emailId: string, tone: ReplyTone = replyTone, customHint = replyCustomHint) => {
    setReplyTargetId(emailId);
    setReplyTone(tone);
    setReplyLoading(true);
    setErrorText("");
    setCoreState("AI_THINKING", "Analyzing thread, Project Brain, Second Brain & docs for reply…");
    try {
      const res = await api.googleSmartReply({
        email_id: emailId,
        tone,
        custom_instruction: customHint,
        use_llm: true,
      });
      setReplyData(res);
      setEditSubject(String(res.draft_subject ?? ""));
      setEditBody(String(res.draft_body ?? ""));
      setCoreState("AWAITING_APPROVAL", "Reply draft ready — review and explicitly approve before sending.");
    } catch (err) {
      const msg = cleanUiError(err, "Could not generate OMNIS reply draft.");
      setErrorText(msg);
      setCoreState("ERROR", msg);
    } finally {
      setReplyLoading(false);
    }
  };

  const handleCommitSmartReply = async (mode: "draft" | "queue_send") => {
    if (!replyData) return;
    const to = String(replyData.to ?? "").trim();
    const threadId = String(replyData.thread_id ?? "") || undefined;
    if (!to || !editBody.trim()) {
      setErrorText("Recipient and draft text are required.");
      return;
    }
    setErrorText("");
    try {
      if (mode === "draft") {
        await api.createGmailDraft({ to, subject: editSubject, body: editBody, thread_id: threadId });
        setNotice(`Saved draft in Gmail for ${to} (never sent automatically).`);
        setCoreState("SUCCESS", "Saved safe Gmail draft.");
      } else {
        await api.proposeGmailReply({ to, subject: editSubject, body: editBody, thread_id: threadId });
        setNotice("Queued in Mandatory Approval Gate — click 'Approve & Execute' to send.");
        setCoreState("AWAITING_APPROVAL", "Email send queued — explicit approval required.");
      }
      setReplyTargetId(null);
      setReplyData(null);
      await loadDashboard(true);
    } catch (err) {
      setErrorText(cleanUiError(err, "Failed to save or queue email."));
    }
  };

  const handleProposeAction = async (
    service: string,
    actionType: string,
    title: string,
    payload: Record<string, unknown>,
  ) => {
    setErrorText("");
    try {
      await api.proposeGoogleAction({ service, action_type: actionType, title, payload });
      setCoreState("AWAITING_APPROVAL", `Queued approval: ${title}`);
      setNotice(`Queued in Approval Gate: "${title}". Approve explicitly to execute.`);
      await loadDashboard(true);
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not queue approval action."));
    }
  };

  const handleApproveMemory = async (cand: Record<string, unknown>) => {
    setCoreState("MEMORY_RETRIEVAL", "Committing approved Workspace insight to Second Brain…");
    try {
      await api.approveGoogleMemoryCandidate({
        candidate_id: String(cand.id),
        content: String(cand.content),
        source_service: String(cand.source_service ?? "google"),
        source_id: String(cand.source_id ?? ""),
        project_id: cand.project_id ? String(cand.project_id) : activeProject?.id ?? null,
      });
      await loadDashboard(true);
      setCoreState("SUCCESS", "Approved insight saved into Second Brain Memory.");
      setNotice(`Approved into Second Brain Memory: "${String(cand.title)}".`);
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not save memory candidate."));
    }
  };

  const handleDismissMemory = async (candidateId: string) => {
    await api.dismissGoogleMemoryCandidate(candidateId);
    await loadDashboard(true);
  };

  const handleAttach = async (
    service: string,
    itemId: string,
    target: "project_brain" | "memory" | "workflow",
  ) => {
    setCoreState("MEMORY_RETRIEVAL", `Sanitizing & linking Google ${service} context…`);
    try {
      const res = await api.attachGoogleItem({
        service,
        item_id: itemId,
        target,
        project_id: activeProject?.id,
      });
      if (target === "workflow") {
        navigate("/workflows", { state: { googleContext: res.prompt_context } });
        return;
      }
      setCoreState("SUCCESS", `Linked sanitized context to ${target === "project_brain" ? "Project Brain" : "Second Brain"}.`);
      setNotice(
        target === "project_brain"
          ? `Linked into Project Brain${activeProject ? ` (${activeProject.name})` : ""}.`
          : "Saved into Second Brain Memory.",
      );
      await loadDashboard(true);
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not attach Google item."));
    }
  };

  const handlePrepareBrief = async (eventId: string) => {
    setBriefLoadingId(eventId);
    setCoreState("WORKFLOW_EXECUTION", "Synthesizing Pre-Meeting Living Brief…", 68);
    try {
      const brief = await api.googleMeetingBrief(eventId);
      setMeetingBrief(brief);
      setCoreState("SUCCESS", "Pre-Meeting Living Brief ready.");
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not prepare meeting brief."));
    } finally {
      setBriefLoadingId("");
    }
  };

  const handleSavePermissions = async () => {
    try {
      await api.configureGoogleSuite({
        enabled_services: selectedServices,
        service_access_modes: accessModes,
        sync_window_days: syncWindowDays,
        ignore_promotions: ignorePromotions,
        briefing_enabled: briefingEnabled,
      });
      await loadDashboard(true);
      setCoreState("SUCCESS", "Updated Workspace scope & sync boundaries.");
      setNotice("Permissions & sync boundaries saved. Reconnect if you enabled new Google scopes.");
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not save permissions."));
    }
  };

  const handleDisconnect = async (revoke: boolean) => {
    try {
      await api.logoutGoogleSuite({ revoke, remove_account: revoke });
      cachedWorkspaceDash = null;
      setMeetingBrief(null);
      setReplyTargetId(null);
      await loadDashboard(true);
      setCoreState("IDLE", "Google Workspace disconnected.");
      setNotice(
        revoke
          ? "Revoked remote Google OAuth access and wiped local encrypted tokens & cache."
          : "Disconnected Google Workspace session.",
      );
    } catch (err) {
      setErrorText(cleanUiError(err, "Failed to disconnect Google Workspace."));
    }
  };

  const ownerDisplay = formatName(ownerName ?? "");
  const healthScore = Number(health.overall_score ?? 0);

  return (
    <div className="omnis-page-container" data-testid="google-workspace-page">
      {/* Compact Spatial Header */}
      <div className="omnis-page-header">
        <div>
          <div className="eyebrow">LIVING GOOGLE WORKSPACE INTELLIGENCE LAYER</div>
          <h1 className="omnis-page-title">Google Workspace</h1>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          {signedIn && accounts.length > 1 && (
            <select
              className="glass-select"
              aria-label="Switch Google account"
              value={accountEmail}
              onChange={(e) => void api.switchGoogleAccount(e.target.value).then(() => loadDashboard(true))}
            >
              {accounts.map((a) => (
                <option key={String(a.account_email)} value={String(a.account_email)}>
                  {String(a.account_email)}
                </option>
              ))}
            </select>
          )}
          {signedIn ? (
            <>
              <span className="pill-badge emerald" title={`DPAPI Encrypted · Analyzed in ${analysisMs}ms`}>
                <span className="live-dot emerald" />
                {accountEmail || "Connected"}
              </span>
              <span className="pill-badge gold" title="Real-time Workspace Health Score">
                Health {healthScore}%
              </span>
              <button type="button" className="btn-gold" disabled={syncing} onClick={() => void handleSyncNow()}>
                {syncing ? "Syncing…" : "↻ Sync"}
              </button>
              <button type="button" className="btn-glass" onClick={() => void handleConnectGoogle(true)}>
                + Account
              </button>
            </>
          ) : (
            <span className={`pill-badge ${!online ? "amber" : oneClickReady ? "gold" : "amber"}`}>
              <span className={`live-dot ${!online ? "amber" : oneClickReady ? "gold" : "amber"}`} />
              {!online ? "Device Offline" : oneClickReady ? "One-Click OAuth Ready" : "OAuth Setup Needed"}
            </span>
          )}
        </div>
      </div>

      {notice && (
        <div className="glass-panel glass-panel-gold" style={{ padding: "10px 16px", marginBottom: 14, fontSize: 12.5 }}>
          <span style={{ color: "var(--gold-bright)", marginRight: 8 }}>✦</span>
          {notice}
        </div>
      )}
      {errorText && (
        <div className="glass-panel" style={{ padding: "10px 16px", marginBottom: 14, fontSize: 12.5, borderColor: "rgba(239,68,68,0.45)", color: "#fca5a5" }}>
          {errorText}
        </div>
      )}

      {/* Living Core Synchronization Wave Banner */}
      <AnimatePresence>
        {(syncing || awaitingOAuth) && (
          <motion.div
            className="glass-panel glass-panel-gold omnis-gws-sync-banner"
            data-testid="google-sync-banner"
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.28, ease: spatialEase }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
              <OmnisCore size="dock" stateOverride="MEMORY_RETRIEVAL" decorative />
              <div>
                <div className="eyebrow" style={{ color: "var(--cyan)" }}>
                  {awaitingOAuth ? "AWAITING GOOGLE LOOPBACK AUTHORIZATION" : "LIVING WORKSPACE SYNCHRONIZATION"}
                </div>
                <p style={{ margin: "4px 0 0", fontSize: 13, color: "var(--text-primary)" }}>
                  {awaitingOAuth
                    ? "Complete sign-in in your system browser. OMNIS encrypts tokens & cache via Windows DPAPI and illuminates Workspace Intelligence automatically."
                    : "Gold knowledge pulses active — cross-linking Gmail, Calendar, Drive, Docs, Sheets, Forms & Tasks with Project Brain."}
                </p>
              </div>
            </div>
            <div className="omnis-gws-sync-chips">
              {selectedServices.map((svc, idx) => (
                <span key={svc} className={`pill-badge ${!awaitingOAuth && idx <= syncStageIndex ? "cyan" : ""}`}>
                  {!awaitingOAuth && idx <= syncStageIndex ? "✓ " : "○ "}
                  {svc}
                </span>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* ====================================================================
          STATE A: NATIVE OMNIS ONBOARDING & TRUST SURFACE (BEFORE SIGN-IN)
         ==================================================================== */}
      {!loading && !signedIn ? (
        <motion.div
          className="omnis-gws-onboarding"
          data-testid="google-workspace-onboarding"
          variants={glassCardVariants}
          initial="initial"
          animate="animate"
        >
          <div className="glass-panel glass-panel-gold omnis-gws-hero">
            <div className="omnis-gws-hero-core">
              <OmnisCore size="dock" decorative />
              <div>
                <div className="eyebrow">NOT A GMAIL CLONE — A LIVING INTELLIGENCE LAYER</div>
                <h2 style={{ margin: "4px 0 6px", fontSize: 21, fontWeight: 520, color: "var(--text-primary)" }}>
                  Let OMNIS Understand Your Google Workspace
                </h2>
                <p className="muted" style={{ margin: 0, maxWidth: 700, lineHeight: 1.55 }}>
                  Connect Gmail, Calendar, Drive, Docs, Sheets, Forms, Tasks, Contacts, and Meet directly into
                  Project Brain, Second Brain Memory Candidates, 5-tone Reply with OMNIS, Unified Tasks, and
                  Executive Daily Briefings — with encrypted local storage and mandatory approval before every action.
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
                  ? "One-click OAuth 2.0 PKCE loopback via system browser · Tokens & cache DPAPI-encrypted"
                  : "Set OMNIS_GOOGLE_CLIENT_ID or open Advanced below to link your Google Cloud Desktop client"}
              </span>
            </div>
          </div>

          <div className="omnis-grid-2">
            <div className="glass-panel">
              <div className="eyebrow" style={{ color: "var(--cyan)" }}>WHAT OMNIS UNDERSTANDS</div>
              <ul className="omnis-trust-list">
                <li><strong>Only checked services below</strong> — disabled scopes are never requested or synced.</li>
                <li>Email intent, deadlines, sentiment, project links &amp; context-aware draft replies.</li>
                <li>Drive, Docs, Sheets &amp; Forms as Knowledge Sources + Pre-Meeting Living Briefs.</li>
              </ul>
            </div>
            <div className="glass-panel">
              <div className="eyebrow" style={{ color: "var(--gold-bright)" }}>STRICT OMNIS TRUST GUARANTEES</div>
              <ul className="omnis-trust-list">
                <li><strong>Zero automatic sending or external mutations</strong> — every action requires approval.</li>
                <li><strong>Zero silent memory saves</strong> — insights appear as approval-gated Memory Candidates.</li>
                <li><strong>Full local encryption</strong> ({encryptionLabel}) + Prompt-Injection Firewall.</li>
              </ul>
            </div>
          </div>

          <div className="glass-panel">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, marginBottom: 14, flexWrap: "wrap" }}>
              <div>
                <div className="eyebrow">GRANULAR PERMISSION CHECKLIST</div>
                <h3 style={{ margin: "2px 0 0", fontSize: 15 }}>Enable Individual Google Workspace Services</h3>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button type="button" className="btn-glass" onClick={() => setSelectedServices(catalog.map((c) => c.id))}>Select All</button>
                <button type="button" className="btn-glass" onClick={() => setSelectedServices(["gmail", "calendar", "drive", "docs", "forms"])}>Core Intelligence</button>
              </div>
            </div>
            <div className="omnis-gws-perm-grid" data-testid="google-permission-checklist">
              {catalog.map((svc) => {
                const checked = selectedServices.includes(svc.id);
                const mode = accessModes[svc.id] ?? "read";
                return (
                  <div key={svc.id} className={`omnis-gws-perm-card ${checked ? "active" : ""}`}>
                    <label className="omnis-gws-perm-head">
                      <input type="checkbox" checked={checked} onChange={() => toggleService(svc.id)} />
                      <strong>{svc.label}</strong>
                    </label>
                    <p className="muted" style={{ fontSize: 12, margin: "6px 0 10px", lineHeight: 1.45 }}>{svc.description}</p>
                    {svc.note && <p style={{ fontSize: 11, color: "var(--gold)", margin: "0 0 8px" }}>{svc.note}</p>}
                    <div className="omnis-gws-perm-foot">
                      <span className="pill-badge" style={{ fontSize: 10 }}>
                        {checked ? (mode === "write" && svc.supports_write ? "Read + Approval Actions" : "Read-Only") : "Disabled"}
                      </span>
                      {checked && svc.supports_write && (
                        <div className="omnis-seg-mini">
                          <button type="button" className={mode === "read" ? "active" : ""} onClick={() => toggleAccessMode(svc.id, "read")}>Read</button>
                          <button type="button" className={mode === "write" ? "active" : ""} onClick={() => toggleAccessMode(svc.id, "write")}>+ Actions</button>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="glass-panel omnis-gws-trust-strip" data-testid="google-trust-screen">
            <div className="eyebrow">OMNIS PRIVACY &amp; ENCRYPTION ARCHITECTURE</div>
            <div className="omnis-gws-trust-pills">
              <span>◆ Tokens, Identity &amp; Local Cache Encrypted ({encryptionLabel})</span>
              <span>◆ Revoke Access Anytime in 1 Click</span>
              <span>◆ Mandatory Approval Before Every Send/Edit</span>
              <span>◆ Prompt-Injection Firewall Active</span>
            </div>
          </div>

          <details className="glass-panel omnis-gws-advanced">
            <summary>Advanced · Self-Hosted Google Cloud Desktop Credentials (Optional)</summary>
            <form onSubmit={(e) => void handleSaveCustomOAuth(e)} style={{ marginTop: 14, display: "grid", gap: 10 }}>
              <textarea
                className="glass-input mono"
                rows={3}
                placeholder="Paste Google Cloud Desktop client_secret.json (optional)"
                value={clientSecretJson}
                onChange={(e) => setClientSecretJson(e.target.value)}
              />
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr auto", gap: 8 }}>
                <input className="glass-input mono" placeholder="Or Desktop Client ID" value={customClientId} onChange={(e) => setCustomClientId(e.target.value)} />
                <input className="glass-input mono" type="password" placeholder="Client Secret (optional)" value={customClientSecret} onChange={(e) => setCustomClientSecret(e.target.value)} />
                <button type="submit" className="btn-gold">Save Credentials</button>
              </div>
            </form>
          </details>
        </motion.div>
      ) : (
        /* ====================================================================
           STATE B: SPATIAL LIVING GOOGLE WORKSPACE INTELLIGENCE CENTER
           ==================================================================== */
        <div className="omnis-stack">
          {/* 7 Clean Spatial Intelligence Lenses */}
          <div className="omnis-tabs" role="tablist" aria-label="Google Workspace Intelligence lenses">
            {INTEL_LENSES.map((l) => (
              <button
                key={l.id}
                type="button"
                role="tab"
                aria-selected={lens === l.id}
                className={`omnis-tab ${lens === l.id ? "active" : ""}`}
                onClick={() => setLens(l.id)}
              >
                {l.label}
              </button>
            ))}
          </div>

          {/* ===================== LENS 1: OVERVIEW ===================== */}
          {lens === "overview" && (
            <div className="omnis-stack">
              {/* Spatial Living Workspace Constellation + Executive Daily Briefing */}
              <div className="omnis-grid-2">
                <div className="glass-panel glass-panel-gold omnis-gws-constellation-card">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div className="eyebrow">WORKSPACE INTELLIGENCE CONSTELLATION</div>
                    <span className="muted mono" style={{ fontSize: 10.5 }}>
                      {analysisMs}ms · {syncPaused ? "Paused" : `Synced ${lastSynced}`}
                    </span>
                  </div>
                  <div className="omnis-gws-constellation">
                    <svg viewBox="0 0 420 220" className="omnis-gws-constellation-svg" aria-hidden="true">
                      <defs>
                        <linearGradient id="gwsSynGold" x1="0%" y1="0%" x2="100%" y2="0%">
                          <stop offset="0%" stopColor="#38e8ff" stopOpacity="0.6" />
                          <stop offset="100%" stopColor="#ecd289" stopOpacity="0.65" />
                        </linearGradient>
                      </defs>
                      <line x1="210" y1="110" x2="72" y2="42" stroke="url(#gwsSynGold)" strokeWidth="1.2" strokeDasharray="3 4" />
                      <line x1="210" y1="110" x2="348" y2="42" stroke="url(#gwsSynGold)" strokeWidth="1.2" strokeDasharray="3 4" />
                      <line x1="210" y1="110" x2="58" y2="112" stroke="url(#gwsSynGold)" strokeWidth="1.2" strokeDasharray="3 4" />
                      <line x1="210" y1="110" x2="362" y2="112" stroke="url(#gwsSynGold)" strokeWidth="1.2" strokeDasharray="3 4" />
                      <line x1="210" y1="110" x2="88" y2="180" stroke="url(#gwsSynGold)" strokeWidth="1.2" strokeDasharray="3 4" />
                      <line x1="210" y1="110" x2="332" y2="180" stroke="url(#gwsSynGold)" strokeWidth="1.2" strokeDasharray="3 4" />
                    </svg>
                    <div className="omnis-gws-constellation-core">
                      <OmnisCore size="dock" decorative />
                    </div>
                    <button type="button" className="omnis-const-node pos-tl" onClick={() => setLens("email")}>
                      <strong>Gmail</strong><span>{emailIntel.length} analyzed</span>
                    </button>
                    <button type="button" className="omnis-const-node pos-tr" onClick={() => setLens("calendar")}>
                      <strong>Calendar</strong><span>{calIntel.length} upcoming</span>
                    </button>
                    <button type="button" className="omnis-const-node pos-ml" onClick={() => setLens("documents")}>
                      <strong>Docs &amp; Forms</strong><span>{docIntel.length} sources</span>
                    </button>
                    <button type="button" className="omnis-const-node pos-mr" onClick={() => setLens("tasks")}>
                      <strong>Tasks</strong><span>{unifiedTasks.length} unified</span>
                    </button>
                    <button type="button" className="omnis-const-node pos-bl" onClick={() => navigate("/brain")}>
                      <strong>Project Brain</strong><span>{Number(health.project_impact_pct ?? 0)}% linked</span>
                    </button>
                    <button type="button" className="omnis-const-node pos-br" onClick={() => navigate("/memory")}>
                      <strong>Second Brain</strong><span>{memoryCandidates.length} pending</span>
                    </button>
                  </div>
                </div>

                {/* Executive Daily Intelligence Briefing */}
                <div className="glass-panel" data-testid="google-executive-briefing">
                  <div className="eyebrow" style={{ color: "var(--gold-bright)" }}>EXECUTIVE DAILY INTELLIGENCE BRIEFING</div>
                  <h2 style={{ margin: "6px 0 12px", fontSize: 19, fontWeight: 480 }}>
                    {timeOfDayGreeting()}{ownerDisplay ? `, ${ownerDisplay}` : ""}.
                  </h2>
                  {execLines.length === 0 ? (
                    <p className="muted" style={{ fontSize: 13 }}>
                      Your Workspace is calm and synchronized. Click <strong>↻ Sync</strong> to pull the latest emails, meetings, docs, and form responses.
                    </p>
                  ) : (
                    <div className="omnis-briefing-bullets">
                      {execLines.map((line, i) => (
                        <div key={i} className="omnis-briefing-line">
                          <span className={`live-dot ${line.tone}`} />
                          <span>{line.text}</span>
                        </div>
                      ))}
                    </div>
                  )}
                  <div style={{ display: "flex", gap: 8, marginTop: 16, flexWrap: "wrap" }}>
                    <button type="button" className="btn-gold" onClick={() => setLens("email")}>Open Email Intelligence</button>
                    <button type="button" className="btn-glass" onClick={() => setLens("health")}>Workspace Health ({healthScore}%)</button>
                  </div>
                </div>
              </div>

              {/* Mandatory Approval Gate Queue (if any pending external actions) */}
              {awaitingActions.length > 0 && (
                <div className="glass-panel glass-panel-gold" style={{ borderColor: "rgba(245,158,11,0.48)" }} data-testid="google-approval-gate">
                  <div className="eyebrow" style={{ color: "var(--amber)" }}>MANDATORY EXTERNAL ACTION APPROVAL GATE ({awaitingActions.length})</div>
                  <p className="muted" style={{ margin: "4px 0 10px", fontSize: 12 }}>
                    Nothing executes externally until you explicitly inspect and approve below.
                  </p>
                  <div className="omnis-list">
                    {awaitingActions.map((act) => (
                      <div key={String(act.id)} className="omnis-list-row">
                        <div>
                          <strong>{String(act.title)}</strong>
                          <div className="muted mono" style={{ fontSize: 11 }}>
                            {String(act.service)} · {String(act.action_type)}
                          </div>
                        </div>
                        <div style={{ display: "flex", gap: 8 }}>
                          <button
                            type="button"
                            className="btn-gold"
                            onClick={() => void api.approveGoogleAction(String(act.id)).then(() => { setCoreState("SUCCESS", "Approved external action executed."); setNotice(`Executed approved action: ${String(act.title)}`); return loadDashboard(true); })}
                          >
                            ✓ Approve &amp; Execute
                          </button>
                          <button
                            type="button"
                            className="btn-glass"
                            onClick={() => void api.rejectGoogleAction(String(act.id)).then(() => loadDashboard(true))}
                          >
                            Reject
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Approval-Gated Second Brain Memory Candidates (NEVER saved automatically!) */}
              <div className="glass-panel" data-testid="google-memory-candidates">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                  <div>
                    <div className="eyebrow" style={{ color: "var(--cyan)" }}>SECOND BRAIN MEMORY CANDIDATES (APPROVAL REQUIRED)</div>
                    <p className="muted" style={{ margin: "2px 0 0", fontSize: 12 }}>
                      Extracted commitments, document decisions, and form insights — OMNIS never saves external content automatically.
                    </p>
                  </div>
                  <span className="pill-badge gold">{memoryCandidates.length} awaiting review</span>
                </div>
                {memoryCandidates.length === 0 ? (
                  <p className="muted" style={{ fontSize: 12.5 }}>All extracted Workspace insights have been reviewed.</p>
                ) : (
                  <div className="omnis-grid-2">
                    {memoryCandidates.map((cand) => (
                      <div key={String(cand.id)} className="omnis-list-row" style={{ flexDirection: "column", alignItems: "stretch", gap: 8 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                          <span className="pill-badge cyan" style={{ fontSize: 10 }}>{String(cand.category)}</span>
                          <span className="muted mono" style={{ fontSize: 10.5 }}>{Math.round(Number(cand.confidence ?? 0.85) * 100)}% conf</span>
                        </div>
                        <strong style={{ fontSize: 13 }}>{String(cand.title)}</strong>
                        <p className="muted" style={{ margin: 0, fontSize: 12, lineHeight: 1.45 }}>{String(cand.content)}</p>
                        <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
                          <button type="button" className="btn-gold" style={{ padding: "5px 11px", fontSize: 11.5 }} onClick={() => void handleApproveMemory(cand)}>
                            ✓ Approve → Second Brain
                          </button>
                          <button type="button" className="btn-glass" style={{ padding: "5px 11px", fontSize: 11.5 }} onClick={() => void handleDismissMemory(String(cand.id))}>
                            Dismiss
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* ===================== LENS 2: EMAIL INTELLIGENCE ===================== */}
          {lens === "email" && (
            <div className="omnis-stack">
              <div className="glass-panel" style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
                <input
                  className="glass-input"
                  style={{ maxWidth: 440 }}
                  placeholder="Filter Email Intelligence by sender, intent, deadline, or project…"
                  value={mailFilter}
                  onChange={(e) => setMailFilter(e.target.value)}
                />
                <span className="muted" style={{ fontSize: 12 }}>
                  {filteredEmails.length} analyzed · Zero automatic sends — every reply requires explicit approval
                </span>
              </div>

              {/* Active 'Reply with OMNIS' 5-Tone Studio */}
              {replyTargetId && (
                <div className="glass-panel glass-panel-gold" data-testid="reply-with-omnis-studio">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
                    <div>
                      <div className="eyebrow" style={{ color: "var(--cyan)" }}>REPLY WITH OMNIS · MANDATORY APPROVAL STUDIO</div>
                      <h3 style={{ margin: "2px 0 0", fontSize: 15 }}>
                        {replyData ? `Drafting to ${String(replyData.to)}` : "Analyzing Workspace Context…"}
                      </h3>
                    </div>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      {REPLY_TONES.map((t) => (
                        <button
                          key={t.id}
                          type="button"
                          className={replyTone === t.id ? "btn-gold" : "btn-glass"}
                          style={{ padding: "4px 10px", fontSize: 11.5 }}
                          onClick={() => void handleOpenSmartReply(replyTargetId, t.id, replyCustomHint)}
                        >
                          {t.label}
                        </button>
                      ))}
                      <button type="button" className="btn-glass" style={{ padding: "4px 10px", fontSize: 11.5 }} onClick={() => { setReplyTargetId(null); setReplyData(null); }}>
                        Close
                      </button>
                    </div>
                  </div>

                  {replyTone === "custom" && (
                    <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
                      <input
                        className="glass-input"
                        placeholder="Custom guidance (e.g. 'Confirm Friday 3pm and ask for API schema')…"
                        value={replyCustomHint}
                        onChange={(e) => setReplyCustomHint(e.target.value)}
                      />
                      <button type="button" className="btn-gold" onClick={() => void handleOpenSmartReply(replyTargetId, "custom", replyCustomHint)}>
                        Regenerate
                      </button>
                    </div>
                  )}

                  {replyLoading ? (
                    <p className="muted" style={{ marginTop: 12, fontSize: 12.5 }}>Synthesizing grounded draft from thread, Project Brain, and Second Brain…</p>
                  ) : replyData ? (
                    <div style={{ display: "grid", gap: 12, marginTop: 12 }}>
                      {/* Context Used & Reasoning Summary */}
                      <div className="omnis-grid-2">
                        <div className="omnis-list-row" style={{ flexDirection: "column", alignItems: "flex-start", gap: 6 }}>
                          <div className="eyebrow">CONTEXT USED ({((replyData.context_used as unknown[]) ?? []).length})</div>
                          {((replyData.context_used as { source: string; detail: string }[]) ?? []).map((c, idx) => (
                            <div key={idx} style={{ fontSize: 11.5 }}>
                              <strong style={{ color: "var(--gold-bright)" }}>{c.source}:</strong>{" "}
                              <span className="muted">{c.detail}</span>
                            </div>
                          ))}
                        </div>
                        <div className="omnis-list-row" style={{ flexDirection: "column", alignItems: "flex-start", gap: 6 }}>
                          <div className="eyebrow">REASONING SUMMARY</div>
                          <p className="muted" style={{ margin: 0, fontSize: 12, lineHeight: 1.5 }}>
                            {String(replyData.reasoning_summary ?? "")}
                          </p>
                          <span className="muted mono" style={{ fontSize: 10.5 }}>
                            Engine: {String(replyData.model_used)} · {String(replyData.generation_ms)}ms
                          </span>
                        </div>
                      </div>

                      <input className="glass-input" value={editSubject} onChange={(e) => setEditSubject(e.target.value)} aria-label="Reply subject" />
                      <textarea className="glass-input" rows={5} value={editBody} onChange={(e) => setEditBody(e.target.value)} aria-label="Editable OMNIS reply draft" />

                      <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
                        <button type="button" className="btn-glass" onClick={() => void handleCommitSmartReply("draft")}>
                          Save as Gmail Draft
                        </button>
                        <button type="button" className="btn-gold" onClick={() => void handleCommitSmartReply("queue_send")}>
                          ✦ Queue Mandatory Approval to Send
                        </button>
                        <span className="muted" style={{ fontSize: 11.5 }}>
                          OMNIS never sends without your final approval click.
                        </span>
                      </div>
                    </div>
                  ) : null}
                </div>
              )}

              {/* Structured Email Intelligence Summary Cards */}
              {filteredEmails.length === 0 ? (
                <div className="glass-panel"><p className="muted">No analyzed emails yet. Click ↻ Sync to refresh.</p></div>
              ) : (
                filteredEmails.map((em) => {
                  const refProj = em.referenced_project as { id: string; name: string } | null;
                  const relDocs = (em.related_documents as { id: string; title: string }[]) ?? [];
                  const relMems = (em.related_memories as { id: string; content: string }[]) ?? [];
                  const relMeetings = (em.related_meetings as { id: string; title: string }[]) ?? [];
                  const actionItems = (em.action_items as string[]) ?? [];
                  return (
                    <div key={String(em.id)} className="glass-panel omnis-intel-card" data-testid="email-intelligence-card">
                      <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap", alignItems: "flex-start" }}>
                        <div>
                          <div style={{ display: "flex", gap: 7, flexWrap: "wrap", alignItems: "center", marginBottom: 6 }}>
                            <span className={`pill-badge ${em.priority === "critical" ? "amber" : em.priority === "high" ? "cyan" : ""}`}>
                              {String(em.intent)}
                            </span>
                            <span className="pill-badge">{String(em.sentiment)}</span>
                            {Boolean(em.deadline) && (
                              <span className="pill-badge amber">Deadline: {String(em.deadline)}</span>
                            )}
                            {refProj && (
                              <span className="pill-badge gold">◈ {refProj.name}</span>
                            )}
                            <span className="muted mono" style={{ fontSize: 10.5 }}>
                              {Math.round(Number(em.confidence ?? 0.8) * 100)}% confidence
                            </span>
                          </div>
                          <h3 style={{ margin: "0 0 3px", fontSize: 15.5 }}>{String(em.subject)}</h3>
                          <div className="muted" style={{ fontSize: 12 }}>
                            {String(em.sender_name)}{em.sender_email ? ` · ${String(em.sender_email)}` : ""}
                          </div>
                        </div>

                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                          <button type="button" className="btn-gold" onClick={() => void handleOpenSmartReply(String(em.id), "professional")}>
                            ✦ Reply with OMNIS
                          </button>
                          <button
                            type="button"
                            className="btn-glass"
                            onClick={() => void handleProposeAction("gmail", "gmail.archive_message", `Archive email "${String(em.subject).slice(0, 48)}"`, { message_id: String(em.id) })}
                          >
                            Queue Archive
                          </button>
                          <button type="button" className="btn-glass" onClick={() => void handleAttach("gmail", String(em.id), "project_brain")}>
                            → Project Brain
                          </button>
                        </div>
                      </div>

                      <p style={{ margin: "10px 0 8px", fontSize: 13, color: "var(--text-secondary)", lineHeight: 1.5 }}>
                        {String(em.summary)}
                      </p>

                      {actionItems.length > 0 && (
                        <div style={{ marginBottom: 8 }}>
                          <span className="eyebrow" style={{ color: "var(--gold-bright)" }}>REQUIRED ACTION: </span>
                          <span style={{ fontSize: 12.5 }}>{actionItems[0]}</span>
                        </div>
                      )}

                      {(relDocs.length > 0 || relMems.length > 0 || relMeetings.length > 0) && (
                        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 8 }}>
                          {relDocs.map((d) => <span key={d.id} className="pill-badge">Doc: {d.title}</span>)}
                          {relMeetings.map((mt) => <span key={mt.id} className="pill-badge">Meet: {mt.title}</span>)}
                          {relMems.length > 0 && <span className="pill-badge gold">{relMems.length} Memory link(s)</span>}
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          )}

          {/* ===================== LENS 3: CALENDAR INTELLIGENCE ===================== */}
          {lens === "calendar" && (
            <div className="omnis-stack">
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
                      <div className="eyebrow">PREPARATION CHECKLIST</div>
                      <ul className="omnis-trust-list">
                        {((meetingBrief.talking_points as string[]) ?? []).map((tp, i) => <li key={i}>{tp}</li>)}
                      </ul>
                    </div>
                    <div>
                      <div className="eyebrow">CROSS-REFERENCED INTELLIGENCE</div>
                      <p className="muted" style={{ fontSize: 12.5 }}>
                        {((meetingBrief.related_emails as unknown[]) ?? []).length} Gmail thread(s) ·{" "}
                        {((meetingBrief.related_files as unknown[]) ?? []).length} Workspace file(s) ·{" "}
                        {((meetingBrief.related_memories as unknown[]) ?? []).length} Second Brain memory node(s)
                      </p>
                      {Boolean(meetingBrief.meet_link) && (
                        <a href={String(meetingBrief.meet_link)} target="_blank" rel="noreferrer" className="btn-gold" style={{ display: "inline-block", marginTop: 6 }}>
                          Join Google Meet ↗
                        </a>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {calIntel.length === 0 ? (
                <div className="glass-panel"><p className="muted">No upcoming Calendar meetings in your sync window.</p></div>
              ) : (
                calIntel.map((ev) => {
                  const prepReqs = (ev.preparation_requirements as string[]) ?? [];
                  const relEmails = (ev.related_emails as { id: string; subject: string }[]) ?? [];
                  const relDocs = (ev.related_documents as { id: string; title: string }[]) ?? [];
                  return (
                    <div key={String(ev.id)} className="glass-panel">
                      <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap", alignItems: "flex-start" }}>
                        <div>
                          <div style={{ display: "flex", gap: 7, flexWrap: "wrap", marginBottom: 6 }}>
                            <span className={`pill-badge ${ev.importance === "high" ? "gold" : ""}`}>
                              {String(ev.importance).toUpperCase()} IMPORTANCE
                            </span>
                            {Boolean(ev.has_conflict) && <span className="pill-badge amber">Scheduling Conflict</span>}
                            {Boolean(ev.meet_link) && <span className="pill-badge cyan">Google Meet</span>}
                          </div>
                          <h3 style={{ margin: "0 0 3px", fontSize: 15.5 }}>{String(ev.title)}</h3>
                          <div className="muted" style={{ fontSize: 12 }}>
                            {String(ev.scheduled_at ?? "").replace("T", " ").slice(0, 16)}
                            {ev.location ? ` · ${String(ev.location)}` : ""}
                          </div>
                        </div>
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                          <button type="button" className="btn-gold" disabled={briefLoadingId === String(ev.id)} onClick={() => void handlePrepareBrief(String(ev.id))}>
                            {briefLoadingId === String(ev.id) ? "Preparing…" : "✦ Prepare Living Brief"}
                          </button>
                          <button
                            type="button"
                            className="btn-glass"
                            onClick={() => void handleProposeAction("calendar", "calendar.delete_event", `Cancel meeting "${String(ev.title)}"`, { event_id: String(ev.id) })}
                          >
                            Queue Cancel
                          </button>
                        </div>
                      </div>
                      <ul className="omnis-trust-list" style={{ marginTop: 8 }}>
                        {prepReqs.map((r, i) => <li key={i}>{r}</li>)}
                      </ul>
                      {(relEmails.length > 0 || relDocs.length > 0) && (
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 10 }}>
                          {relEmails.map((m) => <span key={m.id} className="pill-badge">Email: {m.subject}</span>)}
                          {relDocs.map((d) => <span key={d.id} className="pill-badge">Doc: {d.title}</span>)}
                        </div>
                      )}
                    </div>
                  );
                })
              )}

              {/* Approval-Gated Meeting Proposal */}
              <form
                className="glass-panel"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!propEventTitle.trim() || !propEventStart.trim()) return;
                  void handleProposeAction("calendar", "calendar.create_event", `Schedule "${propEventTitle.trim()}"`, {
                    title: propEventTitle.trim(),
                    scheduled_at: propEventStart.trim(),
                  });
                  setPropEventTitle("");
                  setPropEventStart("");
                }}
              >
                <div className="eyebrow">PROPOSE NEW MEETING (APPROVAL-GATED)</div>
                <div style={{ display: "grid", gridTemplateColumns: "1.4fr 1fr auto", gap: 8, marginTop: 10 }}>
                  <input className="glass-input" placeholder="Meeting title" value={propEventTitle} onChange={(e) => setPropEventTitle(e.target.value)} />
                  <input className="glass-input" placeholder="ISO time (2026-12-14T10:00:00)" value={propEventStart} onChange={(e) => setPropEventStart(e.target.value)} />
                  <button type="submit" className="btn-gold">Queue Approval</button>
                </div>
              </form>
            </div>
          )}

          {/* ===================== LENS 4: DOCUMENT INTELLIGENCE (DRIVE, DOCS, SHEETS & FORMS) ===================== */}
          {lens === "documents" && (
            <div className="omnis-stack">
              <div className="glass-panel" style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", justifyContent: "space-between" }}>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  {(["all", "Google Doc", "Google Sheet", "Google Form"] as const).map((k) => (
                    <button key={k} type="button" className={docFilter === k ? "btn-gold" : "btn-glass"} style={{ padding: "5px 12px", fontSize: 12 }} onClick={() => setDocFilter(k)}>
                      {k === "all" ? `All Knowledge Sources (${docIntel.length})` : `${k}s`}
                    </button>
                  ))}
                </div>
                <span className="muted" style={{ fontSize: 12 }}>Drive, Docs, Sheets &amp; Forms indexed with Prompt-Injection Firewall</span>
              </div>

              {filteredDocs.length === 0 ? (
                <div className="glass-panel"><p className="muted">No synced documents matching this filter.</p></div>
              ) : (
                <div className="omnis-grid-2">
                  {filteredDocs.map((doc) => {
                    const fm = doc.form_metrics as { question_count: number; response_count: number; latest_response_at?: string } | null;
                    const refProj = doc.referenced_project as { id: string; name: string } | null;
                    const entities = (doc.entities as string[]) ?? [];
                    const tabs = (doc.sheet_tabs as string[]) ?? [];
                    return (
                      <div key={`${String(doc.service)}-${String(doc.id)}`} className="glass-panel" data-testid="document-intelligence-card">
                        <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap", marginBottom: 6 }}>
                          <span className={`pill-badge ${doc.kind === "Google Form" ? "cyan" : doc.kind === "Google Sheet" ? "emerald" : "gold"}`}>
                            {String(doc.kind)}
                          </span>
                          {refProj && <span className="pill-badge gold">◈ {refProj.name}</span>}
                        </div>
                        <h3 style={{ margin: "0 0 4px", fontSize: 15 }}>{String(doc.title)}</h3>
                        <p className="muted" style={{ margin: "0 0 10px", fontSize: 12.5, lineHeight: 1.5 }}>{String(doc.summary)}</p>
                        {fm && (
                          <div style={{ display: "flex", gap: 6, marginBottom: 8, flexWrap: "wrap" }}>
                            <span className="pill-badge cyan">{fm.question_count} questions</span>
                            <span className="pill-badge emerald">{fm.response_count} live responses</span>
                          </div>
                        )}
                        {tabs.length > 0 && (
                          <div className="muted" style={{ fontSize: 11.5, marginBottom: 8 }}>Tabs: {tabs.join(" · ")}</div>
                        )}
                        {entities.length > 0 && (
                          <div style={{ display: "flex", gap: 5, flexWrap: "wrap", marginBottom: 10 }}>
                            {entities.slice(0, 4).map((ent) => <span key={ent} className="pill-badge" style={{ fontSize: 10 }}>#{ent}</span>)}
                          </div>
                        )}
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                          <button type="button" className="btn-glass" style={{ padding: "5px 10px", fontSize: 11.5 }} onClick={() => void handleAttach(String(doc.service), String(doc.id), "project_brain")}>
                            → Project Brain
                          </button>
                          <button type="button" className="btn-glass" style={{ padding: "5px 10px", fontSize: 11.5 }} onClick={() => void handleAttach(String(doc.service), String(doc.id), "memory")}>
                            → Second Brain
                          </button>
                          <button type="button" className="btn-glass" style={{ padding: "5px 10px", fontSize: 11.5 }} onClick={() => void handleAttach(String(doc.service), String(doc.id), "workflow")}>
                            → Workflow Studio
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              <form
                className="glass-panel"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!propDocTitle.trim()) return;
                  void handleProposeAction("drive", "drive.create_doc", `Create Google Doc "${propDocTitle.trim()}"`, {
                    title: propDocTitle.trim(),
                    content: propDocContent.trim(),
                  });
                  setPropDocTitle("");
                  setPropDocContent("");
                }}
              >
                <div className="eyebrow">PROPOSE NEW GOOGLE DOC (APPROVAL-GATED)</div>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1.5fr auto", gap: 8, marginTop: 10 }}>
                  <input className="glass-input" placeholder="Document title" value={propDocTitle} onChange={(e) => setPropDocTitle(e.target.value)} />
                  <input className="glass-input" placeholder="Initial specification / notes" value={propDocContent} onChange={(e) => setPropDocContent(e.target.value)} />
                  <button type="submit" className="btn-gold">Queue Approval</button>
                </div>
              </form>
            </div>
          )}

          {/* ===================== LENS 5: UNIFIED TASK INTELLIGENCE ===================== */}
          {lens === "tasks" && (
            <div className="omnis-stack">
              <div className="glass-panel" style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {([
                  ["all", `All Unified Tasks (${unifiedTasks.length})`],
                  ["google_tasks", "Google Tasks"],
                  ["gmail_action", "Email Action Items"],
                  ["meeting_prep", "Meeting Commitments"],
                  ["omnis_task", "OMNIS Project & Workflow"],
                ] as const).map(([id, label]) => (
                  <button key={id} type="button" className={taskSourceFilter === id ? "btn-gold" : "btn-glass"} style={{ padding: "5px 12px", fontSize: 12 }} onClick={() => setTaskSourceFilter(id)}>
                    {label}
                  </button>
                ))}
              </div>

              <div className="glass-panel">
                <div className="omnis-list">
                  {filteredTasks.length === 0 ? (
                    <p className="muted" style={{ fontSize: 12.5 }}>No unified tasks matching this source.</p>
                  ) : (
                    filteredTasks.map((tk) => (
                      <div key={String(tk.id)} className="omnis-list-row">
                        <div>
                          <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap", marginBottom: 3 }}>
                            <span className={`pill-badge ${tk.source === "gmail_action" ? "cyan" : tk.source === "meeting_prep" ? "gold" : ""}`} style={{ fontSize: 10 }}>
                              {String(tk.source_label)}
                            </span>
                            {Boolean(tk.project_name) && <span className="pill-badge gold" style={{ fontSize: 10 }}>◈ {String(tk.project_name)}</span>}
                            {Boolean(tk.due) && <span className="muted mono" style={{ fontSize: 10.5 }}>Due: {String(tk.due).slice(0, 16)}</span>}
                          </div>
                          <strong style={{ textDecoration: tk.status === "completed" ? "line-through" : "none" }}>{String(tk.title)}</strong>
                          <div className="muted" style={{ fontSize: 11.5 }}>{String(tk.detail ?? "")}</div>
                        </div>
                        {tk.source === "google_tasks" && tk.status !== "completed" && (
                          <button
                            type="button"
                            className="btn-glass"
                            onClick={() => void handleProposeAction("tasks", "tasks.complete", `Complete Google Task "${String(tk.title)}"`, { task_id: String(tk.raw_id) })}
                          >
                            Queue Complete
                          </button>
                        )}
                      </div>
                    ))
                  )}
                </div>
              </div>

              <form
                className="glass-panel"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!propTaskTitle.trim()) return;
                  void handleProposeAction("tasks", "tasks.create", `Create Google Task "${propTaskTitle.trim()}"`, { title: propTaskTitle.trim() });
                  setPropTaskTitle("");
                }}
              >
                <div className="eyebrow">PROPOSE NEW GOOGLE TASK (APPROVAL-GATED)</div>
                <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
                  <input className="glass-input" placeholder="Task title" value={propTaskTitle} onChange={(e) => setPropTaskTitle(e.target.value)} />
                  <button type="submit" className="btn-gold">Queue Approval</button>
                </div>
              </form>
            </div>
          )}

          {/* ===================== LENS 6: WORKSPACE HEALTH ===================== */}
          {lens === "health" && (
            <div className="omnis-stack" data-testid="workspace-health-panel">
              <div className="omnis-kpi-grid">
                <div className="glass-panel glass-panel-gold">
                  <div className="eyebrow">OVERALL WORKSPACE HEALTH</div>
                  <div className="omnis-kpi-value" style={{ color: "var(--gold-bright)" }}>{healthScore}%</div>
                  <div className="omnis-health-bar"><span style={{ width: `${healthScore}%` }} /></div>
                </div>
                <div className="glass-panel">
                  <div className="eyebrow">INBOX HEALTH</div>
                  <div className="omnis-kpi-value">{Number(health.inbox_health ?? 0)}%</div>
                  <div className="muted" style={{ fontSize: 11.5 }}>{Number(health.pending_responses ?? 0)} pending response(s)</div>
                </div>
                <div className="glass-panel">
                  <div className="eyebrow">MEETING LOAD</div>
                  <div className="omnis-kpi-value">{String(health.meeting_load_label ?? "Light")}</div>
                  <div className="muted" style={{ fontSize: 11.5 }}>
                    {Number(health.meeting_count ?? 0)} scheduled · {Number(health.conflicts_count ?? 0)} conflict(s)
                  </div>
                </div>
                <div className="glass-panel">
                  <div className="eyebrow">OPEN COMMITMENTS</div>
                  <div className="omnis-kpi-value">{Number(health.open_commitments ?? 0)}</div>
                  <div className="muted" style={{ fontSize: 11.5 }}>Unified across Workspace &amp; OMNIS</div>
                </div>
              </div>

              <div className="omnis-grid-2">
                <div className="glass-panel">
                  <div className="eyebrow">PROJECT IMPACT &amp; CONTEXT COVERAGE</div>
                  <div style={{ display: "grid", gap: 14, marginTop: 12 }}>
                    <div>
                      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, marginBottom: 4 }}>
                        <span>Project Brain Impact</span>
                        <strong>{Number(health.project_impact_pct ?? 0)}%</strong>
                      </div>
                      <div className="omnis-health-bar"><span style={{ width: `${Number(health.project_impact_pct ?? 0)}%` }} /></div>
                    </div>
                    <div>
                      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, marginBottom: 4 }}>
                        <span>Cross-Workspace Context Coverage</span>
                        <strong>{Number(health.context_coverage_pct ?? 0)}%</strong>
                      </div>
                      <div className="omnis-health-bar cyan"><span style={{ width: `${Number(health.context_coverage_pct ?? 0)}%` }} /></div>
                    </div>
                  </div>
                </div>

                <div className="glass-panel">
                  <div className="eyebrow">DOCUMENT ACTIVITY &amp; TOKEN HEALTH</div>
                  <div className="omnis-list" style={{ marginTop: 10 }}>
                    <div className="omnis-list-row">
                      <span>Active Knowledge Sources (Docs / Sheets / Forms)</span>
                      <strong>{Number(health.document_activity ?? 0)}</strong>
                    </div>
                    <div className="omnis-list-row">
                      <span>OAuth Token Health</span>
                      <span className="pill-badge emerald">{String(health.token_health ?? "valid")}</span>
                    </div>
                    <div className="omnis-list-row">
                      <span>Stage-1 Intelligence Latency</span>
                      <strong className="mono">{analysisMs}ms</strong>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* ===================== LENS 7: PERMISSIONS & SECURITY ===================== */}
          {lens === "security" && (
            <div className="omnis-stack">
              <div className="glass-panel glass-panel-gold">
                <div className="eyebrow">ENCRYPTION &amp; TRUST ARCHITECTURE</div>
                <div className="omnis-gws-trust-pills" style={{ marginTop: 10 }}>
                  <span>✓ Tokens, Identity &amp; Local Cache Encrypted ({encryptionLabel})</span>
                  <span>✓ OAuth 2.0 PKCE S256 Loopback</span>
                  <span>✓ Prompt-Injection Firewall Enabled</span>
                  <span>✓ Universal Mandatory Approval Gate</span>
                  <span>✓ Zero Credential Logging</span>
                </div>
                <div style={{ display: "flex", gap: 10, marginTop: 16, flexWrap: "wrap" }}>
                  <button type="button" className="btn-glass" onClick={() => void api.configureGoogleSuite({ sync_paused: !syncPaused }).then(() => loadDashboard(true))}>
                    {syncPaused ? "▶ Resume Sync" : "⏸ Pause Sync"}
                  </button>
                  <button type="button" className="btn-glass" onClick={() => void api.purgeGoogleCache().then(() => { setNotice("Purged encrypted local Google cache."); return loadDashboard(true); })}>
                    Purge Encrypted Local Cache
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
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10, marginBottom: 14 }}>
                  <div>
                    <div className="eyebrow">SERVICE SCOPES &amp; SYNC BOUNDARIES</div>
                    <h3 style={{ margin: "2px 0 0", fontSize: 15 }}>Manage Enabled Services</h3>
                  </div>
                  <div style={{ display: "flex", gap: 8 }}>
                    <button type="button" className="btn-gold" onClick={() => void handleSavePermissions()}>Save Boundaries</button>
                    <button type="button" className="btn-glass" onClick={() => void handleConnectGoogle(false)}>Reconnect Scopes</button>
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
                        {checked && svc.supports_write && (
                          <div className="omnis-seg-mini" style={{ marginTop: 8 }}>
                            <button type="button" className={mode === "read" ? "active" : ""} onClick={() => toggleAccessMode(svc.id, "read")}>Read-Only</button>
                            <button type="button" className={mode === "write" ? "active" : ""} onClick={() => toggleAccessMode(svc.id, "write")}>+ Approval Actions</button>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
                <div className="omnis-grid-2" style={{ marginTop: 14 }}>
                  <label className="omnis-field">
                    <span className="eyebrow">SYNC LOOKBACK WINDOW</span>
                    <select className="glass-select" value={syncWindowDays} onChange={(e) => setSyncWindowDays(Number(e.target.value))}>
                      <option value={7}>Last 7 days (Lowest Latency)</option>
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
                      Show Executive Daily Briefing on Home
                    </label>
                  </div>
                </div>
              </div>

              <div className="glass-panel">
                <div className="eyebrow">APPROVED SCOPES ({grantedScopes.length}) &amp; AUDIT TRAIL ({auditLog.length})</div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap", margin: "10px 0 14px" }}>
                  {grantedScopes.map((sc) => <span key={sc} className="pill-badge mono" style={{ fontSize: 10.5 }}>{shortScope(sc)}</span>)}
                </div>
                <div className="omnis-list">
                  {auditLog.slice(0, 20).map((entry) => (
                    <div key={String(entry.id)} className="omnis-list-row">
                      <div>
                        <strong>{String(entry.service).toUpperCase()} · {String(entry.action)}</strong>
                        <div className="muted" style={{ fontSize: 11.5 }}>{String(entry.detail ?? "")}</div>
                      </div>
                      <span className="muted mono" style={{ fontSize: 11 }}>{String(entry.created_at ?? "").replace("T", " ").slice(0, 19)}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
