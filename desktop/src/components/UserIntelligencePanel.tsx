import { FormEvent, useEffect, useState } from "react";
import { api } from "../api/client";

interface TraitRecord {
  id: string;
  category: string;
  value: string;
  source: "manual" | "observed";
  evidence?: string;
}

interface UserProfileState {
  learning_enabled: boolean;
  preferred_stack: string[];
  traits: TraitRecord[];
  updated_at?: string;
}

export function UserIntelligencePanel() {
  const [profile, setProfile] = useState<UserProfileState | null>(null);
  const [category, setCategory] = useState("Coding Style");
  const [value, setValue] = useState("");
  const [notice, setNotice] = useState("");

  const load = async () => {
    try {
      const res = await api.userIntelligence?.();
      if (res) setProfile(res as unknown as UserProfileState);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const handleToggle = async (enabled: boolean) => {
    const res = await api.toggleUserIntelligence?.(enabled);
    if (res) setProfile(res as unknown as UserProfileState);
    setNotice(enabled ? "Local style learning active." : "Local style learning paused — existing traits frozen.");
  };

  const handleRefresh = async () => {
    const res = await api.refreshUserIntelligence?.();
    if (res) setProfile(res as unknown as UserProfileState);
    setNotice("Refreshed observed preferences from your indexed workspaces.");
  };

  const handleAdd = async (e: FormEvent) => {
    e.preventDefault();
    if (!value.trim()) return;
    const res = await api.upsertUserTrait?.({ category, value: value.trim() });
    if (res) setProfile(res as unknown as UserProfileState);
    setValue("");
    setNotice("Saved personal intelligence preference locally.");
  };

  const handleDelete = async (id: string) => {
    const res = await api.deleteUserTrait?.(id);
    if (res) setProfile(res as unknown as UserProfileState);
    setNotice("Removed preference.");
  };

  return (
    <div style={{ display: "grid", gap: 16 }} data-testid="user-intelligence-panel">
      <section className="glass-panel glass-panel-gold" style={{ padding: 20, display: "grid", gap: 14 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <div>
            <p className="eyebrow">TRANSPARENT LOCAL USER INTELLIGENCE</p>
            <h3 style={{ margin: "0 0 4px" }}>What OMNIS Knows About Your Style</h3>
            <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>
              100% local, transparent, editable, and toggleable — never a black box.
            </p>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <label style={{ display: "inline-flex", alignItems: "center", gap: 7, fontSize: 12 }}>
              <input
                type="checkbox"
                checked={profile?.learning_enabled !== false}
                onChange={(e) => void handleToggle(e.target.checked)}
              />
              {profile?.learning_enabled !== false ? "Learning Active" : "Learning Paused"}
            </label>
            <button type="button" className="btn-glass" onClick={() => void handleRefresh()}>
              ↻ Sync from Projects
            </button>
          </div>
        </div>

        {notice && <p style={{ margin: 0, fontSize: 12, color: "var(--gold-bright)" }}>{notice}</p>}

        <form onSubmit={(e) => void handleAdd(e)} style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <select
            className="glass-select"
            style={{ width: 190 }}
            aria-label="Preference category"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
          >
            <option value="Coding Style">Coding Style</option>
            <option value="Preferred Stack">Preferred Stack</option>
            <option value="Architecture Pattern">Architecture Pattern</option>
            <option value="Design Preference">Design Preference</option>
          </select>
          <input
            className="glass-input"
            style={{ flex: 1, minWidth: 220 }}
            placeholder="e.g. Prefer FastAPI + TypeScript strict mode, Obsidian glass UI…"
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
          <button type="submit" className="btn-gold" disabled={!value.trim()}>
            + Save Trait
          </button>
        </form>

        <div style={{ display: "grid", gap: 8 }}>
          {(profile?.traits ?? []).length > 0 ? (
            (profile?.traits ?? []).map((t) => (
              <div
                key={t.id}
                style={{
                  padding: "10px 12px",
                  borderRadius: 10,
                  border: "1px solid var(--border)",
                  background: "rgba(255,255,255,0.02)",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: 10,
                }}
              >
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 3 }}>
                    <span className={`badge ${t.source === "manual" ? "badge-gold" : "badge-cyan"}`}>{t.category}</span>
                    <span className="muted mono" style={{ fontSize: 10 }}>{t.source}</span>
                  </div>
                  <strong style={{ fontSize: 13 }}>{t.value}</strong>
                  {t.evidence && <span className="muted" style={{ display: "block", fontSize: 11 }}>{t.evidence}</span>}
                </div>
                <button
                  type="button"
                  className="btn-glass btn-danger"
                  style={{ padding: "4px 10px", fontSize: 11 }}
                  onClick={() => void handleDelete(t.id)}
                >
                  Remove
                </button>
              </div>
            ))
          ) : (
            <p className="muted" style={{ margin: 0 }}>
              No traits recorded yet. Add your preferred stack or click &ldquo;Sync from Projects&rdquo;.
            </p>
          )}
        </div>
      </section>
    </div>
  );
}
