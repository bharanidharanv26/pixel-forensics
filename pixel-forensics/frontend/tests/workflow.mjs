import { chromium } from "playwright";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
const browser = await chromium.launch({
  channel: process.env.CHROME_CHANNEL || undefined,
});
const site = process.env.TEST_SITE || "http://127.0.0.1:8000/";
try {
  const page = await browser.newPage({
    viewport: { width: 1440, height: 960 },
  });
  const errors = [];
  page.on("pageerror", (err) => errors.push(err.message));
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).first().click();
  const download = async (trigger) => {
    const [d] = await Promise.all([page.waitForEvent("download"), trigger()]);
    return readFile(await d.path());
  };
  const digest = (bytes) => createHash("sha256").update(bytes).digest("hex");
  const wait = (name) =>
    page
      .getByRole("heading", { name, exact: true })
      .waitFor({ timeout: 120000 });
  const shot = async (name) => {
    if (process.env.SCREENSHOTS)
      await page.screenshot({ path: `../docs/${name}.png`, fullPage: true });
  };
  const noOverflow = async () => {
    await page.evaluate(async () => {
      await document.fonts.ready;
      await new Promise((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(resolve)),
      );
    });
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    );
  };
  await page.goto(site, { waitUntil: "networkidle" });
  await page.getByText("Upload image").waitFor();
  assert.equal(await page.getByText(/register|sign in|log in/i).count(), 0);
  await shot("landing");
  await page.setViewportSize({ width: 390, height: 844 });
  await noOverflow();
  await shot("mobile");
  await page.setViewportSize({ width: 1440, height: 960 });
  await click("How it works");
  await click("Close");
  await page.getByLabel("Select image").setInputFiles("public/range.webp");
  await page.locator(".quick h1").waitFor({ timeout: 120000 });
  const autoImage = await download(() =>
    page.getByRole("link", { name: "Download cleaned PNG" }).click(),
  );
  const autoReport = JSON.parse(await download(() => click("Source record")));
  assert.equal(autoReport.restoration.output_sha256, digest(autoImage));
  assert.equal(
    autoReport.restoration.source_sha256,
    digest(await readFile("public/range.webp")),
  );
  assert.equal(
    await page.locator(".quick h1").innerText(),
    autoReport.summary.assessment,
  );
  assert.deepEqual(await page.locator(".explanation dd").allTextContents(), [
    autoReport.summary.reason,
    autoReport.summary.scope,
  ]);
  if (autoReport.summary.scores)
    assert(
      autoReport.summary.reason.includes(
        autoReport.summary.scores.artificial.toFixed(3),
      ),
    );
  assert.equal(await page.getByText("Forensic analyses").count(), 0);
  console.log(
    "Automatic result:",
    autoReport.summary.assessment,
    autoReport.restoration.changed_pixels,
    "pixels changed",
  );
  await shot("quick");
  await page.setViewportSize({ width: 390, height: 844 });
  await noOverflow();
  await page.setViewportSize({ width: 1440, height: 960 });
  await click("Show detailed analysis");
  await wait("Forensic analyses");
  await shot("results");
  for (const title of [
    "Frequency (FFT)",
    "Camera (PRNU)",
    "Interpolation",
    "Diffusion",
  ]) {
    await click(title);
    if (title === "Camera (PRNU)")
      await page.getByText(/No camera match was calculated/).waitFor();
  }
  if (process.env.TEST_DIFFUSION)
    await page.getByText("SSIM", { exact: true }).first().waitFor();
  await page.setViewportSize({ width: 390, height: 844 });
  await noOverflow();
  await page.setViewportSize({ width: 1440, height: 960 });
  await click("Manual adjustments");
  await wait("Restore image");
  const canvas = page.locator("canvas.mask");
  await canvas.scrollIntoViewIfNeeded();
  const b = await canvas.boundingBox();
  await page.mouse.move(b.x + b.width * 0.26, b.y + b.height * 0.5);
  await page.mouse.down();
  await page.mouse.move(b.x + b.width * 0.65, b.y + b.height * 0.5, {
    steps: 24,
  });
  await page.mouse.up();
  await click("Protect");
  await canvas.click({ position: { x: b.width * 0.48, y: b.height * 0.5 } });
  await page.getByLabel("Brightness").fill("10");
  await shot("studio");
  await click("Restore image");
  const link = page.getByRole("link", { name: "Download restored PNG" });
  await link.waitFor({ timeout: 60000 });
  await page.locator(".studio").getByLabel("Comparison position").fill("65");
  await click("Side by side");
  await shot("compare");
  const image = await download(() => link.click());
  const record = JSON.parse(
    await download(() => click("Download source record")),
  );
  assert.equal(
    record.restoration.source_sha256,
    digest(await readFile("public/range.webp")),
  );
  assert.equal(record.restoration.output_sha256, digest(image));
  assert.equal(record.modules.length, 5);
  assert(
    record.restoration.changed_pixels > 0 &&
      record.restoration.changed_pixels < 1280 * 853 * 0.1,
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await noOverflow();
  await click("Back to AI check");
  await wait("Forensic analyses");
  await click("New image");
  await click("Try sample");
  await page
    .getByRole("link", { name: "Download cleaned PNG" })
    .waitFor({ timeout: 120000 });
  await page
    .getByRole("button", { name: "Manual adjustments" })
    .waitFor({ timeout: 120000 });
  assert.deepEqual(errors, []);
  console.log(
    "Direct upload, five results, region edit, protection, compare, PNG + JSON checksums, mobile layout and sample passed.",
  );
} finally {
  await browser.close();
}
