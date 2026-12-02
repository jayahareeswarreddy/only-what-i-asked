"""Tiny terminal-style GIF renderer (Pillow). Dev-only helper for README demos.

A script is a list of steps:
  ("type", text, style)   - typed out character by character
  ("out", text)           - printed instantly; lines are coloured by their content
  ("pause", seconds)
"""
import re
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, PAD, LINE, SIZE, ROWS = 1080, 22, 23, 16, 26
BG, FG, DIM = (13, 17, 23), (201, 209, 217), (125, 133, 144)
COLORS = {"prompt": (126, 231, 135), "cmd": (230, 237, 243), "err": (255, 123, 114),
          "warn": (227, 179, 65), "ok": (126, 231, 135), "head": (121, 192, 255), "dim": DIM, "fg": FG, "say": (230, 237, 243)}
FONT_DIR = Path("C:/Windows/Fonts")


def _font(bold=False):
    for name in (("consolab.ttf" if bold else "consola.ttf"), "DejaVuSansMono.ttf", "Menlo.ttc"):
        try:
            return ImageFont.truetype(str(FONT_DIR / name) if (FONT_DIR / name).exists() else name, SIZE)
        except OSError:
            continue
    return ImageFont.load_default()


FONT, BOLD = _font(), _font(True)


def style_for(line):
    s = line.strip()
    if s.startswith("ERROR"):
        return "err"
    if s.startswith("WARN"):
        return "warn"
    if re.match(r"^\d+ passed", s):
        return "ok"
    if re.match(r"^\d+ errors?, \d+ warnings?", s):
        return "err" if not s.startswith("0 errors") else "ok"
    if s.startswith(("only-what-i-asked", "Handoff", "## ")):
        return "head"
    if s.startswith(("#", "//")) or s.startswith("("):
        return "dim"
    return "fg"


def _frame(lines, title, cursor=False):
    h = PAD * 2 + 34 + LINE * ROWS
    img = Image.new("RGB", (W, h), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 34], fill=(22, 27, 34))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([16 + i * 22, 11, 28 + i * 22, 23], fill=c)
    d.text((W // 2, 17), title, fill=DIM, font=FONT, anchor="mm")
    y = 34 + PAD
    for parts in lines[-ROWS:]:
        x = PAD
        for text, st in parts:
            font = BOLD if st in ("cmd", "say", "head", "err") else FONT
            d.text((x, y), text, fill=COLORS[st], font=font)
            x += d.textlength(text, font=font)
        y += LINE
    if cursor:
        d.rectangle([x + 2, y - LINE + 4, x + 11, y - 3], fill=FG)
    return img


def render(script, out, title, type_ms=28, chunk=2):
    frames, durations, lines = [], [], []

    def snap(ms, cursor=False):
        frames.append(_frame(lines, title, cursor))
        durations.append(ms)

    for step in script:
        kind = step[0]
        if kind == "type":
            text, st = step[1], step[2]
            lines.append([("$ ", "prompt") if st == "cmd" else ("you> ", "prompt"), ("", st)])
            for i in range(0, len(text), chunk):
                lines[-1][1] = (text[: i + chunk], st)
                snap(type_ms, cursor=True)
            snap(350)
        elif kind == "out":
            for ln in step[1].rstrip("\n").split("\n"):
                st = style_for(ln)
                for i, part in enumerate(textwrap.wrap(ln, 112, subsequent_indent="   ") or [""]):
                    lines.append([(part, st)])
                snap(70)
        elif kind == "pause":
            snap(int(step[1] * 1000))
    pal = [f.convert("P", palette=Image.ADAPTIVE, colors=64) for f in frames]
    pal[0].save(out, save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True)
    return len(frames)
