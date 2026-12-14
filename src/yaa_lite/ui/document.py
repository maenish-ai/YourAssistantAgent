"""Owner-entered text only. Never read chat history or submit to a provider."""
from pathlib import Path
import re
import sqlite3
import tkinter as tk
from tkinter import filedialog, ttk
from tkinter.scrolledtext import ScrolledText

from ..capabilities.document import save_document
from ..security.manager import SecurityError
from ..agent.intent import normalized_command


_REQUEST = re.compile(
    r"(?:(?:please )?(?:convert|save|export)(?: (?:this|the)(?: text)?)? (?:to|as) (?:a )?"
    r"(?:word|docx)(?: document| file)?|"
    r"(?:من فضلك )?(?:حول|احفظ|صدر)(?: (?:هذا النص|النص|هالنص))? (?:الى|الي|ل|بصيغة|ك)"
    r" *(?:ملف *)?(?:وورد|ورد|word|docx))"
)


def document_request(raw):
    """Normalize only the command. The body is literal, including embedded commands."""
    separator = re.search(r'[:：\n]', raw[:161])
    if separator is None or not _REQUEST.fullmatch(normalized_command(raw[:separator.start()])):
        return None
    body = raw[separator.end():]
    if separator.group() != '\n':
        body = body.removeprefix(' ') if body.startswith(' ') else body.removeprefix('\n')
    return body


def handle_document(chat, raw):
    body = document_request(raw)
    if body is None:
        return False
    if getattr(chat, 'attachments', None):
        chat.status.configure(text=chat.t('أزل المرفقات أولًا. التحويل للنص فقط.',
                                          'Remove attachments first. Only typed text can be converted.'))
    elif getattr(chat, 'busy', False) or getattr(chat, '_v300_branch_cancel', None) is not None:
        chat.status.configure(text=chat.t('انتظر انتهاء المهمة الحالية.', 'Wait for the current task.'))
    elif len(body) > 20000 or '\x00' in body:
        chat.status.configure(text=chat.t('تحقق من النص وحدّ ٢٠ ألف محرف.',
                                          'Check the text and the 20,000 character limit.'))
    else:
        dialog = DocumentDialog(chat)
        if dialog.winfo_exists():
            dialog.content.insert('1.0', body)
            chat.input.delete('1.0', 'end')
            chat.input.edit_reset()
    return True


class DocumentDialog(tk.Toplevel):
    def __init__(self, chat):
        super().__init__(chat)
        self.chat = chat
        self.sid = chat.session_id
        self.security = getattr(chat.db, '_memory_security', None)
        self.generation = getattr(self.security, 'unlock_generation', None)
        if not self._current():
            self.destroy()
            chat.status.configure(text=chat.t('يلزم فتح جلسة عادية بذاكرة مفعلة.',
                                              'Unlock a non-private session with memory enabled.'))
            return
        self.transient(chat.winfo_toplevel())
        self.title(chat.t('تحويل نص إلى Word', 'Convert text to Word'))
        self.status = ttk.Label(self, wraplength=460, text=chat.t(
            'أدخل حتى ٢٠ ألف محرف. سيُحفظ الملف محليًا دون تشفير.',
            'Enter up to 20,000 characters. The local file will be unencrypted.'))
        self.status.pack(padx=12, pady=8)
        self.content = ScrolledText(self, width=60, height=12, wrap='word', exportselection=False)
        self.content.pack(fill='both', expand=True, padx=12)
        self.save = ttk.Button(self, text=chat.t('حفظ DOCX دون تشفير…', 'Save unencrypted DOCX…'),
                               command=self._save)
        self.save.pack(pady=10)
        self.bind('<Escape>', lambda _: self.destroy())
        self.grab_set()
        self.content.focus_set()
        self.after(500, self._monitor)

    def _current(self):
        if (not self.winfo_exists() or self.chat.session_id != self.sid or self.generation is None
                or getattr(self.chat.db, '_memory_security', None) is not self.security
                or not self.security.unlocked or self.security.unlock_generation != self.generation):
            return False
        try:
            session = self.chat.db.get_session(self.sid)
        except (sqlite3.Error, SecurityError):
            return False
        return bool(session and not session.get('is_private') and session.get('memory_enabled'))

    def _monitor(self):
        if self._current():
            self.after(500, self._monitor)
        else:
            self.destroy()

    def _save(self):
        if not self._current():
            self.destroy()
            return
        text = self.content.get('1.0', 'end-1c')
        if not text.strip() or len(text) > 20000:
            self.status.configure(text=self.chat.t('أدخل نصًا من ١ إلى ٢٠ ألف محرف.',
                                                   'Enter 1 to 20,000 characters.'))
            return
        saved = False
        self.save.configure(state='disabled')
        self.content.configure(state='disabled')
        try:
            folder = filedialog.askdirectory(parent=self, mustexist=True)
            if not folder or not self._current():
                return
            path, digest = save_document(text, Path(folder), current=self._current)
            saved = True
            message = self.chat.t('حُفظ ', 'Saved ') + path.name
            self.status.configure(text=message + '\nSHA-256 ' + digest)
            if hasattr(self.chat, 'status'):
                self.chat.status.configure(text=message)
        except (ValueError, OSError, RuntimeError, tk.TclError):
            if self.winfo_exists():
                self.status.configure(text=self.chat.t('تعذر تأكيد الحفظ.', 'Save unconfirmed.'))
        finally:
            if self.winfo_exists():
                if not self._current():
                    self.destroy()
                elif not saved:
                    self.content.configure(state='normal')
                    self.save.configure(state='normal')
