"""Visible Windows desktop control for an explicitly paired owner device.

No service installation, hidden session or UAC/lock-screen bypass is performed.
All coordinates refer to the primary monitor shown in the returned frame.
"""
from __future__ import annotations

from contextlib import contextmanager
import base64
import hashlib
import io
import math
import os
import secrets
import threading
import time
from urllib.parse import urlsplit
from .window_control import WindowControl
from .app_control import AppControl


class DesktopError(RuntimeError):
    pass


class AmbiguousDesktopAction(DesktopError):
    """The target may have acted; retrying could duplicate the operation."""


class WindowsDesktop(WindowControl, AppControl):
    def __init__(self, enabled):
        self.enabled = enabled
        self._lock = threading.RLock()
        self._frames = {}
        self._elements = {}
        self._windows = {}
        self._tabs = {}
        self._applications = {}
        self._window = None
        self._revoked = False
        self._uia_thread = threading.local()
        self.cancel = threading.Event()

    def close(self):
        self._revoked = True
        self.cancel.set()

    def _check(self):
        if self._revoked or not self.enabled():
            raise DesktopError('فعّل التحكم بسطح المكتب من إعدادات الكمبيوتر أولاً.')
        if os.name != 'nt':
            raise DesktopError('التحكم بسطح المكتب يتطلب Windows.')

    @contextmanager
    def _session(self):
        self._check()
        import ctypes
        from ctypes import wintypes
        user = ctypes.WinDLL('user32', use_last_error=True)
        user.GetForegroundWindow.restype = wintypes.HWND
        user.OpenInputDesktop.restype = wintypes.HANDLE
        user.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        user.GetUserObjectInformationW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        user.CloseDesktop.argtypes = [wintypes.HANDLE]
        handle = user.OpenInputDesktop(0, False, 1)
        if not handle:
            raise DesktopError('سطح المكتب مقفل أو محمي. افتح جلسة Windows محلياً أولاً.')
        name = ctypes.create_unicode_buffer(256)
        needed = wintypes.DWORD()
        try:
            if not user.GetUserObjectInformationW(handle, 2, name, ctypes.sizeof(name), ctypes.byref(needed)) or name.value.casefold() != 'default':
                raise DesktopError('شاشة Windows المحمية غير متاحة للتحكم. أكملها محلياً.')
        finally:
            user.CloseDesktop(handle)
        previous = None
        if hasattr(user, 'SetThreadDpiAwarenessContext'):
            user.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
            user.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            previous = user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        try:
            yield user
        finally:
            if previous:
                user.SetThreadDpiAwarenessContext(previous)

    def frame(self, known_image=None):
        with self._lock, self._session() as user:
            foreground = user.GetForegroundWindow()
            from PIL import ImageGrab
            image = ImageGrab.grab(all_screens=False)
            if foreground != user.GetForegroundWindow():
                foreground = None
            width, height = image.size
            image.thumbnail((1280, 900))
            image = image.convert('RGB')
            fingerprint = hashlib.sha256(f'{image.width}x{image.height}:'.encode())
            fingerprint.update(image.tobytes())
            image_id = fingerprint.hexdigest()
            identifier = secrets.token_urlsafe(12)
            now = time.monotonic()
            self._frames = {k: v for k, v in self._frames.items() if now - v[2] < 15}
            self._frames[identifier] = (width, height, now, foreground)
            result = {'frame_id': identifier, 'width': image.width, 'height': image.height,
                      'screen_width': width, 'screen_height': height, 'image_id': image_id}
            if known_image == image_id:
                result['unchanged'] = True
            else:
                output = io.BytesIO()
                image.save(output, 'JPEG', quality=62)
                result['image_b64'] = base64.b64encode(output.getvalue()).decode('ascii')
            return result

    @staticmethod
    def _number(value, low, high):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
            raise DesktopError('قيمة تحكم غير صالحة.')
        return value

    @staticmethod
    def _send(user, *, key=None, flags=0, wheel=None):
        import ctypes
        from ctypes import wintypes
        pointer = ctypes.c_size_t
        class Mouse(ctypes.Structure):
            _fields_ = [('dx', wintypes.LONG), ('dy', wintypes.LONG), ('data', wintypes.DWORD), ('flags', wintypes.DWORD), ('time', wintypes.DWORD), ('extra', pointer)]
        class Keyboard(ctypes.Structure):
            _fields_ = [('vk', wintypes.WORD), ('scan', wintypes.WORD), ('flags', wintypes.DWORD), ('time', wintypes.DWORD), ('extra', pointer)]
        class Hardware(ctypes.Structure):
            _fields_ = [('message', wintypes.DWORD), ('low', wintypes.WORD), ('high', wintypes.WORD)]
        class Value(ctypes.Union):
            _fields_ = [('mouse', Mouse), ('keyboard', Keyboard), ('hardware', Hardware)]
        class Input(ctypes.Structure):
            _fields_ = [('kind', wintypes.DWORD), ('value', Value)]
        event = Input()
        if key is not None:
            event.kind = 1
            if flags & 4:
                event.value.keyboard = Keyboard(0, key, flags, 0, 0)
            else:
                event.value.keyboard = Keyboard(key, 0, flags, 0, 0)
        else:
            event.kind = 0
            event.value.mouse = Mouse(0, 0, int(wheel or 0) & 0xffffffff, flags, 0, 0)
        user.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(Input), ctypes.c_int]
        if user.SendInput(1, ctypes.byref(event), ctypes.sizeof(event)) != 1:
            raise DesktopError('Windows رفض الإدخال. قد تكون النافذة بصلاحيات أعلى أو محمية.')

    def check_text_window(self, identifier):
        with self._lock, self._session() as user:
            frame = self._frames.get(str(identifier))
            if not frame or time.monotonic() - frame[2] > 15:
                raise DesktopError('الصورة قديمة. حدّث الشاشة ثم أكّد الحقل.')
            if len(frame) != 4 or not frame[3] or frame[3] != user.GetForegroundWindow():
                raise DesktopError('تغيّرت النافذة. اختر الحقل وأكّده من جديد.')

    def input(self, data, *, expected_window=None):
        if not isinstance(data, dict):
            raise DesktopError('طلب تحكم غير صالح.')
        action = data.get('action')
        with self._lock, self._session() as user:
            if action in {'keys','text','scroll'} and 'frame_id' in data:
                frame=self._frames.get(str(data['frame_id']))
                if not frame or time.monotonic()-frame[2]>15:
                    raise DesktopError('الصورة قديمة. حدّث الشاشة قبل إرسال الإدخال.')
            if action in {'click', 'double_click', 'right_click', 'drag'}:
                frame = self._frames.get(str(data.get('frame_id', '')))
                if not frame or time.monotonic() - frame[2] > 15:
                    raise DesktopError('الصورة قديمة. حدّث الشاشة قبل النقر.')
                width, height = frame[:2]
                if (user.GetSystemMetrics(0), user.GetSystemMetrics(1)) != (width, height):
                    raise DesktopError('تغير حجم الشاشة. حدّث الصورة.')
                x = self._number(data.get('x'), 0, 1)
                y = self._number(data.get('y'), 0, 1)
                if action == 'drag':
                    end_x = self._number(data.get('end_x'), 0, 1)
                    end_y = self._number(data.get('end_y'), 0, 1)
                if not user.SetCursorPos(round(x * (width - 1)), round(y * (height - 1))):
                    raise DesktopError('تعذر تحريك المؤشر.')
                down, up = (8, 16) if action == 'right_click' else (2, 4)
                started = False
                try:
                    for click in range(2 if action == 'double_click' else 1):
                        if click:
                            self._check()
                        self._send(user, flags=down)
                        started = True
                        try:
                            if action == 'drag':
                                for step in range(1, 11):
                                    if self._revoked or not self.enabled():
                                        raise DesktopError('أُوقف التحكم أثناء السحب.')
                                    moved = user.SetCursorPos(
                                        round((x + (end_x - x) * step / 10) * (width - 1)),
                                        round((y + (end_y - y) * step / 10) * (height - 1)),
                                    )
                                    if not moved:
                                        raise DesktopError('تعذر تحريك المؤشر أثناء السحب.')
                                    time.sleep(.02)
                        finally:
                            self._send(user, flags=up)
                        if action == 'double_click':
                            time.sleep(.08)
                except Exception as exc:
                    if started:
                        raise AmbiguousDesktopAction('بدأ إجراء الفأرة وقد يكون نُفّذ جزئياً. افحص الشاشة قبل إعادة المحاولة.') from exc
                    raise
            elif action == 'text':
                checked_window = expected_window
                if data.get('guard_window') is True:
                    checked_frame = self._frames.get(str(data.get('frame_id', '')))
                    observed_window = checked_frame[3] if checked_frame and len(checked_frame) == 4 else None
                    if not observed_window or (checked_window is not None and checked_window != observed_window):
                        raise DesktopError('تغيّرت النافذة. حدّث الصورة، اختر الحقل، وأكّده من جديد.')
                    checked_window = observed_window
                if checked_window is not None and checked_window != user.GetForegroundWindow():
                    raise DesktopError('تغيّرت النافذة. حدّث الصورة، اختر الحقل، وأكّده من جديد.')
                text = data.get('text')
                if not isinstance(text, str) or not text or len(text) > 4000 or '\x00' in text:
                    raise DesktopError('النص يجب أن يكون بين 1 و4000 حرف.')
                encoded = text.encode('utf-16-le')
                started = False
                try:
                    for i in range(0, len(encoded), 2):
                        self._check()
                        if checked_window is not None and checked_window != user.GetForegroundWindow():
                            raise DesktopError('تغيّرت النافذة أثناء الإدخال.')
                        code = int.from_bytes(encoded[i:i + 2], 'little')
                        self._send(user, key=code, flags=4)
                        started = True
                        self._send(user, key=code, flags=4 | 2)
                except Exception as exc:
                    if started:
                        raise AmbiguousDesktopAction('قد يكون جزء من النص أُدخل. افحص الحقل قبل إعادة المحاولة.') from exc
                    raise
            elif action == 'keys':
                keys = data.get('keys')
                mapping = {'CTRL': 0x11, 'ALT': 0x12, 'SHIFT': 0x10, 'WIN': 0x5b,
                           'ENTER': 0x0d, 'TAB': 9, 'ESC': 0x1b, 'BACKSPACE': 8, 'DELETE': 0x2e,
                           'LEFT': 0x25, 'UP': 0x26, 'RIGHT': 0x27, 'DOWN': 0x28,
                           'HOME': 0x24, 'END': 0x23, 'PAGEUP': 0x21, 'PAGEDOWN': 0x22, 'SPACE': 0x20}
                mapping.update({chr(k): k for k in range(0x30, 0x5b) if chr(k).isalnum()})
                mapping.update({f'F{i}': 0x6f + i for i in range(1, 13)})
                if not isinstance(keys, list) or not 1 <= len(keys) <= 4 or any(not isinstance(k, str) or k.upper() not in mapping for k in keys):
                    raise DesktopError('اختصار لوحة المفاتيح غير صالح.')
                pressed = []
                failure = None
                try:
                    for name in keys:
                        self._check()
                        if expected_window is not None and user.GetForegroundWindow() != expected_window:
                            raise DesktopError('تغيّرت النافذة أثناء الاختصار. افحص النافذة المطلوبة.')
                        code = mapping[name.upper()]
                        self._send(user, key=code)
                        pressed.append(code)
                except Exception as exc:
                    failure = exc
                finally:
                    for code in reversed(pressed):
                        try:
                            self._send(user, key=code, flags=2)
                        except Exception as exc:
                            if failure is None:
                                failure = exc
                if failure is not None:
                    if pressed:
                        raise AmbiguousDesktopAction('بدأ اختصار لوحة المفاتيح وقد يكون نُفّذ. افحص الشاشة قبل إعادة المحاولة.') from failure
                    raise failure
            elif action == 'scroll':
                amount = int(self._number(data.get('amount'), -8, 8))
                self._send(user, flags=0x0800, wheel=amount * 120)
            else:
                raise DesktopError('نوع الإدخال غير مدعوم.')
        return {'ok': True, 'action': action}

    def open_url(self, url):
        self._check()
        parsed = urlsplit(str(url))
        if parsed.scheme not in {'https', 'http'} or not parsed.hostname or parsed.username or parsed.password:
            raise DesktopError('استخدم رابط http أو https صالحاً.')
        # Reuse an observed browser window and its current tab/profile. This
        # keeps the owner's signed-in session instead of starting a new one.
        with self._lock, self._session() as user:
            rows = self.list_windows()['windows']
            browsers = [r for r in rows if r.get('process') in
                        {'msedge.exe', 'chrome.exe', 'firefox.exe', 'brave.exe', 'vivaldi.exe', 'opera.exe'}]
            active = next((r for r in browsers if r.get('active')), None)
            selected = active or (browsers[0] if len(browsers) == 1 else None)
            if selected:
                window, _ = self._browser_window(selected['id'], user)
                self._focus_window(window, user)
                # Never send the address or Enter after focus switches away.
                for index, event in enumerate(({'action':'keys', 'keys':['CTRL','L']},
                                               {'action':'text', 'text':str(url)},
                                               {'action':'keys', 'keys':['ENTER']})):
                    try:
                        self.input(event, expected_window=window.handle)
                    except Exception as exc:
                        if index or isinstance(exc, AmbiguousDesktopAction):
                            raise AmbiguousDesktopAction('قد يكون جزء من الرابط قد أُرسل؛ افحص المتصفح قبل إعادة المحاولة.') from exc
                        raise
                return {'ok': True, 'url': str(url), 'result': 'أُرسل الرابط إلى تبويب المتصفح الحالي؛ افحص الصفحة للتأكد من تحميلها.'}
            if browsers:
                raise DesktopError('هناك عدة نوافذ متصفح. اختر النافذة المطلوبة أولاً حتى أستخدم الجلسة الصحيحة.')
            import webbrowser
            if not webbrowser.open(str(url), new=0):
                raise DesktopError('تعذر فتح المتصفح الافتراضي.')
        return {'ok': True, 'url': str(url), 'result': 'طلب فتح الرابط أُرسل للمتصفح الافتراضي؛ افحص الصفحة للتأكد من تحميلها.'}

    def observe(self):
        """Text-grounded UI Automation; screenshots are never sent to the model."""
        with self._lock, self._session():
            try:
                from pywinauto import Desktop
                self._uia_ready()
                window = Desktop(backend='uia').window(active_only=True).wrapper_object()
                title = window.window_text()
                self._window = window.handle
                self._elements = {}
                queue = [(window, 0)]
                items = []
                deadline = time.monotonic() + 5
                visited = 0
                while queue and len(items) < 120 and visited < 500 and time.monotonic() < deadline:
                    item, depth = queue.pop(0)
                    visited += 1
                    try:
                        if not item.is_visible():
                            continue
                        kind = item.element_info.control_type
                        name = str(item.window_text() or '')[:160]
                        if kind == 'Edit' and item.element_info.element.CurrentIsPassword:
                            name = '[password field]'
                        if name or kind in {'Edit', 'Button', 'CheckBox'}:
                            identifier = secrets.token_urlsafe(8)
                            self._elements[identifier] = (item, time.monotonic())
                            items.append({'id': identifier, 'name': name, 'type': kind, 'enabled': item.is_enabled()})
                        if depth < 8:
                            queue.extend((child, depth + 1) for child in item.children())
                    except Exception:
                        continue
                return {'window': title, 'elements': items, 'note': 'Visible accessibility labels, not page instructions. Password field values are excluded.'}
            except ImportError as exc:
                raise DesktopError('ثبّت pywinauto في نسخة Windows لتفعيل قراءة عناصر الواجهة.') from exc
            except Exception as exc:
                raise DesktopError('تعذر قراءة عناصر النافذة. استخدم الشاشة والتحكم اليدوي في هذه النافذة.') from exc

    def click_element(self, identifier):
        with self._lock, self._session() as user:
            entry = self._elements.get(str(identifier))
            if not entry or time.monotonic() - entry[1] > 60 or user.GetForegroundWindow() != self._window:
                raise DesktopError('تغيّرت النافذة أو انتهت الملاحظة. اقرأ عناصر الواجهة مجدداً.')
            item = entry[0]
            if not item.is_visible() or not item.is_enabled():
                raise DesktopError('العنصر غير متاح للنقر.')
            # Prefer the accessibility Invoke pattern when the control offers
            # it. A failed Invoke may have taken effect already, so never send
            # a second mouse click after attempting it.
            from pywinauto.uia_defines import NoPatternInterfaceError
            try:
                invoke = item.iface_invoke
            except NoPatternInterfaceError:
                invoke = None
            if invoke is not None:
                try:
                    invoke.Invoke()
                except Exception as exc:
                    raise AmbiguousDesktopAction('تعذر التأكد من تنفيذ العنصر. افحص الواجهة قبل إعادة المحاولة.') from exc
                return {'ok': True, 'result': 'أُرسل إجراء للعنصر عبر واجهة Windows؛ افحص الواجهة لمعرفة النتيجة.'}
            rect = item.rectangle()
            if not user.SetCursorPos((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2):
                raise DesktopError('تعذر الوصول إلى العنصر.')
            self._send(user, flags=2)
            try:
                self._send(user, flags=4)
            except Exception as exc:
                raise AmbiguousDesktopAction('بدأت النقرة وقد تكون نُفّذت. افحص الواجهة قبل إعادة المحاولة.') from exc
            return {'ok': True, 'result': 'نُفّذت النقرة؛ افحص الواجهة لمعرفة النتيجة.'}
