"use client";

import { useSyncExternalStore } from "react";

// The login token lives in localStorage and is sent as a header. The API is on another domain, so
// a cookie would be a third-party cookie, which browsers block.
const TOKEN = "twiggy-token";
const CHAT = "twiggy-chat";
const listeners = new Set<() => void>();

export const getToken = () => localStorage.getItem(TOKEN);

export function setToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN, token);
  else localStorage.removeItem(TOKEN);
  localStorage.removeItem(CHAT); // a chat belongs to one user
  listeners.forEach((listener) => listener());
}

export const getChatId = () => localStorage.getItem(CHAT);
export function setChatId(id: string | null) {
  if (id) localStorage.setItem(CHAT, id);
  else localStorage.removeItem(CHAT);
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  window.addEventListener("storage", listener); // a login or logout in another tab
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

/** undefined while the page loads, null when logged out. */
export function useToken(): string | null | undefined {
  return useSyncExternalStore<string | null | undefined>(subscribe, getToken, () => undefined);
}
