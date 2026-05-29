"""
Image Processor - PIL/Pillow-based image manipulation, OCR, barcode reading, and comparison
"""

import hashlib
import io
import logging
import math
import os
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat

logger = logging.getLogger("omega_image_processor")


class ImageFormat(Enum):
    PNG = "PNG"
    JPG = "JPEG"
    JPEG = "JPEG"
    WEBP = "WEBP"
    BMP = "BMP"
    GIF = "GIF"
    TIFF = "TIFF"


@dataclass
class ImageDimensions:
    """Describes an image size"""
    width: int
    height: int

    @property
    def aspect_ratio(self) -> float:
        return self.width / max(self.height, 1)

    def __str__(self) -> str:
        return f"{self.width}x{self.height}"


@dataclass
class ComparisonResult:
    """Result of an image comparison"""
    identical: bool
    difference_percentage: float
    diff_image: Optional[Image.Image] = None
    mse: float = 0.0  # Mean Squared Error
    ssim_approx: float = 1.0  # Structural similarity approximation (1.0 = identical)
    bounding_box: Optional[Tuple[int, int, int, int]] = None  # (left, top, right, bottom)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class OCRResult:
    """Result of OCR text extraction"""
    text: str
    confidence: float
    words: List[Dict[str, Any]] = field(default_factory=list)
    language: str = "eng"
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class BarcodeResult:
    """Result of barcode/QR code reading"""
    data: str
    barcode_type: str
    quality: Optional[int] = None
    rect: Optional[Tuple[int, int, int, int]] = None
    polygon: Optional[List[Tuple[int, int]]] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class ImageProcessor:
    """
    Full-featured image processing suite with format conversion,
    transformations, OCR, barcode reading, and image comparison.
    """

    def __init__(self, default_format: ImageFormat = ImageFormat.PNG):
        self.default_format = default_format
        self._ocr_engine = None
        self._barcode_reader = None

    # ---------------------------------------------------------------------------
    #  Loading / Saving
    # ---------------------------------------------------------------------------

    @staticmethod
    def load(source: Union[str, Path, bytes, io.BytesIO]) -> Image.Image:
        """Load an image from a file path or raw bytes"""
        if isinstance(source, bytes):
            return Image.open(io.BytesIO(source))
        if isinstance(source, io.BytesIO):
            return Image.open(source)
        return Image.open(str(source))

    @staticmethod
    def save(
        image: Image.Image,
        destination: Union[str, Path],
        fmt: Optional[ImageFormat] = None,
        quality: int = 95,
        optimize: bool = True,
    ) -> Path:
        """Save an image to disk"""
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)

        save_kwargs: Dict[str, Any] = {"optimize": optimize}
        if fmt is None:
            # Infer from extension
            ext = destination.suffix.lower().lstrip(".")
            fmt_map = {"jpg": ImageFormat.JPEG, "jpeg": ImageFormat.JPEG, "png": ImageFormat.PNG,
                       "webp": ImageFormat.WEBP, "bmp": ImageFormat.BMP, "gif": ImageFormat.GIF,
                       "tiff": ImageFormat.TIFF}
            fmt = fmt_map.get(ext, ImageFormat.PNG)

        if fmt in (ImageFormat.JPG, ImageFormat.JPEG, ImageFormat.WEBP):
            save_kwargs["quality"] = quality

        if fmt == ImageFormat.JPG and image.mode == "RGBA":
            image = image.convert("RGB")

        image.save(str(destination), format=fmt.value, **save_kwargs)
        logger.info("Saved image to %s (%s)", destination, fmt.value)
        return destination

    @staticmethod
    def to_bytes(image: Image.Image, fmt: ImageFormat = ImageFormat.PNG, quality: int = 95) -> bytes:
        """Convert image to raw bytes"""
        buf = io.BytesIO()
        save_kwargs: Dict[str, Any] = {}
        if fmt in (ImageFormat.JPG, ImageFormat.JPEG, ImageFormat.WEBP):
            save_kwargs["quality"] = quality
        image.save(buf, format=fmt.value, **save_kwargs)
        return buf.getvalue()

    @staticmethod
    def get_info(image: Image.Image) -> Dict[str, Any]:
        """Get image metadata"""
        return {
            "format": image.format,
            "mode": image.mode,
            "width": image.width,
            "height": image.height,
            "size_bytes": None,  # only available from file
            "info": dict(image.info),
        }

    @staticmethod
    def get_file_info(path: Union[str, Path]) -> Dict[str, Any]:
        """Get image info from a file on disk"""
        path = Path(path)
        img = Image.open(str(path))
        info = ImageProcessor.get_info(img)
        info["size_bytes"] = path.stat().st_size
        info["path"] = str(path)
        return info

    # ---------------------------------------------------------------------------
    #  Format Conversion
    # ---------------------------------------------------------------------------

    def convert_format(
        self,
        source: Union[str, Path, Image.Image],
        destination: Union[str, Path],
        target_format: ImageFormat,
        quality: int = 95,
    ) -> Path:
        """Convert an image from one format to another"""
        image = self.load(source) if not isinstance(source, Image.Image) else source
        return self.save(image, destination, fmt=target_format, quality=quality)

    def batch_convert(
        self,
        sources: List[Union[str, Path]],
        output_dir: Union[str, Path],
        target_format: ImageFormat,
        quality: int = 95,
    ) -> List[Path]:
        """Convert multiple images to a target format"""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        ext_map = {ImageFormat.PNG: ".png", ImageFormat.JPG: ".jpg", ImageFormat.JPEG: ".jpg",
                   ImageFormat.WEBP: ".webp", ImageFormat.BMP: ".bmp", ImageFormat.GIF: ".gif"}
        ext = ext_map.get(target_format, ".png")

        results = []
        for src in sources:
            src = Path(src)
            dest = output_dir / (src.stem + ext)
            results.append(self.convert_format(src, dest, target_format, quality))
        return results

    # ---------------------------------------------------------------------------
    #  Resizing / Cropping / Rotation
    # ---------------------------------------------------------------------------

    def resize(
        self,
        image: Image.Image,
        width: Optional[int] = None,
        height: Optional[int] = None,
        maintain_aspect: bool = True,
        resample: int = Image.LANCZOS,
    ) -> Image.Image:
        """Resize an image, optionally maintaining aspect ratio"""
        if width is None and height is None:
            raise ValueError("At least one of width or height must be specified")

        orig_w, orig_h = image.size

        if maintain_aspect:
            if width and height:
                ratio = min(width / orig_w, height / orig_h)
                new_w = int(orig_w * ratio)
                new_h = int(orig_h * ratio)
            elif width:
                ratio = width / orig_w
                new_w = width
                new_h = int(orig_h * ratio)
            else:
                ratio = height / orig_h
                new_w = int(orig_w * ratio)
                new_h = height
        else:
            new_w = width or orig_w
            new_h = height or orig_h

        return image.resize((new_w, new_h), resample=resample)

    def crop(
        self,
        image: Image.Image,
        left: int,
        top: int,
        right: int,
        bottom: int,
    ) -> Image.Image:
        """Crop an image to the given box (left, top, right, bottom)"""
        return image.crop((left, top, right, bottom))

    def crop_center(
        self,
        image: Image.Image,
        width: int,
        height: int,
    ) -> Image.Image:
        """Crop from the center of the image"""
        img_w, img_h = image.size
        left = max(0, (img_w - width) // 2)
        top = max(0, (img_h - height) // 2)
        right = min(img_w, left + width)
        bottom = min(img_h, top + height)
        return image.crop((left, top, right, bottom))

    def rotate(
        self,
        image: Image.Image,
        angle: float,
        expand: bool = True,
        fill_color: Tuple[int, ...] = (255, 255, 255),
    ) -> Image.Image:
        """Rotate an image by the given angle (degrees, counter-clockwise)"""
        if image.mode == "RGBA" and len(fill_color) == 3:
            fill_color = (*fill_color, 0)
        return image.rotate(angle, expand=expand, fillcolor=fill_color, resample=Image.BICUBIC)

    def flip(self, image: Image.Image, horizontal: bool = True) -> Image.Image:
        """Flip image horizontally or vertically"""
        if horizontal:
            return image.transpose(Image.FLIP_LEFT_RIGHT)
        return image.transpose(Image.FLIP_TOP_BOTTOM)

    def pad(
        self,
        image: Image.Image,
        padding: Union[int, Tuple[int, int, int, int]],
        fill_color: Tuple[int, ...] = (255, 255, 255),
    ) -> Image.Image:
        """Add padding around an image (left, top, right, bottom) or uniform"""
        if isinstance(padding, int):
            padding = (padding, padding, padding, padding)
        return ImageOps.expand(image, border=padding, fill=fill_color)

    # ---------------------------------------------------------------------------
    #  Thumbnails
    # ---------------------------------------------------------------------------

    def generate_thumbnail(
        self,
        image: Image.Image,
        size: Tuple[int, int] = (128, 128),
    ) -> Image.Image:
        """Generate a thumbnail that fits within the given size"""
        thumb = image.copy()
        thumb.thumbnail(size, Image.LANCZOS)
        return thumb

    def generate_thumbnails(
        self,
        sources: List[Union[str, Path]],
        output_dir: Union[str, Path],
        size: Tuple[int, int] = (128, 128),
        fmt: ImageFormat = ImageFormat.PNG,
    ) -> List[Path]:
        """Generate thumbnails for multiple images"""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        ext_map = {ImageFormat.PNG: ".png", ImageFormat.JPG: ".jpg", ImageFormat.JPEG: ".jpg",
                   ImageFormat.WEBP: ".webp"}
        ext = ext_map.get(fmt, ".png")

        results = []
        for src in sources:
            src = Path(src)
            img = self.load(src)
            thumb = self.generate_thumbnail(img, size)
            dest = output_dir / f"{src.stem}_thumb{ext}"
            self.save(thumb, dest, fmt=fmt)
            results.append(dest)
        return results

    # ---------------------------------------------------------------------------
    #  Filters / Adjustments
    # ---------------------------------------------------------------------------

    def apply_filter(
        self,
        image: Image.Image,
        filter_name: str,
        **kwargs,
    ) -> Image.Image:
        """Apply a named filter to an image"""
        filters = {
            "blur": ImageFilter.GaussianBlur(radius=kwargs.get("radius", 2)),
            "sharpen": ImageFilter.SHARPEN,
            "edge": ImageFilter.FIND_EDGES,
            "emboss": ImageFilter.EMBOSS,
            "contour": ImageFilter.CONTOUR,
            "detail": ImageFilter.DETAIL,
            "smooth": ImageFilter.SMOOTH,
            "grayscale": None,  # handled separately
        }

        if filter_name == "grayscale":
            return ImageOps.grayscale(image)
        if filter_name == "invert":
            return ImageOps.invert(image.convert("RGB"))
        if filter_name == "autocontrast":
            return ImageOps.autocontrast(image)

        pil_filter = filters.get(filter_name)
        if pil_filter is None:
            raise ValueError(f"Unknown filter: {filter_name}")
        return image.filter(pil_filter)

    def adjust_brightness(self, image: Image.Image, factor: float = 1.0) -> Image.Image:
        """Adjust brightness (1.0 = no change)"""
        from PIL import ImageEnhance
        return ImageEnhance.Brightness(image).enhance(factor)

    def adjust_contrast(self, image: Image.Image, factor: float = 1.0) -> Image.Image:
        """Adjust contrast (1.0 = no change)"""
        from PIL import ImageEnhance
        return ImageEnhance.Contrast(image).enhance(factor)

    def adjust_saturation(self, image: Image.Image, factor: float = 1.0) -> Image.Image:
        """Adjust color saturation (1.0 = no change)"""
        from PIL import ImageEnhance
        return ImageEnhance.Color(image).enhance(factor)

    def adjust_sharpness(self, image: Image.Image, factor: float = 1.0) -> Image.Image:
        """Adjust sharpness (1.0 = no change)"""
        from PIL import ImageEnhance
        return ImageEnhance.Sharpness(image).enhance(factor)

    # ---------------------------------------------------------------------------
    #  OCR (Text Extraction)
    # ---------------------------------------------------------------------------

    def _get_ocr_engine(self):
        """Lazy-load pytesseract"""
        if self._ocr_engine is None:
            try:
                import pytesseract
                self._ocr_engine = pytesseract
            except ImportError:
                raise ImportError("pytesseract is required for OCR. Install with: pip install pytesseract")
        return self._ocr_engine

    def extract_text(
        self,
        image: Union[Image.Image, str, Path],
        language: str = "eng",
        config: str = "",
    ) -> OCRResult:
        """
        Extract text from an image using Tesseract OCR.

        Args:
            image: PIL Image or path to image file
            language: Tesseract language code (default: eng)
            config: Additional Tesseract configuration flags

        Returns:
            OCRResult with extracted text and confidence data
        """
        tesseract = self._get_ocr_engine()
        if not isinstance(image, Image.Image):
            image = self.load(image)

        # Get detailed word-level data
        try:
            data = tesseract.image_to_data(image, lang=language, config=config, output_type=tesseract.Output.DICT)
        except Exception as e:
            logger.error("OCR failed: %s", e)
            return OCRResult(text="", confidence=0.0, language=language)

        words = []
        confidences = []
        text_parts = []

        for i, word in enumerate(data.get("text", [])):
            conf = int(data["conf"][i]) if data["conf"][i] != "-1" else 0
            if word.strip() and conf > 0:
                words.append({
                    "text": word,
                    "confidence": conf,
                    "left": data["left"][i],
                    "top": data["top"][i],
                    "width": data["width"][i],
                    "height": data["height"][i],
                    "block_num": data["block_num"][i],
                    "line_num": data["line_num"][i],
                })
                confidences.append(conf)
                text_parts.append(word)

        avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0
        full_text = " ".join(text_parts)

        return OCRResult(
            text=full_text,
            confidence=avg_confidence,
            words=words,
            language=language,
        )

    def extract_text_from_region(
        self,
        image: Union[Image.Image, str, Path],
        left: int,
        top: int,
        right: int,
        bottom: int,
        language: str = "eng",
    ) -> OCRResult:
        """Extract text from a specific region of an image"""
        if not isinstance(image, Image.Image):
            image = self.load(image)
        cropped = image.crop((left, top, right, bottom))
        return self.extract_text(cropped, language=language)

    # ---------------------------------------------------------------------------
    #  Barcode / QR Code Reading
    # ---------------------------------------------------------------------------

    def _get_barcode_reader(self):
        """Lazy-load pyzbar"""
        if self._barcode_reader is None:
            try:
                from pyzbar import pyzbar
                self._barcode_reader = pyzbar
            except ImportError:
                raise ImportError("pyzbar is required for barcode reading. Install with: pip install pyzbar")
        return self._barcode_reader

    def read_barcodes(
        self,
        image: Union[Image.Image, str, Path],
    ) -> List[BarcodeResult]:
        """
        Read barcodes and QR codes from an image.

        Returns:
            List of BarcodeResult objects, one per detected barcode
        """
        pyzbar = self._get_barcode_reader()
        if not isinstance(image, Image.Image):
            image = self.load(image)

        # Ensure RGB for pyzbar
        if image.mode not in ("RGB", "L"):
            image = image.convert("RGB")

        decoded = pyzbar.decode(image)
        results = []

        for item in decoded:
            try:
                data_str = item.data.decode("utf-8")
            except UnicodeDecodeError:
                data_str = item.data.hex()

            rect = (item.rect.left, item.rect.top,
                    item.rect.left + item.rect.width,
                    item.rect.top + item.rect.height)

            polygon = [(p.x, p.y) for p in item.polygon] if item.polygon else None

            results.append(BarcodeResult(
                data=data_str,
                barcode_type=item.type,
                quality=item.quality,
                rect=rect,
                polygon=polygon,
            ))

        logger.info("Detected %d barcode(s)", len(results))
        return results

    def read_qr_code(
        self,
        image: Union[Image.Image, str, Path],
    ) -> Optional[str]:
        """Convenience: read the first QR code found, return its data or None"""
        results = self.read_barcodes(image)
        for r in results:
            if r.barcode_type == "QRCODE":
                return r.data
        return None

    # ---------------------------------------------------------------------------
    #  Image Comparison / Diff
    # ---------------------------------------------------------------------------

    def compare(
        self,
        image_a: Union[Image.Image, str, Path],
        image_b: Union[Image.Image, str, Path],
    ) -> ComparisonResult:
        """
        Compare two images pixel-by-pixel.

        Returns:
            ComparisonResult with identical flag, diff percentage, MSE, and optional diff image
        """
        if not isinstance(image_a, Image.Image):
            image_a = self.load(image_a)
        if not isinstance(image_b, Image.Image):
            image_b = self.load(image_b)

        # Normalize to same size and mode
        if image_a.size != image_b.size:
            image_b = image_b.resize(image_a.size, Image.LANCZOS)

        mode = "RGB"
        a = image_a.convert(mode)
        b = image_b.convert(mode)

        # Compute diff
        diff = ImageChops.difference(a, b)
        stat = ImageStat.Stat(diff)

        # MSE per channel
        mse = sum((s ** 2 for s in stat.mean)) / len(stat.mean)
        # Mean absolute difference as percentage
        mean_diff = sum(stat.mean) / len(stat.mean)
        diff_pct = (mean_diff / 255.0) * 100.0

        identical = diff_pct < 0.01  # effectively zero

        # Find bounding box of differences
        bbox = None
        if not identical:
            try:
                bbox = diff.getbbox()
            except Exception:
                pass

        # Generate highlighted diff image
        diff_image = None
        if not identical:
            diff_image = Image.blend(a, diff, alpha=3.0)

        return ComparisonResult(
            identical=identical,
            difference_percentage=round(diff_pct, 4),
            diff_image=diff_image,
            mse=round(mse, 4),
            bounding_box=bbox,
        )

    def compare_regions(
        self,
        image_a: Union[Image.Image, str, Path],
        image_b: Union[Image.Image, str, Path],
        region: Tuple[int, int, int, int],
    ) -> ComparisonResult:
        """Compare a specific region between two images"""
        if not isinstance(image_a, Image.Image):
            image_a = self.load(image_a)
        if not isinstance(image_b, Image.Image):
            image_b = self.load(image_b)

        cropped_a = image_a.crop(region)
        cropped_b = image_b.crop(region)
        return self.compare(cropped_a, cropped_b)

    def pixel_hash(self, image: Union[Image.Image, str, Path]) -> str:
        """Compute a perceptual hash of an image for fast similarity checks"""
        if not isinstance(image, Image.Image):
            image = self.load(image)

        # Simple average hash: resize to 8x8, grayscale, compare to mean
        small = image.resize((8, 8), Image.LANCZOS).convert("L")
        pixels = list(small.getdata())
        avg = sum(pixels) / len(pixels)
        bits = "".join("1" if p >= avg else "0" for p in pixels)
        return hex(int(bits, 2))[2:].zfill(16)

    def hamming_distance(self, hash_a: str, hash_b: str) -> int:
        """Compute hamming distance between two perceptual hashes"""
        if len(hash_a) != len(hash_b):
            raise ValueError("Hashes must be the same length")
        return sum(c1 != c2 for c1, c2 in zip(hash_a, hash_b))

    # ---------------------------------------------------------------------------
    #  Annotate / Draw
    # ---------------------------------------------------------------------------

    def annotate(
        self,
        image: Image.Image,
        text: str,
        position: Tuple[int, int] = (10, 10),
        color: Tuple[int, ...] = (255, 0, 0),
        font_size: int = 16,
    ) -> Image.Image:
        """Draw text on an image"""
        img = image.copy().convert("RGBA")
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", font_size)
        except (IOError, OSError):
            font = ImageFont.load_default()
        draw.text(position, text, fill=color, font=font)
        return img

    def draw_rectangle(
        self,
        image: Image.Image,
        box: Tuple[int, int, int, int],
        outline: Tuple[int, ...] = (255, 0, 0),
        width: int = 2,
    ) -> Image.Image:
        """Draw a rectangle on an image"""
        img = image.copy()
        draw = ImageDraw.Draw(img)
        draw.rectangle(box, outline=outline, width=width)
        return img

    # ---------------------------------------------------------------------------
    #  Utility
    # ---------------------------------------------------------------------------

    @staticmethod
    def ensure_rgb(image: Image.Image) -> Image.Image:
        """Convert image to RGB if needed"""
        if image.mode != "RGB":
            return image.convert("RGB")
        return image

    @staticmethod
    def ensure_rgba(image: Image.Image) -> Image.Image:
        """Convert image to RGBA if needed"""
        if image.mode != "RGBA":
            return image.convert("RGBA")
        return image

    @staticmethod
    def image_md5(image: Image.Image) -> str:
        """Compute the MD5 hash of the image pixel data"""
        return hashlib.md5(image.tobytes()).hexdigest()
