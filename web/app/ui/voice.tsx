"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import type { Preview } from "../lib/types";
import { MicIcon } from "./icons";

const never = () => () => {};

// ---- Listening ----

// Speech recognition is not in TypeScript's own browser types. This is the part used here.
type Results = ArrayLike<ArrayLike<{ transcript: string }>>;
type Recognition = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: (event: { results: Results }) => void;
  onerror: (event: { error: string }) => void;
  onend: () => void;
  start: () => void;
  stop: () => void;
  abort: () => void;
};
type SpeechWindow = {
  SpeechRecognition?: new () => Recognition;
  webkitSpeechRecognition?: new () => Recognition;
};

const recognizer = () => {
  const browser = window as unknown as SpeechWindow;
  return browser.SpeechRecognition ?? browser.webkitSpeechRecognition;
};

const BLOCKED =
  "The microphone is blocked. Allow it for this site in your browser settings, then tap the mic again. You can also type.";
/** Errors that trying again will not fix. After any other error, listening carries on. */
const PROBLEMS: Record<string, string> = {
  "not-allowed": BLOCKED,
  "service-not-allowed": BLOCKED,
  "audio-capture": "No microphone was found. Connect one and tap the mic again, or type.",
  network: "Your browser could not reach its speech service. Check your connection, or type.",
  "language-not-supported": "Your browser cannot understand English speech. Please type.",
};

function wordsIn(results: Results): string[] {
  const parts: string[] = [];
  for (const result of Array.from(results)) {
    const part = result[0].transcript.trim();
    const last = parts.at(-1);
    // Chrome on Android sends "two", "two dosas", "two dosas please" as separate results.
    const repeats = last && /Android/.test(navigator.userAgent) && part.toLowerCase().startsWith(last.toLowerCase());
    if (repeats) parts.pop();
    parts.push(part);
  }
  return parts.join(" ").split(/\s+/).filter(Boolean);
}

/** One run of the browser's recognizer. The browser can end it at any time. */
type Session = {
  recognition: Recognition;
  text: string; // what the message box holds
  base: string; // the part of it that was there before the words of this run
  heard: number; // words heard in this run
  skip: number; // how many of them are already in `base`
};

/** Dictation into the message box. `onText` gets the whole new text each time words arrive. */
export function useMic(onText: (text: string) => void) {
  const [listening, setListening] = useState(false);
  const [problem, setProblem] = useState("");
  const session = useRef<Session>(null);
  const wanted = useRef(false); // the user has not stopped it
  const restart = useRef<ReturnType<typeof setTimeout>>(undefined);

  function listen(base: string) {
    const recognition = new (recognizer()!)();
    const mine: Session = { recognition, text: base, base, heard: 0, skip: 0 };
    const started = Date.now();
    session.current = mine;
    recognition.lang = "en-IN"; // also follows Hinglish well
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.onresult = (event) => {
      if (session.current !== mine) return;
      const words = wordsIn(event.results);
      mine.heard = words.length;
      const added = words.slice(mine.skip).join(" ");
      const space = added && mine.base && !/\s$/.test(mine.base) ? " " : "";
      const text = mine.base + space + added;
      if (text === mine.text) return;
      mine.text = text;
      onText(text);
    };
    recognition.onerror = ({ error }) => {
      if (session.current !== mine || !PROBLEMS[error]) return;
      wanted.current = false;
      setListening(false);
      setProblem(PROBLEMS[error]);
    };
    recognition.onend = () => {
      if (session.current !== mine) return;
      if (!wanted.current) {
        session.current = null;
        return;
      }
      // The browser gave up, for example after a long silence. Wait a little if it did so at once.
      const wait = Date.now() - started < 1000 ? 1000 : 0;
      restart.current = setTimeout(() => listen(mine.text), wait);
    };
    recognition.start();
  }

  /** Stop at once and ignore words that are still on their way. */
  function drop() {
    wanted.current = false;
    clearTimeout(restart.current);
    const old = session.current;
    session.current = null;
    old?.recognition.abort();
    setListening(false);
    setProblem("");
  }

  function toggle(text: string) {
    if (listening) {
      wanted.current = false;
      clearTimeout(restart.current);
      session.current?.recognition.stop(); // the last words may still arrive
      setListening(false);
      return;
    }
    drop();
    wanted.current = true;
    setListening(true);
    listen(text);
  }

  /** The user changed the text by hand. New words go after it. */
  function edited(text: string) {
    const now = session.current;
    if (now) Object.assign(now, { text, base: text, skip: now.heard });
  }

  // Runs when the user leaves the page. Next.js hides the page then and keeps its state.
  useEffect(() => drop, []);

  return { listening, problem, toggle, drop, edited };
}

