// Run with Chrome and the pinned CI-only tools. The report itself has no scripts.
const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright-core");
const axe = require("axe-core");

(async () => {
  const browser = await chromium.launch({channel: "chrome"});
  try {
    for (const width of [320, 390, 768, 1280]) {
      const page = await browser.newPage({viewport: {width, height: 844}, reducedMotion: "reduce"});
      const requests = [];
      page.on("request", r => { if (!r.url().startsWith("file:")) requests.push(r.url()); });
      await page.goto(pathToFileURL(process.argv[2]).href);
      assert.equal(await page.locator("script").count(), 0);
      assert.match(await page.getByRole("heading", {level: 1}).innerText(), /B costs more by 2/);
      assert.match(await page.getByRole("row").filter({hasText: "3–4"}).innerText(), /99 ticks/);
      await page.keyboard.press("Tab");
      assert.equal(await page.evaluate(() => document.activeElement.getAttribute("role")), "region");
      await page.locator("summary").press("Enter");
      assert(await page.getByRole("table", {name: "Common parent order"}).isVisible());
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await page.evaluate(axe.source);
      const issues = await page.evaluate(async () => (await window.axe.run({
        runOnly: {type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]}
      })).violations.map(v => [v.id, v.nodes.map(n => n.failureSummary)]));
      assert.deepEqual(issues, []);
      assert.deepEqual(requests, []);
      await page.emulateMedia({media: "print"});
      assert(await page.getByRole("heading", {name: "Reconcile the two accounts"}).isVisible());
      console.log(width, "px, offline report, keyboard, axe and print passed");
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
