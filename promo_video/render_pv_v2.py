# -*- coding: utf-8 -*-
"""
「小只芋桌宠 v1.1.0」可爱简洁·详细功能介绍宣传视频渲染脚本
规格：1920x1080 @ 30fps, 128 秒（2 分 08 秒，严格控制 3 分钟内），H.264 + AAC 立体声
风格：樱花粉 × 奶白 × 冰蓝极简卡片、清晰微软雅黑排版、丝滑弹簧动效、真实立绘/8帧侧身步态/气泡对话/声音按钮实机演示
输出：xiaozhiyu_pet/小只芋桌宠_v1.1.0_功能介绍PV_1080p.mp4
"""

import math
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

APP_DIR = Path(r"d:\antigravity\新建文件夹\xiaozhiyu_pet")
ASSETS_DIR = APP_DIR / "assets"
PROMO_DIR = APP_DIR / "promo_video"
BGM_PATH = PROMO_DIR / "promo_bgm_v2.wav"
OUT_MP4 = APP_DIR / "小只芋桌宠_v1.1.0_功能介绍PV_1080p.mp4"

W, H = 1920, 1080
FPS = 30
DURATION = 128.0
TOTAL_FRAMES = int(FPS * DURATION)

# 可爱简洁低饱和色板
PLUM = (74, 37, 53)
PLUM_SOFT = (128, 82, 100)
PINK = (242, 114, 155)
PINK_DEEP = (217, 68, 118)
PINK_SOFT = (255, 232, 241)
PINK_BG = (255, 245, 249)
ICE_BLUE = (132, 184, 244)
ICE_SOFT = (232, 244, 255)
MINT = (68, 174, 126)
MINT_SOFT = (230, 248, 239)
WARM_ORANGE = (235, 138, 72)
WARM_SOFT = (255, 240, 226)
LIVE_RED = (255, 68, 106)
WHITE = (255, 255, 255)
BORDER_PINK = (238, 186, 206)

FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
FONT_REG = r"C:\Windows\Fonts\msyh.ttc"
_FONT_CACHE: Dict[Tuple[str, int], ImageFont.FreeTypeFont] = {}


def get_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    key = (path, size)
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = ImageFont.truetype(path, size)
    return _FONT_CACHE[key]


def clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def ease_out_cubic(x: float) -> float:
    x = clamp01(x)
    return 1.0 - (1.0 - x) ** 3


def ease_out_back(x: float, overshoot: float = 1.45) -> float:
    x = clamp01(x)
    c3 = overshoot + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + overshoot * ((x - 1.0) ** 2)


def ease_in_out(x: float) -> float:
    x = clamp01(x)
    return 0.5 - 0.5 * math.cos(math.pi * x)


def make_clean_bg(top_rgb, bot_rgb, dots: bool = True) -> Image.Image:
    y = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
    t = np.clip(y * 0.85 + x * 0.15, 0.0, 1.0)[..., None]
    c0 = np.array(top_rgb, dtype=np.float32)
    c1 = np.array(bot_rgb, dtype=np.float32)
    bg = Image.fromarray((c0 * (1.0 - t) + c1 * t).astype(np.uint8), "RGB")
    if dots:
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        for gy in range(36, H, 64):
            for gx in range(36, W, 64):
                d.ellipse([gx - 3, gy - 3, gx + 3, gy + 3], fill=(255, 255, 255, 85))
        d.ellipse([-160, -160, 520, 520], fill=(255, 255, 255, 70))
        d.ellipse([W - 480, H - 460, W + 180, H + 180], fill=(255, 255, 255, 62))
        bg = Image.alpha_composite(bg.convert("RGBA"), ov).convert("RGB")
    return bg


def make_desktop_bg() -> Image.Image:
    bg = make_clean_bg((236, 244, 255), (255, 238, 246), dots=False).convert("RGBA")
    d = ImageDraw.Draw(bg)
    d.ellipse([160, 100, 820, 760], fill=(255, 218, 234, 88))
    d.ellipse([1120, 160, 1820, 860], fill=(202, 228, 255, 88))
    # 简洁左侧桌面图标（起始 y=210，完全避开顶部章节标题区）
    for idx, (col, lbl) in enumerate([
        ((134, 186, 246), "我的电脑"),
        ((244, 134, 172), "哔哩哔哩"),
        ((146, 210, 184), "无畏契约"),
        ((248, 184, 118), "小只芋桌宠"),
    ]):
        iy = 216 + idx * 124
        d.rounded_rectangle([54, iy, 120, iy + 66], radius=16, fill=(255, 255, 255, 220), outline=(234, 206, 220, 220), width=2)
        d.rounded_rectangle([68, iy + 14, 106, iy + 52], radius=10, fill=col + (255,))
        d.text((87, iy + 78), lbl, font=get_font(FONT_REG, 17), fill=PLUM, anchor="mt")

    # 底部 Win11 磨砂任务栏
    d.rectangle([0, 996, W, H], fill=(255, 250, 252, 242))
    d.line([(0, 996), (W, 996)], fill=(236, 208, 222, 255), width=2)
    cx = W // 2
    for i, col in enumerate([(110, 178, 250), (242, 114, 155), (252, 194, 112), (138, 204, 174), (186, 158, 244)]):
        ix = cx - 150 + i * 68
        d.rounded_rectangle([ix, 1014, ix + 48, 1062], radius=12, fill=col + (255,))
    d.text((W - 110, 1024), "10:10", font=get_font(FONT_BOLD, 20), fill=PLUM, anchor="mm")
    d.text((W - 110, 1052), "2026/12/06", font=get_font(FONT_REG, 15), fill=PLUM_SOFT, anchor="mm")
    return bg.convert("RGB")


def draw_heart(d: ImageDraw.ImageDraw, cx: float, cy: float, size: float, fill):
    pts = []
    for i in range(20):
        t = (i / 20.0) * math.tau
        hx = 16 * (math.sin(t) ** 3)
        hy = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx + hx * size / 16.0, cy + hy * size / 16.0))
    d.polygon(pts, fill=fill)


def draw_sparkle(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, fill):
    ri = r * 0.28
    d.polygon([
        (cx, cy - r), (cx + ri, cy - ri), (cx + r, cy), (cx + ri, cy + ri),
        (cx, cy + r), (cx - ri, cy + ri), (cx - r, cy), (cx - ri, cy - ri),
    ], fill=fill)


def draw_card(d: ImageDraw.ImageDraw, x1: int, y1: int, x2: int, y2: int, radius: int = 26, fill=WHITE, border=BORDER_PINK, shadow: bool = True):
    if shadow:
        d.rounded_rectangle([x1 + 6, y1 + 9, x2 + 6, y2 + 9], radius=radius, fill=(236, 212, 224))
    d.rounded_rectangle([x1, y1, x2, y2], radius=radius, fill=fill, outline=border, width=3 if border else 0)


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


