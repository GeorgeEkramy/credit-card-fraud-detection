/**
 * API client. The access token lives in memory only, so injected scripts cannot
 * read it from storage; the refresh token is an HttpOnly cookie.
 */
import type { Session } from "./types";
import { msg, t } from "../i18n";

const BASE = "/api/v1";
const CSRF_HEADERS = { "X-Requested-With": "fraud-console" };

let accessToken: string | null = null;
let refreshing: Promise<Session | null> | null = null;
let onSignedOut: () => void = () => {};

/** Messages the server sends in English; listed so that they are translated where errors are shown. */
export const SERVER_MESSAGES = [
  msg("Incorrect username or password"),
  msg("Session expired"),
  msg("Username is taken"),
  msg("You do not have permission to do this"),
  msg("Not authenticated"),
  msg("The real-time model is not installed"),
  msg("File is not a valid UTF-8 CSV"),
  msg("CSV has no rows"),
];

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export function setSignOutHandler(handler: () => void) {
  onSignedOut = handler;
}

async function toError(response: Response): Promise<ApiError> {
  const body = await response.json().catch(() => ({}));
  let message: string = body.detail ?? t("Request failed ({status})", { status: response.status });
  if (body.errors?.length) {
    message = body.errors.map((e: { field: string; message: string }) => `${e.field}: ${e.message}`).join("; ");
  }
  if (response.status === 429) {
    const seconds = response.headers.get("Retry-After");
    message = seconds ? t("Too many requests. Try again in {seconds} seconds.", { seconds }) : t("Too many requests. Try again shortly.");
  }
  return new ApiError(message, response.status);
}

async function requestRefresh(): Promise<Session | null> {
  const response = await fetch(`${BASE}/auth/refresh`, { method: "POST", headers: CSRF_HEADERS });
  if (!response.ok) return null;
  const session: Session = await response.json();
  accessToken = session.access_token;
  return session;
}

/**
 * Refresh tokens work once, so concurrent callers must share one request.
 * The Web Lock extends that across browser tabs.
 */
export function refreshSession(): Promise<Session | null> {
  refreshing ??= (
    navigator.locks ? navigator.locks.request("fraud-refresh", requestRefresh) : requestRefresh()
  ).finally(() => {
    refreshing = null;
  }) as Promise<Session | null>;
  return refreshing;
}

export async function login(username: string, password: string): Promise<Session> {
  const response = await fetch(`${BASE}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!response.ok) throw await toError(response);
  const session: Session = await response.json();
  accessToken = session.access_token;
  return session;
}

export async function logout(): Promise<void> {
  await fetch(`${BASE}/auth/logout`, { method: "POST", headers: CSRF_HEADERS }).catch(() => {});
  accessToken = null;
}

async function send(path: string, init: RequestInit): Promise<Response> {
  const headers = new Headers(init.headers);
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  return fetch(`${BASE}${path}`, { ...init, headers });
}

async function authorised(path: string, init: RequestInit = {}): Promise<Response> {
  let response = await send(path, init);
  if (response.status === 401) {
    if (await refreshSession()) response = await send(path, init);
    else onSignedOut();
  }
  if (!response.ok) throw await toError(response);
  return response;
}

export async function get<T>(path: string): Promise<T> {
  return (await authorised(path)).json();
}

export async function post<T>(path: string, body: unknown, method: "POST" | "PATCH" = "POST"): Promise<T> {
  const isForm = body instanceof FormData;
  const response = await authorised(path, {
    method,
    headers: isForm ? undefined : { "Content-Type": "application/json" },
    body: isForm ? body : JSON.stringify(body),
  });
  return response.json();
}

export async function download(path: string, filename: string): Promise<void> {
  saveFile(await (await authorised(path)).blob(), filename);
}

export function saveFile(blob: Blob, filename: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  link.click();
  URL.revokeObjectURL(link.href);
}
