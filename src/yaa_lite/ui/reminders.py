"""Profile-local reminders visible only inside the unlocked app."""
from datetime import datetime, timedelta, timezone
import sqlite3
import tkinter as tk
from tkinter import messagebox, ttk

from ..security.manager import SecurityError
from ..storage.reminders import Reminders

_ERRORS = (SecurityError, sqlite3.Error, OSError, ValueError, OverflowError)


def install_reminders(app, parent):
    store = Reminders(app.db)
    title = app.t('التذكيرات', 'Reminders')
    button = ttk.Button(parent, text=title)
    button.pack(fill='x', padx=10, pady=2)

    def update():
        try:
            count = store.poll()
            button.configure(text=f'{title} ({count})' if count else title)
        except _ERRORS:
            button.configure(text=title + ' —')

    def tick():
        update()
        button.after(15000, tick)

    def open_list():
        if store.active():
            ReminderWindow(app, store, update)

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
        self.body = ttk.Entry(form, exportselection=False)
        self.start = ttk.Entry(form, exportselection=False)
        self.start.insert(0, (datetime.now().astimezone() + timedelta(hours=1)).isoformat(' ', timespec='minutes'))
        self.frequency = ttk.Combobox(form, state='readonly', values=(
            t('مرة', 'Once'), t('يوميًا', 'Daily'), t('أسبوعيًا', 'Weekly')))
        self.frequency.current(0)
        self.budget = ttk.Spinbox(form, from_=1, to=365)
        self.budget.set('1')
        for i, (label, widget) in enumerate((
                (t('النص', 'Text'), self.body), (t('البدء بتوقيت ثابت', 'Start with fixed UTC offset'), self.start),
                (t('التكرار', 'Frequency'), self.frequency), (t('عدد المرات', 'Occurrences'), self.budget))):
            ttk.Label(form, text=label).grid(row=i, column=0, sticky='w', padx=5)
            widget.grid(row=i, column=1, sticky='ew', pady=2)
        self.badge = tk.BooleanVar(self, True)
        ttk.Checkbutton(form, text=t('إظهار العدد في الشريط الجانبي', 'Show count in sidebar'),
                        variable=self.badge).grid(row=4, column=1, sticky='w')
        ttk.Button(form, text=t('إضافة', 'Add'), command=lambda: self.act('add')).grid(row=4, column=0)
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
            if self.ticks % 30 == 0 and not self.listing.curselection():
                self.act('refresh')
            self.after(500, self.monitor)

    def describe(self):
        selection = self.listing.curselection()
        if selection:
            row = self.rows[selection[0]]
            self.info.configure(text=row['body'] + '\n' + self.t('ينتهي ', 'Expires ')
                                + stamp(row['expires'], row['offset_minutes']))

    def act(self, action):
        t = self.t
        try:
            if action == 'add':
                first = datetime.fromisoformat(self.start.get().strip())
                self.store.create(self.body.get(), first, period=(0, 86400, 604800)[self.frequency.current()],
                                  budget=int(self.budget.get()), badge=self.badge.get())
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
                    self.store.pause(token, action == 'pause')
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
                self.listing.insert('end', f"{state}  {date}  {row['body']}")
            self.update_badge()
        except _ERRORS:
            self.info.configure(text=t('تعذر التأكيد. تحقق من الموعد والعدد ثم حدّث القائمة.',
                                       'Unconfirmed. Check future date, offset and count, then refresh.'))
