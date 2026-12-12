import { useMemo, useState } from "react";
import type { Json } from "../api/client";

export interface ConstellationNode {
  id: string;
  label: string;
  kind: "architecture" | "dependency" | "symbol" | "memory";
  detail: string;
}

interface ProjectConstellationProps {
  projectName: string;
  graph?: Json | null;
  architecture?: Json | null;
  memoryCount?: number;
  compact?: boolean;
}

export function ProjectConstellation({
  projectName,
  graph,
  architecture,
  memoryCount = 0,
  compact = false,
}: ProjectConstellationProps) {
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const nodes = useMemo<ConstellationNode[]>(() => {
    const collected: ConstellationNode[] = [];
    const seen = new Set<string>();
    const pushNode = (node: ConstellationNode) => {
      if (seen.has(node.id) || collected.length >= (compact ? 8 : 12)) return;
      seen.add(node.id);
      collected.push(node);
    };

    const rawNodes = Array.isArray(graph?.nodes) ? (graph.nodes as Record<string, unknown>[]) : [];
    for (const n of rawNodes) {
      const label = String(n.label ?? n.id ?? "").trim();
      if (!label) continue;
      const t = String(n.type ?? "symbol").toLowerCase();
      pushNode({
        id: String(n.id ?? label),
        label: label.length > 18 ? `${label.slice(0, 17)}…` : label,
        kind: t.includes("dep") ? "dependency" : t.includes("file") || t.includes("service") ? "architecture" : "symbol",
        detail: String(n.detail ?? `${t} node in ${projectName}`),
      });
    }

    const langs = Array.isArray(architecture?.languages) ? architecture.languages.map(String) : [];
    const fws = Array.isArray(architecture?.frameworks) ? architecture.frameworks.map(String) : [];
    const deps = Array.isArray(architecture?.dependencies) ? architecture.dependencies.map(String) : [];

    for (const fw of [...fws, ...langs]) {
      pushNode({
        id: `arch-${fw}`,
        label: fw,
        kind: "architecture",
        detail: `Detected core stack layer in ${projectName}`,
      });
    }
    for (const dep of deps) {
      pushNode({
        id: `dep-${dep}`,
        label: dep.length > 16 ? `${dep.slice(0, 15)}…` : dep,
        kind: "dependency",
        detail: `Indexed repository dependency`,
      });
    }
    if (memoryCount > 0) {
      pushNode({
        id: "mem-hub",
        label: `${memoryCount} Memories`,
        kind: "memory",
        detail: `Grounded personal & architectural memories linked to this workspace`,
      });
    }

    return collected;
  }, [graph, architecture, memoryCount, projectName, compact]);

  const width = compact ? 340 : 620;
  const height = compact ? 200 : 280;
  const cx = width / 2;
  const cy = height / 2;

  const positioned = useMemo(() => {
    const rx = compact ? 124 : 232;
    const ry = compact ? 70 : 102;
    return nodes.map((node, i) => {
      const angle = (i / Math.max(nodes.length, 1)) * Math.PI * 2 - Math.PI / 2;
      const ringFactor = i % 2 === 0 ? 1 : 0.78;
      const x = cx + Math.cos(angle) * rx * ringFactor;
      const y = cy + Math.sin(angle) * ry * ringFactor;
      const cpx = cx + Math.cos(angle + 0.25) * rx * 0.45;
      const cpy = cy + Math.sin(angle + 0.25) * ry * 0.45;
      return { ...node, x, y, cpx, cpy };
    });
  }, [nodes, cx, cy, compact]);

  const selected = positioned.find((n) => n.id === selectedId) ?? null;

  return (
    <div className="omnis-constellation-wrap" data-testid="project-constellation">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="omnis-constellation-svg"
        role="img"
        aria-label={`Project Brain neural constellation for ${projectName}`}
      >
        <defs>
          <radialGradient id="constellationHubGlow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#38e8ff" stopOpacity="0.65" />
            <stop offset="55%" stopColor="#ecd289" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#050505" stopOpacity="0" />
          </radialGradient>
        </defs>

        {/* Subtle orbital constellation guide rings */}
        <ellipse
          cx={cx}
          cy={cy}
          rx={compact ? 124 : 232}
          ry={compact ? 70 : 102}
          fill="none"
          stroke="rgba(216,184,99,0.14)"
          strokeDasharray="3 5"
        />
        <ellipse
          cx={cx}
          cy={cy}
          rx={compact ? 76 : 140}
          ry={compact ? 44 : 64}
          fill="none"
          stroke="rgba(56,232,255,0.12)"
        />

        {/* Animated optical-fiber electric-cyan energy filaments */}
        {positioned.map((node, idx) => {
          const isSelected = node.id === selectedId;
          const stroke =
            node.kind === "memory"
              ? "#ecd289"
              : node.kind === "dependency"
                ? "#7dd3fc"
                : "#38e8ff";
          const d = `M ${cx} ${cy} Q ${node.cpx} ${node.cpy} ${node.x} ${node.y}`;
          return (
            <g key={`edge-${node.id}`}>
              <path
                d={d}
                fill="none"
                stroke={stroke}
                strokeOpacity={isSelected ? 0.72 : 0.28}
                strokeWidth={isSelected ? 1.8 : 1.1}
              />
              <path
                d={d}
                fill="none"
                stroke={stroke}
                strokeWidth={isSelected ? 2.2 : 1.4}
                className="omnis-filament-pulse"
                style={{ animationDelay: `${(idx % 5) * 0.45}s` }}
              />
            </g>
          );
        })}

        {/* Central Brushed-Gold Project Core Hub */}
        <circle cx={cx} cy={cy} r={compact ? 32 : 42} fill="url(#constellationHubGlow)" />
        <circle
          cx={cx}
          cy={cy}
          r={compact ? 15 : 19}
          fill="rgba(10, 14, 21, 0.9)"
          stroke="#ecd289"
          strokeWidth="1.8"
        />
        <circle cx={cx} cy={cy} r={compact ? 5.5 : 7} fill="#38e8ff" />
        <text
          x={cx}
          y={cy + (compact ? 28 : 34)}
          textAnchor="middle"
          fill="var(--gold-bright)"
          fontSize={compact ? 9.5 : 11}
          fontWeight="600"
        >
          {projectName.length > 20 ? `${projectName.slice(0, 19)}…` : projectName}
        </text>

        {/* Interactive Orbital Nodes */}
        {positioned.map((node) => {
          const isSelected = node.id === selectedId;
          const color =
            node.kind === "memory"
              ? "#ecd289"
              : node.kind === "architecture"
                ? "#38e8ff"
                : "#a5b4fc";
          return (
            <g
              key={node.id}
              className="omnis-constellation-node"
              role="button"
              tabIndex={0}
              aria-label={`${node.kind}: ${node.label}`}
              onClick={() => setSelectedId(isSelected ? null : node.id)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  setSelectedId(isSelected ? null : node.id);
                }
              }}
            >
              <circle
                cx={node.x}
                cy={node.y}
                r={isSelected ? 8.5 : 6}
                fill="rgba(8, 11, 17, 0.92)"
                stroke={color}
                strokeWidth={isSelected ? 2.2 : 1.5}
              />
              <circle cx={node.x} cy={node.y} r={isSelected ? 3.2 : 2.2} fill={color} />
              <text
                x={node.x}
                y={node.y + (node.y < cy ? -11 : 17)}
                textAnchor="middle"
                fill="var(--text-primary)"
                fontSize={compact ? 9 : 10.5}
                fontWeight={isSelected ? "650" : "500"}
              >
                {node.label}
              </text>
            </g>
          );
        })}
      </svg>

      {nodes.length === 0 ? (
        <p className="muted" style={{ margin: "6px 0 0", textAlign: "center", fontSize: 11.5 }}>
          Run <strong>Analyze Architecture</strong> to illuminate live repository nodes &amp; optical filaments.
        </p>
      ) : selected ? (
        <div className="omnis-constellation-detail">
          <span className="badge badge-cyan" style={{ textTransform: "uppercase" }}>{selected.kind}</span>
          <strong>{selected.label}</strong>
          <span className="muted">{selected.detail}</span>
        </div>
      ) : (
        <p className="muted" style={{ margin: "6px 0 0", textAlign: "center", fontSize: 11 }}>
          Click any glowing constellation node to inspect its architecture link.
        </p>
      )}
    </div>
  );
}
