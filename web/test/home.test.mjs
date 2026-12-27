// Tests what a visitor, a demo user and a real account see on the home, login and sign-up pages.
// Run `npm run build` first. Needs Google Chrome.
import assert from "node:assert/strict";
import { test } from "node:test";
import { button, demoButton, openHome, startDemo, startSite } from "./site.mjs";

const SITE = startSite(3197);
const link = (page, name) => page.getByRole("main").getByRole("link", { name, exact: true });
const logo = (page) => page.getByRole("link", { name: "Twiggy Genie" });
const at = (page, path) => page.waitForURL(SITE + path);

async function logIn(page) {
  await page.getByLabel("Email").fill("a@example.com");
  await page.getByLabel("Password").fill("password");
  await page.locator("form").getByRole("button", { name: "Log in" }).click();
  await at(page, "/chat");
  await button(page, "Log out").waitFor();
}

/** Fails if the page moves on or keeps reloading. Next.js may set the same URL again once or twice. */
async function staysAt(page, path) {
  await at(page, path);
  const moves = [];
  const note = (frame) => moves.push(frame.url());
  page.on("framenavigated", note);
  await page.waitForTimeout(400);
  page.off("framenavigated", note);
  assert.ok(moves.length < 3 && moves.every((url) => url === SITE + path), `still moving: ${moves}`);
  assert.equal(page.url(), SITE + path);
}

/** What the home page shows. Also checks that nothing else was visible while it loaded. */
async function homeShows(page, names, note) {
  await page.getByRole("main").getByText(names[0], { exact: true }).waitFor();
  const seen = await page.getByRole("main").locator("a, button").allInnerTexts();
  assert.deepEqual(seen, names);
  await page.getByText(note, { exact: true }).waitFor();
  assert.deepEqual(await page.evaluate(() => window.shown), names, "the wrong buttons flashed");
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "scrolls sideways");
}

/** Runs in the page: lists every home page button that was visible in any frame. */
function watchButtons() {
  window.shown = [];
  const look = () => {
    for (const item of document.querySelectorAll("main a, main button"))
      if (item.checkVisibility({ visibilityProperty: true }) && !window.shown.includes(item.innerText))
        window.shown.push(item.innerText);
    requestAnimationFrame(look);
  };
  look();
}

for (const width of [320, 375, 1280]) {
  test(`visitor (${width}px)`, async (t) => {
    const page = await openHome(t, { width, browserSetup: watchButtons });
    await homeShows(page, ["Try the demo", "Create an account"], "No sign-up needed. No real food is delivered.");
    await logo(page).click();
    await staysAt(page, "/");
    for (const path of ["/login", "/signup"]) {
      await page.goto(SITE + path);
      await page.getByLabel("Email").waitFor();
      await staysAt(page, path);
    }
    await page.goto(`${SITE}/chat`);
    await staysAt(page, "/login");
  });

  test(`real account (${width}px)`, async (t) => {
    const page = await openHome(t, { width, browserSetup: watchButtons });
    await page.getByRole("link", { name: "Log in" }).click();
    await logIn(page);
    await staysAt(page, "/chat");

    // Back skips the login page, because the chat took its place.
    await page.goBack();
    await staysAt(page, "/");
    await link(page, "Start ordering").waitFor();
    await page.reload();
    await homeShows(page, ["Start ordering"], "No real food is delivered.");
    await link(page, "Start ordering").click();
    await staysAt(page, "/chat");
    await logo(page).click();
    await staysAt(page, "/chat");

    for (const path of ["/login", "/signup"]) {
      await page.goto(SITE);
      await page.goto(SITE + path);
      await staysAt(page, "/chat");
      await page.goBack();
      await staysAt(page, "/");
    }

    await button(page, "Log out").click();
    await demoButton(page).waitFor();
    await staysAt(page, "/");
    await page.goForward();
    await staysAt(page, "/login"); // the chat needs a login again
    await logIn(page);
    await button(page, "Log out").click();
    await staysAt(page, "/login");
    await page.getByLabel("Email").waitFor();
  });

  test(`demo (${width}px)`, async (t) => {
    const page = await openHome(t, { width, browserSetup: watchButtons });
    await startDemo(page);
    await logo(page).click();
    await staysAt(page, "/chat");
    await page.goto(SITE);
    await homeShows(page, ["Continue the demo", "Create an account"], "No sign-up needed. No real food is delivered.");
    await link(page, "Continue the demo").click();
    await staysAt(page, "/chat");
    await page.goBack();
    await staysAt(page, "/");
    await link(page, "Create an account").click();
    await page.getByLabel("Email").waitFor();
    await staysAt(page, "/signup");
    await page.goto(`${SITE}/login`);
    await page.getByLabel("Email").waitFor();
    await staysAt(page, "/login");
    await button(page, "Exit demo").click();
    await demoButton(page).waitFor();
    await staysAt(page, "/");
    await page.goBack();
    await page.getByLabel("Email").waitFor();
    await staysAt(page, "/login");
  });
}

test("a demo user who signs up gets a real account", async (t) => {
  const page = await openHome(t);
  await startDemo(page);
  await page.getByRole("link", { name: "Create an account" }).click();
  await page.getByLabel("Email").fill("a@example.com");
  await page.getByLabel("Password").fill("password");
  await page.getByLabel("Name").fill("A");
  await button(page, "Create account").click();
  await button(page, "Log out").waitFor();
  await staysAt(page, "/chat");
  assert.equal(await page.getByText("sample user").count(), 0);
});
