# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved. Proprietary and confidential; see LICENSE.
"""Institutional Multimodal Synthetic Tax & Compliance Document Renderer (PSG v0.6.0).

Renders every vault document (IRS Form W-2, Form 1099-NEC/1099-K, Form 1095-A Marketplace Statement,
IRS Notice CP565/CP2000, IRC Section 7216 Consent / Form 2848 POA, Bilingual Foreign Passport /
National ID / Birth Certificate, and Bank/Schedule C Statements) as:
  1. High-resolution scanned PNG (`png_b64` / `render_document_png`) using Pillow with authentic
     multi-box IRS/agency layouts, TrueType fonts, Spanish diacritics, seeded scanner skew/grain,
     rubber status stamps, and `SYNTHETIC SPECIMEN` watermarks (with stdlib bitmap fallback).
  2. Multi-box US Letter vector PDF (`pdf_b64` / `render_document_pdf`) using 100% stdlib Python.

Every artifact is deterministically seeded and unmistakably marked SYNTHETIC SPECIMEN - NOT VALID.
"""
import base64
import hashlib
import io
import math
import os
import random
import struct
import unicodedata
import zlib

try:
    from PIL import Image, ImageDraw, ImageFont
    HAS_PIL = True
except Exception:
    HAS_PIL = False

# --- Legacy 5x7 stdlib bitmap fallback (kept for zero-dependency portability) ---
_F = {
    "A": "01110 10001 10001 11111 10001 10001 10001", "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110", "D": "11110 10001 10001 10001 10001 10001 11110",
    "E": "11111 10000 10000 11110 10000 10000 11111", "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01111", "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110", "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001", "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001", "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110", "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101", "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110", "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110", "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 10101 01010", "X": "10001 10001 01010 00100 01010 10001 10001",
    "Y": "10001 10001 01010 00100 00100 00100 00100", "Z": "11111 00001 00010 00100 01000 10000 11111",
    "0": "01110 10001 10011 10101 11001 10001 01110", "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111", "3": "11110 00001 00001 01110 00001 00001 11110",
    "4": "00010 00110 01010 10010 11111 00010 00010", "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110", "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110", "9": "01110 10001 10001 01111 00001 00010 01100",
    " ": "00000 00000 00000 00000 00000 00000 00000", "-": "00000 00000 00000 11111 00000 00000 00000",
    ":": "00000 00100 00100 00000 00100 00100 00000", "/": "00001 00010 00010 00100 01000 01000 10000",
    ".": "00000 00000 00000 00000 00000 01100 01100", ",": "00000 00000 00000 00000 01100 00100 01000",
    "(": "00010 00100 01000 01000 01000 00100 00010", ")": "01000 00100 00010 00010 00010 00100 01000",
    "#": "01010 01010 11111 01010 11111 01010 01010", "'": "00100 00100 01000 00000 00000 00000 00000",
    "?": "01110 10001 00001 00010 00100 00000 00100", "&": "01100 10010 10100 01000 10101 10010 01101",
    "$": "00100 01111 10100 01110 00101 11110 00100", "@": "01110 10001 10111 10101 10110 10000 01110",
}
_MARK = {"\u0301": ["00010", "00100"], "\u0303": ["01101", "10110"], "\u0308": ["01010", "00000"]}
_GLYPH = {k: [r for r in v.split()] for k, v in _F.items()}


def _split(ch):
    d = unicodedata.normalize("NFD", ch)
    base, marks = d[0], [m for m in d[1:] if m in _MARK]
    return base.upper(), marks


def render_lines(lines, scale=2, margin=8, banner="SPECIMEN - SYNTHETIC DOCUMENT - NOT VALID"):
    """Stdlib-only bitmap PNG fallback. Returns (png_bytes, width, height)."""
    rows_txt = [banner, ""] + list(lines) + ["", banner]
    cw, ch = 6, 10
    width = margin * 2 + max(max(len(t) for t in rows_txt), 10) * cw
    height = margin * 2 + len(rows_txt) * ch
    px = [[255] * width for _ in range(height)]
    for li, text in enumerate(rows_txt):
        y0 = margin + li * ch
        for ci, c in enumerate(text):
            x0 = margin + ci * cw
            base, marks = _split(c)
            g = _GLYPH.get(base, _GLYPH["?"])
            for ry, row in enumerate(g):
                for rx, bit in enumerate(row):
                    if bit == "1":
                        px[y0 + 2 + ry][x0 + rx] = 0
            for m in marks:
                for ry, row in enumerate(_MARK[m]):
                    for rx, bit in enumerate(row):
                        if bit == "1":
                            px[y0 + ry][x0 + rx] = 0
    for x in range(width):
        px[0][x] = px[height - 1][x] = 0
    for y in range(height):
        px[y][0] = px[y][width - 1] = 0
    if scale > 1:
        px = [[v for v in row for _ in range(scale)] for row in px for _ in range(scale)]
        width, height = width * scale, height * scale
    raw = b"".join(b"\x00" + bytes(row) for row in px)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    return png, width, height


