# -*- coding: utf-8 -*-
"""
「小只芋桌宠」1920x1080 30fps 软萌二次元宣传 PV 渲染脚本
输出：xiaozhiyu_pet/小只芋桌宠_宣传PV_1080p.mp4
"""

import math
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

APP_DIR = Path(r"d:\antigravity\新建文件夹\xiaozhiyu_pet")
ASSETS_DIR = APP_DIR / "assets"
PROMO_DIR = APP_DIR / "promo_video"
BGM_PATH = PROMO_DIR / "promo_bgm.wav"
OUT_MP4 = APP_DIR / "小只芋桌宠_宣传PV_1080p.mp4"

W, H = 1920, 1080
FPS = 30
DURATION = 40.0
TOTAL_FRAMES = int(FPS * DURATION)

# 颜色体系（樱花粉 × 奶白 × 冰蓝 × 深紫棕文字）
PLUM = (74, 37, 53)
PLUM_SOFT = (128, 78, 98)
PINK = (242, 114, 155)
PINK_DEEP = (217, 68, 118)
PINK_LIGHT = (255, 224, 236)
ICE_BLUE = (138, 188, 246)
ICE_SOFT = (232, 243, 255)
GOLD = (245, 188, 66)
LIVE_RED = (255, 62, 102)
WHITE = (255, 255, 255)

# 字体路径
FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
FONT_REG = r"C:\Windows\Fonts\msyh.ttc"
FONT_CUTE = r"C:\Windows\Fonts\SIMYOU.TTF"

_FONT_CACHE: Dict[Tuple[str, int], ImageFont.FreeTypeFont] = {}


def get_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    key = (path, size)
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = ImageFont.truetype(path, size)
    return _FONT_CACHE[key]


# ==================== 缓动函数 ====================

def clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def ease_out_cubic(x: float) -> float:
    x = clamp01(x)
    return 1.0 - (1.0 - x) ** 3


def ease_out_back(x: float, overshoot: float = 1.55) -> float:
    x = clamp01(x)
    c3 = overshoot + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + overshoot * ((x - 1.0) ** 2)


def ease_in_out(x: float) -> float:
    x = clamp01(x)
    return 0.5 - 0.5 * math.cos(math.pi * x)


# ==================== 预生成背景与基础矢量图形 ====================

def make_gradient_bg(top_rgb, mid_rgb, bot_rgb, dots: bool = True) -> Image.Image:
    y = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
    t = np.clip(y * 0.82 + x * 0.18, 0.0, 1.0)

    c0 = np.array(top_rgb, dtype=np.float32)
    c1 = np.array(mid_rgb, dtype=np.float32)
    c2 = np.array(bot_rgb, dtype=np.float32)

    low = np.clip(t * 2.0, 0.0, 1.0)[..., None]
    high = np.clip((t - 0.5) * 2.0, 0.0, 1.0)[..., None]
    img = np.where(t[..., None] < 0.5, c0 * (1 - low) + c1 * low, c1 * (1 - high) + c2 * high)
    bg = Image.fromarray(img.astype(np.uint8), "RGB")

    if dots:
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        # 柔和二次元波点底纹
        for gy in range(28, H, 56):
            for gx in range(28, W, 56):
                d.ellipse([gx - 3, gy - 3, gx + 3, gy + 3], fill=(255, 255, 255, 78))
        # 柔和光晕大圆
        d.ellipse([-140, -140, 560, 560], fill=(255, 255, 255, 58))
        d.ellipse([W - 480, H - 460, W + 160, H + 180], fill=(255, 255, 255, 52))
        bg = Image.alpha_composite(bg.convert("RGBA"), ov).convert("RGB")
    return bg


def make_desktop_bg() -> Image.Image:
    """制作高颜值粉蓝渐变 Windows 11 模拟桌面背景（带底部毛玻璃任务栏）"""
    bg = make_gradient_bg((234, 242, 255), (255, 236, 246), (222, 236, 255), dots=False).convert("RGBA")
    d = ImageDraw.Draw(bg)
    # 柔和壁纸光斑
    d.ellipse([180, 120, 860, 800], fill=(255, 214, 232, 95))
    d.ellipse([1050, 180, 1780, 910], fill=(196, 224, 255, 95))
    # 左侧装饰桌面快捷图标（干净拟物风）
    for idx, (col, lbl) in enumerate([
        ((130, 184, 248), "我的电脑"),
        ((246, 134, 172), "哔哩哔哩"),
        ((148, 212, 186), "无畏契约"),
        ((252, 198, 118), "小只芋桌宠"),
    ]):
        iy = 72 + idx * 124
        d.rounded_rectangle([54, iy, 120, iy + 66], radius=16, fill=(255, 255, 255, 210), outline=(230, 200, 216, 200), width=2)
        d.rounded_rectangle([68, iy + 14, 106, iy + 52], radius=10, fill=col + (255,))
        d.text((87, iy + 78), lbl, font=get_font(FONT_REG, 17), fill=PLUM, anchor="mt")

    # 底部 Win11 磨砂任务栏
    d.rectangle([0, 996, W, H], fill=(255, 249, 252, 235))
    d.line([(0, 996), (W, 996)], fill=(235, 204, 220, 255), width=2)
    # 任务栏居中图标组
    cx = W // 2
    for i, col in enumerate([(106, 176, 252), (242, 114, 155), (255, 192, 106), (138, 206, 172), (186, 156, 245)]):
        ix = cx - 150 + i * 68
        d.rounded_rectangle([ix, 1014, ix + 48, 1062], radius=12, fill=col + (255,))
    # 右下角时间与托盘
    d.text((W - 110, 1024), "10:00", font=get_font(FONT_BOLD, 20), fill=PLUM, anchor="mm")
    d.text((W - 110, 1052), "2026/12/01", font=get_font(FONT_REG, 15), fill=PLUM_SOFT, anchor="mm")
    return bg.convert("RGB")


