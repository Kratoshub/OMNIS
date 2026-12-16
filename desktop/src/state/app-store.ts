import { create } from "zustand";
import {
  api, apiBaseUrl, type ChatAttachment, type ConversationSummary,
  type ExperienceStreamEvent, type Memory, type MemorySuggestion, type Mission, type Project,
  type ResponseInstruction, type ToolMetadata, type Json,
} from "../api/client";

export interface ChatMessage {
  id: string;
  clientKey?: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
  trace?: Json;
  streaming?: boolean;
  attachments?: string[];
}

const activeProjectStorageKey = "omnis.active_project_id";
const activeConversationStorageKey = "omnis.active_conversation_id";
let refreshGeneration = 0;
let approvalRefreshGeneration = 0;
let refreshAbortController: AbortController | undefined;
let activeChatController: AbortController | undefined;
let conversationLoadGeneration = 0;
let conversationListGeneration = 0;

interface AppState {
  messages: ChatMessage[];
  conversations: ConversationSummary[];
  conversationSearch: string;
  activeConversationId: string | null;
  projects: Project[];
  missions: Mission[];
  memories: Memory[];
  memorySuggestions: MemorySuggestion[];
  plans: Json[];
  terminalRuns: Json[];
  tasks: Json[];
  approvals: Json[];
  eventCursor: number;
  tools: ToolMetadata[];
  activeProjectId: string | null;
  connected: boolean;
  busy: boolean;
  cognitiveProgress?: boolean;
  error?: string;
  initializeConversations: () => Promise<void>;
  refreshConversations: (query?: string) => Promise<void>;
  createConversation: () => Promise<void>;
  selectConversation: (id: string) => Promise<void>;
  renameConversation: (id: string, title: string) => Promise<void>;
  archiveConversation: (id: string, archived: boolean) => Promise<void>;
  deleteConversation: (id: string) => Promise<void>;
  pinConversation: (id: string, pinned: boolean) => Promise<void>;
  forkConversation: (id: string) => Promise<void>;
  editAndResubmit: (id: string, messageId: string, content: string) => Promise<void>;
  refreshMemorySuggestions: () => Promise<void>;
  reviewMemorySuggestion: (id: string, accept: boolean) => Promise<void>;
  sendMessage: (
    message: string,
    attachments?: ChatAttachment[],
    responseInstruction?: ResponseInstruction,
  ) => Promise<void>;
  cancelMessage: () => void;
  refresh: () => Promise<void>;
  refreshApprovals: () => Promise<void>;
  setActiveProject: (id?: string) => void;
  addProjectToState: (project: Project) => void;
  removeProjectFromState: (id: string) => void;
  clearError: () => void;
  applyEvents: (events: Json[]) => void;
}

const storedMessages = (): ChatMessage[] => {
  try {
    const value = JSON.parse(localStorage.getItem("omnis.chat.messages") ?? "[]");
    if (!Array.isArray(value)) return [];
    return value
      .filter((item): item is ChatMessage =>
        item !== null
        && typeof item === "object"
        && (item.role === "user" || item.role === "assistant")
        && typeof item.content === "string",
      )
      .map((item) => item.role === "assistant"
        ? { ...item, content: normalizeAssistantReply(item.content), streaming: false }
        : item);
  } catch {
    return [];
  }
};

const saveMessages = (messages: ChatMessage[]) => {
  try {
    localStorage.setItem("omnis.chat.messages", JSON.stringify(messages.slice(-200)));
  } catch {
    // Chat remains usable when browser storage is unavailable or full.
  }
};

const storedActiveProjectId = (): string | null => {
  try {
    return localStorage.getItem(activeProjectStorageKey);
  } catch {
    return null;
  }
};

const storedActiveConversationId = (): string | null => {
  try {
    return localStorage.getItem(activeConversationStorageKey);
  } catch {
    return null;
  }
};

const saveActiveConversationId = (conversationId: string | null) => {
  try {
    if (conversationId) localStorage.setItem(activeConversationStorageKey, conversationId);
    else localStorage.removeItem(activeConversationStorageKey);
  } catch {
    // The backend remains the source of truth when browser storage is unavailable.
  }
};

