"""Desktop review for a trusted image adapter on the Tk thread."""
from io import BytesIO
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from PIL import Image, ImageTk

from ..capabilities.image_delivery import deliver_image


def review_image(chat, route, data, size, *, current):
    """Bind current to the original request, profile and session before submission."""
    def valid():
        try:
            return current() is True
        except Exception:
            return False

    def review(item):
        window = tk.Toplevel(chat)
        result = None
        window.transient(chat.winfo_toplevel())
        window.title(chat.t('مراجعة الصورة', 'Review image'))
        with Image.open(BytesIO(item.png), formats=("PNG",)) as image:
            image.thumbnail((480, 340))
            preview = ImageTk.PhotoImage(image, master=window)
        ttk.Label(window, image=preview).pack(padx=10, pady=8)
        quota = str(item.remaining_units) if item.remaining_units is not None else '—'
        info = (f'{item.provider_id}   {item.size[0]} × {item.size[1]}   PNG\n'
                + chat.t('المتبقي محليًا ', 'Local units left ') + quota
                + '\n' + chat.t('بصمة المصدر ', 'Source SHA-256 ') + item.source_digest
                + '\n' + chat.t('بصمة الملف ', 'File SHA-256 ') + item.output_digest)
        ttk.Label(window, text=info, wraplength=490).pack(padx=10)

        def monitor():
            if not valid():
                window.destroy()
            else:
                window.after(300, monitor)

        def save():
            nonlocal result
            if valid():
                folder = filedialog.askdirectory(parent=window, mustexist=True)
                if folder and window.winfo_exists() and valid():
                    result = Path(folder)
            if window.winfo_exists():
                window.destroy()

        ttk.Button(window, text=chat.t('رفض', 'Reject'), command=window.destroy).pack(side='left', padx=10)
        ttk.Button(window, text=chat.t('اعتماد وحفظ دون تشفير…', 'Approve and save unencrypted…'),
                   command=save).pack(side='right', padx=10, pady=10)
        window.bind('<Escape>', lambda _: window.destroy())
        window.grab_set()
        window.after(300, monitor)
        chat.wait_window(window)
        return result

    return deliver_image(route, data, size, current=valid, review=review)
