"""Opt-in desktop workflow for an independently reviewed offline generator."""
import queue
import threading
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from ..capabilities.image_generation import LocalImages
from .image_delivery import review_image


def install_images(chat, review, **options):
    generator = LocalImages(chat.db, review, **options)
    button = ttk.Button(chat._v300_history_button.master, text=chat.t('صورة محلية', 'Local image'),
                        command=lambda: ImageDialog(chat, generator))
    button.pack(side='left', padx=4)
    return button


class ImageDialog(tk.Toplevel):
    def __init__(self, chat, generator):
        super().__init__(chat)
        self.chat = chat
        self.generator = generator
        self.sid = chat.session_id
        self.security = chat.db._memory_security
        self.epoch = getattr(self.security, 'unlock_generation', None)
        self.cancelled = threading.Event()
        self.results = queue.SimpleQueue()
        self.prompt = None
        self.started = False
        self.bind('<Destroy>', lambda e: self.cancelled.set() if e.widget is self else None)
        self.bind('<Escape>', lambda _: self.destroy())
        if not self._current():
            self.destroy()
            return
        self.transient(chat.winfo_toplevel())
        self.title(chat.t('توليد صورة محليًا', 'Generate a local image'))
        self.status = ttk.Label(self, wraplength=470, text=chat.t(
            'اكتب وصفًا من ١ إلى ١٥٠٠ محرف.', 'Enter an image prompt of 1 to 1,500 characters.'))
        self.status.pack(pady=8)
        self.content = ScrolledText(self, width=55, height=8, wrap='word', exportselection=False)
        self.content.pack(padx=10)
        self.size = ttk.Combobox(self, state='readonly', values=('512', '768', '1024'))
        self.size.current(0)
        self.size.pack(pady=6)
        self.action = ttk.Button(self, text=chat.t('مراجعة', 'Review'), command=self._advance)
        self.action.pack(pady=6)
        self.grab_set()
        self.after(100, self._poll)

    def _current(self):
        try:
            if (self.cancelled.is_set() or self.chat.session_id != self.sid
                    or self.chat.db is not self.generator.db or self.epoch is None
                    or self.chat.db._memory_security is not self.security or not self.security.unlocked
                    or self.security.unlock_generation != self.epoch):
                return False
            session = self.chat.db.get_session(self.sid)
            return bool(session and not session.get('is_private') and session.get('memory_enabled')
                        and not self.cancelled.is_set())
        except Exception:
            return False

    def _advance(self):
        if self.started:
            return
        if not self._current():
            self.destroy()
            return
        text = self.content.get('1.0', 'end-1c')
        size = (int(self.size.get()),) * 2
        if self.prompt is None:
            try:
                self.prompt = self.generator.prepare(text, size)
            except ValueError:
                self.status.configure(text=self.chat.t('تحقق من الوصف وتوفر المولّد.',
                                                       'Check the prompt and generator availability.'))
                return
            self.content.configure(state='disabled')
            self.size.configure(state='disabled')
            self.status.configure(text=f'{self.prompt.provider_id} · {size[0]} × {size[1]} · ' + self.chat.t(
                'صورة واحدة محليًا دون رسوم. راجع الوصف قبل الموافقة.',
                'One local image at zero charge. Review the prompt before approving.'))
            self.action.configure(text=self.chat.t('موافقة وتوليد', 'Approve and generate'))
            return
        if (text, size) != (self.prompt.text, self.prompt.size):
            self.destroy()
            return
        self.started = True
        self.action.configure(state='disabled')
        self.status.configure(text=self.chat.t('جارٍ التوليد محليًا…', 'Generating locally…'))
        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        try:
            result = self.generator.run(self.prompt, confirmed=True, current=self._current)
        except Exception:
            result = None
        if not self.cancelled.is_set():
            self.results.put(result)

    def _poll(self):
        if not self._current():
            self.destroy()
            return
        try:
            result = self.results.get_nowait()
        except queue.Empty:
            self.after(150, self._poll)
            return
        message = self.chat.t('لم يُؤكّد حفظ صورة. لن يُعاد الطلب تلقائيًا.',
                              'No image save confirmed. No automatic retry.')
        if result is not None:
            try:
                path = review_image(self, *result, self.prompt.size, current=self._current)
                if path:
                    message = self.chat.t('حُفظ ', 'Saved ') + path.name
            except (OSError, ValueError, RuntimeError, tk.TclError):
                pass
        if self._current():
            self.chat.status.configure(text=message)
        if self.winfo_exists():
            self.destroy()

    def t(self, ar, en):
        return self.chat.t(ar, en)
