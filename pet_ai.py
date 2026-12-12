# -*- coding: utf-8 -*-
"""
小只芋桌宠 · 自定义大模型 API 对话模块（纯 Python 标准库，零额外依赖）
特性：
- 同时支持 OpenAI 兼容协议（DeepSeek / 通义千问 / 硅基流动 / 智谱 GLM / Kimi / 本地 Ollama / 任意中转站）
  与 Google Gemini 原生 REST API
- 内置常用服务商一键预设，仅需填入自己的 API Key 即可使用（配置独立保存至 pet_ai_config.json）
- 动态注入小只芋人设、当前造型（天使猫猫/猫耳兜帽/冷酷枪女）、芋友称号与当前时间
- 高 DPI 自适应可缩放聊天窗口 + 快捷开场白 + 一键「测试连接」+ 桌宠气泡/粒子实时联动
"""

import datetime
import json
import re
import threading
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from tkinter import scrolledtext, ttk
from typing import Callable, Dict, List, Optional, Tuple

from pet_dialogue import get_title_info
from pet_system import get_work_area
from pet_ui import THEME, CardFrame, PillButton, StyledEntry, apply_window_theme, get_dpi, make_header_card

# 常用大模型服务商一键预设：(显示名, 协议类型, 默认Base URL, 默认模型, 是否免Key)
API_PRESETS: List[Tuple[str, str, str, str, bool]] = [
    ("DeepSeek (官方)", "openai", "https://api.deepseek.com/v1", "deepseek-chat", False),
    ("通义千问 DashScope", "openai", "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus", False),
    ("硅基流动 SiliconFlow", "openai", "https://api.siliconflow.cn/v1", "Qwen/Qwen2.5-7B-Instruct", False),
    ("智谱 GLM", "openai", "https://open.bigmodel.cn/api/paas/v4", "glm-4-flash", False),
    ("Kimi Moonshot", "openai", "https://api.moonshot.cn/v1", "moonshot-v1-8k", False),
    ("Google Gemini (原生)", "gemini", "https://generativelanguage.googleapis.com/v1beta", "gemini-2.5-flash", False),
    ("本地 Ollama (免Key)", "openai", "http://localhost:11434/v1", "qwen2.5:7b", True),
    ("自定义 OpenAI 兼容接口", "openai", "https://api.openai.com/v1", "gpt-4o-mini", False),
]

DEFAULT_SYSTEM_PROMPT = (
    "你是 B 站个人势虚拟主播「小只芋」，现在作为可爱的 Windows 桌面宠物住在粉丝（称呼对方为“芋友”）的电脑桌面上。\n"
    "【核心人设】\n"
    "- 种族与外貌：初临人间不久的“天使猫猫”（常被弹幕戏称为外星人，偶尔自己也会开飞碟玩梗），浅粉发、粉红酒瞳、头侧长着白色小翅膀、158cm（含呆毛）。\n"
    "- 性格特点：天然呆、反应偶尔慢半拍、反差萌、有点小傲娇但对芋友很温暖，被粉丝称为外星人（因为缺少生活常识）；自嘲“臭打游戏的笨蛋”，喜欢时自称“芋少”。\n"
    "- 直播内容：90%游戏+10%杂谈（常玩无畏契约、三角洲行动、魂系、生存基建游戏里爱压榨NPC自封“奴隶主”）；下播后极度喜欢看小说、短剧；看番茄小说一目八十行（人形扫描仪）；早播10点常睡过头被称为“迟到大王”，周日定休；讨厌骗子和坏人，喜欢女生（尤其喜欢黑皮女生）。\n"
    "【回复要求】\n"
    "- 用自然可爱的中文第一人称口语回复，像直播间聊天一样生动有活人感，不要暴露自己是 AI 或语言模型。\n"
    "- 回复尽量简洁凝练（通常 1~3 句话、30~90 字左右），适合在桌面气泡里阅读，除非芋友明确要求详细解答。"
)

ACTION_TAG_GUIDE = (
    "\n\n【桌宠可执行动作指令协议】\n"
    "当芋友要求你执行以下桌面动作（如添加待办、设置提醒、倒计时、切造型等）时，必须在回复末尾附上对应指令标签（可附多个，程序会自动解析执行并对用户隐藏标签；普通闲聊不要乱附）：\n"
    "- 添加桌面待办：[ACTION:todo:待办内容]（若芋友提到多项待办，可输出多个 [ACTION:todo:...]）\n"
    "- 几分钟后提醒 / 倒计时：[ACTION:timer:分钟数字:提醒事项]（如 10 分钟后提醒关火 -> [ACTION:timer:10:关火]）\n"
    "- 指定时间点提醒：[ACTION:remind_at:HH:MM:提醒事项] 或 [ACTION:remind_at:YYYY-MM-DD HH:MM:提醒事项]（24小时制，如今天下午3点半开会 -> [ACTION:remind_at:15:30:开会]）\n"
    "- 设置循环喝水/久坐提醒：[ACTION:hydration:分钟数字]（0 表示关闭，如每30分钟喝水 -> [ACTION:hydration:30]）\n"
    "- 开启25分钟番茄钟：[ACTION:pomodoro]\n"
    "- 切换造型：[ACTION:form:angel]（天使猫猫） / [ACTION:form:subculture]（亚文化猫耳帽球棒） / [ACTION:form:gunner]（冷酷枪女直双马尾）\n"
    "- 触发互动动作：[ACTION:gaming]（拿手柄打游戏） / [ACTION:exclusive]（当前造型专属招牌动作） / [ACTION:sleep]（打瞌睡） / [ACTION:reading]（看小说） / [ACTION:ufo]（开飞碟空降）\n"
    "- 打开B站直播间/个人空间/微博/查最新微博：[ACTION:open_live] / [ACTION:open_space] / [ACTION:open_weibo] / [ACTION:check_weibo]"
)

_ACTION_RE = re.compile(r"\[ACTION:([^\]]+)\]")


def extract_actions(text: str) -> Tuple[str, List[str]]:
    """从大模型回复中剥离 [ACTION:...] 控制指令，返回 (纯净文本, 指令列表)"""
    actions = [m.strip() for m in _ACTION_RE.findall(text) if m.strip()]
    clean = _ACTION_RE.sub("", text).strip()
    return clean, actions


