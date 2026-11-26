import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { pillars } from "./nav";

type Command = { id: string; label: string; hint: string; run: () => void };

/** Ctrl/⌘+K command palette: jump anywhere, or hand a request to OMNIS (prefilled, never auto-sent). */
export function CommandBar() {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();

  useEffect(() => {
    const onKey = (event: globalThis.KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((value) => !value);
      }
    };
    window.addEventListener("keydown", onKey);
    const desktop = (window as unknown as { omnisDesktop?: { onOpenCommandBar?: (cb: () => void) => () => void } }).omnisDesktop;
    const unsubscribe = desktop?.onOpenCommandBar?.(() => setOpen(true));
    return () => {
      window.removeEventListener("keydown", onKey);
      unsubscribe?.();
    };
  }, []);

  useEffect(() => {
    if (open) { setQuery(""); setActive(0); window.setTimeout(() => inputRef.current?.focus(), 0); }
  }, [open]);

  const commands = useMemo<Command[]>(() => {
    const go = (to: string) => () => { setOpen(false); navigate(to); };
    const pages: Command[] = [
      ...pillars.flatMap((pillar) => pillar.links.map(([to, , label]) => ({
        id: `go-${to}`, label, hint: `${pillar.letter} · ${pillar.sanskrit}`, run: go(to),
      }))),
      { id: "go-/setup", label: "System setup", hint: "Models and hardware", run: go("/setup") },
    ];
    const text = query.trim();
    const filtered = text ? pages.filter((c) => c.label.toLowerCase().includes(text.toLowerCase())) : pages;
    const ask: Command[] = text ? [{
      id: "ask", label: `Ask OMNIS: “${text}”`, hint: "Opens chat, ready to send",
      run: go(`/chat?ask=${encodeURIComponent(text)}`),
    }] : [];
    return [...ask, ...filtered];
  }, [query, navigate]);

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Escape") setOpen(false);
    else if (event.key === "ArrowDown") { event.preventDefault(); setActive((i) => Math.min(i + 1, commands.length - 1)); }
    else if (event.key === "ArrowUp") { event.preventDefault(); setActive((i) => Math.max(i - 1, 0)); }
    else if (event.key === "Enter") { event.preventDefault(); commands[active]?.run(); }
  };

  if (!open) return null;
  return <div className="cmdk-backdrop" onMouseDown={() => setOpen(false)}>
    <div className="cmdk" role="dialog" aria-modal="true" aria-label="Command bar" onMouseDown={(event) => event.stopPropagation()}>
      <input ref={inputRef} value={query} placeholder="Go to a page, or tell OMNIS what you need…" aria-label="Command"
        role="combobox" aria-expanded="true" aria-controls="cmdk-list" aria-activedescendant={commands[active] ? `cmdk-${commands[active].id}` : undefined}
        onChange={(event) => { setQuery(event.target.value); setActive(0); }} onKeyDown={onKeyDown} />
      <ul id="cmdk-list" role="listbox">
        {commands.length === 0 && <li className="cmdk-empty">No matches</li>}
        {commands.map((command, index) => <li key={command.id} id={`cmdk-${command.id}`} role="option" aria-selected={index === active}
          className={index === active ? "active" : ""} onMouseEnter={() => setActive(index)} onClick={command.run}>
          <span>{command.label}</span><small>{command.hint}</small>
        </li>)}
      </ul>
      <footer><span>↑↓ navigate</span><span>↵ select</span><span>Esc close</span></footer>
    </div>
  </div>;
}
