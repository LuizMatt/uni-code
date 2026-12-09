from __future__ import annotations

import argparse
import sys
import tempfile
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BG_COLOR = (24, 24, 37)
BAR_COLOR = (36, 39, 58)
TEXT_COLOR = (205, 214, 244)
MUTED_COLOR = (147, 153, 178)
ACCENT_CMD = (137, 180, 250)
ACCENT_META = (166, 227, 161)
ACCENT_ERR = (243, 139, 168)

STATUS_COLORS = {
    "Passou": ((166, 227, 161), (24, 24, 37)),
    "Falhou": ((243, 139, 168), (24, 24, 37)),
    "Bloqueado": ((249, 226, 175), (24, 24, 37)),
}


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["C:/Windows/Fonts/consolab.ttf", "C:/Windows/Fonts/courbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/cour.ttf"]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _wrap_lines(raw_text: str, max_cols: int = 108, max_lines: int = 85) -> list[str]:
    wrapped: list[str] = []
    for raw_line in raw_text.replace("\r\n", "\n").splitlines():
        if not raw_line:
            wrapped.append("")
            continue
        chunks = textwrap.wrap(
            raw_line,
            width=max_cols,
            replace_whitespace=False,
            drop_whitespace=False,
            break_long_words=True,
            break_on_hyphens=False,
        )
        wrapped.extend(chunks or [""])
    if len(wrapped) > max_lines:
        omitted = len(wrapped) - max_lines
        wrapped = wrapped[: max_lines - 1] + [
            f"... [{omitted} linha(s) adicional(is) omitida(s) na imagem — ver arquivo .log completo]"
        ]
    return wrapped or ["(sem saída)"]


def render_log_to_png(
    log_path: Path,
    png_path: Path,
    *,
    title: str,
    status: str = "Passou",
) -> Path:
    raw = log_path.read_text(encoding="utf-8", errors="replace")
    lines = _wrap_lines(raw)

    font = _load_font(15, bold=False)
    font_bold = _load_font(15, bold=True)

    line_height = 22
    pad_x = 22
    pad_y = 18
    bar_h = 44

    # Measure width safely
    dummy = Image.new("RGB", (10, 10))
    draw_dummy = ImageDraw.Draw(dummy)
    max_text_w = max(
        (draw_dummy.textbbox((0, 0), line, font=font)[2] for line in lines),
        default=600,
    )
    title_w = draw_dummy.textbbox((0, 0), title, font=font_bold)[2] + 220

    img_w = max(920, min(1450, max(max_text_w + pad_x * 2, title_w)))
    img_h = bar_h + pad_y * 2 + len(lines) * line_height

    img = Image.new("RGB", (img_w, img_h), BG_COLOR)
    draw = ImageDraw.Draw(img)

    # Top terminal bar
    draw.rectangle([(0, 0), (img_w, bar_h)], fill=BAR_COLOR)
    for idx, color in enumerate(((243, 139, 168), (249, 226, 175), (166, 227, 161))):
        cx = 20 + idx * 20
        draw.ellipse([(cx - 6, 16), (cx + 6, 28)], fill=color)

    draw.text((82, 13), title, fill=TEXT_COLOR, font=font_bold)

    badge_bg, badge_fg = STATUS_COLORS.get(status, ((137, 180, 250), (24, 24, 37)))
    badge_text = f" {status.upper()} "
    bw = draw.textbbox((0, 0), badge_text, font=font_bold)[2] + 16
    bx0 = img_w - bw - 18
    draw.rounded_rectangle([(bx0, 10), (img_w - 18, 34)], radius=6, fill=badge_bg)
    draw.text((bx0 + 8, 13), badge_text, fill=badge_fg, font=font_bold)

    # Body
    y = bar_h + pad_y
    for line in lines:
        color = TEXT_COLOR
        if line.startswith("$ ") or line.startswith(">>> "):
            color = ACCENT_CMD
        elif line.startswith("==="):
            color = ACCENT_META
        elif any(tok in line for tok in ("Erro:", "ERROR", "FALHOU", "401", "500", "InsufficientPrivilege", "TimeoutError", "MemoryError")):
            color = ACCENT_ERR
        elif line.startswith("... ["):
            color = MUTED_COLOR
        draw.text((pad_x, y), line, fill=color, font=font)
        y += line_height

    png_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(png_path, format="PNG", optimize=True)
    return png_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Renderiza um .log real de QA em imagem PNG estilo terminal.")
    parser.add_argument("log_path", nargs="?", type=Path)
    parser.add_argument("png_path", nargs="?", type=Path)
    parser.add_argument("--title", default="UniCode QA Evidence")
    parser.add_argument("--status", default="Passou")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        with tempfile.TemporaryDirectory() as tmp:
            t_log = Path(tmp) / "sample.log"
            t_png = Path(tmp) / "sample.png"
            t_log.write_text(
                "=== CT-000 | 09/12/2026 15:40:00 BRT ===\n$ unicode status\nOK: self-test\n",
                encoding="utf-8",
            )
            out = render_log_to_png(t_log, t_png, title="CT-000 · Self-Test", status="Passou")
            size = out.stat().st_size
            assert size > 2000, f"PNG muito pequeno: {size}"
            print(f"SELF-TEST OK ({size} bytes)")
        return 0

    if not args.log_path or not args.png_path:
        parser.error("Informe log_path e png_path, ou use --self-test.")

    out = render_log_to_png(args.log_path, args.png_path, title=args.title, status=args.status)
    print(f"PNG gerado: {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