/** Hidden in browsers without speech recognition, such as Firefox. */
export function MicButton({
  listening,
  onClick,
  disabled,
}: {
  listening: boolean;
  onClick: () => void;
  disabled: boolean;
}) {
  const supported = useSyncExternalStore(never, () => Boolean(recognizer()), () => false);
  if (!supported) return null;
  return (
    <button
      type="button"
      aria-label="Speak"
      className="button-icon text-leaf-700 hover:bg-leaf-100 aria-pressed:bg-slip aria-pressed:text-leaf-900"
      onClick={onClick}
      disabled={disabled}
      aria-pressed={listening}
    >
      <MicIcon />
    </button>
  );
}

// ---- Reading aloud ----

/** The voices of the browser. Chrome loads them late, so the first call may have to wait. */
function loadVoices(): Promise<SpeechSynthesisVoice[]> {
  const speech = window.speechSynthesis;
  const voices = speech.getVoices();
  if (voices.length) return Promise.resolve(voices);
  return new Promise((resolve) => {
    const finish = () => {
      clearTimeout(timer);
      speech.removeEventListener("voiceschanged", finish);
      resolve(speech.getVoices());
    };
    const timer = setTimeout(finish, 2000); // then the browser's default voice has to do
    speech.addEventListener("voiceschanged", finish);
  });
}

/** The most natural English voice. Between equally natural ones, Indian English wins. */
function bestVoice(voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice | undefined {
  const score = ({ name, lang, default: isDefault }: SpeechSynthesisVoice) => {
    // Browsers do not say how good a voice is, but the names of the good ones do.
    const natural = /natural|neural|premium|enhanced|siri/i.test(name) ? 2 : /google|online|network/i.test(name) ? 1 : 0;
    const accent = /^en.IN/i.test(lang) ? 3 : /^en.GB/i.test(lang) ? 2 : isDefault ? 1 : 0;
    return natural * 10 + accent;
  };
  return voices.filter(({ lang }) => /^en\b|^en_/i.test(lang)).sort((a, b) => score(b) - score(a))[0];
}

/** Reads one text at a time, until it ends or `stop` is called. */
export function useReader() {
  const [reading, setReading] = useState(false);
  const current = useRef<SpeechSynthesisUtterance>(null);
  const away = useRef(false);

  function stop() {
    current.current = null;
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    setReading(false);
  }

  async function read(text: string) {
    if (!("speechSynthesis" in window) || away.current) return;
    stop();
    const speech = new SpeechSynthesisUtterance(text);
    current.current = speech;
    setReading(true);
    const voice = bestVoice(await loadVoices());
    if (current.current !== speech) return; // stopped while the voices loaded
    if (voice) speech.voice = voice;
    speech.lang = voice?.lang ?? "en-IN";
    speech.onend = speech.onerror = () => {
      if (current.current === speech) stop();
    };
    window.speechSynthesis.speak(speech);
  }

  useEffect(() => {
    if (!reading) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") stop();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [reading]);

  // Leaving is either a move to another page of the site, or closing or reloading the tab.
  useEffect(() => {
    away.current = false;
    window.addEventListener("pagehide", stop);
    return () => {
      away.current = true; // a reply that arrives later must not be read
      window.removeEventListener("pagehide", stop);
      stop();
    };
  }, []);

  return { reading, read, stop };
}

/** What to read aloud for a reply. The screen has the full text. */
export function spokenVersion(text: string, preview?: Preview, address?: string): string {
  if (preview) {
    const dishes = preview.items.map(({ name, quantity }) => (quantity > 1 ? `${quantity} ${name}` : name));
    const from = preview.restaurant ? ` from ${preview.restaurant.name}` : "";
    const time = preview.eta_minutes ? `, about ${preview.eta_minutes} minutes` : "";
    return `${dishes.join(", ")}${from}, ${preview.total} rupees${time}. Shall I order it?`;
  }
  const onScreen = "My answer is on the screen.";
  if (!address) return onScreen; // cannot check that the address is not in it
  // Leave out every sentence with the address or a part of it. The last part is the city, which
  // is fine to say.
  const parts = address.split(",").map((part) => part.trim());
  const secret = [address, ...parts.slice(0, -1)].filter((part) => part.length > 3 && /\p{L}/u.test(part));
  let marked = text;
  for (const part of secret) marked = marked.replace(new RegExp(part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi"), "\0");
  const sentences = marked.split(/(?<=[.!?])\s+|\n+/).filter((sentence) => sentence.trim() && !sentence.includes("\0"));
  const short = sentences.length > 3 ? [...sentences.slice(0, 2), sentences.at(-1)] : sentences;
  return short.join(" ").replace(/₹\s?(\d[\d,]*\d|\d)/g, "$1 rupees").replace(/[*_#`]/g, "") || onScreen;
}