def draw_speech_bubble(
    d: ImageDraw.ImageDraw,
    cx: int,
    bottom_y: int,
    lines: List[str],
    font,
    min_w: int = 380,
    highlight_last: Optional[Tuple[int, int, int]] = None,
    cursor_bar: bool = False,
):
    pad_x, pad_y = 26, 18
    line_gap = 10
    tw = min_w - pad_x * 2
    th_total = 0
    line_hs = []
    for ln in lines:
        bb = d.textbbox((0, 0), ln or " ", font=font)
        tw = max(tw, bb[2] - bb[0])
        lh = max(28, bb[3] - bb[1])
        line_hs.append(lh)
        th_total += lh
    th_total += line_gap * max(0, len(lines) - 1)

    bw = tw + pad_x * 2
    bh = max(72, th_total + pad_y * 2)
    x1 = cx - bw // 2
    y1 = bottom_y - 16 - bh
    x2 = x1 + bw
    y2 = y1 + bh

    d.rounded_rectangle([x1 + 4, y1 + 5, x2 + 4, y2 + 5], radius=20, fill=(238, 211, 223))
    d.rounded_rectangle([x1, y1, x2, y2], radius=20, fill=(255, 248, 251), outline=(230, 136, 169), width=3)
    d.polygon([(cx - 11, y2 - 1), (cx + 11, y2 - 1), (cx, y2 + 15)], fill=(255, 248, 251), outline=(230, 136, 169))
    d.line([(cx - 9, y2), (cx + 9, y2)], fill=(255, 248, 251), width=4)
    d.ellipse([x1 + 12, y1 + 10, x1 + 20, y1 + 18], fill=(245, 163, 190))

    cy = y1 + pad_y
    for idx, ln in enumerate(lines):
        col = highlight_last if (highlight_last and idx == len(lines) - 1) else PLUM
        d.text((x1 + pad_x, cy), ln, font=font, fill=col, anchor="lt")
        if cursor_bar and idx == len(lines) - 1:
            bb = d.textbbox((x1 + pad_x, cy), ln, font=font)
            cx_bar = bb[2] + 4 if ln else (x1 + pad_x + 2)
            d.line([(cx_bar, cy + 2), (cx_bar, cy + line_hs[idx] + 2)], fill=PINK_DEEP, width=3)
        cy += line_hs[idx] + line_gap


def draw_chapter_header(d: ImageDraw.ImageDraw, num: str, title: str, subtitle: str, u: float):
    a = ease_out_cubic(u)
    ox = int((1.0 - a) * -40)
    draw_pill(d, 76 + ox, 54, f"FEATURE {num}", get_font(FONT_BOLD, 20), PINK, WHITE, pad_x=18, pad_y=7)
    d.text((238 + ox, 54), title, font=get_font(FONT_BOLD, 44), fill=PLUM, anchor="lt")
    d.text((78 + ox, 118), subtitle, font=get_font(FONT_REG, 24), fill=PLUM_SOFT, anchor="lt")


def draw_progress_bar(d: ImageDraw.ImageDraw, t: float, chapter_label: str):
    """极简底部细进度条，提升功能介绍观看节奏感"""
    d.rectangle([0, H - 7, W, H], fill=(246, 224, 234))
    pw = int(W * clamp01(t / DURATION))
    d.rectangle([0, H - 7, pw, H], fill=PINK)
    # 右上角极简章节徽标
    if 10.0 <= t < 116.0:
        draw_pill(d, W - 260, 56, chapter_label, get_font(FONT_BOLD, 18), WHITE, PLUM_SOFT, border=BORDER_PINK, pad_x=18, pad_y=7)


