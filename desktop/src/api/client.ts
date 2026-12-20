export type Json = Record<string, unknown>;

export interface OwnerProfileRecord {
  user_id: string;
  display_name: string;
  primary_role: string;
  communication_style: string;
  preferred_title: string;
  primary_focus: string;
  timezone: string;
  created_at: string;
  updated_at: string;
}

export interface OnboardingStateRecord {
  user_id: string;
  installation_id: string;
  status: string;
  current_step: string;
  selected_tier: string | null;
  custom_models: Record<string, string>;
  hardware_snapshot: Record<string, unknown> | null;
  first_conversation_id: string | null;
  started_at: string | null;
  updated_at: string | null;
  completed_at: string | null;
}

export interface ModelDownloadJobRecord {
  id: string;
  user_id: string;
  model_name: string;
  role: string;
  status: "queued" | "pulling" | "paused" | "completed" | "failed";
  digest: string;
  total_bytes: number;
  completed_bytes: number;
  percent: number;
  status_detail: string;
  error_message: string;
  attempt_count: number;
  started_at: string | null;
  updated_at: string | null;
  completed_at: string | null;
}

export interface OnboardingStatusResponse {
  installation_id: string;
  is_first_run: boolean;
  resumable: boolean;
  has_pending_downloads: boolean;
  state: OnboardingStateRecord;
  owner_profile: OwnerProfileRecord | null;
  download_jobs: ModelDownloadJobRecord[];
  ollama: {
    reachable: boolean;
    installed_models: string[];
  };
}

export interface OnboardingInitializeResponse {
  installation_id: string;
  status: string;
  selected_tier: string;
  resolved_models: Record<string, string>;
  conversation_id: string;
  redirect_url: string;
  preset_tiers: string[];
}

export interface WorkflowCapabilitiesResponse {
  ollama_reachable: boolean;
  installed_models: string[];
  has_coding_model: boolean;
  has_reasoning_model: boolean;
  has_embedding_model: boolean;
  has_vision_model: boolean;
  coding_models: string[];
  reasoning_models: string[];
  embedding_models: string[];
  vision_models: string[];
  mode: "ai_synthesis" | "offline_scaffold";
  reason: string;
  recommended_tier: string;
  recommended_coding_model: string;
  recommended_coding_size_gb: number;
  estimated_storage_gb: number;
  disk_free_gb: number;
  banner_title: string;
  banner_message: string;
}

export interface Project {
  id: string;
  path?: string;
  root_path?: string;
  name?: string;
  active?: boolean;
  is_active?: boolean;
  summary?: string;
  [key: string]: unknown;
}

export interface Memory {
  id: string;
  type: string;
  source: string;
  content?: string;
  timestamp: string;
  confidence: number;
  importance: number;
  scope: string;
  provenance?: Json;
  [key: string]: unknown;
}

export interface AgentResponse {
  request_id: string;
  intent: string;
  status: string;
  message: string;
  data: Json;
}

export interface ExperienceStreamEvent {
  event_type: string;
  message: string;
  data: Json;
}

export interface ChatAttachment {
  name: string;
  content_base64: string;
}

export type ResponseInstruction = "regenerate" | "continue" | "longer" | "shorter";

export interface ConversationSummary {
  id: string;
  title: string;
  archived: boolean;
  pinned?: boolean;
  created_at: string;
  updated_at: string;
  preview: string;
}

export interface ConversationMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  created_at: string;
  attachments?: Array<{ id: string; name: string; kind: string }>;
}

export interface MemorySuggestion {
  id: string;
  conversation_id: string;
  category: string;
  content: string;
  created_at: string;
}

export interface Mission {
  id: string;
  title: string;
  purpose: string;
  status: string;
  [key: string]: unknown;
}

export interface Goal {
  id: string;
  title: string;
  description: string;
  status: string;
}

export interface Milestone {
  id: string;
  goal_id: string;
  title: string;
  status: string;
}

export interface MissionSnapshot extends Json {
  mission: Mission;
  goals: Goal[];
  milestones: Milestone[];
  progress: {
    percent: number;
    milestone_percent: number | null;
    completed_milestones: number;
    total_milestones: number;
  };
  bottleneck: { title: string } | null;
  next_action: { title: string } | null;
}

export interface RepairRecord {
  id: string;
  category: string;
  error: string;
  repair: string;
  outcome: string;
  confidence: number;
  created_at: string;
}

export interface RepairHistory {
  success_rate: number | null;
  records: RepairRecord[];
}

export interface GrowthReport {
  period_start: string;
  period_end: string;
  knowledge_count: {
    total: number;
    memories: number;
    insights: number;
    graph_entities: number;
  };
  learning_velocity: {
    recent: number;
    previous: number;
    change: number | null;
    trend: string;
    unit: string;
  };
  mission_growth: {
    missions: number;
    active_missions: number;
    goals: number;
    completed_goals: number;
    activity_events: number;
    progress: number | null;
  };
  repository_understanding: {
    projects: number;
    files: number;
    symbols: number;
    dependencies: number;
  };
  world_awareness: {
    events: number;
    verified_events: number;
    insights: number;
    verified_rate: number | null;
  };
  confidence_trends: {
    sample_count: number;
    average: number | null;
    trend: string;
    points: Array<{ date: string; average: number; samples: number }>;
  };
  repair_success: { attempts: number; successful: number; rate: number | null };
  verification_success: { attempts: number; passed: number; rate: number | null };
  learning_timeline: Array<{
    kind: string;
    title: string;
    summary: string;
    timestamp: string;
  }>;
  evolution_graph: Array<{
    date: string;
    knowledge: number;
    mission: number;
    world: number;
  }>;
}

export interface ToolMetadata {
  name: string;
  description: string;
  input_schema: Json;
  output_schema: Json;
  risk_classification: string;
  destructive: boolean;
}

