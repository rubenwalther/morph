"""Insert whole images at once instead of stroke by stroke with the mouse (Windows has only one
mouse pointer).

Claude writes an SVG. Here it is checked strictly (nothing from the network, no files, no scripts,
at most 200 KB), turned into pixels in a short process of its own with Qt (PySide6.QtSvg), put as an
image into the Windows clipboard (CF_DIB) and inserted into the front window with Ctrl+V. Ctrl+V
goes through the gatekeeper in tools/image_export.py like every key.

Why a process of its own: the main program has no Qt application, and text in the SVG needs one. If
Qt crashes or a maliciously nested SVG hangs, only this process ends (time limit).
"""

from __future__ import annotations

import os
import re
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
from typing import Any

MAX_BYTES = 200_000
MAX_ELEMENTS = 3000
MAX_DEPTH = 32  # nesting; real drawings hardly need ten
# These four draw their content anew every time something uses them. If they refer to each other,
# that multiplies (a few hundred characters of SVG, billions of steps): never one inside another,
# few per image, little content.
MULTIPLIERS = {"pattern", "marker", "mask", "clipPath"}
MAX_MULTIPLIERS = 24
MAX_CONTENT = 60  # elements in one of them
# width or height in units: a pattern with 1e9 pixels fills the memory otherwise
MAX_MEASURE = 20_000
MAX_SIDE = 2560
MIN_SIDE = 16
TIME_LIMIT_S = 20
SVG_NS, XLINK_NS, XML_NS = (
    "http://www.w3.org/2000/svg",
    "http://www.w3.org/1999/xlink",
    "http://www.w3.org/XML/1998/namespace",
)
# Only what draws an image. Left out are among others image (loads files), use (can multiply), style
# (CSS with @import and url), a, script, foreignObject, filters (feImage loads files) and
# animations.
ELEMENTS = {
    "svg",
    "g",
    "defs",
    "title",
    "desc",
    "path",
    "rect",
    "circle",
    "ellipse",
    "line",
    "polyline",
    "polygon",
    "text",
    "tspan",
    "textPath",
    "linearGradient",
    "radialGradient",
    "stop",
    "clipPath",
    "mask",
    "pattern",
    "marker",
}
XML_HEADER = re.compile(r"^\ufeff?\s*<\?xml\s[^<>]*?\?>")
BMP_HEADER, DIB_HEADER = 14, 40
# On Windows the normal platform first: only it knows the Windows fonts ("offscreen" looks for fonts
# in a Qt folder that PySide6 does not bring along, then text is missing). No window appears.
# Elsewhere first without a screen.
PLATFORMS = ("", "offscreen") if sys.platform == "win32" else ("offscreen", "")


class SvgError(ValueError):
    pass


def _name(tag: str) -> tuple[str, str]:
    if tag.startswith("{"):
        namespace, _, local_name = tag[1:].partition("}")
        return namespace, local_name
    return "", tag


def check_svg(svg: object) -> str:
    """Return the SVG if it only draws, otherwise SvgError with a sentence Claude understands."""
    if not isinstance(svg, str) or not svg.strip():
        raise SvgError("Das SVG ist leer.")
    size = len(svg.encode("utf-8"))
    if size > MAX_BYTES:
        raise SvgError(
            f"Das SVG hat {size // 1000} KB, erlaubt sind höchstens {MAX_BYTES // 1000} KB."
        )
    lower = svg.lower()
    if "<!doctype" in lower or "<!entity" in lower:
        raise SvgError("DOCTYPE und ENTITY sind nicht erlaubt.")
    # only the header line <?xml ...?> at the very front, no xml-stylesheet and the like
    if "<?" in XML_HEADER.sub("", svg, count=1):
        raise SvgError("Verarbeitungsanweisungen (<?...?>) sind nicht erlaubt.")
    if (
        (header := XML_HEADER.match(svg))
        and (encoding := re.search(r"encoding\s*=\s*['\"]([^'\"]*)", header[0]))
        and encoding[1].lower().replace("-", "").replace("_", "") != "utf8"
    ):
        raise SvgError(
            "Nur UTF-8 (Qt bekommt Bytes und würde eine andere Kodierung anders lesen als diese "
            "Prüfung)."
        )
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as error:
        raise SvgError(f"Kein gültiges XML: {error}") from None
    if _name(root.tag) not in (("", "svg"), (SVG_NS, "svg")):
        raise SvgError("Das äusserste Element muss <svg> sein.")
    _check_effort(root)
    for number, element in enumerate(root.iter()):
        if number >= MAX_ELEMENTS:
            raise SvgError(f"Mehr als {MAX_ELEMENTS} Elemente.")
        namespace, local_name = _name(element.tag)
        if namespace not in ("", SVG_NS) or local_name not in ELEMENTS:
            raise SvgError(
                f"<{local_name}> ist nicht erlaubt. Erlaubt: {', '.join(sorted(ELEMENTS))}."
            )
        for key, value in element.attrib.items():
            _check_attribute(local_name, *_name(key), value)
    return svg


