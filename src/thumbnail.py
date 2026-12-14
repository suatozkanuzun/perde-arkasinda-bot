import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_PATH = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
  if os.path.exists(FONT_PATH):
    return ImageFont.truetype(FONT_PATH, size=size)
  return ImageFont.load_default()


def create_thumbnail(
    output_path: str,
    hook_text: str,
    company_name: str,
    bg_image_path: str | None = None,
    width: int = 1280,
    height: int = 720,
) -> str:
  """1280x720 boyutunda PERDE ARKASI marka kimliğine uygun kapak görseli üretir."""
  os.makedirs(os.path.dirname(output_path), exist_ok=True)

  # Temel koyu lacivert-siyah tuval
  canvas = Image.new("RGBA", (width, height), (10, 13, 18, 255))

  if bg_image_path and os.path.exists(bg_image_path):
    try:
      with Image.open(bg_image_path) as raw:
        bg = raw.convert("RGBA")
        # Oranı koruyarak 1280x720'ye doldur
        scale = max(width / bg.width, height / bg.height)
        nw = int(round(bg.width * scale))
        nh = int(round(bg.height * scale))
        bg = bg.resize((nw, nh), Image.Resampling.LANCZOS)
        left = max(0, (nw - width) // 2)
        top = max(0, (nh - height) // 2)
        bg = bg.crop((left, top, left + width, top + height))
        bg = bg.filter(ImageFilter.GaussianBlur(radius=1.5))
        canvas = Image.alpha_composite(canvas, bg)
    except Exception:
      pass

  # Sinematik karartma ve koyu lacivert degrade katmanı
  overlay = Image.new("RGBA", (width, height), (16, 26, 46, 155))
  canvas = Image.alpha_composite(canvas, overlay)

  draw = ImageDraw.Draw(canvas)

  # Sol alt ve üst çerçeve vurguları (altın sarısı + beyaz/koyu tonlar)
  draw.rectangle([32, 32, width - 32, height - 32], outline=(229, 184, 75, 190), width=3)

  badge_font = _load_font(24)
  hook_font = _load_font(86)
  sub_font = _load_font(32)

  # Üst marka rozeti
  draw.rectangle([72, 72, 340, 122], fill=(10, 13, 18, 220), outline=(229, 184, 75, 255), width=2)
  draw.text((92, 82), "PERDE ARKASI", font=badge_font, fill=(229, 184, 75, 255))

  # Altın ayırıcı çizgi
  draw.rectangle([72, 250, 210, 258], fill=(229, 184, 75, 255))

  # 2-4 kelimelik çarpıcı kapak metni
  clean_hook = (hook_text or "BÜYÜK ÇÖKÜŞ").strip().upper()
  words = clean_hook.split()
  lines: list[str] = []
  cur = ""
  for w in words:
    test = f"{cur} {w}".strip()
    bbox = draw.textbbox((0, 0), test, font=hook_font)
    if (bbox[2] - bbox[0]) <= (width - 144):
      cur = test
    else:
      if cur:
        lines.append(cur)
      cur = w
  if cur:
    lines.append(cur)

  y_cursor = 285
  for line in lines[:2]:
    # Okunabilirlik için gölge katmanı
    draw.text((75, y_cursor + 4), line, font=hook_font, fill=(0, 0, 0, 220))
    draw.text((72, y_cursor), line, font=hook_font, fill=(245, 247, 250, 255))
    y_cursor += 102

  # Alt şirket etiketi
  company_label = (company_name or "").upper()
  draw.text((72, height - 112), company_label, font=sub_font, fill=(229, 184, 75, 245))

  final_img = canvas.convert("RGB")
  final_img.save(output_path, format="JPEG", quality=92)
  return output_path
