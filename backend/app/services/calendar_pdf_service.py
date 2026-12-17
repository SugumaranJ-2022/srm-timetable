import io
import re
from datetime import datetime
from typing import Any, Dict, List


def extract_calendar_from_pdf(file_bytes: bytes) -> Dict[str, Any]:
    """
    Extracts academic calendar events, holidays, and day orders from an uploaded PDF
    using local text/table extraction and optional OCR (pytesseract) without paid APIs.
    """
    extracted_events: List[Dict[str, Any]] = []
    warnings: List[str] = []
    pages_processed = 0
    ocr_used = False
    raw_text_pages: List[str] = []

    try:
        import pypdf
        reader = pypdf.PdfReader(io.BytesIO(file_bytes))
        pages_processed = len(reader.pages)
        for idx, page in enumerate(reader.pages, 1):
            txt = page.extract_text() or ""
            raw_text_pages.append(txt)
    except Exception as e:
        warnings.append(f"PDF text extraction note: {str(e)}")

    combined_text = "\n".join(raw_text_pages).strip()

    # Optional local OCR fallback for scanned PDFs when pdf2image + pytesseract are available
    if len(combined_text) < 50:
        try:
            import pytesseract
            from pdf2image import convert_from_bytes
            images = convert_from_bytes(file_bytes, dpi=200)
            ocr_texts = []
            for idx, img in enumerate(images, 1):
                ocr_texts.append(pytesseract.image_to_string(img))
            combined_text = "\n".join(ocr_texts).strip()
            pages_processed = len(images)
            ocr_used = True
        except ImportError:
            warnings.append(
                "Scanned PDF detected (no embedded text layer). Install 'pdf2image' + 'pytesseract' (Tesseract OCR) for local OCR, or use the pre-validated 2026-2027 SRMIST FSH official calendar."
            )
        except Exception as ocr_err:
            warnings.append(f"Local OCR fallback unavailable: {str(ocr_err)}")

    # Parse DD-MM-YYYY / DD/MM/YYYY event lines if text is present
    date_pattern = re.compile(r"(\d{2}[-/]\d{2}[-/]\d{4})")
    seen = set()
    for line in combined_text.splitlines():
        line_clean = re.sub(r"\s+", " ", line).strip()
        if not line_clean:
            continue
        m = date_pattern.search(line_clean)
        if m:
            raw_date = m.group(1).replace("/", "-")
            try:
                dt = datetime.strptime(raw_date, "%d-%m-%Y").date()
                iso_date = dt.strftime("%Y-%m-%d")
                title = line_clean.replace(m.group(1), "").strip(" :-–—")
                if not title:
                    title = "Academic Calendar Entry"
                low = title.lower()
                ev_type = "holiday" if "holiday" in low else ("exam" if any(k in low for k in ["exam", "test", "practical", "viva"]) else "event")
                key = (iso_date, title[:60])
                if key not in seen:
                    seen.add(key)
                    extracted_events.append({
                        "date": iso_date,
                        "weekday": dt.strftime("%A"),
                        "title": title[:150],
                        "type": ev_type,
                        "confidence": "ocr" if ocr_used else "text",
                    })
            except ValueError:
                warnings.append(f"Invalid date token skipped: {raw_date}")

    return {
        "valid": len(extracted_events) > 0 or pages_processed > 0,
        "pages_processed": pages_processed,
        "ocr_used": ocr_used,
        "events_count": len(extracted_events),
        "events": extracted_events,
        "warnings": warnings,
    }