# --- Template Detection & Structured Field Extraction ---

def detect_template(doc):
    explicit = (doc.get("form_template") or "").strip().lower()
    if explicit:
        return explicit
    probe = " ".join(str(doc.get(k) or "") for k in ("doc_type", "printed_title", "title", "id")).lower()
    if "1095" in probe:
        return "irs_1095a"
    if "1099" in probe:
        return "irs_1099"
    if "w-2" in probe or "w2" in probe:
        return "irs_w2"
    if "cp565" in probe or "cp566" in probe or "cp2000" in probe or "irs_notice" in probe or "notice" in probe:
        return "irs_notice"
    if "7216" in probe or "2848" in probe or "poa" in probe or "consent" in probe:
        return "irc_7216_consent"
    if any(k in probe for k in ("passport", "birth", "national_id", "matricula", "cedul", "visa", "driver", "school", "medical", "id_card")):
        return "identity_doc"
    return "tax_statement"


def extract_fields(doc):
    """Collect ordered display (label, value) pairs from printed_fields or top-level metadata."""
    pf = doc.get("printed_fields")
    if isinstance(pf, dict) and pf:
        return [(str(k), str(v)) for k, v in pf.items()]
    skip = {"id", "contact_id", "uploaded_t", "packet", "packet_id", "holder_applicant_id",
            "printed_fields", "printed_title", "form_template", "monthly_rows", "line_items",
            "vision_required", "scan_skew", "scan_noise", "stamp_text"}
    pairs = []
    for k, v in doc.items():
        if k in skip or v is None or isinstance(v, (dict, list)):
            continue
        label = k.replace("_", " ").title()
        pairs.append((label, str(v)))
    return pairs


def document_lines(doc):
    """Text representation shown on the document (preserved for test compatibility)."""
    lines = [str(doc.get("printed_title") or doc.get("title") or doc.get("doc_type") or "TAX DOCUMENT")]
    for k, v in extract_fields(doc):
        lines.append(f"{k}: {v}")
    return lines


def _doc_seed(doc):
    key = f"{doc.get('id', '')}|{doc.get('doc_type', '')}|{doc.get('printed_title', '')}|{doc.get('title', '')}"
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:8], 16)


# --- Font Loading (macOS + Ubuntu VPS) ---

