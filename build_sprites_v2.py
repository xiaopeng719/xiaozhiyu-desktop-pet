# -*- coding: utf-8 -*-
"""
小只芋桌宠 v2.2 最终精修脚本（对齐两个 B 站官方 Live2D 视频形象）：
- 视频 1 (BV1DjMn6hE6y 生日甜美天使猫猫)
- 视频 2 (BV1CnB7BjETa 三周年冷酷枪女)
包含：彻底去光环补呆毛、去旧背翅并自动纵向修复被遮挡发丝、柔和微垂官方头侧天使羽翼、
鬓角后方金星/黑白粉心蝴蝶结、刘海发卡、官方冰蓝/白潮酷配色精修。
"""

import colorsys
import math
from collections import deque
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

from build_sprites import remove_background

BRAIN_DIR = Path(r"C:\Users\pemg\.gemini\antigravity\brain\616613f4-3ea2-4fcb-a745-92701b5b7807")
OUT_DIR = Path(r"d:\antigravity\新建文件夹\xiaozhiyu_pet\assets")
QA_PATH = BRAIN_DIR / "scratch" / "qa_preview_v2.png"

SOURCES = {
    "idle": BRAIN_DIR / "xiaozhiyu_chibi_idle_1795966694684.jpg",
    "milktea": BRAIN_DIR / "xiaozhiyu_chibi_milktea_1795966795202.jpg",
    "gunner": BRAIN_DIR / "xiaozhiyu_chibi_gunner_1795966802387.jpg",
    "reading": BRAIN_DIR / "xiaozhiyu_chibi_reading_1795966832630.jpg",
    "sleepy": BRAIN_DIR / "xiaozhiyu_chibi_sleepy_1795966845966.jpg",
    "grabbed": BRAIN_DIR / "xiaozhiyu_chibi_grabbed_1795966826564.jpg",
}

OUTLINE = (82, 43, 59, 255)
OUTLINE_SOFT = (122, 78, 96, 255)


def normalize_highres(rgba: Image.Image, target_size: int = 640, pad_bottom: int = 20) -> Image.Image:
    bbox = rgba.getbbox()
    if not bbox:
        return rgba.resize((target_size, target_size), Image.Resampling.LANCZOS)
    cropped = rgba.crop(bbox)
    cw, ch = cropped.size
    max_dim = target_size - 40
    scale = min(max_dim / cw, max_dim / ch)
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))
    resized = cropped.resize((nw, nh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (target_size, target_size), (0, 0, 0, 0))
    px = (target_size - nw) // 2
    py = target_size - pad_bottom - nh
    if py < 12:
        py = (target_size - nh) // 2
    canvas.paste(resized, (px, py), resized)
    return canvas


def detect_head_center_x(img: Image.Image) -> int:
    px = img.load()
    w, h = img.size
    xs = []
    for y in range(140, 220, 4):
        for x in range(120, w - 120, 4):
            r, g, b, a = px[x, y]
            if a > 180 and r > 200 and g > 140:
                xs.append(x)
    if not xs:
        return 320
    return int(round((min(xs) + max(xs)) / 2.0))


def remove_small_islands(img: Image.Image, min_pixels: int = 160):
    px = img.load()
    w, h = img.size
    visited = bytearray(w * h)

    for y in range(h):
        for x in range(w):
            idx = y * w + x
            if visited[idx] or px[x, y][3] == 0:
                continue
            comp = []
            q = deque([(x, y)])
            visited[idx] = 1
            while q:
                cx, cy = q.popleft()
                comp.append((cx, cy))
                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        nidx = ny * w + nx
                        if not visited[nidx] and px[nx, ny][3] > 0:
                            visited[nidx] = 1
                            q.append((nx, ny))
            if len(comp) < min_pixels:
                for cx, cy in comp:
                    px[cx, cy] = (0, 0, 0, 0)


def erase_halo_and_draw_ahoge(img: Image.Image, head_cx: int, is_sleepy: bool = False):
    """彻底清除头顶光环（包含底边细线）并绘制自然柔美的粉色呆毛"""
    px = img.load()
    w, h = img.size

    crown_y = 88 if is_sleepy else 77
    x1 = head_cx - 82
    x2 = head_cx + 84

    for y in range(0, crown_y + 2):
        for x in range(max(0, x1), min(w, x2)):
            # 保护两侧猫耳尖内沿
            if y > crown_y - 20 and (x < head_cx - 52 or x > head_cx + 56):
                continue
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            if y < crown_y - 2:
                px[x, y] = (0, 0, 0, 0)
            else:
                is_halo_yellow = (r > 185 and g > 170 and b < 195 and (r - b) > 15)
                if is_halo_yellow:
                    px[x, y] = (0, 0, 0, 0)

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    cx, cy = head_cx + 4, crown_y + 1

    def quad_bezier(p0, p1, p2, n=20):
        pts = []
        for i in range(n + 1):
            t = i / n
            u = 1.0 - t
            pts.append((
                u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1],
            ))
        return pts

    outer = quad_bezier((cx + 5, cy + 2), (cx + 28, cy - 36), (cx - 18, cy - 48), 22)
    inner = quad_bezier((cx - 18, cy - 48), (cx + 11, cy - 32), (cx - 6, cy + 2), 22)
    poly = outer + inner[1:]

    d.polygon(poly, fill=(255, 198, 214, 255))
    hi = quad_bezier((cx + 3, cy - 5), (cx + 20, cy - 32), (cx - 8, cy - 42), 14)
    hi_in = quad_bezier((cx - 8, cy - 42), (cx + 11, cy - 30), (cx - 1, cy - 5), 14)
    d.polygon(hi + hi_in[1:], fill=(255, 224, 234, 255))
    d.line(outer, fill=OUTLINE, width=4, joint="curve")
    d.line(inner, fill=OUTLINE, width=4, joint="curve")
    img.alpha_composite(ov)


