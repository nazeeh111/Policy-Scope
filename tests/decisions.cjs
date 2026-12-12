const { chromium } = require("playwright");
const { join, resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const fs = require("node:fs");
const assert = require("node:assert/strict");
(async () => {
  fs.mkdirSync("work/viewer", { recursive: true });
  const browser = await chromium.launch({
    executablePath: process.env.BROWSER_EXE,
    headless: true,
    timeout: 120000,
  });
  try {
    const page = await browser.newPage({
      offline: true,
      viewport: { width: 1440, height: 940 },
    });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (e) => {
      if (e.type() === "error") errors.push(e.text());
    });
    const url = pathToFileURL(resolve("traces/decisions.html")).href;
    await page.goto(url);
    const select = async (id, value) => {
      await page.selectOption("#" + id, value);
      await page.waitForFunction(
        ([k, v]) => String(read()[k]) === v,
        [id, value],
      );
      await page.waitForFunction(
        ([k, v]) => document.getElementById(k).value === v,
        [id, value],
      );
    };
    const noOverflow = async () =>
      assert.ok(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
    for (const width of [1440, 920, 390]) {
      await page.setViewportSize({ width, height: width < 500 ? 844 : 940 });
      await page.goto(url + "#prospective/0/0/before/1536/scope/native");
      await page
        .getByRole("heading", { level: 1, name: /editor reactivate/ })
        .waitFor();
      await page.waitForFunction(
        () => document.getElementById("truth").textContent === "Allow",
      );
      await noOverflow();
      await page.locator("#after").click();
      await page.waitForFunction(
        () => document.getElementById("truth").textContent === "Deny",
      );
      assert.match(
        await page
          .locator('details.doc[data-doc="h7p4s"][open] .quote.current')
          .textContent(),
        /four studio days/,
      );
      assert.equal(await page.locator(".doc").count(), 8);
      await select("a", "supplied");
      await select("b", "full");
      await page.waitForFunction(() =>
        document
          .getElementById("result-a")
          .textContent.includes("4 of 4 decisive"),
      );
      assert.match(await page.locator("#result-b").textContent(), /No request/);
      await select("cap", "8192");
      await page.waitForFunction(() =>
        document
          .getElementById("result-b")
          .textContent.includes("4 of 4 decisive"),
      );
      await select("scenario", "1");
      await page.waitForFunction(
        () => document.getElementById("truth").textContent === "Ask",
      );
      await page.locator("#relationships summary").click();
      assert.match(await page.locator("#paths").textContent(), /Supplied/);
      await noOverflow();
      await page.locator("#relationships summary").click();
      await select("family", "7");
      await page.waitForFunction(() =>
        document.getElementById("question").textContent.includes("spotlight"),
      );
      await noOverflow();
      await select("study", "pilot");
      await page.waitForFunction(() =>
        document
          .getElementById("question")
          .textContent.includes("field recorder"),
      );
      await select("scenario", "2");
      await noOverflow();
      await page.goto(url + "#prospective/0/0/after/0/scope/native");
      await page.waitForFunction(() =>
        document.getElementById("question").textContent.includes("reactivate"),
      );
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({
        path: join("work", "viewer", "comparison-" + width + ".png"),
        fullPage: true,
      });
    }
    await page.goto(
      url + "#__proto__/-1/wrong/<invalid>/null/missing/__proto__",
    );
    await page.waitForFunction(
      () => document.getElementById("truth").textContent === "Allow",
    );
    assert.equal(await page.locator("#study").inputValue(), "prospective");
    assert.deepEqual(errors, []);
    console.log(
      "Compared revision, missing facts, supplied links, no-send, large cap and invalid routes.",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
