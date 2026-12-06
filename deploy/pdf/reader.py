"""Read one bounded PDF inside an offline, memory-limited container."""
import io
import json
import re
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

MAX_BYTES = 4 * 1024 * 1024


def inspect_pdf():
    """Reject unsupported inputs before extracting pages or rendering a bounded preview."""
    data = sys.stdin.buffer.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES or not data.startswith(b"%PDF-"):
        raise ValueError("Invalid PDF")

    path = Path("/tmp/source.pdf")
    path.write_bytes(data)
    info = subprocess.run(["pdfinfo", str(path)], capture_output=True, timeout=5)
    if b"password" in info.stderr.lower() or re.search(rb"Encrypted:\s+yes", info.stdout):
        raise ValueError("Encrypted PDF")
    pages = re.search(rb"Pages:\s+(\d+)", info.stdout)
    if info.returncode or not pages:
        raise ValueError("Invalid PDF")
    count = int(pages[1])
    if not 1 <= count <= 30:
        raise ValueError("PDF exceeds the page limit")

    if len(sys.argv) > 1:
        page = int(sys.argv[1])
        if not 1 <= page <= count:
            raise ValueError("Invalid page")
        subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-scale-to", "1200",
                        "-png", "-singlefile", str(path), "/tmp/page"], check=True, timeout=6)
        sys.stdout.buffer.write(Path("/tmp/page.png").read_bytes())
        return

    subprocess.run(["pdftotext", "-enc", "UTF-8", str(path), "/tmp/text"], check=True, timeout=6)
    text = Path("/tmp/text").read_text()
    if "\x00" in text:
        raise ValueError("Invalid PDF")
    if len(text) > 24000:
        raise ValueError("PDF exceeds the text limit")
    parts = text.split("\f")
    pages = [part.strip() for part in parts[:count]]
    if len(pages) != count or not any(pages):
        raise ValueError("PDF has no readable text")
    print(json.dumps(pages))


def read_paragraphs(kind):
    """Extract inert text in document order, keeping paragraph numbers stable for citations."""
    body = sys.stdin.buffer.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError("Reference exceeds 4 MB")

    if kind == "md":
        text = body.decode("utf-8-sig").replace("\r\n", "\n").strip()
        paragraphs = re.split(r"\n[ \t]*\n+", text)
    else:
        with ZipFile(io.BytesIO(body)) as archive:
            if len(archive.infolist()) > 2048:
                raise ValueError("Invalid DOCX")
            info = archive.getinfo("word/document.xml")
            if info.file_size > MAX_BYTES:
                raise ValueError("DOCX text is too large")
            xml = archive.read(info).decode("utf-8-sig")

        # Read only the main Word document. Embedded objects and external links stay inert.
        if "<!DOCTYPE" in xml or "\x00" in xml:
            raise ValueError("Invalid DOCX")
        word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        root = ElementTree.fromstring(xml)
        if root.tag != word + "document":
            raise ValueError("Invalid DOCX")
        paragraphs = []
        for paragraph in root.iter(word + "p"):
            pieces = (node.text or "" if node.tag == word + "t" else
                      "\t" if node.tag == word + "tab" else "\n"
                      for node in paragraph.iter() if node.tag in {word + "t", word + "tab", word + "br"})
            paragraphs.append("".join(pieces).strip())

    if not any(paragraphs) or any("\x00" in part for part in paragraphs):
        raise ValueError("Reference has no readable text")
    if len(paragraphs) > 99 or sum(map(len, paragraphs)) > 24000:
        raise ValueError("Reference exceeds the text limit")
    print(json.dumps(paragraphs))


if __name__ == "__main__":
    try:
        if sys.argv[1:] in (["docx"], ["md"]):
            read_paragraphs(sys.argv[1])
        else:
            inspect_pdf()
    except (ValueError, OSError, KeyError, BadZipFile, ElementTree.ParseError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
