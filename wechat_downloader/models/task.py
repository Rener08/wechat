from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class BatchTaskConfig:
    start_date: str | None = None
    end_date: str | None = None
    only_original: bool = False
    min_read_count: int | None = None
    start_page: int = 1
    max_pages: int | None = None
    wait_seconds: int = 2

    export_md: bool = True
    export_html: bool = False
    export_docx: bool = False
    export_pdf: bool = False

    output_dir: str | None = None
    downloader_mode: str = "stub"
    localize_images: bool = False
