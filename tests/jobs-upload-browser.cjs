// Run with Playwright installed and Next.js listening on 127.0.0.1:3381.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN });
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(15000);
    await page.route("**/health", route => route.fulfill({ json: { ok: true } }));
    await page.route("**/api/v1/**", route => {
      const url = route.request().url();
      if (url.endsWith("/jobs")) return route.fulfill({ json: [{ job_id: "j1", title: "Data Engineer", status: "open", alpha_weight: 0.6, beta_weight: 0.4 }] });
      if (url.includes("/resumes/bulk")) return route.fulfill({ json: { uploaded: 1, failed: 0, results: [{ file: "b.txt", ok: true }] } });
      if (url.endsWith("/resumes")) return route.fulfill({ status: 201, json: { candidate_id: "c1", resume_id: "r1234567890" } });
      if (url.includes("/ranker/config")) return route.fulfill({ json: { ranker: "greedy", available: true, rankers: [] } });
      return route.fulfill({ json: { results: [] } });
    });
    await page.goto("http://127.0.0.1:3381/jobs", { timeout: 60000 });
    await page.getByRole("heading", { name: "Data Engineer" }).waitFor();
    const file = name => ({ name, mimeType: "text/plain", buffer: Buffer.from("cv") });
    for (const [input, name, message] of [[0, "a.txt", /Đã thêm CV a\.txt/], [1, "b.txt", /Đã thêm 1\/1 CV/]]) {
      const refreshed = page.waitForResponse(r => r.url().includes("/resumes"));
      await page.locator("input[type=file]").nth(input).setInputFiles(file(name));
      await refreshed;
      await page.waitForTimeout(500);
      assert.equal(await page.getByText(message).count(), 1, "the result must stay visible after the list reloads");
    }
    console.log("PASS: single and bulk upload messages stay visible");
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
