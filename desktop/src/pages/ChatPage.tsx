import { AnimatePresence, motion } from "framer-motion";
import {
  FormEvent, type KeyboardEvent, type ReactNode, useEffect, useRef, useState,
} from "react";
import { PageHeader } from "../components/Shell";
import { api, type ChatAttachment, type ResponseInstruction } from "../api/client";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";
import "../chat.css";
import "../interaction-controls.css";
import { cardVariants, motionTransition } from "../motion";
import { ContextEnginePanel, UnifiedWorkflowCard } from "../components/ContextEnginePanel";
import { AutonomousWorkflowCard } from "../components/AutonomousWorkflowCard";

export function ChatPage() {
  const [input, setInput] = useState("");
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [attachmentError, setAttachmentError] = useState("");
  const [lastSentAttachments, setLastSentAttachments] = useState<ChatAttachment[]>([]);
  const [showScrollButton, setShowScrollButton] = useState(false);
  const [search, setSearch] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const [renamingId, setRenamingId] = useState<string>();
  const [renameText, setRenameText] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string>();
  const [editingMessageId, setEditingMessageId] = useState<string>();
  const [showContextPanel, setShowContextPanel] = useState(true);
  const [contextRefreshKey, setContextRefreshKey] = useState(0);
  const [observations, setObservations] = useState<Array<Record<string, unknown>>>([]);
  const messagesRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const shouldAutoScrollRef = useRef(true);
  const {
    messages, conversations, activeConversationId, busy, cognitiveProgress,
    memorySuggestions = [],
    initializeConversations, refreshConversations, createConversation,
    selectConversation, renameConversation, archiveConversation,
    deleteConversation, pinConversation, forkConversation, editAndResubmit,
    reviewMemorySuggestion, sendMessage, cancelMessage,
  } = useAppStore();
  const triggerKeystrokePulse = useCoreStore((s) => s.triggerKeystrokePulse);
  const setCoreState = useCoreStore((s) => s.setCoreState);

  useEffect(() => {
    if (!busy) return;
    const progressText = String(cognitiveProgress ?? "").toLowerCase();
    if (progressText.includes("memory") || progressText.includes("recall")) {
      setCoreState("MEMORY_RETRIEVAL", String(cognitiveProgress));
    } else if (progressText.includes("workflow") || progressText.includes("build") || progressText.includes("generat")) {
      setCoreState("WORKFLOW_EXECUTION", String(cognitiveProgress), 45);
    } else if (messages.at(-1)?.role === "assistant" && messages.at(-1)?.content) {
      setCoreState("STREAMING_RESPONSE", "Synthesizing live response...");
    } else {
      setCoreState("AI_THINKING", cognitiveProgress ? String(cognitiveProgress) : undefined);
    }
  }, [busy, cognitiveProgress, messages, setCoreState]);
  useEffect(() => {
    void initializeConversations();
  }, [initializeConversations]);
  useEffect(() => {
    let active = true;
    void api.chatObservations?.()
      ?.then((items) => {
        if (active && Array.isArray(items)) {
          setObservations(items as Array<Record<string, unknown>>);
        }
      })
      ?.catch(() => {});
    return () => {
      active = false;
    };
  }, [messages.length, contextRefreshKey]);
  const dismissObservation = (obs: Record<string, unknown>) => {
    const id = String(obs.id ?? "");
    if (!id) return;
    const fp = String(obs.state_fingerprint ?? "");
    setObservations((prev) => prev.filter((item) => String(item.id ?? "") !== id));
    void api.dismissChatObservation?.(id, fp)?.catch(() => {});
  };
  useEffect(() => {
    // Support ?ask=... from Command Bar, ProjectsPage, and WorkflowCenterPage (both BrowserRouter & HashRouter)
    const rawQuery = window.location.search || (window.location.hash.includes("?") ? window.location.hash.slice(window.location.hash.indexOf("?")) : "");
    const ask = new URLSearchParams(rawQuery).get("ask");
    if (ask) setInput(ask);
  }, []);
  useEffect(() => {
    const timer = window.setTimeout(() => {
      void refreshConversations(search.trim());
    }, 180);
    return () => window.clearTimeout(timer);
  }, [search, refreshConversations]);
  const latestMessageContent = messages.at(-1)?.content;
  const latestAssistantId = [...messages].reverse().find((item) => item.role === "assistant")?.id;
  const visibleConversations = conversations.filter((conversation) =>
    conversation.archived === showArchived);
  useEffect(() => {
    const element = messagesRef.current;
    if (!element) return;
    if (!shouldAutoScrollRef.current) {
      setShowScrollButton(true);
      return;
    }
    element.scrollTop = element.scrollHeight;
  }, [messages.length, latestMessageContent, busy]);
  const onMessagesScroll = () => {
    const element = messagesRef.current;
    if (!element) return;
    const awayFromLatest = element.scrollHeight - element.scrollTop - element.clientHeight > 120;
    shouldAutoScrollRef.current = !awayFromLatest;
    setShowScrollButton(awayFromLatest);
  };
  const scrollToLatest = () => {
    const element = messagesRef.current;
    if (!element) return;
    shouldAutoScrollRef.current = true;
    element.scrollTo({ top: element.scrollHeight, behavior: "smooth" });
    setShowScrollButton(false);
  };
  const encodeFiles = async (files: File[]): Promise<ChatAttachment[]> =>
    Promise.all(files.map(async (file) => ({
      name: file.name,
      content_base64: await fileToBase64(file),
    })));
  const sendCurrentMessage = async () => {
    const text = input.trim();
    if ((!text && selectedFiles.length === 0) || busy) return;
    try {
      if (editingMessageId && activeConversationId && text) {
        setInput("");
        setEditingMessageId(undefined);
        setSelectedFiles([]);
        await editAndResubmit(activeConversationId, editingMessageId, text);
        return;
      }
      const attachments = await encodeFiles(selectedFiles);
      setLastSentAttachments(attachments);
      setInput("");
      setSelectedFiles([]);
      setAttachmentError("");
      shouldAutoScrollRef.current = true;
      await sendMessage(text || "Please review the attached file(s).", attachments);
      setContextRefreshKey((k) => k + 1);
    } catch (error) {
      setAttachmentError(error instanceof Error ? error.message : "Unable to read attachments.");
    }
  };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    await sendCurrentMessage();
  };
  const chooseFiles = (files: FileList | null) => {
    if (!files) return;
    const allowed = /\.(pdf|docx|txt|md|csv|json|jsonl|xml|ya?ml|toml|ini|cfg|log|py|pyi|js|jsx|ts|tsx|html|css|scss|sql|sh|ps1|bat|go|rs|java|kt|c|h|cpp|cs|rb|php|swift|dart|vue|svelte|dockerfile|png|jpe?g|webp)$/i;
    const incoming = Array.from(files);
    if (fileInputRef.current) fileInputRef.current.value = "";
    const unsupported = incoming.find((file) => !allowed.test(file.name));
    if (unsupported) {
      setAttachmentError(`${unsupported.name}: unsupported file type.`);
      return;
    }
    const tooLarge = incoming.find((file) => file.size > 8 * 1024 * 1024);
    if (tooLarge) {
      setAttachmentError(`${tooLarge.name}: each attachment must be 8 MB or smaller.`);
      return;
    }
    const next = [...selectedFiles, ...incoming].filter((file, index, list) =>
      list.findIndex((other) =>
        other.name === file.name && other.size === file.size
        && other.lastModified === file.lastModified) === index);
    if (next.length > 8) {
      setAttachmentError("You can attach up to 8 files per message.");
      return;
    }
    if (next.reduce((sum, file) => sum + file.size, 0) > 20 * 1024 * 1024) {
      setAttachmentError("Attachments must total 20 MB or less.");
      return;
    }
    setSelectedFiles(next);
    setAttachmentError("");
  };
  const respondAgain = (instruction: ResponseInstruction, message: string) => {
    void sendMessage(message, lastSentAttachments, instruction);
  };
  const onComposerKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void sendCurrentMessage();
    }
  };
  const submitRename = async (event: FormEvent, id: string) => {
    event.preventDefault();
    await renameConversation(id, renameText);
    setRenamingId(undefined);
  };
  return <div className="page chat-page">
    <PageHeader
      eyebrow="CONVERSATION"
      title="Talk to OMNIS"
      action={<div className="chat-header-actions">
        <button
          type="button"
          className="secondary-button"
          aria-pressed={showContextPanel}
          onClick={() => setShowContextPanel((v) => !v)}
        >{showContextPanel ? "Hide Context Engine" : "Show Context Engine"}</button>
        <button
          className="primary-button new-chat-button"
          onClick={() => {
            setSearch("");
            setShowArchived(false);
            setSelectedFiles([]);
            setLastSentAttachments([]);
            void createConversation();
          }}
        >New chat <span>＋</span></button>
      </div>}
    />
    <div className="chat-workspace">
      <aside className="conversation-sidebar" aria-label="Chat history">
        <label className="conversation-search">
          <span>Search chats</span>
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search chats"
            aria-label="Search chats"
          />
        </label>
        <div className="conversation-tabs" aria-label="Conversation filter">
          <button className="secondary-button" type="button" aria-pressed={!showArchived} onClick={() => setShowArchived(false)}>Active</button>
          <button className="secondary-button" type="button" aria-pressed={showArchived} onClick={() => setShowArchived(true)}>Archived</button>
        </div>
        {memorySuggestions.length > 0 && <section className="memory-suggestions" aria-label="Memory suggestions">
          <strong>Memory suggestions</strong>
          <p>Review before OMNIS remembers these.</p>
          {memorySuggestions.slice(0, 3).map((suggestion) => <article key={suggestion.id}>
            <small>{suggestion.category.replace(/_/g, " ")}</small>
            <span>{suggestion.content}</span>
            <div>
              <button className="secondary-button" type="button" onClick={() => void reviewMemorySuggestion(suggestion.id, true)}>Save</button>
              <button className="secondary-button" type="button" onClick={() => void reviewMemorySuggestion(suggestion.id, false)}>Dismiss</button>
            </div>
          </article>)}
        </section>}
        <div className="conversation-list">
          {visibleConversations.length === 0
            ? <p className="conversation-empty">{search ? "No matching chats." : "No chats here yet."}</p>
            : visibleConversations.map((conversation) => <article
              className={`conversation-item ${activeConversationId === conversation.id ? "selected" : ""}`}
              key={conversation.id}
            >
              {renamingId === conversation.id
                ? <form className="conversation-rename" onSubmit={(event) => void submitRename(event, conversation.id)}>
                  <input
                    autoFocus
                    aria-label="Chat title"
                    value={renameText}
                    onChange={(event) => setRenameText(event.target.value)}
                    maxLength={120}
                  />
                  <button className="secondary-button" type="submit">Save</button>
                  <button className="secondary-button" type="button" onClick={() => setRenamingId(undefined)}>Cancel</button>
                </form>
                : <button
                  type="button"
                  className="conversation-select"
                  aria-current={activeConversationId === conversation.id ? "page" : undefined}
                  onClick={() => {
                    setSelectedFiles([]);
                    setLastSentAttachments([]);
                    void selectConversation(conversation.id);
                  }}
                >
                  <strong>{conversation.title || "New chat"}</strong>
                  {conversation.preview && <small>{conversation.preview}</small>}
                </button>}
              <div className="conversation-actions">
                <button
                  type="button"
                  className="secondary-button"
                  aria-label="Rename chat"
                  onClick={() => {
                    setRenamingId(conversation.id);
                    setRenameText(conversation.title);
                  }}
                >Rename</button>
                <button
                  type="button"
                  className="secondary-button"
                  aria-label={conversation.archived ? "Unarchive chat" : "Archive chat"}
                  onClick={() => void archiveConversation(conversation.id, !conversation.archived)}
                >{conversation.archived ? "Restore" : "Archive"}</button>
                <button
                  type="button"
                  className="secondary-button"
                  aria-label={conversation.pinned ? "Unpin chat" : "Pin chat"}
                  onClick={() => void pinConversation(conversation.id, !conversation.pinned)}
                >{conversation.pinned ? "Unpin" : "Pin"}</button>
                <button
                  type="button"
                  className="secondary-button"
                  aria-label="Fork chat"
                  onClick={() => void forkConversation(conversation.id)}
                >Fork</button>
                {confirmDeleteId === conversation.id
                  ? <>
                    <button
                      type="button"
                      className="secondary-button"
                      aria-label="Confirm delete chat"
                      onClick={() => {
                        setConfirmDeleteId(undefined);
                        void deleteConversation(conversation.id);
                      }}
                    >Confirm</button>
                    <button className="secondary-button" type="button" onClick={() => setConfirmDeleteId(undefined)}>Cancel</button>
                  </>
                  : <button
                    type="button"
                    className="secondary-button"
                    aria-label="Delete chat"
                    onClick={() => setConfirmDeleteId(conversation.id)}
                  >Delete</button>}
              </div>
            </article>)}
        </div>
      </aside>
      <section className="chat-surface" aria-label="Conversation">
        <div className="messages" ref={messagesRef} onScroll={onMessagesScroll}>
          {messages.length === 0 && <div className="chat-welcome">
            <div className="orb small"><span>O</span></div>
            <h2>How can I help you today?</h2>
            <p>Ask OMNIS to explain your project, create a plan, or continue previous work.</p>
            <div className="suggestions">
              <button onClick={() => setInput("What is happening right now?")}>What is happening right now?</button>
              <button onClick={() => setInput("What should I focus on today?")}>What should I focus on today?</button>
              <button onClick={() => setInput("Build an animated brick breaker game.")}>Build a brick breaker game</button>
              <button onClick={() => setInput("Build a daily habit tracker web app.")}>Build a habit tracker</button>
              <button onClick={() => setInput("Build a SaaS landing page.")}>Build a SaaS landing page</button>
              <button onClick={() => setInput("Build a professional company website.")}>Build a company website</button>
              <button onClick={() => setInput("Give me my morning briefing")}>Morning briefing</button>
              <button onClick={() => setInput("Give me my Google workspace summary")}>Google workspace</button>
              <button onClick={() => setInput("Help me build my startup")}>Help me build my startup</button>
              <button onClick={() => setInput("Explain my project")}>Explain my project</button>
              <button onClick={() => setInput("Show pending approvals")}>Show pending approvals</button>
            </div>
          </div>}
          <AnimatePresence initial={false}>{messages.map((message) => <motion.div
            className={`message ${message.role}`}
            key={message.clientKey ?? message.id}
            layout="position"
            initial="initial"
            animate="animate"
            exit="exit"
            variants={cardVariants}
            transition={motionTransition}
          >
            <div className="avatar">{message.role === "assistant" ? "O" : "Y"}</div>
            <div>{message.role === "assistant"
              ? <AssistantResponse
                message={message}
                isWorking={busy && Boolean(cognitiveProgress) && message.id === latestAssistantId}
                showControls={!busy && message.id === latestAssistantId}
                onWorkflowUpdated={() => setContextRefreshKey((k) => k + 1)}
                onResponseAction={(instruction) => {
                  const previousUser = [...messages].reverse().find((item) => item.role === "user");
                  if (previousUser) respondAgain(instruction, previousUser.content);
                }}
              />
              : <><small>You</small><p>{message.content}</p>
                {!!message.attachments?.length && <ul className="chat-attachment-list">
                  {message.attachments.map((name) => <li key={name}>{name}</li>)}
                </ul>}
                <button
                  className="secondary-button edit-prompt-button"
                  type="button"
                  disabled={busy || !activeConversationId}
                  onClick={() => {
                    setEditingMessageId(message.id);
                    setInput(message.content);
                    setSelectedFiles([]);
                  }}
                >Edit prompt</button>
              </>}</div>
          </motion.div>)}</AnimatePresence>
          {showScrollButton && <button className="scroll-latest" onClick={scrollToLatest} aria-label="Scroll to latest message">↓ Latest</button>}
        </div>
        {observations.length > 0 && (
          <section className="chat-observations-strip" aria-label="Proactive observations">
            <div className="chat-observations-header">
              <span>OMNIS Live Observations</span>
              <small>{observations.length} active</small>
            </div>
            {observations.map((obs) => {
              const id = String(obs.id ?? obs.message ?? "obs");
              const msg = String(obs.message ?? "");
              const askPrompt = String(obs.ask_prompt ?? msg);
              const severity = String(obs.severity ?? "info");
              return (
                <div key={id} className={`chat-observation-pill ${severity}`}>
                  <span>{msg}</span>
                  <div className="chat-observation-actions">
                    <button
                      type="button"
                      className="secondary-button"
                      onClick={() => setInput(askPrompt)}
                    >Ask</button>
                    <button
                      type="button"
                      className="secondary-button"
                      aria-label={`Dismiss observation: ${msg}`}
                      onClick={() => dismissObservation(obs)}
                    >Dismiss</button>
                  </div>
                </div>
              );
            })}
          </section>
        )}
        <form className="composer" onSubmit={submit}>
          {/^\s*(?:please\s+)?(?:build|create|make|generate|develop)\s+(?:me\s+)?(?:a|an|the)?\s+.*\b(app|platform|crm|store|shop|system|dashboard|portal|website|ecommerce|e-commerce|hospital|university|startup|tracker|portfolio)\b/i.test(input) && (
            <div
              className="editing-prompt"
              data-testid="chat-workflow-handoff"
              style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}
            >
              <span>
                <strong>Build intent detected:</strong> Launch this in Workflow Center for full-stack relational synthesis.
              </span>
              <button
                type="button"
                className="primary-button"
                style={{ padding: "6px 12px", fontSize: 12 }}
                onClick={() => {
                  const brief = input.trim();
                  const stripped = brief.replace(/^\s*(?:please\s+)?(?:build|create|make|generate|develop)\s+(?:me\s+)?(?:a|an|the)?\s*/i, "").trim();
                  const suggestedName = stripped
                    .split(/\s+/)
                    .slice(0, 3)
                    .map((w) => (w ? w[0].toUpperCase() + w.slice(1) : ""))
                    .join(" ")
                    .replace(/[.!?:;]+$/, "") || "OMNIS App";
                  const target = `/workflows?name=${encodeURIComponent(suggestedName)}&brief=${encodeURIComponent(brief)}`;
                  if (window.location.protocol === "file:") {
                    window.location.hash = `#${target}`;
                  } else {
                    window.history.pushState({}, "", target);
                    window.dispatchEvent(new PopStateEvent("popstate"));
                  }
                }}
              >
                Launch Workflow Center →
              </button>
            </div>
          )}
          {editingMessageId && <div className="editing-prompt">
            <span>Editing prompt — later messages will be replaced.</span>
            <button type="button" className="secondary-button" onClick={() => {
              setEditingMessageId(undefined);
              setInput("");
            }}>Cancel</button>
          </div>}
          <input
            ref={fileInputRef}
            className="chat-file-input"
            type="file"
            multiple
            accept=".pdf,.docx,.txt,.md,.csv,.json,.jsonl,.xml,.yaml,.yml,.toml,.ini,.cfg,.log,.py,.pyi,.js,.jsx,.ts,.tsx,.html,.css,.scss,.sql,.sh,.ps1,.bat,.go,.rs,.java,.kt,.c,.h,.cpp,.cs,.rb,.php,.swift,.dart,.vue,.svelte,.dockerfile,.png,.jpg,.jpeg,.webp"
            onChange={(event) => chooseFiles(event.currentTarget.files)}
            aria-label="Choose attachments"
          />
          {!!selectedFiles.length && <div className="selected-attachments" aria-label="Selected attachments">
            {selectedFiles.map((file) => <span className="attachment-chip" key={`${file.name}-${file.lastModified}`}>
              {file.name}
              <button
                type="button"
                aria-label={`Remove ${file.name}`}
                onClick={() => setSelectedFiles((items) => items.filter((item) => item !== file))}
              >×</button>
            </span>)}
          </div>}
          {attachmentError && <p className="attachment-error" role="alert">{attachmentError}</p>}
          <div className="composer-input-row">
            <button
              className="secondary-button attach-button"
              type="button"
              disabled={busy}
              onClick={() => fileInputRef.current?.click()}
              aria-label="Attach files"
            >Attach</button>
            <textarea
              value={input}
              onChange={(event) => {
                setInput(event.target.value);
                triggerKeystrokePulse();
              }}
              onKeyDown={onComposerKeyDown}
              placeholder="Ask OMNIS to do something..."
              aria-label="Message OMNIS"
              rows={2}
              disabled={busy}
            />
            {busy && <button className="secondary-button" type="button" onClick={cancelMessage}>Stop response</button>}
            <button className="primary-button" disabled={busy || (!input.trim() && !selectedFiles.length)}>Send <span>↗</span></button>
          </div>
        </form>
      </section>
      {showContextPanel && <ContextEnginePanel
        conversationId={activeConversationId}
        attachedNames={selectedFiles.map((f) => f.name)}
        refreshTrigger={contextRefreshKey}
      />}
    </div>
  </div>;
}

