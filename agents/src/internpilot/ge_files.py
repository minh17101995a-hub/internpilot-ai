"""Synthetic files for P4.4 G-E (docs/v2/25): made at run time, never committed, no personal data.

Each valid file passes the web app's server-side check (apps/web/src/lib/upload-check/inspect.ts): a PDF with its
header and an %%EOF trailer, a DOCX whose ZIP central directory lists [Content_Types].xml and word/document.xml, a PNG
with IHDR first and IEND last, and a JPEG with SOI and EOI markers (a 1x1 grey baseline image). The broken PDF has no
trailer, so the web check rejects it as malformed; the oversize PDF is a given number of bytes long.
"""

from __future__ import annotations

import io
import struct
import zipfile
import zlib

NOTE = "Synthetic G-E test document. Not a CV. No personal data."
PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PNG = "image/png"
JPEG = "image/jpeg"


def pdf(note: str = NOTE) -> bytes:
    """A one-page PDF 1.4 with a correct cross-reference table."""
    text = "".join(ch for ch in note if ch.isascii() and ch not in "\\()")
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
               b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def broken_pdf() -> bytes:
    """Starts like a PDF but has no %%EOF trailer: the web check answers 'malformed'."""
    return b"%PDF-1.4\n" + b"% synthetic broken document for the G-E rejection path, no trailer\n" * 4


def sized_pdf(size: int) -> bytes:
    """A PDF-shaped file of exactly `size` bytes (header, comment padding, trailer), for the bucket size limit."""
    head, tail = b"%PDF-1.4\n", b"\n%%EOF\n"
    if size < len(head) + len(tail):
        raise ValueError("size too small for a PDF-shaped file")
    return head + b"%" * (size - len(head) - len(tail)) + tail


def docx(note: str = NOTE) -> bytes:
    """A minimal WordprocessingML package; fixed timestamps, so the bytes are the same on every run."""
    parts = {
        "[Content_Types].xml": ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                                '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                                '<Default Extension="xml" ContentType="application/xml"/>'
                                '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument'
                                '.wordprocessingml.document.main+xml"/></Types>'),
        "_rels/.rels": ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                        'officeDocument" Target="word/document.xml"/></Relationships>'),
        "word/document.xml": ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                              '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p>'
                              f'<w:r><w:t>{note}</w:t></w:r></w:p></w:body></w:document>'),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in parts.items():
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, content)
    return buf.getvalue()


def png() -> bytes:
    """A 1x1 white RGB image."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"\x00\xff\xff\xff")) + chunk(b"IEND", b"")


def jpeg() -> bytes:
    """A 1x1 grey baseline JPEG: one quantisation table, one-symbol Huffman tables, and a single block whose DC
    difference and AC coefficients are all zero."""
    dqt = b"\xff\xdb\x00\x43\x00" + b"\x01" * 64
    sof0 = b"\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00"
    one_symbol = b"\x01" + b"\x00" * 15 + b"\x00"                  # one code of length 1, for symbol 0
    dht = b"\xff\xc4\x00\x14\x00" + one_symbol + b"\xff\xc4\x00\x14\x10" + one_symbol
    sos = b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00"
    scan = b"\x3f"                                                   # DC '0', EOB '0', padded with ones
    return b"\xff\xd8" + dqt + sof0 + dht + sos + scan + b"\xff\xd9"


def browser_set() -> dict[str, tuple[bytes, str]]:
    """The files the owner uploads in the browser part: name -> (bytes, content type)."""
    return {"valid.pdf": (pdf(), PDF), "valid.docx": (docx(), DOCX), "receipt.png": (png(), PNG),
            "receipt.jpg": (jpeg(), JPEG), "broken.pdf": (broken_pdf(), PDF)}
