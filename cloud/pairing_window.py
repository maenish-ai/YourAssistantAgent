"""Optional short-lived local QR display. No files, URLs or clipboard writes."""
import base64
import io
import re
import time


def encode(code):
    import segno
    if not re.fullmatch(r"(?:m1[.][a-f0-9]{64}[.])?[A-Za-z0-9_-]{43}", code):
        raise ValueError("Unexpected pairing format")
    data = io.BytesIO()
    segno.make_qr(code, mode="byte", error="m").save(data, kind="png", scale=7, border=4)
    return data.getvalue()


class Window:
    def __init__(self, server):
        import tkinter as tk
        png = encode(server.pairing)
        self.root = root = tk.Tk()
        try:
            root.title("Maenish • اقتران خاص")
            root.resizable(False, False)
            root.protocol("WM_DELETE_WINDOW", self.close)
            address, port = server.server_address
            tk.Label(root, text=f"https://{address}:{port}", font=("Arial", 16)).pack(pady=6)
            self.photo = tk.PhotoImage(master=root, data=base64.b64encode(png), format="png")
            tk.Label(root, image=self.photo).pack()
            tk.Label(root, text="رمز سري • لا تشاركه أو تصوّره").pack()
            # Selection is opt-in. Never send the secret to the X primary selection.
            field = tk.Entry(root, width=45, exportselection=False)
            field.insert(0, server.pairing)
            field.configure(state="readonly")
            field.pack(padx=10, pady=4)
            self.timer = tk.Label(root)
            self.timer.pack()
            tk.Button(root, text="إخفاء الرمز ومتابعة الجلسة", command=self.close).pack(pady=8)
            self.until = min(server.deadline, time.monotonic()+90)
        except Exception:
            self.close()
            raise

    def close(self):
        if self.root is not None:
            self.root.destroy()
            self.root = self.photo = None

    def tick(self):
        if self.root is None:
            return
        seconds = self.until - time.monotonic()
        if seconds <= 0:
            self.close()
            return
        self.timer.config(text=f"يختفي الرمز خلال {int(seconds)+1} ثانية")
        self.root.update()


def serve(server, show_qr, start=None):
    window = None
    try:
        if show_qr:
            try:
                window = Window(server)
                window.tick()
            except Exception:
                raise SystemExit("تعذر عرض QR. تحقق من واجهة سطح المكتب وTk وsegno أو أعد التشغيل دون QR.") from None
            print("إخفاء الرمز لا يلغي المفتاح. لإنهاء الجلسة اضغط Ctrl+C")
        else:
            print(server.pairing)
        if start:
            start()
        while time.monotonic() < server.deadline:
            if window:
                window.tick()
                server.timeout = 0.1 if window.root is not None else 1
            server.handle_request()
    except KeyboardInterrupt:
        pass
    finally:
        if window:
            window.close()
