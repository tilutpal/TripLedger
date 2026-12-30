import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";

const button = (p, name) => p.getByRole("button", { name, exact: true });
const link = (p, name) => p.getByRole("link", { name, exact: true });
const select = (p, label) => p.getByLabel(label, { exact: true });
async function register(p, name) {
  const email = randomUUID() + "@example.com",
    password = randomUUID();
  await p.goto("/register");
  await select(p, "Name").fill(name);
  await select(p, "Email").fill(email);
  await select(p, "Password").fill(password);
  await button(p, "Create account").click();
  await expect(p.getByRole("heading", { name: "My trips" })).toBeVisible();
  return { email, password };
}
async function accessible(page) {
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  expect(
    violations.map((v) => [
      v.id,
      v.nodes.map((n) => [n.target, n.failureSummary]),
    ]),
  ).toEqual([]);
}
async function snapshot(p, file) {
  await p.evaluate(() => document.fonts.ready);
  await p.screenshot({ path: "../.local/" + file + ".png", fullPage: true });
  expect(
    await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
  ).toBe(true);
}
test("responsive landing and registration", async ({ page: p }) => {
  await p.goto("/");
  await expect(p.getByRole("heading", { level: 1 })).toBeVisible();
  await snapshot(p, "landing");
  await accessible(p);
  await p.setViewportSize({ width: 390, height: 844 });
  await snapshot(p, "mobile");
  await link(p, "Plan a trip").click();
  await expect(button(p, "Create account")).toBeVisible();
  await accessible(p);
});
test("profile, keyboard navigation and session renewal", async ({
  page: p,
}) => {
  const { email, password } = await register(p, "Ravi");
  await link(p, "Profile").click();
  await p.getByLabel("Display name").fill("Ravi Kumar");
  await button(p, "Update profile").click();
  await expect(p.getByText("Profile updated")).toBeVisible();
  await button(p, "Notifications").click();
  await expect(p.getByRole("dialog")).toBeVisible();
  await p.keyboard.press("Escape");
  await expect(p.getByRole("dialog")).toHaveCount(0);
  await button(p, "Log out").click();
  await link(p, "Log in").click();
  await select(p, "Email").fill(email);
  await select(p, "Password").fill(password);
  await p.keyboard.press("Enter");
  await expect(link(p, "Profile")).toBeVisible();
  await expect(p.getByText(/Create a trip or join/)).toBeVisible();
  await p.context().clearCookies({ name: "access" });
  expect((await p.context().cookies()).map((c) => c.name)).toEqual(["refresh"]);
  await p.reload();
  await link(p, "Profile").click();
  await expect(p.getByLabel("Display name")).toHaveValue("Ravi Kumar");
  await accessible(p);
  await button(p, "Log out").click();
  await link(p, "Join a trip").click();
  await select(p, "Email").fill(email);
  await select(p, "Password").fill(password);
  await button(p, "Log in").click();
  await expect(p.getByLabel("Private invitation code")).toBeVisible();
});
test("two travelers plan, split, converse, share, settle and export", async ({
  browser,
  page: a,
}) => {
  const b = await browser.newPage({ viewport: { width: 390, height: 844 } });
  await register(a, "Noor");
  await register(b, "Sam");
  await link(a, "New trip").click();
  for (const [label, value] of [
    ["Trip name", "Coastal escape"],
    ["Destinations", "Amalfi"],
    ["Start date", "2027-07-01"],
    ["End date", "2027-07-03"],
    ["Estimated budget", "3000"],
  ])
    await a.getByLabel(label).fill(value);
  await button(a, "Create trip").click();
  await button(a, "Invite").click();
  const token = await a.getByLabel("Invitation code").inputValue();
  await button(a, "Close").click();
  await link(b, "Join a trip").click();
  await b.getByLabel("Private invitation code").fill(token);
  await button(b, "Join group").click();
  await expect(b.getByText("2 travelers")).toBeVisible();
  await expect(a.getByText("2 travelers")).toBeVisible();
  await link(b, "Itinerary").click();
  await button(b, "Add activity").click();
  await b.getByLabel("Activity title").fill("Coast walk");
  await b.getByRole("combobox", { name: "Status" }).selectOption("Completed");
  await button(b, "Save activity").click();
  await expect(b.getByText("Coast walk")).toBeVisible();
  await snapshot(b, "itinerary");
  await link(a, "Itinerary").click();
  await expect(a.getByText("Coast walk")).toBeVisible();
  await link(a, "Expenses").click();
  for (const [title, method, values] of [
    ["Lunch", "equal"],
    ["Cab", "exact", ["4", "6"]],
    ["Tickets", "percentage", ["20", "80"]],
  ]) {
    await button(a, "Add expense").click();
    await a.getByLabel("Expense title").fill(title);
    await a.getByLabel("Amount (INR)").fill("10");
    await a.getByLabel("Split method").selectOption(method);
    if (values) {
      await a.getByLabel("Share for Noor").fill(values[0]);
      await a.getByLabel("Share for Sam").fill(values[1]);
    }
    if (title === "Lunch")
      await a
        .getByLabel("Receipt image", { exact: false })
        .setInputFiles("public/coast.png");
    await button(a, "Save expense").click();
    await expect(a.getByRole("heading", { name: title })).toBeVisible();
  }
  await expect(a.getByRole("link", { name: "Receipt" })).toBeVisible();
  await link(a, "Settlements").click();
  await expect(a.getByText(/Sam → Noor/)).toContainText("19.00");
  await snapshot(a, "balances");
  await accessible(a);
  a.once("dialog", (d) => d.accept());
  await button(a, "Record as settled").click();
  await expect(a.getByText("All settled.")).toBeVisible();
  await link(b, "Chat").click();
  await link(a, "Chat").click();
  for (const [from, to, text] of [
    [a, b, "Ready tomorrow?"],
    [b, a, "Yes, at nine"],
  ]) {
    await select(from, "Message").fill(text);
    await button(from, "Send").click();
    await expect(to.getByText(text)).toBeVisible();
  }
  await link(b, "Gallery").click();
  await button(b, "Upload memory").click();
  await b.getByLabel("Photo or video").setInputFiles("public/coast.png");
  await select(b, "Caption").fill("Turquoise bay");
  await button(b, "Share with group").click();
  await expect(b.getByText("Turquoise bay")).toBeVisible();
  await link(a, "Overview").click();
  await snapshot(a, "overview");
  a.once("dialog", (d) => d.accept());
  await button(a, "Complete trip").click();
  await link(a, "View report").click();
  await expect(a.getByText("1 photo · 0 videos")).toBeVisible();
  await expect(a.getByText(/Coast walk/)).toBeVisible();
  const download = a.waitForEvent("download");
  await link(a, "Download PDF").click();
  const report = await download;
  expect((await readFile(await report.path())).subarray(0, 4).toString()).toBe(
    "%PDF",
  );
  await link(a, "Overview").click();
  a.once("dialog", (d) => d.accept());
  await button(a, "Transfer ownership").click();
  await expect(button(a, "Leave trip")).toBeVisible();
  await link(b, "Overview").click();
  await expect(button(b, "Transfer ownership")).toBeVisible();
  a.once("dialog", (d) => d.accept());
  await button(a, "Leave trip").click();
  await expect(a.getByRole("heading", { name: "My trips" })).toBeVisible();
  await expect(b.getByText("1 traveler", { exact: true })).toBeVisible();
  await b.close();
});
