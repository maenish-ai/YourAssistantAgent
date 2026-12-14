"""Optional local approval window. No chat, remote or model submission hook."""
from __future__ import annotations

from pathlib import Path
import queue
import sqlite3
import threading
import tkinter as tk
from tkinter import filedialog, ttk
from tkinter.scrolledtext import ScrolledText
from uuid import uuid4

from ..security.manager import SecurityError
from ..capabilities.translation import DeepLFreeTranslator, TranslationResult, save_translation


def install_translation(chat, review):
    """Trusted desktop setup only, after independent review of the provider offer."""
    translator = DeepLFreeTranslator(chat.db, review)
    button = ttk.Button(chat._v300_history_button.master, text=chat.t('ترجمة', 'Translate'))

    def open_dialog():
        if not chat.busy and not chat._v300_mic_active and chat._v300_branch_cancel is None:
            try:
                if translator.needs_credential():
                    CredentialDialog(chat, translator)
                else:
                    TranslationDialog(chat, translator)
            except SecurityError:
                chat.status.configure(text=chat.t('تعذّر فتح الخزنة.', 'Unable to open the vault.'))

    button.configure(command=open_dialog)
    button.pack(side='left', padx=4)
    return button


class CredentialDialog(tk.Toplevel):
    """One explicit save. Never prefill, reveal, echo or send the credential."""

    def __init__(self, chat, translator):
        super().__init__(chat)
        self.chat = chat
        self.translator = translator
        self.sid = chat.session_id
        self.security = chat.db._memory_security
        self.generation = self.security.unlock_generation
        self.transient(chat.winfo_toplevel())
        self.title(chat.t('إعداد الترجمة', 'Translation setup'))
        ttk.Label(self, wraplength=400, text=chat.t(
            'أدخل مفتاح DeepL API Free للحساب المعتمد فقط. سيُحفظ مشفّرًا في هذا الملف الشخصي. لا تُرسل أي بيانات عند الحفظ.',
            'Enter the DeepL API Free key for the reviewed account. It will be encrypted in this profile. Saving sends no data.'
        )).pack(padx=16, pady=10)
        self.entry = ttk.Entry(self, show='*', width=42, exportselection=False)
        self.entry.pack(padx=16, pady=8)
        controls = ttk.Frame(self)
        controls.pack(fill='x', padx=16, pady=10)
        self.save = ttk.Button(controls, text=chat.t('حفظ مشفّر', 'Save encrypted'), command=self._save)
        self.save.pack(side='right')
        ttk.Button(controls, text=chat.t('إلغاء', 'Cancel'), command=self.destroy).pack(side='left')
        self.bind('<Escape>', lambda _: self.destroy())
        self.grab_set()
        self.entry.focus_set()
        self.after(250, self._check)

    def _active(self):
        return (self.chat.session_id == self.sid and self.chat.db._memory_security is self.security
                and self.security.unlocked and self.security.unlock_generation == self.generation)

    def _check(self):
        if not self._active():
            self.destroy()
        else:
            self.after(250, self._check)

    def _save(self):
        value = self.entry.get()
        self.entry.delete(0, 'end')
        if self._active():
            saved = self.translator.provision(value, session_id=self.sid, security=self.security,
                                              generation=self.generation, confirmed=True)
            self.chat.status.configure(text=self.chat.t(
                'حُفظ المفتاح محليًا. افتح الترجمة لمراجعة النص.', 'Key stored locally. Reopen Translate to review text.'
            ) if saved else self.chat.t(
                'تعذّر حفظ المفتاح. تحقق من نوعه وصلاحية الحساب.', 'Could not save the key. Check key type and account eligibility.'
            ))
        self.destroy()


def _run(translator, prompt, cancelled, results, security, generation):
    def current():
        return (not cancelled.is_set() and security.unlocked
                and security.unlock_generation == generation)


    try:
        result = translator.translate(
            session_id=prompt.session_id, request_id=prompt.request_id,
            text=prompt.text, source=prompt.source, target=prompt.target,
            confirm=lambda candidate: candidate == prompt and current(),
            is_current=current)
    except Exception:
        # Callback and transport exceptions may carry secrets. Never render them.
        result = TranslationResult('unverified')
    if not cancelled.is_set():
        results.put(result)


