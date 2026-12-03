# -*- coding: utf-8 -*-
"""
处理全新生成的两套官方形态立绘：
- assets/hooded.png : 白蓝 X 纽扣猫耳兜帽比心形态 (BV1DjMn6hE6y)
- assets/gunner.png : 完整直双马尾三周年冷酷枪女形态 (BV1CnB7BjETa)
自动透明抠图、去白边、清理发丝间极小闭合纯白缝隙，并与现有 320x320 脚底基线完全对齐。
"""

from collections import deque
from pathlib import Path
from PIL import Image, ImageDraw

BRAIN_DIR = Path(r"C:\Users\pemg\.gemini\antigravity\brain\616613f4-3ea2-4fcb-a745-92701b5b7807")
OUT_DIR = Path(r"d:\antigravity\新建文件夹\xiaozhiyu_pet\assets")
QA_PATH = BRAIN_DIR / "scratch" / "qa_preview_v3.png"

NEW_SOURCES = {
    "hooded": BRAIN_DIR / "xiaozhiyu_v3_hooded_1796035035379.jpg",
    "gunner": BRAIN_DIR / "xiaozhiyu_v3_twintails_gunner_1796035064168.jpg",
}


def is_bg_white(r: int, g: int, b: int, thresh: int = 232) -> bool:
    return r >= thresh and g >= thresh and b >= thresh and (max(r, g, b) - min(r, g, b)) <= 20


def cutout_clean(img: Image.Image, extra_seeds=None) -> Image.Image:
    rgba = img.convert("RGBA")
    w, h = rgba.size
    px = rgba.load()

    visited = bytearray(w * h)
    bg_mask = bytearray(w * h)
    q = deque()

    def try_push(x: int, y: int, thresh: int = 232):
        if not (0 <= x < w and 0 <= y < h):
            return
        idx = y * w + x
        if visited[idx]:
            return
        r, g, b, _ = px[x, y]
        if is_bg_white(r, g, b, thresh=thresh):
            visited[idx] = 1
            bg_mask[idx] = 1
            q.append((x, y))

    for x in range(w):
        try_push(x, 0)
        try_push(x, h - 1)
    for y in range(h):
        try_push(0, y)
        try_push(w - 1, y)

    # 若有指定的发丝/枪械闭合背景缝隙种子点（比例坐标），且该点确为纯白，也一并抠除
    if extra_seeds:
        for fx, fy in extra_seeds:
            sx, sy = int(w * fx), int(h * fy)
            try_push(sx, sy, thresh=240)

    while q:
        cx, cy = q.popleft()
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < w and 0 <= ny < h:
                idx = ny * w + nx
                if not visited[idx]:
                    r, g, b, _ = px[nx, ny]
                    if is_bg_white(r, g, b, thresh=226):
                        visited[idx] = 1
                        bg_mask[idx] = 1
                        q.append((nx, ny))

    # 3 轮边缘去白边（停在深紫棕外轮廓之前）
    for pass_idx in range(3):
        lum_thresh = 162 if pass_idx < 2 else 196
        to_clear = []
        for y in range(1, h - 1):
            row = y * w
            for x in range(1, w - 1):
                idx = row + x
                if bg_mask[idx]:
                    continue
                if bg_mask[idx - 1] or bg_mask[idx + 1] or bg_mask[idx - w] or bg_mask[idx + w]:
                    r, g, b, _ = px[x, y]
                    lum = (r + g + b) / 3.0
                    sat = max(r, g, b) - min(r, g, b)
                    if lum >= lum_thresh and sat <= 34:
                        to_clear.append(idx)
        for idx in to_clear:
            bg_mask[idx] = 1

    for y in range(h):
        row = y * w
        for x in range(w):
            if bg_mask[row + x]:
                px[x, y] = (0, 0, 0, 0)

    return rgba


def normalize_sprite(rgba: Image.Image, target_size: int = 320, pad_bottom: int = 10) -> Image.Image:
    bbox = rgba.getbbox()
    if not bbox:
        return rgba.resize((target_size, target_size), Image.Resampling.LANCZOS)
    cropped = rgba.crop(bbox)
    cw, ch = cropped.size
    max_dim = target_size - 20
    scale = min(max_dim / cw, max_dim / ch)
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))
    resized = cropped.resize((nw, nh), Image.Resampling.LANCZOS)

    rpx = resized.load()
    for y in range(nh):
        for x in range(nw):
            r, g, b, a = rpx[x, y]
            if a < 105:
                rpx[x, y] = (0, 0, 0, 0)
            elif a < 245:
                lum = (r + g + b) / 3.0
                if lum > 195 and (max(r, g, b) - min(r, g, b)) < 34:
                    rpx[x, y] = (0, 0, 0, 0)
                else:
                    rpx[x, y] = (r, g, b, 255)

    canvas = Image.new("RGBA", (target_size, target_size), (0, 0, 0, 0))
    px = (target_size - nw) // 2
    py = target_size - pad_bottom - nh
    if py < 6:
        py = (target_size - nh) // 2
    canvas.paste(resized, (px, py), resized)
    return canvas


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    QA_PATH.parent.mkdir(parents=True, exist_ok=True)

    # 对 gunner 双马尾与侧发之间的极小闭合白缝给一个精准种子点检查
    seeds_map = {
        "hooded": [],
        "gunner": [(0.32, 0.44), (0.315, 0.47), (0.695, 0.48), (0.555, 0.61)],
    }

    processed = {}
    for name, src in NEW_SOURCES.items():
        print(f"Cutting out {name} from {src.name} ...")
        im = Image.open(src)
        cut = cutout_clean(im, extra_seeds=seeds_map.get(name))
        norm = normalize_sprite(cut, target_size=320, pad_bottom=10)
        norm.save(OUT_DIR / f"{name}.png", "PNG")
        processed[name] = norm

    # 对比图：将 idle + 新 hooded + 新 gunner 并排放在暗色棋盘格上质检
    cell = 320
    qa = Image.new("RGBA", (cell * 3, cell), (35, 38, 52, 255))
    draw = ImageDraw.Draw(qa)
    sq = 16
    for y in range(0, qa.height, sq):
        for x in range(0, qa.width, sq):
            if ((x // sq) + (y // sq)) % 2 == 0:
                draw.rectangle([x, y, x + sq - 1, y + sq - 1], fill=(48, 52, 70, 255))

    items = [
        ("idle (天使猫猫)", Image.open(OUT_DIR / "idle.png").convert("RGBA")),
        ("hooded (猫耳兜帽)", processed["hooded"]),
        ("gunner (双马尾枪女)", processed["gunner"]),
    ]
    for idx, (label, sp) in enumerate(items):
        qa.alpha_composite(sp, (idx * cell, 0))
        draw.text((idx * cell + 12, 8), label, fill=(255, 220, 235, 255))

    qa.convert("RGB").save(QA_PATH, "PNG")
    print(f"Done! QA preview saved to {QA_PATH}")


if __name__ == "__main__":
    main()
