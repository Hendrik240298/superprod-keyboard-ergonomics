"""Verify the packaged shortcut search on unmodified, disposable app web assets."""

from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
from threading import Thread
import unittest

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).absolute().parents[1]
PROJECTS = ROOT.parents[1]
WEB_ROOT = Path(os.environ.get(
    "SP_WEB_ROOT", PROJECTS / "superprod-kanban/code/dist/host-source/dist/browser"
))
KEYBOARD_ZIP = ROOT / "dist/superprod-keyboard-ergonomics.zip"
KANBAN_ZIP = PROJECTS / "superprod-kanban/code/dist/project-kanban.zip"
THEME_CSS = PROJECTS / "superprod-theme/code/todoist-dark.css"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


@contextmanager
def serve_assets():
    assert (WEB_ROOT / "index.html").is_file(), "Set SP_WEB_ROOT to unmodified app web assets"
    with ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(QuietHandler, directory=WEB_ROOT)
    ) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def install_zip(page, name, path):
    manager = page.locator("plugin-management")
    manager.locator('input[type="file"]').set_input_files(path)
    consent = page.locator("dialog-confirm")
    plugin = manager.locator("mat-card").filter(
        has=page.locator("mat-card-title", has_text=name),
    )
    expect(consent.or_(plugin).first).to_be_visible(timeout=10_000)
    if consent.is_visible():
        consent.get_by_role("button", name=re.compile("Confirm|Install", re.I)).click()
    toggle = plugin.get_by_role("switch")
    if not toggle.is_checked():
        toggle.click()
    expect(toggle).to_be_checked()