def _check_effort(root: ET.Element) -> None:
    """Limit depth, number and mutual references of the multipliers (see MULTIPLIERS).

    Without recursion: a very deeply nested SVG shall give a message here, not blow up the stack of
    Python or Qt.
    """
    ids = {element.get("id"): _name(element.tag)[1] for element in root.iter() if element.get("id")}
    open_elements: list[tuple[ET.Element, int, int | None]] = [(root, 1, None)]
    total = multipliers = 0
    content: dict[int, int] = {}
    while open_elements:
        element, depth, inside = open_elements.pop()
        total += 1
        if total > MAX_ELEMENTS:
            raise SvgError(f"Mehr als {MAX_ELEMENTS} Elemente.")
        if depth > MAX_DEPTH:
            raise SvgError(f"Tiefer als {MAX_DEPTH} Ebenen verschachtelt.")
        local_name = _name(element.tag)[1]
        if local_name in MULTIPLIERS:
            multipliers += 1
            if multipliers > MAX_MULTIPLIERS:
                raise SvgError(
                    f"Mehr als {MAX_MULTIPLIERS} pattern, marker, mask und clipPath zusammen."
                )
            if inside is not None:
                raise SvgError(
                    f"<{local_name}> in einem anderen pattern, marker, mask oder clipPath ist "
                    f"nicht erlaubt."
                )
        if inside is not None or local_name in MULTIPLIERS:
            for target in _references(element):
                if ids.get(target) in MULTIPLIERS:
                    raise SvgError(
                        f"<{local_name}> verweist aus einem pattern, marker, mask oder clipPath "
                        f"auf ein weiteres (#{target[:40]})."
                    )
        if inside is not None:
            content[inside] = content.get(inside, 0) + 1
            if content[inside] > MAX_CONTENT:
                raise SvgError(
                    f"Mehr als {MAX_CONTENT} Elemente in einem pattern, marker, mask oder clipPath."
                )
        for attribute in ("width", "height", "markerWidth", "markerHeight"):
            number = re.match(r"\s*([+-]?[\d.]+(?:e[+-]?\d+)?)", element.get(attribute) or "", re.I)
            if number and _too_large(number[1]):
                raise SvgError(
                    f"{attribute} an <{local_name}> ist zu gross (höchstens {MAX_MEASURE})."
                )
        inner = id(element) if local_name in MULTIPLIERS else inside
        open_elements.extend((child, depth + 1, inner) for child in element)


def _too_large(number: str) -> bool:
    try:
        return not abs(float(number)) <= MAX_MEASURE
    except ValueError:
        return False


def _references(element: ET.Element) -> list[str]:
    """The ids an element points to: href="#id" and url(#id) in every attribute."""
    out = []
    for key, value in element.attrib.items():
        if _name(key)[1] == "href" and value.strip().startswith("#"):
            out.append(value.strip()[1:])
        out += [
            reference.strip()
            for reference in re.findall(r"url\(\s*['\"]?\s*#([^)'\"]*)", value, re.I)
        ]
    return out


