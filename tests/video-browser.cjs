// Run with Playwright installed and Next.js listening on 127.0.0.1:3381.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { execFileSync } = require("node:child_process");

let confidence = { transcript_id: "a1", status: "unavailable", score: null };

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_BIN,
    args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
  });
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(15000);
    page.on("pageerror", e => { console.error(e.message); process.exitCode = 1; });
    let posts = 0, loads = 0, status = "active", failUpload = null, started = null;
    const transcript = [{ speaker: "agent", transcript_id: "q1", content: "First question?" }];
    const scores = { s_interview: 0.731, flagged: true, flag_type: "injection" };
    await page.route("**/health", route => route.fulfill({ json: { ok: true } }));
    await page.route("**/api/v1/**", async route => {
      const url = route.request().url();
      let json = { session: { mode: "video", status }, transcript, evaluations: [{ s_interview: 0.731 }], audit: [] };
      if (url.includes("/video?")) {
        posts++;
        if (failUpload) return route.fulfill(failUpload);
        const raw = route.request().postDataBuffer();
        const codecs = execFileSync("ffprobe", ["-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0", "-"], { input: raw }).toString();
        assert.match(codecs, /vp8|vp9/);
        assert.match(codecs, /opus/);
        if (process.env.SAMPLE_OUT) fs.writeFileSync(process.env.SAMPLE_OUT, raw);
        const asked = Number(new URL(url).searchParams.get("question"));
        assert.equal(asked, transcript.filter(t => t.speaker === "agent").length);
        const text = `Spoken answer ${asked}`;
        transcript.push({ speaker: "candidate", transcript_id: `a${asked}`, content: text, injection_flag: true,
          injection_reason: "matched injection pattern", scores: { s_interview: 0.731 } });
        const done = asked === 2;
        if (done) status = "completed";
        else transcript.push({ speaker: "agent", transcript_id: "q2", content: "Second question?" });
        json = { text, answer_result: { ...scores, done, next_question: done ? null : "Second question?" } };
      } else if (url.endsWith("/confidence")) {
        json = [confidence];
      } else if (url.endsWith("/candidate/tok")) {
        loads++;
        json = { full_name: "Test Person", job_title: "Data Engineer", transcript };
      } else if (url.endsWith("/interview/start")) {
        started = route.request().postDataJSON();
        json = { session_id: "demo", first_question: "First question?", link: { token: "tok" } };
      } else if (/\/fus/.test(url)) {
        if (route.request().method() === "GET") return route.fulfill({ status: 404, json: {} });
        json = { fusion: { is_discrepancy_flag: true, delta_pct: 60 } };
      } else if (/\/jobs/.test(url)) {
        json = [{ job_id: "j1", title: "Data Engineer" }];
      } else if (/\/candidates/.test(url)) {
        json = [{ candidate_id: "c1", full_name: "Test Person" }];
      } else if (/\/interview(s|\/sessions|\/list)?(\?|$)/.test(url)) {
        json = started ? [{ session_id: "demo", candidate_id: "c1", full_name: "Test Person", mode: "video", status,
          link_token: "tok", link_expires_at: "2099-01-01 00:00:00" }] : [];
      }
      await route.fulfill({ json });
    });
    await page.addInitScript(() => {
      const get = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
      window.tracks = [];
      navigator.mediaDevices.getUserMedia = async opts => {
        window.asked = opts;
        if (window.deny) throw new DOMException("denied", "NotAllowedError");
        const s = await get(opts);
        window.tracks.push(...s.getTracks());
        if (window.defer) await new Promise(r => window.release = r);
        return s;
      };
    });
    const base = "http://127.0.0.1:3381/interviews";
    const button = name => page.getByRole("button", { name, exact: true });
    const live = () => page.evaluate(() => window.tracks.filter(t => t.readyState === "live").length);
    const stopped = () => page.waitForFunction(() => window.tracks.length && window.tracks.every(t => t.readyState === "ended"));
    const hidden = async when => {
      for (const text of [/0\.731/, /S_Int/, /BỊ CHẶN/, /injection/i, /Inspector/i, /Báo cáo/i, /LỆCH PHA/]) {
        assert.equal(await page.getByText(text).count(), 0, `${text} is visible to the candidate ${when}`);
      }
    };

    // Every new interview is a video interview.
    await page.goto(base, { timeout: 60000 });
    await page.getByRole("button", { name: /Khởi tạo Phiên/ }).first().click();
    await button("Tạo phiên và link").waitFor();
    assert.equal(await page.getByText("Hình thức phỏng vấn").count(), 0);
    await button("Tạo phiên và link").click();
    const link = await page.getByLabel("Link phỏng vấn").inputValue();
    assert.equal(started.mode, "video");
    await page.goto(link);

    // Nothing turns on before the candidate agrees, and typing or audio only is not offered.
    await button("Đồng ý và thử camera, micro").waitFor();
    await page.getByText(/ghi hình và ghi tiếng từng câu trả lời/).waitFor();
    assert.equal(await page.evaluate(() => window.tracks.length), 0);
    for (const name of ["Bấm để nói", "Bỏ qua", "Thử micro", "Gửi trả lời"]) assert.equal(await button(name).count(), 0, name);
    await hidden("before answering");
    await button("Đồng ý và thử camera, micro").click();
    await button("Nói thử 5 giây").click();
    await page.getByRole("button", { name: /phỏng vấn$/ }).click();

    // Question 1: camera opens by itself, retake, failed upload keeps the clip.
    await button("Bắt đầu ghi hình").waitFor();
    assert.equal(await page.evaluate(() => window.asked.audio.autoGainControl), false,
      "Chrome's automatic gain moves speech outside the level the voice model was trained on");
    await button("Bắt đầu ghi hình").click();
    await page.getByText(/Đang ghi: 1 s/).waitFor();
    await button("Dừng ghi hình").click();
    await button("Gửi câu trả lời").waitFor();
    await stopped();
    await button("Quay lại câu này").click();
    await button("Bắt đầu ghi hình").click();
    await page.getByText(/Đang ghi: 1 s/).waitFor();
    await button("Dừng ghi hình").click();
    assert.equal(posts, 0);
    failUpload = { status: 500, body: "Internal Server Error" };
    await button("Gửi câu trả lời").click();
    await page.getByText(/Video vẫn được giữ/).waitFor();
    failUpload = null;
    await button("Gửi câu trả lời").click();

    // Question 2 follows without any score or alert.
    await page.getByText("Spoken answer 1").waitFor();
    await page.getByText("Second question?").waitFor();
    await button("Bắt đầu ghi hình").waitFor();
    await hidden("after an answer");

    // Leaving stops the camera and does not reopen it.
    await page.evaluate(() => window.dispatchEvent(new Event("pagehide")));
    await stopped();
    await page.waitForTimeout(500);
    assert.equal(await live(), 0);
    await page.evaluate(() => { window.deny = true; });
    await button("Mở lại camera").click();
    await page.getByText(/Không thể bật camera/).waitFor();
    await page.evaluate(() => { window.deny = false; });
    await button("Mở lại camera").click();
    await button("Bắt đầu ghi hình").click();
    await page.getByText(/Đang ghi: 1 s/).waitFor();
    await button("Dừng ghi hình").click();
    failUpload = { status: 409, json: { detail: "stale" } };
    const before = loads;
    await button("Gửi câu trả lời").click();
    await page.getByText(/đã được lưu trước đó/).waitFor();
    await page.waitForTimeout(300);
    assert.equal(loads, before + 1);
    await hidden("after a reload");
    failUpload = null;

    // Permission that arrives after leaving must not leave the camera on.
    await page.evaluate(() => { window.defer = true; window.release = null; });
    await button("Mở lại camera").click();
    await page.waitForFunction(() => !!window.release);
    await page.evaluate(() => { window.dispatchEvent(new Event("pagehide")); window.defer = false; window.release(); });
    await stopped();

    await button("Mở lại camera").click();
    await button("Thử lại thiết bị").click();
    await button("Quay lại phỏng vấn").click();
    await button("Bắt đầu ghi hình").click();
    await page.getByText(/Đang ghi: 1 s/).waitFor();
    await button("Dừng ghi hình").click();
    await button("Gửi câu trả lời").click();
    await page.getByText(/đã hoàn tất. Cảm ơn bạn/).waitFor();
    await stopped();
    await hidden("at the end");
    assert.equal(posts, 4);

    // HR sees the result in the report.
    await page.goto(`${base}/demo/report`);
    await page.getByText(/Độ tự tin.*Không có kết quả/).waitFor();
    await page.getByText(/Câu trả lời dài thường bị chấm thấp hơn/).waitFor();
    for (const [score, label] of [[0, "Thấp tương đối (0/3)"], [0.5, "Thấp tương đối (0,5/3)"], [1, "Thấp tương đối (1/3)"], [1.5, "Cao tương đối (1,5/3)"],
      [2, "Cao tương đối (2/3)"], [2.5, "Cao tương đối (2,5/3)"], [3, "Cao tương đối (3/3)"]]) {
      confidence = { transcript_id: "a1", status: "ready", score };
      await page.reload();
      await page.getByText(`${label} · chưa xác minh chiều nhãn`).waitFor();
    }
    console.log("PASS: default mode, consent, per-question recording, retake, retry, stale question, hidden scores, camera release, completion, report");
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });