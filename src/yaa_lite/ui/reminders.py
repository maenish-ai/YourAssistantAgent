"""Profile-local reminders visible only inside the unlocked app."""
from datetime import datetime, timedelta, timezone
import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from ..security.manager import SecurityError
from ..storage.reminders import Reminders

_ERRORS = (SecurityError, sqlite3.Error, OSError, ValueError, OverflowError)


def install_reminders(app, parent):
    store = Reminders(app.db)
    title = app.t('التذكيرات', 'Reminders')
    button = ttk.Button(parent, text=title)
    button.pack(fill='x', padx=10, pady=2)

    def current_store():
        # Refresh only the sidebar after a live restore. Existing dialogs keep
        # their original snapshot binding and cannot act on restored rows.
        nonlocal store
        if not store.active() and app.db is store.db:
            fresh = Reminders(app.db)
            if fresh.security is store.security and fresh.epoch == store.epoch and fresh.active():
                store = fresh
        return store

    def update():
        try:
            count = current_store().poll()
            button.configure(text=f'{title} ({count})' if count else title)
        except _ERRORS:
            button.configure(text=title + ' —')

    def tick():
        update()
        button.after(15000, tick)

    def open_list():
        current = current_store()
        if current.active():
            ReminderWindow(app, current, update)

    button.configure(command=open_list)
    button.after(100, tick)
    return button


def stamp(epoch, offset):
    zone = timezone(timedelta(minutes=offset))
    return datetime.fromtimestamp(epoch, zone).isoformat(' ', timespec='minutes')


