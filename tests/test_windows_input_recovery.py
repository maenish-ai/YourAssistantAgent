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
