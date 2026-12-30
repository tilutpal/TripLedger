import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { readdir, readFile } from "node:fs/promises";
import { resolve } from "node:path";

const button = (p, name) => p.getByRole("button", { name, exact: true });
const field = (p, label) => p.getByLabel(label, { exact: true });
async function mailCode(kind, email) {
  const root = resolve("../.local/browser");
  let result;
  await expect
    .poll(async () => {
      for (const file of (await readdir(root, { recursive: true })).filter(
        (name) => name.includes("-" + kind + "-") && name.endsWith(".eml"),
      )) {
        const text = await readFile(resolve(root, file), "utf8");
        if (text.includes("To: " + email)) {
          result = text.match(/^([A-Za-z0-9_-]{43})$/m)?.[1];
          return !!result;
        }
      }
      return false;
    })
    .toBe(true);
  return result;
}
test("verify email, change a password, recover and close the test account", async ({
  page: p,
}) => {
  const email = randomUUID() + "@example.com",
    password = randomUUID(),
    next = randomUUID(),
    recovered = randomUUID();
  await p.goto("/register");
  await field(p, "Name").fill("Sky");
  await field(p, "Email").fill(email);
  await field(p, "Password").fill(password);
  await button(p, "Create account").click();
  await p.getByRole("link", { name: "Profile" }).click();
  await button(p, "Send verification code").click();
  await field(p, "Verification code").fill(await mailCode("verify", email));
  await button(p, "Verify email").click();
  await expect(p.getByText("Verified", { exact: true })).toBeVisible();
  await field(p, "Current password").fill(password);
  await field(p, "New password").fill(next);
  await field(p, "Confirm new password").fill(next);
  await button(p, "Save password").click();
  await expect(p.getByText("Password changed", { exact: true })).toBeVisible();
  await button(p, "Log out").click();
  await p.getByRole("link", { name: "Log in" }).click();
  await p.getByText("Forgot password?").click();
  await expect(
    p.getByRole("heading", { name: "Reset password" }),
  ).toBeVisible();
  await field(p, "Email").fill(email);
  await button(p, "Request reset code").click();
  await expect(field(p, "Reset code")).toBeVisible();
  await field(p, "Reset code").fill(await mailCode("reset", email));
  await field(p, "New password").fill(recovered);
  await field(p, "Confirm new password").fill(recovered);
  await button(p, "Reset password").click();
  await field(p, "Email").fill(email);
  await field(p, "Password").fill(recovered);
  await button(p, "Log in").click();
  await p.getByRole("link", { name: "Profile" }).click();
  await button(p, "Close my account").click();
  const dialog = p.getByRole("dialog");
  await field(dialog, "Current password").fill(recovered);
  await dialog.getByRole("checkbox").check();
  await button(dialog, "Confirm account closure").click();
  await expect(p.getByRole("link", { name: "Get started" })).toBeVisible();
});
