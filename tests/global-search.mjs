// Smoke test against an unmodified host and a fresh Chromium profile.
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";

const base = process.env.SP_WEB_URL?.replace(/\/$/, "");
assert.ok(base, "Set SP_WEB_URL to a disposable Super Productivity web app");
const path = (relative) => fileURLToPath(new URL(relative, import.meta.url));
const keyboardZip = process.env.SP_KEYBOARD_ZIP ||
  path("../dist/superprod-keyboard-ergonomics.zip");
const kanbanZip = process.env.SP_KANBAN_ZIP ||
  path("../../../superprod-kanban/code/dist/project-kanban.zip");
const { chromium } = await import(
  process.env.PLAYWRIGHT_MODULE || "playwright"
);
const browser = await chromium.launch({
  executablePath: process.env.PLAYWRIGHT_EXECUTABLE_PATH,
  args: ["--no-sandbox"],
});

try {
  const page = await browser.newPage({
    viewport: { width: 1280, height: 900 },
    locale: "en-US",
    serviceWorkers: "block",
    ignoreHTTPSErrors: process.env.SP_TEST_IGNORE_HTTPS_ERRORS === "1",
  });
  page.setDefaultTimeout(8_000);
  await page.addInitScript(() => {
    if (window !== window.top) return;
    for (
      const key of [
        "ONBOARDING_PRESET_DONE",
        "ONBOARDING_HINTS_DONE",
        "IS_SHOW_TOUR",
        "EXAMPLE_TASKS_CREATED",
      ]
    ) localStorage.setItem(`SUP_${key}`, "true");
  });
  await page.goto(`${base}/#/config`, { waitUntil: "domcontentloaded" });
  const version = (await page.getByText(/Super Productivity \d+\.\d+/).first()
    .innerText()).match(/Super Productivity [\d.]+(?:WB)?/)[0];
  await page.getByRole("tab", { name: "Plugins", exact: true }).click();
  const manager = page.locator("plugin-management");
  await manager.waitFor();
  const community = manager.getByRole("tab", { name: "Community" });
  if (await community.isVisible()) await community.click();
  for (
    const [name, zip] of [
      ["Keyboard Ergonomics", keyboardZip],
      ["Project Kanban", kanbanZip],
    ]
  ) {
    await manager.locator('input[type="file"]').setInputFiles(zip);
    const consent = page.locator("dialog-confirm");
    const plugin = manager.locator("mat-card, .plugin-card, [data-plugin-id]")
      .filter({
        has: page.getByText(name, { exact: true }),
      }).filter({ has: page.getByRole("switch") });
    await consent.or(plugin).first().waitFor();
    if (await consent.isVisible()) {
      await consent.getByRole("button", { name: /Confirm|Install/i }).click();
    }
    const toggle = plugin.first().getByRole("switch").first();
    if (!await toggle.isChecked()) await toggle.click();
  }

  const projectName = "Global Search Keyboard QA";
  await page.locator("button").filter({ hasText: "Projects" }).first().hover();
  await page.locator('[data-nav-btn="add-project"]').click();
  const dialog = page.getByRole("dialog", { name: "Create Project" });
  await dialog.getByRole("textbox", { name: "Project Name" }).fill(projectName);
  await dialog.getByRole("button", { name: "Save", exact: true }).click();
  const project = page.getByRole("menuitem", { name: projectName });
  await project.waitFor();
  const view = page.locator("plugin-work-context-header-btns button").filter({
    hasText: "view_kanban",
  });
  if (!await view.isVisible()) await project.click();
  await view.click();

  const iframe = "iframe[data-plugin-iframe]";
  const board = page.frameLocator(iframe);
  const add = board.locator(".task-add-input").first();
  for (
    const title of ["jack test alpha", "jack test beta", "jack test gamma"]
  ) {
    await add.fill(title);
    await add.press("Enter");
    await board.locator(".card-title").getByText(title, { exact: true })
      .waitFor();
  }

  const query = page.getByRole("textbox", {
    name: "Search for tasks, notes, projects or tags",
  });
  const rows = page.locator(".search-results mat-list-item");
  async function search() {
    await page.locator("search-page").waitFor({ state: "detached" });
    await page.locator('a[href="#/search"]').click();
    await page.locator(iframe).waitFor({ state: "detached" });
    await page.waitForFunction(() =>
      document.querySelectorAll("search-page .search-field input[matinput]")
        .length === 1
    );
    await query.fill("");
    await query.pressSequentially("jack test");
    assert.equal(await query.inputValue(), "jack test");
    await rows.nth(2).waitFor();
    assert.equal(await rows.count(), 3);
  }
  async function motion(key, index) {
    await page.keyboard.press(key);
    assert.equal(
      await rows.nth(index).evaluate((row) => row === document.activeElement),
      true,
      `${key} should focus search result ${index + 1}`,
    );
  }
  function titleAt(index) {
    return rows.nth(index).locator(".task-title").innerText();
  }

  await search();
  // Keep the host's actual Tab target, which need not be the clear button.
  await page.keyboard.press("Tab");
  const nativeTabTarget = await page.evaluateHandle(() =>
    document.activeElement
  );
  await query.focus();
  // The keyboard alone must move focus from the live query, not synthetic DOM focus.
  await motion("ArrowDown", 0);
  assert.equal(
    await rows.first().evaluate((row) => getComputedStyle(row).outlineStyle),
    "solid",
  );
  await motion("j", 1);
  await motion("ArrowDown", 2);
  await motion("k", 1);
  await motion("ArrowUp", 0);
  await page.keyboard.press("Escape");
  assert.equal(
    await query.evaluate((node) => node === document.activeElement),
    true,
  );
  assert.equal(await query.inputValue(), "jack test");
  assert.equal(await page.locator("[data-spvm-search-focus]").count(), 0);
  await page.keyboard.press("Tab");
  assert.equal(
    await nativeTabTarget.evaluate((node) => node === document.activeElement),
    true,
  );
  await query.focus();
  await motion("ArrowDown", 0);
  await motion("j", 1);
  const title = await titleAt(1);
  await page.keyboard.press("Enter");
  await page.waitForURL(/focusItem=.*isFromSearch=true/);
  const card = board.locator(".card:focus").filter({ hasText: title });
  await card.waitFor();
  await page.keyboard.press("e");
  assert.equal(
    await board.locator(".card-title-input:focus").inputValue(),
    title,
  );
  await page.keyboard.press("Escape");
  console.log(
    `PASS ${version}: type → arrows / j/k → Enter → focused Kanban card`,
  );

  await view.click();
  await page.locator(iframe).waitFor({ state: "detached" });
  await search();
  await motion("ArrowDown", 0);
  const firstTitle = await titleAt(0);
  await page.keyboard.press("Enter");
  await page.locator("task:focus").filter({ hasText: firstTitle }).waitFor();
  assert.equal(await page.locator(iframe).count(), 0);
  console.log(`PASS ${version}: native List destination still receives focus`);

  await search();
  // Change the query and press Down before native debounce replaces the rows.
  await query.fill("no matching test task");
  assert.equal(
    await rows.count(),
    3,
    "expected the previous rows during debounce",
  );
  await page.keyboard.press("ArrowDown");
  assert.equal(
    await query.evaluate((input) => document.activeElement === input),
    true,
    "Down entered stale results after changing the query",
  );
  await page.keyboard.press("Enter");
  assert.equal(new URL(page.url()).hash, "#/search");
  await rows.first().waitFor({ state: "detached" });
  await query.fill("jack test");
  await rows.nth(2).waitFor();
  await motion("ArrowDown", 0);
  await rows.first().evaluate((row) => row.remove());
  await page.waitForFunction(() =>
    document.activeElement?.matches("search-page .search-field input[matinput]")
  );
  assert.equal(await query.inputValue(), "jack test");
  console.log(`PASS ${version}: removed results return focus to Search`);
} finally {
  await browser.close();
}
