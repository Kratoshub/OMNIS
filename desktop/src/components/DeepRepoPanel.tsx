import { useEffect, useState } from "react";
import { api, type Json } from "../api/client";
import { useCoreStore } from "../state/core-store";

interface DeepFileRec {
  path: string;
  lines: number;
  symbols: string[];
  imports: string[];
  imported_by: string[];
  blast_radius: number;
  todos: number;
}

interface ProposalRec {
  proposal_id: string;
  rel_path: string;
  reason: string;
  added_lines: number;
  removed_lines: number;
  diff: string;
  status: string;
}

export function DeepRepoPanel({ projectId, projectName }: { projectId: string; projectName: string }) {
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const [data, setData] = useState<Json | null>(null);
  const [loading, setLoading] = useState(false);
  const [selectedFile, setSelectedFile] = useState("");
  const [editorText, setEditorText] = useState("");
  const [editReason, setEditReason] = useState("");
  const [activeProposal, setActiveProposal] = useState<ProposalRec | null>(null);
  const [editBusy, setEditBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");

  const loadDeep = async () => {
    setLoading(true);
    try {
      const res = await api.deepRepoIntelligence?.(projectId);
      setData(res ?? null);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setSelectedFile("");
    setEditorText("");
    setActiveProposal(null);
    setStatusMsg("");
    void loadDeep();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  const files: DeepFileRec[] = Array.isArray(data?.files) ? (data.files as DeepFileRec[]) : [];
  const hotspots: DeepFileRec[] = Array.isArray(data?.hotspots) ? (data.hotspots as DeepFileRec[]) : [];
  const subsystems = Array.isArray(data?.subsystems)
    ? (data.subsystems as Array<{ name: string; files: string[]; count: number }>)
    : [];
  const metrics = (data?.metrics ?? {}) as Record<string, unknown>;
  const git = (data?.git ?? {}) as { is_git_repo?: boolean; dirty_files?: string[]; recent_commits?: string[] };
  const debtSignals = Array.isArray(data?.debt_signals)
    ? (data.debt_signals as Array<{ category: string; severity: string; detail: string }>)
    : [];

  const inspectedFile = files.find((f) => f.path === selectedFile) ?? hotspots[0] ?? files[0] ?? null;

  const openFileForEdit = async (relPath: string) => {
    setSelectedFile(relPath);
    setActiveProposal(null);
    setStatusMsg("");
    try {
      const res = await api.readRepoFile?.(projectId, relPath);
      setEditorText(String(res?.content ?? ""));
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Could not read file.");
    }
  };

  const handlePropose = async () => {
    if (!selectedFile || editBusy) return;
    setEditBusy(true);
    setStatusMsg("");
    setCoreState("AWAITING_APPROVAL", `Review diff preview for ${selectedFile}...`);
    try {
      const prop = (await api.proposeSurgicalEdit?.(projectId, {
        rel_path: selectedFile,
        new_content: editorText,
        reason: editReason.trim() || `Surgical update to ${selectedFile}`,
      })) as unknown as ProposalRec;
      setActiveProposal(prop);
      setStatusMsg(`Diff ready (+${prop.added_lines} / -${prop.removed_lines}). Explicit approval required before writing.`);
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Could not generate diff.");
      setCoreState("ERROR", "Surgical diff failed.");
    } finally {
      setEditBusy(false);
    }
  };

  const handleApprove = async () => {
    if (!activeProposal || editBusy) return;
    setEditBusy(true);
    try {
      const applied = (await api.approveSurgicalEdit?.(projectId, activeProposal.proposal_id)) as unknown as ProposalRec;
      setActiveProposal(applied);
      setStatusMsg(`Applied cleanly to ${applied.rel_path}. Atomic rollback backup stored.`);
      setCoreState("SUCCESS", `Surgical edit applied to ${applied.rel_path}.`);
      void loadDeep();
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Apply failed.");
      setCoreState("ERROR", "Surgical edit failed.");
    } finally {
      setEditBusy(false);
    }
  };

  const handleRollback = async () => {
    if (!activeProposal || editBusy) return;
    setEditBusy(true);
    try {
      const rolled = (await api.rollbackSurgicalEdit?.(projectId, activeProposal.proposal_id)) as unknown as ProposalRec;
      setActiveProposal(rolled);
      await openFileForEdit(rolled.rel_path);
      setStatusMsg(`Rolled back ${rolled.rel_path} to exact pre-edit backup.`);
      setCoreState("SUCCESS", "Surgical edit rolled back.");
      void loadDeep();
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Rollback failed.");
    } finally {
      setEditBusy(false);
    }
  };

  if (loading && !data) {
    return (
      <div className="omnis-brain-section">
        <header><span>Deep Repository AST &amp; Impact Intelligence</span><b>SCANNING…</b></header>
        <p className="muted" style={{ margin: 0 }}>Indexing multi-language AST, reverse blast radius &amp; Git debt for {projectName}…</p>
      </div>
    );
  }

  if (!data) return null;

  return (
    <div style={{ display: "grid", gap: 14 }} data-testid="deep-repo-intelligence">
      {/* Real AST & Git Health Metrics */}
      <div className="omnis-grid-4">
        <div className="omnis-brain-section" style={{ textAlign: "center" }}>
          <p className="eyebrow" style={{ margin: "0 0 4px" }}>HEALTH GRADE</p>
          <strong style={{ fontSize: 22, color: "var(--gold-bright)" }}>{String(metrics.health_grade ?? "A")}</strong>
          <span className="muted" style={{ display: "block", fontSize: 11 }}>Debt {String(metrics.debt_score ?? 0)}/100</span>
        </div>
        <div className="omnis-brain-section" style={{ textAlign: "center" }}>
          <p className="eyebrow" style={{ margin: "0 0 4px" }}>CODEBASE</p>
          <strong style={{ fontSize: 20 }}>{String(metrics.total_files ?? 0)} files</strong>
          <span className="muted" style={{ display: "block", fontSize: 11 }}>{Number(metrics.total_lines ?? 0).toLocaleString()} lines</span>
        </div>
        <div className="omnis-brain-section" style={{ textAlign: "center" }}>
          <p className="eyebrow" style={{ margin: "0 0 4px" }}>AST EDGES</p>
          <strong style={{ fontSize: 20, color: "var(--cyan)" }}>{String(metrics.total_edges ?? 0)}</strong>
          <span className="muted" style={{ display: "block", fontSize: 11 }}>{String(metrics.test_files ?? 0)} test file(s)</span>
        </div>
        <div className="omnis-brain-section" style={{ textAlign: "center" }}>
          <p className="eyebrow" style={{ margin: "0 0 4px" }}>GIT WORKTREE</p>
          <strong style={{ fontSize: 18 }}>{git.is_git_repo ? `${git.dirty_files?.length ?? 0} dirty` : "Non-Git"}</strong>
          <span className="muted" style={{ display: "block", fontSize: 11 }}>{String(metrics.todo_count ?? 0)} TODO(s)</span>
        </div>
      </div>

      {/* Subsystems Map ("Where is Auth / DB / UI?") */}
      {subsystems.length > 0 && (
        <div className="omnis-brain-section">
          <header>
            <span>Localized Subsystems ({projectName})</span>
            <b>{subsystems.length} modules</b>
          </header>
          <div className="omnis-grid-2" style={{ gap: 8 }}>
            {subsystems.map((sub) => (
              <div key={sub.name} style={{ padding: "8px 10px", borderRadius: 10, border: "1px solid var(--border)", background: "rgba(255,255,255,0.02)" }}>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                  <strong style={{ fontSize: 12, color: "var(--gold-bright)" }}>{sub.name}</strong>
                  <span className="muted mono" style={{ fontSize: 10.5 }}>{sub.count} file(s)</span>
                </div>
                <div className="omnis-chip-row">
                  {sub.files.slice(0, 5).map((f) => (
                    <button
                      key={f}
                      type="button"
                      className="omnis-chip mono"
                      style={{ cursor: "pointer", fontSize: 10.5 }}
                      onClick={() => void openFileForEdit(f)}
                    >
                      {f}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Blast Radius Impact Analysis & Git Debt */}
      <div className="omnis-grid-2">
        <div className="omnis-brain-section">
          <header>
            <span>Blast-Radius Impact (&ldquo;What Breaks?&rdquo;)</span>
            <b>{inspectedFile ? `${inspectedFile.blast_radius} dependents` : "0"}</b>
          </header>
          {inspectedFile ? (
            <div style={{ display: "grid", gap: 6 }}>
              <span className="mono" style={{ fontSize: 11.5, color: "var(--cyan)" }}>{inspectedFile.path}</span>
              <span className="muted" style={{ fontSize: 11.5 }}>
                Imports ({inspectedFile.imports.length}): {inspectedFile.imports.slice(0, 5).join(", ") || "None"}
              </span>
              <span className="muted" style={{ fontSize: 11.5 }}>
                Impacted if modified ({inspectedFile.imported_by.length}):{" "}
                {inspectedFile.imported_by.slice(0, 6).join(", ") || "Leaf module (low blast radius)"}
              </span>
            </div>
          ) : (
            <p className="muted" style={{ margin: 0 }}>No code files indexed yet.</p>
          )}
        </div>

        <div className="omnis-brain-section">
          <header>
            <span>Git-Diff Risk &amp; Debt Signals</span>
            <b>{debtSignals.length}</b>
          </header>
          {debtSignals.length > 0 ? (
            <div style={{ display: "grid", gap: 6 }}>
              {debtSignals.map((sig, i) => (
                <div key={i} style={{ fontSize: 11.8 }}>
                  <strong style={{ color: sig.severity === "high" ? "var(--crimson)" : "var(--gold-bright)" }}>
                    {sig.category}:
                  </strong>{" "}
                  <span className="muted">{sig.detail}</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="muted" style={{ margin: 0 }}>Clean repository — zero high-severity technical debt signals detected.</p>
          )}
        </div>
      </div>

      {/* Surgical Edit Studio (Diff Preview -> Approval Gate -> Atomic Rollback) */}
      <div className="omnis-brain-section" data-testid="surgical-edit-studio">
        <header>
          <span>Surgical Repo Edit Studio (Diff Preview · Approval Gate · Rollback)</span>
          <b>{selectedFile || "Select file"}</b>
        </header>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 8 }}>
          <select
            className="glass-select"
            aria-label="Select repository file for surgical edit"
            style={{ flex: 1, minWidth: 200 }}
            value={selectedFile}
            onChange={(e) => {
              if (e.target.value) void openFileForEdit(e.target.value);
            }}
          >
            <option value="">Choose a file in {projectName}…</option>
            {files.map((f) => (
              <option key={f.path} value={f.path}>
                {f.path} ({f.lines} lines · blast {f.blast_radius})
              </option>
            ))}
          </select>
          <input
            className="glass-input"
            style={{ flex: 1, minWidth: 180 }}
            placeholder="Reason for surgical edit…"
            value={editReason}
            onChange={(e) => setEditReason(e.target.value)}
          />
          <button
            type="button"
            className="btn-gold"
            disabled={!selectedFile || editBusy}
            onClick={() => void handlePropose()}
          >
            Generate Diff Preview
          </button>
        </div>

        {selectedFile && (
          <textarea
            className="glass-input mono"
            rows={6}
            value={editorText}
            onChange={(e) => setEditorText(e.target.value)}
            style={{ width: "100%", fontSize: 11.5, resize: "vertical" }}
          />
        )}

        {statusMsg && (
          <p style={{ margin: "8px 0 0", fontSize: 12, color: "var(--gold-bright)" }}>{statusMsg}</p>
        )}

        {activeProposal && (
          <div style={{ marginTop: 10, padding: 12, borderRadius: 10, border: "1px solid var(--border-gold)", background: "rgba(5,5,5,0.45)", display: "grid", gap: 8 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <span className="mono" style={{ fontSize: 11.5 }}>
                {activeProposal.rel_path} · <span style={{ color: "var(--emerald)" }}>+{activeProposal.added_lines}</span>{" "}
                / <span style={{ color: "var(--crimson)" }}>-{activeProposal.removed_lines}</span> · Status:{" "}
                <strong>{activeProposal.status}</strong>
              </span>
              <div style={{ display: "flex", gap: 8 }}>
                {activeProposal.status === "pending_approval" && (
                  <button type="button" className="btn-gold" disabled={editBusy} onClick={() => void handleApprove()}>
                    ✓ Approve &amp; Apply Edit
                  </button>
                )}
                {activeProposal.status === "applied" && (
                  <button type="button" className="btn-glass btn-danger" disabled={editBusy} onClick={() => void handleRollback()}>
                    ↺ Rollback to Backup
                  </button>
                )}
              </div>
            </div>
            <pre className="mono" style={{ margin: 0, maxHeight: 190, overflow: "auto", fontSize: 11, lineHeight: 1.45, color: "var(--text-secondary)" }}>
              {activeProposal.diff || "(No line changes detected)"}
            </pre>
          </div>
        )}
      </div>
    </div>
  );
}
