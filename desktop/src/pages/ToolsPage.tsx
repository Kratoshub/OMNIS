import { useEffect, useMemo, useState, type FormEvent } from "react";
import { api, type Json, type ToolMetadata } from "../api/client";
import { PageHeader } from "../components/Shell";

function formatSchema(schema: Record<string, unknown>): string {
  return JSON.stringify(schema, null, 2);
}

export function ToolsPage() {
  const [tools, setTools] = useState<ToolMetadata[]>([]);
  const [query, setQuery] = useState("");
  const [riskFilter, setRiskFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>();
  const [requestVersion, setRequestVersion] = useState(0);

  // MCP Automation & Code Execution state
  const [mcpServers, setMcpServers] = useState<Json[]>([]);
  const [plugins, setPlugins] = useState<Json[]>([]);
  const [pluginExecs, setPluginExecs] = useState<Json[]>([]);
  const [uiPack, setUiPack] = useState<Json | null>(null);
  const [pluginActionResult, setPluginActionResult] = useState<Record<string, Json>>({});
  const [pluginBusyId, setPluginBusyId] = useState("");
  const [selectedMcpTool, setSelectedMcpTool] = useState("code.verify_syntax");
  const [codePayload, setCodePayload] = useState("def greet(name: str) -> str:\n    return f'Hello, {name}!'");
  const [mcpResult, setMcpResult] = useState<Json | null>(null);
  const [mcpBusy, setMcpBusy] = useState(false);
  const [newServerId, setNewServerId] = useState("");
  const [newServerName, setNewServerName] = useState("");
  const [newServerEndpoint, setNewServerEndpoint] = useState("");

  const riskOptions = useMemo(
    () => [...new Set(tools.map((tool) => tool.risk_classification))].sort(),
    [tools],
  );
  const readOnlyCount = tools.filter(
    (tool) => tool.risk_classification === "read_only" && !tool.destructive,
  ).length;
  const elevatedAccessCount = tools.filter(
    (tool) => tool.destructive || tool.risk_classification !== "read_only",
  ).length;
  const visibleTools = useMemo(() => {
    const normalizedQuery = query.trim().toLocaleLowerCase();
    return tools.filter((tool) =>
      (riskFilter === "all" || tool.risk_classification === riskFilter)
      && (
        !normalizedQuery
        || `${tool.name} ${tool.description} ${tool.risk_classification}`
          .toLocaleLowerCase()
          .includes(normalizedQuery)
      ),
    );
  }, [query, riskFilter, tools]);

  const loadMcp = async () => {
    try {
      const list = await api.mcpServers?.();
      if (Array.isArray(list)) setMcpServers(list);
    } catch {
      /* optional in unit test mocks */
    }
    try {
      const pList = await api.plugins?.(true);
      if (Array.isArray(pList)) setPlugins(pList);
      const eList = await api.pluginExecutions?.({ limit: 15 });
      if (Array.isArray(eList)) setPluginExecs(eList);
    } catch {
      /* optional in unit test mocks */
    }
    try {
      const pack = await api.uiPackStatus?.();
      if (pack && typeof pack === "object") setUiPack(pack);
    } catch {
      /* optional in unit test mocks */
    }
  };

  useEffect(() => {
    let active = true;
    const loadTools = async () => {
      setLoading(true);
      setError(undefined);
      try {
        const result = await api.tools();
        if (active) setTools(result);
      } catch (cause) {
        if (active) {
          setError(cause instanceof Error ? cause.message : "Unable to load registered tools.");
        }
      } finally {
        if (active) setLoading(false);
      }
    };

    void loadTools();
    void loadMcp();
    return () => {
      active = false;
    };
  }, [requestVersion]);

  const runMcpAutomation = async (approvedProposalId?: string) => {
    setMcpBusy(true);
    try {
      const args: Json = selectedMcpTool === "automation.transform_json"
        ? { payload: codePayload }
        : { code: codePayload, language: "python" };
      const response = await api.callMcpTool("omnis-automation", selectedMcpTool, args, approvedProposalId);
      setMcpResult(response);
    } catch (cause) {
      setMcpResult({ error: cause instanceof Error ? cause.message : "MCP invocation failed" });
    } finally {
      setMcpBusy(false);
    }
  };

  const approveAndRunSandbox = async (proposalId: string) => {
    setMcpBusy(true);
    try {
      await api.approveMcpProposal(proposalId);
      await runMcpAutomation(proposalId);
    } catch (cause) {
      setMcpResult({ error: cause instanceof Error ? cause.message : "Sandbox approval failed" });
      setMcpBusy(false);
    }
  };

  const toggleServer = async (id: string, enabled: boolean) => {
    try {
      await api.toggleMcpServer(id, enabled);
      await loadMcp();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not toggle MCP server");
    }
  };

  const addServer = async (event: FormEvent) => {
    event.preventDefault();
    if (!newServerId.trim() || !newServerName.trim()) return;
    try {
      await api.registerMcpServer({
        id: newServerId.trim(),
        name: newServerName.trim(),
        transport: "http",
        endpoint: newServerEndpoint.trim() || "http://127.0.0.1:9100",
        tools: [{ name: "ping", description: "Health check", risk_tier: "read_only" }],
      });
      setNewServerId("");
      setNewServerName("");
      setNewServerEndpoint("");
      await loadMcp();
      setRequestVersion((v) => v + 1);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not register MCP server");
    }
  };

  const togglePluginEnabled = async (pluginId: string, enabled: boolean) => {
    setPlugins((prev) => prev.map((p) => (p.id === pluginId ? { ...p, enabled } : p)));
    try {
      await api.configurePlugin?.(pluginId, { enabled });
      await loadMcp();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not update plugin");
    }
  };

  const runPluginCapability = async (pluginId: string, actionName: string, args: Json = {}) => {
    setPluginBusyId(`${pluginId}:${actionName}`);
    try {
      const res = await api.invokePlugin?.(pluginId, actionName, args);
      if (res && typeof res === "object") {
        setPluginActionResult((prev) => ({ ...prev, [pluginId]: res }));
      }
      await loadMcp();
    } catch (cause) {
      setPluginActionResult((prev) => ({
        ...prev,
        [pluginId]: { status: "FAILED", error: cause instanceof Error ? cause.message : "Plugin call failed" },
      }));
    } finally {
      setPluginBusyId("");
    }
  };

  const approvePluginCapability = async (pluginId: string, proposalId: string) => {
    setPluginBusyId(`${pluginId}:approve`);
    try {
      const res = await api.approvePluginProposal?.(proposalId);
      if (res && typeof res === "object") {
        setPluginActionResult((prev) => ({ ...prev, [pluginId]: res }));
      }
      await loadMcp();
    } catch (cause) {
      setPluginActionResult((prev) => ({
        ...prev,
        [pluginId]: { status: "FAILED", error: cause instanceof Error ? cause.message : "Approval failed" },
      }));
    } finally {
      setPluginBusyId("");
    }
  };

  const innerResult = mcpResult && typeof mcpResult.result === "object" && mcpResult.result
    ? (mcpResult.result as Json)
    : null;
  const awaitingProposalId = innerResult?.status === "AWAITING_APPROVAL"
    ? String(innerResult.proposal_id)
    : undefined;

  return (
    <div className="page">
      <PageHeader
        eyebrow="EXTENSIBILITY"
        title="Tools"
        action={
          <span className="tool-count" aria-live="polite">
            {loading ? "Loading" : `${visibleTools.length} of ${tools.length}`}
          </span>
        }
      />
      <p>Review registered capabilities and their declared access before OMNIS uses them.</p>

      {!loading && !error && tools.length > 0 && <section
        className="tool-summary"
        aria-label="Tool access summary"
      >
        <article><span>Registered capabilities</span><strong>{tools.length}</strong></article>
        <article><span>Read-only</span><strong>{readOnlyCount}</strong></article>
        <article><span>Elevated access</span><strong>{elevatedAccessCount}</strong></article>
      </section>}

      {uiPack && (
        <section className="panel" aria-label="OMNIS Offline Vendor UI Pack">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">DESIGN SYSTEM · ANIMATIONS · ICONS · CHARTS</p>
              <h3>{String(uiPack.name ?? "OMNIS Offline Vendor UI Pack")} v{String(uiPack.version ?? "1.0.0")}</h3>
            </div>
            <span className="live-chip">
              <i /> {uiPack.healthy ? `100% Offline · ${String(uiPack.total_size_kb ?? 646)} KB · Zero CDN` : "Degraded"}
            </span>
          </div>
          <p style={{ marginTop: 4 }}>
            Automatically provisioned into <code>/omnis_ui</code> for every synthesized application — delivering glassmorphism surfaces, GSAP motion, Lucide SVG icons, Chart.js analytics, and 7 live switchable themes offline.
          </p>
          {Array.isArray(uiPack.libraries) && (
            <div className="awf-gates-row" style={{ marginTop: 8 }}>
              {(uiPack.libraries as unknown[]).map((lib) => (
                <span key={String(lib)} className="awf-gate-pill pass">{String(lib)}</span>
              ))}
            </div>
          )}
          {Array.isArray(uiPack.themes) && (
            <div className="awf-gates-row" style={{ marginTop: 8 }}>
              {(uiPack.themes as unknown[]).map((th) => (
                <span key={String(th)} className="plugin-scope-pill">Theme: {String(th)}</span>
              ))}
            </div>
          )}
        </section>
      )}

      {plugins.length > 0 && (
        <section className="panel plugin-hub-section" aria-label="OMNIS Plugin Hub">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">EYES · HANDS · MEMORY · VERIFICATION</p>
              <h3>OMNIS Operating System Plugins ({plugins.filter((p) => p.enabled).length} of {plugins.length} active)</h3>
            </div>
            <span className="live-chip"><i /> Verified Local-First Plugin Runtime</span>
          </div>
          <div className="plugin-hub-grid">
            {plugins.map((plugin) => {
              const pid = String(plugin.id);
              const name = String(plugin.name);
              const organRole = String(plugin.organ_role ?? "Hands");
              const enabled = Boolean(plugin.enabled);
              const health = (plugin.health as Json | undefined) ?? {};
              const spec = (plugin.spec as Json | undefined) ?? {};
              const capabilities = Array.isArray(spec.capabilities) ? (spec.capabilities as Json[]) : [];
              const perms = Array.isArray(plugin.granted_permissions)
                ? (plugin.granted_permissions as unknown[]).map(String)
                : [];
              const safetyList = Array.isArray(spec.safety_considerations)
                ? (spec.safety_considerations as unknown[]).map(String)
                : [];
              const installList = Array.isArray(spec.installation_instructions)
                ? (spec.installation_instructions as unknown[]).map(String)
                : [];
              const integrationPoints = Array.isArray(spec.omnis_integration_points)
                ? (spec.omnis_integration_points as unknown[]).map(String)
                : [];
              const lastRes = pluginActionResult[pid];
              const lastProposalId = lastRes
                && lastRes.status === "AWAITING_APPROVAL"
                && typeof lastRes.evidence === "object"
                && lastRes.evidence !== null
                ? String((lastRes.evidence as Json).proposal_id ?? "")
                : "";

              return (
                <article key={pid} className={`plugin-card ${enabled ? "enabled" : "disabled"}`} aria-label={`Plugin: ${name}`}>
                  <div className="plugin-card-top">
                    <div>
                      <span className="plugin-organ-pill">{organRole}</span>
                      <h4>{name} <small>v{String(plugin.version ?? "1.0.0")}</small></h4>
                    </div>
                    <div className="plugin-card-controls">
                      <span className={`plugin-health-pill ${health.healthy ? "ok" : "warn"}`}>
                        {String(health.mode ?? "live")}
                      </span>
                      <button
                        type="button"
                        className="secondary-button"
                        onClick={() => void togglePluginEnabled(pid, !enabled)}
                      >
                        {enabled ? "Disable" : "Enable"}
                      </button>
                    </div>
                  </div>
                  <p className="plugin-purpose">{String(spec.purpose ?? "")}</p>

                  <div className="plugin-perms-row" aria-label="Granted permissions">
                    {perms.map((sc) => (
                      <span key={sc} className="plugin-scope-pill">{sc}</span>
                    ))}
                  </div>

                  <div className="plugin-cap-actions">
                    {capabilities.map((cap) => {
                      const cName = String(cap.name);
                      const cRisk = String(cap.risk_tier ?? "read_only");
                      const defaultArgs: Json = cRisk === "high_risk" && cName === "drop_table"
                        ? { table_name: "temp_staging" }
                        : cRisk === "high_risk" && cName === "delete_workspace_path"
                          ? { workspace: "plugin-sandbox", relative_path: "scratch.tmp" }
                          : cRisk === "high_risk" && cName === "stage_outbound_email"
                            ? { to: "ops@company.io", subject: "Build Ready", body: "Verified by OMNIS." }
                            : { workspace: "plugin-sandbox" };
                      return (
                        <button
                          key={cName}
                          type="button"
                          className="secondary-button"
                          disabled={!enabled || pluginBusyId === `${pid}:${cName}`}
                          onClick={() => void runPluginCapability(pid, cName, defaultArgs)}
                        >
                          Run {cName} ({cRisk.replace(/_/g, " ")})
                        </button>
                      );
                    })}
                  </div>

                  {lastRes && (
                    <div className="plugin-evidence-box" aria-label={`Execution result for ${name}`}>
                      {lastProposalId ? (
                        <div className="plugin-approval-gate">
                          <span>High-risk action gated (`AWAITING_APPROVAL` · {lastProposalId}).</span>
                          <button
                            type="button"
                            className="primary-button"
                            disabled={pluginBusyId === `${pid}:approve`}
                            onClick={() => void approvePluginCapability(pid, lastProposalId)}
                          >
                            Approve & Execute Plugin Action
                          </button>
                        </div>
                      ) : (
                        <>
                          <strong>Status: {String(lastRes.status)}</strong>
                          {typeof lastRes.evidence === "object" && lastRes.evidence !== null && (
                            <pre>{JSON.stringify(lastRes.evidence, null, 2)}</pre>
                          )}
                        </>
                      )}
                    </div>
                  )}

                  <details className="plugin-spec-details">
                    <summary>10-Point Plugin Specification & Verification Contract</summary>
                    <div className="plugin-spec-body">
                      <p><b>Verification Strategy:</b> {String(spec.verification_strategy ?? "")}</p>
                      <p><b>API Endpoint:</b> <code>{String((spec.api_specification as Json | undefined)?.rest_invoke ?? "")}</code></p>
                      <p><b>Installation:</b> {installList.join(" ")}</p>
                      <p><b>Safety Guarantees:</b> {safetyList.join(" ")}</p>
                      <p><b>OMNIS Integration Points:</b> {integrationPoints.join(", ")}</p>
                    </div>
                  </details>
                </article>
              );
            })}
          </div>

          {pluginExecs.length > 0 && (
            <div className="plugin-audit-strip" aria-label="Recent plugin evidence audit">
              <h4>Recent Verified Plugin Executions</h4>
              <ul className="awf-mini-list">
                {pluginExecs.slice(0, 6).map((ex, i) => (
                  <li key={String(ex.id ?? i)}>
                    <span>
                      <b>{String(ex.plugin_id)}.{String(ex.action_name)}</b> — {Number(ex.latency_ms ?? 0)} ms
                    </span>
                    <span className="plugin-scope-pill">{String(ex.status)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}

      {mcpServers.length > 0 && <section className="panel mcp-hub" aria-label="MCP Automation and Code Execution">
        <div className="panel-heading">
          <div>
            <p className="eyebrow">MODEL CONTEXT PROTOCOL (MCP)</p>
            <h3>Fast Code Execution & Automation Bridge</h3>
          </div>
          <span className="live-chip"><i /> {mcpServers.filter((s) => s.enabled).length} active server(s)</span>
        </div>
        <div className="mcp-runner">
          <div className="setup-form-row">
            <label>
              <span>Automation tool</span>
              <select
                aria-label="Automation tool"
                value={selectedMcpTool}
                onChange={(e) => {
                  const next = e.target.value;
                  setSelectedMcpTool(next);
                  setMcpResult(null);
                  if (next === "automation.transform_json") {
                    setCodePayload('{"z_key": 1, "a_key": "OMNIS"}');
                  } else if (next === "code.execute_sandbox") {
                    setCodePayload("print(sum(i * i for i in range(10)))");
                  } else {
                    setCodePayload("def greet(name: str) -> str:\n    return f'Hello, {name}!'");
                  }
                }}
              >
                <option value="code.verify_syntax">code.verify_syntax (read-only · sub-ms AST check)</option>
                <option value="automation.transform_json">automation.transform_json (read-only · JSON normalizer)</option>
                <option value="code.execute_sandbox">code.execute_sandbox (high-risk · approval-gated Python sandbox)</option>
              </select>
            </label>
            <button
              type="button"
              className="primary-button"
              disabled={mcpBusy}
              onClick={() => void runMcpAutomation()}
            >
              {mcpBusy ? "Running…" : "Run MCP automation"}
            </button>
          </div>
          <textarea
            aria-label="MCP code or JSON input"
            rows={3}
            value={codePayload}
            onChange={(e) => setCodePayload(e.target.value)}
          />
          {mcpResult && <div className="mcp-output" data-testid="mcp-result">
            {awaitingProposalId ? <div className="notice">
              <span>Sandbox execution requires human approval ({awaitingProposalId}).</span>
              <button
                type="button"
                className="primary-button"
                disabled={mcpBusy}
                onClick={() => void approveAndRunSandbox(awaitingProposalId)}
              >
                Approve & execute sandbox
              </button>
            </div> : <pre>{JSON.stringify(mcpResult, null, 2)}</pre>}
          </div>}
        </div>

        <div className="mcp-servers-list">
          {mcpServers.map((server) => {
            const id = String(server.id);
            const enabled = Boolean(server.enabled);
            return <div className="list-row" key={id}>
              <span><strong>{String(server.name)}</strong><small>{id} · {String(server.endpoint)}</small></span>
              <span className={`tag ${enabled ? "" : "amber"}`}>{enabled ? "Permission granted" : "Permission revoked"}</span>
              <button type="button" onClick={() => void toggleServer(id, !enabled)}>
                {enabled ? "Revoke permission" : "Grant permission"}
              </button>
            </div>;
          })}
        </div>
        <form className="setup-form-row" onSubmit={(e) => void addServer(e)}>
          <input aria-label="New MCP server ID" placeholder="Server ID (e.g. local-git)" value={newServerId} onChange={(e) => setNewServerId(e.target.value)} />
          <input aria-label="New MCP server name" placeholder="Display name" value={newServerName} onChange={(e) => setNewServerName(e.target.value)} />
          <input aria-label="New MCP endpoint" placeholder="http://127.0.0.1:9100" value={newServerEndpoint} onChange={(e) => setNewServerEndpoint(e.target.value)} />
          <button type="submit" disabled={!newServerId.trim() || !newServerName.trim()}>Register MCP server</button>
        </form>
      </section>}

      <div className="tool-filters">
        <label className="tool-search">
          <span>Search tools</span>
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search by name, description, or risk"
          />
        </label>
        <label className="tool-risk-filter">
          <span>Risk classification</span>
          <select
            value={riskFilter}
            onChange={(event) => setRiskFilter(event.target.value)}
            aria-label="Risk classification"
          >
            <option value="all">All risk levels</option>
            {riskOptions.map((risk) => <option key={risk} value={risk}>
              {risk.replaceAll("_", " ")}
            </option>)}
          </select>
        </label>
      </div>

      {loading && <p role="status">Loading registered tools…</p>}
      {error && (
        <div role="alert" className="tool-error">
          <p>Could not load tools: {error}</p>
          <button type="button" onClick={() => {
            setError(undefined);
            setLoading(true);
            setRequestVersion((version) => version + 1);
          }}>
            Try again
          </button>
        </div>
      )}
      {!loading && !error && tools.length === 0 && (
        <p>No tools are registered yet.</p>
      )}
      {!loading && !error && tools.length > 0 && visibleTools.length === 0 && (
        <div className="tool-empty">
          <strong>No matching tools</strong>
          <p>Try a different search or risk classification.</p>
          <button type="button" className="secondary-button" onClick={() => {
            setQuery("");
            setRiskFilter("all");
          }}>Clear filters</button>
        </div>
      )}

      {!loading && !error && visibleTools.length > 0 && (
        <section className="tool-grid" aria-label="Registered tools">
          {visibleTools.map((tool) => (
            <article className="tool-card" key={tool.name}>
              <div className="tool-card-heading">
                <div>
                  <h2>{tool.name}</h2>
                  <p>{tool.description}</p>
                </div>
                <span className="tool-risk">{tool.risk_classification.replaceAll("_", " ")}</span>
              </div>
              <p className={tool.destructive ? "tool-access tool-access-warning" : "tool-access"}>
                {tool.destructive ? "Destructive capability" : "Non-destructive capability"}
              </p>
              <details>
                <summary>Input schema</summary>
                <pre>{formatSchema(tool.input_schema)}</pre>
              </details>
              <details>
                <summary>Output schema</summary>
                <pre>{formatSchema(tool.output_schema)}</pre>
              </details>
            </article>
          ))}
        </section>
      )}
    </div>
  );
}
