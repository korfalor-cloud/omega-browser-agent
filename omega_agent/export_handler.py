"""
Export Handler - Export data to CSV, Excel, JSON, HTML, and Markdown formats
"""

import csv
import io
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union

logger = logging.getLogger("omega_export_handler")


class ExportFormat(Enum):
    CSV = "csv"
    EXCEL = "xlsx"
    JSON = "json"
    HTML = "html"
    MARKDOWN = "markdown"
    TSV = "tsv"


@dataclass
class ExportConfig:
    """Configuration for an export operation"""
    format: ExportFormat = ExportFormat.CSV
    output_path: Optional[str] = None
    filename: Optional[str] = None
    include_header: bool = True
    include_index: bool = False
    encoding: str = "utf-8"
    delimiter: str = ","
    float_format: Optional[str] = None
    date_format: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    sheet_name: str = "Sheet1"
    index_label: Optional[str] = None
    na_rep: str = ""
    quoting: int = csv.QUOTE_MINIMAL


class ExportHandler:
    """
    Multi-format data export handler supporting CSV, Excel (XLSX),
    JSON, HTML reports, and Markdown tables.
    """

    def __init__(self, output_dir: str = ".omega_exports"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_output(self, config: ExportConfig) -> Path:
        """Determine the output file path from config"""
        if config.output_path:
            return Path(config.output_path)

        ext_map = {
            ExportFormat.CSV: ".csv",
            ExportFormat.TSV: ".tsv",
            ExportFormat.EXCEL: ".xlsx",
            ExportFormat.JSON: ".json",
            ExportFormat.HTML: ".html",
            ExportFormat.MARKDOWN: ".md",
        }
        ext = ext_map.get(config.format, ".txt")
        name = config.filename or f"export_{datetime.now().strftime('%Y%m%d_%H%M%S')}{ext}"
        return self.output_dir / name

    # ---------------------------------------------------------------------------
    #  CSV Export
    # ---------------------------------------------------------------------------

    def export_csv(
        self,
        data: Union[List[Dict[str, Any]], List[List[Any]]],
        output_path: Optional[Union[str, Path]] = None,
        config: Optional[ExportConfig] = None,
    ) -> Path:
        """
        Export data to CSV.

        Args:
            data: List of dicts (rows with headers) or list of lists (raw rows)
            output_path: Destination file path
            config: Optional export configuration

        Returns:
            Path to the CSV file
        """
        cfg = config or ExportConfig(format=ExportFormat.CSV)
        output = Path(output_path) if output_path else self._resolve_output(cfg)
        output.parent.mkdir(parents=True, exist_ok=True)

        if not data:
            logger.warning("Empty data set for CSV export")
            with open(output, "w", encoding=cfg.encoding, newline="") as f:
                pass
            return output

        # Determine if data is dict-based or list-based
        is_dict_data = isinstance(data[0], dict)

        with open(output, "w", encoding=cfg.encoding, newline="") as f:
            if is_dict_data:
                fieldnames = list(data[0].keys())
                writer = csv.DictWriter(
                    f,
                    fieldnames=fieldnames,
                    delimiter=cfg.delimiter,
                    quoting=cfg.quoting,
                )
                if cfg.include_header:
                    writer.writeheader()
                for row in data:
                    # Replace None with na_rep
                    cleaned = {k: (cfg.na_rep if v is None else v) for k, v in row.items()}
                    writer.writerow(cleaned)
            else:
                writer = csv.writer(f, delimiter=cfg.delimiter, quoting=cfg.quoting)
                for row in data:
                    writer.writerow([cfg.na_rep if v is None else v for v in row])

        logger.info("Exported %d rows to CSV: %s", len(data), output)
        return output

    def export_tsv(
        self,
        data: Union[List[Dict[str, Any]], List[List[Any]]],
        output_path: Optional[Union[str, Path]] = None,
        config: Optional[ExportConfig] = None,
    ) -> Path:
        """Export data to TSV (tab-separated values)"""
        cfg = config or ExportConfig(format=ExportFormat.TSV)
        cfg.delimiter = "\t"
        return self.export_csv(data, output_path, cfg)

    # ---------------------------------------------------------------------------
    #  Excel Export
    # ---------------------------------------------------------------------------

    def export_excel(
        self,
        data: Union[List[Dict[str, Any]], List[List[Any]]],
        output_path: Optional[Union[str, Path]] = None,
        config: Optional[ExportConfig] = None,
        column_widths: Optional[Dict[str, float]] = None,
        freeze_panes: Optional[str] = None,
    ) -> Path:
        """
        Export data to an Excel (.xlsx) file.

        Args:
            data: List of dicts or list of lists
            output_path: Destination file path
            config: Optional export configuration
            column_widths: Dict mapping column name/letter to width
            freeze_panes: Cell reference for freeze panes (e.g. "A2")

        Returns:
            Path to the Excel file
        """
        try:
            import openpyxl
            from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
            from openpyxl.utils import get_column_letter
        except ImportError:
            raise ImportError("openpyxl is required for Excel export. Install with: pip install openpyxl")

        cfg = config or ExportConfig(format=ExportFormat.EXCEL)
        output = Path(output_path) if output_path else self._resolve_output(cfg)
        output.parent.mkdir(parents=True, exist_ok=True)

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = cfg.sheet_name

        if not data:
            wb.save(str(output))
            return output

        is_dict_data = isinstance(data[0], dict)
        start_row = 1

        if is_dict_data:
            headers = list(data[0].keys())

            if cfg.include_header:
                header_font = Font(bold=True, color="FFFFFF")
                header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
                header_alignment = Alignment(horizontal="center", vertical="center")

                for col_idx, header in enumerate(headers, start=1):
                    cell = ws.cell(row=1, column=col_idx, value=header)
                    cell.font = header_font
                    cell.fill = header_fill
                    cell.alignment = header_alignment
                start_row = 2

            for row_idx, row_data in enumerate(data, start=start_row):
                for col_idx, header in enumerate(headers, start=1):
                    value = row_data.get(header, cfg.na_rep)
                    if value is None:
                        value = cfg.na_rep
                    ws.cell(row=row_idx, column=col_idx, value=value)
        else:
            for row_idx, row in enumerate(data, start=1):
                for col_idx, value in enumerate(row, start=1):
                    if value is None:
                        value = cfg.na_rep
                    ws.cell(row=row_idx, column=col_idx, value=value)

        # Auto-fit column widths if not specified
        if column_widths:
            for col_name, width in column_widths.items():
                ws.column_dimensions[col_name].width = width
        else:
            for col_idx in range(1, ws.max_column + 1):
                max_len = 0
                col_letter = get_column_letter(col_idx)
                for row in ws.iter_rows(min_col=col_idx, max_col=col_idx, values_only=False):
                    for cell in row:
                        if cell.value:
                            max_len = max(max_len, len(str(cell.value)))
                ws.column_dimensions[col_letter].width = min(max_len + 4, 50)

        if freeze_panes:
            ws.freeze_panes = freeze_panes

        wb.save(str(output))
        logger.info("Exported %d rows to Excel: %s", len(data), output)
        return output

    def export_multi_sheet_excel(
        self,
        sheets: Dict[str, Union[List[Dict[str, Any]], List[List[Any]]]],
        output_path: Optional[Union[str, Path]] = None,
        config: Optional[ExportConfig] = None,
    ) -> Path:
        """
        Export multiple datasets as sheets in a single Excel file.

        Args:
            sheets: Dict mapping sheet name to data
            output_path: Destination file path
            config: Base configuration (sheet_name is ignored)

        Returns:
            Path to the Excel file
        """
        try:
            import openpyxl
            from openpyxl.styles import Alignment, Font, PatternFill
            from openpyxl.utils import get_column_letter
        except ImportError:
            raise ImportError("openpyxl is required for Excel export. Install with: pip install openpyxl")

        cfg = config or ExportConfig(format=ExportFormat.EXCEL)
        output = Path(output_path) if output_path else self._resolve_output(cfg)
        output.parent.mkdir(parents=True, exist_ok=True)

        wb = openpyxl.Workbook()
        # Remove default sheet
        wb.remove(wb.active)

        for sheet_name, data in sheets.items():
            ws = wb.create_sheet(title=sheet_name)
            if not data:
                continue

            is_dict_data = isinstance(data[0], dict)
            start_row = 1

            if is_dict_data:
                headers = list(data[0].keys())
                if cfg.include_header:
                    header_font = Font(bold=True, color="FFFFFF")
                    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
                    for col_idx, header in enumerate(headers, start=1):
                        cell = ws.cell(row=1, column=col_idx, value=header)
                        cell.font = header_font
                        cell.fill = header_fill
                        cell.alignment = Alignment(horizontal="center")
                    start_row = 2

                for row_idx, row_data in enumerate(data, start=start_row):
                    for col_idx, header in enumerate(headers, start=1):
                        ws.cell(row=row_idx, column=col_idx, value=row_data.get(header, cfg.na_rep))
            else:
                for row_idx, row in enumerate(data, start=1):
                    for col_idx, value in enumerate(row, start=1):
                        ws.cell(row=row_idx, column=col_idx, value=value if value is not None else cfg.na_rep)

        wb.save(str(output))
        logger.info("Exported %d sheets to Excel: %s", len(sheets), output)
        return output

    # ---------------------------------------------------------------------------
    #  JSON Export
    # ---------------------------------------------------------------------------

    def export_json(
        self,
        data: Any,
        output_path: Optional[Union[str, Path]] = None,
        config: Optional[ExportConfig] = None,
        indent: int = 2,
        sort_keys: bool = False,
        ensure_ascii: bool = False,
    ) -> Path:
        """
        Export data to a formatted JSON file.

        Args:
            data: Any JSON-serializable data
            output_path: Destination file path
            config: Optional export configuration
            indent: JSON indentation level
            sort_keys: Whether to sort dictionary keys
            ensure_ascii: Whether to escape non-ASCII characters

        Returns:
            Path to the JSON file
        """
        cfg = config or ExportConfig(format=ExportFormat.JSON)
        output = Path(output_path) if output_path else self._resolve_output(cfg)
        output.parent.mkdir(parents=True, exist_ok=True)

        # Handle datetime objects
        def _default(obj):
            if isinstance(obj, datetime):
                return obj.isoformat()
            if hasattr(obj, "__dict__"):
                return obj.__dict__
            return str(obj)

        with open(output, "w", encoding=cfg.encoding) as f:
            json.dump(
                data,
                f,
                indent=indent,
                sort_keys=sort_keys,
                ensure_ascii=ensure_ascii,
                default=_default,
            )

        logger.info("Exported JSON to %s", output)
        return output

    def export_jsonl(
        self,
        data: List[Any],
        output_path: Optional[Union[str, Path]] = None,
        config: Optional[ExportConfig] = None,
    ) -> Path:
        """Export data as JSON Lines (one JSON object per line)"""
        cfg = config or ExportConfig(format=ExportFormat.JSON)
        if not output_path and not cfg.filename:
            cfg.filename = f"export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl"
        output = Path(output_path) if output_path else self._resolve_output(cfg)
        output.parent.mkdir(parents=True, exist_ok=True)

        def _default(obj):
            if isinstance(obj, datetime):
                return obj.isoformat()
            if hasattr(obj, "__dict__"):
                return obj.__dict__
            return str(obj)

        with open(output, "w", encoding=cfg.encoding) as f:
            for item in data:
                f.write(json.dumps(item, default=_default, ensure_ascii=False) + "\n")

        logger.info("Exported %d records as JSON Lines: %s", len(data), output)
        return output

    def to_json_string(
        self,
        data: Any,
        indent: int = 2,
        sort_keys: bool = False,
    ) -> str:
        """Convert data to a JSON string without writing to disk"""
        def _default(obj):
            if isinstance(obj, datetime):
                return obj.isoformat()
            if hasattr(obj, "__dict__"):
                return obj.__dict__
            return str(obj)

        return json.dumps(data, indent=indent, sort_keys=sort_keys, default=_default, ensure_ascii=False)

    # ---------------------------------------------------------------------------
    #  HTML Report Generation
    # ---------------------------------------------------------------------------

    def export_html_report(
        self,
        data: Union[List[Dict[str, Any]], List[List[Any]]],
        output_path: Optional[Union[str, Path]] = None,
        config: Optional[ExportConfig] = None,
        template: Optional[str] = None,
        styles: Optional[str] = None,
    ) -> Path:
        """
        Generate an HTML report with a styled data table.

        Args:
            data: Data to include in the report
            output_path: Destination file path
            config: Optional export configuration (title, description used)
            template: Optional HTML template string with {title}, {description}, {table}, {footer} placeholders
            styles: Optional custom CSS to inject

        Returns:
            Path to the HTML file
        """
        cfg = config or ExportConfig(format=ExportFormat.HTML)
        output = Path(output_path) if output_path else self._resolve_output(cfg)
        output.parent.mkdir(parents=True, exist_ok=True)

        title = cfg.title or "Data Export Report"
        description = cfg.description or ""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if not data:
            table_html = "<p>No data to display.</p>"
        else:
            table_html = self._data_to_html_table(data, cfg.include_header)

        default_styles = """
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 20px; background: #f5f5f5; color: #333; }
        .report-container { max-width: 1200px; margin: 0 auto; background: white; border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); padding: 30px; }
        h1 { color: #2c3e50; border-bottom: 3px solid #3498db; padding-bottom: 10px; }
        .description { color: #666; margin-bottom: 20px; font-size: 14px; }
        table { width: 100%; border-collapse: collapse; margin: 20px 0; }
        th { background: #3498db; color: white; padding: 12px 15px; text-align: left; font-weight: 600; }
        td { padding: 10px 15px; border-bottom: 1px solid #eee; }
        tr:nth-child(even) { background: #f8f9fa; }
        tr:hover { background: #e8f4f8; }
        .footer { margin-top: 30px; padding-top: 15px; border-top: 1px solid #eee; color: #999; font-size: 12px; text-align: center; }
        """

        if template:
            html = template.format(
                title=title,
                description=f"<p class='description'>{description}</p>" if description else "",
                table=table_html,
                footer=f"<div class='footer'>Generated on {timestamp}</div>",
            )
        else:
            style_block = default_styles + (styles or "")
            html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="{cfg.encoding}">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <style>{style_block}</style>
</head>
<body>
    <div class="report-container">
        <h1>{title}</h1>
        {f'<p class="description">{description}</p>' if description else ''}
        {table_html}
        <div class="footer">Generated on {timestamp} | Rows: {len(data)}</div>
    </div>
</body>
</html>"""

        with open(output, "w", encoding=cfg.encoding) as f:
            f.write(html)

        logger.info("Generated HTML report: %s", output)
        return output

    def _data_to_html_table(
        self,
        data: Union[List[Dict[str, Any]], List[List[Any]]],
        include_header: bool = True,
    ) -> str:
        """Convert data to an HTML table string"""
        lines = ["<table>"]

        if isinstance(data[0], dict):
            headers = list(data[0].keys())
            if include_header:
                lines.append("  <thead><tr>")
                for h in headers:
                    lines.append(f"    <th>{self._escape_html(str(h))}</th>")
                lines.append("  </tr></thead>")

            lines.append("  <tbody>")
            for row in data:
                lines.append("  <tr>")
                for h in headers:
                    val = row.get(h, "")
                    lines.append(f"    <td>{self._escape_html(str(val))}</td>")
                lines.append("  </tr>")
            lines.append("  </tbody>")
        else:
            if include_header and data:
                lines.append("  <thead><tr>")
                for i in range(len(data[0])):
                    lines.append(f"    <th>Column {i + 1}</th>")
                lines.append("  </tr></thead>")

            lines.append("  <tbody>")
            for row in data:
                lines.append("  <tr>")
                for val in row:
                    lines.append(f"    <td>{self._escape_html(str(val))}</td>")
                lines.append("  </tr>")
            lines.append("  </tbody>")

        lines.append("</table>")
        return "\n".join(lines)

    @staticmethod
    def _escape_html(text: str) -> str:
        """Escape HTML special characters"""
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&#x27;")
        )

    # ---------------------------------------------------------------------------
    #  Markdown Export
    # ---------------------------------------------------------------------------

    def export_markdown(
        self,
        data: Union[List[Dict[str, Any]], List[List[Any]]],
        output_path: Optional[Union[str, Path]] = None,
        config: Optional[ExportConfig] = None,
        align: str = "left",  # left, center, right
    ) -> Path:
        """
        Export data as a Markdown table.

        Args:
            data: Data to export
            output_path: Destination file path
            config: Optional export configuration
            align: Column alignment (left, center, right)

        Returns:
            Path to the Markdown file
        """
        cfg = config or ExportConfig(format=ExportFormat.MARKDOWN)
        output = Path(output_path) if output_path else self._resolve_output(cfg)
        output.parent.mkdir(parents=True, exist_ok=True)

        md = self._data_to_markdown_table(data, cfg.include_header, cfg.title, align)

        with open(output, "w", encoding=cfg.encoding) as f:
            f.write(md)

        logger.info("Exported Markdown table: %s", output)
        return output

    def _data_to_markdown_table(
        self,
        data: Union[List[Dict[str, Any]], List[List[Any]]],
        include_header: bool = True,
        title: Optional[str] = None,
        align: str = "left",
    ) -> str:
        """Convert data to a Markdown table string"""
        lines = []
        if title:
            lines.append(f"# {title}")
            lines.append("")

        if not data:
            lines.append("*No data*")
            return "\n".join(lines)

        align_char = {"left": ":---", "center": ":---:", "right": "---:"}.get(align, ":---")

        if isinstance(data[0], dict):
            headers = list(data[0].keys())
            col_widths = [len(str(h)) for h in headers]

            # Pre-calculate column widths
            rows_as_lists = []
            for row in data:
                row_list = [str(row.get(h, "")) for h in headers]
                rows_as_lists.append(row_list)
                for i, val in enumerate(row_list):
                    col_widths[i] = max(col_widths[i], len(val))

            if include_header:
                header_cells = [str(h).ljust(col_widths[i]) for i, h in enumerate(headers)]
                lines.append("| " + " | ".join(header_cells) + " |")
                lines.append("| " + " | ".join([align_char] * len(headers)) + " |")

            for row_list in rows_as_lists:
                cells = [val.ljust(col_widths[i]) for i, val in enumerate(row_list)]
                lines.append("| " + " | ".join(cells) + " |")
        else:
            if not data:
                return "\n".join(lines)

            num_cols = max(len(row) for row in data)
            col_widths = [0] * num_cols

            rows_str = []
            for row in data:
                row_list = [str(v) if v is not None else "" for v in row]
                # Pad to num_cols
                while len(row_list) < num_cols:
                    row_list.append("")
                rows_str.append(row_list)
                for i, val in enumerate(row_list):
                    col_widths[i] = max(col_widths[i], len(val), len(f"Column {i + 1}"))

            if include_header:
                headers = [f"Column {i + 1}".ljust(col_widths[i]) for i in range(num_cols)]
                lines.append("| " + " | ".join(headers) + " |")
                lines.append("| " + " | ".join([align_char] * num_cols) + " |")

            for row_list in rows_str:
                cells = [val.ljust(col_widths[i]) for i, val in enumerate(row_list)]
                lines.append("| " + " | ".join(cells) + " |")

        return "\n".join(lines)

    def to_markdown_string(
        self,
        data: Union[List[Dict[str, Any]], List[List[Any]]],
        include_header: bool = True,
        title: Optional[str] = None,
        align: str = "left",
    ) -> str:
        """Convert data to a Markdown table string without writing to disk"""
        return self._data_to_markdown_table(data, include_header, title, align)

    # ---------------------------------------------------------------------------
    #  Universal Export
    # ---------------------------------------------------------------------------

    def export(
        self,
        data: Any,
        output_format: ExportFormat,
        output_path: Optional[Union[str, Path]] = None,
        config: Optional[ExportConfig] = None,
        **kwargs,
    ) -> Path:
        """
        Universal export method that dispatches to the appropriate format handler.

        Args:
            data: Data to export
            output_format: Target format
            output_path: Destination file path
            config: Optional export configuration
            **kwargs: Additional keyword arguments passed to the specific exporter

        Returns:
            Path to the exported file
        """
        cfg = config or ExportConfig(format=output_format)

        dispatch = {
            ExportFormat.CSV: lambda: self.export_csv(data, output_path, cfg, **kwargs),
            ExportFormat.TSV: lambda: self.export_tsv(data, output_path, cfg),
            ExportFormat.EXCEL: lambda: self.export_excel(data, output_path, cfg, **kwargs),
            ExportFormat.JSON: lambda: self.export_json(data, output_path, cfg, **kwargs),
            ExportFormat.HTML: lambda: self.export_html_report(data, output_path, cfg, **kwargs),
            ExportFormat.MARKDOWN: lambda: self.export_markdown(data, output_path, cfg, **kwargs),
        }

        handler = dispatch.get(output_format)
        if handler is None:
            raise ValueError(f"Unsupported export format: {output_format}")

        return handler()
