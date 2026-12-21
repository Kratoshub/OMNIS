import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

export type ReportDomain =
  | "identity"
  | "document"
  | "google"
  | "project"
  | "memory"
  | "workflow"
  | "briefing"
  | "general";

export type InsightKind = "finding" | "risk" | "decision" | "action" | "verified";

export interface ReportInsight {
  kind: InsightKind;
  label: string;
  detail: string;
}

export interface KnowledgeItem {
  label?: string;
  text: string;
  tag?: string;
  kind?: InsightKind;
}

export interface KnowledgeSection {
  id: string;
  title: string;
  items: KnowledgeItem[];
  paragraphs: string[];
  codeBlocks: Array<{ lang: string; code: string }>;
}

export interface ParsedIntelligenceReport {
  domain: ReportDomain;
  badge: string;
  title: string;
  summary: string;
  insights: ReportInsight[];
  sections: KnowledgeSection[];
  compact: boolean;
}

export interface RelatedContextChip {
  id: string;
  kind: "project" | "memory" | "document" | "email" | "workflow";
  label: string;
  to?: string;
}

export interface SuggestedAction {
  id: string;
  label: string;
  prompt?: string;
  to?: string;
}

interface IntelligenceReportProps {
  content: string;
  streaming?: boolean;
  userPrompt?: string;
  userAttachments?: string[];
  trace?: Record<string, unknown>;
  activeProjectName?: string;
  activeWorkflowLabel?: string;
  memoryCount?: number;
  googleConnected?: boolean;
  modelName?: string;
  confidenceLabel?: string | null;
  investigationMode?: boolean;
  onRunFollowUp?: (prompt: string) => void;
}

const DOMAIN_META: Record<ReportDomain, { badge: string; accent: "gold" | "cyan" | "emerald"; icon: string }> = {
  identity: { badge: "OMNIS IDENTITY", accent: "gold", icon: "✦" },
  document: { badge: "DOCUMENT INTELLIGENCE", accent: "cyan", icon: "◈" },
  google: { badge: "GOOGLE WORKSPACE INTELLIGENCE", accent: "gold", icon: "✦" },
  project: { badge: "PROJECT INTELLIGENCE", accent: "gold", icon: "⬡" },
  memory: { badge: "SECOND BRAIN ANALYSIS", accent: "cyan", icon: "◎" },
  workflow: { badge: "WORKFLOW INTELLIGENCE", accent: "emerald", icon: "◈" },
  briefing: { badge: "INTELLIGENCE BRIEFING", accent: "gold", icon: "✦" },
  general: { badge: "INTELLIGENCE REPORT", accent: "cyan", icon: "◈" },
};

const INSIGHT_LABELS: Record<InsightKind, string> = {
  finding: "INSIGHT",
  risk: "RISK",
  decision: "DECISION",
  action: "ACTION",
  verified: "VERIFIED",
};

function stripInlineMarkdown(text: string): string {
  return text
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/__([^_]+)__/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\*([^*]+)\*/g, "$1")
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, "$1")
    .trim();
}

function classifyInsightKind(text: string): InsightKind {
  const low = text.toLowerCase();
  if (/\b(risk|warning|error|fail|blocked|conflict|debt|bottleneck|missing|vulnerable|critical|overdue|urgent)\b/.test(low)) {
    return "risk";
  }
  if (/\b(recommend|next step|action|approve|should|todo|schedule|review|create|implement|migrate|fix)\b/.test(low)) {
    return "action";
  }
  if (/\b(decision|architecture|approach|trade-?off|compare|option|stack|design|strategy|pattern)\b/.test(low)) {
    return "decision";
  }
  if (/\b(verified|healthy|passed|completed|synced|ready|clean|active)\b/.test(low)) {
    return "verified";
  }
  return "finding";
}