export interface ApiClient {
  experience(message: string, projectId?: string, runtimeId?: string): Promise<AgentResponse>;
  streamExperience(
    message: string,
    projectId: string | undefined,
    runtimeId: string | undefined,
    onEvent: (event: ExperienceStreamEvent) => void,
    signal: AbortSignal,
    conversationId?: string,
    options?: {
      attachments?: ChatAttachment[];
      responseInstruction?: ResponseInstruction;
      includeUserTurn?: boolean;
    },
  ): Promise<void>;
  listConversations(query?: string, archived?: boolean): Promise<ConversationSummary[]>;
  createConversation(title?: string): Promise<ConversationSummary>;
  conversationMessages(id: string): Promise<ConversationMessage[]>;
  appendConversationMessage(
    id: string, role: "user" | "assistant", content: string,
  ): Promise<void>;
  updateConversation(
    id: string, changes: { title?: string; archived?: boolean; pinned?: boolean },
  ): Promise<ConversationSummary>;
  forkConversation(id: string): Promise<ConversationSummary>;
  editConversationMessage(id: string, messageId: string, content: string): Promise<ConversationMessage[]>;
  deleteConversation(id: string): Promise<void>;
  action(action: string, payload: Json, projectId?: string): Promise<Json>;
  projects(): Promise<Project[]>;
  createProject(name: string, path?: string): Promise<Project>;
  setActiveProject(id: string): Promise<Project>;
  deleteProject(id: string): Promise<void>;
  analyzeProject(id: string): Promise<Json>;
  projectSummary(id: string): Promise<Json>;
  projectArchitecture(id: string): Promise<Json>;
  projectGraph(id: string, view?: string, query?: string): Promise<Json>;
  projectSymbols(id: string): Promise<Json[]>;
  memories(query: string): Promise<Memory[]>;
  allMemories(): Promise<Memory[]>;
  memorySuggestions(): Promise<MemorySuggestion[]>;
  reviewMemorySuggestion(id: string, accept: boolean): Promise<Json>;
  listTasks(): Promise<Json[]>;
  approvals(): Promise<Json[]>;
  events(sinceId?: number): Promise<Json[]>;
  plans(projectId: string, signal?: AbortSignal): Promise<Json[]>;
  plan(id: string): Promise<Json>;
  submitPlan(id: string): Promise<Json>;
  runtimes(id: string): Promise<Json>;
  runtimeHistory(): Promise<Json[]>;
  executeRuntime(id: string): Promise<Json>;
  runtimeEvents(id: string): Promise<Json[]>;
  codingActions(sessionId: string): Promise<Json[]>;
  executions(): Promise<Json[]>;
  terminalHistory(projectId: string): Promise<Json[]>;
  executeTerminal(id: string): Promise<Json>;
  tools(): Promise<ToolMetadata[]>;
  tasks(id: string): Promise<Json>;
  updateTask(id: string, status: string): Promise<Json>;
  createMemory(content: string, projectId?: string): Promise<Json>;
  updateMemory(id: string, changes: { content?: string; provenance?: Json }): Promise<Json>;
  deleteMemory(id: string): Promise<void>;
  approveRuntime(id: string): Promise<Json>;
  approveCodingAction(id: string): Promise<Json>;
  rejectCodingAction(id: string): Promise<Json>;
  approvePlan(id: string): Promise<Json>;
  rejectApproval(id: string): Promise<Json>;
  approveTerminal(id: string): Promise<Json>;
  approveChangeSet(id: string): Promise<Json>;
  changeSet(id: string): Promise<Json>;
  terminalExecution(id: string): Promise<Json>;
  codingQualityGates(id: string): Promise<Json>;
  verifiedCodingExecute(id: string): Promise<Json>;
  missions(): Promise<Mission[]>;
  mission(id: string): Promise<MissionSnapshot>;
  createMission(title: string, purpose: string): Promise<Mission>;
  createGoal(missionId: string, title: string, description?: string): Promise<Json>;
  createMilestone(missionId: string, goalId: string, title: string): Promise<Json>;
  updateMilestone(missionId: string, milestoneId: string, status: string): Promise<Json>;
  repairHistory(projectId: string): Promise<RepairHistory>;
  consciousnessSummary(): Promise<Json>;
  consciousnessInsights(): Promise<Json[]>;
  consciousnessPatterns(): Promise<Json[]>;
  consciousnessLearnings(): Promise<Json[]>;
  consciousnessReasoning(): Promise<Json[]>;
  consciousnessAwareness(): Promise<Json>;
  createDecision(decision: string, rationale: string, missionId?: string): Promise<Json>;
  intelligenceMetrics(): Promise<Json>;
  intelligenceEvidence(): Promise<Json>;
  intelligenceReflection(): Promise<Json>;
  intelligenceModels(): Promise<Json>;
  intelligenceVerification(): Promise<Json>;
  systemProfile(): Promise<Json>;
  onboardingStatus(): Promise<OnboardingStatusResponse>;
  saveOnboardingOwner(payload: {
    display_name: string;
    primary_role: string;
    communication_style: string;
    preferred_title?: string;
    primary_focus?: string;
    timezone?: string;
  }): Promise<Json>;
  streamOnboardingScan(
    onEvent: (event: Json) => void,
    signal?: AbortSignal,
  ): Promise<void>;
  streamOnboardingOllamaInstall(
    onEvent: (event: Json) => void,
    signal?: AbortSignal,
  ): Promise<void>;
  streamOnboardingModelInstall(
    tier: string,
    customModels: Record<string, string> | undefined,
    onEvent: (event: Json) => void,
    signal?: AbortSignal,
  ): Promise<void>;
  cancelOnboardingModelInstall(modelName?: string): Promise<Json>;
  streamOnboardingModelRetry(
    modelName: string | undefined,
    onEvent: (event: Json) => void,
    signal?: AbortSignal,
  ): Promise<void>;
  initializeOnboarding(
    selectedTier?: string,
    customModels?: Record<string, string>,
  ): Promise<OnboardingInitializeResponse>;
  skipOnboarding(): Promise<Json>;
  mcpServers(): Promise<Json[]>;
  registerMcpServer(payload: Json): Promise<Json>;
  toggleMcpServer(serverId: string, enabled: boolean): Promise<Json>;
  callMcpTool(serverId: string, toolName: string, args: Json, approvedProposalId?: string): Promise<Json>;
  approveMcpProposal(proposalId: string): Promise<Json>;
  personalProfile(category?: string): Promise<Json[]>;
  upsertPersonalProfile(key: string, value: string, why?: string, category?: string): Promise<Json>;
  forgetPersonalProfile(id: string): Promise<Json>;
  liveContext(projectId?: string, conversationId?: string): Promise<Json>;
  orchestrateWorkspace(message: string, projectId?: string): Promise<Json>;
  approveAndExecuteWorkflow(planId: string, missionId?: string): Promise<Json>;
  watcherStatus(): Promise<Json>;
  watcherScan(projectId?: string): Promise<Json>;
  nudges(): Promise<Json[]>;
  dismissNudge(id: string, options?: { mode?: "dismiss_until_change" | "snooze"; snoozeDays?: number; stateFingerprint?: string }): Promise<Json>;
  wakeupSchedule(): Promise<Json>;
  configureWakeupSchedule(payload: { enabled?: boolean; morning_time?: string; respect_dnd?: boolean }): Promise<Json>;
  checkWakeupSchedule(payload?: { os_dnd_active?: boolean; force?: boolean }): Promise<Json>;
  googleDashboard(): Promise<Json>;
  configureGoogleSuite(payload: Json): Promise<Json>;
  startGoogleOAuth(options?: { enabled_services?: string[]; service_access_modes?: Record<string, string>; select_account?: boolean }): Promise<Json>;
  logoutGoogleSuite(options?: { revoke?: boolean; remove_account?: boolean }): Promise<Json>;
  syncGoogleSuite(): Promise<Json>;
  createGmailDraft(payload: { to: string; subject: string; body: string; thread_id?: string }): Promise<Json>;
  googleMeetingBrief(eventId: string): Promise<Json>;
  attachGoogleItem(payload: { service: string; item_id: string; target: "project_brain" | "memory" | "workflow"; project_id?: string }): Promise<Json>;
  googleMorningBriefing(): Promise<Json>;
  brainPartitions(): Promise<Json>;
  switchGoogleAccount(accountEmail: string): Promise<Json>;
  purgeGoogleCache(): Promise<Json>;
  googleSecuritySummary(): Promise<Json>;
  googleGmailMessage(messageId: string): Promise<Json>;
  googleSmartReply(payload: { email_id: string; tone?: string; custom_instruction?: string; use_llm?: boolean }): Promise<Json>;
  approveGoogleMemoryCandidate(payload: { candidate_id: string; content: string; source_service?: string; source_id?: string; project_id?: string | null }): Promise<Json>;
  dismissGoogleMemoryCandidate(candidateId: string): Promise<Json>;
  proposeGoogleAction(payload: { service: string; action_type: string; title: string; payload: Json }): Promise<Json>;
  runGoogleCommand(message: string): Promise<Json>;
  createGoogleCalendarEvent(payload: { title: string; start_iso: string; duration_minutes?: number; location?: string; description?: string }): Promise<Json>;
  updateGoogleCalendarEvent(eventId: string, payload: { title?: string; start_iso?: string; location?: string; description?: string }): Promise<Json>;
  deleteGoogleCalendarEvent(eventId: string): Promise<Json>;
  computeGoogleRoute(payload: { origin?: string; destination: string; mode?: string }): Promise<Json>;
  searchGooglePlaces(query: string, near?: string): Promise<Json>;
  sendGoogleEmail(payload: { to: string; subject: string; body: string }): Promise<Json>;
  modifyGoogleEmail(messageId: string, payload: { mark_read?: boolean; archive?: boolean }): Promise<Json>;
  extractGmailTasks(): Promise<Json>;
  createGoogleDoc(payload: { title: string; content?: string }): Promise<Json>;
  appendGoogleDoc(docId: string, text: string): Promise<Json>;
  renameGoogleDriveFile(fileId: string, title: string): Promise<Json>;
  indexDriveMemory(): Promise<Json>;
  createGoogleTask(payload: { title: string; notes?: string }): Promise<Json>;
  updateGoogleTask(taskId: string, payload: { title?: string; notes?: string; completed?: boolean }): Promise<Json>;
  deleteGoogleTask(taskId: string): Promise<Json>;
  approveMailTodoProposal?(payload: { email_id: string; title: string; notes?: string; due_iso?: string | null; kind?: string }): Promise<Json>;
  dismissMailTodoProposal?(emailId: string): Promise<Json>;
  deleteGoogleTodoTask?(taskId: string, source?: string): Promise<Json>;
  suggestTodoCompletion?(payload: { task_id?: string; title: string; context?: string; due?: string | null; kind?: string }): Promise<Json>;
  approveGoogleAction(actionId: string): Promise<Json>;
  rejectGoogleAction(actionId: string): Promise<Json>;
  upsertGoogleAutomation(payload: Json): Promise<Json>;
  runGoogleAutomation(ruleId: string): Promise<Json>;
  dailyBriefing(): Promise<Json>;
  sessionContinuity(): Promise<Json>;
  attentionSignals(): Promise<Json>;
  simulateProactiveActivity(payload: Json): Promise<Json>;
  omnisStateModel(projectId?: string, conversationId?: string): Promise<Json>;
  conversationRoutingLogs(limit?: number): Promise<Json[]>;
  classifyConversationPrompt(message: string, projectId?: string): Promise<Json>;
  chatObservations(): Promise<Json[]>;
  dismissChatObservation(obsId: string, stateFingerprint?: string): Promise<Json>;
  proposeGmailReply(payload: { to: string; subject: string; body: string; thread_id?: string }): Promise<Json>;
  conversationEntities(): Promise<Json>;
  conversationEntityDossier(query: string): Promise<Json>;
  autonomousWorkflows(limit?: number): Promise<Json[]>;
  workflowCapabilities?(): Promise<WorkflowCapabilitiesResponse>;
  startLiveApp?(projectId: string, restart?: boolean): Promise<Json>;
  stopLiveApp?(projectId: string): Promise<Json>;
  liveAppStatus?(projectId: string): Promise<Json>;
  deepRepoIntelligence?(projectId: string): Promise<Json>;
  readRepoFile?(projectId: string, relPath: string): Promise<Json>;
  proposeSurgicalEdit?(projectId: string, payload: { rel_path: string; new_content: string; reason?: string }): Promise<Json>;
  approveSurgicalEdit?(projectId: string, proposalId: string): Promise<Json>;
  rollbackSurgicalEdit?(projectId: string, proposalId: string): Promise<Json>;
  projectDecisions?(projectId: string): Promise<Json[]>;
  addProjectDecision?(projectId: string, payload: { title: string; rationale: string; rejected_alternatives?: string }): Promise<Json>;
  userIntelligence?(): Promise<Json>;
  refreshUserIntelligence?(): Promise<Json>;
  toggleUserIntelligence?(learningEnabled: boolean): Promise<Json>;
  upsertUserTrait?(payload: { category: string; value: string; trait_id?: string }): Promise<Json>;
  deleteUserTrait?(traitId: string): Promise<Json>;
  stabilizePanic?(payload?: {
    reason?: string;
    anomaly_type?: string;
    active_project_id?: string | null;
    conversation_id?: string | null;
    active_model?: string;
    elapsed_ms?: number;
    previous_core_state?: string;
  }): Promise<Json>;
  stabilizeRecover?(action: "resume" | "safe_resume" | "terminate_workflow" | "reset_context", snapshotId?: string): Promise<Json>;
  stabilizeStatus?(): Promise<Json>;
  startAutonomousWorkflow(objective: string, options?: { project_id?: string; project_name?: string; project_brief?: string; attachments?: ChatAttachment[]; run_async?: boolean }): Promise<Json>;
  getAutonomousWorkflow(workflowId: string): Promise<Json>;
  pauseAutonomousWorkflow(workflowId: string): Promise<Json>;
  resumeAutonomousWorkflow(workflowId: string): Promise<Json>;
  cancelAutonomousWorkflow(workflowId: string): Promise<Json>;
  deleteAutonomousWorkflow?(workflowId: string): Promise<Json>;
  upgradeAutonomousWorkflow?(workflowId: string, instruction: string): Promise<Json>;
  memoryHealth?(): Promise<Json>;
  compactMemoryBank?(): Promise<Json>;
  checkWorkflowDeadlineBreach(workflowId: string, payload?: { simulated_elapsed_seconds?: number; blocker?: string }): Promise<Json>;
  notificationHub(category?: string): Promise<Json>;
  notificationPreferences?(): Promise<Json>;
  updateNotificationPreferences?(patch: Json): Promise<Json>;
  emitTestOsAlert?(payload?: { title?: string; body?: string; route?: string }): Promise<Json>;
  markNotificationRead(notifId: string): Promise<Json>;
  markAllNotificationsRead(): Promise<Json>;
  dismissNotification(notifId: string): Promise<Json>;
  snoozeNotification(notifId: string, minutes?: number): Promise<Json>;
  plugins(includeHealth?: boolean): Promise<Json[]>;
  uiPackStatus?(): Promise<Json>;
  configurePlugin(pluginId: string, payload: { enabled?: boolean; granted_permissions?: string[] }): Promise<Json>;
  invokePlugin(pluginId: string, action: string, args?: Json, approvedProposalId?: string): Promise<Json>;
  pluginExecutions(params?: { workflowId?: string; pluginId?: string; limit?: number }): Promise<Json[]>;
  pluginApprovals(): Promise<Json[]>;
  approvePluginProposal(proposalId: string): Promise<Json>;
  rejectPluginProposal(proposalId: string): Promise<Json>;
  hybridStatus(): Promise<Json>;
  configureHybrid(payload: Json): Promise<Json>;
  previewHybridRedaction(prompt: string): Promise<Json>;
  omnirouteStatus?(force?: boolean): Promise<Json>;
  setOmnirouteMode?(mode: "local" | "online" | "hybrid", omnirouteUrl?: string): Promise<Json>;
  setupOmniroute?(allowInstall?: boolean, asyncMode?: boolean): Promise<Json>;
  saveOmnirouteApiKey?(apiKey: string): Promise<Json>;
  launchOmnirouteOAuth?(providerId: string): Promise<Json>;
  quickConnectOmnirouteProvider?(providerId: string): Promise<Json>;
  syncOmnirouteContext?(payload?: {
    project_id?: string | null;
    project_name?: string;
    active_goal?: string;
  }): Promise<Json>;
  stopOmniroute?(): Promise<Json>;
  ponytailPreview?(text: string, redactPii?: boolean): Promise<Json>;
  voiceStatus?(): Promise<Json>;
  updateVoicePreferences?(patch: Json): Promise<Json>;
  voiceListen?(timeoutSeconds?: number): Promise<Json>;
  analyticOverview?(startDate?: string, endDate?: string): Promise<Json>;
  exportAnalyticsPdf?(payload: { owner_name?: string; start_date?: string; end_date?: string }): Promise<Json>;
  analyzeDataset?(payload: { filename: string; content_base64?: string; content_text?: string; question?: string; sql_query?: string; row_limit?: number }): Promise<Json>;
  exportDataAnalysisPdf?(payload: { filename: string; owner_name?: string; question?: string; sql_query?: string; row_limit?: number; profile?: unknown; content_base64?: string }): Promise<Json>;
  firewallStatus?(): Promise<Json>;
  firewallScan?(payload: { text?: string; url?: string }): Promise<Json>;
  webAccessStatus?(): Promise<Json>;
  setWebAccess?(enabled: boolean): Promise<Json>;
  profileOverview?(): Promise<Json>;
  factoryResetOmnisData?(confirmPhrase: string): Promise<Json>;
  growth(): Promise<GrowthReport>;
  explainability(requestId: string): Promise<Json>;
  worldAwareness(): Promise<Json>;
  syncWorldAwareness(): Promise<Json>;
  queryWorldAwareness(question: string): Promise<Json>;
}

