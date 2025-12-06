import fitz  # PyMuPDF
import re
import requests
import tempfile
from pathlib import Path
from pdf2image import convert_from_path
from PIL import Image
from sympy.parsing.latex import parse_latex
from sympy import simplify
import latex2sympy2
import numpy as np
import io

# -------------------------------
# CONFIG
# -------------------------------

USE_MATHPIX = False   # set True if you have Mathpix credentials
MATHPIX_APP_ID = "YOUR_APP_ID"
MATHPIX_APP_KEY = "YOUR_APP_KEY"

POPPLER_PATH = None  # set if poppler isn't in PATH

# -------------------------------
# 1. Detect if PDF is text-based
# -------------------------------

def is_text_based_pdf(pdf_path: str) -> bool:
    doc = fitz.open(pdf_path)
    for page in doc:
        if page.get_text().strip():
            return True
    return False


# -------------------------------
# 2. Extract raw text (text-based)
# -------------------------------

def extract_text_from_pdf(pdf_path: str) -> str:
    doc = fitz.open(pdf_path)
    all_text = []
    for page in doc:
        all_text.append(page.get_text())
    return "\n".join(all_text)

def looks_like_math(text: str) -> bool:
    if not text:
        return False
    symbols = "=+-*/^∑∫√∞≈≠≤≥"
    score = sum(1 for c in text if c in symbols)
    greek = any(c in text for c in "αβγδεζηθλμνπστωΩ")
    return score >= 2 or greek

def detect_equation_regions(pdf_path: str, start_page: int = 1, end_page: int = None):
    doc = fitz.open(pdf_path)
    num_pages = doc.page_count
    
    # Validate and set page range (convert to 0-indexed for iteration)
    if start_page < 1 or start_page > num_pages:
        raise ValueError(f"start_page must be between 1 and {num_pages}")
    if end_page is None:
        end_page = num_pages
    if end_page < start_page or end_page > num_pages:
        raise ValueError(f"end_page must be between start_page and {num_pages}")
    
    regions = []

    for page_index in range(start_page - 1, end_page):
        page = doc[page_index]
        blocks = page.get_text("blocks")

        for b in blocks:
            
            x0, y0, x1, y1, text, _, _ = b
            if looks_like_math(text):
                regions.append({
                    "page": page_index,
                    "bbox": (x0, y0, x1, y1),
                    "text": text.strip()
                })

    return regions

def crop_region_as_image(pdf_path: str, page_number: int, bbox):
    doc = fitz.open(pdf_path)
    page = doc[page_number]

    mat = fitz.Matrix(3, 3)  # 3x DPI boost for OCR accuracy
    pix = page.get_pixmap(matrix=mat, clip=fitz.Rect(bbox))

    img_bytes = pix.tobytes("png")
    image = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    return image


# -------------------------------
# 3. Convert scanned PDF to images
# -------------------------------

def pdf_to_images(pdf_path: str):
    return convert_from_path(pdf_path, poppler_path=POPPLER_PATH)


# -------------------------------
# 4. Math OCR via Mathpix (API)
# -------------------------------

def mathpix_ocr(image: Image.Image) -> str:
    url = "https://api.mathpix.com/v3/text"
    headers = {
        "app_id": MATHPIX_APP_ID,
        "app_key": MATHPIX_APP_KEY,
        "Content-type": "application/json"
    }

    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        image.save(f.name)
        with open(f.name, "rb") as img_file:
            img_base64 = img_file.read().hex()

    payload = {
        "src": f"data:image/png;base64,{img_base64}",
        "formats": ["latex_styled"]
    }

    r = requests.post(url, json=payload, headers=headers)
    r.raise_for_status()
    return r.json().get("latex_styled", "")


# -------------------------------
# 5. Local LaTeX OCR via pix2tex
# -------------------------------

def pix2tex_ocr(image: Image.Image) -> str:
    from pix2tex.cli import LatexOCR
    model = LatexOCR()
    return model(image)


# -------------------------------
# 6. Normalize extracted LaTeX
# -------------------------------

def normalize_latex(latex: str) -> str:
    latex = latex.strip()

    # remove display styles and spacing
    latex = re.sub(r"\\displaystyle", "", latex)
    latex = re.sub(r"\\,|\\;|\\!", "", latex)

    # remove \text{...}
    latex = re.sub(r"\\text\{([^}]*)\}", r"\1", latex)

    # normalize multiplication
    latex = latex.replace(r"\cdot", "*")

    # normalize common domains
    latex = latex.replace(r"\mathbb{R}", "R")

    # fix malformed fractions
    latex = re.sub(r"\\frac\s*([^\{])\s*([^\{])", r"\\frac{\1}{\2}", latex)

    return latex


