"""Writes a small real PDF without any library.

Qt could write one too, but without a visible desktop it finds no fonts on Windows, and the pages
stay empty. Helvetica is built into every PDF reader, so nothing has to be embedded here.
"""

from pathlib import Path


def write_pdf(path: Path, page_texts: list[str]) -> None:
    """One page per text, plain ASCII without parentheses."""
    page_numbers = [4 + 2 * index for index in range(len(page_texts))]
    kids = " ".join(f"{number} 0 R" for number in page_numbers)
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_texts)} >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for number, text in zip(page_numbers, page_texts, strict=True):
        content = f"BT /F1 24 Tf 72 700 Td ({text}) Tj ET"
        objects.append(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {number + 1} 0 R >>"
        )
        objects.append(f"<< /Length {len(content)} >>\nstream\n{content}\nendstream")

    data = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(data))
        data += f"{number} 0 obj\n{body}\nendobj\n".encode("ascii")

    table_start = len(data)
    table = f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    table += "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
    trailer = f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
    data += f"{table}{trailer}startxref\n{table_start}\n%%EOF\n".encode("ascii")
    path.write_bytes(data)
