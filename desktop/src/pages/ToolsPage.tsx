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
