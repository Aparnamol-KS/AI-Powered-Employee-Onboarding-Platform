from pathlib import Path
from types import SimpleNamespace
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from pypdf import PdfWriter

from backend.app.services import document_loader
from backend.app.services.document_loader import (
    DocumentLoadError,
    LoadedDocument,
    discover_documents,
    load_document,
    load_documents,
)


def test_load_txt_extracts_text_and_metadata(tmp_path: Path) -> None:
    path = tmp_path / "policy.txt"
    path.write_text("Use the approved Git workflow.", encoding="utf-8")

    documents = load_document(path, tmp_path)

    assert documents == [
        LoadedDocument(
            text="Use the approved Git workflow.",
            source_path="policy.txt",
            document_name="policy.txt",
            page_number=None,
        )
    ]


def test_load_markdown_extracts_text_and_metadata(tmp_path: Path) -> None:
    path = tmp_path / "guide.md"
    path.write_text("# Development guide\n\nUse Python.", encoding="utf-8")

    documents = load_document(path, tmp_path)

    assert len(documents) == 1
    assert documents[0].text == "# Development guide\n\nUse Python."
    assert documents[0].source_path == "guide.md"
    assert documents[0].document_name == "guide.md"
    assert documents[0].page_number is None


def test_load_docx_extracts_paragraph_text(tmp_path: Path) -> None:
    path = tmp_path / "guide.docx"
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body><w:p><w:r><w:t>First paragraph.</w:t></w:r></w:p>'
        '<w:p><w:r><w:t>Second paragraph.</w:t></w:r></w:p></w:body></w:document>'
    )
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", document_xml)

    documents = load_document(path, tmp_path)

    assert len(documents) == 1
    assert documents[0].text == "First paragraph.\nSecond paragraph."
    assert documents[0].source_path == "guide.docx"
    assert documents[0].document_name == "guide.docx"
    assert documents[0].page_number is None


def test_load_multi_page_pdf_extracts_text_and_one_based_page_numbers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "handbook.pdf"
    path.write_bytes(b"placeholder pdf")
    pages = [
        SimpleNamespace(get=lambda key: None, extract_text=lambda: "Page one text."),
        SimpleNamespace(get=lambda key: None, extract_text=lambda: "Page two text."),
        SimpleNamespace(get=lambda key: None, extract_text=lambda: "Page three text."),
    ]
    monkeypatch.setattr(
        document_loader,
        "PdfReader",
        lambda _path, **_kwargs: SimpleNamespace(pages=pages),
    )

    documents = load_document(path, tmp_path)

    assert [document.text for document in documents] == [
        "Page one text.",
        "Page two text.",
        "Page three text.",
    ]
    assert [document.page_number for document in documents] == [1, 2, 3]
    assert all(document.source_path == "handbook.pdf" for document in documents)
    assert all(document.document_name == "handbook.pdf" for document in documents)


def test_empty_text_file_produces_empty_text_record(tmp_path: Path) -> None:
    path = tmp_path / "empty.txt"
    path.write_text("", encoding="utf-8")

    documents = load_document(path, tmp_path)

    assert len(documents) == 1
    assert documents[0].text == ""
    assert documents[0].page_number is None


def test_invalid_utf8_raises_load_error(tmp_path: Path) -> None:
    path = tmp_path / "invalid.txt"
    path.write_bytes(b"invalid UTF-8: \xff")

    with pytest.raises(DocumentLoadError, match="invalid.txt.*UTF-8"):
        load_document(path, tmp_path)


def test_blank_pdf_page_produces_empty_text_record(tmp_path: Path) -> None:
    path = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    with path.open("wb") as output:
        writer.write(output)

    documents = load_document(path, tmp_path)

    assert len(documents) == 1
    assert documents[0].text == ""
    assert documents[0].page_number == 1


def test_unsupported_extension_raises_load_error(tmp_path: Path) -> None:
    path = tmp_path / "image.png"
    path.write_bytes(b"image data")

    with pytest.raises(DocumentLoadError, match="image.png.*unsupported"):
        load_document(path, tmp_path)


