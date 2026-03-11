"""
pdf_cropper.py  --  Entry point for the interactive PDF crop tool.

Usage: python pdf_cropper.py <input_folder> <output_folder>

Controls:
Click+drag  -- draw a crop rectangle (multiple per page)
Backspace   -- remove last rectangle
Escape      -- cancel rectangle currently being drawn
D           -- save all rectangles as PNG crops, advance to next page
A           -- go to previous page (boxes are remembered)
R           -- rotate current page 90 degrees clockwise
Q           -- quit immediately
"""

import sys
import os
import ctypes
import tkinter as tk
from tkinter import filedialog, messagebox

# Fix blurry/pixelated dialogs on Windows high-DPI displays (must run before any window is created)
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

from app import PDFCropper


def pick_folder(title):
    """Open a native OS folder-picker dialog and return the chosen path (or '' if cancelled)."""
    tmp = tk.Tk()
    tmp.withdraw()          # hide the blank root window
    tmp.attributes("-topmost", True)  # bring dialog to front
    folder = filedialog.askdirectory(title=title, parent=tmp)
    tmp.destroy()
    return folder


def main():
    input_folder  = sys.argv[1] if len(sys.argv) > 1 else ""
    output_folder = sys.argv[2] if len(sys.argv) > 2 else ""

    # --- Input folder ---
    if not input_folder:
        input_folder = pick_folder("Select input folder (containing PDFs)")
        if not input_folder:
            print("No input folder selected. Exiting.")
            sys.exit(0)

    if not os.path.isdir(input_folder):
        print(f"Error: input folder does not exist: {input_folder}")
        sys.exit(1)

    # --- Output folder (default: <input>/output) ---
    if not output_folder:
        output_folder = os.path.join(input_folder, "output")

    root = tk.Tk()
    PDFCropper(root, input_folder, output_folder)
    root.mainloop()


if __name__ == "__main__":
    main()