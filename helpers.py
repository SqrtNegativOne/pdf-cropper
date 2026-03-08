"""
helpers.py  —  Pure utility functions: PDF discovery and page rendering.
No UI code lives here.
"""

import os
import glob

from PIL import Image
import fitz  # PyMuPDF


def collect_pdfs(folder: str) -> list[str]:
    """Return a sorted list of PDF paths found in *folder*."""
    pattern = os.path.join(folder, "*.pdf")
    paths = sorted(glob.glob(pattern), key=lambda p: os.path.basename(p).lower())
    return paths


def render_page(page: fitz.Page, rotation: int, target_w: int, _target_h: int):
    """
    Render *page* at *rotation* degrees, scaled so the image fills *target_w*
    pixels wide. The user scrolls vertically for page height.

    Returns (PIL.Image, scale_factor, x_offset, y_offset).
    Offsets are always 0 — kept for API compatibility.
    """
    rect = page.rect
    rotated_w = rect.width if rotation % 180 == 0 else rect.height

    scale = target_w / rotated_w
    mat = fitz.Matrix(scale, scale).prerotate(rotation)
    pixmap = page.get_pixmap(matrix=mat, alpha=False)
    img = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)

    return img, scale, 0, 0
