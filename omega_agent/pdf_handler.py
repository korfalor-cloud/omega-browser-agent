"""
PDF Handler - PDF parsing, text extraction, rendering, generation, merging, and form filling
"""

import io
import json
import logging
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

logger = logging.getLogger("omega_pdf_handler")


@dataclass
class PDFPageInfo:
    """Information about a single PDF page"""
    page_number: int  # 1-based
    width: float
    height: float
    text: str = ""
    tables: List[List[List[str]]] = field(default_factory=list)
    images: List[Dict[str, Any]] = field(default_factory=list)
    links: List[Dict[str, Any]] = field(default_factory=dict)  # type: ignore[assignment]
    annotations: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class PDFDocumentInfo:
    """Metadata about a PDF document"""
    path: Optional[str] = None
    title: Optional[str] = None
    author: Optional[str] = None
    subject: Optional[str] = None
    creator: Optional[str] = None
    producer: Optional[str] = None
    creation_date: Optional[str] = None
    modification_date: Optional[str] = None
    page_count: int = 0
    encrypted: bool = False
    file_size: Optional[int] = None


@dataclass
class FormFieldValue:
    """Represents a form field value to fill"""
    field_name: str
    value: str
    page: Optional[int] = None  # 1-based, None = auto-detect


class PDFHandler:
    """
    Complete PDF handling suite with parsing, text extraction, page rendering,
    HTML-to-PDF generation, merging, splitting, and form filling.
    """

    def __init__(self, output_dir: str = ".omega_pdfs"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    # ---------------------------------------------------------------------------
    #  Internal helpers
    # ---------------------------------------------------------------------------

    @staticmethod
    def _get_pdfplumber():
        """Lazy-load pdfplumber"""
        try:
            import pdfplumber
            return pdfplumber
        except ImportError:
            raise ImportError("pdfplumber is required. Install with: pip install pdfplumber")

    @staticmethod
    def _get_pypdf2():
        """Lazy-load PyPDF2"""
        try:
            import PyPDF2
            return PyPDF2
        except ImportError:
            raise ImportError("PyPDF2 is required. Install with: pip install PyPDF2")

    @staticmethod
    def _get_fitz():
        """Lazy-load PyMuPDF (fitz) for rendering"""
        try:
            import fitz
            return fitz
        except ImportError:
            raise ImportError("PyMuPDF (fitz) is required for rendering. Install with: pip install PyMuPDF")

    # ---------------------------------------------------------------------------
    #  Parsing / Metadata
    # ---------------------------------------------------------------------------

    def get_info(self, source: Union[str, Path, bytes]) -> PDFDocumentInfo:
        """Get PDF document metadata"""
        PyPDF2 = self._get_pypdf2()

        if isinstance(source, bytes):
            reader = PyPDF2.PdfReader(io.BytesIO(source))
        else:
            source = Path(source)
            reader = PyPDF2.PdfReader(str(source))

        meta = reader.metadata or {}
        info = PDFDocumentInfo(
            path=str(source) if not isinstance(source, bytes) else None,
            title=meta.get("/Title"),
            author=meta.get("/Author"),
            subject=meta.get("/Subject"),
            creator=meta.get("/Creator"),
            producer=meta.get("/Producer"),
            creation_date=str(meta.get("/CreationDate", "")),
            modification_date=str(meta.get("/ModDate", "")),
            page_count=len(reader.pages),
            encrypted=reader.is_encrypted,
        )

        if info.path:
            try:
                info.file_size = Path(info.path).stat().st_size
            except OSError:
                pass

        return info

    def get_page_count(self, source: Union[str, Path, bytes]) -> int:
        """Return the number of pages in a PDF"""
        return self.get_info(source).page_count

    # ---------------------------------------------------------------------------
    #  Text Extraction
    # ---------------------------------------------------------------------------

    def extract_text(
        self,
        source: Union[str, Path, bytes],
        pages: Optional[List[int]] = None,  # 1-based page numbers
    ) -> Dict[int, str]:
        """
        Extract text from PDF pages.

        Args:
            source: PDF file path or raw bytes
            pages: Optional list of 1-based page numbers (None = all pages)

        Returns:
            Dict mapping page number (1-based) to extracted text
        """
        pdfplumber = self._get_pdfplumber()

        if isinstance(source, bytes):
            pdf = pdfplumber.open(io.BytesIO(source))
        else:
            pdf = pdfplumber.open(str(source))

        result: Dict[int, str] = {}
        try:
            for i, page in enumerate(pdf.pages, start=1):
                if pages and i not in pages:
                    continue
                text = page.extract_text() or ""
                result[i] = text
        finally:
            pdf.close()

        return result

    def extract_full_text(self, source: Union[str, Path, bytes], separator: str = "\n\n") -> str:
        """Extract all text from a PDF as a single string"""
        pages = self.extract_text(source)
        return separator.join(pages.get(i, "") for i in sorted(pages.keys()))

    def extract_tables(
        self,
        source: Union[str, Path, bytes],
        pages: Optional[List[int]] = None,
    ) -> Dict[int, List[List[List[str]]]]:
        """
        Extract tables from PDF pages.

        Returns:
            Dict mapping page number to list of tables; each table is a list of rows,
            each row is a list of cell strings.
        """
        pdfplumber = self._get_pdfplumber()

        if isinstance(source, bytes):
            pdf = pdfplumber.open(io.BytesIO(source))
        else:
            pdf = pdfplumber.open(str(source))

        result: Dict[int, List[List[List[str]]]] = {}
        try:
            for i, page in enumerate(pdf.pages, start=1):
                if pages and i not in pages:
                    continue
                tables = page.extract_tables()
                if tables:
                    # Clean None values
                    cleaned = []
                    for table in tables:
                        cleaned.append([
                            [cell if cell is not None else "" for cell in row]
                            for row in table
                        ])
                    result[i] = cleaned
        finally:
            pdf.close()

        return result

    def parse_page(self, source: Union[str, Path, bytes], page_number: int) -> PDFPageInfo:
        """Parse a single page into a structured PDFPageInfo"""
        pdfplumber = self._get_pdfplumber()

        if isinstance(source, bytes):
            pdf = pdfplumber.open(io.BytesIO(source))
        else:
            pdf = pdfplumber.open(str(source))

        try:
            idx = page_number - 1
            if idx < 0 or idx >= len(pdf.pages):
                raise IndexError(f"Page {page_number} out of range (1-{len(pdf.pages)})")
            page = pdf.pages[idx]

            text = page.extract_text() or ""
            tables_raw = page.extract_tables() or []
            tables = [
                [[cell if cell is not None else "" for cell in row] for row in table]
                for table in tables_raw
            ]

            # Extract image info if available
            images = []
            try:
                for img in page.images:
                    images.append({
                        "x0": img.get("x0"),
                        "y0": img.get("top"),
                        "x1": img.get("x1"),
                        "y1": img.get("bottom"),
                        "width": img.get("width"),
                        "height": img.get("height"),
                    })
            except Exception:
                pass

            return PDFPageInfo(
                page_number=page_number,
                width=page.width,
                height=page.height,
                text=text,
                tables=tables,
                images=images,
            )
        finally:
            pdf.close()

    # ---------------------------------------------------------------------------
    #  Page Rendering (to Images)
    # ---------------------------------------------------------------------------

    def render_page_to_image(
        self,
        source: Union[str, Path, bytes],
        page_number: int,
        dpi: int = 150,
        fmt: str = "png",
    ) -> bytes:
        """
        Render a single PDF page to an image.

        Args:
            source: PDF file path or bytes
            page_number: 1-based page number
            dpi: Resolution (dots per inch)
            fmt: Output image format (png, jpeg)

        Returns:
            Image bytes
        """
        fitz = self._get_fitz()

        if isinstance(source, bytes):
            doc = fitz.open(stream=source, filetype="pdf")
        else:
            doc = fitz.open(str(source))

        try:
            idx = page_number - 1
            if idx < 0 or idx >= len(doc):
                raise IndexError(f"Page {page_number} out of range (1-{len(doc)})")

            page = doc[idx]
            zoom = dpi / 72.0
            mat = fitz.Matrix(zoom, zoom)
            pix = page.get_pixmap(matrix=mat)

            if fmt.lower() == "jpeg":
                return pix.tobytes("jpeg")
            return pix.tobytes("png")
        finally:
            doc.close()

    def render_all_pages(
        self,
        source: Union[str, Path, bytes],
        output_dir: Optional[Union[str, Path]] = None,
        dpi: int = 150,
        fmt: str = "png",
    ) -> List[Path]:
        """Render all PDF pages to images, saving to a directory"""
        if output_dir is None:
            output_dir = self.output_dir / f"rendered_{Path(source).stem}" if not isinstance(source, bytes) else self.output_dir / "rendered"
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        info = self.get_info(source)
        results = []
        for pn in range(1, info.page_count + 1):
            img_bytes = self.render_page_to_image(source, pn, dpi=dpi, fmt=fmt)
            ext = "jpg" if fmt.lower() == "jpeg" else "png"
            dest = output_dir / f"page_{pn:04d}.{ext}"
            with open(dest, "wb") as f:
                f.write(img_bytes)
            results.append(dest)

        logger.info("Rendered %d pages to %s", len(results), output_dir)
        return results

    # ---------------------------------------------------------------------------
    #  PDF Generation from HTML
    # ---------------------------------------------------------------------------

    async def generate_from_html(
        self,
        html_content: str,
        output_path: Optional[Union[str, Path]] = None,
        base_url: Optional[str] = None,
        page_size: str = "A4",
        margin: str = "1cm",
        landscape: bool = False,
    ) -> Path:
        """
        Generate a PDF from HTML content using Playwright.

        Args:
            html_content: HTML string
            output_path: Destination file path
            base_url: Base URL for resolving relative resources
            page_size: Paper size (A4, Letter, etc.)
            margin: CSS margin value
            landscape: Landscape orientation

        Returns:
            Path to the generated PDF
        """
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            raise ImportError("playwright is required for HTML-to-PDF generation")

        if output_path is None:
            output_path = self.output_dir / f"generated_{hash(html_content) & 0xFFFF:04x}.pdf"
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        async with async_playwright() as p:
            browser = await p.chromium.launch()
            page = await browser.new_page()
            if base_url:
                await page.goto(base_url)
                await page.set_content(html_content, wait_until="networkidle")
            else:
                await page.set_content(html_content, wait_until="load")

            await page.pdf(
                path=str(output_path),
                format=page_size,
                margin={"top": margin, "right": margin, "bottom": margin, "left": margin},
                landscape=landscape,
                print_background=True,
            )
            await browser.close()

        logger.info("Generated PDF from HTML: %s", output_path)
        return output_path

    def generate_from_html_sync(
        self,
        html_content: str,
        output_path: Optional[Union[str, Path]] = None,
        base_url: Optional[str] = None,
        page_size: str = "A4",
        margin: str = "1cm",
        landscape: bool = False,
    ) -> Path:
        """Synchronous wrapper for generate_from_html"""
        import asyncio
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        import functools
        coro = self.generate_from_html(
            html_content, output_path, base_url, page_size, margin, landscape
        )
        if loop and loop.is_running():
            # Already in an async context; caller must await directly
            raise RuntimeError("Use generate_from_html() in async context")
        return asyncio.run(coro)

    # ---------------------------------------------------------------------------
    #  Merge / Split
    # ---------------------------------------------------------------------------

    def merge(
        self,
        sources: List[Union[str, Path, bytes]],
        output_path: Optional[Union[str, Path]] = None,
    ) -> Path:
        """
        Merge multiple PDFs into a single file.

        Args:
            sources: List of PDF file paths or bytes
            output_path: Destination path

        Returns:
            Path to the merged PDF
        """
        PyPDF2 = self._get_pypdf2()
        merger = PyPDF2.PdfMerger()

        if output_path is None:
            output_path = self.output_dir / f"merged_{len(sources)}_files.pdf"
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        for src in sources:
            if isinstance(src, bytes):
                merger.append(io.BytesIO(src))
            else:
                merger.append(str(src))

        with open(output_path, "wb") as f:
            merger.write(f)
        merger.close()

        logger.info("Merged %d PDFs into %s", len(sources), output_path)
        return output_path

    def split(
        self,
        source: Union[str, Path, bytes],
        output_dir: Optional[Union[str, Path]] = None,
        page_ranges: Optional[List[Tuple[int, int]]] = None,
    ) -> List[Path]:
        """
        Split a PDF into separate files.

        Args:
            source: PDF file path or bytes
            output_dir: Directory for output files
            page_ranges: List of (start, end) 1-based page ranges.
                         If None, each page becomes its own file.

        Returns:
            List of paths to the split PDF files
        """
        PyPDF2 = self._get_pypdf2()

        if isinstance(source, bytes):
            reader = PyPDF2.PdfReader(io.BytesIO(source))
            source_name = "document"
        else:
            source = Path(source)
            reader = PyPDF2.PdfReader(str(source))
            source_name = source.stem

        if output_dir is None:
            output_dir = self.output_dir / f"split_{source_name}"
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        total_pages = len(reader.pages)

        if page_ranges is None:
            # Split into individual pages
            page_ranges = [(i, i) for i in range(1, total_pages + 1)]

        results = []
        for idx, (start, end) in enumerate(page_ranges, start=1):
            writer = PyPDF2.PdfWriter()
            for pn in range(start - 1, min(end, total_pages)):
                writer.add_page(reader.pages[pn])

            dest = output_dir / f"{source_name}_part{idx:03d}_p{start}-{end}.pdf"
            with open(dest, "wb") as f:
                writer.write(f)
            results.append(dest)

        logger.info("Split PDF into %d files in %s", len(results), output_dir)
        return results

    def extract_pages(
        self,
        source: Union[str, Path, bytes],
        pages: List[int],  # 1-based
        output_path: Optional[Union[str, Path]] = None,
    ) -> Path:
        """Extract specific pages from a PDF into a new file"""
        PyPDF2 = self._get_pypdf2()

        if isinstance(source, bytes):
            reader = PyPDF2.PdfReader(io.BytesIO(source))
            source_name = "document"
        else:
            source = Path(source)
            reader = PyPDF2.PdfReader(str(source))
            source_name = source.stem

        if output_path is None:
            output_path = self.output_dir / f"{source_name}_extracted.pdf"
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        writer = PyPDF2.PdfWriter()
        for pn in pages:
            idx = pn - 1
            if 0 <= idx < len(reader.pages):
                writer.add_page(reader.pages[idx])

        with open(output_path, "wb") as f:
            writer.write(f)

        logger.info("Extracted %d pages to %s", len(pages), output_path)
        return output_path

    # ---------------------------------------------------------------------------
    #  Form Filling
    # ---------------------------------------------------------------------------

    def list_form_fields(self, source: Union[str, Path, bytes]) -> Dict[str, Dict[str, Any]]:
        """
        List all form fields in a PDF.

        Returns:
            Dict mapping field name to field info (type, value, options, etc.)
        """
        PyPDF2 = self._get_pypdf2()

        if isinstance(source, bytes):
            reader = PyPDF2.PdfReader(io.BytesIO(source))
        else:
            reader = PyPDF2.PdfReader(str(source))

        fields: Dict[str, Dict[str, Any]] = {}
        if reader.get_fields() is None:
            return fields

        for name, field in reader.get_fields().items():
            fields[name] = {
                "type": field.get("/FT", "unknown"),
                "value": field.get("/V", ""),
                "tooltip": field.get("/TU", ""),
                "options": field.get("/Opt", []),
                "flags": field.get("/Ff", 0),
            }

        return fields

    def fill_form(
        self,
        source: Union[str, Path, bytes],
        field_values: List[FormFieldValue],
        output_path: Optional[Union[str, Path]] = None,
        flatten: bool = False,
    ) -> Path:
        """
        Fill form fields in a PDF.

        Args:
            source: PDF file path or bytes
            field_values: List of FormFieldValue objects
            output_path: Destination path for the filled PDF
            flatten: If True, flatten form fields (make them non-editable)

        Returns:
            Path to the filled PDF
        """
        PyPDF2 = self._get_pypdf2()

        if isinstance(source, bytes):
            reader = PyPDF2.PdfReader(io.BytesIO(source))
            source_name = "document"
        else:
            source = Path(source)
            reader = PyPDF2.PdfReader(str(source))
            source_name = source.stem

        if output_path is None:
            output_path = self.output_dir / f"{source_name}_filled.pdf"
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        writer = PyPDF2.PdfWriter()
        for page in reader.pages:
            writer.add_page(page)

        # Build field update dict
        updates = {fv.field_name: fv.value for fv in field_values}

        # Update form fields
        writer.update_page_form_field_values(
            writer.pages[0],
            updates,
        )

        # Also try updating across all pages
        for page in writer.pages:
            try:
                writer.update_page_form_field_values(page, updates)
            except Exception:
                pass

        if flatten:
            # Remove form fields to flatten
            for page in writer.pages:
                if "/Annots" in page:
                    del page["/Annots"]

        with open(output_path, "wb") as f:
            writer.write(f)

        logger.info("Filled form with %d fields -> %s", len(field_values), output_path)
        return output_path

    def fill_form_from_dict(
        self,
        source: Union[str, Path, bytes],
        values: Dict[str, str],
        output_path: Optional[Union[str, Path]] = None,
        flatten: bool = False,
    ) -> Path:
        """Convenience method to fill form fields from a simple dict"""
        field_values = [FormFieldValue(field_name=k, value=v) for k, v in values.items()]
        return self.fill_form(source, field_values, output_path, flatten)

    # ---------------------------------------------------------------------------
    #  Page Manipulation
    # ---------------------------------------------------------------------------

    def rotate_pages(
        self,
        source: Union[str, Path, bytes],
        rotations: Dict[int, int],  # page_number (1-based) -> degrees (90, 180, 270)
        output_path: Optional[Union[str, Path]] = None,
    ) -> Path:
        """Rotate specific pages of a PDF"""
        PyPDF2 = self._get_pypdf2()

        if isinstance(source, bytes):
            reader = PyPDF2.PdfReader(io.BytesIO(source))
            source_name = "document"
        else:
            source = Path(source)
            reader = PyPDF2.PdfReader(str(source))
            source_name = source.stem

        if output_path is None:
            output_path = self.output_dir / f"{source_name}_rotated.pdf"
        output_path = Path(output_path)

        writer = PyPDF2.PdfWriter()
        for i, page in enumerate(reader.pages, start=1):
            if i in rotations:
                page.rotate(rotations[i])
            writer.add_page(page)

        with open(output_path, "wb") as f:
            writer.write(f)
        return output_path

    def add_watermark(
        self,
        source: Union[str, Path, bytes],
        watermark_pdf: Union[str, Path, bytes],
        output_path: Optional[Union[str, Path]] = None,
    ) -> Path:
        """Overlay a watermark PDF onto every page of the source"""
        PyPDF2 = self._get_pypdf2()

        if isinstance(source, bytes):
            reader = PyPDF2.PdfReader(io.BytesIO(source))
            source_name = "document"
        else:
            source = Path(source)
            reader = PyPDF2.PdfReader(str(source))
            source_name = source.stem

        if isinstance(watermark_pdf, bytes):
            wm_reader = PyPDF2.PdfReader(io.BytesIO(watermark_pdf))
        else:
            wm_reader = PyPDF2.PdfReader(str(watermark_pdf))

        wm_page = wm_reader.pages[0]

        if output_path is None:
            output_path = self.output_dir / f"{source_name}_watermarked.pdf"
        output_path = Path(output_path)

        writer = PyPDF2.PdfWriter()
        for page in reader.pages:
            page.merge_page(wm_page)
            writer.add_page(page)

        with open(output_path, "wb") as f:
            writer.write(f)

        logger.info("Added watermark to %s", output_path)
        return output_path

    def add_page_numbers(
        self,
        source: Union[str, Path, bytes],
        output_path: Optional[Union[str, Path]] = None,
        position: str = "bottom-center",
        font_size: int = 10,
    ) -> Path:
        """Add page numbers to every page of a PDF"""
        try:
            from reportlab.lib.pagesizes import letter
            from reportlab.pdfgen import canvas as rl_canvas
        except ImportError:
            raise ImportError("reportlab is required for adding page numbers. Install with: pip install reportlab")

        PyPDF2 = self._get_pypdf2()

        if isinstance(source, bytes):
            reader = PyPDF2.PdfReader(io.BytesIO(source))
            source_name = "document"
        else:
            source = Path(source)
            reader = PyPDF2.PdfReader(str(source))
            source_name = source.stem

        if output_path is None:
            output_path = self.output_dir / f"{source_name}_numbered.pdf"
        output_path = Path(output_path)

        writer = PyPDF2.PdfWriter()
        total_pages = len(reader.pages)

        for i, page in enumerate(reader.pages, start=1):
            # Create a page-number overlay
            wm_buf = io.BytesIO()
            mediabox = page.mediabox
            page_width = float(mediabox.width)
            page_height = float(mediabox.height)
            c = rl_canvas.Canvas(wm_buf, pagesize=(page_width, page_height))
            c.setFont("Helvetica", font_size)
            text = f"{i} / {total_pages}"

            positions = {
                "bottom-center": (page_width / 2, 20),
                "bottom-right": (page_width - 40, 20),
                "top-center": (page_width / 2, page_height - 20),
                "top-right": (page_width - 40, page_height - 20),
            }
            x, y = positions.get(position, positions["bottom-center"])
            c.drawCentredString(x, y, text)
            c.save()
            wm_buf.seek(0)

            wm_reader = PyPDF2.PdfReader(wm_buf)
            page.merge_page(wm_reader.pages[0])
            writer.add_page(page)

        with open(output_path, "wb") as f:
            writer.write(f)

        logger.info("Added page numbers to %s", output_path)
        return output_path