function AssistantResponse({
  message, isWorking, showControls, onResponseAction, onWorkflowUpdated,
}: {
  message: { content: string; trace?: Record<string, unknown>; streaming?: boolean };
  isWorking: boolean;
  showControls: boolean;
  onResponseAction: (instruction: ResponseInstruction) => void;
  onWorkflowUpdated?: () => void;
}) {
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState(false);
  const [liveRunningWf, setLiveRunningWf] = useState<Record<string, unknown> | null>(null);

  useEffect(() => {
    setCopied(false);
    setCopyError(false);
  }, [message.content]);

  useEffect(() => {
    if (!isWorking) {
      setLiveRunningWf(null);
      return;
    }
    let active = true;
    const poll = () => {
      void api.autonomousWorkflows?.(1)
        ?.then((items) => {
          if (!active || !Array.isArray(items) || items.length === 0) return;
          const top = items[0] as Record<string, unknown>;
          if (top && top.state === "RUNNING") {
            setLiveRunningWf(top);
          }
        })
        ?.catch(() => {});
    };
    poll();
    const timer = window.setInterval(poll, 1500);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [isWorking]);

  const copyResponse = async () => {
    try {
      await navigator.clipboard.writeText(message.content);
      setCopied(true);
      setCopyError(false);
    } catch {
      setCopied(false);
      setCopyError(true);
    }
  };

  return <motion.div className="response-card" aria-busy={isWorking} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={motionTransition}>
    <div className="response-header">
      <small>OMNIS</small>
      {!message.streaming && message.content && <button
        className="response-copy"
        type="button"
        onClick={() => void copyResponse()}
        aria-label={copied ? "Copied response" : "Copy response"}
      >{copied ? "Copied" : "Copy"}</button>}
    </div>
    {copyError && <p className="response-copy-error" role="alert">Couldn't copy the response. Check clipboard permissions and try again.</p>}
    {isWorking
      ? <>
          <CognitiveProgressView />
          {liveRunningWf && <AutonomousWorkflowCard workflow={liveRunningWf} />}
        </>
      : <div className="response-content">{renderResponseContent(message.content)}</div>}
    {showControls && <div className="response-actions" aria-label="Response controls">
      <button type="button" className="secondary-button" onClick={() => onResponseAction("regenerate")}>Regenerate</button>
      <button type="button" className="secondary-button" onClick={() => onResponseAction("continue")}>Continue</button>
      <button type="button" className="secondary-button" onClick={() => onResponseAction("longer")}>Longer</button>
      <button type="button" className="secondary-button" onClick={() => onResponseAction("shorter")}>Shorter</button>
    </div>}
    {message.trace && typeof message.trace.autonomous_workflow === "object" && message.trace.autonomous_workflow !== null && (
      <AutonomousWorkflowCard
        workflow={message.trace.autonomous_workflow as Record<string, unknown>}
        onUpdated={() => onWorkflowUpdated?.()}
      />
    )}
    {message.trace && typeof message.trace.unified_workflow === "object" && message.trace.unified_workflow !== null && (
      <UnifiedWorkflowCard
        workflow={message.trace.unified_workflow as Record<string, unknown>}
        onUpdated={onWorkflowUpdated}
      />
    )}
    {message.trace && Array.isArray(message.trace.conversational_actions) && message.trace.conversational_actions.length > 0 && (
      <InlineActionDeck
        actions={asItems(message.trace.conversational_actions)}
        onActionCompleted={onWorkflowUpdated}
      />
    )}
    {message.trace && <ResponseIntelligence trace={message.trace} />}
  </motion.div>;
}

function InlineActionDeck({
  actions,
  onActionCompleted,
}: {
  actions: Array<Record<string, unknown>>;
  onActionCompleted?: () => void;
}) {
  return (
    <section className="inline-action-deck" aria-label="Inline OS actions">
      <div className="inline-action-deck-header">
        <span>Inline Actions</span>
        <small>{actions.length} executable directly in chat</small>
      </div>
      {actions.map((act, idx) => (
        <InlineActionCard
          key={String(act.id ?? `act-${idx}`)}
          action={act}
          onCompleted={onActionCompleted}
        />
      ))}
    </section>
  );
}

function InlineActionCard({
  action,
  onCompleted,
}: {
  action: Record<string, unknown>;
  onCompleted?: () => void;
}) {
  const kind = String(action.action_kind ?? "");
  const targetId = String(action.target_id ?? "");
  const title = String(action.title ?? "Action");
  const subtitle = String(action.subtitle ?? "");

  const [state, setState] = useState<"ready" | "working" | "awaiting_approval" | "done" | "rejected" | "error">("ready");
  const [statusText, setStatusText] = useState("");
  const [replyBody, setReplyBody] = useState(String(action.suggested_body ?? ""));
  const [replyExpanded, setReplyExpanded] = useState(false);
  const [stagedGoogleActionId, setStagedGoogleActionId] = useState("");

  const notifyRefresh = async () => {
    try {
      await useAppStore.getState().refresh?.();
    } catch {
      /* ignore when store mocked */
    }
    onCompleted?.();
  };

  const handleApproveItem = async () => {
    setState("working");
    const appKind = String(action.approval_kind ?? "plan");
    try {
      if (appKind === "terminal") await api.approveTerminal?.(targetId);
      else if (appKind === "changeset") await api.approveChangeSet?.(targetId);
      else if (appKind === "coding") await api.approveCodingAction?.(targetId);
      else if (appKind === "runtime") await api.approveRuntime?.(targetId);
      else if (appKind === "mcp_proposal") await api.approveMcpProposal?.(targetId);
      else if (appKind === "google_action") await api.approveGoogleAction?.(targetId);
      else if (appKind === "plugin_action") await api.approvePluginProposal?.(targetId);
      else await api.approvePlan?.(targetId);
      setState("done");
      setStatusText("Approved");
      await notifyRefresh();
    } catch (err) {
      setState("error");
      setStatusText(err instanceof Error ? err.message : "Approval failed");
    }
  };

  const handleRejectItem = async () => {
    setState("working");
    const appKind = String(action.approval_kind ?? "plan");
    try {
      if (appKind === "google_action") await api.rejectGoogleAction?.(targetId);
      else if (appKind === "plugin_action") await api.rejectPluginProposal?.(targetId);
      else if (appKind === "coding") await api.rejectCodingAction?.(targetId);
      else await api.rejectApproval?.(targetId);
      setState("rejected");
      setStatusText("Rejected");
      await notifyRefresh();
    } catch (err) {
      setState("error");
      setStatusText(err instanceof Error ? err.message : "Reject failed");
    }
  };

  const handleCompleteTask = async () => {
    setState("working");
    const taskSource = String(action.task_source ?? "omnis");
    try {
      if (taskSource === "google") {
        await api.updateGoogleTask?.(targetId, { completed: true });
      } else {
        await api.updateTask?.(targetId, "completed");
      }
      setState("done");
      setStatusText("Completed");
      await notifyRefresh();
    } catch (err) {
      setState("error");
      setStatusText(err instanceof Error ? err.message : "Unable to complete task");
    }
  };

  const handleStageGmailReply = async () => {
    if (!replyBody.trim()) return;
    setState("working");
    try {
      const res = await api.proposeGmailReply?.({
        to: String(action.to ?? ""),
        subject: String(action.subject ?? "Re: Message"),
        body: replyBody.trim(),
        thread_id: action.thread_id ? String(action.thread_id) : undefined,
      });
      const actId = res && typeof res === "object" ? String((res as Record<string, unknown>).id ?? "") : "";
      setStagedGoogleActionId(actId);
      setState("awaiting_approval");
      setStatusText("Staged — awaiting your explicit approval to send");
      await notifyRefresh();
    } catch (err) {
      setState("error");
      setStatusText(err instanceof Error ? err.message : "Unable to stage reply");
    }
  };

  const handleApproveAndSendGmail = async () => {
    if (!stagedGoogleActionId) return;
    setState("working");
    try {
      await api.approveGoogleAction?.(stagedGoogleActionId);
      setState("done");
      setStatusText("Sent via Gmail");
      await notifyRefresh();
    } catch (err) {
      setState("error");
      setStatusText(err instanceof Error ? err.message : "Send failed");
    }
  };

  const handleCancelStagedGmail = async () => {
    if (!stagedGoogleActionId) return;
    setState("working");
    try {
      await api.rejectGoogleAction?.(stagedGoogleActionId);
      setState("rejected");
      setStatusText("Reply cancelled");
      await notifyRefresh();
    } catch {
      setState("ready");
    }
  };

  return (
    <div className={`inline-action-card ${state}`}>
      <div className="inline-action-main">
        <div>
          <strong>{title}</strong>
          {subtitle && <small>{subtitle}</small>}
        </div>
        <div className="inline-action-buttons">
          {state === "done" && <span className="inline-status-badge done">{statusText || "Done"}</span>}
          {state === "rejected" && <span className="inline-status-badge rejected">{statusText || "Cancelled"}</span>}
          {state === "ready" && kind === "approve_item" && (
            <>
              <button type="button" className="primary-button" onClick={() => void handleApproveItem()}>
                Approve
              </button>
              <button type="button" className="secondary-button" onClick={() => void handleRejectItem()}>
                Reject
              </button>
            </>
          )}
          {state === "ready" && kind === "complete_task" && (
            <button type="button" className="secondary-button" onClick={() => void handleCompleteTask()}>
              Complete Task
            </button>
          )}
          {state === "ready" && kind === "gmail_reply" && (
            <button
              type="button"
              className="secondary-button"
              onClick={() => setReplyExpanded((v) => !v)}
            >
              {replyExpanded ? "Hide Reply" : "Reply Inline"}
            </button>
          )}
          {state === "awaiting_approval" && kind === "gmail_reply" && (
            <>
              <span className="inline-status-badge warn">Awaiting Approval</span>
              <button type="button" className="primary-button" onClick={() => void handleApproveAndSendGmail()}>
                Approve & Send
              </button>
              <button type="button" className="secondary-button" onClick={() => void handleCancelStagedGmail()}>
                Cancel
              </button>
            </>
          )}
        </div>
      </div>
      {kind === "gmail_reply" && replyExpanded && state === "ready" && (
        <div className="inline-reply-box">
          <textarea
            rows={2}
            aria-label={`Reply body to ${String(action.to ?? title)}`}
            value={replyBody}
            onChange={(e) => setReplyBody(e.target.value)}
          />
          <button
            type="button"
            className="primary-button"
            disabled={!replyBody.trim()}
            onClick={() => void handleStageGmailReply()}
          >
            Stage Reply (Requires Approval)
          </button>
        </div>
      )}
      {state === "error" && <small className="inline-action-error" role="alert">{statusText}</small>}
    </div>
  );
}

async function fileToBase64(file: File): Promise<string> {
  if (typeof file.arrayBuffer === "function") {
    const bytes = new Uint8Array(await file.arrayBuffer());
    let binary = "";
    for (let index = 0; index < bytes.length; index += 0x8000) {
      binary += String.fromCharCode(...bytes.subarray(index, index + 0x8000));
    }
    return btoa(binary);
  }
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result !== "string") {
        reject(new Error(`${file.name}: unable to encode the attachment.`));
        return;
      }
      const separator = reader.result.indexOf(",");
      if (separator < 0) {
        reject(new Error(`${file.name}: unable to encode the attachment.`));
        return;
      }
      resolve(reader.result.slice(separator + 1));
    };
    reader.onerror = () => reject(
      reader.error ?? new Error(`${file.name}: unable to read the attachment.`),
    );
    reader.readAsDataURL(file);
  });
}

