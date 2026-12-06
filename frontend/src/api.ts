// Thin client for the Helpdesk API. Every call sends the session cookie.

export type TicketStatus = "open" | "in_progress" | "closed";
export type TicketPriority = "low" | "medium" | "high";

export interface User {
  id: number;
  tenant_id: number;
  email: string;
  display_name: string;
  role: "user" | "admin";
  tenant_role: "admin" | "agent";
  is_active: boolean;
  create_time: string;
}

export interface Tenant {
  id: number;
  name: string;
  create_time: string;
}

export interface Ticket {
  id: number;
  tenant_id: number;
  subject: string;
  description: string;
  status: TicketStatus;
  priority: TicketPriority;
  created_by_id: number | null;
  assignee_id: number | null;
  create_time: string;
  update_time: string;
}

export interface Notification {
  id: number;
  ticket_id: number | null;
  message: string;
  read_at: string | null;
  create_time: string;
}

export interface Usage {
  tenant_id: number;
  tenant_name: string;
  agents: number;
  tickets_total: number;
  tickets_open: number;
  tickets_in_progress: number;
  tickets_closed: number;
  tickets_last_30_days: number;
}

export interface Page<T> {
  data: T[];
  total: number;
  page: number;
  per_page: number;
  total_pages: number;
}

export const STATUS_LABEL: Record<TicketStatus, string> = { open: "Open", in_progress: "In progress", closed: "Closed" };
export const PRIORITY_LABEL: Record<TicketPriority, string> = { low: "Low", medium: "Medium", high: "High" };

export class ApiError extends Error {
  status: number;
  code: string;
  /** Validation messages keyed by field name. */
  fields: Record<string, string>;

  constructor(status: number, code: string, message: string, fields: Record<string, string> = {}) {
    super(message);
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}

type Detail = { code: string; message: string } | { loc: (string | number)[]; msg: string }[] | string | undefined;

function toError(status: number, detail: Detail): ApiError {
  if (Array.isArray(detail)) {
    const fields: Record<string, string> = {};
    for (const e of detail) fields[String(e.loc[e.loc.length - 1])] = e.msg.replace(/^Value error, /, "");
    return new ApiError(status, "validation_error", "Check the highlighted fields.", fields);
  }
  if (detail && typeof detail === "object") return new ApiError(status, detail.code, detail.message);
  return new ApiError(status, "http_error", typeof detail === "string" ? detail : "The server did not respond. Try again in a moment.");
}

export async function api<T>(path: string, options: { method?: string; body?: unknown } = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method: options.method ?? "GET",
      credentials: "same-origin",
      headers: options.body === undefined ? undefined : { "Content-Type": "application/json" },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });
  } catch {
    throw new ApiError(0, "network_error", "Could not reach the server. Check your connection and try again.");
  }
  if (response.status === 204) return undefined as T;
  const json = await response.json().catch(() => undefined);
  if (!response.ok) throw toError(response.status, json?.detail);
  return json as T;
}

export function query(params: Record<string, string | number | boolean | null | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  const text = search.toString();
  return text ? `?${text}` : "";
}