const userId = () => localStorage.getItem("omnis.user_id") ?? "desktop-user";

export function getApiBaseUrl(): string {
  const fromElectron =
    typeof window !== "undefined" ? window.omnisDesktop?.getBackendUrl?.() : undefined;
  return fromElectron || import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
}

export const apiBaseUrl = getApiBaseUrl();

function parseStreamEvent(line: string): ExperienceStreamEvent {
  const parsed: unknown = JSON.parse(line);
  if (
    !parsed || typeof parsed !== "object"
    || !("event_type" in parsed) || typeof parsed.event_type !== "string"
    || !("message" in parsed) || typeof parsed.message !== "string"
    || !("data" in parsed) || !parsed.data || typeof parsed.data !== "object"
  ) {
    throw new Error("OMNIS returned an invalid streaming event");
  }
  return parsed as ExperienceStreamEvent;
}

async function consumeNdjson(
  response: Response,
  onEvent: (event: ExperienceStreamEvent) => void,
): Promise<void> {
  if (!response.ok) {
    const text = await response.text();
    let detail = `OMNIS API returned ${response.status}`;
    try {
      const body = JSON.parse(text) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      if (text) detail = text.slice(0, 1000);
    }
    throw new Error(detail);
  }
  if (!response.body) throw new Error("OMNIS response did not support streaming");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let pending = "";
  while (true) {
    const { done, value } = await reader.read();
    pending += decoder.decode(value, { stream: !done });
    const lines = pending.split(/\r?\n/);
    pending = lines.pop() ?? "";
    for (const line of lines) {
      if (line) onEvent(parseStreamEvent(line));
    }
    if (done) break;
  }
  if (pending.trim()) onEvent(parseStreamEvent(pending));
}