function renderResponseContent(content: string) {
  const blocks = content.split(/```([^\n`]*)\n([\s\S]*?)```/g);
  const rendered: ReactNode[] = [];
  for (let index = 0; index < blocks.length; index += 3) {
    const prose = blocks[index]?.trim();
    if (prose) {
      rendered.push(...renderMarkdown(prose, `text-${index}`));
    }
    const code = blocks[index + 2];
    if (code !== undefined) {
      const language = blocks[index + 1]?.trim();
      rendered.push(
        <pre className="response-code" key={`code-${index}`}>
          {language && <span className="response-code-language">{language}</span>}
          <code>{code.replace(/\n$/, "")}</code>
        </pre>,
      );
    }
  }
  return rendered;
}

function renderMarkdown(content: string, keyPrefix: string): ReactNode[] {
  const lines = content.split(/\r?\n/);
  const rendered: ReactNode[] = [];
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index += 1;
      continue;
    }
    const heading = /^(#{1,6})\s+(.+)$/.exec(line);
    if (heading) {
      const level = Math.min(heading[1].length + 1, 6);
      const Heading = `h${level}` as "h2" | "h3" | "h4" | "h5" | "h6";
      rendered.push(<Heading key={`${keyPrefix}-heading-${index}`}>{renderInline(heading[2])}</Heading>);
      index += 1;
      continue;
    }
    const listMatch = /^\s*([-*+]|\d+\.)\s+(.+)$/.exec(line);
    if (listMatch) {
      const ordered = /^\d+\.$/.test(listMatch[1]);
      const items: ReactNode[] = [];
      while (index < lines.length) {
        const item = /^\s*([-*+]|\d+\.)\s+(.+)$/.exec(lines[index]);
        if (!item || /^\d+\.$/.test(item[1]) !== ordered) break;
        items.push(<li key={`${keyPrefix}-item-${index}`}>{renderInline(item[2])}</li>);
        index += 1;
      }
      const List = ordered ? "ol" : "ul";
      rendered.push(<List key={`${keyPrefix}-list-${index}`}>{items}</List>);
      continue;
    }
    const paragraph: string[] = [];
    while (index < lines.length && lines[index].trim()
      && !/^#{1,6}\s+/.test(lines[index])
      && !/^\s*([-*+]|\d+\.)\s+/.test(lines[index])) {
      paragraph.push(lines[index]);
      index += 1;
    }
    rendered.push(
      <p className="response-paragraph" key={`${keyPrefix}-paragraph-${index}`}>
        {paragraph.map((part, partIndex) => <span key={partIndex}>
          {partIndex > 0 && <br />}{renderInline(part)}
        </span>)}
      </p>,
    );
  }
  return rendered;
}

function renderInline(text: string): ReactNode[] {
  const pattern = /(\*\*[^*]+\*\*|__[^_]+__|`[^`]+`|\*[^*]+\*|_[^_]+_|\[[^\]]+\]\([^)]+\))/g;
  const rendered: ReactNode[] = [];
  let cursor = 0;
  for (const match of text.matchAll(pattern)) {
    const value = match[0];
    const start = match.index ?? 0;
    if (start > cursor) rendered.push(text.slice(cursor, start));
    if (value.startsWith("**") || value.startsWith("__")) {
      rendered.push(<strong key={`${start}-strong`}>{value.slice(2, -2)}</strong>);
    } else if (value.startsWith("`")) {
      rendered.push(<code key={`${start}-code`}>{value.slice(1, -1)}</code>);
    } else if (value.startsWith("*") || value.startsWith("_")) {
      rendered.push(<em key={`${start}-em`}>{value.slice(1, -1)}</em>);
    } else {
      const link = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(value);
      if (link && isSafeLink(link[2])) {
        rendered.push(<a key={`${start}-link`} href={link[2]} target="_blank" rel="noreferrer">{link[1]}</a>);
      } else {
        rendered.push(value);
      }
    }
    cursor = start + value.length;
  }
  if (cursor < text.length) rendered.push(text.slice(cursor));
  return rendered;
}

