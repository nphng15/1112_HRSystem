const { chromium } = require("playwright");
const assert = require("node:assert/strict");

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN });
  try {
    const p = await browser.newPage();
    p.setDefaultTimeout(5000);
    const job = {job_id:"a", title:"QA", status:"open", alpha_weight:0.5, beta_weight:0.5};
    await p.route("**/health", r => r.fulfill({json:{ok:true}}));
    await p.route("**/api/v1/**", r => {
      const req = r.request(), url = new URL(req.url());
      const path = url.pathname.slice("/api/v1".length);
      if (path === "/jobs/a/status" && req.method() === "PATCH") job.status = req.postDataJSON().status;
      const status = url.searchParams.get("status");
      const fixtures = {
        "/jobs": !status || job.status === status ? [job] : [],
        "/jobs/a/status": job, "/interviews": [], "/candidates": [],
        "/screening/a": {results:[{rank:1, full_name:"Test Candidate", resume_id:"r", s_cv_final:0.81}]},
        "/ranker/config": {ranker:"greedy", rankers:[]},
      };
      return r.fulfill({json:fixtures[path] ?? {role:"hr"}});
    });
    const go = path => p.goto("http://127.0.0.1:3381" + path, {waitUntil:"networkidle"});
    const button = name => p.getByRole("button", {name, exact:true});
    await go("/jobs");
    assert.equal(await p.title(), "HR System");
    await p.getByRole("link", {name:"HR System"}).waitFor();
    await button("Đóng tuyển dụng").click();
    await button("Hủy").click();
    assert.equal(job.status, "open");
    await button("Đóng tuyển dụng").click();
    await p.getByRole("dialog").getByRole("button", {name:"Đóng tuyển dụng"}).click();
    await button("Mở lại").waitFor();
    assert.equal(job.status, "closed");
    await go("/");
    assert.equal(await p.locator("dl dd").first().innerText(), "0");
    await go("/interviews");
    assert.ok(await button("Tạo phiên phỏng vấn").isDisabled());
    await go("/jobs");
    await button(/Đã đóng/).click();
    await p.getByText("Test Candidate").waitFor();
    assert.equal(await p.locator('input[type=file]').count(), 0);
    assert.equal(await button("Xếp hạng").count(), 0);
    assert.equal(await button(/Xếp hạng Top/).count(), 0);
    for (const width of [1366, 390, 320]) {
      await p.setViewportSize({width, height:800});
      assert.ok(await p.locator("main").evaluate(m => m.scrollWidth <= m.clientWidth));
    }
    await button("Mở lại").click();
    await button("Đóng tuyển dụng").waitFor();
    assert.equal(job.status, "open");
    assert.equal(await p.locator('input[type=file]').count(), 2);
    await button("Xếp hạng").waitFor();
    console.log("PASS: HR close, cancel, history, filters, mobile, reopen");
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