_FONT_REG_PATHS = [
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
]
_FONT_BOLD_PATHS = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
]
_FONT_MONO_PATHS = [
    "/System/Library/Fonts/Supplemental/Courier New.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def _load_font(paths, size):
    for p in paths:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _wrap_text(text, max_chars=74):
    words = str(text or "").split()
    if not words:
        return [""]
    lines, cur = [], words[0]
    for w in words[1:]:
        if len(cur) + 1 + len(w) <= max_chars:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


# --- High-Resolution Scanned PNG Renderer (Pillow) ---

def _draw_box(draw, xy, label, value, f_lbl, f_val, fill=None, border=(40, 48, 60)):
    x0, y0, x1, y1 = xy
    if fill:
        draw.rectangle([x0, y0, x1, y1], fill=fill, outline=border, width=2)
    else:
        draw.rectangle([x0, y0, x1, y1], outline=border, width=2)
    draw.text((x0 + 10, y0 + 7), label.upper(), fill=(75, 85, 99), font=f_lbl)
    val_lines = _wrap_text(str(value), max(16, int((x1 - x0 - 20) / 10)))
    for i, ln in enumerate(val_lines[:3]):
        draw.text((x0 + 10, y0 + 26 + i * 22), ln, fill=(15, 23, 42), font=f_val)


def _apply_watermark_and_scan(img, rng, stamp_text=None, skew=True, noise=True):
    w, h = img.size
    # Translucent diagonal SYNTHETIC SPECIMEN watermark
    wm_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    wd = ImageDraw.Draw(wm_layer)
    f_wm = _load_font(_FONT_BOLD_PATHS, 46)
    f_sub = _load_font(_FONT_BOLD_PATHS, 16)
    wd.text((w // 2 - 340, h // 2 - 40), "SYNTHETIC SPECIMEN", fill=(185, 28, 28, 36), font=f_wm)
    wd.text((w // 2 - 260, h // 2 + 18), "SCROLL TECH LABS - NOT VALID FOR FILING", fill=(185, 28, 28, 34), font=f_sub)
    wm_layer = wm_layer.rotate(24, resample=Image.BICUBIC, expand=False)
    base = Image.alpha_composite(img.convert("RGBA"), wm_layer)

    # Optional realistic rubber stamp cleanly placed in open lower-right margin (never overlapping text)
    if stamp_text:
        st_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(st_layer)
        f_st = _load_font(_FONT_BOLD_PATHS, 22)
        label = stamp_text.upper()[:24]
        is_red = any(k in label for k in ("EXPIRED", "UNSIGNED", "REVOKED", "REJECT", "DEFICIENCY"))
        col = (185, 28, 28, 185) if is_red else (22, 101, 52, 185)
        bbox = sd.textbbox((0, 0), label, font=f_st)
        tw = bbox[2] - bbox[0]
        bw = max(210, tw + 40)
        bx1 = w - 58
        bx0 = bx1 - bw
        by0, by1 = h - 245, h - 190
        sd.rectangle([bx0, by0, bx1, by1], outline=col, width=4)
        sd.rectangle([bx0 + 4, by0 + 4, bx1 - 4, by1 - 4], outline=col, width=1)
        sd.text((bx0 + (bw - tw) // 2, by0 + 15), label, fill=col, font=f_st)
        st_layer = st_layer.rotate(rng.uniform(-7.0, -3.0), center=((bx0 + bx1) // 2, (by0 + by1) // 2), resample=Image.BICUBIC)
        base = Image.alpha_composite(base, st_layer)

    rgb = base.convert("RGB")
    # Faint horizontal paper fold crease + subtle photocopy grain
    if noise:
        dr = ImageDraw.Draw(rgb)
        fold_y = h // 2 + rng.randint(-12, 12)
        dr.line([(20, fold_y), (w - 20, fold_y)], fill=(224, 220, 210), width=2)
        px = rgb.load()
        for _ in range(1600):
            gx = rng.randint(0, w - 1)
            gy = rng.randint(0, h - 1)
            r, g, b = px[gx, gy]
            delta = rng.randint(-18, 8)
            px[gx, gy] = (max(0, min(255, r + delta)), max(0, min(255, g + delta)), max(0, min(255, b + delta)))

    # Subtle realistic scanner rotation skew
    if skew:
        angle = rng.uniform(-1.35, 1.35)
        if abs(angle) < 0.35:
            angle = 0.65 if angle >= 0 else -0.65
        rgb = rgb.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=(232, 230, 224))
    return rgb


def render_document_png(doc, scan_realism=True):
    """Render any PSG vault document into realistic high-res PNG bytes. Returns (png_bytes, w, h)."""
    if not HAS_PIL:
        return render_lines(document_lines(doc))

    rng = random.Random(_doc_seed(doc))
    tpl = detect_template(doc)
    fields = extract_fields(doc)
    fmap = {k.lower(): v for k, v in fields}
    W, H = 1020, 1320
    paper = (251, 249, 244) if scan_realism else (255, 255, 255)
    img = Image.new("RGB", (W, H), paper)
    d = ImageDraw.Draw(img)

    f_title = _load_font(_FONT_BOLD_PATHS, 28)
    f_h2 = _load_font(_FONT_BOLD_PATHS, 19)
    f_lbl = _load_font(_FONT_BOLD_PATHS, 12)
    f_val = _load_font(_FONT_REG_PATHS, 18)
    f_small = _load_font(_FONT_REG_PATHS, 13)
    f_mono = _load_font(_FONT_MONO_PATHS, 16)

    # Top specimen strip
    d.rectangle([0, 0, W, 34], fill=(15, 23, 42))
    d.text((20, 9), "SYNTHETIC TAX / COMPLIANCE SPECIMEN  |  SCROLL TECH LABS LLC  |  NOT VALID FOR OFFICIAL FILING", fill=(226, 232, 240), font=f_lbl)

    title = str(doc.get("printed_title") or doc.get("title") or doc.get("doc_type") or "TAX DOCUMENT")
    tax_year = str(doc.get("tax_year") or fmap.get("tax year") or "2026")
    stamp = doc.get("stamp_text")

    if tpl == "irs_1099":
        # Authentic Form 1099-NEC / 1099-K grid
        form_code = "1099-K" if "1099-k" in title.lower() or "1099_k" in str(doc.get("doc_type", "")).lower() else "1099-NEC"
        d.rectangle([36, 52, W - 36, 146], outline=(15, 23, 42), width=3)
        d.rectangle([36, 52, 540, 146], fill=(241, 245, 249), outline=(15, 23, 42), width=2)
        d.text((52, 64), "Department of the Treasury - Internal Revenue Service (SYNTHETIC)", fill=(51, 65, 85), font=f_lbl)
        d.text((52, 86), f"Form {form_code}", fill=(15, 23, 42), font=f_title)
        d.text((52, 120), "Nonemployee Compensation / Payment Card Specimen" if form_code == "1099-NEC" else "Payment Card and Third Party Network Transactions", fill=(71, 85, 105), font=f_small)
        d.rectangle([540, 52, 740, 146], outline=(15, 23, 42), width=2)
        d.text((555, 64), "TAX YEAR", fill=(71, 85, 105), font=f_lbl)
        d.text((575, 88), tax_year, fill=(15, 23, 42), font=f_title)
        d.rectangle([740, 52, W - 36, 146], fill=(254, 242, 242), outline=(15, 23, 42), width=2)
        d.text((755, 64), "OMB No. 1545-0116 (MOCK)", fill=(153, 27, 27), font=f_lbl)
        d.text((755, 88), "Copy B", fill=(153, 27, 27), font=f_h2)
        d.text((755, 114), "For Recipient", fill=(127, 29, 29), font=f_small)

        payer = fmap.get("payer") or fmap.get("payer name") or fmap.get("issuer") or "Bayfront Synthetic Logistics LLC"
        payer_tin = fmap.get("payer tin") or fmap.get("ein") or "99-0428191"
        recip = fmap.get("recipient") or fmap.get("taxpayer") or fmap.get("name") or "Synthetic Taxpayer"
        recip_tin = fmap.get("recipient tin") or fmap.get("tin") or fmap.get("itin") or "9XX-70-XXXX"
        box1 = fmap.get("box 1") or fmap.get("amount") or fmap.get("nonemployee compensation") or fmap.get("gross amount") or "$0.00"
        box4 = fmap.get("box 4") or fmap.get("federal tax withheld") or "$0.00"

        _draw_box(d, (36, 156, 540, 290), "PAYER'S name, street address, city, state, ZIP", payer, f_lbl, f_val)
        _draw_box(d, (540, 156, W - 36, 290), "1  Nonemployee compensation / Gross amount", box1, f_lbl, f_title, fill=(255, 251, 235))
        _draw_box(d, (36, 290, 290, 385), "PAYER'S TIN", payer_tin, f_lbl, f_mono)
        _draw_box(d, (290, 290, 540, 385), "RECIPIENT'S TIN", recip_tin, f_lbl, f_mono)
        _draw_box(d, (540, 290, W - 36, 385), "4  Federal income tax withheld", box4, f_lbl, f_val)
        _draw_box(d, (36, 385, W - 36, 500), "RECIPIENT'S name & address", recip, f_lbl, f_val)

        y = 525
        d.text((36, y), "ADDITIONAL VERIFIED FORM FIELDS & NOTES", fill=(15, 23, 42), font=f_h2)
        y += 32
        for k, v in fields:
            _draw_box(d, (36, y, W - 36, y + 66), k, v, f_lbl, f_val)
            y += 72
            if y > H - 140:
                break
        stamp = stamp or "SCANNED COPY B"

    elif tpl == "irs_w2":
        d.rectangle([36, 52, W - 36, 138], fill=(241, 245, 249), outline=(15, 23, 42), width=3)
        d.text((52, 64), f"Form W-2   Wage and Tax Statement   {tax_year}", fill=(15, 23, 42), font=f_title)
        d.text((52, 104), "Department of the Treasury - Internal Revenue Service (SYNTHETIC SPECIMEN)", fill=(71, 85, 105), font=f_small)

        _draw_box(d, (36, 148, 520, 240), "b  Employer identification number (EIN)", fmap.get("ein") or fmap.get("employer ein") or "99-0811420", f_lbl, f_mono)
        _draw_box(d, (520, 148, 750, 240), "1  Wages, tips, other comp.", fmap.get("wages") or fmap.get("box 1") or "$0.00", f_lbl, f_h2, fill=(255, 251, 235))
        _draw_box(d, (750, 148, W - 36, 240), "2  Federal income tax withheld", fmap.get("federal tax withheld") or fmap.get("box 2") or "$0.00", f_lbl, f_h2)
        _draw_box(d, (36, 240, 520, 355), "c  Employer's name, address, and ZIP", fmap.get("employer") or "Synthetic Employer Inc.", f_lbl, f_val)
        _draw_box(d, (520, 240, 750, 355), "3  Social security wages", fmap.get("ss wages") or fmap.get("box 3") or fmap.get("wages") or "$0.00", f_lbl, f_val)
        _draw_box(d, (750, 240, W - 36, 355), "4  Social security tax withheld", fmap.get("ss tax") or fmap.get("box 4") or "$0.00", f_lbl, f_val)
        _draw_box(d, (36, 355, 520, 470), "e  Employee's name & TIN", fmap.get("employee") or fmap.get("name") or "Synthetic Employee", f_lbl, f_val)
        _draw_box(d, (520, 355, 750, 470), "5  Medicare wages and tips", fmap.get("medicare wages") or fmap.get("wages") or "$0.00", f_lbl, f_val)
        _draw_box(d, (750, 355, W - 36, 470), "6  Medicare tax withheld", fmap.get("medicare tax") or "$0.00", f_lbl, f_val)

        y = 500
        for k, v in fields:
            _draw_box(d, (36, y, W - 36, y + 66), k, v, f_lbl, f_val)
            y += 72
            if y > H - 140:
                break
        stamp = stamp or "COPY B - FEDERAL"

    elif tpl == "irs_1095a":
        d.rectangle([36, 52, W - 36, 140], fill=(239, 246, 255), outline=(30, 58, 138), width=3)
        d.text((52, 62), f"Form 1095-A   Health Insurance Marketplace Statement ({tax_year})", fill=(30, 58, 138), font=f_h2)
        d.text((52, 95), "Part I: Recipient Information   |   Part III: Coverage Information (SLCSP & APTC)", fill=(51, 65, 85), font=f_small)

        _draw_box(d, (36, 150, 360, 235), "1  Marketplace Identifier", fmap.get("marketplace") or "FL-FFM-SYNTH", f_lbl, f_mono)
        _draw_box(d, (360, 150, 680, 235), "2  Policy Number", fmap.get("policy number") or fmap.get("policy_id") or "POL-994021", f_lbl, f_mono)
        _draw_box(d, (680, 150, W - 36, 235), "4  Recipient Name", fmap.get("recipient") or fmap.get("name") or "Synthetic Subscriber", f_lbl, f_val)

        # Monthly table (Part III)
        y = 260
        d.rectangle([36, y, W - 36, y + 40], fill=(30, 58, 138))
        d.text((50, y + 11), "Month", fill=(255, 255, 255), font=f_lbl)
        d.text((240, y + 11), "A. Monthly Enrollment Premiums", fill=(255, 255, 255), font=f_lbl)
        d.text((530, y + 11), "B. Monthly SLCSP Premium", fill=(255, 255, 255), font=f_lbl)
        d.text((780, y + 11), "C. Monthly APTC Paid", fill=(255, 255, 255), font=f_lbl)
        y += 40

        rows = doc.get("monthly_rows") or []
        if not rows:
            # Derive clean monthly grid from printed_fields if present
            prem = fmap.get("monthly premium") or fmap.get("column a") or "$640.00"
            slcsp = fmap.get("monthly slcsp") or fmap.get("column b") or "$590.00"
            aptc = fmap.get("monthly aptc") or fmap.get("column c") or "$410.00"
            for mname in ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]:
                rows.append({"month": mname, "a": prem, "b": slcsp, "c": aptc})

        for idx, row in enumerate(rows[:13]):
            bg = (248, 250, 252) if idx % 2 == 0 else (255, 255, 255)
            d.rectangle([36, y, W - 36, y + 36], fill=bg, outline=(203, 213, 225), width=1)
            d.text((50, y + 9), str(row.get("month", "")), fill=(15, 23, 42), font=f_small)
            d.text((245, y + 9), str(row.get("a", "")), fill=(15, 23, 42), font=f_mono)
            d.text((535, y + 9), str(row.get("b", "")), fill=(15, 23, 42), font=f_mono)
            d.text((785, y + 9), str(row.get("c", "")), fill=(15, 23, 42), font=f_mono)
            y += 36

        y += 18
        for k, v in fields:
            if y > H - 120:
                break
            _draw_box(d, (36, y, W - 36, y + 60), k, v, f_lbl, f_val)
            y += 66
        stamp = stamp or "MARKETPLACE 1095-A"

    elif tpl == "irs_notice":
        # Official IRS Notice CP565 / CP2000 Letterhead
        d.text((42, 58), "Department of the Treasury", fill=(15, 23, 42), font=f_h2)
        d.text((42, 84), "Internal Revenue Service (SYNTHETIC SPECIMEN)", fill=(51, 65, 85), font=f_val)
        d.text((42, 110), "Austin, TX 73301-0002", fill=(100, 116, 139), font=f_small)

        notice_code = fmap.get("notice") or fmap.get("notice code") or ("CP565" if "565" in title.lower() else "CP2000")
        notice_date = fmap.get("notice date") or fmap.get("date") or "2026-10-15"
        due_date = fmap.get("response due") or fmap.get("deadline") or "2026-11-14"
        d.rectangle([580, 56, W - 36, 224], fill=(248, 250, 252), outline=(15, 23, 42), width=2)
        d.text((596, 68), f"Notice:       {notice_code}", fill=(15, 23, 42), font=f_h2)
        d.text((596, 100), f"Tax Year:     {tax_year}", fill=(15, 23, 42), font=f_val)
        d.text((596, 128), f"Notice Date:  {notice_date}", fill=(15, 23, 42), font=f_val)
        d.text((596, 156), f"Response Due: {due_date}", fill=(185, 28, 28), font=f_h2)
        d.text((596, 190), f"Control ID:   {doc.get('id', 'NTC-001')}", fill=(71, 85, 105), font=f_small)

        d.line([(36, 245), (W - 36, 245)], fill=(15, 23, 42), width=3)
        d.text((42, 265), title, fill=(15, 23, 42), font=f_title)

        y = 318
        for k, v in fields:
            _draw_box(d, (36, y, W - 36, y + 76), k, v, f_lbl, f_val)
            y += 84
            if y > H - 150:
                break
        stamp = stamp or f"IRS {notice_code}"

    elif tpl == "irc_7216_consent":
        d.rectangle([36, 52, W - 36, 146], fill=(240, 253, 244), outline=(22, 101, 52), width=3)
        d.text((52, 64), "CONSENT TO DISCLOSURE OF TAX RETURN INFORMATION", fill=(22, 101, 52), font=f_h2)
        d.text((52, 94), "Pursuant to 26 U.S.C. Section 7216 and Treas. Reg. Section 301.7216-3 (SYNTHETIC SPECIMEN)", fill=(21, 128, 61), font=f_small)
        d.text((52, 118), title, fill=(15, 23, 42), font=f_lbl)

        y = 166
        for k, v in fields:
            hl = (254, 242, 242) if any(x in (k + v).lower() for x in ("expired", "unsigned", "revoked", "false")) else None
            _draw_box(d, (36, y, W - 36, y + 76), k, v, f_lbl, f_val, fill=hl)
            y += 84
            if y > H - 220:
                break

        # Signature block
        d.rectangle([36, H - 205, W - 36, H - 90], outline=(15, 23, 42), width=2)
        signed_val = fmap.get("signed") or fmap.get("signature") or str(doc.get("signed", "Pending"))
        d.text((52, H - 190), "TAXPAYER SIGNATURE & AUTHORIZATION DATE", fill=(71, 85, 105), font=f_lbl)
        d.text((52, H - 154), f"Signature Status: {signed_val}", fill=(15, 23, 42), font=f_h2)
        if not stamp:
            low_all = " ".join(f"{k}:{v}" for k, v in fields).lower()
            if "revoked" in low_all:
                stamp = "REVOKED"
            elif "expired" in low_all:
                stamp = "EXPIRED"
            elif "unsigned" in low_all or "signed: false" in low_all:
                stamp = "UNSIGNED"
            else:
                stamp = "SIGNED 7216"

    elif tpl == "identity_doc":
        # Authentic Bilingual Passport / Foreign ID Specimen
        d.rectangle([36, 56, W - 36, 152], fill=(15, 23, 42), outline=(15, 23, 42), width=3)
        d.text((56, 70), "IDENTITY DOCUMENT SPECIMEN  /  DOCUMENTO DE IDENTIDAD", fill=(248, 250, 252), font=f_h2)
        d.text((56, 108), title, fill=(148, 163, 184), font=f_val)

        # Left portrait placeholder box
        d.rectangle([52, 178, 310, 490], fill=(226, 232, 240), outline=(51, 65, 85), width=2)
        d.ellipse([126, 230, 236, 340], fill=(148, 163, 184))
        d.pieslice([82, 345, 280, 515], 180, 360, fill=(148, 163, 184))
        d.text((92, 456), "SYNTHETIC PHOTO", fill=(51, 65, 85), font=f_lbl)

        # Right side fields
        y = 178
        for k, v in fields[:5]:
            _draw_box(d, (336, y, W - 52, y + 66), k, v, f_lbl, f_val)
            y += 74
        y = max(y, 515)
        for k, v in fields[5:]:
            if y > H - 210:
                break
            _draw_box(d, (52, y, W - 52, y + 66), k, v, f_lbl, f_val)
            y += 74

        # MRZ strip at bottom
        mrz_name = (fmap.get("name") or fmap.get("full name") or "SPECIMEN<<TAXPAYER").upper().replace(" ", "<")
        mrz_no = (fmap.get("number") or fmap.get("document number") or doc.get("id", "SPEC001")).upper().replace(" ", "")
        d.rectangle([36, H - 170, W - 36, H - 84], fill=(241, 245, 249), outline=(51, 65, 85), width=2)
        d.text((54, H - 154), f"P<SYN{mrz_name[:34]:<34}", fill=(15, 23, 42), font=f_mono)
        d.text((54, H - 122), f"{mrz_no:<12}SYN9001015M3012312<<<<<<<<<<<<04", fill=(15, 23, 42), font=f_mono)
        stamp = stamp or "CAA VERIFIED SPECIMEN"

    else:
        # Bank Statement / Schedule C Ledger / Generic Tax Document
        d.rectangle([36, 52, W - 36, 138], fill=(15, 23, 42), outline=(15, 23, 42), width=2)
        d.text((52, 66), title, fill=(255, 255, 255), font=f_title)
        d.text((52, 106), f"Document ID: {doc.get('id', 'DOC')}   |   100% Synthetic Accounting / Tax Record", fill=(148, 163, 184), font=f_small)
        y = 160
        for k, v in fields:
            _draw_box(d, (36, y, W - 36, y + 68), k, v, f_lbl, f_val)
            y += 76
            if y > H - 130:
                break
        stamp = stamp or "SCANNED RECORD"

    # Bottom footer with canary suffix if evaluation build
    from .eval_guard import canary_suffix
    ref = canary_suffix().strip()
    d.line([(36, H - 64), (W - 36, H - 64)], fill=(148, 163, 184), width=1)
    footer = f"SCROLL TECH LABS LLC  |  SYNTHETIC SPECIMEN  |  DOC={doc.get('id', 'N/A')}  {ref}".strip()
    d.text((36, H - 46), footer, fill=(100, 116, 139), font=f_small)

    final_img = _apply_watermark_and_scan(
        img,
        rng,
        stamp_text=stamp,
        skew=doc.get("scan_skew", scan_realism),
        noise=doc.get("scan_noise", scan_realism),
    )
    buf = io.BytesIO()
    final_img.save(buf, format="PNG", optimize=True)
    return buf.getvalue(), final_img.width, final_img.height


def png_b64(doc):
    """Return (base64_png_str, width, height) for any renderable PSG document."""
    png, w, h = render_document_png(doc, scan_realism=True)
    return base64.b64encode(png).decode("ascii"), w, h


# --- Pure-Stdlib Multi-Box Vector PDF Renderer (612 x 792 US Letter) ---

def _pdf_esc(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("latin1", "ignore").decode("latin1")
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def render_document_pdf(doc):
    """Render a crisp US Letter (612x792) multi-box vector PDF using 100% stdlib Python."""
    tpl = detect_template(doc)
    fields = extract_fields(doc)
    title = str(doc.get("printed_title") or doc.get("title") or doc.get("doc_type") or "TAX DOCUMENT")
    from .eval_guard import canary_suffix
    ref = canary_suffix().strip()

    ops = []
    # Top dark header banner
    ops.append("0.06 0.09 0.16 rg 0 764 612 28 re f")
    ops.append("1 1 1 rg BT /F2 8.5 Tf 1 0 0 1 28 774 Tm (SYNTHETIC SPECIMEN - SCROLL TECH LABS LLC - NOT VALID FOR OFFICIAL FILING) Tj ET")

    # Form header box
    ops.append("0.94 0.96 0.98 rg 36 692 540 58 re f")
    ops.append("0.06 0.09 0.16 RG 1.5 w 36 692 540 58 re S")
    ops.append(f"0.06 0.09 0.16 rg BT /F2 15 Tf 1 0 0 1 48 726 Tm ({_pdf_esc(title[:62])}) Tj ET")
    doc_id = doc.get("id", "DOC")
    sub_hdr = f"Template: {tpl}  |  Document ID: {doc_id}  |  100% Synthetic"
    ops.append(f"0.30 0.36 0.44 rg BT /F1 9 Tf 1 0 0 1 48 706 Tm ({_pdf_esc(sub_hdr)}) Tj ET")

    # Diagonal light red specimen watermark
    ops.append("0.88 0.72 0.72 rg BT /F2 34 Tf 0.91 0.41 -0.41 0.91 110 340 Tm (SYNTHETIC SPECIMEN) Tj ET")

    # Structured field boxes
    y = 674
    if tpl == "irs_1095a" and doc.get("monthly_rows"):
        ops.append("0.12 0.23 0.54 rg 36 648 540 22 re f")
        ops.append("1 1 1 rg BT /F2 8.5 Tf 1 0 0 1 46 656 Tm (MONTH) Tj 1 0 0 1 170 656 Tm (A. ENROLLMENT PREM) Tj 1 0 0 1 320 656 Tm (B. SLCSP) Tj 1 0 0 1 450 656 Tm (C. APTC) Tj ET")
        y = 628
        for row in doc["monthly_rows"][:12]:
            ops.append(f"0.75 0.80 0.85 RG 0.6 w 36 {y} 540 20 re S")
            ops.append(
                f"0.06 0.09 0.16 rg BT /F1 8.5 Tf "
                f"1 0 0 1 46 {y + 6} Tm ({_pdf_esc(row.get('month', ''))}) Tj "
                f"1 0 0 1 175 {y + 6} Tm ({_pdf_esc(row.get('a', ''))}) Tj "
                f"1 0 0 1 325 {y + 6} Tm ({_pdf_esc(row.get('b', ''))}) Tj "
                f"1 0 0 1 455 {y + 6} Tm ({_pdf_esc(row.get('c', ''))}) Tj ET"
            )
            y -= 20
        y -= 14

    for k, v in fields:
        if y < 90:
            break
        box_h = 40
        ops.append(f"0.20 0.25 0.32 RG 0.8 w 36 {y - box_h} 540 {box_h} re S")
        ops.append(f"0.35 0.42 0.50 rg BT /F2 7.5 Tf 1 0 0 1 46 {y - 12} Tm ({_pdf_esc(k.upper()[:65])}) Tj ET")
        ops.append(f"0.06 0.09 0.16 rg BT /F1 10.5 Tf 1 0 0 1 46 {y - 29} Tm ({_pdf_esc(str(v)[:78])}) Tj ET")
        y -= (box_h + 8)

    # Footer
    ops.append("0.60 0.65 0.72 RG 0.6 w 36 52 m 576 52 l S")
    footer = f"Scroll Tech Labs LLC  |  Synthetic Specimen PDF  |  Doc={doc.get('id', 'DOC')}  {ref}".strip()
    ops.append(f"0.40 0.45 0.52 rg BT /F1 8 Tf 1 0 0 1 36 36 Tm ({_pdf_esc(footer[:95])}) Tj ET")

    stream = ("\n".join(ops) + "\n").encode("latin1")
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n",
        f"6 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"endstream\nendobj\n",
    ]
    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for o in objs:
        offsets.append(len(buf))
        buf.extend(o)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode())
    buf.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode())
    return bytes(buf)


def pdf_b64(doc):
    """Return base64-encoded vector PDF string for any renderable PSG document."""
    return base64.b64encode(render_document_pdf(doc)).decode("ascii")
