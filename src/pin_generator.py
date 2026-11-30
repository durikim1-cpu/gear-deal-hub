"""Pinterest 1000x1500 Field Notes Review (V2-C1) infographic generator & RSS 2.0 Media Feed builder.

Implements Topic 2 & Topic 3 Consensus + V2-C1 Editorial Field Notes Review aesthetic:
- ZERO static Amazon/AliExpress dollar prices or % discount badges on PNG cards or in RSS descriptions.
  Coarse price-tier symbols ($, $$, $$$, $$$$ — no digits) communicate relative budget tier safely.
- Real 360x360 product photography (data/product_images/*.webp) seamlessly blended onto warm archival
  paper (#F3EEE4) via ImageChops.multiply (with automatic white-frame fallback for studio shots).
- 52 evergreen pins by default: 2 interactive tools, 12 EN buying guides, 15 EN head-to-head VS battles,
  and the top 23 standalone products ranked by Amazon-rationale (never by AliExpress discount).
- Strict 1:1 unique URL mapping per pin (zero duplicate URL spam) with transparent Hub landing +
  #affiliate & verbatim Amazon Associates disclosure.
- Korean feed (/ko/feed.xml) keeps the Naver Search Advisor RSS format: host-root channel link,
  canonical item URLs without query params, no atom namespace, staggered +0900 pubDates.
"""

from __future__ import annotations

import html
import random
import re
import textwrap
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

from src.affiliate import DISCLOSURE_EN, DISCLOSURE_KO
from src.site_builder import CATEGORY_LABELS_EN, product_slug
from src.tools_and_guides import GUIDES_EN, GUIDES_KO
from src.vs_battles import active_pairs, vs_name

IMAGES_DIR = Path(__file__).resolve().parent.parent / "data" / "product_images"

# V2-C1 "Field Notes Review" Palette
C_BG = "#F3EEE4"
C_FOOTER_BG = "#E7DFD1"
C_CARD_BG = "#FAF6EE"
C_INK = "#1C1B19"
C_ORANGE = "#F2551D"
C_RULE = "#D8CFBF"
C_GREEN = "#2E6A4F"
C_MUTED = "#575148"
C_SUB = "#6D665C"

FONT_SERIF_BOLD = [
    "C:/Windows/Fonts/georgiab.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf",
]
FONT_CANDIDATES_BOLD = [
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
FONT_CANDIDATES_REG = [
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]
FONT_MONO_BOLD = [
    "C:/Windows/Fonts/consolab.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
]

_PAPER_CACHE: Image.Image | None = None


def _load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in candidates:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


_PRICE_CLAIM_RE = re.compile(
    r"[$€£₩¥]\s*\d|\b(?:USD|KRW|EUR|GBP|JPY|CNY)\s*\d|"
    r"\d[\d,.]*\s*(?:원|dollars?\b|USD\b|KRW\b|EUR\b|GBP\b|JPY\b|CNY\b)|"
    r"\d+(?:\.\d+)?\s*%\s*(?:off\b|discount\b|할인)|"
    r"\b(?:save|discount(?: of)?|up to)\s+\d+(?:\.\d+)?\s*%",
    re.IGNORECASE,
)


def _evergreen_copy(text: str) -> str:
    return " ".join(part for part in re.split(r"(?<=[.!?])\s+", text.strip()) if not _PRICE_CLAIM_RE.search(part))


def _ascii_clean(text: str) -> str:
    cleaned = re.sub(r"[가-힣]+", "", _evergreen_copy(str(text)))
    cleaned = cleaned.replace("✓", "+").replace("→", "->").replace("▸", ">").replace("—", "-").replace("–", "-")
    cleaned = re.sub(r"\(\s*\)", "", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ·-/,")
    return cleaned


def _price_tier(item: dict) -> tuple[str, int]:
    """Return coarse price-tier symbol ($, $$, $$$, $$$$ — strictly digit-free) and rank 1..4."""
    usd = float(item.get("msrp_usd") or 0)
    if usd <= 0:
        krw = float(item.get("msrp_krw") or 0)
        usd = krw / 1400.0 if krw > 0 else 65.0
    if usd < 45:
        return "$", 1
    if usd < 95:
        return "$$", 2
    if usd < 185:
        return "$$$", 3
    return "$$$$", 4


def _paper_canvas(W: int = 1000, H: int = 1500) -> Image.Image:
    """Return a fresh copy of the deterministic warm-paper V2-C1 base canvas."""
    global _PAPER_CACHE
    if _PAPER_CACHE is None or _PAPER_CACHE.size != (W, H):
        base = Image.new("RGB", (W, H), C_BG)
        rng = random.Random(2026)
        n = Image.new("L", (W // 2, H // 2), 128)
        px = n.load()
        for yy in range(n.height):
            for xx in range(n.width):
                px[xx, yy] = 128 + rng.randint(-7, 7)
        _PAPER_CACHE = Image.blend(base, n.resize((W, H), Image.Resampling.NEAREST).convert("RGB"), 0.042).convert("RGBA")
    return _PAPER_CACHE.copy()


def _product_image_path(item_id: str) -> Path | None:
    slug = product_slug(item_id)
    p = IMAGES_DIR / f"{slug}.webp"
    return p if p.exists() else None


def _is_white_bg(im_rgb: Image.Image) -> bool:
    w, h = im_rgb.size
    samples = [
        im_rgb.getpixel((2, 2)),
        im_rgb.getpixel((w - 3, 2)),
        im_rgb.getpixel((2, h - 3)),
        im_rgb.getpixel((w - 3, h - 3)),
    ]
    avg = sum((r + g + b) / 3.0 for r, g, b in samples) / 4.0
    return avg >= 235.0


def _place_product_photo(canvas: Image.Image, img_path: Path | None, cx: int, cy: int, box_w: int, box_h: int) -> None:
    """Composite a real product photo seamlessly onto the warm paper canvas."""
    if not img_path or not img_path.exists():
        return
    try:
        im = Image.open(img_path).convert("RGB")
    except OSError:
        return

    white_bg = _is_white_bg(im)
    if white_bg:
        bg = Image.new("RGB", im.size, (255, 255, 255))
        diff = ImageChops.difference(im, bg).convert("L")
        bbox = diff.point(lambda p: 255 if p > 12 else 0).getbbox()
        if bbox:
            pad = 6
            im = im.crop((max(0, bbox[0] - pad), max(0, bbox[1] - pad), min(im.width, bbox[2] + pad), min(im.height, bbox[3] + pad)))
        im = ImageOps.contain(im, (box_w, box_h), Image.Resampling.LANCZOS)
        im = im.filter(ImageFilter.UnsharpMask(radius=1.4, percent=70, threshold=2))
        px0 = cx - im.width // 2
        py0 = cy - im.height // 2

        # Soft elliptical ground shadow
        sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        sw = max(40, int(im.width * 0.42))
        ImageDraw.Draw(sh).ellipse(
            (cx - sw, py0 + im.height - 12, cx + sw, py0 + im.height + 18),
            fill=(28, 27, 25, 48),
        )
        canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(13)))

        crop = canvas.crop((px0, py0, px0 + im.width, py0 + im.height)).convert("RGB")
        canvas.paste(ImageChops.multiply(crop, im), (px0, py0))
    else:
        # Studio/scene photo: mount cleanly in crisp white photo frame with 2px ink border
        im = ImageOps.contain(im, (box_w - 20, box_h - 20), Image.Resampling.LANCZOS)
        fw, fh = im.width + 16, im.height + 16
        fx0, fy0 = cx - fw // 2, cy - fh // 2
        sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle((fx0 + 4, fy0 + 8, fx0 + fw + 4, fy0 + fh + 8), radius=14, fill=(28, 27, 25, 45))
        canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)))
        d = ImageDraw.Draw(canvas)
        d.rounded_rectangle((fx0, fy0, fx0 + fw, fy0 + fh), radius=12, fill="#FFFFFF", outline=C_INK, width=2)
        canvas.paste(im, (fx0 + 8, fy0 + 8))