async function streamExperience(
  message: string,
  projectId: string | undefined,
  runtimeId: string | undefined,
  onEvent: (event: ExperienceStreamEvent) => void,
  signal: AbortSignal,
  conversationId?: string,
  options?: {
    attachments?: ChatAttachment[];
    responseInstruction?: ResponseInstruction;
    includeUserTurn?: boolean;
  },
): Promise<void> {
  if (signal.aborted) throw new DOMException("The request was aborted", "AbortError");
  const url = "/experience/stream";
  const init: RequestInit = {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      user_id: userId(), message, project_id: projectId, runtime_id: runtimeId,
      conversation_id: conversationId,
      attachments: options?.attachments ?? [],
      response_instruction: options?.responseInstruction,
      include_user_turn: options?.includeUserTurn ?? true,
    }),
    signal,
  };
  const bridge = window.omnisDesktop;
  if (bridge?.stream) {
    const requestId = crypto.randomUUID();
    const cancelRequest = () => bridge.cancel?.(requestId);
    signal.addEventListener("abort", cancelRequest, { once: true });
    const bridgeInit = { ...init };
    delete bridgeInit.signal;
    try {
      await bridge.stream(url, bridgeInit, requestId, onEvent);
    } finally {
      signal.removeEventListener("abort", cancelRequest);
    }
    return;
  }
  try {
    const response = await fetch(`${apiBaseUrl}${url}`, init);
    await consumeNdjson(response, onEvent);
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(`OMNIS backend is unavailable at ${apiBaseUrl}`);
    }
    throw error;
  }
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const bridge = window.omnisDesktop;
  if (bridge) {
    const requestId = init?.signal ? crypto.randomUUID() : undefined;
    if (init?.signal?.aborted) throw new DOMException("The request was aborted", "AbortError");
    const bridgeInit = init ? { ...init } : undefined;
    if (bridgeInit) delete bridgeInit.signal;
    const cancelRequest = () => {
      if (requestId) bridge.cancel?.(requestId);
    };
    init?.signal?.addEventListener("abort", cancelRequest, { once: true });
    try {
      const response = requestId
        ? await bridge.request(url, bridgeInit, requestId)
        : await bridge.request(url, bridgeInit);
      return response as T;
    } finally {
      init?.signal?.removeEventListener("abort", cancelRequest);
    }
  }
  try {
    const response = await fetch(`${apiBaseUrl}${url}`, init);
    const text = await response.text();
    const body = text ? JSON.parse(text) : null;
    if (!response.ok) throw new Error(body?.detail ?? `OMNIS API returned ${response.status}`);
    return body as T;
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(`OMNIS backend is unavailable at ${apiBaseUrl}`);
    }
    throw error;
  }
}

const get = <T>(url: string, signal?: AbortSignal) =>
  request<T>(url, signal ? { signal } : undefined);
