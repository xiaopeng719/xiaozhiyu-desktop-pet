# -*- coding: utf-8 -*-
"""
小只芋微博动态监测与一键扫码登录模块（微博 UID: 7947218934）：
- 支持在桌宠内置窗口中直接展示微博官方登录二维码，手机微博扫一扫即可完成登录（无需 F12 复制 Cookie）
- 支持每 1 小时异步检测小只芋最新微博并推送到桌宠气泡说话
- 支持周一至周六 10:10 未开播时自动查询小只芋最新微博内容（星期天休息不执行）
- 兼容高级配置：可选自定义 RSS 源或手动 Cookie（均仅保存在本地 pet_weibo_config.json，绝不上传）
- 自动过滤置顶微博（isTop=1），始终按真实发布时间/微博 ID 定位最新一条动态
"""

import datetime
import html
import http.cookiejar
import io
import json
import re
import threading
import time
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from PIL import Image, ImageTk

from pet_system import get_work_area
from pet_ui import THEME, CardFrame, PillButton, StyledEntry, apply_window_theme, get_dpi, make_header_card

WEIBO_UID = "7947218934"
WEIBO_PROFILE_URL = f"https://m.weibo.cn/profile/{WEIBO_UID}"
WEIBO_MOBILE_API_URL = (
    f"https://m.weibo.cn/api/container/getIndex"
    f"?type=uid&value={WEIBO_UID}&containerid=107603{WEIBO_UID}"
)
WEIBO_WEB_API_URL = (
    f"https://weibo.com/ajax/statuses/mymblog?uid={WEIBO_UID}&page=1&feature=0"
)

WEIBO_QR_IMAGE_API = "https://passport.weibo.com/sso/v2/qrcode/image?entry=miniblog&size=180"
WEIBO_QR_CHECK_API = "https://passport.weibo.com/sso/v2/qrcode/check"
WEIBO_SSO_LOGIN_API = "https://login.sina.com.cn/sso/login.php"

DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
MOBILE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)

# 1 小时轮询间隔（毫秒）
WEIBO_POLL_INTERVAL_MS = 3_600_000


@dataclass
class WeiboPost:
    post_id: str
    text: str
    created_at: str = ""
    url: str = WEIBO_PROFILE_URL
    is_retweet: bool = False
    is_top: bool = False