def _text_w(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.ImageFont) -> int:
    bb = draw.textbbox((0, 0), text, font=fnt)
    return bb[2] - bb[0]


def _fit_line_px(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.ImageFont, max_w: int) -> str:
    """Truncate a single line on a word boundary (or char boundary) so its pixel width never exceeds max_w."""
    s = _ascii_clean(text)
    if not s or _text_w(draw, s, fnt) <= max_w:
        return s
    ell = "..."
    words = s.split()
    while len(words) > 1:
        cand = " ".join(words[:-1]).rstrip(",;:-/") + ell
        if _text_w(draw, cand, fnt) <= max_w:
            return cand
        words.pop()
    # Single very long token fallback
    cur = s
    while len(cur) > 1 and _text_w(draw, cur + ell, fnt) > max_w:
        cur = cur[:-1]
    return cur.rstrip() + ell


def _wrap_px(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.ImageFont, max_w: int, max_lines: int) -> list[str]:
    """Word-wrap text strictly by measured pixel width, clamping to max_lines with clean ellipsis."""
    words = _ascii_clean(text).split()
    if not words:
        return []
    lines: list[str] = []
    cur = ""
    for i, w in enumerate(words):
        cand = f"{cur} {w}".strip()
        if _text_w(draw, cand, fnt) <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
                if len(lines) == max_lines:
                    # Fit remaining words into last line with ellipsis
                    lines[-1] = _fit_line_px(draw, lines[-1] + " " + " ".join(words[i:]), fnt, max_w)
                    return lines
                cur = _fit_line_px(draw, w, fnt, max_w) if _text_w(draw, w, fnt) > max_w else w
            else:
                lines.append(_fit_line_px(draw, w, fnt, max_w))
                if len(lines) == max_lines:
                    return lines
                cur = ""
    if cur:
        lines.append(_fit_line_px(draw, cur, fnt, max_w))
    return lines[:max_lines]


