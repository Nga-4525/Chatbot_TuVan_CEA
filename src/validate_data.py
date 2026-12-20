"""Audit the raw QNU dataset and write a JSON report from the project root."""
import argparse
from collections import Counter, defaultdict
from datetime import date
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from zipfile import BadZipFile, ZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from lxml.etree import XMLSyntaxError

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
REPORT = ROOT / "evaluation/results/data_validation.json"
COURSES = "courses/Thong_tin_khoa_hoc.docx"
FILES = (COURSES, "center_info/Gioi_thieu_trung_tam.docx",
         "center_info/Cau_hoi_thuong_gap.docx", "sources.json")
FIELDS = (
    "Mục tiêu", "Đối tượng phù hợp", "Trình độ đầu vào", "Chuẩn đầu ra",
    "Nội dung đào tạo", "Thời lượng", "Học phí", "Lịch học", "Lịch khai giảng",
    "Hình thức học", "Điều kiện và hồ sơ đăng ký", "Cách thức và hạn đăng ký",
)
MISSING = "Chưa tìm thấy thông tin chính thức"
SOURCE_ID = re.compile(r"\bS\d{2,}\b")
URL = re.compile(r"https?://[^\s\[\]<>]+")
WORD = re.compile(r"[^\W_]+(?:[’'-][^\W_]+)*")
CONTACT_PATTERNS = {
    "phone": (r"\b0(?:\d[ .-]*){8,10}\d\b", r"\D"),
    "email": (r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", None),
    "office_room": (r"\bphòng\s+(\d{1,3})\b", None),
    "lecture_hall": (r"\bgiảng đường\s+([a-z]\d+)\b", None),
    "street_number": (r"\b(\d+)\s+an dương vương\b", None),
    "study_deadline_weeks": (r"\btối thiểu\s+(\d+)\s+tuần\b", None),
}
RISKS = {
    "fee_amount": r"\b\d[\d., ]*\s*(?:đồng|vnđ|vnd|₫|triệu|nghìn)\b",
    "date_to_review": r"\b\d{1,2}/\d{1,2}/\d{4}\b",
    "historical_context": r"tư liệu lịch sử|năm 2019",
    "course_exam_context": r"lệ phí thi|lịch thi|ngày thi|đăng ký thi",
}


def normalize(value):
    return " ".join(value.casefold().split())


def body_blocks(container, prefix=""):
    """Yield paragraph locations and count each table once, including nested tables."""
    table_number = paragraph_number = 0
    for block in container.iter_inner_content():
        if hasattr(block, "rows"):
            table_number += 1
            location = f"{prefix}table {table_number}"
            yield location, None, None
            seen = set()
            for row_number, row in enumerate(block.rows, 1):
                for column, cell in enumerate(row.cells, 1):
                    if cell._tc in seen:
                        continue
                    seen.add(cell._tc)
                    yield from body_blocks(cell, f"{location}, row {row_number}, cell {column}, ")
        else:
            paragraph_number += 1
            yield f"{prefix}paragraph {paragraph_number}", block.text, block.style.name


def valid_date(value):
    try:
        return date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        return False


def official_url(value):
    if not isinstance(value, str):
        return False
    try:
        parts = urlsplit(value)
        return (
            parts.scheme == "https" and
            parts.hostname in {"qnu.edu.vn", "www.qnu.edu.vn", "ttnn.qnu.edu.vn"} and
            parts.username is None and parts.password is None and parts.port in {None, 443}
        )
    except ValueError:
        return False


def inspect_sources(manifest, errors):
    if not isinstance(manifest, dict) or not isinstance(manifest.get("sources"), list):
        errors.append("sources.json must contain a sources array")
        return {}
    collected = manifest.get("collected_on")
    if not valid_date(collected):
        errors.append("Invalid manifest collection date")
    sources, urls = {}, set()
    for index, item in enumerate(manifest["sources"], 1):
        if not isinstance(item, dict) or not SOURCE_ID.fullmatch(str(item.get("id", ""))):
            errors.append(f"Invalid source ID at row {index}")
            continue
        key = item["id"]
        if key in sources:
            errors.append(f"Duplicate source ID: {key}")
            continue
        sources[key] = item
        for field in ("title", "date_basis", "status_at_collection"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                errors.append(f"{key}: missing {field}")
        url = item.get("url")
        if not official_url(url):
            errors.append(f"{key}: invalid official URL")
        elif url in urls:
            errors.append(f"{key}: duplicate URL")
        else:
            urls.add(url)
        if "publication_page_url" in item and not official_url(item["publication_page_url"]):
            errors.append(f"{key}: invalid publication page URL")
        published = item.get("published_or_updated_on")
        if (
            item.get("collected_on") != collected or "published_or_updated_on" not in item or
            (published is not None and
             (not valid_date(published) or (valid_date(collected) and published > collected)))
        ):
            errors.append(f"{key}: invalid or inconsistent dates")
    if not sources:
        errors.append("No sources found")
    return sources


def inspect_courses(blocks, errors):
    courses = {}
    fields = None
    for _, value, style in blocks:
        if style == "Heading 1":
            fields = None
            if re.match(r"^\d+\.\s", value):
                if value in courses:
                    errors.append(f"Repeated course heading: {value}")
                fields = courses[value] = {}
        if fields is not None and value and " — " in value:
            key, payload = value.split(" — ", 1)
            if key in FIELDS:
                if key in fields:
                    errors.append(f"Repeated course field: {key}")
                fields[key] = payload
    if not courses:
        errors.append("No course sections found")
    results = {}
    for name, values in courses.items():
        states = {}
        for field in FIELDS:
            value = values.get(field, "").strip()
            if not value:
                states[field] = "absent"
                errors.append(f"{name}: absent field {field}")
            elif value.rstrip(".") == MISSING:
                states[field] = "unknown"
            elif MISSING in value:
                states[field] = "partial"
            else:
                states[field] = "populated"
        results[name] = states
    return results


def audit():
    files, docs, errors = {}, {}, []
    sources = {}
    for name in FILES:
        path = RAW / name
        info = files[name] = {"exists": path.is_file(), "readable": False}
        try:
            data = path.read_bytes()
            info.update(size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
            if name.endswith(".json"):
                sources = inspect_sources(json.loads(data), errors)
                info["source_records"] = len(sources)
            else:
                with ZipFile(path) as archive:
                    bad_member = archive.testzip()
                    if bad_member:
                        raise BadZipFile(f"Invalid member CRC: {bad_member}")
                blocks = list(body_blocks(Document(path)))
                docs[name] = blocks
                paragraphs = [value for _, value, _ in blocks if value is not None]
                info.update(
                    paragraphs=sum(value is not None and not location.startswith("table ")
                                   for location, value, _ in blocks),
                    table_paragraphs=sum(value is not None and location.startswith("table ")
                                         for location, value, _ in blocks),
                    tables=sum(value is None for _, value, _ in blocks),
                    words=sum(len(WORD.findall(value)) for value in paragraphs),
                )
                if not info["words"]:
                    errors.append(f"{name}: empty document body")
            info["readable"] = True
        except (OSError, ValueError, KeyError, BadZipFile, PackageNotFoundError, XMLSyntaxError) as exc:
            errors.append(f"{name}: {type(exc).__name__}: {exc}")
    duplicates = defaultdict(list)
    facts = {label: defaultdict(set) for label in CONTACT_PATTERNS}
    flags, references = [], {}
    official_urls = {
        item[field] for item in sources.values() for field in ("url", "publication_page_url")
        if official_url(item.get(field))
    }
    for name, blocks in docs.items():
        references[name] = {"source_ids": [], "urls": []}
        ids, urls = set(), set()
        in_references = False
        for location, value, style in blocks:
            if not value:
                continue
            if style == "Heading 1" and value == "Nguồn kiểm chứng":
                in_references = True
            if in_references:
                continue
            ids.update(SOURCE_ID.findall(value))
            urls.update(match.rstrip(".,)") for match in URL.findall(value))
            normalized = normalize(value)
            duplicates[normalized].append({"file": name, "location": location})
            for label, (pattern, strip) in CONTACT_PATTERNS.items():
                for match in re.findall(pattern, normalized):
                    facts[label][name].add(re.sub(strip, "", match) if strip else match)
            for label, pattern in RISKS.items():
                if re.search(pattern, normalized):
                    flags.append({"kind": label, "file": name, "location": location, "text": value})
        references[name] = {"source_ids": sorted(ids), "urls": sorted(urls)}
        if not ids:
            errors.append(f"{name}: no source IDs in the document body")
        for key in sorted(ids - sources.keys()):
            errors.append(f"{name}: unknown source ID {key}")
        for url in sorted(urls - official_urls):
            errors.append(f"{name}: body URL outside source manifest: {url}")
        bibliography = False
        bibliography_text = []
        for _, value, style in blocks:
            if value and style == "Heading 1" and value == "Nguồn kiểm chứng":
                bibliography = True
            if value and bibliography:
                bibliography_text.append(value)
        bibliography = "\n".join(bibliography_text)
        for key in sorted(ids & sources.keys()):
            url = sources[key].get("url")
            if isinstance(url, str) and url not in bibliography:
                errors.append(f"{name}: source {key} URL is missing in bibliography")

    conflicts = []
    for label, by_file in facts.items():
        if len(set().union(*by_file.values())) > 1:
            conflicts.append({
                "field": label, "values_by_file": {name: sorted(values) for name, values in by_file.items()}
            })
    course_fields = inspect_courses(docs.get(COURSES, []), errors)
    return {
        "status": "failed" if errors else "passed_with_review" if conflicts else "passed",
        "scope": "Offline checks. Word counts use Unicode word tokens in body and table cells. "
                 "The script does not verify source content, semantic agreement or current enrollment.",
        "files": files, "errors": errors, "body_references": references,
        "sources_without_publication_date": sorted(
            key for key, source in sources.items() if source.get("published_or_updated_on") is None
        ),
        "same_text_across_documents": [
            {"normalized_text": value, "locations": locations}
            for value, locations in duplicates.items() if len({x["file"] for x in locations}) > 1
        ],
        "potential_conflicts": conflicts, "review_markers": flags,
        "course_field_status": course_fields,
        "course_field_totals": dict(Counter(state for fields in course_fields.values()
                                            for state in fields.values())),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, help="JSON notes from an independent source review")
    args = parser.parse_args()
    automatic = audit()
    fingerprint = {name: info["sha256"] for name, info in automatic["files"].items() if "sha256" in info}
    manual = {
        "status": "pending",
        "needed": ["Source accuracy and scope", "Current versus historical status",
                   "Semantic duplicates and contradictions", "RAG and rule-based suitability"],
    }
    if args.review:
        manual = json.loads(args.review.read_text(encoding="utf-8"))
        if manual.get("reviewed_sha256") != fingerprint or len(fingerprint) != len(FILES):
            parser.error("Manual review notes must match the SHA-256 hashes of the four inputs.")
    elif REPORT.is_file():
        previous = json.loads(REPORT.read_text(encoding="utf-8")).get("manual_review", {})
        if len(fingerprint) == len(FILES) and previous.get("reviewed_sha256") == fingerprint:
            manual = previous
    report = {"automatic_checks": automatic, "manual_review": manual}
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{automatic['status']} | manual: {manual['status']} | {REPORT.relative_to(ROOT)}")
    return int(bool(automatic["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
