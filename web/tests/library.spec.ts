import { expect, test } from "@playwright/test";

async function expectCentered(page: import("@playwright/test").Page) {
  await expect
    .poll(() =>
      page.locator(".plot").evaluate((plot) => {
        const r = plot.getBoundingClientRect();
        const dot = plot.querySelector('.dot[aria-pressed="true"] circle')!.getBoundingClientRect();
        return Math.hypot(
          dot.left + dot.width / 2 - r.left - r.width / 2,
          dot.top + dot.height / 2 - r.top - r.height / 2,
        );
      }),
    )
    .toBeLessThan(0.01);
}

test.beforeEach(async ({ page }) => {
  await page.goto("/");
});

test("search, filter, sort, navigate by keyboard and save locally", async ({ page }) => {
  const records = page.locator(".record");
  await expect(records).toHaveCount(2);
  await page.keyboard.press("/");
  const search = page.getByRole("textbox", { name: "Search papers" });
  await expect(search).toBeFocused();
  await search.fill("satellite clouds");
  await expect(records).toHaveCount(1);
  await search.fill("not-found");
  await expect(page.getByText("No matching papers.", { exact: false })).toBeVisible();
  await search.press("Escape");
  await page.getByRole("button", { name: "Filters", exact: true }).click();
  await page.getByLabel("Theme").selectOption("Climate");
  await expect(records).toHaveCount(1);
  await expect(page.getByRole("heading", { name: "Ocean temperature" })).toBeVisible();
  await page.getByText("Clear filters").click();
  await page.getByLabel("Review status").selectOption("Reviewed");
  await expect(records).toHaveCount(1);
  await page.getByLabel("Review status").selectOption("");
  await page.getByLabel("Sort papers").selectOption("Author");
  await expect(records.first()).toContainText("Avery");
  await records.first().click();
  await page.keyboard.press("ArrowDown");
  await expect(records.last()).toHaveAttribute("aria-current", "true");
  await page.getByRole("button", { name: "Save Ocean temperature" }).click();
  await page.reload();
  await page.getByRole("button", { name: "Saved", exact: true }).click();
  await expect(records).toHaveCount(1);
  await expect(records).toContainText("Avery");
});