def is_pink_hair_px(r: int, g: int, b: int, a: int) -> bool:
    return a > 180 and r > 175 and (r - g) >= 16 and g > 105


def erase_back_wings_and_heal_hair(img: Image.Image, name: str):
    """清除旧背后翅膀，并自动纵向修复被旧翅膀遮挡的粉色长发边缘，彻底消除缺口！"""
    px = img.load()
    w, h = img.size

    boxes = {
        "idle": [(128, 244, 240, 366), (408, 244, 512, 336)],
        "milktea": [(140, 244, 248, 370), (408, 244, 512, 360)],
        "gunner": [(130, 246, 242, 368), (400, 244, 500, 322)],
        "reading": [(128, 248, 240, 364), (416, 252, 512, 348)],
        "sleepy": [(126, 264, 246, 390)],
        "grabbed": [(120, 282, 234, 384), (412, 282, 520, 382)],
    }

    all_erased = set()

    for bx1, by1, bx2, by2 in boxes.get(name, []):
        visited = set()
        q = deque()
        for y in range(by1, by2):
            for x in range(bx1, bx2):
                r, g, b, a = px[x, y]
                if a == 0:
                    continue
                if r > 205 and g > 200 and b > 202 and (r - g) < 16:
                    if name == "grabbed" and y < 316 and (188 < x < 452):
                        continue
                    if name == "idle" and (404 < x < 462 and y > 268):
                        continue
                    visited.add((x, y))
                    q.append((x, y))

        while q:
            cx, cy = q.popleft()
            for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                if bx1 <= nx < bx2 and by1 <= ny < by2 and (nx, ny) not in visited:
                    r, g, b, a = px[nx, ny]
                    if a == 0:
                        continue
                    if r > 165 and g > 160 and b > 168 and (r - g) < 18 and (r - b) < 16:
                        if name == "idle" and (402 < nx < 462 and ny > 268):
                            continue
                        if name == "grabbed" and ny < 312 and (188 < nx < 452):
                            continue
                        visited.add((nx, ny))
                        q.append((nx, ny))

        to_erase = set(visited)
        frontier = list(visited)
        for _ in range(9):
            next_f = []
            for cx, cy in frontier:
                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if bx1 - 9 <= nx < bx2 + 9 and by1 - 9 <= ny < by2 + 9 and (nx, ny) not in to_erase:
                        r, g, b, a = px[nx, ny]
                        if a == 0:
                            continue
                        is_pink = is_pink_hair_px(r, g, b, a)
                        is_skin = (r > 218 and g > 188 and b < 200 and (r - b) > 18)
                        if not is_pink and not is_skin:
                            if name == "idle" and (402 < nx < 462 and ny > 266):
                                continue
                            if name == "gunner" and (nx > 400 and ny > 280):
                                continue
                            if name == "grabbed" and ny < 312 and (190 < nx < 450):
                                continue
                            to_erase.add((nx, ny))
                            next_f.append((nx, ny))
            frontier = next_f

        for x, y in to_erase:
            px[x, y] = (0, 0, 0, 0)
            all_erased.add((x, y))

    # 纵向发丝自动修复：若某列中被擦除的旧翅膀区间上下两端紧邻粉色长发，平滑插值连接发丝并补回外轮廓
    if not all_erased:
        return
    cols = {}
    for x, y in all_erased:
        cols.setdefault(x, []).append(y)

    healed = set()
    for x, ys in cols.items():
        y_min, y_max = min(ys), max(ys)
        # 查找该列紧邻上方与下方的粉色头发像素
        top_c = None
        bot_c = None
        for ty in range(y_min - 1, max(0, y_min - 28), -1):
            c = px[x, ty]
            if is_pink_hair_px(*c):
                top_c = c
                break
        for by in range(y_max + 1, min(h, y_max + 36)):
            c = px[x, by]
            if is_pink_hair_px(*c):
                bot_c = c
                break

        if top_c and bot_c and (y_max - y_min) <= 95:
            # 用纯正柔和粉发色过渡，避免采到旧翅膀边上的灰白杂色产生竖纹
            tr = int(top_c[0] * 0.35 + 255 * 0.65)
            tg = int(top_c[1] * 0.35 + 196 * 0.65)
            tb = int(top_c[2] * 0.35 + 212 * 0.65)
            br = int(bot_c[0] * 0.35 + 245 * 0.65)
            bg = int(bot_c[1] * 0.35 + 174 * 0.65)
            bb = int(bot_c[2] * 0.35 + 196 * 0.65)
            span = max(1, y_max - y_min + 2)
            for y in range(y_min, y_max + 1):
                if (x, y) in all_erased:
                    t = (y - y_min + 1) / span
                    r = int(tr * (1 - t) + br * t)
                    g = int(tg * (1 - t) + bg * t)
                    b = int(tb * (1 - t) + bb * t)
                    px[x, y] = (r, g, b, 255)
                    healed.add((x, y))

    # 给修复后暴露在最外侧的发丝边缘补上 4px 匹配的深紫棕外轮廓
    outline_pts = []
    for x, y in healed:
        touches_bg = False
        for dx, dy in ((-4, 0), (4, 0), (-3, 0), (3, 0), (-2, 0), (2, 0), (-1, 0), (1, 0)):
            nx = x + dx
            if 0 <= nx < w and px[nx, y][3] == 0:
                touches_bg = True
                break
        if touches_bg:
            outline_pts.append((x, y))
    for x, y in outline_pts:
        px[x, y] = OUTLINE