function isSafeLink(value: string): boolean {
  try {
    const protocol = new URL(value).protocol;
    return protocol === "https:" || protocol === "http:" || protocol === "mailto:";
  } catch {
    return false;
  }
}

function ResponseIntelligence({ trace }: { trace: Record<string, unknown> }) {
  const [showReasoning, setShowReasoning] = useState(false);
  const evidence = asRecord(trace.evidence);
  const contextSources = asItems(trace.context_sources);
  const verification = asRecord(trace.verification);
  const reflection = asRecord(trace.reflection);
  const explainability = asRecord(trace.explainability);
  const explanationNodes = asItems(trace.nodes ?? explainability?.nodes)
    .filter((node) => node.type !== "answer");
  const evidenceGroups = [
    ["files", "Files"], ["symbols", "Symbols"], ["routes", "Routes"],
    ["tests", "Tests"], ["memories", "Memories"], ["conversation", "Conversation"],
    ["executions", "Executions"],
  ] as const;
  const evidenceCount = Number(evidence?.evidence_count ?? 0);
  const confidence = formatConfidence(trace.confidence);
  const verificationLabel = typeof verification?.verification_passed === "boolean"
    ? verification.verification_passed ? "Passed" : "Not passed"
    : "Not reported";
  const selectedAgents = Array.isArray(trace.selected_agents) ? trace.selected_agents.map(String) : [];
  const task = trace.task === undefined ? undefined : String(trace.task).replace(/_/g, " ");
  const latency = typeof trace.latency_ms === "number" ? `${Math.round(trace.latency_ms)} ms` : undefined;
  const model = typeof trace.model === "string" ? trace.model : undefined;
  const outputBudget = typeof trace.max_output_tokens === "number"
    ? trace.max_output_tokens
    : undefined;
  const conversationalRouting = asRecord(trace.conversational_routing);
  const queriedSources = Array.isArray(conversationalRouting?.queried_sources)
    ? conversationalRouting.queried_sources.map(String)
    : [];
  const liveRefreshed = Array.isArray(conversationalRouting?.live_refreshed_sources)
    ? conversationalRouting.live_refreshed_sources.map(String)
    : [];
  const disambigMode = typeof conversationalRouting?.disambiguation_mode === "string"
    ? conversationalRouting.disambiguation_mode
    : "deterministic";
  const matchedEntities = asItems(conversationalRouting?.matched_entities);

  return <section className="response-intelligence">
    <h3>How OMNIS reached this response</h3>
    {conversationalRouting && (
      <div className="routing-pills-row" aria-label="Conversational routing">
        <span className="routing-pill routing-intent-pill">
          Intent: <b>{String(conversationalRouting.question_type_label ?? conversationalRouting.question_type ?? "Classified")}</b>
        </span>
        {disambigMode !== "deterministic" && (
          <span className="routing-pill routing-hybrid-pill">
            Router: <b>{disambigMode.replace(/_/g, " ")}</b>
          </span>
        )}
        {matchedEntities.length > 0 && (
          <span className="routing-pill routing-entity-pill">
            Entity Graph: <b>{matchedEntities.map((e) => String(e.name ?? e.id)).join(", ")}</b>
          </span>
        )}
        {queriedSources.slice(0, 6).map((src) => (
          <span key={src} className="routing-pill routing-source-pill">
            {contextSourceLabel(src)}
          </span>
        ))}
        {liveRefreshed.length > 0 && (
          <span className="routing-pill routing-live-pill">
            Live refreshed: <b>{liveRefreshed.join(", ")}</b>
          </span>
        )}
      </div>
    )}
    <div className="response-metrics">
      <span>Confidence <b>{confidence}</b></span>
      <span>Verification <b>{verificationLabel}</b></span>
      {evidence && <span>Evidence <b>{evidenceCount}</b></span>}
      {reflection && <span>Reflection <b>{String(reflection.hallucination_risk ?? "Reported")}</b></span>}
      {outputBudget !== undefined && <span>Output budget <b>{outputBudget} tokens</b></span>}
    </div>
    {evidence && <div className="intelligence-evidence">{evidenceGroups.map(([key, title]) =>
      <EvidenceSection key={key} title={title} items={asItems(evidence[key])} />)}</div>}
    {contextSources.length > 0 && <section className="context-source-list" aria-label="Context sources">
      <h4>Context sources used</h4>
      {contextSources.map((source, index) => <details key={`${String(source.id ?? source.title)}-${index}`}>
        <summary>{contextSourceLabel(String(source.kind ?? "context"))}: {String(source.title ?? "Source")}</summary>
        <p>{String(source.detail ?? "No additional details.")}</p>
      </details>)}
    </section>}
    {verification && <p className="response-detail-note">{String(verification.reason ?? verification.recommended_action ?? "Verification result was reported.")}</p>}
    {reflection && Array.isArray(reflection.assumptions) && reflection.assumptions.length > 0
      && <p className="response-detail-note">Reasoning note: {reflection.assumptions.map(String).join("; ")}</p>}
    <p className="response-detail-note">{trace.mission_impact !== undefined
      ? `Mission impact: ${describeMetadata(trace.mission_impact, "Not reported")}`
      : "Mission impact was not assessed for this response."}</p>
    <p className="response-detail-note">{trace.knowledge_updates !== undefined
      ? `Knowledge updates: ${describeMetadata(trace.knowledge_updates, "Not reported")}`
      : "Knowledge updates were not reported for this response."}</p>
    <p className="response-detail-note">{trace.learning_generated !== undefined
      ? `Learning: ${describeMetadata(trace.learning_generated, "Not reported")}`
      : "No learning record was reported for this response."}</p>
    {selectedAgents.length > 0 && <p className="response-detail-note">Reported agents: {selectedAgents.map((agent) => agent.replace(/_/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase())).join(", ")}</p>}
    <button
      className="trace-toggle response-reasoning-toggle"
      type="button"
      aria-expanded={showReasoning}
      onClick={() => setShowReasoning((show) => !show)}
    >
      {showReasoning ? "Hide conclusion details" : "Why this conclusion?"}
    </button>
    {showReasoning && <div className="trace-panel response-reasoning-panel">
      <h4>Agents involved</h4>
      {selectedAgents.length > 0
        ? <div className="response-agent-list">{selectedAgents.map((agent, index) =>
          <div className="response-agent" key={`${agent}-${index}`}>
            <span className="response-agent-check" aria-hidden="true">✓</span>
            <div>
              <b>{agent.replace(/_/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase())}</b>
              {task && <small>Task: {task}</small>}
            </div>
            {latency && index === 0 && <small>{latency}</small>}
          </div>)}</div>
        : model
          ? <div className="response-agent">
            <span className="response-agent-check" aria-hidden="true">✓</span>
            <div>
              <b>OMNIS response model</b>
              <small>{model}{task ? ` · ${task}` : ""}</small>
            </div>
            {latency && <small>{latency}</small>}
          </div>
          : <p className="response-detail-note">Agent and model details were not reported for this response.</p>}
      {trace.disagreement !== undefined && <p className="response-detail-note">Agent agreement: {describeMetadata(trace.disagreement, "Not reported")}</p>}
      {explanationNodes.length > 0 && <>
        <h4>Evidence and reasoning</h4>
        <div className="response-reasoning-nodes">{explanationNodes.slice(0, 12).map((node, index) =>
          <div className="response-reasoning-node" key={String(node.id ?? index)}>
            <b>{String(node.label ?? node.type ?? "Evidence")}</b>
            {node.detail !== undefined && <small>{String(node.detail)}</small>}
          </div>)}</div>
      </>}
    </div>}
  </section>;
}

