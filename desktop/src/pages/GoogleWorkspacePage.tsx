import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { api } from "../api/client";
import { glassCardVariants, spatialEase } from "../motion";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";
import { OmnisCore } from "../components/OmnisCore";
import { timeOfDayGreeting } from "../components/WorkspaceShell";

type WorkspaceView = "workspace" | "insights" | "security";
type ReplyTone = "professional" | "friendly" | "executive" | "technical" | "custom";
type MailFilterMode = "all" | "unread" | "action";
type FileFilterMode = "all" | "Google Doc" | "Google Sheet" | "Google Form" | "other";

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
    description: "Read messages cleanly, highlight action items & draft approval-gated replies.",
    read_scopes: ["gmail.readonly"],
    write_scopes: ["gmail.modify"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "calendar",
    label: "Google Calendar",
    description: "View upcoming schedule, detect time overlaps & prepare meeting briefs.",
    read_scopes: ["calendar.readonly"],
    write_scopes: ["calendar"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "drive",
    label: "Google Drive",
    description: "Browse and search recent workspace files directly inside OMNIS.",
    read_scopes: ["drive.readonly"],
    write_scopes: ["drive"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "docs",
    label: "Google Docs",
    description: "Access your documents and optionally draft new docs with approval.",
    read_scopes: ["documents.readonly"],
    write_scopes: ["documents"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "sheets",
    label: "Google Sheets",
    description: "View spreadsheet tabs, dimensions & recent updates at a glance.",
    read_scopes: ["spreadsheets.readonly"],
    write_scopes: ["spreadsheets"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "forms",
    label: "Google Forms",
    description: "Track active forms, question counts & live incoming responses.",
    read_scopes: ["forms.body.readonly", "forms.responses.readonly"],
    write_scopes: [],
    supports_write: false,
    default_mode: "read",
  },
  {
    id: "tasks",
    label: "Google Tasks",
    description: "View and manage your Google Tasks alongside upcoming commitments.",
    read_scopes: ["tasks.readonly"],
    write_scopes: ["tasks"],
    supports_write: true,
    default_mode: "read",
  },
  {
    id: "contacts",
    label: "Google Contacts",
    description: "Resolve meeting attendees & sender details accurately.",
    read_scopes: ["contacts.readonly"],
    write_scopes: [],
    supports_write: false,
    default_mode: "read",
  },
  {
    id: "meet",
    label: "Google Meet",
    description: "Surface Meet links and 1-click Pre-Meeting Briefs from Calendar.",
    read_scopes: ["calendar.readonly"],
    write_scopes: [],
    supports_write: false,
    default_mode: "read",
    note: "Meet links & briefs work on all accounts via Calendar.",
  },
];

const WORKSPACE_VIEWS: { id: WorkspaceView; label: string }[] = [
  { id: "workspace", label: "Workspace" },
  { id: "insights", label: "Insights & Health" },
  { id: "security", label: "Permissions & Security" },
];

const REPLY_TONES: { id: ReplyTone; label: string }[] = [
  { id: "professional", label: "Professional" },
  { id: "friendly", label: "Friendly" },
  { id: "executive", label: "Executive" },
  { id: "technical", label: "Technical" },
  { id: "custom", label: "Custom" },
];

// Stale-while-revalidate module cache so revisiting /google renders frame-0 instantaneously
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

function formatShortDate(raw: unknown): string {
  const s = String(raw ?? "").trim();
  if (!s) return "";
  const dt = new Date(s);
  if (!Number.isNaN(dt.getTime())) {
    return dt.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  }
  return s.slice(0, 10);
}

function formatDateTime(raw: unknown): string {
  const s = String(raw ?? "").trim();
  if (!s) return "";
  const dt = new Date(s);
  if (!Number.isNaN(dt.getTime())) {
    return dt.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
  }
  return s.replace("T", " ").slice(0, 16);
}

function fileBadge(kind: string, title: string): { label: string; cls: string } {
  const k = kind.toLowerCase();
  const t = title.toLowerCase();
  if (k.includes("doc") && !k.includes("drive")) return { label: "DOC", cls: "is-doc" };
  if (k.includes("sheet")) return { label: "SHEET", cls: "is-sheet" };
  if (k.includes("form")) return { label: "FORM", cls: "is-form" };
  if (k.includes("slide") || t.endsWith(".pptx") || t.endsWith(".ppt")) return { label: "SLIDES", cls: "is-slides" };
  if (t.endsWith(".pdf") || k.includes("pdf")) return { label: "PDF", cls: "is-pdf" };
  return { label: "FILE", cls: "is-file" };
}

function actionableIntentBadge(intent: string): { label: string; cls: string } | null {
  const low = intent.toLowerCase();
  if (low.includes("approval")) return { label: "Approval", cls: "is-gold" };
  if (low.includes("deadline")) return { label: "Deadline", cls: "is-gold" };
  if (low.includes("meeting") || low.includes("schedule")) return { label: "Schedule", cls: "is-cyan" };
  if (low.includes("question") || low.includes("review")) return { label: "Action", cls: "is-cyan" };
  if (low.includes("support")) return { label: "Support", cls: "is-muted" };
  if (low.includes("billing")) return { label: "Billing", cls: "is-muted" };
  return null;
}

export function GoogleWorkspacePage() {
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const ownerName = useCoreStore((s) => s.telemetry.ownerName);

  const [view, setView] = useState<WorkspaceView>("workspace");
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

  // Clean unified Workspace filters
  const [searchQuery, setSearchQuery] = useState("");
  const [mailFilter, setMailFilter] = useState<MailFilterMode>("all");
  const [fileFilter, setFileFilter] = useState<FileFilterMode>("all");

  // On-demand Full Email Reader state
  const [readerEmailId, setReaderEmailId] = useState<string | null>(null);
  const [readerLoading, setReaderLoading] = useState(false);
  const [readerData, setReaderData] = useState<Record<string, unknown> | null>(null);

  // 'Reply with OMNIS' Smart Reply Studio state
  const [replyTargetId, setReplyTargetId] = useState<string | null>(null);
  const [replyTone, setReplyTone] = useState<ReplyTone>("professional");
  const [replyCustomHint, setReplyCustomHint] = useState("");
  const [replyLoading, setReplyLoading] = useState(false);
  const [replyData, setReplyData] = useState<Record<string, unknown> | null>(null);
  const [editSubject, setEditSubject] = useState("");
  const [editBody, setEditBody] = useState("");

  // Optional inline creation drawers (closed by default so screen stays clean!)
  const [showNewDoc, setShowNewDoc] = useState(false);
  const [showNewTask, setShowNewTask] = useState(false);
  const [showNewEvent, setShowNewEvent] = useState(false);
  const [propDocTitle, setPropDocTitle] = useState("");
  const [propDocContent, setPropDocContent] = useState("");
  const [propTaskTitle, setPropTaskTitle] = useState("");
  const [propEventTitle, setPropEventTitle] = useState("");
  const [propEventStart, setPropEventStart] = useState("");

  // Pre-Meeting Living Brief & Revoke Confirmation state
  const [meetingBrief, setMeetingBrief] = useState<Record<string, unknown> | null>(null);
  const [briefLoadingId, setBriefLoadingId] = useState("");
  const [confirmRevoke, setConfirmRevoke] = useState(false);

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
      setErrorText(cleanUiError(err, "Could not load Google Workspace."));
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
          setCoreState("MEMORY_RETRIEVAL", "Google Workspace connected — syncing services…");
          window.setTimeout(() => {
            setSyncing(false);
            setCoreState("SUCCESS", `Connected Google Workspace (${String(st.account_email ?? "")}).`);
            setNotice(`Connected ${String(st.account_email ?? "Google Workspace")} — tokens & local cache encrypted at rest.`);
          }, 1200);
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
  const lastSynced = status.last_synced_at ? formatDateTime(status.last_synced_at) : "Not synced yet";
  const grantedScopes = Array.isArray(status.granted_scopes) ? status.granted_scopes.map(String) : [];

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
      const sender = String(meta.from ?? meta.sender ?? m.subtitle ?? "").replace(/^From:\s*/i, "");
      const unread = Boolean(meta.unread || m.status === "unread" || m.status === "action_required");
      return {
        id: String(m.id ?? ""),
        thread_id: String(meta.thread_id ?? ""),
        subject: String(m.title ?? "(No subject)"),
        sender_name: sender || "Unknown Sender",
        sender_email: sender,
        date: String(meta.date ?? m.updated_at ?? ""),
        unread,
        status: String(m.status ?? "read"),
        intent: m.status === "action_required" ? "Approval Required" : "Update / FYI",
        priority: String(m.priority ?? (unread ? "high" : "normal")),
        deadline: null,
        referenced_project: null,
        summary: String(m.summary ?? ""),
        related_documents: [],
        related_memories: [],
        related_meetings: [],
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
      const mime = String(meta.mime_type ?? "").toLowerCase();
      const title = String(item.title ?? "Untitled");
      const kind = svc === "forms" || mime.includes("form")
        ? "Google Form"
        : svc === "sheets" || mime.includes("spreadsheet")
          ? "Google Sheet"
          : mime.includes("document")
            ? "Google Doc"
            : mime.includes("presentation") || title.toLowerCase().endsWith(".pptx")
              ? "Google Slides"
              : "Drive File";
      const summaryRaw = String(item.summary ?? "");
      const webLink = String(meta.web_link ?? (summaryRaw.startsWith("http") ? summaryRaw : ""));
      return {
        id: String(item.id ?? ""),
        service: svc,
        kind,
        title,
        subtitle: String(item.subtitle ?? ""),
        summary: summaryRaw.startsWith("http") ? String(item.subtitle ?? kind) : summaryRaw || String(item.subtitle ?? kind),
        web_link: webLink,
        modified_at: String(meta.modified_time ?? item.updated_at ?? ""),
        referenced_project: null,
        sheet_tabs: Array.isArray(meta.tabs) ? meta.tabs : [],
        form_metrics: kind === "Google Form"
          ? { question_count: Number(meta.question_count ?? 0), response_count: Number(meta.response_count ?? 0) }
          : null,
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
  const mailTodoProposals = (Array.isArray(dash?.mail_todo_proposals) ? dash.mail_todo_proposals : []) as Record<string, unknown>[];
  const navigate = useNavigate();
  const [expandedTaskIds, setExpandedTaskIds] = useState<Record<string, boolean>>({});
  const [busyProposalId, setBusyProposalId] = useState<string | null>(null);
  const [deletingTaskId, setDeletingTaskId] = useState<string | null>(null);
  const [loadingTipsTaskId, setLoadingTipsTaskId] = useState<string | null>(null);
  const [liveTipsMap, setLiveTipsMap] = useState<Record<string, string[]>>({});
  const health = (dash?.workspace_health ?? {}) as Record<string, unknown>;
  const execLines = (Array.isArray(dash?.executive_briefing_lines) ? dash.executive_briefing_lines : []) as { tone: string; text: string }[];
  const pendingActions = (Array.isArray(dash?.pending_actions) ? dash.pending_actions : []) as Record<string, unknown>[];
  const awaitingActions = pendingActions.filter((a) => a.state === "AWAITING_APPROVAL");
  const accounts = (Array.isArray(dash?.accounts) ? dash.accounts : []) as Record<string, unknown>[];
  const auditLog = (Array.isArray(dash?.audit) ? dash.audit : []) as Record<string, unknown>[];

  useEffect(() => {
    if (!signedIn) return;
    if (awaitingActions.length > 0) {
      setCoreState("AWAITING_APPROVAL", `${awaitingActions.length} Google Workspace action(s) awaiting your approval.`);
    } else if (!replyTargetId && useCoreStore.getState().coreState === "AWAITING_APPROVAL") {
      setCoreState("IDLE");
    }
  }, [signedIn, awaitingActions.length, replyTargetId, setCoreState]);

  // Clear temporary draft-approval Core glow if user navigates away from Google Workspace with 0 pending approvals
  useEffect(() => {
    return () => {
      const st = useCoreStore.getState();
      if (st.coreState === "AWAITING_APPROVAL" && st.coreDetail.toLowerCase().includes("reply draft")) {
        st.setCoreState("IDLE");
      }
    };
  }, []);

  const qNorm = searchQuery.trim().toLowerCase();

  const filteredEmails = useMemo(() => {
    return emailIntel.filter((e) => {
      if (mailFilter === "unread" && !e.unread) return false;
      if (mailFilter === "action") {
        const intent = String(e.intent ?? "").toLowerCase();
        const isAction = intent.includes("approval") || intent.includes("deadline") || intent.includes("question") || intent.includes("meeting") || e.priority === "critical";
        if (!isAction) return false;
      }
      if (!qNorm) return true;
      return `${e.subject ?? ""} ${e.sender_name ?? ""} ${e.sender_email ?? ""} ${e.summary ?? ""}`.toLowerCase().includes(qNorm);
    });
  }, [emailIntel, mailFilter, qNorm]);

  const fileCounts = useMemo(() => {
    let docs = 0;
    let sheets = 0;
    let forms = 0;
    let other = 0;
    for (const d of docIntel) {
      const k = String(d.kind ?? "");
      if (k === "Google Doc") docs += 1;
      else if (k === "Google Sheet") sheets += 1;
      else if (k === "Google Form") forms += 1;
      else other += 1;
    }
    return { all: docIntel.length, docs, sheets, forms, other };
  }, [docIntel]);

  const filteredDocs = useMemo(() => {
    return docIntel.filter((d) => {
      const k = String(d.kind ?? "");
      if (fileFilter === "other") {
        if (k === "Google Doc" || k === "Google Sheet" || k === "Google Form") return false;
      } else if (fileFilter !== "all" && k !== fileFilter) {
        return false;
      }
      if (!qNorm) return true;
      return `${d.title ?? ""} ${d.kind ?? ""} ${d.summary ?? ""}`.toLowerCase().includes(qNorm);
    });
  }, [docIntel, fileFilter, qNorm]);

  const filteredMeetings = useMemo(() => {
    if (!qNorm) return calIntel;
    return calIntel.filter((ev) => `${ev.title ?? ""} ${ev.location ?? ""}`.toLowerCase().includes(qNorm));
  }, [calIntel, qNorm]);

  const filteredTasks = useMemo(() => {
    const openFirst = [...unifiedTasks].sort((a, b) => (a.status === "completed" ? 1 : 0) - (b.status === "completed" ? 1 : 0));
    if (!qNorm) return openFirst;
    return openFirst.filter((t) => `${t.title ?? ""} ${t.detail ?? ""}`.toLowerCase().includes(qNorm));
  }, [unifiedTasks, qNorm]);

  const unreadCount = useMemo(() => emailIntel.filter((e) => Boolean(e.unread)).length, [emailIntel]);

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
    setCoreState("MEMORY_RETRIEVAL", "Syncing Google Workspace…");
    try {
      const res = await api.syncGoogleSuite();
      const syncedList = Array.isArray(res.synced_live_services) ? res.synced_live_services.map(String) : [];
      const ms = Number(res.sync_ms ?? 0);
      await loadDashboard(true);
      setCoreState("SUCCESS", `Synced ${syncedList.length} service(s)${ms ? ` in ${Math.round(ms)}ms` : ""}.`);
      setNotice(`Synced ${syncedList.join(", ") || "Workspace"}${ms ? ` (${Math.round(ms)}ms)` : ""}.`);
    } catch (err) {
      const msg = cleanUiError(err, "Google sync failed.");
      setErrorText(msg);
      setCoreState("ERROR", msg);
    } finally {
      window.setTimeout(() => setSyncing(false), 360);
    }
  };

  const handleReadEmail = async (emailItem: Record<string, unknown>) => {
    const emailId = String(emailItem.id ?? "");
    if (!emailId) return;
    setReplyTargetId(null);
    setReplyData(null);
    setReaderEmailId(emailId);
    setReaderLoading(true);
    setErrorText("");
    // Show cached metadata immediately while full message loads
    setReaderData({
      id: emailId,
      subject: String(emailItem.subject ?? "(No subject)"),
      sender: String(emailItem.sender_name ?? emailItem.sender_email ?? ""),
      date: String(emailItem.date ?? ""),
      body: String(emailItem.summary ?? ""),
      unread: Boolean(emailItem.unread),
      gmail_url: `https://mail.google.com/mail/u/0/#inbox/${encodeURIComponent(emailId)}`,
    });
    try {
      const full = await api.googleGmailMessage(emailId);
      setReaderData(full);
    } catch {
      // Keep clean cached snippet preview if backend hasn't been restarted yet
    } finally {
      setReaderLoading(false);
    }
  };

  const handleMarkEmailRead = async (emailId: string) => {
    try {
      await api.modifyGoogleEmail(emailId, { mark_read: true });
      setReaderData((prev) => (prev ? { ...prev, unread: false } : prev));
      setNotice("Marked message as read.");
      await loadDashboard(true);
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not mark message as read."));
    }
  };

  const handleOpenSmartReply = async (emailId: string, tone: ReplyTone = replyTone, customHint = replyCustomHint) => {
    if (replyLoading) return;
    setReaderEmailId(null);
    setReaderData(null);
    setReplyTargetId(emailId);
    setReplyTone(tone);
    setReplyLoading(true);
    setErrorText("");
    setCoreState("AI_THINKING", "Drafting reply with OMNIS…");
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
      setCoreState("AWAITING_APPROVAL", "Reply draft ready — review and approve before sending.");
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
      setErrorText("Recipient and reply body are required.");
      return;
    }
    setErrorText("");
    try {
      if (mode === "draft") {
        await api.createGmailDraft({ to, subject: editSubject, body: editBody, thread_id: threadId });
        setNotice(`Saved draft in Gmail for ${to} (never sent automatically).`);
        setCoreState("SUCCESS", "Saved Gmail draft.");
      } else {
        await api.proposeGmailReply({ to, subject: editSubject, body: editBody, thread_id: threadId });
        setNotice("Queued for your final approval — click Approve & Execute above to send.");
        setCoreState("AWAITING_APPROVAL", "Email send queued — approval required.");
      }
      setReplyTargetId(null);
      setReplyData(null);
      await loadDashboard(true);
    } catch (err) {
      setErrorText(cleanUiError(err, "Failed to save or queue reply."));
    }
  };

  const handleProposeAction = async (service: string, actionType: string, title: string, payload: Record<string, unknown>) => {
    setErrorText("");
    try {
      await api.proposeGoogleAction({ service, action_type: actionType, title, payload });
      setNotice(`Queued "${title}" in Approval Center (Activity → Approvals) — approve it to execute.`);
      setCoreState("AWAITING_APPROVAL", `Approval required: ${title}`);
      await Promise.allSettled([
        loadDashboard(true),
        useAppStore.getState().refreshApprovals(),
      ]);
      window.dispatchEvent(new CustomEvent("omnis:google-calendar-updated"));
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not queue approval-gated action."));
    }
  };

  const handleResolveApproval = async (actionId: string, approve: boolean) => {
    setErrorText("");
    try {
      if (approve) {
        await api.approveGoogleAction(actionId);
        setNotice("Approved and executed action — synced with Google Calendar & Home.");
        setCoreState("SUCCESS", "Approved Google Workspace action executed.");
      } else {
        await api.rejectGoogleAction(actionId);
        setNotice("Rejected pending action.");
        setCoreState("IDLE", "Pending action rejected.");
      }
      await Promise.allSettled([
        loadDashboard(true),
        useAppStore.getState().refreshApprovals(),
      ]);
      window.dispatchEvent(new CustomEvent("omnis:google-calendar-updated"));
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not resolve approval."));
    }
  };

  const handleApproveMemory = async (cand: Record<string, unknown>) => {
    setErrorText("");
    try {
      await api.approveGoogleMemoryCandidate({
        candidate_id: String(cand.id),
        content: String(cand.content ?? ""),
        source_service: String(cand.source_service ?? "google"),
        source_id: String(cand.source_id ?? ""),
        project_id: cand.project_id ? String(cand.project_id) : null,
      });
      setNotice("Saved approved insight into Second Brain Memory.");
      setCoreState("MEMORY_RETRIEVAL", "Stored approved insight into Second Brain.");
      await loadDashboard(true);
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not save memory."));
    }
  };

  const handleDismissMemory = async (candidateId: string) => {
    try {
      await api.dismissGoogleMemoryCandidate(candidateId);
      await loadDashboard(true);
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not dismiss suggestion."));
    }
  };

  const handleLoadBrief = async (eventId: string) => {
    setBriefLoadingId(eventId);
    setErrorText("");
    setCoreState("AI_THINKING", "Preparing Pre-Meeting Brief…");
    try {
      const res = await api.googleMeetingBrief(eventId);
      setMeetingBrief(res);
      setCoreState("SUCCESS", "Pre-Meeting Brief ready.");
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not build meeting brief."));
    } finally {
      setBriefLoadingId("");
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
      setNotice("Permissions saved. Re-authorize below to apply updated scopes.");
    } catch (err) {
      setErrorText(cleanUiError(err, "Failed to update settings."));
    }
  };

  const handleTogglePause = async () => {
    try {
      await api.configureGoogleSuite({ sync_paused: !syncPaused });
      await loadDashboard(true);
      setNotice(!syncPaused ? "Background sync paused." : "Background sync resumed.");
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not toggle sync."));
    }
  };

  const handlePurgeCache = async () => {
    try {
      const res = await api.purgeGoogleCache();
      await loadDashboard(true);
      setNotice(`Cleared ${Number(res.purged_items ?? 0)} locally cached item(s).`);
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not clear local cache."));
    }
  };

  const handleSwitchAccount = async (email: string) => {
    setErrorText("");
    setSyncing(true);
    setCoreState("MEMORY_RETRIEVAL", `Switching to ${email}…`);
    try {
      await api.switchGoogleAccount(email);
      await loadDashboard(true);
      setNotice(`Active account switched to ${email}.`);
      setCoreState("SUCCESS", `Switched to ${email}.`);
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not switch account."));
    } finally {
      setSyncing(false);
    }
  };

  const handleDisconnect = async (revoke: boolean) => {
    setErrorText("");
    try {
      await api.logoutGoogleSuite({ revoke, remove_account: revoke });
      cachedWorkspaceDash = null;
      await loadDashboard(true);
      setNotice(revoke ? "Revoked Google OAuth token and cleared local encrypted cache." : "Disconnected session.");
      setCoreState("IDLE", "Google Workspace disconnected.");
    } catch (err) {
      setErrorText(cleanUiError(err, "Failed to disconnect Google account."));
    }
  };

  const handleToggleGoogleTask = async (rawId: string, done: boolean) => {
    try {
      await api.updateGoogleTask(rawId, { completed: !done });
      await loadDashboard(true);
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not update Google Task."));
    }
  };

  const handleApproveMailProposal = async (proposal: Record<string, unknown>) => {
    const emailId = String(proposal.email_id ?? "");
    if (!emailId || !api.approveMailTodoProposal) return;
    setBusyProposalId(emailId);
    setErrorText("");
    try {
      const res = await api.approveMailTodoProposal({
        email_id: emailId,
        title: String(proposal.title ?? "Email Follow-Up"),
        notes: `${String(proposal.sender ?? "")}: ${String(proposal.summary ?? "")}`.trim(),
        due_iso: proposal.due ? String(proposal.due) : null,
        kind: String(proposal.kind ?? "task"),
      });
      if (res?.dashboard && typeof res.dashboard === "object") {
        cachedWorkspaceDash = res.dashboard as Record<string, unknown>;
        setDash(res.dashboard as Record<string, unknown>);
      } else {
        await loadDashboard(true);
      }
      setNotice(`Approved & added to To-Do list: "${String(proposal.title ?? "")}"`);
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not approve email To-Do proposal."));
    } finally {
      setBusyProposalId(null);
    }
  };

  const handleDismissMailProposal = async (emailId: string) => {
    if (!emailId || !api.dismissMailTodoProposal) return;
    setBusyProposalId(emailId);
    setErrorText("");
    try {
      const res = await api.dismissMailTodoProposal(emailId);
      if (res?.dashboard && typeof res.dashboard === "object") {
        cachedWorkspaceDash = res.dashboard as Record<string, unknown>;
        setDash(res.dashboard as Record<string, unknown>);
      } else {
        await loadDashboard(true);
      }
      setNotice("Dismissed email To-Do suggestion (OMNIS won't ask again for this email).");
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not dismiss email proposal."));
    } finally {
      setBusyProposalId(null);
    }
  };

  const handleDeleteTodoTask = async (task: Record<string, unknown>) => {
    const taskId = String(task.raw_id ?? task.id ?? "");
    if (!taskId || !api.deleteGoogleTodoTask) return;
    setDeletingTaskId(String(task.id));
    setErrorText("");
    try {
      const res = await api.deleteGoogleTodoTask(taskId, String(task.source ?? "google_tasks"));
      if (res?.dashboard && typeof res.dashboard === "object") {
        cachedWorkspaceDash = res.dashboard as Record<string, unknown>;
        setDash(res.dashboard as Record<string, unknown>);
      } else {
        await loadDashboard(true);
      }
      setNotice(`Deleted task "${String(task.title ?? "")}".`);
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not delete task."));
    } finally {
      setDeletingTaskId(null);
    }
  };

  const handleRefreshTaskTips = async (task: Record<string, unknown>) => {
    const id = String(task.id ?? "");
    if (!id || !api.suggestTodoCompletion) return;
    setLoadingTipsTaskId(id);
    setExpandedTaskIds((prev) => ({ ...prev, [id]: true }));
    try {
      const res = await api.suggestTodoCompletion({
        task_id: String(task.raw_id ?? id),
        title: String(task.title ?? ""),
        context: String(task.detail ?? ""),
        due: task.due ? String(task.due) : null,
        kind: String(task.source ?? "task") === "calendar_prep" ? "meeting" : "task",
      });
      if (Array.isArray(res?.suggestions)) {
        setLiveTipsMap((prev) => ({ ...prev, [id]: (res.suggestions as unknown[]).map(String) }));
      }
    } catch (err) {
      setErrorText(cleanUiError(err, "Could not refresh AI completion tips."));
    } finally {
      setLoadingTipsTaskId(null);
    }
  };

  const handleWorkTaskInChat = (task: Record<string, unknown>) => {
    const title = String(task.title ?? "this task").trim();
    const rawDetail = String(task.detail ?? "").trim();
    const cleanDetail = /^google\s+tasks?$/i.test(rawDetail) ? "" : rawDetail;
    const prompt =
      `Help me complete my task "${title}"${cleanDetail ? ` (${cleanDetail})` : ""} step by step. ` +
      `Find the best resources, guides, and tools I need, build a realistic action plan with milestones, and tell me the exact first step to start right now.`;
    try {
      window.sessionStorage.setItem("omnis_prefill_prompt", prompt);
    } catch {
      // ignore storage errors
    }
    navigate("/workspace");
  };

  const displayOwner = formatName(ownerName || "Siva");

  return (
    <motion.div
      className="omnis-page-container omnis-gws-page"
      data-testid="google-workspace-page"
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.34, ease: spatialEase }}
    >
      {/* Compact Header */}
      <div className="omnis-page-header" style={{ alignItems: "center", flexWrap: "wrap", gap: 14 }}>
        <div>
          <div className="eyebrow">GOOGLE WORKSPACE</div>
          <h1 className="omnis-page-title">Google Workspace</h1>
          <p className="omnis-gws-subtitle">
            {signedIn
              ? `${accountEmail || "Connected Account"} · Synced ${lastSynced}`
              : "Connect your Google account privately with least-privilege permissions and local encryption."}
          </p>
        </div>

        <div className="omnis-gws-header-controls">
          {signedIn && (
            <>
              <div className="omnis-tabs" role="tablist" aria-label="Google Workspace views" style={{ margin: 0 }}>
                {WORKSPACE_VIEWS.map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    aria-selected={view === tab.id}
                    className={`omnis-tab ${view === tab.id ? "active" : ""}`}
                    onClick={() => setView(tab.id)}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
              <button
                type="button"
                className="btn-gold"
                onClick={() => void handleSyncNow()}
                disabled={syncing || !online}
              >
                {syncing ? "Syncing…" : "↻ Sync"}
              </button>
            </>
          )}
          {!signedIn && (
            <span className={`pill-badge ${oneClickReady ? "gold" : ""}`}>
              <span className={`omnis-dot ${oneClickReady ? "is-gold" : ""}`} />
              {oneClickReady ? "Ready to Connect" : "Setup Needed"}
            </span>
          )}
        </div>
      </div>

      {notice && <div className="omnis-gws-banner is-info" role="status">{notice}</div>}
      {errorText && <div className="omnis-gws-banner is-danger" role="alert">{errorText}</div>}
      {!online && (
        <div className="omnis-gws-banner is-danger">
          Device is offline. Google Workspace sync requires an internet connection.
        </div>
      )}

      {/* Compact Sync Progress Strip */}
      <AnimatePresence>
        {syncing && (
          <motion.div
            className="glass-panel glass-panel-gold omnis-gws-sync-banner"
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.25, ease: spatialEase }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <OmnisCore size="dock" stateOverride="MEMORY_RETRIEVAL" decorative />
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 13.5, fontWeight: 560, color: "var(--gold-bright)" }}>
                  Synchronizing Google Workspace…
                </div>
                <div className="omnis-gws-sync-chips" style={{ marginTop: 6 }}>
                  {selectedServices.map((svcId, idx) => (
                    <span key={svcId} className={`pill-badge ${idx <= syncStageIndex ? "cyan" : ""}`}>
                      {idx < syncStageIndex ? "✓ " : ""}{svcId}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {loading && !dash ? (
        <div className="glass-panel" style={{ padding: 28 }}>
          <div className="omnis-muted">Loading Google Workspace…</div>
        </div>
      ) : !signedIn ? (
        /* =====================================================================
           PRE-CONNECTION ONBOARDING & TRUST SURFACE
           ===================================================================== */
        <div className="omnis-stack" data-testid="google-workspace-onboarding">
          <motion.div
            className="glass-panel glass-panel-gold omnis-gws-hero"
            variants={glassCardVariants}
            initial="hidden"
            animate="visible"
          >
            <div className="omnis-gws-hero-core">
              <OmnisCore size="mini" stateOverride={awaitingOAuth ? "AI_THINKING" : "IDLE"} decorative />
            </div>
            <div className="omnis-gws-hero-copy">
              <div className="eyebrow">PRIVATE GOOGLE WORKSPACE ACCESS</div>
              <h2>Connect Your Google Account in One Click</h2>
              <p>
                View your Gmail, Drive, Docs, Sheets, Forms, Calendar, and Tasks directly in OMNIS — encrypted locally via{" "}
                {encryptionLabel}, with zero automatic sending.
              </p>
              <div className="omnis-gws-actions-row" style={{ marginTop: 14 }}>
                <button
                  type="button"
                  data-testid="google-one-click-connect"
                  className="btn-gold"
                  style={{ padding: "10px 20px", fontSize: 13.5 }}
                  disabled={awaitingOAuth || !online}
                  onClick={() => void handleConnectGoogle(false)}
                >
                  {awaitingOAuth ? "Waiting for Browser Sign-In…" : "✦ Connect with Google"}
                </button>
                <span className="omnis-muted" style={{ fontSize: 12 }}>
                  {oneClickReady
                    ? "Opens official Google OAuth 2.0 loopback flow in your browser"
                    : "Open Advanced below to add your Google Cloud Desktop OAuth client"}
                </span>
              </div>
            </div>
          </motion.div>

          {/* Trust Guarantees */}
          <div className="omnis-grid-2" data-testid="google-trust-screen">
            <div className="glass-panel">
              <div className="eyebrow" style={{ color: "var(--cyan)" }}>WHAT OMNIS CAN ACCESS</div>
              <ul className="omnis-trust-list">
                <li><strong>Only the services you check below</strong> — unchecked services are never queried.</li>
                <li>Your recent emails, Drive files, Docs, Sheets, Forms, meetings, and tasks in one clean view.</li>
              </ul>
            </div>
            <div className="glass-panel">
              <div className="eyebrow" style={{ color: "var(--gold)" }}>WHAT OMNIS NEVER DOES</div>
              <ul className="omnis-trust-list">
                <li><strong>Never sends emails or edits files automatically</strong> — every write requires explicit approval.</li>
                <li><strong>Never stores plaintext tokens or cache</strong> — encrypted via {encryptionLabel}.</li>
              </ul>
            </div>
          </div>

          {/* 9-Service Permission Checklist */}
          <div className="glass-panel">
            <div className="omnis-gws-panel-head" style={{ marginBottom: 14 }}>
              <div>
                <div className="eyebrow">PERMISSION CHECKLIST</div>
                <div style={{ fontSize: 15, fontWeight: 540 }}>Choose Which Google Services to Connect</div>
              </div>
              <div className="omnis-gws-actions-row">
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
                  onClick={() => setSelectedServices(["gmail", "calendar", "drive", "docs", "sheets", "forms"])}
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
                  <div key={svc.id} className={`omnis-gws-perm-card ${checked ? "active" : ""}`}>
                    <label className="omnis-gws-perm-head">
                      <input type="checkbox" checked={checked} onChange={() => toggleService(svc.id)} />
                      <span className="omnis-gws-perm-title">{svc.label}</span>
                    </label>
                    <p className="omnis-gws-perm-desc">{svc.description}</p>
                    <div className="omnis-gws-perm-foot">
                      <span className="omnis-muted" style={{ fontSize: 11 }}>
                        {svc.supports_write ? (mode === "write" ? "Read + Approval Actions" : "Read-Only") : "Read-Only"}
                      </span>
                      {svc.supports_write && checked && (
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

          {/* Collapsed Advanced Custom Credentials */}
          <details className="glass-panel omnis-gws-advanced" open={!oneClickReady}>
            <summary>Advanced · Custom Google Cloud OAuth Credentials ({oneClickReady ? "Optional" : "2-Minute Free Setup"})</summary>
            {!oneClickReady && (
              <div className="omnis-brain-section" style={{ marginTop: 10, display: "grid", gap: 5, fontSize: 12.2, lineHeight: 1.55 }}>
                <strong style={{ color: "var(--gold-bright)" }}>Why bring your own free Google Cloud Desktop client?</strong>
                <span className="muted">
                  OMNIS runs 100% locally on your machine with zero central server. Creating your own free Desktop OAuth
                  client keeps your Google data strictly between you and Google — with zero 100-user cap:
                </span>
                <ol className="muted" style={{ margin: "2px 0 0", paddingLeft: 18, display: "grid", gap: 3 }}>
                  <li>
                    Open{" "}
                    <a
                      href="https://console.cloud.google.com/apis/credentials"
                      target="_blank"
                      rel="noopener noreferrer"
                      style={{ color: "var(--cyan)", textDecoration: "underline" }}
                    >
                      Google Cloud Console → APIs &amp; Services → Credentials ↗
                    </a>{" "}
                    and create a free <strong>Desktop app</strong> OAuth Client ID.
                  </li>
                  <li>Enable Gmail, Calendar, Drive, Docs, Sheets &amp; Tasks APIs in that project, then download the JSON.</li>
                  <li>Paste the JSON below and click <strong>Save Custom OAuth Credentials</strong> — then click <strong>Connect with Google</strong> above!</li>
                </ol>
              </div>
            )}
            <form onSubmit={(e) => void handleSaveCustomOAuth(e)} className="omnis-stack" style={{ marginTop: 12 }}>
              <textarea
                className="glass-input"
                rows={3}
                placeholder="Paste Google Cloud Desktop client_secret_*.json here..."
                value={clientSecretJson}
                onChange={(e) => setClientSecretJson(e.target.value)}
              />
              <div className="omnis-grid-2">
                <input
                  className="glass-input"
                  placeholder="Or OAuth Desktop Client ID"
                  value={customClientId}
                  onChange={(e) => setCustomClientId(e.target.value)}
                />
                <input
                  className="glass-input"
                  type="password"
                  placeholder="OAuth Client Secret (optional)"
                  value={customClientSecret}
                  onChange={(e) => setCustomClientSecret(e.target.value)}
                />
              </div>
              <div>
                <button type="submit" className="btn-gold">Save & Encrypt Credentials</button>
              </div>
            </form>
          </details>
        </div>
      ) : (
        /* =====================================================================
           CONNECTED GOOGLE WORKSPACE — CLEAN 3-VIEW DESIGN
           ===================================================================== */
        <div className="omnis-stack">
          {/* Pending Approvals Banner (only visible when an action truly needs approval) */}
          {awaitingActions.length > 0 && (
            <div className="glass-panel glass-panel-gold" style={{ padding: "14px 18px" }}>
              <div className="omnis-gws-panel-head" style={{ marginBottom: 10 }}>
                <div>
                  <div className="eyebrow" style={{ color: "var(--gold-bright)" }}>APPROVAL REQUIRED</div>
                  <div style={{ fontSize: 13.5, fontWeight: 540 }}>
                    {awaitingActions.length} external action(s) waiting for your confirmation
                  </div>
                </div>
              </div>
              <div className="omnis-list">
                {awaitingActions.map((act) => (
                  <div key={String(act.id)} className="omnis-list-row">
                    <div>
                      <div style={{ fontSize: 13.5, fontWeight: 540 }}>{String(act.title ?? act.action_type)}</div>
                      <div className="omnis-muted" style={{ fontSize: 11.5 }}>
                        {String(act.service ?? "google").toUpperCase()} · {String(act.action_type ?? "")}
                      </div>
                    </div>
                    <div className="omnis-gws-actions-row">
                      <button
                        type="button"
                        className="btn-gold"
                        onClick={() => void handleResolveApproval(String(act.id), true)}
                      >
                        ✓ Approve & Execute
                      </button>
                      <button
                        type="button"
                        className="btn-glass"
                        onClick={() => void handleResolveApproval(String(act.id), false)}
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* =================================================================
              VIEW 1: WORKSPACE (ALL-IN-ONE UNIFIED MAIL + DOCS + SCHEDULE/TASKS)
              ================================================================= */}
          {view === "workspace" && (
            <div className="omnis-stack" data-testid="google-unified-workspace">
              {/* Unified Search + Clean Summary Bar */}
              <div className="omnis-gws-toolbar">
                <input
                  className="glass-input omnis-gws-search"
                  placeholder="Search emails, docs, sheets, forms, meetings, or tasks…"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
                <div className="omnis-gws-quick-counts">
                  <span className="pill-badge cyan">{emailIntel.length} Emails{unreadCount > 0 ? ` · ${unreadCount} unread` : ""}</span>
                  <span className="pill-badge gold">{docIntel.length} Files</span>
                  {calIntel.length > 0 && <span className="pill-badge">{calIntel.length} Meetings</span>}
                  {unifiedTasks.length > 0 && <span className="pill-badge">{unifiedTasks.length} Tasks</span>}
                </div>
              </div>

              {/* Clean Full Email Reader Panel (opens inline when an email is clicked) */}
              <AnimatePresence>
                {readerEmailId && readerData && (
                  <motion.div
                    className="glass-panel omnis-gws-reader"
                    data-testid="google-email-reader"
                    initial={{ opacity: 0, y: -8 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -8 }}
                    transition={{ duration: 0.22, ease: spatialEase }}
                  >
                    <div className="omnis-gws-panel-head" style={{ alignItems: "flex-start", gap: 12 }}>
                      <div style={{ minWidth: 0 }}>
                        <div className="eyebrow" style={{ color: "var(--cyan)" }}>EMAIL READER</div>
                        <h3 className="omnis-gws-reader-subject">{String(readerData.subject ?? "(No Subject)")}</h3>
                        <div className="omnis-gws-reader-meta">
                          <span><strong>From:</strong> {String(readerData.sender ?? "")}</span>
                          {Boolean(readerData.to) && <span><strong>To:</strong> {String(readerData.to)}</span>}
                          {Boolean(readerData.date) && <span>{formatDateTime(readerData.date)}</span>}
                        </div>
                      </div>
                      <div className="omnis-gws-actions-row" style={{ flexShrink: 0 }}>
                        <button
                          type="button"
                          className="btn-gold"
                          disabled={replyLoading}
                          onClick={() => void handleOpenSmartReply(readerEmailId, "professional")}
                        >
                          {replyLoading ? "Drafting…" : "✦ Reply with OMNIS"}
                        </button>
                        {Boolean(readerData.unread) && (
                          <button
                            type="button"
                            className="btn-glass"
                            onClick={() => void handleMarkEmailRead(readerEmailId)}
                          >
                            Mark Read
                          </button>
                        )}
                        {Boolean(readerData.gmail_url) && (
                          <a
                            className="btn-glass"
                            href={String(readerData.gmail_url)}
                            target="_blank"
                            rel="noreferrer"
                          >
                            Gmail ↗
                          </a>
                        )}
                        <button
                          type="button"
                          className="btn-glass"
                          onClick={() => { setReaderEmailId(null); setReaderData(null); }}
                        >
                          Close
                        </button>
                      </div>
                    </div>

                    <div className="omnis-gws-reader-body">
                      {readerLoading ? (
                        <div className="omnis-muted">Loading full email content…</div>
                      ) : (
                        String(readerData.body ?? "No body text available.")
                      )}
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>

              {/* Clean Smart Reply Studio Panel (opens when user clicks ✦ Reply) */}
              <AnimatePresence>
                {replyTargetId && (
                  <motion.div
                    className="glass-panel glass-panel-gold omnis-gws-reply-studio"
                    data-testid="reply-with-omnis-studio"
                    initial={{ opacity: 0, y: -8 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -8 }}
                    transition={{ duration: 0.22, ease: spatialEase }}
                  >
                    <div className="omnis-gws-panel-head" style={{ flexWrap: "wrap", gap: 10 }}>
                      <div>
                        <div className="eyebrow" style={{ color: "var(--gold-bright)" }}>
                          REPLY WITH OMNIS · APPROVAL REQUIRED
                        </div>
                        <div style={{ fontSize: 14.5, fontWeight: 560 }}>
                          {replyData ? `To: ${String(replyData.to ?? "")}` : "Drafting reply…"}
                        </div>
                      </div>
                      <div className="omnis-gws-actions-row" style={{ flexWrap: "wrap" }}>
                        {REPLY_TONES.map((t) => (
                          <button
                            key={t.id}
                            type="button"
                            className={replyTone === t.id ? "btn-gold" : "btn-glass"}
                            onClick={() => void handleOpenSmartReply(replyTargetId, t.id, replyCustomHint)}
                            disabled={replyLoading}
                          >
                            {t.label}
                          </button>
                        ))}
                        <button
                          type="button"
                          className="btn-glass"
                          onClick={() => {
                            setReplyTargetId(null);
                            setReplyData(null);
                            if (awaitingActions.length === 0) setCoreState("IDLE");
                          }}
                        >
                          Close
                        </button>
                      </div>
                    </div>

                    {replyTone === "custom" && (
                      <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
                        <input
                          className="glass-input"
                          placeholder="Add guidance (e.g., ask for status update by tomorrow morning)…"
                          value={replyCustomHint}
                          onChange={(e) => setReplyCustomHint(e.target.value)}
                        />
                        <button
                          type="button"
                          className="btn-gold"
                          onClick={() => void handleOpenSmartReply(replyTargetId, "custom", replyCustomHint)}
                          disabled={replyLoading}
                        >
                          Regenerate
                        </button>
                      </div>
                    )}

                    {replyLoading ? (
                      <div className="omnis-muted" style={{ padding: "18px 0" }}>
                        Drafting a clean {replyTone} reply…
                      </div>
                    ) : replyData ? (
                      <div style={{ marginTop: 12, display: "grid", gap: 10 }}>
                        {/* Only show genuinely verified context sources as clean inline pills */}
                        {Array.isArray(replyData.context_used) && replyData.context_used.length > 0 && (
                          <div className="omnis-gws-context-strip">
                            <span className="omnis-muted" style={{ fontSize: 11.5 }}>Grounded in:</span>
                            {(replyData.context_used as { source: string; detail: string }[]).map((c, idx) => (
                              <span key={idx} className="pill-badge" title={c.detail}>
                                {c.source}: {c.detail.length > 46 ? `${c.detail.slice(0, 45)}…` : c.detail}
                              </span>
                            ))}
                          </div>
                        )}

                        <input
                          className="glass-input"
                          value={editSubject}
                          onChange={(e) => setEditSubject(e.target.value)}
                          placeholder="Subject"
                        />
                        <textarea
                          className="glass-input"
                          rows={6}
                          value={editBody}
                          onChange={(e) => setEditBody(e.target.value)}
                        />
                        <div className="omnis-gws-panel-head" style={{ flexWrap: "wrap", gap: 10 }}>
                          <div className="omnis-gws-actions-row">
                            <button
                              type="button"
                              className="btn-glass"
                              onClick={() => void handleCommitSmartReply("draft")}
                            >
                              Save as Gmail Draft
                            </button>
                            <button
                              type="button"
                              className="btn-gold"
                              onClick={() => void handleCommitSmartReply("queue_send")}
                            >
                              ✦ Queue Approval to Send
                            </button>
                          </div>
                          <span className="omnis-muted" style={{ fontSize: 11.5 }}>
                            OMNIS never sends without your final approval · {String(replyData.model_used ?? "")}
                          </span>
                        </div>
                      </div>
                    ) : null}
                  </motion.div>
                )}
              </AnimatePresence>

              {/* Pre-Meeting Brief Drawer (only when user opens Prep Brief on a meeting) */}
              <AnimatePresence>
                {meetingBrief && (
                  <motion.div
                    className="glass-panel glass-panel-gold"
                    initial={{ opacity: 0, y: -8 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -8 }}
                  >
                    <div className="omnis-gws-panel-head" style={{ marginBottom: 10 }}>
                      <div>
                        <div className="eyebrow" style={{ color: "var(--gold-bright)" }}>PRE-MEETING BRIEF</div>
                        <div style={{ fontSize: 15, fontWeight: 560 }}>
                          {String((meetingBrief.event as Record<string, unknown> | undefined)?.title ?? "Meeting")}
                        </div>
                      </div>
                      <button type="button" className="btn-glass" onClick={() => setMeetingBrief(null)}>Close</button>
                    </div>
                    <ul className="omnis-trust-list">
                      {((meetingBrief.talking_points as string[]) ?? []).map((pt, i) => <li key={i}>{pt}</li>)}
                    </ul>
                  </motion.div>
                )}
              </AnimatePresence>

              {/* MAIN 2-COLUMN UNIFIED WORKSPACE (INBOX + FILES/DOCS + SCHEDULE/TASKS) */}
              <div className="omnis-gws-unified-grid">
                {/* LEFT COLUMN: GMAIL INBOX */}
                <div className="glass-panel omnis-gws-panel" data-testid="google-inbox-panel">
                  <div className="omnis-gws-panel-head">
                    <div>
                      <div className="eyebrow" style={{ color: "var(--cyan)" }}>GMAIL</div>
                      <h2 className="omnis-gws-panel-title">Inbox ({filteredEmails.length})</h2>
                    </div>
                    <div className="omnis-seg-mini" role="group" aria-label="Filter emails">
                      {(["all", "unread", "action"] as MailFilterMode[]).map((mode) => (
                        <button
                          key={mode}
                          type="button"
                          className={mailFilter === mode ? "active" : ""}
                          onClick={() => setMailFilter(mode)}
                        >
                          {mode === "all" ? "All" : mode === "unread" ? `Unread (${unreadCount})` : "Action"}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="omnis-gws-scroll-list is-mail">
                    {filteredEmails.length === 0 ? (
                      <div className="omnis-gws-empty">
                        {searchQuery ? "No emails match your search." : "No synced inbox messages yet."}
                      </div>
                    ) : (
                      filteredEmails.map((em) => {
                        const id = String(em.id ?? "");
                        const unread = Boolean(em.unread);
                        const active = readerEmailId === id || replyTargetId === id;
                        const badge = actionableIntentBadge(String(em.intent ?? ""));
                        const proj = em.referenced_project as { name: string } | null;
                        const gmailUrl = `https://mail.google.com/mail/u/0/#inbox/${encodeURIComponent(id)}`;
                        return (
                          <div
                            key={id}
                            className={`omnis-mail-row ${unread ? "is-unread" : ""} ${active ? "is-selected" : ""}`}
                          >
                            <div
                              className="omnis-mail-main"
                              role="button"
                              tabIndex={0}
                              onClick={() => void handleReadEmail(em)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter" || e.key === " ") {
                                  e.preventDefault();
                                  void handleReadEmail(em);
                                }
                              }}
                            >
                              <div className="omnis-mail-top">
                                <div className="omnis-mail-sender">
                                  {unread && <span className="omnis-mail-dot" aria-label="Unread" />}
                                  <span>{String(em.sender_name ?? "Unknown Sender")}</span>
                                  {badge && <span className={`omnis-gws-tag ${badge.cls}`}>{badge.label}</span>}
                                  {proj && <span className="omnis-gws-tag is-gold">◆ {proj.name}</span>}
                                </div>
                                <span className="omnis-mail-date">{formatShortDate(em.date)}</span>
                              </div>
                              <div className="omnis-mail-subject">{String(em.subject ?? "(No Subject)")}</div>
                              {Boolean(em.summary) && (
                                <div className="omnis-mail-snippet">{String(em.summary)}</div>
                              )}
                            </div>

                            <div className="omnis-mail-actions">
                              <button
                                type="button"
                                className="omnis-btn-subtle"
                                onClick={() => void handleReadEmail(em)}
                              >
                                Read
                              </button>
                              <button
                                type="button"
                                className="omnis-btn-subtle is-gold"
                                disabled={replyLoading}
                                onClick={() => void handleOpenSmartReply(id, "professional")}
                              >
                                {replyLoading && replyTargetId === id ? "Drafting…" : "✦ Reply"}
                              </button>
                              <a
                                className="omnis-btn-subtle"
                                href={gmailUrl}
                                target="_blank"
                                rel="noreferrer"
                              >
                                Gmail ↗
                              </a>
                            </div>
                          </div>
                        );
                      })
                    )}
                  </div>
                </div>

                {/* RIGHT COLUMN: FILES & DOCS + SCHEDULE & TASKS */}
                <div className="omnis-gws-right-stack">
                  {/* PANEL A: DRIVE, DOCS, SHEETS, FORMS */}
                  <div className="glass-panel omnis-gws-panel" data-testid="google-files-panel">
                    <div className="omnis-gws-panel-head">
                      <div>
                        <div className="eyebrow" style={{ color: "var(--gold)" }}>DRIVE · DOCS · SHEETS · FORMS</div>
                        <h2 className="omnis-gws-panel-title">Files & Documents ({filteredDocs.length})</h2>
                      </div>
                      <button
                        type="button"
                        className="btn-glass"
                        style={{ padding: "5px 10px", fontSize: 11.5 }}
                        onClick={() => setShowNewDoc((v) => !v)}
                      >
                        {showNewDoc ? "Cancel" : "+ New Doc"}
                      </button>
                    </div>

                    {/* Optional Quick Doc Form */}
                    {showNewDoc && (
                      <div className="omnis-gws-inline-form">
                        <input
                          className="glass-input"
                          placeholder="New Google Doc title…"
                          value={propDocTitle}
                          onChange={(e) => setPropDocTitle(e.target.value)}
                        />
                        <textarea
                          className="glass-input"
                          rows={2}
                          placeholder="Initial content (optional)…"
                          value={propDocContent}
                          onChange={(e) => setPropDocContent(e.target.value)}
                        />
                        <button
                          type="button"
                          className="btn-gold"
                          disabled={!propDocTitle.trim()}
                          onClick={() => {
                            void handleProposeAction("drive", "drive.create_doc", `Create Google Doc: ${propDocTitle}`, {
                              title: propDocTitle,
                              content: propDocContent,
                            });
                            setPropDocTitle("");
                            setPropDocContent("");
                            setShowNewDoc(false);
                          }}
                        >
                          Queue Doc Creation (Approval)
                        </button>
                      </div>
                    )}

                    {/* Clean Type Filter Pills */}
                    <div className="omnis-gws-filter-pills">
                      {(
                        [
                          ["all", `All (${fileCounts.all})`],
                          ["Google Doc", `Docs (${fileCounts.docs})`],
                          ["Google Sheet", `Sheets (${fileCounts.sheets})`],
                          ["Google Form", `Forms (${fileCounts.forms})`],
                          ["other", `Other (${fileCounts.other})`],
                        ] as [FileFilterMode, string][]
                      ).map(([key, label]) => (
                        <button
                          key={key}
                          type="button"
                          className={`omnis-gws-filter-chip ${fileFilter === key ? "active" : ""}`}
                          onClick={() => setFileFilter(key)}
                        >
                          {label}
                        </button>
                      ))}
                    </div>

                    <div className="omnis-gws-scroll-list is-files">
                      {filteredDocs.length === 0 ? (
                        <div className="omnis-gws-empty">
                          {searchQuery ? "No files match your search." : "No files in this category."}
                        </div>
                      ) : (
                        filteredDocs.map((doc) => {
                          const id = String(doc.id ?? "");
                          const title = String(doc.title ?? "Untitled");
                          const kind = String(doc.kind ?? "Drive File");
                          const badge = fileBadge(kind, title);
                          const webLink = String(doc.web_link ?? "");
                          const tabs = Array.isArray(doc.sheet_tabs) ? (doc.sheet_tabs as string[]) : [];
                          const formM = doc.form_metrics as { question_count?: number; response_count?: number } | null;
                          const modLabel = formatShortDate(doc.modified_at);
                          const detailLine = formM
                            ? `${formM.question_count ?? 0} questions · ${formM.response_count ?? 0} responses`
                            : tabs.length > 0
                              ? `${tabs.length} tab${tabs.length === 1 ? "" : "s"}${modLabel ? ` · Updated ${modLabel}` : ""}`
                              : modLabel
                                ? `${kind} · Updated ${modLabel}`
                                : kind;
                          return (
                            <div key={`${String(doc.service)}-${id}`} className="omnis-file-row">
                              <span className={`omnis-file-badge ${badge.cls}`}>{badge.label}</span>
                              <div className="omnis-file-info">
                                <div className="omnis-file-title" title={title}>{title}</div>
                                <div className="omnis-file-meta">{detailLine}</div>
                              </div>
                              {webLink ? (
                                <a
                                  className="omnis-btn-subtle"
                                  href={webLink}
                                  target="_blank"
                                  rel="noreferrer"
                                >
                                  Open ↗
                                </a>
                              ) : (
                                <span className="omnis-muted" style={{ fontSize: 11 }}>Synced</span>
                              )}
                            </div>
                          );
                        })
                      )}
                    </div>
                  </div>

                  {/* PANEL B: SCHEDULE & TASKS */}
                  <div className="glass-panel omnis-gws-panel">
                    <div className="omnis-gws-panel-head">
                      <div>
                        <div className="eyebrow">CALENDAR · MEET · TASKS</div>
                        <h2 className="omnis-gws-panel-title">Schedule & Tasks</h2>
                      </div>
                      <div className="omnis-gws-actions-row" style={{ gap: 6 }}>
                        <button
                          type="button"
                          className="btn-glass"
                          style={{ padding: "5px 10px", fontSize: 11.5 }}
                          onClick={() => { setShowNewEvent((v) => !v); setShowNewTask(false); }}
                        >
                          {showNewEvent ? "Cancel" : "+ Event"}
                        </button>
                        <button
                          type="button"
                          className="btn-glass"
                          style={{ padding: "5px 10px", fontSize: 11.5 }}
                          onClick={() => { setShowNewTask((v) => !v); setShowNewEvent(false); }}
                        >
                          {showNewTask ? "Cancel" : "+ Task"}
                        </button>
                      </div>
                    </div>

                    {showNewEvent && (
                      <div className="omnis-gws-inline-form">
                        <input
                          className="glass-input"
                          placeholder="Meeting title…"
                          value={propEventTitle}
                          onChange={(e) => setPropEventTitle(e.target.value)}
                        />
                        <input
                          className="glass-input"
                          type="datetime-local"
                          value={propEventStart}
                          onChange={(e) => setPropEventStart(e.target.value)}
                        />
                        <button
                          type="button"
                          className="btn-gold"
                          disabled={!propEventTitle.trim() || !propEventStart}
                          onClick={() => {
                            const parsed = new Date(propEventStart);
                            if (Number.isNaN(parsed.getTime())) {
                              setErrorText("Please pick a valid meeting date and time.");
                              return;
                            }
                            void handleProposeAction("calendar", "calendar.create_event", `Schedule: ${propEventTitle.trim()}`, {
                              title: propEventTitle.trim(),
                              scheduled_at: parsed.toISOString(),
                              duration_minutes: 45,
                            });
                            setPropEventTitle("");
                            setShowNewEvent(false);
                          }}
                        >
                          Queue Event (Approval)
                        </button>
                      </div>
                    )}

                    {showNewTask && (
                      <div className="omnis-gws-inline-form">
                        <input
                          className="glass-input"
                          placeholder="New Google Task…"
                          value={propTaskTitle}
                          onChange={(e) => setPropTaskTitle(e.target.value)}
                        />
                        <button
                          type="button"
                          className="btn-gold"
                          disabled={!propTaskTitle.trim()}
                          onClick={() => {
                            void handleProposeAction("tasks", "tasks.create", `Add Task: ${propTaskTitle}`, {
                              title: propTaskTitle,
                            });
                            setPropTaskTitle("");
                            setShowNewTask(false);
                          }}
                        >
                          Queue Task (Approval)
                        </button>
                      </div>
                    )}

                    {/* Meetings Subsection */}
                    <div className="omnis-gws-subblock">
                      <div className="omnis-gws-sublabel">Upcoming Meetings ({filteredMeetings.length})</div>
                      {filteredMeetings.length === 0 ? (
                        <div className="omnis-muted" style={{ fontSize: 12.5 }}>No upcoming meetings scheduled.</div>
                      ) : (
                        <div className="omnis-list" style={{ gap: 8 }}>
                          {filteredMeetings.slice(0, 6).map((ev) => (
                            <div key={String(ev.id)} className="omnis-file-row">
                              <div className="omnis-file-info">
                                <div className="omnis-file-title">
                                  {String(ev.title ?? "Meeting")}
                                  {Boolean(ev.has_conflict) && (
                                    <span className="omnis-gws-tag is-gold" style={{ marginLeft: 8 }}>Overlap</span>
                                  )}
                                </div>
                                <div className="omnis-file-meta">
                                  {formatDateTime(ev.scheduled_at)}
                                  {Boolean(ev.location) ? ` · ${String(ev.location)}` : ""}
                                </div>
                              </div>
                              <div className="omnis-gws-actions-row" style={{ gap: 6 }}>
                                {Boolean(ev.meet_link) && (
                                  <a className="omnis-btn-subtle is-cyan" href={String(ev.meet_link)} target="_blank" rel="noreferrer">
                                    Meet ↗
                                  </a>
                                )}
                                <button
                                  type="button"
                                  className="omnis-btn-subtle is-gold"
                                  disabled={briefLoadingId === String(ev.id)}
                                  onClick={() => void handleLoadBrief(String(ev.id))}
                                >
                                  {briefLoadingId === String(ev.id) ? "…" : "Brief"}
                                </button>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>

                    {/* Mail -> To-Do Approval Proposals (Strictly Approval-Gated) */}
                    {mailTodoProposals.length > 0 && (
                      <div
                        className="omnis-gws-subblock"
                        style={{
                          marginTop: 14,
                          padding: "10px 12px",
                          borderRadius: 12,
                          border: "1px solid rgba(216, 184, 99, 0.34)",
                          background: "linear-gradient(135deg, rgba(216,184,99,0.08), rgba(14,17,24,0.72))",
                        }}
                      >
                        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, marginBottom: 8 }}>
                          <div className="omnis-gws-sublabel" style={{ color: "var(--gold-bright)", marginBottom: 0 }}>
                            ✦ Mail → To-Do Proposals ({mailTodoProposals.length} awaiting approval)
                          </div>
                          <span style={{ fontSize: 10.5, color: "rgba(230,236,248,0.62)" }}>
                            Only created if you approve
                          </span>
                        </div>
                        <div className="omnis-list" style={{ gap: 8 }}>
                          {mailTodoProposals.slice(0, 5).map((p) => {
                            const emailId = String(p.email_id ?? "");
                            const busy = busyProposalId === emailId;
                            return (
                              <div
                                key={String(p.id)}
                                style={{
                                  padding: "9px 10px",
                                  borderRadius: 10,
                                  border: "1px solid rgba(255,255,255,0.08)",
                                  background: "rgba(9, 12, 18, 0.65)",
                                  display: "flex",
                                  flexDirection: "column",
                                  gap: 6,
                                }}
                              >
                                <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 8 }}>
                                  <div style={{ minWidth: 0 }}>
                                    <div style={{ fontSize: 12.5, fontWeight: 560, color: "#f4f6fa", lineHeight: 1.3 }}>
                                      {String(p.title ?? "Email Action Item")}
                                    </div>
                                    <div style={{ fontSize: 11, color: "rgba(220,230,245,0.66)", marginTop: 2 }}>
                                      {String(p.sender ?? "Sender")} · <span style={{ color: "var(--gold-bright)" }}>{String(p.reason ?? "Actionable mail")}</span>
                                      {p.due ? ` · Due ${String(p.due)}` : ""}
                                    </div>
                                  </div>
                                </div>
                                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                                  <button
                                    type="button"
                                    className="btn-gold"
                                    style={{ padding: "5px 11px", fontSize: 11.5 }}
                                    disabled={busy}
                                    onClick={() => void handleApproveMailProposal(p)}
                                  >
                                    {busy ? "Adding…" : "✓ Approve & Create To-Do"}
                                  </button>
                                  <button
                                    type="button"
                                    className="btn-glass"
                                    style={{ padding: "5px 10px", fontSize: 11.5 }}
                                    disabled={busy}
                                    onClick={() => void handleDismissMailProposal(emailId)}
                                  >
                                    ✕ Dismiss
                                  </button>
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    )}

                    {/* Tasks Subsection */}
                    <div className="omnis-gws-subblock" style={{ marginTop: 14 }}>
                      <div className="omnis-gws-sublabel">Open Tasks ({filteredTasks.filter((t) => t.status !== "completed").length})</div>
                      {filteredTasks.length === 0 ? (
                        <div className="omnis-muted" style={{ fontSize: 12.5 }}>All clear — no open tasks.</div>
                      ) : (
                        <div className="omnis-list" style={{ gap: 8 }}>
                          {filteredTasks.slice(0, 12).map((t) => {
                            const tid = String(t.id ?? "");
                            const done = String(t.status) === "completed";
                            const isGTask = String(t.source) === "google_tasks" && Boolean(t.raw_id);
                            const canDelete = isGTask || String(t.source) === "omnis_task";
                            const tips = liveTipsMap[tid] ?? (Array.isArray(t.suggestions) ? t.suggestions.map(String) : []);
                            const expanded = Boolean(expandedTaskIds[tid]);
                            const isDeleting = deletingTaskId === tid;
                            const isLoadingTips = loadingTipsTaskId === tid;
                            return (
                              <div
                                key={tid}
                                style={{
                                  padding: "8px 10px",
                                  borderRadius: 10,
                                  border: "1px solid rgba(255,255,255,0.07)",
                                  background: "rgba(12, 15, 22, 0.52)",
                                }}
                              >
                                <div className="omnis-file-row" style={{ padding: 0, border: "none", background: "transparent" }}>
                                  {isGTask ? (
                                    <input
                                      type="checkbox"
                                      checked={done}
                                      onChange={() => void handleToggleGoogleTask(String(t.raw_id), done)}
                                    />
                                  ) : (
                                    <span className="omnis-dot is-gold" />
                                  )}
                                  <div className="omnis-file-info">
                                    <div
                                      className="omnis-file-title"
                                      style={{
                                        textDecoration: done ? "line-through" : "none",
                                        opacity: done ? 0.6 : 1,
                                      }}
                                    >
                                      {String(t.title ?? "Task")}
                                    </div>
                                    <div className="omnis-file-meta">
                                      {String(t.source_label ?? "Task")}{t.due ? ` · Due ${formatShortDate(t.due)}` : ""}
                                    </div>
                                  </div>
                                  <div style={{ display: "flex", alignItems: "center", gap: 6, flexShrink: 0 }}>
                                    <button
                                      type="button"
                                      className="btn-glass"
                                      style={{
                                        padding: "4px 10px",
                                        fontSize: 11,
                                        borderColor: expanded ? "rgba(56, 232, 255, 0.42)" : undefined,
                                        color: expanded ? "var(--cyan)" : undefined,
                                      }}
                                      title="How to complete this task"
                                      onClick={() => setExpandedTaskIds((prev) => ({ ...prev, [tid]: !prev[tid] }))}
                                    >
                                      {expanded ? "Hide Plan" : "✦ How to Complete"}
                                    </button>
                                    {canDelete && (
                                      <button
                                        type="button"
                                        className="btn-glass"
                                        style={{
                                          padding: "4px 9px",
                                          fontSize: 11,
                                          color: "#f87171",
                                          borderColor: "rgba(248, 113, 113, 0.28)",
                                          background: "rgba(248, 113, 113, 0.08)",
                                        }}
                                        title="Delete task"
                                        disabled={isDeleting}
                                        onClick={() => void handleDeleteTodoTask(t)}
                                      >
                                        {isDeleting ? "…" : "Delete"}
                                      </button>
                                    )}
                                  </div>
                                </div>
                                {expanded && (
                                  <div
                                    style={{
                                      marginTop: 8,
                                      paddingTop: 8,
                                      borderTop: "1px solid rgba(56,232,255,0.14)",
                                      fontSize: 11.5,
                                      color: "rgba(228,236,248,0.84)",
                                      display: "flex",
                                      flexDirection: "column",
                                      gap: 5,
                                    }}
                                  >
                                    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
                                      <span style={{ fontSize: 10.5, letterSpacing: "0.06em", textTransform: "uppercase", color: "var(--cyan)" }}>
                                        OMNIS Completion Plan
                                      </span>
                                      <div style={{ display: "flex", gap: 6 }}>
                                        <button
                                          type="button"
                                          className="btn-glass"
                                          style={{ padding: "3px 9px", fontSize: 10.5 }}
                                          disabled={isLoadingTips}
                                          onClick={() => void handleRefreshTaskTips(t)}
                                        >
                                          {isLoadingTips ? "Thinking…" : "↻ AI Suggestions"}
                                        </button>
                                        <button
                                          type="button"
                                          className="btn-gold"
                                          style={{ padding: "3px 10px", fontSize: 10.5 }}
                                          onClick={() => handleWorkTaskInChat(t)}
                                        >
                                          Work in Chat →
                                        </button>
                                      </div>
                                    </div>
                                    {tips.length > 0 ? (
                                      <ol style={{ margin: 0, paddingLeft: 16, display: "flex", flexDirection: "column", gap: 3 }}>
                                        {tips.map((tip, idx) => (
                                          <li key={idx} style={{ lineHeight: 1.4 }}>{tip}</li>
                                        ))}
                                      </ol>
                                    ) : (
                                      <div className="omnis-muted">Click "↻ AI Suggestions" to generate tailored steps.</div>
                                    )}
                                  </div>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* =================================================================
              VIEW 2: INSIGHTS & HEALTH
              ================================================================= */}
          {view === "insights" && (
            <div className="omnis-stack">
              <div className="omnis-grid-2">
                {/* Daily Executive Summary */}
                <div className="glass-panel glass-panel-gold">
                  <div className="eyebrow" style={{ color: "var(--gold-bright)" }}>DAILY SUMMARY</div>
                  <h2 style={{ margin: "4px 0 12px", fontSize: 20, fontWeight: 520 }}>
                    {timeOfDayGreeting()}, {displayOwner}.
                  </h2>
                  <div className="omnis-briefing-bullets">
                    {execLines.length > 0 ? execLines.map((line, i) => (
                      <div key={i} className="omnis-briefing-line">
                        <span className={`omnis-dot ${line.tone === "gold" ? "is-gold" : line.tone === "cyan" ? "is-cyan" : "is-emerald"}`} />
                        <span>{line.text}</span>
                      </div>
                    )) : (
                      <div className="omnis-muted">Your Workspace is calm and up to date.</div>
                    )}
                  </div>
                </div>

                {/* Compact Living Workspace Constellation */}
                <div className="glass-panel omnis-gws-constellation-card">
                  <div className="eyebrow" style={{ color: "var(--cyan)" }}>CONNECTED SERVICES</div>
                  <div className="omnis-gws-constellation">
                    <svg className="omnis-gws-constellation-svg" viewBox="0 0 420 220" preserveAspectRatio="none">
                      <line x1="210" y1="110" x2="72" y2="48" stroke="rgba(56,232,255,0.34)" strokeWidth="1.2" strokeDasharray="3 4" />
                      <line x1="210" y1="110" x2="348" y2="48" stroke="rgba(216,184,99,0.42)" strokeWidth="1.2" strokeDasharray="3 4" />
                      <line x1="210" y1="110" x2="58" y2="122" stroke="rgba(56,232,255,0.32)" strokeWidth="1.2" strokeDasharray="3 4" />
                      <line x1="210" y1="110" x2="362" y2="122" stroke="rgba(216,184,99,0.38)" strokeWidth="1.2" strokeDasharray="3 4" />
                      <line x1="210" y1="110" x2="96" y2="184" stroke="rgba(216,184,99,0.32)" strokeWidth="1.2" strokeDasharray="3 4" />
                      <line x1="210" y1="110" x2="324" y2="184" stroke="rgba(56,232,255,0.34)" strokeWidth="1.2" strokeDasharray="3 4" />
                    </svg>
                    <div className="omnis-gws-constellation-core">
                      <OmnisCore size="mini" stateOverride={awaitingActions.length > 0 ? "AWAITING_APPROVAL" : "IDLE"} decorative />
                    </div>
                    <button type="button" className="omnis-const-node pos-tl" onClick={() => setView("workspace")}>
                      <strong>Gmail</strong>
                      <span>{emailIntel.length} synced</span>
                    </button>
                    <button type="button" className="omnis-const-node pos-tr" onClick={() => setView("workspace")}>
                      <strong>Calendar</strong>
                      <span>{calIntel.length} upcoming</span>
                    </button>
                    <button type="button" className="omnis-const-node pos-ml" onClick={() => { setFileFilter("Google Doc"); setView("workspace"); }}>
                      <strong>Drive & Docs</strong>
                      <span>{fileCounts.docs} docs · {fileCounts.all} total</span>
                    </button>
                    <button type="button" className="omnis-const-node pos-mr" onClick={() => { setFileFilter("Google Sheet"); setView("workspace"); }}>
                      <strong>Sheets & Forms</strong>
                      <span>{fileCounts.sheets} sheets · {fileCounts.forms} forms</span>
                    </button>
                    <button type="button" className="omnis-const-node pos-bl" onClick={() => setView("workspace")}>
                      <strong>Tasks</strong>
                      <span>{unifiedTasks.length} open</span>
                    </button>
                    <button type="button" className="omnis-const-node pos-br" onClick={() => setView("security")}>
                      <strong>Security</strong>
                      <span>DPAPI Encrypted</span>
                    </button>
                  </div>
                </div>
              </div>

              {/* Workspace Health Metrics */}
              <div className="omnis-kpi-grid" data-testid="workspace-health-panel">
                <div className="glass-panel">
                  <div className="eyebrow">OVERALL HEALTH</div>
                  <div className="omnis-kpi-value">{Number(health.overall_score ?? 92)}%</div>
                  <div className="omnis-health-bar"><span style={{ width: `${Number(health.overall_score ?? 92)}%` }} /></div>
                </div>
                <div className="glass-panel">
                  <div className="eyebrow">INBOX HEALTH</div>
                  <div className="omnis-kpi-value">{Number(health.inbox_health ?? 90)}%</div>
                  <div className="omnis-health-bar cyan"><span style={{ width: `${Number(health.inbox_health ?? 90)}%` }} /></div>
                </div>
                <div className="glass-panel">
                  <div className="eyebrow">MEETING LOAD</div>
                  <div className="omnis-kpi-value" style={{ textTransform: "capitalize" }}>{String(health.meeting_load ?? "light")}</div>
                  <div className="omnis-muted" style={{ fontSize: 12 }}>{calIntel.length} upcoming</div>
                </div>
                <div className="glass-panel">
                  <div className="eyebrow">TOKEN HEALTH</div>
                  <div className="omnis-kpi-value" style={{ fontSize: 18 }}>
                    {String(health.token_health ?? "valid") === "valid" ? "Healthy (DPAPI)" : String(health.token_health ?? "Healthy")}
                  </div>
                  <div className="omnis-muted" style={{ fontSize: 12 }}>Auto-refresh enabled</div>
                </div>
              </div>

              {/* Approval-Gated Memory Suggestions (only truly high-signal items) */}
              <div className="glass-panel" data-testid="google-memory-candidates">
                <div className="eyebrow" style={{ color: "var(--gold)" }}>OPTIONAL SECOND BRAIN SUGGESTIONS</div>
                <div style={{ fontSize: 15, fontWeight: 540, marginBottom: 4 }}>High-Signal Commitments & Decisions</div>
                <p className="omnis-muted" style={{ fontSize: 12.5, margin: "0 0 12px" }}>
                  OMNIS never saves your personal emails or files into Memory automatically. Only high-signal commitments or project-linked items appear here for your optional approval.
                </p>
                {memoryCandidates.length === 0 ? (
                  <div className="omnis-muted" style={{ fontSize: 12.5 }}>
                    No new memory suggestions right now — your personal inbox and unrelated files stay cleanly separate.
                  </div>
                ) : (
                  <div className="omnis-list">
                    {memoryCandidates.map((cand) => (
                      <div key={String(cand.id)} className="omnis-list-row" style={{ alignItems: "flex-start" }}>
                        <div style={{ flex: 1 }}>
                          <div style={{ fontSize: 13.5, fontWeight: 540 }}>{String(cand.title ?? "")}</div>
                          <div className="omnis-muted" style={{ fontSize: 12, marginTop: 2 }}>{String(cand.content ?? "")}</div>
                        </div>
                        <div className="omnis-gws-actions-row">
                          <button type="button" className="btn-gold" onClick={() => void handleApproveMemory(cand)}>
                            Save to Memory
                          </button>
                          <button type="button" className="btn-glass" onClick={() => void handleDismissMemory(String(cand.id))}>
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

          {/* =================================================================
              VIEW 3: PERMISSIONS & SECURITY
              ================================================================= */}
          {view === "security" && (
            <div className="omnis-stack">
              <div className="omnis-grid-2">
                <div className="glass-panel glass-panel-gold">
                  <div className="eyebrow" style={{ color: "var(--gold)" }}>PRIVACY & ENCRYPTION</div>
                  <div style={{ fontSize: 16, fontWeight: 540, marginBottom: 10 }}>{encryptionLabel}</div>
                  <div className="omnis-gws-trust-pills">
                    <span>✓ OAuth Tokens Encrypted</span>
                    <span>✓ Local Cache Encrypted</span>
                    <span>✓ Zero Auto-Send</span>
                    <span>✓ Prompt-Injection Firewall</span>
                  </div>
                  <div style={{ marginTop: 12, display: "flex", flexWrap: "wrap", gap: 6 }}>
                    {grantedScopes.map((sc) => (
                      <span key={sc} className="pill-badge">{shortScope(sc)}</span>
                    ))}
                  </div>
                </div>

                <div className="glass-panel">
                  <div className="eyebrow">ACCOUNT & SESSION CONTROLS</div>
                  <div className="omnis-list" style={{ marginTop: 10 }}>
                    {accounts.map((acc) => (
                      <div key={String(acc.account_email)} className="omnis-list-row">
                        <div>
                          <div style={{ fontSize: 13.5, fontWeight: 540 }}>{String(acc.account_email)}</div>
                          <div className="omnis-muted" style={{ fontSize: 11.5 }}>{acc.is_active ? "Active Session" : "Encrypted Vault"}</div>
                        </div>
                        {!acc.is_active && (
                          <button type="button" className="btn-glass" onClick={() => void handleSwitchAccount(String(acc.account_email))}>
                            Switch
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                  <div className="omnis-gws-actions-row" style={{ marginTop: 12, flexWrap: "wrap" }}>
                    <button type="button" className="btn-gold" onClick={() => void handleConnectGoogle(true)}>
                      + Add Account
                    </button>
                    <button type="button" className="btn-glass" onClick={() => void handleTogglePause()}>
                      {syncPaused ? "Resume Sync" : "Pause Sync"}
                    </button>
                    <button type="button" className="btn-glass" onClick={() => void handlePurgeCache()}>
                      Clear Cache
                    </button>
                    <button
                      type="button"
                      className="btn-danger-dim"
                      data-testid="google-revoke-access-btn"
                      onClick={() => setConfirmRevoke((v) => !v)}
                    >
                      Revoke Access
                    </button>
                  </div>
                  {confirmRevoke && (
                    <div className="omnis-gws-revoke-confirm" role="alertdialog" aria-label="Confirm revoke Google access">
                      <div style={{ fontSize: 12.5, color: "#fecaca", lineHeight: 1.45 }}>
                        <strong>Revoke Google Access &amp; Delete Local Data?</strong> This revokes your OAuth token with Google and permanently deletes all locally cached emails, docs, and session tokens from OMNIS.
                      </div>
                      <div className="omnis-gws-actions-row" style={{ marginTop: 10 }}>
                        <button
                          type="button"
                          className="btn-danger-dim is-solid"
                          onClick={() => {
                            setConfirmRevoke(false);
                            void handleDisconnect(true);
                          }}
                        >
                          Confirm Revoke &amp; Delete Data
                        </button>
                        <button type="button" className="btn-glass" onClick={() => setConfirmRevoke(false)}>
                          Cancel
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              </div>

              {/* Granular Service Scopes */}
              <div className="glass-panel">
                <div className="omnis-gws-panel-head" style={{ marginBottom: 12 }}>
                  <div>
                    <div className="eyebrow">ENABLED SERVICES & SYNC BOUNDARIES</div>
                    <div style={{ fontSize: 15, fontWeight: 540 }}>Control Exactly What OMNIS Syncs</div>
                  </div>
                  <div className="omnis-gws-actions-row">
                    <button type="button" className="btn-glass" onClick={() => void handleSavePermissions()}>Save Preferences</button>
                    <button type="button" className="btn-gold" onClick={() => void handleConnectGoogle(false)}>
                      Re-Authorize Scopes
                    </button>
                  </div>
                </div>

                <div className="omnis-grid-3" style={{ marginBottom: 14 }}>
                  <label className="omnis-field">
                    <span>Sync Window</span>
                    <select className="glass-input" value={syncWindowDays} onChange={(e) => setSyncWindowDays(Number(e.target.value))}>
                      <option value={7}>Last 7 days</option>
                      <option value={30}>Last 30 days</option>
                      <option value={90}>Last 90 days</option>
                    </select>
                  </label>
                  <label className="omnis-field" style={{ justifyContent: "flex-end" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <input type="checkbox" checked={ignorePromotions} onChange={(e) => setIgnorePromotions(e.target.checked)} />
                      <span>Filter Gmail Promotions & Social</span>
                    </div>
                  </label>
                  <label className="omnis-field" style={{ justifyContent: "flex-end" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <input type="checkbox" checked={briefingEnabled} onChange={(e) => setBriefingEnabled(e.target.checked)} />
                      <span>Show Workspace Summary on Home</span>
                    </div>
                  </label>
                </div>

                <div className="omnis-gws-perm-grid" data-testid="google-permission-checklist">
                  {catalog.map((svc) => {
                    const checked = selectedServices.includes(svc.id);
                    const mode = accessModes[svc.id] ?? "read";
                    return (
                      <div key={svc.id} className={`omnis-gws-perm-card ${checked ? "active" : ""}`}>
                        <label className="omnis-gws-perm-head">
                          <input type="checkbox" checked={checked} onChange={() => toggleService(svc.id)} />
                          <span className="omnis-gws-perm-title">{svc.label}</span>
                        </label>
                        <div className="omnis-gws-perm-foot">
                          <span className="omnis-muted" style={{ fontSize: 11 }}>
                            {svc.supports_write ? (mode === "write" ? "Read + Approval" : "Read-Only") : "Read-Only"}
                          </span>
                          {svc.supports_write && checked && (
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

              {/* Security Audit Log */}
              <div className="glass-panel">
                <div className="eyebrow">SECURITY AUDIT LOG</div>
                <div className="omnis-list" style={{ marginTop: 10 }}>
                  {auditLog.length === 0 ? (
                    <div className="omnis-muted" style={{ fontSize: 12.5 }}>No audit events recorded yet.</div>
                  ) : (
                    auditLog.slice(0, 15).map((row) => (
                      <div key={String(row.id)} className="omnis-list-row">
                        <div>
                          <div style={{ fontSize: 13 }}>
                            <strong>{String(row.service).toUpperCase()}</strong> · {String(row.action)}
                          </div>
                          <div className="omnis-muted" style={{ fontSize: 11.5 }}>{String(row.detail ?? "")}</div>
                        </div>
                        <span className="omnis-muted" style={{ fontSize: 11 }}>{formatDateTime(row.created_at)}</span>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </motion.div>
  );
}