class ShortcutSearchTests(unittest.TestCase):
    def test_question_mark_opens_searchable_native_help(self):
        with serve_assets() as url, sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(
                viewport={"width": 1280, "height": 800}, locale="en-US", color_scheme="dark"
            )
            page.set_default_timeout(8_000)
            page.add_init_script("""(() => {
                if (window !== window.top) return;
                for (const key of ['ONBOARDING_PRESET_DONE', 'ONBOARDING_HINTS_DONE',
                                   'IS_SHOW_TOUR', 'EXAMPLE_TASKS_CREATED']) {
                    localStorage.setItem('SUP_' + key, 'true');
                }
            })()""")
            page.goto(f"{url}/#/config")
            if os.environ.get("SP_TEST_THEME"):
                with page.expect_file_chooser() as chooser:
                    page.get_by_role("button", name="Install theme").click()
                chooser.value.set_files(THEME_CSS)
                page.wait_for_function(
                    "getComputedStyle(document.body).getPropertyValue('--td-sidebar').trim() === '#262626'"
                )
            page.get_by_role("tab", name=re.compile("Plugins")).click()
            install_zip(page, "Keyboard Ergonomics", KEYBOARD_ZIP)
            install_zip(page, "Project Kanban", KANBAN_ZIP)
            page.get_by_role("tab", name=re.compile("General")).click()
            page.get_by_text("Keyboard Shortcuts", exact=True).click()
            for name, binding in [
                ("Toggle project List / Kanban (project-kanban)", "Alt+V"),
                ("Go to Inbox (superprod-vim-motions)", "Shift+I"),
            ]:
                field = page.get_by_role("textbox", name=name, exact=True)
                field.press(binding)
                expect(field).to_have_value(binding)
                field.press("Tab")

            today = f"{url}/#/tag/TODAY/tasks"
            page.goto(today)
            expect(page.locator("main-header")).to_be_visible()
            page.set_viewport_size({"width": 900, "height": 460})
            previous = page.locator("main-header button:visible").first
            previous.focus()
            page.keyboard.press("?")
            dialog = page.locator("dialog-keyboard-shortcuts")
            expect(dialog).to_be_visible()
            search = dialog.get_by_role("searchbox", name="Search shortcuts")
            close = dialog.get_by_role("button", name="Close", exact=True)
            expect(search).to_be_focused()
            expect(close).to_be_in_viewport()
            if os.environ.get("SP_TEST_THEME"):
                expect(search).to_have_css("background-color", "rgb(36, 36, 36)")
                expect(search).to_have_css("outline-color", "rgb(240, 127, 117)")
                page.keyboard.press("Tab")
                content = dialog.locator("mat-dialog-content")
                expect(content).to_be_focused()
                expect(content).to_have_css("outline-style", "none")
                surface = page.locator(".mat-mdc-dialog-surface").filter(has=dialog)
                expect(surface).to_have_css("outline-style", "solid")
                expect(surface).to_have_css("outline-offset", "-2px")
                page.keyboard.press("Shift+Tab")
                expect(search).to_be_focused()

            rows = dialog.locator("tbody tr:visible")
            unfiltered = rows.count()
            self.assertGreater(unfiltered, 20)
            opened_box = dialog.bounding_box()
            search_y = search.bounding_box()["y"]
            close_y = close.bounding_box()["y"]
            page.keyboard.type("unschedule")
            expect(rows).to_have_count(2)
            expect(rows.last).to_contain_text("Unschedule task")
            expect(rows.last.locator("kbd")).to_have_text("U")
            if os.environ.get("SP_TEST_THEME"):
                for prop in ("width", "height", "x", "y"):
                    self.assertAlmostEqual(dialog.bounding_box()[prop], opened_box[prop], delta=1)
                self.assertAlmostEqual(search.bounding_box()["y"], search_y, delta=1)
                self.assertAlmostEqual(close.bounding_box()["y"], close_y, delta=1)

            search.fill("plugin kanban")
            expect(rows).to_have_count(2)
            expect(rows.first).to_contain_text("Plugin Shortcuts", ignore_case=True)
            expect(rows.last).to_contain_text("Toggle project List / Kanban")
            expect(rows.last.locator("kbd")).to_have_text("Alt+V")

            search.fill("shift+i inbox")
            expect(rows).to_have_count(2)
            expect(rows.last).to_contain_text("Go to Inbox")
            expect(rows.last.locator("kbd")).to_have_text("Shift+I")

            search.fill("zzzz-no-shortcut")
            expect(rows).to_have_count(0)
            expect(dialog.get_by_role("status")).to_have_text("No matching shortcuts")
            if os.environ.get("SP_TEST_THEME"):
                for prop in ("width", "height", "x", "y"):
                    self.assertAlmostEqual(dialog.bounding_box()[prop], opened_box[prop], delta=1)
            search.fill("")
            expect(rows).to_have_count(unfiltered)
            if os.environ.get("SP_TEST_THEME"):
                page.set_viewport_size({"width": 375, "height": 640})
                expect(search).to_be_in_viewport()
                narrow_box = dialog.bounding_box()
                self.assertLessEqual(narrow_box["width"], 375)
                search.fill("unschedule")
                expect(rows).to_have_count(2)
                for prop in ("width", "height", "x", "y"):
                    self.assertAlmostEqual(dialog.bounding_box()[prop], narrow_box[prop], delta=1)
                page.set_viewport_size({"width": 900, "height": 460})

            page.keyboard.press("Escape")
            expect(dialog).to_have_count(0)
            expect(previous).to_be_focused()
            page.keyboard.press("?")
            expect(search).to_be_focused()
            expect(search).to_have_value("")
            expect(rows).to_have_count(unfiltered)
            close.click()
            expect(dialog).to_have_count(0)

            page.set_viewport_size({"width": 1280, "height": 800})
            page.goto(f"{url}/#/config")
            page.get_by_role("tab", name=re.compile("Plugins")).click()
            plugin = page.locator("plugin-management mat-card").filter(
                has=page.locator("mat-card-title", has_text="Keyboard Ergonomics"),
            )
            toggle = plugin.get_by_role("switch")
            toggle.click()
            expect(toggle).not_to_be_checked()
            page.goto(today)
            expect(page.locator("main-header")).to_be_visible()
            page.keyboard.press("?")
            expect(dialog).to_be_visible()
            expect(search).to_have_count(0)
            expect(dialog.get_by_role("row", name="Unschedule task U")).to_be_visible()
            browser.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
