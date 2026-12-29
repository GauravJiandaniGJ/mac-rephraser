"""
Tests for rephrase.py - hotkey detection and the rephrase workflow.
"""

import pytest
from types import SimpleNamespace

from pynput.keyboard import Key, KeyCode

R_KEY_CODE = 15


def r_key(char="r"):
    """Build the R key as pynput reports it for the given character."""
    return KeyCode.from_char(char, vk=R_KEY_CODE)


@pytest.fixture
def hotkey(monkeypatch):
    """Start the real hotkey listener code with a fake keyboard, clock and thread."""
    from rephrase import RephraseApp

    triggered = []
    callbacks = {}
    clock = [1000.0]

    class FakeListener:
        def __init__(self, on_press, on_release):
            callbacks["press"] = on_press
            callbacks["release"] = on_release

        def start(self):
            pass

    class FakeThread:
        def __init__(self, target, args=(), daemon=None):
            self.target = target
            self.args = args

        def start(self):
            self.target(*self.args)

    def mock_do_rephrase(with_screenshot=False):
        triggered.append(with_screenshot)

    monkeypatch.setattr("rephrase.keyboard.Listener", FakeListener)
    monkeypatch.setattr("rephrase.threading.Thread", FakeThread)
    monkeypatch.setattr("time.time", lambda: clock[0])
    monkeypatch.setattr("time.sleep", lambda x: None)

    app = SimpleNamespace(is_processing=False, do_rephrase=mock_do_rephrase)
    RephraseApp.start_hotkey_listener(app)

    def press(*keys):
        for key in keys:
            callbacks["press"](key)

    def release(*keys):
        for key in keys:
            callbacks["release"](key)

    return SimpleNamespace(
        app=app, triggered=triggered, clock=clock, press=press, release=release
    )


class TestHotkey:
    """Tests for the two hotkey combinations"""

    @pytest.mark.parametrize("char", ["r", "®"])
    def test_plain_hotkey_has_no_screenshot(self, hotkey, char):
        """Ctrl+Option+R should rephrase without a screenshot"""
        hotkey.press(Key.ctrl, Key.alt, r_key(char))

        assert hotkey.triggered == [False]

    @pytest.mark.parametrize("char", ["r", "R", "®", "‰"])
    @pytest.mark.parametrize("shift", [Key.shift, Key.shift_r])
    def test_shift_hotkey_has_screenshot(self, hotkey, shift, char):
        """Ctrl+Option+Shift+R should rephrase with a screenshot, for either Shift key"""
        hotkey.press(Key.ctrl, Key.alt, shift, r_key(char))

        assert hotkey.triggered == [True]

    def test_modifier_order_does_not_matter(self, hotkey):
        """Shift can be pressed before Ctrl and Option"""
        hotkey.press(Key.shift, Key.alt_r, Key.ctrl_r, r_key("‰"))

        assert hotkey.triggered == [True]

    @pytest.mark.parametrize("keys", [
        (Key.ctrl, r_key()),
        (Key.alt, r_key("®")),
        (Key.shift, r_key("R")),
        (Key.ctrl, Key.shift, r_key("R")),
        (Key.alt, Key.shift, r_key("‰")),
        (Key.ctrl, Key.alt, Key.shift),
        (Key.ctrl, Key.alt, Key.shift, KeyCode.from_char("t", vk=17)),
    ])
    def test_incomplete_combo_does_nothing(self, hotkey, keys):
        """Missing a modifier or pressing another key should not trigger"""
        hotkey.press(*keys)

        assert hotkey.triggered == []

    def test_released_shift_is_not_remembered(self, hotkey):
        """Shift used earlier for typing must not send a screenshot"""
        hotkey.press(Key.shift, r_key("R"))
        hotkey.release(r_key("R"), Key.shift)
        hotkey.press(Key.ctrl, Key.alt, r_key("®"))

        assert hotkey.triggered == [False]

    @pytest.mark.parametrize("first,second", [
        (Key.shift, Key.shift_r), (Key.shift_r, Key.shift),
    ])
    def test_overlapping_shift_keys_do_not_send_screenshot(self, hotkey, first, second):
        """
        BUG: when both Shift keys overlap, pynput reports letting go of the first
        one as another press, and only the last one as a release. The first then
        stayed "held", so the plain hotkey sent a screenshot.
        """
        hotkey.press(first, second)
        hotkey.press(first)  # First Shift let go, reported as a press
        hotkey.release(second)
        hotkey.press(Key.ctrl, Key.alt, r_key("®"))

        assert hotkey.triggered == [False]

    @pytest.mark.parametrize("pressed,released", [
        ("r", "®"), ("®", "r"), ("‰", "R"), ("R", "r"), ("‰", "r"),
    ])
    def test_r_is_not_stuck_when_modifiers_released_first(self, hotkey, pressed, released):
        """
        BUG: R can be released as a different character than it was pressed as,
        when a modifier is let go first. R then stayed "held", so pressing only
        Ctrl+Option later fired the hotkey.
        """
        hotkey.press(r_key(pressed))
        hotkey.release(r_key(released))
        hotkey.press(Key.ctrl, Key.alt)

        assert hotkey.triggered == []

    def test_debounce_ignores_quick_second_press(self, hotkey):
        """Second trigger within one second should be ignored, later ones accepted"""
        combo = (Key.ctrl, Key.alt, Key.shift, r_key("‰"))

        hotkey.press(*combo)
        hotkey.release(*combo)
        hotkey.clock[0] += 0.5
        hotkey.press(*combo)
        assert hotkey.triggered == [True]

        hotkey.release(*combo)
        hotkey.clock[0] += 1.0
        hotkey.press(*combo)
        assert hotkey.triggered == [True, True]

    def test_ignored_while_processing(self, hotkey):
        """Hotkey should do nothing while a rephrase is running"""
        hotkey.app.is_processing = True
        hotkey.press(Key.ctrl, Key.alt, Key.shift, r_key("‰"))

        assert hotkey.triggered == []


