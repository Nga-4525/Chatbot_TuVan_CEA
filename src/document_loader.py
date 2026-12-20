"""Đọc tài liệu gốc và xuất JSON cho bước Document Loading."""

import json
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from lxml.etree import XMLSyntaxError
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from zipfile import BadZipFile

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
OUTPUT = ROOT / "data/processed/documents.json"
REQUIRED_DOCUMENTS = (
    "courses/Thong_tin_khoa_hoc.docx",
    "center_info/Gioi_thieu_trung_tam.docx",
    "center_info/Cau_hoi_thuong_gap.docx",
)
CITATIONS = re.compile(r"\[((?:S\d{2,})(?:\s*,\s*S\d{2,})*)\]")
BIBLIOGRAPHY_ENTRY = re.compile(r"^(S\d{2,})\s*·", re.MULTILINE)
WORD = re.compile(r"[^\W_]+(?:[’'-][^\W_]+)*")


def load_sources(path):
    """Đọc danh mục nguồn và lập bảng tra cứu theo mã như S01."""
    with path.open(encoding="utf-8-sig") as stream:
        manifest = json.load(stream)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("sources"), list):
        raise ValueError("sources.json phải có danh sách sources.")
    sources = {}
    for source in manifest["sources"]:
        if not isinstance(source, dict):
            raise ValueError("Mỗi nguồn phải là một đối tượng JSON.")
        source_id = source.get("id")
        if not isinstance(source_id, str) or not source_id or source_id in sources:
            raise ValueError(f"Mã nguồn thiếu hoặc bị trùng: {source_id!r}")
        if not isinstance(source.get("url"), str) or not source["url"]:
            raise ValueError(f"Nguồn {source_id} thiếu URL.")
        sources[source_id] = source
    return sources, manifest.get("collected_on")


def word_blocks(container):
    """Duyệt đoạn văn và bảng theo thứ tự xuất hiện, kể cả bảng lồng nhau."""
    for item in container.iter_inner_content():
        if hasattr(item, "rows"):
            seen_cells = set()
            for row in item.rows:
                for cell in row.cells:
                    # Một ô gộp có thể được Word trả về ở nhiều vị trí.
                    if cell._tc not in seen_cells:
                        seen_cells.add(cell._tc)
                        for text, _ in word_blocks(cell):
                            yield text, None
        else:
            style = item.style.name
            heading = re.fullmatch(r"Heading ([1-9])", style)
            level = int(heading[1]) if heading else 0 if style == "Title" else None
            yield item.text, level


def document_blocks(path):
    """Trả lần lượt các đoạn Word hoặc phần văn bản của từng trang PDF."""
    if path.suffix.lower() == ".docx":
        yield from word_blocks(Document(path))
    else:
        with path.open("rb") as stream:
            for page in PdfReader(stream).pages:
                yield page.extract_text() or "", None


def source_links(text, sources, bibliography=False):
    """Giữ mã trích dẫn theo thứ tự xuất hiện và tra thông tin nguồn tương ứng."""
    matches = [(m.start(), re.findall(r"S\d{2,}", m[1])) for m in CITATIONS.finditer(text)]
    if bibliography:
        matches.extend((m.start(), [m[1]]) for m in BIBLIOGRAPHY_ENTRY.finditer(text))
    ids = list(dict.fromkeys(key for _, codes in sorted(matches) for key in codes))
    return {
        "source_ids": ids,
        "sources": [sources[key] for key in ids if key in sources],
        "unresolved_source_ids": [key for key in ids if key not in sources],
    }


def load_document(path, raw_dir, sources, collected_date):
    """Tạo một bản ghi. Mỗi mục chứa văn bản và nguồn xuất hiện trong chính mục đó."""
    relative = path.relative_to(raw_dir)
    sections = []
    lines = []
    title, level = None, None
    for text, heading_level in document_blocks(path):
        if heading_level is not None:
            if lines:
                sections.append((title, level, "\n".join(lines)))
            title, level = text, heading_level
            lines = []
        lines.append(text)
    if lines:
        sections.append((title, level, "\n".join(lines)))

    content = "\n".join(text for _, _, text in sections)
    if not content.strip():
        raise ValueError("Không trích xuất được văn bản.")
    linked_sections = [
        {"title": title, "level": level, "content": text,
         **source_links(text, sources, bibliography=title == "Nguồn kiểm chứng")}
        for title, level, text in sections
    ]
    ids = list(dict.fromkeys(key for section in linked_sections for key in section["source_ids"]))
    return {
        "document_id": relative.with_suffix("").as_posix() + path.suffix.lower(),
        "filename": path.name,
        "file_path": (Path("data/raw") / relative).as_posix(),
        "category": relative.parts[0] if len(relative.parts) > 1 else "raw",
        "content": content,
        "sections": linked_sections,
        "source_ids": ids,
        "sources": [sources[key] for key in ids if key in sources],
        "unresolved_source_ids": [key for key in ids if key not in sources],
        "collected_date": collected_date,
    }


def load_documents(raw_dir, required=()):
    """Quét thư mục, trả về tài liệu đọc được và lỗi theo tên tệp để dễ kiểm tra."""
    sources, collected_date = load_sources(raw_dir / "sources.json")
    errors = [f"{name}: Không tìm thấy tệp." for name in required if not (raw_dir / name).is_file()]
    documents = []
    for path in sorted(raw_dir.rglob("*")):
        if (not path.is_file() or path.name.startswith("~$")
                or path.suffix.lower() not in {".docx", ".pdf"}):
            continue
        try:
            documents.append(load_document(path, raw_dir, sources, collected_date))
        except (OSError, ValueError, KeyError, BadZipFile, PackageNotFoundError,
                XMLSyntaxError, PdfReadError) as error:
            errors.append(f"{path.relative_to(raw_dir).as_posix()}: {error}")
    return documents, errors


def write_documents(documents, output):
    """Ghi JSON UTF-8 vào tệp tạm rồi thay thế đích sau khi ghi thành công."""
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent,
                                delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(documents, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        temporary.replace(output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    """Chạy bộ đọc, báo lỗi và in số liệu sau khi xuất JSON thành công."""
    try:
        documents, errors = load_documents(RAW, REQUIRED_DOCUMENTS)
        for error in errors:
            print(error)
        if errors or not documents:
            return 1
        write_documents(documents, OUTPUT)
    except (OSError, ValueError) as error:
        print(f"Lỗi đọc danh mục nguồn hoặc ghi kết quả: {error}")
        return 1

    words = sum(len(WORD.findall(item["content"])) for item in documents)
    headings = sum(section["title"] is not None for item in documents for section in item["sections"])
    source_count = len({source["id"] for item in documents for source in item["sources"]})
    unresolved = sorted({key for item in documents for key in item["unresolved_source_ids"]})
    print(f"{len(documents)} tài liệu | {words} từ | {headings} mục có tiêu đề | {source_count} nguồn")
    print(f"Mã nguồn chưa liên kết: {', '.join(unresolved) if unresolved else '0'}")
    return 0


if __name__ == "__main__":
    # Đầu ra khi chạy qua PowerShell có thể mặc định dùng bảng mã cũ.
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