class ReminderWindow(tk.Toplevel):
    def __init__(self, app, store, update_badge):
        super().__init__(app)
        self.store = store
        self.update_badge = update_badge
        self.t = t = app.t
        self.title(t('التذكيرات المحلية', 'Local reminders'))
        self.transient(app)
        self.grab_set()
        self.bind('<Escape>', lambda _: self.destroy())
        ttk.Label(self, text=t(
            'تعمل داخل التطبيق المفتوح فقط. عند العودة يظهر آخر موعد فائت. تنتهي بعد ٢٤ ساعة من آخر موعد.',
            'Only while the app is open and unlocked. The latest missed occurrence appears on return. '
            'Expires 24 hours after the final occurrence.'), wraplength=610).pack(pady=6)
        form = ttk.Frame(self)
        form.pack(fill='x', padx=10)
        form.columnconfigure(1, weight=1)
        self.mode = ttk.Combobox(form, state='readonly', values=(
            t('تذكير', 'Reminder'), t('تقرير أعداد المهام والتذكيرات', 'Task and reminder count report'),
            t('تنبيه تغيّر الأعداد من الفحص الثاني', 'Count changes from the second check'),
            t('مراقبة حجم وتاريخ تعديل ملف', 'Watch file size and modification time'),
            t('بحث داخل ملف نصي محلي', 'Search inside a local text file')))
        self.mode.current(0)
        self.body = ttk.Entry(form, exportselection=False)
        self.start = ttk.Entry(form, exportselection=False)
        self.start.insert(0, (datetime.now().astimezone() + timedelta(hours=1)).isoformat(' ', timespec='minutes'))
        self.frequency = ttk.Combobox(form, state='readonly', values=(
            t('مرة', 'Once'), t('يوميًا', 'Daily'), t('أسبوعيًا', 'Weekly')))
        self.frequency.current(0)
        self.budget = ttk.Spinbox(form, from_=1, to=365)
        self.budget.set('1')
        for i, (label, widget) in enumerate((
                (t('النوع', 'Type'), self.mode), (t('العنوان', 'Label'), self.body), (t('البدء بتوقيت ثابت', 'Start with fixed UTC offset'), self.start),
                (t('التكرار', 'Frequency'), self.frequency), (t('عدد المرات', 'Occurrences'), self.budget))):
            ttk.Label(form, text=label).grid(row=i, column=0, sticky='w', padx=5)
            widget.grid(row=i, column=1, sticky='ew', pady=2)
        self.badge = tk.BooleanVar(self, True)
        ttk.Checkbutton(form, text=t('إظهار العدد في الشريط الجانبي', 'Show count in sidebar'),
                        variable=self.badge).grid(row=5, column=1, sticky='w')
        ttk.Button(form, text=t('إضافة', 'Add'), command=lambda: self.act('add')).grid(row=5, column=0)
        self.listing = tk.Listbox(self, width=86, height=8, exportselection=False)
        self.listing.pack(fill='both', expand=True, padx=10, pady=6)
        self.listing.bind('<<ListboxSelect>>', lambda _: self.describe())
        self.info = ttk.Label(self, wraplength=600)
        self.info.pack(pady=4)
        actions = ttk.Frame(self)
        actions.pack(pady=6)
        for action, label in [('read', t('تم الاطلاع', 'Acknowledge')), ('pause', t('إيقاف مؤقت', 'Pause')),
                              ('resume', t('استئناف', 'Resume')), ('delete', t('حذف', 'Delete')),
                              ('refresh', t('تحديث', 'Refresh'))]:
            ttk.Button(actions, text=label, command=lambda key=action: self.act(key)).pack(side='left', padx=3)
        self.rows = []
        self.ticks = 0
        self.act('refresh')
        self.after(500, self.monitor)

    def monitor(self):
        if not self.store.active():
            self.destroy()
        else:
            self.ticks += 1
            selected = self.listing.curselection()
            if selected and self.rows[selected[0]]['expires'] <= self.store.clock():
                self.describe()
            if self.ticks % 30 == 0 and not selected:
                self.act('refresh')
            self.after(500, self.monitor)

    def describe(self):
        selection = self.listing.curselection()
        if selection:
            row = self.rows[selection[0]]
            t = self.t
            lines = [row['body']]
            if row.get('coalesced', 0):
                lines.append(t('إجمالي المواعيد السابقة التي تم تخطيها لمعالجة أحدث موعد مستحق فقط ',
                               'Total earlier occurrences skipped when processing only the latest due occurrence ')
                             + str(row['coalesced']))
            if (row['paused'] and row['mode'] in ('file', 'search')
                    and not row['path'] and not row['search_path']):
                lines.append(t('لم تنتقل صلاحية الملف. أنشئ جدولًا جديدًا واختر الملف من جديد.',
                               'File access was not transferred. Add a new schedule and select the file again.'))
            if row['search_path'] and row['expires'] > self.store.clock():
                lines.extend([row['search_path'], t('عبارة البحث ', 'Search phrase ') + row['phrase']])
                if row['checked_at'] is not None:
                    lines.append(t('وقت الفحص ', 'Checked ') + stamp(row['checked_at'], row['offset_minutes']))
                    if row['matched'] is None:
                        lines.append(t('تعذّر فحص الملف الأصلي. تحقق من المسار والحجم والترميز.',
                                       'Cannot check original file. Verify path, size and encoding.'))
                    else:
                        lines.append(t('عدد الأسطر المطابقة ', 'Matching lines ') + str(row['matched']))
                        if row['line_numbers']:
                            lines.append(t('أول أرقام الأسطر ', 'First line numbers ') + row['line_numbers'])
                        lines.append('SHA-256 ' + row['digest'])
            if row['path'] and row['expires'] > self.store.clock():
                lines.append(row['path'])
                if row['observed_at'] is not None:
                    event = {None: t('القياس الأول', 'Baseline'),
                             'changed': t('تغيّر الحجم أو وقت التعديل', 'Size or modification time changed'),
                             'restored': t('عاد الوصول', 'Available again'),
                             'unavailable': t('تعذّر الوصول', 'Unavailable')}[row['event']]
                    lines.append(event + '  ' + stamp(row['observed_at'], row['offset_minutes']))
            if row['sampled_at'] is not None and row['expires'] > self.store.clock():
                lines.extend([
                    t('وقت القياس ', 'Sampled ') + stamp(row['sampled_at'], row['offset_minutes']),
                    t('مهام مفعلة ', 'Enabled rules ') + str(row['enabled_rules'])
                    + t('، معطلة ', ', disabled ') + str(row['disabled_rules'])
                    + t('، تذكيرات مستحقة ', ', due reminders ') + str(row['due_reminders']),
                ])
            lines.append(t('ينتهي ', 'Expires ') + stamp(row['expires'], row['offset_minutes']))
            self.info.configure(text='\n'.join(lines))

    def act(self, action):
        t = self.t
        try:
            if action == 'add':
                first = datetime.fromisoformat(self.start.get().strip())
                mode = ('reminder', 'report', 'changes', 'file', 'search')[self.mode.current()]
                period = (0, 86400, 604800)[self.frequency.current()]
                budget = int(self.budget.get())
                path = None
                phrase = None
                if mode in ('file', 'search'):
                    chosen = filedialog.askopenfilename(parent=self, title=t('اختر ملفًا محليًا', 'Choose a local file'))
                    if not chosen or not self.store.active():
                        return
                    path = Path(chosen)
                    prompt = t('مراقبة الحجم ووقت التعديل فقط وحفظ المسار في الملف الشخصي المشفر؟',
                               'Watch size and modification time only and store this path in the encrypted profile?')
                    details = f'{path}\n{first.isoformat()} · {self.frequency.get()} × {budget}'
                    if mode == 'search':
                        phrase = simpledialog.askstring(self.title(), t('عبارة البحث الحرفية', 'Literal search phrase'),
                                                        parent=self)
                        if not phrase or not self.store.active():
                            return
                        prompt = t('السماح بقراءة الملف محليًا في المواعيد المحددة وحفظ المسار والعبارة والنتائج المشفرة؟',
                                   'Allow scheduled local reads and encrypted storage of path, phrase and results?')
                        details += '\nUTF-8 · TXT / MD / CSV · 256 KiB\n' + phrase
                    if not messagebox.askyesno(self.title(), prompt + '\n' + details, parent=self):
                        return
                self.store.create(self.body.get(), first, period=period, budget=budget,
                                  badge=self.badge.get(), mode=mode, file=path, confirmed=path is not None, phrase=phrase)
                self.body.delete(0, 'end')
            elif action != 'refresh':
                if not self.listing.curselection():
                    return
                row = self.rows[self.listing.curselection()[0]]
                token = row['id']
                if action == 'read':
                    self.store.acknowledge(token, row['pending'])
                elif action == 'delete':
                    if messagebox.askyesno(self.title(), t('حذف التذكير؟', 'Delete reminder?'), parent=self):
                        self.store.delete(token)
                elif action in ('pause', 'resume'):
                    if not self.store.pause(token, action == 'pause') and action == 'resume':
                        self.describe()
                        return
            self.rows = self.store.poll(details=True)
            self.listing.delete(0, 'end')
            self.info.configure(text='')
            now = self.store.clock()
            for row in self.rows:
                when = row['pending']
                if row['expires'] <= now:
                    state = t('منتهٍ', 'Expired')
                elif row['paused']:
                    state = t('موقوف', 'Paused')
                elif when is not None:
                    state = t('مستحق', 'Due')
                elif row['consumed'] >= row['budget']:
                    state = t('انتهى', 'Done')
                else:
                    state = t('قادم', 'Next')
                    when = row['first_at'] + row['consumed'] * row['period']
                date = stamp(when, row['offset_minutes']) if when is not None else ''
                kind = {'reminder': '', 'report': t('تقرير', 'Report'),
                        'changes': t('تغيّر', 'Changes'), 'file': t('ملف', 'File'),
                        'search': t('بحث', 'Search')}[row['mode']]
                self.listing.insert('end', f"{state}  {date}  {kind}  {row['body']}")
            self.update_badge()
        except _ERRORS:
            self.info.configure(text=t('تعذر التأكيد. تحقق من الموعد والعدد ثم حدّث القائمة.',
                                       'Unconfirmed. Check future date, offset and count, then refresh.'))