function detectReportDomain(
  content: string,
  userPrompt: string,
  userAttachments: string[],
  trace: Record<string, unknown>,
): ReportDomain {
  const brainRoute = (trace.brain_route ?? null) as Record<string, unknown> | null;
  const primaryPartition = typeof brainRoute?.primary_domain === "string" ? brainRoute.primary_domain : "";
  if (primaryPartition) {
    const map: Record<string, ReportDomain> = {
      omnis_identity: "identity",
      session_briefing: "briefing",
      document_context: "document",
      project_brain: "project",
      google_workspace: "google",
      second_brain_memory: "memory",
      workflow_studio: "workflow",
      general_intelligence: "general",
    };
    if (map[primaryPartition]) {
      return map[primaryPartition];
    }
  }
  const combined = `${userPrompt} ${content}`.toLowerCase();
  if (
    userAttachments.length > 0
    || /\b(document|sheet|spreadsheet|pdf|attached|attachment|from this doc|from this file)\b/.test(userPrompt.toLowerCase())
  ) {
    return "document";
  }
  if (
    trace.google_suite
    || /google workspace|gmail inbox|upcoming google calendar|google drive, docs|google tasks/i.test(content)
    || /\b(gmail|google workspace|google docs|google drive|google calendar|google tasks|emails?)\b/.test(userPrompt.toLowerCase())
  ) {
    return "google";
  }
  if (
    trace.unified_workflow
    || trace.autonomous_workflow
    || /\b(workflow|9-stage|pipeline|build a |create a step-by-step|implementation plan)\b/.test(combined)
  ) {
    return "workflow";
  }
  if (
    /^(welcome back|good (morning|afternoon|evening)|morning briefing|afternoon briefing|evening briefing)/i.test(content.trim())
    || Boolean(trace.briefing)
  ) {
    return "briefing";
  }
  if (/\b(memory|memories|second brain|remember|recall|knowledge graph)\b/.test(userPrompt.toLowerCase())) {
    return "memory";
  }
  if (
    /\b(project|architecture|repository|repo|codebase|dependencies|technical debt|project health)\b/.test(combined)
  ) {
    return "project";
  }
  return "general";
}

function parseBulletItem(raw: string): KnowledgeItem {
  const cleaned = raw.replace(/^[-*•]\s+|^\d+\.\s+/, "").trim();
  // Pattern 1: **Label**: Description  OR  **Label** — Description
  const boldSplit = cleaned.match(/^\*\*([^*]{1,72})\*\*\s*(?:[:—–-]\s*|\s+)(.+)$/);
  if (boldSplit) {
    const label = stripInlineMarkdown(boldSplit[1]);
    const rest = stripInlineMarkdown(boldSplit[2]);
    const tagMatch = rest.match(/·\s*([A-Za-z0-9 _-]{2,20})$/);
    return {
      label,
      text: tagMatch ? rest.slice(0, tagMatch.index).trim() : rest,
      tag: tagMatch ? tagMatch[1].trim() : undefined,
      kind: classifyInsightKind(`${label} ${rest}`),
    };
  }
  // Pattern 2: Label: Description
  const colonSplit = cleaned.match(/^([^:]{2,48}):\s+(.+)$/);
  if (colonSplit && !colonSplit[1].includes("http")) {
    const label = stripInlineMarkdown(colonSplit[1]);
    const rest = stripInlineMarkdown(colonSplit[2]);
    return {
      label,
      text: rest,
      kind: classifyInsightKind(`${label} ${rest}`),
    };
  }
  const plain = stripInlineMarkdown(cleaned);
  return {
    text: plain,
    kind: classifyInsightKind(plain),
  };
}

