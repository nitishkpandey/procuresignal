import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";

const root = resolve(__dirname, "../..");
const article = "Demo supplier factory disruption";
const supplier = "Demo Components Europe GmbH";
const note = "Review approved by the procurement owner.";

test("procurement owner follows a disruption from feed to recorded approval", async ({ page }) => {
  const email = `buyer+${randomUUID()}@example.org`;

  await test.step("Register and restore the owner session", async () => {
    await page.goto("/");
    await page.getByRole("button", { name: "Need an account? Create one" }).click();
    await page.getByLabel("Company email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(randomUUID());
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByRole("heading", { name: "Signal Feed" })).toBeVisible();

    execFileSync("docker", [
      "compose", "--env-file", "/dev/null", "-f", "docker-compose.yml",
      "exec", "-T", "-e", "DEMO_SEED_ALLOWED=1",
      "api", "python", "-m", "procuresignal.demo", "--confirm-demo-data", "--email", email,
    ], { cwd: root, timeout: 20_000, stdio: "inherit" });

    const refresh = page.waitForResponse(
      response => response.url().endsWith("/api/auth/refresh") && response.ok(),
    );
    await page.reload();
    await refresh;
    await expect(page.getByText(article, { exact: true })).toBeVisible();
  });

  await test.step("Search the seeded disruption", async () => {
    await page.getByRole("link", { name: "Search", exact: true }).click();
    await page.getByRole("searchbox", { name: "Search articles" }).fill("factory disruption");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await expect(page.getByText(article, { exact: true })).toBeVisible();
  });

  await test.step("Watch the supplier and see the notification", async () => {
    await page.getByRole("link", { name: "Watchlists" }).click();
    await page.getByLabel("New watchlist name").fill("Critical suppliers");
    await page.getByRole("button", { name: "Create", exact: true }).click();
    await page.getByLabel("Find a supplier to watch").fill("Demo Components");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await page.getByRole("listitem").filter({ hasText: supplier }).getByRole("button", {
      name: "Watch", exact: true,
    }).click();
    await expect(page.getByRole("button", { name: `Stop watching ${supplier}` })).toBeVisible();

    const start = page.waitForResponse(
      response => response.request().method() === "POST" && response.url().includes("/api/analyses"),
    );
    await page.getByRole("button", { name: `Analyse ${supplier}` }).click();
    expect((await start).status()).toBe(503);

    await page.getByRole("button", { name: /notifications/i }).click();
    await expect(page.getByText(article, { exact: true })).toBeVisible();
  });

  await test.step("Inspect evidence and persist the human decision", async () => {
    await page.getByRole("link", { name: "Analyses" }).click();
    await expect(page.getByRole("heading", { name: "Qualify a second source" })).toBeVisible();
    await expect(page.getByText("demo-factory-disruption", { exact: true })).toBeVisible();
    await expect(page.getByText("proposed", { exact: true })).toBeVisible();
    await page.getByLabel("Decision note").fill(note);
    await page.getByRole("button", { name: "Approve", exact: true }).click();
    await expect(page.getByText("approved", { exact: true })).toBeVisible();

    await page.reload();
    await expect(page.getByText("approved", { exact: true })).toBeVisible();
    await expect(page.getByText(note, { exact: false })).toBeVisible();
    await expect(page.getByRole("button", { name: "Approve", exact: true })).toHaveCount(0);
  });

  await test.step("End the session across reloads", async () => {
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByRole("button", { name: "Need an account? Create one" })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("button", { name: "Need an account? Create one" })).toBeVisible();
  });
});