def draw_star(draw: ImageDraw.ImageDraw, cx: float, cy: float, r_out: float, r_in: float, fill, outline=None):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        r = r_out if i % 2 == 0 else r_in
        pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
    draw.polygon(pts, fill=fill, outline=outline)


def draw_heart(draw: ImageDraw.ImageDraw, cx: float, cy: float, size: float, fill, outline=None):
    pts = []
    for i in range(32):
        t = (i / 32.0) * math.tau
        hx = 16 * (math.sin(t) ** 3)
        hy = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx + hx * size / 16.0, cy + hy * size / 16.0))
    draw.polygon(pts, fill=fill, outline=outline)


def make_smooth_head_wing(flip_right: bool = False) -> Image.Image:
    """
    绘制与官方视频 step_8_shot_1.png / step_23_shot_1.png 完全一致的
    柔和向外微垂三瓣天使羽毛小翅膀！
    """
    sw, sh = 320, 260
    mask = Image.new("L", (sw, sh), 0)

    def add_feather(cx, cy, rx, ry, angle_deg):
        tmp = Image.new("L", (sw, sh), 0)
        td = ImageDraw.Draw(tmp)
        td.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=255)
        tmp = tmp.rotate(angle_deg, resample=Image.Resampling.BICUBIC, center=(cx, cy))
        mask.paste(255, (0, 0), tmp)

    # 向左下方轻盈舒展的三片圆润羽瓣（上缘平缓弧度，下缘三瓣软萌垂羽）
    add_feather(168, 92, 126, 36, 18)   # 顶层主羽：向外轻垂
    add_feather(162, 134, 100, 31, 30)  # 中层垂羽
    add_feather(192, 166, 74, 25, 42)   # 底层小圆羽
    add_feather(256, 86, 54, 42, 12)    # 根部衔接

    outer_mask = mask.filter(ImageFilter.MaxFilter(19))
    im = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    im.paste(OUTLINE, (0, 0), outer_mask)
    im.paste((255, 255, 255, 255), (0, 0), mask)

    # 羽翼下缘柔美冰蓝灰渐变阴影
    shade = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    sd.ellipse([60, 108, 290, 232], fill=(224, 233, 248, 255))
    shade_clipped = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    shade_clipped.paste(shade, (0, 0), mask)
    im.alpha_composite(shade_clipped)

    # 柔和羽瓣分层小弧线
    d = ImageDraw.Draw(im)
    d.arc([88, 96, 234, 152], 140, 195, fill=OUTLINE_SOFT, width=5)
    d.arc([124, 128, 248, 186], 130, 185, fill=OUTLINE_SOFT, width=5)

    out = im.resize((160, 130), Image.Resampling.LANCZOS)
    if flip_right:
        out = out.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return out


