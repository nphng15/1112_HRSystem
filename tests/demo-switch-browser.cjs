// Real backend với HR_DEMO=1, HR_LLM_PROVIDER=rule, DB có một phiên đang mở; Next.js ở 127.0.0.1:3381.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN });
  const base = "http://127.0.0.1:3381";
  try {
    const page = await browser.newPage({ viewport: { width: 1360, height: 850 } });
    page.setDefaultTimeout(20000);
    page.on("pageerror", e => { console.error(e.message); process.exitCode = 1; });
    const bar = page.getByRole("group", { name: "Chế độ demo" });
    const role = name => bar.getByRole("button", { name, exact: true });
    const active = name => bar.locator('[aria-pressed="true"]', { hasText: name }).waitFor();
    const shot = name => process.env.SHOT_DIR && page.screenshot({ path: `${process.env.SHOT_DIR}/${name}.png` });

    await page.goto(`${base}/login`, { timeout: 60000 });
    await role("Quản trị viên").click();
    await page.waitForURL("**/interviews");
    await active("Quản trị viên");
    await page.getByRole("link", { name: "Cấu hình mô hình" }).click();
    await page.waitForURL("**/settings");
    await shot("demo-admin");

    await role("HR").click();
    await active("HR");
    await page.getByText("Trang này chỉ dành cho quản trị viên.").waitFor();
    assert.equal(await page.getByRole("link", { name: "Cấu hình mô hình" }).count(), 0);
    await shot("demo-hr");

    await role("Ứng viên").click();
    await page.waitForURL("**/phong-van/*");
    await active("Ứng viên");
    const agree = page.getByRole("button", { name: /Đồng ý và thử camera, micro|^Tiếp tục$/ });
    await agree.waitFor();
    const box = await agree.boundingBox();
    assert.ok(box.y + box.height <= 850, "the bar must not push the controls off the screen");
    assert.equal((await page.request.get(`${base}/api/v1/jobs`)).status(), 401);
    await shot("demo-candidate");

    await role("HR").click();
    await page.waitForURL("**/interviews");
    await active("HR");
    console.log("PASS: demo switch between Admin, HR and candidate");
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