def clean_weibo_html(raw_html: str) -> str:
    """将微博 HTML 正文清洗为简洁可读的纯文本"""
    if not raw_html:
        return ""
    text = str(raw_html)
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"</p\s*>", " ", text, flags=re.IGNORECASE)
    text = re.sub(
        r'<img[^>]*alt=["\']([^"\']+)["\'][^>]*>',
        r"\1",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s*全文$", "…", text).strip()
    return text


def format_weibo_snippet(text: str, max_len: int = 88) -> str:
    """截断过长微博正文，适合桌宠气泡清晰展示"""
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if not cleaned:
        return "（发了一条纯图/视频动态，点击气泡直接去微博看~）"
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rstrip() + "…"


def _post_sort_key(post: WeiboPost) -> Tuple[int, str]:
    digits = re.sub(r"\D", "", post.post_id or "")
    num = int(digits) if digits else 0
    return (num, post.post_id or "")


def is_newer_post(new_id: str, old_id: str) -> bool:
    """判断 new_id 是否严格新于 old_id"""
    new_s = (new_id or "").strip()
    old_s = (old_id or "").strip()
    if not new_s or not old_s:
        return False
    if new_s == old_s:
        return False
    if new_s.isdigit() and old_s.isdigit():
        return int(new_s) > int(old_s)
    return True


def should_run_nolive_weibo_check(
    now: datetime.datetime,
    is_live: bool,
    streamed_today_date: str,
    weibo_nolive_checked_date: str,
) -> bool:
    """
    判断此刻是否应执行「10:10 未直播自动查微博」：
    - 小只芋每天早上 10 点直播，星期天休息（weekday == 6 不执行）
    - 周一至周六（weekday < 6）且时间 >= 10:10（在 10:10~13:59 早播窗口内）
    - 当前未开播、今天尚未记录过开播、且今天尚未执行过未开播查微博
    """
    if is_live:
        return False
    if now.weekday() >= 6:  # 星期天休息不执行
        return False
    today_s = now.date().isoformat()
    if streamed_today_date == today_s:
        return False
    if weibo_nolive_checked_date == today_s:
        return False
    hm = (now.hour, now.minute)
    return (10, 10) <= hm < (14, 0)


def _extract_xsrf_token(cookie_str: str) -> str:
    m = re.search(r"(?:^|;\s*)XSRF-TOKEN=([^;]+)", cookie_str or "")
    return urllib.parse.unquote(m.group(1)).strip() if m else ""


def _parse_json_or_jsonp(raw: str) -> dict:
    s = (raw or "").strip()
    if not s:
        return {}
    if s.startswith("{"):
        return json.loads(s)
    m = re.search(r"\((\{.*\})\)\s*;?\s*$", s, flags=re.DOTALL)
    if m:
        return json.loads(m.group(1))
    return json.loads(s)


def _cookies_to_header(jar: http.cookiejar.CookieJar, domain_suffix: str) -> str:
    pairs: Dict[str, str] = {}
    for c in jar:
        dom = (c.domain or "").lower()
        if dom.endswith(domain_suffix) or domain_suffix.lstrip(".") in dom:
            pairs[c.name] = c.value
    return "; ".join(f"{k}={v}" for k, v in pairs.items())


def parse_mobile_api_posts(payload: dict) -> List[WeiboPost]:
    """解析 m.weibo.cn/api/container/getIndex 返回的 JSON"""
    posts: List[WeiboPost] = []
    data = payload.get("data")
    if not isinstance(data, dict):
        return posts
    cards = data.get("cards")
    if not isinstance(cards, list):
        return posts

    for card in cards:
        if not isinstance(card, dict):
            continue
        mblog = card.get("mblog")
        if not isinstance(mblog, dict):
            continue
        post_id = str(mblog.get("id") or mblog.get("mid") or "").strip()
        if not post_id:
            continue

        title_obj = mblog.get("title")
        title_txt = title_obj.get("text", "") if isinstance(title_obj, dict) else ""
        is_top = bool(mblog.get("isTop")) or ("置顶" in str(title_txt))

        raw_text = mblog.get("text") or ""
        text = clean_weibo_html(raw_text)
        retweeted = mblog.get("retweeted_status")
        is_retweet = isinstance(retweeted, dict)
        if is_retweet:
            rt_user = ""
            if isinstance(retweeted.get("user"), dict):
                rt_user = str(retweeted["user"].get("screen_name") or "").strip()
            rt_text = clean_weibo_html(retweeted.get("text") or "")
            if rt_text:
                prefix = f"转发 @{rt_user}：" if rt_user else "转发："
                if text and text not in ("转发微博", "转发微博。"):
                    text = f"{text} // {prefix}{rt_text}"
                else:
                    text = f"{prefix}{rt_text}"

        bid = str(mblog.get("bid") or "").strip()
        scheme = str(card.get("scheme") or "").strip()
        if bid:
            url = f"https://m.weibo.cn/detail/{post_id}"
        elif scheme.startswith("http"):
            url = scheme
        else:
            url = f"https://m.weibo.cn/detail/{post_id}"

        posts.append(
            WeiboPost(
                post_id=post_id,
                text=text,
                created_at=str(mblog.get("created_at") or "").strip(),
                url=url,
                is_retweet=is_retweet,
                is_top=is_top,
            )
        )
    return posts


def parse_web_api_posts(payload: dict) -> List[WeiboPost]:
    """解析 weibo.com/ajax/statuses/mymblog 返回的 JSON"""
    posts: List[WeiboPost] = []
    data = payload.get("data")
    if not isinstance(data, dict):
        return posts
    items = data.get("list")
    if not isinstance(items, list):
        return posts

    for item in items:
        if not isinstance(item, dict):
            continue
        post_id = str(item.get("idstr") or item.get("id") or item.get("mid") or "").strip()
        if not post_id:
            continue
        title_obj = item.get("title")
        title_txt = title_obj.get("text", "") if isinstance(title_obj, dict) else ""
        is_top = bool(item.get("isTop")) or ("置顶" in str(title_txt))

        raw_text = item.get("text_raw") or item.get("text") or ""
        text = clean_weibo_html(raw_text)
        retweeted = item.get("retweeted_status")
        is_retweet = isinstance(retweeted, dict)
        if is_retweet:
            rt_user = ""
            if isinstance(retweeted.get("user"), dict):
                rt_user = str(retweeted["user"].get("screen_name") or "").strip()
            rt_text = clean_weibo_html(retweeted.get("text_raw") or retweeted.get("text") or "")
            if rt_text:
                prefix = f"转发 @{rt_user}：" if rt_user else "转发："
                if text and text not in ("转发微博", "转发微博。"):
                    text = f"{text} // {prefix}{rt_text}"
                else:
                    text = f"{prefix}{rt_text}"

        mblogid = str(item.get("mblogid") or "").strip()
        url = f"https://weibo.com/{WEIBO_UID}/{mblogid}" if mblogid else f"https://m.weibo.cn/detail/{post_id}"
        posts.append(
            WeiboPost(
                post_id=post_id,
                text=text,
                created_at=str(item.get("created_at") or "").strip(),
                url=url,
                is_retweet=is_retweet,
                is_top=is_top,
            )
        )
    return posts


def parse_rss_posts(xml_text: str) -> List[WeiboPost]:
    """解析标准 RSS 2.0 或 Atom XML 订阅源"""
    posts: List[WeiboPost] = []
    if not xml_text or "<" not in xml_text:
        return posts
    root = ET.fromstring(xml_text.strip())

    items = root.findall(".//item")
    if items:
        for item in items:
            title = (item.findtext("title") or "").strip()
            desc = (item.findtext("description") or "").strip()
            link = (item.findtext("link") or "").strip() or WEIBO_PROFILE_URL
            guid = (item.findtext("guid") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()

            m = re.search(r"(\d{12,})", link) or re.search(r"(\d{12,})", guid)
            post_id = m.group(1) if m else (guid or link or title)
            clean_desc = clean_weibo_html(desc)
            clean_title = clean_weibo_html(title)
            text = clean_desc if len(clean_desc) >= len(clean_title) else clean_title
            is_top = title.startswith("[置顶]") or title.startswith("【置顶】")
            posts.append(
                WeiboPost(
                    post_id=post_id,
                    text=text,
                    created_at=pub_date,
                    url=link,
                    is_top=is_top,
                )
            )
        return posts

    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries = root.findall("atom:entry", ns) or root.findall(".//entry")
    for entry in entries:
        title = (entry.findtext("atom:title", default="", namespaces=ns) or entry.findtext("title") or "").strip()
        summary = (
            entry.findtext("atom:summary", default="", namespaces=ns)
            or entry.findtext("atom:content", default="", namespaces=ns)
            or entry.findtext("summary")
            or entry.findtext("content")
            or ""
        ).strip()
        link_el = entry.find("atom:link", ns) or entry.find("link")
        link = (link_el.attrib.get("href", "") if link_el is not None else "").strip() or WEIBO_PROFILE_URL
        entry_id = (entry.findtext("atom:id", default="", namespaces=ns) or entry.findtext("id") or "").strip()
        updated = (entry.findtext("atom:updated", default="", namespaces=ns) or entry.findtext("updated") or "").strip()
        m = re.search(r"(\d{12,})", link) or re.search(r"(\d{12,})", entry_id)
        post_id = m.group(1) if m else (entry_id or link or title)
        clean_desc = clean_weibo_html(summary)
        clean_title = clean_weibo_html(title)
        text = clean_desc if len(clean_desc) >= len(clean_title) else clean_title
        posts.append(
            WeiboPost(
                post_id=post_id,
                text=text,
                created_at=updated,
                url=link,
            )
        )
    return posts


def pick_latest_post(posts: List[WeiboPost]) -> Optional[WeiboPost]:
    """优先忽略置顶微博，返回最新发布的一条"""
    if not posts:
        return None
    non_top = [p for p in posts if not p.is_top]
    pool = non_top if non_top else posts
    if any(re.search(r"\d{12,}", p.post_id or "") for p in pool):
        pool = sorted(pool, key=_post_sort_key, reverse=True)
    return pool[0]


class WeiboQRLoginClient:
    """微博官方扫码登录客户端（手机微博 App 扫一扫确认即自动保存会话）"""

    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def _headers(self, referer: str = "https://passport.weibo.com/sso/signin?entry=miniblog&source=miniblog") -> dict:
        return {
            "User-Agent": DESKTOP_UA,
            "Referer": referer,
            "Accept": "application/json, text/plain, */*",
        }

    def fetch_qr_code(self) -> Tuple[str, bytes]:
        """向微博官方接口申请登录二维码，返回 (qrid, png_bytes)"""
        req = urllib.request.Request(WEIBO_QR_IMAGE_API, headers=self._headers())
        with self.opener.open(req, timeout=10) as resp:
            payload = _parse_json_or_jsonp(resp.read().decode("utf-8", errors="ignore"))

        if int(payload.get("retcode", 0)) != 20000000 or not isinstance(payload.get("data"), dict):
            raise RuntimeError(str(payload.get("msg") or "获取微博登录二维码失败"))

        qrid = str(payload["data"].get("qrid") or "").strip()
        img_url = str(payload["data"].get("image") or "").strip()
        if not qrid or not img_url:
            raise RuntimeError("微博返回的二维码数据不完整")
        if img_url.startswith("//"):
            img_url = "https:" + img_url

        req_img = urllib.request.Request(img_url, headers=self._headers())
        with self.opener.open(req_img, timeout=10) as resp:
            img_bytes = resp.read()
        return qrid, img_bytes

    def check_qr_status(self, qrid: str) -> Tuple[str, str, dict]:
        """
        轮询扫码状态，返回 (status, message, data_dict):
          status: "waiting" | "scanned" | "confirmed" | "expired" | "error"
        """
        url = WEIBO_QR_CHECK_API + "?" + urllib.parse.urlencode(
            {
                "entry": "miniblog",
                "source": "miniblog",
                "url": f"https://weibo.com/u/{WEIBO_UID}",
                "qrid": qrid,
                "_": str(int(time.time() * 1000)),
            }
        )
        req = urllib.request.Request(url, headers=self._headers())
        with self.opener.open(req, timeout=10) as resp:
            payload = _parse_json_or_jsonp(resp.read().decode("utf-8", errors="ignore"))

        code = int(payload.get("retcode", -1))
        msg = str(payload.get("msg") or "")
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}

        if code == 50114001:
            return "waiting", "请打开手机「微博 App」扫一扫登录", {}
        if code == 50114002:
            return "scanned", "已扫码！请在手机微博上点击「确认登录」…", {}
        if code == 20000000:
            if data.get("url") or data.get("alt"):
                return "confirmed", "扫码确认成功，正在同步登录状态…", data
            return "error", f"登录确认返回数据为空，请刷新二维码重试", data
        if code in (50114003, 50114004, 50114015):
            return "expired", "二维码已过期，请点击「刷新登录二维码」", {}
        return "error", msg or f"未知状态 ({code})", {}

    def _follow_sso_url(self, start_url: str) -> Tuple[str, str]:
        """沿微博登录回调 URL 完成所有 HTTP/JS 跳转与跨域 Cookie 写入，返回 (uid, nick)"""
        uid = ""
        nick = ""
        next_url = start_url.strip()
        visited = set()

        for _ in range(6):
            if not next_url:
                break
            if next_url.startswith("//"):
                next_url = "https:" + next_url
            if next_url in visited or not next_url.startswith("http"):
                break
            visited.add(next_url)

            req = urllib.request.Request(
                next_url,
                headers={
                    "User-Agent": DESKTOP_UA,
                    "Referer": "https://passport.weibo.com/",
                    "Accept": "text/html,application/xhtml+xml,application/json,*/*",
                },
            )
            with self.opener.open(req, timeout=12) as resp:
                final_url = resp.geturl() or next_url
                body = resp.read().decode("utf-8", errors="ignore")

            # 提取响应中的 JSON 跨域列表或用户昵称（若为 JSON/JSONP）
            m_uid = re.search(r'"uniqueid"\s*:\s*"(\d+)"|"uid"\s*:\s*"(\d+)"', body)
            if m_uid and not uid:
                uid = m_uid.group(1) or m_uid.group(2) or ""
            m_nick = re.search(r'"displayname"\s*:\s*"([^"]+)"|"nick"\s*:\s*"([^"]+)"', body)
            if m_nick and not nick:
                raw_n = m_nick.group(1) or m_nick.group(2) or ""
                try:
                    nick = json.loads(f'"{raw_n}"')
                except Exception:
                    nick = raw_n

            # 处理可能内嵌的 crossDomainUrlList
            m_cd = re.search(r'"crossDomainUrlList"\s*:\s*(\[[^\]]+\])', body)
            if m_cd:
                try:
                    cd_urls = json.loads(m_cd.group(1))
                    for cu in cd_urls:
                        cu_s = str(cu or "").strip()
                        if cu_s.startswith("//"):
                            cu_s = "https:" + cu_s
                        if cu_s.startswith("http") and cu_s not in visited:
                            visited.add(cu_s)
                            try:
                                with self.opener.open(
                                    urllib.request.Request(cu_s, headers=self._headers("https://login.sina.com.cn/")),
                                    timeout=10,
                                ) as r_cd:
                                    r_cd.read(1024)
                            except Exception:
                                pass
                except Exception:
                    pass

            # 处理微博 SSO 常见的 JS 重定向（location.replace / setCrossDomainUrlList 后的跳转）
            m_js = re.search(
                r'(?:window\.)?location\.replace\(\s*["\']([^"\']+)["\']\s*\)',
                body,
            ) or re.search(
                r'(?:window\.)?location\.href\s*=\s*["\']([^"\']+)["\']',
                body,
            )
            if m_js:
                cand = m_js.group(1).replace("\\/", "/").strip()
                if cand.startswith("//"):
                    cand = "https:" + cand
                if cand.startswith("http") and cand != final_url and cand not in visited:
                    next_url = cand
                    continue
            break

        return uid, nick

    def complete_login(self, confirm_data: dict) -> dict:
        """
        根据扫码确认返回的数据（v2 返回 data.url，v1 返回 data.alt）完成微博正式登录会话。
        返回 {"uid": ..., "nick": ..., "cookie_web": ..., "cookie_mobile": ..., "login_time": ...}
        """
        uid = ""
        nick = ""
        redirect_url = str(confirm_data.get("url") or "").strip()
        alt = str(confirm_data.get("alt") or "").strip()

        # 1) v2 接口直接返回登录回调 url：沿链接完成重定向与 Cookie 写入
        if redirect_url:
            uid, nick = self._follow_sso_url(redirect_url)
            if not alt:
                q = urllib.parse.parse_qs(urllib.parse.urlparse(redirect_url).query)
                if q.get("alt"):
                    alt = q["alt"][0]

        # 2) 若尚未拿到 SUB 且存在 alt 票据，走 login.sina.com.cn/sso/login.php 跨域同步
        cookie_web = _cookies_to_header(self.jar, "weibo.com")
        cookie_mobile = _cookies_to_header(self.jar, "weibo.cn")
        if alt and ("SUB=" not in cookie_web and "SUB=" not in cookie_mobile):
            login_url = WEIBO_SSO_LOGIN_API + "?" + urllib.parse.urlencode(
                {
                    "entry": "miniblog",
                    "returntype": "TEXT",
                    "crossdomain": "1",
                    "cdult": "3",
                    "domain": "weibo.com",
                    "alt": alt,
                    "savestate": "30",
                }
            )
            req = urllib.request.Request(login_url, headers=self._headers())
            with self.opener.open(req, timeout=12) as resp:
                payload = _parse_json_or_jsonp(resp.read().decode("utf-8", errors="ignore"))

            uid = uid or str(payload.get("uid") or "").strip()
            nick = nick or str(payload.get("nick") or "").strip()
            cross_urls = payload.get("crossDomainUrlList") or []
            if isinstance(cross_urls, list):
                for u in cross_urls:
                    cu = str(u or "").strip()
                    if not cu:
                        continue
                    if cu.startswith("//"):
                        cu = "https:" + cu
                    try:
                        c_req = urllib.request.Request(cu, headers=self._headers("https://login.sina.com.cn/"))
                        with self.opener.open(c_req, timeout=10) as r:
                            r.read(1024)
                    except Exception:
                        pass

        # 3) 轻量访问微博页面以补充 XSRF-TOKEN，并尝试读取当前登录昵称
        for probe_url, ua in (
            (f"https://weibo.com/u/{WEIBO_UID}", DESKTOP_UA),
            (WEIBO_PROFILE_URL, MOBILE_UA),
        ):
            try:
                p_req = urllib.request.Request(probe_url, headers={"User-Agent": ua})
                with self.opener.open(p_req, timeout=8) as r:
                    r.read(2048)
            except Exception:
                pass

        cookie_web = _cookies_to_header(self.jar, "weibo.com")
        cookie_mobile = _cookies_to_header(self.jar, "weibo.cn")
        if "SUB=" not in cookie_web and "SUB=" in cookie_mobile:
            cookie_web = cookie_mobile
        if "SUB=" not in cookie_mobile and "SUB=" in cookie_web:
            cookie_mobile = cookie_web

        if "SUB=" not in cookie_web and "SUB=" not in cookie_mobile:
            raise RuntimeError("已完成扫码，但未能获取到微博登录凭证，请刷新二维码重试。")

        # 尝试从 m.weibo.cn/api/config 获取更友好的 uid 标识（失败不影响登录）
        if not nick and not uid:
            try:
                cfg_req = urllib.request.Request(
                    "https://m.weibo.cn/api/config",
                    headers={
                        "User-Agent": MOBILE_UA,
                        "Referer": WEIBO_PROFILE_URL,
                        "Cookie": cookie_mobile or cookie_web,
                    },
                )
                with self.opener.open(cfg_req, timeout=6) as r:
                    cfg_data = json.loads(r.read().decode("utf-8", errors="ignore")).get("data", {})
                    if isinstance(cfg_data, dict) and cfg_data.get("uid"):
                        uid = str(cfg_data["uid"])
            except Exception:
                pass

        return {
            "uid": uid,
            "nick": nick or (f"微博用户({uid})" if uid else "已登录微博账号"),
            "cookie_web": cookie_web,
            "cookie_mobile": cookie_mobile,
            "login_time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        }


class WeiboConfig:
    """本地微博监测配置（存储在 pet_weibo_config.json，不纳入版本库）"""

    def __init__(self, config_path: Path):
        self.config_path = config_path
        self.data = self._load()

    def _defaults(self) -> dict:
        return {
            "enabled": True,
            "cookie": "",
            "cookie_web": "",
            "cookie_mobile": "",
            "rss_url": "",
            "logged_in_uid": "",
            "logged_in_nick": "",
            "login_time": "",
        }

    def _load(self) -> dict:
        cfg = self._defaults()
        if self.config_path.exists():
            try:
                loaded = json.loads(self.config_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    cfg.update(loaded)
            except Exception:
                pass
        return cfg

    def save(self, updates: Optional[dict] = None):
        if updates:
            self.data.update(updates)
        try:
            self.config_path.write_text(
                json.dumps(self.data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def logout(self):
        self.save(
            {
                "cookie": "",
                "cookie_web": "",
                "cookie_mobile": "",
                "logged_in_uid": "",
                "logged_in_nick": "",
                "login_time": "",
            }
        )

    @property
    def enabled(self) -> bool:
        return bool(self.data.get("enabled", True))

    @property
    def cookie(self) -> str:
        return str(self.data.get("cookie", "")).strip()

    @property
    def cookie_web(self) -> str:
        return str(self.data.get("cookie_web", "")).strip() or self.cookie

    @property
    def cookie_mobile(self) -> str:
        return str(self.data.get("cookie_mobile", "")).strip() or self.cookie

    @property
    def rss_url(self) -> str:
        return str(self.data.get("rss_url", "")).strip()

    @property
    def logged_in_nick(self) -> str:
        return str(self.data.get("logged_in_nick", "")).strip()

    def is_logged_in(self) -> bool:
        return bool(self.cookie_web or self.cookie_mobile or self.rss_url)


class WeiboMonitor:
    """后台异步检测小只芋微博动态"""

    def __init__(
        self,
        config_path: Path,
        dispatch: Callable[[Callable], None],
        on_result: Callable[[Optional[WeiboPost], str, str], None],
    ):
        """
        on_result(post, reason, error_code)
          - reason: "startup_sync" | "hourly" | "no_live_1010" | "manual"
          - error_code: "" | "need_auth" | "empty" | "network"
        """
        self.config = WeiboConfig(config_path)
        self.dispatch = dispatch
        self.on_result = on_result
        self.last_post: Optional[WeiboPost] = None
        self.last_error: str = ""
        self._checking: bool = False

    def fetch_latest_sync(
        self,
        override_cookie: Optional[str] = None,
        override_rss_url: Optional[str] = None,
    ) -> Tuple[Optional[WeiboPost], str]:
        """
        同步拉取最新一条微博。
        返回 (WeiboPost | None, error_code)，error_code 为 "" / "need_auth" / "empty" / "network"。
        """
        rss_url = (override_rss_url if override_rss_url is not None else self.config.rss_url).strip()
        if override_cookie is not None:
            cookie_web = override_cookie.strip()
            cookie_mobile = override_cookie.strip()
        else:
            cookie_web = self.config.cookie_web
            cookie_mobile = self.config.cookie_mobile

        # 1) 若配置了自定义 RSS 源，优先使用
        if rss_url:
            try:
                req = urllib.request.Request(
                    rss_url,
                    headers={
                        "User-Agent": DESKTOP_UA,
                        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
                    },
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    xml_raw = resp.read().decode("utf-8", errors="ignore")
                posts = parse_rss_posts(xml_raw)
                latest = pick_latest_post(posts)
                if latest:
                    return latest, ""
                return None, "empty"
            except urllib.error.HTTPError as e:
                if e.code in (401, 403, 432) and not (cookie_web or cookie_mobile):
                    return None, "need_auth"
                if not (cookie_web or cookie_mobile):
                    return None, "network"
            except Exception:
                if not (cookie_web or cookie_mobile):
                    return None, "network"

        auth_error = False

        # 2) 若有网页端登录会话（扫码登录默认获得），优先走 weibo.com 官方 Ajax 接口
        if cookie_web:
            web_headers = {
                "User-Agent": DESKTOP_UA,
                "Accept": "application/json, text/plain, */*",
                "Referer": f"https://weibo.com/u/{WEIBO_UID}",
                "X-Requested-With": "XMLHttpRequest",
                "Cookie": cookie_web,
            }
            xsrf = _extract_xsrf_token(cookie_web)
            if xsrf:
                web_headers["X-XSRF-TOKEN"] = xsrf
            try:
                req = urllib.request.Request(WEIBO_WEB_API_URL, headers=web_headers)
                with urllib.request.urlopen(req, timeout=10) as resp:
                    raw = resp.read().decode("utf-8", errors="ignore")
                payload = json.loads(raw)
                if payload.get("ok") == 1:
                    posts = parse_web_api_posts(payload)
                    latest = pick_latest_post(posts)
                    if latest:
                        return latest, ""
                    return None, "empty"
                auth_error = True
            except urllib.error.HTTPError as e:
                if e.code in (401, 403, 418, 432):
                    auth_error = True
            except Exception:
                pass

        # 3) 移动端 m.weibo.cn 官方 JSON 接口（带 Cookie 或未登录探测）
        mobile_headers = {
            "User-Agent": MOBILE_UA,
            "Accept": "application/json, text/plain, */*",
            "Referer": WEIBO_PROFILE_URL,
            "X-Requested-With": "XMLHttpRequest",
            "MWeibo-Pwa": "1",
        }
        if cookie_mobile:
            mobile_headers["Cookie"] = cookie_mobile

        try:
            req = urllib.request.Request(WEIBO_MOBILE_API_URL, headers=mobile_headers)
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
            payload = json.loads(raw)
            if payload.get("ok") == 1:
                posts = parse_mobile_api_posts(payload)
                latest = pick_latest_post(posts)
                if latest:
                    return latest, ""
                return None, "empty"
            if payload.get("ok") in (-100, 0):
                auth_error = True
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 418, 432):
                auth_error = True
        except Exception:
            pass

        return None, ("need_auth" if auth_error or not (cookie_web or cookie_mobile) else "network")

    def check_async(self, reason: str = "hourly"):
        if self._checking and reason not in ("manual", "no_live_1010"):
            return
        self._checking = True
        threading.Thread(target=self._worker, args=(reason,), daemon=True).start()

    def _worker(self, reason: str):
        try:
            post, err = self.fetch_latest_sync()
            if post is not None:
                self.last_post = post
                self.last_error = ""
            else:
                self.last_error = err
            self.dispatch(lambda: self.on_result(post, reason, err))
        finally:
            self._checking = False


class WeiboSettingsDialog:
    """微博一键扫码登录与监测设置面板（手机微博扫一扫即登录，无需复制 Cookie）"""

    def __init__(self, pet):
        self.pet = pet
        self.win: Optional[tk.Toplevel] = None
        self.var_enabled: Optional[tk.BooleanVar] = None
        self.var_rss: Optional[tk.StringVar] = None
        self.txt_cookie: Optional[tk.Text] = None
        self.lbl_account: Optional[tk.Label] = None
        self.lbl_qr_img: Optional[tk.Label] = None
        self.lbl_qr_status: Optional[tk.Label] = None
        self.btn_logout: Optional[tk.Button] = None
        self.adv_frame: Optional[tk.Frame] = None
        self._adv_open: bool = False
        self._qr_photo: Optional[ImageTk.PhotoImage] = None
        self._qr_client: Optional[WeiboQRLoginClient] = None
        self._qr_id: str = ""
        self._poll_token: int = 0
        self._poll_after_id: Optional[str] = None
        self._dpi_scale: float = 1.0

    def show(self):
        if self.win and tk.Toplevel.winfo_exists(self.win):
            self.win.deiconify()
            self.win.lift()
            return

        win = tk.Toplevel(self.pet.root)
        self.win = win
        win.title("🐦 小只芋微博登录与动态监测")
        apply_window_theme(win, icon_path=self.pet.app_dir / "assets" / "app_icon.ico", topmost=True)
        win.resizable(True, True)
        win.protocol("WM_DELETE_WINDOW", self._on_close)

        dpi_scale = get_dpi(win)
        self._dpi_scale = dpi_scale
        pad = int(15 * dpi_scale)
        self._adv_open = False

        # 顶部柔樱标题卡
        top = make_header_card(
            win,
            title="🐦 登录微博 · 开启小只芋动态自动推送",
            subtitle=(
                "· 手机打开「微博 App」扫一扫即可直接登录，无需手动复制配置\n"
                "· 登录后每小时自动检测小只芋新微博并推送说话；周一至周六 10:10 未开播自动查微博"
            ),
            dpi=dpi_scale,
        )
        top.pack(fill=tk.X, padx=pad, pady=(pad, int(10 * dpi_scale)))

        # 主体柔影卡片：登录状态 + 扫码区
        card_wrap = CardFrame(win, padx=int(15 * dpi_scale), pady=int(13 * dpi_scale))
        card_wrap.pack(fill=tk.BOTH, expand=True, padx=pad, pady=(0, pad))
        card = card_wrap.body

        cfg = self.pet.weibo_monitor.config
        self.var_enabled = tk.BooleanVar(value=cfg.enabled)
        tk.Checkbutton(
            card,
            text="启用每小时自动监测新微博 + 周一至周六 10:10 未直播自动查微博（周日休息）",
            variable=self.var_enabled,
            command=self._on_toggle_enabled,
            font=(THEME["font"], 9, "bold"),
            fg=THEME["ink"],
            bg=THEME["card"],
            activebackground=THEME["card"],
            selectcolor="#FFE4EF",
            cursor="hand2",
        ).pack(anchor="w", pady=(0, int(10 * dpi_scale)))

        # 当前账号状态栏
        acct_row = tk.Frame(
            card,
            bg=THEME["inset"],
            highlightthickness=1,
            highlightbackground=THEME["inset_border"],
            padx=int(12 * dpi_scale),
            pady=int(8 * dpi_scale),
        )
        acct_row.pack(fill=tk.X, pady=(0, int(12 * dpi_scale)))

        self.lbl_account = tk.Label(
            acct_row,
            text="",
            font=(THEME["font"], 9, "bold"),
            fg=THEME["ink"],
            bg=THEME["inset"],
            anchor="w",
        )
        self.lbl_account.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.btn_logout = PillButton(
            acct_row,
            text="退出登录",
            command=self._on_logout,
            variant="ghost",
            font_size=8,
            bold=False,
            padx=int(10 * dpi_scale),
            pady=int(3 * dpi_scale),
            radius=8,
            parent_bg=THEME["inset"],
        )
        self.btn_logout.pack(side=tk.RIGHT)

        # 二维码扫码登录中心区域（磨砂柔粉细边框替代黑框）
        qr_box = tk.Frame(card, bg=THEME["card"])
        qr_box.pack(fill=tk.X, pady=(0, int(8 * dpi_scale)))

        qr_px = int(176 * dpi_scale)
        qr_frame = tk.Frame(
            qr_box,
            bg="#FFFFFF",
            highlightthickness=1,
            highlightbackground=THEME["accent_soft_border"],
            padx=int(8 * dpi_scale),
            pady=int(8 * dpi_scale),
        )
        qr_frame.pack(pady=(2, int(8 * dpi_scale)))

        self.lbl_qr_img = tk.Label(
            qr_frame,
            text="正在获取微博登录二维码…",
            font=(THEME["font"], 9),
            fg=THEME["ink_muted"],
            bg=THEME["inset"],
            width=24,
            height=10,
            bd=0,
        )
        self.lbl_qr_img.pack()
        self._qr_px = qr_px

        self.lbl_qr_status = tk.Label(
            qr_box,
            text="请使用手机「微博 App」扫一扫登录",
            font=(THEME["font"], 9, "bold"),
            fg=THEME["ink_accent"],
            bg=THEME["card"],
            wraplength=int(440 * dpi_scale),
            justify=tk.CENTER,
        )
        self.lbl_qr_status.pack(fill=tk.X, pady=(0, int(10 * dpi_scale)))

        qr_btn_row = tk.Frame(qr_box, bg=THEME["card"])
        qr_btn_row.pack()
        PillButton(
            qr_btn_row,
            text="🔄 刷新登录二维码",
            command=self._start_qr_login,
            variant="primary",
            font_size=9,
            bold=True,
            padx=int(13 * dpi_scale),
            pady=int(6 * dpi_scale),
            parent_bg=THEME["card"],
        ).pack(side=tk.LEFT, padx=(0, int(8 * dpi_scale)))

        PillButton(
            qr_btn_row,
            text="🔍 立即测试读取微博",
            command=self._on_test_current,
            variant="soft",
            font_size=9,
            bold=False,
            padx=int(11 * dpi_scale),
            pady=int(6 * dpi_scale),
            parent_bg=THEME["card"],
        ).pack(side=tk.LEFT, padx=(0, int(8 * dpi_scale)))

        PillButton(
            qr_btn_row,
            text="🐦 打开微博主页",
            command=lambda: webbrowser.open(WEIBO_PROFILE_URL),
            variant="warm",
            font_size=9,
            bold=False,
            padx=int(11 * dpi_scale),
            pady=int(6 * dpi_scale),
            parent_bg=THEME["card"],
        ).pack(side=tk.LEFT)

        # 折叠式高级选项
        adv_toggle = tk.Label(
            card,
            text="▸ 高级选项（手动配置 Cookie / 自定义 RSS 源）",
            font=(THEME["font"], 8),
            fg=THEME["ink_muted"],
            bg=THEME["card"],
            anchor="w",
            cursor="hand2",
        )
        adv_toggle.pack(fill=tk.X, pady=(int(10 * dpi_scale), 0))
        self._adv_toggle = adv_toggle
        adv_toggle.bind("<Button-1>", lambda _e: self._toggle_advanced())

        self.adv_frame = tk.Frame(
            card,
            bg=THEME["inset"],
            highlightthickness=1,
            highlightbackground=THEME["inset_border"],
            padx=int(11 * dpi_scale),
            pady=int(9 * dpi_scale),
        )
        tk.Label(
            self.adv_frame,
            text="自定义 RSS 订阅地址（可选）：",
            font=(THEME["font"], 8, "bold"),
            fg=THEME["ink_body"],
            bg=THEME["inset"],
            anchor="w",
        ).pack(fill=tk.X)
        self.var_rss = tk.StringVar(value=cfg.rss_url)
        StyledEntry(
            self.adv_frame,
            textvariable=self.var_rss,
            font=("Consolas", 8),
            padx=7,
            pady=4,
        ).pack(fill=tk.X, pady=(3, int(8 * dpi_scale)))

        tk.Label(
            self.adv_frame,
            text="手动 Cookie（可选，仅在扫码不可用时使用）：",
            font=(THEME["font"], 8, "bold"),
            fg=THEME["ink_body"],
            bg=THEME["inset"],
            anchor="w",
        ).pack(fill=tk.X)
        cookie_wrap = tk.Frame(self.adv_frame, bg=THEME["input_border"], padx=1, pady=1)
        cookie_wrap.pack(fill=tk.X, pady=(3, int(8 * dpi_scale)))
        self.txt_cookie = tk.Text(
            cookie_wrap,
            height=2,
            wrap=tk.WORD,
            font=("Consolas", 8),
            bg="#FFFFFF",
            fg=THEME["ink"],
            insertbackground=THEME["accent"],
            bd=0,
            relief="flat",
            padx=6,
            pady=4,
        )
        self.txt_cookie.pack(fill=tk.X)
        if cfg.cookie:
            self.txt_cookie.insert("1.0", cfg.cookie)

        PillButton(
            self.adv_frame,
            text="💾 保存高级配置",
            command=self._on_save_advanced,
            variant="soft",
            font_size=8,
            bold=True,
            padx=int(11 * dpi_scale),
            pady=int(4 * dpi_scale),
            radius=8,
            parent_bg=THEME["inset"],
        ).pack(anchor="e")

        self._refresh_account_banner()
        self._fit_window()

        # 若尚未登录，自动立刻加载登录二维码；若已登录，也允许用户随时点刷新换号
        if not cfg.is_logged_in():
            self._start_qr_login()
        else:
            self.lbl_qr_img.config(
                image="",
                text="✅ 已登录微博账号\n\n如需切换账号或重新登录\n点击下方「刷新登录二维码」即可",
                width=26,
                height=9,
            )
            self.lbl_qr_status.config(
                text="当前登录状态有效，可点击「立即测试读取微博」确认~",
                fg="#2E7D32",
            )

    def _fit_window(self):
        if not (self.win and tk.Toplevel.winfo_exists(self.win)):
            return
        self.win.update_idletasks()
        wl, wt, wr, wb = get_work_area()
        s = self._dpi_scale
        fit_w = min(max(int(500 * s), self.win.winfo_reqwidth() + int(24 * s)), wr - wl - 48)
        fit_h = min(max(int(440 * s), self.win.winfo_reqheight() + int(16 * s)), wb - wt - 48)
        self.win.minsize(int(440 * s), int(380 * s))
        cx = wl + (wr - wl - fit_w) // 2
        cy = wt + (wb - wt - fit_h) // 2
        self.win.geometry(f"{fit_w}x{fit_h}+{cx}+{cy}")

    def _toggle_advanced(self):
        if not self.adv_frame:
            return
        self._adv_open = not self._adv_open
        if self._adv_open:
            self._adv_toggle.config(text="▾ 高级选项（手动配置 Cookie / 自定义 RSS 源）")
            self.adv_frame.pack(fill=tk.X, pady=(4, 0))
        else:
            self._adv_toggle.config(text="▸ 高级选项（手动配置 Cookie / 自定义 RSS 源）")
            self.adv_frame.pack_forget()
        self._fit_window()

    def _refresh_account_banner(self):
        cfg = self.pet.weibo_monitor.config
        if not (self.lbl_account and tk.Label.winfo_exists(self.lbl_account)):
            return
        if cfg.is_logged_in():
            nick = cfg.logged_in_nick or ("已配置 RSS 源" if cfg.rss_url else "已配置登录凭证")
            lt = cfg.data.get("login_time", "")
            lt_part = f" · 登录于 {lt}" if lt else ""
            self.lbl_account.config(text=f"✅ 当前状态：已登录（{nick}{lt_part}）", fg="#2E7D32")
            if self.btn_logout and self.btn_logout.winfo_exists():
                self.btn_logout.pack(side=tk.RIGHT)
        else:
            self.lbl_account.config(text="🔓 当前状态：未登录（请用手机微博扫码登录）", fg="#B84B72")
            if self.btn_logout and self.btn_logout.winfo_exists():
                self.btn_logout.pack_forget()

    def _cancel_qr_poll(self):
        self._poll_token += 1
        if self._poll_after_id and self.win and tk.Toplevel.winfo_exists(self.win):
            try:
                self.win.after_cancel(self._poll_after_id)
            except Exception:
                pass
        self._poll_after_id = None

    def _on_close(self):
        self._cancel_qr_poll()
        if self.win and tk.Toplevel.winfo_exists(self.win):
            self.win.destroy()
        self.win = None

    def _on_toggle_enabled(self):
        enabled = bool(self.var_enabled.get()) if self.var_enabled else True
        self.pet.weibo_monitor.config.save({"enabled": enabled})

    def _on_logout(self):
        self._cancel_qr_poll()
        self.pet.weibo_monitor.config.logout()
        self._refresh_account_banner()
        self.pet.profile.refresh()
        self._start_qr_login()

    def _start_qr_login(self):
        self._cancel_qr_poll()
        token = self._poll_token
        self._qr_client = WeiboQRLoginClient()
        self._qr_id = ""
        if self.lbl_qr_img and tk.Label.winfo_exists(self.lbl_qr_img):
            self.lbl_qr_img.config(image="", text="正在向微博获取登录二维码…", width=24, height=10)
        if self.lbl_qr_status and tk.Label.winfo_exists(self.lbl_qr_status):
            self.lbl_qr_status.config(text="正在连接微博官方登录接口…", fg="#B84B72")

        def _fetch_worker():
            try:
                qrid, img_bytes = self._qr_client.fetch_qr_code()

                def _on_ready():
                    if token != self._poll_token or not (self.win and tk.Toplevel.winfo_exists(self.win)):
                        return
                    self._qr_id = qrid
                    try:
                        pil_img = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
                        pil_img = pil_img.resize((self._qr_px, self._qr_px), Image.Resampling.NEAREST)
                        self._qr_photo = ImageTk.PhotoImage(pil_img)
                        self.lbl_qr_img.config(
                            image=self._qr_photo,
                            text="",
                            width=self._qr_px,
                            height=self._qr_px,
                        )
                    except Exception:
                        self.lbl_qr_img.config(image="", text="二维码图像渲染失败，请重试")
                        return
                    self.lbl_qr_status.config(
                        text="📱 请打开手机「微博 App」→ 右上角扫一扫 → 扫描上方二维码登录",
                        fg="#4A2535",
                    )
                    self._fit_window()
                    self._schedule_qr_poll(token, delay_ms=1800)

                self.pet._dispatch_ui(_on_ready)
            except Exception as e:
                err_msg = str(e)

                def _on_err():
                    if token != self._poll_token or not (self.win and tk.Toplevel.winfo_exists(self.win)):
                        return
                    self.lbl_qr_img.config(image="", text="获取二维码失败\n请检查网络后点击刷新", width=24, height=10)
                    self.lbl_qr_status.config(text=f"❌ 无法获取微博二维码：{err_msg}", fg="#C62828")

                self.pet._dispatch_ui(_on_err)

        threading.Thread(target=_fetch_worker, daemon=True).start()

    def _schedule_qr_poll(self, token: int, delay_ms: int = 2000):
        if token != self._poll_token or not (self.win and tk.Toplevel.winfo_exists(self.win)):
            return
        self._poll_after_id = self.win.after(delay_ms, lambda: self._poll_qr_once(token))

    def _poll_qr_once(self, token: int):
        if token != self._poll_token or not self._qr_client or not self._qr_id:
            return
        client = self._qr_client
        qrid = self._qr_id

        def _worker():
            try:
                status, msg, confirm_data = client.check_qr_status(qrid)
                if status == "confirmed" and confirm_data:
                    self.pet._dispatch_ui(
                        lambda: self._update_qr_status_ui(token, "⏳ 已确认登录，正在同步微博会话…", "#B84B72")
                    )
                    try:
                        login_info = client.complete_login(confirm_data)
                    except Exception as ex:
                        err_text = str(ex)
                        self.pet._dispatch_ui(
                            lambda: self._update_qr_status_ui(token, f"❌ {err_text}", "#C62828")
                        )
                        return

                    def _on_logged_in():
                        if token != self._poll_token:
                            return
                        self._cancel_qr_poll()
                        self.pet.weibo_monitor.config.save(
                            {
                                "enabled": bool(self.var_enabled.get()) if self.var_enabled else True,
                                "cookie_web": login_info["cookie_web"],
                                "cookie_mobile": login_info["cookie_mobile"],
                                "logged_in_uid": login_info["uid"],
                                "logged_in_nick": login_info["nick"],
                                "login_time": login_info["login_time"],
                            }
                        )
                        self._refresh_account_banner()
                        self.pet.profile.refresh()
                        if self.lbl_qr_img and tk.Label.winfo_exists(self.lbl_qr_img):
                            self.lbl_qr_img.config(
                                image="",
                                text=f"🎉 登录成功！\n\n欢迎你，{login_info['nick']}\n正在同步小只芋最新微博…",
                                width=26,
                                height=9,
                            )
                        if self.lbl_qr_status and tk.Label.winfo_exists(self.lbl_qr_status):
                            self.lbl_qr_status.config(
                                text=f"✅ 已自动保存登录状态（{login_info['nick']}），以后无需重复扫码！",
                                fg="#2E7D32",
                            )
                        # 登录成功后立刻让小只芋去读一次最新微博并播报
                        self.pet.weibo_monitor.check_async(reason="manual")

                    self.pet._dispatch_ui(_on_logged_in)
                    return

                def _on_tick():
                    if token != self._poll_token or not (self.win and tk.Toplevel.winfo_exists(self.win)):
                        return
                    if status == "waiting":
                        self.lbl_qr_status.config(
                            text="📱 请打开手机「微博 App」→ 扫一扫上方二维码登录",
                            fg="#4A2535",
                        )
                        self._schedule_qr_poll(token, delay_ms=2000)
                    elif status == "scanned":
                        self.lbl_qr_status.config(
                            text="✅ 已扫描！请在手机微博上点击「确认登录」…",
                            fg="#2E7D32",
                        )
                        self._schedule_qr_poll(token, delay_ms=1500)
                    elif status == "expired":
                        self.lbl_qr_status.config(
                            text="⏰ 二维码已过期，请点击「🔄 刷新登录二维码」",
                            fg="#B86B00",
                        )
                    else:
                        self.lbl_qr_status.config(text=f"⚠️ {msg}", fg="#C62828")
                        self._schedule_qr_poll(token, delay_ms=3000)

                self.pet._dispatch_ui(_on_tick)
            except Exception:
                # 偶发网络抖动时继续温和重试
                self.pet._dispatch_ui(lambda: self._schedule_qr_poll(token, delay_ms=2800))

        threading.Thread(target=_worker, daemon=True).start()

    def _update_qr_status_ui(self, token: int, text: str, color: str):
        if token == self._poll_token and self.lbl_qr_status and tk.Label.winfo_exists(self.lbl_qr_status):
            self.lbl_qr_status.config(text=text, fg=color)

    def _on_test_current(self):
        if self.lbl_qr_status and tk.Label.winfo_exists(self.lbl_qr_status):
            self.lbl_qr_status.config(text="正在读取小只芋最新微博，请稍等……", fg="#B84B72")

        def _worker():
            post, err = self.pet.weibo_monitor.fetch_latest_sync()

            def _done():
                if not (self.lbl_qr_status and tk.Label.winfo_exists(self.lbl_qr_status)):
                    return
                if post:
                    snippet = format_weibo_snippet(post.text, max_len=66)
                    t_part = f"（{post.created_at}）" if post.created_at else ""
                    self.lbl_qr_status.config(text=f"✅ 读取成功{t_part}：{snippet}", fg="#2E7D32")
                elif err == "need_auth":
                    self.lbl_qr_status.config(
                        text="❌ 尚未登录或登录已过期，请用手机微博扫码登录~",
                        fg="#C62828",
                    )
                else:
                    self.lbl_qr_status.config(text="❌ 网络连接失败，请稍后重试。", fg="#C62828")

            self.pet._dispatch_ui(_done)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_save_advanced(self):
        enabled = bool(self.var_enabled.get()) if self.var_enabled else True
        cookie = self.txt_cookie.get("1.0", tk.END).strip() if self.txt_cookie else ""
        cookie = re.sub(r"^cookie\s*:\s*", "", cookie, flags=re.IGNORECASE)
        cookie = re.sub(r"[\r\n]+", " ", cookie).strip()
        rss_url = self.var_rss.get().strip() if self.var_rss else ""
        self.pet.weibo_monitor.config.save(
            {
                "enabled": enabled,
                "cookie": cookie,
                "rss_url": rss_url,
            }
        )
        self._refresh_account_banner()
        self.pet.profile.refresh()
        if self.lbl_qr_status and tk.Label.winfo_exists(self.lbl_qr_status):
            self.lbl_qr_status.config(text="✅ 高级配置已保存，正在测试读取最新微博…", fg="#2E7D32")
        self.pet.weibo_monitor.check_async(reason="manual")
