#!/usr/bin/env python3
"""
bdf_to_winfnt.py -- Convert an (ASCII / Latin) BDF bitmap font into a
standard Windows raster font (.FNT, version 2.0 or 3.0).

Why this format
---------------
The Windows raster .FNT is an old, well documented, industry-standard
bitmap font container.  It stores a per-glyph WIDTH TABLE, so it handles
fixed-width and proportional fonts alike, with any cell height.  ScummVM
reads it natively (Graphics::WinFont::loadFromFNT, versions 2.0 and 3.0),
and so do FreeType, Wine, FontForge, etc.  (This is NOT the custom CZHT
format from bdf_to_czht_fnt.py -- that one has no width information.)

Layout written (all little-endian)
----------------------------------
  header        118 bytes (v2.0) or 148 bytes (v3.0)
  glyph table   (last-first+2) entries: u16 width + u16 offset (v2.0)
                                        or u16 width + u32 offset (v3.0)
                the extra last entry is the sentinel Windows requires
  bitmaps       per glyph: ceil(width/8) byte-columns, each column is
                `height` bytes top->bottom, MSB = leftmost pixel of that
                8-pixel column (this is the Windows/ScummVM layout, NOT
                BDF's row-major layout)
  face name     NUL-terminated string (dfFace points at it)

Glyph cell model
----------------
A Windows glyph is just a  width x height  cell drawn from its top-left
corner; there is no per-glyph offset/bbox.  So each BDF glyph is placed
into a cell like this:
    width  = DWIDTH (the BDF advance)           [proportional or fixed]
    height = FONT_ASCENT + FONT_DESCENT         [must be 7..32]
    row    = FONT_ASCENT - BBXyoff - BBXheight  (+ --dy)
    column = BBXxoff                            (+ --dx)
Ink that falls outside the cell is handled by --overhang:
    widen (default)  grow the cell so no pixel is lost (spacing changes
                     slightly for those glyphs; a warning is printed)
    clip             keep the advance exactly, drop pixels outside it
--mono W forces every glyph into a W-pixel-wide cell (fixed-pitch output
from a proportional BDF), aligned with --align left|center.
============================================================================
"""
import argparse
import struct
import sys

MIN_HEIGHT, MAX_HEIGHT = 7, 32


# ---------------------------------------------------------------------
# BDF parsing (only what an ASCII/Latin bitmap font needs)
# ---------------------------------------------------------------------

class Glyph:
    __slots__ = ("code", "bbw", "bbh", "bbxoff", "bbyoff", "dwidth", "rows")

    def __init__(self, code, bbw, bbh, bbxoff, bbyoff, dwidth, rows):
        self.code, self.bbw, self.bbh = code, bbw, bbh
        self.bbxoff, self.bbyoff, self.dwidth, self.rows = bbxoff, bbyoff, dwidth, rows


class Bdf:
    def __init__(self):
        self.props = {}
        self.xlfd = None
        self.fbb = None          # FONTBOUNDINGBOX (w, h, xoff, yoff)
        self.ascent = None
        self.descent = None
        self.glyphs = {}         # ENCODING -> Glyph
        self.warnings = []