# -------------------------------
# 7. Extract candidate LaTeX blocks from text
# -------------------------------

def extract_latex_blocks(text: str):
    blocks = []

    # $$ ... $$ blocks
    blocks += re.findall(r"\$\$(.*?)\$\$", text, re.S)

    # \( ... \)
    blocks += re.findall(r"\\\((.*?)\\\)", text, re.S)

    # \[ ... \]
    blocks += re.findall(r"\\\[(.*?)\\\]", text, re.S)

    # inline $...$
    blocks += re.findall(r"\$(.*?)\$", text)

    return list(set(b.strip() for b in blocks if len(b.strip()) > 2))


# -------------------------------
# 8. Convert LaTeX → SymPy safely
# -------------------------------

def latex_to_sympy_safe(latex: str):
    try:
        return parse_latex(latex)
    except Exception as e1:
        print(f"Failed to parse LaTeX to SymPy 1: {e1}")
        # fallback parser
        try:
            return latex2sympy2.latex2sympy(latex)
        except Exception as e:
            print(f"Failed to parse LaTeX to SymPy: {e}")
            return None


# -------------------------------
# 9. Full Pipeline
# -------------------------------

def process_pdf(pdf_path: str, start_page: int = 1, end_page: int = None):
    print(f"Processing: {pdf_path} (pages {start_page}{'' if end_page is None else f' to {end_page}'})")
    results = []

    doc = fitz.open(pdf_path)
    num_pages = doc.page_count

    if start_page < 1 or start_page > num_pages:
        raise ValueError(f"start_page must be between 1 and {num_pages}")
    if end_page is None:
        end_page = num_pages
    if end_page < start_page or end_page > num_pages:
        raise ValueError(f"end_page must be between start_page and {num_pages}")

    # detect text vs image based on the selected page range
    text_based = False
    for pno in range(start_page - 1, end_page):
        if doc[pno].get_text().strip():
            text_based = True
            break

    if text_based:
        print("PDF detected as TEXT-BASED (within selected pages)")
        raw_parts = []
        for pno in range(start_page - 1, end_page):
            raw_parts.append(doc[pno].get_text())
        raw_text = "\n".join(raw_parts)
        #print(raw_text)
        print("Extracted Text Length:", len(raw_text))
        latex_blocks = extract_latex_blocks(raw_text)

        if not latex_blocks:
            print("⚠️ No LaTeX detected — switching to layout-based OCR")

            regions = detect_equation_regions(pdf_path, start_page, end_page)

            for r in regions:
                try:
                    img = crop_region_as_image(pdf_path, r["page"], r["bbox"])

                    if USE_MATHPIX:
                        latex = mathpix_ocr(img)
                    else:
                        latex = pix2tex_ocr(img)
                except Exception as e:
                    print(f"Warning: error processing region on page {r.get('page')}, bbox {r.get('bbox')}: {e}")
                    continue

                latex_blocks.append(latex)
        print(f"Extracted {len(latex_blocks)} LaTeX blocks from text.")


    else:
        print("PDF detected as IMAGE-BASED (within selected pages)")
        images = convert_from_path(pdf_path, first_page=start_page, last_page=end_page, poppler_path=POPPLER_PATH)

        latex_blocks = []
        for img in images:
            if USE_MATHPIX:
                latex_blocks.append(mathpix_ocr(img))
            else:
                latex_blocks.append(pix2tex_ocr(img))

    for latex in latex_blocks:
        norm = normalize_latex(latex)
        sympy_obj = latex_to_sympy_safe(norm)

        result = {
            "latex_raw": latex,
            "latex_normalized": norm,
            "sympy": str(sympy_obj) if sympy_obj else None,
            "parsed": sympy_obj is not None
        }

        results.append(result)

    return results


# -------------------------------
# 10. Example Run
# -------------------------------

if __name__ == "__main__":
    pdf_file = "sample.pdf"   # <--- change this
    parsed = process_pdf(pdf_file, 12, 13)

    for i, r in enumerate(parsed, 1):
        print(f"\n--- Equation {i} ---")
        print("LaTeX (raw):", r["latex_raw"])
        print("LaTeX (norm):", r["latex_normalized"])
        print("SymPy:", r["sympy"])
        print("Parsed OK:", r["parsed"])

//\mp\rfloor_{\mathrm{111C},}\ \mathrm{D_{TO}}\vert_{\displaystyle\sim\ Q\rangle}\ \le\ \frac{E(x)}{x}
