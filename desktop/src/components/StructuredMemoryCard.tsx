import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { spatialEase } from "../motion";

interface MemoryLike {
  id: string;
  content?: string;
  scope?: string;
  source?: string;
  confidence?: number;
}

interface ParsedSection {
  heading: string;
  items: Array<{
    title?: string;
    body: string;
    why?: string;
    evidence?: string;
    impact?: string;
    priority?: string;
  }>;
  plain?: string;
}

interface ParsedMemoryReport {
  isStructured: boolean;
  title: string;
  metaChips: Array<{ label: string; value: string }>;
  sections: ParsedSection[];
  cleanPlain: string;
}

const SKIP_META_KEYS = new Set(["id", "project id", "name", "project name", "root path", "path"]);

function cleanMd(text: string): string {
  return text
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/__([^_]+)__/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/^#+\s*/gm, "")
    .replace(/\s+/g, " ")
    .trim();
}

function sourceLabel(source?: string): { label: string; tone: "gold" | "cyan" } {
  const s = (source ?? "memory").toLowerCase();
  if (s.includes("architecture") || s.includes("analysis")) return { label: "Architecture", tone: "cyan" };
  if (s.includes("summary")) return { label: "Overview", tone: "gold" };
  if (s.includes("agent_experience")) return { label: "Intelligence Report", tone: "gold" };
  if (s.includes("user") || s.includes("decision")) return { label: "Decision", tone: "gold" };
  return { label: source ? source.replace(/_/g, " ") : "Memory", tone: "gold" };
}

function priorityColor(priority?: string): string {
  const p = (priority ?? "").toLowerCase();
  if (p.includes("high") || p.includes("critical")) return "var(--crimson)";
  if (p.includes("medium") || p.includes("moderate")) return "var(--gold-bright)";
  return "var(--cyan)";
}

/**
 * Parses flattened markdown analysis reports (e.g. "### Analysis of Active Project: ... **Actionable Recommendations:** 1. **...**")
 * into clean structured sections, metadata chips, and actionable cards.
 */