def make_side_bow(style: str = "angel", flip_right: bool = False) -> Image.Image:
    w, h = 112, 134
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    dark = (68, 54, 58, 255) if style == "angel" else (46, 42, 50, 255)
    mid = (92, 74, 78, 255) if style == "angel" else (70, 66, 76, 255)

    tail1 = [(72, 58), (44, 118), (58, 124), (80, 64)]
    tail2 = [(78, 56), (72, 114), (86, 112), (90, 56)]
    d.polygon(tail1, fill=dark)
    d.polygon(tail2, fill=mid)
    if style == "gunner":
        d.line([(50, 114), (75, 60)], fill=(255, 255, 255, 255), width=3)
        draw_heart(d, 58, 96, 8.0, fill=(255, 134, 174, 255), outline=OUTLINE)
    d.line(tail1 + [tail1[0]], fill=OUTLINE, width=4, joint="curve")
    d.line(tail2 + [tail2[0]], fill=OUTLINE, width=4, joint="curve")

    loop_top = [(74, 48), (34, 18), (16, 36), (30, 56), (70, 56)]
    loop_bot = [(74, 54), (24, 58), (20, 82), (48, 86), (74, 62)]
    d.polygon(loop_top, fill=dark)
    d.polygon(loop_bot, fill=mid)

    if style == "gunner":
        d.line([(26, 30), (64, 50)], fill=(252, 252, 255, 255), width=4)
        d.line([(24, 70), (64, 58)], fill=(252, 252, 255, 255), width=4)
    else:
        draw_star(d, 40, 42, 11, 5.0, fill=(255, 224, 112, 255), outline=OUTLINE)

    d.line(loop_top + [loop_top[0]], fill=OUTLINE, width=4, joint="curve")
    d.line(loop_bot + [loop_bot[0]], fill=OUTLINE, width=4, joint="curve")
    d.ellipse([66, 42, 86, 64], fill=dark, outline=OUTLINE, width=4)

    if flip_right:
        im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return im


def draw_mini_wing_clip(d: ImageDraw.ImageDraw, cx: int, cy: int, facing_left: bool = True):
    """绘制清晰精致的迷你小白天使翅膀发卡（带可爱羽瓣缺口）"""
    sgn = -1 if facing_left else 1
    pts = [
        (cx - sgn * 16, cy + 4),
        (cx - sgn * 8, cy - 8),
        (cx + sgn * 10, cy - 9),
        (cx + sgn * 18, cy - 2),
        (cx + sgn * 10, cy + 3),
        (cx + sgn * 14, cy + 8),
        (cx + sgn * 2, cy + 9),
        (cx - sgn * 8, cy + 10),
    ]
    d.polygon(pts, fill=(255, 255, 255, 255))
    d.line(pts + [pts[0]], fill=OUTLINE, width=3, joint="curve")
    d.line([(cx - sgn * 4, cy + 2), (cx + sgn * 8, cy + 1)], fill=OUTLINE_SOFT, width=2)


