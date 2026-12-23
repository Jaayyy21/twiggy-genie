"use client";

import { useRef, useState, useSyncExternalStore } from "react";
import { MicIcon } from "./icons";

// Speech recognition is not in TypeScript's own browser types. This is the part used here.
type Recognition = {
  lang: string;
  onresult: (event: { results: { transcript: string }[][] }) => void;
  onend: () => void;
  start: () => void;
  stop: () => void;
};
type SpeechWindow = {
  SpeechRecognition?: new () => Recognition;
  webkitSpeechRecognition?: new () => Recognition;
};

const recognizer = () => {
  const browser = window as unknown as SpeechWindow;
  return browser.SpeechRecognition ?? browser.webkitSpeechRecognition;
};
const never = () => () => {};

/** Dictate a message. Hidden in browsers without speech recognition, such as Firefox. */
export function MicButton({ onText, disabled }: { onText: (text: string) => void; disabled: boolean }) {
  const supported = useSyncExternalStore(never, () => Boolean(recognizer()), () => false);
  const [listening, setListening] = useState(false);
  const current = useRef<Recognition>(null);
  if (!supported) return null;

  function toggle() {
    if (listening) return current.current?.stop();
    const recognition = new (recognizer()!)();
    recognition.lang = "en-IN"; // also follows Hinglish well
    recognition.onresult = (event) => onText(event.results[0][0].transcript);
    recognition.onend = () => setListening(false);
    current.current = recognition;
    recognition.start();
    setListening(true);
  }

  return (
    <button
      type="button"
      aria-label="Speak"
      className="button-icon text-leaf-700 hover:bg-leaf-100 aria-pressed:bg-slip aria-pressed:text-leaf-900"
      onClick={toggle}
      disabled={disabled}
      aria-pressed={listening}
    >
      <MicIcon />
      <span role="status" className="sr-only">
        {listening && "Listening…"}
      </span>
    </button>
  );
}

export function speak(text: string) {
  if (!("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const speech = new SpeechSynthesisUtterance(text);
  speech.lang = "en-IN";
  window.speechSynthesis.speak(speech);
}
