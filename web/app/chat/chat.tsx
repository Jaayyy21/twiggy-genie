"use client";

import { useEffect, useRef, useState } from "react";
import { api, errorText, events } from "../lib/api";
import { getChatId, setChatId } from "../lib/token";
import type { Cart, ChatEvent, Order, Preview, SavedMessage, ToolStep } from "../lib/types";
import { CartPanel } from "../ui/cart-panel";
import { OrderCard } from "../ui/order-card";
import { PreviewCard } from "../ui/preview-card";
import { ToolTrace } from "../ui/tool-trace";
import { MicButton, speak } from "../ui/voice";

type Message = {
  role: "user" | "assistant";
  text: string;
  steps: ToolStep[];
  preview?: Preview;
  order?: Order;
  failed?: boolean;
};

/** Suggestions that suit the time of day in India. */
function ideas(): string[] {
  const now = new Date().toLocaleString("en-GB", { timeZone: "Asia/Kolkata", hour: "2-digit" });
  const hour = Number(now);
  const meal =
    hour >= 5 && hour < 11
      ? "A South Indian breakfast"
      : hour >= 11 && hour < 16
        ? "A light lunch"
        : hour >= 16 && hour < 19
          ? "An evening snack, chaat maybe"
          : "Dinner under ₹350";
  return [meal, "Something spicy under ₹300 in 30 minutes", "Kuch meetha khilao", "My usual"];
}

export function Chat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [cart, setCart] = useState<Cart | null>();
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const end = useRef<HTMLDivElement>(null);

  // Pick up where the user left off.
  useEffect(() => {
    api<Cart>("/api/cart").then(setCart, (error) => setProblem(errorText(error)));
    const id = getChatId();
    if (!id) return;
    api<SavedMessage[]>(`/api/chat/${id}`).then(
      (saved) =>
        setMessages(
          saved.map((row) => ({ role: row.role, text: row.content, steps: row.tool_trace ?? [] })),
        ),
      () => setChatId(null),
    );
  }, []);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  /** Change the assistant message that is being written, which is always the last one. */
  function editLast(change: (message: Message) => Message) {
    setMessages((all) => [...all.slice(0, -1), change(all[all.length - 1])]);
  }

  function handle(event: ChatEvent) {
    switch (event.type) {
      case "session":
        return setChatId(event.session_id);
      case "thinking":
        return editLast((message) => ({ ...message, text: "" }));
      case "text":
        return editLast((message) => ({ ...message, text: message.text + event.text }));
      case "tool":
        return editLast((message) => ({ ...message, steps: [...message.steps, event] }));
      case "cart":
        return setCart(event.cart);
      case "preview":
        return editLast((message) => ({ ...message, preview: event.preview }));
      case "order":
        return editLast((message) => ({ ...message, order: event.order }));
      case "done":
        return editLast((message) => ({ ...message, text: event.text, failed: event.failed }));
    }
  }

  async function send(text: string, { confirmId, spoken }: { confirmId?: string; spoken?: boolean } = {}) {
    if (busy || !text.trim()) return;
    setBusy(true);
    setProblem("");
    setDraft("");
    setMessages((all) => [
      ...all,
      { role: "user", text, steps: [] },
      { role: "assistant", text: "", steps: [] },
    ]);
    try {
      const body = { message: text, session_id: getChatId(), confirm_id: confirmId };
      for await (const event of events<ChatEvent>("/api/chat", { body })) {
        handle(event);
        if (spoken && event.type === "done") speak(event.text); // spoken to, so speak back
      }
    } catch (error) {
      editLast((message) => ({ ...message, text: errorText(error), failed: true }));
    }
    setBusy(false);
    input.current?.focus();
  }

  async function changeQuantity(dishId: string, quantity: number) {
    setProblem("");
    try {
      setCart(await api<Cart>(`/api/cart/items/${dishId}`, { method: "PUT", body: { quantity } }));
    } catch (error) {
      setProblem(errorText(error));
    }
  }

  function newChat() {
    setChatId(null);
    setMessages([]);
  }

  return (
    <main className="mx-auto grid w-full max-w-6xl flex-1 gap-4 px-4 py-4 lg:grid-cols-[1fr_20rem]">
      <aside className="lg:order-2">
        <div className="lg:sticky lg:top-4">
          <CartPanel cart={cart} onQuantity={changeQuantity} />
          {problem && (
            <p role="alert" className="mt-2 text-chilli">
              {problem}
            </p>
          )}
        </div>
      </aside>

      <section className="flex min-w-0 flex-col" aria-label="Chat with Genie">
        <div className="flex-1 space-y-4 pb-4" aria-live="polite" aria-busy={busy}>
          {messages.length === 0 && (
            <div className="py-8">
              <h1 className="font-display text-3xl font-bold">What do you feel like eating?</h1>
              <div className="mt-4 flex flex-wrap gap-2">
                {ideas().map((idea) => (
                  <button key={idea} className="button-quiet" onClick={() => send(idea)}>
                    {idea}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.length > 0 && (
            <button className="button-quiet block" onClick={newChat} disabled={busy}>
              New chat
            </button>
          )}
          {messages.map((message, index) => {
            const last = index === messages.length - 1;
            if (message.role === "user")
              return (
                <p
                  key={index}
                  className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-sm bg-leaf-700 px-4 py-2 break-words text-white"
                >
                  {message.text}
                </p>
              );
            return (
              <div key={index} className="space-y-2">
                <div className="card w-fit max-w-full rounded-bl-sm py-2 sm:max-w-[85%]">
                  <p className={`break-words whitespace-pre-wrap ${message.failed ? "text-chilli" : ""}`}>
                    {message.text || (last && busy ? "Looking…" : "")}
                  </p>
                  <ToolTrace steps={message.steps} />
                </div>
                {message.preview && (
                  <PreviewCard
                    preview={message.preview}
                    active={last && !busy}
                    onConfirm={() => send("Confirm", { confirmId: message.preview!.confirmation_id })}
                    onEdit={() => input.current?.focus()}
                  />
                )}
                {message.order && (
                  <OrderCard key={message.order.order_id} initial={message.order} />
                )}
              </div>
            );
          })}
          <div ref={end} className="scroll-mb-24" />
        </div>

        <form
          className="sticky bottom-0 flex items-end gap-2 bg-leaf-50 py-3"
          onSubmit={(event) => {
            event.preventDefault();
            send(draft);
          }}
        >
          <textarea
            ref={input}
            aria-label="Message"
            placeholder="Tell Genie what you want, or what to change"
            className="field max-h-32 min-w-0 flex-1 resize-none"
            rows={1}
            maxLength={1000}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                send(draft);
              }
            }}
          />
          <MicButton disabled={busy} onText={(text) => send(text, { spoken: true })} />
          <button className="button" disabled={busy || !draft.trim()}>
            Send
          </button>
        </form>
      </section>
    </main>
  );
}