def _normalize_rows(hex_rows, bbw, bbh):
    """Hex strings -> ints aligned to exactly ceil(bbw/8) bytes, padded or
    truncated to bbh rows (tolerates sloppy generators)."""
    want = ((bbw + 7) // 8) * 8
    out = []
    for h in hex_rows[:bbh]:
        if not h:
            out.append(0)
            continue
        v, have = int(h, 16), len(h) * 4
        v = v >> (have - want) if have > want else v << (want - have)
        out.append(v)
    out += [0] * (bbh - len(out))
    return out


def parse_bdf(path, max_code=0xFF):
    font = Bdf()
    in_props = False
    cur = None               # dict for the glyph being read
    in_bitmap = False
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for raw in f:
            line = raw.strip()
            if in_bitmap:
                if line == "ENDCHAR":
                    in_bitmap = False
                    enc = cur["enc"]
                    if cur.get("bbx") is not None and 0 <= enc <= max_code:
                        bbw, bbh, bx, by = cur["bbx"]
                        rows = cur["rows"]
                        if len(rows) != bbh:
                            font.warnings.append(f"glyph U+{enc:04X}: BITMAP has {len(rows)} rows, BBX says {bbh}")
                        dw = cur.get("dwidth")
                        if dw is None:
                            dw = max(0, bx + bbw)
                            font.warnings.append(f"glyph U+{enc:04X}: no DWIDTH, using BBX right edge ({dw})")
                        font.glyphs[enc] = Glyph(enc, bbw, bbh, bx, by, dw,
                                                 _normalize_rows(rows, bbw, bbh))
                    cur = None
                else:
                    cur["rows"].append(line)
                continue
            if line.startswith("STARTPROPERTIES"):
                in_props = True
            elif line.startswith("ENDPROPERTIES"):
                in_props = False
            elif line.startswith("STARTCHAR"):
                cur = {"enc": -1, "rows": []}
            elif cur is not None:
                if line.startswith("ENCODING"):
                    parts = line.split()
                    # "ENCODING -1 N" (non-standard) -> unencoded, skipped
                    cur["enc"] = int(parts[1])
                elif line.startswith("DWIDTH"):
                    cur["dwidth"] = int(line.split()[1])
                elif line.startswith("BBX"):
                    p = line.split()
                    cur["bbx"] = (int(p[1]), int(p[2]), int(p[3]), int(p[4]))
                elif line.startswith("BITMAP"):
                    in_bitmap = True
            elif in_props:
                kv = line.split(None, 1)
                if len(kv) == 2:
                    font.props[kv[0]] = kv[1].strip().strip('"')
            elif line.startswith("FONT "):
                font.xlfd = line[5:].strip()
            elif line.startswith("FONTBOUNDINGBOX"):
                p = line.split()
                font.fbb = (int(p[1]), int(p[2]), int(p[3]), int(p[4]))

    pr = font.props
    if "FONT_ASCENT" in pr and "FONT_DESCENT" in pr:
        font.ascent, font.descent = int(pr["FONT_ASCENT"]), int(pr["FONT_DESCENT"])
    elif font.fbb:
        # Fallback: derive from FONTBOUNDINGBOX (h, yoff)
        font.ascent = font.fbb[1] + font.fbb[3]
        font.descent = -font.fbb[3]
        font.warnings.append("FONT_ASCENT/FONT_DESCENT missing; derived from FONTBOUNDINGBOX")
    else:
        raise ValueError("BDF has neither FONT_ASCENT/FONT_DESCENT nor FONTBOUNDINGBOX")
    return font


# ---------------------------------------------------------------------
# Glyph -> cell
# ---------------------------------------------------------------------

def build_cell(g, ascent, height, dx, dy, overhang, mono, align):
    """Return (width, rows, lossy) where rows is `height` ints of `width`
    bits (MSB = leftmost).  lossy=True means ink was clipped or the cell
    was widened beyond the BDF advance."""
    ink_l = g.bbxoff + dx
    ink_r = ink_l + g.bbw
    lossy = False
    shift = 0

    if mono:
        width = mono
        shift = (width - g.dwidth) // 2 if align == "center" else 0
    elif overhang == "widen":
        pad = max(0, -ink_l)
        width = max(g.dwidth, ink_r) + pad
        shift = pad
        lossy = width != g.dwidth
    else:
        width = g.dwidth

    top = ascent - g.bbyoff - g.bbh + dy
    bpr_bits = ((g.bbw + 7) // 8) * 8
    rows = [0] * height
    for i, rv in enumerate(g.rows):
        r = top + i
        for c in range(g.bbw):
            if not (rv >> (bpr_bits - 1 - c)) & 1:
                continue
            x = ink_l + c + shift
            if 0 <= r < height and 0 <= x < width:
                rows[r] |= 1 << (width - 1 - x)
            else:
                lossy = True
    return width, rows, lossy


def pack_cell(rows, width, height):
    cols = (width + 7) // 8
    out = bytearray()
    for j in range(cols):
        sh = cols * 8 - width
        for k in range(height):
            out.append((((rows[k] << sh) >> (8 * (cols - 1 - j))) & 0xFF))
    return bytes(out)


# ---------------------------------------------------------------------
# .FNT writer
# ---------------------------------------------------------------------

HDR_V2 = "<HI60sHHHHHHHBBBHBHHBHHBBBBHIIIIB"
HDR_V3 = HDR_V2 + "IHHHI16s"


def _hdr_size(version):
    return struct.calcsize(HDR_V3 if version == 0x300 else HDR_V2)


def write_fnt(font, out_path, first, last, default_code, default_semantics,
              version_opt, face, dx, dy, overhang, mono, align, verbose=True):
    height = font.ascent + font.descent
    pr = font.props

    present = sorted(c for c in font.glyphs if first <= c <= last)
    if not present:
        raise ValueError(f"BDF has no glyphs in range 0x{first:02X}-0x{last:02X}")
    first, last = present[0], present[-1]       # trim to what exists

    # blank-glyph width for gaps / sentinel: the space glyph, else average
    if 0x20 in font.glyphs:
        gap_w = mono or font.glyphs[0x20].dwidth
    else:
        gap_w = mono or max(1, round(sum(font.glyphs[c].dwidth for c in present) / len(present)))

    cells, n_lossy = [], 0
    for code in range(first, last + 1):
        g = font.glyphs.get(code)
        if g is None:
            cells.append((gap_w, [0] * height))
            continue
        w, rows, lossy = build_cell(g, font.ascent, height, dx, dy, overhang, mono, align)
        n_lossy += lossy
        cells.append((w, rows))
    cells.append((gap_w, [0] * height))          # sentinel glyph

    widths = [w for w, _ in cells[:-1]]
    fixed = len(set(widths)) == 1
    max_w = max(widths)
    avg_w = round(sum(widths) / len(widths))

    # --- choose version -------------------------------------------------
    blobs = [pack_cell(rows, w, height) for w, rows in cells]
    body_len = sum(len(b) for b in blobs)

    def layout(version):
        entry = 6 if version == 0x300 else 4
        bits_off = _hdr_size(version) + entry * len(cells)
        return bits_off, bits_off + body_len

    if version_opt == "auto":
        version = 0x200 if layout(0x200)[1] < 0x10000 else 0x300
    else:
        version = 0x200 if version_opt == "2" else 0x300
        if version == 0x200 and layout(0x200)[1] >= 0x10000:
            raise ValueError("data exceeds 64 KB; v2.0 has 16-bit offsets -- use --fnt-version 3 or auto")
    bits_off, face_off = layout(version)
    total = face_off + len(face.encode("latin-1", "replace")) + 1

    # --- metadata -------------------------------------------------------
    dpi = int(pr.get("RESOLUTION_Y", 96) or 96)
    points = round(int(pr["POINT_SIZE"]) / 10) if "POINT_SIZE" in pr else round(height * 72 / dpi)
    weight = 700 if "bold" in pr.get("WEIGHT_NAME", "").lower() else 400
    italic = 1 if pr.get("SLANT", "R").upper() in ("I", "O") else 0
    copyright_ = pr.get("COPYRIGHT", "").encode("latin-1", "replace")[:59]
    dfdefault = default_code if default_semantics == "scummvm" else default_code - first
    width_bytes = min(0xFFFF, sum((w + 7) // 8 for w in widths))

    args = [version, total, copyright_.ljust(60, b"\0"),
            0, points, dpi, dpi,                       # type=raster, points, vres, hres
            font.ascent, 0, 0,                         # ascent, internal/external leading
            italic, 0, 0, weight, 0,                   # italic, underline, strike, weight, charset=ANSI
            max_w if fixed else 0,                     # dfPixWidth: fixed pitch -> width, proportional -> 0
            height, 0 if fixed else 1,                 # pixHeight, pitchAndFamily (bit0 = variable)
            avg_w, max_w, first, last, dfdefault,
            max(0, min(255, (0x20 - first) if first <= 0x20 <= last else 0)),  # break char (relative)
            width_bytes, 0, face_off, 0, bits_off, 0]
    if version == 0x300:
        args += [0, 0, 0, 0, 0, b"\0" * 16]
    header = struct.pack(HDR_V3 if version == 0x300 else HDR_V2, *args)
    assert len(header) == _hdr_size(version)

    table = bytearray()
    off = bits_off
    for (w, _), blob in zip(cells, blobs):
        table += struct.pack("<HI" if version == 0x300 else "<HH", w, off)
        off += len(blob)
    data = header + bytes(table) + b"".join(blobs) + face.encode("latin-1", "replace") + b"\0"
    assert len(data) == total

    with open(out_path, "wb") as f:
        f.write(data)

    if verbose:
        kind = f"fixed-pitch {max_w}px" if fixed else f"proportional {min(widths)}-{max_w}px (avg {avg_w})"
        print(f"Wrote {out_path}: Windows FNT v{version >> 8}.0, {len(cells) - 1} glyphs "
              f"0x{first:02X}-0x{last:02X}, {kind}, height {height} (ascent {font.ascent}), "
              f"{total} bytes, face '{face}'.")
        if n_lossy:
            what = "had ink clipped" if (overhang == "clip" or mono) else "were widened beyond their DWIDTH or clipped"
            print(f"  WARNING: {n_lossy} glyphs {what} (see --overhang / --mono / --dx / --dy).")
    return data


# ---------------------------------------------------------------------
# Reader that mirrors ScummVM's WinFont::loadFromFNT (used for self-check
# and --preview; independent of the writer's own data structures)
# ---------------------------------------------------------------------

class WinFnt:
    pass


def read_fnt(data):
    r = WinFnt()
    version = struct.unpack_from("<H", data, 0)[0]
    if version not in (0x200, 0x300):
        raise ValueError(f"bad FNT version {version:04x}")
    (_, _size, _cp, ftype, r.points, vres, hres, r.ascent, _il, _el, r.italic, _u, _s,
     r.weight, _cs, pix_width, r.height, _pf, _avg, r.max_width, r.first, r.last,
     r.default, _brk, _wb, _dev, _face, _bp, _bo) = struct.unpack_from(HDR_V2[:-1], data, 0)
    pos = struct.calcsize(HDR_V2)
    if version == 0x300:
        pos = struct.calcsize(HDR_V3)
    if ftype & 1:
        raise ValueError("vector font")
    n = r.last - r.first + 2
    r.glyphs = []
    ent = 6 if version == 0x300 else 4
    for i in range(n):
        if version == 0x300:
            w, off = struct.unpack_from("<HI", data, pos + i * ent)
        else:
            w, off = struct.unpack_from("<HH", data, pos + i * ent)
        if pix_width:
            w = pix_width
        r.glyphs.append((w, off))
    r.bitmaps = []
    for i in range(n - 1):                       # sentinel bitmap is not read
        w, off = r.glyphs[i]
        px = [[0] * w for _ in range(r.height)]
        p = off
        for j in range((w + 7) // 8):
            for k in range(r.height):
                b = data[p]
                p += 1
                for l in range(8):
                    if j * 8 + l < w:
                        px[k][j * 8 + l] = 1 if b & (0x80 >> l) else 0
        r.bitmaps.append(px)
    r.version, r.pix_width = version, pix_width
    return r


def char_index(r, ch):
    if ch < r.first or ch > r.last:
        ch = r.default                           # ScummVM: absolute default char
    return ch - r.first


def render_text(r, text):
    lines = [""] * r.height
    for ch in text:
        i = char_index(r, ord(ch))
        w = r.glyphs[i][0]
        for k in range(r.height):
            lines[k] += "".join("#" if v else "." for v in r.bitmaps[i][k])
    return "\n".join(lines)


def self_check(font, data, first, dx, dy, overhang, mono, align):
    """Re-read the file the way ScummVM does and compare every glyph with
    the cell we meant to write."""
    r = read_fnt(data)
    height = font.ascent + font.descent
    bad = 0
    for i in range(r.last - r.first + 1):
        g = font.glyphs.get(r.first + i)
        if g is None:
            continue
        w, rows, _ = build_cell(g, font.ascent, height, dx, dy, overhang, mono, align)
        if r.glyphs[i][0] != w:
            bad += 1
            continue
        for k in range(height):
            exp = [(rows[k] >> (w - 1 - c)) & 1 for c in range(w)]
            if exp != r.bitmaps[i][k]:
                bad += 1
                break
    return bad


# ---------------------------------------------------------------------

def _parse_range(s):
    lo, _, hi = s.partition("-")
    lo, hi = int(lo, 16), int(hi, 16)
    if not (0 <= lo <= hi <= 0xFF):
        raise argparse.ArgumentTypeError("range must satisfy 00 <= LO <= HI <= FF (hex)")
    return lo, hi


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bdf", help="input BDF")
    ap.add_argument("out", help="output Windows .FNT")
    ap.add_argument("--range", type=_parse_range, default=(0x20, 0x7E), metavar="LO-HI",
                    help="character range to emit, hex (default 20-7E = printable ASCII; max FF). "
                         "BDF ENCODING values are used as-is (Unicode == Latin-1 here), no codepage mapping.")
    ap.add_argument("--mono", type=int, default=None, metavar="W",
                    help="force a fixed W-pixel-wide cell for every glyph (proportional BDF -> fixed-pitch FNT)")
    ap.add_argument("--align", choices=["left", "center"], default="center",
                    help="with --mono: where the glyph's advance box sits in the cell (default center)")
    ap.add_argument("--overhang", choices=["widen", "clip"], default="widen",
                    help="what to do with ink outside the DWIDTH box (default widen; ignored with --mono)")
    ap.add_argument("--dx", type=int, default=0, help="horizontal nudge added to every glyph")
    ap.add_argument("--dy", type=int, default=0, help="vertical nudge added to every glyph (positive = down)")
    ap.add_argument("--fnt-version", choices=["auto", "2", "3"], default="auto",
                    help="Windows FNT version (default auto: 2.0 unless data needs 32-bit offsets)")
    ap.add_argument("--face", default=None, help="face name stored in the file (default from BDF)")
    ap.add_argument("--default-char", default="3F", metavar="HEX",
                    help="glyph used for characters outside the range (default 3F = '?'; "
                         "falls back to the first glyph if absent)")
    ap.add_argument("--default-semantics", choices=["scummvm", "windows"], default="scummvm",
                    help="dfDefaultChar encoding: 'scummvm' stores the absolute char code (what "
                         "ScummVM's loader expects); 'windows' stores it relative to the first char "
                         "(Windows GDI convention). Only matters for out-of-range characters.")
    ap.add_argument("--no-height-check", action="store_true", help=f"allow heights outside {MIN_HEIGHT}-{MAX_HEIGHT}")
    ap.add_argument("--preview", default=None, metavar="TEXT",
                    help="after writing, re-read the file and print TEXT as ASCII art")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()

    font = parse_bdf(a.bdf, max_code=a.range[1])
    height = font.ascent + font.descent
    if not a.quiet:
        print(f"BDF: ascent={font.ascent} descent={font.descent} -> height {height}, "
              f"{len(font.glyphs)} glyphs in 0x{a.range[0]:02X}-0x{a.range[1]:02X}")
        for w in font.warnings[:10]:
            print("  NOTE:", w)
    if not a.no_height_check and not (MIN_HEIGHT <= height <= MAX_HEIGHT):
        sys.exit(f"ERROR: font height {height} is outside {MIN_HEIGHT}-{MAX_HEIGHT} "
                 f"(use --no-height-check to override).")
    if a.mono is not None and a.mono < 1:
        sys.exit("ERROR: --mono must be >= 1")

    first, last = a.range
    dflt = int(a.default_char, 16)
    present = [c for c in font.glyphs if first <= c <= last]
    if present and dflt not in font.glyphs:
        dflt = min(present)
    face = a.face or font.props.get("FAMILY_NAME") or font.props.get("FONT_NAME") or "BDF2FNT"

    data = write_fnt(font, a.out, first, last, dflt, a.default_semantics, a.fnt_version,
                     face, a.dx, a.dy, a.overhang, a.mono, a.align, verbose=not a.quiet)
    bad = self_check(font, data, first, a.dx, a.dy, a.overhang, a.mono, a.align)
    if bad:
        sys.exit(f"INTERNAL ERROR: {bad} glyphs differ after re-reading the written file.")
    if not a.quiet:
        print("Self-check OK: every glyph re-read (ScummVM layout) matches the intended cell.")
    if a.preview:
        print(render_text(read_fnt(data), a.preview))


if __name__ == "__main__":
    main()