const createLocalConversation = (): ConversationSummary => {
  const now = new Date().toISOString();
  return {
    id: crypto.randomUUID(), title: "New chat", archived: false,
    pinned: false, created_at: now, updated_at: now, preview: "",
  };
};

const isBackendUnavailable = (error: unknown): boolean =>
  error instanceof Error && error.message.startsWith("OMNIS backend is unavailable at ");

const saveActiveProjectId = (projectId: string | null) => {
  try {
    if (projectId) localStorage.setItem(activeProjectStorageKey, projectId);
    else localStorage.removeItem(activeProjectStorageKey);
  } catch {
    // Project selection remains usable when browser storage is unavailable.
  }
};

export function normalizeAssistantReply(message: unknown): string {
  if (typeof message !== "string" || !message.trim() || /^(undefined|null)$/i.test(message.trim())) {
    return "OMNIS couldn't generate a usable response. Please try again.";
  }
  const cleaned = message.trim().split(/\r?\n/)
    .filter((line) => !/^\s*(undefined|null)\s*$/i.test(line))
    .join("\n")
    .trim();
  if (!cleaned) return "OMNIS couldn't generate a usable response. Please try again.";
  const paragraphs = cleaned.split(/\n{2,}/);
  if (/^(ANSWERED|SUCCESS|PARTIAL|REQUEST_FAILED|INSUFFICIENT_EVIDENCE|UNVERIFIED|MODEL_UNAVAILABLE)$/i.test(paragraphs[0].trim())) {
    paragraphs.shift();
  }
  return paragraphs.join("\n\n").trim()
    || "OMNIS couldn't generate a usable response. Please try again.";
}