export function parseIntelligenceReport(
  content: string,
  userPrompt = "",
  userAttachments: string[] = [],
  trace: Record<string, unknown> = {},
  activeProjectName?: string,
): ParsedIntelligenceReport {
  const trimmed = content.trim();
  const domain = detectReportDomain(trimmed, userPrompt, userAttachments, trace);
  const meta = DOMAIN_META[domain];

  const hasRichReportStructure =
    /(^|\n)#{1,4}\s+/m.test(trimmed)
    || /```/.test(trimmed);

  const hasStructure =
    hasRichReportStructure
    || /(^|\n)\s*([-*•]|\d+\.)\s+/m.test(trimmed)
    || /(^|\n)\*\*[^*\n]{2,64}\*\*:?\s*$/m.test(trimmed);

  // Fluid conversational, web-search, coding & identity mode:
  // General/identity answers render as clean, open Obsidian Editorial Markdown (with headings, lists, links & code blocks)
  // — never trapped in blocky report cards or dim nested boxes.
  const isFluidGeneralChat =
    (domain === "general" || domain === "identity")
    && !trace.conflicts;

  if (isFluidGeneralChat || (domain !== "briefing" && !hasStructure && trimmed.length < 130)) {
    return {
      domain,
      badge: meta.badge,
      title: "",
      summary: trimmed,
      insights: [],
      sections: [],
      compact: true,
    };
  }

  // Extract fenced code blocks safely with placeholders
  const extractedCode: Array<{ lang: string; code: string }> = [];
  const textWithPlaceholders = trimmed.replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (_m, lang, code) => {
    const idx = extractedCode.length;
    extractedCode.push({ lang: (lang || "code").trim(), code: String(code).trimEnd() });
    return `\n__OMNIS_CODE_BLOCK_${idx}__\n`;
  });

  const lines = textWithPlaceholders.split(/\r?\n/);
  let derivedTitle = "";
  const introParagraphs: string[] = [];
  const sections: KnowledgeSection[] = [];
  let currentSection: KnowledgeSection | null = null;

  const ensureSection = (title: string): KnowledgeSection => {
    const cleanTitle = stripInlineMarkdown(title).replace(/:$/, "").trim();
    const sec: KnowledgeSection = {
      id: `sec-${sections.length}-${cleanTitle.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`,
      title: cleanTitle || "Analysis Details",
      items: [],
      paragraphs: [],
      codeBlocks: [],
    };
    sections.push(sec);
    currentSection = sec;
    return sec;
  };

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) continue;

    // Code block placeholder
    const codePh = line.match(/^__OMNIS_CODE_BLOCK_(\d+)__$/);
    if (codePh) {
      const block = extractedCode[Number(codePh[1])];
      if (block) {
        const target = currentSection ?? ensureSection("Generated Code & Technical Reference");
        target.codeBlocks.push(block);
      }
      continue;
    }

    // Markdown heading (#, ##, ###, ####)
    const headingMatch = line.match(/^#{1,4}\s+(.+)$/);
    if (headingMatch) {
      const hText = stripInlineMarkdown(headingMatch[1]);
      if (!derivedTitle && sections.length === 0 && introParagraphs.length === 0) {
        derivedTitle = hText;
      } else {
        ensureSection(hText);
      }
      continue;
    }

    // Standalone bold section title: **Short-Term (6-12 months)** or **Gmail Inbox (3 matched):**
    const boldHeadingMatch = line.match(/^\*\*([^*\n]{2,80})\*\*:?$/);
    if (boldHeadingMatch) {
      ensureSection(boldHeadingMatch[1]);
      continue;
    }

    // Bullet or numbered list item
    if (/^([-*•]|\d+\.)\s+/.test(line)) {
      const target = currentSection ?? ensureSection(
        domain === "google"
          ? "Workspace Findings"
          : domain === "document"
            ? "Key Document Takeaways"
            : domain === "project"
              ? "Project & Architecture Insights"
              : "Key Findings",
      );
      target.items.push(parseBulletItem(line));
      continue;
    }

    // Normal paragraph line
    const cleanedLine = stripInlineMarkdown(line);
    const activeSec = sections.length > 0 ? sections[sections.length - 1] : null;
    if (!activeSec) {
      introParagraphs.push(cleanedLine);
    } else {
      activeSec.paragraphs.push(cleanedLine);
    }
  }

  // Derive a sharp executive title if no explicit heading existed
  if (!derivedTitle) {
    if (domain === "document" && userAttachments.length > 0) {
      derivedTitle = userAttachments[0].replace(/\.txt$/i, "");
    } else if (domain === "briefing") {
      derivedTitle = "Live Personal Intelligence Briefing";
    } else if (domain === "project" && activeProjectName) {
      derivedTitle = `${activeProjectName} — Project Analysis`;
    } else if (domain === "google") {
      derivedTitle = "Connected Workspace Intelligence";
    } else if (domain === "workflow") {
      derivedTitle = "Execution & Workflow Synthesis";
    } else if (domain === "memory") {
      derivedTitle = "Second Brain Memory Recall";
    } else if (userPrompt.trim().length > 0) {
      const shortQ = userPrompt.trim().replace(/\s+/g, " ");
      derivedTitle = shortQ.length > 68 ? `${shortQ.slice(0, 65)}…` : shortQ;
    } else {
      derivedTitle = "OMNIS Intelligence Synthesis";
    }
  }

  // Filter out raw boilerplate metadata labels (ID, Name, Root Path) so real findings surface first
  const isTrivialMetaLabel = (label: string) => {
    const norm = label.toLowerCase().replace(/[:*`_\s-]+/g, " ").trim();
    return (
      norm === "id"
      || norm === "project id"
      || norm === "name"
      || norm === "project name"
      || norm === "root path"
      || norm === "path"
      || norm === "workspace path"
      || norm === "created at"
      || norm === "updated at"
    );
  };

  // Build concise Executive Summary
  let summary = introParagraphs.join(" ").trim();
  if (!summary && sections.length > 0) {
    const firstParaSec = sections.find((s) => s.paragraphs.length > 0);
    if (firstParaSec) {
      summary = firstParaSec.paragraphs[0];
      // Avoid duplicating the exact same Executive Summary paragraph inside the first section
      firstParaSec.paragraphs = firstParaSec.paragraphs.slice(1);
    } else {
      const meaningfulItems = sections
        .flatMap((s) => s.items)
        .filter((it) => !isTrivialMetaLabel(it.label || "") && it.text.trim().length > 16);
      if (meaningfulItems.length > 0) {
        summary = meaningfulItems
          .slice(0, 2)
          .map((it) => (it.label ? `${it.label}: ${it.text}` : it.text))
          .join(" · ");
      } else {
        summary = `Synthesized ${sections.reduce((acc, s) => acc + s.items.length, 0)} structured insight(s) across ${sections.length} intelligence section(s).`;
      }
    }
  }

  // Extract 2–4 high-signal Key Insights for the top Insight Strip
  const insights: ReportInsight[] = [];
  const seenInsightKeys = new Set<string>();
  const pushInsight = (kind: InsightKind, label: string, detail: string) => {
    const key = `${label.toLowerCase()}|${detail.slice(0, 32).toLowerCase()}`;
    if (seenInsightKeys.has(key) || insights.length >= 4) return;
    seenInsightKeys.add(key);
    insights.push({ kind, label, detail });
  };

  // First pass: high-signal non-boilerplate items with diverse labels (never repeat the same fallback section title 4x)
  const seenFallbackTitles = new Set<string>();
  for (const sec of sections) {
    for (const item of sec.items) {
      if (insights.length >= 4) break;
      const hasExplicitLabel = Boolean(item.label && item.label.trim());
      const lbl = item.label || sec.title;
      if (isTrivialMetaLabel(lbl)) continue;
      if (!hasExplicitLabel) {
        const fbKey = lbl.toLowerCase();
        if (seenFallbackTitles.has(fbKey)) continue;
        seenFallbackTitles.add(fbKey);
      }
      const det = item.text.length > 110 ? `${item.text.slice(0, 107)}…` : item.text;
      pushInsight(item.kind ?? "finding", lbl, det);
    }
    if (insights.length >= 4) break;
  }

  // Fallback pass only if zero non-boilerplate items existed
  if (insights.length === 0) {
    for (const sec of sections) {
      for (const item of sec.items) {
        if (insights.length >= 4) break;
        const lbl = item.label || sec.title;
        const det = item.text.length > 110 ? `${item.text.slice(0, 107)}…` : item.text;
        pushInsight(item.kind ?? "finding", lbl, det);
      }
      if (insights.length >= 4) break;
    }
  }

  // For briefing sentences (e.g. "0 approval(s), 3 active mission(s), 8 open task(s)"), parse crisp metric chips!
  if (domain === "briefing" && insights.length === 0) {
    const metrics = trimmed.match(/\d+\s+(?:[a-z-]+\s+)?(?:approval|mission|task|email|meeting|doc|project|memory|workflow)[a-z()]*/gi) ?? [];
    for (const m of metrics.slice(0, 4)) {
      const cleanMetric = m.replace(/\(s\)/g, "s");
      pushInsight(classifyInsightKind(cleanMetric), "LIVE STATUS", cleanMetric);
    }
  }

  return {
    domain,
    badge: meta.badge,
    title: derivedTitle,
    summary,
    insights,
    sections,
    compact: false,
  };
}

