// Tests listening and reading aloud with a fake speech API and made-up replies.
// Run `npm run build` first. Needs Google Chrome.
import assert from "node:assert/strict";
import { test } from "node:test";
import { button, openHome, startDemo, startSite } from "./site.mjs";

startSite(3198);

const ADDRESS = "Flat 4B, 12 St. Marks Road, Bengaluru";
const CART = {
  restaurant: { name: "Dosa Junction 7", city: "Bengaluru" },
  items: [
    { dish_id: "D1", name: "Masala Dosa", quantity: 2, line_total: 240, allowed: true, blocked_reason: null },
    { dish_id: "D2", name: "Filter Coffee", quantity: 1, line_total: 40, allowed: true, blocked_reason: null },
  ],
  total: 280, eta_minutes: 31, over_budget_by: 0, delivery_address: ADDRESS, extra_allergens: [], stricter_diet: null,
};
const PREVIEW_TEXT = `A crisp classic.\n\n2 x Masala Dosa, 1 x Filter Coffee from Dosa Junction 7: ₹280, about 31 minutes, to ${ADDRESS}. Shall I order it? Say yes to confirm.`;
const say = (text) => [{ type: "done", text, failed: false }];
const PREVIEW = [
  { type: "cart", cart: CART },
  { type: "preview", preview: { ...CART, confirmation_id: "c1", requires_reconfirmation: false } },
  ...say(PREVIEW_TEXT),
];
const SPOKEN = "2 Masala Dosa, Filter Coffee from Dosa Junction 7, 280 rupees, about 31 minutes. Shall I order it?";

/** Runs in the page. The tests drive it through `window.mic` and `window.voice`. */
function fakeSpeech() {
  const mic = (window.mic = { runs: [], get now() { return mic.runs.at(-1); } });
  window.SpeechRecognition = undefined;
  window.webkitSpeechRecognition = class {
    results = [];
    start() { this.on = true; mic.runs.push(this); }
    stop() { this.stopped = true; }
    abort() { this.aborted = true; this.on = false; this.onerror({ error: "aborted" }); this.onend(); }
    hear(...texts) { this.results = texts.map((transcript) => [{ transcript }]); this.onresult({ results: this.results }); }
    end(error) { if (error) this.onerror({ error }); this.on = false; this.onend(); }
  };
  const voice = (window.voice = Object.assign(new EventTarget(), {
    list: [{ name: "Rishi", lang: "en-IN", default: false }],
    said: [], now: null, cancels: 0,
    getVoices: () => voice.list,
    speak(speech) { voice.now = speech; voice.said.push({ text: speech.text, voice: speech.voice?.name }); },
    cancel() { voice.cancels++; const old = voice.now; voice.now = null; old?.onerror?.({ error: "canceled" }); },
    finish() { const old = voice.now; voice.now = null; old.onend(); },
  }));
  Object.defineProperty(window, "speechSynthesis", { value: voice });
  window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
}

async function openChat(t, { replies = [PREVIEW], setup, ...options } = {}) {
  const sent = [];
  const page = await openHome(t, {
    cart: CART,
    browserSetup: `(${fakeSpeech})(); (${setup ?? (() => {})})();`,
    answerChat: (body) => {
      sent.push(body.message);
      return replies[Math.min(sent.length, replies.length) - 1];
    },
    ...options,
  });
  await startDemo(page);
  const box = page.getByLabel("Message");
  return {
    page, sent, box,
    mic: button(page, "Speak"),
    stop: button(page, "Stop reading"),
    // Waits a frame, so that the words are on screen before the test goes on.
    hear: (...texts) =>
      page.evaluate((all) => {
        window.mic.now.hear(...all);
        return new Promise((resolve) => requestAnimationFrame(() => setTimeout(resolve)));
      }, texts),
    text: (expected) => page.waitForFunction((value) => document.querySelector("textarea").value === value, expected),
    said: () => page.evaluate(() => window.voice.said),
    runs: () => page.evaluate(() => window.mic.runs.map(({ on, aborted }) => ({ on, aborted }))),
  };
}

/** Speak a message, send it, and wait until Genie reads the reply. */
async function askAloud(chat) {
  await chat.mic.click();
  await chat.hear("masala dosa");
  await chat.box.press("Enter");
  await chat.stop.waitFor();
  await chat.page.waitForFunction(() => window.voice.now);
}