def test_discovery_rejects_unsupported_extension(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("Text", encoding="utf-8")
    (tmp_path / "diagram.png").write_bytes(b"image data")

    with pytest.raises(DocumentLoadError, match="diagram.png.*unsupported"):
        discover_documents(tmp_path)


def test_corrupt_pdf_raises_load_error_with_source_path(tmp_path: Path) -> None:
    path = tmp_path / "corrupt.pdf"
    path.write_bytes(b"this is not a PDF")

    with pytest.raises(DocumentLoadError, match="corrupt.pdf.*PDF"):
        load_document(path, tmp_path)


def test_text_file_read_failure_raises_load_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "unreadable.txt"
    path.write_text("Text", encoding="utf-8")
    original_read_text = Path.read_text

    def fail_read_text(self: Path, *args, **kwargs) -> str:
        if self == path:
            raise OSError("simulated read failure")
        return original_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", fail_read_text)

    with pytest.raises(DocumentLoadError, match="unreadable.txt.*simulated read failure"):
        load_document(path, tmp_path)


def test_nested_directories_use_relative_forward_slash_paths(tmp_path: Path) -> None:
    nested_path = tmp_path / "engineering" / "setup" / "readme.md"
    nested_path.parent.mkdir(parents=True)
    nested_path.write_text("Setup instructions.", encoding="utf-8")

    documents = load_documents(tmp_path)

    assert documents[0].source_path == "engineering/setup/readme.md"
    assert documents[0].document_name == "readme.md"


def test_default_documents_root_is_resolved_from_loader_location() -> None:
    expected_root = Path(document_loader.__file__).resolve().parents[3]
    expected_root = expected_root / "data" / "documents"

    assert document_loader.DEFAULT_DOCUMENTS_ROOT == expected_root


def test_discovery_order_is_stable_and_sorted_by_relative_path(tmp_path: Path) -> None:
    (tmp_path / "zeta.txt").write_text("Z", encoding="utf-8")
    nested = tmp_path / "guides"
    nested.mkdir()
    (nested / "b.md").write_text("B", encoding="utf-8")
    (nested / "a.md").write_text("A", encoding="utf-8")

    expected = ["guides/a.md", "guides/b.md", "zeta.txt"]

    for _ in range(3):
        discovered = discover_documents(tmp_path)
        relative_paths = [path.relative_to(tmp_path).as_posix() for path in discovered]
        assert relative_paths == expected


def test_pdf_with_no_pages_raises_load_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "no_pages.pdf"
    path.write_bytes(b"placeholder pdf")
    monkeypatch.setattr(
        document_loader,
        "PdfReader",
        lambda _path, **_kwargs: SimpleNamespace(pages=[]),
    )

    with pytest.raises(DocumentLoadError, match="no_pages.pdf.*no pages"):
        load_document(path, tmp_path)


def test_text_extraction_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(document_loader, "MAX_EXTRACTED_CHARS", 10)
    source = tmp_path / "large.txt"
    source.write_text("a" * 11, encoding="utf-8")

    with pytest.raises(DocumentLoadError, match="extraction limit"):
        load_document(source, tmp_path)


def test_docx_expanded_xml_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(document_loader, "MAX_DOCX_XML_BYTES", 32)
    source = tmp_path / "large.docx"
    with ZipFile(source, "w") as archive:
        archive.writestr("word/document.xml", "a" * 33)

    with pytest.raises(DocumentLoadError, match="extraction size limit"):
        load_document(source, tmp_path)


def test_pdf_page_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(document_loader, "MAX_PDF_PAGES", 1)
    source = tmp_path / "large.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.add_blank_page(width=100, height=100)
    writer.write(source)

    with pytest.raises(DocumentLoadError, match="page limit"):
        load_document(source, tmp_path)


def test_pdf_stream_limit_before_extraction(tmp_path, monkeypatch):
    monkeypatch.setattr(document_loader, "MAX_PDF_PAGE_STREAM_BYTES", 1)
    source = tmp_path / "large.pdf"
    source.write_bytes(b"%PDF-")
    stream = SimpleNamespace(get_data=lambda: b"two bytes")
    stream.get_object = lambda: stream
    page = SimpleNamespace(
        get=lambda key: stream,
        extract_text=lambda: pytest.fail("Extraction must not start on an oversized stream"),
    )
    monkeypatch.setattr(document_loader, "PdfReader", lambda path, **kwargs: SimpleNamespace(pages=[page]))

    with pytest.raises(DocumentLoadError, match="stream limit"):
        load_document(source, tmp_path)