def _check_attribute(element: str, namespace: str, name: str, value: str) -> None:
    if (
        namespace not in ("", XLINK_NS, XML_NS)
        or (namespace == XML_NS and name not in ("space", "lang"))
        or (namespace == XLINK_NS and name != "href")
    ):
        raise SvgError(f"Attribut {name} an <{element}> ist nicht erlaubt.")
    if name.lower().startswith("on"):
        raise SvgError(f"Ereignis-Attribute wie {name} sind nicht erlaubt.")
    if "\\" in value:  # CSS escapes such as u\72l( could get around the check below
        raise SvgError(f"Rückstriche in Attributen sind nicht erlaubt ({name} an <{element}>).")
    if name == "href" and not value.strip().startswith("#"):
        raise SvgError("Verweise nur innerhalb des SVG (#id), nie auf Dateien oder Webseiten.")
    dense = re.sub(r"\s+", "", value).lower()
    if any(not part.lstrip("'\"").startswith("#") for part in dense.split("url(")[1:]):
        raise SvgError("url(...) nur innerhalb des SVG (#id), nie auf Dateien oder Webseiten.")
    if any(word in dense for word in ("javascript:", "@import", "expression(")):
        raise SvgError(f"Unerlaubter Inhalt in {name} an <{element}>.")


def _usable(value: Any) -> float | None:
    """The number itself if it can be a width or height, otherwise None."""
    is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
    return value if is_number and value == value and 0 < value < 1e6 else None


def target_size(
    svg_width: float | None,
    svg_height: float | None,
    width: float | None = None,
    height: float | None = None,
) -> tuple[int, int]:
    """Target size in pixels: from width and height, otherwise from the SVG.

    If only one is given, the aspect ratio stays. At most MAX_SIDE per side (then shrunk, the aspect
    ratio stays), at least MIN_SIDE.
    """
    natural_width, natural_height = _usable(svg_width), _usable(svg_height)
    if natural_width is None or natural_height is None:
        natural_width, natural_height = 800, 600
    width, height = _usable(width), _usable(height)
    if width and height:
        width_there, height_there = width, height
    elif width:
        width_there, height_there = width, width * natural_height / natural_width
    elif height:
        width_there, height_there = height * natural_width / natural_height, height
    else:
        width_there, height_there = natural_width, natural_height
    factor = min(1.0, MAX_SIDE / max(width_there, height_there))
    return max(MIN_SIDE, min(MAX_SIDE, round(width_there * factor))), max(
        MIN_SIDE, min(MAX_SIDE, round(height_there * factor))
    )


def dib_from_bmp(bmp: bytes) -> tuple[bytes, tuple[int, int]]:
    """The BMP file from the drawing process without its 14-byte header is exactly the format
    CF_DIB. Checks the layout strictly.
    """
    if (
        not isinstance(bmp, (bytes, bytearray))
        or len(bmp) < BMP_HEADER + DIB_HEADER
        or bmp[:2] != b"BM"
    ):
        raise OSError("Der Rechenprozess lieferte kein BMP-Bild.")
    offset = struct.unpack_from("<I", bmp, 10)[0]
    header, width, height, planes, bits, compression = struct.unpack_from(
        "<IiiHHI", bmp, BMP_HEADER
    )
    if (
        header != DIB_HEADER
        or offset != BMP_HEADER + DIB_HEADER
        or planes != 1
        or bits not in (24, 32)
        or compression != 0
    ):
        raise OSError(f"Unerwartetes BMP (Kopf {header}, {bits} Bit, Kompression {compression}).")
    if not (0 < width <= MAX_SIDE and 0 < abs(height) <= MAX_SIDE):
        raise OSError(f"Unerwartete Bildgrösse {width} x {height}.")
    row_bytes = (width * bits + 31) // 32 * 4
    end = offset + row_bytes * abs(height)
    if len(bmp) < end:
        raise OSError("Das BMP ist abgeschnitten.")
    return bytes(bmp[BMP_HEADER:end]), (width, abs(height))


def dib_from_photo(photo: Any) -> tuple[bytes, tuple[int, int]]:
    """A piece of a screenshot (Pillow) for inserting (CF_DIB), at most MAX_SIDE per side."""
    import io

    factor = min(1.0, MAX_SIDE / max(photo.size))
    if factor < 1:
        from PIL import Image

        photo = photo.resize(
            (max(round(photo.width * factor), 1), max(round(photo.height * factor), 1)),
            Image.LANCZOS,
        )
    buffer = io.BytesIO()
    photo.save(buffer, "BMP")
    return dib_from_bmp(buffer.getvalue())


