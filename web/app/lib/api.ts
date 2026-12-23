import { getToken, setToken } from "./token";

export const API_URL = process.env.API_URL!;

type Options = { method?: string; body?: unknown; signal?: AbortSignal };

/** Send a request with the user's token. Throws an Error whose message can be shown. */
async function send(path: string, { method, body, signal }: Options = {}): Promise<Response> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(API_URL + path, {
      method: method ?? (body === undefined ? "GET" : "POST"),
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new Error("Twiggy is not answering. Check your connection and try again.");
  }
  if (response.ok) return response;
  // Expired or revoked: log out, unless a newer login has replaced this token meanwhile.
  if (response.status === 401 && token && token === getToken()) setToken(null);
  const problem = await response.json().catch(() => null);
  throw new Error(problem?.error?.message ?? "Something went wrong. Please try again.");
}

export async function api<T>(path: string, options?: Options): Promise<T> {
  const response = await send(path, options);
  return response.status === 204 ? (undefined as T) : response.json();
}

/** Read server-sent events. EventSource cannot send a token, so this uses fetch. */
export async function* events<T>(path: string, options?: Options): AsyncGenerator<T> {
  const response = await send(path, options);
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) return;
      buffer += value;
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop()!; // the last piece may still be incomplete
      for (const block of blocks) yield JSON.parse(block.slice("data: ".length));
    }
  } finally {
    reader.cancel().catch(() => {}); // the page left: stop the stream
  }
}

export function errorText(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong.";
}
