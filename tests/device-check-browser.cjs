// Run with Playwright installed and Next.js listening on 127.0.0.1:3381.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const RATE = 48000;

/** Speech-like sound (voiced harmonics, four syllables a second) at a given active level. */
function wav(file, dbfs) {
  const n = RATE * 8;
  const x = new Float64Array(n);
  let power = 0, active = 0;
  for (let i = 0; i < n; i++) {
    const t = i / RATE;
    const on = (t * 4) % 1 < 0.7;
    const f = 130 + 25 * Math.sin(2 * Math.PI * 0.7 * t);
    if (on) for (let h = 1; h <= 20; h++) x[i] += Math.sin(2 * Math.PI * h * f * t) / h;
    if (on) { power += x[i] ** 2; active++; }
  }
  const gain = dbfs === null ? 0 : 10 ** (dbfs / 20) / Math.sqrt(power / active);
  const b = Buffer.alloc(44 + n * 2);
  b.write("RIFF", 0); b.writeUInt32LE(36 + n * 2, 4); b.write("WAVEfmt ", 8);
  b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22);
  b.writeUInt32LE(RATE, 24); b.writeUInt32LE(RATE * 2, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34);
  b.write("data", 36); b.writeUInt32LE(n * 2, 40);
  for (let i = 0; i < n; i++) b.writeInt16LE(Math.round(Math.max(-1, Math.min(1, x[i] * gain)) * 32767), 44 + i * 2);
  fs.writeFileSync(file, b);
}

async function room(dir, dbfs, run, { answered = false, mode = "voice" } = {}) {
  const file = path.join(dir, `mic${dbfs}.wav`);
  wav(file, dbfs);
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_BIN,
    args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
      `--use-file-for-fake-audio-capture=${file}`],
  });
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(15000);
    const transcript = [{ speaker: "agent", transcript_id: "q1", content: "First question?" }];
    if (answered) transcript.push({ speaker: "candidate", transcript_id: "a1", content: "An answer" });
    const sent = [];
    await page.route("**/health", route => route.fulfill({ json: { ok: true } }));
    await page.route("**/api/v1/**", route => {
      if (route.request().method() !== "GET") sent.push(route.request().url());
      return route.fulfill({ json: { contact_submitted: true, session: { mode, status: "active" }, question: 1, opened: false, transcript, evaluations: [], audit: [] } });
    });
    await page.addInitScript(() => {
      const get = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
      window.tracks = [];
      window.asked = [];
      navigator.mediaDevices.getUserMedia = async opts => {
        window.asked.push(opts);
        if (window.deny || (window.denyCamera && opts.video)) throw new DOMException("denied", "NotAllowedError");
        const s = await get(opts);
        window.tracks.push(...s.getTracks());
        return s;
      };
    });
    await page.goto(`http://127.0.0.1:3381/${mode === "video" ? "phong-van" : "interviews"}/demo`, { timeout: 60000 });
    const button = name => page.getByRole("button", { name, exact: true });
    const stopped = () => page.waitForFunction(() => window.tracks.length && window.tracks.every(t => t.readyState === "ended"));
    await run({ page, button, stopped });
    assert.deepEqual(sent, [], "a device check must not upload anything");
  } finally { await browser.close(); }
}

(async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "device-check-"));
  try {
    await room(dir, -26, async ({ page, button, stopped }) => {
      await button("Đồng ý và thử camera, micro").waitFor();
      await page.evaluate(() => { window.denyCamera = true; });
      await button("Đồng ý và thử camera, micro").click();
      await page.getByText(/Không mở được camera/).waitFor();
      await page.evaluate(() => { window.denyCamera = false; });
      await button("Đồng ý và thử camera, micro").click();
      await page.waitForFunction(() => document.querySelector("video")?.videoWidth > 0);
      await button("Nói thử 5 giây").click();
      await page.getByText(/Âm lượng phù hợp/).waitFor();
      assert.equal(await page.locator("audio").count(), 1, "the candidate can listen back");
      await button("Vào phỏng vấn").click();
      await button("Bắt đầu câu 1").waitFor();
    }, { mode: "video", answered: true });
    await room(dir, -26, async ({ page, button, stopped }) => {
      await button("Thử micro").waitFor();
      assert.equal(await button("Bấm để nói").count(), 0, "answering starts after the check");
      await button("Thử micro").click();
      await button("Nói thử 5 giây").click();
      await page.getByText(/Âm lượng phù hợp/).waitFor();
      assert.equal(await page.evaluate(() => !!window.asked.at(-1).video), false);
      assert.equal(await page.evaluate(() => window.asked.at(-1).audio.autoGainControl), false, "must match the video recorder");
      await button("Vào phỏng vấn").click();
      await button("Bấm để nói").waitFor();
      await stopped();
      await button("Thử lại thiết bị").click();
      await button("Bỏ qua").click();
      await button("Bấm để nói").waitFor();
    });
    await room(dir, -48, async ({ page, button }) => {
      await button("Thử micro").click();
      await button("Nói thử 5 giây").click();
      await page.getByText(/Giọng nói quá nhỏ/).waitFor();
      await button("Vẫn vào phỏng vấn").waitFor();
      await button("Nói thử lại").click();
      await page.getByText(/Giọng nói quá nhỏ/).waitFor();
    });
    await room(dir, -12, async ({ button, page }) => {
      await button("Thử micro").click();
      await button("Nói thử 5 giây").click();
      await page.getByText(/Giọng nói quá to/).waitFor();
    });
    await room(dir, null, async ({ page, button }) => {
      await button("Thử micro").click();
      await button("Nói thử 5 giây").click();
      await page.getByText(/Không nghe thấy giọng nói/).waitFor();
    });
    await room(dir, -26, async ({ button }) => {
      await button("Bấm để nói").waitFor();
      assert.equal(await button("Thử micro").count(), 0, "a resumed interview is not interrupted");
    }, { answered: true });
    console.log("PASS: camera denial, preview, good, quiet, loud and silent microphones, listen back, recheck, skip, resume");
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
})().catch(err => { console.error(err); process.exitCode = 1; });
