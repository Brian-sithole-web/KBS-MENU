"""Generate a print-ready KBS Grill QR card with the logo in the centre.

The code uses error correction H so a phone can still read it after the
centre modules are covered by the logo. Dark modules sit on a light field,
which is the contrast most camera apps expect.

Change MENU_URL, then run: python generate_qr.py
"""

from pathlib import Path

import segno
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# Destination opened when the code is scanned. Replace this with the live menu link.
MENU_URL = "http://127.0.0.1:8765/"

OUTPUT_DIRECTORY = Path(__file__).resolve().parent
LOGO_PATH = OUTPUT_DIRECTORY / "kbs-grill-logo.jpg"

# Brand colours sampled from the logo: charcoal field, flame orange, and gold.
CHARCOAL = (18, 16, 15, 255)
CHARCOAL_SOFT = (32, 28, 26, 255)
CREAM = (255, 249, 241, 255)
CREAM_DEEP = (244, 234, 220, 255)
INK = (28, 22, 20, 255)
EMBER = (194, 65, 12, 255)
FLAME = (232, 106, 24, 255)
GOLD = (232, 184, 74, 255)
MUTED = (168, 154, 140, 255)
WARM_WHITE = (250, 244, 234, 255)


def load_font(file_name, size):
    """Load a Windows font at the requested pixel size."""
    return ImageFont.truetype(str(Path(r"C:\Windows\Fonts") / file_name), size)


def draw_tracked_text(draw, text, center_x, top, font, fill, tracking):
    """Draw centred text with extra space between letters."""
    widths = [draw.textlength(character, font=font) for character in text]
    total_width = sum(widths) + tracking * max(len(text) - 1, 0)
    cursor_x = center_x - total_width / 2
    for character, character_width in zip(text, widths):
        draw.text((cursor_x, top), character, font=font, fill=fill)
        cursor_x += character_width + tracking


def crop_logo(logo_image):
    """Trim the charcoal margin so the mark fills the centre badge."""
    pixels = logo_image.load()
    width, height = logo_image.size
    left, top, right, bottom = width, height, 0, 0
    for y in range(height):
        for x in range(width):
            red, green, blue = pixels[x, y][:3]
            if red + green + blue > 120:
                left = min(left, x)
                top = min(top, y)
                right = max(right, x)
                bottom = max(bottom, y)
    padding = 8
    return logo_image.crop(
        (
            max(left - padding, 0),
            max(top - padding, 0),
            min(right + padding, width),
            min(bottom + padding, height),
        )
    )


def finder_origins(module_count):
    """Return the top-left module of each finder pattern."""
    return ((0, 0), (module_count - 7, 0), (0, module_count - 7))


def is_finder_module(column, row, module_count):
    """True when a module belongs to a finder pattern or its separator."""
    for origin_column, origin_row in finder_origins(module_count):
        if (
            origin_column - 1 <= column <= origin_column + 7
            and origin_row - 1 <= row <= origin_row + 7
        ):
            return True
    return False


def draw_finder(draw, origin_x, origin_y, module_size):
    """Draw one finder eye with a rounded ring and a solid centre.

    The 7-module proportions stay intact so scanners can still lock onto
    the corner pattern. The centre uses ember so the mark feels branded
    without dropping contrast.
    """
    outer = module_size * 7
    draw.rounded_rectangle(
        (origin_x, origin_y, origin_x + outer - 1, origin_y + outer - 1),
        radius=module_size * 1.35,
        fill=INK,
    )
    inset = module_size
    draw.rounded_rectangle(
        (
            origin_x + inset,
            origin_y + inset,
            origin_x + outer - inset - 1,
            origin_y + outer - inset - 1,
        ),
        radius=module_size * 0.9,
        fill=CREAM,
    )
    inner = module_size * 2
    draw.rounded_rectangle(
        (
            origin_x + inner,
            origin_y + inner,
            origin_x + outer - inner - 1,
            origin_y + outer - inner - 1,
        ),
        radius=module_size * 0.55,
        fill=EMBER,
    )


