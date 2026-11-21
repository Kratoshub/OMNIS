import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState } from "react";
import { PageHeader, EmptyState } from "../components/Shell";
import { StrategicContextPanel } from "../components/StrategicContextPanel";
import { api, type Json, type Memory } from "../api/client";
import { useAppStore } from "../state/app-store";
import { cardVariants, motionTransition } from "../motion";
import "../interaction-controls.css";
import "../memory.css";

const memoryProvenance = (memory: Memory): Json =>
  memory.provenance && typeof memory.provenance === "object"
    ? memory.provenance
    : {};

export function MemoryPage() {
  const memories = useAppStore((state) => state.memories);
  const busy = useAppStore((state) => state.busy);
  const connected = useAppStore((state) => state.connected);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState(memories);
  const [content, setContent] = useState("");
  const [editingId, setEditingId] = useState<string>();
  const [editContent, setEditContent] = useState("");
  const [savingId, setSavingId] = useState<string>();
  const [message, setMessage] = useState("");
  const [isError, setIsError] = useState(false);

  useEffect(() => {
    if (!query.trim()) setResults(memories);
  }, [memories, query]);

  const reloadResults = async () => {
    await useAppStore.getState().refresh();
    const updatedMemories = useAppStore.getState().memories;
    setResults(query.trim()
      ? await api.memories(query.trim())
      : Array.isArray(updatedMemories) ? updatedMemories : memories);
  };
  const search = async () => {
    try {
      setResults(query.trim() ? await api.memories(query.trim()) : memories);
      setMessage("");
      setIsError(false);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Memory search failed.");
      setIsError(true);
    }
  };
  const remember = async () => {
    try {
      await api.createMemory(content.trim());
      setContent("");
      setMessage("Memory stored.");
      setIsError(false);
      await reloadResults();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Memory storage failed.");
      setIsError(true);
    }
  };
  const remove = async (id: string) => {
    try {
      await api.deleteMemory(id);
      setMessage("Memory deleted.");
      setIsError(false);
      await reloadResults();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Memory deletion failed.");
      setIsError(true);
    }
  };
  const saveEdit = async (memory: Memory) => {
    const nextContent = editContent.trim();
    if (!nextContent) return;
    setSavingId(memory.id);
    try {
      await api.updateMemory(memory.id, { content: nextContent });
      setEditingId(undefined);
      setEditContent("");
      setMessage("Memory updated.");
      setIsError(false);
      await reloadResults();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Memory update failed.");
      setIsError(true);
    } finally {
      setSavingId(undefined);
    }
  };
  const togglePinned = async (memory: Memory) => {
    setSavingId(memory.id);
    try {
      await api.updateMemory(memory.id, {
        provenance: { ...memoryProvenance(memory), pinned: memoryProvenance(memory).pinned !== true },
      });
      setMessage(memoryProvenance(memory).pinned === true ? "Memory unpinned." : "Memory pinned.");
      setIsError(false);
      await reloadResults();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Memory pin update failed.");
      setIsError(true);
    } finally {
      setSavingId(undefined);
    }
  };

  return <div className="page memory-page">
    <PageHeader
      eyebrow="LONG-TERM CONTEXT"
      title="Memory"
      action={<div className="search-box">
        <input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => event.key === "Enter" && void search()}
          placeholder="Search memories..."
          aria-label="Search memories"
        />
        <button type="button" onClick={() => void search()} aria-label="Search memories">⌕</button>
      </div>}
    />
    <AnimatePresence mode="wait" initial={false}>
      {message && <motion.div
        key={message}
        className={`notice ${isError ? "notice-error" : ""}`}
        role={isError ? "alert" : "status"}
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: -4 }}
        transition={motionTransition}
      >{message}</motion.div>}
    </AnimatePresence>
    <form className="memory-create" onSubmit={(event) => {
      event.preventDefault();
      void remember();
    }}>
      <input
        value={content}
        onChange={(event) => setContent(event.target.value)}
        placeholder="Store a memory..."
        aria-label="Memory to store"
      />
      <button className="primary-button" type="submit" disabled={!content.trim()}>Remember</button>
    </form>
    {results.length === 0
      ? !connected
        ? busy
          ? <p className="memory-loading">OMNIS is reconnecting to stored context so it can show what it remembers…</p>
          : <EmptyState
            title="Saved memory is unavailable"
            purpose="Memory preserves useful facts, preferences, and project context so future reasoning can build on what came before."
            whyItMatters="OMNIS cannot confirm whether saved context is empty while the local backend is disconnected."
            nextStep="Reconnect the OMNIS backend, then return here to view or search stored memories."
          />
        : <EmptyState
          title={query.trim() ? "No memories match this search" : "OMNIS has room to learn your context"}
          purpose="Memory preserves useful facts, preferences, and project context so future reasoning can build on what came before."
          whyItMatters="Relevant, user-provided memories improve continuity without treating missing context as known."
          nextStep={query.trim()
            ? "Try a broader search, or clear the search field to view all saved memories."
            : "Save a preference, decision, or project fact in the field above."}
        />
      : <div className="memory-scroll" tabIndex={0} aria-label="Scrollable memories">
        <div className="memory-list">
          <AnimatePresence>
            {results.map((memory, index) => {
              const provenance = memoryProvenance(memory);
              const pinned = provenance.pinned === true;
              return <motion.article
                layout
                className={`memory-card ${pinned ? "memory-card-pinned" : ""}`}
                key={memory.id}
                initial="initial"
                animate="animate"
                exit="exit"
                variants={cardVariants}
                transition={{ ...motionTransition, delay: Math.min(index * 0.035, 0.14) }}
                whileHover={{ y: -2, borderColor: "rgba(91,227,211,.32)" }}
              >
                <div className="memory-meta">
                  <span className="tag">{memory.type}</span>
                  <span>{memory.scope}</span>
                  <time>{new Date(memory.timestamp).toLocaleDateString()}</time>
                  {pinned && <span className="memory-pinned-label">Pinned</span>}
                </div>
                {editingId === memory.id
                  ? <div className="memory-edit">
                    <textarea
                      aria-label="Edit memory"
                      value={editContent}
                      maxLength={10000}
                      onChange={(event) => setEditContent(event.target.value)}
                    />
                    <div className="memory-actions">
                      <button
                        className="primary-button"
                        type="button"
                        disabled={!editContent.trim() || savingId === memory.id}
                        onClick={() => void saveEdit(memory)}
                      >Save</button>
                      <button className="secondary-button" type="button" onClick={() => setEditingId(undefined)}>Cancel</button>
                    </div>
                  </div>
                  : <p>{memory.content ?? "Content is still being indexed."}</p>}
                <details className="memory-explanation">
                  <summary>Source and explanation</summary>
                  <p>Source: {memory.source || "Not recorded"}. This memory is available in {memory.scope} context.</p>
                  {typeof provenance.conversation_id === "string"
                    && <p>Conversation: {provenance.conversation_id}</p>}
                  {typeof provenance.source === "string" && provenance.source !== memory.source
                    && <p>Recorded from: {provenance.source}</p>}
                </details>
                <div className="score-row">
                  <span>Confidence <b>{memory.confidence > 0 ? `${Math.round(memory.confidence * 100)}%` : "Building"}</b></span>
                  <span>Importance <b>{memory.importance > 0 ? `${Math.round(memory.importance * 100)}%` : "Building"}</b></span>
                  <div className="memory-actions">
                    <button
                      className="secondary-button"
                      type="button"
                      disabled={savingId === memory.id}
                      onClick={() => {
                        setEditingId(memory.id);
                        setEditContent(memory.content ?? "");
                      }}
                    >Edit</button>
                    <button
                      className="secondary-button"
                      type="button"
                      disabled={savingId === memory.id}
                      aria-pressed={pinned}
                      onClick={() => void togglePinned(memory)}
                    >{pinned ? "Unpin" : "Pin"}</button>
                    <button className="secondary-button" type="button" onClick={() => void remove(memory.id)}>Delete</button>
                  </div>
                </div>
                <StrategicContextPanel assessment={memory.strategic_context as Json | undefined} />
              </motion.article>;
            })}
          </AnimatePresence>
        </div>
      </div>}
  </div>;
}