class TranslationDialog(tk.Toplevel):
    """One review per dialog. Closing invalidates the pending result."""

    def __init__(self, chat, translator):
        super().__init__(chat)
        self.chat = chat
        self.translator = translator
        self.sid = chat.session_id
        self.security = chat.db._memory_security
        self.generation = self.security.unlock_generation
        self.cancelled = threading.Event()
        self.results = queue.SimpleQueue()
        self.prompt = None
        self.started = False
        self.title(chat.t('ترجمة نص محدد', 'Translate selected text'))
        self.transient(chat.winfo_toplevel())
        self.protocol('WM_DELETE_WINDOW', self.destroy)
        self.bind('<Escape>', lambda _: self.destroy())
        self.bind('<Destroy>', self._closed, add='+')
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.pair = ttk.Combobox(self, state='readonly', values=('AR → EN-US', 'AR → EN-GB', 'EN → AR'))
        self.pair.current(0)
        self.pair.grid(row=0, column=0, sticky='ew', padx=12, pady=8)
        self.content = ScrolledText(self, wrap='word', width=62, height=9, exportselection=False)
        self.content.grid(row=1, column=0, sticky='nsew', padx=12)
        self.status = ttk.Label(self, wraplength=460, text=chat.t(
            'أدخل فقط النص الذي ترغب في ترجمته. لن يُرسل قبل الموافقة.',
            'Enter only the text to translate. Nothing is sent before approval.'))
        self.status.grid(row=2, column=0, sticky='ew', padx=12, pady=10)
        buttons = ttk.Frame(self)
        buttons.grid(row=3, column=0, sticky='ew', padx=12, pady=8)
        self.action = ttk.Button(buttons, text=chat.t('مراجعة', 'Review'), command=self._advance)
        self.action.pack(side='right')
        self.export = ttk.Button(buttons, text=chat.t(
            'حفظ نص غير مشفّر…', 'Save unencrypted text…'), command=self._export, state='disabled')
        self.export.pack(side='right', padx=6)
        ttk.Button(buttons, text=chat.t('إغلاق', 'Close'), command=self.destroy).pack(side='left')
        self.grab_set()
        self.after(80, self._poll)

    def _closed(self, event):
        if event.widget is self:
            self.cancelled.set()

    def _active(self):
        return (not self.cancelled.is_set() and self.chat.session_id == self.sid
                and self.chat.db._memory_security is self.security and self.security.unlocked
                and self.security.unlock_generation == self.generation)

    def _advance(self):
        if self.started or not self._active():
            return
        text = self.content.get('1.0', 'end-1c')
        source, target = self.pair.get().split(' → ')
        if self.prompt is None:
            try:
                self.prompt = self.translator.preview(session_id=self.sid, request_id=uuid4().hex,
                                                       text=text, source=source, target=target)
            except ValueError:
                self.status.configure(text=self.chat.t('أدخل نصًا صالحًا من 1 إلى 5000 محرف.',
                                                       'Enter valid text of 1 to 5,000 characters.'))
                return
            self.content.configure(state='disabled')
            self.pair.configure(state='disabled')
            p = self.prompt
            self.status.configure(text=self.chat.t(
                f'سيتحقق التطبيق من صفحات DeepL والحصة بمفتاح الحساب، ثم يرسل النص أعلاه ({p.characters} محرف) إلى {p.destination}.',
                f'Check DeepL public pages and quota using the account key, then send the text above ({p.characters} characters) to {p.destination}.'
            ) + f'\n{p.terms_url}\n{p.privacy_url}\n{p.pricing_url}')
            self.action.configure(text=self.chat.t('أوافق على الإرسال', 'Approve and send'))
            return
        if (text, source, target) != (self.prompt.text, self.prompt.source, self.prompt.target):
            self.destroy()
            return
        self.started = True
        self.action.configure(state='disabled')
        self.status.configure(text=self.chat.t('جارٍ التحقق والترجمة. الإغلاق لا يسحب نصًا أُرسل بالفعل.',
                                               'Checking and translating. Closing cannot recall a submitted text.'))
        threading.Thread(target=_run, args=(self.translator, self.prompt, self.cancelled, self.results,
                                             self.security, self.generation),
                         daemon=True).start()

    def _visible(self):
        if not self._active():
            return False
        try:
            session = self.chat.db.get_session(self.sid)
        except (sqlite3.Error, SecurityError):
            return False
        return bool(session and not session.get('is_private') and session.get('memory_enabled') and self._active())

    def _export(self):
        if not self._visible():
            self.destroy()
            return
        directory = filedialog.askdirectory(parent=self, mustexist=True, title=self.chat.t(
            'اختر مجلدًا لحفظ الترجمة دون تشفير', 'Choose a folder for the unencrypted translation'))
        if not self._active() or not directory:
            return
        try:
            saved = save_translation(self.received, Path(directory), current=self._visible)
        except (OSError, ValueError, RuntimeError):
            if not self._visible():
                self.destroy()
                return
            message = self.chat.t('تعذّر تأكيد الحفظ. تحقق من المجلد.', 'Save unconfirmed. Check the folder.')
        else:
            self.export.configure(state='disabled')
            message = self.chat.t('حُفظ الملف ', 'Saved ') + saved.name
        self.status.configure(text=message + '\nSHA-256 ' + self.received.sha256)

    def _monitor_result(self):
        if not self._visible():
            self.destroy()
        else:
            self.after(1000, self._monitor_result)

    def _poll(self):
        if not self._active():
            self.destroy()
            return
        try:
            result = self.results.get_nowait()
        except queue.Empty:
            self.after(80, self._poll)
            return
        if not self._visible():
            self.destroy()
            return
        self.after(1000, self._monitor_result)
        if result.state == 'received':
            self.received = result
            self.export.configure(state='normal')
            self.content.configure(state='normal')
            self.content.delete('1.0', 'end')
            self.content.insert('1.0', result.text)
            self.content.configure(state='disabled')
            self.status.configure(text=self.chat.t(
                f'وصلت الترجمة من DeepL. عدد المحارف المحتسبة {result.characters}.',
                f'Received from DeepL. Counted characters {result.characters}.') + '\nSHA-256 ' + result.sha256)
        else:
            self.status.configure(text=self.chat.t(
                'لا تتوفر ترجمة مؤكدة. لن يُعاد الطلب تلقائيًا.',
                'No verified translation available. The request will not be repeated automatically.'))
