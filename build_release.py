# -*- coding: utf-8 -*-
"""
一键打包「小只芋桌宠」两个免 Python 的 Windows 发行版：
1. release_out/XiaozhiyuPet-v1.0.0-Portable-Win64.zip   （解压即用便携版）
2. release_out/XiaozhiyuPet-v1.0.0-Setup-Win64.exe      （图形化向导安装版）
"""

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
VERSION = "v1.0.0"
APP_EXE_NAME = "小只芋桌宠"
PORTABLE_ZIP_NAME = f"XiaozhiyuPet-{VERSION}-Portable-Win64.zip"
SETUP_EXE_NAME = f"XiaozhiyuPet-{VERSION}-Setup-Win64"

BUILD_DIR = APP_DIR / "build"
DIST_DIR = APP_DIR / "dist"
INST_BUILD_DIR = APP_DIR / "installer_build"
RELEASE_DIR = APP_DIR / "release_out"


def run_step(cmd, desc: str):
    print(f"\n==> {desc}", flush=True)
    res = subprocess.run(cmd, cwd=str(APP_DIR))
    if res.returncode != 0:
        raise RuntimeError(f"Step failed ({res.returncode}): {' '.join(map(str, cmd))}")


def zip_dir(src_dir: Path, out_zip: Path, root_prefix: str = ""):
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(src_dir.rglob("*")):
            rel = p.relative_to(src_dir)
            arc = (Path(root_prefix) / rel) if root_prefix else rel
            if p.is_dir():
                # 保留空的 voices 子文件夹结构
                zf.writestr(str(arc).replace("\\", "/") + "/", "")
            else:
                zf.write(p, str(arc).replace("\\", "/"))


def main():
    for d in (BUILD_DIR, DIST_DIR, INST_BUILD_DIR, RELEASE_DIR):
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    INST_BUILD_DIR.mkdir(parents=True, exist_ok=True)

    icon_ico = APP_DIR / "assets" / "app_icon.ico"

    # 1. PyInstaller 打包主程序（onedir 模式：启动极快、无临时解压延迟）
    run_step(
        [
            sys.executable, "-m", "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onedir",
            "--windowed",
            "--name", APP_EXE_NAME,
            "--icon", str(icon_ico),
            "--add-data", "assets;assets",
            "--hidden-import", "pystray._win32",
            "--hidden-import", "PIL._tkinter_finder",
            "--exclude-module", "cv2",
            "--exclude-module", "numpy",
            "--exclude-module", "imageio",
            "xiaozhiyu_pet.py",
        ],
        "打包主程序 (PyInstaller --onedir)",
    )

    portable_dir = DIST_DIR / APP_EXE_NAME
    if not (portable_dir / f"{APP_EXE_NAME}.exe").exists():
        raise FileNotFoundError("主程序 exe 未生成")

    # 2. 在便携版目录补充 assets、voices 空分类目录与使用说明
    #    (让用户直接就能看到 voices/ 和 assets/，方便放语音切片)
    dst_assets = portable_dir / "assets"
    if not dst_assets.exists():
        shutil.copytree(APP_DIR / "assets", dst_assets)

    voices_dst = portable_dir / "voices"
    voices_dst.mkdir(exist_ok=True)
    for cat in ("startup", "live", "headpat", "poke", "milktea", "gunner", "hooded", "reminder"):
        (voices_dst / cat).mkdir(exist_ok=True)
    readme_voice = APP_DIR / "voices" / "使用说明.txt"
    if readme_voice.exists():
        shutil.copy2(readme_voice, voices_dst / "使用说明.txt")

    (portable_dir / "使用说明.txt").write_text(
        "【小只芋 Windows 桌面宠物 · 解压即用便携版】\n\n"
        "1. 直接双击「小只芋桌宠.exe」即可启动（无需安装 Python，首次启动小只芋会开着飞碟空降桌面！）。\n"
        "2. 右键小只芋可切换三套官方造型、投喂奶茶、开启 B 站开播提醒、打开 AI 聊天与 5 大 AI 魔法。\n"
        "3. 如需接入自定义大模型（DeepSeek / 通义千问 / Gemini / 本地 Ollama 等），右键「💬 和小只芋 AI 聊天」->「⚙️ API 设置」填入自己的 Key 即可。\n"
        "4. 如需放小只芋原声语音包，把 .mp3 / .wav 切片放入本目录 voices/ 对应文件夹即可生效。\n"
        "5. 存档、便签与 AI 配置都会保存在本程序同级目录下，移动整个文件夹即可带走全部数据。\n",
        encoding="utf-8",
    )

    # 3. 打包【解压即用便携版 .zip】
    portable_zip = RELEASE_DIR / PORTABLE_ZIP_NAME
    print(f"\n==> 生成解压即用便携版: {portable_zip}", flush=True)
    zip_dir(portable_dir, portable_zip, root_prefix="小只芋桌宠")

    # 4. 生成给安装向导内嵌的 payload.zip（根目录直接为程序文件）
    payload_zip = INST_BUILD_DIR / "payload.zip"
    print(f"==> 生成安装向导内嵌载荷: {payload_zip}", flush=True)
    zip_dir(portable_dir, payload_zip, root_prefix="")

    # 5. PyInstaller 打包【安装即用 Setup.exe】（单文件图形化安装向导）
    run_step(
        [
            sys.executable, "-m", "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--windowed",
            "--distpath", str(RELEASE_DIR),
            "--workpath", str(INST_BUILD_DIR / "work"),
            "--specpath", str(INST_BUILD_DIR),
            "--name", SETUP_EXE_NAME,
            "--icon", str(icon_ico),
            "--add-data", f"{payload_zip};.",
            "--add-data", f"{APP_DIR / 'assets' / 'idle.png'};.",
            "--add-data", f"{icon_ico};.",
            "--hidden-import", "PIL._tkinter_finder",
            "--exclude-module", "cv2",
            "--exclude-module", "numpy",
            "--exclude-module", "imageio",
            "installer_app.py",
        ],
        "打包图形化安装向导 (PyInstaller --onefile Setup.exe)",
    )

    setup_exe = RELEASE_DIR / f"{SETUP_EXE_NAME}.exe"
    print("\n================ 打包完成 ================")
    print(f"1) 便携版 ZIP: {portable_zip} ({portable_zip.stat().st_size / (1024*1024):.2f} MB)")
    print(f"2) 安装版 EXE: {setup_exe} ({setup_exe.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
