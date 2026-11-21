import { useEffect, useMemo, useState } from "react";
import { api, type ToolMetadata } from "../api/client";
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
    return () => {
      active = false;
    };
  }, [requestVersion]);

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
