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
import tkinter as tk

from app import PDFCropper


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)

    input_folder  = sys.argv[1]
    output_folder = sys.argv[2]

    if not os.path.isdir(input_folder):
        print(f"Error: input folder does not exist: {input_folder}")
        sys.exit(1)

    root = tk.Tk()
    PDFCropper(root, input_folder, output_folder)
    root.mainloop()


if __name__ == "__main__":
    main()