function parseStructuredMemory(raw: string): ParsedMemoryReport {
  const text = raw.trim();
  const hasMdMarkers =
    /###\s+/.test(text)
    || (text.match(/\*\*[^*]{2,42}:\*\*/g)?.length ?? 0) >= 3;

  if (!hasMdMarkers) {
    return {
      isStructured: false,
      title: "",
      metaChips: [],
      sections: [],
      cleanPlain: cleanMd(text),
    };
  }

  // Extract optional leading "### Title"
  let working = text;
  let title = "Project Intelligence Report";
  const hMatch = working.match(/^#{1,4}\s+([^*\n]+?)(?=\s+\*\*|\n|$)/);
  if (hMatch) {
    title = cleanMd(hMatch[1]);
    working = working.slice(hMatch[0].length).trim();
  }

  // Split by major bold headings like **Project Details:**, **Actionable Recommendations:**, **Potential Risks:**
  const majorHeadingRegex =
    /(?:^|\s)\*\*(Project Details|Key Files and Functions|Key Files & Functions|Mission Alignment|Actionable Recommendations|Recommendations|Potential Risks|Risks|Missing \/ Unverified Information|Missing Information|Executive Summary|Architecture|Dependencies|Next Steps|Summary):?\*\*/gi;

  const matches: Array<{ heading: string; start: number; end: number }> = [];
  let m: RegExpExecArray | null;
  while ((m = majorHeadingRegex.exec(working)) !== null) {
    matches.push({ heading: m[1].trim(), start: m.index, end: majorHeadingRegex.lastIndex });
  }

  const metaChips: Array<{ label: string; value: string }> = [];
  const sections: ParsedSection[] = [];

  if (matches.length === 0) {
    // Fallback: split on bullet/numbered bold items
    const parts = working.split(/\s+-\s+\*\*|\s+\d+\.\s+\*\*/).filter(Boolean);
    const items = parts.map((p) => {
      const colonIdx = p.indexOf(":**");
      if (colonIdx > 0 && colonIdx < 50) {
        return {
          title: cleanMd(p.slice(0, colonIdx)),
          body: cleanMd(p.slice(colonIdx + 3)),
        };
      }
      return { body: cleanMd(p) };
    });
    return {
      isStructured: true,
      title,
      metaChips,
      sections: [{ heading: "Key Findings", items }],
      cleanPlain: cleanMd(text),
    };
  }

  for (let i = 0; i < matches.length; i++) {
    const cur = matches[i];
    const nextStart = i + 1 < matches.length ? matches[i + 1].start : working.length;
    const chunk = working.slice(cur.end, nextStart).trim();
    if (!chunk) continue;

    const headingLow = cur.heading.toLowerCase();

    // Parse Project Details into compact metadata chips (skipping noisy UUID/path)
    if (headingLow === "project details") {
      const kvRegex = /-\s*\*\*([^*:]+):?\*\*\s*([^-\n]+?)(?=\s+-\s*\*\*|$)/g;
      let kv: RegExpExecArray | null;
      while ((kv = kvRegex.exec(chunk)) !== null) {
        const k = cleanMd(kv[1]);
        const v = cleanMd(kv[2]);
        if (!v || SKIP_META_KEYS.has(k.toLowerCase())) continue;
        metaChips.push({ label: k, value: v });
      }
      continue;
    }

    // Parse numbered items ("1. **Document Architecture:** - **Why:** ... - **Priority:** High")
    const numberedSplit = chunk.split(/(?:^|\s)\d+\.\s+\*\*/).filter((s) => s.trim().length > 0);
    if (numberedSplit.length >= 2 || /^\d+\.\s+\*\*/.test(chunk)) {
      const items = numberedSplit.map((entry) => {
        const titleEnd = entry.indexOf(":**");
        const itemTitle = titleEnd > 0 && titleEnd < 64 ? cleanMd(entry.slice(0, titleEnd)) : undefined;
        const rest = titleEnd > 0 && titleEnd < 64 ? entry.slice(titleEnd + 3).trim() : entry.trim();

        const extractField = (field: string) => {
          const re = new RegExp(`-?\\s*\\*\\*${field}:?\\*\\*\\s*(.+?)(?=\\s+-\\s*\\*\\*|$)`, "i");
          const fm = rest.match(re);
          return fm ? cleanMd(fm[1]) : undefined;
        };

        const why = extractField("Why");
        const evidence = extractField("Evidence Used");
        const impact = extractField("Expected Impact");
        let priority = extractField("Priority");
        if (priority) {
          // Strip trailing concluding sentence glued onto the last priority value
          const pToken = priority.match(/^(Critical|High|Medium|Low)\b/i);
          priority = pToken ? pToken[1] : priority.slice(0, 16);
        }

        const body = why || cleanMd(rest.replace(/-\s*\*\*(?:Why|Evidence Used|Expected Impact|Priority):?\*\*[^-]*/gi, ""));
        return { title: itemTitle, body, why, evidence, impact, priority };
      });
      sections.push({ heading: cur.heading, items });
      continue;
    }

    // Parse hyphenated sub-bullets ("- **Files:** ... - **Functions:** ...")
    const subBullets = chunk.split(/\s*-\s+\*\*/).filter((s) => s.trim().length > 0);
    if (subBullets.length >= 2 || /^-\s*\*\*/.test(chunk)) {
      const items = subBullets.map((entry) => {
        const colonIdx = entry.indexOf(":**");
        if (colonIdx > 0 && colonIdx < 48) {
          return {
            title: cleanMd(entry.slice(0, colonIdx)),
            body: cleanMd(entry.slice(colonIdx + 3)),
          };
        }
        return { body: cleanMd(entry) };
      });
      sections.push({ heading: cur.heading, items });
      continue;
    }

    sections.push({ heading: cur.heading, items: [], plain: cleanMd(chunk.replace(/^-\s*/, "")) });
  }

  return {
    isStructured: true,
    title,
    metaChips,
    sections,
    cleanPlain: cleanMd(text),
  };
}

export function StructuredMemoryCard({ memory }: { memory: MemoryLike }) {
  const parsed = parseStructuredMemory(memory.content ?? "");
  const badge = sourceLabel(memory.source);
  const confidencePct = Math.round((memory.confidence ?? 0.85) * 100);
  const [expanded, setExpanded] = useState(false);

  // Clean 1-card layout for concise architectural notes & decisions
  if (!parsed.isStructured) {
    return (
      <div
        style={{
          padding: "11px 14px",
          borderRadius: 12,
          border: "1px solid var(--border)",
          background: "rgba(255,255,255,0.02)",
          display: "grid",
          gap: 6,
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
          <span className={`badge ${badge.tone === "cyan" ? "badge-cyan" : "badge-gold"}`}>
            {badge.label}
          </span>
          <span className="muted mono" style={{ fontSize: 10.5 }}>
            {confidencePct}% verified
          </span>
        </div>
        <p style={{ margin: 0, fontSize: 12.5, lineHeight: 1.55, color: "var(--text-primary)" }}>
          {parsed.cleanPlain}
        </p>
      </div>
    );
  }

  // Structured Intelligence Report layout for multi-section analyses
  const visibleSections = expanded ? parsed.sections : parsed.sections.slice(0, 2);
  const hiddenCount = Math.max(0, parsed.sections.length - 2);

  return (
    <div
      style={{
        padding: "14px 16px",
        borderRadius: 14,
        border: "1px solid var(--border-gold)",
        background: "linear-gradient(180deg, rgba(216,184,99,0.04), rgba(8,11,17,0.45))",
        display: "grid",
        gap: 12,
      }}
    >
      {/* Card Header */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 10, flexWrap: "wrap" }}>
        <div style={{ display: "grid", gap: 4 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span className="badge badge-gold">{badge.label}</span>
            <span className="muted mono" style={{ fontSize: 10.5 }}>{confidencePct}% confidence</span>
          </div>
          <h4 style={{ margin: 0, fontSize: 14.5, fontWeight: 600, color: "var(--text-primary)" }}>
            {parsed.title}
          </h4>
        </div>
        {hiddenCount > 0 && (
          <button
            type="button"
            className="omnis-btn-subtle"
            onClick={() => setExpanded((v) => !v)}
          >
            {expanded ? "Collapse" : `Show all ${parsed.sections.length} sections →`}
          </button>
        )}
      </div>

      {/* Metadata Stack Chips */}
      {parsed.metaChips.length > 0 && (
        <div className="omnis-chip-row" style={{ gap: 6 }}>
          {parsed.metaChips.map((chip) => (
            <span key={chip.label} className="omnis-chip" style={{ fontSize: 11 }}>
              <strong style={{ color: "var(--gold-bright)", marginRight: 4 }}>{chip.label}:</strong>
              {chip.value}
            </span>
          ))}
        </div>
      )}

      {/* Structured Sections */}
      <AnimatePresence initial={false}>
        <motion.div
          key={expanded ? "expanded" : "preview"}
          initial={{ opacity: 0.7 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.2, ease: spatialEase }}
          style={{ display: "grid", gap: 10 }}
        >
          {visibleSections.map((sec) => (
            <div
              key={sec.heading}
              style={{
                padding: "10px 12px",
                borderRadius: 10,
                border: "1px solid var(--border)",
                background: "rgba(255,255,255,0.018)",
                display: "grid",
                gap: 8,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span className="eyebrow" style={{ margin: 0, fontSize: 10, color: "var(--gold-bright)" }}>
                  {sec.heading}
                </span>
                {sec.items.length > 0 && (
                  <span className="muted mono" style={{ fontSize: 10 }}>{sec.items.length}</span>
                )}
              </div>

              {sec.plain && (
                <p style={{ margin: 0, fontSize: 12.2, lineHeight: 1.55, color: "var(--text-secondary)" }}>
                  {sec.plain}
                </p>
              )}

              {sec.items.length > 0 && (
                <div style={{ display: "grid", gap: 7 }}>
                  {(expanded ? sec.items : sec.items.slice(0, 3)).map((item, idx) => (
                    <div
                      key={`${sec.heading}-${idx}`}
                      style={{
                        padding: "8px 10px",
                        borderRadius: 8,
                        border: "1px solid rgba(255,255,255,0.05)",
                        background: "rgba(5,5,5,0.28)",
                        display: "grid",
                        gap: 4,
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                        {item.title && (
                          <strong style={{ fontSize: 12.2, color: "var(--text-primary)" }}>
                            {item.title}
                          </strong>
                        )}
                        {item.priority && (
                          <span
                            className="mono"
                            style={{
                              fontSize: 9.5,
                              padding: "1px 7px",
                              borderRadius: 999,
                              border: `1px solid ${priorityColor(item.priority)}`,
                              color: priorityColor(item.priority),
                              textTransform: "uppercase",
                              flexShrink: 0,
                            }}
                          >
                            {item.priority}
                          </span>
                        )}
                      </div>
                      <p style={{ margin: 0, fontSize: 12, lineHeight: 1.5, color: "var(--text-secondary)" }}>
                        {item.body}
                      </p>
                      {(item.evidence || item.impact) && (
                        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", fontSize: 11, color: "var(--text-muted)", marginTop: 2 }}>
                          {item.evidence && <span>Evidence: {item.evidence}</span>}
                          {item.impact && <span style={{ color: "var(--cyan)" }}>Impact: {item.impact}</span>}
                        </div>
                      )}
                    </div>
                  ))}
                  {!expanded && sec.items.length > 3 && (
                    <button
                      type="button"
                      className="omnis-btn-subtle"
                      style={{ justifySelf: "start" }}
                      onClick={() => setExpanded(true)}
                    >
                      +{sec.items.length - 3} more in {sec.heading} →
                    </button>
                  )}
                </div>
              )}
            </div>
          ))}
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