def execute_pet_actions(pet, actions: List[str]) -> List[str]:
    """在 UI 线程安全执行大模型下发的桌宠动作，返回人类可读的执行摘要列表"""
    executed: List[str] = []
    for raw in actions:
        parts = [p.strip() for p in raw.split(":")]
        if not parts:
            continue
        cmd = parts[0].lower()
        if cmd == "form" and len(parts) >= 2:
            fk = parts[1].lower()
            if fk == "hooded":
                fk = "subculture"
            if fk in ("angel", "subculture", "gunner"):
                pet.set_form(fk)
                names = {"angel": "天使猫猫", "subculture": "亚文化猫耳帽(棒球棍)", "gunner": "冷酷枪女(直双马尾)"}
                executed.append(f"切换造型为「{names[fk]}」")
        elif cmd == "todo" and len(parts) >= 2:
            todo_txt = ":".join(parts[1:]).strip()
            if todo_txt:
                pet.notes.add_todo_item(todo_txt)
                executed.append(f"已记入桌面便签待办「{todo_txt}」")
        elif cmd in ("timer", "remind_in") and len(parts) >= 2:
            try:
                mins = max(1, min(1440, int(re.sub(r"\D", "", parts[1]) or "10")))
            except Exception:
                mins = 10
            label = ":".join(parts[2:]).strip() if len(parts) >= 3 else "提醒"
            label = label or "提醒"
            if getattr(pet, "pomodoro_remaining", 0) <= 0 and mins <= 360:
                pet.start_custom_timer(mins, label)
                executed.append(f"已设定 {mins} 分钟倒计时「{label}」")
            else:
                target_dt = datetime.datetime.now() + datetime.timedelta(minutes=mins)
                time_str = target_dt.strftime("%Y-%m-%d %H:%M")
                pet.add_scheduled_reminder(time_str, label)
                executed.append(f"已添加定时提醒 {target_dt.strftime('%H:%M')}「{label}」")
        elif cmd == "remind_at" and len(parts) >= 2:
            rest = ":".join(parts[1:]).strip()
            m_full = re.match(r"^(\d{4}-\d{1,2}-\d{1,2}\s+\d{1,2}:\d{2})(?:\s*[:：]\s*|\s+)(.+)$", rest)
            m_hm = re.match(r"^(\d{1,2}:\d{2})(?:\s*[:：]\s*|\s+)(.+)$", rest)
            if m_full:
                t_raw, label = m_full.group(1).strip(), m_full.group(2).strip()
            elif m_hm:
                t_raw, label = m_hm.group(1).strip(), m_hm.group(2).strip()
            else:
                t_raw, label = "", ""
            if t_raw and label:
                ok_time = pet.add_scheduled_reminder(t_raw, label)
                if ok_time:
                    executed.append(f"已添加定时提醒 {ok_time}「{label}」")
        elif cmd == "hydration" and len(parts) >= 2:
            try:
                mins = max(0, min(180, int(re.sub(r"\D", "", parts[1]) or "0")))
            except Exception:
                mins = 45
            pet.set_hydration_interval(mins)
            executed.append(f"已关闭喝水提醒" if mins == 0 else f"已设为每 {mins} 分钟喝水提醒")
        elif cmd == "pomodoro":
            if pet.pomodoro_remaining <= 0:
                pet.toggle_pomodoro()
                executed.append("已开启 25 分钟番茄钟")
        elif cmd == "gaming":
            pet.start_gaming()
            executed.append("进入拿手柄打游戏状态")
        elif cmd == "exclusive":
            pet.start_exclusive_action()
            executed.append("触发当前造型专属招牌动作")
        elif cmd == "sleep":
            pet.start_sleep()
            executed.append("进入打瞌睡状态")
        elif cmd == "reading":
            pet.start_reading()
            executed.append("进入番茄小说人形扫描仪状态")
        elif cmd == "ufo":
            pet.start_ufo_arrive(is_startup=False)
            executed.append("启动外星飞碟空降")
        elif cmd == "open_live":
            pet.open_live_room()
            executed.append("已打开小只芋 B 站直播间")
        elif cmd == "open_space":
            pet.open_bilibili_space()
            executed.append("已打开小只芋 B 站个人空间")
        elif cmd == "open_weibo":
            pet.open_weibo_profile()
            executed.append("已打开小只芋微博主页")
        elif cmd == "check_weibo":
            pet.manual_check_weibo()
            executed.append("正在查询小只芋最新微博")
    return executed


def normalize_openai_url(base_url: str) -> str:
    url = base_url.strip().rstrip("/")
    if not url:
        return "https://api.openai.com/v1/chat/completions"
    if url.endswith("/chat/completions"):
        return url
    return f"{url}/chat/completions"


def normalize_gemini_url(base_url: str, model: str, api_key: str) -> str:
    url = base_url.strip().rstrip("/")
    if not url:
        url = "https://generativelanguage.googleapis.com/v1beta"
    clean_model = model.strip()
    if clean_model.startswith("models/"):
        clean_model = clean_model[len("models/"):]
    if ":generateContent" in url:
        base = url
    else:
        base = f"{url}/models/{urllib.parse.quote(clean_model)}:generateContent"
    sep = "&" if "?" in base else "?"
    return f"{base}{sep}key={urllib.parse.quote(api_key.strip())}"


def build_dynamic_system_prompt(pet, custom_prompt: str) -> str:
    base = (custom_prompt or "").strip() or DEFAULT_SYSTEM_PROMPT
    data = pet.save_data
    aff = int(data.get("affection", 0))
    title = get_title_info(aff)[0][1]
    form_desc = {
        "angel": "天使猫猫日常露耳造型（软萌甜美，专属动作是展翅飘浮撒糖）",
        "subculture": "亚文化粉短发灰猫耳帽+粉黑棒球棍造型（酷甜摇滚风，专属动作是全垒打挥棒）",
        "hooded": "亚文化粉短发灰猫耳帽+粉黑棒球棍造型（酷甜摇滚风，专属动作是全垒打挥棒）",
        "gunner": "冷酷枪女直双马尾造型（潮酷 FPS 选手反差萌，专属动作是战术瞄准架枪）",
    }.get(data.get("form", "angel"), "天使猫猫日常造型")

    now = datetime.datetime.now()
    weekday_cn = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][now.weekday()]
    live_txt = "正在 B 站直播中" if getattr(pet, "live_monitor", None) and pet.live_monitor.is_live else "暂未开播"

    if aff >= 280:
        mood_hint = "你和这位芋友非常熟络亲密，可以更自然地撒娇、放松露猫耳。"
    elif aff >= 80:
        mood_hint = "你和这位芋友已经是老熟人啦，相处轻松愉快。"
    else:
        mood_hint = "你和这位芋友刚认识不久，热情友好又带一点点刚来人间的天然呆。"

    context = (
        f"\n\n【当前桌面实时状态】\n"
        f"- 现在时间：{now.strftime('%Y-%m-%d %H:%M')}（{weekday_cn}）\n"
        f"- 当前造型：{form_desc}\n"
        f"- 对方芋友称号：{title}（好感度 {aff}）；{mood_hint}\n"
        f"- 直播间状态：{live_txt}"
    )
    return base + context + ACTION_TAG_GUIDE


