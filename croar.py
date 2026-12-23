# -*- coding: utf-8 -*-
#-------------------------------------------------------------------------------
# Name:        Compilador de pROyectos de ARquitectura
# Purpose:
# CROAR - Compilador de pROyectos de ARquitectura
# Herramienta multiplataforma para estructurar, organizar y compilar proyectos
# de arquitectura en PDF según el Código Técnico de la Edificación (CTE).
#
# Requisitos: Python 3.10+, PySide6, pypdf
# Compilación PyInstaller:
#     pyinstaller --noconfirm --onefile --windowed --name CROAR croar.py
#
# Author:      Pedro I. Hernández G. :: Arquitecto
#
# Created:     24/nov/2026
# Copyright:   (c) Pedro I. Hernández G. 2026
# Licence:     MIT
#-------------------------------------------------------------------------------

__appname__="Compilador de pROyectos de ARquitectura"
__author__ ="Pedro I. Hernández G. — Arquitecto"
__version__="0.6.2"
__date__   ="22/dic/2026"


import io
import os
import sys
import math
import json
import logging
import traceback
from pathlib import Path


# ==============================================================================
# 0. SISTEMA DE LOGGING (croar.log) - INICIALIZADO ANTES DE LIBRERÍAS EXTERNAS
# ==============================================================================