def draw_bangs_hairpins(img: Image.Image, head_cx: int, style: str = "angel", is_sleepy: bool = False):
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    dx = head_cx - 320
    dy = 12 if is_sleepy else 0

    if style == "angel":
        bar_l = [(248 + dx, 144 + dy), (274 + dx, 158 + dy), (270 + dx, 165 + dy), (244 + dx, 151 + dy)]
        d.polygon(bar_l, fill=(255, 255, 255, 255))
        d.line(bar_l + [bar_l[0]], fill=OUTLINE, width=3)
        draw_heart(d, 251 + dx, 146 + dy, 8.0, fill=(255, 130, 174, 255), outline=OUTLINE)
        draw_mini_wing_clip(d, 236 + dx, 176 + dy, facing_left=True)

        p1 = [(356 + dx, 162 + dy), (384 + dx, 132 + dy), (390 + dx, 138 + dy), (362 + dx, 168 + dy)]
        p2 = [(364 + dx, 166 + dy), (396 + dx, 144 + dy), (400 + dx, 151 + dy), (368 + dx, 173 + dy)]
        d.polygon(p2, fill=(220, 206, 255, 255))
        d.line(p2 + [p2[0]], fill=OUTLINE, width=3)
        d.polygon(p1, fill=(255, 174, 208, 255))
        d.line(p1 + [p1[0]], fill=OUTLINE, width=3)
    else:
        p1 = [(230 + dx, 150), (266 + dx, 160), (264 + dx, 168), (228 + dx, 158)]
        p2 = [(234 + dx, 164), (266 + dx, 146), (270 + dx, 153), (238 + dx, 171)]
        d.polygon(p2, fill=(255, 136, 182, 255))
        d.line(p2 + [p2[0]], fill=OUTLINE, width=3)
        d.polygon(p1, fill=(255, 168, 204, 255))
        d.line(p1 + [p1[0]], fill=OUTLINE, width=3)
        draw_mini_wing_clip(d, 374 + dx, 166, facing_left=False)

    img.alpha_composite(ov)


