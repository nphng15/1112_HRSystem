// Run with Playwright installed and Next.js listening on 127.0.0.1:3381.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { execFileSync } = require("node:child_process");

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_BIN,
    args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
  });
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(12000);
    page.on("pageerror", e => console.error(e.message));
    let posts = 0, loads = 0;
    const transcript = [{speaker:"candidate", transcript_id:"v1", content:"Recorded answer"}];
    await page.route("**/api/v1/**", async route => {
      const url = route.request().url();
      let json = {session:{mode:"voice",status:"active"}, transcript, evaluations:[], audit:[]};
      if (url.includes("/video")) {
        posts++;
        const raw = route.request().postDataBuffer();
        const codecs = execFileSync("ffprobe", ["-v","error","-show_entries","stream=codec_name","-of","csv=p=0","-"],{input:raw}).toString();
        assert.match(codecs,/vp8|vp9/);
        assert.match(codecs,/opus/);
        if (process.env.SAMPLE_OUT) fs.writeFileSync(process.env.SAMPLE_OUT, raw);
        assert.match(url, /[?&]question=0(&|$)/);
        if (posts === 1) return route.fulfill({status:500, body:"Internal Server Error"});
        if (posts === 2) return route.fulfill({status:409, json:{detail:"stale"}});
        json = {text:"Video submitted",answer_result:{next_question:"Next?"}};
      } else if (url.endsWith("/confidence")) {
        json = [{transcript_id:"v1",status:"unavailable",score:null}];
      } else if (url.endsWith("/transcript")) {
        loads++;
      } else if (url.includes("/fusion")) return route.fulfill({status:404,json:{}});
      await route.fulfill({json});
    });
    await page.addInitScript(() => {
      const get = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
      window.tracks = [];
      navigator.mediaDevices.getUserMedia = async opts => {
        window.asked = opts;
        if (window.deny) throw new DOMException("denied","NotAllowedError");
        const s = await get(opts);
        window.tracks.push(...s.getTracks());
        if (window.defer) await new Promise(r => window.release = r);
        return s;
      };
    });
    const base = "http://127.0.0.1:3381/interviews/demo";
    await page.goto(base, {timeout:60000});
    const button = name => page.getByRole("button", {name,exact:true});
    const open = () => button("Bật camera và micro").click();
    const stopped = () => page.waitForFunction(() => window.tracks.length && window.tracks.every(t => t.readyState === "ended"));
    await button("Bấm để nói").waitFor();
    assert.equal(await button("Bật camera và micro").count(),1);
    await page.evaluate(() => window.deny = true);
    await open();
    await page.getByText(/Không thể bật camera/).waitFor();
    await page.evaluate(() => {window.deny=false;window.defer=true});
    await open();
    await page.waitForFunction(() => !!window.release);
    await button("Hủy video").click();
    await page.evaluate(() => {window.defer=false;window.release()});
    await stopped();
    await open();
    await button("Bắt đầu ghi").click();
    await button("Hủy video").click();
    await stopped();
    assert.equal(posts,0);
    await open();
    await button("Bắt đầu ghi").click();
    await page.getByText(/Đang ghi: 1 s/).waitFor();
    assert.equal(await page.evaluate(() => window.asked.audio.autoGainControl), false,
      "Chrome's automatic gain moves speech outside the level the voice model was trained on");
    await button("Dừng ghi hình").click();
    await stopped();
    await button("Gửi video").click();
    await page.getByText(/Video vẫn được giữ/).waitFor();
    const before = loads;
    await button("Gửi video").click();
    await page.getByText(/đã được lưu trước đó/).waitFor();
    assert.equal(loads,before+1);
    await open();
    await button("Bắt đầu ghi").click();
    await page.getByText(/Đang ghi: 1 s/).waitFor();
    await button("Dừng ghi hình").click();
    await button("Gửi video").click();
    await page.getByText("Video submitted").waitFor();
    assert.equal(posts,3);
    await page.evaluate(() => {window.defer=true;window.release=null});
    await open();
    await page.waitForFunction(() => !!window.release);
    await page.evaluate(() => {window.dispatchEvent(new Event("pagehide"));window.release()});
    await stopped();
    assert.equal(posts,3);
    await page.goto(base+"/report");
    await page.getByText(/Độ tự tin.*Không có kết quả/).waitFor();
    console.log("PASS: permission denial, cancellation, capture, retry after failure, stale question, upload, unavailable result");
  } finally { await browser.close(); }
})().catch(err => {console.error(err);process.exitCode=1});
