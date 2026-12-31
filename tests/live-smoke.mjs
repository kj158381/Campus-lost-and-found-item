import { chromium } from "playwright";
import assert from "node:assert/strict";

const base = (process.env.BASE_URL || "https://campus-lost-and-found-item-k16k.onrender.com").replace(/\/$/, "");
const browser = await chromium.launch({ headless: true });
const page = await browser.newPage();
const failures = [];
const check = async (name, fn) => {
  try {
    await fn();
    console.log("PASS", name);
  } catch (error) {
    failures.push({ name, error: error.message });
    console.error("FAIL", name, error.message);
  }
};

try {
  await check("database health endpoint", async () => {
    const response = await page.request.get(base + "/healthz");
    assert.equal(response.status(), 200);
    const body = await response.json();
    assert.equal(body.status, "ok");
    assert.equal(body.database, "connected");
  });

  await check("login page renders", async () => {
    const response = await page.goto(base + "/login", { waitUntil: "domcontentloaded" });
    assert.equal(response.status(), 200);
    await page.locator('input[name="email"]').waitFor();
    await page.locator('input[name="password"]').waitFor();
  });

  await check("registration page renders", async () => {
    const response = await page.goto(base + "/register", { waitUntil: "domcontentloaded" });
    assert.equal(response.status(), 200);
    await page.locator('input[name="email"]').waitFor();
    await page.locator('input[name="password"]').waitFor();
  });

  for (const path of ["/dashboard", "/items", "/my-items", "/saved", "/rewards", "/verification", "/chat", "/notifications", "/admin"]) {
    await check(`unauthenticated access is protected: ${path}`, async () => {
      const response = await page.request.get(base + path, { maxRedirects: 0 });
      assert.ok([302, 303, 401, 403].includes(response.status()), `Unexpected status ${response.status()}`);
      if ([302, 303].includes(response.status())) {
        assert.match(response.headers().location || "", /login/);
      }
    });
  }

  await check("service worker is served", async () => {
    const response = await page.request.get(base + "/service-worker.js");
    assert.equal(response.status(), 200);
    assert.match(response.headers()["content-type"] || "", /javascript/);
  });

  await check("security headers are present", async () => {
    const response = await page.request.get(base + "/login");
    assert.equal(response.status(), 200);
    const headers = response.headers();
    assert.equal(headers["x-content-type-options"], "nosniff");
    assert.ok(headers["x-frame-options"]);
  });
} finally {
  await browser.close();
}

if (failures.length) {
  console.error(JSON.stringify(failures, null, 2));
  process.exit(1);
}
console.log("All read-only live browser smoke tests passed.");
