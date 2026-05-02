"""
helpers.py  —  Pure utility functions: PDF discovery and page rendering.
No UI code lives here.
"""

import math
import os
import glob

from PIL import Image
import fitz  # PyMuPDF


def collect_pdfs(folder: str) -> list[str]:
    """Return a sorted list of PDF paths found in *folder*."""
    pattern = os.path.join(folder, "*.pdf")
    paths = sorted(glob.glob(pattern), key=lambda p: os.path.basename(p).lower())
    return paths


def render_page(page: fitz.Page, rotation: float, target_w: int, _target_h: int):
    """
    Render *page* at *rotation* degrees (arbitrary float), scaled so the image
    fills *target_w* pixels wide.

    Returns (PIL.Image, scale_factor, transform_matrix).
    transform_matrix maps PDF page coordinates → canvas pixel coordinates.
    Use ~transform_matrix to convert canvas coords back to PDF coords.
    """
    angle = math.radians(rotation)
    pw, ph = page.rect.width, page.rect.height
    rotated_w = abs(pw * math.cos(angle)) + abs(ph * math.sin(angle))
    scale = target_w / rotated_w

    mat = fitz.Matrix(scale, scale).prerotate(rotation)

    # Shift so all four page corners map to non-negative canvas coordinates.
    # Without this, content at negative coords would be clipped by get_pixmap.
    corners = [fitz.Point(x, y) * mat for x, y in [(0, 0), (pw, 0), (pw, ph), (0, ph)]]
    mat.e += -min(c.x for c in corners)
    mat.f += -min(c.y for c in corners)

    pixmap = page.get_pixmap(matrix=mat, alpha=False)
    img = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    return img, scale, mat