LOG_FILENAME = "croar.log"
_LOG_FORMATTER = logging.Formatter(
    "%(asctime)s [%(levelname)s] [%(threadName)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
LOGGER = logging.getLogger("CROAR")


def get_log_file_path() -> Path:
    """
    Determina una ruta escribible para croar.log tanto en ejecución directa
    como en binarios empaquetados con PyInstaller.
    """
    return resolve_user_config_dir("CROAR") / LOG_FILENAME


def _ensure_file_handler(log_path: Path) -> None:
    """Garantiza que exista el directorio y el FileHandler de croar.log."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    resolved_target = log_path.resolve()

    for handler in LOGGER.handlers:
        if isinstance(handler, logging.FileHandler):
            try:
                if Path(handler.baseFilename).resolve() == resolved_target:
                    handler.setFormatter(_LOG_FORMATTER)
                    return
            except Exception:
                pass

    LOGGER.handlers.clear()
    file_handler = logging.FileHandler(log_path, mode="a", encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(_LOG_FORMATTER)
    LOGGER.addHandler(file_handler)

def resolve_user_config_dir(app_dir_name: str = "CROAR") -> Path:
    """
    Devuelve siempre la carpeta de configuración de usuario:
    - Windows: %APPDATA%\\<app_dir_name> (AppData\\Roaming\\CROAR)
    - macOS:   ~/Library/Application Support/<app_dir_name>
    - Linux:   $XDG_CONFIG_HOME/<app_dir_name> o ~/.config/<app_dir_name>
    """
    clean_name = (app_dir_name or "CROAR").strip() or "CROAR"
    if sys.platform.startswith("win"):
        appdata = os.environ.get("APPDATA")
        base_root = Path(appdata) if appdata else (Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base_root = Path.home() / "Library" / "Application Support"
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME")
        base_root = Path(xdg) if xdg else (Path.home() / ".config")
    return base_root / clean_name


def _resolve_startup_config_dir() -> Path:
    """Resuelve la carpeta de configuración en el arranque temprano."""
    return resolve_user_config_dir("CROAR")


def read_startup_log_enabled() -> bool:
    """
    Lee 'comportamiento.activar_log' desde croar.config al arrancar.
    Por defecto devuelve False (desactivado).
    """
    cfg_path = _resolve_startup_config_dir() / "croar.config"
    if not cfg_path.is_file():
        return False
    try:
        with cfg_path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            comp = data.get("comportamiento")
            if isinstance(comp, dict) and "activar_log" in comp:
                return bool(comp["activar_log"])
    except Exception:
        pass
    return False


def apply_logging_enabled_state(enabled: bool) -> None:
    """Activa o desactiva el logger global en cualquier momento."""
    active = bool(enabled)
    if active:
        _ensure_file_handler(get_log_file_path())
        LOGGER.disabled = False
        LOGGER.setLevel(logging.DEBUG)
        for handler in LOGGER.handlers:
            handler.setLevel(logging.DEBUG)
    else:
        LOGGER.setLevel(logging.CRITICAL + 1)
        LOGGER.disabled = True


def setup_logging() -> Path:
    """Configura el logger respetando 'activar_log' (False por defecto) desde el inicio."""
    log_path = get_log_file_path()
    startup_log_enabled = read_startup_log_enabled()

    if startup_log_enabled:
        _ensure_file_handler(log_path)
        apply_logging_enabled_state(True)
        LOGGER.info("==========================================================")
        LOGGER.info(
            "Iniciando CROAR | Python %s | Frozen=%s",
            sys.version.split()[0],
            getattr(sys, "frozen", False),
        )
        LOGGER.info("Archivo de log activo en: %s", log_path)
    else:
        apply_logging_enabled_state(False)

    return log_path


LOG_PATH = setup_logging()

import copy
import subprocess
import struct
import platform
import socket
from dataclasses import dataclass, field
from typing import List, Dict, Callable, Optional, Tuple, Any

from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Link
from pypdf.generic import (
    Destination,
    DictionaryObject,
    NameObject,
    TextStringObject,
    ArrayObject,
    FloatObject,
    NullObject,
)

import PySide6
from PySide6.QtCore import (Qt, QThread, Signal, QSize, QSizeF, QPoint, QUrl, QRectF,
    QMarginsF, QByteArray, QStandardPaths, QResource, )
from PySide6.QtGui import (
    QAction, QKeySequence, QDesktopServices, QIcon, QPixmap,
    QPainter, QPen, QColor, QPainterPath, QPdfWriter, QPageSize, QPageLayout, QFont,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QSplitter, QTreeWidget, QTreeWidgetItem, QListWidget, QListWidgetItem,
    QLabel, QPushButton, QLineEdit, QFileDialog, QMessageBox, QMenu,
    QInputDialog, QProgressBar, QFrame, QCheckBox, QToolBar, QStatusBar,
    QAbstractItemView, QDialog, QSpinBox, QTextEdit, QFormLayout, QDialogButtonBox,
    QTabBar, QComboBox, QToolButton,
)


# ==============================================================================
# 1. UTILIDADES, PARSEO DE RANGOS, ICONOS Y GENERACIÓN DE PÁGINAS PDF (QT)
# ==============================================================================

MARGIN_CM = 2.5
MARGIN_PT = MARGIN_CM * 72.0 / 2.54  # ~70.866 pt

_SPANISH_MONTHS = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)

def parse_page_ranges(range_str: str, max_pages: int) -> List[int]:
    """
    Convierte una cadena de rangos (ej. '1-3, 5, 8-10' o 'all') en una lista
    de índices de página base-0 válidos para pypdf.
    """
    clean_str = (range_str or "").strip().lower()
    if not clean_str or clean_str in ("all", "todas", "todo", "*"):
        return list(range(max_pages))

    pages: List[int] = []
    parts = [p.strip() for p in clean_str.split(",") if p.strip()]

    if not parts:
        raise ValueError("El rango de páginas está vacío.")

    for part in parts:
        if "-" in part:
            bounds = part.split("-")
            if len(bounds) != 2 or not bounds[0].strip().isdigit() or not bounds[1].strip().isdigit():
                raise ValueError(f"Formato de rango inválido: '{part}'. Use ej. '1-5'.")
            start = int(bounds[0].strip())
            end = int(bounds[1].strip())
            if start < 1 or end > max_pages or start > end:
                raise ValueError(
                    f"Rango '{start}-{end}' fuera de límites (el documento tiene {max_pages} páginas)."
                )
            pages.extend(range(start - 1, end))
        else:
            if not part.isdigit():
                raise ValueError(f"Número de página inválido: '{part}'.")
            page_num = int(part)
            if page_num < 1 or page_num > max_pages:
                raise ValueError(
                    f"Página {page_num} fuera de límites (el documento tiene {max_pages} páginas)."
                )
            pages.append(page_num - 1)

    return pages


def format_size(size_bytes: int) -> str:
    """Formatea bytes a una cadena legible (KB, MB)."""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / (1024 * 1024):.2f} MB"


def is_pdf_file(path_str: str) -> bool:
    return Path(path_str).suffix.lower() == ".pdf"


def sanitize_section_key(raw_name: str) -> str:
    return raw_name.strip().lower().replace(" ", "_")


def _render_qt_pdf_to_reader(
    width_pt: float,
    height_pt: float,
    draw_callback,
) -> PdfReader:
    """
    Renderiza una página PDF en memoria mediante QPdfWriter + QPainter
    respetando exactamente el tamaño en puntos (convertido a QSizeF en mm).
    """
    import tempfile

    width_mm = float(width_pt) * 25.4 / 72.0
    height_mm = float(height_pt) * 25.4 / 72.0
    page_size = QPageSize(QSizeF(width_mm, height_mm), QPageSize.Unit.Millimeter)

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        writer = QPdfWriter(str(tmp_path))
        writer.setPageSize(page_size)
        writer.setPageMargins(QMarginsF(0.0, 0.0, 0.0, 0.0), QPageLayout.Unit.Millimeter)
        writer.setResolution(72)

        painter = QPainter(writer)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_callback(painter, float(width_pt), float(height_pt))
        painter.end()

        buf = io.BytesIO(tmp_path.read_bytes())
        return PdfReader(buf)
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass


def build_section_cover_pdf_reader(
    project_name: str,
    phase_title: str = "",
    section_label: str = "",
    width_pt: float = 595.28,
    height_pt: float = 841.89,
) -> PdfReader:
    """
    Genera una portada separadora para un capítulo con margen de 2,5 cm y textos
    alineados abajo a la derecha: capítulo (Arial 24 pt) y proyecto (Arial 10 pt cursiva).
    """
    _ = phase_title  # Reservado por compatibilidad de firma
    chapter_text = (section_label or "").strip()
    project_text = (project_name or "").strip()

    def _draw(painter: QPainter, w: float, h: float):
        margin = MARGIN_PT
        box_w = max(50.0, w - 2.0 * margin)

        f_proj = QFont("Arial", 10)
        f_proj.setItalic(True)
        painter.setFont(f_proj)
        painter.setPen(QColor("#334155"))
        proj_rect = QRectF(margin, h - margin - 24.0, box_w, 24.0)
        painter.drawText(
            proj_rect,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom,
            project_text,
        )

        f_sec = QFont("Arial", 24)
        f_sec.setBold(False)
        painter.setFont(f_sec)
        painter.setPen(QColor("#0f172a"))
        sec_rect = QRectF(margin, margin, box_w, h - 2.0 * margin - 32.0)
        painter.drawText(
            sec_rect,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom | Qt.TextFlag.TextWordWrap,
            chapter_text,
        )

    return _render_qt_pdf_to_reader(width_pt, height_pt, _draw)


def build_page_number_overlay_reader(
    page_num: int,
    total_pages: int,
    width_pt: float,
    height_pt: float
) -> PdfReader:
    """Genera una capa transparente con la numeración de página en el margen inferior."""
    def _draw(painter: QPainter, w: float, h: float):
        f_num = QFont("Arial", 9)
        painter.setFont(f_num)
        painter.setPen(QColor("#334155"))
        label = f"Página {page_num} de {total_pages}"
        painter.drawText(
            QRectF(36, h - 34, w - 72, 20),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            label
        )

    return _render_qt_pdf_to_reader(width_pt, height_pt, _draw)

def format_spanish_long_date(dt=None) -> str:
    """Devuelve la fecha en formato largo en español, p. ej. '10 de octubre de 2026'."""
    from datetime import datetime
    ref = dt or datetime.now()
    month_name = _SPANISH_MONTHS[ref.month - 1]
    return f"{ref.day} de {month_name} de {ref.year}"


def build_project_cover_pdf_reader(
    project_name: str,
    date_long_str: str,
    width_pt: float = 595.28,
    height_pt: float = 841.89,
) -> PdfReader:
    """
    Genera la portada (página 1) con margen de 2,5 cm en todo el perímetro
    y textos alineados abajo a la derecha: proyecto (Arial 24 pt) y fecha (Arial 10 pt cursiva).
    """
    def _draw(painter: QPainter, w: float, h: float):
        margin = MARGIN_PT
        box_w = max(50.0, w - 2.0 * margin)
        box_h = max(50.0, h - 2.0 * margin)

        f_date = QFont("Arial", 10)
        f_date.setItalic(True)
        painter.setFont(f_date)
        painter.setPen(QColor("#334155"))
        date_rect = QRectF(margin, h - margin - 24.0, box_w, 24.0)
        painter.drawText(
            date_rect,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom,
            date_long_str,
        )

        f_proj = QFont("Arial", 24)
        f_proj.setBold(False)
        painter.setFont(f_proj)
        painter.setPen(QColor("#0f172a"))
        proj_rect = QRectF(margin, margin, box_w, h - 2.0 * margin - 32.0)
        painter.drawText(
            proj_rect,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom | Qt.TextFlag.TextWordWrap,
            project_name,
        )

    return _render_qt_pdf_to_reader(width_pt, height_pt, _draw)


def build_toc_pages_pdf_reader(
    entries: List[Dict[str, Any]],
    width_pt: float = 595.28,
    height_pt: float = 841.89,
) -> Tuple[PdfReader, List[Dict[str, Any]]]:
    """
    Renderiza una o varias páginas de 'Índice de contenido' con margen de 2,5 cm,
    entradas multilínea, línea separadora ajustada al ancho útil, números de página
    alineados a la derecha y metadatos de rectángulo/destino para un futuro
    postprocesador de hipervínculos.
    """
    import tempfile
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QFontMetrics

    margin = MARGIN_PT
    content_w = max(120.0, width_pt - 2.0 * margin)
    page_num_col_w = 56.0
    gap_w = 12.0
    indent_step = 18.0

    f_header = QFont("Arial", 12)
    f_header.setBold(True)
    fm_header = QFontMetrics(f_header)

    f_chapter = QFont("Arial", 10)
    f_chapter.setBold(True)
    fm_chapter = QFontMetrics(f_chapter)

    f_doc = QFont("Arial", 9.5)
    fm_doc = QFontMetrics(f_doc)

    f_page = QFont("Arial", 9.5)
    fm_page = QFontMetrics(f_page)

    header_h = fm_header.height() + 18.0
    top_y = margin
    bottom_y = height_pt - margin

    prepared: List[Dict[str, Any]] = []
    for entry in entries:
        level = int(entry.get("level", 0))
        indent = indent_step * level
        text_w = max(40.0, content_w - indent - page_num_col_w - gap_w)
        font = f_chapter if level == 0 else f_doc
        fm = fm_chapter if level == 0 else fm_doc
        title = str(entry.get("title", "") or "")
        page_label = str(entry.get("page_label", "") or "")

        text_rect = fm.boundingRect(
            QRectF(0.0, 0.0, text_w, 10000.0).toRect(),
            Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
            title,
        )
        block_h = max(float(fm.height()), float(text_rect.height())) + (6.0 if level == 0 else 3.0)
        prepared.append({
            "level": level,
            "indent": indent,
            "text_w": text_w,
            "font": font,
            "title": title,
            "page_label": page_label,
            "block_h": block_h,
            "target_page_0based": int(entry["target_page_0based"]),
        })

    pages_blocks: List[List[Dict[str, Any]]] = [[]]
    cur_y = top_y + header_h
    for blk in prepared:
        if pages_blocks[-1] and (cur_y + blk["block_h"] > bottom_y):
            pages_blocks.append([])
            cur_y = top_y + header_h
        pages_blocks[-1].append(blk)
        cur_y += blk["block_h"]

    link_rects: List[Dict[str, Any]] = []
    width_mm = float(width_pt) * 25.4 / 72.0
    height_mm = float(height_pt) * 25.4 / 72.0
    page_size = QPageSize(QSizeF(width_mm, height_mm), QPageSize.Unit.Millimeter)

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        writer = QPdfWriter(str(tmp_path))
        writer.setPageSize(page_size)
        writer.setPageMargins(QMarginsF(0.0, 0.0, 0.0, 0.0), QPageLayout.Unit.Millimeter)
        writer.setResolution(72)

        painter = QPainter(writer)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        for p_idx, blocks in enumerate(pages_blocks):
            if p_idx > 0:
                writer.newPage()

            painter.setFont(f_header)
            painter.setPen(QColor("#0f172a"))
            painter.drawText(
                QRectF(margin, top_y, content_w, fm_header.height() + 4.0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                "Índice de contenido",
            )

            rule_y = top_y + fm_header.height() + 8.0
            painter.setPen(QPen(QColor("#94a3b8"), 0.8))
            painter.drawLine(
                QPointF(margin, rule_y),
                QPointF(margin + content_w, rule_y),
            )

            y = top_y + header_h
            for blk in blocks:
                x_text = margin + blk["indent"]
                x_page = margin + content_w - page_num_col_w
                h_blk = blk["block_h"]

                painter.setFont(blk["font"])
                painter.setPen(QColor("#0f172a" if blk["level"] == 0 else "#1e293b"))
                painter.drawText(
                    QRectF(x_text, y, blk["text_w"], h_blk),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                    blk["title"],
                )

                painter.setFont(f_page)
                painter.setPen(QColor("#0f172a" if blk["level"] == 0 else "#334155"))
                painter.drawText(
                    QRectF(x_page, y, page_num_col_w, fm_page.height() + 2.0),
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop,
                    blk["page_label"],
                )

                pdf_y1 = max(margin, height_pt - (y + h_blk))
                pdf_y2 = min(height_pt - margin, height_pt - y)
                link_rects.append({
                    "toc_page_0based": p_idx,
                    "target_page_0based": blk["target_page_0based"],
                    "rect_pt": (
                        float(margin + blk["indent"]),  # Needs to be float
                        float(pdf_y1),                  # Needs to be float
                        float(margin + content_w),      # Needs to be float
                        float(pdf_y2),                  # Needs to be float
                    ),
                })

                y += h_blk

        painter.end()
        buf = io.BytesIO(tmp_path.read_bytes())
        return PdfReader(buf), link_rects
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass

# ==============================================================================
# 2. CAPA DE DATOS Y CONFIGURACIÓN MULTIFASE (ProjectConfig & PhaseCompilation)
# ==============================================================================

@dataclass
class DocumentItem:
    """Representa un archivo individual dentro de una sección del proyecto."""
    file_path: str
    page_range: str = "all"
    bookmark_title: str = ""
    description: str = ""
    included: bool = True
    generate_bookmarks: bool = True
    total_pages: int = 0
    file_size: int = 0
    exists: bool = True

    def __post_init__(self):
        self.file_path = str(Path(self.file_path))
        if not self.bookmark_title:
            self.bookmark_title = Path(self.file_path).stem
        self.refresh_metadata()

    def refresh_metadata(self) -> None:
        """Consulta el archivo físico y, si es .pdf, lee su número de páginas con pypdf."""
        p = Path(self.file_path)
        if p.is_file():
            self.exists = True
            self.file_size = p.stat().st_size
            if p.suffix.lower() == ".pdf":
                try:
                    reader = PdfReader(self.file_path)
                    self.total_pages = len(reader.pages)
                except Exception as exc:
                    LOGGER.warning("No se pudo abrir PDF '%s' con pypdf: %s", self.file_path, exc)
                    self.exists = False
                    self.total_pages = 0
            else:
                self.total_pages = 0
        else:
            LOGGER.warning("Archivo no encontrado en disco: '%s'", self.file_path)
            self.exists = False
            self.total_pages = 0
            self.file_size = 0

    def get_selected_page_count(self) -> int:
        """Devuelve el número de páginas seleccionadas si el archivo es PDF e está incluido."""
        if not is_pdf_file(self.file_path) or not self.exists or self.total_pages == 0 or not self.included:
            return 0
        try:
            return len(parse_page_ranges(self.page_range, self.total_pages))
        except ValueError:
            return 0

    def to_dict(self) -> dict:
        return {
            "file_path": Path(self.file_path).as_posix(),
            "page_range": self.page_range,
            "bookmark_title": self.bookmark_title,
            "description": self.description,
            "included": self.included,
            "generate_bookmarks": self.generate_bookmarks
        }

    @classmethod
    def from_raw(cls, raw_data, base_dir: Optional[Path] = None) -> "DocumentItem":
        if isinstance(raw_data, str):
            raw_path = raw_data
            page_range = "all"
            bookmark = Path(raw_data).stem
            description = ""
            included = True
            generate_bookmarks = True
        elif isinstance(raw_data, dict):
            raw_path = raw_data.get("file_path", "")
            page_range = raw_data.get("page_range", "all")
            bookmark = raw_data.get("bookmark_title", Path(raw_path).stem)
            description = raw_data.get("description", "")
            included = raw_data.get("included", True)
            generate_bookmarks = raw_data.get("generate_bookmarks", True)
        else:
            raise ValueError("Formato de entrada de documento no reconocido.")

        p = Path(raw_path)
        if not p.is_absolute() and base_dir is not None:
            candidate = (base_dir / p).resolve()
            if candidate.exists():
                p = candidate

        return cls(
            file_path=str(p),
            page_range=page_range,
            bookmark_title=bookmark,
            description=description,
            included=included,
            generate_bookmarks=generate_bookmarks
        )


@dataclass
class PdfMetadataConfig:
    """Metadatos opcionales del PDF compilado."""
    title: str = ""
    author: str = ""
    subject: str = ""
    keywords: str = ""

    def has_any_value(self) -> bool:
        return any(
            bool((val or "").strip())
            for val in (self.title, self.author, self.subject, self.keywords)
        )

    def completion_state(self) -> str:
        """
        Devuelve:
        - 'complete': titulo, autor, asunto y palabras_clave rellenos
        - 'partial': al menos titulo, autor y asunto rellenos
        - 'none': sin metadatos (falta titulo o autor, o ambos vacíos)
        """
        t = bool((self.title or "").strip())
        a = bool((self.author or "").strip())
        s = bool((self.subject or "").strip())
        k = bool((self.keywords or "").strip())

        if t and a and s and k:
            return "complete"
        if t and a and s:
            return "partial"
        return "none"

    def clone_for_new_phase(self, inherit_fixed: bool = False) -> "PdfMetadataConfig":
        """Crea metadatos para una fase nueva: hereda campos fijos si está activo, variables en blanco."""
        return PdfMetadataConfig(
            title="",
            author=(self.author or "").strip() if inherit_fixed else "",
            subject="",
            keywords="",
        )

    @classmethod
    def from_profile_dict(cls, raw: Optional[dict]) -> "PdfMetadataConfig":
        if not isinstance(raw, dict):
            return cls()
        return cls(
            title=str(raw.get("titulo", "") or ""),
            author=str(raw.get("autor", "") or ""),
            subject=str(raw.get("asunto", "") or ""),
            keywords=str(raw.get("palabras_clave", "") or ""),
        )

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "author": self.author,
            "subject": self.subject,
            "keywords": self.keywords,
        }

    @classmethod
    def from_dict(cls, raw: Optional[dict]) -> "PdfMetadataConfig":
        if not isinstance(raw, dict):
            return cls()
        return cls(
            title=str(raw.get("title", "") or ""),
            author=str(raw.get("author", "") or ""),
            subject=str(raw.get("subject", "") or ""),
            keywords=str(raw.get("keywords", "") or ""),
        )


@dataclass
class StructureMigrationPlan:
    """Resultado de analizar el paso de la estructura actual a una estructura destino."""
    target_main_sections: List[str]
    has_differences: bool
    has_similarities: bool
    first_target_section: str
    migrated_main_docs: Dict[str, List[DocumentItem]]
    changes_summary: List[str]


@dataclass
class PhaseCompilation:
    """Compilación documental independiente para una fase concreta del proyecto."""
    phase_key: str
    phase_title: str
    documentos: Dict[str, List[DocumentItem]] = field(default_factory=dict)
    add_section_cover_bookmarks: bool = True
    add_file_bookmarks: bool = True
    add_imported_bookmarks: bool = True
    add_section_covers: bool = False
    add_page_numbers: bool = False
    add_cover_and_toc: bool = False
    pdf_metadata: PdfMetadataConfig = field(default_factory=PdfMetadataConfig)

    def ensure_initialized(self, sections: List[str], attachments_key: str = "adjuntos") -> None:
        existing_adj = copy.deepcopy(self.documentos.get(attachments_key, []))
        new_docs: Dict[str, List[DocumentItem]] = {}
        for sec in sections:
            if sec and sec != attachments_key:
                new_docs[sec] = copy.deepcopy(self.documentos.get(sec, []))
        for sec, items in self.documentos.items():
            if sec not in new_docs and sec != attachments_key:
                new_docs[sec] = copy.deepcopy(items)
        new_docs[attachments_key] = existing_adj
        self.documentos = new_docs

    def to_dict(self, attachments_key: str = "adjuntos") -> dict:
        main_keys = [k for k in self.documentos.keys() if k != attachments_key]
        ordered_keys = main_keys + ([attachments_key] if attachments_key in self.documentos else [])
        return {
            "titulo": self.phase_title,
            "opciones": {
                "marcadores_seccion": self.add_section_cover_bookmarks,
                "marcadores_archivo": self.add_file_bookmarks,
                "marcadores_importados": self.add_imported_bookmarks,
                "portadas_capitulo": self.add_section_covers,
                "numeracion_paginas": self.add_page_numbers,
                "portada_e_indice": self.add_cover_and_toc,
                "metadatos": self.pdf_metadata.to_dict(),
            },
            "documentos": {
                sec: [item.to_dict() for item in self.documentos.get(sec, [])]
                for sec in ordered_keys
            }
        }


@dataclass
class LoadedJsonBundle:
    """Datos validados extraídos de un archivo JSON antes de aplicarse."""
    config_file_path: Path
    project_name: str
    phases: List[PhaseCompilation]
    phase_chapters_map: Dict[str, List[str]]
    section_labels: Dict[str, str]
    active_phase_key: str


class ProjectConfig:
    """
    Gestiona la estructura de documentos por fase del proyecto, los capítulos
    mínimos configurables por fase, la persistencia JSON y las operaciones CRUD.
    """
    ATTACHMENTS_SECTION = "adjuntos"

    DEFAULT_PHASE_TITLES: Dict[str, str] = {
        "estudios_previos": "Estudios previos",
        "anteproyecto": "Anteproyecto",
        "proyecto_basico": "Proyecto básico",
        "proyecto_ejecucion": "Proyecto de ejecución",
    }

    DEFAULT_PHASE_CHAPTERS: Dict[str, List[str]] = {
        "estudios_previos": [
            "memoria_expositiva",
            "estimacion_de_coste",
            "croquis_dibujos",
        ],
        "anteproyecto": [
            "memoria_justificativa",
            "avance_de_presupuesto",
            "planos",
        ],
        "proyecto_basico": [
            "memoria",
            "anejos_a_la_memoria",
            "presupuesto",
            "planos",
        ],
        "proyecto_ejecucion": [
            "memoria",
            "anejos_a_la_memoria",
            "pliego_de_condiciones",
            "mediciones",
            "presupuesto",
            "planos",
        ],
    }

    DEFAULT_SECTION_LABELS: Dict[str, str] = {
        "memoria_expositiva": "MEMORIA EXPOSITIVA",
        "estimacion_de_coste": "ESTIMACIÓN DE COSTE",
        "croquis_dibujos": "CROQUIS/DIBUJOS",
        "memoria_justificativa": "MEMORIA JUSTIFICATIVA",
        "avance_de_presupuesto": "AVANCE DE PRESUPUESTO",
        "planos": "PLANOS",
        "memoria": "MEMORIA",
        "anejos_a_la_memoria": "ANEJOS A LA MEMORIA",
        "pliego_de_condiciones": "PLIEGO DE CONDICIONES",
        "mediciones": "MEDICIONES",
        "presupuesto": "PRESUPUESTO",
        "adjuntos": "ADJUNTOS (NO VISABLES)",
    }

    def __init__(self):
        self.project_name: str = "Proyecto_Arquitectura_CTE"
        self.config_file_path: Optional[Path] = None
        self.section_labels: Dict[str, str] = dict(self.DEFAULT_SECTION_LABELS)
        self.phase_chapters: Dict[str, List[str]] = {
            k: list(v) for k, v in self.DEFAULT_PHASE_CHAPTERS.items()
        }
        self.phases: List[PhaseCompilation] = []
        self.active_phase_key: str = "proyecto_basico"
        self.allow_non_cte_chapters: bool = True
        self.copy_structure_on_new_phase: bool = False
        self.inherit_metadata_on_new_phase: bool = True
        self.compilation_count: int = 0
        self.last_compilation_date: str = ""
        self.phase_tab_order: List[str] = []
        self.active_chapter_key: Optional[str] = None
        self.is_dirty: bool = False
        self.reset_to_default()

    def _init_behavior_flags(self) -> None:
        if not hasattr(self, "allow_non_cte_chapters"):
            self.allow_non_cte_chapters = True
        if not hasattr(self, "copy_structure_on_new_phase"):
            self.copy_structure_on_new_phase = False
        if not hasattr(self, "inherit_metadata_on_new_phase"):
            self.inherit_metadata_on_new_phase = True

    def get_predefined_chapters_for_phase(self, phase_key: str) -> Optional[List[str]]:
        clean_key = sanitize_section_key(phase_key)
        base = self.DEFAULT_PHASE_CHAPTERS.get(clean_key)
        return list(base) if base is not None else None

    def _has_default_chapter_order(self, phase: PhaseCompilation) -> bool:
        """Comprueba si los capítulos principales de la fase mantienen el orden por defecto."""
        predef = self.get_predefined_chapters_for_phase(phase.phase_key)
        if not predef:
            return False
        current_main = [
            sanitize_section_key(k)
            for k in phase.documentos.keys()
            if sanitize_section_key(k) != self.ATTACHMENTS_SECTION
        ]
        return current_main == [sanitize_section_key(k) for k in predef]

    def is_phase_structure_cte(self, phase: Optional[PhaseCompilation] = None) -> bool:
        """
        True solo si la fase no está marcada como personalizada/NO-CTE, su conjunto de capítulos
        coincide con los preconfigurados para esa fase y conserva su orden por defecto.
        """
        target = phase if phase is not None else self.get_active_phase()
        if getattr(target, "is_custom", False):
            return False
        predef = self.get_predefined_chapters_for_phase(target.phase_key)
        if not predef:
            return False
        current_main = [
            sanitize_section_key(k)
            for k in target.documentos.keys()
            if sanitize_section_key(k) != self.ATTACHMENTS_SECTION
        ]
        expected_main = [sanitize_section_key(k) for k in predef]
        return set(current_main) == set(expected_main) and current_main == expected_main

    def _merge_duplicate_sections_in_docs(
        self,
        docs: Dict[str, List[DocumentItem]],
        labels: Dict[str, str],
    ) -> Dict[str, List[DocumentItem]]:
        """
        Normaliza claves, une documentos de capítulos duplicados en la primera aparición
        conservando el orden de sus documentos y elimina capítulos duplicados vacíos.
        """
        merged: Dict[str, List[DocumentItem]] = {}
        seen_keys: List[str] = []

        for raw_sec, items in docs.items():
            key = sanitize_section_key(str(raw_sec))
            if not key:
                continue
            if key not in seen_keys:
                seen_keys.append(key)
                merged[key] = []
                if key not in labels:
                    labels[key] = str(raw_sec).strip().upper()

            for item in items or []:
                merged[key].append(item)

        cleaned: Dict[str, List[DocumentItem]] = {}
        for k in seen_keys:
            if k == self.ATTACHMENTS_SECTION:
                continue
            cleaned[k] = merged.get(k, [])

        cleaned[self.ATTACHMENTS_SECTION] = merged.get(self.ATTACHMENTS_SECTION, [])
        return cleaned

    def _rescue_doc_to_attachments(
        self,
        doc_item: DocumentItem,
        theoretical_chapter: str,
        att_list: List[DocumentItem],
    ) -> None:
        """
        Garantiza que ningún archivo referenciado en el JSON quede fuera: lo envía
        a 'adjuntos' anotando cuál era teóricamente su capítulo.
        """
        origin_label = self.get_section_label(theoretical_chapter) or theoretical_chapter.upper()
        tag = f"[Cap. origen: {origin_label}]"
        current_desc = (doc_item.description or "").strip()
        if tag not in current_desc:
            doc_item.description = f"{tag} {current_desc}".strip()
        att_list.append(doc_item)

    def _sync_phase_chapters_and_mark_non_cte(self, phase: Optional[PhaseCompilation] = None) -> None:
        """Sincroniza `phase_chapters` con los capítulos actuales y pasa la fase a NO-CTE."""
        target = phase if phase is not None else self.get_active_phase()
        main_secs = self.get_main_sections(target)
        if main_secs:
            self.phase_chapters[sanitize_section_key(target.phase_key)] = list(main_secs)
        target.is_custom = True

    def _sync_phase_custom_flag_from_structure(
        self, phase: PhaseCompilation
    ) -> None:
        """
        Marca `phase.is_custom = True` si la fase ya era personalizada o si sus capítulos
        principales (en cantidad, nombres u orden) difieren de los CTE por defecto.
        """
        if getattr(phase, "is_custom", False):
            phase.is_custom = True
            return

        predef = self.get_predefined_chapters_for_phase(phase.phase_key)
        if not predef:
            phase.is_custom = True
            return

        current_main = [
            sanitize_section_key(k)
            for k in phase.documentos.keys()
            if sanitize_section_key(k) != self.ATTACHMENTS_SECTION
        ]
        expected_main = [sanitize_section_key(c) for c in predef]
        phase.is_custom = current_main != expected_main

    def enforce_non_cte_policy_on_phase(
        self,
        phase: PhaseCompilation,
        allow_conversion_callback=None,
    ) -> bool:
        """
        Verifica si la fase contiene capítulos NO-CTE cuando `allow_non_cte_chapters` es False.
        Si `allow_conversion_callback` devuelve True, convierte la fase a NO-CTE.
        Si devuelve False o no hay callback, filtra los capítulos NO-CTE y rescata sus
        documentos a `adjuntos` con etiqueta del capítulo teórico.
        """
        self._init_behavior_flags()
        if self.allow_non_cte_chapters or self.is_phase_structure_cte(phase):
            return True

        predef = self.get_predefined_chapters_for_phase(phase.phase_key) or []
        allowed_set = {sanitize_section_key(k) for k in predef}
        non_cte_secs = [
            sec for sec in phase.documentos.keys()
            if sanitize_section_key(sec) != self.ATTACHMENTS_SECTION
            and sanitize_section_key(sec) not in allowed_set
        ]
        if not non_cte_secs:
            return True

        if callable(allow_conversion_callback) and allow_conversion_callback(phase, non_cte_secs):
            phase.is_custom = True
            return True

        att_list = phase.documentos.setdefault(self.ATTACHMENTS_SECTION, [])
        for sec in non_cte_secs:
            for doc in phase.documentos.pop(sec, []):
                self._rescue_doc_to_attachments(doc, sec, att_list)

        for sec in predef:
            phase.documentos.setdefault(sec, [])

        self._normalize_order(phase)
        return False

    def reset_to_default(self) -> None:
        self.project_name = "Proyecto_Arquitectura_CTE"
        self.config_file_path = None
        self.section_labels = dict(self.DEFAULT_SECTION_LABELS)
        self.phase_chapters = {
            k: list(v) for k, v in self.DEFAULT_PHASE_CHAPTERS.items()
        }
        initial_phase = self._build_phase_instance("proyecto_basico", "Proyecto básico")
        initial_phase.is_custom = False
        initial_phase.compilation_count = 0
        initial_phase.last_compilation_date = ""
        self.phases = [initial_phase]
        self.active_phase_key = initial_phase.phase_key
        self.phase_tab_order = [initial_phase.phase_key]
        self.active_chapter_key = None
        self.compilation_count = 0
        self.last_compilation_date = ""
        self.mark_clean()
        self._init_behavior_flags()

    def _build_phase_instance(self, phase_key: str, phase_title: Optional[str] = None) -> PhaseCompilation:
        key = sanitize_section_key(phase_key) or "fase_adicional"
        title = (phase_title or "").strip() or self.DEFAULT_PHASE_TITLES.get(
            key, key.replace("_", " ").title()
        )
        chapters = list(self.get_phase_minimum_chapters(key))
        docs: Dict[str, List[DocumentItem]] = {sec: [] for sec in chapters}
        docs[self.ATTACHMENTS_SECTION] = []
        phase_obj = PhaseCompilation(
            phase_key=key,
            phase_title=title,
            documentos=docs,
        )
        phase_obj.is_custom = key not in self.DEFAULT_PHASE_TITLES
        phase_obj.compilation_count = 0
        phase_obj.last_compilation_date = ""
        return phase_obj

    def get_phase_minimum_chapters(self, phase_key: str) -> List[str]:
        key = sanitize_section_key(phase_key)
        if key in self.phase_chapters and self.phase_chapters[key]:
            return [c for c in self.phase_chapters[key] if c and c != self.ATTACHMENTS_SECTION]
        if key in self.DEFAULT_PHASE_CHAPTERS:
            return list(self.DEFAULT_PHASE_CHAPTERS[key])
        return ["memoria", "planos"]

    def get_active_phase(self) -> PhaseCompilation:
        for p in self.phases:
            if p.phase_key == self.active_phase_key:
                p.ensure_initialized(self.get_phase_minimum_chapters(p.phase_key), self.ATTACHMENTS_SECTION)
                return p
        if not self.phases:
            fallback = self._build_phase_instance("proyecto_basico", "Proyecto básico")
            self.phases = [fallback]
        self.active_phase_key = self.phases[0].phase_key
        self.phases[0].ensure_initialized(
            self.get_phase_minimum_chapters(self.phases[0].phase_key),
            self.ATTACHMENTS_SECTION
        )
        return self.phases[0]

    def get_phase_by_key(self, phase_key: str) -> Optional[PhaseCompilation]:
        for p in self.phases:
            if p.phase_key == phase_key:
                return p
        return None

    def create_phase(self, phase_key: str, phase_title: Optional[str] = None) -> Optional[PhaseCompilation]:
        base_key = sanitize_section_key(phase_key)
        if not base_key:
            return None
        candidate = base_key
        suffix = 2
        existing_keys = {p.phase_key for p in self.phases}
        while candidate in existing_keys:
            candidate = f"{base_key}_{suffix}"
            suffix += 1
        if candidate not in self.phase_chapters:
            self.phase_chapters[candidate] = list(self.get_phase_minimum_chapters(base_key))
        new_phase = self._build_phase_instance(candidate, phase_title)
        self.phases.append(new_phase)
        self.active_phase_key = new_phase.phase_key
        self.mark_dirty()
        return new_phase

    def remove_phase(self, phase_key: str) -> bool:
        if len(self.phases) <= 1:
            return False
        for idx, p in enumerate(self.phases):
            if p.phase_key == phase_key:
                self.phases.pop(idx)
                if self.active_phase_key == phase_key:
                    new_idx = min(idx, len(self.phases) - 1)
                    self.active_phase_key = self.phases[new_idx].phase_key
                self.mark_dirty()
                return True
        return False

    # --- Propiedades delegadas a la fase activa para compatibilidad total ---

    @property
    def documentos(self) -> Dict[str, List[DocumentItem]]:
        return self.get_active_phase().documentos

    @documentos.setter
    def documentos(self, value: Dict[str, List[DocumentItem]]) -> None:
        self.get_active_phase().documentos = value

    @property
    def add_section_cover_bookmarks(self) -> bool:
        return self.get_active_phase().add_section_cover_bookmarks

    @add_section_cover_bookmarks.setter
    def add_section_cover_bookmarks(self, value: bool) -> None:
        self.get_active_phase().add_section_cover_bookmarks = value

    @property
    def add_file_bookmarks(self) -> bool:
        return self.get_active_phase().add_file_bookmarks

    @add_file_bookmarks.setter
    def add_file_bookmarks(self, value: bool) -> None:
        self.get_active_phase().add_file_bookmarks = value

    @property
    def add_imported_bookmarks(self) -> bool:
        return self.get_active_phase().add_imported_bookmarks

    @add_imported_bookmarks.setter
    def add_imported_bookmarks(self, value: bool) -> None:
        self.get_active_phase().add_imported_bookmarks = value

    @property
    def add_section_covers(self) -> bool:
        return self.get_active_phase().add_section_covers

    @add_section_covers.setter
    def add_section_covers(self, value: bool) -> None:
        self.get_active_phase().add_section_covers = value

    @property
    def add_page_numbers(self) -> bool:
        return self.get_active_phase().add_page_numbers

    @add_page_numbers.setter
    def add_page_numbers(self, value: bool) -> None:
        self.get_active_phase().add_page_numbers = value

    @property
    def add_cover_and_toc(self) -> bool:
        return bool(getattr(self.get_active_phase(), "add_cover_and_toc", False))

    @add_cover_and_toc.setter
    def add_cover_and_toc(self, value: bool) -> None:
        self.get_active_phase().add_cover_and_toc = bool(value)

    @property
    def pdf_metadata(self) -> PdfMetadataConfig:
        return self.get_active_phase().pdf_metadata

    @pdf_metadata.setter
    def pdf_metadata(self, value: PdfMetadataConfig) -> None:
        self.get_active_phase().pdf_metadata = value

    def get_section_label(self, section: str) -> str:
        clean = sanitize_section_key(section)
        if section in self.section_labels and self.section_labels[section]:
            return self.section_labels[section]
        if clean in self.section_labels and self.section_labels[clean]:
            return self.section_labels[clean]
        if clean in self.DEFAULT_SECTION_LABELS:
            return self.DEFAULT_SECTION_LABELS[clean]
        return clean.replace("_", " ").upper()

    def register_section_label(self, section_key: str, label: Optional[str] = None) -> None:
        key = sanitize_section_key(section_key)
        if not key or key == self.ATTACHMENTS_SECTION:
            return
        if label and label.strip():
            self.section_labels[key] = label.strip().upper()
        elif key not in self.section_labels:
            self.section_labels[key] = key.replace("_", " ").upper()

    def sort_attachments(self, phase: Optional[PhaseCompilation] = None) -> None:
        """Ordena alfabéticamente por nombre de archivo los elementos de 'adjuntos'."""
        docs = phase.documentos if phase is not None else self.documentos
        if self.ATTACHMENTS_SECTION in docs:
            docs[self.ATTACHMENTS_SECTION].sort(
                key=lambda item: Path(item.file_path).name.lower()
            )

    def _normalize_order(self, phase: Optional[PhaseCompilation] = None) -> None:
        """Garantiza que 'adjuntos' permanezca al final y ordenado alfabéticamente."""
        docs = phase.documentos if phase is not None else self.documentos
        self.sort_attachments(phase)
        if self.ATTACHMENTS_SECTION not in docs:
            docs[self.ATTACHMENTS_SECTION] = []
        else:
            adj_items = docs.pop(self.ATTACHMENTS_SECTION)
            docs[self.ATTACHMENTS_SECTION] = adj_items

    def get_main_sections(self, phase: Optional[PhaseCompilation] = None) -> List[str]:
        docs = phase.documentos if phase is not None else self.documentos
        self._normalize_order(phase)
        return [k for k in docs.keys() if k != self.ATTACHMENTS_SECTION]

    def get_sections(self, phase: Optional[PhaseCompilation] = None) -> List[str]:
        docs = phase.documentos if phase is not None else self.documentos
        self._normalize_order(phase)
        return list(docs.keys())

    def add_section(self, section_name: str, phase: Optional[PhaseCompilation] = None) -> bool:
        key = sanitize_section_key(section_name)
        target_phase = phase if phase is not None else self.get_active_phase()
        docs = target_phase.documentos
        if not key or key in docs or key == self.ATTACHMENTS_SECTION:
            return False
        self.register_section_label(key, section_name)
        adj_items = docs.pop(self.ATTACHMENTS_SECTION, [])
        docs[key] = []
        docs[self.ATTACHMENTS_SECTION] = adj_items
        self._sync_phase_chapters_and_mark_non_cte(target_phase)
        self.mark_dirty()
        return True

    def rename_section(self, old_name: str, new_name: str, phase: Optional[PhaseCompilation] = None) -> bool:
        if old_name == self.ATTACHMENTS_SECTION:
            return False
        new_key = sanitize_section_key(new_name)
        target_phase = phase if phase is not None else self.get_active_phase()
        docs = target_phase.documentos
        if (
            old_name not in docs
            or not new_key
            or new_key == self.ATTACHMENTS_SECTION
            or (new_key in docs and new_key != old_name)
        ):
            return False
        self.register_section_label(new_key, new_name)
        new_dict: Dict[str, List[DocumentItem]] = {}
        for k, v in docs.items():
            new_dict[new_key if k == old_name else k] = v
        target_phase.documentos = new_dict
        self._normalize_order(target_phase)
        self._sync_phase_chapters_and_mark_non_cte(target_phase)
        self.mark_dirty()
        return True

    def is_protected_section(self, section_name: str, phase_key: Optional[str] = None) -> bool:
        """
        Solo 'adjuntos' está protegido estructuralmente como sección especial.
        Los capítulos principales (incluidos los por defecto o cargados desde JSON)
        pueden eliminarse mientras quede al menos un capítulo principal en la fase.
        """
        return sanitize_section_key(section_name) == self.ATTACHMENTS_SECTION

    def remove_section(self, section_name: str, phase: Optional[PhaseCompilation] = None) -> bool:
        clean_sec = sanitize_section_key(section_name)
        if not clean_sec or self.is_protected_section(clean_sec):
            return False

        target_phase = phase if phase is not None else self.get_active_phase()
        docs = target_phase.documentos
        main_secs = self.get_main_sections(target_phase)

        if clean_sec in docs and len(main_secs) > 1:
            del docs[clean_sec]

            # Actualizar también la lista de capítulos registrada para esa fase
            p_key = sanitize_section_key(target_phase.phase_key)
            if p_key in self.phase_chapters:
                self.phase_chapters[p_key] = [
                    sanitize_section_key(c)
                    for c in self.phase_chapters[p_key]
                    if sanitize_section_key(c) != clean_sec
                ]

            self._normalize_order(target_phase)

            # Si se elimina un capítulo por defecto del CTE (o cualquier capítulo principal),
            # la estructura de la fase pasa a NO-CTE.
            predef = self.get_predefined_chapters_for_phase(target_phase.phase_key) or []
            predef_keys = {sanitize_section_key(c) for c in predef}
            if clean_sec in predef_keys or not self.is_phase_structure_cte(target_phase):
                target_phase.is_custom = True

            self.mark_dirty()
            return True
        return False

    def move_section(self, section_name: str, delta: int, phase: Optional[PhaseCompilation] = None) -> bool:
        target_phase = phase if phase is not None else self.get_active_phase()
        docs = target_phase.documentos
        if section_name == self.ATTACHMENTS_SECTION or section_name not in docs:
            return False
        main = self.get_main_sections(target_phase)
        if section_name not in main:
            return False
        idx = main.index(section_name)
        new_idx = idx + delta
        if new_idx < 0 or new_idx >= len(main):
            return False
        main.pop(idx)
        main.insert(new_idx, section_name)
        self._rebuild_with_main_order(main, target_phase)
        self._sync_phase_chapters_and_mark_non_cte(target_phase)
        self.mark_dirty()
        return True

    def move_section_to_index(
        self,
        section_name: str,
        target_main_idx: int,
        phase: Optional[PhaseCompilation] = None,
    ) -> bool:
        target_phase = phase if phase is not None else self.get_active_phase()
        docs = target_phase.documentos
        if section_name == self.ATTACHMENTS_SECTION or section_name not in docs:
            return False
        main = self.get_main_sections(target_phase)
        if section_name not in main:
            return False
        old_idx = main.index(section_name)
        if target_main_idx < 0 or target_main_idx >= len(main) or old_idx == target_main_idx:
            return False
        main.pop(old_idx)
        main.insert(target_main_idx, section_name)
        self._rebuild_with_main_order(main, target_phase)
        self._sync_phase_chapters_and_mark_non_cte(target_phase)
        self.mark_dirty()
        return True

    def compute_natural_target_sections(self, phase_key: Optional[str] = None) -> List[str]:
        """Devuelve la lista de capítulos en orden natural de la fase (conservando capítulos extra)."""
        target_key = phase_key or self.active_phase_key
        min_chapters = self.get_phase_minimum_chapters(target_key)
        main = self.get_main_sections()
        ordered: List[str] = []
        for s in min_chapters:
            if s in main and s not in ordered:
                ordered.append(s)
        for s in main:
            if s not in ordered:
                ordered.append(s)
        return ordered

    def compute_default_target_sections(self, phase_key: Optional[str] = None) -> List[str]:
        """Devuelve los capítulos mínimos configurados por defecto para la fase."""
        target_key = phase_key or self.active_phase_key
        return list(self.get_phase_minimum_chapters(target_key))

    def plan_structure_migration_for_docs(
        self,
        current_docs: Dict[str, List[DocumentItem]],
        target_main_sections: List[str]
    ) -> StructureMigrationPlan:
        """
        Analiza el cambio desde `current_docs` a `target_main_sections`.
        Los documentos en `adjuntos` nunca se mueven de `adjuntos`.
        """
        clean_targets: List[str] = []
        for s in target_main_sections:
            k = sanitize_section_key(s)
            if k and k != self.ATTACHMENTS_SECTION and k not in clean_targets:
                clean_targets.append(k)
        if not clean_targets:
            clean_targets = list(self.get_phase_minimum_chapters(self.active_phase_key))

        current_main = [k for k in current_docs.keys() if k != self.ATTACHMENTS_SECTION]
        has_differences = (current_main != clean_targets)
        overlapping_sections = [s for s in current_main if s in clean_targets]
        has_similarities = len(overlapping_sections) > 0
        first_target = clean_targets[0]

        migrated: Dict[str, List[DocumentItem]] = {sec: [] for sec in clean_targets}
        changes_summary: List[str] = []

        if not has_similarities:
            for sec in current_main:
                items = current_docs.get(sec, [])
                if items:
                    changes_summary.append(
                        f"{len(items)} documento(s) de '{self.get_section_label(sec)}' "
                        f"pasarán a '{self.get_section_label(first_target)}'."
                    )
                migrated[first_target].extend(copy.deepcopy(items))
        else:
            for sec in clean_targets:
                if sec in current_docs:
                    migrated[sec].extend(copy.deepcopy(current_docs[sec]))

            for sec in current_main:
                if sec not in clean_targets:
                    items = current_docs.get(sec, [])
                    if items:
                        changes_summary.append(
                            f"{len(items)} documento(s) de '{self.get_section_label(sec)}' "
                            f"pasarán al final de '{self.get_section_label(first_target)}'."
                        )
                    migrated[first_target].extend(copy.deepcopy(items))

            removed_secs = [s for s in current_main if s not in clean_targets]
            added_secs = [s for s in clean_targets if s not in current_main]
            if removed_secs and not changes_summary:
                changes_summary.append(
                    "Se omitirán los capítulos sin correspondencia: "
                    + ", ".join(self.get_section_label(s) for s in removed_secs) + "."
                )
            if added_secs:
                changes_summary.append(
                    "Se incorporarán los capítulos: "
                    + ", ".join(self.get_section_label(s) for s in added_secs) + "."
                )
            if not changes_summary and has_differences:
                changes_summary.append(
                    "Cambiará el orden de los capítulos; los documentos conservan su agrupación y orden interno."
                )

        return StructureMigrationPlan(
            target_main_sections=clean_targets,
            has_differences=has_differences,
            has_similarities=has_similarities,
            first_target_section=first_target,
            migrated_main_docs=migrated,
            changes_summary=changes_summary,
        )

    def plan_structure_migration(
        self,
        target_main_sections: List[str],
        phase: Optional[PhaseCompilation] = None
    ) -> StructureMigrationPlan:
        docs = phase.documentos if phase is not None else self.documentos
        return self.plan_structure_migration_for_docs(docs, target_main_sections)

    def apply_structure_migration(
        self,
        plan: StructureMigrationPlan,
        phase: Optional[PhaseCompilation] = None
    ) -> None:
        """Aplica una migración de estructura ya validada, preservando `adjuntos`."""
        target_phase = phase if phase is not None else self.get_active_phase()
        adj_items = copy.deepcopy(target_phase.documentos.get(self.ATTACHMENTS_SECTION, []))
        new_docs: Dict[str, List[DocumentItem]] = {}
        for sec in plan.target_main_sections:
            new_docs[sec] = plan.migrated_main_docs.get(sec, [])
        new_docs[self.ATTACHMENTS_SECTION] = adj_items
        target_phase.documentos = new_docs
        self._normalize_order(target_phase)
        self.mark_dirty()

    def _rebuild_with_main_order(
        self,
        main_order: List[str],
        phase: Optional[PhaseCompilation] = None,
    ) -> None:
        target_phase = phase if phase is not None else self.get_active_phase()
        adj_items = target_phase.documentos.get(self.ATTACHMENTS_SECTION, [])
        new_dict: Dict[str, List[DocumentItem]] = {}
        for sec in main_order:
            if sec in target_phase.documentos:
                new_dict[sec] = target_phase.documentos[sec]
        for sec, items in target_phase.documentos.items():
            if sec not in new_dict and sec != self.ATTACHMENTS_SECTION:
                new_dict[sec] = items
        new_dict[self.ATTACHMENTS_SECTION] = adj_items
        target_phase.documentos = new_dict

    def _get_phases_in_visual_order(self) -> List[PhaseCompilation]:
        order = getattr(self, "phase_tab_order", None)
        if not isinstance(order, list) or not order:
            return list(self.phases)
        p_map = {p.phase_key: p for p in self.phases}
        ordered = [p_map[k] for k in order if k in p_map]
        for p in self.phases:
            if p not in ordered:
                ordered.append(p)
        return ordered

    def _apply_section_order_to_docs(
        self,
        docs: Dict[str, List[DocumentItem]],
        ordered_main_keys: List[str]
    ) -> Dict[str, List[DocumentItem]]:
        adj = docs.get(self.ATTACHMENTS_SECTION, [])
        rebuilt: Dict[str, List[DocumentItem]] = {}
        for k in ordered_main_keys:
            if k in docs and k != self.ATTACHMENTS_SECTION and k not in rebuilt:
                rebuilt[k] = docs[k]
        for k, items in docs.items():
            if k not in rebuilt and k != self.ATTACHMENTS_SECTION:
                rebuilt[k] = items
        rebuilt[self.ATTACHMENTS_SECTION] = adj
        return rebuilt

    def add_document(self, section: str, file_path: str, page_range: str = "all") -> DocumentItem:
        if section not in self.documentos:
            self.documentos[section] = []
        item = DocumentItem(file_path=file_path, page_range=page_range)
        self.documentos[section].append(item)
        if section == self.ATTACHMENTS_SECTION:
            self.sort_attachments()
        self._normalize_order()
        self.mark_dirty()
        return item

    def duplicate_document(self, section: str, index: int) -> Optional[DocumentItem]:
        if section == self.ATTACHMENTS_SECTION:
            return None
        if section in self.documentos and 0 <= index < len(self.documentos[section]):
            original = self.documentos[section][index]
            cloned = copy.deepcopy(original)
            cloned.bookmark_title = f"{original.bookmark_title} (Copia)"
            self.documentos[section].insert(index + 1, cloned)
            self.mark_dirty()
            return cloned
        return None

    def move_document_to_section(self, src_section: str, index: int, dst_section: str) -> bool:
        if (
            src_section in self.documentos
            and dst_section in self.documentos
            and src_section != dst_section
            and 0 <= index < len(self.documentos[src_section])
        ):
            item = self.documentos[src_section][index]
            if src_section == self.ATTACHMENTS_SECTION and not is_pdf_file(item.file_path):
                return False
            self.documentos[src_section].pop(index)
            item.refresh_metadata()
            self.documentos[dst_section].append(item)
            self.mark_dirty()
            if dst_section == self.ATTACHMENTS_SECTION:
                self.sort_attachments()
            return True
        return False

    def copy_document_to_section(self, src_section: str, index: int, dst_section: str) -> bool:
        if (
            src_section in self.documentos
            and dst_section in self.documentos
            and 0 <= index < len(self.documentos[src_section])
        ):
            original = self.documentos[src_section][index]
            if src_section == self.ATTACHMENTS_SECTION and not is_pdf_file(original.file_path):
                return False
            cloned = copy.deepcopy(original)
            cloned.refresh_metadata()
            self.documentos[dst_section].append(cloned)
            self.mark_dirty()
            if dst_section == self.ATTACHMENTS_SECTION:
                self.sort_attachments()
            return True
        return False

    def reorder_document(self, section: str, old_index: int, new_index: int) -> bool:
        if section == self.ATTACHMENTS_SECTION:
            self.sort_attachments()
            return False
        items = self.documentos.get(section)
        if items and 0 <= old_index < len(items) and 0 <= new_index < len(items):
            item = items.pop(old_index)
            items.insert(new_index, item)
            self.mark_dirty()
            return True
        return False

    def replace_document(self, section: str, index: int, new_file_path: str) -> Optional[int]:
        """
        Sustituye el archivo de un documento existente conservando su marcador,
        rango, descripción y flags. Devuelve el nuevo índice del elemento en la
        sección (útil cuando 'adjuntos' se reordena alfabéticamente), o None si falla.
        """
        items = self.documentos.get(section)
        if not items or not (0 <= index < len(items)):
            return None

        target_item = items[index]
        target_item.file_path = str(Path(new_file_path))
        target_item.refresh_metadata()

        self.mark_dirty()
        if section == self.ATTACHMENTS_SECTION:
            self.sort_attachments()
            try:
                return self.documentos[section].index(target_item)
            except ValueError:
                return index

        self._normalize_order()
        return index

    def remove_document(self, section: str, index: int) -> bool:
        items = self.documentos.get(section)
        if items and 0 <= index < len(items):
            items.pop(index)
            self.mark_dirty()
            return True
        return False

    def to_json_dict(self) -> dict:
        self._init_behavior_flags()
        phases_payload: Dict[str, dict] = {}
        ordered_phases = self._get_phases_in_visual_order()

        for phase in ordered_phases:
            phase.documentos = self._merge_duplicate_sections_in_docs(
                phase.documentos, self.section_labels
            )
            self._normalize_order(phase)
            phase_dict = phase.to_dict(self.ATTACHMENTS_SECTION)
            phase_dict["es_personalizada"] = bool(
                getattr(phase, "is_custom", phase.phase_key not in self.DEFAULT_PHASE_TITLES)
            )
            phase_dict["orden_capitulos"] = self.get_main_sections(phase)
            phase_dict["historial_compilacion"] = {
                "num_compilaciones": int(getattr(phase, "compilation_count", 0) or 0),
                "ultima_compilacion": str(getattr(phase, "last_compilation_date", "") or ""),
            }
            phases_payload[phase.phase_key] = phase_dict

        active = self.get_active_phase()
        active_sections = self.get_sections(active)
        active_chapter = (
            getattr(self, "active_chapter_key", None)
            if getattr(self, "active_chapter_key", None) in active_sections
            else (active_sections[0] if active_sections else "memoria")
        )

        return {
            "proyecto": self.project_name,
            "fase_activa": self.active_phase_key,
            "capitulos_por_fase": {
                k: list(v) for k, v in self.phase_chapters.items()
            },
            "etiquetas_capitulos": dict(self.section_labels),
            "organizacion_visual": {
                "orden_pestanas_fases": [p.phase_key for p in ordered_phases],
                "capitulo_activo": active_chapter,
                "orden_capitulos_fase_activa": self.get_main_sections(active),
                "permitir_capitulos_no_cte": bool(getattr(self, "allow_non_cte_chapters", True)),
                "traer_estructura_al_crear_fase": bool(
                    getattr(self, "copy_structure_on_new_phase", False)
                ),
            },
            "historial_compilacion": {
                "num_compilaciones": int(getattr(self, "compilation_count", 0) or 0),
                "ultima_compilacion": str(getattr(self, "last_compilation_date", "") or ""),
            },
            "fases": phases_payload,
            "opciones": {
                "marcadores_seccion": active.add_section_cover_bookmarks,
                "marcadores_archivo": active.add_file_bookmarks,
                "marcadores_importados": active.add_imported_bookmarks,
                "portadas_capitulo": active.add_section_covers,
                "numeracion_paginas": active.add_page_numbers,
                "metadatos": active.pdf_metadata.to_dict(),
                "portada_e_indice": active.add_cover_and_toc,
            },
            "documentos": {
                sec: [item.to_dict() for item in items]
                for sec, items in active.documentos.items()
            }
        }

    def save_to_file(self, path: str) -> None:
        target = Path(path)
        LOGGER.info("Guardando configuración en: %s", target)
        with target.open("w", encoding="utf-8") as f:
            json.dump(self.to_json_dict(), f, indent=4, ensure_ascii=False)
        self.config_file_path = target
        self.mark_clean()

    def _parse_section_docs(
        self,
        raw_docs: dict,
        base_dir: Path,
        labels: Optional[Dict[str, str]] = None,
    ) -> Dict[str, List[DocumentItem]]:
        if not isinstance(raw_docs, dict) or not raw_docs:
            raise ValueError("La estructura 'documentos' debe ser un objeto con, al menos, una sección.")
        parsed: Dict[str, List[DocumentItem]] = {}
        target_labels = labels if labels is not None else self.section_labels

        for section_key, items_list in raw_docs.items():
            if not isinstance(items_list, list):
                raise ValueError(f"La sección '{section_key}' debe contener una lista de documentos.")
            key_clean = sanitize_section_key(str(section_key))
            if not key_clean:
                continue
            if key_clean not in target_labels:
                target_labels[key_clean] = str(section_key).strip().upper()
            bucket = parsed.setdefault(key_clean, [])
            for entry in items_list:
                bucket.append(DocumentItem.from_raw(entry, base_dir=base_dir))

        if self.ATTACHMENTS_SECTION not in parsed:
            parsed[self.ATTACHMENTS_SECTION] = []

        return self._merge_duplicate_sections_in_docs(parsed, target_labels)

    def parse_json_bundle(self, path: str) -> LoadedJsonBundle:
        """Lee y valida un JSON de configuración (multifase o legado) sin mutar el estado."""
        target = Path(path)
        LOGGER.info("Leyendo archivo de configuración desde: %s", target)
        with target.open("r", encoding="utf-8") as f:
            data = json.load(f)

        if not isinstance(data, dict):
            raise ValueError("El archivo no contiene un objeto raíz válido.")

        base_dir = target.parent
        project_name = data.get("proyecto", target.stem)

        labels = dict(self.DEFAULT_SECTION_LABELS)
        raw_labels = data.get("etiquetas_capitulos")
        if isinstance(raw_labels, dict):
            for k, v in raw_labels.items():
                if k and v:
                    labels[sanitize_section_key(str(k))] = str(v).strip().upper()

        chapters_map = {k: list(v) for k, v in self.DEFAULT_PHASE_CHAPTERS.items()}
        raw_phase_chapters = data.get("capitulos_por_fase")
        if isinstance(raw_phase_chapters, dict):
            for pk, ch_list in raw_phase_chapters.items():
                if isinstance(ch_list, list):
                    clean_list: List[str] = []
                    for c in ch_list:
                        ck = sanitize_section_key(str(c))
                        if ck and ck != self.ATTACHMENTS_SECTION and ck not in clean_list:
                            clean_list.append(ck)
                    if clean_list:
                        chapters_map[sanitize_section_key(str(pk))] = clean_list

        vis_raw = data.get("organizacion_visual")
        vis_dict = vis_raw if isinstance(vis_raw, dict) else {}
        allow_non_cte = bool(vis_dict.get("permitir_capitulos_no_cte", True))
        copy_on_new_phase = bool(vis_dict.get("traer_estructura_al_crear_fase", False))
        active_chapter_key = (
            sanitize_section_key(str(vis_dict["capitulo_activo"]))
            if vis_dict.get("capitulo_activo")
            else None
        )

        hist_raw = data.get("historial_compilacion")
        hist_dict = hist_raw if isinstance(hist_raw, dict) else {}
        project_comp_count = int(hist_dict.get("num_compilaciones", 0) or 0)
        project_last_comp = str(hist_dict.get("ultima_compilacion", "") or "")

        loaded_phases: List[PhaseCompilation] = []
        raw_phases = data.get("fases")

        if isinstance(raw_phases, dict) and raw_phases:
            for p_key_raw, p_data in raw_phases.items():
                if not isinstance(p_data, dict):
                    continue
                p_key = sanitize_section_key(str(p_key_raw))
                p_title = str(
                    p_data.get("titulo")
                    or self.DEFAULT_PHASE_TITLES.get(p_key)
                    or p_key.replace("_", " ").title()
                )
                p_docs = self._parse_section_docs(
                    p_data.get("documentos", {}), base_dir=base_dir, labels=labels
                )

                cap_order = p_data.get("orden_capitulos")
                if isinstance(cap_order, list) and cap_order:
                    p_docs = self._apply_section_order_to_docs(
                        p_docs,
                        [sanitize_section_key(str(c)) for c in cap_order if c]
                    )

                opts = p_data.get("opciones", {})
                p_hist_raw = p_data.get("historial_compilacion")
                p_hist = p_hist_raw if isinstance(p_hist_raw, dict) else {}

                phase_obj = PhaseCompilation(
                    phase_key=p_key,
                    phase_title=p_title,
                    documentos=p_docs,
                    add_section_cover_bookmarks=opts.get("marcadores_seccion", True),
                    add_file_bookmarks=opts.get("marcadores_archivo", True),
                    add_imported_bookmarks=opts.get("marcadores_importados", True),
                    add_section_covers=opts.get("portadas_capitulo", False),
                    add_page_numbers=opts.get("numeracion_paginas", False),
                    pdf_metadata=PdfMetadataConfig.from_dict(opts.get("metadatos")),
                    add_cover_and_toc=bool(opts.get("portada_e_indice", False)),
                )

                predef_for_phase = self.get_predefined_chapters_for_phase(p_key)
                loaded_main = [
                    sanitize_section_key(k)
                    for k in phase_obj.documentos.keys()
                    if sanitize_section_key(k) != self.ATTACHMENTS_SECTION
                ]
                matches_default_cte = (
                    bool(predef_for_phase)
                    and loaded_main == [sanitize_section_key(c) for c in predef_for_phase]
                )
                if "es_personalizada" in p_data:
                    phase_obj.is_custom = bool(p_data["es_personalizada"]) or (not matches_default_cte)
                else:
                    phase_obj.is_custom = not matches_default_cte

                phase_obj.compilation_count = int(p_hist.get("num_compilaciones", 0) or 0)
                phase_obj.last_compilation_date = str(p_hist.get("ultima_compilacion", "") or "")

                self._normalize_order(phase_obj)
                loaded_phases.append(phase_obj)
                if p_key not in chapters_map:
                    main_secs = [k for k in phase_obj.documentos.keys() if k != self.ATTACHMENTS_SECTION]
                    if main_secs:
                        chapters_map[p_key] = main_secs
        else:
            if "documentos" not in data:
                raise ValueError("El archivo seleccionado no contiene 'fases' ni la clave raíz 'documentos'.")
            p_docs = self._parse_section_docs(data["documentos"], base_dir=base_dir, labels=labels)
            opts = data.get("opciones", {})
            active_key = sanitize_section_key(str(data.get("fase_activa", "proyecto_ejecucion"))) or "proyecto_ejecucion"
            p_title = self.DEFAULT_PHASE_TITLES.get(active_key, active_key.replace("_", " ").title())
            phase_obj = PhaseCompilation(
                phase_key=active_key,
                phase_title=p_title,
                documentos=p_docs,
                add_section_cover_bookmarks=opts.get("marcadores_seccion", True),
                add_file_bookmarks=opts.get("marcadores_archivo", True),
                add_imported_bookmarks=opts.get("marcadores_importados", True),
                add_section_covers=opts.get("portadas_capitulo", False),
                add_page_numbers=opts.get("numeracion_paginas", False),
                pdf_metadata=PdfMetadataConfig.from_dict(opts.get("metadatos")),
                add_cover_and_toc=bool(opts.get("portada_e_indice", False)),
            )

            predef_for_phase = self.get_predefined_chapters_for_phase(active_key)
            loaded_main = [
                sanitize_section_key(k)
                for k in phase_obj.documentos.keys()
                if sanitize_section_key(k) != self.ATTACHMENTS_SECTION
            ]
            matches_default_cte = (
                bool(predef_for_phase)
                and loaded_main == [sanitize_section_key(c) for c in predef_for_phase]
            )
            phase_obj.is_custom = not matches_default_cte

            phase_obj.compilation_count = project_comp_count
            phase_obj.last_compilation_date = project_last_comp
            self._normalize_order(phase_obj)
            loaded_phases.append(phase_obj)
            main_secs = [k for k in phase_obj.documentos.keys() if k != self.ATTACHMENTS_SECTION]
            if main_secs and active_key not in chapters_map:
                chapters_map[active_key] = main_secs

        if not loaded_phases:
            raise ValueError("No se encontraron fases válidas en el archivo seleccionado.")

        raw_tab_order = vis_dict.get("orden_pestanas_fases")
        if isinstance(raw_tab_order, list) and raw_tab_order:
            clean_tab_order = [sanitize_section_key(str(k)) for k in raw_tab_order if k]
            p_map = {p.phase_key: p for p in loaded_phases}
            reordered_phases = [p_map[k] for k in clean_tab_order if k in p_map]
            for p in loaded_phases:
                if p not in reordered_phases:
                    reordered_phases.append(p)
            loaded_phases = reordered_phases
        else:
            clean_tab_order = [p.phase_key for p in loaded_phases]

        desired_active = sanitize_section_key(str(data.get("fase_activa", loaded_phases[0].phase_key)))
        valid_keys = {p.phase_key for p in loaded_phases}
        active_phase_key = desired_active if desired_active in valid_keys else loaded_phases[0].phase_key

        bundle = LoadedJsonBundle(
            config_file_path=target,
            project_name=project_name,
            phases=loaded_phases,
            phase_chapters_map=chapters_map,
            section_labels=labels,
            active_phase_key=active_phase_key,
        )
        setattr(bundle, "allow_non_cte_chapters", allow_non_cte)
        setattr(bundle, "copy_structure_on_new_phase", copy_on_new_phase)
        setattr(bundle, "phase_tab_order", clean_tab_order)
        setattr(bundle, "active_chapter_key", active_chapter_key)
        setattr(bundle, "compilation_count", project_comp_count)
        setattr(bundle, "last_compilation_date", project_last_comp)
        return bundle

    def apply_default_metadata_profile(self, metadata: PdfMetadataConfig) -> bool:
        """Aplica metadatos del perfil por defecto si tiene al menos un campo no vacío."""
        if not isinstance(metadata, PdfMetadataConfig) or not metadata.has_any_value():
            return False
        for phase in self.phases:
            phase.pdf_metadata = copy.deepcopy(metadata)
        return True

    def apply_loaded_json_bundle(
        self,
        bundle: LoadedJsonBundle,
        plan: Optional[StructureMigrationPlan] = None,
        non_cte_conversion_callback=None,
        merge_mode: bool = False,
    ) -> None:
        """
        Aplica el bundle JSON cargado en el proyecto activo (reemplazo o fusión),
        respetando la política CTE / NO-CTE, fusionando capítulos duplicados y
        rescatando a 'adjuntos' cualquier documento que no encaje en la estructura.
        """
        self._init_behavior_flags()
        prev_docs = copy.deepcopy(self.get_active_phase().documentos)

        if not merge_mode:
            self.config_file_path = bundle.config_file_path
            self.project_name = bundle.project_name
            self.section_labels = dict(bundle.section_labels)
            self.phase_chapters = {
                k: list(v) for k, v in bundle.phase_chapters_map.items()
            }
            self.phases = [copy.deepcopy(p) for p in bundle.phases]
            self.active_phase_key = bundle.active_phase_key
            self.allow_non_cte_chapters = bool(
                getattr(bundle, "allow_non_cte_chapters", True)
            )
            self.copy_structure_on_new_phase = bool(
                getattr(bundle, "copy_structure_on_new_phase", False)
            )
            self.phase_tab_order = list(
                getattr(
                    bundle,
                    "phase_tab_order",
                    [p.phase_key for p in self.phases],
                )
            )
            self.active_chapter_key = getattr(bundle, "active_chapter_key", None)
            self.compilation_count = int(
                getattr(bundle, "compilation_count", 0) or 0
            )
            self.last_compilation_date = str(
                getattr(bundle, "last_compilation_date", "") or ""
            )
        else:
            for k, v in bundle.section_labels.items():
                if k not in self.section_labels:
                    self.section_labels[k] = v
            for pk, ch_list in bundle.phase_chapters_map.items():
                if pk not in self.phase_chapters:
                    self.phase_chapters[pk] = list(ch_list)

            existing_map = {p.phase_key: p for p in self.phases}
            for incoming_p in bundle.phases:
                if incoming_p.phase_key not in existing_map:
                    new_p = copy.deepcopy(incoming_p)
                    self._normalize_order(new_p)
                    self.phases.append(new_p)
                    existing_map[new_p.phase_key] = new_p
                    if new_p.phase_key not in self.phase_tab_order:
                        self.phase_tab_order.append(new_p.phase_key)
                else:
                    target_p = existing_map[incoming_p.phase_key]
                    for sec_key, items in incoming_p.documentos.items():
                        clean_sec = sanitize_section_key(sec_key)
                        if not clean_sec:
                            continue
                        if clean_sec not in target_p.documentos:
                            adj = target_p.documentos.pop(self.ATTACHMENTS_SECTION, [])
                            target_p.documentos[clean_sec] = []
                            target_p.documentos[self.ATTACHMENTS_SECTION] = adj
                        existing_paths = {
                            str(Path(it.file_path).resolve())
                            for it in target_p.documentos[clean_sec]
                        }
                        for it in items:
                            resolved = str(Path(it.file_path).resolve())
                            if resolved not in existing_paths:
                                target_p.documentos[clean_sec].append(copy.deepcopy(it))
                                existing_paths.add(resolved)
                    self._normalize_order(target_p)

            self.config_file_path = bundle.config_file_path

        bundle_phase_map = {p.phase_key: p for p in bundle.phases}
        for phase in self.phases:
            src_phase = bundle_phase_map.get(phase.phase_key)
            if src_phase is not None and not merge_mode:
                phase.is_custom = bool(
                    getattr(
                        src_phase,
                        "is_custom",
                        phase.phase_key not in self.DEFAULT_PHASE_TITLES,
                    )
                )
                phase.compilation_count = int(
                    getattr(src_phase, "compilation_count", 0) or 0
                )
                phase.last_compilation_date = str(
                    getattr(src_phase, "last_compilation_date", "") or ""
                )

            phase.documentos = self._merge_duplicate_sections_in_docs(
                phase.documentos, self.section_labels
            )
            self._sync_phase_custom_flag_from_structure(phase)

        self.phases = self._get_phases_in_visual_order()

        target_phase = self.get_active_phase()
        if plan is not None:
            has_any_loaded_doc = any(
                len(items) > 0
                for sec, items in target_phase.documentos.items()
                if sec != self.ATTACHMENTS_SECTION
            )
            prev_has_any_doc = any(
                len(items) > 0
                for sec, items in prev_docs.items()
                if sec != self.ATTACHMENTS_SECTION
            )
            if not has_any_loaded_doc and prev_has_any_doc:
                migrated_plan = self.plan_structure_migration_for_docs(
                    prev_docs, plan.target_main_sections
                )
                self.apply_structure_migration(migrated_plan, target_phase)

        prev_adj = prev_docs.get(self.ATTACHMENTS_SECTION, [])
        if not target_phase.documentos.get(self.ATTACHMENTS_SECTION) and prev_adj:
            target_phase.documentos[self.ATTACHMENTS_SECTION] = copy.deepcopy(prev_adj)

        for phase in self.phases:
            self.enforce_non_cte_policy_on_phase(
                phase,
                allow_conversion_callback=non_cte_conversion_callback,
            )
            self._normalize_order(phase)

        LOGGER.info("Configuración aplicada (%d fase(s)).", len(self.phases))
        self.mark_clean()

    def load_from_file(self, path: str) -> None:
        """Carga directa sin diálogo (útil si se invoca programáticamente)."""
        bundle = self.parse_json_bundle(path)
        target_main = [k for k in bundle.phases[0].documentos.keys() if k != self.ATTACHMENTS_SECTION]
        plan = self.plan_structure_migration(target_main)
        self.apply_loaded_json_bundle(bundle, plan)

    def get_summary_stats(self, phase: Optional[PhaseCompilation] = None) -> Tuple[int, int, int, int]:
        """
        Devuelve (archivos_incluidos, total_paginas_compilar, archivos_con_error, archivos_excluidos).
        Solo los archivos .pdf incluidos fuera de 'adjuntos' suman páginas a la compilación.
        """
        docs = phase.documentos if phase is not None else self.documentos
        active_files = 0
        total_pages = 0
        errors = 0
        excluded_files = 0
        for sec, items in docs.items():
            for item in items:
                if not item.exists:
                    errors += 1
                elif not item.included:
                    excluded_files += 1
                else:
                    active_files += 1
                    if sec != self.ATTACHMENTS_SECTION and is_pdf_file(item.file_path):
                        total_pages += item.get_selected_page_count()
        return active_files, total_pages, errors, excluded_files

    def mark_dirty(self) -> None:
        """Marca el proyecto actual como modificado respecto al último guardado/carga."""
        self.is_dirty = True

    def mark_clean(self) -> None:
        """Marca el proyecto actual como limpio (sin cambios pendientes de guardar)."""
        self.is_dirty = False

# ==============================================================================
# 3. MOTOR DE COMPILACIÓN PDF EN SEGUNDO PLANO (pypdf + QThread)
# ==============================================================================

class PDFCompilerWorker(QThread):
    """
    Hilo dedicado para unir los PDFs de compilación, generar portada/índice
    opcionales con hipervínculos, portadas/numeración, incrustar adjuntos y
    construir el índice jerárquico.
    """
    progress_updated = Signal(int, str)
    compilation_finished = Signal(bool, str, int)

    def __init__(self, config: ProjectConfig, output_path: str):
        super().__init__()
        self.config = copy.deepcopy(config)
        self.output_path = output_path

    def _extract_outline_tree(self, reader: PdfReader) -> List[Dict[str, Any]]:
        raw_outline = reader.outline
        if not raw_outline:
            return []

        def _page_index_from_dest(item: Any) -> Optional[int]:
            if isinstance(item, Destination):
                try:
                    idx = reader.get_destination_page_number(item)
                    return idx if idx is not None and idx >= 0 else None
                except Exception:
                    return None
            return None

        def _walk(entries: list) -> List[Dict[str, Any]]:
            nodes: List[Dict[str, Any]] = []
            last_node: Optional[Dict[str, Any]] = None

            for entry in entries:
                if isinstance(entry, list):
                    child_nodes = _walk(entry)
                    if last_node is not None:
                        last_node["children"].extend(child_nodes)
                    else:
                        nodes.extend(child_nodes)
                elif isinstance(entry, Destination):
                    page_idx = _page_index_from_dest(entry)
                    title = str(entry.title or "").strip() or "Marcador"
                    node = {
                        "title": title,
                        "page_0based": page_idx,
                        "children": []
                    }
                    nodes.append(node)
                    last_node = node

            return nodes

        return _walk(raw_outline)

    def _add_imported_nodes(
        self,
        writer: PdfWriter,
        nodes: List[Dict[str, Any]],
        page_map: Dict[int, int],
        parent_outline: Any,
        page_offset: int = 0,
    ) -> None:
        for node in nodes:
            src_p = node.get("page_0based")
            title = node.get("title", "Marcador")
            children = node.get("children", [])

            if src_p is not None and src_p in page_map:
                target_p = page_map[src_p] + page_offset
                created_node = writer.add_outline_item(
                    title=title,
                    page_number=target_p,
                    parent=parent_outline
                )
                if children:
                    self._add_imported_nodes(writer, children, page_map, created_node, page_offset)
            else:
                if children:
                    self._add_imported_nodes(writer, children, page_map, parent_outline, page_offset)

    def _apply_attachment_description(self, writer: PdfWriter, filename: str, description: str) -> None:
        desc_clean = (description or "").strip()
        if not desc_clean:
            return
        try:
            root = writer._root_object
            names = root.get("/Names")
            if not names:
                return
            names_obj = names.get_object()
            ef = names_obj.get("/EmbeddedFiles")
            if not ef:
                return
            ef_obj = ef.get_object()
            arr = ef_obj.get("/Names")
            if not arr:
                return
            arr_obj = arr.get_object()
            for i in range(0, len(arr_obj) - 1, 2):
                entry_name = str(arr_obj[i])
                if entry_name == filename:
                    filespec = arr_obj[i + 1].get_object()
                    filespec[NameObject("/Desc")] = TextStringObject(desc_clean)
                    break
        except Exception as desc_exc:
            LOGGER.debug("No se pudo establecer /Desc para adjunto '%s': %s", filename, desc_exc)

    def _stamp_page_numbers(self, writer: PdfWriter) -> None:
        total = len(writer.pages)
        if total <= 0:
            return
        for idx, page in enumerate(writer.pages, start=1):
            try:
                mbox = page.mediabox
                w_pt = float(mbox.width)
                h_pt = float(mbox.height)
                overlay_reader = build_page_number_overlay_reader(idx, total, w_pt, h_pt)
                if len(overlay_reader.pages) > 0:
                    page.merge_page(overlay_reader.pages[0])
            except Exception as num_exc:
                LOGGER.warning("No se pudo numerar la página %d: %s", idx, num_exc)

    def _build_metadata_dict(self) -> Dict[str, str]:
        meta = self.config.pdf_metadata
        title = meta.title.strip() or f"{self.config.project_name} - {self.config.get_active_phase().phase_title}"
        out: Dict[str, str] = {
            "/Title": title,
            "/Creator": "APC - Architecture Project Compiler (pypdf)",
            "/Producer": "pypdf / PySide6",
        }
        if meta.author.strip():
            out["/Author"] = meta.author.strip()
        if meta.subject.strip():
            out["/Subject"] = meta.subject.strip()
        if meta.keywords.strip():
            out["/Keywords"] = meta.keywords.strip()
        return out

    def _add_internal_link_annotations(
        self,
        writer: PdfWriter,
        link_rects: List[Dict[str, Any]],
        body_offset: int,
        toc_page_offset: int = 0,
        body_height_pt: float = 841.89,
    ) -> Tuple[int, int]:
        """
        Añade anotaciones internas de enlace sobre las páginas del índice ya insertadas
        en `writer`, compensando `toc_page_offset` (portada) en origen y `body_offset`
        (portada + páginas del TOC) en destino.

        Devuelve `(creadas, fallidas)`.
        """
        if not link_rects:
            return (0, 0)

        total_pages = len(writer.pages)
        created = 0
        failed = 0
        self._pending_toc_links: List[Dict[str, Any]] = []

        toc_offset = max(0, int(toc_page_offset))
        dest_offset = max(0, int(body_offset))

        for item in link_rects:
            toc_local_idx = int(item.get("toc_page_0based", 0))
            final_toc_idx = toc_local_idx + toc_offset
            if not (0 <= final_toc_idx < total_pages):
                failed += 1
                continue

            raw_target = item.get("target_page_0based")
            if raw_target is None:
                failed += 1
                continue
            dest_page_idx = int(raw_target) + dest_offset
            if not (0 <= dest_page_idx < total_pages):
                failed += 1
                continue

            toc_page = writer.pages[final_toc_idx]
            mbox = toc_page.mediabox
            off_x = float(mbox.left)
            off_y = float(mbox.bottom)

            if "rect_pdf" in item and len(item["rect_pdf"]) == 4:
                x0, y0, x1, y1 = [float(v) for v in item["rect_pdf"]]
            else:
                rect = item.get("rect_pt") or item.get("rect")
                if not rect or len(rect) != 4:
                    failed += 1
                    continue
                x0, y0, x1, y1 = [float(v) for v in rect]
                if y1 < y0:
                    page_h = float(mbox.height) if float(mbox.height) > 0 else float(body_height_pt)
                    y0, y1 = page_h - y1, page_h - y0

            rect_pdf = (
                min(x0, x1) + off_x,
                min(y0, y1) + off_y,
                max(x0, x1) + off_x,
                max(y0, y1) + off_y,
            )
            if (rect_pdf[2] - rect_pdf[0]) <= 0.5 or (rect_pdf[3] - rect_pdf[1]) <= 0.5:
                failed += 1
                continue

            dest_page_ref = writer.pages[dest_page_idx].indirect_reference
            if dest_page_ref is None:
                self._pending_toc_links.append({
                    "final_toc_idx": final_toc_idx,
                    "dest_page_idx": dest_page_idx,
                    "rect_pdf": rect_pdf,
                    "error": "indirect_reference no disponible",
                })
                failed += 1
                continue

            try:
                link = Link(
                    rect=rect_pdf,
                    border=[0, 0, 0],
                    target_page_index=dest_page_idx,
                )
                writer.add_annotation(page_number=final_toc_idx, annotation=link)
                created += 1
            except Exception as exc:
                failed += 1
                self._pending_toc_links.append({
                    "final_toc_idx": final_toc_idx,
                    "dest_page_idx": dest_page_idx,
                    "rect_pdf": rect_pdf,
                    "error": str(exc),
                })
                LOGGER.warning(
                    "No se pudo crear enlace TOC en pág %s -> %s: %s",
                    final_toc_idx,
                    dest_page_idx,
                    exc,
                )

        return (created, failed)

    def _apply_toc_hyperlinks_postprocess(self, writer: PdfWriter) -> int:
        """
        Reintenta materializar enlaces pendientes en `/Annots` de su página real
        usando destino explícito `[page_ref /XYZ null null null]`.
        """
        pending = getattr(self, "_pending_toc_links", None) or []
        if not pending:
            return 0

        recovered = 0
        remaining: List[Dict[str, Any]] = []
        total_pages = len(writer.pages)

        for entry in pending:
            toc_idx = entry.get("final_toc_idx")
            dest_idx = entry.get("dest_page_idx")
            rect_pdf = entry.get("rect_pdf")

            if (
                toc_idx is None
                or dest_idx is None
                or not rect_pdf
                or not (0 <= toc_idx < total_pages)
                or not (0 <= dest_idx < total_pages)
            ):
                continue

            page = writer.pages[toc_idx]
            dest_ref = writer.pages[dest_idx].indirect_reference
            if dest_ref is None:
                remaining.append(entry)
                continue

            annot_dict = DictionaryObject({
                NameObject("/Type"): NameObject("/Annot"),
                NameObject("/Subtype"): NameObject("/Link"),
                NameObject("/Rect"): ArrayObject([FloatObject(v) for v in rect_pdf]),
                NameObject("/Border"): ArrayObject([FloatObject(0), FloatObject(0), FloatObject(0)]),
                NameObject("/Dest"): ArrayObject([
                    dest_ref,
                    NameObject("/XYZ"),
                    NullObject(),
                    NullObject(),
                    NullObject(),
                ]),
            })
            annot_ref = writer._add_object(annot_dict)

            annots = page.get("/Annots")
            if annots is None:
                page[NameObject("/Annots")] = ArrayObject([annot_ref])
            else:
                annots_obj = annots.get_object()
                annots_obj.append(annot_ref)

            recovered += 1

        self._pending_toc_links = remaining
        return recovered

    def run(self):
        LOGGER.info("Inicio de compilación PDF (pypdf) -> '%s'", self.output_path)
        body_writer = PdfWriter()
        current_page_0based = 0
        section_start_pages: Dict[str, int] = {}
        sections_with_cover: set = set()
        phase_title = self.config.get_active_phase().phase_title
        include_cover_and_toc = bool(getattr(self.config, "add_cover_and_toc", False))

        tasks: List[Tuple[str, DocumentItem]] = []
        for sec, items in self.config.documentos.items():
            if sec == self.config.ATTACHMENTS_SECTION:
                continue
            for item in items:
                if item.included:
                    tasks.append((sec, item))

        if not tasks:
            LOGGER.warning("Compilación abortada: no hay documentos activos en capítulos.")
            self.compilation_finished.emit(False, "No hay documentos activos para compilar.", 0)
            return

        total_steps = len(tasks)
        outline_records: List[Dict[str, Any]] = []
        toc_entries_raw: List[Dict[str, Any]] = []

        try:
            for idx, (section, item) in enumerate(tasks, start=1):
                file_name = Path(item.file_path).name
                sec_label = self.config.get_section_label(section)
                self.progress_updated.emit(
                    int(((idx - 1) / total_steps) * 80),
                    f"Procesando [{phase_title} - {sec_label}]: {file_name}..."
                )

                if not Path(item.file_path).is_file():
                    raise FileNotFoundError(f"Archivo no encontrado:\n{item.file_path}")

                reader = PdfReader(item.file_path)
                if reader.is_encrypted:
                    try:
                        reader.decrypt("")
                    except Exception as dec_exc:
                        raise ValueError(
                            f"El archivo '{file_name}' está cifrado y no se puede leer:\n{dec_exc}"
                        )

                max_p = len(reader.pages)
                if max_p == 0:
                    continue

                page_indices = parse_page_ranges(item.page_range, max_p)
                if not page_indices:
                    continue

                section_bookmark_page_0based = current_page_0based

                if self.config.add_section_covers and section not in sections_with_cover:
                    first_page = reader.pages[page_indices[0]]
                    w_pt = float(first_page.mediabox.width)
                    h_pt = float(first_page.mediabox.height)
                    cover_reader = build_section_cover_pdf_reader(
                        project_name=self.config.project_name,
                        phase_title=phase_title,
                        section_label=sec_label,
                        width_pt=w_pt,
                        height_pt=h_pt,
                    )
                    if len(cover_reader.pages) > 0:
                        body_writer.add_page(cover_reader.pages[0])
                        sections_with_cover.add(section)
                        current_page_0based += 1

                doc_start_page_0based = current_page_0based
                page_map: Dict[int, int] = {}

                for p_idx in page_indices:
                    body_writer.add_page(reader.pages[p_idx])
                    if p_idx not in page_map:
                        page_map[p_idx] = current_page_0based
                    current_page_0based += 1

                if section not in section_start_pages:
                    section_start_pages[section] = section_bookmark_page_0based
                    toc_entries_raw.append({
                        "level": 0,
                        "section": section,
                        "title": sec_label,
                        "target_0based": section_bookmark_page_0based,
                    })

                doc_creates_own_bookmark = (
                    self.config.add_file_bookmarks and item.generate_bookmarks
                )
                doc_title = item.bookmark_title.strip() or Path(item.file_path).stem

                if doc_creates_own_bookmark:
                    toc_entries_raw.append({
                        "level": 1,
                        "section": section,
                        "title": doc_title,
                        "target_0based": doc_start_page_0based,
                    })

                imported_nodes = (
                    self._extract_outline_tree(reader)
                    if self.config.add_imported_bookmarks
                    else []
                )
                outline_records.append({
                    "section": section,
                    "sec_label": sec_label,
                    "sec_page_0based": section_bookmark_page_0based,
                    "doc_creates_own_bookmark": doc_creates_own_bookmark,
                    "doc_title": doc_title,
                    "doc_page_0based": doc_start_page_0based,
                    "imported_nodes": imported_nodes,
                    "page_map": page_map,
                })

            if len(body_writer.pages) == 0:
                raise ValueError("El PDF resultante tiene 0 páginas. Revise los rangos seleccionados.")

            final_writer = PdfWriter()
            cover_offset = 0
            toc_page_offset = 0
            body_offset = 0
            body_height_pt = float(body_writer.pages[0].mediabox.height)
            toc_link_rects: List[Dict[str, Any]] = []

            if include_cover_and_toc:
                self.progress_updated.emit(84, "Generando portada e índice numerado...")
                first_body_page = body_writer.pages[0]
                w_pt = float(first_body_page.mediabox.width)
                h_pt = float(first_body_page.mediabox.height)
                body_height_pt = h_pt
                long_date = format_spanish_long_date()
                cover_reader = build_project_cover_pdf_reader(
                    project_name=self.config.project_name,
                    date_long_str=long_date,
                    width_pt=w_pt,
                    height_pt=h_pt,
                )
                cover_offset = len(cover_reader.pages)  # normalmente 1
                toc_page_offset = cover_offset

                prelim_offset = cover_offset + 1
                prelim_entries = [
                    {
                        "level": e["level"],
                        "title": e["title"],
                        "page_label": str(e["target_0based"] + prelim_offset + 1),
                        "target_page_0based": e["target_0based"],
                    }
                    for e in toc_entries_raw
                ]
                toc_reader, _ = build_toc_pages_pdf_reader(prelim_entries, w_pt, h_pt)
                toc_pages_cnt = len(toc_reader.pages)
                body_offset = cover_offset + toc_pages_cnt

                final_entries = [
                    {
                        "level": e["level"],
                        "title": e["title"],
                        "page_label": str(e["target_0based"] + body_offset + 1),
                        "target_page_0based": e["target_0based"],
                    }
                    for e in toc_entries_raw
                ]
                toc_reader, toc_link_rects = build_toc_pages_pdf_reader(final_entries, w_pt, h_pt)

                if len(toc_reader.pages) != toc_pages_cnt:
                    toc_pages_cnt = len(toc_reader.pages)
                    body_offset = cover_offset + toc_pages_cnt
                    final_entries = [
                        {
                            "level": e["level"],
                            "title": e["title"],
                            "page_label": str(e["target_0based"] + body_offset + 1),
                            "target_page_0based": e["target_0based"],
                        }
                        for e in toc_entries_raw
                    ]
                    toc_reader, toc_link_rects = build_toc_pages_pdf_reader(final_entries, w_pt, h_pt)

                for cp in cover_reader.pages:
                    final_writer.add_page(cp)
                for tp in toc_reader.pages:
                    final_writer.add_page(tp)

            for bp in body_writer.pages:
                final_writer.add_page(bp)

            section_outlines: Dict[str, Any] = {}
            for rec in outline_records:
                sec = rec["section"]
                sec_outline = None
                if self.config.add_section_cover_bookmarks:
                    if sec not in section_outlines:
                        section_outlines[sec] = final_writer.add_outline_item(
                            title=rec["sec_label"],
                            page_number=rec["sec_page_0based"] + body_offset,
                        )
                    sec_outline = section_outlines[sec]

                if rec["doc_creates_own_bookmark"]:
                    effective_parent = final_writer.add_outline_item(
                        title=rec["doc_title"],
                        page_number=rec["doc_page_0based"] + body_offset,
                        parent=sec_outline,
                    )
                else:
                    effective_parent = sec_outline

                if rec["imported_nodes"]:
                    self._add_imported_nodes(
                        writer=final_writer,
                        nodes=rec["imported_nodes"],
                        page_map=rec["page_map"],
                        parent_outline=effective_parent,
                        page_offset=body_offset,
                    )

            adj_items = self.config.documentos.get(self.config.ATTACHMENTS_SECTION, [])
            for adj in adj_items:
                if not adj.included:
                    continue
                adj_path = Path(adj.file_path)
                if not adj_path.is_file():
                    raise FileNotFoundError(f"Adjunto no encontrado:\n{adj.file_path}")
                try:
                    raw_bytes = adj_path.read_bytes()
                    final_writer.add_attachment(adj_path.name, raw_bytes)
                    self._apply_attachment_description(final_writer, adj_path.name, adj.description)
                except Exception as att_exc:
                    LOGGER.warning("No se pudo adjuntar '%s' al PDF: %s", adj_path.name, att_exc)

            self.progress_updated.emit(95, "Escribiendo metadatos y guardando PDF...")
            final_writer.add_metadata(self._build_metadata_dict())

            if self.config.add_page_numbers:
                self.progress_updated.emit(90, "Numerando páginas del PDF...")
                self._stamp_page_numbers(final_writer)

            if include_cover_and_toc and toc_link_rects:
                created, failed = self._add_internal_link_annotations(
                    writer=final_writer,
                    link_rects=toc_link_rects,
                    body_offset=body_offset,
                    toc_page_offset=toc_page_offset,
                    body_height_pt=body_height_pt,
                )
                recovered = self._apply_toc_hyperlinks_postprocess(final_writer)
                LOGGER.info(
                    "Enlaces TOC: %d creados, %d pendientes iniciales, %d recuperados.",
                    created,
                    failed,
                    recovered,
                )

            total_compiled_pages = len(final_writer.pages)

            with open(self.output_path, "wb") as out_f:
                final_writer.write(out_f)

            final_writer.close()
            body_writer.close()

            LOGGER.info(
                "Compilación completada con éxito: %d páginas en '%s'",
                total_compiled_pages,
                self.output_path,
            )
            self.progress_updated.emit(100, "Compilación completada.")
            self.compilation_finished.emit(True, self.output_path, total_compiled_pages)

        except Exception as exc:
            LOGGER.error("Error durante la compilación PDF:\n%s", traceback.format_exc())
            for w in (final_writer if "final_writer" in locals() else None, body_writer):
                try:
                    if w is not None:
                        w.close()
                except Exception:
                    pass
            self.compilation_finished.emit(False, str(exc), 0)


# ==============================================================================
# 4. IMPLEMENTACIÓN MULTIPLATAFORMA DE CONFIGURACIÓN DE USUARIO
# ==============================================================================

class UserConfigManager:
    """Gestiona carpeta y archivos JSON de configuración de usuario en Windows, macOS y Linux."""

    CONFIG_FILENAME = "croar.config"  # También, archivo JSON
    RECENTS_FILENAME = "croar-recents.json"
    METADATA_FILENAME = "croar-metadata.json"
    MAX_RECENTS = 10

    def __init__(self, app_dir_name: str = "CROAR") -> None:
        self.app_dir_name = app_dir_name
        self.config_dir = self._resolve_config_dir()
        self.config_path = self.config_dir / self.CONFIG_FILENAME
        self.recents_path = self.config_dir / self.RECENTS_FILENAME
        self.metadata_path = self.config_dir / self.METADATA_FILENAME

    def _resolve_config_dir(self) -> Path:
        return resolve_user_config_dir(self.app_dir_name)

    def default_app_config(self) -> Dict[str, Any]:
        return {
            "version": 1,
            "interfaz": {
                "tema": "sistema",
                "mostrar_barra_estado": True,
                "mostrar_barra_principal": False,  # TODO: cambiar en producción
            },
            "comportamiento": {
                "permitir_capitulos_no_cte": True,
                "traer_estructura_al_crear_fase": False,
                "heredar_metadatos_fase_actual": False,
                "confirmar_eliminar_capitulo": True,
                "activar_log": False,
            },
            "compilacion": {
                "marcadores_seccion": True,
                "marcadores_archivo": True,
                "marcadores_importados": True,
                "portada_e_indice": False,
                "portadas_capitulo": False,
                "numeracion_paginas": False,
            },
        }

    def default_recents_data(self) -> Dict[str, Any]:
        return {
            "version": 1,
            "recientes": [],
        }

    def default_metadata_data(self) -> Dict[str, Any]:
        return {
            "version": 1,
            "perfil_activo": "Por defecto",
            "perfiles": {
                "Por defecto": {
                    "titulo": "",
                    "autor": "",
                    "asunto": "",
                    "palabras_clave": "",
                    "creador": "CROAR",
                    "productor": "CROAR",
                }
            },
        }

    def ensure_initialized(self) -> None:
        """Crea la carpeta de configuración y los archivos JSON por defecto si no existen."""
        self.config_dir.mkdir(parents=True, exist_ok=True)

        if not self.config_path.exists():
            self._write_json(self.config_path, self.default_app_config())

        if not self.recents_path.exists():
            self._write_json(self.recents_path, self.default_recents_data())

        if not self.metadata_path.exists():
            self._write_json(self.metadata_path, self.default_metadata_data())

    def _write_json(self, target: Path, payload: Dict[str, Any]) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_suffix(target.suffix + ".tmp")
        with tmp_path.open("w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        tmp_path.replace(target)

    def _read_json(self, target: Path, fallback: Dict[str, Any]) -> Dict[str, Any]:
        self.ensure_initialized()
        if not target.exists():
            return dict(fallback)
        try:
            with target.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else dict(fallback)
        except Exception:
            return dict(fallback)

    # --- croar.config ---

    def load_app_config(self) -> Dict[str, Any]:
        defaults = self.default_app_config()
        data = self._read_json(self.config_path, defaults)

        cleaned: Dict[str, Any] = {}
        if isinstance(defaults, dict):
            for key, default_val in defaults.items():
                if isinstance(default_val, dict):
                    loaded_val = data.get(key) if isinstance(data, dict) else {}
                    merged = dict(default_val)
                    if isinstance(loaded_val, dict):
                        merged.update(loaded_val)
                    cleaned[key] = merged
                else:
                    if isinstance(data, dict) and key in data:
                        cleaned[key] = data[key]
                    else:
                        cleaned[key] = default_val

        if isinstance(data, dict):
            for key, val in data.items():
                if key not in cleaned:
                    cleaned[key] = dict(val) if isinstance(val, dict) else val

        return cleaned

    def save_app_config(self, config_data: Dict[str, Any]) -> None:
        self.ensure_initialized()
        self._write_json(self.config_path, config_data)

    # --- croar-recents.json ---

    def get_recent_files(self) -> List[str]:
        data = self._read_json(self.recents_path, self.default_recents_data())
        raw_list = data.get("recientes", [])
        if not isinstance(raw_list, list):
            return []
        cleaned: List[str] = []
        for item in raw_list:
            if isinstance(item, str) and item.strip():
                norm = os.path.abspath(item.strip())
                if norm not in cleaned:
                    cleaned.append(norm)
        return cleaned[: self.MAX_RECENTS]

    def add_recent_file(self, file_path: str) -> List[str]:
        if not file_path or not str(file_path).strip():
            return self.get_recent_files()
        norm = os.path.abspath(str(file_path).strip())
        recents = [p for p in self.get_recent_files() if os.path.abspath(p) != norm]
        recents.insert(0, norm)
        recents = recents[: self.MAX_RECENTS]
        self._write_json(
            self.recents_path,
            {"version": 1, "recientes": recents},
        )
        return recents

    # --- croar-metadata.json (agrupados por perfil) ---

    def load_metadata_store(self) -> Dict[str, Any]:
        data = self._read_json(self.metadata_path, self.default_metadata_data())
        profiles = data.get("perfiles")
        if not isinstance(profiles, dict) or not profiles:
            profiles = dict(self.default_metadata_data()["perfiles"])
        active = data.get("perfil_activo")
        if not isinstance(active, str) or active not in profiles:
            active = next(iter(profiles.keys()))
        return {
            "version": 1,
            "perfil_activo": active,
            "perfiles": profiles,
        }

    def get_metadata_profiles(self) -> List[str]:
        store = self.load_metadata_store()
        return list(store["perfiles"].keys())

    def get_active_metadata_profile(self) -> str:
        return self.load_metadata_store()["perfil_activo"]

    def set_active_metadata_profile(self, profile_name: str) -> Dict[str, Any]:
        store = self.load_metadata_store()
        if profile_name in store["perfiles"]:
            store["perfil_activo"] = profile_name
            self._write_json(self.metadata_path, store)
        return self.get_profile_metadata(profile_name)

    def get_profile_metadata(self, profile_name: Optional[str] = None) -> Dict[str, str]:
        store = self.load_metadata_store()
        target_profile = profile_name or store["perfil_activo"]
        raw = store["perfiles"].get(target_profile, {})
        base = {
            "titulo": "",
            "autor": "",
            "asunto": "",
            "palabras_clave": "",
            "creador": "CROAR",
            "productor": "CROAR",
        }
        if isinstance(raw, dict):
            for k in base:
                if raw.get(k) is not None:
                    base[k] = str(raw[k])
        return base

    def save_profile_metadata(
        self,
        metadata: Dict[str, str],
        profile_name: Optional[str] = None,
        set_as_active: bool = True,
    ) -> str:
        store = self.load_metadata_store()
        name = (profile_name or store["perfil_activo"] or "Por defecto").strip() or "Por defecto"
        clean_meta = {
            "titulo": str(metadata.get("titulo", "") or ""),
            "autor": str(metadata.get("autor", "") or ""),
            "asunto": str(metadata.get("asunto", "") or ""),
            "palabras_clave": str(metadata.get("palabras_clave", "") or ""),
            "creador": str(metadata.get("creador", "CROAR") or "CROAR"),
            "productor": str(metadata.get("productor", "CROAR") or "CROAR"),
        }
        store["perfiles"][name] = clean_meta
        if set_as_active:
            store["perfil_activo"] = name
        self._write_json(self.metadata_path, store)
        return name

    # --- Abrir carpeta en el explorador ---

    def open_config_folder(self) -> bool:
        """Crea la carpeta si no existe y la abre en el explorador del sistema."""
        self.ensure_initialized()
        if not self.config_dir.exists():
            return False

        if QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.config_dir))):
            return True

        try:
            if sys.platform.startswith("win"):
                os.startfile(str(self.config_dir))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.run(["open", str(self.config_dir)], check=False)
            else:
                subprocess.run(["xdg-open", str(self.config_dir)], check=False)
            return True
        except Exception:
            return False

    def remove_recent_file(self, file_path: str) -> List[str]:
        """Elimina una ruta de la lista de proyectos recientes y guarda croar-recents.json."""
        if not file_path or not str(file_path).strip():
            return self.get_recent_files()
        target_norm = os.path.abspath(str(file_path).strip())
        updated = [
            p for p in self.get_recent_files()
            if os.path.abspath(p) != target_norm
        ]
        self._write_json(
            self.recents_path,
            {"version": 1, "recientes": updated},
        )
        return updated


# ==============================================================================
# 5. WIDGETS PERSONALIZADOS Y DIÁLOGOS
# ==============================================================================

class MetadataDialog(QDialog):
    """Diálogo para configurar los metadatos del PDF compilado con perfiles por defecto."""

    def __init__(
        self,
        metadata: PdfMetadataConfig,
        default_title: str,
        parent=None,
        user_config: Optional[UserConfigManager] = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Metadatos del PDF")
        self.resize(490, 275)

        self.user_config = user_config or (
            getattr(parent, "user_config", None)
            if parent is not None
            else UserConfigManager(app_dir_name="CROAR")
        )
        self.user_config.ensure_initialized()

        layout = QVBoxLayout(self)

        profile_row = QHBoxLayout()
        profile_row.addWidget(QLabel("Perfil:"))
        self.cmb_profile = QComboBox(self)
        self.cmb_profile.currentTextChanged.connect(self._on_profile_changed)
        profile_row.addWidget(self.cmb_profile, stretch=1)
        layout.addLayout(profile_row)

        form = QFormLayout()

        self.txt_title = QLineEdit(metadata.title)
        self.txt_title.setPlaceholderText(f"Por defecto: {default_title}")

        self.txt_author = QLineEdit(metadata.author)
        self.txt_author.setPlaceholderText("Autor o estudio de arquitectura")

        self.txt_subject = QLineEdit(metadata.subject)
        self.txt_subject.setPlaceholderText("Asunto o descripción del proyecto")

        self.txt_keywords = QLineEdit(metadata.keywords)
        self.txt_keywords.setPlaceholderText("Palabras clave separadas por comas")

        form.addRow("Título:", self.txt_title)
        form.addRow("Autor:", self.txt_author)
        form.addRow("Asunto:", self.txt_subject)
        form.addRow("Palabras clave:", self.txt_keywords)
        layout.addLayout(form)

        bottom_layout = QHBoxLayout()

        self.btn_defaults = QPushButton("Por defecto", self)
        defaults_menu = QMenu(self)

        act_load = defaults_menu.addAction("Cargar metadatos por defecto")
        act_load.triggered.connect(self._load_default_metadata)

        act_save = defaults_menu.addAction("Guardar en metadatos por defecto")
        act_save.triggered.connect(self._save_default_metadata)

        act_save_profile = defaults_menu.addAction("Guardar como nuevo perfil...")
        act_save_profile.triggered.connect(self._save_as_new_profile)

        defaults_menu.addSeparator()

        act_apply_profile = defaults_menu.addAction("Aplicar perfil seleccionado a los campos")
        act_apply_profile.triggered.connect(self._load_default_metadata)

        self.btn_defaults.setMenu(defaults_menu)
        bottom_layout.addWidget(self.btn_defaults)
        bottom_layout.addStretch(1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        bottom_layout.addWidget(buttons)

        layout.addLayout(bottom_layout)

        self._initialize_form_values(metadata)

    def _initialize_form_values(self, current_metadata: PdfMetadataConfig) -> None:
        self._reload_profiles()
        if current_metadata.has_any_value():
            self._apply_fields({
                "titulo": current_metadata.title,
                "autor": current_metadata.author,
                "asunto": current_metadata.subject,
                "palabras_clave": current_metadata.keywords,
            })
            return

        profile_name = self.cmb_profile.currentText().strip() or "Por defecto"
        prof_meta = self.user_config.get_profile_metadata(profile_name)
        if any(
            bool((prof_meta.get(k) or "").strip())
            for k in ("titulo", "autor", "asunto", "palabras_clave")
        ):
            self._apply_fields(prof_meta)

    def _reload_profiles(self, selected_profile: Optional[str] = None) -> None:
        profiles = self.user_config.get_metadata_profiles()
        active = selected_profile or self.user_config.get_active_metadata_profile()

        self.cmb_profile.blockSignals(True)
        self.cmb_profile.clear()
        self.cmb_profile.addItems(profiles)
        if active in profiles:
            self.cmb_profile.setCurrentText(active)
        self.cmb_profile.blockSignals(False)

    def _collect_fields(self) -> Dict[str, str]:
        return {
            "titulo": self.txt_title.text().strip(),
            "autor": self.txt_author.text().strip(),
            "asunto": self.txt_subject.text().strip(),
            "palabras_clave": self.txt_keywords.text().strip(),
        }

    def _apply_fields(self, data: Dict[str, str]) -> None:
        self.txt_title.setText(data.get("titulo", ""))
        self.txt_author.setText(data.get("autor", ""))
        self.txt_subject.setText(data.get("asunto", ""))
        self.txt_keywords.setText(data.get("palabras_clave", ""))

    def _on_profile_changed(self, profile_name: str) -> None:
        if not profile_name:
            return
        self.user_config.set_active_metadata_profile(profile_name)
        meta = self.user_config.get_profile_metadata(profile_name)
        self._apply_fields(meta)

    def _load_default_metadata(self) -> None:
        profile_name = self.cmb_profile.currentText().strip() or "Por defecto"
        meta = self.user_config.get_profile_metadata(profile_name)
        self._apply_fields(meta)

    def _save_default_metadata(self) -> None:
        profile_name = self.cmb_profile.currentText().strip() or "Por defecto"
        saved = self.user_config.save_profile_metadata(
            self._collect_fields(),
            profile_name=profile_name,
            set_as_active=True,
        )
        self._reload_profiles(selected_profile=saved)
        QMessageBox.information(
            self,
            "Metadatos guardados",
            f"Metadatos por defecto guardados en el perfil '{saved}'.",
        )

    def _save_as_new_profile(self) -> None:
        name, ok = QInputDialog.getText(
            self,
            "Nuevo perfil de metadatos",
            "Nombre del perfil:",
            QLineEdit.EchoMode.Normal,
        )
        if not ok or not name.strip():
            return
        saved = self.user_config.save_profile_metadata(
            self._collect_fields(),
            profile_name=name.strip(),
            set_as_active=True,
        )
        self._reload_profiles(selected_profile=saved)
        QMessageBox.information(
            self,
            "Perfil creado",
            f"Metadatos guardados en el nuevo perfil '{saved}'.",
        )

    def get_metadata(self) -> PdfMetadataConfig:
        return PdfMetadataConfig(
            title=self.txt_title.text().strip(),
            author=self.txt_author.text().strip(),
            subject=self.txt_subject.text().strip(),
            keywords=self.txt_keywords.text().strip(),
        )


class PhaseChaptersDialog(QDialog):
    """
    Ventana auxiliar para asignar y ordenar los capítulos mínimos (u otros nuevos)
    a cada una de las fases del proyecto, respetando la política CTE / NO-CTE.
    """

    def __init__(
        self,
        config: "ProjectConfig",
        current_phase_key: str,
        convert_to_non_cte_callback: Optional[Callable[[str], bool]] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.config = config
        self.convert_to_non_cte_callback = convert_to_non_cte_callback
        self._converted_phases: set[str] = set()

        self.setWindowTitle("Capítulos mínimos por fase")
        self.resize(560, 460)

        # Copia de trabajo de capítulos por fase y etiquetas
        self._working_chapters: Dict[str, List[str]] = {
            sanitize_section_key(k): [
                sanitize_section_key(c)
                for c in v
                if sanitize_section_key(c) and sanitize_section_key(c) != self.config.ATTACHMENTS_SECTION
            ]
            for k, v in config.phase_chapters.items()
        }
        for phase in config.phases:
            pk = sanitize_section_key(phase.phase_key)
            if pk not in self._working_chapters or not self._working_chapters[pk]:
                self._working_chapters[pk] = list(
                    config.get_phase_minimum_chapters(pk)
                )
        self._working_labels: Dict[str, str] = dict(config.section_labels)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        lbl_info = QLabel(
            "Seleccione una fase para definir o reordenar sus capítulos. "
            "Los capítulos marcados como [Mínimo] no pueden eliminarse dentro de esa fase."
        )
        lbl_info.setWordWrap(True)
        lbl_info.setStyleSheet("color: #94a3b8; font-size: 12px;")
        layout.addWidget(lbl_info)

        phase_row = QHBoxLayout()
        phase_row.addWidget(QLabel("Fase:"))
        self.combo_phase = QComboBox()
        phase_items: List[Tuple[str, str]] = []
        seen_keys: set[str] = set()
        for p in config.phases:
            pk = sanitize_section_key(p.phase_key)
            phase_items.append((pk, p.phase_title))
            seen_keys.add(pk)
        for pk in self._working_chapters.keys():
            if pk not in seen_keys:
                title = config.DEFAULT_PHASE_TITLES.get(pk, pk.replace("_", " ").title())
                phase_items.append((pk, title))
                seen_keys.add(pk)

        target_pk = sanitize_section_key(current_phase_key)
        selected_idx = 0
        for idx, (pk, ptitle) in enumerate(phase_items):
            self.combo_phase.addItem(f"{ptitle} ({pk})", pk)
            if pk == target_pk:
                selected_idx = idx
        self.combo_phase.setCurrentIndex(selected_idx)
        self.combo_phase.currentIndexChanged.connect(self._on_phase_changed)
        phase_row.addWidget(self.combo_phase, stretch=1)
        layout.addLayout(phase_row)

        self.list_chapters = QListWidget()
        self.list_chapters.setObjectName("PhaseChapterList")
        self.list_chapters.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list_chapters.setStyleSheet("""
            QListWidget#PhaseChapterList {
                background-color: #1b1e24;
                border: 1px solid #3b4252;
                border-radius: 6px;
                padding: 4px;
                outline: none;
            }
            QListWidget#PhaseChapterList::item {
                background-color: #222630;
                color: #cbd5e1;
                border: 1px solid #475569;
                border-radius: 5px;
                padding: 7px 10px;
                margin: 2px 0px;
            }
            QListWidget#PhaseChapterList::item:hover:!selected {
                background-color: #292e3b;
                border-color: #64748b;
                color: #f1f5f9;
            }
            QListWidget#PhaseChapterList::item:selected,
            QListWidget#PhaseChapterList::item:selected:active,
            QListWidget#PhaseChapterList::item:selected:!active {
                background-color: #1d4ed8;
                color: #ffffff;
                border: 1px solid #60a5fa;
                font-weight: 600;
            }
        """)
        layout.addWidget(self.list_chapters, stretch=1)

        add_row = QHBoxLayout()
        self.txt_new_chapter = QLineEdit()
        self.txt_new_chapter.setPlaceholderText("Nuevo capítulo (ej. seguridad_salud o mediciones)...")
        self.txt_new_chapter.returnPressed.connect(self._on_add_chapter)
        btn_add = QPushButton("+ Añadir capítulo")
        btn_add.clicked.connect(self._on_add_chapter)
        add_row.addWidget(self.txt_new_chapter, stretch=1)
        add_row.addWidget(btn_add)
        layout.addLayout(add_row)

        ops_row = QHBoxLayout()
        btn_up = QPushButton("▲ Subir")
        btn_up.clicked.connect(lambda: self._move_chapter(-1))
        btn_down = QPushButton("▼ Bajar")
        btn_down.clicked.connect(lambda: self._move_chapter(1))
        btn_rename = QPushButton("✏️ Renombrar")
        btn_rename.clicked.connect(self._on_rename_chapter)
        btn_remove = QPushButton("🗑️ Quitar seleccionado")
        btn_remove.clicked.connect(self._on_remove_chapter)
        btn_reset_phase = QPushButton("↺ Mínimos por defecto de fase")
        btn_reset_phase.clicked.connect(self._on_reset_phase_defaults)

        ops_row.addWidget(btn_up)
        ops_row.addWidget(btn_down)
        ops_row.addWidget(btn_rename)
        ops_row.addWidget(btn_remove)
        ops_row.addStretch()
        ops_row.addWidget(btn_reset_phase)
        layout.addLayout(ops_row)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._current_key: str = ""
        self._reload_chapter_list()

    def _get_selected_phase_key(self) -> str:
        data = self.combo_phase.currentData()
        return sanitize_section_key(str(data)) if data else "proyecto_basico"

    def _get_selected_phase_title(self) -> str:
        text = self.combo_phase.currentText().strip()
        if " (" in text and text.endswith(")"):
            return text.rsplit(" (", 1)[0].strip()
        return text or self.config.DEFAULT_PHASE_TITLES.get(
            self._current_key, self._current_key.replace("_", " ").title()
        )

    def _reload_chapter_list(self) -> None:
        self._current_key = self._get_selected_phase_key()
        self.list_chapters.clear()
        chapters = self._working_chapters.setdefault(self._current_key, [])
        base_min = set(self.config.DEFAULT_PHASE_CHAPTERS.get(self._current_key, []))

        for ch in chapters:
            clean_ch = sanitize_section_key(ch)
            label = (
                self._working_labels.get(clean_ch)
                or self.config.DEFAULT_SECTION_LABELS.get(clean_ch)
                or clean_ch.replace("_", " ").upper()
            )
            tag = "  [Mínimo]" if clean_ch in base_min else ""
            item = QListWidgetItem(f"{label}  ({clean_ch}){tag}")
            item.setData(Qt.ItemDataRole.UserRole, clean_ch)
            self.list_chapters.addItem(item)

        if self.list_chapters.count() > 0:
            self.list_chapters.setCurrentRow(0)

    def _on_phase_changed(self, _index: int) -> None:
        self._reload_chapter_list()

    def _is_chapter_allowed_under_policy(self, key: str, raw_label: str) -> bool:
        """
        Devuelve True si el capítulo puede añadirse/renombrarse con la política actual.
        Si `allow_non_cte_chapters` es False y el capítulo no pertenece a los predefinidos
        de la fase seleccionada, permite convertir la fase a NO-CTE o cancelar la operación.
        """
        clean_key = sanitize_section_key(key)
        if not clean_key or clean_key == self.config.ATTACHMENTS_SECTION:
            return False

        if bool(getattr(self.config, "allow_non_cte_chapters", True)):
            return True

        predef = self.config.get_predefined_chapters_for_phase(self._current_key) or []
        allowed_keys = {sanitize_section_key(c) for c in predef}
        if allowed_keys and clean_key in allowed_keys:
            return True

        phase_title = self._get_selected_phase_title()
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Warning)
        msg.setWindowTitle("Capítulo NO-CTE no permitido")
        msg.setText(
            f"El capítulo '{raw_label.strip()}' no forma parte de la estructura CTE "
            f"definida para '{phase_title}', y la opción 'Permitir capítulos no-CTE' "
            "está desactivada.\n\n"
            "¿Desea convertir la fase a NO-CTE para permitir este capítulo o cancelar la operación?"
        )
        btn_convert = msg.addButton("Convertir fase a NO-CTE", QMessageBox.ButtonRole.AcceptRole)
        btn_reject = msg.addButton("Bloquear / Cancelar", QMessageBox.ButtonRole.RejectRole)
        msg.setDefaultButton(btn_reject)
        msg.exec()

        if msg.clickedButton() == btn_convert:
            self._converted_phases.add(self._current_key)
            if callable(self.convert_to_non_cte_callback):
                self.convert_to_non_cte_callback(self._current_key)
            return True

        return False

    def _on_add_chapter(self) -> None:
        raw = " ".join(self.txt_new_chapter.text().strip().split())
        if not raw:
            return
        key = sanitize_section_key(raw)
        if not key or key == self.config.ATTACHMENTS_SECTION:
            QMessageBox.warning(self, "Aviso", "Nombre de capítulo no válido o reservado.")
            return

        chapters = self._working_chapters.setdefault(self._current_key, [])
        if any(sanitize_section_key(c) == key for c in chapters):
            QMessageBox.information(self, "Aviso", "Ese capítulo ya está asignado a esta fase.")
            return

        if not self._is_chapter_allowed_under_policy(key, raw):
            return

        chapters.append(key)
        self._working_labels[key] = raw.upper()
        # Crear un nuevo capítulo pasa la fase a NO-CTE
        self._converted_phases.add(self._current_key)
        if callable(self.convert_to_non_cte_callback):
            self.convert_to_non_cte_callback(self._current_key)
        self.txt_new_chapter.clear()
        self._reload_chapter_list()
        self.list_chapters.setCurrentRow(len(chapters) - 1)

    def _on_rename_chapter(self) -> None:
        row = self.list_chapters.currentRow()
        chapters = self._working_chapters.get(self._current_key, [])
        if not (0 <= row < len(chapters)):
            return

        old_key = sanitize_section_key(chapters[row])
        old_label = (
            self._working_labels.get(old_key)
            or self.config.DEFAULT_SECTION_LABELS.get(old_key)
            or old_key.replace("_", " ").upper()
        )

        new_label, ok = QInputDialog.getText(
            self,
            "Renombrar capítulo",
            "Nuevo nombre del capítulo:",
            text=old_label,
        )
        if not ok:
            return

        clean_label = " ".join(new_label.strip().split())
        if not clean_label:
            return

        target_key = sanitize_section_key(clean_label)
        if not target_key or target_key == self.config.ATTACHMENTS_SECTION:
            QMessageBox.warning(self, "Aviso", "Nombre de capítulo no válido o reservado.")
            return

        if any(idx != row and sanitize_section_key(c) == target_key for idx, c in enumerate(chapters)):
            QMessageBox.information(self, "Aviso", "Ya existe un capítulo con ese nombre en esta fase.")
            return

        if not self._is_chapter_allowed_under_policy(target_key, clean_label):
            return

        chapters[row] = target_key
        self._working_labels[target_key] = clean_label.upper()
        # Renombrar un capítulo (incluso si es por defecto) pasa la fase a NO-CTE
        if target_key != old_key:
            self._converted_phases.add(self._current_key)
            if callable(self.convert_to_non_cte_callback):
                self.convert_to_non_cte_callback(self._current_key)
        self._reload_chapter_list()
        self.list_chapters.setCurrentRow(row)

    def _move_chapter(self, delta: int) -> None:
        row = self.list_chapters.currentRow()
        chapters = self._working_chapters.get(self._current_key, [])
        new_row = row + delta
        if 0 <= row < len(chapters) and 0 <= new_row < len(chapters):
            ch = chapters.pop(row)
            chapters.insert(new_row, ch)
            # Cambiar el orden de capítulos pasa la fase a NO-CTE
            self._converted_phases.add(self._current_key)
            if callable(self.convert_to_non_cte_callback):
                self.convert_to_non_cte_callback(self._current_key)
            self._reload_chapter_list()
            self.list_chapters.setCurrentRow(new_row)

    def _on_remove_chapter(self) -> None:
        row = self.list_chapters.currentRow()
        chapters = self._working_chapters.get(self._current_key, [])
        if not (0 <= row < len(chapters)):
            return
        ch = sanitize_section_key(chapters[row])
        base_min = set(self.config.DEFAULT_PHASE_CHAPTERS.get(self._current_key, []))
        if ch in base_min:
            QMessageBox.information(
                self,
                "Capítulo mínimo",
                f"'{ch}' es un capítulo mínimo por defecto de esta fase y no puede eliminarse."
            )
            return
        if len(chapters) <= 1:
            QMessageBox.warning(self, "Aviso", "Cada fase debe conservar al menos un capítulo.")
            return
        chapters.pop(row)
        self._reload_chapter_list()
        if len(chapters) > 0:
            self.list_chapters.setCurrentRow(min(row, len(chapters) - 1))

    def _on_reset_phase_defaults(self) -> None:
        defaults = self.config.DEFAULT_PHASE_CHAPTERS.get(
            self._current_key, ["memoria", "planos"]
        )
        self._working_chapters[self._current_key] = list(defaults)
        self._reload_chapter_list()

    def get_result(self) -> Tuple[Dict[str, List[str]], Dict[str, str], set[str]]:
        cleaned: Dict[str, List[str]] = {}
        for pk, ch_list in self._working_chapters.items():
            clean_pk = sanitize_section_key(pk)
            valid: List[str] = []
            for c in ch_list:
                ck = sanitize_section_key(c)
                if ck and ck != self.config.ATTACHMENTS_SECTION and ck not in valid:
                    valid.append(ck)
            cleaned[clean_pk] = valid if valid else ["memoria", "planos"]
        return cleaned, dict(self._working_labels), set(self._converted_phases)


class PhaseTabBar(QTabBar):
    """
    Barra de pestañas de fases con una pestaña '+' fija al final para añadir fases,
    reordenación por arrastre sin perder el foco y apertura del menú con clic izquierdo o derecho.
    """
    add_phase_requested = Signal(QPoint)
    phase_selected = Signal(str)
    close_phase_requested = Signal(str)
    tabBarDoubleClicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setExpanding(False)
        self.setMovable(True)
        self.setTabsClosable(True)
        self._plus_index: int = -1
        self._last_valid_index: int = 0
        self._adjusting_plus: bool = False

        self.currentChanged.connect(self._on_current_changed)
        self.tabCloseRequested.connect(self._on_tab_close_requested)
        self.tabMoved.connect(self._on_tab_moved)

    def _find_plus_index(self) -> int:
        for idx in range(self.count()):
            if self.tabData(idx) == "__ADD_PHASE__":
                self._plus_index = idx
                return idx
        self._plus_index = -1
        return -1

    def _ensure_plus_at_end(self) -> None:
        if self._adjusting_plus:
            return
        plus_idx = self._find_plus_index()
        last_idx = self.count() - 1
        if plus_idx != -1 and plus_idx != last_idx:
            self._adjusting_plus = True
            self.blockSignals(True)
            self.moveTab(plus_idx, last_idx)
            self._plus_index = last_idx
            self.blockSignals(False)
            self._adjusting_plus = False

    def _restore_valid_selection(self) -> None:
        plus_idx = self._find_plus_index()
        if self.currentIndex() == plus_idx or self.currentIndex() < 0:
            target = min(max(0, self._last_valid_index), max(0, self.count() - 2))
            if target != plus_idx and 0 <= target < self.count():
                self.blockSignals(True)
                self.setCurrentIndex(target)
                self.blockSignals(False)

    def rebuild_tabs(self, phases: List[PhaseCompilation], active_phase_key: str) -> None:
        self._adjusting_plus = True
        self.blockSignals(True)
        while self.count() > 0:
            self.removeTab(0)

        active_tab_idx = 0
        for idx, phase in enumerate(phases):
            self.addTab(phase.phase_title)
            self.setTabData(idx, phase.phase_key)
            if phase.phase_key == active_phase_key:
                active_tab_idx = idx
            if len(phases) <= 1:
                self.setTabButton(idx, QTabBar.ButtonPosition.RightSide, None)

        plus_idx = self.addTab("+")
        self._plus_index = plus_idx
        self.setTabData(plus_idx, "__ADD_PHASE__")
        self.setTabToolTip(plus_idx, "Añadir nueva fase documental...")
        self.setTabButton(plus_idx, QTabBar.ButtonPosition.RightSide, None)

        self._last_valid_index = active_tab_idx
        self.setCurrentIndex(active_tab_idx)
        self.blockSignals(False)
        self._adjusting_plus = False

    def mousePressEvent(self, event):
        pos = event.position().toPoint()
        idx = self.tabAt(pos)
        plus_idx = self._find_plus_index()

        if idx == plus_idx and plus_idx != -1:
            if event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
                rect = self.tabRect(plus_idx)
                anchor = pos if event.button() == Qt.MouseButton.RightButton else QPoint(rect.left(), rect.bottom())
                self.add_phase_requested.emit(self.mapToGlobal(anchor))
                self._restore_valid_selection()
                event.accept()
                return

        if event.button() == Qt.MouseButton.LeftButton and idx >= 0:
            self._last_valid_index = idx

        super().mousePressEvent(event)
        self._restore_valid_selection()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            idx = self.tabAt(event.position().toPoint())
            plus_idx = self._find_plus_index()
            if idx >= 0 and idx != plus_idx:
                self._last_valid_index = idx
                self.tabBarDoubleClicked.emit(idx)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def _on_tab_moved(self, _from_idx: int, _to_idx: int) -> None:
        if self._adjusting_plus:
            return
        self._ensure_plus_at_end()
        current_idx = self.currentIndex()
        plus_idx = self._find_plus_index()
        if current_idx >= 0 and current_idx != plus_idx:
            self._last_valid_index = current_idx

    def _on_current_changed(self, index: int):
        if self._adjusting_plus or index < 0:
            return
        plus_idx = self._find_plus_index()
        if index == plus_idx:
            self._restore_valid_selection()
            return
        self._last_valid_index = index
        key = self.tabData(index)
        if key and key != "__ADD_PHASE__":
            self.phase_selected.emit(str(key))

    def _on_tab_close_requested(self, index: int):
        plus_idx = self._find_plus_index()
        if index < 0 or index == plus_idx:
            return
        key = self.tabData(index)
        if key and key != "__ADD_PHASE__":
            self.close_phase_requested.emit(str(key))


class DocumentStackWidget(QListWidget):
    """
    Lista visual interactiva (Stack) para los documentos de una sección.
    Soporta arrastrar y soltar archivos externos y reordenación interna segura.
    """
    external_files_dropped = Signal(list)
    reordered_rows = Signal(int, int)
    context_menu_requested = Signal(QPoint)

    def __init__(self, is_attachments: bool = False, parent=None):
        super().__init__(parent)
        self.is_attachments = is_attachments
        self.setAcceptDrops(True)
        self.setDragEnabled(not is_attachments)
        self.setDragDropMode(
            QAbstractItemView.DragDropMode.DropOnly
            if is_attachments
            else QAbstractItemView.DragDropMode.InternalMove
        )
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setSpacing(6)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.context_menu_requested.emit)
        self.itemSelectionChanged.connect(self.refresh_selection_states)
        self.currentRowChanged.connect(lambda _row: self.refresh_selection_states())
        self._drag_source_row: Optional[int] = None

    def refresh_selection_states(self) -> None:
        """Sincroniza el estado visual de selección en cada DocumentCardWidget."""
        selected_rows = {
            self.row(it)
            for it in self.selectedItems()
            if it is not None and self.row(it) >= 0
        }
        current_row = self.currentRow()
        for row in range(self.count()):
            item = self.item(row)
            widget = self.itemWidget(item) if item is not None else None
            if isinstance(widget, DocumentCardWidget):
                is_selected = (row in selected_rows) or (
                    not selected_rows and row == current_row and current_row >= 0
                )
                widget.set_selected(is_selected)

    def set_attachments_mode(self, is_attachments: bool) -> None:
        self.is_attachments = is_attachments
        self.setDragEnabled(not is_attachments)
        self.setDragDropMode(
            QAbstractItemView.DragDropMode.DropOnly
            if is_attachments
            else QAbstractItemView.DragDropMode.InternalMove
        )

    def startDrag(self, supportedActions):
        if self.is_attachments:
            return
        self._drag_source_row = self.currentRow()
        super().startDrag(supportedActions)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() or (not self.is_attachments and event.source() is self):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls() or (not self.is_attachments and event.source() is self):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
            if paths:
                self.external_files_dropped.emit(paths)
            event.acceptProposedAction()
        elif not self.is_attachments and event.source() is self and self._drag_source_row is not None:
            target_item = self.itemAt(event.position().toPoint())
            target_row = self.row(target_item) if target_item else self.count() - 1
            src_row = self._drag_source_row
            self._drag_source_row = None
            if 0 <= src_row < self.count() and 0 <= target_row < self.count() and src_row != target_row:
                event.setDropAction(Qt.DropAction.IgnoreAction)
                event.accept()
                self.reordered_rows.emit(src_row, target_row)
            else:
                event.ignore()
        else:
            super().dropEvent(event)


class SectionTreeWidget(QTreeWidget):
    """Árbol lateral de estructura CTE con separador vacío y soporte para soltar archivos."""
    files_dropped_on_section = Signal(str, list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setHeaderHidden(True)
        self.setRootIsDecorated(False)
        self.setIndentation(8)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            item = self.itemAt(event.position().toPoint())
            if item and item.data(0, Qt.ItemDataRole.UserRole):
                self.setCurrentItem(item)
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            item = self.itemAt(event.position().toPoint())
            section = item.data(0, Qt.ItemDataRole.UserRole) if item else None
            paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
            if paths:
                self.files_dropped_on_section.emit(section or "", paths)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


class DocumentCardWidget(QFrame):
    """
    Tarjeta visual para un archivo dentro del stack.
    Adapta su información y controles si pertenece a 'adjuntos' o a un capítulo normal.
    """
    range_edited = Signal(int, str)
    inclusion_toggled = Signal(int, bool)
    bookmark_toggled = Signal(int, bool)
    description_edited = Signal(int, str)

    def __init__(self, index: int, doc_item: DocumentItem, is_attachments: bool = False, parent=None):
        super().__init__(parent)
        self.index = index
        self.doc_item = doc_item
        self.is_attachments = is_attachments
        self.setObjectName("DocCardExcluded" if not self.doc_item.included else "DocCard")
        self.setProperty("selected", False)
        self._build_ui()

    def set_selected(self, selected: bool) -> None:
        """Actualiza el estado visual de selección (borde azul si está seleccionada, gris si no)."""
        is_sel = bool(selected)
        if self.property("selected") == is_sel:
            return
        self.setProperty("selected", is_sel)
        style = self.style()
        if style is not None:
            style.unpolish(self)
            style.polish(self)
        self.update()

    def _build_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(12, 10, 12, 10)
        main_layout.setSpacing(12)

        lbl_order = QLabel(f"#{self.index + 1:02d}")
        lbl_order.setObjectName("OrderBadgeMuted" if not self.doc_item.included else "OrderBadge")
        lbl_order.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_order.setFixedSize(36, 36)
        main_layout.addWidget(lbl_order)

        self.chk_include = QCheckBox()
        self.chk_include.setChecked(self.doc_item.included)
        self.chk_include.setToolTip("Marcar para incluir; desmarcar para excluir temporalmente")
        self.chk_include.toggled.connect(lambda checked: self.inclusion_toggled.emit(self.index, checked))
        main_layout.addWidget(self.chk_include)

        info_layout = QVBoxLayout()
        info_layout.setSpacing(4)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)

        display_name = (
            Path(self.doc_item.file_path).name
            if self.is_attachments
            else self.doc_item.bookmark_title
        )
        lbl_title = QLabel(display_name)
        lbl_title.setObjectName("CardTitleMuted" if not self.doc_item.included else "CardTitle")
        title_row.addWidget(lbl_title)

        if not self.doc_item.included:
            lbl_excl = QLabel("⏸ EXCLUIDO")
            lbl_excl.setObjectName("ExcludedBadge")
            title_row.addWidget(lbl_excl)
        else:
            lbl_incl = QLabel("✓ ACTIVO")
            lbl_incl.setObjectName("IncludedBadge")
            title_row.addWidget(lbl_incl)

        if not self.is_attachments:
            if self.doc_item.generate_bookmarks:
                lbl_bm = QLabel("🔖 MARCADOR ACTIVO")
                lbl_bm.setObjectName("BookmarkOnBadge")
            else:
                lbl_bm = QLabel("🔖 SIN MARCADOR (HIJOS SUBEN)")
                lbl_bm.setObjectName("BookmarkOffBadge")
            title_row.addWidget(lbl_bm)

        if not self.doc_item.exists:
            lbl_err = QLabel("⚠ ARCHIVO NO ENCONTRADO")
            lbl_err.setObjectName("ErrorBadge")
            title_row.addWidget(lbl_err)

        title_row.addStretch()
        info_layout.addLayout(title_row)

        lbl_path = QLabel(self.doc_item.file_path)
        lbl_path.setObjectName("CardSubtitle")
        lbl_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        info_layout.addWidget(lbl_path)

        if self.is_attachments:
            parts = [f"Tamaño: {format_size(self.doc_item.file_size)}"]
            if is_pdf_file(self.doc_item.file_path) and self.doc_item.exists:
                parts.append(f"Páginas: {self.doc_item.total_pages}")
            if self.doc_item.description:
                parts.append(f"Desc: {self.doc_item.description}")
            meta_text = "  •  ".join(parts)
        else:
            sel_pages = self.doc_item.get_selected_page_count()
            meta_text = (
                f"Páginas totales: {self.doc_item.total_pages}  •  "
                f"A compilar: {sel_pages} pág.  •  "
                f"Tamaño: {format_size(self.doc_item.file_size)}"
            )
            if self.doc_item.description:
                meta_text += f"  •  Desc: {self.doc_item.description}"

        lbl_meta = QLabel(meta_text)
        lbl_meta.setObjectName("CardMeta")
        info_layout.addWidget(lbl_meta)

        main_layout.addLayout(info_layout, stretch=1)

        if self.is_attachments:
            desc_box = QVBoxLayout()
            desc_box.setSpacing(2)
            lbl_d = QLabel("Descripción:")
            lbl_d.setObjectName("CardMeta")
            self.edit_desc = QLineEdit(self.doc_item.description)
            self.edit_desc.setFixedWidth(190)
            self.edit_desc.setPlaceholderText("Descripción opcional...")
            self.edit_desc.editingFinished.connect(self._on_desc_commit)
            desc_box.addWidget(lbl_d)
            desc_box.addWidget(self.edit_desc)
            main_layout.addLayout(desc_box)
        else:
            bm_box = QVBoxLayout()
            bm_box.setSpacing(2)
            lbl_b = QLabel("Marcador doc:")
            lbl_b.setObjectName("CardMeta")
            self.chk_bm = QCheckBox("Generar")
            self.chk_bm.setChecked(self.doc_item.generate_bookmarks)
            self.chk_bm.setToolTip(
                "Si está desactivado, este documento no crea marcador propio y sus marcadores anidados suben al nivel superior"
            )
            self.chk_bm.toggled.connect(lambda checked: self.bookmark_toggled.emit(self.index, checked))
            bm_box.addWidget(lbl_b)
            bm_box.addWidget(self.chk_bm)
            main_layout.addLayout(bm_box)

            range_box = QVBoxLayout()
            range_box.setSpacing(2)
            lbl_r = QLabel("Rango de páginas:")
            lbl_r.setObjectName("CardMeta")

            self.edit_range = QLineEdit(self.doc_item.page_range)
            self.edit_range.setFixedWidth(130)
            self.edit_range.setPlaceholderText("ej: 1-3, 5, 8-10")
            self.edit_range.setToolTip(
                "Especifique 'all' para todas, o rangos separados por comas (ej. '1-4, 7, 10-12')"
            )
            self.edit_range.editingFinished.connect(self._on_range_commit)

            range_box.addWidget(lbl_r)
            range_box.addWidget(self.edit_range)
            main_layout.addLayout(range_box)

    def _on_range_commit(self):
        new_val = self.edit_range.text().strip()
        if new_val != self.doc_item.page_range:
            self.range_edited.emit(self.index, new_val)

    def _on_desc_commit(self):
        new_val = self.edit_desc.text().strip()
        if new_val != self.doc_item.description:
            self.description_edited.emit(self.index, new_val)


class PreviewDialog(QDialog):
    """Inspector rápido de páginas y texto extraído con pypdf para archivos PDF."""

    def __init__(self, doc_item: DocumentItem, parent=None):
        super().__init__(parent)
        self.doc_item = doc_item
        self.setWindowTitle(f"Inspección de PDF - {Path(doc_item.file_path).name}")
        self.resize(700, 620)

        layout = QVBoxLayout(self)

        nav = QHBoxLayout()
        self.btn_prev = QPushButton("◀ Anterior")
        self.btn_next = QPushButton("Siguiente ▶")
        self.spin_page = QSpinBox()
        self.spin_page.setRange(1, max(1, doc_item.total_pages))
        self.lbl_total = QLabel(f"de {doc_item.total_pages} páginas  |  Rango activo: [{doc_item.page_range}]")

        nav.addWidget(self.btn_prev)
        nav.addWidget(QLabel("Página:"))
        nav.addWidget(self.spin_page)
        nav.addWidget(self.lbl_total)
        nav.addStretch()
        layout.addLayout(nav)

        self.txt_preview = QTextEdit()
        self.txt_preview.setReadOnly(True)
        self.txt_preview.setStyleSheet(
            "background-color: #14161b; color: #e2e8f0; border: 1px solid #333; padding: 10px;"
        )
        layout.addWidget(self.txt_preview, stretch=1)

        self.btn_prev.clicked.connect(lambda: self.spin_page.setValue(self.spin_page.value() - 1))
        self.btn_next.clicked.connect(lambda: self.spin_page.setValue(self.spin_page.value() + 1))
        self.spin_page.valueChanged.connect(self._load_page_info)

        self._load_page_info(1)

    def _load_page_info(self, page_num: int):
        if not self.doc_item.exists or self.doc_item.total_pages == 0:
            self.txt_preview.setPlainText("No se puede leer el archivo.")
            return
        try:
            reader = PdfReader(self.doc_item.file_path)
            page = reader.pages[page_num - 1]
            mediabox = page.mediabox
            width_mm = float(mediabox.width) * 25.4 / 72.0
            height_mm = float(mediabox.height) * 25.4 / 72.0
            text = page.extract_text() or "(Página sin texto extraíble o basada en imágenes/planos)"
            header = (
                f"Página {page_num} / {len(reader.pages)}  |  "
                f"Formato aproximado: {width_mm:.1f} x {height_mm:.1f} mm\n"
                f"{'=' * 64}\n\n"
            )
            self.txt_preview.setPlainText(header + text)
        except Exception as e:
            LOGGER.error("Error inspeccionando '%s' pág %d: %s", self.doc_item.file_path, page_num, e)
            self.txt_preview.setPlainText(f"Error al inspeccionar página: {e}")


# ==============================================================================
# 6. VENTANA PRINCIPAL DASHBOARD (CROARMainWindow)
# ==============================================================================

class ClickableProjectLabel(QLabel):
    """
    Etiqueta interactiva con aspecto de hipervínculo al pasar el ratón por encima
    y emisión de señal `clicked` al pulsar con el botón izquierdo.
    """
    clicked = Signal()

    _NORMAL_STYLE = (
        "color: #f8fafc; font-size: 18px; font-weight: 700; "
        "text-decoration: none; background: transparent;"
    )
    _HOVER_STYLE = (
        "color: #60a5fa; font-size: 18px; font-weight: 700; "
        "text-decoration: underline; background: transparent;"
    )

    def __init__(self, text: str = "", parent: Optional[QWidget] = None):
        super().__init__(text, parent)
        self._is_hovered = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setToolTip("Haz clic para cambiar o redefinir el nombre del proyecto")
        self.setStyleSheet(self._NORMAL_STYLE)

    def enterEvent(self, event):
        self._is_hovered = True
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(self._HOVER_STYLE)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._is_hovered = False
        self.unsetCursor()
        self.setStyleSheet(self._NORMAL_STYLE)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class QIconProvider:
    """
    Proveedor de iconos SVG para la aplicación.

    Permite generar objetos QIcon directamente desde
    contenido SVG almacenado como cadenas de texto.
    """
    MAIN_WINDOW_ICON = """
