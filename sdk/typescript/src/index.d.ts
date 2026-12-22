export type JsonObject = Record<string, unknown>;
export type ClientOptions = {
  baseUrl: string;
  accessToken: string;
  workspaceId: string;
  /** Request-total timeout in milliseconds for Node fetch, including SSE. Default 60000. */
  timeoutMs?: number;
};
export type ChatOptions = { conversationId?: string; maxSteps?: number };
export type RegistryOptions = { conversationId?: string };
interface BaseResult extends JsonObject {
  conversationId: string;
  status: string;
  content: string;
  toolCalls: JsonObject[];
  approvalRequests: JsonObject[];
  errors: string[];
}
export interface ChatResult extends BaseResult {
  surface: string;
  citations: JsonObject[];
}
export interface RegistryResult extends BaseResult {
  agentId: string;
  revision: number;
  resumeSnapshot: JsonObject | null;
}
export interface EventPage extends JsonObject {
  events: (JsonObject & { id: number })[];
  nextCursor: number | null;
  hasMore: boolean;
}
export interface StreamEvent {
  type: "route:decided" | "route:escalated" | "heartbeat" | "step:started" | "step:updated" |
    "step:completed" | "tool:started" | "tool:completed" | "approval:required" | "approval:rejected" |
    "subagent:started" | "subagent:completed" | "chunk" | "chunk:demote" | "done" | "error" | "aborted";
  data: JsonObject;
}
export class QianzhiError extends Error {}
export class HttpError extends QianzhiError { constructor(status: number); readonly status: number; }
export class ProtocolError extends QianzhiError {}
export class TransportError extends QianzhiError {}
export class QianzhiClient {
  constructor(options: ClientOptions);
  readonly apiVersion: "v1";
  chat(prompt: string, options?: ChatOptions): Promise<ChatResult>;
  streamChat(prompt: string, options?: ChatOptions): AsyncGenerator<StreamEvent>;
  listEvents(conversationId: string, options?: { after?: number; limit?: number }): Promise<EventPage>;
  runAgent(agentId: string, prompt: string, options?: RegistryOptions): Promise<RegistryResult>;
}
