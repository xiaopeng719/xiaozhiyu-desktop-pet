# -*- coding: utf-8 -*-
"""
将生成的 6 张小只芋 Q 版立绘进行高精度透明抠图、去 JPEG 白边、
清理光环内部闭合背景孔洞，并统一对齐到 320x320 透明 PNG。
同时生成暗色背景质检图 qa_preview.png 便于肉眼验证。
"""

from collections import deque
from pathlib import Path
from PIL import Image, ImageDraw

BRAIN_DIR = Path(r"C:\Users\pemg\.gemini\antigravity\brain\616613f4-3ea2-4fcb-a745-92701b5b7807")
OUT_DIR = Path(r"d:\antigravity\新建文件夹\xiaozhiyu_pet\assets")
QA_PATH = BRAIN_DIR / "scratch" / "qa_preview.png"

SOURCES = {
    "idle": BRAIN_DIR / "xiaozhiyu_chibi_idle_1795966694684.jpg",
    "milktea": BRAIN_DIR / "xiaozhiyu_chibi_milktea_1795966795202.jpg",
    "gunner": BRAIN_DIR / "xiaozhiyu_chibi_gunner_1795966802387.jpg",
    "reading": BRAIN_DIR / "xiaozhiyu_chibi_reading_1795966832630.jpg",
    "sleepy": BRAIN_DIR / "xiaozhiyu_chibi_sleepy_1795966845966.jpg",
    "grabbed": BRAIN_DIR / "xiaozhiyu_chibi_grabbed_1795966826564.jpg",
}


def is_bg_white(r: int, g: int, b: int, thresh: int = 232) -> bool:
    return r >= thresh and g >= thresh and b >= thresh and (max(r, g, b) - min(r, g, b)) <= 22


def remove_background(img: Image.Image) -> Image.Image:
    rgba = img.convert("RGBA")
    w, h = rgba.size
    px = rgba.load()

    # 1. 从四边做 BFS 洪水填充，去除外部纯白背景
    visited = bytearray(w * h)
    bg_mask = bytearray(w * h)
    q = deque()

    def try_push(x: int, y: int):
        idx = y * w + x
        if visited[idx]:
            return
        r, g, b, _ = px[x, y]
        if is_bg_white(r, g, b, thresh=232):
            visited[idx] = 1
            bg_mask[idx] = 1
            q.append((x, y))

    for x in range(w):
        try_push(x, 0)
        try_push(x, h - 1)
    for y in range(h):
        try_push(0, y)
        try_push(w - 1, y)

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

    # 2. 清理头顶光环内部的纯白封闭孔洞（仅限定在顶部光环区域 y < 14.5%, x in [38%, 62%]）
    halo_y_max = int(h * 0.145)
    halo_x_min = int(w * 0.38)
    halo_x_max = int(w * 0.62)

    for y in range(int(h * 0.04), halo_y_max):
        for x in range(halo_x_min, halo_x_max):
            idx = y * w + x
            if bg_mask[idx]:
                continue
            r, g, b, _ = px[x, y]
            if r >= 242 and g >= 242 and b >= 242 and (max(r, g, b) - min(r, g, b)) <= 12:
                # 小范围 BFS 仅扩散高纯度白色区域，保证不会穿透深色光环描边
                comp = []
                cq = deque([(x, y)])
                seen_local = {idx}
                safe = True
                while cq:
                    lx, ly = cq.popleft()
                    comp.append((lx, ly))
                    if ly > int(h * 0.165) or lx < int(w * 0.35) or lx > int(w * 0.65):
                        safe = False
                        break
                    for nx, ny in ((lx - 1, ly), (lx + 1, ly), (lx, ly - 1), (lx, ly + 1)):
                        if 0 <= nx < w and 0 <= ny < h:
                            nidx = ny * w + nx
                            if nidx not in seen_local and not bg_mask[nidx]:
                                nr, ng, nb, _ = px[nx, ny]
                                if is_bg_white(nr, ng, nb, thresh=225):
                                    seen_local.add(nidx)
                                    cq.append((nx, ny))
                if safe and len(comp) < (w * h * 0.015):
                    for lx, ly in comp:
                        bg_mask[ly * w + lx] = 1

    # 3. 边缘去白边（迭代 3 轮：紧邻透明区的高亮低饱和像素设为透明，会在深紫棕色外描边前自动停止）
    for pass_idx in range(3):
        lum_thresh = 160 if pass_idx < 2 else 195
        to_clear = []
        for y in range(1, h - 1):
            row = y * w
            for x in range(1, w - 1):
                idx = row + x
                if bg_mask[idx]:
                    continue
                if (
                    bg_mask[idx - 1]
                    or bg_mask[idx + 1]
                    or bg_mask[idx - w]
                    or bg_mask[idx + w]
                ):
                    r, g, b, _ = px[x, y]
                    lum = (r + g + b) / 3.0
                    sat = max(r, g, b) - min(r, g, b)
                    if lum >= lum_thresh and sat <= 36:
                        to_clear.append(idx)
        for idx in to_clear:
            bg_mask[idx] = 1

    # 4. 应用透明通道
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

    # 清理缩放后的半透明灰白边缘，保留锐利深色贴纸轮廓
    rpx = resized.load()
    for y in range(nh):
        for x in range(nw):
            r, g, b, a = rpx[x, y]
            if a < 100:
                rpx[x, y] = (0, 0, 0, 0)
            elif a < 245:
                # 稍微加深边缘轮廓使其在深色和浅色壁纸上都干净利落
                lum = (r + g + b) / 3.0
                if lum > 195 and (max(r, g, b) - min(r, g, b)) < 35:
                    rpx[x, y] = (0, 0, 0, 0)
                else:
                    rpx[x, y] = (r, g, b, 255)

    canvas = Image.new("RGBA", (target_size, target_size), (0, 0, 0, 0))
    paste_x = (target_size - nw) // 2
    paste_y = target_size - pad_bottom - nh
    if paste_y < 6:
        paste_y = (target_size - nh) // 2
    canvas.paste(resized, (paste_x, paste_y), resized)
    return canvas


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    QA_PATH.parent.mkdir(parents=True, exist_ok=True)

    processed = {}
    for name, src_path in SOURCES.items():
        print(f"Processing {name} from {src_path.name} ...")
        img = Image.open(src_path)
        cutout = remove_background(img)
        norm = normalize_sprite(cutout, target_size=320, pad_bottom=10)
        out_path = OUT_DIR / f"{name}.png"
        norm.save(out_path, "PNG")
        processed[name] = norm

    # 生成暗色棋盘格背景质检图（3x2）
    cols, rows = 3, 2
    cell = 320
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
        sp = processed[name]
        qa.alpha_composite(sp, (c * cell, r * cell))
        draw.text((c * cell + 12, r * cell + 8), name, fill=(255, 220, 235, 255))

    qa.convert("RGB").save(QA_PATH, "PNG")
    print(f"Done! Saved sprites to {OUT_DIR} and QA preview to {QA_PATH}")


if __name__ == "__main__":
    main()
