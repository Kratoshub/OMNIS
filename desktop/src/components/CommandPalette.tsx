import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { spatialEase } from "../motion";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";

interface CommandItem {
  id: string;
  label: string;
  group: string;
  hint: string;
  run: () => void;
}

export function CommandPalette() {
  const navigate = useNavigate();
  const open = useCoreStore((s) => s.commandPaletteOpen);
  const toggleCommandPalette = useCoreStore((s) => s.toggleCommandPalette);
  const toggleProjectBrain = useCoreStore((s) => s.toggleProjectBrain);
  const toggleTheme = useCoreStore((s) => s.toggleTheme);
  const setWorkspaceMode = useCoreStore((s) => s.setWorkspaceMode);
  const replayIntro = useCoreStore((s) => s.replayIntro);
  const projects = useAppStore((s) => s.projects);
  const setActiveProject = useAppStore((s) => s.setActiveProject);

  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        toggleCommandPalette();
      } else if (e.key === "Escape" && open) {
        toggleCommandPalette(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, toggleCommandPalette]);

  useEffect(() => {
    if (open) {
      setQuery("");
      setActiveIndex(0);
      window.setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [open]);

  const items = useMemo<CommandItem[]>(() => {
    const go = (path: string) => () => {
      toggleCommandPalette(false);
      navigate(path);
    };
    const base: CommandItem[] = [
      { id: "home", label: "Home — Living Core Hub", group: "Navigate", hint: "/", run: go("/") },
      { id: "workspace", label: "AI Workspace — Converse & Build", group: "Navigate", hint: "/workspace", run: go("/workspace") },
      { id: "workflows", label: "Workflow Studio — 9-Stage Synthesis", group: "Navigate", hint: "/workflows", run: go("/workflows") },
      { id: "projects", label: "Project Intelligence Center", group: "Navigate", hint: "/projects", run: go("/projects") },
      { id: "memory", label: "Memory Bank — Second Brain", group: "Navigate", hint: "/memory", run: go("/memory") },
      { id: "models", label: "Model Manager — Local & Online AI", group: "Navigate", hint: "/models", run: go("/models") },
      { id: "google", label: "Google Workspace Intelligence Center", group: "Navigate", hint: "/google", run: go("/google") },
      { id: "activity", label: "Activity, Approvals & Executions", group: "Navigate", hint: "/activity", run: go("/activity") },
      { id: "settings", label: "Settings — Appearance, Plugins & Google", group: "Navigate", hint: "/settings", run: go("/settings") },
      {
        id: "brain",
        label: "Toggle Floating Project Brain",
        group: "Action",
        hint: "Panel",
        run: () => {
          toggleCommandPalette(false);
          toggleProjectBrain();
        },
      },
      {
        id: "theme",
        label: "Switch Obsidian Dark / Alabaster Light Theme",
        group: "Action",
        hint: "Theme",
        run: () => {
          toggleCommandPalette(false);
          toggleTheme();
        },
      },
      {
        id: "mode-builder",
        label: "Switch to Builder Workspace Mode",
        group: "Mode",
        hint: "Ctrl+2",
        run: () => {
          toggleCommandPalette(false);
          setWorkspaceMode("builder");
        },
      },
      {
        id: "intro",
        label: "Replay Cinematic OMNIS Intro",
        group: "Action",
        hint: "Intro",
        run: () => {
          toggleCommandPalette(false);
          replayIntro();
        },
      },
    ];
    for (const p of projects) {
      base.push({
        id: `proj-${p.id}`,
        label: `Activate Project: ${p.name}`,
        group: "Project",
        hint: "Project Brain",
        run: () => {
          setActiveProject(p.id);
          toggleProjectBrain(true);
          toggleCommandPalette(false);
        },
      });
    }
    const q = query.trim().toLowerCase();
    if (!q) return base;
    const filtered = base.filter(
      (i) => i.label.toLowerCase().includes(q) || i.group.toLowerCase().includes(q),
    );
    if (q.length > 2) {
      filtered.push({
        id: "ask-omnis",
        label: `Ask OMNIS: "${query.trim()}"`,
        group: "Workspace",
        hint: "↵ Send",
        run: () => {
          toggleCommandPalette(false);
          navigate(`/workspace?ask=${encodeURIComponent(query.trim())}`);
        },
      });
    }
    return filtered;
  }, [query, projects, navigate, toggleCommandPalette, toggleProjectBrain, toggleTheme, setWorkspaceMode, replayIntro, setActiveProject]);

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          className="omnis-cmdk-backdrop"
          data-testid="omnis-command-palette"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.16 }}
          onClick={() => toggleCommandPalette(false)}
        >
          <motion.div
            className="glass-panel omnis-cmdk"
            role="dialog"
            aria-label="OMNIS Command Palette"
            initial={{ opacity: 0, y: -14, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -8, scale: 0.98 }}
            transition={{ duration: 0.22, ease: spatialEase }}
            onClick={(e) => e.stopPropagation()}
          >
            <input
              ref={inputRef}
              value={query}
              placeholder="Jump to a screen, run an action, or ask OMNIS…"
              aria-label="Command palette search"
              onChange={(e) => {
                setQuery(e.target.value);
                setActiveIndex(0);
              }}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown") {
                  e.preventDefault();
                  setActiveIndex((i) => (items.length ? (i + 1) % items.length : 0));
                } else if (e.key === "ArrowUp") {
                  e.preventDefault();
                  setActiveIndex((i) => (items.length ? (i - 1 + items.length) % items.length : 0));
                } else if (e.key === "Enter" && items[activeIndex]) {
                  e.preventDefault();
                  items[activeIndex].run();
                }
              }}
            />
            <ul className="omnis-cmdk-list">
              {items.map((item, idx) => (
                <li
                  key={item.id}
                  className={idx === activeIndex ? "active" : ""}
                  onMouseEnter={() => setActiveIndex(idx)}
                  onClick={item.run}
                >
                  <span>{item.label}</span>
                  <span className="muted mono" style={{ fontSize: 10.5 }}>
                    {item.group} · {item.hint}
                  </span>
                </li>
              ))}
            </ul>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
