// Drives the built site in Chrome with made-up API answers, so no server or model is used.
// Run `npm run build` first. Needs Google Chrome.
import assert from "node:assert/strict";
import { test } from "node:test";
import { button, demoButton, openHome, startDemo, startSite } from "./site.mjs";

const SITE = startSite(3199);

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
