// Real backend: DB rỗng, HR_ADMIN_PASSWORD=admin-password, HR_LLM_PROVIDER=rule, cổng 8000; Next.js ở 127.0.0.1:3381.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN });
  const base = "http://127.0.0.1:3381";
  const user = async () => {
    const context = await browser.newContext({ permissions: ["clipboard-read", "clipboard-write"], acceptDownloads: true });
    const page = await context.newPage();
    page.setDefaultTimeout(20000);
    page.on("pageerror", e => { console.error(e.message); process.exitCode = 1; });
    page.on("dialog", d => d.accept());
    return page;
  };
  const login = async (page, name, password) => {
    await page.getByLabel("Tên đăng nhập").fill(name);
    await page.getByLabel("Mật khẩu").fill(password);
    await page.getByRole("button", { name: "Đăng nhập" }).click();
  };
  try {
    // Chưa đăng nhập: về trang đăng nhập, đăng nhập xong quay lại đúng trang.
    const admin = await user();
    await admin.goto(`${base}/users`, { timeout: 60000 });
    await admin.waitForURL("**/login?next=%2Fusers");
    assert.equal(await admin.getByText("Xếp hạng CV").count(), 0);
    await login(admin, "admin", "wrong-password");
    await admin.getByText("Tên đăng nhập hoặc mật khẩu không đúng.").waitFor();
    await login(admin, "admin", "admin-password");
    await admin.waitForURL(`${base}/users`);

    await admin.getByLabel("Tên đăng nhập mới").fill("lan");
    await admin.getByLabel("Mật khẩu (từ 8 ký tự)").fill("lan-password");
    await admin.getByRole("button", { name: "Tạo tài khoản" }).click();
    await admin.getByText("Đã tạo tài khoản lan").waitFor();

    // HR không thấy và không mở được trang quản trị. `next` không đưa sang web khác được.
    const hr = await user();
    await hr.goto(`${base}/login?next=//example.com/x`);
    await login(hr, "lan", "lan-password");
    await hr.getByText("lan · HR").waitFor();
    assert.equal(new URL(hr.url()).origin, base);
    for (const name of ["Tài khoản", "Cấu hình mô hình", "Trạng thái hệ thống", "Chạy thử từng bước"]) {
      assert.equal(await hr.getByRole("link", { name }).count(), 0, name);
    }
    await hr.goto(`${base}/settings`);
    await hr.getByText("Trang này chỉ dành cho quản trị viên.").waitFor();

    // HR chọn model cho lần xếp hạng của mình mà không đổi model mặc định.
    const make = (path, data) => hr.request.post(`${base}/api/v1${path}`, data);
    const job = (await (await make("/jobs", { data: { title: "Data Engineer", description: "Pipelines", required_skills: "Spark,SQL" } })).json()).job_id;
    await make("/resumes", { multipart: { job_id: job, full_name: "Test Person", email: "previous@example.org",
      file: { name: "cv.txt", mimeType: "text/plain", buffer: Buffer.from("Spark and SQL engineer") } } });
    await hr.goto(`${base}/jobs`);
    assert.equal(await hr.getByLabel("Chọn mô hình xếp hạng").inputValue(), "confit-v2");
    await hr.getByLabel("Chọn mô hình xếp hạng").selectOption("greedy");
    assert.equal(await hr.getByLabel("Chọn mô hình xếp hạng").inputValue(), "greedy");
    assert.equal((await (await hr.request.get(`${base}/api/v1/ranker/config`)).json()).ranker, "confit-v2");

    // Tạo phiên: link hiện ngay trong danh sách và sao chép được.
    await hr.goto(`${base}/interviews`);
    await hr.getByRole("button", { name: "Tạo phiên phỏng vấn" }).click();
    await hr.getByRole("button", { name: "Tạo phiên và liên kết" }).click();
    await hr.getByRole("button", { name: "Sao chép liên kết" }).click();
    await hr.getByRole("button", { name: "Đã sao chép" }).waitFor();
    const link = await hr.evaluate(() => navigator.clipboard.readText());
    assert.match(link, /^http:\/\/127\.0\.0\.1:3381\/phong-van\/[\w-]{43}$/);
    if (process.env.SHOT_DIR) await hr.screenshot({ path: `${process.env.SHOT_DIR}/link.png` });

    // Ứng viên mở link không cần tài khoản và không thấy phần của HR.
    const guest = await user();
    await guest.goto(link);
    await guest.getByText("Phỏng vấn: Data Engineer").waitFor();
    await guest.getByText("Test Person", { exact:true }).waitFor();
    assert.equal(await guest.getByRole("textbox").count(), 2);
    assert.equal(await guest.getByRole("button", { name: "Đồng ý và thử camera, micro" }).count(), 0);
    await guest.getByLabel("Email").fill("candidate@example.org");
    await guest.getByLabel("Số điện thoại").fill("0912 345 678");
    await guest.getByRole("button", { name:"Tiếp tục", exact:true }).click();
    await guest.getByRole("button", { name: "Đồng ý và thử camera, micro" }).waitFor();
    await guest.reload();
    await guest.getByRole("button", { name: "Đồng ý và thử camera, micro" }).waitFor();
    assert.equal(await guest.getByRole("textbox").count(), 0);
    await hr.reload();
    await hr.getByRole("link", {name:"previous@example.org"}).waitFor();
    await hr.getByRole("button", {name:"Dùng email mới"}).click();
    await hr.getByRole("link", {name:"candidate@example.org"}).waitFor();
    await hr.getByRole("link", {name:"0912345678"}).waitFor();
    assert.equal(await guest.getByRole("link").count(), 0);
    if (process.env.SHOT_DIR) await guest.screenshot({ path: `${process.env.SHOT_DIR}/candidate.png` });
    await guest.goto(`${base}/interviews`);
    await guest.waitForURL("**/login?next=%2Finterviews");

    // Link mới thay link cũ; thu hồi thì không vào được nữa.
    await hr.getByRole("button", { name: "Tạo liên kết mới" }).click();
    await hr.waitForFunction(old => document.querySelector('[aria-label="Liên kết phỏng vấn"]')?.value !== old, link);
    const renewed = await hr.getByLabel("Liên kết phỏng vấn").inputValue();
    await guest.goto(link);
    await guest.getByText("Liên kết phỏng vấn không đúng hoặc đã bị thu hồi.").waitFor();
    await guest.goto(renewed);
    await guest.getByText("Phỏng vấn: Data Engineer").waitFor();
    await hr.getByRole("button", { name: "Thu hồi" }).click();
    await hr.getByRole("button", { name: "Tạo liên kết", exact: true }).waitFor();
    await guest.reload();
    await guest.getByText("Liên kết phỏng vấn không đúng hoặc đã bị thu hồi.").waitFor();

    // Khóa tài khoản: HR bị đưa ra ngay ở request kế tiếp.
    await admin.getByRole("button", { name: "Khóa" }).click();
    await admin.getByText("Đã khóa tài khoản lan.").waitFor();
    if (process.env.SHOT_DIR) await admin.screenshot({ path: `${process.env.SHOT_DIR}/users.png` });
    await hr.goto(`${base}/jobs`);
    await hr.waitForURL("**/login?next=%2Fjobs");

    await admin.getByRole("button", { name: "Đăng xuất" }).click();
    await admin.waitForURL("**/login");
    assert.equal((await admin.request.get(`${base}/api/v1/jobs`)).status(), 401);
    console.log("PASS: login, roles, accounts, per-run ranker, candidate link, renew, revoke, block, logout");
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