for (const width of [320, 375, 768, 1280])
  test(`speak, edit, send, hear the reply (${width}px)`, async (t) => {
    const chat = await openChat(t, { width });
    const { page, box, mic } = chat;
    await box.fill("Hi,");
    await mic.click();
    await page.getByText("Listening… Tap the mic to stop.").waitFor();
    const settings = await page.evaluate(() => [window.mic.now.continuous, window.mic.now.interimResults, window.mic.now.lang]);
    assert.deepEqual(settings, [true, true, "en-IN"]);
    await chat.hear("two masala");
    await chat.text("Hi, two masala");
    await chat.hear("two masala dosa", " and coffee"); // a pause makes a new result
    await chat.text("Hi, two masala dosa and coffee");
    await mic.click();
    assert.equal(await mic.getAttribute("aria-pressed"), "false");
    await chat.hear("two masala dosa", " and coffee please"); // the last words come after the tap
    await page.evaluate(() => window.mic.now.end());
    await chat.text("Hi, two masala dosa and coffee please");
    assert.deepEqual(chat.sent, []);
    assert.equal((await chat.runs()).length, 1);
    await box.fill("two masala dosa and tea");
    await button(page, "Send").click();
    await chat.stop.waitFor();
    assert.deepEqual(chat.sent, ["two masala dosa and tea"]);
    await page.waitForFunction(() => window.voice.said.length);
    assert.deepEqual((await chat.said()).map(({ text }) => text), [SPOKEN]);
    await page.getByText(`31 minutes, to ${ADDRESS}. Shall I order it?`).waitFor(); // full text on screen
    const place = await chat.stop.boundingBox();
    assert.ok(place.y >= 0 && place.y + place.height <= 800 && place.height >= 44, "Stop reading is not in view");
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "scrolls sideways");
    if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/reading-${width}.png` });
    await page.evaluate(() => window.voice.finish());
    await chat.stop.waitFor({ state: "detached" });
    await mic.click();
    await chat.hear("yes please");
    await chat.text("yes please");
    if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/listening-${width}.png` });
  });

for (const how of ["Send", "Enter"])
  test(`${how} while listening sends once and stops the mic`, async (t) => {
    const chat = await openChat(t);
    await chat.mic.click();
    await chat.hear("masala dosa");
    if (how === "Send") await button(chat.page, "Send").click();
    else await chat.box.press("Enter");
    await chat.page.waitForFunction(() => window.voice.said.length);
    await chat.hear("masala dosa late words");
    assert.deepEqual(chat.sent, ["masala dosa"]);
    assert.equal(await chat.box.inputValue(), "");
    assert.deepEqual(await chat.runs(), [{ on: false, aborted: true }]);
  });

test("listening carries on when the browser ends it, until the user stops", async (t) => {
  const chat = await openChat(t);
  await chat.mic.click();
  await chat.hear("masala dosa");
  await chat.page.evaluate(() => window.mic.now.end("no-speech"));
  await chat.page.waitForFunction(() => window.mic.runs.length === 2);
  assert.equal(await chat.mic.getAttribute("aria-pressed"), "true");
  await chat.hear("and tea");
  await chat.text("masala dosa and tea");
  await chat.page.evaluate(() => window.mic.now.end());
  await chat.mic.click(); // stopped before it could start again
  await chat.page.waitForTimeout(1200);
  assert.equal((await chat.runs()).length, 2);
  assert.equal(await chat.box.inputValue(), "masala dosa and tea");
  assert.deepEqual(chat.sent, []);
});

test("typing while listening keeps both", async (t) => {
  const chat = await openChat(t);
  await chat.mic.click();
  await chat.hear("one masala");
  await chat.box.fill("two masala");
  await chat.hear("one masala dosa please");
  await chat.text("two masala dosa please");
});

test("Android's repeated results are not written twice", async (t) => {
  const userAgent = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 Chrome/143.0.0.0 Mobile Safari/537.36";
  const chat = await openChat(t, { userAgent, isMobile: true, hasTouch: true });
  await chat.mic.tap();
  await chat.hear("two", "two dosas", "two dosas please");
  await chat.text("two dosas please");
});

for (const [error, message] of [["not-allowed", "The microphone is blocked."], ["audio-capture", "No microphone was found."]])
  test(`${error} shows a message and does not try again`, async (t) => {
    const chat = await openChat(t);
    await chat.box.fill("masala");
    await chat.mic.click();
    await chat.page.evaluate((name) => window.mic.now.end(name), error);
    await chat.page.getByRole("alert").filter({ hasText: message }).waitFor();
    await chat.page.waitForTimeout(1200);
    assert.equal((await chat.runs()).length, 1);
    assert.equal(await chat.mic.getAttribute("aria-pressed"), "false");
    assert.equal(await chat.box.inputValue(), "masala");
    if (process.env.SHOTS) await chat.page.screenshot({ path: `${process.env.SHOTS}/${error}.png` });
    await chat.mic.click();
    assert.equal(await chat.page.getByText(message).count(), 0);
  });