<svg width="800px" height="800px" viewBox="0 0 36 36" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" aria-hidden="true" role="img" class="iconify iconify--twemoji" preserveAspectRatio="xMidYMid meet"><path fill="#C6E5B3" d="M36 22c0 7.456-8.059 12-18 12S0 29.456 0 22S8.059 7 18 7s18 7.544 18 15z"></path><path fill="#77B255" d="M31.755 12.676A5.986 5.986 0 0 0 34 8a6 6 0 0 0-11.851-1.315A11.785 11.785 0 0 0 18 5.927c-1.465 0-2.861.275-4.149.758A6 6 0 0 0 2 8c0 1.891.877 3.576 2.245 4.676C1.6 15.356 0 18.685 0 22c0 7.456 8.059 1 18 1s18 6.456 18-1c0-3.315-1.6-6.644-4.245-9.324z"></path><circle fill="#FFF" cx="7.5" cy="7.5" r="3.5"></circle><circle fill="#292F33" cx="7.5" cy="7.5" r="1.5"></circle><circle fill="#FFF" cx="28.5" cy="7.5" r="3.5"></circle><circle fill="#292F33" cx="28.5" cy="7.5" r="1.5"></circle><circle fill="#5C913B" cx="14" cy="20" r="1"></circle><circle fill="#5C913B" cx="22" cy="20" r="1"></circle></svg>
    """
    CHECKBOX_CHECK_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">
  <path fill="none" stroke="#ffffff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" d="M3 8.5l3.2 3.2 6.8-7.4"/>
</svg>
    """

    TAB_CLOSE_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">
  <path fill="none" stroke="#cbd5e1" stroke-width="2" stroke-linecap="round" d="M4 4l8 8M12 4l-8 8"/>
