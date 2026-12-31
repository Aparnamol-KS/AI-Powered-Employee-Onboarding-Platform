from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile
import xml.etree.ElementTree as ET

from pypdf import PdfReader
from pypdf.generic import ArrayObject, NullObject

DEFAULT_DOCUMENTS_ROOT = Path(__file__).resolve().parents[3] / "data" / "documents"
SUPPORTED_EXTENSIONS = {".pdf", ".md", ".txt", ".docx"}
DOCUMENT_SIZE_LIMIT = 10 * 1024 * 1024
MAX_EXTRACTED_CHARS = 200_000
MAX_DOCX_XML_BYTES = 2 * 1024 * 1024
MAX_PDF_PAGES = 100
MAX_PDF_PAGE_STREAM_BYTES = 2 * 1024 * 1024
MAX_PDF_STREAM_BYTES = 16 * 1024 * 1024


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

    try:
        if document_path.stat().st_size > DOCUMENT_SIZE_LIMIT:
            raise DocumentLoadError(f"{source_path}: document exceeds the 10 MiB size limit.")
    except OSError as exc:
        raise DocumentLoadError(f"{source_path}: unable to read document: {exc}") from exc

    if extension in {".md", ".txt"}:
        try:
            if document_path.stat().st_size > MAX_EXTRACTED_CHARS * 4:
                raise DocumentLoadError(f"{source_path}: text exceeds the extraction limit.")
            text = document_path.read_text(encoding="utf-8")
            if len(text) > MAX_EXTRACTED_CHARS:
                raise DocumentLoadError(f"{source_path}: text exceeds the extraction limit.")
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
                if document_entry.file_size > MAX_DOCX_XML_BYTES:
                    raise ValueError("DOCX content exceeds the extraction size limit.")
                xml_bytes = archive.read(document_entry)
            parts = []
            paragraph_tag = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"
            text_tag = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"
            paragraph_depth = 0
            paragraph_count = 0
            characters = 0
            for event, element in ET.iterparse(BytesIO(xml_bytes), events=("start", "end")):
                if event == "start" and element.tag == paragraph_tag:
                    if paragraph_count:
                        parts.append("\n")
                        characters += 1
                    paragraph_count += 1
                    paragraph_depth += 1
                elif event == "end":
                    if element.tag == text_tag and paragraph_depth:
                        part = element.text or ""
                        characters += len(part)
                        parts.append(part)
                    elif element.tag == paragraph_tag:
                        paragraph_depth -= 1
                    element.clear()
                if characters > MAX_EXTRACTED_CHARS:
                    raise ValueError("DOCX text exceeds the extraction limit.")
            text = "".join(parts)
            return [
                LoadedDocument(
                    text=text,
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
        reader = PdfReader(
            document_path,
            root_object_recovery_limit=2000,
            xref_stream_maximum_entries=20_000,
            xref_rebuild_maximum_entries=20_000,
        )
        page_count = len(reader.pages)
        if page_count > MAX_PDF_PAGES:
            raise DocumentLoadError(f"{source_path}: PDF exceeds the page limit.")
        if page_count == 0:
            raise DocumentLoadError(f"{source_path}: PDF contains no pages.")

        documents = []
        stream_bytes = 0
        extracted_chars = 0
        for page_number, page in enumerate(reader.pages, start=1):
            contents = page.get("/Contents")
            if contents is not None:
                contents = contents.get_object()
            if contents is not None and not isinstance(contents, NullObject):
                streams = contents if isinstance(contents, ArrayObject) else [contents]
                page_bytes = 0
                for stream in streams:
                    # Check individual streams before pypdf concatenates them.
                    stream_size = len(stream.get_object().get_data())
                    page_bytes += stream_size
                    stream_bytes += stream_size
                    if page_bytes > MAX_PDF_PAGE_STREAM_BYTES or stream_bytes > MAX_PDF_STREAM_BYTES:
                        raise DocumentLoadError(f"{source_path}: PDF exceeds the content stream limit.")
            text = page.extract_text() or ""
            extracted_chars += len(text)
            if extracted_chars > MAX_EXTRACTED_CHARS:
                raise DocumentLoadError(f"{source_path}: PDF text exceeds the extraction limit.")
            documents.append(
                LoadedDocument(
                    text=text,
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