def prepare_logo_badge(diameter):
    """Build a circular badge with the cropped logo on the charcoal field."""
    logo = crop_logo(Image.open(LOGO_PATH).convert("RGBA"))
    badge = Image.new("RGBA", (diameter, diameter), (0, 0, 0, 0))
    badge_draw = ImageDraw.Draw(badge)
    badge_draw.ellipse((0, 0, diameter - 1, diameter - 1), fill=(22, 20, 19, 255))

    inner_padding = int(diameter * 0.12)
    available = diameter - inner_padding * 2
    scale = min(available / logo.width, available / logo.height)
    fitted = logo.resize(
        (max(int(logo.width * scale), 1), max(int(logo.height * scale), 1)),
        Image.Resampling.LANCZOS,
    )
    badge.paste(
        fitted,
        ((diameter - fitted.width) // 2, (diameter - fitted.height) // 2),
        fitted,
    )

    mask = Image.new("L", (diameter, diameter), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, diameter - 1, diameter - 1), fill=255)
    badge.putalpha(mask)
    return badge


def render_qr(menu_url, module_size=24, quiet_modules=4):
    """Render the styled QR, including quiet zone, and place the logo badge."""
    qr_code = segno.make(menu_url, error="h", boost_error=False)
    matrix = qr_code.matrix
    module_count = len(matrix)
    canvas_modules = module_count + quiet_modules * 2
    canvas_size = canvas_modules * module_size
    qr_image = Image.new("RGBA", (canvas_size, canvas_size), CREAM)
    draw = ImageDraw.Draw(qr_image)
    origin = quiet_modules * module_size

    # Modules stay large enough to scan. Rounding is applied only on outer
    # corners, so neighbouring dark modules still join into solid blocks.
    radius = max(int(module_size * 0.28), 2)
    dark_modules = {
        (column_index, row_index)
        for row_index, row in enumerate(matrix)
        for column_index, is_dark in enumerate(row)
        if is_dark and not is_finder_module(column_index, row_index, module_count)
    }
    for column_index, row_index in dark_modules:
        left = origin + column_index * module_size
        top = origin + row_index * module_size
        right = left + module_size
        bottom = top + module_size
        draw.rectangle((left, top, right, bottom), fill=INK)
        # Soften only the corners that face a light module, keeping joins square.
        neighbours = {
            "top": (column_index, row_index - 1) in dark_modules,
            "bottom": (column_index, row_index + 1) in dark_modules,
            "left": (column_index - 1, row_index) in dark_modules,
            "right": (column_index + 1, row_index) in dark_modules,
        }
        if not neighbours["top"] and not neighbours["left"]:
            draw.rectangle((left, top, left + radius, top + radius), fill=CREAM)
            draw.pieslice((left, top, left + radius * 2, top + radius * 2), 180, 270, fill=INK)
        if not neighbours["top"] and not neighbours["right"]:
            draw.rectangle((right - radius, top, right, top + radius), fill=CREAM)
            draw.pieslice((right - radius * 2, top, right, top + radius * 2), 270, 360, fill=INK)
        if not neighbours["bottom"] and not neighbours["left"]:
            draw.rectangle((left, bottom - radius, left + radius, bottom), fill=CREAM)
            draw.pieslice((left, bottom - radius * 2, left + radius * 2, bottom), 90, 180, fill=INK)
        if not neighbours["bottom"] and not neighbours["right"]:
            draw.rectangle((right - radius, bottom - radius, right, bottom), fill=CREAM)
            draw.pieslice((right - radius * 2, bottom - radius * 2, right, bottom), 0, 90, fill=INK)

    for origin_column, origin_row in finder_origins(module_count):
        draw_finder(
            draw,
            origin + origin_column * module_size,
            origin + origin_row * module_size,
            module_size,
        )

    symbol_size = module_count * module_size
    # About 22% of the symbol width. Level H can recover the covered centre.
    badge_diameter = int(symbol_size * 0.22)
    pad_diameter = int(badge_diameter * 1.22)
    ring_diameter = int(badge_diameter * 1.10)
    centre_x = canvas_size // 2
    centre_y = canvas_size // 2

    draw.ellipse(
        (
            centre_x - pad_diameter // 2,
            centre_y - pad_diameter // 2,
            centre_x + pad_diameter // 2,
            centre_y + pad_diameter // 2,
        ),
        fill=CREAM,
    )
    draw.ellipse(
        (
            centre_x - ring_diameter // 2,
            centre_y - ring_diameter // 2,
            centre_x + ring_diameter // 2,
            centre_y + ring_diameter // 2,
        ),
        outline=GOLD,
        width=max(module_size // 7, 3),
    )
    badge = prepare_logo_badge(badge_diameter)
    qr_image.paste(
        badge,
        (centre_x - badge_diameter // 2, centre_y - badge_diameter // 2),
        badge,
    )
    return qr_image, qr_code.version, module_count


def render_card(qr_image):
    """Compose the table card around the QR panel."""
    # Draw at final size so the QR modules stay sharp for scanning.
    card_width, card_height = 1400, 1760
    card = Image.new("RGBA", (card_width, card_height), CHARCOAL)
    draw = ImageDraw.Draw(card)

    # Soft flame wash behind the card, kept away from the QR itself.
    glow = Image.new("RGBA", card.size, (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse(
        (card_width * 0.18, -card_height * 0.08, card_width * 0.82, card_height * 0.28),
        fill=(232, 106, 24, 55),
    )
    glow = glow.filter(ImageFilter.GaussianBlur(radius=90))
    card = Image.alpha_composite(card, glow)
    draw = ImageDraw.Draw(card)

    margin = 70
    draw.rounded_rectangle(
        (margin, margin, card_width - margin, card_height - margin),
        radius=48,
        outline=(70, 58, 48, 255),
        width=3,
    )
    draw.rounded_rectangle(
        (margin + 14, margin + 14, card_width - margin - 14, card_height - margin - 14),
        radius=40,
        outline=(232, 184, 74, 90),
        width=2,
    )

    title_font = load_font("georgiab.ttf", 78)
    eyebrow_font = load_font("seguisb.ttf", 22)
    caption_font = load_font("seguisb.ttf", 28)
    hint_font = load_font("segoeui.ttf", 22)
    footer_font = load_font("georgia.ttf", 22)

    centre_x = card_width // 2
    draw_tracked_text(draw, "KBS GRILL", centre_x, 150, title_font, WARM_WHITE, 10)
    draw_tracked_text(draw, "EST.  2021", centre_x, 250, eyebrow_font, GOLD, 8)

    line_y = 310
    draw.line((centre_x - 70, line_y, centre_x + 70, line_y), fill=FLAME, width=3)

    # Paste the QR at its native pixel size so module edges are not resampled.
    qr_fitted = qr_image.convert("RGBA")
    qr_target = qr_fitted.width
    panel_padding = 36
    panel_size = qr_target + panel_padding * 2
    panel_left = (card_width - panel_size) // 2
    panel_top = 360
    shadow = Image.new("RGBA", card.size, (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    shadow_draw.rounded_rectangle(
        (
            panel_left,
            panel_top + 16,
            panel_left + panel_size,
            panel_top + panel_size + 16,
        ),
        radius=36,
        fill=(0, 0, 0, 90),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=18))
    card = Image.alpha_composite(card, shadow)
    draw = ImageDraw.Draw(card)

    draw.rounded_rectangle(
        (panel_left, panel_top, panel_left + panel_size, panel_top + panel_size),
        radius=36,
        fill=CREAM,
    )
    card.paste(qr_fitted, (panel_left + panel_padding, panel_top + panel_padding))

    caption_top = panel_top + panel_size + 54
    draw_tracked_text(
        draw,
        "SCAN FOR THE MENU",
        centre_x,
        caption_top,
        caption_font,
        WARM_WHITE,
        6,
    )
    hint = "Point your camera at the code"
    hint_width = draw.textlength(hint, font=hint_font)
    draw.text(
        (centre_x - hint_width / 2, caption_top + 52),
        hint,
        font=hint_font,
        fill=MUTED,
    )
    footer = "Fresh off the grill"
    footer_width = draw.textlength(footer, font=footer_font)
    draw.text(
        (centre_x - footer_width / 2, caption_top + 118),
        footer,
        font=footer_font,
        fill=GOLD,
    )

    return card.convert("RGB")


def main():
    qr_image, version, module_count = render_qr(MENU_URL, module_size=24)
    print_qr, _, _ = render_qr(MENU_URL, module_size=32)
    qr_path = OUTPUT_DIRECTORY / "kbs-grill-qr.png"
    print_qr.convert("RGB").save(qr_path, "PNG", dpi=(300, 300))

    card = render_card(qr_image)
    card_path = OUTPUT_DIRECTORY / "kbs-grill-qr-card.png"
    card.save(card_path, "PNG", dpi=(300, 300))
    card.save(OUTPUT_DIRECTORY / "kbs-grill-qr-card.pdf", "PDF", resolution=300)

    print(f"version={version} modules={module_count}")
    print(qr_path)
    print(card_path)


if __name__ == "__main__":
    main()