class PVRendererV2:
    def __init__(self):
        self.bg_pink = make_clean_bg((255, 244, 249), (242, 246, 255), dots=True)
        self.bg_ice = make_clean_bg((240, 247, 255), (255, 242, 248), dots=True)
        self.bg_warm = make_clean_bg((255, 248, 242), (255, 240, 248), dots=True)
        self.bg_desktop = make_desktop_bg()

        self.sprites: Dict[str, Image.Image] = {}
        names = [
            "idle", "hooded", "gunner",
            "milktea", "milktea_hooded", "milktea_gunner",
            "reading", "reading_hooded", "reading_gunner",
            "sleepy", "sleepy_hooded", "sleepy_gunner",
            "grabbed", "grabbed_hooded", "grabbed_gunner",
            "ufo", "ufo_hooded", "ufo_gunner",
        ]
        for n in names:
            p = ASSETS_DIR / f"{n}.png"
            if p.exists():
                self.sprites[n] = Image.open(p).convert("RGBA")

        # 切分 8 帧侧身散步精灵表
        self.walk_frames: Dict[str, List[Image.Image]] = {}
        for form, fname in [
            ("angel", "walk_sheet.png"),
            ("hooded", "walk_sheet_hooded.png"),
            ("gunner", "walk_sheet_gunner.png"),
        ]:
            sp = ASSETS_DIR / fname
            if sp.exists():
                sheet = Image.open(sp).convert("RGBA")
                fh = sheet.height
                cnt = max(1, sheet.width // fh)
                self.walk_frames[form] = [sheet.crop((i * fh, 0, (i + 1) * fh, fh)) for i in range(cnt)]

        self._resize_cache: Dict[Tuple[str, int, bool], Image.Image] = {}

    def paste_sprite(
        self,
        canvas: Image.Image,
        key: str,
        cx: float,
        bottom_y: float,
        size: int,
        flip: bool = False,
        angle: float = 0.0,
        sx: float = 1.0,
        sy: float = 1.0,
    ):
        img = self.sprites.get(key) or self.sprites["idle"]
        if abs(angle) < 0.3 and abs(sx - 1.0) < 0.005 and abs(sy - 1.0) < 0.005:
            ck = (key, size, flip)
            if ck not in self._resize_cache:
                im = img.resize((size, size), Image.Resampling.LANCZOS)
                if flip:
                    im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                self._resize_cache[ck] = im
            out = self._resize_cache[ck]
        else:
            tw = max(16, int(round(size * sx)))
            th = max(16, int(round(size * sy)))
            out = img.resize((tw, th), Image.Resampling.LANCZOS)
            if flip:
                out = out.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            if abs(angle) >= 0.3:
                out = out.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
        px = int(round(cx - out.width / 2))
        py = int(round(bottom_y - out.height))
        canvas.paste(out, (px, py), out)

    def paste_walk_frame(self, canvas: Image.Image, form: str, frame_idx: int, cx: float, bottom_y: float, size: int, flip: bool = False):
        frames = self.walk_frames.get(form)
        if not frames:
            self.paste_sprite(canvas, "idle" if form == "angel" else form, cx, bottom_y, size, flip=flip)
            return
        fi = frame_idx % len(frames)
        ck = (f"w_{form}_{fi}", size, flip)
        if ck not in self._resize_cache:
            im = frames[fi].resize((size, size), Image.Resampling.LANCZOS)
            if flip:
                im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            self._resize_cache[ck] = im
        out = self._resize_cache[ck]
        canvas.paste(out, (int(round(cx - out.width / 2)), int(round(bottom_y - out.height))), out)

    # ==================== Scene 1: 0-10s 开场飞碟空降 ====================
    def scene_intro(self, lt: float) -> Image.Image:
        img = self.bg_desktop.copy()
        d = ImageDraw.Draw(img)

        # 0-2.6s 飞碟俯冲降落，2.6s 后落地待机
        if lt < 2.6:
            u = ease_out_cubic(lt / 2.6)
            ux = 260 + (960 - 260) * u
            uy = 120 + (780 - 120) * u + math.sin(lt * 9.0) * 14 * (1.0 - u)
            tilt = -12 * (1.0 - u * 0.7)
            for k in range(6):
                tk = max(0.0, lt - k * 0.08)
                uk = ease_out_cubic(tk / 2.6)
                sx = 260 + (960 - 260) * uk - 30
                sy = 120 + (780 - 120) * uk - 80
                draw_sparkle(d, sx, sy, 14 - k * 1.6, ICE_BLUE if k % 2 == 0 else PINK)
            self.paste_sprite(img, "ufo", ux, uy, 330, angle=tilt)
        else:
            t_land = lt - 2.6
            bounce = 1.0 + 0.08 * math.exp(-t_land * 6.0) * math.cos(t_land * 16.0)
            breathe = 1.0 + 0.02 * math.sin(t_land * 4.0)
            # 3.4s 后左右轻挪到右侧，左侧弹出简洁优雅的主标题卡
            shift = ease_out_cubic((t_land - 0.5) / 0.8)
            pet_x = 960 + 430 * shift
            pet_y = 780 + 185 * shift
            self.paste_sprite(img, "idle", pet_x, pet_y, 350, sx=1.0 / bounce, sy=bounce * breathe)
            if t_land < 1.2:
                draw_speech_bubble(d, int(pet_x), int(pet_y - 340), ["外星天使猫猫开飞碟空降你的桌面啦！"], get_font(FONT_BOLD, 24))

            if shift > 0.05:
                a = shift
                cx1 = int(170 - (1.0 - a) * 60)
                draw_card(d, cx1, 210, cx1 + 930, 740, radius=36, fill=WHITE, border=BORDER_PINK)
                draw_pill(d, cx1 + 48, 258, "Windows 桌面宠物 · v1.1.0 全新发布", get_font(FONT_BOLD, 22), PINK_SOFT, PINK_DEEP, pad_x=22, pad_y=9)
                d.text((cx1 + 48, 336), "小只芋 (Satoimo)", font=get_font(FONT_BOLD, 68), fill=PLUM, anchor="lt")
                d.text((cx1 + 48, 424), "把天使猫猫接回你的电脑桌面！", font=get_font(FONT_BOLD, 34), fill=PINK_DEEP, anchor="lt")
                d.text((cx1 + 48, 488), "三造型全动作 · 气泡内联 AI 对话 · 微博扫码推送", font=get_font(FONT_REG, 26), fill=PLUM_SOFT, anchor="lt")
                d.text((cx1 + 48, 532), "可扩展原声按钮板 · 重装升级好感度永不清零", font=get_font(FONT_REG, 26), fill=PLUM_SOFT, anchor="lt")

                tags = ["免 Python 一键运行", "完全开源免费", "低打扰全屏自动隐身"]
                tx = cx1 + 48
                for tg in tags:
                    draw_pill(d, tx, 616, tg, get_font(FONT_BOLD, 20), ICE_SOFT, (60, 112, 178), pad_x=20, pad_y=10)
                    tx += 248 if len(tg) > 7 else 210
        return img

    # ==================== Scene 2: 10-24s 三套造型 × 全套动作 ====================
    def scene_outfits(self, lt: float) -> Image.Image:
        img = self.bg_pink.copy()
        d = ImageDraw.Draw(img)
        draw_chapter_header(d, "01", "三套官方造型 × 全套专属动作立绘", "每种造型均独立定制 6 种互动姿态，切衣服、拎起、喝奶茶、看小说全都不串装", lt / 0.7)

        actions = [
            ("待机呼吸", ("idle", "hooded", "gunner")),
            ("投喂珍珠奶茶", ("milktea", "milktea_hooded", "milktea_gunner")),
            ("看番茄小说", ("reading", "reading_hooded", "reading_gunner")),
            ("打瞌睡充电", ("sleepy", "sleepy_hooded", "sleepy_gunner")),
            ("拎起拖拽摆动", ("grabbed", "grabbed_hooded", "grabbed_gunner")),
            ("驾驶飞碟空降", ("ufo", "ufo_hooded", "ufo_gunner")),
        ]
        # 每 2.2 秒切换一个动作展示
        act_idx = min(len(actions) - 1, int(lt / 2.25))
        act_name, keys = actions[act_idx]
        sub_t = lt - act_idx * 2.25

        # 当前动作标签条
        pill_x = 960
        draw_pill(d, pill_x, 186, f"当前展示动作：{act_name}  ({act_idx + 1}/6)", get_font(FONT_BOLD, 24), WHITE, PINK_DEEP, border=PINK, pad_x=28, pad_y=10, anchor="mt")

        cards = [
            ("天使猫猫", "日常浅粉发露耳造型", keys[0], PINK_SOFT, PINK_DEEP),
            ("白蓝猫耳兜帽", "软萌 X 纽扣比心斗篷", keys[1], ICE_SOFT, (64, 118, 184)),
            ("冷酷枪女", "三周年直双马尾潮酷外套", keys[2], (244, 234, 250), (118, 66, 146)),
        ]
        for idx, (title, desc, sp_key, badge_bg, badge_fg) in enumerate(cards):
            u = ease_out_back((lt - idx * 0.14) / 0.65)
            x1 = 96 + idx * 596
            y1 = int(265 + (1.0 - u) * 50)
            draw_card(d, x1, y1, x1 + 536, y1 + 690, radius=32)
            # 顶部柔和背景圆
            cx = x1 + 268
            d.ellipse([cx - 180, y1 + 65, cx + 180, y1 + 425], fill=badge_bg)
            pop = 1.0 + 0.06 * math.exp(-sub_t * 7.0) * math.cos(sub_t * 14.0)
            angle = math.sin(lt * 5.0 + idx) * 6.0 if act_idx == 4 else (math.sin(lt * 4.0 + idx) * 4.0 if act_idx == 5 else 0.0)
            bob = int(math.sin(lt * 4.5 + idx) * 7) if act_idx == 5 else 0
            self.paste_sprite(img, sp_key, cx, y1 + 448 + bob, 355, angle=angle, sx=1.0 / pop, sy=pop)

            draw_pill(d, cx, y1 + 492, title, get_font(FONT_BOLD, 28), badge_bg, badge_fg, pad_x=26, pad_y=10, anchor="mt")
            d.text((cx, y1 + 566), desc, font=get_font(FONT_REG, 23), fill=PLUM_SOFT, anchor="mt")
            d.text((cx, y1 + 616), f"专属动作：{act_name}", font=get_font(FONT_BOLD, 22), fill=PLUM, anchor="mt")
        return img

    # ==================== Scene 3: 24-36s 8帧侧身散步 & 丝滑转身 ====================
    def scene_walk(self, lt: float) -> Image.Image:
        img = self.bg_desktop.copy()
        d = ImageDraw.Draw(img)
        draw_chapter_header(d, "02", "8 帧侧身散步 & 丝滑转身动画", "三套造型均配备 8 帧侧身步态（交替摆腿 + 摆臂 + 摆尾），碰边自动经正面自然转身", lt / 0.7)

        # 中部 3 张简洁特性卡片
        feats = [
            ("流畅 8 帧步态", "真实侧身行走循环\n双腿交替与手臂摆动", PINK_SOFT, PINK_DEEP),
            ("自然正面转身", "起步、掉头与停步\n平滑过渡不生硬镜像", ICE_SOFT, (60, 114, 182)),
            ("脚底星尘 & 拖拽", "散步自带星尘脚步\n拎起可随鼠标惯性晃动", MINT_SOFT, MINT),
        ]
        for i, (t1, t2, bg_c, fg_c) in enumerate(feats):
            u = ease_out_cubic((lt - 0.25 - i * 0.15) / 0.55)
            x1 = 120 + i * 576
            y1 = int(205 + (1.0 - u) * 35)
            draw_card(d, x1, y1, x1 + 528, y1 + 210, radius=26)
            draw_pill(d, x1 + 32, y1 + 28, t1, get_font(FONT_BOLD, 24), bg_c, fg_c, pad_x=20, pad_y=8)
            d.multiline_text((x1 + 36, y1 + 102), t2, font=get_font(FONT_REG, 23), fill=PLUM, spacing=8)

        # 下方任务栏实景：三套造型轮流/结伴在任务栏上流畅行走并自然掉头
        walkers = [
            ("angel", 0.0, 260, 1660, 195),
            ("hooded", 1.8, 220, 1620, 195),
            ("gunner", 3.6, 180, 1580, 195),
        ]
        for form, phase_off, x_min, x_max, spd in walkers:
            wt = lt + phase_off
            span = x_max - x_min
            cycle = 2.0 * span / spd
            pos_t = wt % cycle
            half = cycle / 2.0
            turn_win = 0.28
            if pos_t < half - turn_win:
                px = x_min + pos_t * spd
                facing_left = False
                turning = False
            elif pos_t < half + turn_win:
                px = x_max
                facing_left = False
                turning = True
            elif pos_t < cycle - turn_win:
                px = x_max - (pos_t - half) * spd
                facing_left = True
                turning = False
            else:
                px = x_min
                facing_left = True
                turning = True

            if turning:
                front_key = "idle" if form == "angel" else form
                self.paste_sprite(img, front_key, px, 998, 270, sx=0.92, sy=1.03)
            else:
                fi = int(wt * 11.5) % 8
                self.paste_walk_frame(img, form, fi, px, 998, 270, flip=facing_left)
                # 脚底星尘点缀
                if fi in (1, 5):
                    dx = 45 if facing_left else -45
                    draw_sparkle(d, px + dx, 976, 9, PINK if form == "angel" else ICE_BLUE)

        return img

    # ==================== Scene 4: 36-52s 单击摸头(曼波) + 双击气泡 AI 对话 ====================
    def scene_ai_bubble(self, lt: float) -> Image.Image:
        img = self.bg_desktop.copy()
        d = ImageDraw.Draw(img)
        draw_chapter_header(d, "03", "单击摸头 · 双击弹出空白气泡与 AI 对话", "直接在同款圆角气泡内打字聊天、一句话添加待办与定时提醒，点击回复气泡可继续聊", lt / 0.7)

        # 左侧：桌面互动演示区
        pet_x, pet_y = 530, 965
        # 0-4.8s：单击摸头 + 播放真实「曼波1.MP3」（39.2s 即 lt=3.2s）
        if lt < 5.0:
            bounce = 1.0
            if 3.0 <= lt <= 3.9:
                u = lt - 3.0
                bounce = 1.0 + 0.09 * math.exp(-u * 6.0) * math.cos(u * 18.0)
                for hi in range(5):
                    draw_heart(d, pet_x - 100 + hi * 50, pet_y - 310 - u * 70 - (hi % 2) * 24, 15, PINK)
            self.paste_sprite(img, "idle", pet_x, pet_y, 320, sx=1.0 / bounce, sy=bounce)
            draw_pill(d, pet_x, 225, "① 左键单击小只芋 → 摸摸头 + 随机播放「曼波」原声！", get_font(FONT_BOLD, 24), PINK_SOFT, PINK_DEEP, pad_x=24, pad_y=10, anchor="mt")
            if lt >= 3.1:
                draw_speech_bubble(d, pet_x, pet_y - 315, ["呼噜呼噜……再多摸两下也不是不行哦，芋友。", "(好感+1 · ● 正在播放：曼波1)"], get_font(FONT_REG, 24), highlight_last=PINK_DEEP)
        elif lt < 10.2:
            # 5.0-10.2s：双击弹出空白输入气泡打字
            self.paste_sprite(img, "idle", pet_x, pet_y, 320)
            draw_pill(d, pet_x, 225, "② 左键双击小只芋 → 弹出空白气泡直接打字回车发送", get_font(FONT_BOLD, 24), ICE_SOFT, (58, 112, 180), pad_x=24, pad_y=10, anchor="mt")
            full_str = "帮我加个待办买珍珠奶茶，15:30提醒我开会"
            prog = clamp01((lt - 5.5) / 3.8)
            shown = full_str[: int(len(full_str) * prog)]
            l1 = shown[:15]
            l2 = shown[15:]
            lines = [l1, l2] if l2 else [l1]
            draw_speech_bubble(d, pet_x, pet_y - 315, lines, get_font(FONT_REG, 25), min_w=460, cursor_bar=(int(lt * 3) % 2 == 0))
        else:
            # 10.2-16.0s：小只芋用同款气泡回复 + 自动执行待办和定时提醒
            u = lt - 10.2
            bounce = 1.0 + 0.08 * math.exp(-u * 6.0) * math.cos(u * 16.0)
            self.paste_sprite(img, "idle", pet_x, pet_y, 320, sx=1.0 / bounce, sy=bounce)
            draw_pill(d, pet_x, 225, "③ 小只芋同款气泡回复 · 点击回复气泡即可继续聊！", get_font(FONT_BOLD, 24), MINT_SOFT, MINT, pad_x=24, pad_y=10, anchor="mt")
            draw_speech_bubble(
                d, pet_x, pet_y - 315,
                [
                    "好哒芋友！芋少都帮你记在小本本和闹钟里啦~",
                    "★ 已添加待办「买珍珠奶茶」；已设 15:30 提醒「开会」",
                ],
                get_font(FONT_REG, 23),
                min_w=540,
                highlight_last=MINT,
            )

        # 右侧：AI 功能详情卡片
        rx = 1040
        draw_card(d, rx, 220, 1830, 930, radius=32)
        d.text((rx + 42, 260), "自定义大模型 AI 接入", font=get_font(FONT_BOLD, 34), fill=PLUM, anchor="lt")
        d.text((rx + 42, 314), "仅填自己的 API Key，本地保存绝不上传", font=get_font(FONT_REG, 22), fill=PLUM_SOFT, anchor="lt")

        providers = ["DeepSeek", "通义千问", "硅基流动", "智谱 GLM", "Kimi", "Gemini 原生", "本地 Ollama"]
        px, py = rx + 42, 366
        for pv in providers:
            bb = d.textbbox((0, 0), pv, font=get_font(FONT_BOLD, 20))
            pw = (bb[2] - bb[0]) + 34
            if px + pw > 1790:
                px = rx + 42
                py += 48
            draw_pill(d, px, py, pv, get_font(FONT_BOLD, 20), PINK_SOFT, PINK_DEEP, pad_x=17, pad_y=7)
            px += pw + 12

        d.line([(rx + 42, 488), (1788, 488)], fill=(244, 222, 232), width=2)
        d.text((rx + 42, 514), "一句话即可指挥小只芋干活：", font=get_font(FONT_BOLD, 26), fill=PLUM, anchor="lt")
        bullets = [
            ("添加桌面待办", "说“加个待办：写周报”，自动写入便签本"),
            ("增加定时/倒计时提醒", "说“15:30 提醒开会”或“10 分钟后关火”"),
            ("5 大 ★ AI 魔法", "剪贴板翻译/总结/解释报错 · 摸鱼抓包 · 运势签"),
            ("完整贴合小只芋人设", "支持自定义人设提示词，也可一键恢复默认"),
        ]
        by = 568
        for idx, (b1, b2) in enumerate(bullets):
            bu = ease_out_cubic((lt - 0.6 - idx * 0.25) / 0.5)
            bx = int(rx + 42 + (1.0 - bu) * 30)
            d.ellipse([bx, by + 10, bx + 12, by + 22], fill=PINK)
            d.text((bx + 26, by), b1, font=get_font(FONT_BOLD, 24), fill=PLUM, anchor="lt")
            d.text((bx + 26, by + 34), b2, font=get_font(FONT_REG, 21), fill=PLUM_SOFT, anchor="lt")
            by += 86
        return img

    # ==================== Scene 5: 52-68s B站开播 + 微博一键扫码推送 ====================
    def scene_bili_weibo(self, lt: float) -> Image.Image:
        img = self.bg_ice.copy()
        d = ImageDraw.Draw(img)
        draw_chapter_header(d, "04", "B 站开播实时提醒 + 微博扫码动态推送", "不错过每一场直播与微博动态，手机微博扫一扫直接登录，零复杂配置", lt / 0.7)

        # 左卡：B 站直播间监测
        u1 = ease_out_cubic(lt / 0.65)
        lx1, ly1 = 96, int(205 + (1.0 - u1) * 40)
        draw_card(d, lx1, ly1, lx1 + 830, ly1 + 750, radius=32)
        draw_pill(d, lx1 + 38, ly1 + 34, "B 站直播间 25252667", get_font(FONT_BOLD, 24), (255, 228, 236), LIVE_RED, pad_x=22, pad_y=9)
        d.text((lx1 + 38, ly1 + 98), "开播瞬间亮起 LIVE 徽章", font=get_font(FONT_BOLD, 34), fill=PLUM, anchor="lt")

        # 演示小只芋头顶 LIVE 徽章 + 开播气泡
        pet_cx = lx1 + 415
        self.paste_sprite(img, "gunner", pet_cx, ly1 + 610, 290)
        pulse = 1.0 + 0.08 * math.sin(lt * 7.0)
        draw_pill(d, pet_cx, ly1 + 295, "● LIVE 正在直播", get_font(FONT_BOLD, int(22 * pulse)), LIVE_RED, WHITE, pad_x=20, pad_y=7, anchor="mm")
        draw_speech_bubble(d, pet_cx, ly1 + 268, ["小只芋开播啦！点击气泡直接进直播间支援！"], get_font(FONT_BOLD, 22), min_w=460)
        d.text((lx1 + 415, ly1 + 648), "· 每 60 秒轻量轮询，点击头顶红标或右键一键进直播间", font=get_font(FONT_REG, 22), fill=PLUM_SOFT, anchor="mt")
        d.text((lx1 + 415, ly1 + 688), "· 内置「早播迟到大王」彩蛋 & B 站个人空间直达", font=get_font(FONT_REG, 22), fill=PLUM_SOFT, anchor="mt")

        # 右卡：微博一键扫码 + 10:10 未开播查微博 + 每小时新微博推送
        u2 = ease_out_cubic((lt - 0.2) / 0.65)
        rx1, ry1 = 994, int(205 + (1.0 - u2) * 40)
        draw_card(d, rx1, ry1, rx1 + 830, ry1 + 750, radius=32)
        draw_pill(d, rx1 + 38, ry1 + 34, "小只芋微博动态监测", get_font(FONT_BOLD, 24), WARM_SOFT, WARM_ORANGE, pad_x=22, pad_y=9)
        d.text((rx1 + 38, ry1 + 98), "手机微博扫一扫，动态直推气泡", font=get_font(FONT_BOLD, 34), fill=PLUM, anchor="lt")

        # 模拟简洁扫码框 + 状态切换
        qr_x, qr_y = rx1 + 48, ry1 + 178
        draw_card(d, qr_x, qr_y, qr_x + 210, qr_y + 210, radius=20, fill=PINK_BG, border=BORDER_PINK, shadow=False)
        # 绘制简洁几何二维码示意图案
        for r in range(7):
            for c in range(7):
                if (r in (0, 6) or c in (0, 6)) or ((r + c * 3) % 2 == 0 and not (2 <= r <= 4 and 2 <= c <= 4)):
                    d.rectangle([qr_x + 28 + c * 22, qr_y + 28 + r * 22, qr_x + 44 + c * 22, qr_y + 44 + r * 22], fill=PLUM)
        d.ellipse([qr_x + 84, qr_y + 84, qr_x + 126, qr_y + 126], fill=PINK)

        logged_in = lt >= 4.2
        st_txt = "[已登录] 自动保存会话，无需重复扫码" if logged_in else "手机微博 App 扫一扫直接登录"
        st_bg = MINT_SOFT if logged_in else PINK_SOFT
        st_fg = MINT if logged_in else PINK_DEEP
        draw_pill(d, rx1 + 290, ry1 + 196, st_txt, get_font(FONT_BOLD, 22), st_bg, st_fg, pad_x=20, pad_y=9)
        d.text((rx1 + 292, ry1 + 260), "无需 F12、无需手动复制 Cookie", font=get_font(FONT_REG, 22), fill=PLUM_SOFT, anchor="lt")
        d.text((rx1 + 292, ry1 + 300), "右键/档案/托盘均内置「跳转微博主页」按钮", font=get_font(FONT_REG, 22), fill=PLUM_SOFT, anchor="lt")
        draw_pill(d, rx1 + 290, ry1 + 344, "打开小只芋微博主页", get_font(FONT_BOLD, 20), WARM_SOFT, (140, 59, 16), pad_x=20, pad_y=8)

        # 下方两条核心自动规则卡片
        rules = [
            ("每 1 小时自动监测新微博", "发现新微博立刻弹跳推送到桌宠气泡说话，点击气泡直达原微博", PINK_SOFT, PINK_DEEP),
            ("周一至周六 10:10 未开播自动查微博", "早播 10:10 还没开播自动查最新微博播报（周日定休不执行）", ICE_SOFT, (58, 112, 180)),
        ]
        for idx, (rt, rd, rbg, rfg) in enumerate(rules):
            by = ry1 + 432 + idx * 144
            draw_card(d, rx1 + 38, by, rx1 + 792, by + 124, radius=22, fill=PINK_BG if idx == 0 else (246, 250, 255), border=BORDER_PINK, shadow=False)
            draw_pill(d, rx1 + 60, by + 18, rt, get_font(FONT_BOLD, 22), rbg, rfg, pad_x=18, pad_y=6)
            d.text((rx1 + 64, by + 72), rd, font=get_font(FONT_REG, 21), fill=PLUM, anchor="lt")

        return img

    # ==================== Scene 6: 68-84s 可扩展声音按钮板 ====================
    def scene_soundboard(self, lt: float) -> Image.Image:
        img = self.bg_warm.copy()
        d = ImageDraw.Draw(img)
        draw_chapter_header(d, "05", "可扩展「声音按钮板」& 专属原声互动", "内置小只芋原声切片，点击随机播放；新建文件夹即可无限扩展，文件夹叫什么按钮就叫什么", lt / 0.7)

        # 左侧：模拟「🎵 小只芋声音按钮板」卡片
        bx1, by1 = 96, 208
        draw_card(d, bx1, by1, bx1 + 980, by1 + 740, radius=32)
        d.rounded_rectangle([bx1 + 28, by1 + 28, bx1 + 952, by1 + 128], radius=22, fill=PINK_SOFT)
        d.text((bx1 + 56, by1 + 48), "小只芋声音按钮板（点击随机不重复播放）", font=get_font(FONT_BOLD, 30), fill=PLUM, anchor="lt")
        d.text((bx1 + 56, by1 + 90), "支持 .mp3 / .wav / .m4a · 内置一键停止播放与音量调节", font=get_font(FONT_REG, 20), fill=PLUM_SOFT, anchor="lt")

        # 4 个内置按钮 + 8.5s 后自动新增第 5、6 个用户扩展按钮！
        btns = [
            ("曼波 (3)", True),
            ("盒盒盒 (4)", True),
            ("唱歌 (3)", True),
            ("哭 (1)", True),
        ]
        if lt >= 9.0:
            btns.append(("早安 (自定义新文件夹!)", False))
        if lt >= 10.6:
            btns.append(("撒娇 (自定义新文件夹!)", False))

        # 6.2s 左右（总时间 74.2s）高亮点亮「盒盒盒」配合真实「笑1.mp3」原声！
        active_laugh = 5.8 <= lt <= 8.4

        for idx, (label, is_builtin) in enumerate(btns):
            r, c = divmod(idx, 2)
            x = bx1 + 44 + c * 456
            y = by1 + 164 + r * 144
            is_hi = (idx == 1 and active_laugh) or (not is_builtin)
            bg_c = PINK if (idx == 1 and active_laugh) else (MINT_SOFT if not is_builtin else PINK_SOFT)
            fg_c = WHITE if (idx == 1 and active_laugh) else (MINT if not is_builtin else PLUM)
            bd_c = PINK_DEEP if (idx == 1 and active_laugh) else (MINT if not is_builtin else BORDER_PINK)
            draw_card(d, x, y, x + 432, y + 114, radius=24, fill=bg_c, border=bd_c, shadow=False)
            d.text((x + 216, y + 57), label, font=get_font(FONT_BOLD, 28 if is_builtin else 24), fill=fg_c, anchor="mm")

        # 底部状态条与按钮
        status_txt = "● 正在随机播放【盒盒盒】：笑1.mp3" if active_laugh else (
            "★ 检测到新建文件夹！已自动新增同名声音按钮~" if lt >= 9.0 else "准备就绪：点击任意按钮随机播放文件夹内音频"
        )
        d.text((bx1 + 48, by1 + 616), status_txt, font=get_font(FONT_BOLD, 23), fill=PINK_DEEP if active_laugh else PLUM_SOFT, anchor="lt")
        draw_pill(d, bx1 + 48, by1 + 664, "停止播放", get_font(FONT_BOLD, 22), (255, 228, 238), PINK_DEEP, pad_x=24, pad_y=10)
        draw_pill(d, bx1 + 216, by1 + 664, "刷新按钮", get_font(FONT_BOLD, 22), PINK_SOFT, PLUM, pad_x=24, pad_y=10)
        draw_pill(d, bx1 + 612, by1 + 664, "打开声音文件夹 (+新建按钮)", get_font(FONT_BOLD, 22), PINK, WHITE, pad_x=24, pad_y=10)

        # 右侧：小只芋欢快弹跳 + 规则说明卡
        rx1 = 1130
        bounce = 1.0 + (0.09 * math.sin(lt * 16.0) if active_laugh else 0.02 * math.sin(lt * 4.0))
        self.paste_sprite(img, "hooded", rx1 + 350, 560, 320, sx=1.0 / bounce, sy=bounce)
        if active_laugh:
            draw_sparkle(d, rx1 + 210, 290, 18, PINK)
            draw_sparkle(d, rx1 + 490, 280, 16, ICE_BLUE)
            draw_speech_bubble(d, rx1 + 350, 248, ["盒盒盒盒——！"], get_font(FONT_BOLD, 26), min_w=240)

        draw_card(d, rx1, 595, 1824, 948, radius=30)
        d.text((rx1 + 36, 628), "零代码扩展 & 专属联动", font=get_font(FONT_BOLD, 30), fill=PLUM, anchor="lt")
        tips = [
            "· 单击小只芋摸头 → 自动随机播放「曼波」",
            "· 退出桌宠返航 → 自动完整播放「撤离撤离」",
            "· 打开 soundboard/ 新建文件夹放 mp3",
            "  → 文件夹叫什么，桌宠就自动多一个同名按钮！",
        ]
        ty = 690
        for tp in tips:
            d.text((rx1 + 36, ty), tp, font=get_font(FONT_REG, 23), fill=PLUM_SOFT if tp.startswith("  ") else PLUM, anchor="lt")
            ty += 56
        return img

    # ==================== Scene 7: 84-102s 桌面伴侣 & 存档永不清零 ====================
    def scene_companion(self, lt: float) -> Image.Image:
        img = self.bg_pink.copy()
        d = ImageDraw.Draw(img)
        draw_chapter_header(d, "06", "实用效率伴侣 · 低打扰 · 重装好感不清零", "既能暖心陪伴，也能帮你记待办、盯专注、防游戏误触，换新版本存档永远都在", lt / 0.7)

        cards = [
            (
                "01 · 桌面便签 & 待办清单",
                "高 DPI 自适应可缩放便签本",
                ["支持待办勾选清单 + 自由随手记，自动保存", "和 AI 聊天气泡直接联动，一句话自动写入待办", "完成后小只芋主动夸奖你！"],
                PINK_SOFT, PINK_DEEP, "reading",
            ),
            (
                "02 · 提醒与专注中心",
                "番茄钟 + 倒计时 + 指定时间提醒",
                ["25 分钟番茄钟（头顶实时倒计时，完成 +10 好感）", "支持多个指定时间点提醒（如 15:30 开会）", "内置 30/45/60 分钟定时喝水与久坐提醒"],
                ICE_SOFT, (58, 112, 180), "milktea",
            ),
            (
                "03 · 游戏党低打扰设计",
                "全屏自动隐身 + 鼠标穿透",
                ["打无畏契约/三角洲/看全屏视频自动隐身不挡准星", "开启鼠标穿透后纯观赏绝不误触操作", "右下角系统托盘支持一键显隐与开机自启"],
                (242, 234, 252), (120, 68, 154), "gunner",
            ),
            (
                "04 · 零压力养成 & 存档永存",
                "重装 / 更新好感度永不清零",
                ["每陪伴 1 分钟 +1 好感，无饥饿/生病/掉好感惩罚", "存档独立存于 %APPDATA%\\XiaozhiyuPet", "无论覆盖更新、卸载重装或换目录解压，好感全保留！"],
                MINT_SOFT, MINT, "idle",
            ),
        ]

        for idx, (title, sub, items, bg_c, fg_c, sp_k) in enumerate(cards):
            u = ease_out_cubic((lt - idx * 0.22) / 0.55)
            r, c = divmod(idx, 2)
            x1 = 96 + c * 884
            y1 = int(204 + r * 392 + (1.0 - u) * 40)
            draw_card(d, x1, y1, x1 + 840, y1 + 356, radius=30)
            draw_pill(d, x1 + 32, y1 + 28, title, get_font(FONT_BOLD, 24), bg_c, fg_c, pad_x=20, pad_y=8)
            d.text((x1 + 36, y1 + 90), sub, font=get_font(FONT_BOLD, 28), fill=PLUM, anchor="lt")
            iy = y1 + 144
            for it in items:
                d.ellipse([x1 + 36, iy + 10, x1 + 46, iy + 20], fill=fg_c)
                d.text((x1 + 58, iy), it, font=get_font(FONT_REG, 22), fill=PLUM_SOFT, anchor="lt")
                iy += 56
            # 右下角小立绘点缀
            self.paste_sprite(img, sp_k, x1 + 748, y1 + 340, 158)
        return img

    # ==================== Scene 8: 102-116s 双版本免 Python 下载指南 ====================
    def scene_download(self, lt: float) -> Image.Image:
        img = self.bg_ice.copy()
        d = ImageDraw.Draw(img)
        draw_chapter_header(d, "07", "免 Python 双版本发行 · 开箱即用", "无需配置任何运行环境，Windows 64 位下载即享全部功能", lt / 0.7)

        # 双版本对比卡片
        pkgs = [
            (
                "解压即用便携版",
                "XiaozhiyuPet-v1.1.0-Portable-Win64.zip",
                ["绿色免安装，解压后双击「小只芋桌宠.exe」即用", "内置全部立绘与 4 组原声声音按钮素材", "好感度保存在 AppData，以后换新版文件夹也不丢！"],
                PINK_SOFT, PINK_DEEP, "hooded",
            ),
            (
                "图形化安装向导版",
                "XiaozhiyuPet-v1.1.0-Setup-Win64.exe",
                ["粉嫩主题图形化向导，无需管理员权限一键安装", "自动创建桌面快捷方式、开始菜单图标与标准卸载", "支持勾选开机自启，卸载重装好感度自动恢复！"],
                ICE_SOFT, (58, 112, 180), "idle",
            ),
        ]
        for idx, (t1, fname, lines, bg_c, fg_c, sp_k) in enumerate(pkgs):
            u = ease_out_cubic((lt - idx * 0.2) / 0.6)
            x1 = 96 + idx * 884
            y1 = int(214 + (1.0 - u) * 35)
            draw_card(d, x1, y1, x1 + 840, y1 + 440, radius=32)
            draw_pill(d, x1 + 36, y1 + 34, t1, get_font(FONT_BOLD, 28), bg_c, fg_c, pad_x=24, pad_y=10)
            d.text((x1 + 36, y1 + 106), fname, font=get_font(FONT_BOLD, 23), fill=PLUM, anchor="lt")
            ly = y1 + 162
            for ln in lines:
                d.ellipse([x1 + 36, ly + 10, x1 + 46, ly + 20], fill=fg_c)
                d.text((x1 + 58, ly), ln, font=get_font(FONT_REG, 22), fill=PLUM_SOFT, anchor="lt")
                ly += 56
            self.paste_sprite(img, sp_k, x1 + 742, y1 + 422, 175)

        # 底部 3 步快速上手 + GitHub 仓库地址卡
        u3 = ease_out_cubic((lt - 0.5) / 0.6)
        by1 = int(698 + (1.0 - u3) * 30)
        draw_card(d, 96, by1, 1824, by1 + 252, radius=30)
        d.text((960, by1 + 44), "三步上手：下载运行  →  扫码登录微博 / 填入 AI Key  →  尽情互动！", font=get_font(FONT_BOLD, 30), fill=PLUM, anchor="mm")
        draw_pill(
            d, 960, by1 + 124,
            "GitHub 免费开源：github.com/xiaopeng719/xiaozhiyu-desktop-pet",
            get_font(FONT_BOLD, 28), PINK, WHITE, pad_x=38, pad_y=14, anchor="mm",
        )
        d.text((960, by1 + 202), "前往仓库右侧 Releases 页面即可直接下载最新 v1.1.0 安装包与便携版", font=get_font(FONT_REG, 22), fill=PLUM_SOFT, anchor="mm")
        return img

    # ==================== Scene 9: 116-128s 飞碟撤离（实播撤离撤离.MP3）& 致谢 ====================
    def scene_outro(self, lt: float) -> Image.Image:
        img = self.bg_pink.copy()
        d = ImageDraw.Draw(img)

        # 0-5.2s：小只芋坐上飞碟悬停挥手并播放「撤离撤离.MP3」，随后加速飞向天空
        if lt < 5.6:
            if lt < 2.2:
                ux = 960 + math.sin(lt * 8.0) * 14
                uy = 690 - 40 * ease_out_cubic(lt / 2.2)
                tilt = math.sin(lt * 7.0) * 6.0
            else:
                u = clamp01((lt - 2.2) / 3.2)
                accel = u ** 2.2
                ux = 960 + 780 * accel
                uy = 650 - 820 * accel
                tilt = -8.0 - 10.0 * u
            for k in range(5):
                draw_sparkle(d, ux - 60 - k * 34, uy - 70 + k * 24, 15 - k * 2, ICE_BLUE if k % 2 == 0 else PINK)
            self.paste_sprite(img, "ufo", ux, uy, 350, angle=tilt)
            if lt < 3.4:
                draw_speech_bubble(d, int(ux), int(uy - 350), ["撤离撤离！拜拜芋友，十点早播记得来直播间抓我！"], get_font(FONT_BOLD, 26), min_w=560)

        # 4.2s 起柔和呈现最终谢幕卡
        if lt >= 3.8:
            a = ease_out_cubic((lt - 3.8) / 1.1)
            cy = int(540 + (1.0 - a) * 45)
            draw_card(d, 260, cy - 270, 1660, cy + 270, radius=38)
            self.paste_sprite(img, "idle", 425, cy + 175, 270)
            self.paste_sprite(img, "hooded", 1495, cy + 175, 270, flip=True)
            draw_pill(d, 960, cy - 186, "感谢观看 · B站个人势小只芋粉丝向开源项目", get_font(FONT_BOLD, 22), PINK_SOFT, PINK_DEEP, pad_x=24, pad_y=9, anchor="mm")
            d.text((960, cy - 92), "小只芋 Windows 桌面宠物", font=get_font(FONT_BOLD, 56), fill=PLUM, anchor="mm")
            d.text((960, cy - 12), "v1.1.0 现已同步发布至 GitHub Releases", font=get_font(FONT_BOLD, 30), fill=PINK_DEEP, anchor="mm")
            draw_pill(d, 960, cy + 72, "github.com/xiaopeng719/xiaozhiyu-desktop-pet", get_font(FONT_BOLD, 24), ICE_SOFT, (54, 108, 176), pad_x=28, pad_y=11, anchor="mm")
            d.text((960, cy + 160), "欢迎各位芋友下载体验、点亮 Star 并分享给同好！", font=get_font(FONT_REG, 24), fill=PLUM_SOFT, anchor="mm")

        # 末尾 1.2s 柔和淡出到粉白
        if lt > 10.8:
            fade = Image.new("RGB", (W, H), PINK_BG)
            img = Image.blend(img, fade, clamp01((lt - 10.8) / 1.2))
        return img

    def render_frame_at(self, t: float) -> Image.Image:
        scenes = [
            (0.0, 10.0, "开场空降", self.scene_intro),
            (10.0, 24.0, "01 · 三造型全动作", self.scene_outfits),
            (24.0, 36.0, "02 · 8帧侧身散步", self.scene_walk),
            (36.0, 52.0, "03 · AI 气泡对话", self.scene_ai_bubble),
            (52.0, 68.0, "04 · B站与微博", self.scene_bili_weibo),
            (68.0, 84.0, "05 · 可扩展声音按钮", self.scene_soundboard),
            (84.0, 102.0, "06 · 伴侣与永存存档", self.scene_companion),
            (102.0, 116.0, "07 · 双版本下载", self.scene_download),
            (116.0, 128.0, "尾声 · 飞碟撤离", self.scene_outro),
        ]

        frame = None
        ch_lbl = ""
        for t0, t1, lbl, fn in scenes:
            if t < t1 or t1 >= DURATION:
                frame = fn(max(0.0, t - t0))
                ch_lbl = lbl
                break
        assert frame is not None

        # 简洁柔和交叉淡入淡出转场（避免刺眼闪白，保持可爱简洁质感）
        cuts = [10.0, 24.0, 36.0, 52.0, 68.0, 84.0, 102.0, 116.0]
        for ct in cuts:
            if abs(t - ct) < 0.25:
                alpha = 1.0 - abs(t - ct) / 0.25
                veil = Image.new("RGB", (W, H), PINK_BG)
                frame = Image.blend(frame, veil, alpha * 0.55)
                break

        d = ImageDraw.Draw(frame)
        draw_progress_bar(d, t, ch_lbl)

        if t < 0.4:
            fade = Image.new("RGB", (W, H), PINK_BG)
            frame = Image.blend(fade, frame, clamp01(t / 0.4))
        return frame


def main():
    t0 = time.time()
    renderer = PVRendererV2()
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(BGM_PATH),
        "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest",
        str(OUT_MP4),
    ]
    ffmpeg_log = PROMO_DIR / "ffmpeg_v2.log"
    print(f"Rendering {TOTAL_FRAMES} frames ({W}x{H} @ {FPS}fps, {DURATION:.0f}s) -> {OUT_MP4}", flush=True)
    with open(ffmpeg_log, "wb") as lf:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=lf)
        assert proc.stdin is not None
        try:
            for idx in range(TOTAL_FRAMES):
                frame = renderer.render_frame_at(idx / FPS)
                proc.stdin.write(frame.tobytes())
                if (idx + 1) % 360 == 0 or idx + 1 == TOTAL_FRAMES:
                    print(f"  Progress: {idx + 1}/{TOTAL_FRAMES} ({(idx + 1) * 100 // TOTAL_FRAMES}%) - {time.time() - t0:.1f}s", flush=True)
        finally:
            proc.stdin.close()
            ret = proc.wait()
    if ret != 0:
        err = ffmpeg_log.read_text(encoding="utf-8", errors="ignore") if ffmpeg_log.exists() else ""
        raise RuntimeError(f"FFmpeg failed ({ret}): {err[-1000:]}")
    ffmpeg_log.unlink(missing_ok=True)
    mb = OUT_MP4.stat().st_size / (1024 * 1024)
    print(f"PV_V2_DONE: {OUT_MP4} ({mb:.2f} MB) in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
