# -*- coding: utf-8 -*-
"""
小只芋 Windows 桌面宠物 v1.1.0 图形化安装向导
打包为单文件 XiaozhiyuPet-v1.1.0-Setup-Win64.exe：
- 默认安装到 %LOCALAPPDATA%\\XiaozhiyuPet（无需管理员权限，声音按钮目录可自由扩展）
- 支持自定义安装路径、创建桌面快捷方式、开始菜单快捷方式、开机自启与一键启动
- 自动写入 Windows 控制面板/应用与功能卸载入口与卸载脚本
"""

import ctypes
import os
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
import winreg
import zipfile
from pathlib import Path
from tkinter import filedialog, messagebox

from PIL import Image, ImageTk

APP_NAME = "小只芋桌面宠物"
APP_VERSION = "1.1.0"
EXE_NAME = "小只芋桌宠.exe"
REG_UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\XiaozhiyuPet"
REG_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
REG_RUN_NAME = "XiaozhiyuDesktopPet"

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def get_bundle_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parent


def create_shortcut(lnk_path: Path, target_path: Path, work_dir: Path, icon_path: Path, desc: str = ""):
    """通过 Windows 原生 WScript.Shell 创建标准 .lnk 快捷方式（支持中文路径）"""
    lnk_path.parent.mkdir(parents=True, exist_ok=True)
    vbs_code = (
        'Set sh = CreateObject("WScript.Shell")\r\n'
        f'Set sc = sh.CreateShortcut("{lnk_path}")\r\n'
        f'sc.TargetPath = "{target_path}"\r\n'
        f'sc.WorkingDirectory = "{work_dir}"\r\n'
        f'sc.IconLocation = "{icon_path},0"\r\n'
        f'sc.Description = "{desc}"\r\n'
        "sc.Save\r\n"
    )
    fd, tmp_name = tempfile.mkstemp(suffix=".vbs")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(vbs_code.encode("utf-16"))
        subprocess.run(["wscript.exe", "//B", "//Nologo", tmp_name], check=False)
    finally:
        try:
            os.unlink(tmp_name)
        except Exception:
            pass


def write_uninstaller(install_dir: Path, desktop_lnk: Path, startmenu_dir: Path) -> Path:
    """生成干净的 GBK 卸载脚本并注册到 Windows「应用与功能」"""
    uninst_bat = install_dir / "卸载小只芋桌宠.bat"
    lines = [
        "@echo off",
        "title 卸载小只芋桌面宠物",
        "echo 正在停止小只芋桌面宠物进程...",
        f'taskkill /f /im "{EXE_NAME}" >nul 2>nul',
        "timeout /t 1 /nobreak >nul",
        "echo 正在移除快捷方式与注册表项...",
        f'del /f /q "{desktop_lnk}" >nul 2>nul',
        f'rmdir /s /q "{startmenu_dir}" >nul 2>nul',
        f'reg delete "HKCU\\{REG_RUN_KEY}" /v "{REG_RUN_NAME}" /f >nul 2>nul',
        f'reg delete "HKCU\\{REG_UNINSTALL_KEY}" /f >nul 2>nul',
        "echo 正在清理安装目录...",
        f'start "" cmd /c "timeout /t 2 /nobreak >nul & rmdir /s /q "{install_dir}""',
        "echo 小只芋桌面宠物已卸载完成（你的好感度与便签存档仍安全保存在 %%APPDATA%%\\XiaozhiyuPet，重装后自动恢复）！",
        "timeout /t 3 /nobreak >nul",
        "exit /b 0",
        "",
    ]
    uninst_bat.write_bytes("\r\n".join(lines).encode("gbk", errors="ignore"))

    icon_path = install_dir / "assets" / "app_icon.ico"
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_UNINSTALL_KEY) as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
            winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, "Xiaozhiyu Fan Project")
            winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(install_dir))
            if icon_path.exists():
                winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, str(icon_path))
            winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, f'cmd.exe /c "{uninst_bat}"')
            winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)
    except Exception:
        pass
    return uninst_bat


