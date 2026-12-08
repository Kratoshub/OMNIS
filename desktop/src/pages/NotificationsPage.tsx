import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, apiBaseUrl } from "../api/client";
import { EmptyState, PageHeader, StatCard } from "../components/Shell";

type Rec = Record<string, unknown>;
const asRec = (v: unknown): Rec => (v && typeof v === "object" && !Array.isArray(v) ? (v as Rec) : {});
const asArr = (v: unknown): Rec[] => (Array.isArray(v) ? v.map(asRec) : []);

const CATEGORIES = [
  ["all", "All"],
  ["execution", "Execution"],
  ["projects", "Projects"],
  ["approvals", "Approvals"],
  ["tasks", "Tasks"],
  ["memory", "Memory"],
  ["repository_changes", "Repository Changes"],
  ["system_health", "System Health"],
  ["missions", "Missions"],
] as const;

export function NotificationsPage() {
  const [selectedCategory, setSelectedCategory] = useState<string>("all");
  const [notifications, setNotifications] = useState<Rec[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [unreadCount, setUnreadCount] = useState(0);
  const [totalActive, setTotalActive] = useState(0);

  const load = async (cat = selectedCategory) => {
    try {
      const hub = await api.notificationHub?.(cat);
      if (hub && typeof hub === "object") {
        const rec = asRec(hub);
        setNotifications(asArr(rec.notifications));
        setUnreadCount(Number(rec.unread_count ?? 0));
        setTotalActive(Number(rec.total_active ?? 0));
        setCounts((rec.counts_by_category as Record<string, number>) ?? {});
      }
    } catch {
      /* ignore transient error */
    }
  };

  useEffect(() => {
    void load(selectedCategory);
  }, [selectedCategory]);

  useEffect(() => {
    if (typeof EventSource === "undefined") return;
    const es = new EventSource(`${apiBaseUrl}/events/stream`);
    es.onmessage = (ev) => {
      try {
        const parsed = JSON.parse(ev.data) as { type?: string };
        if (parsed.type?.startsWith("notification.") || parsed.type?.startsWith("workflow.")) {
          void load(selectedCategory);
        }
      } catch {
        /* ignore */
      }
    };
    return () => es.close();
  }, [selectedCategory]);

  const onMarkRead = async (id: string) => {
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
    setUnreadCount((c) => Math.max(0, c - 1));
    await api.markNotificationRead?.(id);
    await load(selectedCategory);
  };

  const onDismiss = async (id: string) => {
    setNotifications((prev) => prev.filter((n) => n.id !== id));
    await api.dismissNotification?.(id);
    await load(selectedCategory);
  };

  const onSnooze = async (id: string) => {
    setNotifications((prev) => prev.filter((n) => n.id !== id));
    await api.snoozeNotification?.(id, 60);
    await load(selectedCategory);
  };

  const onMarkAllRead = async () => {
    setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
    setUnreadCount(0);
    await api.markAllNotificationsRead?.();
    await load(selectedCategory);
  };

  return (
    <div className="page notifications-page">
      <PageHeader
        eyebrow="OMNIS NOTIFICATION CENTER"
        title="Unified Notification Hub"
        action={
          <button
            type="button"
            className="secondary-button"
            disabled={unreadCount === 0}
            onClick={() => void onMarkAllRead()}
          >
            Mark all read ({unreadCount})
          </button>
        }
      />

      <div className="stats-grid">
        <StatCard label="Unread Alerts" value={unreadCount} detail="Across all 8 OS categories" />
        <StatCard label="Active Feed" value={totalActive} detail="Excluding dismissed & snoozed" />
        <StatCard label="Execution & Health" value={(counts.execution ?? 0) + (counts.system_health ?? 0)} detail="Workflows, breaches & models" />
        <StatCard label="Approvals & Tasks" value={(counts.approvals ?? 0) + (counts.tasks ?? 0)} detail="Actionable workspace items" />
      </div>

      <div className="notif-category-tabs" role="tablist" aria-label="Notification categories">
        {CATEGORIES.map(([id, label]) => {
          const badge = id === "all" ? totalActive : (counts[id] ?? 0);
          return (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={selectedCategory === id}
              className={`secondary-button notif-tab ${selectedCategory === id ? "active" : ""}`}
              onClick={() => setSelectedCategory(id)}
            >
              {label} <span className="notif-tab-count">{badge}</span>
            </button>
          );
        })}
      </div>

      {notifications.length === 0 ? (
        <EmptyState
          title="No active notifications in this category"
          purpose="OMNIS consolidates Execution, Projects, Approvals, Tasks, Memory, Repository Changes, System Health, and Missions here."
          whyItMatters="Deadline breaches, self-healing events, and approval gates surface in one actionable feed without spam."
          nextStep="Switch category tabs above or launch an autonomous build."
        />
      ) : (
        <section className="notif-list" aria-label="Notifications feed">
          {notifications.map((item) => {
            const id = String(item.id);
            const isRead = Boolean(item.is_read);
            const severity = String(item.severity ?? "info");
            const cat = String(item.category ?? "execution").replace(/_/g, " ");
            const relatedUrl = String(item.related_url ?? "/");
            const relatedLabel = String(item.related_label ?? "Open related item");
            return (
              <article
                key={id}
                className={`notif-card ${severity} ${isRead ? "read" : "unread"}`}
                aria-label={`Notification: ${String(item.title)}`}
              >
                <div className="notif-card-body">
                  <div className="notif-meta">
                    <span className="notif-cat-pill">{cat}</span>
                    {!isRead && <span className="notif-unread-dot">UNREAD</span>}
                    <small>{(() => {
                      const raw = String(item.created_at ?? "").trim();
                      if (!raw) return "";
                      const iso = raw.includes("T") ? raw : raw.replace(" ", "T");
                      const normalized = /(?:Z|[+-]\d{2}:?\d{2})$/.test(iso) ? iso : `${iso}Z`;
                      const dt = new Date(normalized);
                      return Number.isNaN(dt.getTime())
                        ? raw.replace("T", " ").slice(0, 19)
                        : dt.toLocaleString(undefined, {
                            year: "numeric",
                            month: "short",
                            day: "2-digit",
                            hour: "2-digit",
                            minute: "2-digit",
                            second: "2-digit",
                          });
                    })()}</small>
                  </div>
                  <strong>{String(item.title)}</strong>
                  <p>{String(item.message)}</p>
                </div>
                <div className="notif-card-actions">
                  <Link className="primary-button notif-open-link" to={relatedUrl}>
                    {relatedLabel}
                  </Link>
                  {!isRead && (
                    <button type="button" className="secondary-button" onClick={() => void onMarkRead(id)}>
                      Mark read
                    </button>
                  )}
                  <button type="button" className="secondary-button" onClick={() => void onSnooze(id)}>
                    Snooze
                  </button>
                  <button type="button" className="secondary-button" onClick={() => void onDismiss(id)}>
                    Dismiss
                  </button>
                </div>
              </article>
            );
          })}
        </section>
      )}
    </div>
  );
}
