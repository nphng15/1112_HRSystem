// Run with Playwright installed and Next.js listening on 127.0.0.1:3381.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { execFileSync } = require("node:child_process");

const sample = process.env.SAMPLE_OUT || `${fs.mkdtempSync(`${require("node:os").tmpdir()}/video-`)}/answer.webm`;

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
    let opened = false, remaining = 120, starts = 0, skips = 0, expired = false, away = null;
    const asked = () => transcript.filter(t => t.speaker === "agent").length;
    let posts = 0, loads = 0, status = "active", failUpload = null, started = null, delay = 0;
    const transcript = [{ speaker: "agent", transcript_id: "q1", content: "First question?" }];
    const scores = { s_interview: 0.731, flagged: true, flag_type: "injection" };
    function answer(text) {
      const number = asked(), done = number === 3;
      transcript.push({ speaker: "candidate", transcript_id: `a${number}`, content: text, injection_flag: true,
        injection_reason: "matched injection pattern", scores: { s_interview: 0.731 } });
      if (done) status = "completed";
      else transcript.push({ speaker: "agent", transcript_id: `q${number + 1}`, content: `Question number ${number + 1}?` });
      opened = false;
      return { ...scores, text, done };
    }
    await page.route("**/health", route => route.fulfill({ json: { ok: true } }));
    await page.route("**/api/v1/**", async route => {
      const url = route.request().url();
      let json = { session: { mode: "video", status }, transcript, evaluations: [{ s_interview: 0.731 }], audit: [],
        signals: [{ transcript_id: "a1", silence_seconds: 12.4, away: 2, restarts: 1 }] };
      if (url.includes("/video?")) {
        posts++;
        if (failUpload) return route.fulfill(failUpload);
        if (delay) await new Promise(r => setTimeout(r, delay));
        const raw = route.request().postDataBuffer();
        fs.writeFileSync(sample, raw);
        const codecs = execFileSync("ffprobe", ["-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0", sample]).toString();
        assert.match(codecs, /vp8|vp9/);
        assert.match(codecs, /opus/);
        const query = new URL(url).searchParams;
        away = Number(query.get("away"));
        assert.equal(Number(query.get("question")), asked());
        json = answer(`Spoken answer ${asked()}`);
      } else if (url.includes("/skip?")) {
        skips++;
        json = answer("");
      } else if (url.endsWith("/open")) {
        opened = true;
        json = { content: transcript.at(-1).content, expired };
      } else if (/\/question\/\d+\/start$/.test(url)) {
        assert.ok(opened, "the clock must not start before the question is opened");
        starts++;
        json = { remaining };
      } else if (url.endsWith("/speech")) {
        return route.fulfill({ status: 503, json: { detail: "no voice" } });
      } else if (url.endsWith("/confidence")) {
        json = [confidence];
      } else if (url.endsWith("/candidate/tok")) {
        loads++;
        json = { contact_submitted: true, full_name: "Test Person", job_title: "Data Engineer", question: asked(), opened,
          transcript: opened || status === "completed" ? transcript : transcript.slice(0, -1) };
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
      for (const text of [/0\.731/, /Điểm/, /gắn cờ/i, /injection/i, /Inspector/i, /Báo cáo/i, /lệch/i]) {
        assert.equal(await page.getByText(text).count(), 0, `${text} is visible to the candidate ${when}`);
      }
    };

    // Every new interview is a video interview.
    await page.goto(base, { timeout: 60000 });
    await page.getByRole("button", { name: "Tạo phiên phỏng vấn" }).click();
    await button("Tạo phiên và liên kết").waitFor();
    assert.equal(await page.getByText("Hình thức phỏng vấn").count(), 0);
    await button("Tạo phiên và liên kết").click();
    const link = await page.getByLabel("Liên kết phỏng vấn").inputValue();
    assert.equal(started.mode, "video");
    await page.goto(link);

    // Nothing turns on before the candidate agrees, and typing or audio only is not offered.
    await button("Đồng ý và thử camera, micro").waitFor();
    await page.getByText(/ghi hình và thu âm từng câu trả lời/).waitFor();
    assert.equal(await page.evaluate(() => window.tracks.length), 0);
    for (const name of ["Bấm để nói", "Bỏ qua", "Thử micro", "Gửi trả lời"]) assert.equal(await button(name).count(), 0, name);
    await hidden("before answering");
    await button("Đồng ý và thử camera, micro").click();
    await button("Nói thử 5 giây").click();
    await page.getByRole("button", { name: /phỏng vấn$/ }).click();

    // The question stays hidden and nothing records until the candidate asks for it.
    await button("Bắt đầu câu 1").waitFor();
    assert.equal(await page.getByText("First question?").count(), 0);
    assert.equal(await live(), 0);
    await button("Bắt đầu câu 1").click();
    await page.getByText("First question?").waitFor();
    await page.getByText(/Đang ghi, còn 1:5\d/).waitFor();
    await page.getByText(/Không thể phát âm thanh/).waitFor();
    assert.equal(await page.evaluate(() => window.asked.audio.autoGainControl), false,
      "Chrome's automatic gain moves speech outside the level the voice model was trained on");
    if (process.env.SHOT_DIR) await page.screenshot({ path: `${process.env.SHOT_DIR}/recording.png` });
    await page.evaluate(() => window.dispatchEvent(new Event("blur")));
    await page.waitForTimeout(700);

    // A failed upload keeps the answer; there is no preview and no second take.
    failUpload = { status: 500, body: "Internal Server Error" };
    await button("Gửi câu trả lời").click();
    await page.getByText(/Vui lòng giữ trang này mở và gửi lại/).waitFor();
    await stopped();
    assert.equal(await button("Quay lại câu này").count(), 0);
    failUpload = null;
    delay = 1500;
    await button("Gửi lại").click();
    await page.getByText("Đang xử lý câu trả lời").waitFor();
    assert.equal(await button("Câu hỏi tiếp theo").count(), 0, "the next question is not ready yet");
    if (process.env.SHOT_DIR) await page.screenshot({ path: `${process.env.SHOT_DIR}/waiting.png` });
    delay = 0;

    // The next question waits for the candidate, without any score or alert.
    await button("Câu hỏi tiếp theo").waitFor();
    assert.equal(away, 1);
    assert.equal(await page.getByText("Question number 2?").count(), 0);
    await hidden("after an answer");
    if (process.env.SHOT_DIR) await page.screenshot({ path: `${process.env.SHOT_DIR}/next.png` });

    // A camera problem is found before the question is shown.
    await page.evaluate(() => { window.deny = true; });
    await button("Câu hỏi tiếp theo").click();
    await page.getByText(/Không thể bật camera/).waitFor();
    assert.equal(opened, false);
    await page.evaluate(() => { window.deny = false; });

    // Leaving stops the camera; coming back continues the same question.
    await button("Câu hỏi tiếp theo").click();
    await page.getByText(/Đang ghi/).waitFor();
    await page.evaluate(() => window.dispatchEvent(new Event("pagehide")));
    await stopped();
    await page.waitForTimeout(500);
    assert.equal(await live(), 0);
    assert.equal(posts, 2);
    await page.reload();
    await button("Đồng ý và thử camera, micro").click();
    await button("Nói thử 5 giây").click();
    await page.getByRole("button", { name: /phỏng vấn$/ }).click();
    await page.getByText("Câu 2 chưa hoàn tất").waitFor();
    await page.getByText("Question number 2?").waitFor();

    // Permission that arrives after leaving must not leave the camera on.
    await page.evaluate(() => { window.defer = true; window.release = null; });
    await button("Tiếp tục câu này").click();
    await page.waitForFunction(() => !!window.release);
    await page.evaluate(() => { window.dispatchEvent(new Event("pagehide")); window.defer = false; window.release(); });
    await stopped();

    // An answer that was already saved reloads the room.
    failUpload = { status: 409, json: { detail: "stale" } };
    await button("Tiếp tục câu này").click();
    await page.getByText(/Đang ghi/).waitFor();
    await page.waitForTimeout(700);
    const before = loads;
    await button("Gửi câu trả lời").click();
    await page.getByText(/Đã tải lại phiên/).waitFor();
    await page.waitForTimeout(300);
    assert.equal(loads, before + 1);
    // A broken file cannot be sent again, so it is recorded again.
    failUpload = { status: 422, json: { detail: "bad" } };
    await button("Tiếp tục câu này").click();
    await page.getByText(/Đang ghi/).waitFor();
    await page.waitForTimeout(700);
    await button("Gửi câu trả lời").click();
    await page.getByText(/Video bị lỗi/).waitFor();
    await hidden("after a reload");
    failUpload = null;

    // When time runs out the answer is sent by itself.
    remaining = 4;
    await button("Tiếp tục câu này").click();
    await page.getByText(/Đang ghi, còn 0:0/).waitFor();
    await button("Câu hỏi tiếp theo").waitFor();
    assert.equal(posts, 5);
    await page.getByText("Spoken answer 2").waitFor();

    // No time left at all: counted as no answer, nothing is recorded.
    expired = true;
    const started_ = starts;
    await button("Câu hỏi tiếp theo").click();
    await page.getByText(/Phỏng vấn hoàn tất. Cảm ơn bạn đã tham gia/).waitFor();
    await page.getByText("(Không có câu trả lời)").waitFor();
    assert.deepEqual([starts, skips, posts], [started_, 1, 5]);
    await stopped();
    await hidden("at the end");

    // HR sees the result in the report.
    await page.goto(`${base}/demo/report`);
    await page.getByText(/Độ tự tin.*Không có kết quả/).waitFor();
    const limits = page.getByText(/Câu trả lời dài thường bị chấm thấp hơn/);
    await limits.waitFor({ state: "hidden" });
    await page.getByText("Thông tin về độ tự tin").click();
    await limits.waitFor();
    await page.getByText(/Chưa xác minh liệu điểm cao hơn/).waitFor();
    await page.getByText("Thời gian trước khi nói: 12 giây · Rời cửa sổ phỏng vấn: 2 lần · Ghi lại: 1 lần").waitFor();
    await page.getByText("Không có câu trả lời.").waitFor();
    for (const [score, label] of [[0, "Thấp tương đối (0/3)"], [0.5, "Thấp tương đối (0,5/3)"], [1, "Thấp tương đối (1/3)"], [1.5, "Cao tương đối (1,5/3)"],
      [2, "Cao tương đối (2/3)"], [2.5, "Cao tương đối (2,5/3)"], [3, "Cao tương đối (3/3)"]]) {
      confidence = { transcript_id: "a1", status: "ready", score };
      await page.reload();
      await page.getByText(`${label} · Thử nghiệm`).waitFor();
    }
    console.log("PASS: consent, hidden question, automatic recording, retry, wait, resume, broken file, time limit, no answer, hidden scores, camera release, report");
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
