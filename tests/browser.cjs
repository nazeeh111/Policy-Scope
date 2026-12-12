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
      viewport: { width: 1440, height: 940 },
      offline: true,
    });
    const trace = JSON.parse(fs.readFileSync("traces/airline.json", "utf-8"));
    const errors = [];
    page.on("pageerror", (err) => errors.push(err.message));
    page.on("console", (msg) => {
      if (msg.type() === "error") errors.push(msg.text);
    });
    page.setDefaultTimeout(30000);
    await page.goto(pathToFileURL(resolve("traces/airline.html")).href, {
      timeout: 90000,
    });
    for (const width of [1440, 920, 390]) {
      await page.setViewportSize({ width, height: width < 500 ? 844 : 940 });
      await page.getByRole("button", { name: "View before pause" }).waitFor();
      await page.screenshot({
        path: join("work", "viewer", "viewer-" + width + ".png"),
        fullPage: true,
      });
      for (const step of trace.steps) {
        await page.locator('[data-case="' + step.case + '"]').click();
        await page
          .getByRole("heading", { name: step.reading, exact: true, level: 1 })
          .waitFor();
        assert.equal(
          await page.locator("details").count(),
          step.passages.length,
        );
        assert.ok(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
        );
      }
      await page.getByRole("button", { name: "View amendment" }).click();
      await page.getByRole("button", { name: "View before pause" }).waitFor();
      const source = page.getByRole("button", {
        name: "Read insurance · r4 · Line 2",
      });
      await source.click();
      assert.match(
        await page.locator("dialog mark").textContent(),
        /evacuation/,
      );
      await page.screenshot({
        path: join("work", "viewer", "source-" + width + ".png"),
      });
      await page.keyboard.press("Escape");
      await page.locator("summary").first().click();
      assert.equal(await page.locator("details[open]").count(), 1);
      await page.screenshot({
        path: join("work", "viewer", "passage-" + width + ".png"),
        fullPage: true,
      });
      await page
        .getByRole("button", { name: "Relationships", exact: true })
        .click();
      assert.equal(await page.locator("#detail .plain").count(), 5);
      await page.getByRole("button", { name: "Bindings", exact: true }).click();
      assert.match(
        await page.locator("#detail").textContent(),
        /Sources · changed/,
      );
      await page.getByRole("button", { name: "Passages", exact: true }).click();
      await page.evaluate(() => window.scrollTo(0, 0));
      console.log(width, "OK");
    }
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
