// Drives the built site in Chrome with made-up API answers, so no server or model is used.
// Run `npm run build` first. Needs Google Chrome.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { after, before, test } from "node:test";
import { chromium } from "playwright-core";

const PORT = 3199;
const SITE = `http://localhost:${PORT}`;
const EMPTY_CART = {
  restaurant: null, items: [], total: 0, eta_minutes: null, over_budget_by: 0,
  delivery_address: "", extra_allergens: [], stricter_diet: null,
};
let server, browser;

before(async () => {
  server = spawn(process.execPath, ["node_modules/next/dist/bin/next", "start", "-p", PORT]);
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

/** Opens the home page. `answerDemo` can replace the answer to "Try the demo". */
async function openHome(t, { answerDemo, width = 375 } = {}) {
  const context = await browser.newContext({ viewport: { width, height: 800 } });
  t.after(() => context.close());
  const page = await context.newPage();
  page.setDefaultTimeout(5_000);
  let users = 0;
  const reply = (route, status, body) =>
    route.fulfill({ status, json: body, headers: { "Access-Control-Allow-Origin": "*" } });
  const newUser = (route) => reply(route, 200, { token: `user-${++users}` });
  // Everything that is not a page of this site is answered here and never leaves the machine.
  await page.route((url) => url.origin !== SITE, (route) => {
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
    if (path === "/api/auth/login") return newUser(route);
    if (path === "/api/auth/logout") return reply(route, 200, {});
    if (path === "/api/cart") return reply(route, 200, EMPTY_CART);
    if (path === "/api/chat") {
      const events = [{ type: "session", session_id: "s1" }, { type: "done", text: "Hello from Genie", failed: false }];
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

const demoButton = (page) => page.getByRole("button", { name: "Try the demo" });
const button = (page, name) => page.getByRole("button", { name, exact: true });

async function startDemo(page) {
  await demoButton(page).click(); // waits until the button is there and enabled
  await page.waitForURL("**/chat");
  await page.getByText("You're trying Genie as a sample user").waitFor();
}

for (const width of [320, 375, 768, 1280])
  test(`demo, exit, home, demo again (${width}px)`, async (t) => {
    const page = await openHome(t, { width });
    for (let round = 0; round < 3; round++) {
      await startDemo(page);
      await page.getByText("Demo", { exact: true }).waitFor();
      await page.getByRole("link", { name: "Create an account" }).waitFor();
      assert.equal(await button(page, "Log out").count(), 0);
      const logo = await page.getByRole("link", { name: "Twiggy Genie" }).boundingBox();
      const exit = await button(page, "Exit demo").boundingBox();
      assert.ok(exit.y < logo.y + logo.height, "Exit demo is not in the same row as the logo");
      await button(page, "Exit demo").click();
      await page.waitForURL(`${SITE}/`);
      await demoButton(page).waitFor();
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "scrolls sideways");
    }
  });

test("the button is ready again after the logo and the back button", async (t) => {
  const page = await openHome(t);
  await startDemo(page);
  await page.getByRole("link", { name: "Twiggy Genie" }).click();
  await page.waitForURL(`${SITE}/`);
  assert.ok(await demoButton(page).isEnabled());
  await startDemo(page);
  await page.goBack();
  await page.waitForURL(`${SITE}/`);
  assert.ok(await demoButton(page).isEnabled());
});

test("a new demo does not show the chat of the one before", async (t) => {
  const page = await openHome(t);
  await startDemo(page);
  await page.getByLabel("Message").fill("hi");
  await page.getByLabel("Message").press("Enter");
  await page.getByText("Hello from Genie").waitFor();
  await page.getByRole("link", { name: "Twiggy Genie" }).click();
  await startDemo(page);
  await page.getByText("What do you feel like eating?").waitFor();
  assert.equal(await page.getByText("Hello from Genie").count(), 0);
});

test("a demo that takes over 15 seconds says so and can be tried again", async (t) => {
  let calls = 0;
  const page = await openHome(t, {
    answerDemo: (route, newUser) => (++calls === 1 ? undefined : newUser(route)), // no answer at first
  });
  await page.clock.install();
  await demoButton(page).click();
  await button(page, "Opening the kitchen…").waitFor();
  await page.clock.runFor(14_000);
  assert.equal(await page.getByText("taking too long").count(), 0);
  await page.clock.runFor(1_500);
  await page.getByText("taking too long").waitFor();
  await startDemo(page);
});

test("a demo that fails shows the reason and can be tried again", async (t) => {
  let calls = 0;
  const page = await openHome(t, {
    answerDemo: (route, newUser, reply) =>
      ++calls === 1 ? reply(route, 500, { error: { message: "The kitchen caught fire." } }) : newUser(route),
  });
  await demoButton(page).click();
  await page.getByText("The kitchen caught fire.").waitFor();
  await startDemo(page);
});

test("a real account sees Log out and goes to the login page", async (t) => {
  const page = await openHome(t);
  await startDemo(page); // a demo first, to check that nothing of it stays
  await button(page, "Exit demo").click();
  await page.getByRole("link", { name: "Log in" }).click();
  await page.getByLabel("Email").fill("a@example.com");
  await page.getByLabel("Password").fill("password");
  await page.locator("form").getByRole("button", { name: "Log in" }).click();
  await page.waitForURL("**/chat");
  await button(page, "Log out").waitFor();
  assert.equal(await page.getByText("Demo", { exact: true }).count(), 0);
  assert.equal(await page.getByText("sample user").count(), 0);
  await button(page, "Log out").click();
  await page.waitForURL("**/login");
});