def recolor_angel_outfit_to_iceblue(img: Image.Image, name: str, head_cx: int):
    px = img.load()
    w, h = img.size
    dx = head_cx - 320

    for y in range(286, h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            if y > 430 and x < 252 + dx:
                continue
            if name == "milktea" and (x < 260 + dx and y > 360):
                continue
            if name == "milktea" and (306 + dx <= x <= 394 + dx and 288 <= y <= 422):
                continue
            if name == "sleepy" and (x > 314 + dx and y < 448):
                continue
            if name == "reading" and (252 + dx <= x <= 442 + dx and 292 <= y <= 454):
                continue

            h_val, s_val, v_val = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            deg = h_val * 360.0

            if 240 <= deg <= 308 and s_val > 0.11 and v_val > 0.44:
                nr, ng, nb = colorsys.hsv_to_rgb(212 / 360.0, min(0.42, s_val * 1.05), min(1.0, v_val * 1.03))
                px[x, y] = (int(nr * 255), int(ng * 255), int(nb * 255), a)
                continue

            in_collar = (296 <= y <= 338 and (284 + dx) <= x <= (358 + dx))
            in_hem = (426 <= y <= 466 and (254 + dx) <= x <= (394 + dx))
            in_shoes = (y >= 532 and (244 + dx) <= x <= (464 + dx))

            if (in_collar or in_hem or in_shoes) and ((deg >= 316 or deg <= 8) and s_val > 0.14 and v_val > 0.48):
                if in_collar and r > 236 and g > 202 and b < 205 and (g - b) > 10:
                    continue
                target_s = min(0.36, s_val * 0.90)
                nr, ng, nb = colorsys.hsv_to_rgb(211 / 360.0, target_s, min(1.0, v_val * 1.02))
                px[x, y] = (int(nr * 255), int(ng * 255), int(nb * 255), a)


def add_angel_outfit_details(img: Image.Image, name: str, head_cx: int):
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    ice_blue = (164, 204, 248, 255)
    ice_dark = (126, 172, 232, 255)
    dx = head_cx - 320

    if name in ("idle", "milktea", "reading", "grabbed"):
        gx = 296 + dx
        gy = 478
        if name == "grabbed":
            gx, gy = 304 + dx, 478
        d.rounded_rectangle([gx - 22, gy - 5, gx + 22, gy + 5], radius=4, fill=(255, 255, 255, 255), outline=OUTLINE, width=3)
        d.line([(gx - 18, gy), (gx + 18, gy)], fill=ice_blue, width=3)
        d.polygon([(gx, gy), (gx - 11, gy - 6), (gx - 11, gy + 6)], fill=ice_blue, outline=OUTLINE)
        d.polygon([(gx, gy), (gx + 11, gy - 6), (gx + 11, gy + 6)], fill=ice_blue, outline=OUTLINE)
        d.ellipse([gx - 4, gy - 4, gx + 4, gy + 4], fill=ice_dark, outline=OUTLINE, width=2)

    if name in ("idle", "grabbed"):
        lx = 278 + dx
        for iy in (388, 405, 422):
            d.line([(lx - 6, iy - 5), (lx + 6, iy + 5)], fill=OUTLINE_SOFT, width=3)
            d.line([(lx + 6, iy - 5), (lx - 6, iy + 5)], fill=OUTLINE_SOFT, width=3)

    img.alpha_composite(ov)


def restyle_gunner_to_video2(img: Image.Image, head_cx: int):
    px = img.load()
    w, h = img.size
    dx = head_cx - 320

    for y in range(282, 540):
        for x in range(214 + dx, 448 + dx):
            if not (0 <= x < w):
                continue
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            lum = (r + g + b) / 3.0
            sat = max(r, g, b) - min(r, g, b)

            if 286 <= y <= 410 and (220 + dx) <= x <= (440 + dx):
                in_inner_black_top = ((298 + dx) <= x <= (346 + dx) and 286 <= y <= 354)
                in_cuff = ((240 + dx) <= x <= (290 + dx) and 350 <= y <= 394) or ((388 + dx) <= x <= (440 + dx) and 338 <= y <= 388)
                if not in_inner_black_top and not in_cuff and 58 <= lum <= 118 and sat <= 24:
                    v = int(min(254, 212 + (lum - 58) * 0.72))
                    px[x, y] = (v, min(254, v - 2), min(255, v + 3), a)
                continue

            if 412 <= y <= 476 and (252 + dx) <= x <= (406 + dx):
                if 58 <= lum <= 122 and sat <= 24:
                    nr = int(min(255, lum * 0.85 + 22))
                    ng = int(min(255, lum * 1.05 + 36))
                    nb = int(min(255, lum * 1.38 + 64))
                    px[x, y] = (nr, ng, nb, a)
                continue

            if 486 <= y <= 534 and (260 + dx) <= x <= (394 + dx):
                if 58 <= lum <= 135 and sat <= 26:
                    if 488 <= y <= 496 or 502 <= y <= 507:
                        px[x, y] = (54, 50, 58, a)
                    else:
                        v = int(min(254, 224 + (lum - 58) * 0.42))
                        px[x, y] = (v, v, min(255, v + 3), a)

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    # 黑色颈环 + 银环小粉心
    d.rounded_rectangle([302 + dx, 286, 350 + dx, 298], radius=4, fill=(44, 40, 48, 255), outline=OUTLINE, width=2)
    d.ellipse([322 + dx, 289, 330 + dx, 296], outline=(230, 232, 240, 255), width=2)
    draw_heart(d, 326 + dx, 306, 7.5, fill=(255, 134, 178, 255), outline=OUTLINE)

    # 尾巴黑色皮带环
    d.polygon([(190 + dx, 482), (210 + dx, 496), (202 + dx, 508), (182 + dx, 494)], fill=(46, 42, 50, 255), outline=OUTLINE)
    d.rectangle([192 + dx, 490, 200 + dx, 498], fill=(225, 228, 236, 255))

    # 右侧细粉色麻花辫（自然垂至肩侧，不压过步枪）
    bx = 414 + dx
    for i in range(4):
        by = 232 + i * 14
        d.ellipse([bx - 6, by - 6, bx + 6, by + 8], fill=(255, 198, 214, 255), outline=OUTLINE, width=3)
    d.rounded_rectangle([bx - 5, 282, bx + 5, 288], radius=2, fill=(52, 46, 56, 255), outline=OUTLINE, width=2)

    img.alpha_composite(ov)


def add_head_wings_and_bows(img: Image.Image, head_cx: int, style: str = "angel", is_sleepy: bool = False):
    w, h = img.size
    dx = head_cx - 320
    dy = 14 if is_sleepy else 0

    wing_l = make_smooth_head_wing(flip_right=False)
    wing_r = make_smooth_head_wing(flip_right=True)
    bow_l = make_side_bow(style=style, flip_right=False)
    bow_r = make_side_bow(style=style, flip_right=True)

    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    layer.alpha_composite(wing_l, (82 + dx, 146 + dy))
    layer.alpha_composite(wing_r, (398 + dx, 146 + dy))
    layer.alpha_composite(bow_l, (148 + dx, 144 + dy))
    layer.alpha_composite(bow_r, (380 + dx, 144 + dy))
    layer.alpha_composite(img)
    return layer


def finalize_to_320(img640: Image.Image) -> Image.Image:
    out = img640.resize((320, 320), Image.Resampling.LANCZOS)
    px = out.load()
    for y in range(320):
        for x in range(320):
            r, g, b, a = px[x, y]
            if a < 115:
                px[x, y] = (0, 0, 0, 0)
            elif a < 245:
                lum = (r + g + b) / 3.0
                if lum > 200 and (max(r, g, b) - min(r, g, b)) < 32:
                    px[x, y] = (0, 0, 0, 0)
                else:
                    px[x, y] = (r, g, b, 255)
    return out


def process_one(name: str, src_path: Path) -> Image.Image:
    raw = Image.open(src_path)
    cutout = remove_background(raw)
    img640 = normalize_highres(cutout, target_size=640, pad_bottom=20)
    head_cx = detect_head_center_x(img640)

    is_sleepy = (name == "sleepy")
    style = "gunner" if name == "gunner" else "angel"

    erase_halo_and_draw_ahoge(img640, head_cx=head_cx, is_sleepy=is_sleepy)
    erase_back_wings_and_heal_hair(img640, name)
    remove_small_islands(img640, min_pixels=280)

    if style == "angel":
        recolor_angel_outfit_to_iceblue(img640, name, head_cx=head_cx)
        add_angel_outfit_details(img640, name, head_cx=head_cx)
    else:
        restyle_gunner_to_video2(img640, head_cx=head_cx)

    img640 = add_head_wings_and_bows(img640, head_cx=head_cx, style=style, is_sleepy=is_sleepy)
    draw_bangs_hairpins(img640, head_cx=head_cx, style=style, is_sleepy=is_sleepy)

    return finalize_to_320(img640)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    QA_PATH.parent.mkdir(parents=True, exist_ok=True)

    processed = {}
    for name, src in SOURCES.items():
        print(f"Building v2.2 final sprite: {name} ...")
        sp = process_one(name, src)
        sp.save(OUT_DIR / f"{name}.png", "PNG")
        processed[name] = sp

    cols, rows, cell = 3, 2, 320
    qa = Image.new("RGBA", (cols * cell, rows * cell), (35, 38, 52, 255))
    draw = ImageDraw.Draw(qa)
    sq = 16
    for y in range(0, qa.height, sq):
        for x in range(0, qa.width, sq):
            if ((x // sq) + (y // sq)) % 2 == 0:
                draw.rectangle([x, y, x + sq - 1, y + sq - 1], fill=(48, 52, 70, 255))

    order = ["idle", "milktea", "gunner", "reading", "sleepy", "grabbed"]
    for idx, name in enumerate(order):
        r, c = divmod(idx, cols)
        qa.alpha_composite(processed[name], (c * cell, r * cell))
        draw.text((c * cell + 12, r * cell + 8), f"{name} (v2.2)", fill=(255, 220, 235, 255))

    qa.convert("RGB").save(QA_PATH, "PNG")
    print(f"Done! Final QA saved to {QA_PATH}")


if __name__ == "__main__":
    main()
