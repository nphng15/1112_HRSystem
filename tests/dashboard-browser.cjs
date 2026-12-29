const {chromium} = require("playwright");
const assert = require("node:assert/strict");

(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROME_BIN});
  try {
    const p = await browser.newPage();
    await p.route("**/health", r => r.fulfill({json:{ok:true}}));
    await p.route("**/api/v1/**", r => {
      const path = new URL(r.request().url()).pathname;
      const session = {session_id:"abc", full_name:"Nguyễn Minh Anh", job_title:"Data Engineer",
        status:"completed", s_cv:0.85, s_interview:0.71, s_final:0.78, alpha:0.5, beta:0.5};
      return r.fulfill({json:path.endsWith("/interviews") ? [session] : path.endsWith("/jobs") ? [] : {role:"hr"}});
    });
    await p.goto("http://127.0.0.1:3381/");
    const row = p.getByRole("link", {name:/Nguyễn Minh Anh/});
    await row.waitFor({timeout:10000});
    for (const width of [1366, 390, 320]) {
      await p.setViewportSize({width, height:800});
      for (const value of ["0.850","0.710","0.780"]) {
        assert.ok(await row.getByText(value, {exact:true}).isVisible(), `Missing score ${value} at ${width}`);
      }
      assert.ok(await p.locator("main").evaluate(m => m.scrollWidth <= m.clientWidth), `Overflow at ${width}`);
    }
    console.log("PASS: CV, interview and final scores visible on desktop and mobile");
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode=1; });
