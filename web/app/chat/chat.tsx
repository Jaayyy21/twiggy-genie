"use client";

import { useEffect, useRef, useState } from "react";
import { api, errorText, events } from "../lib/api";
import { getChatId, setChatId, useDemo } from "../lib/token";
import type { Cart, ChatEvent, Order, Preview, SavedMessage, ToolStep } from "../lib/types";
import { CartPanel } from "../ui/cart-panel";
import { SampleUserNote } from "../ui/demo-button";
import { SendIcon, Sprig, StopIcon } from "../ui/icons";
import { OrderCard } from "../ui/order-card";
import { PreviewCard } from "../ui/preview-card";
import { ToolTrace } from "../ui/tool-trace";
import { MicButton, spokenVersion, useMic, useReader } from "../ui/voice";

const MAX_LENGTH = 1000; // the API takes no longer message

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
  const demo = useDemo();
  const [messages, setMessages] = useState<Message[]>([]);
  const [cart, setCart] = useState<Cart | null>();
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const dictated = useRef(false); // some of the draft was spoken
  const reader = useReader();
  const mic = useMic((text) => {
    dictated.current = true;
    setDraft(text.slice(0, MAX_LENGTH));
  });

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
    if (messages.length) end.current?.scrollIntoView({ block: "end" });
  }, [messages, busy]); // the Confirm button appears when busy ends

  // Keep the newest spoken words in view when the message box is full.
  useEffect(() => {
    if (mic.listening) input.current?.scrollTo({ top: input.current.scrollHeight });
  }, [draft, mic.listening]);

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
    mic.drop();
    reader.stop();
    dictated.current = false;
    let address = cart?.delivery_address;
    let preview: Preview | undefined;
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
        if (event.type === "cart") address = event.cart?.delivery_address ?? address;
        if (event.type === "preview") preview = event.preview;
        // Spoken to, so speak back.
        if (spoken && event.type === "done") reader.read(spokenVersion(event.text, preview, address));
      }
    } catch (error) {
      editLast((message) => ({ ...message, text: errorText(error), failed: true }));
      if (spoken) reader.read(errorText(error));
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
    reader.stop();
    setChatId(null);
    setMessages([]);
  }

  return (
    <main className="mx-auto grid w-full max-w-6xl flex-1 grid-rows-[auto_1fr] gap-2 px-4 pt-1 lg:grid-cols-[1fr_20rem] lg:grid-rows-1 lg:gap-8 lg:pt-6">
      <aside className="sticky top-0 z-10 -mx-4 bg-leaf-50 px-4 py-2 lg:static lg:mx-0 lg:p-0 lg:order-2">
        <div className="lg:sticky lg:top-6">
          <CartPanel cart={cart} onQuantity={changeQuantity} />
          {problem && (
            <p role="alert" className="mt-2 rounded-lg border border-chilli bg-white px-3 py-2 text-chilli">
              {problem}
            </p>
          )}
        </div>
      </aside>

      <section className="flex min-w-0 flex-col" aria-label="Chat with Genie">
        {demo && <SampleUserNote />}
        <div className="flex-1 space-y-4 pb-4" aria-live="polite" aria-busy={busy}>
          {messages.length === 0 && (
            <div className="py-6 lg:py-12">
              <Sprig className="mb-3 size-14" />
              <h1 className="font-display text-4xl leading-tight text-balance">What do you feel like eating?</h1>
              <div className="mt-6 grid gap-2 sm:grid-cols-2">
                {ideas().map((idea) => (
                  <button key={idea} className="button-quiet min-h-13 text-left" onClick={() => send(idea)}>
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
                  className="ml-auto w-fit max-w-[85%] animate-arrive rounded-(--radius-leaf) bg-leaf-700 motion-reduce:animate-none px-4 py-2 break-words text-white"
                >
                  {message.text}
                </p>
              );
            return (
              <div key={index} className="space-y-2">
                <div className="card w-fit max-w-full py-2.5 sm:max-w-[85%]">
                  <p className={`break-words whitespace-pre-wrap ${message.failed ? "text-chilli" : ""}`}>
                    {!message.text && last && busy && (
                      <Sprig className="mr-2 inline size-6 origin-bottom animate-sway motion-reduce:animate-none" />
                    )}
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
          className="sticky bottom-0 bg-leaf-50 pt-2 pb-4"
          onSubmit={(event) => {
            event.preventDefault();
            send(draft, { spoken: dictated.current });
          }}
        >
          {reader.reading && (
            <button type="button" className="button-quiet mb-2 flex items-center gap-2" onClick={reader.stop}>
              <StopIcon />
              Stop reading
            </button>
          )}
          {mic.problem && (
            <p role="alert" className="mb-2 rounded-lg border border-chilli bg-white px-3 py-2 text-chilli">
              {mic.problem}
            </p>
          )}
          <p role="status" className={mic.listening ? "mb-1 px-3 text-sm" : "sr-only"}>
            {mic.listening && "Listening… Tap the mic to stop."}
          </p>
          <div className="flex items-end gap-1 rounded-(--radius-leaf) border border-leaf-600 bg-white p-1.5 focus-within:ring-2 focus-within:ring-leaf-600">
            <textarea
              ref={input}
              aria-label="Message"
              placeholder="Tell Genie what you want"
              className="field-sizing-content max-h-32 min-h-11 min-w-0 flex-1 resize-none px-3 py-2.5 outline-none placeholder:text-leaf-700"
              rows={1}
              maxLength={MAX_LENGTH}
              value={draft}
              onChange={(event) => {
                const text = event.target.value;
                if (!text) dictated.current = false;
                mic.edited(text);
                setDraft(text);
              }}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault();
                  send(draft, { spoken: dictated.current });
                }
              }}
            />
            <MicButton
              listening={mic.listening}
              disabled={busy}
              onClick={() => {
                reader.stop();
                mic.toggle(draft);
              }}
            />
            <button
              aria-label="Send"
              className="button-icon bg-leaf-700 text-white hover:bg-leaf-900"
              disabled={busy || !draft.trim()}
            >
              <SendIcon />
            </button>
          </div>
        </form>
      </section>
    </main>
  );
}