const stops = {
  "the Stop reading button": (chat) => chat.stop.click(),
  Escape: (chat) => chat.page.keyboard.press("Escape"),
  "the mic": (chat) => chat.mic.click(),
  "a new message": async (chat) => {
    await chat.box.fill("something else");
    await chat.box.press("Enter");
  },
  "New chat": (chat) => button(chat.page, "New chat").click(),
  "another page": (chat) => chat.page.getByRole("link", { name: "Profile", exact: true }).click(),
  "closing the page": (chat) => chat.page.evaluate(() => window.dispatchEvent(new Event("pagehide"))),
};
for (const [name, act] of Object.entries(stops))
  test(`${name} stops the reading`, async (t) => {
    const chat = await openChat(t);
    await askAloud(chat);
    await act(chat);
    await chat.page.waitForFunction(() => !window.voice.now);
    await chat.stop.waitFor({ state: "hidden" });
    assert.equal((await chat.said()).length, 1); // a typed message gets no spoken reply
  });

test("a reply that comes after the user left is not read", async (t) => {
  let answer;
  const chat = await openChat(t, { replies: [new Promise((resolve) => (answer = resolve))] });
  await chat.mic.click();
  await chat.hear("masala dosa");
  await chat.box.press("Enter");
  await chat.page.getByText("Looking…").waitFor();
  await chat.page.getByRole("link", { name: "Profile", exact: true }).click();
  await chat.page.getByRole("heading", { name: "Your profile" }).waitFor();
  answer(PREVIEW);
  await chat.page.waitForTimeout(500);
  assert.deepEqual(await chat.said(), []);
});

test("leaving the page stops the mic and keeps the words", async (t) => {
  const chat = await openChat(t);
  await chat.mic.click();
  await chat.hear("masala dosa");
  await chat.text("masala dosa");
  await chat.page.getByRole("link", { name: "Profile", exact: true }).click();
  await chat.page.waitForURL("**/profile");
  assert.deepEqual(await chat.runs(), [{ on: false, aborted: true }]);
  await chat.page.goBack();
  await chat.page.waitForURL("**/chat");
  assert.equal(await chat.box.inputValue(), "masala dosa");
  assert.equal(await chat.mic.getAttribute("aria-pressed"), "false");
});

const NATURAL_UK = { name: "Google UK English Female", lang: "en-GB", default: false };
const voices = [
  ["a natural voice over a robotic Indian one", [{ name: "Google हिन्दी", lang: "hi-IN" }, { name: "Google US English", lang: "en-US" }, NATURAL_UK, { name: "Rishi", lang: "en-IN" }], NATURAL_UK.name],
  ["the Indian one of two natural voices", [{ name: "Microsoft Ava Online (Natural)", lang: "en-US" }, { name: "Microsoft Neerja Online (Natural)", lang: "en-IN" }], "Microsoft Neerja Online (Natural)"],
  ["the Indian one of plain voices, as Android names them", [{ name: "English United States", lang: "en_US", default: true }, { name: "English India", lang: "en_IN" }], "English India"],
];
for (const [name, list, expected] of voices)
  test(`the voice is ${name}, also if the list loads late`, async (t) => {
    const chat = await openChat(t, { setup: () => (window.voice.list = []) });
    await chat.mic.click();
    await chat.hear("masala dosa");
    await chat.box.press("Enter");
    await chat.stop.waitFor();
    assert.deepEqual(await chat.said(), []); // still waiting for the list
    await chat.page.evaluate((all) => {
      window.voice.list = all;
      window.voice.dispatchEvent(new Event("voiceschanged"));
    }, list);
    await chat.page.waitForFunction(() => window.voice.said.length);
    assert.equal((await chat.said())[0].voice, expected);
  });

const replies = [
  ["a question", "How spicy do you want it?", "How spicy do you want it?"],
  ["an order", "Ordered from Dosa Junction 7: ₹280, about 31 minutes. You can cancel until the kitchen starts.", "Ordered from Dosa Junction 7: 280 rupees, about 31 minutes. You can cancel until the kitchen starts."],
  ["the whole address", `It is on its way. It goes to ${ADDRESS}. Anything else?`, "It is on its way. Anything else?"],
  ["a part of the address", "I will bring it to 12 st. marks road. Dosa Junction 7 is in Bengaluru.", "Dosa Junction 7 is in Bengaluru."],
  ["nothing but the address", `To ${ADDRESS}.`, "My answer is on the screen."],
];
for (const [name, full, spoken] of replies)
  test(`a reply with ${name} is read without the address`, async (t) => {
    const chat = await openChat(t, { replies: [say(full)] });
    await askAloud(chat);
    assert.deepEqual((await chat.said()).map(({ text }) => text), [spoken]);
    await chat.page.getByText(full).waitFor();
  });

test("a typed message gets no spoken reply, also after spoken words were deleted", async (t) => {
  const chat = await openChat(t);
  await chat.mic.click();
  await chat.hear("masala dosa");
  await chat.mic.click();
  await chat.box.fill("");
  await chat.box.fill("typed");
  await chat.box.press("Enter");
  await button(chat.page, "Confirm").waitFor();
  assert.deepEqual(await chat.said(), []);
});