function contextSourceLabel(kind: string): string {
  const labels: Record<string, string> = {
    memory: "Memory", attachment: "Attachment", project: "Project",
    current_project: "Current Project", active_mission: "Active Mission",
    mission: "Mission", execution: "Execution", runtime_state: "Runtime State",
    approval: "Approval", approvals: "Approvals", conversation: "Conversation",
    chat_history: "Chat History", repository_file: "Project file", repository: "Repository",
    symbol: "Project symbol", email: "Email", calendar: "Calendar", tasks: "Tasks",
    contacts: "Contacts", personal_profile: "Personal Profile",
    world_awareness: "World Awareness", local_system_state: "OS State", tools: "Tools",
  };
  return labels[kind] ?? kind.replace(/_/g, " ");
}

function CognitiveProgressView() {
  return <motion.div className="cognitive-progress" aria-live="polite" layout initial="initial" animate="animate" exit="exit" variants={cardVariants} transition={motionTransition}>
    <div className="cognitive-heading">
      <span className="cognitive-orb" aria-hidden="true">O</span>
      <div>
        <strong>OMNIS is working on your request</strong>
        <small>This may take a moment.</small>
      </div>
      <span className="cognitive-typing" aria-hidden="true"><i /><i /><i /></span>
    </div>
    <span className="visually-hidden">The API does not expose live agent stages, model, confidence, or evidence telemetry.</span>
  </motion.div>;
}

