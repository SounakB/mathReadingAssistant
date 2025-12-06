import React, { useRef, useState, useEffect } from "react";
import * as pdfjsLib from "pdfjs-dist";
import "pdfjs-dist/web/pdf_viewer.css";
//import MathJax from "react-mathjax2";
import type { PDFDocumentProxy } from "pdfjs-dist";
//import pdfjsWorker from "pdfjs-dist/build/pdf.worker.entry";
import { WorkerMessageHandler } from "pdfjs-dist/build/pdf.worker.min.mjs";
import { MathJax, MathJaxContext } from "better-react-mathjax";

console.log(`PDF.js version: ${pdfjsLib.version}`);

// PDF.js worker setup
pdfjsLib.GlobalWorkerOptions.workerSrc = new URL(
  WorkerMessageHandler,
  import.meta.url
).toString();
//"./workers/pdf.worker.js";
//"//0.0.0.0:8001/worker.js";
// adjust path as needed for your bundler
//`//cdnjs.cloudflare.com/ajax/libs/pdf.js/${pdfjsLib.version}/pdf.worker.min.js`;

interface OcrResult {
  parsed: boolean;
  latex_raw: string;
  latex_normalized: string;
  sympy: string;
}

const API_URL = "http://localhost:8010";

function App() {
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [pdfDoc, setPdfDoc] = useState<PDFDocumentProxy | null>(null);
  const [pageNum, setPageNum] = useState(1);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const [isDragging, setIsDragging] = useState(false);
  const [start, setStart] = useState({ x: 0, y: 0 });
  const [end, setEnd] = useState({ x: 0, y: 0 });

  const [ocrResult, setOcrResult] = useState<OcrResult | null>({
    "latex_raw": "\\int_0^1 x^2 e^{-x} \\, dx",
    "latex_normalized": `\\int_0^1 x^2 e^{-x} \\, dx`,
    "sympy": "Integral(x**2*exp(-x), (x, 0, 1))",
    "parsed": true
  });
  const [loading, setLoading] = useState(false);

  // Load PDF when file changes
  useEffect(() => {
    if (!pdfFile) return;

    const fileReader = new FileReader();
    fileReader.onload = async (e) => {
      const result = e.target?.result;
      if (!result || typeof result === 'string') return;
      const typedArray = new Uint8Array(result);
      const pdf = await pdfjsLib.getDocument({ data: typedArray }).promise;
      setPdfDoc(pdf);
      setPageNum(1);
    };
    fileReader.readAsArrayBuffer(pdfFile);
  }, [pdfFile]);

  // Render page when pdfDoc or pageNum changes
  useEffect(() => {
    const renderPage = async () => {
      if (!pdfDoc || !canvasRef.current) return;
      const page = await pdfDoc.getPage(pageNum);
      const viewport = page.getViewport({ scale: 1.5 }); // adjust zoom
      const canvas = canvasRef.current;
      const context = canvas.getContext("2d");
      if (!context) return;
      canvas.width = viewport.width;
      canvas.height = viewport.height;

      const renderContext = {
        canvasContext: context,
        viewport,
        canvas,
      };
      await page.render(renderContext).promise;
    };
    renderPage();
  }, [pdfDoc, pageNum]);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) setPdfFile(file);
  };

  // Mouse handlers for selection rectangle
  const onMouseDown = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!canvasRef.current) return;

    const rect = canvasRef.current.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;

    setIsDragging(true);
    setStart({ x, y });
    setEnd({ x, y });
  };

  const onMouseMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!isDragging || !canvasRef.current) return;

    const rect = canvasRef.current.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    setEnd({ x, y });
  };

  const onMouseUp = () => {
    setIsDragging(false);
  };

  const getSelectionRect = () => {
    const x = Math.min(start.x, end.x);
    const y = Math.min(start.y, end.y);
    const w = Math.abs(end.x - start.x);
    const h = Math.abs(end.y - start.y);
    return { x, y, w, h };
  };

  const sendSelectionToBackend = async () => {
    if (!canvasRef.current) return;
    const { x, y, w, h } = getSelectionRect();
    if (w < 5 || h < 5) {
      alert("Selection too small");
      return;
    }

    setLoading(true);
    setOcrResult(null);

    // Create offscreen canvas with the cropped area
    const sourceCanvas = canvasRef.current;
    const offCanvas = document.createElement("canvas");
    offCanvas.width = w;
    offCanvas.height = h;
    const offCtx = offCanvas.getContext("2d");
    if (!offCtx) {
      setLoading(false);
      return;
    }

    offCtx.drawImage(
      sourceCanvas,
      x,
      y,
      w,
      h,
      0,
      0,
      w,
      h
    );

    offCanvas.toBlob(async (blob) => {
      if (!blob) {
        setLoading(false);
        return;
      }

      const formData = new FormData();
      formData.append("file", blob, "selection.png");

      try {
        const res = await fetch(`${API_URL}/ocr-image`, {
          method: "POST",
          body: formData,
        });
        const data = await res.json();
        console.log("OCR response:", data);
        setOcrResult(data);
      } catch (err) {
        console.error(err);
        alert("OCR request failed");
      } finally {
        setLoading(false);
      }
    }, "image/png");
  };

  const renderSelectionOverlay = () => {
    if (!isDragging && start.x === end.x && start.y === end.y) return null;
    const { x, y, w, h } = getSelectionRect();
    return (
      <div
        style={{
          position: "absolute",
          border: "2px solid red",
          left: x,
          top: y,
          width: w,
          height: h,
          pointerEvents: "none",
          boxSizing: "border-box",
        }}
      />
    );
  };

  return (
    <div style={{ display: "flex", height: "100vh", fontFamily: "sans-serif" }}>
      {/* Left panel: PDF + selection */}
      <div style={{ flex: 2, position: "relative", padding: 10 }}>
        <h3>PDF → select equation → OCR</h3>
        <input type="file" accept="application/pdf" onChange={handleFileChange} />
        {pdfDoc && (
          <div style={{ marginTop: 10 }}>
            <button
              disabled={pageNum <= 1}
              onClick={() => setPageNum((p) => p - 1)}
            >
              Prev
            </button>
            <span style={{ margin: "0 8px" }}>
              Page {pageNum} / {pdfDoc.numPages}
            </span>
            <button
              disabled={pageNum >= pdfDoc.numPages}
              onClick={() => setPageNum((p) => p + 1)}
            >
              Next
            </button>
          </div>
        )}

        <div
          style={{
            position: "relative",
            display: "inline-block",
            marginTop: 10,
          }}
        >
          <canvas
            ref={canvasRef}
            style={{ border: "1px solid #ccc", cursor: "crosshair" }}
            onMouseDown={onMouseDown}
            onMouseMove={onMouseMove}
            onMouseUp={onMouseUp}
          />
          {renderSelectionOverlay()}
        </div>

        <div style={{ marginTop: 10 }}>
          <button onClick={sendSelectionToBackend} disabled={loading || !pdfDoc}>
            {loading ? "Processing..." : "Send Selection to OCR"}
          </button>
        </div>
      </div>

      {/* Right panel: OCR result */}
      <div style={{ flex: 1, borderLeft: "1px solid #ddd", padding: 10 }}>
        <h3>OCR Result</h3>
        {!ocrResult && <p>Select a region and click “Send Selection to OCR”.</p>}
        {ocrResult && (
          <div>
            <p><strong>Parsed OK:</strong> {ocrResult.parsed ? "Yes" : "No"}</p>
            <p><strong>Raw LaTeX:</strong></p>
            <pre>{ocrResult.latex_raw}</pre>
            <p><strong>Normalized LaTeX:</strong></p>
            <pre>{ocrResult.latex_normalized}</pre>

            <p><strong>Rendered:</strong></p>

            <MathJaxContext>
              <h2>Basic MathJax example with AsciiMath</h2>
              <MathJax>{`\\[ ${ocrResult.latex_normalized} \\]`}</MathJax>
            </MathJaxContext>
            {/* <MathJax.Context
              input="tex"
            >
              <MathJax.Node>
               {ocrResult.latex_normalized}</MathJax.Node>
            </MathJax.Context> */}

            <p><strong>SymPy:</strong></p>
            <pre>{ocrResult.sympy}</pre>
          </div>
        )}
      </div>
    </div>
  );
}

export default App;