def draw_heart(d: ImageDraw.ImageDraw, cx: float, cy: float, size: float, fill, outline=None):
    pts = []
    for i in range(24):
        t = (i / 24.0) * math.tau
        hx = 16 * (math.sin(t) ** 3)
        hy = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx + hx * size / 16.0, cy + hy * size / 16.0))
    d.polygon(pts, fill=fill, outline=outline)


def draw_sparkle(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, fill):
    ri = r * 0.28
    pts = [
        (cx, cy - r), (cx + ri, cy - ri),
        (cx + r, cy), (cx + ri, cy + ri),
        (cx, cy + r), (cx - ri, cy + ri),
        (cx - r, cy), (cx - ri, cy - ri),
    ]
    d.polygon(pts, fill=fill)


def draw_petal(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, angle: float, fill):
    pts = []
    for ax, ay in [(0, -r), (r * 0.65, -r * 0.3), (r * 0.45, r * 0.65), (0, r), (-r * 0.45, r * 0.65), (-r * 0.65, -r * 0.3)]:
        rx = ax * math.cos(angle) - ay * math.sin(angle)
        ry = ax * math.sin(angle) + ay * math.cos(angle)
        pts.append((cx + rx, cy + ry))
    d.polygon(pts, fill=fill)


def draw_pill(d: ImageDraw.ImageDraw, x: int, y: int, text: str, font, bg_fill, fg_fill, border=None, pad_x=24, pad_y=10, anchor="lt"):
    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    bw, bh = tw + pad_x * 2, th + pad_y * 2
    if anchor == "mt":
        x1, y1 = x - bw // 2, y
    elif anchor == "mm":
        x1, y1 = x - bw // 2, y - bh // 2
    else:
        x1, y1 = x, y
    d.rounded_rectangle([x1, y1, x1 + bw, y1 + bh], radius=bh // 2, fill=bg_fill, outline=border, width=2 if border else 0)
    d.text((x1 + bw // 2, y1 + bh // 2), text, font=font, fill=fg_fill, anchor="mm")
    return bw, bh


def draw_speech_bubble(d: ImageDraw.ImageDraw, cx: int, bottom_y: int, text: str, scale: float = 1.0, accent=PINK):
    if scale <= 0.05:
        return
    font = get_font(FONT_CUTE, max(14, int(28 * scale)))
    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    px, py = int(28 * scale), int(18 * scale)
    bw, bh = tw + px * 2, th + py * 2
    tail = int(16 * scale)
    x1, y1 = cx - bw // 2, bottom_y - bh - tail
    x2, y2 = x1 + bw, y1 + bh

    # 投影
    d.rounded_rectangle([x1 + 5, y1 + 7, x2 + 5, y2 + 7], radius=int(24 * scale), fill=(224, 186, 206, 150))
    # 主体
    d.rounded_rectangle([x1, y1, x2, y2], radius=int(24 * scale), fill=(255, 250, 253, 250), outline=accent + (255,), width=3)
    # 指向小三角
    d.polygon([(cx - 12, y2 - 2), (cx + 12, y2 - 2), (cx, y2 + tail)], fill=(255, 250, 253, 250), outline=accent + (255,))
    d.line([(cx - 10, y2 - 1), (cx + 10, y2 - 1)], fill=(255, 250, 253, 255), width=5)
    d.text((cx, (y1 + y2) // 2), text, font=font, fill=PLUM, anchor="mm")


def draw_cursor(d: ImageDraw.ImageDraw, x: float, y: float, clicking: bool = False):
    if clicking:
        d.ellipse([x - 24, y - 24, x + 24, y + 24], outline=PINK + (220,), width=4)
        d.ellipse([x - 12, y - 12, x + 12, y + 12], fill=(255, 190, 214, 140))
    pts = [(x, y), (x, y + 36), (x + 10, y + 27), (x + 18, y + 40), (x + 24, y + 36), (x + 16, y + 23), (x + 28, y + 23)]
    d.polygon(pts, fill=WHITE + (255,), outline=PLUM + (255,))


def draw_title_with_stroke(d: ImageDraw.ImageDraw, pos, text: str, font, fill, stroke_fill=WHITE, stroke_w=5, anchor="lt"):
    d.text(pos, text, font=font, fill=fill, stroke_width=stroke_w, stroke_fill=stroke_fill, anchor=anchor)


def draw_card(d: ImageDraw.ImageDraw, rect, fill=(255, 255, 255, 240), border=(240, 186, 210, 255), radius=28, shadow=True):
    x1, y1, x2, y2 = rect
    if shadow:
        d.rounded_rectangle([x1 + 8, y1 + 12, x2 + 8, y2 + 12], radius=radius, fill=(216, 174, 198, 95))
    d.rounded_rectangle([x1, y1, x2, y2], radius=radius, fill=fill, outline=border, width=3)


class PVRenderer:
    def __init__(self):
        self.bg_sakura = make_gradient_bg((255, 246, 251), (255, 229, 241), (235, 244, 255), dots=True)
        self.bg_ice = make_gradient_bg((236, 245, 255), (255, 240, 248), (255, 232, 244), dots=True)
        self.bg_finale = make_gradient_bg((255, 238, 246), (255, 245, 234), (238, 242, 255), dots=True)
        self.bg_desktop = make_desktop_bg()

        # 加载 7 套高质量透明立绘
        self.sprites: Dict[str, Image.Image] = {}
        for name in ["idle", "hooded", "gunner", "milktea", "reading", "sleepy", "grabbed"]:
            self.sprites[name] = Image.open(ASSETS_DIR / f"{name}.png").convert("RGBA")

        # 预生成 32 颗漂浮樱花花瓣与星光参数（确保时间连续丝滑）
        rng = np.random.default_rng(2026)
        self.petals = []
        for _ in range(30):
            self.petals.append((
                float(rng.uniform(0, W)),
                float(rng.uniform(0, H)),
                float(rng.uniform(9, 17)),
                float(rng.uniform(36, 85)),
                float(rng.uniform(-28, 34)),
                float(rng.uniform(0, math.tau)),
                float(rng.uniform(-1.6, 1.6)),
                tuple(int(c) for c in rng.choice([(255, 186, 212), (255, 206, 224), (190, 220, 255)])),
            ))
        self.sparkles = []
        for _ in range(22):
            self.sparkles.append((
                float(rng.uniform(60, W - 60)),
                float(rng.uniform(60, H - 60)),
                float(rng.uniform(8, 18)),
                float(rng.uniform(0, math.tau)),
                float(rng.uniform(2.2, 4.5)),
            ))

    def paste_sprite(
        self,
        frame: Image.Image,
        name: str,
        cx: float,
        bottom_y: float,
        size: int,
        sx: float = 1.0,
        sy: float = 1.0,
        angle: float = 0.0,
        shadow: bool = True,
    ):
        if size < 16 or sx <= 0.05 or sy <= 0.05:
            return
        if shadow:
            sd = ImageDraw.Draw(frame, "RGBA")
            srx = int(size * 0.28 * sx)
            sry = max(8, int(size * 0.055))
            sd.ellipse([cx - srx, bottom_y - sry - 4, cx + srx, bottom_y + sry - 4], fill=(194, 148, 174, 92))

        src = self.sprites[name]
        tw = max(8, int(round(size * sx)))
        th = max(8, int(round(size * sy)))
        im = src.resize((tw, th), Image.Resampling.LANCZOS)
        if abs(angle) > 0.3:
            im = im.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
        iw, ih = im.size
        px = int(round(cx - iw / 2))
        py = int(round(bottom_y - ih))
        frame.paste(im, (px, py), im)

    def draw_atmosphere(self, frame: Image.Image, t: float, petal_alpha: int = 165):
        d = ImageDraw.Draw(frame, "RGBA")
        for x0, y0, r, vy, vx, a0, av, col in self.petals:
            px = (x0 + vx * t + math.sin(t * 1.4 + a0) * 26.0) % (W + 60) - 30
            py = (y0 + vy * t) % (H + 60) - 30
            draw_petal(d, px, py, r, a0 + av * t, col + (petal_alpha,))
        for sx, sy, sr, ph, spd in self.sparkles:
            pulse = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * spd + ph))
            if pulse > 0.45:
                draw_sparkle(d, sx, sy, sr * pulse, (255, 255, 255, int(210 * pulse)))

    def draw_header_bar(self, d: ImageDraw.ImageDraw, chapter: str, title: str, subtitle: str, prog: float):
        p = ease_out_cubic(prog)
        oy = int((1.0 - p) * -60)
        draw_pill(d, 96, 54 + oy, chapter, get_font(FONT_BOLD, 22), PINK + (255,), WHITE, pad_x=22, pad_y=8)
        draw_title_with_stroke(d, (96, 114 + oy), title, get_font(FONT_BOLD, 56), PLUM, WHITE, 5)
        d.text((98, 186 + oy), subtitle, font=get_font(FONT_CUTE, 26), fill=PLUM_SOFT)

    # ==================== 7 大分镜场景 ====================

    def render_scene_1(self, t: float) -> Image.Image:
        """0.0 - 5.5s: 开场大标题 — 把小只芋养在你的桌面上！"""
        frame = self.bg_sakura.copy()
        self.draw_atmosphere(frame, t, 175)
        d = ImageDraw.Draw(frame, "RGBA")

        # 装饰性樱花徽章圆盘（右侧角色背景）
        p_ring = ease_out_back(t / 0.85)
        rcx, rcy = 1350, 565
        rr = int(310 * p_ring)
        if rr > 10:
            d.ellipse([rcx - rr - 18, rcy - rr - 18, rcx + rr + 18, rcy + rr + 18], fill=(255, 255, 255, 130), outline=(246, 166, 198, 220), width=4)
            d.ellipse([rcx - rr, rcy - rr, rcx + rr, rcy + rr], fill=(255, 236, 245, 225))

        # 左侧主标题排版
        p1 = ease_out_cubic((t - 0.15) / 0.65)
        ox1 = int((1.0 - p1) * -90)
        draw_pill(d, 110 + ox1, 188, "B站虚拟主播 · 粉丝向免费桌宠", get_font(FONT_BOLD, 24), PINK + (255,), WHITE, pad_x=26, pad_y=10)

        p2 = ease_out_back((t - 0.35) / 0.75, overshoot=1.25)
        ox2 = int((1.0 - clamp01((t - 0.35) / 0.6)) * -100)
        draw_title_with_stroke(d, (106 + ox2, 268), "小只芋", get_font(FONT_BOLD, 126), PINK_DEEP, WHITE, 10)
        draw_title_with_stroke(d, (112 + ox2, 422), "Windows 桌面宠物", get_font(FONT_BOLD, 74), PLUM, WHITE, 7)

        p3 = ease_out_cubic((t - 0.85) / 0.6)
        if p3 > 0.02:
            oy3 = int((1.0 - p3) * 40)
            d.text((116, 534 + oy3), "把软萌天使猫猫 & 冷酷枪女一起养在桌面！", font=get_font(FONT_CUTE, 34), fill=PLUM_SOFT)
            # 3 个亮眼小标签
            tags = [("三套官方造型", PINK), ("B站实时开播提醒", LIVE_RED), ("轻量化零打扰", ICE_BLUE)]
            tx = 116
            for idx, (label, col) in enumerate(tags):
                tp = ease_out_back((t - 1.15 - idx * 0.14) / 0.5)
                if tp > 0.05:
                    bw, _ = draw_pill(d, tx, 614 + oy3, label, get_font(FONT_BOLD, 23), WHITE + (245,), col, border=col + (255,), pad_x=22, pad_y=10)
                    tx += bw + 18

        # 右侧小只芋弹跳登场 + 轻柔呼吸
        p_pet = ease_out_back((t - 0.25) / 0.8)
        breathe = math.sin(t * 4.2)
        self.paste_sprite(
            frame,
            "idle",
            cx=rcx,
            bottom_y=845 + int((1.0 - p_pet) * 80),
            size=int(520 * clamp01(p_pet)),
            sx=1.0 - 0.015 * breathe,
            sy=1.0 + 0.022 * breathe,
        )

        # 问候气泡弹出
        bp = ease_out_back((t - 1.55) / 0.55)
        if bp > 0.05:
            draw_speech_bubble(d, rcx, 316, "早安芋友！天使猫猫降临你的桌面啦~", scale=min(1.0, bp))

        # 底部装饰英文标语
        d.text((116, 985), "XIAOZHIYU DESKTOP PET  //  UID 375191059  ·  LIVE 25252667", font=get_font(FONT_REG, 20), fill=(176, 128, 150))
        return frame

    def render_scene_2(self, lt: float, t: float) -> Image.Image:
        """5.5 - 12.5s (lt: 0..7.0s): 三套官方造型一键切换"""
        frame = self.bg_ice.copy()
        self.draw_atmosphere(frame, t, 140)
        d = ImageDraw.Draw(frame, "RGBA")

        self.draw_header_bar(
            d,
            "01 / OFFICIAL FORMS",
            "三套官方 Live2D 造型 · 一键随心切换",
            "对照 B站官方展示视频精细还原，右键菜单与档案面板随时换装",
            lt / 0.65,
        )

        cards = [
            ("idle", "天使猫猫 · 日常露耳", "头侧小翅膀 · 金星蝴蝶结 · 白蓝甜美裙", PINK, (255, 244, 249)),
            ("hooded", "白蓝猫耳兜帽 · 比心", "棕色 X 纽扣眼大兜帽 · 双手比心 · 蕾丝腿环", ICE_BLUE, (240, 248, 255)),
            ("gunner", "冷酷枪女 · 完整直双马尾", "三周年粉白潮酷外套 · 细麻花辫 · 战术反差萌", PINK_DEEP, (255, 240, 246)),
        ]

        # 依次聚光灯高亮（0.8~2.8s 第一张, 2.8~4.8s 第二张, 4.8~7.0s 第三张）
        active_idx = 0 if lt < 2.6 else (1 if lt < 4.7 else 2)

        card_w, card_h = 528, 690
        gap = 48
        start_x = (W - (card_w * 3 + gap * 2)) // 2

        for idx, (sp_key, name, desc, accent, tint) in enumerate(cards):
            enter = ease_out_back((lt - 0.2 - idx * 0.22) / 0.65, overshoot=1.15)
            is_act = (idx == active_idx and lt > 0.7)
            lift = -22 if is_act else 0
            cx = start_x + idx * (card_w + gap) + card_w // 2
            y1 = 278 + int((1.0 - enter) * 140) + lift
            x1 = cx - card_w // 2
            x2 = x1 + card_w
            y2 = y1 + card_h

            border_col = accent + (255,) if is_act else (235, 206, 222, 230)
            draw_card(d, (x1, y1, x2, y2), fill=WHITE + (246,), border=border_col, radius=32)
            # 卡片顶部色块
            d.rounded_rectangle([x1 + 18, y1 + 18, x2 - 18, y1 + 480], radius=24, fill=tint + (255,))

            if is_act:
                draw_pill(d, cx, y1 - 18, "★ 当前展示", get_font(FONT_BOLD, 20), accent + (255,), WHITE, pad_x=20, pad_y=6, anchor="mt")

            breathe = math.sin(t * 4.5 + idx * 1.4)
            hop = abs(math.sin(t * 5.2)) * (14 if is_act else 0)
            sp_size = 420 if is_act else 388
            self.paste_sprite(
                frame,
                sp_key,
                cx=cx,
                bottom_y=y1 + 462 - hop,
                size=int(sp_size * clamp01(enter)),
                sx=1.0 - 0.015 * breathe,
                sy=1.0 + 0.02 * breathe,
            )

            d.text((cx, y1 + 528), name, font=get_font(FONT_BOLD, 31), fill=PLUM, anchor="mm")
            d.text((cx, y1 + 580), desc, font=get_font(FONT_CUTE, 22), fill=PLUM_SOFT, anchor="mm")
            draw_pill(
                d, cx, y1 + 634,
                "右键「切换小只芋造型」即刻变身" if is_act else f"官方造型 0{idx + 1}",
                get_font(FONT_BOLD, 19),
                accent + (255,) if is_act else PINK_LIGHT + (255,),
                WHITE if is_act else PLUM,
                pad_x=20, pad_y=7, anchor="mm",
            )
        return frame

    def render_scene_3(self, lt: float, t: float) -> Image.Image:
        """12.5 - 19.0s (lt: 0..6.5s): 模拟桌面分部位互动 + 动作展示"""
        frame = self.bg_desktop.copy()
        d = ImageDraw.Draw(frame, "RGBA")

        # 顶部半透明悬浮标题条
        p = ease_out_cubic(lt / 0.55)
        oy = int((1.0 - p) * -70)
        draw_card(d, (210, 36 + oy, 1710, 174 + oy), fill=(255, 250, 253, 238), border=PINK + (220,), radius=28)
        draw_pill(d, 240, 74 + oy, "02 / LIVE INTERACTION", get_font(FONT_BOLD, 21), PINK + (255,), WHITE, pad_x=20, pad_y=7)
        d.text((572, 68 + oy), "分部位触摸反馈 × 7 套萌系动作立绘", font=get_font(FONT_BOLD, 40), fill=PLUM)
        d.text((572, 124 + oy), "戳呆毛、摸猫耳、投喂珍珠奶茶、拎起摆动、狂刷番茄小说、抱枕打盹全都有！", font=get_font(FONT_CUTE, 22), fill=PLUM_SOFT)

        # 右侧两张常驻动作小预览卡片（番茄小说 + 打瞌睡）
        p_side = ease_out_back((lt - 0.35) / 0.6)
        sx_off = int((1.0 - p_side) * 140)
        mini_cards = [
            ("reading", 230, "狂刷番茄小说", "一目八十行 · 人形扫描仪", PINK),
            ("sleepy", 590, "迟到大王打瞌睡", "抱猫猫抱枕 · 冒 Zzz 气泡", ICE_BLUE),
        ]
        for sp_k, cy1, title, sub, col in mini_cards:
            x1 = 1360 + sx_off
            draw_card(d, (x1, cy1, x1 + 490, cy1 + 318), fill=(255, 255, 255, 240), border=col + (255,), radius=28)
            self.paste_sprite(frame, sp_k, cx=x1 + 132, bottom_y=cy1 + 292, size=255, sy=1.0 + 0.02 * math.sin(t * 3.5))
            d.text((x1 + 260, cy1 + 108), title, font=get_font(FONT_BOLD, 28), fill=PLUM)
            d.text((x1 + 260, cy1 + 158), sub, font=get_font(FONT_CUTE, 21), fill=PLUM_SOFT)
            draw_pill(d, x1 + 260, cy1 + 212, "自主 AI 随机切换", get_font(FONT_BOLD, 18), PINK_LIGHT + (255,), PLUM, pad_x=16, pad_y=6)

        # 舞台主桌宠（在桌面任务栏 y=996 上实时演示 4 连互动）
        pet_cx = 770.0
        pet_bottom = 996.0
        cur_sprite = "idle"
        cur_angle = 0.0
        cur_sx, cur_sy = 1.0, 1.0
        bubble_txt = ""
        cursor_x, cursor_y = 620.0, 740.0
        clicking = False

        if lt < 2.1:
            # 阶段 A：鼠标移到呆毛点击 -> 吐槽 158 不加呆毛
            m = ease_in_out((lt - 0.2) / 0.7)
            cursor_x = 580 + (pet_cx - 580) * m
            cursor_y = 700 + (555 - 700) * m
            if lt >= 0.9:
                clicking = (lt < 1.18)
                b = max(0.0, 1.0 - (lt - 0.9) * 3.2)
                cur_sx = 1.0 + 0.08 * math.sin(b * math.pi)
                cur_sy = 1.0 - 0.08 * math.sin(b * math.pi)
                bubble_txt = "别拽我呆毛！158cm 是不加呆毛的高度！！"
                draw_pill(d, 250, 760, "触发部位：呆毛区", get_font(FONT_BOLD, 22), PINK + (255,), WHITE)
        elif lt < 3.6:
            # 阶段 B：双击摸摸头 -> 满屏粉红小爱心
            dt = lt - 2.1
            cursor_x = pet_cx + math.sin(dt * 10.0) * 28
            cursor_y = 632
            clicking = (dt < 0.35)
            cur_sy = 1.0 + 0.03 * math.sin(dt * 12.0)
            bubble_txt = "呼噜呼噜…摸头好舒服喵！(好感 +1)"
            draw_pill(d, 250, 760, "触发互动：双击摸摸头", get_font(FONT_BOLD, 22), PINK_DEEP + (255,), WHITE)
            for k in range(6):
                hp = (dt * 1.4 + k * 0.2) % 1.2
                hx = pet_cx - 110 + k * 44
                hy = 610 - hp * 110
                draw_heart(d, hx, hy, 14, PINK + (int(255 * max(0, 1 - hp / 1.2)),))
        elif lt < 5.0:
            # 阶段 C：投喂珍珠奶茶 -> 切换 milktea.png
            dt = lt - 3.6
            cur_sprite = "milktea"
            cursor_x, cursor_y = pet_cx + 150, 770
            clicking = (dt < 0.25)
            cur_sy = 1.0 + 0.025 * math.sin(dt * 9.0)
            bubble_txt = "咕嘟咕嘟~珍珠奶茶就是人间最伟大的发明！"
            draw_pill(d, 250, 760, "触发投喂：珍珠奶茶 (+5好感)", get_font(FONT_BOLD, 22), PINK + (255,), WHITE)
            for k in range(5):
                sp_a = (dt * 1.5 + k * 0.25) % 1.0
                draw_sparkle(d, pet_cx - 120 + k * 60, 620 - sp_a * 80, 15, GOLD + (int(240 * (1 - sp_a)),))
        else:
            # 阶段 D：按住拎起猫猫 -> grabbed.png 物理摆动！
            dt = lt - 5.0
            lift = ease_out_cubic(dt / 0.55)
            cur_sprite = "grabbed"
            pet_cx = 770 + math.sin(dt * 4.5) * 95 * lift
            pet_bottom = 996 - 185 * lift
            cur_angle = -math.cos(dt * 4.5) * 14.0 * lift
            cursor_x = pet_cx
            cursor_y = pet_bottom - 360
            bubble_txt = "哇啊别揪我后领子！松手我会乖乖落回任务栏的！"
            draw_pill(d, 250, 760, "触发物理：拎起惯性摆动", get_font(FONT_BOLD, 22), ICE_BLUE + (255,), WHITE)

        self.paste_sprite(frame, cur_sprite, cx=pet_cx, bottom_y=pet_bottom, size=445, sx=cur_sx, sy=cur_sy, angle=cur_angle, shadow=(cur_sprite != "grabbed"))
        if bubble_txt:
            draw_speech_bubble(d, int(pet_cx), int(pet_bottom - 445), bubble_txt, scale=1.0)
        draw_cursor(d, cursor_x, cursor_y, clicking=clicking)
        return frame

    def render_scene_4(self, lt: float, t: float) -> Image.Image:
        """19.0 - 25.0s (lt: 0..6.0s): B站直播间实时开播监测"""
        frame = self.bg_sakura.copy()
        self.draw_atmosphere(frame, t, 150)
        d = ImageDraw.Draw(frame, "RGBA")

        self.draw_header_bar(
            d,
            "03 / BILIBILI LIVE MONITOR",
            "B站直播间实时监测 · 不错过每一次早播",
            "后台轻量轮询直播状态，开播瞬间自动跳起提醒，一键直达直播间支援！",
            lt / 0.6,
        )

        # 左侧角色演示：0..0.6s 原本在打盹，0.6s 开播瞬间弹起变身并亮起 🔴 LIVE！
        pcx = 460
        is_awake = (lt >= 0.55)
        if not is_awake:
            self.paste_sprite(frame, "sleepy", cx=pcx, bottom_y=890, size=460)
            d.text((pcx + 110, 440), "Z z z ...", font=get_font(FONT_BOLD, 34), fill=ICE_BLUE)
        else:
            dt = lt - 0.55
            jump = abs(math.sin(min(dt, 0.7) * math.pi / 0.35)) * 45 if dt < 0.7 else 0
            breathe = math.sin(t * 5.0)
            self.paste_sprite(frame, "idle", cx=pcx, bottom_y=890 - jump, size=475, sx=1.0 - 0.015 * breathe, sy=1.0 + 0.025 * breathe)

            # 头顶闪烁 🔴 LIVE 徽章
            pulse = 0.85 + 0.15 * math.sin(t * 9.0)
            bw, bh = int(166 * pulse), int(48 * pulse)
            bx, by = pcx, 385 - int(jump * 0.5)
            d.rounded_rectangle([bx - bw // 2, by - bh // 2, bx + bw // 2, by + bh // 2], radius=24, fill=LIVE_RED + (255,), outline=WHITE + (255,), width=4)
            d.ellipse([bx - bw // 2 + 20, by - 9, bx - bw // 2 + 38, by + 9], fill=WHITE + (255,))
            d.text((bx + 14, by), "LIVE", font=get_font(FONT_BOLD, 26), fill=WHITE, anchor="mm")

            # 开播火花特效
            if dt < 1.2:
                for k in range(8):
                    ang = k * math.tau / 8.0
                    rad = 120 + dt * 150
                    draw_sparkle(d, pcx + math.cos(ang) * rad, 520 + math.sin(ang) * rad, 18 * (1 - dt / 1.2), LIVE_RED + (230,))

        # 右侧大型 B站开播提醒通知卡
        cp = ease_out_back((lt - 0.65) / 0.65, overshoot=1.2)
        if cp > 0.05:
            cx_off = int((1.0 - cp) * 140)
            x1, y1, x2, y2 = 820 + cx_off, 286, 1810 + cx_off, 876
            draw_card(d, (x1, y1, x2, y2), fill=WHITE + (248,), border=LIVE_RED + (235,), radius=36)

            # 顶部直播红条
            d.rounded_rectangle([x1 + 28, y1 + 28, x2 - 28, y1 + 124], radius=22, fill=(255, 236, 242, 255))
            d.ellipse([x1 + 56, y1 + 64, x1 + 80, y1 + 88], fill=LIVE_RED + (255,))
            d.text((x1 + 98, y1 + 76), "小只芋开播啦！正在 Bilibili 直播中", font=get_font(FONT_BOLD, 34), fill=LIVE_RED, anchor="lm")

            # 模拟直播标题与分区
            d.text((x1 + 52, y1 + 178), "直播间号：live.bilibili.com/25252667", font=get_font(FONT_BOLD, 30), fill=PLUM)
            d.text((x1 + 52, y1 + 236), "直播标题：《早安芋友！今天也是 90% 游戏 + 10% 杂谈~》", font=get_font(FONT_CUTE, 28), fill=PLUM_SOFT)

            # 亮点条目
            feats = [
                ("点击气泡或头顶 LIVE 徽章", "一键自动打开浏览器直达小只芋直播间"),
                ("工作日 10:05 迟到大王彩蛋", "十点过了还没开播？桌宠会悄悄吐槽她是不是睡过头"),
                ("支持专属开播语音包", "可自由放入小只芋切片，开播时原声叫你来看直播"),
            ]
            for i, (ft, fd) in enumerate(feats):
                fy = y1 + 308 + i * 86
                d.rounded_rectangle([x1 + 48, fy, x2 - 48, fy + 68], radius=18, fill=(255, 246, 250, 255), outline=(245, 206, 224, 255), width=2)
                draw_sparkle(d, x1 + 78, fy + 34, 12, PINK + (255,))
                d.text((x1 + 106, fy + 22), ft, font=get_font(FONT_BOLD, 23), fill=PLUM, anchor="lm")
                d.text((x1 + 106, fy + 50), fd, font=get_font(FONT_REG, 19), fill=PLUM_SOFT, anchor="lm")

        return frame

    def render_scene_5(self, lt: float, t: float) -> Image.Image:
        """25.0 - 30.5s (lt: 0..5.5s): 零打扰桌宠伴侣 2x2 功能矩阵"""
        frame = self.bg_ice.copy()
        self.draw_atmosphere(frame, t, 130)
        d = ImageDraw.Draw(frame, "RGBA")

        self.draw_header_bar(
            d,
            "04 / ZERO-DISTURBANCE TOOLS",
            "打游戏办公零打扰 · 贴心桌面效率伴侣",
            "兼顾重度游戏玩家与日常办公学习，好用不碍事，天天都能安心开着",
            lt / 0.55,
        )

        # 左侧：帅气的冷酷枪女直双马尾立绘
        gp = ease_out_back(lt / 0.65)
        breathe = math.sin(t * 4.2)
        self.paste_sprite(frame, "gunner", cx=360, bottom_y=925 + int((1 - gp) * 70), size=int(500 * clamp01(gp)), sx=1.0 - 0.015 * breathe, sy=1.0 + 0.02 * breathe)
        draw_pill(d, 360, 956, "FPS 玩家专属免打扰设计", get_font(FONT_BOLD, 22), PLUM + (235,), WHITE, pad_x=24, pad_y=8, anchor="mt")

        # 右侧 2x2 精致卡片网格
        items = [
            ("全屏游戏 / 视频自动隐身", "自动识别全屏游戏与全屏番剧，\n绝不挡准星，退出全屏自动回来。", PINK_DEEP, (255, 240, 246)),
            ("鼠标穿透 + 系统托盘", "纯观赏防误触；右下角托盘随时\n一键显隐、穿透或开启开机自启。", ICE_BLUE, (238, 247, 255)),
            ("统一「提醒与专注中心」", "25 分钟番茄钟监督 + 自定义倒计时\n+ 30/45/60 分钟定时喝水久坐提醒。", PINK, (255, 244, 249)),
            ("桌面便签 & 本地语音包", "粉色主题待办便签自动保存；\n往 voices/ 丢入切片即享原声互动。", GOLD, (255, 249, 236)),
        ]

        cw, ch = 550, 310
        gx, gy = 38, 34
        ox, oy = 684, 286
        for idx, (title, body, col, tint) in enumerate(items):
            r, c = divmod(idx, 2)
            ep = ease_out_back((lt - 0.15 - idx * 0.22) / 0.55, overshoot=1.15)
            x1 = ox + c * (cw + gx)
            y1 = oy + r * (ch + gy) + int((1.0 - ep) * 90)
            draw_card(d, (x1, y1, x1 + cw, y1 + ch), fill=WHITE + (246,), border=col + (255,), radius=30)

            # 顶部徽章色带 + 矢量图标点
            d.rounded_rectangle([x1 + 24, y1 + 24, x1 + 88, y1 + 88], radius=20, fill=tint + (255,), outline=col + (255,), width=3)
            d.text((x1 + 56, y1 + 56), f"0{idx + 1}", font=get_font(FONT_BOLD, 28), fill=col, anchor="mm")
            d.text((x1 + 112, y1 + 56), title, font=get_font(FONT_BOLD, 30), fill=PLUM, anchor="lm")
            d.line([(x1 + 28, y1 + 110), (x1 + cw - 28, y1 + 110)], fill=(242, 224, 234, 255), width=2)
            d.multiline_text((x1 + 32, y1 + 134), body, font=get_font(FONT_CUTE, 26), fill=PLUM_SOFT, spacing=14)

            # 右下角小星光点缀
            draw_sparkle(d, x1 + cw - 42, y1 + ch - 38, 13, col + (220,))

        return frame

    def render_scene_6(self, lt: float, t: float) -> Image.Image:
        """30.5 - 35.0s (lt: 0..4.5s): 零负担陪伴养成 & 纪念日彩蛋"""
        frame = self.bg_sakura.copy()
        self.draw_atmosphere(frame, t, 170)
        d = ImageDraw.Draw(frame, "RGBA")

        self.draw_header_bar(
            d,
            "05 / COZY COMPANIONSHIP",
            "零压力好感养成 · 纪念日限定彩蛋",
            "没有饥饿生病掉好感焦虑，只想陪你度过每一个轻松愉快的日子",
            lt / 0.55,
        )

        # 左侧：动态芋友档案卡片 + 平滑上涨的好感度进度条
        cp = ease_out_back((lt - 0.15) / 0.6)
        x1, y1, x2, y2 = 104, 290 + int((1 - cp) * 80), 1160, 940 + int((1 - cp) * 80)
        draw_card(d, (x1, y1, x2, y2), fill=WHITE + (248,), border=PINK + (245,), radius=34)

        # 动态演示称号晋级
        prog_t = ease_in_out(clamp01((lt - 0.45) / 2.8))
        aff_val = int(prog_t * 700)
        if aff_val < 80:
            cur_title = "路过芋友 -> 早播打卡员"
        elif aff_val < 280:
            cur_title = "奶茶供货商 -> 番茄书友"
        elif aff_val < 550:
            cur_title = "芋总贴身护卫"
        else:
            cur_title = "头号天使猫猫推 (满级!)"

        d.text((x1 + 48, y1 + 46), f"芋友专属称号：{cur_title}", font=get_font(FONT_BOLD, 34), fill=PINK_DEEP)
        d.text((x1 + 48, y1 + 104), f"陪伴好感度：{aff_val} / 700   (每陪伴 1 分钟自动 +1 好感)", font=get_font(FONT_CUTE, 25), fill=PLUM_SOFT)

        # 动态粉嫩进度条
        bx1, by1, bx2, by2 = x1 + 48, y1 + 158, x2 - 48, y1 + 204
        d.rounded_rectangle([bx1, by1, bx2, by2], radius=23, fill=(255, 234, 243, 255))
        fill_x = bx1 + max(46, int((bx2 - bx1) * max(0.06, prog_t)))
        d.rounded_rectangle([bx1, by1, fill_x, by2], radius=23, fill=PINK + (255,))
        draw_heart(d, fill_x - 20, (by1 + by2) // 2, 13, WHITE + (255,))

        # 3 条暖心亮点卡片
        bullets = [
            ("日常陪伴 + 每日投喂限额", "挂机每分钟 +1 好感；奶茶/蛋糕每日限 3 次、摸头限 5 次，养成更有仪式感", PINK),
            ("小只芋专属纪念日彩蛋", "7 月 5 日生日、12 月 24 日平安夜出道周年、周日定休均有专属横幅与庆贺特效", ICE_BLUE),
            ("拒绝打卡负罪感", "绝无饥饿、生病、掉好感惩罚；提供 3 档碎碎念频率，随时静默陪伴", GOLD),
        ]
        for idx, (bt, bd, col) in enumerate(bullets):
            by = y1 + 248 + idx * 124
            d.rounded_rectangle([x1 + 44, by, x2 - 44, by + 104], radius=22, fill=(255, 248, 251, 255), outline=col + (220,), width=2)
            draw_heart(d, x1 + 80, by + 52, 14, col + (255,))
            d.text((x1 + 114, by + 32), bt, font=get_font(FONT_BOLD, 26), fill=PLUM, anchor="lm")
            d.text((x1 + 114, by + 72), bd, font=get_font(FONT_REG, 20), fill=PLUM_SOFT, anchor="lm")

        # 右侧：白蓝猫耳兜帽比心小只芋 + 飘落爱心
        hp = ease_out_back((lt - 0.2) / 0.65)
        breathe = math.sin(t * 4.5)
        self.paste_sprite(frame, "hooded", cx=1520, bottom_y=895, size=int(510 * clamp01(hp)), sx=1.0 - 0.015 * breathe, sy=1.0 + 0.022 * breathe)
        draw_speech_bubble(d, 1520, 382, "谢谢芋友一直陪着我呀~比心！", scale=min(1.0, ease_out_back((lt - 0.8) / 0.5)), accent=ICE_BLUE)

        return frame

    def render_scene_7(self, lt: float, t: float) -> Image.Image:
        """35.0 - 40.0s (lt: 0..5.0s): 三形态同框大合影 + 温暖收尾"""
        frame = self.bg_finale.copy()
        self.draw_atmosphere(frame, t, 195)
        d = ImageDraw.Draw(frame, "RGBA")

        # 顶部主标题
        tp = ease_out_back(lt / 0.7)
        draw_title_with_stroke(d, (W // 2, 128 + int((1 - tp) * -40)), "小只芋 桌面宠物", get_font(FONT_BOLD, 92), PINK_DEEP, WHITE, 9, anchor="mm")
        d.text((W // 2, 214), "把天使猫猫与冷酷枪女一起带回你的桌面！", font=get_font(FONT_CUTE, 34), fill=PLUM_SOFT, anchor="mm")

        # 三形态同框大合影（左右微跳呼应，中间比心 C 位）
        trio = [
            ("idle", 560, 745, 420, 0.0),
            ("hooded", 960, 765, 460, 0.8),
            ("gunner", 1360, 745, 420, 1.6),
        ]
        for idx, (sp_k, cx, by, sz, ph) in enumerate(trio):
            ep = ease_out_back((lt - 0.15 - idx * 0.12) / 0.65)
            hop = abs(math.sin(t * 3.8 + ph)) * 18
            breathe = math.sin(t * 4.2 + ph)
            self.paste_sprite(frame, sp_k, cx=cx, bottom_y=by - hop, size=int(sz * clamp01(ep)), sx=1.0 - 0.012 * breathe, sy=1.0 + 0.02 * breathe)

        # 底部信息卡片
        fp = ease_out_cubic((lt - 0.55) / 0.6)
        if fp > 0.02:
            fy = 812 + int((1 - fp) * 60)
            draw_card(d, (330, fy, 1590, fy + 178), fill=WHITE + (246,), border=PINK + (240,), radius=32)
            d.text((W // 2, fy + 56), "B站个人空间：UID 375191059    |    直播间：live.bilibili.com/25252667", font=get_font(FONT_BOLD, 30), fill=PLUM, anchor="mm")
            d.text((W // 2, fy + 118), "Windows 双击即用 · 零负担轻量陪伴 · 欢迎每一位芋友体验与分享！", font=get_font(FONT_CUTE, 26), fill=PINK_DEEP, anchor="mm")

        # 结尾最后 1.1s 柔和粉白淡出
        if lt > 3.9:
            alpha = clamp01((lt - 3.9) / 1.1)
            fade = Image.new("RGB", (W, H), (255, 246, 250))
            frame = Image.blend(frame, fade, alpha)
        return frame

    # ==================== 主渲染调度与转场 ====================

    def render_frame_at(self, t: float) -> Image.Image:
        if t < 5.5:
            frame = self.render_scene_1(t)
        elif t < 12.5:
            frame = self.render_scene_2(t - 5.5, t)
        elif t < 19.0:
            frame = self.render_scene_3(t - 12.5, t)
        elif t < 25.0:
            frame = self.render_scene_4(t - 19.0, t)
        elif t < 30.5:
            frame = self.render_scene_5(t - 25.0, t)
        elif t < 35.0:
            frame = self.render_scene_6(t - 30.5, t)
        else:
            frame = self.render_scene_7(t - 35.0, t)

        # 在切场时间点叠加丝滑对角樱花缎带扫屏转场（±0.22s）
        cuts = [5.5, 12.5, 19.0, 25.0, 30.5, 35.0]
        for cut in cuts:
            dt = t - cut
            if -0.22 <= dt <= 0.22:
                u = (dt + 0.22) / 0.44  # 0..1
                # 从右向左快速滑过的双层粉白斜带
                cx = int(W * (1.35 - u * 1.7))
                ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                od = ImageDraw.Draw(ov)
                od.polygon([(cx - 180, 0), (cx + 260, 0), (cx + 40, H), (cx - 400, H)], fill=(255, 206, 226, 225))
                od.polygon([(cx - 40, 0), (cx + 150, 0), (cx - 70, H), (cx - 260, H)], fill=(255, 255, 255, 240))
                frame = Image.alpha_composite(frame.convert("RGBA"), ov).convert("RGB")
                break

        # 开头 0.35s 柔和淡入
        if t < 0.35:
            fade = Image.new("RGB", (W, H), (255, 246, 250))
            frame = Image.blend(fade, frame, clamp01(t / 0.35))

        return frame


def main():
    t0 = time.time()
    renderer = PVRenderer()

    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel", "error",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}",
        "-r", str(FPS),
        "-i", "-",
        "-i", str(BGM_PATH),
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        "-shortest",
        str(OUT_MP4),
    ]

    ffmpeg_log = PROMO_DIR / "ffmpeg_render.log"
    print(f"Rendering {TOTAL_FRAMES} frames ({W}x{H} @ {FPS}fps) -> {OUT_MP4}", flush=True)
    with open(ffmpeg_log, "wb") as log_f:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=log_f)
        assert proc.stdin is not None
        try:
            for idx in range(TOTAL_FRAMES):
                t = idx / FPS
                frame = renderer.render_frame_at(t)
                proc.stdin.write(frame.tobytes())
                if (idx + 1) % 150 == 0 or idx + 1 == TOTAL_FRAMES:
                    elapsed = time.time() - t0
                    print(f"  Progress: {idx + 1}/{TOTAL_FRAMES} frames ({(idx + 1) * 100 // TOTAL_FRAMES}%) - {elapsed:.1f}s", flush=True)
        finally:
            proc.stdin.close()
            ret = proc.wait()

    if ret != 0:
        err_txt = ffmpeg_log.read_text(encoding="utf-8", errors="ignore") if ffmpeg_log.exists() else ""
        raise RuntimeError(f"FFmpeg failed with code {ret}:\n{err_txt[-1200:]}")
    ffmpeg_log.unlink(missing_ok=True)

    size_mb = OUT_MP4.stat().st_size / (1024 * 1024)
    print(f"PV DONE! Saved to {OUT_MP4} ({size_mb:.2f} MB) in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
