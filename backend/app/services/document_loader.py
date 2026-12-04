from dataclasses import dataclass
from pathlib import Path
from zipfile import BadZipFile, ZipFile
import xml.etree.ElementTree as ET

from pypdf import PdfReader

DEFAULT_DOCUMENTS_ROOT = Path(__file__).resolve().parents[3] / "data" / "documents"
SUPPORTED_EXTENSIONS = {".pdf", ".md", ".txt", ".docx"}


@dataclass(frozen=True)
class LoadedDocument:
    text: str
    source_path: str
    document_name: str
    page_number: int | None


class DocumentLoadError(Exception):
    """Raised when a document cannot be discovered or read successfully."""


def _resolve_root(root: Path | None = None) -> Path:
    return (root if root is not None else DEFAULT_DOCUMENTS_ROOT).resolve()


def _relative_source_path(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root).as_posix()
    except ValueError as exc:
        raise DocumentLoadError(
            f"{path}: document is outside the documents root '{root}'."
        ) from exc


def discover_documents(root: Path | None = None) -> list[Path]:
    documents_root = _resolve_root(root)
    if not documents_root.is_dir():
        raise DocumentLoadError(
            f"{documents_root}: documents root does not exist or is not a directory."
        )

    try:
        paths = [path for path in documents_root.rglob("*") if path.is_file()]
    except OSError as exc:
        raise DocumentLoadError(
            f"{documents_root}: unable to scan the documents directory: {exc}"
        ) from exc

    paths.sort(
        key=lambda path: (
            path.relative_to(documents_root).as_posix().casefold(),
            path.relative_to(documents_root).as_posix(),
        )
    )

    for path in paths:
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            relative_path = path.relative_to(documents_root).as_posix()
            raise DocumentLoadError(
                f"{relative_path}: unsupported document extension '{path.suffix}'."
            )

    return paths


def load_document(path: Path, root: Path) -> list[LoadedDocument]:
    documents_root = _resolve_root(root)
    document_path = path if path.is_absolute() else documents_root / path
    source_path = _relative_source_path(document_path, documents_root)
    extension = document_path.suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise DocumentLoadError(
            f"{source_path}: unsupported document extension '{document_path.suffix}'."
        )

    if extension in {".md", ".txt"}:
        try:
            text = document_path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise DocumentLoadError(
                f"{source_path}: unable to read UTF-8 text: {exc}"
            ) from exc

        return [
            LoadedDocument(
                text=text,
                source_path=source_path,
                document_name=document_path.name,
                page_number=None,
            )
        ]

    if extension == ".docx":
        try:
            with ZipFile(document_path) as archive:
                document_entry = archive.getinfo("word/document.xml")
                if document_entry.file_size > 50 * 1024 * 1024:
                    raise ValueError("DOCX content exceeds the extraction size limit.")
                xml_bytes = archive.read(document_entry)
            root_element = ET.fromstring(xml_bytes)
            paragraphs = []
            paragraph_tag = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"
            text_tag = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"
            for paragraph in root_element.iter(paragraph_tag):
                paragraphs.append(
                    "".join(node.text or "" for node in paragraph.iter(text_tag))
                )
            return [
                LoadedDocument(
                    text="\n".join(paragraphs),
                    source_path=source_path,
                    document_name=document_path.name,
                    page_number=None,
                )
            ]
        except (OSError, BadZipFile, KeyError, ET.ParseError, ValueError) as exc:
            raise DocumentLoadError(
                f"{source_path}: unable to read or extract DOCX text: {exc}"
            ) from exc

    try:
        reader = PdfReader(document_path)
        if len(reader.pages) == 0:
            raise DocumentLoadError(f"{source_path}: PDF contains no pages.")

        documents = []
        for page_number, page in enumerate(reader.pages, start=1):
            documents.append(
                LoadedDocument(
                    text=page.extract_text() or "",
                    source_path=source_path,
                    document_name=document_path.name,
                    page_number=page_number,
                )
            )
        return documents
    except DocumentLoadError:
        raise
    except Exception as exc:
        raise DocumentLoadError(
            f"{source_path}: unable to read or extract PDF text: {exc}"
        ) from exc


def load_documents(root: Path | None = None) -> list[LoadedDocument]:
    documents_root = _resolve_root(root)
    loaded_documents = []
    for path in discover_documents(documents_root):
        loaded_documents.extend(load_document(path, documents_root))
    return loaded_documents