class InstallerWizard:
    def __init__(self):
        self.bundle_dir = get_bundle_dir()
        self.root = tk.Tk()
        self.root.title(f"{APP_NAME} v{APP_VERSION} · 安装向导")
        self.root.configure(bg="#FFF6FA")
        self.root.resizable(False, False)

        ico = self.bundle_dir / "app_icon.ico"
        if ico.exists():
            try:
                self.root.iconbitmap(str(ico))
            except Exception:
                pass

        dpi = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        pad = int(16 * dpi)

        # 顶部粉嫩欢迎横幅
        header = tk.Frame(self.root, bg="#FFE6F0", padx=pad, pady=int(14 * dpi))
        header.pack(fill=tk.X)

        idle_img = self.bundle_dir / "idle.png"
        self.avatar_photo = None
        if idle_img.exists():
            try:
                im = Image.open(idle_img).convert("RGBA")
                im.thumbnail((int(92 * dpi), int(92 * dpi)), Image.Resampling.LANCZOS)
                self.avatar_photo = ImageTk.PhotoImage(im)
                tk.Label(header, image=self.avatar_photo, bg="#FFE6F0").pack(side=tk.LEFT, padx=(0, int(14 * dpi)))
            except Exception:
                pass

        htxt = tk.Frame(header, bg="#FFE6F0")
        htxt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tk.Label(
            htxt,
            text=f"{APP_NAME} v{APP_VERSION}",
            font=("Microsoft YaHei UI", 14, "bold"),
            fg="#4A2535",
            bg="#FFE6F0",
            anchor="w",
        ).pack(fill=tk.X)
        tk.Label(
            htxt,
            text="把天使猫猫 & 冷酷枪女一起带回你的桌面！",
            font=("Microsoft YaHei UI", 9),
            fg="#7A495D",
            bg="#FFE6F0",
            anchor="w",
        ).pack(fill=tk.X, pady=(4, 0))
        tk.Label(
            htxt,
            text="内置三套官方造型 · 外星飞碟动画 · B站开播提醒 · 自定义大模型 AI 魔法",
            font=("Microsoft YaHei UI", 8),
            fg="#9C657C",
            bg="#FFE6F0",
            anchor="w",
        ).pack(fill=tk.X, pady=(2, 0))

        # 主配置卡片
        body = tk.Frame(self.root, bg="#FFFFFF", bd=1, relief="solid", padx=pad, pady=int(14 * dpi))
        body.pack(fill=tk.BOTH, expand=True, padx=pad, pady=int(12 * dpi))

        tk.Label(
            body,
            text="📁 安装位置（无需管理员权限，存档独立保存在 AppData 重装不清零）：",
            font=("Microsoft YaHei UI", 9, "bold"),
            fg="#4A2535",
            bg="#FFFFFF",
            anchor="w",
        ).pack(fill=tk.X)

        path_row = tk.Frame(body, bg="#FFFFFF")
        path_row.pack(fill=tk.X, pady=(6, int(10 * dpi)))

        default_dir = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "XiaozhiyuPet"
        self.dir_var = tk.StringVar(value=str(default_dir))
        self.entry_dir = tk.Entry(path_row, textvariable=self.dir_var, font=("Microsoft YaHei UI", 9), relief="solid", bd=1)
        self.entry_dir.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8), ipady=int(3 * dpi))

        tk.Button(
            path_row,
            text="浏览...",
            command=self._choose_dir,
            font=("Microsoft YaHei UI", 9),
            bg="#FFEBF2",
            fg="#4A2535",
            activebackground="#FFD2E3",
            bd=0,
            padx=int(12 * dpi),
            pady=int(4 * dpi),
            cursor="hand2",
        ).pack(side=tk.RIGHT)

        self.var_desktop = tk.BooleanVar(value=True)
        self.var_startmenu = tk.BooleanVar(value=True)
        self.var_autostart = tk.BooleanVar(value=False)
        self.var_launch = tk.BooleanVar(value=True)

        cb_style = {
            "font": ("Microsoft YaHei UI", 9),
            "fg": "#4A2535",
            "bg": "#FFFFFF",
            "activebackground": "#FFFFFF",
            "selectcolor": "#FFE6F0",
            "anchor": "w",
            "cursor": "hand2",
        }
        tk.Checkbutton(body, text="创建桌面快捷方式（推荐）", variable=self.var_desktop, **cb_style).pack(fill=tk.X, pady=2)
        tk.Checkbutton(body, text="创建开始菜单快捷方式与卸载入口", variable=self.var_startmenu, **cb_style).pack(fill=tk.X, pady=2)
        tk.Checkbutton(body, text="开机自动启动小只芋桌宠", variable=self.var_autostart, **cb_style).pack(fill=tk.X, pady=2)
        tk.Checkbutton(body, text="安装完成后立即召唤小只芋（飞碟空降！）", variable=self.var_launch, **cb_style).pack(fill=tk.X, pady=2)

        # 进度条与状态
        self.lbl_status = tk.Label(
            body,
            text="准备就绪，点击下方「立即安装」即可开始~",
            font=("Microsoft YaHei UI", 9),
            fg="#7A495D",
            bg="#FFFFFF",
            anchor="w",
        )
        self.lbl_status.pack(fill=tk.X, pady=(int(10 * dpi), 4))

        self.prog_h = max(14, int(14 * dpi))
        self.prog_canvas = tk.Canvas(body, width=int(420 * dpi), height=self.prog_h, bg="#FFEBF2", highlightthickness=0)
        self.prog_canvas.pack(fill=tk.X)
        self._draw_prog(0.0)

        # 底部操作按钮
        foot = tk.Frame(self.root, bg="#FFF6FA")
        foot.pack(fill=tk.X, padx=pad, pady=(0, pad))

        self.btn_install = tk.Button(
            foot,
            text="✨ 立即安装小只芋桌宠",
            command=self._start_install,
            font=("Microsoft YaHei UI", 10, "bold"),
            bg="#F26D94",
            fg="#FFFFFF",
            activebackground="#D95380",
            activeforeground="#FFFFFF",
            bd=0,
            padx=int(20 * dpi),
            pady=int(8 * dpi),
            cursor="hand2",
        )
        self.btn_install.pack(side=tk.RIGHT)

        self.btn_cancel = tk.Button(
            foot,
            text="取消",
            command=self.root.destroy,
            font=("Microsoft YaHei UI", 9),
            bg="#FFEBF2",
            fg="#5A3343",
            bd=0,
            padx=int(14 * dpi),
            pady=int(8 * dpi),
            cursor="hand2",
        )
        self.btn_cancel.pack(side=tk.RIGHT, padx=(0, 8))

        self.root.update_idletasks()
        w = max(int(520 * dpi), self.root.winfo_reqwidth() + int(20 * dpi))
        h = self.root.winfo_reqheight() + int(12 * dpi)
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.root.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")

    def _draw_prog(self, ratio: float):
        w = max(200, self.prog_canvas.winfo_width() or int(self.prog_canvas["width"]))
        self.prog_canvas.delete("all")
        self.prog_canvas.create_rectangle(0, 0, w, self.prog_h, fill="#FFE6F0", outline="")
        if ratio > 0:
            self.prog_canvas.create_rectangle(0, 0, max(8, int(w * min(1.0, ratio))), self.prog_h, fill="#F2729B", outline="")

    def _choose_dir(self):
        picked = filedialog.askdirectory(initialdir=self.dir_var.get(), title="选择小只芋桌宠安装目录")
        if picked:
            p = Path(picked)
            if p.name.lower() != "xiaozhiyupet":
                p = p / "XiaozhiyuPet"
            self.dir_var.set(str(p))

    def _start_install(self):
        target_str = self.dir_var.get().strip()
        if not target_str:
            messagebox.showwarning("提示", "请选择有效的安装目录！")
            return
        self.btn_install.config(state="disabled", text="正在安装中...")
        self.btn_cancel.config(state="disabled")
        threading.Thread(target=self._install_worker, args=(Path(target_str),), daemon=True).start()

    def _set_ui(self, status: str, ratio: float):
        self.root.after(0, lambda: (self.lbl_status.config(text=status), self._draw_prog(ratio)))

    def _install_worker(self, install_dir: Path):
        try:
            payload = self.bundle_dir / "payload.zip"
            if not payload.exists():
                raise FileNotFoundError("安装包内缺少程序数据 payload.zip")

            # 先尝试结束旧进程，避免覆盖 exe 时被占用
            self._set_ui("正在准备安装目录...", 0.05)
            subprocess.run(["taskkill", "/f", "/im", EXE_NAME], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            install_dir.mkdir(parents=True, exist_ok=True)

            with zipfile.ZipFile(payload, "r") as zf:
                members = zf.infolist()
                total = max(1, len(members))
                for idx, info in enumerate(members, 1):
                    # 保护用户已有存档与 API 密钥不被覆盖
                    fname = Path(info.filename).name.lower()
                    dst = install_dir / info.filename
                    if fname in ("pet_save.json", "pet_notes.json", "pet_ai_config.json", "pet_weibo_config.json") and dst.exists():
                        continue
                    zf.extract(info, install_dir)
                    if idx % 6 == 0 or idx == total:
                        pct = 0.08 + 0.78 * (idx / total)
                        self._set_ui(f"正在释放小只芋程序文件 ({idx}/{total})...", pct)

            exe_path = install_dir / EXE_NAME
            icon_path = install_dir / "assets" / "app_icon.ico"
            if not icon_path.exists():
                icon_path = exe_path

            desktop_dir = Path(os.environ.get("USERPROFILE", Path.home())) / "Desktop"
            desktop_lnk = desktop_dir / f"{APP_NAME}.lnk"
            startmenu_dir = Path(os.environ.get("APPDATA", Path.home())) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / APP_NAME

            self._set_ui("正在创建快捷方式与卸载入口...", 0.90)
            uninst_bat = write_uninstaller(install_dir, desktop_lnk, startmenu_dir)

            if self.var_desktop.get():
                create_shortcut(desktop_lnk, exe_path, install_dir, icon_path, "小只芋 Windows 桌面宠物")

            if self.var_startmenu.get():
                create_shortcut(startmenu_dir / f"{APP_NAME}.lnk", exe_path, install_dir, icon_path, "小只芋 Windows 桌面宠物")
                create_shortcut(startmenu_dir / "卸载小只芋桌宠.lnk", uninst_bat, install_dir, icon_path, "卸载小只芋桌面宠物")

            if self.var_autostart.get():
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                        winreg.SetValueEx(key, REG_RUN_NAME, 0, winreg.REG_SZ, f'"{exe_path}"')
                except Exception:
                    pass

            self._set_ui("🎉 安装完成！小只芋已准备好空降你的桌面啦~", 1.0)
            self.root.after(0, lambda: self._on_finish(exe_path))
        except Exception as exc:
            err = str(exc)
            self.root.after(0, lambda: self._on_error(err))

    def _on_finish(self, exe_path: Path):
        if self.var_launch.get() and exe_path.exists():
            try:
                subprocess.Popen([str(exe_path)], cwd=str(exe_path.parent))
            except Exception:
                pass
        messagebox.showinfo("安装成功", f"🎉 {APP_NAME} v{APP_VERSION} 已安装成功！\n\n安装目录：{exe_path.parent}")
        self.root.destroy()

    def _on_error(self, err: str):
        self.btn_install.config(state="normal", text="重新安装")
        self.btn_cancel.config(state="normal")
        self.lbl_status.config(text=f"安装出错：{err}", fg="#C9335E")
        messagebox.showerror("安装失败", f"安装过程中遇到错误：\n{err}")

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    InstallerWizard().run()
