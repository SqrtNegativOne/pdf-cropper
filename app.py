"""
app.py  --  PDFCropper Tkinter application class.
See helpers.py for PDF rendering utilities.
"""

import os
import csv
import tkinter as tk
from tkinter import messagebox
from PIL import ImageTk
import fitz

from helpers import collect_pdfs, render_page


class PDFCropper:
    CANVAS_BG         = "#1e1e1e"
    RECT_COLOR_ACTIVE = "#ff3333"   # red   -- box currently being drawn
    RECT_DASH            = (3, 3)
    _CROSSHAIR_DASH      = (4, 4)
    _CROSSHAIR_STAGGER   = 4        # black line is this many pixels behind the white one
    _ANIM_INTERVAL_MS    = 80       # animation tick: ~12 fps, very light on CPU

    # Distinct hues for committed rectangles — vivid on a dark background,
    # avoiding the red (#ff3333) used for the active drag rectangle.
    _RECT_PALETTE = [
        "#00cc44",  # green
        "#00cccc",  # cyan
        "#cc8800",  # amber
        "#aa44ff",  # violet
        "#cccc00",  # yellow
        "#0099ff",  # sky blue
        "#ff44aa",  # pink
        "#00ffaa",  # mint
    ]

    @staticmethod
    def _rect_color(index):
        """Return a distinct hue for the i-th committed rectangle, cycling if needed."""
        return PDFCropper._RECT_PALETTE[index % len(PDFCropper._RECT_PALETTE)]

    def __init__(self, root, input_folder, output_folder):
        self.root          = root
        self.input_folder  = input_folder
        self.output_folder = output_folder
        os.makedirs(output_folder, exist_ok=True)

        self.pdfs = collect_pdfs(input_folder)
        if not self.pdfs:
            messagebox.showerror("No PDFs", f"No PDF files found\nin:{input_folder}")
            root.destroy()
            return

        # Pre-compute page counts for all PDFs so the status bar can show pages remaining.
        self._pdf_page_counts = []
        for path in self.pdfs:
            with fitz.open(path) as d:
                self._pdf_page_counts.append(len(d))

        self.pdf_index  = 0
        self.page_index = 0
        self.rotation   = 0
        self.doc        = None

        self.saved_state = {}
        self.rects        = []
        self.drag_start   = None
        self.drag_rect_id = None

        self.crop_counter = 0
        self.csv_path     = os.path.join(output_folder, "crops.csv")
        self._init_csv()

        self.scale         = 1.0
        self.x_off         = 0
        self.y_off         = 0
        self.canvas_ids        = []
        self.crosshair_ids     = []
        self._crosshair_stagger = []  # parallel to crosshair_ids: per-line dash stagger

        self._anim_offset = 0
        self._anim_id     = None   # holds the pending after() id so we can cancel it

        self._build_ui()
        self._open_pdf(0)
        self._load_page()

    def _build_ui(self):
        self.root.title("PDF Cropper")
        self.root.configure(bg=self.CANVAS_BG)
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        w, h   = int(sw * 0.9), int(sh * 0.9)
        self.root.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        self.root.resizable(True, True)

        frame = tk.Frame(self.root, bg=self.CANVAS_BG)
        frame.pack(fill=tk.BOTH, expand=True)

        self.scrollbar = tk.Scrollbar(frame, orient=tk.VERTICAL)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.canvas = tk.Canvas(
            frame, bg=self.CANVAS_BG, cursor="crosshair",
            highlightthickness=0, yscrollcommand=self.scrollbar.set
        )
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.scrollbar.config(command=self.canvas.yview)

        self.canvas.bind("<MouseWheel>",
            lambda e: self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        self.status_var = tk.StringVar(value="Loading...")
        tk.Label(
            self.root, textvariable=self.status_var,
            bg="#2d2d2d", fg="#cccccc", anchor="w", padx=8, pady=4,
            font=("Consolas", 10)
        ).pack(fill=tk.X, side=tk.BOTTOM)

        for k in ("d", "D"): self.root.bind(f"<KeyPress-{k}>", self._on_d)
        for k in ("a", "A"): self.root.bind(f"<KeyPress-{k}>", self._on_a)
        for k in ("r", "R"): self.root.bind(f"<KeyPress-{k}>", self._on_r)
        for k in ("q", "Q"): self.root.bind(f"<KeyPress-{k}>", self._on_q)
        self.root.bind("<BackSpace>", self._on_backspace)
        self.root.bind("<Escape>",    self._on_escape)

        self.canvas.bind("<ButtonPress-1>",  self._on_mouse_press)
        self.canvas.bind("<B1-Motion>",       self._on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_mouse_release)
        self.canvas.bind("<Motion>",          self._on_mouse_motion)
        self.canvas.bind("<Leave>",           self._on_mouse_leave)

        self.root.bind("<Configure>", self._on_resize)

        self._tick()  # start the always-running animation loop

    def _open_pdf(self, pdf_index):
        if self.doc is not None:
            self.doc.close()
        self.doc        = fitz.open(self.pdfs[pdf_index])
        self.pdf_index  = pdf_index
        self.page_index = 0

    def _save_page_state(self):
        key = (self.pdf_index, self.page_index)
        self.saved_state[key] = {
            "rects":    list(self.rects),
            "rotation": self.rotation,
        }

    def _load_page(self):
        key   = (self.pdf_index, self.page_index)
        state = self.saved_state.get(key, {})
        self.rects        = list(state.get("rects", []))
        self.rotation     = state.get("rotation", 0)
        self.drag_start   = None
        self.drag_rect_id = None
        self._render_and_draw()

    def _canvas_size(self):
        self.root.update_idletasks()
        return max(self.canvas.winfo_width(), 100), max(self.canvas.winfo_height(), 100)

    def _render_and_draw(self):
        cw, ch = self._canvas_size()
        if not self.doc:
            raise RuntimeError("No PDF document loaded")
        page = self.doc[self.page_index]
        img, scale, x_off, y_off = render_page(page, self.rotation, cw, ch)

        self.scale = scale
        self.x_off = x_off
        self.y_off = y_off
        self._tk_img = ImageTk.PhotoImage(img)

        self.canvas.delete("all")
        self.canvas_ids    = []
        self.crosshair_ids = []

        self.canvas.create_image(0, 0, anchor="nw", image=self._tk_img)
        img_w, img_h = img.size
        self.canvas.configure(scrollregion=(0, 0, img_w, img_h))
        self.canvas.yview_moveto(0)

        for i, (rx0, ry0, rx1, ry1) in enumerate(self.rects):
            color = self._rect_color(i)
            cid = self.canvas.create_rectangle(
                rx0, ry0, rx1, ry1,
                outline=color, width=2, dash=self.RECT_DASH,
                fill=color, stipple="gray25"
            )
            self.canvas_ids.append(cid)

        self._update_status()

    def _update_status(self):
        if not self.doc:
            self.status_var.set("No PDF loaded")
            return
        pdf_name    = os.path.basename(self.pdfs[self.pdf_index])
        total_pages = len(self.doc)

        pages_remaining = (
            (total_pages - self.page_index - 1)
            + sum(self._pdf_page_counts[i] for i in range(self.pdf_index + 1, len(self.pdfs)))
        )

        self.status_var.set(
            f"PDF: {pdf_name} | Page: {self.page_index+1}/{total_pages}"
            f" | Rotation: {self.rotation}° | Crops in this page: {len(self.rects)}"
            f" | Crops: {self.crop_counter} | Pages left: {pages_remaining}"
            f" | [D]next [A]back [R]rotate [Q]quit"
        )

    def _on_d(self, _=None):
        self._save_crops()
        self._save_page_state()
        self._advance()

    def _on_a(self, _=None):
        self._save_page_state()
        self._go_back()

    def _on_r(self, _=None):
        self.rects      = []
        self.canvas_ids = []
        self.rotation   = (self.rotation + 90) % 360
        self._render_and_draw()

    def _on_q(self, _=None):
        self.root.destroy()

    def _on_backspace(self, _=None):
        if self.rects:
            self.rects.pop()
            if self.canvas_ids:
                self.canvas.delete(self.canvas_ids.pop())
            self._update_status()

    def _on_escape(self, _=None):
        if self.drag_rect_id is not None:
            self.canvas.delete(self.drag_rect_id)
            self.drag_rect_id = None
        self.drag_start = None

    def _on_mouse_press(self, event):
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        self.drag_start   = (x, y)
        self.drag_rect_id = self.canvas.create_rectangle(
            x, y, x, y,
            outline=self.RECT_COLOR_ACTIVE, width=2, dash=self.RECT_DASH
        )

    def _on_mouse_drag(self, event):
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        if self.drag_rect_id is not None and self.drag_start is not None:
            x0, y0 = self.drag_start
            self.canvas.coords(self.drag_rect_id, x0, y0, cx, cy)
        self._update_crosshairs(cx, cy)

    def _on_mouse_release(self, event):
        if self.drag_start is None or self.drag_rect_id is None:
            return
        x0, y0 = self.drag_start
        x1, y1 = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        if abs(x1 - x0) < 5 or abs(y1 - y0) < 5:
            self.canvas.delete(self.drag_rect_id)
            self.drag_rect_id = None
            self.drag_start   = None
            return
        rx0, rx1 = (x0, x1) if x0 < x1 else (x1, x0)
        ry0, ry1 = (y0, y1) if y0 < y1 else (y1, y0)
        self.rects.append((rx0, ry0, rx1, ry1))
        self.canvas_ids.append(self.drag_rect_id)
        self.canvas.coords(self.drag_rect_id, rx0, ry0, rx1, ry1)
        color = self._rect_color(len(self.rects) - 1)
        self.canvas.itemconfig(
            self.drag_rect_id,
            outline=color, width=2, fill=color, stipple="gray25"
        )
        self.drag_rect_id = None
        self.drag_start   = None
        self._update_status()

    def _on_mouse_motion(self, event):
        self._update_crosshairs(
            self.canvas.canvasx(event.x),
            self.canvas.canvasy(event.y)
        )

    def _update_crosshairs(self, cx, cy):
        for cid in self.crosshair_ids:
            self.canvas.delete(cid)
        self.crosshair_ids      = []
        self._crosshair_stagger = []
        period = sum(self._CROSSHAIR_DASH)
        for stagger, color in ((0, "white"), (self._CROSSHAIR_STAGGER, "black")):
            off = (self._anim_offset + stagger) % period
            for coords in [(-99999, cy, 99999, cy), (cx, -99999, cx, 99999)]:
                cid = self.canvas.create_line(
                    *coords, fill=color, width=1,
                    dash=self._CROSSHAIR_DASH, dashoffset=off
                )
                self.crosshair_ids.append(cid)
                self._crosshair_stagger.append(stagger)

    def _on_mouse_leave(self, _=None):
        for cid in self.crosshair_ids:
            self.canvas.delete(cid)
        self.crosshair_ids = []

    def _tick(self):
        """Single always-running animation loop. Updates rects and crosshairs each frame."""
        self._anim_offset += 1

        rect_period = sum(self.RECT_DASH)
        for cid in self.canvas_ids:
            self.canvas.itemconfig(cid, dashoffset=self._anim_offset % rect_period)

        ch_period = sum(self._CROSSHAIR_DASH)
        for cid, stagger in zip(self.crosshair_ids, self._crosshair_stagger):
            self.canvas.itemconfig(cid, dashoffset=(self._anim_offset + stagger) % ch_period)

        self._anim_id = self.root.after(self._ANIM_INTERVAL_MS, self._tick)

    def _save_crops(self):
        if not self.rects:
            return
        page     = self.doc[self.page_index]
        pdf_name = os.path.basename(self.pdfs[self.pdf_index])
        cw, ch   = self._canvas_size()
        img, _s, x_off, y_off = render_page(page, self.rotation, cw, ch)
        pdf_stem = os.path.splitext(pdf_name)[0]
        with open(self.csv_path, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            for cx0, cy0, cx1, cy1 in self.rects:
                self.crop_counter += 1
                out_name = f"{pdf_stem}_{self.crop_counter:04d}.png"
                out_path = os.path.join(self.output_folder, out_name)
                img_w, img_h = img.size
                ix0 = max(0, cx0 - x_off)
                iy0 = max(0, cy0 - y_off)
                ix1 = min(img_w, cx1 - x_off)
                iy1 = min(img_h, cy1 - y_off)
                if ix1 > ix0 and iy1 > iy0:
                    img.crop((ix0, iy0, ix1, iy1)).save(out_path, "PNG")
                writer.writerow([
                    self.crop_counter, pdf_name, self.page_index + 1,
                    int(ix0), int(iy0), int(ix1), int(iy1)
                ])

    def _init_csv(self):
        if not os.path.exists(self.csv_path):
            with open(self.csv_path, "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow([
                    "crop_index", "pdf_filename", "page_number",
                    "x0", "y0", "x1", "y1"
                ])

    def _advance(self):
        total_pages = len(self.doc)
        if self.page_index + 1 < total_pages:
            self.page_index += 1
            self._load_page()
        elif self.pdf_index + 1 < len(self.pdfs):
            self._open_pdf(self.pdf_index + 1)
            self._load_page()
        else:
            messagebox.showinfo(
                "Done",
                f"All PDFs processed.\n{self.crop_counter} crops saved to:\n{self.output_folder}"
            )
            self.root.destroy()

    def _go_back(self):
        if self.page_index > 0:
            self.page_index -= 1
            self._load_page()
        elif self.pdf_index > 0:
            self._open_pdf(self.pdf_index - 1)
            self.page_index = len(self.doc) - 1
            self._load_page()

    def _on_resize(self, event):
        if event.widget is self.root:
            self._render_and_draw()