</svg>
    """

    TAB_CLOSE_HOVER_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">
  <path fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" d="M4 4l8 8M12 4l-8 8"/>
</svg>
    """

    HAMBURGER_MENU_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24">
  <path fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" d="M4 6.5h16M4 12h16M4 17.5h16"/>
</svg>
    """

    CONFIGURATION_SVG="""
    <svg width="800px" height="800px" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
<path d="M15 12C15 13.6569 13.6569 15 12 15C10.3431 15 9 13.6569 9 12C9 10.3431 10.3431 9 12 9C13.6569 9 15 10.3431 15 12Z" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
<path d="M12.9046 3.06005C12.6988 3 12.4659 3 12 3C11.5341 3 11.3012 3 11.0954 3.06005C10.7942 3.14794 10.5281 3.32808 10.3346 3.57511C10.2024 3.74388 10.1159 3.96016 9.94291 4.39272C9.69419 5.01452 9.00393 5.33471 8.36857 5.123L7.79779 4.93281C7.3929 4.79785 7.19045 4.73036 6.99196 4.7188C6.70039 4.70181 6.4102 4.77032 6.15701 4.9159C5.98465 5.01501 5.83376 5.16591 5.53197 5.4677C5.21122 5.78845 5.05084 5.94882 4.94896 6.13189C4.79927 6.40084 4.73595 6.70934 4.76759 7.01551C4.78912 7.2239 4.87335 7.43449 5.04182 7.85566C5.30565 8.51523 5.05184 9.26878 4.44272 9.63433L4.16521 9.80087C3.74031 10.0558 3.52786 10.1833 3.37354 10.3588C3.23698 10.5141 3.13401 10.696 3.07109 10.893C3 11.1156 3 11.3658 3 11.8663C3 12.4589 3 12.7551 3.09462 13.0088C3.17823 13.2329 3.31422 13.4337 3.49124 13.5946C3.69158 13.7766 3.96395 13.8856 4.50866 14.1035C5.06534 14.3261 5.35196 14.9441 5.16236 15.5129L4.94721 16.1584C4.79819 16.6054 4.72367 16.829 4.7169 17.0486C4.70875 17.3127 4.77049 17.5742 4.89587 17.8067C5.00015 18.0002 5.16678 18.1668 5.5 18.5C5.83323 18.8332 5.99985 18.9998 6.19325 19.1041C6.4258 19.2295 6.68733 19.2913 6.9514 19.2831C7.17102 19.2763 7.39456 19.2018 7.84164 19.0528L8.36862 18.8771C9.00393 18.6654 9.6942 18.9855 9.94291 19.6073C10.1159 20.0398 10.2024 20.2561 10.3346 20.4249C10.5281 20.6719 10.7942 20.8521 11.0954 20.94C11.3012 21 11.5341 21 12 21C12.4659 21 12.6988 21 12.9046 20.94C13.2058 20.8521 13.4719 20.6719 13.6654 20.4249C13.7976 20.2561 13.8841 20.0398 14.0571 19.6073C14.3058 18.9855 14.9961 18.6654 15.6313 18.8773L16.1579 19.0529C16.605 19.2019 16.8286 19.2764 17.0482 19.2832C17.3123 19.2913 17.5738 19.2296 17.8063 19.1042C17.9997 18.9999 18.1664 18.8333 18.4996 18.5001C18.8328 18.1669 18.9994 18.0002 19.1037 17.8068C19.2291 17.5743 19.2908 17.3127 19.2827 17.0487C19.2759 16.8291 19.2014 16.6055 19.0524 16.1584L18.8374 15.5134C18.6477 14.9444 18.9344 14.3262 19.4913 14.1035C20.036 13.8856 20.3084 13.7766 20.5088 13.5946C20.6858 13.4337 20.8218 13.2329 20.9054 13.0088C21 12.7551 21 12.4589 21 11.8663C21 11.3658 21 11.1156 20.9289 10.893C20.866 10.696 20.763 10.5141 20.6265 10.3588C20.4721 10.1833 20.2597 10.0558 19.8348 9.80087L19.5569 9.63416C18.9478 9.26867 18.6939 8.51514 18.9578 7.85558C19.1262 7.43443 19.2105 7.22383 19.232 7.01543C19.2636 6.70926 19.2003 6.40077 19.0506 6.13181C18.9487 5.94875 18.7884 5.78837 18.4676 5.46762C18.1658 5.16584 18.0149 5.01494 17.8426 4.91583C17.5894 4.77024 17.2992 4.70174 17.0076 4.71872C16.8091 4.73029 16.6067 4.79777 16.2018 4.93273L15.6314 5.12287C14.9961 5.33464 14.3058 5.0145 14.0571 4.39272C13.8841 3.96016 13.7976 3.74388 13.6654 3.57511C13.4719 3.32808 13.2058 3.14794 12.9046 3.06005Z" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
    """

    @staticmethod
    def _svg_to_icon(svg_content: str, size: int = 256) -> QIcon:
        """
        Convierte una cadena SVG en un QIcon en memoria.
        """
        renderer = QSvgRenderer(
            QByteArray(svg_content.strip().encode("utf-8"))
        )

        if not renderer.isValid():
            raise ValueError("El contenido SVG no es válido.")

        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter)
        painter.end()

        return QIcon(pixmap)

    @classmethod
    def getMainWindowIcon(cls) -> QIcon:
        """
        Devuelve el icono de la ventana principal.
        """
        return cls._svg_to_icon(cls.MAIN_WINDOW_ICON, size=256)

    @classmethod
    def get_hamburger_icon(cls, size: int = 18, color_hex: str = "#e2e8f0") -> QIcon:
        """
        Genera el icono SVG del menú hamburguesa con el color indicado en tiempo de ejecución.
        """
        svg_colored = cls.HAMBURGER_MENU_SVG.format(color=color_hex)
        return cls._svg_to_icon(svg_colored, size=size)

    @classmethod
    def get_configuration_icon(cls, size: int = 18, color_hex: str = "#e2e8f0") -> QIcon:
        """
        Genera el icono SVG del botón de configuración con el color indicado en tiempo de ejecución.
        """
        svg_colored = cls.CONFIGURATION_SVG.format(color=color_hex)
        return cls._svg_to_icon(svg_colored, size=size)


DARK_DASHBOARD_QSS = """
QMainWindow, QDialog, QMessageBox, QInputDialog {
    background-color: #16181d;
    color: #e2e8f0;
    font-family: "Segoe UI", "Inter", "Roboto", sans-serif;
    font-size: 13px;
}
QMessageBox QLabel, QInputDialog QLabel {
    color: #e2e8f0;
    background-color: transparent;
}
QInputDialog QLineEdit, QInputDialog QComboBox, QInputDialog QSpinBox {
    background-color: #14161b;
    color: #f8fafc;
    border: 1px solid #374151;
    border-radius: 5px;
    padding: 4px 8px;
}
/*
QCheckBox {
    color: #e2e8f0;
    spacing: 6px;
}
QCheckBox:disabled {
    color: #71717a;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #64748b;
    background-color: #14161b;
}
QCheckBox::indicator:hover {
    border-color: #60a5fa;
    background-color: #1e293b;
}
QCheckBox::indicator:checked {
    border: 1px solid #3b82f6;
    background-color: #2563eb;
}
QCheckBox::indicator:checked:hover {
    border-color: #93c5fd;
    background-color: #1d4ed8;
}
QCheckBox::indicator:disabled {
    border-color: #3f3f46;
    background-color: #18181b;
}
QCheckBox::indicator:checked:disabled {
    border-color: #475569;
    background-color: #334155;
}
*/
QSplitter::handle {
    background-color: #262a34;
    border-radius: 2px;
}
QSplitter::handle:horizontal {
    width: 4px;
    margin: 2px 1px;
}
QSplitter::handle:vertical {
    height: 4px;
    margin: 1px 2px;
}
QSplitter::handle:hover {
    background-color: #3b82f6;
}
QSplitter::handle:pressed {
    background-color: #2563eb;
}
QScrollBar:vertical {
    background-color: #16181d;
    width: 12px;
    margin: 2px;
    border-radius: 6px;
}
QScrollBar::handle:vertical {
    background-color: #353b48;
    min-height: 28px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover {
    background-color: #4b5563;
}
QScrollBar::handle:vertical:pressed {
    background-color: #3b82f6;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
    width: 0px;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
}
QScrollBar:horizontal {
    background-color: #16181d;
    height: 12px;
    margin: 2px;
    border-radius: 6px;
}
QScrollBar::handle:horizontal {
    background-color: #353b48;
    min-width: 28px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal:hover {
    background-color: #4b5563;
}
QScrollBar::handle:horizontal:pressed {
    background-color: #3b82f6;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    height: 0px;
    width: 0px;
}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: transparent;
}
QToolBar {
    background-color: #1e2128;
    border-bottom: 1px solid #2d323e;
    spacing: 8px;
    padding: 6px 12px;
}
QToolBar QToolButton {
    background-color: #262a34;
    color: #e2e8f0;
    border: 1px solid #353b48;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 500;
}
QToolBar QToolButton:hover {
    background-color: #323846;
    border-color: #4f8ff7;
}
QTabBar {
    background-color: #1b1e24;
    border-bottom: 1px solid #2d323e;
}
QTabBar::tab {
    background-color: #222630;
    color: #94a3b8;
    border: 1px solid #2d323e;
    border-bottom: none;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    padding: 8px 16px;
    margin-right: 3px;
    font-weight: 500;
}
QTabBar::tab:selected {
    background-color: #2563eb;
    color: #ffffff;
    font-weight: 700;
}
QTabBar::tab:hover:!selected {
    background-color: #2c313d;
    color: #e2e8f0;
}
QFrame#KpiCard {
    background-color: #1e2128;
    border: 1px solid #2d323e;
    border-radius: 8px;
    padding: 8px 14px;
}
QLabel#KpiTitle {
    color: #94a3b8;
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
}
QLabel#KpiValue {
    color: #f8fafc;
    font-size: 18px;
    font-weight: 700;
}
QTreeWidget {
    background-color: #1b1e24;
    border: 1px solid #2d323e;
    border-radius: 8px;
    padding: 6px;
    outline: none;
}
QTreeWidget::item {
    padding: 10px 8px;
    border-radius: 6px;
    margin-bottom: 3px;
    color: #cbd5e1;
}
QTreeWidget::item:hover {
    background-color: #262b35;
}
QTreeWidget::item:selected {
    background-color: #2563eb;
    color: #ffffff;
    font-weight: 600;
}
QListWidget {
    background-color: #1b1e24;
    border: 1px dashed #3b4252;
    border-radius: 8px;
    padding: 10px;
    outline: none;
}
QListWidget::item {
    background: transparent;
    border: none;
}
QFrame#DocCard {
    background-color: #222630;
    border: 1px solid #64748b;
    border-radius: 8px;
}
QFrame#DocCard:hover {
    border-color: #94a3b8;
}
QFrame#DocCard[selected="true"] {
    border: 2px solid #3b82f6;
}
QFrame#DocCardExcluded {
    background-color: #1a1c22;
    border: 1px dashed #64748b;
    border-radius: 8px;
}
QFrame#DocCardExcluded:hover {
    border-color: #94a3b8;
}
QFrame#DocCardExcluded[selected="true"] {
    border: 2px solid #3b82f6;
}
QLabel#OrderBadge {
    background-color: #2d3545;
    color: #60a5fa;
    border-radius: 6px;
    font-weight: 700;
    font-size: 13px;
}
QLabel#OrderBadgeMuted {
    background-color: #27272a;
    color: #71717a;
    border-radius: 6px;
    font-weight: 700;
    font-size: 13px;
}
QLabel#CardTitle {
    color: #f1f5f9;
    font-size: 14px;
    font-weight: 600;
}
QLabel#CardTitleMuted {
    color: #71717a;
    font-size: 14px;
    font-weight: 600;
}
QLabel#CardSubtitle {
    color: #94a3b8;
    font-size: 11px;
}
QLabel#CardMeta {
    color: #94a3b8;
    font-size: 11px;
}
QLabel#IncludedBadge {
    background-color: #064e3b;
    color: #6ee7b7;
    border-radius: 4px;
    padding: 2px 6px;
    font-size: 10px;
    font-weight: 700;
}
QLabel#ExcludedBadge {
    background-color: #78350f;
    color: #fde68a;
    border-radius: 4px;
    padding: 2px 6px;
    font-size: 10px;
    font-weight: 700;
}
QLabel#BookmarkOnBadge {
    background-color: #1e3a8a;
    color: #93c5fd;
    border-radius: 4px;
    padding: 2px 6px;
    font-size: 10px;
    font-weight: 700;
}
QLabel#BookmarkOffBadge {
    background-color: #312e81;
    color: #c4b5fd;
    border-radius: 4px;
    padding: 2px 6px;
    font-size: 10px;
    font-weight: 700;
}
QLabel#ErrorBadge {
    background-color: #7f1d1d;
    color: #fca5a5;
    border-radius: 4px;
    padding: 2px 6px;
    font-size: 10px;
    font-weight: 700;
}
QLineEdit, QComboBox, QSpinBox {
    background-color: #14161b;
    color: #f8fafc;
    border: 1px solid #374151;
    border-radius: 5px;
    padding: 4px 8px;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
    border-color: #3b82f6;
}
QComboBox QAbstractItemView {
    background-color: #1e2128;
    color: #f8fafc;
    selection-background-color: #2563eb;
    selection-color: #ffffff;
    border: 1px solid #374151;
}
QPushButton {
    background-color: #262a34;
    color: #e2e8f0;
    border: 1px solid #374151;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #323846;
}
QPushButton#GearBtn {
    background-color: #262a34;
    color: #e2e8f0;
    border: 1px solid #374151;
    border-radius: 6px;
    padding: 6px;
}
QPushButton#GearBtn:hover {
    background-color: #323846;
    border-color: #4f8ff7;
}
QPushButton#PrimaryBtn {
    background-color: #2563eb;
    color: #ffffff;
    border: none;
    font-weight: 600;
    padding: 8px 18px;
}
QPushButton#PrimaryBtn:hover {
    background-color: #1d4ed8;
}
QPushButton#SuccessBtn {
    background-color: #059669;
    color: #ffffff;
    border: none;
    font-weight: 700;
    font-size: 14px;
    padding: 10px 22px;
}
QPushButton#SuccessBtn:hover {
    background-color: #047857;
}
QMenu {
    background-color: #1e2128;
    color: #e2e8f0;
    border: 1px solid #374151;
    padding: 4px;
}
QMenu::item {
    padding: 6px 24px 6px 12px;
    border-radius: 4px;
}
QMenu::item:selected {
    background-color: #2563eb;
    color: #ffffff;
}
QStatusBar {
    background-color: #121418;
    color: #94a3b8;
    border-top: 1px solid #262a34;
}
QMenu::item:disabled {
    color: #64748b;
    background-color: transparent;
}
QMenu::item:selected:disabled {
    color: #64748b;
    background-color: transparent;
}
QMenu::indicator:disabled {
    opacity: 0.45;
}
"""


class CROARMainWindow(QMainWindow):
    PREDEFINED_PHASE_KEYS = {
        "estudios_previos": "Estudios previos",
        "anteproyecto": "Anteproyecto",
        "proyecto_basico": "Proyecto básico",
        "proyecto_ejecucion": "Proyecto de ejecución",
    }

    def __init__(self, log_path: Path):
        super().__init__()
        self.log_path = log_path
        self.user_config = UserConfigManager(app_dir_name="CROAR")
        self.user_config.ensure_initialized()

        self.config = ProjectConfig()
        self._ensure_config_extensions()
        self._apply_user_app_config()
        self._apply_default_metadata_if_present()

        self.current_section: str = self.config.get_sections()[0]
        self.worker: Optional[PDFCompilerWorker] = None

        self.setWindowTitle(f"CROAR - {__appname__} - v.{__version__}")
        self.setWindowIcon(QIconProvider.getMainWindowIcon())
        self.resize(1240, 780)
        self.setAcceptDrops(True)

        self._init_ui()
        self._refresh_all()
        LOGGER.info("Ventana principal inicializada correctamente.")

    def _ensure_config_extensions(self) -> None:
        """Garantiza atributos de organización visual, comportamiento CTE y trazabilidad."""
        if not hasattr(self.config, "allow_non_cte_chapters"):
            self.config.allow_non_cte_chapters = True
        if not hasattr(self.config, "copy_structure_on_new_phase"):
            self.config.copy_structure_on_new_phase = False
        if not hasattr(self.config, "inherit_metadata_on_new_phase"):
            self.config.inherit_metadata_on_new_phase = False
        if not hasattr(self.config, "compilation_count"):
            self.config.compilation_count = 0
        if not hasattr(self.config, "last_compilation_date"):
            self.config.last_compilation_date = ""
        if not hasattr(self.config, "phase_tab_order"):
            self.config.phase_tab_order = [p.phase_key for p in self.config.phases]

        for phase in self.config.phases:
            if not hasattr(phase, "compilation_count"):
                phase.compilation_count = 0
            if not hasattr(phase, "last_compilation_date"):
                phase.last_compilation_date = ""
            if not hasattr(phase, "is_custom"):
                phase.is_custom = phase.phase_key not in self.PREDEFINED_PHASE_KEYS

    def _is_attachments_section(self, sec: Optional[str] = None) -> bool:
        target = sec if sec is not None else self.current_section
        return target == self.config.ATTACHMENTS_SECTION

    def _init_ui(self):
        self._create_toolbar()

        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(14, 10, 14, 10)
        root_layout.setSpacing(10)

        tab_row = QHBoxLayout()
        tab_row.setContentsMargins(0, 0, 0, 0)
        tab_row.setSpacing(8)

        self.phase_tab_bar = PhaseTabBar()
        self.phase_tab_bar.setMovable(True)
        self.phase_tab_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.phase_tab_bar.add_phase_requested.connect(self._show_add_phase_menu)
        self.phase_tab_bar.phase_selected.connect(self._on_phase_tab_selected)
        self.phase_tab_bar.close_phase_requested.connect(self._on_close_phase_requested)
        self.phase_tab_bar.customContextMenuRequested.connect(self._on_phase_tab_context_menu)
        self.phase_tab_bar.tabBarDoubleClicked.connect(self._on_phase_tab_double_clicked)
        if hasattr(self.phase_tab_bar, "tabMoved"):
            self.phase_tab_bar.tabMoved.connect(self._on_phase_tab_moved)

        self.btn_hamburger = QToolButton()
        self.btn_hamburger.setObjectName("HamburgerMenuBtn")
        self.btn_hamburger.setIcon(QIconProvider.get_hamburger_icon(24, "#e2e8f0"))
        self.btn_hamburger.setIconSize(QSize(24, 24))
        self.btn_hamburger.setFixedSize(34, 32)
        self.btn_hamburger.setToolTip("Menú principal")
        self.btn_hamburger.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_hamburger.setStyleSheet("""
            QToolButton#HamburgerMenuBtn {
                background-color: #222630;
                color: #e2e8f0;
                border: 1px solid #353b48;
                border-radius: 6px;
                padding: 4px;
            }
            QToolButton#HamburgerMenuBtn:hover {
                background-color: #2c313d;
                border-color: #4f8ff7;
            }
            QToolButton#HamburgerMenuBtn:pressed {
                background-color: #2563eb;
                border-color: #60a5fa;
            }
            QToolButton#HamburgerMenuBtn::menu-indicator {
                image: none;
                width: 0px;
            }
        """)
        self.btn_hamburger.clicked.connect(self._show_hamburger_menu)
        tab_row.addWidget(self.phase_tab_bar)
        tab_row.addStretch(1)
        tab_row.addWidget(self.btn_hamburger)
        root_layout.addLayout(tab_row)
        kpi_layout = QHBoxLayout()
        kpi_layout.setSpacing(12)
        self.kpi_project = self._make_kpi_card("PROYECTO", self.config.project_name, clickable_value=True)
        if hasattr(self.kpi_project.value_label, "clicked"):
            self.kpi_project.value_label.clicked.connect(self._action_rename_project)
        self.kpi_sections = self._make_kpi_card("CAPÍTULOS / SECCIONES", str(len(self.config.get_main_sections())))
        self.kpi_files = self._make_kpi_card("ACTIVOS / EXCLUIDOS", "0 / 0")
        self.kpi_pages = self._make_kpi_card("PÁGINAS A COMPILAR", "0")
        self.kpi_compilations = self._make_kpi_card("COMPILACIONES / ÚLTIMA", "0  •  —")
        kpi_layout.addWidget(self.kpi_project, stretch=2)
        kpi_layout.addWidget(self.kpi_sections, stretch=1)
        kpi_layout.addWidget(self.kpi_files, stretch=1)
        kpi_layout.addWidget(self.kpi_pages, stretch=1)
        kpi_layout.addWidget(self.kpi_compilations, stretch=2)
        root_layout.addLayout(kpi_layout)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(6)
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 4, 0)
        left_layout.setSpacing(8)
        left_header = QHBoxLayout()
        self.lbl_structure_header = QLabel("ESTRUCTURA DOCUMENTAL (CTE)")
        self.lbl_structure_header.setStyleSheet("font-weight: 700; color: #94a3b8; font-size: 12px;")
        self.lbl_metadata_indicator = QLabel()
        left_header.addWidget(self.lbl_structure_header)
        left_header.addStretch()
        left_header.addWidget(self.lbl_metadata_indicator)
        left_layout.addLayout(left_header)
        self.tree_sections = SectionTreeWidget()
        self.tree_sections.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree_sections.customContextMenuRequested.connect(self._show_section_context_menu)
        self.tree_sections.currentItemChanged.connect(self._on_section_selected)
        self.tree_sections.files_dropped_on_section.connect(self._handle_dropped_paths_on_section)
        left_layout.addWidget(self.tree_sections)
        splitter.addWidget(left_panel)
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(4, 0, 0, 0)
        right_layout.setSpacing(8)
        stack_header = QHBoxLayout()
        self.lbl_active_section = QLabel("CAPÍTULO ACTIVO: MEMORIA")
        self.lbl_active_section.setStyleSheet("font-weight: 700; font-size: 15px; color: #60a5fa;")
        self.btn_add_pdf = QPushButton("+ Añadir PDF(s)")
        self.btn_add_pdf.setObjectName("PrimaryBtn")
        self.btn_add_pdf.clicked.connect(self._action_add_files)
        self.btn_move_up = QPushButton("▲ Subir")
        self.btn_move_up.setToolTip("Subir el documento seleccionado en el orden de unión")
        self.btn_move_up.clicked.connect(lambda: self._move_selected_doc(-1))
        self.btn_move_down = QPushButton("▼ Bajar")
        self.btn_move_down.setToolTip("Bajar el documento seleccionado en el orden de unión")
        self.btn_move_down.clicked.connect(lambda: self._move_selected_doc(1))
        stack_header.addWidget(self.lbl_active_section)
        stack_header.addStretch()
        stack_header.addWidget(self.btn_move_up)
        stack_header.addWidget(self.btn_move_down)
        stack_header.addWidget(self.btn_add_pdf)
        right_layout.addLayout(stack_header)
        self.lbl_hint = QLabel(
            "Arrastre archivos .pdf aquí, reordene documentos o use clic derecho sobre capítulos/documentos."
        )
        self.lbl_hint.setStyleSheet("color: #64748b; font-size: 11px;")
        right_layout.addWidget(self.lbl_hint)
        self.list_stack = DocumentStackWidget()
        self.list_stack.external_files_dropped.connect(
            lambda paths: self._handle_dropped_paths_on_section(self.current_section, paths)
        )
        self.list_stack.reordered_rows.connect(self._on_rows_reordered)
        self.list_stack.context_menu_requested.connect(self._show_document_context_menu)
        self.list_stack.itemDoubleClicked.connect(lambda _: self._action_on_double_click())
        right_layout.addWidget(self.list_stack)
        splitter.addWidget(right_panel)
        splitter.setSizes([320, 890])
        root_layout.addWidget(splitter, stretch=1)
        footer_layout = QHBoxLayout()
        footer_layout.setSpacing(12)

        # Configuración
        self.btn_settings = QPushButton()
        self.btn_settings.setObjectName("GearBtn")
        self.btn_settings.setIcon(QIconProvider.get_configuration_icon(24, "#e2e8f0"))
        self.btn_settings.setIconSize(QSize(24, 24))
        self.btn_settings.setFixedSize(36, 36)
        self.btn_settings.setToolTip("Configuración")
        self.btn_settings.clicked.connect(self._show_pdf_settings_menu)

        # Información de la compilación
        self.lbl_compile_history = QLabel("Compilaciones: 0 | Última: —")
        self.lbl_compile_history.setStyleSheet("color: #94a3b8; font-size: 12px;")
        
        # Barra de progreso
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setFixedWidth(220)
        self.progress_bar.setTextVisible(True)

        # Botón de compilación
        self.btn_compile = QPushButton("⚙ COMPILAR FASE PDF")
        self.btn_compile.setObjectName("SuccessBtn")
        self.btn_compile.clicked.connect(self._action_compile_pdf)

        # Pie
        footer_layout.addWidget(self.btn_settings)
        footer_layout.addWidget(self.lbl_compile_history)
        footer_layout.addStretch()
        footer_layout.addWidget(self.progress_bar)
        footer_layout.addWidget(self.btn_compile)
        root_layout.addLayout(footer_layout)

        # Barra de estado
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.status_bar.customContextMenuRequested.connect(self._show_status_bar_context_menu)
        self.status_bar.showMessage(f"Listo. Log en: {self.log_path.name}")
        self._apply_saved_toolbar_visibility()
        self._apply_saved_status_bar_visibility()

    # --- Gestión de pestañas de fase ---

    def _keep_plus_tab_last(self) -> None:
        """Asegura que la pestaña '+' permanezca siempre al final y sin robar la selección."""
        plus_idx = -1
        for idx in range(self.phase_tab_bar.count()):
            if self.phase_tab_bar.tabData(idx) == "__ADD_PHASE__":
                plus_idx = idx
                break

        last_idx = self.phase_tab_bar.count() - 1
        if plus_idx != -1 and plus_idx != last_idx and hasattr(self.phase_tab_bar, "moveTab"):
            self.phase_tab_bar.blockSignals(True)
            self.phase_tab_bar.moveTab(plus_idx, last_idx)
            self.phase_tab_bar.blockSignals(False)

        active_idx = -1
        for idx in range(self.phase_tab_bar.count()):
            if self.phase_tab_bar.tabData(idx) == self.config.active_phase_key:
                active_idx = idx
                break

        if active_idx != -1 and self.phase_tab_bar.currentIndex() != active_idx:
            self.phase_tab_bar.blockSignals(True)
            self.phase_tab_bar.setCurrentIndex(active_idx)
            self.phase_tab_bar.blockSignals(False)

    def _sync_phase_order_from_tab_bar(self) -> None:
        self._keep_plus_tab_last()
        ordered_keys: List[str] = []
        for idx in range(self.phase_tab_bar.count()):
            key = self.phase_tab_bar.tabData(idx)
            if key and key != "__ADD_PHASE__":
                ordered_keys.append(str(key))

        if not ordered_keys:
            return

        self.config.phase_tab_order = list(ordered_keys)
        phase_map = {p.phase_key: p for p in self.config.phases}
        reordered = [phase_map[k] for k in ordered_keys if k in phase_map]
        for p in self.config.phases:
            if p.phase_key not in ordered_keys:
                reordered.append(p)
        self.config.phases = reordered

    def _on_phase_tab_moved(self, _from_idx: int, _to_idx: int) -> None:
        self._sync_phase_order_from_tab_bar()
        self.config.mark_dirty()
        self.status_bar.showMessage("Orden de pestañas de fase actualizado.")

    def _set_current_section(self, section_key: Optional[str], phase: Optional[PhaseCompilation] = None) -> str:
        """
        Establece `self.current_section` de forma segura dentro de la fase indicada
        (o la fase activa) y sincroniza `self.config.active_chapter_key`.
        """
        target_phase = phase if phase is not None else self.config.get_active_phase()
        valid_sections = self.config.get_sections(target_phase)

        if section_key and section_key in valid_sections:
            chosen = section_key
        elif self.current_section in valid_sections:
            chosen = self.current_section
        elif valid_sections:
            chosen = valid_sections[0]
        else:
            chosen = "memoria"

        self.current_section = chosen
        self.config.active_chapter_key = chosen
        return chosen

    def _show_add_phase_menu(self, global_pos: QPoint):
        self._keep_plus_tab_last()
        menu = QMenu(self)

        act_ep = menu.addAction("Estudios previos")
        act_ep.triggered.connect(
            lambda: self._create_phase_and_select("estudios_previos", "Estudios previos", is_custom=False)
        )

        act_ante = menu.addAction("Anteproyecto")
        act_ante.triggered.connect(
            lambda: self._create_phase_and_select("anteproyecto", "Anteproyecto", is_custom=False)
        )

        act_basico = menu.addAction("Proyecto básico")
        act_basico.triggered.connect(
            lambda: self._create_phase_and_select("proyecto_basico", "Proyecto básico", is_custom=False)
        )

        act_ejec = menu.addAction("Proyecto de ejecución")
        act_ejec.triggered.connect(
            lambda: self._create_phase_and_select("proyecto_ejecucion", "Proyecto de ejecución", is_custom=False)
        )

        menu.addSeparator()
        act_custom = menu.addAction("Otra fase...")
        act_custom.triggered.connect(self._action_create_custom_phase)

        menu.exec(global_pos)
        self._keep_plus_tab_last()

    def _copy_phase_structure_and_docs(self, source_phase: PhaseCompilation, target_phase: PhaseCompilation) -> None:
        """Copia capítulos principales y documentos desde una fase origen manteniendo 'adjuntos' aislado."""
        att_key = self.config.ATTACHMENTS_SECTION
        target_adj = copy.deepcopy(target_phase.documentos.get(att_key, []))
        new_docs: Dict[str, List[DocumentItem]] = {}

        for sec, items in source_phase.documentos.items():
            if sec == att_key:
                continue
            self.config.register_section_label(sec, self.config.get_section_label(sec))
            new_docs[sec] = copy.deepcopy(items)

        for sec in self.config.get_phase_minimum_chapters(target_phase.phase_key):
            if sec not in new_docs:
                new_docs[sec] = []

        new_docs[att_key] = target_adj
        target_phase.documentos = new_docs
        self.config._normalize_order(target_phase)

    def _create_load_project_menu(self, parent: Optional[QWidget] = None) -> QMenu:
        """
        Crea y puebla el menú de 'Cargar proyecto...' ('Abrir...' + hasta 10 recientes)
        reutilizando la misma lógica para la barra principal y el menú hamburguesa.
        """
        menu = QMenu(parent or self)
        self._populate_load_json_menu(menu)
        return menu

    def _create_phase_and_select(self, phase_key: str, phase_title: str, is_custom: bool = False):
        source_phase = self.config.get_active_phase()
        created = self.config.create_phase(phase_key, phase_title)
        if created:
            created.is_custom = is_custom
            created.compilation_count = 0
            created.last_compilation_date = ""

            inherit_meta = bool(getattr(self.config, "inherit_metadata_on_new_phase", False))
            created.pdf_metadata = source_phase.pdf_metadata.clone_for_new_phase(
                inherit_fixed=inherit_meta
            )

            if bool(getattr(self.config, "copy_structure_on_new_phase", False)) and source_phase is not created:
                self._copy_phase_structure_and_docs(source_phase, created)
                self.config.enforce_non_cte_policy_on_phase(
                    created,
                    allow_conversion_callback=self._prompt_convert_phase_to_non_cte,
                )

            self._sync_phase_order_from_tab_bar()
            secs = self.config.get_sections(created)
            self._set_current_section(secs[0] if secs else "memoria", created)
            self._refresh_all()
            self.status_bar.showMessage(f"Fase '{created.phase_title}' creada.")

    def _action_create_custom_phase(self):
        title, ok = QInputDialog.getText(
            self, "Nueva Fase Documental", "Nombre de la fase (ej. Dirección de Obra, Modificado):"
        )
        if ok and title.strip():
            key = sanitize_section_key(title)
            self._create_phase_and_select(key, title.strip(), is_custom=True)

    def _on_phase_tab_selected(self, phase_key: str):
        if phase_key == "__ADD_PHASE__":
            self._keep_plus_tab_last()
            return
        if phase_key and phase_key != self.config.active_phase_key:
            self.config.active_phase_key = phase_key
            self._set_current_section(self.current_section)
            self._refresh_all()
            self.status_bar.showMessage(f"Fase activa: {self.config.get_active_phase().phase_title}.")

    def _on_close_phase_requested(self, phase_key: str):
        if phase_key == "__ADD_PHASE__":
            self._keep_plus_tab_last()
            return
        phase = self.config.get_phase_by_key(phase_key)
        if not phase or len(self.config.phases) <= 1:
            return
        reply = QMessageBox.question(
            self,
            "Cerrar fase",
            f"¿Cerrar la fase '{phase.phase_title}' y descartar su compilación en curso?"
        )
        if reply == QMessageBox.StandardButton.Yes:
            if self.config.remove_phase(phase_key):
                self.config.phase_tab_order = [p.phase_key for p in self.config.phases]
                secs = self.config.get_sections()
                if self.current_section not in secs and secs:
                    self.current_section = secs[0]
                self._refresh_all()
                self.status_bar.showMessage(f"Fase '{phase.phase_title}' cerrada.")

    def _get_phase_key_at_pos(self, pos: QPoint) -> Optional[str]:
        idx = self.phase_tab_bar.tabAt(pos)
        if idx < 0:
            return None
        key = self.phase_tab_bar.tabData(idx)
        if not key or key == "__ADD_PHASE__":
            return None
        return str(key)

    def _is_custom_phase(self, phase: PhaseCompilation) -> bool:
        if hasattr(phase, "is_custom"):
            return bool(phase.is_custom)
        return phase.phase_key not in self.PREDEFINED_PHASE_KEYS

    def _on_phase_tab_context_menu(self, pos: QPoint):
        idx = self.phase_tab_bar.tabAt(pos)
        if idx >= 0 and self.phase_tab_bar.tabData(idx) == "__ADD_PHASE__":
            global_pos = self.phase_tab_bar.mapToGlobal(pos)
            self._show_add_phase_menu(global_pos)
            return

        phase_key = self._get_phase_key_at_pos(pos)
        if not phase_key:
            return
        phase = self.config.get_phase_by_key(phase_key)
        if not phase:
            return

        self.config.active_phase_key = phase_key
        self._refresh_all()

        menu = QMenu(self)
        is_custom = self._is_custom_phase(phase)

        if is_custom:
            act_rename = menu.addAction("✏️ Renombrar fase...")
            act_rename.triggered.connect(lambda: self._action_rename_custom_phase(phase))

        change_menu = menu.addMenu("🔄 Cambiar tipo de fase")
        for p_key, p_title in self.PREDEFINED_PHASE_KEYS.items():
            act_t = change_menu.addAction(p_title)
            act_t.setEnabled(p_key != phase.phase_key)
            act_t.triggered.connect(
                lambda checked=False, pk=p_key, pt=p_title: self._action_change_phase_type(phase, pk, pt)
            )

        if len(self.config.phases) > 1:
            menu.addSeparator()
            act_close = menu.addAction("✖ Cerrar fase")
            act_close.triggered.connect(lambda: self._on_close_phase_requested(phase.phase_key))

        menu.exec(self.phase_tab_bar.mapToGlobal(pos))

    def _on_phase_tab_double_clicked(self, index: int):
        if index < 0:
            return
        key = self.phase_tab_bar.tabData(index)
        if not key or key == "__ADD_PHASE__":
            return
        phase = self.config.get_phase_by_key(str(key))
        if not phase:
            return

        self.config.active_phase_key = phase.phase_key
        self._refresh_all()

        if self._is_custom_phase(phase):
            self._action_rename_custom_phase(phase)
        else:
            self._action_prompt_change_predefined_phase(phase)

    def _action_rename_custom_phase(self, phase: PhaseCompilation):
        if not self._is_custom_phase(phase):
            return
        new_title, ok = QInputDialog.getText(
            self,
            "Renombrar Fase",
            f"Nuevo nombre para la fase '{phase.phase_title}':",
            text=phase.phase_title
        )
        if ok and new_title.strip():
            phase.phase_title = new_title.strip()
            self._refresh_all()
            self.config.mark_dirty()
            self.status_bar.showMessage(f"Fase renombrada a '{phase.phase_title}'.")

    def _action_prompt_change_predefined_phase(self, phase: PhaseCompilation):
        options = [title for key, title in self.PREDEFINED_PHASE_KEYS.items() if key != phase.phase_key]
        if not options:
            return
        chosen, ok = QInputDialog.getItem(
            self,
            "Cambiar Fase",
            f"Seleccione la nueva fase para '{phase.phase_title}':",
            options,
            0,
            False
        )
        if ok and chosen:
            for key, title in self.PREDEFINED_PHASE_KEYS.items():
                if title == chosen:
                    self._action_change_phase_type(phase, key, title)
                    break

    def _action_change_phase_type(self, phase: PhaseCompilation, new_key: str, new_title: str):
        if new_key == phase.phase_key:
            return

        old_key = phase.phase_key
        existing_keys = {p.phase_key for p in self.config.phases if p is not phase}
        candidate_key = new_key
        suffix = 2
        while candidate_key in existing_keys:
            candidate_key = f"{new_key}_{suffix}"
            suffix += 1

        target_sections = list(self.config.get_phase_minimum_chapters(new_key))
        for sec in self.config.get_main_sections(phase):
            if sec not in target_sections:
                target_sections.append(sec)

        plan = self.config.plan_structure_migration(target_sections, phase)
        if plan.has_differences:
            authorized = self._confirm_structure_migration_dialog(
                plan=plan,
                accept_label="Cambiar fase",
                reject_label="Cancelar cambio",
                context_intro=(
                    f"Al cambiar de '{phase.phase_title}' a '{new_title}', "
                    "los capítulos difieren de la estructura actual."
                )
            )
            if not authorized:
                self.status_bar.showMessage("Cambio de fase cancelado.")
                return

        phase.phase_key = candidate_key
        phase.phase_title = new_title
        phase.is_custom = False
        if candidate_key not in self.config.phase_chapters:
            self.config.phase_chapters[candidate_key] = list(self.config.get_phase_minimum_chapters(new_key))

        self.config.apply_structure_migration(plan, phase)
        self.config.enforce_non_cte_policy_on_phase(
            phase,
            allow_conversion_callback=self._prompt_convert_phase_to_non_cte,
        )
        self.config.active_phase_key = candidate_key
        self.config.phase_tab_order = [
            candidate_key if k == old_key else k for k in self.config.phase_tab_order
        ]
        if self.current_section not in phase.documentos:
            self.current_section = plan.first_target_section

        self._refresh_all()
        self.config.mark_dirty()
        self.status_bar.showMessage(f"Fase cambiada a '{phase.phase_title}'.")

    # --- Menú de configuración (botón engranaje) ---

    def _show_pdf_settings_menu(self):
        """
        Muestra el menú de configuración alineando su esquina inferior izquierda
        con la esquina superior izquierda del botón de configuración.
        """
        menu = QMenu(self)
        bookmarks_menu = menu.addMenu("Marcadores")
        act_sec = QAction("Marcadores por capítulo CTE", bookmarks_menu)
        act_sec.setCheckable(True)
        act_sec.setChecked(self.config.add_section_cover_bookmarks)
        act_sec.toggled.connect(self._on_toggle_section_bookmarks)

        act_file = QAction("Marcadores por documento", bookmarks_menu)
        act_file.setCheckable(True)
        act_file.setChecked(self.config.add_file_bookmarks)
        act_file.toggled.connect(self._on_toggle_file_bookmarks)

        act_imp = QAction("Mantener marcadores de PDFs importados", bookmarks_menu)
        act_imp.setCheckable(True)
        act_imp.setChecked(self.config.add_imported_bookmarks)
        act_imp.toggled.connect(self._on_toggle_imported_bookmarks)

        bookmarks_menu.addAction(act_sec)
        bookmarks_menu.addAction(act_file)
        bookmarks_menu.addAction(act_imp)

        act_index = QAction("Generar portada e índice numerado", menu)
        act_index.setCheckable(True)
        act_index.setChecked(bool(getattr(self.config, "add_cover_and_toc", False)))
        act_index.toggled.connect(self._on_toggle_cover_and_toc)
        menu.addAction(act_index)

        act_covers = QAction("Portadas por capítulo", menu)
        act_covers.setCheckable(True)
        act_covers.setChecked(bool(getattr(self.config, "add_section_covers", False)))
        act_covers.toggled.connect(self._on_toggle_section_covers)
        menu.addAction(act_covers)

        act_numbers = QAction("Numeración de páginas", menu)
        act_numbers.setCheckable(True)
        act_numbers.setChecked(False)
        act_numbers.setEnabled(False)
        act_numbers.toggled.connect(self._on_toggle_page_numbers)
        menu.addAction(act_numbers)

        menu.addSeparator()

        ui_menu = menu.addMenu("Interfaz")

        act_show_toolbar = QAction("Mostrar barra principal", ui_menu)
        act_show_toolbar.setCheckable(True)
        act_show_toolbar.setChecked(self._is_main_toolbar_visible())
        act_show_toolbar.toggled.connect(self._on_toggle_main_toolbar)
        ui_menu.addAction(act_show_toolbar)

        act_status_bar = self._ensure_toggle_status_bar_action()
        self._sync_status_bar_action_text()
        ui_menu.addAction(act_status_bar)

        beh_menu = menu.addMenu("Comportamiento")

        act_phase_chapters = QAction("Capítulos por fase...", menu)
        act_phase_chapters.triggered.connect(self._action_configure_phase_chapters)
        menu.addAction(act_phase_chapters)

        act_meta = QAction("Metadatos...", menu)
        act_meta.triggered.connect(self._action_edit_pdf_metadata)
        menu.addAction(act_meta)

        menu.addSeparator()

        act_allow_non_cte = QAction("Permitir capítulos no-CTE", beh_menu)
        act_allow_non_cte.setCheckable(True)
        act_allow_non_cte.setChecked(bool(getattr(self.config, "allow_non_cte_chapters", True)))
        act_allow_non_cte.toggled.connect(self._on_toggle_allow_non_cte_chapters)
        beh_menu.addAction(act_allow_non_cte)

        act_bring_struct = QAction("Al crear nueva fase, traer estructura de archivos", beh_menu)
        act_bring_struct.setCheckable(True)
        act_bring_struct.setChecked(bool(getattr(self.config, "copy_structure_on_new_phase", False)))
        act_bring_struct.toggled.connect(self._on_toggle_copy_structure_on_new_phase)
        beh_menu.addAction(act_bring_struct)

        act_inherit_meta = QAction("Heredar metadatos de fase actual", beh_menu)
        act_inherit_meta.setCheckable(True)
        act_inherit_meta.setChecked(bool(getattr(self.config, "inherit_metadata_on_new_phase", False)))
        act_inherit_meta.toggled.connect(self._on_toggle_inherit_metadata_on_new_phase)
        beh_menu.addAction(act_inherit_meta)

        act_enable_log = QAction("Activar log", beh_menu)
        act_enable_log.setCheckable(True)
        act_enable_log.setChecked(bool(getattr(self, "logging_enabled", False)))
        act_enable_log.toggled.connect(self._on_toggle_logging)
        beh_menu.addAction(act_enable_log)

        act_open_cfg_dir = QAction("Abrir carpeta de configuración", menu)
        act_open_cfg_dir.triggered.connect(self._action_open_config_folder)
        menu.addAction(act_open_cfg_dir)

        btn_top_left = self.btn_settings.mapToGlobal(QPoint(0, 0))
        menu_size = menu.sizeHint()
        target_pos = QPoint(btn_top_left.x(), btn_top_left.y() - menu_size.height())
        menu.exec(target_pos)

    def _set_logging_enabled_runtime(self, enabled: bool) -> None:
        self.logging_enabled = bool(enabled)
        self.log_path = get_log_file_path()
        apply_logging_enabled_state(self.logging_enabled)

    def _on_toggle_logging(self, checked: bool) -> None:
        enabled = bool(checked)
        self._set_logging_enabled_runtime(enabled)
        estado = "activado" if enabled else "desactivado"
        info = f"Registro de log {estado}."
        if enabled:
            LOGGER.info(info)
        self._save_user_app_config_values(activar_log=enabled)
        self.status_bar.showMessage(info)

    def _on_toggle_copy_structure_on_new_phase(self, checked: bool):
        self.config.copy_structure_on_new_phase = bool(checked)
        self._save_user_app_config_values(traer_estructura_al_crear_fase=bool(checked))
        estado = "activada" if checked else "desactivada"
        self.status_bar.showMessage(
            f"Opción 'Al crear nueva fase, traer estructura de archivos' {estado}."
        )

    def _action_configure_phase_chapters(self):
        def _on_convert_phase_from_dialog(phase_key: str) -> bool:
            target_p = self.config.get_phase_by_key(phase_key)
            if target_p is not None:
                target_p.is_custom = True
            self._refresh_structure_header()
            return True

        dlg = PhaseChaptersDialog(
            config=self.config,
            current_phase_key=self.config.active_phase_key,
            convert_to_non_cte_callback=_on_convert_phase_from_dialog,
            parent=self,
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        self.config.mark_dirty()
        new_phase_chapters, new_labels, converted_phases = dlg.get_result()
        self.config.phase_chapters = new_phase_chapters
        self.config.section_labels = new_labels
        for pk in converted_phases:
            p_obj = self.config.get_phase_by_key(pk)
            if p_obj is not None:
                p_obj.is_custom = True

        active_phase = self.config.get_active_phase()
        target_for_active = list(self.config.get_phase_minimum_chapters(active_phase.phase_key))
        for sec in self.config.get_main_sections(active_phase):
            if sec not in target_for_active:
                target_for_active.append(sec)

        plan = self.config.plan_structure_migration(target_for_active, active_phase)
        if plan.has_differences:
            authorized = self._confirm_structure_migration_dialog(
                plan=plan,
                accept_label="Aplicar cambios",
                reject_label="No cargar estructura",
                context_intro=(
                    f"La configuración de capítulos de '{active_phase.phase_title}' "
                    "difiere de la estructura actual."
                )
            )
            if not authorized:
                self._refresh_all()
                self.status_bar.showMessage("Capítulos por fase guardados sin modificar la estructura actual.")
                return

        self.config.apply_structure_migration(plan, active_phase)
        self.config.enforce_non_cte_policy_on_phase(
            active_phase,
            allow_conversion_callback=self._prompt_convert_phase_to_non_cte,
        )
        if self.current_section not in self.config.documentos:
            self.current_section = plan.first_target_section
        self._refresh_all()
        self.status_bar.showMessage("Capítulos mínimos por fase actualizados.")

    def _on_toggle_section_bookmarks(self, checked: bool):
        enabled = bool(checked)
        self.config.mark_dirty()
        self.config.add_section_cover_bookmarks = enabled
        self._save_user_app_config_values(marcadores_seccion=enabled)
        estado = "activados" if enabled else "desactivados"
        self.status_bar.showMessage(f"Marcadores por capítulo CTE {estado}.")

    def _on_toggle_file_bookmarks(self, checked: bool):
        enabled = bool(checked)
        self.config.mark_dirty()
        self.config.add_file_bookmarks = enabled
        self._save_user_app_config_values(marcadores_archivo=enabled)
        estado = "activados" if enabled else "desactivados"
        self.status_bar.showMessage(f"Marcadores por documento {estado}.")

    def _on_toggle_imported_bookmarks(self, checked: bool):
        enabled = bool(checked)
        self.config.mark_dirty()
        self.config.add_imported_bookmarks = enabled
        self._save_user_app_config_values(marcadores_importados=enabled)
        estado = "activados" if enabled else "desactivados"
        self.status_bar.showMessage(f"Marcadores de PDFs importados {estado}.")

    def _get_main_toolbar(self) -> Optional[QToolBar]:
        if hasattr(self, "main_toolbar") and isinstance(self.main_toolbar, QToolBar):
            return self.main_toolbar
        return self.findChild(QToolBar, "MainToolBar")

    def _is_main_toolbar_visible(self) -> bool:
        tb = self._get_main_toolbar()
        if tb is not None:
            return bool(tb.isVisible())
        return bool(getattr(self, "_show_main_toolbar_pref", False))

    def _on_toggle_main_toolbar(self, checked: bool) -> None:
        visible = bool(checked)
        self._show_main_toolbar_pref = visible
        self._apply_saved_toolbar_visibility()
        sb = getattr(self, "status_bar", None)
        self._save_user_app_config_values(
            mostrar_barra_estado=sb.isVisible() if sb is not None else self._is_status_bar_visible(),
            mostrar_barra_principal=visible,
        )
        if sb is not None:
            estado = "visible" if visible else "oculta"
            sb.showMessage(f"Barra principal {estado}.")

    def _on_toolbar_visibility_changed(self, visible: bool) -> None:
        new_vis = bool(visible)
        prev_vis = bool(getattr(self, "_show_main_toolbar_pref", False))
        self._show_main_toolbar_pref = new_vis
        if new_vis == prev_vis:
            return
        sb = getattr(self, "status_bar", None)
        self._save_user_app_config_values(
            mostrar_barra_estado=sb.isVisible() if sb is not None else self._is_status_bar_visible(),
            mostrar_barra_principal=new_vis,
        )
        if sb is not None:
            estado = "visible" if new_vis else "oculta"
            sb.showMessage(f"Barra principal {estado}.")

    def _on_toggle_section_covers(self, checked: bool):
        enabled = bool(checked)
        self.config.mark_dirty()
        self.config.add_section_covers = enabled
        self._save_user_app_config_values(portadas_capitulo=enabled)
        estado = "activadas" if enabled else "desactivadas"
        self.status_bar.showMessage(f"Portadas por capítulo {estado}.")

    def _on_toggle_page_numbers(self, checked: bool):
        enabled = bool(checked)
        self.config.mark_dirty()
        self.config.add_page_numbers = enabled
        self._save_user_app_config_values(numeracion_paginas=enabled)
        estado = "activada" if enabled else "desactivada"
        self.status_bar.showMessage(f"Numeración de páginas {estado}.")

    def _action_edit_pdf_metadata(self):
        dlg = MetadataDialog(
            self.config.pdf_metadata,
            self.config.project_name,
            self,
            user_config=self.user_config,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.config.pdf_metadata = dlg.get_metadata()
            self.config.mark_dirty()
            self._refresh_metadata_indicator()
            self.status_bar.showMessage("Metadatos del PDF actualizados.")

    def _create_toolbar(self):
        tb = QToolBar("Barra Principal")
        tb.setObjectName("MainToolBar")
        tb.setMovable(False)
        tb.visibilityChanged.connect(self._on_toolbar_visibility_changed)
        self.main_toolbar = tb
        self.addToolBar(tb)

        for entry in self._build_shared_menu_actions(self):
            if entry == "separator":
                tb.addSeparator()
            else:
                tb.addAction(entry)

        if getattr(self, "act_open_json", None) is not None:
            btn_open = tb.widgetForAction(self.act_open_json)
            if isinstance(btn_open, QToolButton):
                load_menu = self._create_load_project_menu(btn_open)
                load_menu.aboutToShow.connect(lambda m=load_menu: self._populate_load_json_menu(m))
                btn_open.setMenu(load_menu)
                btn_open.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

        # Por defecto oculta en la primera ejecución hasta aplicar la configuración persistida
        # tb.setVisible(False)

    def _show_hamburger_menu(self):
        menu = QMenu(self)

        for entry in self._build_shared_menu_actions(menu):
            if entry == "separator":
                menu.addSeparator()
            elif getattr(self, "act_open_json", None) is not None and entry is self.act_open_json:
                load_submenu = self._create_load_project_menu(menu)
                load_submenu.setTitle("Cargar proyecto...")
                load_submenu.aboutToShow.connect(
                    lambda m=load_submenu: self._populate_load_json_menu(m)
                )
                menu.addMenu(load_submenu)
            else:
                menu.addAction(entry)

        menu.addSeparator()

        act_about = QAction("Acerca de...", menu)
        act_about.triggered.connect(self._action_about)
        menu.addAction(act_about)

        act_exit = QAction("Salir", menu)
        act_exit.triggered.connect(self._action_exit)
        menu.addAction(act_exit)

        btn_bottom_right = self.btn_hamburger.mapToGlobal(
            QPoint(self.btn_hamburger.width(), self.btn_hamburger.height())
        )
        menu_width = menu.sizeHint().width()
        pos = QPoint(btn_bottom_right.x() - menu_width, btn_bottom_right.y())
        menu.exec(pos)

    def _action_about(self):
        # QMessageBox.about(
        #     self,
        #     f"Acerca de CROAR",
        #     f"<b>CROAR — {__appname__}</b><br>"
        #     f"Versión: {__version__} ({__date__})<br>"
        #     f"Autor: {__author__}<br><br>"
        #     "Herramienta para estructurar, organizar y compilar proyectos "
        #     "de arquitectura en PDF según el Código Técnico de la Edificación (CTE)."
        # )
        dlg = AboutDialog(self)
        dlg.exec()

    def _action_exit(self):
        self.close()

    def _make_kpi_card(self, title: str, initial_val: str, clickable_value: bool = False) -> QFrame:
        card = QFrame()
        card.setObjectName("KpiCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(2)

        lbl_t = QLabel(title)
        lbl_t.setObjectName("KpiTitle")
        if clickable_value:
            lbl_v = ClickableProjectLabel(initial_val, card)
            lbl_v.setObjectName("KpiValue")
        else:
            lbl_v = QLabel(initial_val, card)
            lbl_v.setObjectName("KpiValue")
        card.value_label = lbl_v

        lay.addWidget(lbl_t)
        lay.addWidget(lbl_v)
        return card

    def _apply_default_metadata_if_present(self) -> None:
        if not hasattr(self, "user_config") or self.user_config is None:
            return
        raw_default = self.user_config.get_profile_metadata("Por defecto")
        default_meta = PdfMetadataConfig.from_profile_dict(raw_default)
        if default_meta.has_any_value():
            self.config.apply_default_metadata_profile(default_meta)

    def _apply_ordered_phases_from_config(self) -> None:
        tab_order = getattr(self.config, "phase_tab_order", None)
        if not isinstance(tab_order, list) or not tab_order:
            return
        phase_map = {p.phase_key: p for p in self.config.phases}
        ordered = [phase_map[k] for k in tab_order if k in phase_map]
        for p in self.config.phases:
            if p.phase_key not in tab_order:
                ordered.append(p)
        if ordered:
            self.config.phases = ordered

    def _refresh_all(self):
        self._ensure_config_extensions()
        self._apply_ordered_phases_from_config()
        self.phase_tab_bar.rebuild_tabs(self.config.phases, self.config.active_phase_key)
        self._keep_plus_tab_last()
        self._apply_saved_toolbar_visibility()
        self._refresh_structure_header()
        self._refresh_tree()
        self._refresh_stack()
        self._refresh_kpis()

    def _format_compilation_summary(self) -> Tuple[str, str]:
        active_phase = self.config.get_active_phase()
        p_count = int(getattr(active_phase, "compilation_count", 0) or 0)
        p_date = str(getattr(active_phase, "last_compilation_date", "") or "").strip()
        g_count = int(getattr(self.config, "compilation_count", 0) or 0)
        g_date = str(getattr(self.config, "last_compilation_date", "") or "").strip()

        count_display = p_count if p_count > 0 else g_count
        date_display = p_date or g_date or "—"
        kpi_text = f"{count_display}  •  {date_display}"
        footer_text = f"Compilaciones: {count_display} (Total proyecto: {g_count}) | Última: {date_display}"
        return kpi_text, footer_text

    def _refresh_kpis(self):
        active_files, total_pages, errors, excluded_files = self.config.get_summary_stats()
        self.kpi_project.value_label.setText(self.config.project_name)
        self.kpi_sections.value_label.setText(str(len(self.config.get_main_sections())))
        self.kpi_files.value_label.setText(f"{active_files} / {excluded_files}")
        self.kpi_pages.value_label.setText(str(total_pages))

        kpi_comp, footer_comp = self._format_compilation_summary()
        self.kpi_compilations.value_label.setText(kpi_comp)
        self.lbl_compile_history.setText(footer_comp)

        if errors > 0:
            self.status_bar.showMessage(f"Atención: {errors} archivo(s) no localizado(s) en disco.")

    def _add_section_tree_row(self, sec: str, is_attachments: bool) -> QTreeWidgetItem:
        items = self.config.documentos[sec]
        total_cnt = len(items)
        active_cnt = sum(1 for i in items if i.included)
        label = self.config.get_section_label(sec)

        if is_attachments:
            text = f"📎  {label}   ({active_cnt}/{total_cnt} activos)"
        else:
            pages_cnt = sum(i.get_selected_page_count() for i in items if i.included)
            excl_cnt = sum(1 for i in items if not i.included)
            excl_label = f" | {excl_cnt} excl" if excl_cnt > 0 else ""
            text = f"📁  {label}   ({active_cnt} act{excl_label} | {pages_cnt} pág)"

        tree_item = QTreeWidgetItem(self.tree_sections)
        tree_item.setText(0, text)
        tree_item.setData(0, Qt.ItemDataRole.UserRole, sec)

        if sec == self.current_section:
            self.tree_sections.setCurrentItem(tree_item)
        return tree_item

    def _refresh_tree(self):
        self.tree_sections.blockSignals(True)
        self.tree_sections.clear()

        sections = self.config.get_sections()
        if self.current_section not in sections and sections:
            self.current_section = sections[0]

        for sec in self.config.get_main_sections():
            self._add_section_tree_row(sec, is_attachments=False)

        sep_item = QTreeWidgetItem(self.tree_sections)
        sep_item.setText(0, "")
        sep_item.setFlags(Qt.ItemFlag.NoItemFlags)
        sep_item.setData(0, Qt.ItemDataRole.UserRole, None)

        self._add_section_tree_row(self.config.ATTACHMENTS_SECTION, is_attachments=True)

        self.tree_sections.blockSignals(False)
        self._refresh_structure_header()

    def _refresh_stack(self):
        selected_row = self.list_stack.currentRow()
        self.list_stack.clear()

        sec = self.current_section
        is_att = self._is_attachments_section(sec)
        self.list_stack.set_attachments_mode(is_att)

        if is_att:
            self.config.sort_attachments()
            self.lbl_active_section.setText(f"SECCIÓN: {self.config.get_section_label(sec)}")
            self.btn_add_pdf.setText("+ Añadir archivo(s)")
            self.btn_move_up.setVisible(False)
            self.btn_move_down.setVisible(False)
            self.lbl_hint.setText(
                "Arrastre cualquier tipo de archivo aquí (orden alfabético por nombre) o use clic derecho."
            )
        else:
            self.lbl_active_section.setText(f"CAPÍTULO ACTIVO: {self.config.get_section_label(sec)}")
            self.btn_add_pdf.setText("+ Añadir PDF(s)")
            self.btn_move_up.setVisible(True)
            self.btn_move_down.setVisible(True)
            self.lbl_hint.setText(
                "Arrastre archivos .pdf aquí, reordene documentos o use clic derecho sobre capítulos/documentos."
            )

        items = self.config.documentos.get(sec, [])

        for idx, doc_item in enumerate(items):
            list_item = QListWidgetItem(self.list_stack)
            list_item.setData(Qt.ItemDataRole.UserRole, idx)

            card = DocumentCardWidget(idx, doc_item, is_attachments=is_att)
            card.range_edited.connect(self._on_doc_range_edited)
            card.inclusion_toggled.connect(self._on_doc_inclusion_toggled)
            card.bookmark_toggled.connect(self._on_doc_bookmark_toggled)
            card.description_edited.connect(self._on_doc_description_edited)

            list_item.setSizeHint(QSize(card.sizeHint().width(), 88))
            self.list_stack.addItem(list_item)
            self.list_stack.setItemWidget(list_item, card)

        if 0 <= selected_row < self.list_stack.count():
            self.list_stack.setCurrentRow(selected_row)

        self.list_stack.refresh_selection_states()

    def closeEvent(self, event):
        if self._confirm_discard_unsaved_changes("Salir"):
            self._save_user_app_config_values(
                mostrar_barra_principal=self._is_main_toolbar_visible(),
                mostrar_barra_estado=self._is_status_bar_visible(),
            )
            event.accept()
        else:
            event.ignore()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
            self._handle_dropped_paths_on_section(self.current_section, paths)
            event.acceptProposedAction()

    def showEvent(self, event):
        super().showEvent(event)
        self._apply_saved_toolbar_visibility()
        self._apply_saved_status_bar_visibility()

    def _handle_dropped_paths_on_section(self, target_section: str, paths: List[str]):
        if not paths:
            return
        section = target_section if target_section in self.config.documentos else self.current_section
        is_att = (section == self.config.ATTACHMENTS_SECTION)
        added_count = 0

        for p in paths:
            lower = p.lower()
            if lower.endswith(".json") and not is_att:
                self._load_json_path(p)
                return
            if is_att or lower.endswith(".pdf"):
                self.config.add_document(section, p)
                added_count += 1

        if added_count > 0:
            LOGGER.info("Añadidos %d archivo(s) por Drag&Drop a '%s'.", added_count, section)
            self._set_current_section(section)
            self._refresh_all()
            self.status_bar.showMessage(
                f"Añadido(s) {added_count} archivo(s) a '{self.config.get_section_label(section)}'."
            )

    def _on_section_selected(self, current: QTreeWidgetItem, _previous: QTreeWidgetItem):
        if current:
            sec = current.data(0, Qt.ItemDataRole.UserRole)
            if sec and sec != self.current_section:
                self._set_current_section(str(sec))
                self._refresh_stack()

    def _on_rows_reordered(self, old_idx: int, new_idx: int):
        if self._is_attachments_section():
            return
        if self.config.reorder_document(self.current_section, old_idx, new_idx):
            self._refresh_all()
            self.list_stack.setCurrentRow(new_idx)
            self.status_bar.showMessage(
                f"Orden actualizado en '{self.config.get_section_label(self.current_section)}'."
            )

    def _move_selected_doc(self, delta: int):
        if self._is_attachments_section():
            return
        row = self.list_stack.currentRow()
        if row < 0:
            return
        new_row = row + delta
        if self.config.reorder_document(self.current_section, row, new_row):
            self._refresh_all()
            self.list_stack.setCurrentRow(new_row)

    def _on_doc_range_edited(self, index: int, new_range: str):
        if self._is_attachments_section():
            return
        items = self.config.documentos.get(self.current_section, [])
        if 0 <= index < len(items):
            doc_item = items[index]
            try:
                if doc_item.exists and doc_item.total_pages > 0:
                    parse_page_ranges(new_range, doc_item.total_pages)
                doc_item.page_range = new_range or "all"
                self.config.mark_dirty()
                self._refresh_all()
                self.status_bar.showMessage(f"Rango actualizado a '{doc_item.page_range}'.")
            except ValueError as err:
                LOGGER.warning("Rango inválido '%s' en '%s': %s", new_range, doc_item.file_path, err)
                QMessageBox.warning(self, "Rango de páginas inválido", str(err))
                self._refresh_stack()

    def _on_doc_inclusion_toggled(self, index: int, checked: bool):
        items = self.config.documentos.get(self.current_section, [])
        if 0 <= index < len(items):
            items[index].included = checked
            self.config.mark_dirty()
            self._refresh_tree()
            self._refresh_stack()
            self._refresh_kpis()
            estado = "incluido en" if checked else "excluido temporalmente de"
            self.status_bar.showMessage(f"Archivo '{Path(items[index].file_path).name}' {estado} el proyecto.")

    def _on_doc_bookmark_toggled(self, index: int, checked: bool):
        if self._is_attachments_section():
            return
        items = self.config.documentos.get(self.current_section, [])
        if 0 <= index < len(items):
            items[index].generate_bookmarks = checked
            self.config.mark_dirty()
            self._refresh_stack()
            estado = "generará marcador propio" if checked else "NO generará marcador propio (hijos suben)"
            self.status_bar.showMessage(f"'{items[index].bookmark_title}': {estado}.")

    def _on_doc_description_edited(self, index: int, new_desc: str):
        items = self.config.documentos.get(self.current_section, [])
        if 0 <= index < len(items):
            items[index].description = new_desc
            self.config.mark_dirty()
            self._refresh_stack()
            self.status_bar.showMessage("Descripción actualizada.")

    def _show_section_context_menu(self, pos: QPoint):
        item = self.tree_sections.itemAt(pos)
        menu = QMenu(self)

        act_add_sec = menu.addAction("➕ Nuevo capítulo / sección...")
        act_add_sec.triggered.connect(self._action_add_section)

        restore_menu = menu.addMenu("↺ Restaurar")
        act_restore_order = restore_menu.addAction("Restaurar orden CTE")
        act_restore_order.triggered.connect(self._action_restore_natural_order)

        act_restore_default = restore_menu.addAction("Restaurar estructura por defecto")
        act_restore_default.triggered.connect(self._action_restore_default_structure)

        if item:
            sec = item.data(0, Qt.ItemDataRole.UserRole)
            if sec:
                sec_label = self.config.get_section_label(sec)
                is_attachments = (sec == self.config.ATTACHMENTS_SECTION)
                main_secs = self.config.get_main_sections()

                menu.addSeparator()

                add_label = "Añadir archivo(s)" if is_attachments else f"Añadir PDF(s) a '{sec_label}'..."
                act_add_pdf = menu.addAction(f"📄 {add_label}")
                act_add_pdf.triggered.connect(lambda: self._action_add_files(sec))

                if not is_attachments:
                    idx_main = main_secs.index(sec) if sec in main_secs else -1

                    act_sec_up = menu.addAction("▲ Subir capítulo")
                    act_sec_up.setEnabled(idx_main > 0)
                    act_sec_up.triggered.connect(lambda: self._action_move_section(sec, -1))

                    act_sec_down = menu.addAction("▼ Bajar capítulo")
                    act_sec_down.setEnabled(0 <= idx_main < len(main_secs) - 1)
                    act_sec_down.triggered.connect(lambda: self._action_move_section(sec, 1))

                    pos_menu = menu.addMenu("↕ Mover capítulo a posición...")
                    for target_idx, other_sec in enumerate(main_secs):
                        act_p = pos_menu.addAction(
                            f"{target_idx + 1}. {self.config.get_section_label(other_sec)}"
                        )
                        act_p.setEnabled(target_idx != idx_main)
                        act_p.triggered.connect(
                            lambda checked=False, s=sec, ti=target_idx: self._action_move_section_to(s, ti)
                        )

                    menu.addSeparator()

                    act_rename = menu.addAction("✏️ Renombrar capítulo...")
                    act_rename.triggered.connect(lambda: self._action_rename_section(sec))

                act_clear = menu.addAction("🧹 Vaciar documentos del capítulo")
                act_clear.triggered.connect(lambda: self._action_clear_section(sec))

                # if not self.config.is_protected_section(sec) and len(main_secs) > 1:
                if not is_attachments and len(main_secs) > 1:
                    menu.addSeparator()
                    act_del = menu.addAction("🗑️ Eliminar capítulo")
                    act_del.triggered.connect(lambda: self._action_remove_section(sec))

        menu.exec(self.tree_sections.viewport().mapToGlobal(pos))

    def _show_document_context_menu(self, pos: QPoint):
        item = self.list_stack.itemAt(pos)
        is_att = self._is_attachments_section()
        menu = QMenu(self)

        add_text = "➕ Añadir archivo(s)" if is_att else "➕ Añadir archivo(s) PDF aquí..."
        act_add = menu.addAction(add_text)
        act_add.triggered.connect(self._action_add_files)

        if not item:
            menu.exec(self.list_stack.viewport().mapToGlobal(pos))
            return

        row = self.list_stack.row(item)
        self.list_stack.setCurrentRow(row)
        doc_item = self.config.documentos[self.current_section][row]
        can_transfer = (not is_att) or is_pdf_file(doc_item.file_path)

        act_open_sys = menu.addAction("🚀 Abrir con aplicación del sistema")
        act_open_sys.setEnabled(doc_item.exists)
        act_open_sys.triggered.connect(lambda: self._action_open_with_system(doc_item))

        menu.addSeparator()

        if not is_att:
            act_preview = menu.addAction("👁️ Inspeccionar páginas y texto...")
            act_preview.triggered.connect(self._action_preview_selected)

            act_range = menu.addAction("📑 Editar rango de páginas (ej. 1-3, 5, 8-10)...")
            act_range.triggered.connect(lambda: self._action_edit_range_dialog(row))

            act_bm = menu.addAction("🔖 Editar título en marcador / índice...")
            act_bm.triggered.connect(lambda: self._action_edit_bookmark_dialog(row))

            act_gen_bm = menu.addAction(
                "🔖 Desactivar marcador propio (subir hijos)"
                if doc_item.generate_bookmarks
                else "🔖 Activar marcador propio del documento"
            )
            act_gen_bm.triggered.connect(
                lambda: self._on_doc_bookmark_toggled(row, not doc_item.generate_bookmarks)
            )

        act_desc = menu.addAction("📝 Editar descripción...")
        act_desc.triggered.connect(lambda: self._action_edit_description_dialog(row))

        act_replace = menu.addAction("🔄 Reemplazar archivo...")
        act_replace.triggered.connect(lambda: self._action_replace_file(row))

        if not is_att:
            act_dup = menu.addAction("📋 Duplicar en este capítulo (para otro rango)")
            act_dup.triggered.connect(lambda: self._action_duplicate_doc(row))

        if can_transfer:
            menu.addSeparator()
            move_menu = menu.addMenu("➡️ Mover a capítulo")
            for target_sec in self.config.get_sections():
                if target_sec != self.current_section:
                    act_m = move_menu.addAction(self.config.get_section_label(target_sec))
                    act_m.triggered.connect(
                        lambda checked=False, dst=target_sec: self._action_move_doc_section(row, dst)
                    )

            copy_menu = menu.addMenu("📑 Copiar a capítulo")
            for target_sec in self.config.get_sections():
                if target_sec != self.current_section:
                    act_c = copy_menu.addAction(self.config.get_section_label(target_sec))
                    act_c.triggered.connect(
                        lambda checked=False, dst=target_sec: self._action_copy_doc_section(row, dst)
                    )

        if not is_att:
            menu.addSeparator()
            act_up = menu.addAction("▲ Subir posición")
            act_up.setEnabled(row > 0)
            act_up.triggered.connect(lambda: self._move_selected_doc(-1))

            act_down = menu.addAction("▼ Bajar posición")
            act_down.setEnabled(row < len(self.config.documentos[self.current_section]) - 1)
            act_down.triggered.connect(lambda: self._move_selected_doc(1))

        menu.addSeparator()

        if not doc_item.exists:
            act_reloc = menu.addAction("🔍 Reubicar archivo perdido...")
            act_reloc.triggered.connect(lambda: self._action_relocate_file(row))

        act_toggle = menu.addAction(
            "⏸️ Excluir temporalmente de la compilación"
            if doc_item.included
            else "▶️ Incluir de nuevo en la compilación"
        )
        act_toggle.triggered.connect(lambda: self._on_doc_inclusion_toggled(row, not doc_item.included))

        act_remove = menu.addAction("🗑️ Eliminar de la lista")
        act_remove.triggered.connect(lambda: self._action_remove_doc(row))

        menu.exec(self.list_stack.viewport().mapToGlobal(pos))

    def _action_replace_file(self, row: int):
        section = self.current_section
        items = self.config.documentos.get(section, [])
        if not (0 <= row < len(items)):
            return

        doc_item = items[row]
        is_att = self._is_attachments_section(section)
        file_filter = "Todos los archivos (*.*)" if is_att else "Archivos PDF (*.pdf)"
        dialog_title = (
            f"Reemplazar archivo adjunto: {Path(doc_item.file_path).name}"
            if is_att
            else f"Reemplazar PDF: {Path(doc_item.file_path).name}"
        )

        new_path, _ = QFileDialog.getOpenFileName(self, dialog_title, "", file_filter)
        if not new_path:
            return

        new_row = self.config.replace_document(section, row, new_path)
        if new_row is None:
            return

        LOGGER.info(
            "Reemplazado archivo en '%s' (fila %d -> %d): '%s'",
            section, row, new_row, new_path
        )
        self._set_current_section(section)
        self._refresh_all()

        if 0 <= new_row < self.list_stack.count():
            self.list_stack.setCurrentRow(new_row)
            self.list_stack.scrollToItem(self.list_stack.item(new_row))
            self.list_stack.refresh_selection_states()

        self.status_bar.showMessage(
            f"Archivo reemplazado por '{Path(new_path).name}' (marcador conservado)."
        )

    def _action_open_with_system(self, doc_item: DocumentItem):
        if not doc_item.exists:
            QMessageBox.warning(self, "Archivo no encontrado", "El archivo no existe en disco.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(doc_item.file_path))

    def _action_on_double_click(self):
        if not self._is_attachments_section():
            self._action_preview_selected()

    def _action_move_section(self, sec: str, delta: int):
        if self.config.move_section(sec, delta):
            self._refresh_all()
            self.status_bar.showMessage(
                f"Capítulo '{self.config.get_section_label(sec)}' reordenado (fase NO-CTE)."
            )

    def _action_move_section_to(self, sec: str, target_main_idx: int):
        if self.config.move_section_to_index(sec, target_main_idx):
            self._refresh_all()
            self.status_bar.showMessage(
                f"Capítulo '{self.config.get_section_label(sec)}' movido a posición {target_main_idx + 1} (fase NO-CTE)."
            )

    def _confirm_structure_migration_dialog(
        self,
        plan: StructureMigrationPlan,
        accept_label: str,
        reject_label: str,
        context_intro: str
    ) -> bool:
        """Muestra un único diálogo informativo con los cambios previstos y la decisión del usuario."""
        first_label = self.config.get_section_label(plan.first_target_section)
        lines: List[str] = [
            context_intro,
            "",
        ]

        if not plan.has_similarities:
            lines.append(
                f"No se han encontrado capítulos coincidentes. Si autoriza el cambio, todos los "
                f"documentos de capítulos se cargarán en '{first_label}'."
            )
        else:
            lines.append(
                "Se han encontrado capítulos coincidentes: se conservará el orden previo de los "
                f"documentos en los capítulos mantenidos, y los documentos de capítulos que ya no "
                f"existan pasarán al final de '{first_label}'."
            )

        lines.append("Los archivos de 'ADJUNTOS (NO VISABLES)' se mantendrán en Adjuntos.")

        if plan.changes_summary:
            lines.append("")
            lines.append("Cambios previstos:")
            for ch in plan.changes_summary:
                lines.append(f"• {ch}")

        msg_box = QMessageBox(self)
        msg_box.setIcon(QMessageBox.Icon.Warning)
        msg_box.setWindowTitle("Cambios en la estructura documental")
        msg_box.setText("\n".join(lines))
        btn_apply = msg_box.addButton(accept_label, QMessageBox.ButtonRole.AcceptRole)
        btn_cancel = msg_box.addButton(reject_label, QMessageBox.ButtonRole.RejectRole)
        msg_box.setDefaultButton(btn_cancel)
        msg_box.exec()

        return msg_box.clickedButton() == btn_apply

    def _execute_structure_restore(self, target_sections: List[str], success_msg: str):
        """
        Comprueba diferencias entre la estructura actual y `target_sections`,
        muestra un único diálogo informativo con opción de no cargar si hay cambios,
        y aplica la migración respetando `adjuntos`.
        """
        plan = self.config.plan_structure_migration(target_sections)

        if not plan.has_differences:
            self.config.apply_structure_migration(plan)
            self._refresh_all()
            self.status_bar.showMessage(success_msg)
            return

        authorized = self._confirm_structure_migration_dialog(
            plan=plan,
            accept_label="Restaurar estructura",
            reject_label="No cargar estructura",
            context_intro="La estructura de capítulos actual difiere de la estructura que se va a cargar."
        )
        if not authorized:
            self.status_bar.showMessage("Restauración cancelada; se mantuvo la estructura actual.")
            return

        self.config.apply_structure_migration(plan)
        if self.current_section not in self.config.documentos:
            self.current_section = plan.first_target_section
        self._refresh_all()
        self.status_bar.showMessage(success_msg)

    def _action_restore_natural_order(self):
        self._execute_structure_restore(
            self.config.compute_natural_target_sections(),
            "Orden natural de fase restaurado ('Adjuntos' al final)."
        )

    def _action_restore_default_structure(self):
        self._execute_structure_restore(
            self.config.compute_default_target_sections(),
            "Estructura de capítulos por defecto de la fase restaurada ('Adjuntos' al final)."
        )

    def _validate_chapter_change_for_active_phase(self, key: str, raw_label: str) -> bool:
        """
        Valida si un capítulo nuevo o renombrado cumple la política CTE / NO-CTE de la fase activa.
        Si `allow_non_cte_chapters` está desactivado y el capítulo no es CTE, pregunta al usuario
        si desea convertir la fase a NO-CTE o cancelar la operación.
        """
        if bool(getattr(self.config, "allow_non_cte_chapters", True)):
            return True

        active_phase = self.config.get_active_phase()
        predef = self.config.get_predefined_chapters_for_phase(active_phase.phase_key) or []
        if predef and sanitize_section_key(key) in {sanitize_section_key(c) for c in predef}:
            return True

        return self._prompt_convert_phase_to_non_cte(active_phase, [sanitize_section_key(key)])

    def _action_add_section(self):
        name, ok = QInputDialog.getText(
            self, "Nuevo Capítulo", "Nombre de la nueva sección (ej. anexos_calculo):"
        )
        if ok and name.strip():
            key = sanitize_section_key(name)
            if key == self.config.ATTACHMENTS_SECTION:
                QMessageBox.warning(self, "Aviso", "El nombre 'adjuntos' está reservado al final del proyecto.")
                return
            if not self._validate_chapter_change_for_active_phase(key, name):
                self.status_bar.showMessage("Creación de capítulo NO-CTE cancelada.")
                return
            if self.config.add_section(name):
                self._set_current_section(key)
                self._refresh_all()
                self.status_bar.showMessage(
                    f"Capítulo '{self.config.get_section_label(key)}' creado (fase NO-CTE)."
                )
            else:
                QMessageBox.warning(self, "Aviso", "La sección ya existe o el nombre no es válido.")

    def _action_rename_section(self, old_sec: str):
        if old_sec == self.config.ATTACHMENTS_SECTION:
            return
        current_label = self.config.get_section_label(old_sec)
        name, ok = QInputDialog.getText(
            self, "Renombrar Capítulo", f"Nuevo nombre para '{current_label}':", text=current_label
        )
        if ok and name.strip():
            new_key = sanitize_section_key(name)
            if not self._validate_chapter_change_for_active_phase(new_key, name):
                self.status_bar.showMessage("Renombrado de capítulo NO-CTE cancelado.")
                return
            if self.config.rename_section(old_sec, name):
                if self.current_section == old_sec:
                    self._set_current_section(new_key)
                self._refresh_all()
                self.status_bar.showMessage(
                    f"Capítulo renombrado a '{self.config.get_section_label(new_key)}' (fase NO-CTE)."
                )
            else:
                QMessageBox.warning(self, "Aviso", "No se pudo renombrar la sección.")

    def _action_clear_section(self, sec: str):
        if not self.config.documentos.get(sec):
            return
        reply = QMessageBox.question(
            self, "Vaciar Capítulo", f"¿Eliminar todos los documentos de '{self.config.get_section_label(sec)}'?"
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.config.documentos[sec].clear()
            self.config.mark_dirty()
            self._refresh_all()

    def _action_remove_section(self, sec: str):
        if self._is_attachments_section(sec):
            return

        main_secs = self.config.get_main_sections()
        if len(main_secs) <= 1:
            QMessageBox.warning(
                self,
                "Aviso",
                "Cada fase debe conservar al menos un capítulo principal."
            )
            return

        active_phase = self.config.get_active_phase()
        sec_label = self.config.get_section_label(sec)
        predef = self.config.get_predefined_chapters_for_phase(active_phase.phase_key) or []
        is_cte_default = sanitize_section_key(sec) in {sanitize_section_key(c) for c in predef}

        extra_msg = (
            "\n\nNota: Este capítulo forma parte de la estructura CTE por defecto; "
            "al eliminarlo, la fase pasará a NO-CTE."
            if is_cte_default
            else ""
        )

        reply = QMessageBox.question(
            self,
            "Eliminar Capítulo",
            f"¿Eliminar el capítulo '{sec_label}' y su lista de documentos?{extra_msg}"
        )
        if reply == QMessageBox.StandardButton.Yes:
            if self.config.remove_section(sec, active_phase):
                if self.current_section == sec:
                    remaining = self.config.get_main_sections(active_phase)
                    self._set_current_section(remaining[0] if remaining else self.config.ATTACHMENTS_SECTION, active_phase)
                self._refresh_all()
                mode_txt = " (fase pasa a NO-CTE)" if not self.config.is_phase_structure_cte(active_phase) else ""
                self.status_bar.showMessage(f"Capítulo '{sec_label}' eliminado{mode_txt}.")

    def _action_add_files(self, target_section: Optional[str] = None):
        sec = target_section or self.current_section
        is_att = (sec == self.config.ATTACHMENTS_SECTION)
        file_filter = "Todos los archivos (*.*)" if is_att else "Archivos PDF (*.pdf)"
        dialog_title = (
            "Seleccionar archivos adjuntos"
            if is_att
            else f"Seleccionar archivos PDF para {self.config.get_section_label(sec)}"
        )
        files, _ = QFileDialog.getOpenFileNames(self, dialog_title, "", file_filter)
        if files:
            for f in files:
                self.config.add_document(sec, f)
            LOGGER.info("Añadidos %d archivo(s) vía diálogo a '%s'.", len(files), sec)
            self._set_current_section(sec)
            self._refresh_all()
            self.status_bar.showMessage(
                f"{len(files)} archivo(s) añadidos a '{self.config.get_section_label(sec)}'."
            )

    def _action_duplicate_doc(self, row: int):
        if self._is_attachments_section():
            return
        if self.config.duplicate_document(self.current_section, row):
            self._refresh_all()
            self.list_stack.setCurrentRow(row + 1)
            self.status_bar.showMessage("Documento duplicado. Edite su rango de páginas.")

    def _action_move_doc_section(self, row: int, dst_section: str):
        if self.config.move_document_to_section(self.current_section, row, dst_section):
            self._refresh_all()
            self.status_bar.showMessage(
                f"Documento movido a '{self.config.get_section_label(dst_section)}'."
            )

    def _action_copy_doc_section(self, row: int, dst_section: str):
        if self.config.copy_document_to_section(self.current_section, row, dst_section):
            self._refresh_all()
            self.status_bar.showMessage(
                f"Documento copiado a '{self.config.get_section_label(dst_section)}'."
            )

    def _action_remove_doc(self, row: int):
        if self.config.remove_document(self.current_section, row):
            self._refresh_all()

    def _action_edit_range_dialog(self, row: int):
        if self._is_attachments_section():
            return
        doc_item = self.config.documentos[self.current_section][row]
        new_range, ok = QInputDialog.getText(
            self,
            "Seleccionar Rango de Páginas",
            f"Archivo: {Path(doc_item.file_path).name} (Total: {doc_item.total_pages} pág.)\n"
            "Introduzca 'all' o rangos discontinuos (ej: 1-3, 5, 8-12):",
            text=doc_item.page_range
        )
        if ok:
            self.config.mark_dirty()
            self._on_doc_range_edited(row, new_range.strip())

    def _action_edit_bookmark_dialog(self, row: int):
        if self._is_attachments_section():
            return
        doc_item = self.config.documentos[self.current_section][row]
        new_bm, ok = QInputDialog.getText(
            self,
            "Título de Marcador",
            "Título que aparecerá en el índice de marcadores del PDF:",
            text=doc_item.bookmark_title
        )
        if ok and new_bm.strip():
            doc_item.bookmark_title = new_bm.strip()
            self.config.mark_dirty()
            self._refresh_stack()

    def _action_edit_description_dialog(self, row: int):
        doc_item = self.config.documentos[self.current_section][row]
        new_desc, ok = QInputDialog.getText(
            self,
            "Descripción del archivo",
            f"Archivo: {Path(doc_item.file_path).name}\nDescripción:",
            text=doc_item.description
        )
        if ok:
            self._on_doc_description_edited(row, new_desc.strip())

    def _action_relocate_file(self, row: int):
        doc_item = self.config.documentos[self.current_section][row]
        new_path, _ = QFileDialog.getOpenFileName(
            self, "Localizar archivo", "", "Todos los archivos (*.*)"
        )
        if new_path:
            doc_item.file_path = str(Path(new_path))
            doc_item.refresh_metadata()
            self.config.mark_dirty()
            self._refresh_all()

    def _action_preview_selected(self):
        if self._is_attachments_section():
            return
        row = self.list_stack.currentRow()
        if row < 0:
            return
        doc_item = self.config.documentos[self.current_section][row]
        if not doc_item.exists:
            QMessageBox.warning(self, "Error", "El archivo PDF no existe en la ruta especificada.")
            return
        dlg = PreviewDialog(doc_item, self)
        dlg.exec()

    def _action_verify_all_files(self):
        for phase in self.config.phases:
            for items in phase.documentos.values():
                for item in items:
                    item.refresh_metadata()
        self._refresh_all()
        _, _, errors, _ = self.config.get_summary_stats()
        if errors == 0:
            QMessageBox.information(self, "Verificación correcta", "Todos los archivos están accesibles.")
        else:
            QMessageBox.warning(
                self, "Archivos faltantes", f"Se detectaron {errors} archivo(s) no encontrados en disco."
            )

    def _action_new_project(self):
        if not self._confirm_discard_unsaved_changes("Nuevo proyecto"):
            return

        reply = QMessageBox.question(
            self, "Nuevo Proyecto", "¿Reiniciar el proyecto y sus fases a los valores por defecto?"
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.config.reset_to_default()
            self._ensure_config_extensions()
            self._apply_default_metadata_if_present()
            self.config.mark_clean()
            secs = self.config.get_sections()
            self._set_current_section(secs[0] if secs else "memoria")
            self._refresh_all()
            self.status_bar.showMessage("Nuevo proyecto iniciado.")

    def _action_rename_project(self):
        """
        Muestra un cuadro de diálogo para que el usuario pueda renombrar
        el proyecto.
        """
        dialog = QInputDialog(self)
        dialog.setWindowTitle("Nombre del Proyecto")
        dialog.setLabelText("Identificador del proyecto:")
        dialog.setTextValue(self.config.project_name)
        dialog.resize(600, dialog.sizeHint().height())

        ok: int = dialog.exec()
        name: str = dialog.textValue() if ok else ""

        if ok and name.strip():
            self.config.project_name = name.strip()
            self.config.mark_dirty()
            self._refresh_kpis()
            self.status_bar.showMessage(f"Nombre del proyecto actualizado a '{self.config.project_name}'.")

    def _populate_load_json_menu(self, target_menu: QMenu) -> None:
        """
        Rellena `target_menu` con la acción 'Abrir...' y los proyectos recientes
        (hasta 10) para reutilizarlo tanto en el botón de la barra como en el
        submenú del menú hamburguesa.
        """
        if hasattr(self, "user_config") and self.user_config is not None:
            self.user_config.ensure_initialized()

        target_menu.clear()

        act_open_dialog = target_menu.addAction("Abrir...")
        act_open_dialog.triggered.connect(self._open_json_file_dialog)

        recents: List[str] = []
        if hasattr(self, "user_config") and self.user_config is not None:
            recents = self.user_config.get_recent_files()[:10]

        if recents:
            target_menu.addSeparator()
            for raw_path in recents:
                file_name = Path(raw_path).name or raw_path
                act_recent = target_menu.addAction(file_name)
                act_recent.setToolTip(raw_path)
                act_recent.triggered.connect(
                    lambda checked=False, p=raw_path: self._handle_recent_json_clicked(p)
                )

    def _persist_visual_and_compile_state_to_json(self, json_path: Path) -> None:
        """Persiste en el JSON la organización visual, historial de compilación y opciones de fase."""
        if not json_path.is_file():
            return
        try:
            with json_path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return

            self._sync_phase_order_from_tab_bar()
            active_phase = self.config.get_active_phase()
            from datetime import datetime
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            data["fase_activa"] = self.config.active_phase_key
            data["organizacion_visual"] = {
                "orden_pestanas_fases": [p.phase_key for p in self.config.phases],
                "capitulo_activo": self.current_section,
                "orden_capitulos_fase_activa": self.config.get_main_sections(active_phase),
                "permitir_capitulos_no_cte": bool(getattr(self.config, "allow_non_cte_chapters", True)),
                "traer_estructura_al_crear_fase": bool(getattr(self.config, "copy_structure_on_new_phase", False)),
            }
            data["historial_compilacion"] = {
                "num_compilaciones": int(getattr(self.config, "compilation_count", 0) or 0),
                "ultima_compilacion": str(getattr(self.config, "last_compilation_date", "") or now_str),
            }

            fases_obj = data.get("fases")
            if isinstance(fases_obj, dict):
                for p in self.config.phases:
                    if p.phase_key in fases_obj and isinstance(fases_obj[p.phase_key], dict):
                        fases_obj[p.phase_key]["es_personalizada"] = self._is_custom_phase(p)
                        fases_obj[p.phase_key]["orden_capitulos"] = self.config.get_main_sections(p)
                        fases_obj[p.phase_key]["historial_compilacion"] = {
                            "num_compilaciones": int(getattr(p, "compilation_count", 0) or 0),
                            "ultima_compilacion": str(getattr(p, "last_compilation_date", "") or ""),
                        }

            with json_path.open("w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
        except Exception as exc:
            LOGGER.warning("No se pudo actualizar metadatos visuales/compilación en '%s': %s", json_path, exc)

    def _restore_visual_and_compile_state_from_json(
        self, bundle: LoadedJsonBundle, json_path: Optional[Path] = None
    ) -> None:
        """Restaura ajustes visuales, historial de compilación y estado de fases tras cargar un JSON."""
        self._ensure_config_extensions()

        self.config.allow_non_cte_chapters = bool(
            getattr(bundle, "allow_non_cte_chapters", True)
        )
        self.config.copy_structure_on_new_phase = bool(
            getattr(bundle, "copy_structure_on_new_phase", False)
        )
        self.config.phase_tab_order = list(
            getattr(
                bundle,
                "phase_tab_order",
                [p.phase_key for p in self.config.phases],
            )
        )
        self.config.compilation_count = int(
            getattr(bundle, "compilation_count", 0) or 0
        )
        self.config.last_compilation_date = str(
            getattr(bundle, "last_compilation_date", "") or ""
        )

        # Lectura complementaria directa del JSON si se dispone de la ruta
        target_path = json_path or getattr(bundle, "config_file_path", None)
        if target_path and Path(target_path).is_file():
            try:
                with Path(target_path).open("r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    vis = data.get("organizacion_visual")
                    if isinstance(vis, dict):
                        if "permitir_capitulos_no_cte" in vis:
                            self.config.allow_non_cte_chapters = bool(
                                vis["permitir_capitulos_no_cte"]
                            )
                        if "traer_estructura_al_crear_fase" in vis:
                            self.config.copy_structure_on_new_phase = bool(
                                vis["traer_estructura_al_crear_fase"]
                            )
                        tab_order = vis.get("orden_pestanas_fases")
                        if isinstance(tab_order, list) and tab_order:
                            self.config.phase_tab_order = [
                                sanitize_section_key(str(k)) for k in tab_order if k
                            ]

                    hist = data.get("historial_compilacion")
                    if isinstance(hist, dict):
                        self.config.compilation_count = int(
                            hist.get("num_compilaciones", self.config.compilation_count) or 0
                        )
                        self.config.last_compilation_date = str(
                            hist.get("ultima_compilacion", self.config.last_compilation_date) or ""
                        )

                    fases_obj = data.get("fases")
                    if isinstance(fases_obj, dict):
                        for p in self.config.phases:
                            p_raw = fases_obj.get(p.phase_key)
                            if isinstance(p_raw, dict):
                                if "es_personalizada" in p_raw:
                                    p.is_custom = bool(p_raw["es_personalizada"])
                                p_hist = p_raw.get("historial_compilacion")
                                if isinstance(p_hist, dict):
                                    p.compilation_count = int(
                                        p_hist.get("num_compilaciones", p.compilation_count) or 0
                                    )
                                    p.last_compilation_date = str(
                                        p_hist.get("ultima_compilacion", p.last_compilation_date) or ""
                                    )
                                p_cap_order = p_raw.get("orden_capitulos")
                                if isinstance(p_cap_order, list) and p_cap_order:
                                    clean_order = [
                                        sanitize_section_key(str(s))
                                        for s in p_cap_order
                                        if sanitize_section_key(str(s)) in p.documentos
                                        and sanitize_section_key(str(s)) != self.config.ATTACHMENTS_SECTION
                                    ]
                                    if clean_order:
                                        att_key = self.config.ATTACHMENTS_SECTION
                                        adj = p.documentos.get(att_key, [])
                                        rebuilt: Dict[str, List[DocumentItem]] = {
                                            s: p.documentos[s] for s in clean_order
                                        }
                                        for s, items in p.documentos.items():
                                            if s not in rebuilt and s != att_key:
                                                rebuilt[s] = items
                                        rebuilt[att_key] = adj
                                        p.documentos = rebuilt
            except Exception as exc:
                LOGGER.warning(
                    "No se pudo recuperar estado visual/compilación desde '%s': %s",
                    target_path,
                    exc,
                )

        # Reordenar fases si viene definido en el JSON
        if self.config.phase_tab_order:
            phase_map = {p.phase_key: p for p in self.config.phases}
            ordered_phases: List[PhaseCompilation] = []
            for p_key in self.config.phase_tab_order:
                if p_key in phase_map and phase_map[p_key] not in ordered_phases:
                    ordered_phases.append(phase_map[p_key])
            for p in self.config.phases:
                if p not in ordered_phases:
                    ordered_phases.append(p)
            self.config.phases = ordered_phases

        # Asegurar que cada fase refleje si sigue siendo CTE o pasa a NO-CTE
        # según sus capítulos y el orden de los mismos respecto a DEFAULT_PHASE_CHAPTERS
        for phase in self.config.phases:
            if getattr(phase, "is_custom", False):
                phase.is_custom = True
                continue

            predef = self.config.get_predefined_chapters_for_phase(phase.phase_key)
            if not predef:
                phase.is_custom = True
                continue

            current_main = [
                sanitize_section_key(k)
                for k in phase.documentos.keys()
                if sanitize_section_key(k) != self.config.ATTACHMENTS_SECTION
            ]
            expected_main = [sanitize_section_key(c) for c in predef]
            if current_main != expected_main:
                phase.is_custom = True

        # Restaurar fase activa y capítulo activo si es válido en la fase
        if bundle.active_phase_key and any(
            p.phase_key == bundle.active_phase_key for p in self.config.phases
        ):
            self.config.active_phase_key = bundle.active_phase_key

        active_phase = self.config.get_active_phase()
        available_sections = list(active_phase.documentos.keys())
        desired_chapter = getattr(bundle, "active_chapter_key", None)

        if desired_chapter and desired_chapter in available_sections:
            self._set_current_section(desired_chapter, active_phase)
        elif available_sections:
            main_secs = self.config.get_main_sections(active_phase)
            fallback_sec = main_secs[0] if main_secs else available_sections[0]
            self._set_current_section(fallback_sec, active_phase)

    def _action_load_json(self):
        """
        Abre el menú bajo el botón 'Cargar Proyecto' si se invoca desde la barra
        principal visible; en caso contrario (p. ej. atajo Ctrl+O), abre el diálogo.
        """
        tb = self._get_main_toolbar()
        sender_obj = self.sender()
        btn_widget = (
            tb.widgetForAction(self.act_open_json)
            if tb is not None and getattr(self, "act_open_json", None) is not None
            else None
        )

        if tb is not None and tb.isVisible() and btn_widget is not None:
            if sender_obj is btn_widget or (
                isinstance(btn_widget, QToolButton)
                and btn_widget.menu() is not None
                and sender_obj is self.act_open_json
            ):
                self._show_load_json_menu()
                return

        self._open_json_file_dialog()

    def _show_load_json_menu(self) -> None:
        """
        Despliega el menú 'Abrir...' y recientes bajo el botón 'Cargar Proyecto'
        de la barra principal, alineando su esquina superior izquierda con la esquina
        inferior izquierda del botón.
        """
        tb = self._get_main_toolbar()
        if tb is None or not tb.isVisible():
            self._open_json_file_dialog()
            return

        btn_widget = (
            tb.widgetForAction(self.act_open_json)
            if getattr(self, "act_open_json", None) is not None
            else None
        )
        if btn_widget is None or not btn_widget.isVisible():
            self._open_json_file_dialog()
            return

        if isinstance(btn_widget, QToolButton) and btn_widget.menu() is not None:
            menu = btn_widget.menu()
            self._populate_load_json_menu(menu)
        else:
            menu = self._create_load_project_menu(self)

        anchor_pos = btn_widget.mapToGlobal(QPoint(0, btn_widget.height()))
        menu.exec(anchor_pos)

    def _open_json_file_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Cargar Configuración", "", "Archivos de configuración JSON (*.json)"
        )
        if path:
            self._load_json_path(path)

    def _handle_recent_json_clicked(self, file_path: str) -> None:
        """Comprueba si existe el JSON reciente; si no existe lo limpia, o pregunta si cargar/fusionar."""
        target = Path(file_path)
        if not target.is_file():
            if hasattr(self, "user_config") and self.user_config is not None:
                self.user_config.remove_recent_file(file_path)
            QMessageBox.warning(
                self,
                "Archivo no encontrado",
                f"El archivo reciente no existe y se ha eliminado de la lista:\n{file_path}",
            )
            self.status_bar.showMessage(f"Eliminado de recientes: {target.name}")
            return

        if not self._project_has_documents():
            self._load_json_path(str(target))
            return

        choice = self._confirm_load_or_merge_json(target)
        if choice == "load":
            self._load_json_path(str(target))
        elif choice == "merge":
            self._merge_json_path(str(target))
        else:
            self.status_bar.showMessage("Operación cancelada.")

    def _project_has_documents(self) -> bool:
        """Indica si el proyecto actual contiene al menos un documento en alguna fase."""
        for phase in self.config.phases:
            for items in phase.documentos.values():
                if items:
                    return True
        return False

    def _apply_saved_toolbar_visibility(self) -> None:
        tb = self._get_main_toolbar()
        visible = bool(getattr(self, "_show_main_toolbar_pref", False))
        if tb is not None:
            view_action = tb.toggleViewAction()
            tb.blockSignals(True)
            if view_action is not None:
                view_action.blockSignals(True)
                view_action.setChecked(visible)
                view_action.blockSignals(False)
            tb.setVisible(visible)
            tb.blockSignals(False)

    def _build_shared_menu_actions(self, parent: QWidget) -> List[Any]:
        """
        Devuelve la lista ordenada de QAction y separadores compartidos entre
        la barra principal y el menú hamburguesa.
        """
        act_new = QAction("Nuevo Proyecto", parent)
        act_new.setShortcut(QKeySequence.StandardKey.New)
        act_new.triggered.connect(self._action_new_project)

        open_action = QAction("Cargar Proyecto...", parent)
        open_action.setShortcut(QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self._action_load_json)
        self.act_open_json = open_action

        act_save = QAction("Guardar Proyecto", parent)
        act_save.setShortcut(QKeySequence.StandardKey.Save)
        act_save.triggered.connect(self._action_save_json)

        act_save_as = QAction("Guardar Proyecto como...", parent)
        act_save_as.triggered.connect(self._action_save_json_as)

        act_rename_proj = QAction("Nombre de Proyecto", parent)
        act_rename_proj.triggered.connect(self._action_rename_project)

        act_verify = QAction("Verificar Archivos", parent)
        act_verify.triggered.connect(self._action_verify_all_files)

        return [
            act_new,
            open_action,
            act_save,
            act_save_as,
            "separator",
            act_rename_proj,
            act_verify,
        ]

    def _confirm_load_or_merge_json(self, json_file: Path) -> Optional[str]:
        """Pregunta si sustituir el proyecto actual o fusionar el JSON con él."""
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setWindowTitle("Cargar o fusionar configuración")
        msg.setText(
            f"El proyecto actual contiene documentos.\n\n"
            f"¿Cómo desea abrir '{json_file.name}'?"
        )
        btn_load = msg.addButton("Cargar (sustituir)", QMessageBox.ButtonRole.AcceptRole)
        btn_merge = msg.addButton("Fusionar con proyecto actual", QMessageBox.ButtonRole.ActionRole)
        btn_cancel = msg.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        msg.setDefaultButton(btn_cancel)
        msg.exec()

        clicked = msg.clickedButton()
        if clicked == btn_load:
            return "load"
        if clicked == btn_merge:
            return "merge"
        return None

    def _merge_json_path(self, path: str) -> None:
        """Fusiona el JSON indicado con el proyecto activo y actualiza recientes."""
        try:
            bundle = self.config.parse_json_bundle(path)
            self.config.apply_loaded_json_bundle(
                bundle,
                plan=None,
                non_cte_conversion_callback=self._prompt_convert_phase_to_non_cte,
                merge_mode=True,
            )

            for phase in self.config.phases:
                self.config.enforce_non_cte_policy_on_phase(
                    phase,
                    allow_conversion_callback=self._prompt_convert_phase_to_non_cte,
                )

            if hasattr(self, "user_config") and self.user_config is not None:
                self.user_config.add_recent_file(str(Path(path).resolve()))

            self.config.mark_dirty()
            self._set_current_section(self.current_section)
            self._refresh_all()
            self.status_bar.showMessage(f"Configuración fusionada: {path}")
        except Exception as e:
            LOGGER.error("Error al fusionar '%s':\n%s", path, traceback.format_exc())
            QMessageBox.critical(
                self, "Error al fusionar", f"No se pudo fusionar la configuración:\n{e}"
            )

    def _load_json_path(self, path: str):
        if not self._confirm_discard_unsaved_changes("Cargar proyecto"):
            return

        try:
            bundle = self.config.parse_json_bundle(path)
            active_loaded = next(
                (p for p in bundle.phases if p.phase_key == bundle.active_phase_key),
                bundle.phases[0]
            )
            target_main = [
                k for k in active_loaded.documentos.keys()
                if k != self.config.ATTACHMENTS_SECTION
            ]
            if not target_main:
                target_main = list(self.config.get_phase_minimum_chapters(active_loaded.phase_key))

            plan = self.config.plan_structure_migration(target_main)

            if plan.has_differences:
                authorized = self._confirm_structure_migration_dialog(
                    plan=plan,
                    accept_label="Cargar estructura",
                    reject_label="No cargar estructura",
                    context_intro=(
                        f"La estructura de capítulos de '{bundle.config_file_path.name}' "
                        "difiere de la estructura actual."
                    )
                )
                if not authorized:
                    self.status_bar.showMessage(
                        f"Carga de '{bundle.config_file_path.name}' cancelada por el usuario."
                    )
                    return

            self.config.apply_loaded_json_bundle(
                bundle,
                plan,
                non_cte_conversion_callback=self._prompt_convert_phase_to_non_cte,
            )
            self._restore_visual_and_compile_state_from_json(bundle, Path(path))

            for phase in self.config.phases:
                self.config.enforce_non_cte_policy_on_phase(
                    phase,
                    allow_conversion_callback=self._prompt_convert_phase_to_non_cte,
                )

            if hasattr(self, "user_config") and self.user_config is not None:
                self.user_config.add_recent_file(str(Path(path).resolve()))

            self.config.mark_clean()
            preferred_cap = getattr(self.config, "active_chapter_key", None)
            self._set_current_section(preferred_cap)
            self._refresh_all()
            self.status_bar.showMessage(f"Configuración cargada: {path}")
        except Exception as e:
            LOGGER.error("Error al cargar archivo '%s':\n%s", path, traceback.format_exc())
            QMessageBox.critical(self, "Error al cargar archivo", f"No se pudo leer la configuración:\n{e}")

    def _action_save_json(self):
        if self.config.config_file_path:
            try:
                target = Path(self.config.config_file_path)
                self.config.save_to_file(str(target))
                self._persist_visual_and_compile_state_to_json(target)
                self.config.mark_clean()
                if hasattr(self, "user_config") and self.user_config is not None:
                    self.user_config.add_recent_file(str(target.resolve()))
                self.status_bar.showMessage(f"Guardado en {self.config.config_file_path}")
            except Exception as e:
                LOGGER.error("Error al guardar archivo:\n%s", traceback.format_exc())
                QMessageBox.critical(self, "Error al guardar", str(e))
        else:
            self._action_save_json_as()

    def _action_save_json_as(self):
        default_name = f"{self.config.project_name}.json"
        path, _ = QFileDialog.getSaveFileName(
            self, "Guardar Configuración en archivo", default_name, "Archivos de configuración (*.json)"
        )
        if path:
            try:
                target = Path(path)
                self.config.save_to_file(str(target))
                self._persist_visual_and_compile_state_to_json(target)
                self.config.mark_clean()
                if hasattr(self, "user_config") and self.user_config is not None:
                    self.user_config.add_recent_file(str(target.resolve()))
                self.status_bar.showMessage(f"Configuración guardada en {path}")
            except Exception as e:
                LOGGER.error("Error al guardar archivo en '%s':\n%s", path, traceback.format_exc())
                QMessageBox.critical(self, "Error al guardar archivo", str(e))

    def _action_compile_pdf(self):
        active_files, total_pages, errors, _ = self.config.get_summary_stats()
        if errors > 0:
            LOGGER.warning("Compilación bloqueada: %d archivo(s) faltante(s).", errors)
            QMessageBox.warning(
                self,
                "Archivos no encontrados",
                f"Hay {errors} archivo(s) que no existen en disco. Reubíquelos o elimínelos antes de compilar."
            )
            return

        if active_files == 0 or total_pages == 0:
            LOGGER.warning("Compilación bloqueada: sin páginas activas en capítulos.")
            QMessageBox.information(
                self,
                "Sin contenido",
                "Añada al menos un archivo PDF activo (no excluido) en los capítulos para compilar."
            )
            return

        phase_slug = sanitize_section_key(self.config.get_active_phase().phase_title)
        default_pdf = f"{self.config.project_name}_{phase_slug}_Compilado.pdf"
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Guardar Fase Compilada PDF", default_pdf, "Archivo PDF (*.pdf)"
        )
        if not out_path:
            return

        self.btn_compile.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)

        self.worker = PDFCompilerWorker(self.config, out_path)
        self.worker.progress_updated.connect(self._on_compile_progress)
        self.worker.compilation_finished.connect(self._on_compile_finished)
        self.worker.start()

    def _on_compile_progress(self, percent: int, message: str):
        self.progress_bar.setValue(percent)
        self.status_bar.showMessage(message)

    def _open_local_url_with_fallback(self, target_path: Path, *, is_folder: bool = False) -> bool:
        """Abre un archivo o carpeta con la aplicación/explorador por defecto (multiplataforma)."""
        resolved = target_path.resolve()
        if not resolved.exists():
            return False

        if QDesktopServices.openUrl(QUrl.fromLocalFile(str(resolved))):
            return True

        try:
            if sys.platform.startswith("win"):
                os.startfile(str(resolved))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                cmd = ["open", str(resolved)]
                subprocess.run(cmd, check=False)
            else:
                cmd = ["xdg-open", str(resolved if is_folder else resolved.parent)]
                subprocess.run(cmd, check=False)
            return True
        except Exception as exc:
            LOGGER.warning("No se pudo abrir '%s' con el sistema: %s", resolved, exc)
            return False

    def _on_compile_finished(self, success: bool, info: str, page_count: int):
        self.btn_compile.setEnabled(True)
        self.progress_bar.setVisible(False)

        if success:
            self._ensure_config_extensions()
            from datetime import datetime
            stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            active_phase = self.config.get_active_phase()
            active_phase.compilation_count = int(getattr(active_phase, "compilation_count", 0) or 0) + 1
            active_phase.last_compilation_date = stamp
            self.config.compilation_count = int(getattr(self.config, "compilation_count", 0) or 0) + 1
            self.config.last_compilation_date = stamp

            if self.config.config_file_path:
                self._persist_visual_and_compile_state_to_json(Path(self.config.config_file_path))

            self._refresh_kpis()
            self.status_bar.showMessage(
                f"Compilación exitosa (#{active_phase.compilation_count} en {stamp}): {info} ({page_count} páginas)."
            )

            out_file = Path(info)
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Icon.Information)
            msg.setWindowTitle("Fase Compilada")
            msg.setText(
                f"La fase se ha compilado correctamente.\n\n"
                f"Archivo: {out_file}\n"
                f"Total páginas: {page_count}\n"
                f"Compilaciones de fase: {active_phase.compilation_count}\n"
                f"Última generación: {stamp}"
            )
            btn_open_file = msg.addButton("Abrir archivo", QMessageBox.ButtonRole.ActionRole)
            btn_open_folder = msg.addButton("Abrir carpeta", QMessageBox.ButtonRole.ActionRole)
            btn_accept = msg.addButton("Aceptar", QMessageBox.ButtonRole.AcceptRole)
            msg.setDefaultButton(btn_accept)
            msg.setEscapeButton(btn_accept)
            msg.exec()

            clicked = msg.clickedButton()
            if clicked == btn_open_file:
                if not self._open_local_url_with_fallback(out_file, is_folder=False):
                    QMessageBox.warning(
                        self,
                        "No se pudo abrir el archivo",
                        f"No se encontró o no se pudo abrir:\n{out_file}",
                    )
            elif clicked == btn_open_folder:
                folder = out_file.parent if out_file.parent.exists() else out_file
                if not self._open_local_url_with_fallback(folder, is_folder=True):
                    QMessageBox.warning(
                        self,
                        "No se pudo abrir la carpeta",
                        f"No se pudo abrir la carpeta:\n{folder}",
                    )

            self.config.mark_dirty()
        else:
            self.status_bar.showMessage(f"Error en la compilación. Revise {self.log_path.name}")
            QMessageBox.critical(
                self,
                "Error de Compilación",
                f"No se pudo completar la unión de documentos:\n\n{info}\n\nDetalle en: {self.log_path}"
            )

    def _prompt_convert_phase_to_non_cte(self, phase: PhaseCompilation, non_cte_secs: List[str]) -> bool:
        names = ", ".join(self.config.get_section_label(s) for s in non_cte_secs)
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setWindowTitle("Capítulos NO-CTE detectados")
        msg.setText(
            f"La fase '{phase.phase_title}' contiene o recibe capítulos fuera de la estructura CTE "
            f"({names}) y la opción 'Permitir capítulos no-CTE' está desactivada.\n\n"
            "¿Desea convertir esta fase a NO-CTE para conservar esos capítulos?"
        )
        btn_convert = msg.addButton("Convertir a NO-CTE", QMessageBox.ButtonRole.AcceptRole)
        btn_filter = msg.addButton("Bloquear y enviar archivos a Adjuntos", QMessageBox.ButtonRole.RejectRole)
        msg.setDefaultButton(btn_filter)
        msg.exec()
        return msg.clickedButton() == btn_convert

    def _on_toggle_inherit_metadata_on_new_phase(self, checked: bool) -> None:
        self.config.inherit_metadata_on_new_phase = bool(checked)
        self._save_user_app_config_values(heredar_metadatos_fase_actual=bool(checked))
        estado = "activada" if checked else "desactivada"
        self.status_bar.showMessage(
            f"Opción 'Heredar metadatos de fase actual' {estado}."
        )

    def _refresh_metadata_indicator(self) -> None:
        if not hasattr(self, "lbl_metadata_indicator"):
            return
        meta = self.config.pdf_metadata
        state = meta.completion_state() if isinstance(meta, PdfMetadataConfig) else "none"

        if state == "complete":
            text = "● Metadatos"
            tooltip = "Metadatos completos (título, autor, asunto y palabras clave asignados)"
            style = (
                "background-color: #052e16; color: #86efac; "
                "border: 1px solid #22c55e; border-radius: 5px; "
                "padding: 2px 8px; font-size: 11px; font-weight: 700;"
            )
        elif state == "partial":
            text = "● Metadatos"
            tooltip = "Metadatos parcialmente asignados (título, autor y asunto)"
            style = (
                "background-color: #431407; color: #fdba74; "
                "border: 1px solid #f97316; border-radius: 5px; "
                "padding: 2px 8px; font-size: 11px; font-weight: 700;"
            )
        else:
            text = "● Metadatos"
            tooltip = "Sin metadatos asignados (faltan título y autor)"
            style = (
                "background-color: #1e2128; color: #f8fafc; "
                "border: 1px solid #374151; border-radius: 5px; "
                "padding: 2px 8px; font-size: 11px; font-weight: 700;"
            )

        self.lbl_metadata_indicator.setText(text)
        self.lbl_metadata_indicator.setToolTip(tooltip)
        self.lbl_metadata_indicator.setStyleSheet(style)

    def _on_toggle_cover_and_toc(self, checked: bool):
        enabled = bool(checked)
        self.config.mark_dirty()
        self.config.add_cover_and_toc = enabled
        self._save_user_app_config_values(portada_e_indice=enabled)
        estado = "activada" if enabled else "desactivada"
        self.status_bar.showMessage(f"Portada e índice numerado {estado}.")

    def _on_toggle_allow_non_cte_chapters(self, checked: bool) -> None:
        self.config.allow_non_cte_chapters = bool(checked)
        self._save_user_app_config_values(permitir_capitulos_no_cte=bool(checked))
        if not checked:
            active_phase = self.config.get_active_phase()
            self.config.enforce_non_cte_policy_on_phase(
                active_phase,
                allow_conversion_callback=self._prompt_convert_phase_to_non_cte,
            )
            self._set_current_section(self.current_section, active_phase)
            self._refresh_all()
        estado = "activada" if checked else "desactivada"
        self.status_bar.showMessage(f"Opción 'Permitir capítulos no-CTE' {estado}.")

    def _refresh_structure_header(self) -> None:
        if hasattr(self, "lbl_structure_header"):
            mode = "CTE" if self.config.is_phase_structure_cte() else "NO-CTE"
            self.lbl_structure_header.setText(f"ESTRUCTURA DOCUMENTAL ({mode})")
        self._refresh_metadata_indicator()

    def _apply_user_app_config(self) -> None:
        self._show_main_toolbar_pref = False
        self._show_status_bar_pref = True
        if not hasattr(self, "user_config") or self.user_config is None:
            return
        app_cfg = self.user_config.load_app_config()
        comp = app_cfg.get("comportamiento", {})
        if isinstance(comp, dict):
            if "permitir_capitulos_no_cte" in comp:
                self.config.allow_non_cte_chapters = bool(comp["permitir_capitulos_no_cte"])
            if "traer_estructura_al_crear_fase" in comp:
                self.config.copy_structure_on_new_phase = bool(comp["traer_estructura_al_crear_fase"])
            if "heredar_metadatos_fase_actual" in comp:
                self.config.inherit_metadata_on_new_phase = bool(comp["heredar_metadatos_fase_actual"])
        compil = app_cfg.get("compilacion", {})
        if isinstance(compil, dict):
            if "marcadores_seccion" in compil:
                self.config.add_section_cover_bookmarks = bool(compil["marcadores_seccion"])
            if "marcadores_archivo" in compil:
                self.config.add_file_bookmarks = bool(compil["marcadores_archivo"])
            if "marcadores_importados" in compil:
                self.config.add_imported_bookmarks = bool(compil["marcadores_importados"])
            if "portada_e_indice" in compil:
                self.config.add_cover_and_toc = bool(compil["portada_e_indice"])
            if "portadas_capitulo" in compil:
                self.config.add_section_covers = bool(compil["portadas_capitulo"])
            if "numeracion_paginas" in compil:
                self.config.add_page_numbers = bool(compil["numeracion_paginas"])
        ui = app_cfg.get("interfaz", {})
        if isinstance(ui, dict):
            self._show_main_toolbar_pref = bool(ui.get("mostrar_barra_principal", False))
            self._show_status_bar_pref = bool(ui.get("mostrar_barra_estado", True))

    def _save_user_app_config_values(
        self,
        permitir_capitulos_no_cte: Optional[bool] = None,
        traer_estructura_al_crear_fase: Optional[bool] = None,
        heredar_metadatos_fase_actual: Optional[bool] = None,
        mostrar_barra_principal: Optional[bool] = None,
        mostrar_barra_estado: Optional[bool] = None,
        activar_log: Optional[bool] = None,
        marcadores_seccion: Optional[bool] = None,
        marcadores_archivo: Optional[bool] = None,
        marcadores_importados: Optional[bool] = None,
        portada_e_indice: Optional[bool] = None,
        portadas_capitulo: Optional[bool] = None,
        numeracion_paginas: Optional[bool] = None,
    ) -> None:
        if not hasattr(self, "user_config") or self.user_config is None:
            return
        data = self.user_config.load_app_config()
        comp = data.setdefault("comportamiento", {})
        ui = data.setdefault("interfaz", {})
        compil = data.setdefault("compilacion", {})
        if permitir_capitulos_no_cte is not None:
            comp["permitir_capitulos_no_cte"] = bool(permitir_capitulos_no_cte)
        if traer_estructura_al_crear_fase is not None:
            comp["traer_estructura_al_crear_fase"] = bool(traer_estructura_al_crear_fase)
        if heredar_metadatos_fase_actual is not None:
            comp["heredar_metadatos_fase_actual"] = bool(heredar_metadatos_fase_actual)
        if activar_log is not None:
            comp["activar_log"] = bool(activar_log)
        if mostrar_barra_principal is not None:
            ui["mostrar_barra_principal"] = bool(mostrar_barra_principal)
        if mostrar_barra_estado is not None:
            ui["mostrar_barra_estado"] = bool(mostrar_barra_estado)
        if marcadores_seccion is not None:
            compil["marcadores_seccion"] = bool(marcadores_seccion)
        if marcadores_archivo is not None:
            compil["marcadores_archivo"] = bool(marcadores_archivo)
        if marcadores_importados is not None:
            compil["marcadores_importados"] = bool(marcadores_importados)
        if portada_e_indice is not None:
            compil["portada_e_indice"] = bool(portada_e_indice)
        if portadas_capitulo is not None:
            compil["portadas_capitulo"] = bool(portadas_capitulo)
        if numeracion_paginas is not None:
            compil["numeracion_paginas"] = bool(numeracion_paginas)
        self.user_config.save_app_config(data)

    def _action_open_config_folder(self) -> None:
        if not hasattr(self, "user_config") or self.user_config is None:
            return
        opened = self.user_config.open_config_folder()
        if opened:
            self.status_bar.showMessage(f"Carpeta de configuración: {self.user_config.config_dir}")
        else:
            QMessageBox.warning(
                self,
                "Carpeta de configuración",
                f"No se pudo abrir automáticamente:\n{self.user_config.config_dir}"
            )

    def _get_recent_json_files(self) -> List[str]:
        if not hasattr(self, "user_config") or self.user_config is None:
            return []
        return self.user_config.get_recent_files()

    def _confirm_discard_unsaved_changes(self, action_title: str = "Continuar") -> bool:
        """
        Si el proyecto actual tiene modificaciones sin guardar, pregunta al usuario
        si desea guardarlo antes de continuar. Devuelve True si se puede proseguir,
        o False si el usuario cancela o falla el guardado.
        """
        if not getattr(self.config, "is_dirty", False):
            return True

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Warning)
        msg.setWindowTitle("Cambios sin guardar")
        msg.setText(
            f"Se han realizado modificaciones en '{self.config.project_name}'.\n\n"
            "¿Desea guardar los cambios antes de continuar?"
        )
        btn_save = msg.addButton("Guardar", QMessageBox.ButtonRole.AcceptRole)
        btn_discard = msg.addButton("No guardar", QMessageBox.ButtonRole.DestructiveRole)
        btn_cancel = msg.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        msg.setDefaultButton(btn_save)
        msg.exec()

        clicked = msg.clickedButton()
        if clicked == btn_cancel:
            self.status_bar.showMessage(f"{action_title} cancelado: se conservaron los cambios actuales.")
            return False

        if clicked == btn_save:
            prev_path = self.config.config_file_path
            self._action_save_json()
            # Si el usuario canceló el diálogo "Guardar como..." o sigue sucio, no continuamos
            if getattr(self.config, "is_dirty", False) or (
                prev_path is None and self.config.config_file_path is None
            ):
                return False

        return True

    def _ensure_toggle_status_bar_action(self) -> QAction:
        if not hasattr(self, "_act_toggle_status_bar") or self._act_toggle_status_bar is None:
            self._act_toggle_status_bar = QAction(self)
            self._act_toggle_status_bar.triggered.connect(self._on_toggle_status_bar)
        self._sync_status_bar_action_text()
        return self._act_toggle_status_bar

    def _is_status_bar_visible(self) -> bool:
        if not hasattr(self, "status_bar") or self.status_bar is None:
            return True
        return bool(self.status_bar.isVisible())

    def _sync_status_bar_action_text(self) -> None:
        if not hasattr(self, "_act_toggle_status_bar") or self._act_toggle_status_bar is None:
            return
        if self._is_status_bar_visible():
            self._act_toggle_status_bar.setText("Ocultar barra de estado")
        else:
            self._act_toggle_status_bar.setText("Mostrar barra de estado")

    def _set_status_bar_visible(self, visible: bool, *, persist: bool = True) -> None:
        target = bool(visible)
        self._show_status_bar_pref = target
        if hasattr(self, "status_bar") and self.status_bar is not None:
            self.status_bar.setVisible(target)
        self._sync_status_bar_action_text()
        if persist:
            self._save_user_app_config_values(
                mostrar_barra_estado=target,
                mostrar_barra_principal=self._is_main_toolbar_visible(),
            )

    def _on_toggle_status_bar(self) -> None:
        self._set_status_bar_visible(not self._is_status_bar_visible(), persist=True)

    def _apply_saved_status_bar_visibility(self) -> None:
        visible = bool(getattr(self, "_show_status_bar_pref", True))
        self._set_status_bar_visible(visible, persist=False)

    def _show_status_bar_context_menu(self, pos: QPoint) -> None:
        if not hasattr(self, "status_bar") or self.status_bar is None:
            return
        if not self._is_status_bar_visible():
            return
        menu = QMenu(self.status_bar)
        act = self._ensure_toggle_status_bar_action()
        self._sync_status_bar_action_text()
        menu.addAction(act)
        menu.exec(self.status_bar.mapToGlobal(pos))

# ==============================================================================
# 7. DIÁLOGO ACERCA DE
# ==============================================================================

class AboutDialog(QDialog):
    """
    Diálogo ligero 'Acerca de CROAR' con información del entorno de ejecución
    evaluada bajo demanda y botón para copiar los datos al portapapeles.
    """

    def __init__(self, main_window: "CROARMainWindow"):
        super().__init__(main_window)
        self.setWindowTitle("Acerca de CROAR")
        self.setWindowIcon(QIconProvider.getMainWindowIcon())
        self.resize(540, 410)

        self._system_report = self._collect_system_info(main_window)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        # Cabecera con icono y datos principales
        header = QHBoxLayout()
        header.setSpacing(14)

        lbl_icon = QLabel()
        lbl_icon.setPixmap(QIconProvider.getMainWindowIcon().pixmap(56, 56))
        lbl_icon.setFixedSize(60, 60)
        lbl_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.addWidget(lbl_icon)

        title_col = QVBoxLayout()
        title_col.setSpacing(3)

        lbl_title = QLabel(f"CROAR — {__appname__}")
        lbl_title.setStyleSheet("font-size: 16px; font-weight: 700; color: #f8fafc;")

        lbl_meta = QLabel(f"Versión {__version__} ({__date__})  •  Autor: {__author__}")
        lbl_meta.setStyleSheet("font-size: 12px; color: #94a3b8;")

        lbl_desc = QLabel(
            "Herramienta multiplataforma para estructurar, organizar y compilar "
            "proyectos de arquitectura en PDF según el Código Técnico de la Edificación (CTE)."
        )
        lbl_desc.setWordWrap(True)
        lbl_desc.setStyleSheet("font-size: 12px; color: #cbd5e1; margin-top: 4px;")

        title_col.addWidget(lbl_title)
        title_col.addWidget(lbl_meta)
        title_col.addWidget(lbl_desc)
        header.addLayout(title_col, stretch=1)
        layout.addLayout(header)

        # Bloque de información del sistema (solo lectura, seleccionable)
        lbl_sys = QLabel("Información del sistema y entorno:")
        lbl_sys.setStyleSheet("font-size: 11px; font-weight: 700; color: #94a3b8; text-transform: uppercase;")
        layout.addWidget(lbl_sys)

        self.txt_sys_info = QTextEdit()
        self.txt_sys_info.setReadOnly(True)
        self.txt_sys_info.setPlainText(self._system_report)
        self.txt_sys_info.setStyleSheet("""
            QTextEdit {
                background-color: #14161b;
                color: #cbd5e1;
                border: 1px solid #353b48;
                border-radius: 6px;
                padding: 8px;
                font-family: "Consolas", "DejaVu Sans Mono", monospace;
                font-size: 11.5px;
            }
        """)
        layout.addWidget(self.txt_sys_info, stretch=1)

        # Fila inferior: Copiar al portapapeles + Cerrar
        footer = QHBoxLayout()

        self.btn_copy = QPushButton("📋 Copiar información del sistema")
        self.btn_copy.clicked.connect(self._copy_to_clipboard)
        footer.addWidget(self.btn_copy)

        self.lbl_copied = QLabel("")
        self.lbl_copied.setStyleSheet("color: #6ee7b7; font-size: 12px; font-weight: 600;")
        footer.addWidget(self.lbl_copied)

        footer.addStretch(1)

        btn_close = QPushButton("Cerrar")
        btn_close.setObjectName("PrimaryBtn")
        btn_close.clicked.connect(self.accept)
        footer.addWidget(btn_close)

        layout.addLayout(footer)

    @staticmethod
    def _get_package_version(dist_name: str, module_obj: Any = None) -> str:
        """
        Obtiene la versión de un paquete sin depender de nombres globales ni
        fallar en ejecutables empaquetados con PyInstaller.
        """
        if module_obj is not None:
            ver = getattr(module_obj, "__version__", None)
            if ver:
                return str(ver)
        try:
            from importlib.metadata import version as pkg_version
            return str(pkg_version(dist_name))
        except Exception:
            return "N/D"

    @classmethod
    def _collect_system_info(cls, win: "CROARMainWindow") -> str:
        is_frozen = getattr(sys, "frozen", False)
        exec_mode = "Ejecutable empaquetado (PyInstaller)" if is_frozen else "Script Python directo"
        cfg_dir = str(win.user_config.config_dir) if hasattr(win, "user_config") else "No disponible"
        log_state = "Activo" if getattr(win, "logging_enabled", not LOGGER.disabled) else "Desactivado"
        log_file = str(getattr(win, "log_path", "No disponible"))
        proj_json = (
            str(win.config.config_file_path)
            if getattr(win.config, "config_file_path", None)
            else "Proyecto sin guardar en disco"
        )

        pyside_ver = cls._get_package_version("PySide6", globals().get("PySide6"))
        pypdf_ver = cls._get_package_version("pypdf", globals().get("pypdf"))

        processor = platform.processor() or "No identificado"

        lines = [
            f"Aplicación       : CROAR v{__version__} ({__date__})",
            f"Sistema operativo: {platform.system()} {platform.release()} ({platform.machine()})",
            f"Python           : {platform.python_version()} ({platform.python_implementation()})",
            f"Modo ejecución   : {exec_mode}",
            f"PySide6 / Qt     : {pyside_ver}",
            f"pypdf            : {pypdf_ver}",
            "",
            f"Nombre del equipo: {platform.node()}",
            f"Procesador       : {processor}",
            f"Núcleos lógicos  : {os.cpu_count() or 'N/D'}",
            f"Host             : {socket.gethostname()}",
            f"Dirección IP     : {socket.gethostbyname(socket.gethostname())}",
            "",
            f"Carpeta config.  : {cfg_dir}",
            f"Log ({log_state:10s}) : {log_file}",
            f"Proyecto activo  : {proj_json}",
        ]
        return "\n".join(lines)

    def _copy_to_clipboard(self) -> None:
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self._system_report)
            self.lbl_copied.setText("✓ Copiado")

# ==============================================================================
# 8. PUNTO DE ENTRADA SEGURO (CON MANEJO GLOBAL DE EXCEPCIONES)
# ==============================================================================

def _install_exception_hook(log_path: Path):
    def _excepthook(exc_type, exc_value, exc_tb):
        details = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        LOGGER.critical("Excepción no controlada:\n%s", details)
        try:
            if QApplication.instance() is not None:
                QMessageBox.critical(
                    None,
                    "Error no controlado en CROAR",
                    f"{details}\n\nRegistro guardado en:\n{log_path}"
                )
        except Exception:
            pass
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = _excepthook


def main():
    _install_exception_hook(LOG_PATH)

    try:
        try:
            QApplication.setHighDpiScaleFactorRoundingPolicy(
                Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
            )
        except Exception as dpi_exc:
            LOGGER.debug("No se pudo aplicar HighDpiScaleFactorRoundingPolicy: %s", dpi_exc)

        app = QApplication(sys.argv)
        app.setApplicationName("CROAR - Compilador de pROyectos de ARquitectura")
        app.setStyleSheet(DARK_DASHBOARD_QSS)

        window = CROARMainWindow(log_path=LOG_PATH)
        window.show()

        if len(sys.argv) > 1 and sys.argv[1].lower().endswith(".json"):
            window._load_json_path(sys.argv[1])

        exit_code = app.exec()
        LOGGER.info("Aplicación finalizada con código de salida %d.", exit_code)
        sys.exit(exit_code)

    except Exception:
        LOGGER.critical("Fallo crítico durante main():\n%s", traceback.format_exc())
        raise


if __name__ == "__main__":
    main()
