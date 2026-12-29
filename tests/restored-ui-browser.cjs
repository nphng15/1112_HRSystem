const { chromium } = require("playwright");
const assert = require("node:assert/strict");

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN });
  try {
    const p = await browser.newPage({ viewport: { width: 390, height: 844 } });
    p.setDefaultTimeout(4000);
    let runs = 0;
    const fixtures = {
      "/interviews": [{session_id:"s", candidate_id:"c", status:"completed", s_final:0.7, alpha:0.6, beta:0.4, delta_pct:17.25}],
      "/jobs": [{job_id:"j", title:"QA"}],
      "/candidates": [{candidate_id:"c", full_name:"An", s_cv_final:0.8, ranker_name:"neural"}],
      "/status": {ok:true, services:[], counts:{}, sessions_ram:7},
      "/test/modules": {modules:["skills"]},
    };
    await p.route("**/health", r => r.fulfill({json:{ok:true}}));
    await p.route("**/api/v1/**", r => {
      const path = new URL(r.request().url()).pathname.slice("/api/v1".length);
      const json = path === "/test/skills" ? {ok:++runs !== 9, output:runs} : fixtures[path] ?? {role:"admin"};
      return r.fulfill({json});
    });
    const go = path => p.goto("http://127.0.0.1:3381" + path, {waitUntil:"networkidle"});
    const failures = [];
    for (const [path, check] of Object.entries({
      "/": async () => {
        await p.locator("main summary").click();
        const text = await p.locator("main details").innerText();
        for (const v of ["α", "0.6", "β", "0.4", "17.25%"]) assert.ok(text.includes(v), v);
      },
      "/interviews": async () => {
        await p.getByRole("button", {name:"Tạo phiên phỏng vấn"}).first().click();
        const levels = p.locator("select").filter({has:p.locator('option[value="entry"]')});
        assert.deepEqual(await levels.locator("option").evaluateAll(opts => opts.map(o => [o.value, o.text])), [
          ["entry", "Entry"], ["mid", "Mid"],
          ["senior", "Senior"], ["lead", "Lead"],
        ]);
        assert.equal(await levels.inputValue(), "mid");
        assert.match(await p.locator('option[value="c"]').innerText(), /0\.800.*Neural Ranker/i);
        for (const level of ["entry", "mid", "senior", "lead"]) {
          if (level !== "entry") await p.getByRole("button", {name:"Tạo phiên phỏng vấn"}).first().click();
          await levels.selectOption(level);
          const [request] = await Promise.all([
            p.waitForRequest("**/api/v1/interview/start"),
            p.getByRole("button", {name:"Tạo phiên và liên kết"}).click(),
          ]);
          assert.equal(request.postDataJSON().seniority, level);
          await levels.waitFor({state:"hidden"});
        }
      },
      "/status": async () => assert.match(await p.locator("main").innerText(), /RAM\s*:?\s*7/),
      "/test": async () => {
        for (let i=0; i<9; i++) {
          await p.getByRole("button", {name:"Chạy thử", exact:true}).click();
          await p.locator("pre").filter({hasText:String(i+1)}).waitFor();
        }
        const rows = p.getByRole("list", {name:"Lịch sử chạy thử"}).getByRole("listitem");
        assert.equal(await rows.count(), 8);
        assert.match(await rows.first().innerText(), /Lỗi/);
        assert.match(await rows.last().innerText(), /Thành công/);
      },
    })) {
      await go(path);
      try {
        await check();
        assert.ok(await p.locator("main").evaluate(m => m.scrollWidth <= m.clientWidth));
      } catch (e) { failures.push([path, e.message.slice(0,150)]); }
    }
    assert.deepEqual(failures, []);
    console.log("PASS: weights, discrepancy, ranker, seniority labels and payloads, RAM, 8 recent runs");
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
