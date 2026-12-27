// Shared by the browser tests: runs the built site in Chrome with made-up API answers.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { after, before } from "node:test";
import { chromium } from "playwright-core";

const EMPTY_CART = {
  restaurant: null, items: [], total: 0, eta_minutes: null, over_budget_by: 0,
  delivery_address: "", extra_allergens: [], stricter_diet: null,
};
let server, browser, SITE;

/** Starts the built site and Chrome before the tests of a file. Each file needs its own port. */
export function startSite(port) {
  SITE = `http://localhost:${port}`;
  before(async () => {
    server = spawn(process.execPath, ["node_modules/next/dist/bin/next", "start", "-p", port]);
    const giveUp = Date.now() + 20_000;
    while (!(await fetch(SITE).then((response) => response.ok, () => false))) {
      assert.ok(Date.now() < giveUp && server.exitCode === null, "the site did not start");
      await new Promise((resolve) => setTimeout(resolve, 200));
    }
    browser = await chromium.launch({ channel: "chrome" });
  });
  after(async () => {
    await browser?.close();
    server?.kill();
  });
  return SITE;
}

const HELLO = [{ type: "session", session_id: "s1" }, { type: "done", text: "Hello from Genie", failed: false }];

/** Opens the home page. `answerDemo` can replace the answer to "Try the demo", and `answerChat`
 * gets each chat message and returns the events of the reply. `browserSetup` runs in the page. */
export async function openHome(
  t,
  { answerDemo, answerChat = () => HELLO, cart = EMPTY_CART, browserSetup, width = 375, ...options } = {},
) {
  const context = await browser.newContext({ viewport: { width, height: 800 }, ...options });
  if (browserSetup) await context.addInitScript(browserSetup);
  t.after(() => context.close());
  const page = await context.newPage();
  page.setDefaultTimeout(5_000);
  let users = 0;
  const reply = (route, status, body) =>
    route.fulfill({ status, json: body, headers: { "Access-Control-Allow-Origin": "*" } });
  const newUser = (route) => reply(route, 200, { token: `user-${++users}` });
  // Everything that is not a page of this site is answered here and never leaves the machine.
  await page.route((url) => url.origin !== SITE, async (route) => {
    const request = route.request();
    if (request.method() === "OPTIONS")
      return route.fulfill({
        status: 204,
        headers: {
          "Access-Control-Allow-Origin": "*",
          "Access-Control-Allow-Headers": "authorization, content-type",
          "Access-Control-Allow-Methods": "*",
        },
      });
    const path = new URL(request.url()).pathname;
    if (path === "/api/eval/token") return answerDemo ? answerDemo(route, newUser, reply) : newUser(route);
    if (path === "/api/auth/login" || path === "/api/auth/signup") return newUser(route);
    if (path === "/api/auth/logout") return reply(route, 200, {});
    if (path === "/api/cart") return reply(route, 200, cart);
    if (path === "/api/chat") {
      const events = await answerChat(request.postDataJSON());
      return route.fulfill({
        headers: { "Access-Control-Allow-Origin": "*", "Content-Type": "text/event-stream" },
        body: events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join(""),
      });
    }
    return reply(route, 404, { error: { message: `No answer for ${path}` } });
  });
  await page.goto(SITE);
  return page;
}

export const demoButton = (page) => page.getByRole("button", { name: "Try the demo" });
export const button = (page, name) => page.getByRole("button", { name, exact: true });

export async function startDemo(page) {
  await demoButton(page).click(); // waits until the button is there and enabled
  await page.waitForURL("**/chat");
  await page.getByText("You're trying Genie as a sample user").waitFor();
}
