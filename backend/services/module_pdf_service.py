"""Backwards-compatible export of text PDF builder utility."""

from .pdf_service import build_text_pdf_bytes

__all__ = ["build_text_pdf_bytes"]