def _draw_centered(draw: ImageDraw.ImageDraw, text: str, cx: int, y: int, fnt: ImageFont.ImageFont, fill: str, max_w: int = 0) -> int:
    txt = _fit_line_px(draw, text, fnt, max_w) if max_w > 0 else text
    bb = draw.textbbox((0, 0), txt, font=fnt)
    draw.text((cx - (bb[2] - bb[0]) // 2, y), txt, font=fnt, fill=fill)
    return bb[3] - bb[1]


def _draw_editorial_header(draw: ImageDraw.ImageDraw, kicker: str, headline: str, max_lines: int = 2) -> int:
    """Draw V2-C1 double editorial top rule, orange mono kicker, and pixel-exact serif headline."""
    W = 1000
    max_w = W - 112
    draw.line((56, 38, W - 56, 38), fill=C_INK, width=3)
    draw.line((56, 46, W - 56, 46), fill=C_INK, width=1)
    f_kicker = _load_font(FONT_MONO_BOLD, 21)
    draw.text((56, 58), _fit_line_px(draw, kicker.upper(), f_kicker, max_w), font=f_kicker, fill=C_ORANGE)

    clean_h = _ascii_clean(headline) or "Hardware Field Notes"
    size = 64 if len(clean_h) <= 24 else (54 if len(clean_h) <= 42 else 44)
    f_h = _load_font(FONT_SERIF_BOLD, size)
    lines: list[str] = [clean_h]
    while size >= 32:
        f_h = _load_font(FONT_SERIF_BOLD, size)
        wrapped = _wrap_px(draw, clean_h, f_h, max_w, max_lines + 1)
        if len(wrapped) <= max_lines and all(_text_w(draw, ln, f_h) <= max_w for ln in wrapped):
            lines = wrapped
            break
        size -= 3
    else:
        lines = _wrap_px(draw, clean_h, f_h, max_w, max_lines)

    y = 94
    line_step = int(size * 1.18)
    for ln in lines:
        draw.text((56, y), _fit_line_px(draw, ln, f_h, max_w), font=f_h, fill=C_INK)
        y += line_step

    rule_y = max(188, y + 10)
    draw.line((56, rule_y, W - 56, rule_y), fill=C_RULE, width=2)
    return rule_y


def _draw_editorial_footer(draw: ImageDraw.ImageDraw, domain_label: str) -> None:
    W, H = 1000, 1500
    y_top = 1384
    draw.rectangle((0, y_top, W, H), fill=C_FOOTER_BG)
    draw.line((56, y_top, W - 56, y_top), fill=C_RULE, width=2)
    _draw_centered(
        draw,
        f"GEARCOMPARE HUB  |  {domain_label}",
        W // 2,
        y_top + 22,
        _load_font(FONT_CANDIDATES_BOLD, 22),
        C_MUTED,
    )
    _draw_centered(
        draw,
        "#affiliate | As an Amazon Associate I earn from qualifying purchases.",
        W // 2,
        y_top + 58,
        _load_font(FONT_CANDIDATES_REG, 20),
        C_MUTED,
    )


def _format_spec_label(key: str) -> str:
    label = key.replace("_", " ").strip().title()
    return {
        "Max Output": "Output",
        "Ports": "Ports",
        "Weight": "Weight",
        "Size": "Size",
        "Battery": "Battery",
        "Connectivity": "Wireless",
        "Polling Rate": "Polling",
        "Switch": "Switches",
        "Layout": "Layout",
        "Sensor": "Sensor",
        "Display": "Display",
        "Protocol": "Protocol",
        "Interface": "Interface",
        "Speed": "Speed",
    }.get(label, label[:14])


def _draw_auto_wrapped(
    draw: ImageDraw.ImageDraw,
    text: str,
    x: int,
    y: int,
    max_w: int,
    max_lines: int,
    font_candidates: list[str],
    base_size: int,
    min_size: int,
    fill: str,
    line_gap: int = 4,
) -> int:
    """Wrap text by pixel width; shrink font down to min_size so full text fits without ellipsis."""
    s = _ascii_clean(text)
    if not s:
        return y
    size = base_size
    fnt = _load_font(font_candidates, size)
    lines: list[str] = [s]
    while size >= min_size:
        fnt = _load_font(font_candidates, size)
        # Measure word-by-word wrap without ellipsis first
        words = s.split()
        cand_lines: list[str] = []
        cur = ""
        overflowed = False
        for w in words:
            cand = f"{cur} {w}".strip()
            if _text_w(draw, cand, fnt) <= max_w:
                cur = cand
            else:
                if cur:
                    cand_lines.append(cur)
                    cur = w
                    if _text_w(draw, w, fnt) > max_w:
                        overflowed = True
                else:
                    cand_lines.append(w)
                    cur = ""
                    overflowed = True
        if cur:
            cand_lines.append(cur)
        if not overflowed and len(cand_lines) <= max_lines:
            lines = cand_lines
            break
        size -= 2
    else:
        fnt = _load_font(font_candidates, min_size)
        lines = _wrap_px(draw, s, fnt, max_w, max_lines)

    step = size + line_gap
    for ln in lines:
        draw.text((x, y), ln, font=fnt, fill=fill)
        y += step
    return y


def _short_val(val: object, limit: int = 80) -> str:
    return _ascii_clean(str(val))


def _fit(text: str, width: int, lines: int = 2) -> str:
    """Shorten copy to what a box can show, cutting on a word boundary instead of mid-sentence."""
    return textwrap.shorten(_ascii_clean(text), width=width * lines - 2, placeholder="...")


def _pin_name(pid: str, item: dict, limit: int = 22) -> str:
    """Battle display name trimmed to the pin box title width on a word boundary."""
    name = re.sub(r"\s*\([^)]*\)", "", vs_name(pid, item)).strip()
    # Deduplicate accidental repeated leading brand token (e.g., "INIU INIU 100W" -> "INIU 100W")
    parts = name.split()
    if len(parts) >= 2 and parts[0].lower() == parts[1].lower():
        name = " ".join(parts[1:])
    while len(name) > limit and " " in name:
        name = name.rsplit(" ", 1)[0]
    return name[:limit]


def vs_pin_copy(pair: dict, items_by_id: dict[str, dict]) -> dict:
    """Price-free copy for a head-to-head pin: both models' lead strength and lead caveat."""
    a, b = items_by_id[pair["a"]], items_by_id[pair["b"]]
    cat_name = CATEGORY_LABELS_EN.get(a["category"], a["category"])

    def box(it: dict) -> list[str]:
        return [f"+ {_fit(it['en']['pros'][0], 24)}", f"! {_fit(it['en']['cons'][0], 24)}"]

    return {
        "badge_left": f"{cat_name} RIVALS",
        "badge_right": "HEAD-TO-HEAD VS",
        "headline": f"{vs_name(pair['a'], a)} vs {vs_name(pair['b'], b)}",
        "subtitle": pair["en"]["dek"],
        "chips": ["2 conditional winners", "Spec vs spec", "Real drawbacks"],
        "left_box_title": _pin_name(pair["a"], a),
        "left_box_lines": box(a),
        "right_box_title": _pin_name(pair["b"], b),
        "right_box_lines": box(b),
        "banner_text": "WHICH ONE FITS YOUR SETUP?",
        "caveat_title": f"PICK {_pin_name(pair['a'], a).upper()} IF",
        "caveat_body": _fit(pair["en"]["cond_a"], 52, 4),
        "footer_note": f"Or pick {_pin_name(pair['b'], b)} if {_fit(pair['en']['cond_b'], 46, 2)}",
    }


def render_vs_pin_card(pair: dict, items_by_id: dict[str, dict], out_path: Path, domain_label: str) -> None:
    """Render V2-C1 Field Notes Review 1:1 VS card with 2 real product photos, Price Tier & spec matrix."""
    W = 1000
    a, b = items_by_id[pair["a"]], items_by_id[pair["b"]]
    name_a = _pin_name(pair["a"], a, limit=20)
    name_b = _pin_name(pair["b"], b, limit=20)
    cat_name = CATEGORY_LABELS_EN.get(a["category"], a["category"])
    tier_a, rank_a = _price_tier(a)
    tier_b, rank_b = _price_tier(b)

    im = _paper_canvas()
    draw = ImageDraw.Draw(im)
    rule_y = _draw_editorial_header(
        draw,
        kicker=f"FIELD NOTES  |  {cat_name} HEAD-TO-HEAD",
        headline=f"{vs_name(pair['a'], a)} vs {vs_name(pair['b'], b)}",
        max_lines=2,
    )

    # Hero Split: 2 real product photos + vertical rule + orange circular VS stamp
    hero_top = rule_y + 18
    hero_bot = hero_top + 356
    draw.line((W // 2, hero_top, W // 2, hero_bot), fill=C_RULE, width=2)

    for cx, item, label, tier_sym, idx_num in [
        (268, a, name_a, tier_a, "1"),
        (732, b, name_b, tier_b, "2"),
    ]:
        _place_product_photo(im, _product_image_path(item["id"]), cx, hero_top + 135, 345, 245)
        draw = ImageDraw.Draw(im)
        _draw_centered(draw, label, cx, hero_bot - 82, _load_font(FONT_CANDIDATES_BOLD, 30), C_INK, max_w=404)
        _draw_centered(
            draw,
            f"#{idx_num}  TIER {tier_sym}  |  {_ascii_clean(item['brand']).upper()[:14]}",
            cx,
            hero_bot - 40,
            _load_font(FONT_MONO_BOLD, 19),
            C_ORANGE,
            max_w=404,
        )

    vx, vy, vr = W // 2, hero_top + 138, 42
    draw.ellipse((vx - vr, vy - vr, vx + vr, vy + vr), fill=C_BG, outline=C_ORANGE, width=4)
    _draw_centered(draw, "VS", vx, vy - 20, _load_font(FONT_SERIF_BOLD, 34), C_ORANGE)

    # Editorial 6-row Spec Matrix (Row 1 = Price Tier $..$$$$, Rows 2..5 = aligned specs, Row 6 = 1 Flaw)
    specs_a = a.get("specs_en") or a.get("specs") or {}
    specs_b = b.get("specs_en") or b.get("specs") or {}
    shared_keys = [k for k in specs_a if k in specs_b]
    only_a = [(k, specs_a[k]) for k in specs_a if k not in shared_keys]
    only_b = [(k, specs_b[k]) for k in specs_b if k not in shared_keys]

    rows: list[tuple[str, str, str, str]] = [
        ("Price Tier", tier_a, tier_b, "A" if rank_a < rank_b else ("B" if rank_b < rank_a else "T"))
    ]
    for k in shared_keys[:4]:
        rows.append((_format_spec_label(k), _short_val(specs_a[k], 25), _short_val(specs_b[k], 25), "T"))
    # Pair remaining non-shared specs cleanly side-by-side so neither column is blank
    for idx_extra in range(min(4 - len(shared_keys[:4]), max(len(only_a), len(only_b)))):
        ka, va = only_a[idx_extra] if idx_extra < len(only_a) else ("", "")
        kb, vb = only_b[idx_extra] if idx_extra < len(only_b) else ("", "")
        lbl = _format_spec_label(ka or kb)
        val_a = _short_val(va, 25) if va else "-"
        val_b = _short_val(f"{_format_spec_label(kb)}: {vb}" if (kb and ka and kb != ka) else vb, 25) if vb else "-"
        rows.append((lbl, val_a, val_b, "T"))
    rows.append(("Key Pro", _short_val(a["en"]["pros"][0], 26), _short_val(b["en"]["pros"][0], 26), "T"))
    rows.append(("1 Flaw", _short_val(a["en"]["cons"][0], 26), _short_val(b["en"]["cons"][0], 26), "T"))
    rows = rows[:6]

    y = hero_bot + 16
    draw.line((56, y, W - 56, y), fill=C_INK, width=2)
    draw.text((64, y + 10), "SPEC", font=_load_font(FONT_MONO_BOLD, 20), fill=C_SUB)
    draw.text((264, y + 10), name_a.upper()[:18], font=_load_font(FONT_MONO_BOLD, 20), fill=C_INK)
    draw.text((624, y + 10), name_b.upper()[:18], font=_load_font(FONT_MONO_BOLD, 20), fill=C_INK)
    y += 42

    row_h = min(76, max(62, (1120 - y) // max(1, len(rows))))
    f_metric = _load_font(FONT_CANDIDATES_BOLD, 24)
    f_val_b = _load_font(FONT_MONO_BOLD, 24)
    f_val_r = _load_font(FONT_CANDIDATES_REG, 24)

    for idx, (metric, va, vb, win) in enumerate(rows):
        draw.line((56, y, W - 56, y), fill=C_RULE, width=1)
        _draw_auto_wrapped(draw, metric, 64, y + 12, 188, 2, FONT_CANDIDATES_BOLD, 23, 18, C_MUTED, line_gap=2)
        is_tier = idx == 0
        if is_tier:
            fa = _load_font(FONT_MONO_BOLD, 28)
            fb = _load_font(FONT_MONO_BOLD, 28)
            draw.text((264, y + 14), va, font=fa, fill=C_ORANGE if win == "A" else C_INK)
            draw.text((624, y + 14), vb, font=fb, fill=C_ORANGE if win == "B" else C_INK)
            if win == "A":
                w_a = max(110, _text_w(draw, va, fa))
                draw.rectangle((264, y + row_h - 14, min(580, 264 + w_a), y + row_h - 8), fill=C_ORANGE)
            elif win == "B":
                w_b = max(110, _text_w(draw, vb, fb))
                draw.rectangle((624, y + row_h - 14, min(940, 624 + w_b), y + row_h - 8), fill=C_ORANGE)
        else:
            _draw_auto_wrapped(draw, va, 264, y + 10, 340, 2, FONT_CANDIDATES_BOLD if win == "A" else FONT_CANDIDATES_REG, 22, 17, C_INK, line_gap=3)
            _draw_auto_wrapped(draw, vb, 624, y + 10, 316, 2, FONT_CANDIDATES_BOLD if win == "B" else FONT_CANDIDATES_REG, 22, 17, C_INK, line_gap=3)
        y += row_h

    # Bottom 2-col green-bordered PICK A IF / PICK B IF boxes
    box_top = 1144
    draw.line((56, box_top - 14, W - 56, box_top - 14), fill=C_INK, width=2)
    f_pick_h = _load_font(FONT_MONO_BOLD, 20)
    for bx0, title, cond in [
        (56, f"PICK {name_a.upper()} IF...", pair["en"]["cond_a"]),
        (516, f"PICK {name_b.upper()} IF...", pair["en"]["cond_b"]),
    ]:
        draw.rounded_rectangle((bx0, box_top, bx0 + 428, 1362), radius=14, fill=C_CARD_BG, outline=C_GREEN, width=3)
        draw.text((bx0 + 22, box_top + 18), _fit_line_px(draw, title, f_pick_h, 384), font=f_pick_h, fill=C_GREEN)
        _draw_auto_wrapped(draw, cond, bx0 + 22, box_top + 54, 384, 4, FONT_CANDIDATES_BOLD, 22, 18, C_INK, line_gap=6)

    _draw_editorial_footer(draw, domain_label)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out_path, format="PNG", optimize=True)


def render_pin_card(item: dict, out_path: Path, domain_label: str) -> None:
    """Render V2-C1 Field Notes Review standalone product checklist card with real product photo & Price Tier."""
    W = 1000
    cat_name = CATEGORY_LABELS_EN.get(item["category"], item["category"])
    tier_sym, _ = _price_tier(item)

    im = _paper_canvas()
    draw = ImageDraw.Draw(im)
    rule_y = _draw_editorial_header(
        draw,
        kicker=f"FIELD NOTES  |  {cat_name}  |  {item['brand']}",
        headline=item["en"]["title"],
        max_lines=2,
    )

    # Hero: Large product photo on left (x=56..490) + Structured Spec Ledger on right (x=520..944)
    hero_top = rule_y + 20
    hero_bot = hero_top + 430
    _place_product_photo(im, _product_image_path(item["id"]), 268, hero_top + 205, 410, 380)
    draw = ImageDraw.Draw(im)
    draw.line((500, hero_top + 10, 500, hero_bot - 10), fill=C_RULE, width=2)

    rx = 524
    draw.text((rx, hero_top + 8), "SPEC LEDGER", font=_load_font(FONT_MONO_BOLD, 21), fill=C_ORANGE)
    specs_dict = item.get("specs_en") or item.get("specs") or {}
    spec_rows = [("Price Tier", tier_sym)] + [(_format_spec_label(k), _short_val(v, 22)) for k, v in list(specs_dict.items())[:4]]
    sy = hero_top + 46
    for idx, (k, v) in enumerate(spec_rows):
        draw.line((rx, sy, W - 56, sy), fill=C_RULE, width=1)
        f_k = _load_font(FONT_MONO_BOLD, 18)
        draw.text((rx, sy + 8), _fit_line_px(draw, k.upper(), f_k, 412), font=f_k, fill=C_SUB)
        if idx == 0:
            val_f = _load_font(FONT_MONO_BOLD, 28)
            draw.text((rx, sy + 32), v, font=val_f, fill=C_ORANGE)
            w_t = max(72, _text_w(draw, v, val_f))
            draw.rectangle((rx, sy + 66, rx + w_t, sy + 71), fill=C_ORANGE)
        else:
            _draw_auto_wrapped(draw, v, rx, sy + 30, 412, 2, FONT_CANDIDATES_BOLD, 23, 17, C_INK, line_gap=2)
        sy += 78

    # Middle: Key Strength (Green left bar) + THE 1 FLAW (Orange box)
    y = hero_bot + 16
    draw.line((56, y, W - 56, y), fill=C_INK, width=2)
    y += 18

    # Key strength
    draw.rounded_rectangle((56, y, W - 56, y + 134), radius=14, fill=C_CARD_BG, outline=C_RULE, width=2)
    draw.rectangle((56, y, 68, y + 134), fill=C_GREEN)
    draw.text((88, y + 16), "WHY IT STANDS OUT", font=_load_font(FONT_MONO_BOLD, 20), fill=C_GREEN)
    _draw_auto_wrapped(draw, item["en"]["pros"][0], 88, y + 48, 836, 2, FONT_CANDIDATES_BOLD, 24, 19, C_INK, line_gap=6)

    y += 152
    # THE 1 FLAW
    draw.rounded_rectangle((56, y, W - 56, y + 156), radius=14, fill="#FDF3EC", outline=C_ORANGE, width=3)
    draw.text((84, y + 16), "THE 1 FLAW BEFORE YOU BUY", font=_load_font(FONT_MONO_BOLD, 21), fill=C_ORANGE)
    _draw_auto_wrapped(draw, item["en"]["cons"][0], 84, y + 52, 840, 3, FONT_CANDIDATES_BOLD, 24, 19, C_INK, line_gap=6)

    # Bottom 2-col Amazon US vs Direct Import Checklist
    y = 1094
    draw.line((56, y - 16, W - 56, y - 16), fill=C_INK, width=2)
    for bx0, accent, title, bullets in [
        (
            56,
            C_GREEN,
            "AMAZON US CHECK",
            ["+ Verify 'Ships from US'", "+ Easy 30-day return", "+ Confirm US plug / layout"],
        ),
        (
            516,
            C_ORANGE,
            "DIRECT IMPORT CHECK",
            ["+ 7-14d transit lead time", "+ Check import fees & duty", "+ Compare live store total"],
        ),
    ]:
        draw.rounded_rectangle((bx0, y, bx0 + 428, 1360), radius=14, fill=C_CARD_BG, outline=accent, width=3)
        draw.text((bx0 + 22, y + 18), title, font=_load_font(FONT_MONO_BOLD, 21), fill=accent)
        by = y + 58
        for b in bullets:
            by = _draw_auto_wrapped(draw, b, bx0 + 22, by, 384, 2, FONT_CANDIDATES_BOLD, 22, 18, C_INK, line_gap=3) + 18
        draw.text((bx0 + 22, 1320), "Check live price on Hub ->", font=_load_font(FONT_MONO_BOLD, 18), fill=C_SUB)

    _draw_editorial_footer(draw, domain_label)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out_path, format="PNG", optimize=True)


def render_guide_or_tool_pin(
    *,
    kicker: str,
    headline: str,
    featured_items: list[dict],
    table_title: str,
    table_rows: list[tuple[str, str]],
    caveat_title: str,
    caveat_body: str,
    verdict_note: str,
    domain_label: str,
    out_path: Path,
) -> None:
    """Render V2-C1 Field Notes Review guide/tool card showcasing 2-3 real product photos + structured rules."""
    W = 1000
    im = _paper_canvas()
    draw = ImageDraw.Draw(im)
    rule_y = _draw_editorial_header(draw, kicker=kicker, headline=headline, max_lines=2)

    # Real Product Showcase Strip (2 or 3 real photos side-by-side with Price Tier captions)
    picks = featured_items[:3]
    strip_top = rule_y + 18
    strip_bot = strip_top + 332
    if picks:
        col_w = (W - 112) // len(picks)
        for idx, it in enumerate(picks):
            cx = 56 + col_w * idx + col_w // 2
            if idx > 0:
                draw.line((56 + col_w * idx, strip_top + 10, 56 + col_w * idx, strip_bot - 10), fill=C_RULE, width=2)
            photo_box = 230 if len(picks) == 3 else 310
            _place_product_photo(im, _product_image_path(it["id"]), cx, strip_top + 124, photo_box, 210)
            draw = ImageDraw.Draw(im)
            short_n = _pin_name(it["id"], it, limit=18 if len(picks) == 3 else 22)
            tier_sym, _ = _price_tier(it)
            _draw_centered(draw, short_n, cx, strip_bot - 76, _load_font(FONT_CANDIDATES_BOLD, 24), C_INK, max_w=col_w - 20)
            _draw_centered(
                draw,
                f"TIER {tier_sym}  |  {_ascii_clean(it['brand']).upper()[:10]}",
                cx,
                strip_bot - 40,
                _load_font(FONT_MONO_BOLD, 18),
                C_ORANGE,
                max_w=col_w - 20,
            )

    # Editorial Decision / Matrix Table
    y = strip_bot + 16
    draw.line((56, y, W - 56, y), fill=C_INK, width=2)
    draw.text((64, y + 12), _fit_line_px(draw, table_title.upper(), _load_font(FONT_MONO_BOLD, 21), 872), font=_load_font(FONT_MONO_BOLD, 21), fill=C_ORANGE)
    y += 48
    for idx, (col_l, col_r) in enumerate(table_rows[:4]):
        draw.line((56, y, W - 56, y), fill=C_RULE, width=1)
        draw.text((64, y + 14), f"0{idx + 1}", font=_load_font(FONT_MONO_BOLD, 22), fill=C_ORANGE)
        _draw_auto_wrapped(draw, col_l, 112, y + 10, 268, 2, FONT_CANDIDATES_BOLD, 22, 17, C_INK, line_gap=3)
        _draw_auto_wrapped(draw, col_r, 396, y + 10, 544, 2, FONT_CANDIDATES_REG, 22, 17, C_MUTED, line_gap=3)
        y += 74

    # Orange Caveat Box + Green Verdict Strip
    cav_top = max(y + 18, 996)
    draw.rounded_rectangle((56, cav_top, W - 56, 1208), radius=14, fill="#FDF3EC", outline=C_ORANGE, width=3)
    draw.text((84, cav_top + 18), _fit_line_px(draw, caveat_title.upper(), _load_font(FONT_MONO_BOLD, 20), 840), font=_load_font(FONT_MONO_BOLD, 20), fill=C_ORANGE)
    _draw_auto_wrapped(draw, caveat_body, 84, cav_top + 54, 840, 4, FONT_CANDIDATES_BOLD, 23, 18, C_INK, line_gap=6)

    draw.rounded_rectangle((56, 1232, W - 56, 1360), radius=14, fill=C_CARD_BG, outline=C_GREEN, width=3)
    draw.text((84, 1248), "HOW TO USE THIS GUIDE", font=_load_font(FONT_MONO_BOLD, 20), fill=C_GREEN)
    _draw_auto_wrapped(draw, verdict_note, 84, 1282, 840, 2, FONT_CANDIDATES_BOLD, 22, 17, C_INK, line_gap=5)

    _draw_editorial_footer(draw, domain_label)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out_path, format="PNG", optimize=True)


def _esc(val: object) -> str:
    return html.escape(str(val))


def _ranked_products(approved_items: list[dict]) -> list[dict]:
    """Standalone hardware ranked by Amazon US buying rationale (never by AliExpress discount)."""
    return sorted(
        approved_items,
        key=lambda x: (x["metrics"]["amazon_priority_score"], x["category"] in {"hubs", "chargers", "controllers", "storage"}),
        reverse=True,
    )


def pin_plan(approved_items: list[dict], cfg: dict, max_pins: int = 52) -> list[dict]:
    """The evergreen pin line-up: tools, EN guides, EN VS battles, then top products. One unique URL per pin."""
    base_url = cfg["site"]["base_url"].rstrip("/")
    items_by_id = {it["id"]: it for it in approved_items}
    plan: list[dict] = [
        {"kind": "tool", "key": "macbook-dock-checker", "png": "v3-tool-macbook-dock-checker.png",
         "path": "/en/tools/macbook-dock-checker/",
         "title": "MacBook Dual-Monitor Dock Compatibility Checker (M1 / M2 / M3 / M4 Fix)",
         "desc": "Avoid dual-HDMI MST hubs that mirror screens on macOS. Check whether your MacBook chip needs DisplayLink or Clamshell Thunderbolt 4."},
        {"kind": "tool", "key": "ali-promo-calculator", "png": "v3-tool-ali-promo-calculator.png",
         "path": "/en/tools/ali-promo-calculator/",
         "title": "AliExpress Promo Code & Customs Calculator (Coins, Store Coupon, Code Tiers)",
         "desc": "Stack coins, the seller coupon and the promo-code tier in the right order, then check whether an import line applies before you pay."},
    ]
    for g in GUIDES_EN:
        plan.append({"kind": "guide", "key": g["slug"], "png": f"v3-guide-{g['slug']}.png", "path": f"/en/guides/{g['slug']}/",
                     "title": g["title"], "desc": f"{g['summary']} Caveat: {g['exclusions'][0]}"})
    for pair in active_pairs(items_by_id):
        a, b = items_by_id[pair["a"]], items_by_id[pair["b"]]
        plan.append({"kind": "vs", "key": pair["slug"], "png": f"v3-vs-{pair['slug']}.png", "path": f"/en/vs/{pair['slug']}/",
                     "title": f"{vs_name(pair['a'], a)} vs {vs_name(pair['b'], b)}: Which One Fits Your Setup",
                     "desc": f"{pair['en']['dek']} Head-to-head specs, drawbacks and two conditional winners."})
    plan = plan[:max_pins]
    for item in _ranked_products(approved_items)[: max(0, max_pins - len(plan))]:
        slug = product_slug(item["id"])
        plan.append({"kind": "product", "key": item["id"], "png": f"v3-p-{slug}.png", "path": f"/en/p/{slug}/",
                     "title": f"{item['en']['title']} — Compatibility & Real-World Caveats",
                     "desc": f"{item['en']['summary']} Caveat before buying: {item['en']['cons'][0]}"})
    for entry in plan:
        entry["url"] = f"{base_url}{entry['path']}?utm_source=pinterest"
        entry["title"] = _evergreen_copy(entry["title"]) or "Hardware Compatibility Guide"
        entry["desc"] = _evergreen_copy(entry["desc"]) or "Check compatibility and buying caveats on GearCompare Hub."
    return plan


def ko_feed_entries(approved_items: list[dict], cfg: dict, max_products: int = 20) -> list[dict]:
    """Korean RSS line-up: 2 tools, 12 KO guides, KO VS battles, then the leading products (canonical URLs only)."""
    base_url = cfg["site"]["base_url"].rstrip("/")
    items_by_id = {it["id"]: it for it in approved_items}
    entries = [
        {"title": "맥북 모델·칩별 듀얼모니터 독 호환 판별기 (M1·M2·M3·M4)",
         "path": "/ko/tools/macbook-dock-checker/",
         "desc": "맥북 에어·프로 모델별 DisplayLink 필수 여부 및 클램쉘 네이티브 듀얼 호환 판별 도구"},
        {"title": "알리 프로모 코드 체감가·통관 계산기 ($150·$200 면세선)",
         "path": "/ko/tools/ali-promo-calculator/",
         "desc": "스토어 쿠폰·코인·프로모 코드 구간을 적용한 예상 결제가와 면세선 여유를 계산하고 쿠팡 현재가와 대조하는 도구"},
    ]
    for g in GUIDES_KO:
        entries.append({"title": g["title"], "path": f"/ko/guides/{g['slug']}/", "desc": g["summary"]})
    for pair in active_pairs(items_by_id):
        a, b = items_by_id[pair["a"]], items_by_id[pair["b"]]
        entries.append({"title": f"{vs_name(pair['a'], a)} vs {vs_name(pair['b'], b)}: 조건별 승자 즉답",
                        "path": f"/ko/vs/{pair['slug']}/", "desc": pair["ko"]["dek"]})
    for item in approved_items[:max_products]:
        entries.append({"title": f"{item['ko']['title']} — 실사용 단점·통관 기준 체크",
                        "path": f"/ko/p/{product_slug(item['id'])}/",
                        "desc": f"{item['ko']['summary']} 단점 체크: {item['ko']['cons'][0]}"})
    for entry in entries:
        entry["url"] = f"{base_url}{entry['path']}"
    return entries


def build_pinterest_and_rss_feeds(approved_items: list[dict], cfg: dict, dist_dir: Path, max_pins: int = 52) -> dict:
    """Render 1000x1500 V2-C1 Field Notes PNG cards and generate the 1:1 URL Pinterest RSS + Korean RSS feed."""
    base_url = cfg["site"]["base_url"].rstrip("/")
    domain_label = re.sub(r"^https?://", "", base_url)
    pins_dir = dist_dir / "pins"
    pins_dir.mkdir(parents=True, exist_ok=True)
    items_by_id = {it["id"]: it for it in approved_items}
    guides_by_slug = {g["slug"]: g for g in GUIDES_EN}
    pairs_by_slug = {p["slug"]: p for p in active_pairs(items_by_id)}

    now_rfc822 = format_datetime(datetime.now(timezone.utc))
    en_rss_items: list[str] = []
    plan = pin_plan(approved_items, cfg, max_pins=max_pins)

    def _pick_items(ids: list[str]) -> list[dict]:
        found = [items_by_id[i] for i in ids if i in items_by_id]
        return found if found else approved_items[:3]

    for entry in plan:
        png = pins_dir / entry["png"]
        if entry["key"] == "macbook-dock-checker":
            render_guide_or_tool_pin(
                kicker="FIELD NOTES  |  M1 / M2 / M3 / M4 TOOL",
                headline="MacBook Dual-Monitor Dock Checker",
                featured_items=_pick_items(["caldigit-ts4-thunderbolt4-dock", "ugreen-revodok-pro-209-dock", "anker-575-usbc-dock-13in1"]),
                table_title="CHIP-BY-CHIP COMPATIBILITY RULE",
                table_rows=[
                    ("Base M1 / M2", "Needs DisplayLink dock for 2 external displays"),
                    ("Base M3", "Native TB4 dual only in Clamshell (lid closed)"),
                    ("M4 / Pro / Max", "Native Thunderbolt 4 dual monitors open or closed"),
                    ("MST Splitters", "macOS mirrors both HDMI screens — avoid MST"),
                ],
                caveat_title="WHY GENERIC DUAL-HDMI HUBS FAIL ON MAC",
                caveat_body="macOS blocks DisplayPort MST splitting. Both HDMI ports mirror the exact same screen unless matched to DisplayLink or native Thunderbolt 4.",
                verdict_note="Select your exact MacBook chip, lid mode and Netflix HDCP needs on the free interactive checker.",
                domain_label=domain_label,
                out_path=png,
            )
        elif entry["key"] == "ali-promo-calculator":
            render_guide_or_tool_pin(
                kicker="FIELD NOTES  |  CHECKOUT & CUSTOMS TOOL",
                headline="AliExpress Promo Code & Import Duty Calculator",
                featured_items=_pick_items(["aula-f75-wireless-keyboard", "cuktech-20-powerbank-25000-210w", "8bitdo-ultimate-2c-wireless"]),
                table_title="EXACT DISCOUNT STACKING ORDER",
                table_rows=[
                    ("Step 1: Coins", "Applied first from product coin percentage"),
                    ("Step 2: Store Coupon", "Seller coupon reduces cart subtotal next"),
                    ("Step 3: Code Tier", "Promo code checks subtotal AFTER step 1 & 2"),
                    ("Step 4: Import Line", "Check customs & live Amazon US checkout total"),
                ],
                caveat_title="WHY STACKING ORDER BREAKS PROMO CODES",
                caveat_body="Promo-code thresholds are judged after coins and seller coupons, so a store coupon can drop your cart just below the tier you planned for.",
                verdict_note="Test real stacking math with vetted gear presets before checkout on GearCompare Hub.",
                domain_label=domain_label,
                out_path=png,
            )
        elif entry["kind"] == "guide":
            g = guides_by_slug[entry["key"]]
            m_rows: list[tuple[str, str]] = []
            for r in (g.get("matrix_rows") or [])[:4]:
                if isinstance(r, (list, tuple)) and len(r) >= 2:
                    m_rows.append((str(r[0]), " | ".join(str(c) for c in r[1:3])))
            if not m_rows:
                m_rows = [(h, "Verified in full compatibility matrix") for h in g.get("matrix_headers", [])[:4]]
            render_guide_or_tool_pin(
                kicker=f"FIELD NOTES  |  {g['pillar']} GUIDE",
                headline=g["title"],
                featured_items=_pick_items(g.get("product_ids", [])),
                table_title="KEY COMPATIBILITY & SPEC CHECKS",
                table_rows=m_rows,
                caveat_title="WHO SHOULD SKIP / KEY EXCLUSION",
                caveat_body=g["exclusions"][0],
                verdict_note=f"{g['pin_headline']} — read the full matrix & live store checks on our hub.",
                domain_label=domain_label,
                out_path=png,
            )
        elif entry["kind"] == "vs":
            render_vs_pin_card(pairs_by_slug[entry["key"]], items_by_id, png, domain_label)
        else:
            render_pin_card(items_by_id[entry["key"]], png, domain_label)

        img_url = f"{base_url}/pins/{png.name}"
        en_rss_items.append(
            f"""    <item>
      <title>{_esc(entry['title'])}</title>
      <link>{_esc(entry['url'])}</link>
      <guid isPermaLink="true">{_esc(entry['url'])}</guid>
      <pubDate>{now_rfc822}</pubDate>
      <description>{_esc(f"{entry['desc']} #affiliate {DISCLOSURE_EN}")}</description>
      <enclosure url="{_esc(img_url)}" length="{png.stat().st_size}" type="image/png"/>
      <media:content url="{_esc(img_url)}" medium="image" type="image/png" width="1000" height="1500"/>
    </item>"""
        )

    pinterest_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{_esc(cfg['site']['brand_name'])} — Desk &amp; MacBook Setup Compatibility Guides</title>
    <link>{_esc(base_url)}/en/</link>
    <description>Hardware compatibility guides, head-to-head VS battles, MacBook dock rules, and real-world caveats. #affiliate As an Amazon Associate I earn from qualifying purchases.</description>
    <language>en-us</language>
    <lastBuildDate>{now_rfc822}</lastBuildDate>
    <atom:link href="{_esc(base_url)}/en/pinterest-feed.xml" rel="self" type="application/rss+xml"/>
{chr(10).join(en_rss_items)}
  </channel>
</rss>
"""
    (dist_dir / "en").mkdir(parents=True, exist_ok=True)
    (dist_dir / "en" / "pinterest-feed.xml").write_text(pinterest_xml, encoding="utf-8")

    # Korean RSS feed (/ko/feed.xml) — strict Naver Search Advisor RSS 2.0 format:
    kst = timezone(timedelta(hours=9))
    now_kst = datetime.now(kst)
    origin_match = re.match(r"^(https?://[^/]+)", base_url)
    root_origin = (origin_match.group(1) if origin_match else base_url) + "/"

    ko_entries = ko_feed_entries(approved_items, cfg)
    ko_rss_items = [
        f"""    <item>
      <title>{_esc(e['title'])}</title>
      <link>{_esc(e['url'])}</link>
      <guid isPermaLink="true">{_esc(e['url'])}</guid>
      <pubDate>{format_datetime(now_kst - timedelta(minutes=idx * 12))}</pubDate>
      <description>{_esc(f"{e['desc']} | {DISCLOSURE_KO}")}</description>
    </item>"""
        for idx, e in enumerate(ko_entries)
    ]

    ko_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>{_esc(cfg['site']['brand_name'])} KR — 데스크·USB-C 기어 호환성·단점 검수 피드</title>
    <link>{_esc(root_origin)}</link>
    <description>동일 모델 국내 배송 vs 해외직구 단점 체크, 구매 가이드, 1:1 라이벌 대결 및 통관 기준 안내 피드</description>
    <language>ko</language>
    <lastBuildDate>{format_datetime(now_kst)}</lastBuildDate>
{chr(10).join(ko_rss_items)}
  </channel>
</rss>
"""
    (dist_dir / "ko").mkdir(parents=True, exist_ok=True)
    (dist_dir / "ko" / "feed.xml").write_text(ko_xml, encoding="utf-8")

    kinds = {k: sum(1 for e in plan if e["kind"] == k) for k in ("tool", "guide", "vs", "product")}
    return {
        "pin_cards_rendered": len(en_rss_items),
        "pin_breakdown": kinds,
        "ko_rss_items": len(ko_rss_items),
        "pinterest_feed": f"{base_url}/en/pinterest-feed.xml",
        "ko_rss_feed": f"{base_url}/ko/feed.xml",
    }
