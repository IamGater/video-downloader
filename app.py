import os
import ctypes
import queue
import shutil
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from tkinter import font as tkfont
from tkinter import ttk

try:
    import yt_dlp
except ImportError:
    yt_dlp = None


# colors
BG = "#0B1020"
FIELD = "#151C2F"
BORDER = "#273350"
TEXT = "#F1F5F9"
GRAY = "#94A3B8"
BLUE = "#6366F1"
PINK = "#EC4899"
GREEN = "#22C55E"
RED = "#EF4444"
ORANGE = "#F59E0B"


def mix(color1, color2, t):
    # returns a color between color1 and color2, t is from 0 to 1
    a = [int(color1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(color2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{int(x + (y - x) * t):02x}" for x, y in zip(a, b))


def rounded_rect(canvas, x1, y1, x2, y2, color):
    # thick round line looks like a pill shape
    r = (y2 - y1) / 2
    canvas.create_line(x1 + r, y1 + r, max(x2 - r, x1 + r + 0.1), y1 + r,
                       width=y2 - y1, capstyle="round", fill=color)


class GlowButton(tk.Canvas):
    def __init__(self, parent, text, command):
        super().__init__(parent, height=48, bg=BG, highlightthickness=0, cursor="hand2", takefocus=1)
        self.text = text
        self.command = command
        self.enabled = True
        self.hover = 0.0
        self.target = 0.0

        self.bind("<Enter>", lambda e: self.set_target(1.0))
        self.bind("<Leave>", lambda e: self.set_target(0.0))
        self.bind("<FocusIn>", lambda e: self.set_target(1.0))
        self.bind("<FocusOut>", lambda e: self.set_target(0.0))
        self.bind("<Button-1>", lambda e: self.click())
        self.bind("<Return>", lambda e: self.click())
        self.bind("<space>", lambda e: self.click())
        self.bind("<Configure>", lambda e: self.draw())

    def set_target(self, value):
        self.target = value

    def click(self):
        if self.enabled:
            self.command()

    def set_enabled(self, enabled, text):
        self.enabled = enabled
        self.text = text
        self.configure(cursor="hand2" if enabled else "arrow")
        self.draw()

    def animate(self):
        if abs(self.target - self.hover) > 0.01:
            self.hover += (self.target - self.hover) * 0.2
            self.draw()

    def draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        color = mix(BLUE, PINK, self.hover * 0.6) if self.enabled else BORDER
        grow = self.hover * 3 if self.enabled else 0
        rounded_rect(self, 4 - grow, 4 - grow, w - 4 + grow, h - 4 + grow, color)
        self.create_text(w / 2, h / 2, text=self.text, fill=TEXT, font=("Segoe UI", 11, "bold"))


class ProgressBar(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, height=10, bg=BG, highlightthickness=0)
        self.value = 0.0  # what we see on screen
        self.target = 0.0  # real progress
        self.shine = 0.0

    def animate(self, active):
        # move smoothly to the real value
        self.value += (self.target - self.value) * 0.15
        self.shine = (self.shine + 0.015) % 1

        self.delete("all")
        w = self.winfo_width()
        rounded_rect(self, 0, 1, w, 9, FIELD)
        end = w * self.value / 100
        if end > 8:
            rounded_rect(self, 0, 1, end, 9, BLUE)
        # light spot that runs along the bar while downloading
        if active:
            x = self.shine * max(end, w * 0.15)
            rounded_rect(self, x, 1, x + 40, 9, mix(BLUE, PINK, 0.8))


class Dropdown(tk.Canvas):
    def __init__(self, parent, variable, values, width):
        super().__init__(parent, width=width, height=36, bg=BG, highlightthickness=0, cursor="hand2", takefocus=1)
        self.variable = variable
        self.values = values
        self.enabled = True
        self.hover = 0.0
        self.target = 0.0
        self.arrow = 0.0  # 0 is down, 1 is up
        self.popup = None
        self.popup_height = 0.0

        self.bind("<Enter>", lambda e: self.set_target(1.0))
        self.bind("<Leave>", lambda e: self.set_target(0.0))
        self.bind("<Button-1>", lambda e: self.toggle_menu())
        self.bind("<Return>", lambda e: self.toggle_menu())
        self.bind("<space>", lambda e: self.toggle_menu())
        self.bind("<Up>", lambda e: self.step(-1))
        self.bind("<Down>", lambda e: self.step(1))
        self.bind("<Escape>", lambda e: self.close_menu())
        self.bind("<FocusIn>", lambda e: self.set_target(1.0))
        self.bind("<FocusOut>", lambda e: self.on_focus_out())
        # close the list on click anywhere else
        self.winfo_toplevel().bind("<Button-1>", self.click_outside, add="+")

    def set_target(self, value):
        self.target = value

    def on_focus_out(self):
        self.set_target(0.0)
        self.close_menu()

    def set_enabled(self, enabled):
        self.enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self.close_menu()

    def click_outside(self, event):
        if event.widget is not self and event.widget is not self.popup:
            self.close_menu()

    def step(self, direction):
        if self.enabled:
            i = self.values.index(self.variable.get()) + direction
            self.variable.set(self.values[max(0, min(i, len(self.values) - 1))])
            self.draw_menu()

    def toggle_menu(self):
        if not self.enabled:
            return
        self.focus_set()
        if self.popup:
            self.close_menu()
            return
        window = self.winfo_toplevel()
        self.popup = tk.Canvas(window, bg=FIELD, highlightthickness=1, highlightbackground=BLUE, cursor="hand2")
        self.popup_height = 1.0
        self.popup.place(x=self.winfo_rootx() - window.winfo_rootx(),
                         y=self.winfo_rooty() - window.winfo_rooty() + 39,
                         width=self.winfo_width(), height=1)
        self.popup.bind("<Motion>", lambda e: self.draw_menu(e.y // 30))
        self.popup.bind("<Leave>", lambda e: self.draw_menu())
        self.popup.bind("<Button-1>", lambda e: self.choose(e.y // 30))
        self.draw_menu()

    def draw_menu(self, hovered=-1):
        if not self.popup:
            return
        self.popup.delete("all")
        for i, value in enumerate(self.values):
            if i == hovered:
                self.popup.create_rectangle(0, i * 30, self.winfo_width(), i * 30 + 30, fill=BORDER, outline="")
            color = PINK if value == self.variable.get() else TEXT
            self.popup.create_text(12, i * 30 + 16, anchor="w", text=value, fill=color, font=("Segoe UI", 10))

    def choose(self, index):
        if 0 <= index < len(self.values):
            self.variable.set(self.values[index])
        self.close_menu()

    def close_menu(self):
        if self.popup:
            self.popup.destroy()
            self.popup = None

    def animate(self):
        self.hover += ((self.target if self.enabled else 0) - self.hover) * 0.2
        self.arrow += ((1 if self.popup else 0) - self.arrow) * 0.25
        # slide the list down
        if self.popup:
            full = len(self.values) * 30 + 2
            self.popup_height += (full - self.popup_height) * 0.3
            self.popup.place_configure(height=round(self.popup_height))

        self.delete("all")
        w = self.winfo_width()
        border = mix(BORDER, BLUE, max(self.hover, self.arrow))
        rounded_rect(self, 0, 1, w, 35, border)
        rounded_rect(self, 2, 3, w - 2, 33, FIELD)
        self.create_text(14, 18, anchor="w", text=self.variable.get(),
                         fill=TEXT if self.enabled else GRAY, font=("Segoe UI", 10))
        tip = 4 - 8 * self.arrow
        self.create_line(w - 24, 18 - tip, w - 19, 18 + tip, w - 14, 18 - tip,
                         width=2, capstyle="round", fill=mix(GRAY, PINK, self.arrow))


class CheckBox(tk.Canvas):
    def __init__(self, parent, text, variable, command=None):
        # width follows the text, so it is not cut off with 125-150% scaling
        width = 34 + tkfont.Font(family="Segoe UI", size=10).measure(text) + 8
        super().__init__(parent, width=width, height=30, bg=BG, highlightthickness=0, cursor="hand2", takefocus=1)
        self.enabled = True
        self.text = text
        self.variable = variable
        self.command = command
        self.checked = 0.0  # animation state from 0 to 1
        self.hover = 0.0
        self.target = 0.0

        self.bind("<Enter>", lambda e: self.set_target(1.0))
        self.bind("<Leave>", lambda e: self.set_target(0.0))
        self.bind("<FocusIn>", lambda e: self.set_target(1.0))
        self.bind("<FocusOut>", lambda e: self.set_target(0.0))
        self.bind("<Button-1>", lambda e: self.click())
        self.bind("<space>", lambda e: self.click())

    def set_target(self, value):
        self.target = value

    def set_enabled(self, enabled):
        self.enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")

    def click(self):
        if not self.enabled:
            return
        self.variable.set(not self.variable.get())
        if self.command:
            self.command()

    def animate(self):
        self.hover += (self.target - self.hover) * 0.2
        self.checked += (self.variable.get() - self.checked) * 0.25

        self.delete("all")
        grow = self.hover * 1.5
        border = mix(mix(BORDER, BLUE, self.hover), PINK, self.checked)
        # thick outline with round joins makes rounded corners
        x1, x2, y1, y2 = 6 - grow, 20 + grow, 7 - grow, 21 + grow
        self.create_polygon(x1, y1, x2, y1, x2, y2, x1, y2, width=6, joinstyle="round",
                            outline=border, fill=border)
        inside = mix(FIELD, PINK, self.checked)
        self.create_polygon(7, 8, 19, 8, 19, 20, 7, 20, width=4, joinstyle="round",
                            outline=inside, fill=inside)
        # the check mark is drawn step by step
        t = self.checked
        if t > 0.05:
            first = min(t * 2, 1)
            points = [8, 14, 8 + 4 * first, 14 + 4 * first]
            if t > 0.5:
                second = (t - 0.5) * 2
                points += [12 + 7 * second, 18 - 8 * second]
            self.create_line(points, width=2, capstyle="round", joinstyle="round", fill=TEXT)
        self.create_text(34, 14, anchor="w", text=self.text, fill=TEXT if self.enabled else GRAY,
                         font=("Segoe UI", 10))


class TitleButton(tk.Canvas):
    # our own minimize and close buttons
    def __init__(self, parent, kind, color, command):
        super().__init__(parent, width=34, height=30, bg=BG, highlightthickness=0, cursor="hand2")
        self.kind = kind  # "minimize" or "close"
        self.color = color
        self.command = command
        self.hover = 0.0
        self.target = 0.0

        self.bind("<Enter>", lambda e: self.set_target(1.0))
        self.bind("<Leave>", lambda e: self.set_target(0.0))
        # click counts only if the mouse is released over the button
        self.bind("<ButtonRelease-1>", self.on_release)

    def set_target(self, value):
        self.target = value

    def on_release(self, event):
        if 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            # leave event may not come after the window is minimized
            self.target = self.hover = 0.0
            self.command()

    def animate(self):
        self.hover += (self.target - self.hover) * 0.3
        self.delete("all")
        rounded_rect(self, 2, 1, 32, 29, mix(BG, self.color, self.hover))
        color = mix(GRAY, TEXT, self.hover)
        if self.kind == "close":
            self.create_line(12, 10, 22, 20, width=2, capstyle="round", fill=color)
            self.create_line(22, 10, 12, 20, width=2, capstyle="round", fill=color)
        else:
            self.create_line(12, 15, 22, 15, width=2, capstyle="round", fill=color)


class LinkList(ttk.Frame):
    ROW = 32

    def __init__(self, parent):
        super().__init__(parent)
        self.items = []  # every item is {"url", "state", "strike"}
        self.locked = False  # no removing while downloading
        self.font = tkfont.Font(family="Segoe UI", size=10)
        self.strike_font = tkfont.Font(family="Segoe UI", size=10, overstrike=True)

        self.canvas = tk.Canvas(self, height=5 * self.ROW, width=500, bg=FIELD,
                                highlightthickness=1, highlightbackground=BORDER)
        scrollbar = ttk.Scrollbar(self, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set, yscrollincrement=self.ROW)
        scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.canvas.bind("<MouseWheel>", self.on_wheel)
        self.canvas.tag_bind("remove", "<Button-1>", self.on_remove)
        self.canvas.tag_bind("remove", "<Enter>", lambda e: self.canvas.configure(cursor="hand2"))
        self.canvas.tag_bind("remove", "<Leave>", lambda e: self.canvas.configure(cursor=""))

    def add(self, url):
        for item in self.items:
            if item["url"] == url:
                # a finished link added again can be downloaded again, for example as MP3
                if item["state"] == "done":
                    item["state"] = "new"
                    self.draw()
                return
        self.items.append({"url": url, "state": "new", "strike": 0.0})
        self.draw()
        self.canvas.yview_moveto(1)

    def on_remove(self, event):
        if self.locked:
            return
        index = int(self.canvas.canvasy(event.y) // self.ROW)
        if 0 <= index < len(self.items):
            del self.items[index]
            self.canvas.configure(cursor="")
            self.draw()

    def on_wheel(self, event):
        if len(self.items) * self.ROW > self.canvas.winfo_height():
            self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def set_state(self, index, state):
        self.items[index]["state"] = state
        self.items[index]["strike"] = 0.0
        self.draw()

    def animate(self):
        # the line through a finished link grows from left to right
        changed = False
        for item in self.items:
            if item["state"] == "done" and item["strike"] < 1:
                item["strike"] = min(item["strike"] + 0.07, 1.0)
                changed = True
        if changed:
            self.draw()

    def fit_text(self, text, width):
        if self.font.measure(text) <= width:
            return text
        while text and self.font.measure(text + "...") > width:
            text = text[:-1]
        return text + "..."

    def draw(self):
        self.canvas.delete("all")
        w = self.canvas.winfo_width()
        if not self.items:
            self.canvas.create_text(12, 18, anchor="w", text="No links yet", fill=GRAY, font=self.font)

        for i, item in enumerate(self.items):
            y = i * self.ROW + self.ROW / 2 + 2
            text = self.fit_text(item["url"], w - 60)
            colors = {"new": TEXT, "active": ORANGE, "error": RED, "done": mix(TEXT, GRAY, item["strike"])}
            color = colors[item["state"]]
            font = self.font
            if item["state"] == "done":
                if item["strike"] < 1:
                    end = 12 + self.font.measure(text) * item["strike"]
                    self.canvas.create_line(12, y, end, y, fill=GRAY)
                else:
                    font = self.strike_font
            self.canvas.create_text(12, y, anchor="w", text=text, fill=color, font=font)

            button_color = BORDER if self.locked else PINK
            self.canvas.create_oval(w - 34, y - 10, w - 14, y + 10, fill=button_color, outline="", tags="remove")
            self.canvas.create_line(w - 29, y, w - 19, y, fill=TEXT, width=2, tags="remove")

        self.canvas.configure(scrollregion=(0, 0, w, max(len(self.items) * self.ROW + 4,
                                                         self.canvas.winfo_height())))


class App(tk.Tk):
    def __init__(self):
        # makes text sharp on Windows
        if os.name == "nt":
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                pass

        super().__init__()

        self.title("Video Downloader")
        self.configure(bg=BG)

        self.folder = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "Videos"))
        self.quality = tk.StringVar(value="1080p")
        self.fps = tk.StringVar(value="Any")
        self.audio_only = tk.BooleanVar(value=False)
        self.thumbnail = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Ready")

        # the download thread puts messages for the window here
        self.messages = queue.Queue()
        self.downloading = False
        self.tick = 0

        # we draw our own title bar, only on Windows: other systems can't minimize such a window
        self.frameless = os.name == "nt"
        self.title_buttons = []

        self.make_styles()
        self.make_widgets()

        # size is counted after widgets are created, so it fits with 125-150% scaling
        self.update_idletasks()
        width = max(self.winfo_reqwidth(), 720)
        height = self.winfo_reqheight()
        x = max((self.winfo_screenwidth() - width) // 2, 0)
        y = max((self.winfo_screenheight() - height) // 2, 0)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.minsize(width, height)

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(100, self.check_messages)
        self.attributes("-alpha", 0.0)
        if self.frameless:
            self.remove_title_bar()
        self.fade_in()
        self.animate()

    def remove_title_bar(self):
        self.overrideredirect(True)
        # thin border, so the window doesn't merge with a dark background
        self.configure(highlightthickness=1, highlightbackground=BORDER, highlightcolor=BORDER)
        self.update_idletasks()

        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(self.winfo_id())
        # WS_SYSMENU and WS_MINIMIZEBOX: Alt+F4 and click on the taskbar icon keep working
        style = user32.GetWindowLongW(hwnd, -16)
        user32.SetWindowLongW(hwnd, -16, style | 0x00080000 | 0x00020000)
        # without WS_EX_APPWINDOW a frameless window has no icon on the taskbar
        ex_style = user32.GetWindowLongW(hwnd, -20)
        user32.SetWindowLongW(hwnd, -20, (ex_style & ~0x00000080) | 0x00040000)
        # the taskbar notices the change only after the window is shown again
        self.withdraw()
        self.deiconify()
        self.focus_force()

    def minimize(self):
        # iconify() doesn't work with overrideredirect, so we ask Windows directly
        user32 = ctypes.windll.user32
        user32.ShowWindow(user32.GetParent(self.winfo_id()), 6)

    def start_move(self, event):
        self.move_offset = (event.x_root - self.winfo_x(), event.y_root - self.winfo_y())

    def move_window(self, event):
        dx, dy = self.move_offset
        self.geometry(f"+{event.x_root - dx}+{event.y_root - dy}")

    def start_resize(self, event):
        self.resize_start = (event.x_root, event.y_root, self.winfo_width(), self.winfo_height())

    def resize_window(self, event):
        x, y, width, height = self.resize_start
        min_width, min_height = self.minsize()
        width = max(width + event.x_root - x, min_width)
        height = max(height + event.y_root - y, min_height)
        self.geometry(f"{width}x{height}")

    def fade_in(self, alpha=0.0):
        alpha = min(alpha + 0.08, 1.0)
        self.attributes("-alpha", alpha)
        if alpha < 1.0:
            self.after(20, self.fade_in, alpha)

    # one loop for all animations, about 30 fps
    def animate(self):
        self.tick += 1
        self.button.animate()
        self.progress_bar.animate(self.downloading)
        self.draw_header()
        self.link_list.animate()
        for widget in (self.quality_box, self.fps_box, self.audio_check, self.thumbnail_check,
                       *self.title_buttons):
            widget.animate()

        text = self.status.get()
        # animate only the dots that are already there, not after "45%"
        if self.downloading and text.endswith("..."):
            text = text.rstrip(".") + "." * (self.tick // 12 % 4)
        self.status_label.configure(text=text)
        self.after(33, self.animate)

    def draw_header(self):
        self.header.delete("all")
        self.header.create_text(0, max(18, self.title_height // 2), anchor="w", text="Video Downloader",
                                fill=TEXT, font=("Segoe UI", 20, "bold"))
        # gradient line that slowly moves
        w = self.header.winfo_width()
        bottom = max(50, self.title_height + 14)
        for i in range(60):
            t = (i / 60 + self.tick / 150) % 1
            color = mix(BLUE, PINK, 1 - abs(2 * t - 1))
            self.header.create_rectangle(i * w / 60, bottom - 6, (i + 1) * w / 60 + 1, bottom - 3, fill=color, outline="")

    def make_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")

        style.configure(".", background=BG, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Gray.TLabel", foreground=GRAY)

        style.configure("TEntry", fieldbackground=FIELD, insertcolor=TEXT, padding=8,
                        bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER)
        style.map("TEntry", bordercolor=[("focus", BLUE)], lightcolor=[("focus", BLUE)])

        style.configure("Vertical.TScrollbar", background=BORDER, troughcolor=FIELD, arrowcolor=GRAY,
                        bordercolor=FIELD, lightcolor=BORDER, darkcolor=BORDER)
        style.map("Vertical.TScrollbar", background=[("active", BLUE)])

        style.configure("TButton", background=FIELD, padding=(12, 7), borderwidth=0)
        style.map("TButton", background=[("active", BORDER)])


    def make_widgets(self):
        main = ttk.Frame(self, padding=24)
        main.pack(fill="both", expand=True)

        # the title is bigger with 125-150% scaling, so the height depends on the font
        self.title_height = tkfont.Font(family="Segoe UI", size=20, weight="bold").metrics("linespace")
        self.header = tk.Canvas(main, height=max(50, self.title_height + 14), bg=BG, highlightthickness=0)
        self.header.pack(fill="x", pady=(0, 10))
        if self.frameless:
            # the header is used to drag the window
            self.header.bind("<Button-1>", self.start_move)
            self.header.bind("<B1-Motion>", self.move_window)

            close = TitleButton(self.header, "close", RED, self.on_close)
            close.place(relx=1.0, y=2, anchor="ne")
            minimize = TitleButton(self.header, "minimize", BORDER, self.minimize)
            minimize.place(relx=1.0, x=-38, y=2, anchor="ne")
            self.title_buttons = [minimize, close]

        ttk.Label(main, text="Add video links", style="Gray.TLabel").pack(anchor="w", pady=(4, 8))

        # new link input with + button
        add_frame = ttk.Frame(main)
        add_frame.pack(fill="x", pady=(0, 8))
        self.new_link = ttk.Entry(add_frame)
        self.new_link.pack(side="left", fill="x", expand=True)
        self.new_link.bind("<Return>", lambda e: self.add_links())
        self.bind_class("TEntry", "<Control-KeyPress>", self.paste_any_layout, add="+")
        self.add_button = ttk.Button(add_frame, text="+", width=3, command=self.add_links)
        self.add_button.pack(side="left", padx=(8, 0))

        self.link_list = LinkList(main)
        self.link_list.pack(fill="both", expand=True)

        # settings
        settings = ttk.Frame(main)
        settings.pack(fill="x", pady=12)

        ttk.Label(settings, text="Quality").pack(side="left")
        self.quality_box = Dropdown(settings, self.quality,
                                    ("Best available", "1080p", "720p", "480p", "360p"), 170)
        self.quality_box.pack(side="left", padx=(8, 24))

        ttk.Label(settings, text="FPS").pack(side="left")
        self.fps_box = Dropdown(settings, self.fps, ("Any", "60 fps max", "30 fps max"), 150)
        self.fps_box.pack(side="left", padx=(8, 0))

        checks = ttk.Frame(main)
        checks.pack(fill="x", pady=(0, 12))
        self.audio_check = CheckBox(checks, "Audio only (MP3)", self.audio_only, self.on_audio_click)
        self.audio_check.pack(side="left")
        self.thumbnail_check = CheckBox(checks, "Save thumbnail (JPG)", self.thumbnail)
        self.thumbnail_check.pack(side="left", padx=(16, 0))

        # save folder
        ttk.Label(main, text="Save to").pack(anchor="w", pady=(0, 4))
        folder_frame = ttk.Frame(main)
        folder_frame.pack(fill="x")
        ttk.Entry(folder_frame, textvariable=self.folder).pack(side="left", fill="x", expand=True)
        ttk.Button(folder_frame, text="Browse", command=self.choose_folder).pack(side="left", padx=(8, 0))

        # button, progress and status
        self.button = GlowButton(main, "Download", self.start_download)
        self.button.pack(fill="x", pady=(16, 10))

        self.progress_bar = ProgressBar(main)
        self.progress_bar.pack(fill="x")

        status_frame = ttk.Frame(main)
        status_frame.pack(fill="x", pady=(8, 0))
        self.dot = tk.Label(status_frame, text="●", bg=BG, fg=GREEN)
        self.dot.pack(side="left", padx=(0, 6))
        self.status_label = ttk.Label(status_frame, style="Gray.TLabel")
        self.status_label.pack(side="left")

        if self.frameless:
            # corner to resize the window, the system frame is gone
            grip = tk.Canvas(self, width=14, height=14, bg=BG, highlightthickness=0, cursor="size_nw_se")
            for offset in (2, 6, 10):
                grip.create_line(offset, 13, 13, offset, fill=GRAY)
            grip.place(relx=1.0, rely=1.0, x=-2, y=-2, anchor="se")
            grip.bind("<Button-1>", self.start_resize)
            grip.bind("<B1-Motion>", self.resize_window)

    def paste_any_layout(self, event):
        # Ctrl+V doesn't work in tkinter with a Russian keyboard layout on Windows
        if os.name == "nt" and event.keycode == 86 and event.keysym.lower() != "v":
            event.widget.event_generate("<<Paste>>")
            return "break"

    def add_links(self):
        if self.downloading:
            return
        # you can paste many links at once, they become separate rows
        for url in self.new_link.get().split():
            self.link_list.add(url)
        self.new_link.delete(0, "end")

    def set_locked(self, locked):
        self.link_list.locked = locked
        self.link_list.draw()
        self.add_button.state(["disabled" if locked else "!disabled"])
        # changing settings during a download has no effect, so don't allow it
        self.audio_check.set_enabled(not locked)
        self.thumbnail_check.set_enabled(not locked)
        enabled = not locked and not self.audio_only.get()
        self.quality_box.set_enabled(enabled)
        self.fps_box.set_enabled(enabled)

    def on_audio_click(self):
        # mp3 doesn't need quality and fps
        enabled = not self.audio_only.get()
        self.quality_box.set_enabled(enabled)
        self.fps_box.set_enabled(enabled)

    def choose_folder(self):
        path = filedialog.askdirectory(initialdir=self.folder.get())
        if path:
            self.folder.set(path)

    def start_download(self):
        # add the link that is still in the input
        self.add_links()
        links = [(i, item["url"]) for i, item in enumerate(self.link_list.items) if item["state"] != "done"]

        folder = self.folder.get().strip()

        if not links:
            messagebox.showwarning("Error", "Add at least one new link")
            return
        if not folder:
            messagebox.showwarning("Error", "Choose a folder")
            return
        if yt_dlp is None:
            messagebox.showerror("Error", "Run Install Dependencies.bat first")
            return
        if shutil.which("ffmpeg") is None:
            messagebox.showerror("Error", "FFmpeg not found. Install it and add it to PATH")
            return
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as e:
            messagebox.showerror("Error", f"Can't create folder:\n{e}")
            return

        self.downloading = True
        self.set_locked(True)
        self.button.set_enabled(False, "Downloading...")
        self.dot.configure(fg=ORANGE)
        self.progress_bar.value = 0
        self.progress_bar.target = 0
        self.status.set("Starting...")

        # read settings here because tkinter is not safe to use from another thread
        options = self.get_options(folder)
        thread = threading.Thread(target=self.download, args=(links, options), daemon=True)
        thread.start()

    def get_options(self, folder):
        options = {
            "noplaylist": True,
            "progress_hooks": [self.progress_hook],
            "postprocessor_hooks": [self.postprocessor_hook],
            "postprocessors": [],
        }

        if self.thumbnail.get():
            # saved next to the file with the same name
            options["writethumbnail"] = True
            options["postprocessors"].append({
                "key": "FFmpegThumbnailsConvertor",
                "format": "jpg",
                "when": "before_dl",
            })

        if self.audio_only.get():
            options["format"] = "bestaudio/best"
            options["outtmpl"] = os.path.join(folder, "%(title).150B [%(id)s].%(ext)s")
            options["postprocessors"].append({
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            })
            return options

        filters = ""
        if self.quality.get() != "Best available":
            height = self.quality.get().replace("p", "")
            filters += f"[height<={height}]"
        if self.fps.get() != "Any":
            fps = self.fps.get().split()[0]
            filters += f"[fps<={fps}]"

        options["format"] = f"bestvideo{filters}+bestaudio/best{filters}"
        # for the same resolution prefer codecs that play well in mp4
        options["format_sort"] = ["res", "fps", "vcodec:h264", "acodec:m4a"]
        options["merge_output_format"] = "mp4"
        # height and fps in the name, so another quality is not skipped as already downloaded
        options["outtmpl"] = os.path.join(folder, "%(title).150B [%(id)s] %(height)sp%(fps|)s.%(ext)s")
        return options

    # these three functions run in another thread, so they only put messages in the queue
    def download(self, links, options):
        errors = []
        for i, (index, link) in enumerate(links, start=1):
            self.messages.put(("item", (index, "active")))
            self.messages.put(("status", f"Video {i} of {len(links)}..."))
            self.messages.put(("progress", 0))
            try:
                with yt_dlp.YoutubeDL(options) as ydl:
                    ydl.download([link])
                self.messages.put(("item", (index, "done")))
            except Exception as e:
                self.messages.put(("item", (index, "error")))
                errors.append(f"{link}\n{e}")
        self.messages.put(("done", (len(links), errors)))

    def progress_hook(self, data):
        if data["status"] != "downloading":
            return
        total = data.get("total_bytes") or data.get("total_bytes_estimate")
        if total:
            percent = min(data.get("downloaded_bytes", 0) / total * 100, 100)
            self.messages.put(("progress", percent))
            self.messages.put(("status", f"Downloading... {percent:.0f}%"))
        else:
            self.messages.put(("status", "Downloading..."))

    def postprocessor_hook(self, data):
        if data["status"] == "started":
            self.messages.put(("status", "Processing with FFmpeg..."))

    def check_messages(self):
        while not self.messages.empty():
            kind, value = self.messages.get()
            if kind == "status":
                self.status.set(value)
            elif kind == "progress":
                self.progress_bar.target = value
            elif kind == "item":
                self.link_list.set_state(*value)
            elif kind == "done":
                self.finish(value[0], value[1])
        self.after(100, self.check_messages)

    def finish(self, count, errors):
        self.downloading = False
        self.set_locked(False)
        self.button.set_enabled(True, "Download")
        self.dot.configure(fg=RED if errors else GREEN)

        if errors:
            self.status.set(f"Done: {count - len(errors)} ok, {len(errors)} failed")
            # show only first 3, or the window will not fit the screen
            text = "\n\n".join(error[:300] for error in errors[:3])
            messagebox.showerror("Some downloads failed", text)
        else:
            self.progress_bar.target = 100
            self.status.set("Done!")
            messagebox.showinfo("Done", f"Downloaded: {count}")

    def on_close(self):
        if self.downloading:
            if not messagebox.askyesno("Exit", "Download is not finished. Exit anyway?"):
                return
        self.destroy()


if __name__ == "__main__":
    app = App()
    app.mainloop()