export const useAppStore = create<AppState>((set, get) => ({
  messages: storedMessages(),
  conversations: [],
  conversationSearch: "",
  activeConversationId: storedActiveConversationId(),
  projects: [],
  missions: [],
  memories: [],
  memorySuggestions: [],
  plans: [],
  terminalRuns: [],
  tasks: [],
  approvals: [],
  eventCursor: 0,
  tools: [],
  activeProjectId: storedActiveProjectId(),
  connected: false,
  busy: false,
  cognitiveProgress: undefined,
  initializeConversations: async () => {
    try {
      const conversations = await api.listConversations();
      set({ conversations });
      void get().refreshMemorySuggestions();
      // Never interrupt or overwrite an actively streaming conversation (e.g., handed off from Home Composer)
      if (get().busy) return;
      const savedId = get().activeConversationId ?? storedActiveConversationId();
      const selected = conversations.find((item) => item.id === savedId)
        ?? conversations.find((item) => !item.archived)
        ?? conversations[0];
      if (selected) {
        if (get().activeConversationId === selected.id && get().messages.length > 0) return;
        await get().selectConversation(selected.id);
        return;
      }

      const legacyMessages = storedMessages();
      if (legacyMessages.length > 0) {
        const firstUserMessage = legacyMessages.find((item) => item.role === "user");
        const conversation = await api.createConversation(
          firstUserMessage?.content.slice(0, 80) || "Imported conversation",
        );
        for (const item of legacyMessages) {
          await api.appendConversationMessage(
            conversation.id, item.role, item.content,
          );
        }
        const updated = await api.listConversations();
        set({ conversations: updated });
        await get().selectConversation(conversation.id);
        return;
      }

      set({ activeConversationId: null, messages: [] });
      saveActiveConversationId(null);
    } catch (error) {
      set({
        error: error instanceof Error
          ? `Unable to load conversations: ${error.message}`
          : "Unable to load conversations.",
      });
    }
  },
  refreshConversations: async (query = "") => {
    const generation = ++conversationListGeneration;
    try {
      const conversations = await api.listConversations(query);
      if (generation === conversationListGeneration) {
        set({ conversations, conversationSearch: query });
      }
    } catch (error) {
      set({
        error: error instanceof Error
          ? `Unable to refresh conversations: ${error.message}`
          : "Unable to refresh conversations.",
      });
    }
  },
  createConversation: async () => {
    const generation = ++conversationLoadGeneration;
    ++conversationListGeneration;
    activeChatController?.abort();
    let conversation: ConversationSummary;
    let warning: string | undefined;
    try {
      conversation = await api.createConversation();
    } catch (error) {
      if (!isBackendUnavailable(error)) {
        set({
          error: error instanceof Error
            ? `Unable to create a conversation: ${error.message}`
            : "Unable to create a conversation.",
        });
        return;
      }
      conversation = createLocalConversation();
      warning = error instanceof Error
        ? `Backend unavailable; this chat is stored locally until it reconnects. ${error.message}`
        : "Backend unavailable; this chat is stored locally until it reconnects.";
    }
    if (generation !== conversationLoadGeneration) return;
    set((state) => ({
      conversations: [conversation, ...state.conversations],
      activeConversationId: conversation.id,
      messages: [],
      busy: false,
      cognitiveProgress: undefined,
      error: warning,
    }));
    saveMessages([]);
    saveActiveConversationId(conversation.id);
  },
  selectConversation: async (id) => {
    const generation = ++conversationLoadGeneration;
    activeChatController?.abort();
    set({ busy: false, cognitiveProgress: undefined });
    try {
      const messages = await api.conversationMessages(id);
      if (generation !== conversationLoadGeneration) return;
      const restored = messages
        .filter((item) => item.role === "user" || item.role === "assistant")
        .map((item): ChatMessage => ({
          id: item.id,
          role: item.role as ChatMessage["role"],
          content: item.role === "assistant"
            ? normalizeAssistantReply(item.content)
            : item.content,
          timestamp: item.created_at,
          ...(item.attachments?.length
            ? { attachments: item.attachments.map((attachment) => attachment.name) }
            : {}),
        }));
      set({
        activeConversationId: id,
        messages: restored,
        error: undefined,
      });
      saveMessages(restored);
      saveActiveConversationId(id);
    } catch (error) {
      if (generation !== conversationLoadGeneration) return;
      set({
        error: error instanceof Error
          ? `Unable to open conversation: ${error.message}`
          : "Unable to open conversation.",
      });
    }
  },
  renameConversation: async (id, title) => {
    const trimmed = title.trim();
    if (!trimmed) {
      set({ error: "Conversation title must not be empty." });
      return;
    }
    ++conversationListGeneration;
    try {
      const updated = await api.updateConversation(id, { title: trimmed });
      set((state) => ({
        conversations: state.conversations.map((item) =>
          item.id === id ? updated : item),
      }));
    } catch (error) {
      set({
        error: error instanceof Error
          ? `Unable to rename conversation: ${error.message}`
          : "Unable to rename conversation.",
      });
    }
  },
  archiveConversation: async (id, archived) => {
    ++conversationListGeneration;
    try {
      const updated = await api.updateConversation(id, { archived });
      set((state) => ({
        conversations: state.conversations.map((item) =>
          item.id === id ? updated : item),
      }));
    } catch (error) {
      set({
        error: error instanceof Error
          ? `Unable to update conversation: ${error.message}`
          : "Unable to update conversation.",
      });
    }
  },
  deleteConversation: async (id) => {
    ++conversationListGeneration;
    try {
      await api.deleteConversation(id);
      const remaining = get().conversations.filter((item) => item.id !== id);
      set({ conversations: remaining });
      if (get().activeConversationId === id) {
        const nextConversation = remaining.find((item) => !item.archived)
          ?? remaining[0];
        if (nextConversation) await get().selectConversation(nextConversation.id);
        else {
          ++conversationLoadGeneration;
          set({
            activeConversationId: null,
            messages: [],
            busy: false,
            cognitiveProgress: undefined,
          });
          saveMessages([]);
          saveActiveConversationId(null);
        }
      }
    } catch (error) {
      set({
        error: error instanceof Error
          ? `Unable to delete conversation: ${error.message}`
          : "Unable to delete conversation.",
      });
    }
  },
  pinConversation: async (id, pinned) => {
    try {
      const updated = await api.updateConversation(id, { pinned });
      set((state) => ({
        conversations: state.conversations.map((item) =>
          item.id === id ? updated : item),
      }));
    } catch (error) {
      set({
        error: error instanceof Error
          ? `Unable to pin conversation: ${error.message}`
          : "Unable to pin conversation.",
      });
    }
  },
  forkConversation: async (id) => {
    try {
      const conversation = await api.forkConversation(id);
      set((state) => ({ conversations: [conversation, ...state.conversations] }));
      await get().selectConversation(conversation.id);
    } catch (error) {
      set({
        error: error instanceof Error
          ? `Unable to fork conversation: ${error.message}`
          : "Unable to fork conversation.",
      });
    }
  },
  editAndResubmit: async (id, messageId, content) => {
    try {
      const messages = await api.editConversationMessage(id, messageId, content);
      set({
        messages: messages.map((item): ChatMessage => ({
          id: item.id,
          role: item.role as ChatMessage["role"],
          content: item.role === "assistant"
            ? normalizeAssistantReply(item.content)
            : item.content,
          timestamp: item.created_at,
          ...(item.attachments?.length
            ? { attachments: item.attachments.map((attachment) => attachment.name) }
            : {}),
        })),
        error: undefined,
      });
      saveMessages(get().messages);
      await get().sendMessage(content, [], "regenerate");
    } catch (error) {
      set({
        error: error instanceof Error
          ? `Unable to edit message: ${error.message}`
          : "Unable to edit message.",
      });
    }
  },
  refreshMemorySuggestions: async () => {
    try {
      set({ memorySuggestions: await api.memorySuggestions() });
    } catch (error) {
      set({
        error: error instanceof Error
          ? `Unable to load memory suggestions: ${error.message}`
          : "Unable to load memory suggestions.",
      });
    }
  },
  reviewMemorySuggestion: async (id, accept) => {
    try {
      await api.reviewMemorySuggestion(id, accept);
      await get().refreshMemorySuggestions();
      if (accept) await get().refresh();
    } catch (error) {
      set({
        error: error instanceof Error
          ? `Unable to review memory suggestion: ${error.message}`
          : "Unable to review memory suggestion.",
      });
    }
  },
  sendMessage: async (message, attachments = [], responseInstruction) => {
    const trimmed = message.trim();
    if (!trimmed) return;
    let conversationId = get().activeConversationId;
    try {
      if (!conversationId) {
        let conversation: ConversationSummary;
        try {
          conversation = await api.createConversation();
        } catch (error) {
          if (!isBackendUnavailable(error)) throw error;
          conversation = createLocalConversation();
        }
        conversationId = conversation.id;
        set((state) => ({
          conversations: [conversation, ...state.conversations],
          activeConversationId: conversation.id,
          ...(!get().connected ? { error: "Backend offline; your message will stay in this local chat until the connection returns." } : {}),
        }));
        saveActiveConversationId(conversation.id);
      } else {
        const activeConversation = get().conversations.find(
          (item) => item.id === conversationId,
        );
        if (activeConversation?.archived) {
          const restored = await api.updateConversation(
            conversationId, { archived: false },
          );
          set((state) => ({
            conversations: state.conversations.map((item) =>
              item.id === conversationId ? restored : item),
          }));
        }
      }
    } catch (error) {
      if (!isBackendUnavailable(error)) {
        set({
          error: error instanceof Error
            ? `Unable to start the conversation: ${error.message}`
            : "Unable to start the conversation.",
        });
        return;
      }
      const localConversation = createLocalConversation();
      conversationId = localConversation.id;
      set((state) => ({
        conversations: [localConversation, ...state.conversations],
        activeConversationId: conversationId,
        messages: [],
        error: error instanceof Error
          ? `Backend offline; this message is saved locally. ${error.message}`
          : "Backend offline; this message is saved locally.",
      }));
      saveMessages([]);
      saveActiveConversationId(conversationId);
    }
    const selectedConversationId = conversationId;
    if (!selectedConversationId) return;
    const userUid = crypto.randomUUID();
    const userMessage: ChatMessage = {
      id: userUid, clientKey: userUid, role: "user", content: trimmed,
      timestamp: new Date().toISOString(),
      ...(attachments.length ? { attachments: attachments.map((item) => item.name) } : {}),
    };
    const assistantId = crypto.randomUUID();
    const assistantMessage: ChatMessage = {
      id: assistantId, clientKey: assistantId, role: "assistant", content: "", timestamp: new Date().toISOString(),
      streaming: true,
    };
    const controller = new AbortController();
    activeChatController = controller;
    set((state) => {
      const messages = [
        ...state.messages,
        ...(responseInstruction ? [] : [userMessage]),
        assistantMessage,
      ];
      saveMessages(messages);
      return {
        messages,
        busy: true,
        error: undefined,
        cognitiveProgress: true,
      };
    });
    let streamedContent = "";
    try {
      let receivedResponse = false;
      let responseStatus: string | undefined;
      let streamFailure: string | undefined;
      const onEvent = (event: ExperienceStreamEvent) => {
        if (event.event_type === "token") {
          streamedContent += event.message;
        } else if (event.event_type === "web_search") {
          const wdata = (event.data ?? {}) as Json;
          set((state) => ({
            messages: state.messages.map((item) =>
              item.id === assistantId
                ? {
                  ...item,
                  trace: {
                    ...(item.trace ?? {}),
                    webSearch: {
                      phase: String(wdata.phase ?? "searching"),
                      query: String(wdata.query ?? ""),
                      message: event.message,
                      mode: String(wdata.mode ?? "local"),
                      sources: Array.isArray(wdata.sources) ? wdata.sources : [],
                    },
                  },
                }
                : item,
            ),
          }));
        } else if (event.event_type === "response") {
          receivedResponse = true;
          const data = event.data;
          const explainability = data.explainability as Json | undefined;
          const failedResponse = ["FAILED", "MODEL_UNAVAILABLE", "PREPARATION_FAILED", "REQUEST_FAILED"]
            .includes(responseStatus ?? "");
          if (failedResponse) streamFailure = event.message;
          const nextProjectId = typeof data.project_id === "string" && data.project_id
            ? data.project_id
            : undefined;
          if (nextProjectId) {
            saveActiveProjectId(nextProjectId);
          }
          set((state) => {
            const messages = state.messages.map((item) => item.id === assistantId
              ? {
                ...item,
                content: normalizeAssistantReply(event.message),
                streaming: false,
                trace: {
                  ...explainability,
                  model: data.model,
                  max_output_tokens: data.max_output_tokens,
                  question_type: data.question_type,
                  confidence: data.confidence,
                  truthfulness: data.truthfulness,
                  evidence: data.evidence,
                  context_sources: data.context_sources,
                  verification: data.verification ?? explainability?.verification,
                  reflection: data.reflection ?? explainability?.reflection,
                  selected_agents: data.selected_agents,
                  task: data.task,
                  disagreement: data.disagreement,
                  telemetry_id: data.telemetry_id,
                  latency_ms: data.latency_ms,
                  mission_impact: data.mission_impact,
                  project_impact: data.project_impact,
                  repository_impact: data.repository_impact,
                  knowledge_updates: data.knowledge_updates,
                  learning_generated: data.learning_generated,
                  unified_workflow: data.unified_workflow,
                  autonomous_workflow: data.autonomous_workflow,
                  conversational_routing: data.conversational_routing,
                  conversational_actions: data.conversational_actions,
                  entity_dossiers: data.entity_dossiers,
                  omnis_state: data.omnis_state,
                  brain_route: data.brain_route,
                  evidence_insight: data.evidence_insight,
                  web_sources: data.web_sources,
                  web_search_mode: data.web_search_mode,
                },
              }
              : item);
            saveMessages(messages);
            return {
              messages,
              cognitiveProgress: undefined,
              ...(nextProjectId ? { activeProjectId: nextProjectId } : {}),
            };
          });
        } else if (event.event_type === "status") {
          responseStatus = event.message;
        } else if (event.event_type === "error") {
          streamFailure = event.message;
        }
      };
      await api.streamExperience(
        trimmed, get().activeProjectId ?? undefined, undefined, onEvent,
        controller.signal, selectedConversationId,
        {
          attachments,
          responseInstruction,
          includeUserTurn: !responseInstruction,
        },
      );
      if (streamFailure) throw new Error(streamFailure);
      if (!receivedResponse) throw new Error("OMNIS stream ended before the response completed");
      try {
        const persistedMessages = await api.conversationMessages(selectedConversationId);
        set((state) => {
          const remaining = [...state.messages];
          const synced = persistedMessages
            .filter((item) => item.role === "user" || item.role === "assistant")
            .map((item): ChatMessage => {
              const normalizedItemContent = item.role === "assistant"
                ? normalizeAssistantReply(item.content)
                : item.content;
              let matchIndex = remaining.findIndex((current) => current.id === item.id);
              if (matchIndex < 0) {
                matchIndex = remaining.findIndex((current) =>
                  current.role === item.role
                  && (current.content === item.content || current.content === normalizedItemContent));
              }
              const current = matchIndex >= 0 ? remaining.splice(matchIndex, 1)[0] : undefined;
              return {
                ...(current ?? {
                  id: item.id, role: item.role as ChatMessage["role"],
                  content: normalizedItemContent, timestamp: item.created_at,
                }),
                id: item.id,
                content: normalizedItemContent,
                streaming: false,
                clientKey: current?.clientKey ?? current?.id ?? item.id,
                timestamp: item.created_at,
                ...(item.attachments?.length
                  ? { attachments: item.attachments.map((attachment) => attachment.name) }
                  : {}),
              };
            });
          // Never re-append unmatched `remaining` items — persisted SQLite messages are
          // authoritative for this conversation and re-appending caused ghost replies
          // to stick at the bottom after every new turn.
          saveMessages(synced);
          return { messages: synced };
        });
      } catch (error) {
        set({
          error: error instanceof Error
            ? `Response completed, but chat message IDs could not be synchronized: ${error.message}`
            : "Response completed, but chat message IDs could not be synchronized.",
          });
      }
      set({ busy: false, cognitiveProgress: undefined });
      await get().refreshConversations(get().conversationSearch);
      await get().refreshMemorySuggestions();
      if (["SUCCESS", "PARTIAL", "AWAITING_APPROVAL", "COMPLETED", "ANSWERED"].includes(responseStatus ?? "")) {
        await get().refresh();
      }
    } catch (error) {
      const cancelled = controller.signal.aborted;
      const message = error instanceof Error ? error.message : "Request failed";
      set((state) => {
        const messages = state.messages.map((item) => item.id === assistantId
          ? {
            ...item,
            content: item.content || (cancelled ? streamedContent : message),
            streaming: false,
            ...(cancelled ? { trace: { ...item.trace, cancelled: true } } : {}),
          }
          : item);
        saveMessages(messages);
        return {
          messages,
          busy: false,
          cognitiveProgress: undefined,
          error: cancelled ? undefined : message,
        };
      });
    } finally {
      if (activeChatController === controller) activeChatController = undefined;
    }
  },
  refreshApprovals: async () => {
    const requestGeneration = ++approvalRefreshGeneration;
    try {
      const approvals = await api.approvals();
      if (requestGeneration === approvalRefreshGeneration) set({ approvals });
    } catch (error) {
      if (requestGeneration === approvalRefreshGeneration) {
        set({
          error: error instanceof Error
            ? `Unable to refresh approvals: ${error.message}`
            : "Unable to refresh approvals.",
        });
      }
    }
  },
  cancelMessage: () => activeChatController?.abort(),
  refresh: async () => {
    const requestGeneration = ++refreshGeneration;
    const approvalRequestGeneration = ++approvalRefreshGeneration;
    refreshAbortController?.abort();
    const requestController = new AbortController();
    refreshAbortController = requestController;
    set({ error: undefined });
    try {
      const [projects, missions, tools, memories, tasks, approvals, terminalRuns] = await Promise.all([
        api.projects(), api.missions(), api.tools(), api.allMemories(), api.listTasks(),
        api.approvals(), api.executions(),
      ]);
      if (requestGeneration !== refreshGeneration) return;
      const selectedProjectId = get().activeProjectId;
      const projectId = selectedProjectId && projects.some((project) => project.id === selectedProjectId)
        ? selectedProjectId
        : projects.find((project) => project.is_active)?.id ?? projects[0]?.id ?? null;
      const plans = projectId ? await api.plans(projectId, requestController.signal) : [];
      if (requestGeneration !== refreshGeneration) return;
      refreshAbortController = undefined;
      set({
        projects,
        missions,
        memories,
        tasks,
        ...(approvalRequestGeneration === approvalRefreshGeneration ? { approvals } : {}),
        plans,
        terminalRuns,
        tools,
        activeProjectId: projectId,
        connected: true,
      });
      saveActiveProjectId(projectId);
    } catch (error) {
      if (requestGeneration !== refreshGeneration) return;
      refreshAbortController = undefined;
      set({
        connected: false,
        error: error instanceof Error
          ? `${error.message}. Backend URL: ${apiBaseUrl}`
          : `Unable to connect to OMNIS backend at ${apiBaseUrl}`,
      });
    }
  },
  setActiveProject: (activeProjectId) => {
    const currentProjects = get().projects;
    const selectedProjectId = activeProjectId && currentProjects.some(
      (project) => project.id === activeProjectId,
    ) ? activeProjectId : null;
    refreshGeneration += 1;
    refreshAbortController?.abort();
    refreshAbortController = undefined;
    set({
      activeProjectId: selectedProjectId,
      projects: currentProjects.map((p) => ({
        ...p,
        is_active: selectedProjectId !== null && p.id === selectedProjectId,
      })),
      plans: [],
    });
    saveActiveProjectId(selectedProjectId);
    if (selectedProjectId) {
      void api.setActiveProject?.(selectedProjectId).catch(() => {});
    }
  },
  addProjectToState: (project) => {
    const { projects, activeProjectId } = get();
    const existing = projects.some((item) => item.id === project.id);
    const updatedProjects = existing
      ? projects.map((item) => item.id === project.id ? { ...item, ...project } : item)
      : [...projects, project];
    const selectedProjectId = activeProjectId && updatedProjects.some(
      (item) => item.id === activeProjectId,
    )
      ? activeProjectId
      : updatedProjects.find((item) => item.is_active)?.id
        ?? updatedProjects[0]?.id
        ?? null;
    refreshGeneration += 1;
    refreshAbortController?.abort();
    refreshAbortController = undefined;
    set({
      projects: updatedProjects,
      activeProjectId: selectedProjectId,
      plans: selectedProjectId === activeProjectId ? get().plans : [],
    });
    saveActiveProjectId(selectedProjectId);
  },
  removeProjectFromState: (projectId) => {
    const { projects, activeProjectId } = get();
    const remainingProjects = projects.filter((project) => project.id !== projectId);
    if (remainingProjects.length === projects.length) return;
    const selectedProjectId = activeProjectId === projectId
      ? remainingProjects.find((project) => project.is_active)?.id
        ?? remainingProjects[0]?.id
        ?? null
      : activeProjectId;
    refreshGeneration += 1;
    refreshAbortController?.abort();
    refreshAbortController = undefined;
    set({
      projects: remainingProjects,
      activeProjectId: selectedProjectId,
      plans: activeProjectId === projectId ? [] : get().plans,
    });
    saveActiveProjectId(selectedProjectId);
  },
  clearError: () => set({ error: undefined }),
  applyEvents: (events) => {
    if (events.length === 0) return;
    const newest = events.reduce((cursor, event) =>
      Math.max(cursor, Number(event.id ?? 0)), get().eventCursor);
    set({ eventCursor: newest });
    void get().refresh();
  },
}));
