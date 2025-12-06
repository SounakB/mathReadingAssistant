from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from PIL import Image
import io

from sympy.parsing.latex import parse_latex
import sympy as sp

# Optional: if you want a fallback LaTeX → SymPy
try:
    import latex2sympy2
except ImportError:
    latex2sympy2 = None

app = FastAPI()
from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from PIL import Image
import io

from sympy.parsing.latex import parse_latex
import sympy as sp

# Optional: if you want a fallback LaTeX → SymPy
try:
    import latex2sympy2
except ImportError:
    latex2sympy2 = None

app = FastAPI()

# CORS so your React dev server can talk to this
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten this in prod
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class OcrResult(BaseModel):
    latex_raw: str
    latex_normalized: str
    sympy: Optional[str]
    parsed: bool


def normalize_latex(latex: str) -> str:
    """Very basic LaTeX normalization."""
    import re

    latex = latex.strip()

    # remove display styles and spacing
    latex = latex.replace(r"\displaystyle", "")
    latex = latex.replace(r"\,", "").replace(r"\;", "").replace(r"\!", "")

    # remove \text{...}
    latex = re.sub(r"\\text\{([^}]*)\}", r"\1", latex)

    # normalize multiplication
    latex = latex.replace(r"\cdot", "*")

    # normalize common domains
    latex = latex.replace(r"\mathbb{R}", "R")

    return latex


def latex_to_sympy_safe(latex: str):
    """Try parse_latex, then latex2sympy2 if available."""
    try:
        return parse_latex(latex)
    except Exception:
        if latex2sympy2 is not None:
            try:
                return latex2sympy2.latex2sympy(latex)
            except Exception:
                return None
        return None


def dummy_ocr(image: Image.Image) -> str:
    """
    Placeholder OCR.
    Replace this with a real OCR like Mathpix or pix2tex.
    """
    # TODO: integrate pix2tex or Mathpix here.
    # For now, return a fixed LaTeX string so the flow works.
    return r"\int_0^1 x^2 e^{-x} \, dx"

def pix2tex_ocr(image: Image.Image) -> str:
    from pix2tex.cli import LatexOCR
    model = LatexOCR()
    return model(image)


# Example for Mathpix integration (pseudo code):
#
# def mathpix_ocr(image: Image.Image) -> str:
#     import requests, base64
#     APP_ID = "YOUR_APP_ID"
#     APP_KEY = "YOUR_APP_KEY"
#     buffer = io.BytesIO()
#     image.save(buffer, format="PNG")
#     img_base64 = base64.b64encode(buffer.getvalue()).decode()
#     r = requests.post(
#         "https://api.mathpix.com/v3/text",
#         headers={
#             "app_id": APP_ID,
#             "app_key": APP_KEY,
#             "Content-type": "application/json",
#         },
#         json={
#             "src": f"data:image/png;base64,{img_base64}",
#             "formats": ["latex_styled"],
#         },
#     )
#     r.raise_for_status()
#     return r.json().get("latex_styled", "")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/ocr-image", response_model=OcrResult)
async def ocr_image(file: UploadFile = File(...)):
    """
    Accepts an image (screenshot of an equation region),
    runs OCR → LaTeX → SymPy.
    """
    image_bytes = await file.read()
    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")

    # 1) OCR (replace dummy_ocr with real one)
    latex_raw = pix2tex_ocr(image)

    # 2) Normalize LaTeX
    latex_norm = normalize_latex(latex_raw)

    # 3) Parse with SymPy
    sympy_obj = latex_to_sympy_safe(latex_norm)

    return OcrResult(
        latex_raw=latex_raw,
        latex_normalized=latex_norm,
        sympy=str(sympy_obj) if sympy_obj is not None else None,
        parsed=sympy_obj is not None,
    )
