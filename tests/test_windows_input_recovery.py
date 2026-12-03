from contextlib import contextmanager
import time
from types import SimpleNamespace

import pytest

from yaa_lite.remote.desktop import AmbiguousDesktopAction, DesktopError, WindowsDesktop


@pytest.fixture
def desktop(monkeypatch):
    control = WindowsDesktop(lambda: True)
    user = SimpleNamespace(
        GetSystemMetrics=lambda index: (1920, 1080)[index],
        SetCursorPos=lambda x, y: True,
    )

    @contextmanager
    def session():
        yield user

    monkeypatch.setattr(control, '_session', session)
    monkeypatch.setattr(control, '_check', lambda: None)
    control._frames['frame'] = (1920, 1080, time.monotonic())
    return control, user


def test_failed_key_release_does_not_leave_remaining_modifiers_unreleased(desktop, monkeypatch):
    control, _ = desktop
    events = []

    def send(user, *, key, flags=0):
        events.append((key, flags))
        if key == 76 and flags == 2:
            raise DesktopError('key-up rejected')

    monkeypatch.setattr(control, '_send', send)
    with pytest.raises(AmbiguousDesktopAction) as error:
        control.input({'action': 'keys', 'keys': ['CTRL', 'SHIFT', 'L']})
    assert str(error.value.__cause__) == 'key-up rejected'
    assert events == [(17, 0), (16, 0), (76, 0), (76, 2), (16, 2), (17, 2)]


def test_rejected_first_press_preserves_original_error(desktop, monkeypatch):
    control, _ = desktop
    rejection = DesktopError('press rejected')

    def send(user, **event):
        raise rejection

    monkeypatch.setattr(control, '_send', send)
    with pytest.raises(DesktopError) as error:
        control.input({'action': 'keys', 'keys': ['CTRL']})
    assert error.value is rejection


def test_shortcut_revocation_stops_new_presses_but_releases_modifier(desktop, monkeypatch):
    control, _ = desktop
    events = []

    def check():
        if control.cancel.is_set():
            raise DesktopError('desktop access revoked')

    def send(_user, *, key, flags=0):
        events.append((key, flags))
        control.close()

    monkeypatch.setattr(control, '_check', check)
    monkeypatch.setattr(control, '_send', send)
    with pytest.raises(AmbiguousDesktopAction):
        control.input({'action': 'keys', 'keys': ['CTRL', 'L']})
    assert events == [(17, 0), (17, 2)]


@pytest.mark.parametrize('action', ['double_click', 'drag'])
def test_partial_pointer_operation_is_not_reported_as_success(desktop, monkeypatch, action):
    control, user = desktop
    events = []

    def send(user, *, flags):
        events.append(flags)
        if action == 'double_click' and events == [2, 4, 2]:
            raise DesktopError('second click rejected')

    moves = iter([True, False])
    monkeypatch.setattr(user, 'SetCursorPos', lambda x, y: next(moves))
    monkeypatch.setattr(control, '_send', send)
    with pytest.raises(AmbiguousDesktopAction):
        control.input({'action': action, 'frame_id': 'frame', 'x': 0, 'y': 0, 'end_x': 1, 'end_y': 1})
    assert events == ([2, 4, 2] if action == 'double_click' else [2, 4])


def test_browser_shortcut_checks_foreground_between_keys(desktop, monkeypatch):
    control, user = desktop
    foreground = 42
    events = []

    def send(_user, *, key, flags=0):
        nonlocal foreground
        events.append((key, flags))
        if key == 17 and flags == 0:
            foreground = 77

    monkeypatch.setattr(user, 'GetForegroundWindow', lambda: foreground, raising=False)
    monkeypatch.setattr(control, '_browser_window', lambda _identifier, _user: (SimpleNamespace(handle=42), 123))
    monkeypatch.setattr(control, '_focus_window', lambda _window, _user: None)
    monkeypatch.setattr(control, '_send', send)
    with pytest.raises(AmbiguousDesktopAction):
        control.browser_action('close_tab')
    assert events == [(17, 0), (17, 2)]


def test_browser_navigation_stops_mid_address_if_foreground_changes(desktop, monkeypatch):
    control, user = desktop
    foreground = 42
    events = []

    def send(_user, *, key, flags=0):
        nonlocal foreground
        events.append((key, flags, foreground))
        if key == ord('h') and flags == 6:
            foreground = 77

    monkeypatch.setattr(user, 'GetForegroundWindow', lambda: foreground, raising=False)
    monkeypatch.setattr(control, 'list_windows', lambda: {'windows': [
        {'id': 'browser', 'process': 'chrome.exe', 'active': True},
    ]})
    monkeypatch.setattr(control, '_browser_window', lambda *_: (SimpleNamespace(handle=42), 123))
    monkeypatch.setattr(control, '_focus_window', lambda *_: None)
    monkeypatch.setattr(control, '_send', send)

    with pytest.raises(AmbiguousDesktopAction):
        control.open_url('https://example.test')
    assert events == [(17, 0, 42), (76, 0, 42), (76, 2, 42), (17, 2, 42),
                      (ord('h'), 4, 42), (ord('h'), 6, 42)]


def test_tab_close_rejects_focus_changed_by_selection(desktop, monkeypatch):
    control, user = desktop
    foreground = 42

    def select():
        nonlocal foreground
        foreground = 77

    window = SimpleNamespace(handle=42, process_id=lambda: 123)
    tab = SimpleNamespace(is_visible=lambda: True, select=select, is_selected=lambda: True)
    control._tabs['observed-tab'] = (tab, window, 123, time.monotonic())
    monkeypatch.setattr(user, 'GetForegroundWindow', lambda: foreground, raising=False)
    monkeypatch.setattr(control, '_focus_window', lambda _window, _user: None)
    monkeypatch.setattr(control, '_send', lambda *a, **kw: pytest.fail('shortcut sent outside the observed window'))
    with pytest.raises(AmbiguousDesktopAction):
        control.tab_action('observed-tab', 'close')
    assert 'observed-tab' in control._tabs