export function IntelligenceReport({
  content,
  streaming = false,
  userPrompt = "",
  userAttachments = [],
  trace = {},
  activeProjectName,
  activeWorkflowLabel,
  memoryCount = 0,
  googleConnected = false,
  modelName,
  confidenceLabel,
  investigationMode = false,
  onRunFollowUp,
}: IntelligenceReportProps) {
  const [showRaw, setShowRaw] = useState(false);
  const [showAnalysis, setShowAnalysis] = useState(investigationMode);
  const [copiedCodeKey, setCopiedCodeKey] = useState<string | null>(null);
  const [collapsedSections, setCollapsedSections] = useState<Record<string, boolean>>({});

  useEffect(() => {
    setShowAnalysis(investigationMode);
  }, [investigationMode]);

  const parsed = useMemo(
    () => parseIntelligenceReport(content, userPrompt, userAttachments, trace, activeProjectName),
    [content, userPrompt, userAttachments, trace, activeProjectName],
  );

  const meta = DOMAIN_META[parsed.domain];

  const relatedChips = useMemo<RelatedContextChip[]>(() => {
    const chips: RelatedContextChip[] = [];
    if (activeProjectName) {
      chips.push({ id: "rel-proj", kind: "project", label: `Project Brain · ${activeProjectName}`, to: "/brain" });
    }
    if (memoryCount > 0) {
      chips.push({ id: "rel-mem", kind: "memory", label: `Second Brain · ${memoryCount} nodes`, to: "/memory" });
    }
    if (userAttachments.length > 0) {
      for (const att of userAttachments.slice(0, 2)) {
        chips.push({ id: `rel-att-${att}`, kind: "document", label: att.replace(/\.txt$/i, "") });
      }
    }
    if (googleConnected && (parsed.domain === "google" || parsed.domain === "document" || parsed.domain === "briefing")) {
      chips.push({ id: "rel-gws", kind: "email", label: "Google Workspace · Synced", to: "/google" });
    }
    if (activeWorkflowLabel) {
      chips.push({ id: "rel-wf", kind: "workflow", label: `Workflow · ${activeWorkflowLabel}`, to: "/workflows" });
    }
    return chips.slice(0, 5);
  }, [activeProjectName, memoryCount, userAttachments, googleConnected, parsed.domain, activeWorkflowLabel]);

  const suggestedActions = useMemo<SuggestedAction[]>(() => {
    switch (parsed.domain) {
      case "identity":
        return [
          { id: "act-id-priv", label: "Explain OMNIS privacy model", prompt: "How does OMNIS protect my data and privacy?" },
          { id: "act-id-brain", label: "Open Project Brain →", to: "/brain" },
          { id: "act-id-studio", label: "Open Workflow Studio →", to: "/workflows" },
        ];
      case "document":
        return [
          { id: "act-doc-risks", label: "Identify key risks", prompt: "Identify key risks and gaps in this document" },
          { id: "act-doc-actions", label: "Extract action items", prompt: "Extract concrete action items from this document" },
          { id: "act-doc-gws", label: "Open Google Workspace →", to: "/google" },
        ];
      case "google":
        return [
          { id: "act-gws-tasks", label: "Check pending tasks", prompt: "Check my Google Workspace for pending tasks" },
          { id: "act-gws-hub", label: "Open Google Workspace →", to: "/google" },
        ];
      case "project":
        return [
          { id: "act-proj-plan", label: "Generate step-by-step plan", prompt: "Create a step-by-step engineering plan for this project" },
          { id: "act-proj-brain", label: "Open Project Brain →", to: "/brain" },
          { id: "act-proj-studio", label: "Workflow Studio →", to: "/workflows" },
        ];
      case "memory":
        return [
          { id: "act-mem-brain", label: "Open Second Brain →", to: "/memory" },
          { id: "act-mem-proj", label: "Connect to active project", prompt: "Analyze how these memories relate to this project" },
        ];
      case "workflow":
        return [
          { id: "act-wf-studio", label: "Open Workflow Studio →", to: "/workflows" },
          { id: "act-wf-risks", label: "Review architectural risks", prompt: "Analyze architectural risks for this project" },
        ];
      case "briefing":
        return [
          { id: "act-br-proj", label: "Analyze active project", prompt: "Analyze this project's architecture, files, and risks" },
          { id: "act-br-gws", label: "Check Google Workspace", prompt: "Check my Google Workspace for recent emails and docs" },
          { id: "act-br-studio", label: "Workflow Studio →", to: "/workflows" },
        ];
      default: {
        const cleanTopic = (parsed.title || "").replace(/…$/, "").trim();
        return [
          {
            id: "act-gen-plan",
            label: "Turn into an action plan",
            prompt: cleanTopic
              ? `Create a clear step-by-step action plan based on your previous answer about: ${cleanTopic}`
              : "Create a clear step-by-step action plan based on this analysis",
          },
        ];
      }
    }
  }, [parsed.domain, parsed.title]);

  const toggleSection = (id: string) => {
    setCollapsedSections((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const handleCopyCode = (key: string, code: string) => {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      void navigator.clipboard.writeText(code).catch(() => {});
    }
    setCopiedCodeKey(key);
    window.setTimeout(() => setCopiedCodeKey((cur) => (cur === key ? null : cur)), 1600);
  };

  // Live Streaming Frame — clean progressive synthesis state
  if (streaming) {
    return (
      <div className="omnis-ir-streaming" data-testid="intelligence-report-streaming">
        <div className="omnis-ir-stream-bar">
          <span className="live-dot cyan" />
          <span className="eyebrow" style={{ margin: 0, color: "var(--cyan)" }}>
            SYNTHESIZING INTELLIGENCE REPORT…
          </span>
        </div>
        <div className="omnis-ir-summary-text" style={{ whiteSpace: "pre-wrap" }}>
          {content ? stripInlineMarkdown(content) : "Analyzing project context, memory graph, and connected workspace…"}
        </div>
      </div>
    );
  }

  // Fluid editorial Markdown view (clean, bright, non-blocky prose, headings, lists, links & copyable code blocks)
  if (parsed.compact) {
    const renderFluidInline = (line: string) => {
      const parts = line.split(/(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\(https?:\/\/[^\s)]+\)|https?:\/\/[^\s)]+)/g);
      return parts.map((part, idx) => {
        if (!part) return null;
        const boldM = part.match(/^\*\*([^*]+)\*\*$/);
        if (boldM) return <strong key={idx} style={{ color: "var(--text-primary)", fontWeight: 600 }}>{boldM[1]}</strong>;
        const codeM = part.match(/^`([^`]+)`$/);
        if (codeM) {
          return (
            <code
              key={idx}
              className="mono"
              style={{
                padding: "1px 5px",
                borderRadius: 5,
                fontSize: "0.9em",
                background: "rgba(56, 232, 255, 0.09)",
                color: "var(--cyan)",
              }}
            >
              {codeM[1]}
            </code>
          );
        }
        const mdLink = part.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/);
        if (mdLink) {
          return (
            <a
              key={idx}
              href={mdLink[2]}
              target="_blank"
              rel="noopener noreferrer"
              style={{ color: "var(--cyan)", textDecoration: "underline", wordBreak: "break-word" }}
            >
              {mdLink[1]} ↗
            </a>
          );
        }
        if (/^https?:\/\/[^\s)]+$/.test(part)) {
          return (
            <a
              key={idx}
              href={part}
              target="_blank"
              rel="noopener noreferrer"
              style={{ color: "var(--cyan)", textDecoration: "underline", wordBreak: "break-all" }}
            >
              {part}
            </a>
          );
        }
        return <span key={idx}>{part}</span>;
      });
    };

    // Split into text segments and fenced code blocks cleanly
    const segments: Array<{ kind: "text"; text: string } | { kind: "code"; lang: string; code: string }> = [];
    const fenceRe = /```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g;
    let lastIdx = 0;
    let m: RegExpExecArray | null;
    while ((m = fenceRe.exec(parsed.summary)) !== null) {
      if (m.index > lastIdx) {
        segments.push({ kind: "text", text: parsed.summary.slice(lastIdx, m.index) });
      }
      segments.push({ kind: "code", lang: (m[1] || "code").trim(), code: m[2].trimEnd() });
      lastIdx = m.index + m[0].length;
    }
    if (lastIdx < parsed.summary.length) {
      segments.push({ kind: "text", text: parsed.summary.slice(lastIdx) });
    }

    return (
      <div
        className="omnis-ir-compact"
        data-testid="intelligence-report-compact"
        style={{ display: "grid", gap: 8, lineHeight: 1.66, color: "var(--text-primary)" }}
      >
        {segments.map((seg, sIdx) => {
          if (seg.kind === "code") {
            const codeKey = `fluid-code-${sIdx}`;
            return (
              <div key={codeKey} className="omnis-ir-code-card" style={{ margin: "4px 0" }}>
                <div className="omnis-ir-code-head">
                  <span className="mono">{seg.lang}</span>
                  <button
                    type="button"
                    className="omnis-ir-raw-btn"
                    onClick={() => handleCopyCode(codeKey, seg.code)}
                  >
                    {copiedCodeKey === codeKey ? "✓ Copied" : "Copy"}
                  </button>
                </div>
                <pre className="omnis-ir-code-pre"><code>{seg.code}</code></pre>
              </div>
            );
          }

          const fluidLines = seg.text.split(/\r?\n/);
          return (
            <div key={`text-${sIdx}`} style={{ display: "grid", gap: 6 }}>
              {fluidLines.map((rawLine, idx) => {
                const ln = rawLine.trim();
                if (!ln || /^[-*_]{3,}$/.test(ln)) return null;
                const headingM = ln.match(/^#{1,4}\s+(.+)$/);
                if (headingM) {
                  return (
                    <h4
                      key={idx}
                      style={{
                        margin: idx === 0 ? "0 0 2px" : "8px 0 2px",
                        fontSize: 14.5,
                        fontWeight: 650,
                        color: "var(--gold-bright)",
                        letterSpacing: "-0.01em",
                      }}
                    >
                      {stripInlineMarkdown(headingM[1])}
                    </h4>
                  );
                }
                const bulletM = ln.match(/^([-*•]|\d+\.)\s+(.+)$/);
                if (bulletM) {
                  return (
                    <div key={idx} style={{ display: "flex", gap: 9, paddingLeft: 2 }}>
                      <span style={{ color: "var(--gold-bright)", fontWeight: 600, flexShrink: 0 }}>
                        {/^\d+\./.test(bulletM[1]) ? bulletM[1] : "•"}
                      </span>
                      <span style={{ color: "var(--text-primary)" }}>{renderFluidInline(bulletM[2])}</span>
                    </div>
                  );
                }
                return <div key={idx} style={{ color: "var(--text-primary)" }}>{renderFluidInline(ln)}</div>;
              })}
            </div>
          );
        })}
      </div>
    );
  }

  // Optional Raw Text toggle view
  if (showRaw) {
    return (
      <div className="omnis-ir-root" data-testid="intelligence-report">
        <div className="omnis-ir-header omnis-ir-stage-1">
          <div className="omnis-ir-header-left">
            <span className={`omnis-ir-badge is-${meta.accent}`}>
              {meta.icon} {parsed.badge}
            </span>
            <h4 className="omnis-ir-title">{parsed.title}</h4>
          </div>
          <button
            type="button"
            className="omnis-ir-raw-btn"
            onClick={() => setShowRaw(false)}
          >
            ◈ Report View
          </button>
        </div>
        <pre className="omnis-ir-raw-pre">{content}</pre>
      </div>
    );
  }

  const brainRoute = (trace.brain_route ?? null) as Record<string, unknown> | null;
  const evInsight = (trace.evidence_insight ?? null) as Record<string, unknown> | null;
  const partitionLabel = typeof brainRoute?.domain_label === "string" ? brainRoute.domain_label : "";
  const executionMode = typeof brainRoute?.execution_mode === "string" ? brainRoute.execution_mode : "";
  const isFastPath = Boolean(brainRoute?.fast_path);
  const routeTotalMs = typeof brainRoute?.total_ms === "number" ? brainRoute.total_ms : null;
  const secondaryLabels = Array.isArray(brainRoute?.secondary_labels)
    ? (brainRoute.secondary_labels as string[])
    : [];
  const evCount = typeof evInsight?.evidence_count === "number" ? evInsight.evidence_count : null;
  const evFreshness = typeof evInsight?.freshness === "string" ? evInsight.freshness : null;

  const hasExpandableDetails =
    parsed.sections.length > 0
    || relatedChips.length > 0
    || Boolean(partitionLabel)
    || evCount !== null;

  return (
    <div className="omnis-ir-root" data-testid="intelligence-report" data-report-domain={parsed.domain}>
      {/* STAGE 1: CALM ANALYSIS HEADER (Diagnostics progressively disclosed in Analysis / Investigation Mode) */}
      <div className="omnis-ir-header omnis-ir-stage-1">
        <div className="omnis-ir-header-left">
          <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
            <span className={`omnis-ir-badge is-${meta.accent}`}>
              {meta.icon} {parsed.badge}
            </span>
            {showAnalysis && partitionLabel && (
              <span
                className={`omnis-ir-conf-pill ${isFastPath ? "is-fast-path" : ""}`}
                data-testid="brain-partition-pill"
                title={typeof brainRoute?.reason === "string" ? brainRoute.reason : undefined}
              >
                <span className={`live-dot ${isFastPath ? "emerald" : "cyan"}`} />
                {partitionLabel}
                {secondaryLabels.length > 0 ? ` + ${secondaryLabels.join(" + ")}` : ""}
                {executionMode ? ` · ${executionMode}` : ""}
                {routeTotalMs !== null ? ` · ${Math.round(routeTotalMs)}ms` : ""}
              </span>
            )}
            {showAnalysis && evCount !== null && (
              <span className="omnis-ir-conf-pill" data-testid="evidence-count-pill">
                <span className={`live-dot ${evFreshness === "fresh" ? "emerald" : evFreshness === "stale" ? "amber" : "cyan"}`} />
                {evCount} evidence{evFreshness ? ` · ${evFreshness}` : ""}
              </span>
            )}
          </div>
          <h4 className="omnis-ir-title">{parsed.title}</h4>
        </div>
        <div className="omnis-ir-header-meta">
          {showAnalysis && confidenceLabel && (
            <span className="omnis-ir-conf-pill" title="Calibrated verification confidence">
              <span className="live-dot emerald" /> {confidenceLabel}
            </span>
          )}
          {showAnalysis && modelName && (
            <span className="omnis-ir-model-pill mono">{modelName}</span>
          )}
          {showAnalysis && (
            <button
              type="button"
              className="omnis-ir-raw-btn"
              onClick={() => setShowRaw(true)}
              title="Toggle raw text view"
            >
              Raw
            </button>
          )}
          {hasExpandableDetails && (
            <button
              type="button"
              className="omnis-ir-raw-btn"
              onClick={() => setShowAnalysis((v) => !v)}
              data-testid="ir-show-analysis-toggle"
            >
              {showAnalysis ? "Hide Analysis ▴" : "Show Analysis →"}
            </button>
          )}
        </div>
      </div>

      {/* STAGE 2: EXECUTIVE SUMMARY CARD + KEY INSIGHT CHIPS (Always visible — Levels 1 & 2) */}
      {parsed.summary && (
        <section className="omnis-ir-summary-card omnis-ir-stage-2">
          <div className="omnis-ir-section-eyebrow">
            <span className="live-dot gold" /> EXECUTIVE SUMMARY
          </div>
          <p className="omnis-ir-summary-text">{parsed.summary}</p>
        </section>
      )}

      {parsed.insights.length > 0 && (parsed.sections.length === 0 || parsed.domain === "briefing") && (
        <div className="omnis-ir-insights-grid omnis-ir-stage-2">
          {parsed.insights.slice(0, showAnalysis ? 4 : 3).map((ins, idx) => (
            <div key={`${ins.label}-${idx}`} className={`omnis-ir-insight-chip is-${ins.kind}`}>
              <div className="omnis-ir-insight-top">
                <span className={`omnis-ir-kind-tag is-${ins.kind}`}>
                  {INSIGHT_LABELS[ins.kind]}
                </span>
                <span className="omnis-ir-insight-label">{ins.label}</span>
              </div>
              <div className="omnis-ir-insight-detail">{ins.detail}</div>
            </div>
          ))}
        </div>
      )}

      {/* STAGE 3: OPEN EDITORIAL KNOWLEDGE SECTIONS (Always visible — never hide the main answer!) */}
      {parsed.sections.length > 0 && (
        <div className="omnis-ir-sections omnis-ir-stage-3">
          {parsed.sections.map((sec, sIdx) => {
            const isCollapsed = collapsedSections[sec.id] ?? sIdx >= 5;
            const totalUnits = sec.items.length + sec.codeBlocks.length;
            return (
              <section key={sec.id} className="omnis-ir-section-card">
                <button
                  type="button"
                  className="omnis-ir-section-head"
                  onClick={() => toggleSection(sec.id)}
                  aria-expanded={!isCollapsed}
                >
                  <div className="omnis-ir-section-head-left">
                    <span className="omnis-ir-section-dot" />
                    <span className="omnis-ir-section-title">{sec.title}</span>
                    {totalUnits > 0 && (
                      <span className="omnis-ir-section-count">{totalUnits}</span>
                    )}
                  </div>
                  <span className="omnis-ir-chevron">{isCollapsed ? "▸" : "▾"}</span>
                </button>

                {!isCollapsed && (
                  <div className="omnis-ir-section-body">
                    {sec.paragraphs.map((p, pIdx) => (
                      <p key={pIdx} className="omnis-ir-section-para">{p}</p>
                    ))}

                    {sec.items.length > 0 && (
                      <div className="omnis-ir-items-list">
                        {sec.items.map((item, iIdx) => (
                          <div key={iIdx} className={`omnis-ir-item-row is-${item.kind ?? "finding"}`}>
                            <span className={`omnis-ir-item-indicator is-${item.kind ?? "finding"}`} />
                            <div className="omnis-ir-item-content">
                              {item.label && (
                                <strong className="omnis-ir-item-label">{item.label}</strong>
                              )}
                              <span className="omnis-ir-item-text">{item.text}</span>
                            </div>
                            {item.tag && (
                              <span className="omnis-ir-item-tag">{item.tag}</span>
                            )}
                          </div>
                        ))}
                      </div>
                    )}

                    {sec.codeBlocks.map((cb, cIdx) => {
                      const codeKey = `${sec.id}-code-${cIdx}`;
                      return (
                        <div key={codeKey} className="omnis-ir-code-card">
                          <div className="omnis-ir-code-head">
                            <span className="mono">{cb.lang}</span>
                            <button
                              type="button"
                              className="omnis-ir-raw-btn"
                              onClick={() => handleCopyCode(codeKey, cb.code)}
                            >
                              {copiedCodeKey === codeKey ? "✓ Copied" : "Copy"}
                            </button>
                          </div>
                          <pre className="omnis-ir-code-pre"><code>{cb.code}</code></pre>
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>
            );
          })}
        </div>
      )}

      {/* STAGE 4: RELATED KNOWLEDGE FOOTER (Disclosed in Analysis / Investigation Mode) */}
      {showAnalysis && relatedChips.length > 0 && (
        <div className="omnis-ir-related omnis-ir-stage-4">
          <span className="omnis-ir-related-label">RELATED CONTEXT</span>
          <div className="omnis-ir-related-chips">
            {relatedChips.map((chip) =>
              chip.to ? (
                <Link key={chip.id} to={chip.to} className={`omnis-ir-rel-chip is-${chip.kind}`}>
                  {chip.label}
                </Link>
              ) : (
                <span key={chip.id} className={`omnis-ir-rel-chip is-${chip.kind}`}>
                  {chip.label}
                </span>
              ),
            )}
          </div>
        </div>
      )}

      {/* STAGE 5: SUGGESTED NEXT ACTIONS (Always visible — clean executive actions) */}
      {suggestedActions.length > 0 && (
        <div className="omnis-ir-actions omnis-ir-stage-5">
          {suggestedActions.map((act) =>
            act.to ? (
              <Link key={act.id} to={act.to} className="omnis-ir-action-btn">
                {act.label}
              </Link>
            ) : (
              <button
                key={act.id}
                type="button"
                className="omnis-ir-action-btn"
                onClick={() => act.prompt && onRunFollowUp?.(act.prompt)}
              >
                ✦ {act.label}
              </button>
            ),
          )}
        </div>
      )}
    </div>
  );
}
