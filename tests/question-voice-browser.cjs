// Run with Playwright installed and Next.js listening on 127.0.0.1:3381.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

/** Two seconds of a quiet tone. */
function tone() {
  const rate = 8000, n = rate * 2, b = Buffer.alloc(44 + n * 2);
  b.write("RIFF", 0); b.writeUInt32LE(36 + n * 2, 4); b.write("WAVEfmt ", 8);
  b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22);
  b.writeUInt32LE(rate, 24); b.writeUInt32LE(rate * 2, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34);
  b.write("data", 36); b.writeUInt32LE(n * 2, 40);
  for (let i = 0; i < n; i++) b.writeInt16LE(Math.round(2000 * Math.sin(i / 3)), 44 + i * 2);
  return b;
}

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_BIN,
    args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
  });
  async function room(mode, run) {
    const page = await browser.newPage();
    page.setDefaultTimeout(15000);
    const state = { read: [], starts: 0, fail: false };
    await page.route("**/health", route => route.fulfill({ json: { ok: true } }));
    await page.route("**/api/v1/**", route => {
      const url = route.request().url();
      const asked = url.match(/\/question\/(\d+)\/speech$/);
      if (asked) {
        state.read.push(Number(asked[1]));
        return state.fail ? route.fulfill({ status: 503, json: { detail: "no voice" } })
          : route.fulfill({ body: tone(), contentType: "audio/wav" });
      }
      if (url.includes("/video?")) {
        return route.fulfill({ json: { text: "Spoken answer", done: false } });
      }
      const opening = url.match(/\/question\/(\d+)\/open$/);
      if (opening) return route.fulfill({ json: { content: opening[1] === "1" ? "First question?" : "Second question?", expired: false } });
      if (url.endsWith("/start")) {
        state.starts++;
        return route.fulfill({ json: { remaining: 120 } });
      }
      if (url.endsWith("/candidate/demo")) {
        return route.fulfill({ json: { contact_submitted: true, full_name: "", job_title: "", question: 1, opened: false, transcript: [] } });
      }
      return route.fulfill({ json: { session: { mode, status: "active" }, evaluations: [], audit: [],
        transcript: [{ speaker: "agent", transcript_id: "q1", content: "First question?" }] } });
    });
    const button = name => page.getByRole("button", { name, exact: true });
    await page.goto(`http://127.0.0.1:3381/${mode === "video" ? "phong-van" : "interviews"}/demo`, { timeout: 60000 });
    await run({ page, button, state });
    await page.close();
  }
  try {
    await room("video", async ({ page, button, state }) => {
      await button("Đồng ý và thử camera, micro").click();
      await button("Nói thử 5 giây").click();
      assert.deepEqual(state.read, [], "the question must not play over the microphone check");
      await page.getByRole("button", { name: /phỏng vấn$/ }).click();

      // The interviewer's voice must never end up in the recording, nor use up the answer time.
      await button("Bắt đầu câu 1").click();
      await page.getByText("AI đang đọc câu hỏi").waitFor();
      assert.equal(state.starts, 0);
      assert.equal(await page.getByText(/Đang ghi/).count(), 0);
      await page.getByText(/Đang ghi/).waitFor();
      assert.deepEqual([state.read, state.starts], [[1], 1]);
      await page.waitForTimeout(700);
      await button("Gửi câu trả lời").click();

      // The next question is read as soon as it is opened; the candidate may answer right away.
      await button("Câu hỏi tiếp theo").click();
      await page.getByText("AI đang đọc câu hỏi").waitFor();
      await button("Trả lời ngay").click();
      await page.getByText(/Đang ghi/).waitFor();
      await page.waitForTimeout(2500);
      assert.deepEqual([state.read, state.starts], [[1, 2], 2]);
      await button("Gửi câu trả lời").click();

      // Without a voice the text is enough.
      state.fail = true;
      await button("Câu hỏi tiếp theo").click();
      await page.getByText(/Không thể phát âm thanh/).waitFor();
      await page.getByText(/Đang ghi/).waitFor();
    });
    await room("voice", async ({ page, button, state }) => {
      await button("Bỏ qua").click();
      await page.getByText("AI đang đọc câu hỏi").waitFor();
      assert.equal(await button("Bấm để nói").isDisabled(), true);
      await button("Nghe lại câu hỏi").waitFor();
      await button("Bấm để nói").click();
      await button("Dừng ghi âm").waitFor();
      assert.equal(await button("Nghe lại câu hỏi").count(), 0);
      assert.deepEqual(state.read, [1]);
    });
    await room("text", async ({ page, button, state }) => {
      await button("Gửi trả lời").waitFor();
      await page.waitForTimeout(500);
      assert.deepEqual(state.read, []);
    });
    console.log("PASS: reads each question once, records only after the voice, answer early, missing voice, voice and text modes");
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