function EvidenceSection({ title, items }: { title: string; items: Array<Record<string, unknown>> }) {
  return <details><summary>{title} <em>{items.length}</em></summary><div className="trace-detail">{items.length ? items.slice(0, 12).map((item, index) => <div className="evidence-item" key={`${String(item.id ?? item.path ?? item.name)}-${index}`}><b>{String(item.path ?? item.file_path ?? item.name ?? item.id ?? "Evidence")}</b><small>{String(item.content ?? item.detail ?? item.source ?? item.kind ?? "")}</small></div>) : <p>No {title.toLowerCase()} records were returned with this response.</p>}</div></details>;
}

function formatConfidence(value: unknown) {
  if (value === null || value === undefined || value === "") return "Not reported";
  const number = Number(value);
  return Number.isFinite(number) ? `${Math.round(number * 100)}%` : "Not reported";
}

function asRecord(value: unknown): Record<string, unknown> | undefined {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown>
    : undefined;
}

function asItems(value: unknown): Array<Record<string, unknown>> {
  return Array.isArray(value) ? value.map(asRecord).filter((item): item is Record<string, unknown> => Boolean(item)) : [];
}

function describeMetadata(value: unknown, fallback: string): string {
  if (value === null || value === undefined) return fallback;
  if (typeof value === "string") return value.trim() || fallback;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  if (Array.isArray(value)) {
    return value.length ? value.map((item) => describeMetadata(item, "Recorded")).join("; ") : "No records were returned.";
  }
  const record = asRecord(value);
  if (!record) return fallback;
  const description = record.assessment ?? record.summary ?? record.reason ?? record.message ?? record.status;
  if (description !== undefined && description !== null) return String(description);
  return Object.keys(record).length ? JSON.stringify(record).slice(0, 400) : fallback;
}