@pytest.fixture
def workflow(monkeypatch):
    """Run the real do_rephrase with every outside effect replaced and recorded."""
    from rephrase import RephraseApp

    steps = []
    state = {"screenshot": "c2NyZWVu", "selected": "yes done"}

    def mock_capture():
        steps.append("capture")
        return state["screenshot"]

    def mock_selected():
        steps.append("copy")
        return state["selected"]

    def mock_rephrase(text, screenshot=None):
        steps.append(("api", text, screenshot))
        return "Yes, done."

    def mock_paste(text):
        steps.append(("paste", text))
        return True

    monkeypatch.setattr("rephrase.capture_screenshot", mock_capture)
    monkeypatch.setattr("rephrase.get_selected_text", mock_selected)
    monkeypatch.setattr("rephrase.rephrase_text", mock_rephrase)
    monkeypatch.setattr("rephrase.paste_text", mock_paste)
    monkeypatch.setattr("rephrase.record_rephrase", lambda: steps.append("record"))
    monkeypatch.setattr("rephrase.notify", lambda title, message="": steps.append(("notify", message)))

    app = SimpleNamespace(
        is_processing=False,
        title="R✎",
        status_item=SimpleNamespace(title="Status: Ready"),
        _update_usage_display=lambda: None,
    )

    def run(**kwargs):
        RephraseApp.do_rephrase(app, **kwargs)
        return steps

    return SimpleNamespace(run=run, state=state, app=app)


class TestRephraseWorkflow:
    """Tests for do_rephrase with and without a screenshot"""

    def test_plain_workflow_never_captures(self, workflow):
        """Without Shift, no screenshot is taken and the steps are unchanged"""
        assert workflow.run() == [
            "copy",
            ("notify", "Rephrasing..."),
            ("api", "yes done", None),
            ("paste", "Yes, done."),
            "record",
            ("notify", "Text replaced!"),
        ]

    def test_screenshot_taken_before_copy_and_notification(self, workflow):
        """Screenshot comes first, so our own notification is never in it"""
        steps = workflow.run(with_screenshot=True)

        assert steps[:4] == [
            "capture",
            "copy",
            ("notify", "Rephrasing with screenshot..."),
            ("api", "yes done", "c2NyZWVu"),
        ]

    def test_failed_screenshot_still_rephrases(self, workflow):
        """Should rephrase without the screenshot and tell the user"""
        workflow.state["screenshot"] = None
        steps = workflow.run(with_screenshot=True)

        messages = [step[1] for step in steps if step[0] == "notify"]
        assert "without screenshot" in messages[0]
        assert "Screen Recording" in messages[0]
        assert ("api", "yes done", None) in steps
        assert ("paste", "Yes, done.") in steps

    def test_nothing_selected_never_calls_api(self, workflow):
        """A screenshot must not be sent when no text is selected"""
        workflow.state["selected"] = None
        steps = workflow.run(with_screenshot=True)

        assert steps == ["capture", "copy", ("notify", "No text selected")]
        assert workflow.app.is_processing is False
        assert workflow.app.status_item.title == "Status: Ready"
