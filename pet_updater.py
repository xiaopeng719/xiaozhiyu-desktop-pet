# -*- coding: utf-8 -*-
"""
小只芋 Windows 桌面宠物自动检查更新与解压覆盖安装模块：
- 定期（默认每 6 小时 + 启动 12 秒后）与手动检查网页端 /downloads/version.json 版本号
- 发现新版本后弹窗提示，支持一键下载最新 Portable.zip、校验 SHA-256、自动解压覆盖当前安装目录并重启
- 所有用户存档位于 %APPDATA%\\XiaozhiyuPet，覆盖安装不会丢失好感度与配置
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from pet_ui import THEME, CardFrame, PillButton, PillProgressBar, apply_window_theme, get_dpi

APP_VERSION = "2.1.2"
DEFAULT_UPDATE_URL = "https://xzy.loc.cc/downloads/version.json"
UPDATE_POLL_INTERVAL_MS = 6 * 60 * 60 * 1000  # 每 6 小时定期检查一次


def parse_version(ver: str) -> Tuple[int, ...]:
    nums = re.findall(r"\d+", str(ver or ""))
    if not nums:
        return (0,)
    return tuple(int(x) for x in nums)


def is_newer_version(remote_ver: str, local_ver: str = APP_VERSION) -> bool:
    r = parse_version(remote_ver)
    l = parse_version(local_ver)
    max_len = max(len(r), len(l))
    r_pad = r + (0,) * (max_len - len(r))
    l_pad = l + (0,) * (max_len - len(l))
    return r_pad > l_pad


def format_size(size_bytes: int) -> str:
    if not size_bytes or size_bytes <= 0:
        return "未知大小"
    mb = size_bytes / (1024 * 1024)
    if mb >= 1:
        return f"{mb:.1f} MB"
    return f"{size_bytes / 1024:.0f} KB"


def format_speed(bytes_per_sec: float) -> str:
    if bytes_per_sec >= 1024 * 1024:
        return f"{bytes_per_sec / (1024 * 1024):.2f} MB/s"
    if bytes_per_sec >= 1024:
        return f"{bytes_per_sec / 1024:.0f} KB/s"
    return f"{max(0, int(bytes_per_sec))} B/s"


def format_eta(seconds: float) -> str:
    sec = max(1, int(round(seconds)))
    if sec < 60:
        return f"{sec}秒"
    m, s = divmod(sec, 60)
    if m < 60:
        return f"{m}分{s:02d}秒"
    h, m = divmod(m, 60)
    return f"{h}小时{m}分"


class PetUpdater:
    def __init__(
        self,
        root: tk.Tk,
        app_dir: Path,
        data_dir: Path,
        dispatch: Callable[[Callable], None],
        say: Callable[[str, int], None],
        on_quit_for_update: Callable[[], None],
    ):
        self.root = root
        self.app_dir = Path(app_dir).resolve()
        self.data_dir = Path(data_dir).resolve()
        self.dispatch = dispatch
        self.say = say
        self.on_quit_for_update = on_quit_for_update

        self.config_path = self.data_dir / "pet_update_config.json"
        self.config = self._load_config()
        self._checking = False
        self._downloading = False
        self._win: Optional[tk.Toplevel] = None
        self._last_notified_version: str = ""

    def _load_config(self) -> Dict:
        default = {
            "update_url": DEFAULT_UPDATE_URL,
            "auto_check": True,
        }
        if self.config_path.exists():
            try:
                loaded = json.loads(self.config_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    old_url = str(loaded.get("update_url") or "").strip()
                    if old_url in (
                        "",
                        "http://localhost:8765/downloads/version.json",
                        "http://127.0.0.1:8765/downloads/version.json",
                    ):
                        loaded["update_url"] = DEFAULT_UPDATE_URL
                    default.update(loaded)
            except Exception:
                pass
        return default

    def save_config(self):
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            self.config_path.write_text(
                json.dumps(self.config, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    @property
    def update_url(self) -> str:
        return str(self.config.get("update_url") or DEFAULT_UPDATE_URL).strip()

    def fetch_manifest(self, url: Optional[str] = None) -> Dict:
        target = (url or self.update_url).strip()
        req = urllib.request.Request(
            target,
            headers={
                "User-Agent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) XiaozhiyuPet/{APP_VERSION}",
                "Cache-Control": "no-cache",
            },
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read().decode("utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict) or not data.get("version"):
            raise ValueError("版本清单格式无效（缺少 version 字段）")
        return data

    def check_async(self, manual: bool = False):
        if self._checking or self._downloading:
            if manual:
                self.say("正在检查或下载更新中，请稍等一下哦～", 3000)
            return
        if not manual and not self.config.get("auto_check", True):
            return

        self._checking = True
        if manual:
            self.say("正在连接网页检查最新版本… 🔄", 3500)

        def worker():
            try:
                manifest = self.fetch_manifest()
                remote_ver = str(manifest.get("version", "")).strip()
                has_update = is_newer_version(remote_ver, APP_VERSION)

                def on_done():
                    self._checking = False
                    if has_update:
                        if manual or remote_ver != self._last_notified_version:
                            self._last_notified_version = remote_ver
                            self.say(f"发现新版本 v{remote_ver}！快来看看要不要更新吧 ✨", 5500)
                            self.show_update_dialog(manifest, has_update=True)
                    elif manual:
                        self.say(f"当前已是最新版本 v{APP_VERSION} 啦 ✨", 4500)

                self.dispatch(on_done)
            except Exception:

                def on_err():
                    self._checking = False
                    if manual:
                        self.say("检查更新失败啦，请检查网络后稍后再试～", 4500)

                self.dispatch(on_err)

        threading.Thread(target=worker, daemon=True).start()

    def show_update_dialog(
        self,
        manifest: Optional[Dict],
        has_update: bool = False,
        error_msg: str = "",
    ):
        if self._win and tk.Toplevel.winfo_exists(self._win):
            self._win.destroy()

        dpi = get_dpi(self.root)
        win = tk.Toplevel(self.root)
        win.withdraw()
        self._win = win
        win.title("小只芋桌宠 · 检查更新")
        icon_path = self.app_dir / "assets" / "app_icon.ico"
        apply_window_theme(win, icon_path=icon_path if icon_path.exists() else None, topmost=True)
        win.resizable(False, False)

        pad = int(14 * dpi)
        card = CardFrame(
            win,
            bg=THEME["card"],
            border=THEME["card_border"],
            padx=int(14 * dpi),
            pady=int(12 * dpi),
        )
        card.pack(fill=tk.BOTH, expand=True, padx=pad, pady=pad)

        remote_ver = str(manifest.get("version", APP_VERSION)) if manifest else "未知"
        release_date = str(manifest.get("releaseDate", "")) if manifest else ""

        if error_msg:
            head_txt = "⚠️ 无法连接更新服务器"
            sub_txt = f"当前版本：v{APP_VERSION} · 错误：{error_msg}"
        elif has_update:
            head_txt = f"🎉 发现新版本 v{remote_ver}！"
            sub_txt = f"当前版本：v{APP_VERSION}  →  最新版：v{remote_ver}" + (f"（{release_date}）" if release_date else "")
        else:
            head_txt = f"✨ 当前已是最新版本 v{APP_VERSION}"
            sub_txt = f"网页端最新：v{remote_ver}" + (f"（{release_date}）" if release_date else "")

        tk.Label(
            card.body,
            text=head_txt,
            font=(THEME["font"], 12, "bold"),
            fg=THEME["accent"] if has_update else THEME["ink"],
            bg=THEME["card"],
            anchor="w",
        ).pack(fill=tk.X)

        tk.Label(
            card.body,
            text=sub_txt,
            font=(THEME["font"], 9),
            fg=THEME["ink_muted"],
            bg=THEME["card"],
            anchor="w",
            wraplength=int(410 * dpi),
            justify="left",
        ).pack(fill=tk.X, pady=(int(4 * dpi), int(10 * dpi)))

        # Notes
        notes = (manifest or {}).get("notes") or []
        if notes:
            notes_text = "\n".join(f"• {line}" for line in notes[:6])
            tk.Label(
                card.body,
                text=notes_text,
                font=(THEME["font"], 9),
                fg=THEME["ink"],
                bg=THEME["bg"],
                justify="left",
                anchor="w",
                padx=int(10 * dpi),
                pady=int(8 * dpi),
                wraplength=int(390 * dpi),
            ).pack(fill=tk.X, pady=(0, int(10 * dpi)))

        # Update source URL setting
        url_row = tk.Frame(card.body, bg=THEME["card"])
        url_row.pack(fill=tk.X, pady=(0, int(8 * dpi)))
        tk.Label(
            url_row,
            text="更新清单地址：",
            font=(THEME["font"], 8, "bold"),
            fg=THEME["ink_muted"],
            bg=THEME["card"],
        ).pack(anchor="w")

        url_var = tk.StringVar(value=self.update_url)
        url_entry = tk.Entry(
            url_row,
            textvariable=url_var,
            font=("Consolas", 9),
            bg=THEME["input_bg"],
            fg=THEME["ink"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=THEME["input_border"],
            highlightcolor=THEME["input_focus"],
        )
        url_entry.pack(fill=tk.X, ipady=int(4 * dpi), pady=(int(3 * dpi), 0))

        auto_var = tk.BooleanVar(value=bool(self.config.get("auto_check", True)))
        tk.Checkbutton(
            card.body,
            text="启动后及每 6 小时自动检查网页新版本",
            variable=auto_var,
            font=(THEME["font"], 8),
            bg=THEME["card"],
            fg=THEME["ink_muted"],
            activebackground=THEME["card"],
            selectcolor=THEME["card"],
        ).pack(anchor="w", pady=(0, int(8 * dpi)))

        # Progress bar & status
        prog_bar = PillProgressBar(card.body, height=int(12 * dpi), bg=THEME["card"])
        prog_bar.pack(fill=tk.X, pady=(int(2 * dpi), int(4 * dpi)))
        prog_bar.set_ratio(0.0)

        status_var = tk.StringVar(
            value="点击下方按钮将自动下载最新版便携包、解压覆盖安装并重启。" if has_update else "可修改上方地址后点击「重新检查」。"
        )
        tk.Label(
            card.body,
            textvariable=status_var,
            font=(THEME["font"], 8),
            fg=THEME["ink_muted"],
            bg=THEME["card"],
            anchor="w",
            wraplength=int(400 * dpi),
            justify="left",
        ).pack(fill=tk.X, pady=(0, int(10 * dpi)))

        btn_row = tk.Frame(card.body, bg=THEME["card"])
        btn_row.pack(fill=tk.X)

        def save_settings():
            new_url = url_var.get().strip() or DEFAULT_UPDATE_URL
            self.config["update_url"] = new_url
            self.config["auto_check"] = bool(auto_var.get())
            self.save_config()

        def on_recheck():
            save_settings()
            win.destroy()
            self.check_async(manual=True)

        def on_start_update():
            if not manifest or self._downloading:
                return
            save_settings()
            self._start_download_and_install(manifest, prog_bar, status_var, win)

        if has_update and manifest:
            portable = manifest.get("portable") or {}
            sz_str = portable.get("sizeLabel") or format_size(int(portable.get("sizeBytes") or 0))
            PillButton(
                btn_row,
                text=f"⬇️ 下载 v{remote_ver} 并自动覆盖安装 ({sz_str})",
                command=on_start_update,
                variant="primary",
                font_size=9,
                bold=True,
                padx=int(12 * dpi),
                pady=int(7 * dpi),
                radius=10,
                parent_bg=THEME["card"],
            ).pack(side=tk.LEFT, padx=(0, int(8 * dpi)))

        PillButton(
            btn_row,
            text="🔄 重新检查",
            command=on_recheck,
            variant="soft",
            font_size=9,
            bold=False,
            padx=int(10 * dpi),
            pady=int(7 * dpi),
            radius=10,
            parent_bg=THEME["card"],
        ).pack(side=tk.LEFT, padx=(0, int(8 * dpi)))

        PillButton(
            btn_row,
            text="稍后再说",
            command=lambda: (save_settings(), win.destroy()),
            variant="ghost",
            font_size=9,
            bold=False,
            padx=int(10 * dpi),
            pady=int(7 * dpi),
            radius=10,
            parent_bg=THEME["card"],
        ).pack(side=tk.RIGHT)

        win.update_idletasks()
        w = max(int(450 * dpi), win.winfo_reqwidth() + int(16 * dpi))
        h = win.winfo_reqheight() + int(12 * dpi)
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        win.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")
        win.deiconify()
        win.lift()

    def _download_package(
        self,
        download_url: str,
        zip_path: Path,
        work_dir: Path,
        expected_total: int,
        set_ui: Callable[[float, str], None],
    ) -> str:
        """
        支持 HTTP Range 智能多线程分块下载（带断点重试 + 实时速度/预计剩余时间显示）：
        - 若服务端返回 x-pet-download-limit / x-pet-download-used，则自动按剩余免限速额度并发（最多 3 线程），避免触发限速；
        - 若服务端无次数限制且支持 Range，自动 4 线程并发下载；
        - 若服务端不支持 Range 或文件 <= 2 MB，自动无缝退回单流下载。
        返回下载完成后的文件 SHA-256（大写十六进制）。
        """
        ua = f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) XiaozhiyuPet/{APP_VERSION}"
        progress_lock = threading.Lock()
        state = {
            "done": 0,
            "total": max(0, int(expected_total or 0)),
            "threads": 1,
            "start_ts": time.monotonic(),
            "last_ui_ts": 0.0,
        }

        def report_progress(delta: int, force: bool = False):
            with progress_lock:
                state["done"] = max(0, state["done"] + delta)
                now = time.monotonic()
                if not force and (now - state["last_ui_ts"]) < 0.25:
                    return
                state["last_ui_ts"] = now
                done = state["done"]
                total = state["total"]
                threads = state["threads"]
                elapsed = max(0.05, now - state["start_ts"])

            speed = done / elapsed
            speed_txt = format_speed(speed)
            th_txt = f" ({threads}线程)" if threads > 1 else ""
            if total > 0:
                pct = min(0.82, (done / total) * 0.82)
                pct_int = min(100, int(done * 100 / total))
                eta_txt = ""
                if speed > 1024 and done < total:
                    eta_txt = f" · 剩余约 {format_eta((total - done) / speed)}"
                set_ui(
                    pct,
                    f"正在下载更新包{th_txt}… {format_size(done)} / {format_size(total)} ({pct_int}%) · {speed_txt}{eta_txt}",
                )
            else:
                set_ui(0.2, f"正在下载更新包… {format_size(done)} · {speed_txt}")

        def stream_single(resp) -> str:
            hdr_total = int(resp.headers.get("Content-Length") or 0)
            if hdr_total > 0:
                with progress_lock:
                    state["total"] = hdr_total
            sha = hashlib.sha256()
            with open(zip_path, "wb") as out_f:
                while True:
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    out_f.write(chunk)
                    sha.update(chunk)
                    report_progress(len(chunk))
            report_progress(0, force=True)
            return sha.hexdigest().upper()

        # 小文件直接单流下载
        if expected_total <= 2 * 1024 * 1024:
            req = urllib.request.Request(download_url, headers={"User-Agent": ua})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return stream_single(resp)

        # 发送首段 Range 请求（零额外 HEAD 探测，不浪费服务端下载次数）
        part0_end = max(1024 * 1024, expected_total // 3) - 1
        req0 = urllib.request.Request(
            download_url,
            headers={"User-Agent": ua, "Range": f"bytes=0-{part0_end}"},
        )
        resp0 = urllib.request.urlopen(req0, timeout=60)
        status0 = getattr(resp0, "status", None) or resp0.getcode()

        if status0 != 206:
            with resp0:
                return stream_single(resp0)

        # 解析 Content-Range 获取准确总大小
        cr = str(resp0.headers.get("Content-Range") or "")
        m_cr = re.search(r"bytes\s+\d+-(\d+)/(\d+)", cr)
        if m_cr:
            actual_part0_end = int(m_cr.group(1))
            total_size = int(m_cr.group(2))
        else:
            actual_part0_end = part0_end
            total_size = expected_total

        with progress_lock:
            state["total"] = total_size

        # 根据服务端限额响应头智能决定并发数（绝不主动触发限速）
        limit_hdr = resp0.headers.get("x-pet-download-limit")
        used_hdr = resp0.headers.get("x-pet-download-used")
        throttled_hdr = str(resp0.headers.get("x-pet-throttled") or "0").strip()
        if limit_hdr is not None and used_hdr is not None:
            try:
                remaining = max(0, int(limit_hdr) - int(used_hdr))
            except ValueError:
                remaining = 0
            extra_threads = 1 if (throttled_hdr == "1" or remaining <= 0) else min(3, remaining)
        else:
            extra_threads = 3  # 无次数限制时总计 4 线程并发

        ranges: List[Tuple[int, int, int]] = [(0, 0, actual_part0_end)]
        rem_start = actual_part0_end + 1
        if rem_start < total_size:
            rem_bytes = total_size - rem_start
            n_extra = max(1, min(extra_threads, rem_bytes))
            step = rem_bytes // n_extra
            for i in range(n_extra):
                s = rem_start + i * step
                e = (total_size - 1) if i == n_extra - 1 else (s + step - 1)
                ranges.append((i + 1, s, e))

        with progress_lock:
            state["threads"] = len(ranges)

        parts_dir = work_dir / "parts"
        parts_dir.mkdir(parents=True, exist_ok=True)
        part_paths = {idx: parts_dir / f"part_{idx}.bin" for idx, _, _ in ranges}

        def download_part(idx: int, start: int, end: int, initial_resp=None):
            target = part_paths[idx]
            expected_len = end - start + 1
            got = 0
            resp = initial_resp
            last_err: Optional[Exception] = None

            for attempt in range(3):
                try:
                    if resp is None:
                        cur_start = start + got
                        req = urllib.request.Request(
                            download_url,
                            headers={"User-Agent": ua, "Range": f"bytes={cur_start}-{end}"},
                        )
                        resp = urllib.request.urlopen(req, timeout=60)
                        st = getattr(resp, "status", None) or resp.getcode()
                        if st != 206:
                            raise RuntimeError(f"分块 {idx} 未返回 206 Partial Content (HTTP {st})")

                    mode = "ab" if got > 0 else "wb"
                    with resp, open(target, mode) as out_f:
                        while got < expected_len:
                            chunk = resp.read(min(256 * 1024, expected_len - got))
                            if not chunk:
                                break
                            out_f.write(chunk)
                            got += len(chunk)
                            report_progress(len(chunk))
                    resp = None

                    if got == expected_len:
                        return
                    last_err = RuntimeError(f"分块 {idx} 读取不完整 ({got}/{expected_len})")
                except Exception as exc:
                    last_err = exc
                    if resp is not None:
                        try:
                            resp.close()
                        except Exception:
                            pass
                        resp = None
                    if attempt < 2:
                        time.sleep(0.8 * (attempt + 1))

            raise last_err or RuntimeError(f"分块 {idx} 下载失败")

        with ThreadPoolExecutor(max_workers=len(ranges)) as pool:
            futures = []
            for idx, start, end in ranges:
                init_r = resp0 if idx == 0 else None
                futures.append(pool.submit(download_part, idx, start, end, init_r))
            for fut in as_completed(futures):
                fut.result()

        report_progress(0, force=True)
        set_ui(0.84, "下载完成，正在合并并校验文件完整性…")

        sha = hashlib.sha256()
        written = 0
        with open(zip_path, "wb") as dst_f:
            for idx, _, _ in ranges:
                p = part_paths[idx]
                with open(p, "rb") as src_f:
                    while True:
                        buf = src_f.read(1024 * 1024)
                        if not buf:
                            break
                        dst_f.write(buf)
                        sha.update(buf)
                        written += len(buf)
                try:
                    p.unlink()
                except Exception:
                    pass

        if written != total_size:
            raise RuntimeError(f"更新包合并大小异常 ({written} / {total_size})")
        return sha.hexdigest().upper()

    def _start_download_and_install(
        self,
        manifest: Dict,
        prog_bar: PillProgressBar,
        status_var: tk.StringVar,
        win: tk.Toplevel,
    ):
        portable = manifest.get("portable") or {}
        rel_url = portable.get("url") or ""
        if not rel_url:
            status_var.set("❌ 更新清单中缺少便携版 zip 下载地址")
            return

        download_url = urllib.parse.urljoin(self.update_url, rel_url)
        expected_sha = str(portable.get("sha256") or "").strip().upper()
        expected_total = int(portable.get("sizeBytes") or 0)
        self._downloading = True

        def set_ui(pct: float, msg: str):
            def _u():
                if tk.Toplevel.winfo_exists(win):
                    prog_bar.set_ratio(max(0.0, min(1.0, pct)))
                    status_var.set(msg)
            self.dispatch(_u)

        def worker():
            work_dir = Path(tempfile.gettempdir()) / "XiaozhiyuPetUpdate"
            try:
                if work_dir.exists():
                    shutil.rmtree(work_dir, ignore_errors=True)
                work_dir.mkdir(parents=True, exist_ok=True)
                zip_path = work_dir / "update_package.zip"

                set_ui(0.02, f"正在连接服务器下载…")
                actual_sha = self._download_package(
                    download_url=download_url,
                    zip_path=zip_path,
                    work_dir=work_dir,
                    expected_total=expected_total,
                    set_ui=set_ui,
                )
                if expected_sha and actual_sha != expected_sha:
                    raise RuntimeError("更新包 SHA-256 校验不一致，已取消安装以保护本地文件")

                set_ui(0.88, "校验通过，正在解压更新包…")
                extract_dir = work_dir / "extracted"
                with zipfile.ZipFile(zip_path, "r") as zf:
                    zf.extractall(extract_dir)

                # 自动识别单层根目录（如 小只芋桌宠/）
                children = [p for p in extract_dir.iterdir()]
                payload_root = children[0] if len(children) == 1 and children[0].is_dir() else extract_dir

                set_ui(0.95, "解压完成，正在启动自动覆盖安装并重启…")
                self._launch_apply_script(payload_root, work_dir)

                def finish_and_exit():
                    self._downloading = False
                    if tk.Toplevel.winfo_exists(win):
                        win.destroy()
                    self.on_quit_for_update()

                self.dispatch(finish_and_exit)
            except Exception as exc:
                self._downloading = False
                set_ui(0.0, f"❌ 更新失败：{exc}")

        threading.Thread(target=worker, daemon=True).start()

    def _launch_apply_script(self, payload_root: Path, work_dir: Path):
        """
        使用 UTF-8 BOM PowerShell 隐藏脚本执行覆盖更新与重启：
        - 原生完整支持中文路径与中文 exe 名（彻底解决 cmd.exe 按 GBK 解析 UTF-8 吃掉引号/点号的问题）
        - 仅传 CREATE_NO_WINDOW + -WindowStyle Hidden + DEVNULL，绝不弹出黑框或 Windows Terminal
        - 优雅等待旧进程退出，超时自动强停以释放文件锁，逐文件带重试覆盖并保护用户配置，完成后自动重启
        """
        pid = os.getpid()
        target_dir = self.app_dir
        is_frozen = bool(getattr(sys, "frozen", False))

        def _ps_quote(val: str) -> str:
            return "'" + str(val).replace("'", "''") + "'"

        if is_frozen:
            exe_path = str(target_dir / Path(sys.executable).name)
            relaunch_ps = f"Start-Process -FilePath {_ps_quote(exe_path)} -WorkingDirectory $DstDir"
        else:
            py_exe = str(sys.executable)
            script_path = str(target_dir / "xiaozhiyu_pet.py")
            relaunch_ps = (
                f"Start-Process -FilePath {_ps_quote(py_exe)} "
                f"-ArgumentList @({_ps_quote(script_path)}) -WorkingDirectory $DstDir"
            )

        ps1_path = work_dir / "apply_update.ps1"
        ps1_content = "\r\n".join([
            "$ErrorActionPreference = 'Stop'",
            f"$OldPid = {pid}",
            f"$SrcDir = {_ps_quote(str(payload_root))}",
            f"$DstDir = {_ps_quote(str(target_dir))}",
            f"$WorkDir = {_ps_quote(str(work_dir))}",
            "$Protected = @('pet_save.json','pet_notes.json','pet_ai_config.json','pet_weibo_config.json','pet_update_config.json')",
            "",
            "# 1. 等待旧进程退出（最多 8 秒，超时强制结束释放文件锁）",
            "for ($i = 0; $i -lt 16; $i++) {",
            "    if (-not (Get-Process -Id $OldPid -ErrorAction SilentlyContinue)) { break }",
            "    Start-Sleep -Milliseconds 500",
            "}",
            "if (Get-Process -Id $OldPid -ErrorAction SilentlyContinue) {",
            "    Stop-Process -Id $OldPid -Force -ErrorAction SilentlyContinue",
            "    Start-Sleep -Milliseconds 600",
            "}",
            "",
            "# 2. 递归覆盖复制全部更新文件（保护用户个人存档，单文件失败自动重试）",
            "$copyFailed = $false",
            "try {",
            "    if (-not (Test-Path -LiteralPath $DstDir)) { New-Item -ItemType Directory -Path $DstDir -Force | Out-Null }",
            "    $srcFull = (Resolve-Path -LiteralPath $SrcDir).Path.TrimEnd('\\')",
            "    Get-ChildItem -LiteralPath $srcFull -Recurse -Force | ForEach-Object {",
            "        $rel = $_.FullName.Substring($srcFull.Length).TrimStart('\\')",
            "        if (-not $rel) { return }",
            "        $destPath = Join-Path $DstDir $rel",
            "        if ($_.PSIsContainer) {",
            "            if (-not (Test-Path -LiteralPath $destPath)) {",
            "                New-Item -ItemType Directory -Path $destPath -Force | Out-Null",
            "            }",
            "        } else {",
            "            if ($Protected -contains $_.Name.ToLowerInvariant()) { return }",
            "            $destParent = Split-Path -Path $destPath -Parent",
            "            if ($destParent -and -not (Test-Path -LiteralPath $destParent)) {",
            "                New-Item -ItemType Directory -Path $destParent -Force | Out-Null",
            "            }",
            "            $ok = $false",
            "            for ($try = 1; $try -le 6; $try++) {",
            "                try {",
            "                    Copy-Item -LiteralPath $_.FullName -Destination $destPath -Force",
            "                    $ok = $true",
            "                    break",
            "                } catch {",
            "                    Start-Sleep -Milliseconds (300 * $try)",
            "                }",
            "            }",
            "            if (-not $ok) { throw \"Failed to copy $rel\" }",
            "        }",
            "    }",
            "    # 清理旧版 _internal 重复资源目录",
            "    foreach ($dup in @('_internal\\assets', '_internal\\soundboard')) {",
            "        $dupPath = Join-Path $DstDir $dup",
            "        if (Test-Path -LiteralPath $dupPath) {",
            "            Remove-Item -LiteralPath $dupPath -Recurse -Force -ErrorAction SilentlyContinue",
            "        }",
            "    }",
            "} catch {",
            "    $copyFailed = $true",
            "    $_ | Out-String | Set-Content -LiteralPath (Join-Path $WorkDir 'update_error.log') -Encoding UTF8",
            "}",
            "",
            "# 3. 重新启动新版小只芋桌宠",
            "try {",
            f"    {relaunch_ps}",
            "} catch {",
            "    $copyFailed = $true",
            "    $_ | Out-String | Add-Content -LiteralPath (Join-Path $WorkDir 'update_error.log') -Encoding UTF8",
            "}",
            "",
            "# 4. 清理临时目录（若出错则保留 update_error.log 供排查）",
            "if (-not $copyFailed) {",
            "    Start-Sleep -Seconds 2",
            "    Remove-Item -LiteralPath $WorkDir -Recurse -Force -ErrorAction SilentlyContinue",
            "}",
            "",
        ])
        # 必须带 UTF-8 BOM (utf-8-sig)，Windows PowerShell 5.1 才能 100% 正确识别中文路径
        ps1_path.write_text(ps1_content, encoding="utf-8-sig")

        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-File",
                str(ps1_path),
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creation_flags,
            close_fds=True,
        )
