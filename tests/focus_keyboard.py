"""Verify the packaged Focus Mode keyboard workflow on disposable app web assets."""

import re
import unittest

from playwright.sync_api import expect, sync_playwright

from shortcut_search import KEYBOARD_ZIP, install_zip, serve_assets


class FocusKeyboardTests(unittest.TestCase):
    def setUp(self):
        self.url = self.enterContext(serve_assets())
        pw = self.enterContext(sync_playwright())
        self.browser = pw.chromium.launch()
        self.addCleanup(self.browser.close)
        self.page = self.browser.new_page(viewport={"width": 1280, "height": 800})
        self.page.set_default_timeout(8_000)
        self.page.add_init_script("""(() => {
            if (window !== window.top) return;
            for (const key of ['ONBOARDING_PRESET_DONE', 'ONBOARDING_HINTS_DONE',
                               'IS_SHOW_TOUR', 'EXAMPLE_TASKS_CREATED']) {
                localStorage.setItem('SUP_' + key, 'true');
            }
        })()""")
        self.page.goto(f"{self.url}/#/config")
        self.page.get_by_role("tab", name=re.compile("Plugins")).click()
        install_zip(self.page, "Keyboard Ergonomics", KEYBOARD_ZIP)
        self.page.get_by_role("tab", name=re.compile("General")).click()
        self.overlay = self.page.locator("focus-mode-overlay")
        self.hint = self.page.locator("mat-snack-bar-container").get_by_text(
            "Open focus setup for focused task", exact=False
        )

    def assign_focus_shortcut(self):
        self.page.get_by_text("Keyboard Shortcuts", exact=True).click()
        field = self.page.get_by_role(
            "textbox", name="Open focus setup for focused task (superprod-vim-motions)"
        )
        field.press("Alt+F")
        expect(field).to_have_value("Alt+F")
        field.press("Tab")

    def open_today(self, enable_focus_mode=True):
        if enable_focus_mode:
            self.page.get_by_text("App Features", exact=True).click()
            focus_mode = self.page.get_by_role("switch", name="Focus mode", exact=True)
            if not focus_mode.is_checked():
                focus_mode.click()
            expect(focus_mode).to_be_checked()
        self.page.goto(f"{self.url}/#/tag/TODAY/tasks")
        expect(self.page.locator("main-header")).to_be_visible()

    def add_task(self, title):
        self.page.keyboard.press("Shift+A")
        editor = self.page.get_by_role("combobox", name=re.compile("A task title"))
        expect(editor).to_be_focused()
        self.page.keyboard.insert_text(title)
        self.page.keyboard.press("Enter")
        row = self.page.locator("task").filter(has_text=title)
        expect(row).to_be_visible()
        task_id = row.get_attribute("data-task-id")
        self.page.keyboard.press("Escape")
        expect(editor).to_have_count(0)
        return self.page.locator(f'task[data-task-id="{task_id}"]')

    def test_focused_task_shortcut_prepares_that_task_and_enter_starts(self):
        self.assign_focus_shortcut()
        self.open_today()
        target = self.add_task("Keyboard focus target")
        other = self.add_task("Previously tracked")
        other.focus()
        self.page.keyboard.press("y")
        expect(other).to_have_class(re.compile(r"\bisCurrent\b"))
        # Starting tracking can rerender or move task rows during animation.
        expect(self.page.locator("task.ng-animating")).to_have_count(0)
        target.focus()
        expect(target).to_be_focused()
        self.page.keyboard.press("Alt+F")
        expect(self.overlay.locator("task-title")).to_contain_text("Keyboard focus target")
        start = self.overlay.get_by_role("button", name="Start focus session", exact=True)
        expect(start).to_be_focused()
        expect(start).to_have_css("outline-style", "solid")
        self.page.keyboard.press("Tab")
        expect(self.overlay.get_by_role("button", name="Close", exact=True)).to_be_focused()
        self.page.keyboard.press("Shift+Tab")
        expect(start).to_be_focused()
        self.page.keyboard.press("Enter")
        pause = self.overlay.get_by_role("button", name="Pause session")
        expect(pause).to_be_focused()
        self.page.keyboard.press("Space")
        expect(self.overlay.get_by_role("button", name="Resume session")).to_be_focused()
        self.page.keyboard.press("Space")
        expect(pause).to_be_focused()
        self.page.keyboard.press("Escape")
        expect(self.overlay).to_have_count(0)
        expect(target).to_be_focused()
        expect(target).to_have_class(re.compile(r"\bisCurrent\b"))
        expect(self.hint).to_have_count(0)

    def test_native_entry_allows_picking_a_task_and_editing_duration_by_keyboard(self):
        self.open_today()
        self.add_task("Pick this task")
        # Enter from the native header, without a tracked task.
        entry = self.page.get_by_role("button", name="Enter focus mode", exact=True)
        entry.focus()
        self.page.keyboard.press("Enter")
        choose = self.overlay.locator(".select-task-cta")
        expect(choose).to_be_focused()
        self.page.keyboard.press("Enter")
        task_search = self.overlay.locator("focus-mode-task-selector input")
        expect(task_search).to_be_focused()
        self.page.keyboard.type("Pick this")
        option = self.page.get_by_role("option", name=re.compile("Pick this task"))
        expect(option).to_be_visible()
        self.page.keyboard.press("ArrowDown")
        self.page.keyboard.press("Enter")
        expect(self.overlay.locator("task-title")).to_contain_text("Pick this task")
        start = self.overlay.get_by_role("button", name="Start focus session", exact=True)
        expect(start).to_be_focused()

        # Native mode switching and text entry should not be overridden.
        mode = self.overlay.get_by_role("radio", checked=True)
        for _ in range(8):
            self.page.keyboard.press("Shift+Tab")
            if mode.evaluate("(el) => el === document.activeElement"):
                break
        expect(mode).to_be_focused()
        self.page.keyboard.press("End")
        expect(mode).to_contain_text("Countdown")
        duration = self.overlay.locator("input-duration-slider input")
        switch = self.overlay.locator(".task-side-btn--switch")
        self.page.keyboard.press("Tab")
        expect(switch).to_be_focused()
        expect(switch).to_have_css("opacity", "1")
        for _ in range(8):
            self.page.keyboard.press("Tab")
            if duration.evaluate("(el) => el === document.activeElement"):
                break
        expect(duration).to_be_focused()
        expect(duration).to_have_css("outline-style", "solid")
        self.page.keyboard.press("Control+A")
        self.page.keyboard.type("12m")
        self.page.keyboard.press("Enter")
        expect(start).to_be_focused()
        expect(duration).to_have_value(re.compile("12"))
        self.page.keyboard.press("Escape")
        expect(self.overlay).to_have_count(0)
        expect(entry).to_be_focused()

    def test_shortcut_does_not_change_tracking_if_focus_mode_is_disabled(self):
        self.assign_focus_shortcut()
        self.open_today(enable_focus_mode=False)
        expect(self.page.get_by_role("button", name="Enter focus mode")).to_have_count(0)
        target = self.add_task("Keep tracking unchanged")
        target.focus()
        self.page.keyboard.press("Alt+F")
        expect(self.page.get_by_text("Enable Focus Mode in Settings")).to_be_visible()
        expect(self.hint).to_have_count(0)
        expect(target).not_to_have_class(re.compile(r"\bisCurrent\b"))
        expect(self.overlay).to_have_count(0)

    def test_unassigned_shortcut_explains_setup_once_and_links_to_settings(self):
        self.open_today()
        expect(self.hint).to_contain_text("Settings → Keyboard Shortcuts → Plugin Shortcuts")
        expect(self.hint).to_contain_text("Alt+F")
        setup = self.page.locator("mat-snack-bar-container").get_by_role(
            "button", name="Open Settings"
        )
        setup.press("Enter")
        expect(self.page).to_have_url(re.compile(r"#/config$"))
        self.open_today(enable_focus_mode=False)
        expect(self.hint).not_to_be_visible()
        self.page.reload()
        expect(self.page.locator("main-header")).to_be_visible()
        expect(self.hint).not_to_be_visible()


if __name__ == "__main__":
    unittest.main(verbosity=2)
