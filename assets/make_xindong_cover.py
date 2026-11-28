#!/usr/bin/env python3
"""Cover: 心动 A Heartflutter — LOOP-series cool-dark triptych cover.

Design template: assets/make_zhumeng_cover.py (LOOP cool-dark structure:
kicker + serif CN title + EN accent title + rule + tagline + sparkle +
sub-tag/heart + 2 triptych dividers over a 560px feathered hero panel +
play button + vignette). Adapted for 心动:
  * hero frame = t=0.3 of the seg2 source video (face fully visible, eyes
    ~30% height; the t=1.55 frame of this clip crops the head),
  * source is 1280x720 (seg1 was 1920x1080), so the content strip is
    proportional: seg1 center third 640x1080 -> 426x720 at x=426..852
    (actual black-bar boundary of this source is x=404..875, so the
    426px strip stays fully inside the content, no black bars),
  * kicker/tagline/sub-tag copy in the 倾慕-style "X · Y" couplet.

Renders the cover at 1280x720 and the same design at 1920x1080 for the
2s title card, so the card is identical to the cover.
"""
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance
import numpy as np
import math

ASSETS = "/workspaces/hermes/assets"
NAME = "seg2_source_esrgan2x"
HERO_FRAME = "/tmp/xindong_hero_0_2x.png"  # 2x source t=0
COVER_OUT = f"{ASSETS}/cover_{NAME}.png"
TITLE_STILL = "/tmp/xindong_title_card_1080.png"  # same design, 1920x1080

SANS_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
SERIF_BOLD = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"

# ---- cool-dark palette (LOOP style, like make_zhumeng_cover) ----
DARK   = (12, 14, 18)
MID    = (42, 44, 52)
ACCENT = (249, 115, 22)   # 0xF97316 orange, series' EN-title orange
SOFT   = (230, 235, 240)
WHITE  = (255, 255, 255)

CN_TITLE = "心动"
EN_TITLE = "A HEARTFLUTTER"
KICKER   = "LOVE · FIRST FLUTTER"
TAGLINE  = "怦然心动 · 一眼万年"
SUBTAG   = "for the heartbeat"

# content strip of the 1280x720 vertical source video (matches the triptych
# crop: 640/1920 center third from seg1, scaled 2/3 -> 426 wide at x=426)
STRIP_BOX = (852, 0, 1704, 1440)


def font(p, s):
    return ImageFont.truetype(p, int(round(s)))


def cover_crop_offset(img, tw, th, yoff=0.0):
    iw, ih = img.size
    scale = max(tw / iw, th / ih)
    nw, nh = int(iw * scale), int(ih * scale)
    img = img.resize((nw, nh), Image.LANCZOS)
    left = (nw - tw) // 2
    top = int((nh - th) * (0.5 + yoff))
    top = max(0, min(nh - th, top))
    return img.crop((left, top, left + tw, top + th))


