# -*- coding: utf-8 -*-
"""
一键打包「小只芋桌宠」两个免 Python 的 Windows 发行版：
1. release_out/XiaozhiyuPet-v2.1.2-Portable-Win64.zip   （解压即用便携版）
2. release_out/XiaozhiyuPet-v2.1.2-Setup-Win64.exe      （图形化向导安装版）
"""

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
VERSION = "v2.1.2"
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
                # 保留空子文件夹结构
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
    # 注意：assets 与 soundboard 直接放在程序根目录供用户访问与扩展，不重复打进 _internal/（可省下 ~27.7 MB）
    run_step(
        [
            sys.executable, "-m", "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onedir",
            "--windowed",
            "--name", APP_EXE_NAME,
            "--icon", str(icon_ico),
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

    # 确保 _internal 下无重复的资源目录
    for dup_name in ("assets", "soundboard"):
        dup_dir = portable_dir / "_internal" / dup_name
        if dup_dir.exists():
            shutil.rmtree(dup_dir, ignore_errors=True)

    # 2. 在便携版根目录放入 assets、soundboard 声音按钮目录与使用说明
    dst_assets = portable_dir / "assets"
    if dst_assets.exists():
        shutil.rmtree(dst_assets, ignore_errors=True)
    shutil.copytree(APP_DIR / "assets", dst_assets)

    dst_soundboard = portable_dir / "soundboard"
    if (APP_DIR / "soundboard").exists():
        if dst_soundboard.exists():
            shutil.rmtree(dst_soundboard, ignore_errors=True)
        shutil.copytree(APP_DIR / "soundboard", dst_soundboard)

    (portable_dir / "使用说明.txt").write_text(
        "【小只芋 Windows 桌面宠物 v2.1.2 · 解压即用便携版】\n\n"
        "1. 直接双击「小只芋桌宠.exe」即可启动（无需安装 Python，首次启动小只芋会开着飞碟空降桌面！）。\n"
        "2. 内置 3 套统一二次元画风造型（天使猫猫 / 亚文化猫耳帽棒球棍 / 冷酷枪女）与 12 套 24 FPS 丝滑透明动图（待机 / 走路 / 拿手柄打游戏 / 各造型专属招牌动作）。\n"
        "3. 右键「🤫 静默模式」或在控制面板/系统托盘中，可自由勾选【🔇 禁言（不主动说话）】、【🔕 完全禁言（点击/互动也不弹气泡）】与【🧍 禁动作（不自主移动/做动作，仅响应手动互动动作）】，学习办公零打扰！\n"
        "4. 右键「🎲 休闲小游戏」可游玩【扫雷（初/中/高级，支持左右键同按快速排雷）】与【五子棋（15×15 人机对弈）】，输赢都会触发小只芋全三套造型的专属欢呼 / 委屈嘟嘴表情！\n"
        "5. 单击小只芋摸头听曼波，双击弹出空白聊天气泡与自定义大模型 AI 对话（右键「✨ AI 魔法」可打开完整聊天窗与 API 设置）。\n"
        "6. 如需扩展声音按钮，打开本目录 soundboard/ 文件夹，直接新建子文件夹并放入 .mp3/.wav 音频即可自动多出一个同名按钮！\n"
        "7. 好感度存档、便签、提醒、游戏纪录、AI 配置与微博登录状态默认安全保存在 %APPDATA%\\XiaozhiyuPet 目录下，后续覆盖更新或重装均不会清零好感度！\n",
        encoding="utf-8",
    )

    # 3. 打包【解压即用便携版 .zip】（内层目录使用纯 ASCII 名 XiaozhiyuPet，兼容旧版客户端自动更新）
    portable_zip = RELEASE_DIR / PORTABLE_ZIP_NAME
    print(f"\n==> 生成解压即用便携版: {portable_zip}", flush=True)
    zip_dir(portable_dir, portable_zip, root_prefix="XiaozhiyuPet")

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