test("read PDF, saved review and both citation directions", async ({ page }) => {
  const response = page.waitForResponse((r) => r.url().endsWith("/a/pdf"));
  await page.getByRole("button", { name: "Read PDF" }).click();
  expect((await response).headers()["content-type"]).toBe("application/pdf");
  await page.getByRole("button", { name: "Review", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Findings" })).toBeVisible();
  await page.getByRole("button", { name: "Ocean", exact: true }).click();
  await page.getByRole("button", { name: /Citations/ }).click();
  await page.getByText(/Cited by · Zhou/).click();
  await page.getByRole("button", { name: /Citations/ }).click();
  await expect(page.getByText(/Cites · Avery/)).toBeVisible();
});

test("open figure at fit, zoom continuously, switch sizes and close", async ({ page }) => {
  await page.getByRole("button", { name: "Slides", exact: true }).click();
  await expect(page.getByText("Forest coverage")).toBeVisible();
  await page.getByRole("button", { name: "Enlarge figure on slide 1" }).click();
  const dialog = page.getByRole("dialog");
  const scale = dialog.locator("output");
  await expect(dialog.locator("img")).toBeVisible();
  await expect(scale).not.toHaveText("100%");
  const fitted = await scale.textContent();
  await dialog.getByText("Actual Size").click();
  await dialog.getByText("Actual Size").click();
  await expect(scale).toHaveText("100%");
  await dialog.locator(".stage").hover();
  await page.mouse.wheel(0, -10);
  await expect(scale).toHaveText("102%");
  await dialog.getByText("Fit to Window").click();
  await expect(scale).toHaveText(fitted!);
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
});

test("mobile list and reading view fit without horizontal overflow", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await page.locator(".record").first().click();
  await expect(page.getByRole("heading", { name: "Abstract" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(375);
  await page.getByLabel("Back to papers").click();
  await expect(page.getByLabel("Search papers")).toBeVisible();
});

test("trace a citation, inspect evidence, filter and return to the reader", async ({ page }) => {
  await page.getByText("Citation map", { exact: true }).click();
  const plot = page.locator(".plot");
  const dot = plot.getByRole("button", { name: "Measuring forest cover" });
  await expect(plot.locator(".dot")).toHaveCount(2);
  await plot.locator(".edge line").first().click();
  await expect(page.locator(".evidence")).toContainText("in-text mentions");
  await expect(dot.locator("circle")).toHaveCSS("opacity", "0.25");
  await dot.locator("circle").first().click();
  await expect(dot.locator("circle")).toHaveCSS("opacity", "1");
  await expect(page.locator(".related")).toContainText("Avery");
  await expectCentered(page);
  await page.getByRole("button", { name: "Fit", exact: true }).click();
  const horizontal = () => dot.evaluate((el) => (el as SVGGElement).getCTM()!.e);
  const before = await horizontal();
  await page.getByRole("button", { name: "Zoom in" }).click();
  await expect.poll(horizontal).toBeGreaterThan(before);
  await page.getByRole("button", { name: "Fit", exact: true }).click();
  await expect.poll(horizontal).toBe(before);
  await page.getByLabel("Timeline", { exact: true }).selectOption("1");
  await expect(plot.getByText("Undated")).toBeVisible();
  await page.getByLabel("Exclude reviews").check();
  await expect(plot.locator(".dot")).toHaveCount(1);
  await page.getByText("Lookups", { exact: true }).click();
  await expect(page.getByRole("dialog")).toContainText("No PDFs are sent");
  await page.keyboard.press("Escape");
  await page.locator(".paperTitle").click();
  await expect(page.getByRole("heading", { name: "Measuring forest cover" })).toBeVisible();
});

test("map uses desktop dot scaling and separates dense titles", async ({ page }) => {
  const library = await (await page.request.get("/api/library")).json();
  const papers = Array.from({ length: 51 }, (_, i) => ({
    ...library.papers[1],
    id: String(i),
    title: "Comparing methods for measuring ocean temperatures " + i,
    first: String(1970 + i),
  }));
  await page.route("**/api/library", (route) => route.fulfill({ json: { ...library, papers } }));
  await page.route("**/api/map", (route) =>
    route.fulfill({
      json: {
        modes: ["First appearance"],
        dates: [Object.fromEntries(papers.map((p) => [p.id, [p.first, "Manual"]]))],
        edges: [],
        counts: {},
        manual: [],
      },
    }),
  );
  await page.reload();
  await page.getByText("Citation map", { exact: true }).click();
  const plot = page.locator(".plot");
  const circles = plot.locator(".dot circle");
  await expect(circles).toHaveCount(papers.length);
  const radius = () => circles.first().evaluate((c) => Number(c.getAttribute("r")));
  const start = await radius();
  const anchor = await circles.nth(25).boundingBox();
  await page.mouse.move(anchor!.x + anchor!.width / 2, anchor!.y + anchor!.height / 2);
  await page.mouse.wheel(0, -Math.log(9) / 0.002);
  await expect.poll(radius).toBeCloseTo(start * (1 + 0.22 * Math.log(9)), 3);
  const labels = await plot
    .locator(".dot text")
    .evaluateAll((nodes) => nodes.map((n) => n.getBoundingClientRect().toJSON()));
  expect(labels.length).toBeGreaterThan(1);
  for (const [i, a] of labels.entries()) {
    for (const b of labels.slice(i + 1)) {
      expect(
        a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top,
      ).toBeTruthy();
    }
  }
  await page.getByRole("button", { name: "Fit", exact: true }).click();
  await expect.poll(radius).toBeCloseTo(start);
});

test("generate review and slides, then regenerate from verified sections", async ({ page }) => {
  const generate = page.getByRole("button", { name: "Generate review and slides", exact: true });
  await generate.click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Choose more papers");
  const model = dialog.getByLabel("Model for this run");
  await expect(model).toHaveValue("Test model");
  await dialog.getByRole("button", { name: "Fetch models", exact: true }).click();
  await model.selectOption("Preview model");
  await expect(model).toHaveValue("Preview model");
  await dialog.getByLabel("Slide focus").fill("Uncertainty");
  await dialog.getByRole("button", { name: "Generate review & slides" }).click();
  await expect(page.getByRole("status")).toContainText("Saved 1 of 1");
  await page.getByRole("button", { name: "Review", exact: true }).click();
  await expect(page.getByText("Generated Methods")).toBeVisible();
  await page.getByRole("button", { name: "Slides", exact: true }).click();
  await expect(page.getByText("New forest findings")).toBeVisible();
  await page.getByLabel("Dismiss results").click();
  await generate.click();
  await expect(model).toHaveValue("Test model");
  await expect(dialog.getByRole("button", { name: "Refresh models" })).toBeVisible();
  await expect(dialog.getByLabel(/Reuse verified/)).toBeChecked();
  await dialog.getByRole("button", { name: "Regenerate slides" }).click();
  await expect(page.getByRole("status")).toContainText("Saved 1 of 1");
});

test("map reader follows dots and closes without leaving the timeline", async ({ page }) => {
  await page.getByText("Citation map", { exact: true }).click();
  const panel = page.getByRole("region", { name: "Selected paper" });
  const dot = page.locator(".dot").first();
  await dot.locator("circle").click();
  await expect(panel.getByRole("heading", { name: "Abstract" })).toBeVisible();
  await expect(panel.getByRole("heading").first()).toHaveText(
    (await page.locator(".dot[aria-pressed=true]").getAttribute("aria-label"))!,
  );
  await expectCentered(page);
  await page.getByRole("button", { name: "Fit", exact: true }).click();
  await page.locator(".dot[aria-pressed=false] circle").click();
  await expectCentered(page);
  await expect(panel.getByRole("heading").first()).toHaveText(
    (await page.locator(".dot[aria-pressed=true]").getAttribute("aria-label"))!,
  );
  await page.getByRole("button", { name: "Close paper", exact: true }).click();
  await expect(panel).toHaveCount(0);
  await expect(page.locator(".plot")).toBeVisible();
});

test("preferences test and save an endpoint without displaying the key", async ({ page }) => {
  const gear = page.getByRole("button", { name: "Preferences", exact: true });
  await gear.click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Base URL").fill("https://models.example/v1");
  await dialog.getByLabel("API key", { exact: true }).fill("synthetic-token");
  await dialog.getByRole("button", { name: "Test & fetch models" }).click();
  await expect(dialog.getByRole("status")).toContainText("Connected");
  await expect(dialog.getByRole("status")).toHaveCount(0, { timeout: 4500 });
  await dialog.getByLabel("Available models").selectOption("Preview model");
  await dialog.getByRole("button", { name: "Library & slides" }).click();
  await dialog.getByLabel("Slide design").selectOption("Folio");
  await dialog.getByRole("button", { name: "Discovery" }).click();
  await dialog.getByRole("textbox", { name: "Core", exact: true }).fill("satellite");
  await dialog.getByRole("button", { name: "Save preferences" }).click();
  await expect(dialog).toHaveCount(0);
  await gear.click();
  await expect(dialog.getByLabel("Model ID", { exact: true })).toHaveValue("Preview model");
  await expect(dialog.getByLabel("API key", { exact: true })).toHaveValue("");
  await expect(dialog.getByLabel("API key", { exact: true })).toHaveAttribute(
    "placeholder",
    /Session key/,
  );
  await dialog.getByRole("button", { name: "Library & slides" }).click();
  await expect(dialog.getByLabel("Slide design")).toHaveValue("Folio");
  await dialog.getByRole("button", { name: "Discovery" }).click();
  await expect(dialog.getByRole("textbox", { name: "Core", exact: true })).toHaveValue("satellite");
});

test("remote settings require a test after switching servers", async ({ page }) => {
  await page.getByRole("button", { name: "Preferences", exact: true }).click();
  const dialog = page.getByRole("dialog");
  const route = dialog.getByRole("combobox", { name: "Connection", exact: true });
  const save = dialog.getByRole("button", { name: "Save preferences" });
  await route.selectOption("ssh");
  await dialog.getByLabel("Host name or IP").fill("example.test");
  await dialog.getByLabel("SSH username").fill("reader");
  await expect(save).toBeDisabled();
  await dialog.getByRole("button", { name: "Test & fetch models" }).click();
  await expect(save).toBeEnabled();
  await route.selectOption("tailscale");
  await dialog.getByLabel("Host IP", { exact: true }).fill("100.80.0.4");
  await expect(save).toBeDisabled();
  await expect(dialog.getByLabel("SSH username")).toHaveCount(0);
  await dialog.getByRole("button", { name: "Test & fetch models" }).click();
  await expect(save).toBeEnabled();
  await dialog.getByRole("button", { name: "Cancel" }).click();
});

test("compact citation reader keeps slides and map visible", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await page.getByRole("button", { name: "Citation map" }).click();
  const dot = page.locator(".plot").getByRole("button", { name: "Measuring forest cover" });
  await dot.locator("circle").click();
  const panel = page.getByRole("region", { name: "Selected paper" });
  await expectCentered(page);
  await panel.getByRole("button", { name: "Slides", exact: true }).click();
  await expect(panel.locator(".slide").first()).toBeVisible();
  await expect(page.locator(".plot")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(panel).toHaveCount(0);
  await expect(page.locator(".plot")).toBeVisible();
});

test("daily digest fetch, limits, abstracts and earlier editions", async ({ page }) => {
  await page.getByRole("button", { name: "Daily digest" }).click();
  await expect(page.getByRole("link", { name: "Earlier forest study" })).toBeVisible();
  const authors = page.locator(".digestAuthors");
  await expect(authors).toContainText("Researcher 10");
  await expect(authors).not.toContainText("Researcher 11");
  await authors.getByRole("button").click();
  await expect(authors).toContainText("Researcher 12");
  await authors.getByRole("button").click();
  await expect(authors).not.toContainText("Researcher 11");
  await expect(page.getByText(/Final result/)).toHaveCount(0);
  await page.getByRole("button", { name: "Full abstract" }).click();
  await expect(page.getByText(/Final result/)).toBeVisible();
  await page.getByRole("button", { name: "Show less" }).click();
  await page.getByRole("spinbutton", { name: "Core" }).fill("4");
  await page.getByRole("button", { name: "Fetch new papers" }).click();
  await expect(page.getByRole("link", { name: "Updated forest study" })).toBeVisible();
  await page.getByLabel("Digest history").selectOption({ index: 1 });
  await expect(page.getByRole("link", { name: "Earlier forest study" })).toBeVisible();
  await page.getByRole("button", { name: "Edit interests" }).click();
  await expect(page.getByRole("textbox", { name: "Core", exact: true })).toBeVisible();
  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 390, height: 800 });
  await page.reload();
  await page.getByRole("button", { name: "Daily digest" }).click();
  await expect(page.getByRole("spinbutton", { name: "Core" })).toHaveValue("4");
  await expect(page.getByRole("link", { name: "Updated forest study" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});

test("map panel resizing, abstract disclosure and missing review guidance", async ({ page }) => {
  await page.getByRole("button", { name: "Citation map" }).click();
  await page
    .locator(".plot")
    .getByRole("button", { name: "Ocean temperature" })
    .locator("circle")
    .click();
  const panel = page.locator(".mapPaper");
  const divider = page.getByRole("separator", { name: "Resize paper panel" });
  await expectCentered(page);
  await page.getByRole("button", { name: "Zoom in", exact: true }).click();
  const geometry = () =>
    page
      .locator(".dot circle")
      .evaluateAll((dots) => dots.map((dot) => dot.getBoundingClientRect().toJSON()));
  const original = await geometry();
  const before = (await panel.boundingBox())!;
  await divider.hover();
  await page.mouse.down();
  await page.mouse.move(before.x - 90, before.y + 100, { steps: 6 });
  await page.mouse.up();
  expect((await panel.boundingBox())!.width).toBeGreaterThan(before.width + 70);
  expect(await geometry()).toEqual(original);
  await divider.press("ArrowRight");
  expect(await geometry()).toEqual(original);
  await page.getByRole("button", { name: "Fit", exact: true }).click();
  const plot = (await page.locator(".plot").boundingBox())!;
  await expect
    .poll(async () => Math.max(...(await geometry()).map((r) => r.right)))
    .toBeLessThan(plot.x + plot.width);
  await panel.getByRole("button", { name: "Abstract" }).click();
  await expect(panel.getByText("Sea surface monitoring.")).toHaveCount(0);
  for (const section of ["Summary", "Slides"]) {
    await expect(panel.getByRole("heading", { name: section })).toBeVisible();
  }
  await panel.getByRole("button", { name: "Slides", exact: true }).click();
  await expect(panel.getByText(/Use Generate to run a review/)).toBeVisible();
  await panel.getByRole("button", { name: "Summary" }).click();
  await expect(panel.getByText(/Use Generate to run a review/)).toBeVisible();
});

test("sync local database scans and reloads the library", async ({ page }) => {
  await expect(page.locator(".record")).toHaveCount(2);
  const library = await (await page.request.get("/api/library")).json();
  await page.route("**/api/preferences/sync", async (route) => {
    expect(route.request().method()).toBe("POST");
    await page.route("**/api/library", (r) =>
      r.fulfill({
        json: {
          ...library,
          papers: [
            ...library.papers,
            { ...library.papers[0], id: "new", title: "A newly indexed PDF" },
          ],
        },
      }),
    );
    await route.fulfill({ json: { message: "1 new · 3 papers" } });
  });
  await page.getByRole("button", { name: "Sync local database" }).click();
  await expect(page.locator("header").getByRole("status")).toContainText("1 new");
  await expect(page.locator(".record")).toHaveCount(3);
});