def render(W, H):
    s = W / 1280  # uniform scale factor (720 and 1080 are both 16:9)

    frame = Image.open(HERO_FRAME).convert("RGB").crop(STRIP_BOX)
    hero_src = ImageEnhance.Contrast(frame).enhance(1.05)
    hero_src = ImageEnhance.Color(hero_src).enhance(1.10)

    # ---- dark gradient base ----
    base = Image.new("RGB", (W, H), DARK)
    bd = ImageDraw.Draw(base)
    for y in range(H):
        t = y / H
        col = (int(DARK[0] + (MID[0]-DARK[0]) * t),
               int(DARK[1] + (MID[1]-DARK[1]) * t),
               int(DARK[2] + (MID[2]-DARK[2]) * t))
        bd.line([(0, y), (W, y)], fill=col)
    canvas = base

    # ---- RIGHT hero panel: fixed 560px panel, cover-filled, feathered left edge ----
    hero_w = int(560 * s)
    hero_x = W - hero_w
    hero = cover_crop_offset(hero_src, hero_w, H, yoff=-0.02)
    left_f = int(120 * s)
    xs = np.arange(hero_w)
    ax = np.clip(xs / left_f, 0, 1)
    alpha = np.tile((ax * 255).astype("uint8"), (H, 1))
    mask = Image.fromarray(alpha, "L")
    canvas.paste(hero.convert("RGBA"), (hero_x, 0), mask)

    draw = ImageDraw.Draw(canvas, "RGBA")

    # ---- top kicker ----
    kick_font = font(SANS_BOLD, 30 * s)
    draw.rounded_rectangle([70*s, 88*s, 104*s, 126*s], radius=int(8*s), fill=ACCENT)
    draw.text((118*s, 88*s), KICKER, font=kick_font, fill=SOFT)

    # ---- big CN title (serif) + EN title in accent orange, auto-fit to panel ----
    title_font = font(SERIF_BOLD, 190 * s)
    draw.text((62*s, 148*s), CN_TITLE, font=title_font, fill=WHITE)

    en_size = 78 * s
    max_w = hero_x - int(68*s) - int(40*s)
    en_font = font(SANS_BOLD, en_size)
    while True:
        bb = draw.textbbox((0, 0), EN_TITLE, font=en_font)
        if bb[2] - bb[0] <= max_w or en_size <= 40 * s:
            break
        en_size -= 2 * s
        en_font = font(SANS_BOLD, en_size)
    draw.text((68*s, 392*s), EN_TITLE, font=en_font, fill=ACCENT)

    # ---- rule + tagline + sparkles ----
    draw.line([(70*s, 496*s), (520*s, 496*s)], fill=WHITE + (90,), width=int(3*s))
    tag_font = font(SANS_BOLD, 38 * s)
    draw.text((68*s, 516*s), TAGLINE, font=tag_font, fill=SOFT)
    for sx, sy, ss in [(480, 180, 18), (520, 300, 14)]:
        sx, sy, ss = sx*s, sy*s, ss*s
        draw.line([(sx-ss, sy), (sx+ss, sy)], fill=ACCENT, width=int(6*s))
        draw.line([(sx, sy-ss), (sx, sy+ss)], fill=ACCENT, width=int(6*s))

    # ---- sub-tag + small heart ----
    def heart(cx, cy, sc, col):
        pts = []
        for i in range(315):
            t = i * 0.02
            x = 16 * math.sin(t) ** 3
            y = 13*math.cos(t) - 5*math.cos(2*t) - 2*math.cos(3*t) - math.cos(4*t)
            pts.append((cx + x*sc, cy - y*sc))
        draw.polygon(pts, fill=col)

    tag2_font = font(SANS_BOLD, 30 * s)
    draw.text((68*s, 570*s), SUBTAG, font=tag2_font, fill=SOFT)
    tb = draw.textbbox((0, 0), SUBTAG, font=tag2_font)
    # heart: small (1.6), centered on the sub-tag line, sits next to the
    # English sub-tag without touching the CN tagline above
    heart(68*s + (tb[2]-tb[0]) + 30*s, 593*s, 1.6*s, ACCENT)

    # ---- triptych motif: 2 dividers => 3 equal panels over the hero ----
    for k in range(1, 3):
        lx = hero_x + hero_w * k // 3
        draw.line([(lx, 0), (lx, H)], fill=(16, 18, 24, 130), width=int(8*s))   # dark halo
        draw.line([(lx, 0), (lx, H)], fill=(255, 255, 255, 235), width=int(3*s))  # bright core

    # ---- play button, centered on the photo panel, low (72%) so it sits on
    # the torso and never covers the face (eyes are ~30% height) ----
    pcx, pcy, pr = hero_x + hero_w // 2, int(H * 0.72), int(56 * s)
    draw.ellipse([pcx-pr-4*s, pcy-pr-4*s, pcx+pr+4*s, pcy+pr+4*s], fill=(10, 12, 16, 130))
    draw.ellipse([pcx-pr, pcy-pr, pcx+pr, pcy+pr], fill=(255, 255, 255, 235))
    tri = [(pcx-18*s, pcy-27*s), (pcx-18*s, pcy+27*s), (pcx+30*s, pcy)]
    draw.polygon(tri, fill=ACCENT)

    # ---- subtle vignette ----
    vig = Image.new("L", (W, H), 0)
    vd = ImageDraw.Draw(vig)
    vd.ellipse([-200*s, -160*s, W+200*s, H+160*s], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(int(170*s)))
    dark = Image.new("RGB", (W, H), (10, 12, 16))
    canvas = Image.composite(canvas, dark, vig)
    return canvas


def main():
    cover = render(1280, 720)
    cover.save(COVER_OUT, "PNG")
    print("saved cover:", COVER_OUT, cover.size)

    title_still = render(1920, 1080)
    title_still.save(TITLE_STILL, "PNG")
    print("saved title still:", TITLE_STILL, title_still.size)


if __name__ == "__main__":
    main()