const post = <T>(url: string, body: Json) =>
  request<T>(url, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

async function streamNdjsonPost(
  url: string,
  body: Json,
  onEvent: (event: Json) => void,
  signal?: AbortSignal,
): Promise<void> {
  if (signal?.aborted) throw new DOMException("The request was aborted", "AbortError");
  const init: RequestInit = {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
    signal,
  };
  const bridge = window.omnisDesktop;
  if (bridge?.stream) {
    const requestId = crypto.randomUUID();
    const cancelRequest = () => bridge.cancel?.(requestId);
    signal?.addEventListener("abort", cancelRequest, { once: true });
    const bridgeInit = { ...init };
    delete bridgeInit.signal;
    try {
      await bridge.stream(url, bridgeInit, requestId, (ev) => onEvent(ev as unknown as Json));
    } finally {
      signal?.removeEventListener("abort", cancelRequest);
    }
    return;
  }
  const response = await fetch(`${apiBaseUrl}${url}`, init);
  if (!response.ok) {
    const text = await response.text();
    let detail = `OMNIS API returned ${response.status}`;
    try {
      const parsed = JSON.parse(text);
      if (parsed && typeof parsed.detail === "string") detail = parsed.detail;
    } catch {
      // keep fallback detail
    }
    throw new Error(detail);
  }
  if (!response.body) throw new Error("OMNIS response did not support streaming");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let pending = "";
  while (true) {
    const { done, value } = await reader.read();
    pending += decoder.decode(value, { stream: !done });
    const lines = pending.split(/\r?\n/);
    pending = lines.pop() ?? "";
    for (const line of lines) {
      if (!line.trim()) continue;
      onEvent(JSON.parse(line) as Json);
    }
    if (done) break;
  }
  if (pending.trim()) onEvent(JSON.parse(pending) as Json);
}

export const api: ApiClient = {
  experience: (message, projectId, runtimeId) =>
    post<AgentResponse>("/experience/requests", {
      user_id: userId(), message, project_id: projectId, runtime_id: runtimeId,
    }),
  streamExperience,
  listConversations: (query = "", archived) =>
    get<ConversationSummary[]>(
      `/conversations?user_id=${encodeURIComponent(userId())}`
      + `&query=${encodeURIComponent(query)}`
      + (archived === undefined ? "" : `&archived=${archived}`),
    ),
  createConversation: (title = "New chat") =>
    post<ConversationSummary>("/conversations", { user_id: userId(), title }),
  conversationMessages: (id) =>
    get<ConversationMessage[]>(
      `/conversations/${encodeURIComponent(id)}/messages?user_id=${encodeURIComponent(userId())}`,
    ),
  appendConversationMessage: (id, role, content) =>
    post<void>(`/conversations/${encodeURIComponent(id)}/messages`, {
      user_id: userId(), role, content,
    }),
  updateConversation: (id, changes) =>
    request<ConversationSummary>(`/conversations/${encodeURIComponent(id)}`, {
      method: "PATCH",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ user_id: userId(), ...changes }),
    }),
  forkConversation: (id) =>
    post<ConversationSummary>(`/conversations/${encodeURIComponent(id)}/fork`, {
      user_id: userId(),
    }),
  editConversationMessage: (id, messageId, content) =>
    request<ConversationMessage[]>(
      `/conversations/${encodeURIComponent(id)}/messages/${encodeURIComponent(messageId)}`,
      {
        method: "PUT",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ user_id: userId(), content }),
      },
    ),
  deleteConversation: (id) =>
    request<void>(
      `/conversations/${encodeURIComponent(id)}?user_id=${encodeURIComponent(userId())}`,
      { method: "DELETE" },
    ),
  projects: () => get<Project[]>(`/projects?user_id=${encodeURIComponent(userId())}`),
  action: (action, payload, projectId) => post<Json>("/actions", {
    user_id: userId(), action, payload, project_id: projectId,
  }),
  createProject: (name, path) =>
    post<Project>("/projects", path ? { user_id: userId(), name, path } : { user_id: userId(), name }),
  setActiveProject: (id) =>
    post<Project>(`/projects/${id}/active?user_id=${encodeURIComponent(userId())}`, {}),
  deleteProject: (id) => request<void>(`/projects/${id}?user_id=${encodeURIComponent(userId())}`, { method: "DELETE" }),
  analyzeProject: (id) =>
    post<Json>(`/projects/${id}/analyze?user_id=${encodeURIComponent(userId())}`, {}),
  projectSummary: (id) => get<Json>(`/projects/${id}/summary?user_id=${encodeURIComponent(userId())}`),
  projectArchitecture: (id) => get<Json>(`/projects/${id}/architecture?user_id=${encodeURIComponent(userId())}`),
  projectGraph: (id, view = "architecture", query = "") =>
    get<Json>(`/projects/${id}/graph?user_id=${encodeURIComponent(userId())}&view=${encodeURIComponent(view)}&query=${encodeURIComponent(query)}`),
  projectSymbols: (id) => get<Json[]>(`/projects/${id}/symbols?user_id=${encodeURIComponent(userId())}`),
  memories: (query) => get<Memory[]>(`/memories/search?user_id=${encodeURIComponent(userId())}&query=${encodeURIComponent(query)}&limit=50`),
  allMemories: () => get<Memory[]>(`/memory?user_id=${encodeURIComponent(userId())}`),
  memorySuggestions: () =>
    get<MemorySuggestion[]>(`/memory/suggestions?user_id=${encodeURIComponent(userId())}`),
  reviewMemorySuggestion: (id, accept) =>
    post<Json>(`/memory/suggestions/${encodeURIComponent(id)}/review`, {
      user_id: userId(), accept,
    }),
  listTasks: () => get<Json[]>(`/tasks?user_id=${encodeURIComponent(userId())}`),
  plans: (projectId, signal) =>
    get<Json[]>(`/plans?project_id=${encodeURIComponent(projectId)}&user_id=${encodeURIComponent(userId())}`, signal),
  plan: (id) => get<Json>(`/plans/${id}?user_id=${encodeURIComponent(userId())}`),
  submitPlan: (id) => post<Json>(`/plans/${id}/submit`, { user_id: userId() }),
  runtimes: (id) => get<Json>(`/runtime/${id}?user_id=${encodeURIComponent(userId())}`),
  runtimeHistory: () => get<Json[]>(`/runtimes?user_id=${encodeURIComponent(userId())}`),
  executeRuntime: (id) => post<Json>(`/runtime/${id}/execute`, { user_id: userId() }),
  runtimeEvents: (id) => get<Json[]>(`/runtime/${id}/events?user_id=${encodeURIComponent(userId())}`),
  codingActions: (sessionId) =>
    get<Json[]>(`/coding/sessions/${sessionId}/actions?user_id=${encodeURIComponent(userId())}`),
  executions: () => get<Json[]>(`/executions?user_id=${encodeURIComponent(userId())}`),
  approvals: () => get<Json[]>(`/approvals?user_id=${encodeURIComponent(userId())}`),
  events: (sinceId = 0) => get<Json[]>(`/events?since_id=${sinceId}`),
  terminalHistory: (projectId) => get<Json[]>(`/terminal/history?project_id=${encodeURIComponent(projectId)}&user_id=${encodeURIComponent(userId())}`),
  executeTerminal: (id) => post<Json>(`/terminal/${id}/execute`, { user_id: userId() }),
  tools: () => get<ToolMetadata[]>("/tools"),
  tasks: (id) => get<Json>(`/tasks/${id}?user_id=${encodeURIComponent(userId())}`),
  updateTask: (id, status) => request<Json>(`/tasks/${id}`, {
    method: "PATCH", headers: { "content-type": "application/json" },
    body: JSON.stringify({ user_id: userId(), status }),
  }),
  createMemory: (content, projectId) => post<Json>("/memory", {
    user_id: userId(), content, type: "long_term", source: "desktop",
    confidence: 1, importance: 0.7, scope: projectId ? "project" : "user",
    provenance: { source: "desktop" }, project_id: projectId,
  }),
  updateMemory: (id, changes) => request<Json>(
    `/memories/${encodeURIComponent(id)}?user_id=${encodeURIComponent(userId())}`,
    {
      method: "PUT",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(changes),
    },
  ),
  deleteMemory: (id) => request<void>(`/memories/${id}?user_id=${encodeURIComponent(userId())}`, { method: "DELETE" }),
  approveRuntime: (id) => post<Json>(`/experience/runtime/${id}/approve`, { user_id: userId() }),
  approveCodingAction: (id) => post<Json>(`/experience/coding-actions/${id}/approve`, { user_id: userId() }),
  rejectCodingAction: (id) => post<Json>(`/experience/coding-actions/${id}/reject`, { user_id: userId() }),
  approvePlan: (id) => post<Json>(`/approvals/${id}/approve`, { user_id: userId() }),
  rejectApproval: (id) => post<Json>(`/approvals/${id}/reject`, { user_id: userId() }),
  approveTerminal: (id) => post<Json>(`/approvals/${id}/approve`, { user_id: userId() }),
  approveChangeSet: (id) => post<Json>(`/approvals/${id}/approve`, { user_id: userId() }),
  changeSet: (id) => get<Json>(`/mutations/${id}?user_id=${encodeURIComponent(userId())}`),
  terminalExecution: (id) => get<Json>(`/terminal/${id}?user_id=${encodeURIComponent(userId())}`),
  codingQualityGates: (id) => post<Json>(`/coding/sessions/${id}/quality-gates`, { user_id: userId() }),
  verifiedCodingExecute: (id) => post<Json>(`/coding/sessions/${id}/verified-execute`, { user_id: userId() }),
  missions: () => get<Mission[]>(`/missions?user_id=${encodeURIComponent(userId())}`),
  mission: (id) => get<MissionSnapshot>(`/missions/${id}?user_id=${encodeURIComponent(userId())}`),
  createMission: (title, purpose) => post<Mission>("/missions", {
    user_id: userId(), title, purpose,
  }),
  createGoal: (missionId, title, description = "") =>
    post<Json>(`/missions/${missionId}/goals`, { user_id: userId(), title, description }),
  createMilestone: (missionId, goalId, title) =>
    post<Json>(`/missions/${missionId}/goals/${goalId}/milestones`, {
      user_id: userId(), title,
    }),
  updateMilestone: (missionId, milestoneId, status) =>
    request<Json>(`/missions/${missionId}/milestones/${milestoneId}`, {
      method: "PATCH", headers: { "content-type": "application/json" },
      body: JSON.stringify({ user_id: userId(), status }),
    }),
  repairHistory: (projectId) =>
    get<RepairHistory>(`/projects/${projectId}/repairs?user_id=${encodeURIComponent(userId())}`),
  consciousnessSummary: () => get<Json>(`/consciousness/summary?user_id=${encodeURIComponent(userId())}`),
  consciousnessInsights: () => get<Json[]>(`/consciousness/insights?user_id=${encodeURIComponent(userId())}`),
  consciousnessPatterns: () => get<Json[]>(`/consciousness/patterns?user_id=${encodeURIComponent(userId())}`),
  consciousnessLearnings: () => get<Json[]>(`/consciousness/learnings?user_id=${encodeURIComponent(userId())}`),
  consciousnessReasoning: () => get<Json[]>(`/consciousness/reasoning?user_id=${encodeURIComponent(userId())}`),
  consciousnessAwareness: () => get<Json>(`/consciousness/awareness?user_id=${encodeURIComponent(userId())}`),
  createDecision: (decision, rationale, missionId) => post<Json>("/consciousness/decisions", {
    user_id: userId(), decision, rationale, mission_id: missionId,
  }),
  intelligenceMetrics: () => get<Json>(`/intelligence/metrics?user_id=${encodeURIComponent(userId())}`),
  intelligenceEvidence: () => get<Json>(`/intelligence/evidence?user_id=${encodeURIComponent(userId())}`),
  intelligenceReflection: () => get<Json>(`/intelligence/reflection?user_id=${encodeURIComponent(userId())}`),
  intelligenceModels: () => get<Json>(`/intelligence/models?user_id=${encodeURIComponent(userId())}`),
  intelligenceVerification: () => get<Json>(`/intelligence/verification?user_id=${encodeURIComponent(userId())}`),
  systemProfile: () => get<Json>("/system/profile"),
  onboardingStatus: () =>
    get<OnboardingStatusResponse>(`/system/onboarding/status?user_id=${encodeURIComponent(userId())}`),
  saveOnboardingOwner: (payload) =>
    request<Json>("/system/onboarding/owner", {
      method: "PUT",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ user_id: userId(), ...payload }),
    }),
  streamOnboardingScan: (onEvent, signal) =>
    streamNdjsonPost("/system/onboarding/scan", { user_id: userId() }, onEvent, signal),
  streamOnboardingOllamaInstall: (onEvent, signal) =>
    streamNdjsonPost("/system/onboarding/ollama/install", { user_id: userId() }, onEvent, signal),
  streamOnboardingModelInstall: (tier, customModels, onEvent, signal) =>
    streamNdjsonPost(
      "/system/onboarding/models/install",
      { user_id: userId(), tier, custom_models: customModels },
      onEvent,
      signal,
    ),
  cancelOnboardingModelInstall: (modelName) =>
    post<Json>("/system/onboarding/models/cancel", {
      user_id: userId(),
      ...(modelName ? { model_name: modelName } : {}),
    }),
  streamOnboardingModelRetry: (modelName, onEvent, signal) =>
    streamNdjsonPost(
      "/system/onboarding/models/retry",
      { user_id: userId(), ...(modelName ? { model_name: modelName } : {}) },
      onEvent,
      signal,
    ),
  initializeOnboarding: (selectedTier, customModels) =>
    post<OnboardingInitializeResponse>("/system/onboarding/initialize", {
      user_id: userId(),
      ...(selectedTier ? { selected_tier: selectedTier } : {}),
      ...(customModels ? { custom_models: customModels } : {}),
    }),
  skipOnboarding: () => post<Json>("/system/onboarding/skip", { user_id: userId() }),
  mcpServers: () => get<Json[]>("/system/mcp/servers"),
  registerMcpServer: (payload) => post<Json>("/system/mcp/servers", payload),
  toggleMcpServer: (serverId, enabled) => post<Json>(`/system/mcp/servers/${encodeURIComponent(serverId)}/toggle`, { enabled }),
  callMcpTool: (serverId, toolName, args, approvedProposalId) => post<Json>("/system/mcp/call", {
    server_id: serverId, tool_name: toolName, arguments: args, approved_proposal_id: approvedProposalId,
  }),
  approveMcpProposal: (proposalId) => post<Json>(`/system/mcp/proposals/${encodeURIComponent(proposalId)}/approve`, {}),
  personalProfile: (category) => get<Json[]>(`/system/profile/personal?user_id=${encodeURIComponent(userId())}${category ? `&category=${encodeURIComponent(category)}` : ""}`),
  upsertPersonalProfile: (key, value, why = "Explicit user preference", category) => request<Json>("/system/profile/personal", {
    method: "PUT", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_id: userId(), key, value, why, category }),
  }),
  forgetPersonalProfile: (id) => request<Json>(`/system/profile/personal/${encodeURIComponent(id)}?user_id=${encodeURIComponent(userId())}`, {
    method: "DELETE",
  }),
  liveContext: (projectId, conversationId) => {
    const params = new URLSearchParams({ user_id: userId() });
    if (projectId) params.set("project_id", projectId);
    if (conversationId) params.set("conversation_id", conversationId);
    return get<Json>(`/system/context?${params.toString()}`);
  },
  orchestrateWorkspace: (message, projectId) => post<Json>("/system/orchestrate", {
    user_id: userId(), message, project_id: projectId,
  }),
  approveAndExecuteWorkflow: (planId, missionId) => post<Json>("/system/orchestrate/approve-execute", {
    user_id: userId(), plan_id: planId, mission_id: missionId,
  }),
  watcherStatus: () => get<Json>(`/system/watcher?user_id=${encodeURIComponent(userId())}`),
  watcherScan: (projectId) => post<Json>("/system/watcher/scan", {
    user_id: userId(), project_id: projectId,
  }),
  nudges: () => get<Json[]>(`/system/nudges?user_id=${encodeURIComponent(userId())}`),
  dismissNudge: (id, options) => post<Json>(`/system/nudges/${encodeURIComponent(id)}/dismiss`, {
    user_id: userId(),
    mode: options?.mode ?? "dismiss_until_change",
    snooze_days: options?.snoozeDays ?? 3,
    state_fingerprint: options?.stateFingerprint,
  }),
  wakeupSchedule: () => get<Json>(`/system/wakeup-schedule?user_id=${encodeURIComponent(userId())}`),
  configureWakeupSchedule: (payload) => request<Json>("/system/wakeup-schedule", {
    method: "PUT", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_id: userId(), ...payload }),
  }),
  checkWakeupSchedule: (payload) => post<Json>("/system/wakeup-schedule/check", {
    user_id: userId(), ...(payload ?? {}),
  }),
  googleDashboard: () => get<Json>(`/system/google?user_id=${encodeURIComponent(userId())}`),
  configureGoogleSuite: (payload) => request<Json>("/system/google/config", {
    method: "PUT", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_id: userId(), ...payload }),
  }),
  startGoogleOAuth: (options) => post<Json>("/system/google/oauth/start", { user_id: userId(), ...(options ?? {}) }),
  logoutGoogleSuite: (options) => post<Json>("/system/google/logout", { user_id: userId(), ...(options ?? {}) }),
  syncGoogleSuite: () => post<Json>("/system/google/sync", { user_id: userId() }),
  createGmailDraft: (payload) => post<Json>("/system/google/gmail/drafts", { user_id: userId(), ...payload }),
  googleMeetingBrief: (eventId) => get<Json>(`/system/google/calendar/events/${encodeURIComponent(eventId)}/brief?user_id=${encodeURIComponent(userId())}`),
  attachGoogleItem: (payload) => post<Json>("/system/google/attach", { user_id: userId(), ...payload }),
  googleMorningBriefing: () => get<Json>(`/system/google/morning-briefing?user_id=${encodeURIComponent(userId())}`),
  brainPartitions: () => get<Json>(`/system/brain/partitions?user_id=${encodeURIComponent(userId())}`),
  switchGoogleAccount: (accountEmail) => post<Json>("/system/google/accounts/switch", { user_id: userId(), account_email: accountEmail }),
  purgeGoogleCache: () => post<Json>("/system/google/cache/purge", { user_id: userId() }),
  googleSecuritySummary: () => get<Json>(`/system/google/security?user_id=${encodeURIComponent(userId())}`),
  googleGmailMessage: (messageId) => get<Json>(`/system/google/gmail/messages/${encodeURIComponent(messageId)}?user_id=${encodeURIComponent(userId())}`),
  googleSmartReply: (payload) => post<Json>("/system/google/gmail/smart-reply", { user_id: userId(), ...payload }),
  approveGoogleMemoryCandidate: (payload) => post<Json>("/system/google/memory-candidates/approve", { user_id: userId(), ...payload }),
  dismissGoogleMemoryCandidate: (candidateId) => post<Json>("/system/google/memory-candidates/dismiss", { user_id: userId(), candidate_id: candidateId }),
  proposeGoogleAction: (payload) => post<Json>("/system/google/actions/propose", { user_id: userId(), ...payload }),
  runGoogleCommand: (message) => post<Json>("/system/google/command", { user_id: userId(), message }),
  createGoogleCalendarEvent: (payload) => post<Json>("/system/google/calendar/events", { user_id: userId(), ...payload }),
  updateGoogleCalendarEvent: (eventId, payload) => request<Json>(`/system/google/calendar/events/${encodeURIComponent(eventId)}`, {
    method: "PATCH", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_id: userId(), ...payload }),
  }),
  deleteGoogleCalendarEvent: (eventId) => request<Json>(
    `/system/google/calendar/events/${encodeURIComponent(eventId)}?user_id=${encodeURIComponent(userId())}`,
    { method: "DELETE" },
  ),
  computeGoogleRoute: (payload) => post<Json>("/system/google/maps/route", { user_id: userId(), ...payload }),
  searchGooglePlaces: (query, near) => get<Json>(
    `/system/google/maps/places?user_id=${encodeURIComponent(userId())}&query=${encodeURIComponent(query)}${near ? `&near=${encodeURIComponent(near)}` : ""}`,
  ),
  sendGoogleEmail: (payload) => post<Json>("/system/google/gmail/send", { user_id: userId(), ...payload }),
  modifyGoogleEmail: (messageId, payload) => post<Json>(
    `/system/google/gmail/messages/${encodeURIComponent(messageId)}/modify`,
    { user_id: userId(), ...payload },
  ),
  extractGmailTasks: () => post<Json>("/system/google/gmail/extract-tasks", { user_id: userId() }),
  createGoogleDoc: (payload) => post<Json>("/system/google/drive/docs", { user_id: userId(), ...payload }),
  appendGoogleDoc: (docId, text) => post<Json>(`/system/google/drive/docs/${encodeURIComponent(docId)}/append`, {
    user_id: userId(), text,
  }),
  renameGoogleDriveFile: (fileId, title) => request<Json>(`/system/google/drive/files/${encodeURIComponent(fileId)}`, {
    method: "PATCH", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_id: userId(), title }),
  }),
  indexDriveMemory: () => post<Json>("/system/google/drive/index-memory", { user_id: userId() }),
  createGoogleTask: (payload) => post<Json>("/system/google/tasks", { user_id: userId(), ...payload }),
  updateGoogleTask: (taskId, payload) => request<Json>(`/system/google/tasks/${encodeURIComponent(taskId)}`, {
    method: "PATCH", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_id: userId(), ...payload }),
  }),
  deleteGoogleTask: (taskId) => request<Json>(
    `/system/google/tasks/${encodeURIComponent(taskId)}?user_id=${encodeURIComponent(userId())}`,
    { method: "DELETE" },
  ),
  approveMailTodoProposal: (payload) => post<Json>("/system/google/todo/approve-proposal", { user_id: userId(), ...payload }),
  dismissMailTodoProposal: (emailId) => post<Json>("/system/google/todo/dismiss-proposal", { user_id: userId(), email_id: emailId }),
  deleteGoogleTodoTask: (taskId, source = "google_tasks") => request<Json>(
    `/system/google/todo/${encodeURIComponent(taskId)}?user_id=${encodeURIComponent(userId())}&source=${encodeURIComponent(source)}`,
    { method: "DELETE" },
  ),
  suggestTodoCompletion: (payload) => post<Json>("/system/google/todo/suggest", { user_id: userId(), ...payload }),
  approveGoogleAction: (actionId) => post<Json>(`/system/google/actions/${encodeURIComponent(actionId)}/approve`, { user_id: userId() }),
  rejectGoogleAction: (actionId) => post<Json>(`/system/google/actions/${encodeURIComponent(actionId)}/reject`, { user_id: userId() }),
  upsertGoogleAutomation: (payload) => post<Json>("/system/google/automations", { user_id: userId(), ...payload }),
  runGoogleAutomation: (ruleId) => post<Json>(`/system/google/automations/${encodeURIComponent(ruleId)}/run`, { user_id: userId() }),
  dailyBriefing: () => get<Json>(`/system/briefing?user_id=${encodeURIComponent(userId())}`),
  sessionContinuity: () => get<Json>(`/system/continuity?user_id=${encodeURIComponent(userId())}`),
  attentionSignals: () => get<Json>(`/system/attention?user_id=${encodeURIComponent(userId())}`),
  simulateProactiveActivity: (payload) => post<Json>("/system/proactive/simulate-activity", {
    user_id: userId(), ...payload,
  }),
  omnisStateModel: (projectId, conversationId) => {
    const qs = new URLSearchParams({ user_id: userId() });
    if (projectId) qs.set("project_id", projectId);
    if (conversationId) qs.set("conversation_id", conversationId);
    return get<Json>(`/system/conversation/state?${qs.toString()}`);
  },
  conversationRoutingLogs: (limit = 20) =>
    get<Json[]>(`/system/conversation/routing?user_id=${encodeURIComponent(userId())}&limit=${limit}`),
  classifyConversationPrompt: (message, projectId) => post<Json>("/system/conversation/classify", {
    user_id: userId(), message, project_id: projectId,
  }),
  chatObservations: () => get<Json[]>(`/system/conversation/observations?user_id=${encodeURIComponent(userId())}`),
  dismissChatObservation: (obsId, stateFingerprint = "") => post<Json>(
    `/system/conversation/observations/${encodeURIComponent(obsId)}/dismiss`,
    { user_id: userId(), state_fingerprint: stateFingerprint },
  ),
  proposeGmailReply: (payload) => post<Json>("/system/google/gmail/reply-proposal", {
    user_id: userId(), ...payload,
  }),
  conversationEntities: () => get<Json>(`/system/conversation/entities?user_id=${encodeURIComponent(userId())}`),
  conversationEntityDossier: (query) => get<Json>(
    `/system/conversation/entities/dossier?user_id=${encodeURIComponent(userId())}&query=${encodeURIComponent(query)}`,
  ),
  autonomousWorkflows: (limit = 20) => get<Json[]>(
    `/system/workflows?user_id=${encodeURIComponent(userId())}&limit=${limit}`,
  ),
  workflowCapabilities: () => get<WorkflowCapabilitiesResponse>("/system/workflows/capabilities"),
  startLiveApp: (projectId, restart = false) => post<Json>(
    `/system/projects/${encodeURIComponent(projectId)}/run`,
    { user_id: userId(), restart },
  ),
  stopLiveApp: (projectId) => post<Json>(
    `/system/projects/${encodeURIComponent(projectId)}/stop`,
    {},
  ),
  liveAppStatus: (projectId) => get<Json>(
    `/system/projects/${encodeURIComponent(projectId)}/runner-status`,
  ),
  deepRepoIntelligence: (projectId) => get<Json>(
    `/system/projects/${encodeURIComponent(projectId)}/deep-intelligence?user_id=${encodeURIComponent(userId())}`,
  ),
  readRepoFile: (projectId, relPath) => get<Json>(
    `/system/projects/${encodeURIComponent(projectId)}/file-content?path=${encodeURIComponent(relPath)}&user_id=${encodeURIComponent(userId())}`,
  ),
  proposeSurgicalEdit: (projectId, payload) => post<Json>(
    `/system/projects/${encodeURIComponent(projectId)}/surgical-edit/propose`,
    { user_id: userId(), ...payload },
  ),
  approveSurgicalEdit: (projectId, proposalId) => post<Json>(
    `/system/projects/${encodeURIComponent(projectId)}/surgical-edit/${encodeURIComponent(proposalId)}/approve`,
    {},
  ),
  rollbackSurgicalEdit: (projectId, proposalId) => post<Json>(
    `/system/projects/${encodeURIComponent(projectId)}/surgical-edit/${encodeURIComponent(proposalId)}/rollback`,
    {},
  ),
  projectDecisions: (projectId) => get<Json[]>(
    `/system/projects/${encodeURIComponent(projectId)}/decisions`,
  ),
  addProjectDecision: (projectId, payload) => post<Json>(
    `/system/projects/${encodeURIComponent(projectId)}/decisions`,
    payload,
  ),
  userIntelligence: () => get<Json>(
    `/system/user-intelligence?user_id=${encodeURIComponent(userId())}`,
  ),
  refreshUserIntelligence: () => post<Json>(
    "/system/user-intelligence/refresh",
    { user_id: userId() },
  ),
  toggleUserIntelligence: (learningEnabled) => post<Json>(
    "/system/user-intelligence/toggle",
    { user_id: userId(), learning_enabled: learningEnabled },
  ),
  upsertUserTrait: (payload) => post<Json>(
    "/system/user-intelligence/trait",
    { user_id: userId(), ...payload },
  ),
  deleteUserTrait: (traitId) => request<Json>(
    `/system/user-intelligence/trait/${encodeURIComponent(traitId)}?user_id=${encodeURIComponent(userId())}`,
    { method: "DELETE" },
  ),
  stabilizePanic: (payload = {}) => post<Json>("/system/stabilize/panic", {
    user_id: userId(),
    ...payload,
  }),
  stabilizeRecover: (action, snapshotId) => post<Json>("/system/stabilize/recover", {
    user_id: userId(),
    action,
    ...(snapshotId ? { snapshot_id: snapshotId } : {}),
  }),
  stabilizeStatus: () => get<Json>("/system/stabilize/status"),
  startAutonomousWorkflow: (objective, options = {}) => post<Json>("/system/workflows/start", {
    user_id: userId(), objective, ...options,
  }),
  getAutonomousWorkflow: (workflowId) => get<Json>(
    `/system/workflows/${encodeURIComponent(workflowId)}?user_id=${encodeURIComponent(userId())}`,
  ),
  pauseAutonomousWorkflow: (workflowId) => post<Json>(
    `/system/workflows/${encodeURIComponent(workflowId)}/pause`,
    { user_id: userId() },
  ),
  resumeAutonomousWorkflow: (workflowId) => post<Json>(
    `/system/workflows/${encodeURIComponent(workflowId)}/resume`,
    { user_id: userId() },
  ),
  cancelAutonomousWorkflow: (workflowId) => post<Json>(
    `/system/workflows/${encodeURIComponent(workflowId)}/cancel`,
    { user_id: userId() },
  ),
  deleteAutonomousWorkflow: (workflowId) => request<Json>(
    `/system/workflows/${encodeURIComponent(workflowId)}?user_id=${encodeURIComponent(userId())}`,
    { method: "DELETE" },
  ),
  upgradeAutonomousWorkflow: (workflowId, instruction) => post<Json>(
    `/system/workflows/${encodeURIComponent(workflowId)}/upgrade`,
    { user_id: userId(), instruction },
  ),
  memoryHealth: () => get<Json>(`/system/memory/health?user_id=${encodeURIComponent(userId())}`),
  compactMemoryBank: () => post<Json>("/system/memory/compact", { user_id: userId() }),
  checkWorkflowDeadlineBreach: (workflowId, payload = {}) => post<Json>(
    `/system/workflows/${encodeURIComponent(workflowId)}/check-breach`,
    { user_id: userId(), ...payload },
  ),
  notificationHub: (category) => {
    const qs = new URLSearchParams({ user_id: userId() });
    if (category && category !== "all") qs.set("category", category);
    return get<Json>(`/system/notifications?${qs.toString()}`);
  },
  notificationPreferences: () => get<Json>(
    `/system/notifications/preferences?user_id=${encodeURIComponent(userId())}`,
  ),
  updateNotificationPreferences: (patch) => post<Json>(
    "/system/notifications/preferences",
    { user_id: userId(), ...patch },
  ),
  emitTestOsAlert: (payload = {}) => post<Json>(
    "/system/notifications/test-os-alert",
    { user_id: userId(), ...payload },
  ),
  markNotificationRead: (notifId) => post<Json>(
    `/system/notifications/${encodeURIComponent(notifId)}/read`,
    { user_id: userId() },
  ),
  markAllNotificationsRead: () => post<Json>("/system/notifications/read-all", { user_id: userId() }),
  dismissNotification: (notifId) => post<Json>(
    `/system/notifications/${encodeURIComponent(notifId)}/dismiss`,
    { user_id: userId() },
  ),
  snoozeNotification: (notifId, minutes = 60) => post<Json>(
    `/system/notifications/${encodeURIComponent(notifId)}/snooze`,
    { user_id: userId(), minutes },
  ),
  plugins: (includeHealth = true) => get<Json[]>(
    `/system/plugins?include_health=${includeHealth ? "true" : "false"}`,
  ),
  configurePlugin: (pluginId, payload) => request<Json>(
    `/system/plugins/${encodeURIComponent(pluginId)}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  ),
  invokePlugin: (pluginId, action, args = {}, approvedProposalId) => post<Json>(
    `/system/plugins/${encodeURIComponent(pluginId)}/invoke`,
    {
      user_id: userId(),
      action,
      arguments: args,
      approved_proposal_id: approvedProposalId,
    },
  ),
  pluginExecutions: (params = {}) => {
    const qs = new URLSearchParams({ user_id: userId(), limit: String(params.limit ?? 25) });
    if (params.workflowId) qs.set("workflow_id", params.workflowId);
    if (params.pluginId) qs.set("plugin_id", params.pluginId);
    return get<Json[]>(`/system/plugins/executions?${qs.toString()}`);
  },
  pluginApprovals: () => get<Json[]>(`/system/plugins/approvals?user_id=${encodeURIComponent(userId())}`),
  uiPackStatus: () => get<Json>("/system/ui-pack"),
  approvePluginProposal: (proposalId) => post<Json>(
    `/system/plugins/approvals/${encodeURIComponent(proposalId)}/approve`,
    { user_id: userId() },
  ),
  rejectPluginProposal: (proposalId) => post<Json>(
    `/system/plugins/approvals/${encodeURIComponent(proposalId)}/reject`,
    { user_id: userId() },
  ),
  hybridStatus: () => get<Json>("/system/hybrid"),
  configureHybrid: (payload) => request<Json>("/system/hybrid", {
    method: "PUT", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }),
  previewHybridRedaction: (prompt) => post<Json>("/system/hybrid/preview-redaction", { prompt }),
  omnirouteStatus: (force = false) => get<Json>(
    `/system/omniroute/status?user_id=${encodeURIComponent(userId())}${force ? "&force=true" : ""}`,
  ),
  setOmnirouteMode: (mode, omnirouteUrl) => post<Json>("/system/omniroute/mode", {
    user_id: userId(),
    mode,
    ...(omnirouteUrl ? { omniroute_url: omnirouteUrl } : {}),
  }),
  setupOmniroute: (allowInstall = true, asyncMode = false) => post<Json>("/system/omniroute/setup", {
    user_id: userId(),
    allow_install: allowInstall,
    async_mode: asyncMode,
  }),
  saveOmnirouteApiKey: (apiKey) => post<Json>("/system/omniroute/api-key", { api_key: apiKey }),
  launchOmnirouteOAuth: (providerId) => post<Json>(`/system/omniroute/oauth/${encodeURIComponent(providerId)}`, {}),
  quickConnectOmnirouteProvider: (providerId) => post<Json>(`/system/omniroute/quick-connect/${encodeURIComponent(providerId)}`, {}),
  syncOmnirouteContext: (payload = {}) => post<Json>("/system/omniroute/sync-context", {
    user_id: userId(),
    ...payload,
  }),
  stopOmniroute: () => post<Json>("/system/omniroute/stop", {}),
  ponytailPreview: (text, redactPii = true) => post<Json>("/system/omniroute/ponytail-preview", {
    text,
    redact_pii: redactPii,
  }),
  voiceStatus: () => get<Json>(`/system/voice/status?user_id=${encodeURIComponent(userId())}`),
  updateVoicePreferences: (patch) => post<Json>("/system/voice/preferences", { user_id: userId(), ...patch }),
  voiceListen: (timeoutSeconds = 8) => post<Json>("/system/voice/listen", { timeout_seconds: timeoutSeconds }),
  analyticOverview: (startDate, endDate) => {
    const qs = new URLSearchParams({ user_id: userId() });
    if (startDate) qs.set("start_date", startDate);
    if (endDate) qs.set("end_date", endDate);
    return get<Json>(`/system/analytics/overview?${qs.toString()}`);
  },
  analyzeDataset: (payload) => post<Json>("/system/analytics/data-analyze", payload),
  exportAnalyticsPdf: (payload) =>
    post<Json>("/system/analytics/export-pdf", {
      user_id: userId(),
      ...payload,
      encoding: "base64",
    }),
  exportDataAnalysisPdf: (payload) => post<Json>("/system/analytics/data-export-pdf", { ...payload, encoding: "base64" }),
  firewallStatus: () => get<Json>("/system/security/firewall-status"),
  firewallScan: (payload) => post<Json>("/system/security/firewall-scan", payload),
  webAccessStatus: () => get<Json>("/system/web-access"),
  setWebAccess: (enabled) => post<Json>("/system/web-access", { enabled }),
  profileOverview: () => get<Json>(`/system/profile/overview?user_id=${encodeURIComponent(userId())}`),
  factoryResetOmnisData: (confirmPhrase) => post<Json>("/system/profile/factory-reset", {
    user_id: userId(),
    confirm_phrase: confirmPhrase,
  }),
  growth: () => get<GrowthReport>(`/growth?user_id=${encodeURIComponent(userId())}`),
  explainability: (requestId) => get<Json>(`/agent/requests/${requestId}/explainability?user_id=${encodeURIComponent(userId())}`),
  worldAwareness: () => get<Json>(`/world-awareness?user_id=${encodeURIComponent(userId())}`),
  syncWorldAwareness: () => post<Json>("/world-awareness/sync", { user_id: userId() }),
  queryWorldAwareness: (question) => get<Json>(`/world-awareness/query?user_id=${encodeURIComponent(userId())}&question=${encodeURIComponent(question)}`),
};

export async function health(): Promise<boolean> {
  try { return (await get<{ status: string }>("/health")).status === "ok"; }
  catch { return false; }
}