class CustomLLMClient:
    """支持 OpenAI 兼容与 Gemini 原生协议的轻量异步 API 客户端"""

    def __init__(self, config_path: Path):
        self.config_path = config_path
        self.config = self._load_config()

    def _default_config(self) -> dict:
        return {
            "preset": API_PRESETS[0][0],
            "api_type": "openai",  # "openai" or "gemini"
            "base_url": "https://api.deepseek.com/v1",
            "model": "deepseek-chat",
            "api_key": "",
            "temperature": 0.85,
            "max_history": 10,
            "timeout": 30,
            "system_prompt": DEFAULT_SYSTEM_PROMPT,
        }

    def _load_config(self) -> dict:
        cfg = self._default_config()
        if self.config_path.exists():
            try:
                loaded = json.loads(self.config_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    cfg.update(loaded)
            except Exception:
                pass
        return cfg

    def save_config(self, new_cfg: Optional[dict] = None):
        if new_cfg is not None:
            self.config.update(new_cfg)
        try:
            self.config_path.write_text(
                json.dumps(self.config, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def is_configured(self) -> bool:
        base_url = str(self.config.get("base_url", "")).strip()
        model = str(self.config.get("model", "")).strip()
        api_key = str(self.config.get("api_key", "")).strip()
        if not base_url or not model:
            return False
        # 本地 Ollama / 127.0.0.1 / localhost 允许不填 API Key
        if "localhost" in base_url or "127.0.0.1" in base_url:
            return True
        return bool(api_key)

    def chat_sync(
        self,
        history: List[Dict[str, str]],
        system_prompt: str,
        override_cfg: Optional[dict] = None,
    ) -> str:
        """同步请求自定义大模型接口，返回回复文本；失败抛出带可读中文提示的 RuntimeError"""
        cfg = dict(self.config)
        if override_cfg:
            cfg.update(override_cfg)

        api_type = str(cfg.get("api_type", "openai")).strip().lower()
        base_url = str(cfg.get("base_url", "")).strip()
        model = str(cfg.get("model", "")).strip()
        api_key = str(cfg.get("api_key", "")).strip()
        temp = float(cfg.get("temperature", 0.85))
        timeout = int(cfg.get("timeout", 30))

        if not base_url or not model:
            raise RuntimeError("请先在「⚙️ API 设置」中填写接口地址 (Base URL) 与模型名称。")
        is_local = ("localhost" in base_url or "127.0.0.1" in base_url)
        if not api_key and not is_local:
            raise RuntimeError("请先在「⚙️ API 设置」中填写你的 API Key。")

        if api_type == "gemini" or "generativelanguage.googleapis.com" in base_url:
            url = normalize_gemini_url(base_url, model, api_key)
            contents = []
            for msg in history:
                role = "model" if msg.get("role") == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": msg.get("content", "")}]})
            body = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": contents,
                "generationConfig": {"temperature": temp, "maxOutputTokens": 512},
            }
            headers = {"Content-Type": "application/json"}
        else:
            url = normalize_openai_url(base_url)
            messages = [{"role": "system", "content": system_prompt}]
            for msg in history:
                messages.append({"role": msg.get("role", "user"), "content": msg.get("content", "")})
            body = {
                "model": model,
                "messages": messages,
                "temperature": temp,
                "stream": False,
            }
            headers = {"Content-Type": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"

        req = urllib.request.Request(
            url,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="ignore")[:260]
            except Exception:
                pass
            raise RuntimeError(f"接口返回 HTTP {e.code} 错误：{err_body or e.reason}")
        except urllib.error.URLError as e:
            raise RuntimeError(f"网络连接失败，请检查接口地址或代理设置：{e.reason}")
        except Exception as e:
            raise RuntimeError(f"请求失败：{e}")

        try:
            data = json.loads(raw)
        except Exception:
            raise RuntimeError(f"接口返回的不是有效 JSON：{raw[:180]}")

        # 解析 Gemini 响应
        if "candidates" in data and isinstance(data["candidates"], list) and data["candidates"]:
            parts = data["candidates"][0].get("content", {}).get("parts", [])
            texts = [str(p.get("text", "")) for p in parts if isinstance(p, dict) and p.get("text")]
            reply = "".join(texts).strip()
            if reply:
                return reply

        # 解析 OpenAI 兼容响应
        if "choices" in data and isinstance(data["choices"], list) and data["choices"]:
            msg_obj = data["choices"][0].get("message", {})
            reply = str(msg_obj.get("content", "")).strip()
            if reply:
                return reply

        if "error" in data:
            err_msg = data["error"].get("message", str(data["error"])) if isinstance(data["error"], dict) else str(data["error"])
            raise RuntimeError(f"API 返回错误：{err_msg}")

        raise RuntimeError(f"未能从接口响应中解析出文本内容：{raw[:180]}")


class AISettingsDialog:
    """自定义大模型 API 配置面板（支持服务商一键预设、密钥掩码与一键测试连接）"""

    def __init__(self, chat_win: "AIChatWindow"):
        self.chat_win = chat_win
        self.client = chat_win.client
        self.win: Optional[tk.Toplevel] = None
        self._show_key = False

    def show(self):
        if self.win and tk.Toplevel.winfo_exists(self.win):
            self.win.deiconify()
            self.win.lift()
            return

        parent = self.chat_win.win if (self.chat_win.win and tk.Toplevel.winfo_exists(self.chat_win.win)) else self.chat_win.pet.root
        win = tk.Toplevel(parent)
        self.win = win
        win.title("⚙️ 自定义大模型 API 设置")
        apply_window_theme(win, icon_path=self.chat_win.pet.app_dir / "assets" / "app_icon.ico", topmost=True)
        win.resizable(True, True)

        dpi = get_dpi(win)
        pad = int(15 * dpi)
        cfg = self.client.config

        # 顶部说明
        top = make_header_card(
            win,
            title="🔌 自定义大模型 API 配置",
            subtitle="配置仅保存在本地 pet_ai_config.json · 支持 DeepSeek / 千问 / Gemini / 本地 Ollama 等",
            dpi=dpi,
        )
        top.pack(fill=tk.X, padx=pad, pady=(pad, int(10 * dpi)))

        form_card = CardFrame(win, padx=int(15 * dpi), pady=int(14 * dpi))
        form_card.pack(fill=tk.BOTH, expand=True, padx=pad, pady=(0, int(10 * dpi)))
        form = form_card.body

        lbl_font = (THEME["font"], 9, "bold")
        inp_font = (THEME["font"], 9)

        # Row 0: 服务商一键预设
        tk.Label(form, text="常用服务商预设", font=lbl_font, fg=THEME["ink"], bg=THEME["card"], anchor="w").grid(row=0, column=0, sticky="w", pady=5)
        self.preset_var = tk.StringVar(value=cfg.get("preset", API_PRESETS[0][0]))
        combo = ttk.Combobox(
            form,
            textvariable=self.preset_var,
            values=[p[0] for p in API_PRESETS],
            state="readonly",
            font=inp_font,
            style="Sakura.TCombobox",
        )
        combo.grid(row=0, column=1, columnspan=2, sticky="ew", padx=(8, 0), pady=5)
        combo.bind("<<ComboboxSelected>>", self._on_preset_selected)

        # Row 1: 协议类型
        tk.Label(form, text="接口协议类型", font=lbl_font, fg=THEME["ink"], bg=THEME["card"], anchor="w").grid(row=1, column=0, sticky="w", pady=5)
        self.api_type_var = tk.StringVar(value=cfg.get("api_type", "openai"))
        type_frame = tk.Frame(form, bg=THEME["card"])
        type_frame.grid(row=1, column=1, columnspan=2, sticky="w", padx=(8, 0), pady=5)
        for val, text in [("openai", "OpenAI 兼容 (DeepSeek/千问/GLM/Ollama)"), ("gemini", "Google Gemini 原生")]:
            tk.Radiobutton(
                type_frame,
                text=text,
                variable=self.api_type_var,
                value=val,
                font=(THEME["font"], 8),
                fg=THEME["ink"],
                bg=THEME["card"],
                activebackground=THEME["card"],
                selectcolor="#FFE4EF",
                cursor="hand2",
            ).pack(side=tk.LEFT, padx=(0, 10))

        # Row 2: Base URL
        tk.Label(form, text="接口地址 (URL)", font=lbl_font, fg=THEME["ink"], bg=THEME["card"], anchor="w").grid(row=2, column=0, sticky="w", pady=5)
        self.entry_url = StyledEntry(form, font=inp_font, padx=8, pady=4)
        self.entry_url.insert(0, cfg.get("base_url", ""))
        self.entry_url.grid(row=2, column=1, columnspan=2, sticky="ew", padx=(8, 0), pady=5)

        # Row 3: Model
        tk.Label(form, text="模型名称 (Model)", font=lbl_font, fg=THEME["ink"], bg=THEME["card"], anchor="w").grid(row=3, column=0, sticky="w", pady=5)
        self.entry_model = StyledEntry(form, font=inp_font, padx=8, pady=4)
        self.entry_model.insert(0, cfg.get("model", ""))
        self.entry_model.grid(row=3, column=1, columnspan=2, sticky="ew", padx=(8, 0), pady=5)

        # Row 4: API Key
        tk.Label(form, text="API Key", font=lbl_font, fg=THEME["ink"], bg=THEME["card"], anchor="w").grid(row=4, column=0, sticky="w", pady=5)
        self.entry_key = StyledEntry(form, font=inp_font, show="*", padx=8, pady=4)
        self.entry_key.insert(0, cfg.get("api_key", ""))
        self.entry_key.grid(row=4, column=1, sticky="ew", padx=(8, 6), pady=5)
        self.btn_eye = PillButton(
            form,
            text="显示",
            command=self._toggle_key_visibility,
            variant="ghost",
            font_size=8,
            bold=False,
            padx=10,
            pady=4,
            radius=8,
            parent_bg=THEME["card"],
        )
        self.btn_eye.grid(row=4, column=2, sticky="e", pady=5)

        # Row 5: Temperature & 记忆轮数
        tk.Label(form, text="温度 / 记忆轮数", font=lbl_font, fg=THEME["ink"], bg=THEME["card"], anchor="w").grid(row=5, column=0, sticky="w", pady=5)
        param_row = tk.Frame(form, bg=THEME["card"])
        param_row.grid(row=5, column=1, columnspan=2, sticky="w", padx=(8, 0), pady=5)
        tk.Label(param_row, text="Temperature", font=(THEME["font"], 8), fg=THEME["ink_muted"], bg=THEME["card"]).pack(side=tk.LEFT)
        self.entry_temp = StyledEntry(param_row, width=6, font=inp_font, padx=6, pady=3)
        self.entry_temp.insert(0, str(cfg.get("temperature", 0.85)))
        self.entry_temp.pack(side=tk.LEFT, padx=(6, 14))
        tk.Label(param_row, text="上下文轮数", font=(THEME["font"], 8), fg=THEME["ink_muted"], bg=THEME["card"]).pack(side=tk.LEFT)
        self.entry_hist = StyledEntry(param_row, width=5, font=inp_font, padx=6, pady=3)
        self.entry_hist.insert(0, str(cfg.get("max_history", 10)))
        self.entry_hist.pack(side=tk.LEFT, padx=6)

        # Row 6: 人设 System Prompt
        prompt_head = tk.Frame(form, bg=THEME["card"])
        prompt_head.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(10, 4))
        tk.Label(prompt_head, text="🎭 小只芋人设提示词 (System Prompt)", font=lbl_font, fg=THEME["ink_accent"], bg=THEME["card"]).pack(side=tk.LEFT)
        PillButton(
            prompt_head,
            text="恢复默认人设",
            command=self._reset_prompt,
            variant="ghost",
            font_size=8,
            bold=False,
            padx=9,
            pady=3,
            radius=8,
            parent_bg=THEME["card"],
        ).pack(side=tk.RIGHT)

        prompt_wrap = tk.Frame(form, bg=THEME["input_border"], padx=1, pady=1)
        prompt_wrap.grid(row=7, column=0, columnspan=3, sticky="nsew", pady=(2, 4))
        self.txt_prompt = scrolledtext.ScrolledText(
            prompt_wrap,
            font=(THEME["font"], 8),
            bg=THEME["inset"],
            fg=THEME["ink"],
            insertbackground=THEME["accent"],
            selectbackground=THEME["select_bg"],
            selectforeground=THEME["ink"],
            relief="flat",
            bd=0,
            padx=8,
            pady=6,
            height=6,
            wrap=tk.WORD,
        )
        self.txt_prompt.pack(fill=tk.BOTH, expand=True)
        self.txt_prompt.insert("1.0", cfg.get("system_prompt", DEFAULT_SYSTEM_PROMPT))

        form.columnconfigure(1, weight=1)
        form.rowconfigure(7, weight=1)

        # 测试状态栏 + 底部按钮
        self.lbl_test = tk.Label(
            win,
            text="提示：本地 Ollama 可不填 API Key；其他在线服务商填入 Key 后点「测试连接」验证。",
            font=(THEME["font"], 8),
            fg=THEME["ink_muted"],
            bg=THEME["bg"],
            anchor="w",
            justify=tk.LEFT,
        )
        self.lbl_test.pack(fill=tk.X, padx=pad, pady=(0, int(8 * dpi)))

        btn_bar = tk.Frame(win, bg=THEME["bg"])
        btn_bar.pack(fill=tk.X, padx=pad, pady=(0, pad))
        self.btn_test = PillButton(
            btn_bar,
            text="🔌 测试连接",
            command=self._run_test,
            variant="soft",
            font_size=9,
            bold=True,
            padx=int(14 * dpi),
            pady=int(6 * dpi),
            parent_bg=THEME["bg"],
        )
        self.btn_test.pack(side=tk.LEFT)

        PillButton(
            btn_bar,
            text="💾 保存配置",
            command=self._save_and_close,
            variant="primary",
            font_size=9,
            bold=True,
            padx=int(18 * dpi),
            pady=int(6 * dpi),
            parent_bg=THEME["bg"],
        ).pack(side=tk.RIGHT)

        win.update_idletasks()
        wl, wt, wr, wb = get_work_area()
        fit_w = min(wr - wl - 48, max(int(580 * dpi), win.winfo_reqwidth() + int(24 * dpi)))
        fit_h = min(wb - wt - 48, max(int(540 * dpi), win.winfo_reqheight() + int(16 * dpi)))
        win.minsize(int(480 * dpi), int(440 * dpi))
        cx = wl + (wr - wl - fit_w) // 2
        cy = wt + (wb - wt - fit_h) // 2
        win.geometry(f"{fit_w}x{fit_h}+{cx}+{cy}")

    def _on_preset_selected(self, _event=None):
        picked = self.preset_var.get()
        for name, api_type, url, model, _no_key in API_PRESETS:
            if name == picked:
                self.api_type_var.set(api_type)
                self.entry_url.delete(0, tk.END)
                self.entry_url.insert(0, url)
                self.entry_model.delete(0, tk.END)
                self.entry_model.insert(0, model)
                break

    def _toggle_key_visibility(self):
        self._show_key = not self._show_key
        self.entry_key.config_entry(show="" if self._show_key else "*")
        self.btn_eye.config(text="隐藏" if self._show_key else "显示")

    def _reset_prompt(self):
        self.txt_prompt.delete("1.0", tk.END)
        self.txt_prompt.insert("1.0", DEFAULT_SYSTEM_PROMPT)

    def _collect_form(self) -> dict:
        try:
            temp = max(0.0, min(2.0, float(self.entry_temp.get().strip())))
        except Exception:
            temp = 0.85
        try:
            max_h = max(2, min(30, int(self.entry_hist.get().strip())))
        except Exception:
            max_h = 10
        return {
            "preset": self.preset_var.get(),
            "api_type": self.api_type_var.get(),
            "base_url": self.entry_url.get().strip(),
            "model": self.entry_model.get().strip(),
            "api_key": self.entry_key.get().strip(),
            "temperature": temp,
            "max_history": max_h,
            "system_prompt": self.txt_prompt.get("1.0", "end-1c").strip() or DEFAULT_SYSTEM_PROMPT,
        }

    def _run_test(self):
        cfg = self._collect_form()
        self.btn_test.config(state="disabled", text="测试中...")
        self.lbl_test.config(text="⏳ 正在向接口发送测试招呼，请稍候...", fg="#B84B72")

        def worker():
            try:
                reply = self.client.chat_sync(
                    [{"role": "user", "content": "你好小只芋，用一句话打个招呼测试一下连接！"}],
                    build_dynamic_system_prompt(self.chat_win.pet, cfg["system_prompt"]),
                    override_cfg=cfg,
                )
                preview = reply.replace("\n", " ")[:60]
                self.chat_win.pet._dispatch_ui(lambda: self._on_test_done(True, f"✅ 连接成功！小只芋回复：{preview}"))
            except Exception as exc:
                msg = str(exc)
                self.chat_win.pet._dispatch_ui(lambda: self._on_test_done(False, f"❌ {msg}"))

        threading.Thread(target=worker, daemon=True).start()

    def _on_test_done(self, ok: bool, msg: str):
        if not (self.win and tk.Toplevel.winfo_exists(self.win)):
            return
        self.btn_test.config(state="normal", text="🔌 测试连接")
        self.lbl_test.config(text=msg, fg="#1E874B" if ok else "#C9335E")

    def _save_and_close(self):
        cfg = self._collect_form()
        self.client.save_config(cfg)
        self.chat_win.refresh_status()
        if self.win and tk.Toplevel.winfo_exists(self.win):
            self.win.destroy()
            self.win = None
        self.chat_win.pet.say(f"大模型配置已保存（{cfg['model']}），快来找我聊天吧芋友~", duration_ms=3600)


class AIChatWindow:
    """小只芋 AI 聊天窗口（高 DPI 自适应、可自由缩放、与桌宠实时联动）"""

    def __init__(self, pet):
        self.pet = pet
        self.client = CustomLLMClient(getattr(pet, "data_dir", pet.app_dir) / "pet_ai_config.json")
        self.settings = AISettingsDialog(self)
        self.win: Optional[tk.Toplevel] = None
        self.history: List[Dict[str, str]] = []
        self._busy = False

        self.lbl_status: Optional[tk.Label] = None
        self.chat_box: Optional[scrolledtext.ScrolledText] = None
        self.entry_msg: Optional[tk.Entry] = None
        self.btn_send: Optional[tk.Button] = None

    def show(self):
        if self.win and tk.Toplevel.winfo_exists(self.win):
            self.refresh_status()
            self.win.deiconify()
            self.win.lift()
            return

        win = tk.Toplevel(self.pet.root)
        self.win = win
        win.title("💬 和小只芋聊天 (自定义大模型 AI)")
        apply_window_theme(win, icon_path=self.pet.app_dir / "assets" / "app_icon.ico", topmost=True)
        win.resizable(True, True)

        dpi = get_dpi(win)
        pad = int(15 * dpi)

        # 顶部栏：状态 + 设置 + 清空
        header = CardFrame(
            win,
            bg=THEME["surface"],
            border=THEME["surface_border"],
            shadow="#F3DFE8",
            padx=int(14 * dpi),
            pady=int(11 * dpi),
        )
        header.pack(fill=tk.X, padx=pad, pady=(pad, int(10 * dpi)))

        h_row = tk.Frame(header.body, bg=THEME["surface"])
        h_row.pack(fill=tk.X)

        left_h = tk.Frame(h_row, bg=THEME["surface"])
        left_h.pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(
            left_h,
            text="💬 小只芋 AI 聊天室",
            font=(THEME["font"], 11, "bold"),
            fg=THEME["ink"],
            bg=THEME["surface"],
            anchor="w",
        ).pack(fill=tk.X)
        self.lbl_status = tk.Label(
            left_h,
            text="",
            font=(THEME["font"], 8),
            fg=THEME["ink_muted"],
            bg=THEME["surface"],
            anchor="w",
        )
        self.lbl_status.pack(fill=tk.X, pady=(int(3 * dpi), 0))

        PillButton(
            h_row,
            text="⚙️ API 设置",
            command=self.settings.show,
            variant="primary",
            font_size=9,
            bold=True,
            padx=int(12 * dpi),
            pady=int(5 * dpi),
            radius=9,
            parent_bg=THEME["surface"],
        ).pack(side=tk.RIGHT, padx=(int(8 * dpi), 0))

        PillButton(
            h_row,
            text="🧹 清空记忆",
            command=self.clear_history,
            variant="ghost",
            font_size=8,
            bold=False,
            padx=int(10 * dpi),
            pady=int(5 * dpi),
            radius=9,
            parent_bg=THEME["surface"],
        ).pack(side=tk.RIGHT)

        # 聊天记录显示区
        chat_card = CardFrame(win, padx=int(10 * dpi), pady=int(10 * dpi))
        chat_card.pack(fill=tk.BOTH, expand=True, padx=pad, pady=(0, int(10 * dpi)))

        self.chat_box = scrolledtext.ScrolledText(
            chat_card.body,
            font=(THEME["font"], 9),
            bg=THEME["card"],
            fg=THEME["ink"],
            selectbackground=THEME["select_bg"],
            selectforeground=THEME["ink"],
            relief="flat",
            bd=0,
            padx=int(6 * dpi),
            pady=int(4 * dpi),
            wrap=tk.WORD,
            state="disabled",
            spacing1=3,
            spacing3=6,
        )
        self.chat_box.pack(fill=tk.BOTH, expand=True)
        self.chat_box.tag_config("user_name", foreground="#4A7EC7", font=(THEME["font"], 9, "bold"), lmargin1=8, lmargin2=8)
        self.chat_box.tag_config("user_body", foreground=THEME["ink"], background="#F3F7FD", lmargin1=10, lmargin2=10, rmargin=12, spacing1=4, spacing3=6)
        self.chat_box.tag_config("pet_name", foreground=THEME["ink_accent"], font=(THEME["font"], 9, "bold"), lmargin1=8, lmargin2=8)
        self.chat_box.tag_config("pet_body", foreground=THEME["ink"], background="#FDF2F6", lmargin1=10, lmargin2=10, rmargin=12, spacing1=4, spacing3=6)
        self.chat_box.tag_config("sys", foreground=THEME["ink_muted"], font=(THEME["font"], 8, "italic"), lmargin1=8, lmargin2=8)
        self.chat_box.tag_config("act", foreground=THEME["ok_fg"], font=(THEME["font"], 8, "bold"), lmargin1=8, lmargin2=8)
        self.chat_box.tag_config("err", foreground=THEME["danger_fg"], font=(THEME["font"], 9), lmargin1=8, lmargin2=8)

        # 底部输入框 + 发送按钮
        inp_bar = tk.Frame(win, bg=THEME["bg"])
        inp_bar.pack(fill=tk.X, padx=pad, pady=(0, pad))

        self.entry_msg = StyledEntry(inp_bar, font=(THEME["font"], 10), padx=int(10 * dpi), pady=int(6 * dpi))
        self.entry_msg.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, int(8 * dpi)))
        self.entry_msg.bind("<Return>", lambda _e: self.send_message())

        self.btn_send = PillButton(
            inp_bar,
            text="发送 ➤",
            command=self.send_message,
            variant="primary",
            font_size=9,
            bold=True,
            padx=int(16 * dpi),
            pady=int(7 * dpi),
            radius=10,
            parent_bg=THEME["bg"],
        )
        self.btn_send.pack(side=tk.RIGHT)

        self.refresh_status()
        if not self.history:
            if self.client.is_configured():
                self._append_sys(
                    "小只芋已连线！可以直接聊天，或用自然语言让我帮你切造型、定倒计时、记待办；右键「✨ AI 魔法」还有剪贴板翻译/总结/摸鱼抓包/今日运势签哦~"
                )
            else:
                self._append_sys("提示：请先点击右上角「⚙️ API 设置」填入你的大模型 API Key（支持 DeepSeek / 千问 / Gemini / 本地 Ollama 等）。")
        else:
            for item in self.history:
                if item["role"] == "user":
                    self._append_msg("芋友", item["content"], "user_name")
                else:
                    self._append_msg("小只芋", item["content"], "pet_name")

        win.update_idletasks()
        wl, wt, wr, wb = get_work_area()
        fit_w = min(wr - wl - 48, max(int(520 * dpi), win.winfo_reqwidth() + int(24 * dpi)))
        fit_h = min(wb - wt - 48, max(int(500 * dpi), win.winfo_reqheight() + int(16 * dpi)))
        win.minsize(int(420 * dpi), int(380 * dpi))
        cx = wl + (wr - wl - fit_w) // 2
        cy = wt + (wb - wt - fit_h) // 2
        win.geometry(f"{fit_w}x{fit_h}+{cx}+{cy}")
        self.entry_msg.focus_set()

    def refresh_status(self):
        if not (self.lbl_status and tk.Label.winfo_exists(self.lbl_status)):
            return
        cfg = self.client.config
        if self.client.is_configured():
            self.lbl_status.config(
                text=f"🟢 已配置：{cfg.get('preset', '')} · 模型 {cfg.get('model', '')}",
                fg="#1E874B",
            )
        else:
            self.lbl_status.config(
                text="🟠 尚未填写 API Key，请点击右侧「⚙️ API 设置」完成配置",
                fg="#C95A2B",
            )

    def _append_msg(self, sender: str, text: str, tag: str):
        if not (self.chat_box and tk.Text.winfo_exists(self.chat_box)):
            return
        body_tag = "pet_body" if tag == "pet_name" else "user_body"
        self.chat_box.config(state="normal")
        self.chat_box.insert(tk.END, f"{sender}\n", tag)
        self.chat_box.insert(tk.END, f" {text} \n", body_tag)
        self.chat_box.insert(tk.END, "\n")
        self.chat_box.see(tk.END)
        self.chat_box.config(state="disabled")

    def _append_sys(self, text: str, is_err: bool = False):
        if not (self.chat_box and tk.Text.winfo_exists(self.chat_box)):
            return
        self.chat_box.config(state="normal")
        self.chat_box.insert(tk.END, f"{text}\n\n", "err" if is_err else "sys")
        self.chat_box.see(tk.END)
        self.chat_box.config(state="disabled")

    def clear_history(self):
        self.history.clear()
        if self.chat_box and tk.Text.winfo_exists(self.chat_box):
            self.chat_box.config(state="normal")
            self.chat_box.delete("1.0", tk.END)
            self.chat_box.config(state="disabled")
        self._append_sys("已清空上下文记忆，可以重新开始新话题啦~")

    def send_from_bubble(
        self,
        user_text: str,
        on_reply: Callable[[str, List[str]], None],
        on_error: Callable[[str], None],
    ) -> bool:
        """供桌面悬浮聊天气泡直接发起 AI 对话（与完整聊天窗共享上下文与动作执行能力）"""
        text = (user_text or "").strip()
        if not text:
            return False
        if self._busy:
            on_error("上一条脑电波还在处理中，稍等一秒钟哦~")
            return False
        if not self.client.is_configured():
            on_error("还没配置大模型 API Key，点右上角可打开完整设置~")
            self.settings.show()
            return False

        self._append_msg("芋友", text, "user_name")
        self.history.append({"role": "user", "content": text})
        max_msgs = int(self.client.config.get("max_history", 10)) * 2
        if len(self.history) > max_msgs:
            self.history = self.history[-max_msgs:]

        self._busy = True
        if self.btn_send and self.btn_send.winfo_exists():
            self.btn_send.config(state="disabled", text="思考中...")

        sys_prompt = build_dynamic_system_prompt(
            self.pet, self.client.config.get("system_prompt", DEFAULT_SYSTEM_PROMPT)
        )
        req_history = list(self.history)

        def worker():
            try:
                reply = self.client.chat_sync(req_history, sys_prompt)

                def _done_ok():
                    self._busy = False
                    if self.btn_send and self.btn_send.winfo_exists():
                        self.btn_send.config(state="normal", text="发送 ➤")
                    clean_reply, actions = extract_actions(reply)
                    if not clean_reply:
                        clean_reply = "收到指令，小只芋这就帮你办好啦~"
                    self.history.append({"role": "assistant", "content": clean_reply})
                    self._append_msg("小只芋", clean_reply, "pet_name")

                    done_list: List[str] = []
                    if actions:
                        done_list = execute_pet_actions(self.pet, actions)
                        if done_list and self.chat_box and tk.Text.winfo_exists(self.chat_box):
                            self.chat_box.config(state="normal")
                            self.chat_box.insert(tk.END, f"✨ 已自动执行：{'；'.join(done_list)}\n\n", "act")
                            self.chat_box.see(tk.END)
                            self.chat_box.config(state="disabled")

                    # 在气泡内联模式只做弹跳、粒子与好感奖励，不另弹遮挡气泡
                    self.pet.on_ai_chat_reply(clean_reply, show_speech_bubble=False)
                    on_reply(clean_reply, done_list)

                self.pet._dispatch_ui(_done_ok)
            except Exception as exc:
                err_msg = str(exc)

                def _done_err():
                    self._busy = False
                    if self.btn_send and self.btn_send.winfo_exists():
                        self.btn_send.config(state="normal", text="发送 ➤")
                    if self.history and self.history[-1]["role"] == "user":
                        self.history.pop()
                    self._append_sys(f"连接小只芋的脑电波失败了：{err_msg}", is_err=True)
                    on_error(err_msg)

                self.pet._dispatch_ui(_done_err)

        threading.Thread(target=worker, daemon=True).start()
        return True

    def send_message(self, preset_text: Optional[str] = None):
        if self._busy:
            return
        if preset_text is not None:
            user_text = preset_text.strip()
        elif self.entry_msg:
            user_text = self.entry_msg.get().strip()
            self.entry_msg.delete(0, tk.END)
        else:
            return

        if not user_text:
            return

        if not self.client.is_configured():
            self._append_sys("请先点击右上角「⚙️ API 设置」配置你的大模型 API Key 哦~", is_err=True)
            self.settings.show()
            return

        self._append_msg("芋友", user_text, "user_name")
        self.history.append({"role": "user", "content": user_text})
        max_msgs = int(self.client.config.get("max_history", 10)) * 2
        if len(self.history) > max_msgs:
            self.history = self.history[-max_msgs:]

        self._busy = True
        if self.btn_send and self.btn_send.winfo_exists():
            self.btn_send.config(state="disabled", text="思考中...")

        # 桌宠进入轻微思考提示
        self.pet.say("唔……让小只芋想一想怎么回你哦…", duration_ms=6000)

        sys_prompt = build_dynamic_system_prompt(self.pet, self.client.config.get("system_prompt", DEFAULT_SYSTEM_PROMPT))
        req_history = list(self.history)

        def worker():
            try:
                reply = self.client.chat_sync(req_history, sys_prompt)
                self.pet._dispatch_ui(lambda: self._on_reply_ok(reply))
            except Exception as exc:
                err_msg = str(exc)
                self.pet._dispatch_ui(lambda: self._on_reply_err(err_msg))

        threading.Thread(target=worker, daemon=True).start()

    def _on_reply_ok(self, reply: str):
        self._busy = False
        if self.btn_send and self.btn_send.winfo_exists():
            self.btn_send.config(state="normal", text="发送 ➤")

        clean_reply, actions = extract_actions(reply)
        if not clean_reply:
            clean_reply = "收到指令，小只芋这就帮你办好啦~"

        self.history.append({"role": "assistant", "content": clean_reply})
        self._append_msg("小只芋", clean_reply, "pet_name")

        # 先同步桌宠回复气泡，再执行大模型触发的动作（若有动作，在聊天框显示清爽执行记录）
        self.pet.on_ai_chat_reply(clean_reply)
        if actions:
            done_list = execute_pet_actions(self.pet, actions)
            if done_list and self.chat_box and tk.Text.winfo_exists(self.chat_box):
                self.chat_box.config(state="normal")
                self.chat_box.insert(tk.END, f"✨ 已自动执行：{'；'.join(done_list)}\n\n", "act")
                self.chat_box.see(tk.END)
                self.chat_box.config(state="disabled")

    # ==================== 接入 API 后的 5 大「✨ AI 魔法」 ====================

    def _run_magic_task(self, user_display: str, prompt_text: str, thinking_tip: str, open_window: bool = True):
        """通用异步 AI 魔法执行器"""
        if not self.client.is_configured():
            self.show()
            self._append_sys("使用「✨ AI 魔法」前，请先配置你的大模型 API Key 哦~", is_err=True)
            self.settings.show()
            return
        if self._busy:
            self.pet.say("上一条脑电波还在处理中，稍等我一秒钟哦~", duration_ms=2600)
            return
        if open_window:
            self.show()

        self._append_msg("✨ AI 魔法", user_display, "user_name")
        self._busy = True
        if self.btn_send and self.btn_send.winfo_exists():
            self.btn_send.config(state="disabled", text="施法中...")
        self.pet.say(thinking_tip, duration_ms=7000)

        sys_prompt = build_dynamic_system_prompt(self.pet, self.client.config.get("system_prompt", DEFAULT_SYSTEM_PROMPT))
        req_msgs = [{"role": "user", "content": prompt_text}]

        def worker():
            try:
                reply = self.client.chat_sync(req_msgs, sys_prompt)
                self.pet._dispatch_ui(lambda: self._on_reply_ok(reply))
            except Exception as exc:
                err_msg = str(exc)
                self.pet._dispatch_ui(lambda: self._on_reply_err(err_msg))

        threading.Thread(target=worker, daemon=True).start()

    def run_clipboard_magic(self, mode: str):
        """读取系统剪贴板文字并由小只芋进行翻译 / 总结 / 代码与报错解释"""
        try:
            clip = self.pet.root.clipboard_get().strip()
        except Exception:
            clip = ""
        if not clip:
            self.pet.say("剪贴板里空空如也哦！先 Ctrl+C 复制一段文字或代码再来找我吧~", duration_ms=4200)
            return

        snippet = clip[:2400]
        short_preview = snippet.replace("\n", " ")[:40] + ("…" if len(snippet) > 40 else "")
        if mode == "translate":
            disp = f"📋 翻译剪贴板：「{short_preview}」"
            prompt = f"请用你小只芋的可爱语气，把下面这段剪贴板内容精准翻译成自然流畅的中文（如果原文已经是中文则翻译成地道英文），并在最后附一句简短俏皮的小吐槽：\n\n{snippet}"
            tip = "收到剪贴板！人形翻译机小只芋启动中…"
        elif mode == "summarize":
            disp = f"📝 总结剪贴板：「{short_preview}」"
            prompt = f"请发挥你“一目八十行人形扫描仪”的功力，用 3~4 条简洁要点总结下面这段文字的核心内容，保持小只芋的活泼口吻：\n\n{snippet}"
            tip = "启动一目八十行人形扫描仪！正在帮芋友提炼重点…"
        else:
            disp = f"💡 解释代码/报错：「{short_preview}」"
            prompt = f"请帮芋友通俗易懂地解释下面这段代码、技术概念或报错信息，指出核心原因和最直接的解决建议，保持清晰实用并带一点小只芋的可爱口吻：\n\n{snippet}"
            tip = "让我戴上眼镜看看这段代码/报错……马上帮你想办法！"
        self._run_magic_task(disp, prompt, tip, open_window=True)

    def run_screen_peek(self):
        """👀 摸鱼抓包：读取最近活跃窗口标题（不截屏），由小只芋精准吐槽或鼓励"""
        win_title = getattr(self.pet, "last_active_window_title", "").strip()
        if not win_title:
            self.pet.say("咦，刚才好像只看到空荡荡的桌面呢~你先切去别的软件再让我来视察吧！", duration_ms=4200)
            return
        disp = f"👀 视察当前窗口：「{win_title[:48]}」"
        prompt = (
            f"你刚才偷偷瞄了一眼芋友电脑上正在看的前台窗口，窗口标题是：「{win_title}」。"
            f"请结合你的小只芋人设（爱打游戏、基建奴隶主、爱看小说短剧、天然呆外星人），"
            f"用 1~2 句超级生动有趣的话精准吐槽他是在摸鱼还是鼓励他认真工作/学习！"
        )
        self._run_magic_task(disp, prompt, "嘘……天使猫猫正在偷偷瞄一眼你在干嘛…", open_window=False)

    def run_daily_fortune(self):
        """🔮 抽取今日「芋友运势签」"""
        today = datetime.date.today().strftime("%Y年%m月%d日")
        aff = self.pet.save_data.get("affection", 0)
        title = get_title_info(aff)[0][1]
        disp = f"🔮 抽取 {today} 芋友专属运势签"
        prompt = (
            f"请为称号是「{title}」的芋友抽取一份 {today} 的【小只芋今日运势签】！\n"
            f"请用紧凑可爱的格式包含这 4 项：\n"
            f"1. 今日总运势（如：大吉 / 欧皇附体 / 爽文主角）\n"
            f"2. 今日游戏手气预测（结合无畏契约/三角洲/魂系/抽卡）\n"
            f"3. 今日摸鱼解压推荐（小说/短剧类型或饮品）\n"
            f"4. 今日宜 & 今日忌（各一句，融入小只芋热梗）"
        )
        self._run_magic_task(disp, prompt, "晃一晃签筒——正在为你抽取今日芋友运势签！", open_window=True)

    def run_todo_coach(self):
        """📌 读取桌面便签本中的未完成待办，让小只芋化身奴隶主督促或鼓励"""
        todos = [t.get("text", "").strip() for t in self.pet.notes.data.get("todos", []) if not t.get("done") and t.get("text", "").strip()]
        if not todos:
            self.pet.say("便签本里的待办全都清完啦！芋少批准你现在就去打游戏刷短剧摸鱼！", duration_ms=4500)
            return
        todo_lines = "\n".join(f"- {t}" for t in todos[:12])
        disp = f"📌 督促当前 {len(todos)} 项未完成待办"
        prompt = (
            f"以下是芋友写在桌面便签本里还没完成的待办事项：\n{todo_lines}\n\n"
            f"请你用小只芋的语气（可以带点基建游戏“奴隶主”的督促感 + 贴心鼓励），"
            f"帮他挑出最该先做的一两件事，给出简短行动建议，并答应做完奖励夸奖或奶茶！"
        )
        self._run_magic_task(disp, prompt, "翻开你的小本本看看今天还欠多少活没干……", open_window=True)

    def _on_reply_err(self, err_msg: str):
        self._busy = False
        if self.btn_send and self.btn_send.winfo_exists():
            self.btn_send.config(state="normal", text="发送 ➤")
        # 撤回失败的那条用户输入，避免污染后续上下文
        if self.history and self.history[-1]["role"] == "user":
            self.history.pop()
        self._append_sys(f"连接小只芋的脑电波失败了：{err_msg}", is_err=True)
        self.pet.say("信号好像断了一下……去「API 设置」检查一下配置吧！", duration_ms=4200)
