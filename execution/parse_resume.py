"""
execution/parse_resume.py
-------------------------
Layer 3 — Execution Script

Extracts plain text from a resume file (PDF or DOCX).
Input : absolute file path to the resume
Output: plain text string

Usage (standalone):
    python execution/parse_resume.py uploads/resume.pdf
"""

import sys
import os


def parse_pdf(filepath: str) -> str:
    """Extract text from a PDF using pypdf (pure Python, no build dependencies)."""
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ImportError("pypdf not installed. Run: pip install pypdf")

    reader = PdfReader(filepath)
    text_parts = []
    for page in reader.pages:
        text = page.extract_text()
        if text:
            text_parts.append(text)
    return "\n".join(text_parts).strip()


def parse_docx(filepath: str) -> str:
    """Extract text from a DOCX file using python-docx."""
    try:
        from docx import Document
    except ImportError:
        raise ImportError("python-docx not installed. Run: pip install python-docx")

    doc = Document(filepath)
    paragraphs = [para.text for para in doc.paragraphs if para.text.strip()]
    return "\n".join(paragraphs).strip()


def main(filepath: str) -> str:
    """
    Main entry point.
    Detects file type and routes to the correct parser.
    Returns extracted plain text, or raises ValueError on unsupported type.
    """
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Resume file not found: {filepath}")

    ext = os.path.splitext(filepath)[1].lower()

    if ext == ".pdf":
        print(f"[parse_resume] Parsing PDF: {filepath}")
        text = parse_pdf(filepath)
    elif ext in (".docx", ".doc"):
        print(f"[parse_resume] Parsing DOCX: {filepath}")
        text = parse_docx(filepath)
    else:
        raise ValueError(f"Unsupported file type: {ext}. Supported: .pdf, .docx")

    if not text or len(text) < 50:
        raise ValueError("Resume appears to be empty or unreadable. Please upload a text-based PDF.")

    print(f"[parse_resume] Extracted {len(text)} characters of text.")
    return text


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python parse_resume.py <path_to_resume>")
        sys.exit(1)
    result = main(sys.argv[1])
    print(result[:500])  # Print first 500 chars as preview
