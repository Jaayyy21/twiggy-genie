"use client";

import { useCallback, useEffect, useState } from "react";
import { API_URL, api, errorText } from "../lib/api";
import type { ApiToken } from "../lib/types";
import { SignedIn } from "../ui/signed-in";

function cursorConfig(token: string) {
  const server = { url: `${API_URL}/mcp`, headers: { Authorization: `Bearer ${token}` } };
  return JSON.stringify({ mcpServers: { twiggy: server } }, null, 2);
}

function claudeCodeCommand(token: string) {
  return `claude mcp add --transport http twiggy ${API_URL}/mcp --header "Authorization: Bearer ${token}"`;
}

function CopyBlock({ title, text }: { title: string; text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <section>
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-semibold">{title}</h3>
        <button
          className="button-quiet"
          onClick={() => navigator.clipboard.writeText(text).then(() => setCopied(true))}
        >
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="mt-1 overflow-x-auto rounded-lg bg-leaf-900 p-3 text-sm text-leaf-50">
        {text}
      </pre>
    </section>
  );
}

function Tokens() {
  const [tokens, setTokens] = useState<ApiToken[]>();
  const [fresh, setFresh] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(
    () => api<ApiToken[]>("/api/tokens").then(setTokens, (problem) => setError(errorText(problem))),
    [],
  );
  useEffect(() => {
    load();
  }, [load]);

  async function change(action: () => Promise<void>) {
    setError("");
    try {
      await action();
      await load();
    } catch (problem) {
      setError(errorText(problem));
    }
  }
  const create = () =>
    change(async () => {
      const body = { label: "MCP client" };
      setFresh((await api<{ token: string }>("/api/tokens", { body })).token);
    });
  const revoke = (id: string) =>
    change(() => api(`/api/tokens/${id}`, { method: "DELETE" }));

  const live = tokens?.filter((token) => !token.revoked_at);
  return (
    <div className="space-y-6">
      <button className="button" onClick={create}>
        Create a token
      </button>
      {error && (
        <p role="alert" className="text-chilli">
          {error}
        </p>
      )}
      {fresh && (
        <div className="card space-y-4">
          <p>
            <strong>Copy it now.</strong> Twiggy stores only a fingerprint of the token and cannot
            show it again.
          </p>
          <CopyBlock title="Token" text={fresh} />
          <CopyBlock title="Cursor: ~/.cursor/mcp.json" text={cursorConfig(fresh)} />
          <CopyBlock title="Claude Code" text={claudeCodeCommand(fresh)} />
        </div>
      )}
      <section>
        <h2 className="font-display text-xl font-bold">Active tokens</h2>
        {!live && !error && <p>Loading…</p>}
        <ul className="divide-y divide-leaf-200">
          {live?.map((token) => (
            <li key={token.id} className="flex items-center justify-between gap-3 py-2">
              <span>
                {token.label}, valid until {new Date(token.expires_at).toLocaleDateString("en-IN")}
              </span>
              <button className="button-quiet" onClick={() => revoke(token.id)}>
                Revoke
              </button>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-sm">
          “Web login” is this website. Revoking the one you are using logs you out.
        </p>
      </section>
    </div>
  );
}

export default function ConnectPage() {
  return (
    <main className="mx-auto w-full max-w-2xl px-4 py-8">
      <h1 className="font-display text-3xl font-bold">Order from your own AI assistant</h1>
      <p className="mt-1 mb-5">
        Any assistant that speaks MCP can order for you. Your diet, allergies and address always
        come from your Twiggy profile, whatever the assistant says.
      </p>
      <SignedIn>
        <Tokens />
      </SignedIn>
    </main>
  );
}