def _number_argument(value: object) -> str:
    number = _usable(value)
    return "-" if number is None else str(int(number))


def render(
    svg: str,
    width: float | None = None,
    height: float | None = None,
    child: list[str] | None = None,
) -> tuple[bytes, tuple[int, int]]:
    """SVG to CF_DIB, in a process of its own.

    Returns (dib, (width, height)). SVG that is not allowed: SvgError, every other mishap (no
    PySide6, time limit, broken image): OSError.
    """
    check_svg(svg)
    command = (child or [sys.executable, "-m", "morph.desktop.images"]) + [
        _number_argument(width),
        _number_argument(height),
    ]
    last_message = ""
    for platform in PLATFORMS:  # if the first platform does not work, the second
        env = {key: value for key, value in os.environ.items() if key != "QT_QPA_PLATFORM"} | (
            {"QT_QPA_PLATFORM": platform} if platform else {}
        )
        try:
            result = subprocess.run(
                command,
                input=svg.encode("utf-8"),
                capture_output=True,
                timeout=TIME_LIMIT_S,
                env=env,
                # no console window
                creationflags=0x08000000 if sys.platform == "win32" else 0,
            )
        except subprocess.TimeoutExpired:
            raise OSError(
                f"Das Bild zu rechnen dauerte länger als {TIME_LIMIT_S} Sekunden. Einfacher "
                f"zeichnen."
            ) from None
        if result.returncode == 0:
            return dib_from_bmp(result.stdout)
        last_message = result.stderr.decode("utf-8", "replace").strip()
        # Qt does not understand the SVG: another platform does not help then either
        if result.returncode == 4:
            break
    raise OSError(f"Das Bild liess sich nicht rechnen: {last_message[-200:] or 'ohne Meldung'}")


def _draw(svg: bytes, width: float | None, height: float | None) -> bytes:
    """In the drawing process: SVG to a BMP file with Qt, white background (Paint knows no
    transparency).
    """
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
    from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    _app = QGuiApplication([sys.argv[0]])  # noqa: F841 - fonts for <text> need a Qt application
    renderer = QSvgRenderer(QByteArray(svg))
    if not renderer.isValid():
        raise SvgError("Qt versteht dieses SVG nicht.")
    default_size = renderer.defaultSize()
    width_px, height_px = target_size(default_size.width(), default_size.height(), width, height)
    image = QImage(width_px, height_px, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    renderer.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
    renderer.render(painter, QRectF(0, 0, width_px, height_px))
    painter.end()
    buffer = QByteArray()
    target = QBuffer(buffer)
    target.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(target, "BMP"):
        raise OSError("Qt konnte das BMP nicht schreiben.")
    target.close()
    return bytes(buffer.data())


def put_on_clipboard(dib: bytes) -> int:
    """Put the image as CF_DIB into the Windows clipboard, not into its history and not into the
    cloud. Returns the sequence number; what was in it before (text) is put back by
    tools/image_export.py after inserting. The ctypes part is in clipboard.py.
    """
    from . import clipboard

    return clipboard.set_content(clipboard.CF_DIB, dib, private=True)


def main(argv: list[str]) -> int:
    """Drawing process: SVG on standard input, BMP on standard output.

    Return value 4: Qt does not understand the SVG.
    """
    numbers = [int(argument) if argument.isdigit() else None for argument in argv]
    width, height = numbers if len(numbers) == 2 else (None, None)
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    try:
        check_svg(raw.decode("utf-8"))  # once more: the process checks itself, whoever calls it
        bmp = _draw(raw, width, height)
    except SvgError as error:
        print(f"SVG abgelehnt: {error}", file=sys.stderr)
        return 4
    except UnicodeDecodeError:
        print("SVG ist kein UTF-8", file=sys.stderr)
        return 4
    except ImportError as error:
        print(
            f"PySide6 fehlt ({error.name}); unter Windows mit uv sync installieren", file=sys.stderr
        )
        return 3
    except Exception as error:  # noqa: BLE001 - every other mishap as a short message
        print(f"{type(error).__name__}: {str(error)[:160]}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(bmp)
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
