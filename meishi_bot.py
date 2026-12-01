# -*- coding: utf-8 -*-
"""
刷关模拟器 2.1.1 (Flash) - FCBrowser《美食大战老鼠》后台自动闯关助手
特性：
1. 纯后台虚拟鼠标消息（WM_MOUSEMOVE + WM_LBUTTONDOWN/UP + 自动右键取消余卡），完全不抢占真实鼠标。
2. 零闪烁实时后台画面同步（约 7 FPS），可像小窗监视器一样实时观察后台浏览器反馈。
3. 完整的【多卡组管理 & 卡片库保存】（支持保存卡组内每张卡的名称、坐标与自动截取卡片缩略图）。
4. 自由直观的【选卡 -> 放卡位置】可视化布阵编排：
   - 选中卡组里的任意卡片，直接在实时画面上点击场地即可添加放卡点；
   - 实时画面叠加显示带编号与卡名的布阵落点标记；
   - 随时更换某一步点击哪张卡、调整放到哪个坐标、上移/下移顺序、修改间隔与单步开关。
5. 完整闭环：自动选定特定卡组并开战 -> 自动点卡放卡 & 后台扫火苗 -> 识别“继续战斗” -> 战斗结束翻牌收尾。
"""

import ast
import atexit
import base64
import copy
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import tkinter as tk

APP_VERSION = "3.0.0"
UPDATE_REPO = "liuhongbo20080713-bot/meishi---------bot"
UPDATE_BRANCH = "main"


def _parse_version_tuple(ver_str: str) -> tuple:
    nums = [int(x) for x in re.findall(r"\d+", str(ver_str or ""))]
    return tuple(nums) if nums else (0,)


def _build_update_urls(rel_path: str, ref: str = None, cache_bust: bool = False) -> list:
    """生成多条国内直连加速源 + GitHub 原链兜底地址（自动轮询，免梯子也能秒连）"""
    rf = (ref or UPDATE_BRANCH).strip()
    rp = rel_path.lstrip("/")
    qs = f"?t={int(time.time())}" if cache_bust else ""
    raw_url = f"https://raw.githubusercontent.com/{UPDATE_REPO}/{rf}/{rp}"
    return [
        ("ghfast加速源", f"https://ghfast.top/{raw_url}{qs}"),
        ("gh-proxy加速源", f"https://gh-proxy.com/{raw_url}{qs}"),
        ("Fastly-CDN", f"https://fastly.jsdelivr.net/gh/{UPDATE_REPO}@{rf}/{rp}"),
        ("Gcore-CDN", f"https://gcore.jsdelivr.net/gh/{UPDATE_REPO}@{rf}/{rp}"),
        ("jsDelivr-CDN", f"https://cdn.jsdelivr.net/gh/{UPDATE_REPO}@{rf}/{rp}"),
        ("GitHub原链", f"{raw_url}{qs}"),
    ]


def _fetch_from_mirrors(rel_path: str, ref: str = None, expected_sha256: str = "", cache_bust: bool = False, timeout: float = 8.0):
    """依次轮询所有镜像下载文件，若提供 expected_sha256 则自动做完整性校验，返回 (bytes, source_name, err_list)"""
    errs = []
    headers = {
        "User-Agent": f"MeishiBot/{APP_VERSION}",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }
    for src_name, url in _build_update_urls(rel_path, ref=ref, cache_bust=cache_bust):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if getattr(resp, "status", 200) != 200:
                    errs.append(f"{src_name}: HTTP {resp.status}")
                    continue
                data = resp.read()
            if not data:
                errs.append(f"{src_name}: 空响应")
                continue
            if expected_sha256:
                got = hashlib.sha256(data).hexdigest().lower()
                if got != expected_sha256.strip().lower():
                    errs.append(f"{src_name}: SHA256校验不匹配")
                    continue
            return data, src_name, errs
        except Exception as e:
            errs.append(f"{src_name}: {e}")
    return None, "", errs
from tkinter import ttk, messagebox, simpledialog, filedialog
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageTk
import psutil

# ==================== 1. 开启高分屏 DPI 感知 ====================
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_CHAR = 0x0102
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
MK_LBUTTON = 0x0001
MK_RBUTTON = 0x0002
VK_BACK = 0x08
VK_RETURN = 0x0D
VK_END = 0x23
VK_RIGHT = 0x27
VK_DELETE = 0x2E
PW_RENDERFULLCONTENT = 0x00000002
GA_ROOT = 2
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
LWA_ALPHA = 0x00000002
HWND_TOP = 0
HWND_BOTTOM = 1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SW_MAXIMIZE = 3
SW_SHOWNOACTIVATE = 4
SW_SHOW = 5

user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = wintypes.LONG
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
user32.SetWindowLongW.restype = wintypes.LONG
user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF, wintypes.BYTE, wintypes.DWORD]
user32.SetLayeredWindowAttributes.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.SetWindowPos.restype = wintypes.BOOL
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# 固定本机用户数据目录：以后无论更新/解压到哪个新版本文件夹，都会自动无缝继承所有卡组、模板、火苗字形与账号！
DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "MeishiBotData")
os.makedirs(DATA_DIR, exist_ok=True)


def _auto_migrate_local_data_to_appdata():
    """首次启用固定本机数据目录时，若 DATA_DIR 尚无配置而当前程序目录已有旧配置，自动无损迁移过去"""
    dst_cfg = os.path.join(DATA_DIR, "meishi_config.json")
    src_cfg = os.path.join(BASE_DIR, "meishi_config.json")
    if os.path.isfile(dst_cfg) or not os.path.isfile(src_cfg):
        return
    try:
        shutil.copy2(src_cfg, dst_cfg)
    except Exception:
        return
    ign = shutil.ignore_patterns("LOCK", "lockfile", "*.tmp", "SingletonLock", "SingletonCookie", "SingletonSocket")
    for sub in ("meishi_templates", "card_icons", "fire_digits", "backups", "ff_profiles"):
        s_sub = os.path.join(BASE_DIR, sub)
        d_sub = os.path.join(DATA_DIR, sub)
        if os.path.isdir(s_sub):
            try:
                shutil.copytree(s_sub, d_sub, dirs_exist_ok=True, ignore=ign)
            except Exception:
                pass


_auto_migrate_local_data_to_appdata()

CONFIG_FILE = os.path.join(DATA_DIR, "meishi_config.json")
TEMPLATE_DIR = os.path.join(DATA_DIR, "meishi_templates")
PROFILE_TPL_ROOT = os.path.join(TEMPLATE_DIR, "profiles")
NAV_TEMPLATE_DIR = os.path.join(TEMPLATE_DIR, "nav")
CARD_ICON_DIR = os.path.join(DATA_DIR, "card_icons")
FIRE_DIGIT_DIR = os.path.join(DATA_DIR, "fire_digits")
BACKUP_DIR = os.path.join(DATA_DIR, "backups")
FF_PROFILE_ROOT = os.path.join(DATA_DIR, "ff_profiles")
LOG_FILE = os.path.join(DATA_DIR, "bot_debug.log")
DEFAULT_LOGIN_URL = "https://news.7k7k.com/msdzls/?lt"
os.makedirs(TEMPLATE_DIR, exist_ok=True)
os.makedirs(PROFILE_TPL_ROOT, exist_ok=True)
os.makedirs(NAV_TEMPLATE_DIR, exist_ok=True)
os.makedirs(CARD_ICON_DIR, exist_ok=True)
os.makedirs(FIRE_DIGIT_DIR, exist_ok=True)
os.makedirs(BACKUP_DIR, exist_ok=True)
os.makedirs(FF_PROFILE_ROOT, exist_ok=True)


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


_crypt32 = ctypes.windll.crypt32
_kernel32 = ctypes.windll.kernel32
_crypt32.CryptProtectData.argtypes = [
    ctypes.POINTER(_DATA_BLOB), wintypes.LPCWSTR, ctypes.POINTER(_DATA_BLOB),
    ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DATA_BLOB),
]
_crypt32.CryptProtectData.restype = wintypes.BOOL
_crypt32.CryptUnprotectData.argtypes = [
    ctypes.POINTER(_DATA_BLOB), ctypes.POINTER(wintypes.LPWSTR), ctypes.POINTER(_DATA_BLOB),
    ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DATA_BLOB),
]
_crypt32.CryptUnprotectData.restype = wintypes.BOOL


def encrypt_secret(plain: str) -> str:
    """使用 Windows 原生 DPAPI 仅对当前本机当前 Windows 用户加密密码（绝不明文落盘）"""
    if not plain:
        return ""
    try:
        raw = plain.encode("utf-8")
        buf = ctypes.create_string_buffer(raw, len(raw))
        in_b = _DATA_BLOB(len(raw), buf)
        out_b = _DATA_BLOB()
        if not _crypt32.CryptProtectData(ctypes.byref(in_b), "MeishiBotCred", None, None, None, 0, ctypes.byref(out_b)):
            return ""
        try:
            data = ctypes.string_at(out_b.pbData, out_b.cbData)
            return "dpapi:" + base64.b64encode(data).decode("ascii")
        finally:
            _kernel32.LocalFree(out_b.pbData)
    except Exception:
        return ""


def decrypt_secret(token: str) -> str:
    """解密由本机 Windows DPAPI 加密保存的密码"""
    if not token:
        return ""
    if not token.startswith("dpapi:"):
        return token
    try:
        raw = base64.b64decode(token[6:])
        buf = ctypes.create_string_buffer(raw, len(raw))
        in_b = _DATA_BLOB(len(raw), buf)
        out_b = _DATA_BLOB()
        if not _crypt32.CryptUnprotectData(ctypes.byref(in_b), None, None, None, None, 0, ctypes.byref(out_b)):
            return ""
        try:
            return ctypes.string_at(out_b.pbData, out_b.cbData).decode("utf-8")
        finally:
            _kernel32.LocalFree(out_b.pbData)
    except Exception:
        return ""


def detect_ffbrowser_exe(saved_path: str = "") -> str:
    """自动查找本机完整版 Flash 浏览器 (FFBrowser.exe) 路径"""
    if saved_path and os.path.isfile(saved_path):
        return saved_path
    try:
        for p in psutil.process_iter(["name", "exe"]):
            if (p.info.get("name") or "").lower() == "ffbrowser.exe":
                exe_p = p.info.get("exe") or ""
                if exe_p and os.path.isfile(exe_p):
                    return exe_p
    except Exception:
        pass
    candidates = [
        r"",
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "FlashGameBrowser", "FFBrowser.exe"),
        r"C:\Program Files (x86)\FlashGameBrowser\FFBrowser.exe",
        r"C:\Program Files\FlashGameBrowser\FFBrowser.exe",
        r"D:\FlashGameBrowser\FFBrowser.exe",
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return ""


def _safe_profile_dirname(name: str) -> str:
    clean = re.sub(r'[\\/:*?"<>|]+', "_", (name or "default").strip())
    return clean or "default"

CARD_PALETTE = [
    "#ff7043", "#42a5f5", "#66bb6a", "#ab47bc", "#ffa726",
    "#26c6da", "#ec407a", "#8d6e63", "#26a69a", "#7e57c2",
    "#d4e157", "#ffca28", "#5c6bc0", "#ef5350",
]

# 卡片三层补阵分层（简洁明了，按顺序：基础层 → 辅助层 → 主力层；不补阵则跳过）
CARD_ROLES = [
    ("base",    "🧱基础层", "解决地图种卡限制（如盘子、软糖），补阵第 1 优先"),
    ("support", "⚡辅助层", "提供火苗/增幅/控场（如火盆、坩埚、冰沙），补阵第 2 优先"),
    ("main",    "⚔主力层", "核心输出与不占格主力（如法师蛇、炎凰马、烤串、蜜糖），补阵第 3 优先"),
    ("skip",    "🚫不补阵", "铲子等，第 2 轮起自动跳过绝不误铲"),
]
CARD_ROLE_LABEL = {k: lbl for k, lbl, _ in CARD_ROLES}


def _infer_card_role(card_name: str) -> str:
    n = (card_name or "").strip()
    if "铲" in n:
        return "skip"
    if any(k in n for k in ("盘", "软糖", "荷叶", "棉花糖")):
        return "base"
    if any(k in n for k in ("火盆", "火炉", "坩埚", "冰", "可乐", "布丁", "瓜", "葫芦", "小火")):
        return "support"
    return "main"


def _get_card_role(card: dict) -> str:
    if not card:
        return "main"
    r = card.get("role")
    if r in CARD_ROLE_LABEL:
        return r
    return _infer_card_role(card.get("name", ""))


def _is_card_overlay(card: dict) -> bool:
    if not card:
        return False
    if "overlay" in card:
        return bool(card["overlay"])
    return "蜜糖" in (card.get("name") or "")

# ==================== 1.5 内置护眼多套现代 UI 皮肤（零额外依赖） ====================
THEME_ORDER = ["dark", "warm", "mist"]
UI_THEMES = {
    "dark": {
        "label": "深蓝暗夜",
        "is_dark": True,
        "bg": "#161b26",
        "card": "#1e2636",
        "border": "#2e3b52",
        "fg": "#e2e8f0",
        "muted": "#94a3b8",
        "accent": "#3b82f6",
        "accent_hover": "#2563eb",
        "accent_fg": "#ffffff",
        "btn_bg": "#283347",
        "btn_hover": "#36455e",
        "btn_fg": "#e2e8f0",
        "input_bg": "#121822",
        "input_fg": "#f1f5f9",
        "input_border": "#3a4b68",
        "tab_bg": "#182030",
        "tab_sel_bg": "#2563eb",
        "tab_sel_fg": "#ffffff",
        "tab_fg": "#94a3b8",
        "th_bg": "#243046",
        "th_fg": "#cbd5e1",
        "row_odd": "#1a2232",
        "row_even": "#202a3d",
        "row_sel": "#1d4ed8",
        "row_sel_fg": "#ffffff",
        "canvas_bg": "#10151f",
        "log_bg": "#0f141e",
        "log_fg": "#cbd5e1",
        "log_ts": "#64748b",
        "log_ok": "#4ade80",
        "log_fire": "#fbbf24",
        "log_warn": "#fb923c",
        "log_trophy": "#38bdf8",
        "log_info": "#a5b4fc",
        "fps_fg": "#4ade80",
        "hwnd_fg": "#60a5fa",
        "fire_fg": "#fbbf24",
        "clear_fg": "#38bdf8",
        "prog_fg": "#fb923c",
        "tip_fg": "#4ade80",
        "hero_fg": "#fb923c",
        "start_bg": "#16a34a",
        "stop_bg": "#dc2626",
        "stealth_bg": "#4f46e5",
        "stealth_on_bg": "#ea580c",
        "qbtn_bg": "#283347",
        "qbtn_fg": "#e2e8f0",
        "caption_bgr": 0x00261B16,
        "caption_text_bgr": 0x00F0E8E2,
    },
    "warm": {
        "label": "暖米美食",
        "is_dark": False,
        "bg": "#f4ede3",
        "card": "#fdf8f1",
        "border": "#dfd0bc",
        "fg": "#3d2f24",
        "muted": "#7c6a58",
        "accent": "#d97706",
        "accent_hover": "#b45309",
        "accent_fg": "#ffffff",
        "btn_bg": "#efe4d4",
        "btn_hover": "#e4d4be",
        "btn_fg": "#3d2f24",
        "input_bg": "#ffffff",
        "input_fg": "#3d2f24",
        "input_border": "#cfbda5",
        "tab_bg": "#eadcc9",
        "tab_sel_bg": "#d97706",
        "tab_sel_fg": "#ffffff",
        "tab_fg": "#6d5b49",
        "th_bg": "#efe3d2",
        "th_fg": "#4a3828",
        "row_odd": "#fdf9f3",
        "row_even": "#f6ede1",
        "row_sel": "#d97706",
        "row_sel_fg": "#ffffff",
        "canvas_bg": "#241e18",
        "log_bg": "#241e18",
        "log_fg": "#e7dccb",
        "log_ts": "#a89984",
        "log_ok": "#8ec07c",
        "log_fire": "#fabd2f",
        "log_warn": "#fe8019",
        "log_trophy": "#83a598",
        "log_info": "#d3869b",
        "fps_fg": "#2f855a",
        "hwnd_fg": "#0369a1",
        "fire_fg": "#c2410c",
        "clear_fg": "#15803d",
        "prog_fg": "#c2410c",
        "tip_fg": "#2f855a",
        "hero_fg": "#c2410c",
        "start_bg": "#2f855a",
        "stop_bg": "#c53030",
        "stealth_bg": "#6d597a",
        "stealth_on_bg": "#ea580c",
        "qbtn_bg": "#efe4d4",
        "qbtn_fg": "#3d2f24",
        "caption_bgr": 0x00E3EDF4,
        "caption_text_bgr": 0x00242F3D,
    },
    "mist": {
        "label": "雾蓝极简",
        "is_dark": False,
        "bg": "#edf2f7",
        "card": "#ffffff",
        "border": "#d3deea",
        "fg": "#1e293b",
        "muted": "#64748b",
        "accent": "#0284c7",
        "accent_hover": "#0369a1",
        "accent_fg": "#ffffff",
        "btn_bg": "#e6eef6",
        "btn_hover": "#d6e4f2",
        "btn_fg": "#1e293b",
        "input_bg": "#f8fafc",
        "input_fg": "#1e293b",
        "input_border": "#cbd5e1",
        "tab_bg": "#e2ebf4",
        "tab_sel_bg": "#0284c7",
        "tab_sel_fg": "#ffffff",
        "tab_fg": "#475569",
        "th_bg": "#e9f0f7",
        "th_fg": "#334155",
        "row_odd": "#ffffff",
        "row_even": "#f5f8fc",
        "row_sel": "#0284c7",
        "row_sel_fg": "#ffffff",
        "canvas_bg": "#1c222d",
        "log_bg": "#1b212c",
        "log_fg": "#d8e1ec",
        "log_ts": "#94a3b8",
        "log_ok": "#4ade80",
        "log_fire": "#fbbf24",
        "log_warn": "#fb923c",
        "log_trophy": "#38bdf8",
        "log_info": "#93c5fd",
        "fps_fg": "#16a34a",
        "hwnd_fg": "#0284c7",
        "fire_fg": "#ea580c",
        "clear_fg": "#0369a1",
        "prog_fg": "#ea580c",
        "tip_fg": "#16a34a",
        "hero_fg": "#ea580c",
        "start_bg": "#16a34a",
        "stop_bg": "#dc2626",
        "stealth_bg": "#4f46e5",
        "stealth_on_bg": "#ea580c",
        "qbtn_bg": "#e6eef6",
        "qbtn_fg": "#1e293b",
        "caption_bgr": 0x00F7F2ED,
        "caption_text_bgr": 0x003B291E,
    },
}


def _make_modern_indicators(theme: dict, sz: int = 20):
    """用 4 倍超采样 PIL 绘制高清抗锯齿现代圆角勾选框(✓)与单选圆点(●)，彻底告别 clam 丑蓝叉！"""
    scale = 4
    S = sz * scale
    bg_card = theme["card"]
    in_bg = theme["input_bg"]
    in_bd = theme["input_border"]
    acc = theme["accent"]
    acc_fg = theme["accent_fg"]

    def _chk(checked: bool, hovered: bool):
        im = Image.new("RGBA", (S, S), bg_card)
        d = ImageDraw.Draw(im)
        pad = int(S * 0.08)
        rad = int(S * 0.24)
        bw = max(3, int(S * 0.085))
        if checked:
            d.rounded_rectangle([pad, pad, S - pad, S - pad], radius=rad, fill=acc, outline=acc, width=bw)
            # 画一个精致流畅的白色对勾 ✓
            p1 = (int(S * 0.26), int(S * 0.52))
            p2 = (int(S * 0.43), int(S * 0.70))
            p3 = (int(S * 0.75), int(S * 0.31))
            lw = max(5, int(S * 0.115))
            d.line([p1, p2, p3], fill=acc_fg, width=lw, joint="curve")
            # 端点圆帽润色
            r_cap = lw // 2
            for px, py in (p1, p2, p3):
                d.ellipse([px - r_cap, py - r_cap, px + r_cap, py + r_cap], fill=acc_fg)
        else:
            bd = acc if hovered else in_bd
            d.rounded_rectangle([pad, pad, S - pad, S - pad], radius=rad, fill=in_bg, outline=bd, width=bw)
        return im.resize((sz, sz), Image.Resampling.LANCZOS)

    def _rad(selected: bool, hovered: bool):
        im = Image.new("RGBA", (S, S), bg_card)
        d = ImageDraw.Draw(im)
        pad = int(S * 0.08)
        bw = max(3, int(S * 0.09))
        if selected:
            d.ellipse([pad, pad, S - pad, S - pad], fill=acc, outline=acc, width=bw)
            inner = int(S * 0.31)
            d.ellipse([inner, inner, S - inner, S - inner], fill=acc_fg)
        else:
            bd = acc if hovered else in_bd
            d.ellipse([pad, pad, S - pad, S - pad], fill=in_bg, outline=bd, width=bw)
        return im.resize((sz, sz), Image.Resampling.LANCZOS)

    return {
        "chk_off": _chk(False, False),
        "chk_on": _chk(True, False),
        "chk_hov": _chk(False, True),
        "rad_off": _rad(False, False),
        "rad_on": _rad(True, False),
        "rad_hov": _rad(False, True),
    }


def apply_win11_titlebar(tk_win, theme: dict):
    """同步 Windows 10/11 沉浸式暗色/彩色标题栏（不兼容的系统自动安全忽略）"""
    try:
        tk_win.update_idletasks()
        hwnd = user32.GetParent(tk_win.winfo_id()) or tk_win.winfo_id()
        dwmapi = ctypes.windll.dwmapi
        dark_val = ctypes.c_int(1 if theme.get("is_dark") else 0)
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark_val), ctypes.sizeof(dark_val))
        cap_val = ctypes.c_int(int(theme.get("caption_bgr", 0x00261B16)))
        dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cap_val), ctypes.sizeof(cap_val))
        txt_val = ctypes.c_int(int(theme.get("caption_text_bgr", 0x00F0E8E2)))
        dwmapi.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(txt_val), ctypes.sizeof(txt_val))
    except Exception:
        pass


# ==================== 2. Win32 底层窗口与后台操作封装 ====================
class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


def make_lparam(x: int, y: int) -> int:
    return ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF)


def get_window_text(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def get_class_name(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def get_root_window(hwnd: int) -> int:
    if not hwnd or not user32.IsWindow(hwnd):
        return 0
    return user32.GetAncestor(hwnd, GA_ROOT) or hwnd


def set_window_stealth(root_hwnd: int, enable: bool, orig_state=None):
    """
    一键切换目标顶层窗口的【彻底隐身 + 鼠标穿透】（专攻最大化 Chromium/FFBrowser/FCBrowser GPU DirectComposition！）：
    - 开启时：
      1. 若窗口处于最小化先后台静默展开；
      2. 记录原始坐标 (x, y, w, h)、是否最大化 (WS_MAXIMIZE) 与样式；
      3. 关键修复：先剥离 WS_MAXIMIZE 标志解锁 Windows 最大化位置锁死（但不触发 SW_RESTORE 缩窗！），
         再用原尺寸 (rw, rh) 平滑移至屏幕右下角外侧仅留 2px 接触桌面（坐标 100% 不变，且防 Chromium 休眠！）；
      4. 叠加 WS_EX_LAYERED | WS_EX_TRANSPARENT + alpha=1 + HWND_BOTTOM，连角落 2px 也隐形穿透。
    - 关闭时：瞬间还原尺寸/坐标/最大化状态与不透明样式并前置显示。
    """
    GWL_STYLE = -16
    WS_MAXIMIZE = 0x01000000
    if not root_hwnd or not user32.IsWindow(root_hwnd):
        return False, orig_state
    if enable:
        if user32.IsIconic(root_hwnd):
            user32.ShowWindow(root_hwnd, SW_SHOWNOACTIVATE)
            time.sleep(0.12)
        rl, rt, rr, rb = get_window_rect(root_hwnd)
        rw, rh = max(100, rr - rl), max(100, rb - rt)
        cur_ex = user32.GetWindowLongW(root_hwnd, GWL_EXSTYLE)
        cur_style = user32.GetWindowLongW(root_hwnd, GWL_STYLE)
        was_zoomed = bool(user32.IsZoomed(root_hwnd) or (cur_style & WS_MAXIMIZE))
        saved = (
            {
                "ex": cur_ex,
                "style": cur_style,
                "x": rl,
                "y": rt,
                "w": rw,
                "h": rh,
                "zoomed": was_zoomed,
            }
            if not isinstance(orig_state, dict)
            else orig_state
        )

        # 计算虚拟桌面右下角（兼容单屏与多屏扩展，保留 2px 接触主屏底角防止 Chromium 触发遮挡休眠）
        vx = user32.GetSystemMetrics(76)  # SM_XVIRTUALSCREEN
        vy = user32.GetSystemMetrics(77)  # SM_YVIRTUALSCREEN
        vw = user32.GetSystemMetrics(78)  # SM_CXVIRTUALSCREEN
        vh = user32.GetSystemMetrics(79)  # SM_CYVIRTUALSCREEN
        pw = user32.GetSystemMetrics(0)   # SM_CXSCREEN
        ph = user32.GetSystemMetrics(1)   # SM_CYSCREEN
        hide_x = max(pw, vx + vw) - 2
        hide_y = min(ph, vy + vh) - 2

        # 关键：最大化窗口 (WS_MAXIMIZE) 会被 Windows DWM 锁死在屏幕内，SetWindowPos 移不动！
        # 直接剥离 WS_MAXIMIZE 位而不调用 SW_RESTORE，既能解锁移动又能 100% 保持原窗口像素尺寸不变！
        if cur_style & WS_MAXIMIZE:
            user32.SetWindowLongW(root_hwnd, GWL_STYLE, cur_style & (~WS_MAXIMIZE))

        new_ex = cur_ex | WS_EX_LAYERED | WS_EX_TRANSPARENT
        user32.SetWindowLongW(root_hwnd, GWL_EXSTYLE, new_ex)
        user32.SetLayeredWindowAttributes(root_hwnd, 0, 1, LWA_ALPHA)
        user32.SetWindowPos(
            root_hwnd,
            HWND_BOTTOM,
            int(hide_x),
            int(hide_y),
            int(rw),
            int(rh),
            SWP_NOACTIVATE | SWP_FRAMECHANGED,
        )
        # 二次确认：个别 Chromium 窗口首帧会抗拒非最大化移动，补发一次确保移出视野且尺寸不变
        nl, nt, _, _ = get_window_rect(root_hwnd)
        if nl < pw - 100 and nt < ph - 100:
            user32.SetWindowPos(
                root_hwnd,
                HWND_BOTTOM,
                int(hide_x),
                int(hide_y),
                int(rw),
                int(rh),
                SWP_NOACTIVATE | SWP_FRAMECHANGED,
            )
        return True, saved
    else:
        cur_ex = user32.GetWindowLongW(root_hwnd, GWL_EXSTYLE)
        if cur_ex & WS_EX_LAYERED:
            user32.SetLayeredWindowAttributes(root_hwnd, 0, 255, LWA_ALPHA)
        was_zoomed = False
        if isinstance(orig_state, dict):
            restore_ex = orig_state.get("ex", cur_ex) & (~WS_EX_TRANSPARENT)
            rx = int(orig_state.get("x", 0))
            ry = int(orig_state.get("y", 0))
            rw = int(orig_state.get("w", 0))
            rh = int(orig_state.get("h", 0))
            was_zoomed = bool(orig_state.get("zoomed", False))
            if "style" in orig_state:
                user32.SetWindowLongW(root_hwnd, GWL_STYLE, orig_state["style"] & (~WS_MAXIMIZE))
            flags = (SWP_FRAMECHANGED if (rw > 100 and rh > 100) else (SWP_NOSIZE | SWP_FRAMECHANGED))
        else:
            restore_ex = cur_ex & (~WS_EX_TRANSPARENT) & (~WS_EX_LAYERED)
            rx, ry, rw, rh = 0, 0, 0, 0
            flags = SWP_NOMOVE | SWP_NOSIZE | SWP_FRAMECHANGED
        user32.SetWindowLongW(root_hwnd, GWL_EXSTYLE, restore_ex)
        user32.SetWindowPos(root_hwnd, HWND_TOP, rx, ry, rw, rh, flags)
        user32.ShowWindow(root_hwnd, SW_MAXIMIZE if was_zoomed else SW_SHOW)
        return True, None


def get_window_rect(hwnd: int):
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect.left, rect.top, rect.right, rect.bottom


def get_client_offset(hwnd: int):
    wl, wt, _, _ = get_window_rect(hwnd)
    pt = wintypes.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return pt.x - wl, pt.y - wt


def get_deepest_child_at_screen_point(root_hwnd: int, screen_x: int, screen_y: int) -> int:
    best_hwnd = root_hwnd
    best_area = 999999999
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HWND, wintypes.LPARAM)

    def cb(ch, _):
        nonlocal best_hwnd, best_area
        if user32.IsWindowVisible(ch):
            l, t, r, b = get_window_rect(ch)
            if l <= screen_x <= r and t <= screen_y <= b:
                area = (r - l) * (b - t)
                if area > 1000 and area <= best_area:
                    best_area = area
                    best_hwnd = ch
        return 1

    user32.EnumChildWindows(root_hwnd, WNDENUMPROC(cb), 0)
    return best_hwnd


_NON_GAME_PROCS = (
    "antigravity", "code", "cursor", "windsurf", "explorer", "cmd", "powershell", "pwsh",
    "windowsterminal", "wt", "notepad", "python", "pythonw", "wechat", "weixin",
    "qq", "tim", "dingtalk", "feishu", "clash", "verge", "devenv", "idea", "pycharm",
)


def _is_non_game_proc(pname: str) -> bool:
    pn = (pname or "").lower()
    if not pn:
        return False
    base = pn[:-4] if pn.endswith(".exe") else pn
    return any(base == k or k in base for k in _NON_GAME_PROCS)


def _get_proc_name_by_hwnd(hwnd: int) -> str:
    try:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value:
            return (psutil.Process(pid.value).name() or "").lower()
    except Exception:
        pass
    return ""


def find_fcbrowser_windows(profile_to_name: dict = None):
    """
    智能扫描 FCBrowser / FFBrowser 游戏窗口并按匹配度打分（绝不扫描脚本自身进程）：
    自动从进程 --user-data-dir 参数反查该窗口对应的账号备注名，方便多开一眼区分与一键切换！
    返回: [(hwnd, desc, score, prof_key), ...]
    """
    prof_map = profile_to_name or {}
    pid_names = {}
    pid_prof = {}
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            pid_i = p.info["pid"]
            pname = (p.info["name"] or "").lower()
            pid_names[pid_i] = pname
            if "ffbrowser" in pname or "fcbrowser" in pname:
                for arg in (p.info.get("cmdline") or []):
                    if arg.lower().startswith("--user-data-dir="):
                        udir = arg.split("=", 1)[1].strip().strip('"').rstrip("\\/")
                        pkey = os.path.basename(udir).lower()
                        if pkey:
                            pid_prof[pid_i] = (pkey, prof_map.get(pkey, pkey))
                        break
        except Exception:
            pass

    candidates = []
    my_pid = os.getpid()
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HWND, wintypes.LPARAM)

    def top_cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return 1
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        # 绝不扫描脚本自身进程窗口
        if pid.value == my_pid:
            return 1
        pname = pid_names.get(pid.value, "")
        # 严格过滤 IDE / 编辑器 / 终端 / 聊天软件等非游戏进程（防止标题带“美食/Flash”被误识别或误隐身！）
        if _is_non_game_proc(pname):
            return 1
        pkey, acc_label = pid_prof.get(pid.value, ("", ""))
        title = get_window_text(hwnd)
        cls = get_class_name(hwnd)
        l, t, r, b = get_window_rect(hwnd)
        w, h = r - l, b - t
        is_fcbrowser = ("fcbrowser" in pname) or ("ffbrowser" in pname) or ("fcbrowser" in cls.lower())
        is_flash = "flash" in pname or "flash" in title.lower()
        has_meishi = "美食" in title
        if (is_fcbrowser or is_flash or has_meishi) and w > 200 and h > 200:
            base_score = 0
            if is_fcbrowser:
                base_score += 1000
            elif is_flash:
                base_score += 150
            if has_meishi:
                base_score += 500
            top_score = base_score + min(150, int((w * h) / 25000))
            tag_top = f"[账号:{acc_label}]" if acc_label else "[顶层]"
            candidates.append((hwnd, f"{tag_top} HWND={hwnd} | {title or cls} ({w}x{h})", top_score, pkey))

            def child_cb(ch, __):
                if user32.IsWindowVisible(ch):
                    cl, ct, cr, cb_ = get_window_rect(ch)
                    cw, ch_h = cr - cl, cb_ - ct
                    if cw > 300 and ch_h > 200:
                        c_cls = get_class_name(ch)
                        c_title = get_window_text(ch)
                        c_score = base_score + min(200, int((cw * ch_h) / 20000))
                        if "Chrome_RenderWidgetHostHWND" in c_cls:
                            c_score += 450
                        elif "Flash" in c_cls or "NativeWindow" in c_cls:
                            c_score += 350
                        elif "Chrome_WidgetWin" in c_cls:
                            c_score += 150
                        tag_ch = f"[{acc_label}]" if acc_label else "[子渲染层]"
                        candidates.append(
                            (ch, f"  └─ {tag_ch} HWND={ch} | {c_cls} ({cw}x{ch_h})", c_score, pkey)
                        )
                return 1

            user32.EnumChildWindows(hwnd, WNDENUMPROC(child_cb), 0)
        return 1

    user32.EnumWindows(WNDENUMPROC(top_cb), 0)
    return candidates


def _to_client_xy(hwnd: int, x: int, y: int):
    ox, oy = get_client_offset(hwnd)
    return max(0, int(x) - ox), max(0, int(y) - oy)


def bg_move(hwnd: int, x: int, y: int):
    cx, cy = _to_client_xy(hwnd, x, y)
    user32.PostMessageW(hwnd, WM_MOUSEMOVE, 0, make_lparam(cx, cy))


def bg_right_click(hwnd: int, x: int, y: int):
    cx, cy = _to_client_xy(hwnd, x, y)
    lparam = make_lparam(cx, cy)
    user32.PostMessageW(hwnd, WM_MOUSEMOVE, 0, lparam)
    time.sleep(0.03)
    user32.PostMessageW(hwnd, WM_RBUTTONDOWN, MK_RBUTTON, lparam)
    time.sleep(0.05)
    user32.PostMessageW(hwnd, WM_RBUTTONUP, 0, lparam)


def bg_click_fast(hwnd: int, x: int, y: int):
    """稳健高速后台左键点击（移动后停留 36ms > 1个Flash渲染帧，确保网格高亮与点击 100% 生效）"""
    cx, cy = _to_client_xy(hwnd, x, y)
    lparam = make_lparam(cx, cy)
    user32.PostMessageW(hwnd, WM_MOUSEMOVE, 0, lparam)
    time.sleep(0.036)
    user32.PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, lparam)
    time.sleep(0.036)
    user32.PostMessageW(hwnd, WM_LBUTTONUP, 0, lparam)


def bg_send_vk(hwnd: int, vk: int):
    """纯后台发送单次虚拟按键（带扫描码，兼容 Chromium 渲染层）"""
    scan = user32.MapVirtualKeyW(vk, 0) & 0xFF
    lp_down = 1 | (scan << 16)
    lp_up = 1 | (scan << 16) | (1 << 30) | (1 << 31)
    user32.PostMessageW(hwnd, WM_KEYDOWN, vk, lp_down)
    time.sleep(0.008)
    user32.PostMessageW(hwnd, WM_KEYUP, vk, lp_up)


def bg_clear_and_type(hwnd: int, x: int, y: int, text: str):
    """纯后台点击输入框 -> 清空残留字符(用方向右键替代END绝不滚屏) -> 逐字输入账号/密码"""
    bg_click_fast(hwnd, x, y)
    time.sleep(0.06)
    bg_click_fast(hwnd, x, y)
    time.sleep(0.08)
    for _ in range(18):
        bg_send_vk(hwnd, VK_RIGHT)
    for _ in range(28):
        bg_send_vk(hwnd, VK_BACK)
    for _ in range(12):
        bg_send_vk(hwnd, VK_DELETE)
    time.sleep(0.04)
    for ch in text:
        code = ord(ch)
        scan = user32.MapVirtualKeyW(code, 0) & 0xFF
        lp = 1 | (scan << 16)
        user32.PostMessageW(hwnd, WM_CHAR, code, lp)
        time.sleep(0.025)


def bg_click(hwnd: int, x: int, y: int, right_cancel: bool = False):
    cx, cy = _to_client_xy(hwnd, x, y)
    lparam = make_lparam(cx, cy)
    user32.PostMessageW(hwnd, WM_MOUSEMOVE, 0, lparam)
    time.sleep(0.03)
    user32.PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, lparam)
    time.sleep(0.04)
    user32.PostMessageW(hwnd, WM_LBUTTONUP, 0, lparam)
    if right_cancel:
        time.sleep(0.06)
        user32.PostMessageW(hwnd, WM_RBUTTONDOWN, MK_RBUTTON, lparam)
        time.sleep(0.05)
        user32.PostMessageW(hwnd, WM_RBUTTONUP, 0, lparam)


SRCCOPY = 0x00CC0020
COLORONCOLOR = 3


class FastWindowCapturer:
    """
    高速 GDI 缓存截屏器（专为 2K/4K 窗口 30~60 FPS 实时预览优化）：
    1. 复用 GDI MemoryDC / Bitmap 与内存缓冲区，消除每帧 13MB 重复分配；
    2. 首次自动探测并缓存直接抓取 vs 根窗口裁剪模式，避免每帧重复 PrintWindow；
    3. 预览模式直接使用 Windows GDI 硬件加速 StretchBlt 缩放后再拷贝像素（内存拷贝量减少 92%），
       并使用 BGRX 零拷贝直出 RGB，轻松跑到 30~60 FPS！
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._mode_cache = {}  # hwnd -> ("direct" | "root")
        self._src_dc = None
        self._src_bmp = None
        self._src_old = None
        self._src_size = (0, 0)
        self._src_buf = None
        self._src_bmi = None

        self._dst_dc = None
        self._dst_bmp = None
        self._dst_old = None
        self._dst_size = (0, 0)
        self._dst_buf = None
        self._dst_bmi = None

    def _make_bmi(self, w: int, h: int):
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0
        return bmi

    def _ensure_src(self, ref_dc, w: int, h: int):
        if self._src_size != (w, h) or not self._src_dc:
            if self._src_dc:
                gdi32.SelectObject(self._src_dc, self._src_old)
                gdi32.DeleteObject(self._src_bmp)
                gdi32.DeleteDC(self._src_dc)
            self._src_dc = gdi32.CreateCompatibleDC(ref_dc)
            self._src_bmp = gdi32.CreateCompatibleBitmap(ref_dc, w, h)
            self._src_old = gdi32.SelectObject(self._src_dc, self._src_bmp)
            self._src_size = (w, h)
            self._src_buf = None
            self._src_bmi = self._make_bmi(w, h)

    def _ensure_dst(self, ref_dc, w: int, h: int):
        if self._dst_size != (w, h) or not self._dst_dc:
            if self._dst_dc:
                gdi32.SelectObject(self._dst_dc, self._dst_old)
                gdi32.DeleteObject(self._dst_bmp)
                gdi32.DeleteDC(self._dst_dc)
            self._dst_dc = gdi32.CreateCompatibleDC(ref_dc)
            self._dst_bmp = gdi32.CreateCompatibleBitmap(ref_dc, w, h)
            self._dst_old = gdi32.SelectObject(self._dst_dc, self._dst_bmp)
            gdi32.SetStretchBltMode(self._dst_dc, COLORONCOLOR)
            self._dst_size = (w, h)
            self._dst_buf = ctypes.create_string_buffer(w * h * 4)
            self._dst_bmi = self._make_bmi(w, h)

    def _probe_and_print(self, hwnd: int):
        """执行 PrintWindow 到 _src_dc，返回 (cap_hwnd, crop_l, crop_t, target_w, target_h) 或 None"""
        l, t, r, b = get_window_rect(hwnd)
        w, h = r - l, b - t
        if w <= 10 or h <= 10:
            return None

        mode = self._mode_cache.get(hwnd)
        if mode is None:
            # 首次探测 direct 模式是否有效（抽样检查防全黑）
            hdc = user32.GetWindowDC(hwnd)
            if not hdc:
                return None
            try:
                self._ensure_src(hdc, w, h)
                ok = user32.PrintWindow(hwnd, self._src_dc, PW_RENDERFULLCONTENT)
                if ok:
                    self._ensure_dst(hdc, 64, 64)
                    gdi32.StretchBlt(self._dst_dc, 0, 0, 64, 64, self._src_dc, 0, 0, w, h, SRCCOPY)
                    gdi32.GetDIBits(self._dst_dc, self._dst_bmp, 0, 64, self._dst_buf, ctypes.byref(self._dst_bmi), 0)
                    sample = np.frombuffer(self._dst_buf, dtype=np.uint8)
                    if float(sample.std()) > 3.0:
                        self._mode_cache[hwnd] = "direct"
                        return hwnd, 0, 0, w, h
            finally:
                user32.ReleaseDC(hwnd, hdc)

            root_hwnd = user32.GetAncestor(hwnd, GA_ROOT)
            if root_hwnd and root_hwnd != hwnd:
                self._mode_cache[hwnd] = "root"
                mode = "root"
            else:
                self._mode_cache[hwnd] = "direct"
                mode = "direct"

        if mode == "root":
            root_hwnd = user32.GetAncestor(hwnd, GA_ROOT)
            if not root_hwnd or not user32.IsWindow(root_hwnd):
                self._mode_cache.pop(hwnd, None)
                return None
            rl, rt, rr, rb = get_window_rect(root_hwnd)
            rw, rh = rr - rl, rb - rt
            if rw <= 10 or rh <= 10:
                return None
            hdc = user32.GetWindowDC(root_hwnd)
            if not hdc:
                return None
            try:
                self._ensure_src(hdc, rw, rh)
                ok = user32.PrintWindow(root_hwnd, self._src_dc, PW_RENDERFULLCONTENT)
            finally:
                user32.ReleaseDC(root_hwnd, hdc)
            if not ok:
                return None
            crop_l = max(0, l - rl)
            crop_t = max(0, t - rt)
            cw = min(w, rw - crop_l)
            ch = min(h, rh - crop_t)
            if cw <= 10 or ch <= 10:
                return None
            return root_hwnd, crop_l, crop_t, cw, ch
        else:
            hdc = user32.GetWindowDC(hwnd)
            if not hdc:
                return None
            try:
                self._ensure_src(hdc, w, h)
                ok = user32.PrintWindow(hwnd, self._src_dc, PW_RENDERFULLCONTENT)
            finally:
                user32.ReleaseDC(hwnd, hdc)
            if not ok:
                return None
            return hwnd, 0, 0, w, h

    def capture_preview(self, hwnd: int, max_w: int, max_h: int, view_crop=None):
        """极速预览截图：GDI 硬件裁剪+缩放直出目标画布尺寸 RGB 图像（支持零开销裁去左右网页白边）"""
        if not hwnd or not user32.IsWindow(hwnd):
            return None
        with self._lock:
            res = self._probe_and_print(hwnd)
            if not res:
                return None
            cap_hwnd, crop_l, crop_t, tw, th = res
            vox, voy, vw, vh = 0, 0, tw, th
            if view_crop and len(view_crop) == 4:
                cx0, cy0, cx1, cy1 = [int(v) for v in view_crop]
                cx0 = max(0, min(tw - 100, cx0))
                cy0 = max(0, min(th - 100, cy0))
                cx1 = max(cx0 + 100, min(tw, cx1))
                cy1 = max(cy0 + 100, min(th, cy1))
                if (cx1 - cx0) >= 100 and (cy1 - cy0) >= 100:
                    vox, voy, vw, vh = cx0, cy0, cx1 - cx0, cy1 - cy0

            scale = min(max_w / vw, max_h / vh)
            dw = max(2, int(vw * scale))
            dh = max(2, int(vh * scale))

            hdc = user32.GetWindowDC(cap_hwnd)
            if not hdc:
                return None
            try:
                self._ensure_dst(hdc, dw, dh)
                gdi32.StretchBlt(
                    self._dst_dc, 0, 0, dw, dh,
                    self._src_dc, crop_l + vox, crop_t + voy, vw, vh,
                    SRCCOPY,
                )
                gdi32.GetDIBits(self._dst_dc, self._dst_bmp, 0, dh, self._dst_buf, ctypes.byref(self._dst_bmi), 0)
            finally:
                user32.ReleaseDC(cap_hwnd, hdc)

            img = Image.frombuffer("RGB", (dw, dh), self._dst_buf, "raw", "BGRX", 0, 1).copy()
            return img, tw, th, scale, vox, voy

    def capture_roi(self, hwnd: int, x0: int, y0: int, x1: int, y1: int):
        """极速截取一个小区域（如火苗数字框），仅拷贝十几 KB，几乎零耗时"""
        if not hwnd or not user32.IsWindow(hwnd):
            return None
        rw = int(x1 - x0)
        rh = int(y1 - y0)
        if rw < 6 or rh < 6:
            return None
        with self._lock:
            res = self._probe_and_print(hwnd)
            if not res:
                return None
            cap_hwnd, crop_l, crop_t, tw, th = res
            sx = crop_l + max(0, int(x0))
            sy = crop_t + max(0, int(y0))
            rw = min(rw, tw - max(0, int(x0)))
            rh = min(rh, th - max(0, int(y0)))
            if rw < 6 or rh < 6:
                return None
            hdc = user32.GetWindowDC(cap_hwnd)
            if not hdc:
                return None
            try:
                tmp_dc = gdi32.CreateCompatibleDC(hdc)
                tmp_bmp = gdi32.CreateCompatibleBitmap(hdc, rw, rh)
                old_b = gdi32.SelectObject(tmp_dc, tmp_bmp)
                gdi32.BitBlt(tmp_dc, 0, 0, rw, rh, self._src_dc, sx, sy, SRCCOPY)
                bmi = self._make_bmi(rw, rh)
                buf = ctypes.create_string_buffer(rw * rh * 4)
                gdi32.GetDIBits(tmp_dc, tmp_bmp, 0, rh, buf, ctypes.byref(bmi), 0)
                gdi32.SelectObject(tmp_dc, old_b)
                gdi32.DeleteObject(tmp_bmp)
                gdi32.DeleteDC(tmp_dc)
            finally:
                user32.ReleaseDC(cap_hwnd, hdc)
            return Image.frombuffer("RGB", (rw, rh), buf, "raw", "BGRX", 0, 1).copy()

    def capture_full(self, hwnd: int):
        """原始全分辨率后台截图（用于模板识图、框选按钮、裁剪卡图和保存给 AI）"""
        if not hwnd or not user32.IsWindow(hwnd):
            return None
        with self._lock:
            res = self._probe_and_print(hwnd)
            if not res:
                return None
            _, crop_l, crop_t, tw, th = res
            sw, sh = self._src_size
            if self._src_buf is None or len(self._src_buf) != sw * sh * 4:
                self._src_buf = ctypes.create_string_buffer(sw * sh * 4)
            gdi32.GetDIBits(self._src_dc, self._src_bmp, 0, sh, self._src_buf, ctypes.byref(self._src_bmi), 0)
            full_img = Image.frombuffer("RGB", (sw, sh), self._src_buf, "raw", "BGRX", 0, 1).copy()
            if crop_l == 0 and crop_t == 0 and tw == sw and th == sh:
                return full_img
            return full_img.crop((crop_l, crop_t, crop_l + tw, crop_t + th))

    def reset_cache(self, hwnd: int = None):
        with self._lock:
            if hwnd is None:
                self._mode_cache.clear()
            else:
                self._mode_cache.pop(hwnd, None)

    def close(self):
        with self._lock:
            if self._src_dc:
                gdi32.SelectObject(self._src_dc, self._src_old)
                gdi32.DeleteObject(self._src_bmp)
                gdi32.DeleteDC(self._src_dc)
                self._src_dc = None
            if self._dst_dc:
                gdi32.SelectObject(self._dst_dc, self._dst_old)
                gdi32.DeleteObject(self._dst_bmp)
                gdi32.DeleteDC(self._dst_dc)
                self._dst_dc = None


CAPTURER = FastWindowCapturer()


def auto_detect_game_viewport(img: Image.Image):
    """
    自动识别 Flash 游戏主体画面边界，裁去左右/底部多余的纯色浏览器网页背景（自动忽略边缘桌宠/挂件）。
    仅用于美化预览画面显示，不改变任何已保存的游戏坐标！
    """
    if img is None:
        return None
    rgb = img.convert("RGB")
    w, h = rgb.size
    if w < 400 or h < 300:
        return None
    s = min(1.0, 640.0 / w)
    sw, sh = max(160, int(w * s)), max(120, int(h * s))
    arr = np.asarray(rgb.resize((sw, sh), Image.Resampling.BILINEAR), dtype=np.float32)

    samples = np.vstack([
        arr[int(sh * 0.15):int(sh * 0.85), 2, :],
        arr[int(sh * 0.15):int(sh * 0.85), sw - 3, :],
        arr[sh - 3, int(sw * 0.2):int(sw * 0.8), :],
    ])
    bg = np.median(samples, axis=0)
    diff = np.abs(arr - bg).mean(axis=2)

    def _longest_run(mask):
        best = (0, len(mask) - 1)
        best_len = 0
        cur_start = None
        for idx, val in enumerate(mask):
            if val and cur_start is None:
                cur_start = idx
            elif not val and cur_start is not None:
                if idx - cur_start > best_len:
                    best_len = idx - cur_start
                    best = (cur_start, idx - 1)
                cur_start = None
        if cur_start is not None and (len(mask) - cur_start) > best_len:
            best_len = len(mask) - cur_start
            best = (cur_start, len(mask) - 1)
        return best, best_len

    best_x, xlen = _longest_run((diff > 18.0).mean(axis=0) > 0.55)
    if xlen < sw * 0.45:
        return None

    sub_diff = diff[:, best_x[0]:best_x[1] + 1]
    best_y, ylen = _longest_run((sub_diff > 18.0).mean(axis=1) > 0.55)
    if ylen < sh * 0.45:
        return None

    vx0 = max(0, int(round(best_x[0] / s)))
    vx1 = min(w, int(round((best_x[1] + 1) / s)))
    vy0 = max(0, int(round(best_y[0] / s)))
    vy1 = min(h, int(round((best_y[1] + 1) / s)))
    if (vx1 - vx0) > w * 0.97 and (vy1 - vy0) > h * 0.97:
        return None
    return [vx0, vy0, vx1, vy1]


def capture_window_bg(hwnd: int):
    return CAPTURER.capture_full(hwnd)


# ==================== 3. 纯 NumPy FFT 高速零爆内存模板匹配 ====================
def match_template_numpy(screen_img: Image.Image, template_path: str, threshold: float = 0.85):
    """
    基于 2D FFT + 积分图的精确归一化互相关 (NCC) 模板匹配：
    - 无论模板多大、屏幕多高分辨率 (2K/4K)，内存占用恒定 < 20MB，绝不爆内存；
    - 2K 全屏匹配耗时仅约 20~35ms，数学结果与 OpenCV TM_CCOEFF_NORMED 完全等价！
    """
    if not os.path.exists(template_path) or screen_img is None:
        return False, 0, 0, 0.0
    try:
        tpl_img = Image.open(template_path).convert("RGB")
    except Exception:
        return False, 0, 0, 0.0

    sw, sh = screen_img.size
    tw, th = tpl_img.size
    if tw > sw or th > sh or tw < 4 or th < 4:
        return False, 0, 0, 0.0

    # 2倍下采样加速（2560x1342 -> 1280x671），既快又精准
    step = 2 if (tw >= 16 and th >= 16 and sw >= 800) else 1
    s_arr = np.asarray(screen_img.convert("L"), dtype=np.float32)[::step, ::step]
    t_arr = np.asarray(tpl_img.convert("L"), dtype=np.float32)[::step, ::step]
    sh_s, sw_s = s_arr.shape
    th_s, tw_s = t_arr.shape
    if th_s > sh_s or tw_s > sw_s or th_s < 2 or tw_s < 2:
        return False, 0, 0, 0.0

    t_zero = t_arr - float(t_arr.mean())
    t_norm = float(np.sqrt(np.sum(t_zero ** 2)))
    if t_norm < 1e-5:
        return False, 0, 0, 0.0
    t_hat = t_zero / t_norm

    # 1. 利用 2D FFT 计算互相关 (O(N log N)，极低内存)
    fh = 1 << (sh_s + th_s - 2).bit_length()
    fw = 1 << (sw_s + tw_s - 2).bit_length()
    corr_full = np.fft.irfft2(
        np.fft.rfft2(s_arr, s=(fh, fw)) * np.fft.rfft2(t_hat[::-1, ::-1], s=(fh, fw)),
        s=(fh, fw),
    )
    out_h = sh_s - th_s + 1
    out_w = sw_s - tw_s + 1
    corr = corr_full[th_s - 1 : th_s - 1 + out_h, tw_s - 1 : tw_s - 1 + out_w]

    # 2. 利用二维积分图 O(N) 计算每个滑动窗口的标准差范数
    s64 = s_arr.astype(np.float64)
    ii = np.pad(s64, ((1, 0), (1, 0)), mode="constant").cumsum(axis=0).cumsum(axis=1)
    ii2 = np.pad(s64 * s64, ((1, 0), (1, 0)), mode="constant").cumsum(axis=0).cumsum(axis=1)

    win_sum = ii[th_s:, tw_s:] - ii[:-th_s, tw_s:] - ii[th_s:, :-tw_s] + ii[:-th_s, :-tw_s]
    win_sq = ii2[th_s:, tw_s:] - ii2[:-th_s, tw_s:] - ii2[th_s:, :-tw_s] + ii2[:-th_s, :-tw_s]
    n_pix = float(th_s * tw_s)
    var = np.maximum(win_sq - (win_sum * win_sum) / n_pix, 0.0)
    w_norm = np.sqrt(var)

    # 过滤纯色平区域避免除零误匹配
    scores = np.where(w_norm > 1e-3, corr / (w_norm + 1e-6), 0.0)

    max_idx = np.unravel_index(np.argmax(scores), scores.shape)
    best_score = float(scores[max_idx])
    best_y = int(max_idx[0] * step + th // 2)
    best_x = int(max_idx[1] * step + tw // 2)
    return (best_score >= threshold), best_x, best_y, best_score


# ==================== 3.5 实时火苗数字识别引擎（零依赖 + 支持一键样本校准） ====================
class FireEnergyOCR:
    """
    专为 Flash 游戏火苗数值设计的超高速数字识别器（< 1ms / 次）：
    1. 自动适应深底浅字 / 浅底深字，提取干净数字掩膜；
    2. 内置 Windows 多种常见粗体/无衬线数字模板（开箱即用）；
    3. 支持用户一键输入当前火苗值校准（自动切分并保存游戏原生字体样本到 fire_digits/，校准后准确率 100%）。
    """

    GLYPH_W = 16
    GLYPH_H = 24

    def __init__(self, custom_dir: str):
        self.custom_dir = custom_dir
        self.builtin_templates = []  # [(digit_char, norm_vec)]
        self.custom_templates = []   # [(digit_char, norm_vec)]
        self._build_builtin_templates()
        self.reload_custom_templates()

    @staticmethod
    def _normalize_glyph(mask_2d: np.ndarray) -> np.ndarray:
        """将单个二值数字区域保持宽高比缩放到 16x24 并做零均值单位归一化"""
        h, w = mask_2d.shape
        if h <= 0 or w <= 0:
            return np.zeros((FireEnergyOCR.GLYPH_H, FireEnergyOCR.GLYPH_W), dtype=np.float32)
        pil = Image.fromarray((mask_2d.astype(np.uint8) * 255), mode="L")
        # 保留较细数字（如 '1'）的窄比例居中放入画布
        scale = min((FireEnergyOCR.GLYPH_W - 2) / w, (FireEnergyOCR.GLYPH_H - 2) / h)
        nw = max(2, int(round(w * scale)))
        nh = max(2, int(round(h * scale)))
        resized = pil.resize((nw, nh), Image.Resampling.BILINEAR)
        canvas = Image.new("L", (FireEnergyOCR.GLYPH_W, FireEnergyOCR.GLYPH_H), 0)
        canvas.paste(resized, ((FireEnergyOCR.GLYPH_W - nw) // 2, (FireEnergyOCR.GLYPH_H - nh) // 2))
        arr = np.asarray(canvas, dtype=np.float32) / 255.0
        return arr

    @staticmethod
    def _vec_norm(arr: np.ndarray) -> np.ndarray:
        v = arr.reshape(-1) - float(arr.mean())
        n = float(np.linalg.norm(v))
        return v / n if n > 1e-5 else v

    def _build_builtin_templates(self):
        fonts_dir = r"C:\Windows\Fonts"
        font_files = ["arial.ttf", "msyh.ttc", "tahoma.ttf", "arialbd.ttf", "tahomabd.ttf", "simhei.ttf", "msyhbd.ttc"]
        for fn in font_files:
            fpath = os.path.join(fonts_dir, fn)
            if not os.path.exists(fpath):
                continue
            try:
                font = ImageFont.truetype(fpath, 26)
            except Exception:
                continue
            for d in "0123456789":
                img = Image.new("L", (40, 44), 0)
                draw = ImageDraw.Draw(img)
                draw.text((8, 4), d, fill=255, font=font)
                arr = np.asarray(img, dtype=np.uint8) > 80
                ys, xs = np.where(arr)
                if len(xs) > 0:
                    crop = arr[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
                    g = self._normalize_glyph(crop)
                    self.builtin_templates.append((d, self._vec_norm(g)))

    def reload_custom_templates(self):
        self.custom_templates.clear()
        if not os.path.isdir(self.custom_dir):
            return
        for fname in os.listdir(self.custom_dir):
            if not fname.endswith(".png") or len(fname) < 5:
                continue
            d = fname[0]
            if d not in "0123456789":
                continue
            try:
                img = Image.open(os.path.join(self.custom_dir, fname)).convert("L")
                img = img.resize((self.GLYPH_W, self.GLYPH_H), Image.Resampling.BILINEAR)
                arr = np.asarray(img, dtype=np.float32) / 255.0
                self.custom_templates.append((d, self._vec_norm(arr)))
            except Exception:
                pass

    def segment_digits(self, roi_img: Image.Image):
        """
        从火苗区域图像中提取并切分所有独立数字的 16x24 标准化图块：
        1. 自动定位内部浅米色/白色数字框（自动剔除框选时带进来的蓝色背景、上方火苗边缘与棕色边框）；
        2. 提取内部清晰深色数字，避免把外框误判成数字！
        """
        if roi_img is None:
            return []
        rgb = np.asarray(roi_img.convert("RGB"), dtype=np.float32)
        gray = np.asarray(roi_img.convert("L"), dtype=np.float32)
        h, w = gray.shape
        if h < 6 or w < 6:
            return []

        # 优先自动检测《美食大战老鼠》火苗米白色内框（R>185, G>185, B>145），自动过滤掉蓝色背景与褐色外框
        cream = (rgb[:, :, 0] > 185) & (rgb[:, :, 1] > 185) & (rgb[:, :, 2] > 145)
        ys_box = np.where(cream.mean(axis=1) > 0.30)[0]
        xs_box = np.where(cream.mean(axis=0) > 0.25)[0]

        if len(ys_box) >= 6 and len(xs_box) >= 8:
            by0, by1 = int(ys_box[0]), int(ys_box[-1])
            bx0, bx1 = int(xs_box[0]), int(xs_box[-1])
            pad_y = max(1, int((by1 - by0) * 0.08))
            pad_x = max(1, int((bx1 - bx0) * 0.03))
            if (by1 - pad_y) > (by0 + pad_y + 4) and (bx1 - pad_x) > (bx0 + pad_x + 4):
                inner = gray[by0 + pad_y : by1 - pad_y, bx0 + pad_x : bx1 - pad_x]
                bg_hi = float(np.percentile(inner, 90))
                mask = inner < max(100.0, bg_hi * 0.52)
            else:
                inner = gray
                mask = inner < 115.0
        else:
            # 蓝底非战斗界面（如房间列表/翻宝箱蓝边）直接判定无火苗，防止误读出假火苗数字
            if float((rgb[:, :, 2] - rgb[:, :, 0]).mean()) > 22.0:
                return []
            # 通用回退模式：兼容其他深底浅字/浅底深字场景
            border = np.concatenate([gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]])
            bg_val = float(np.median(border))
            diff = np.abs(gray - bg_val)
            max_d = float(diff.max())
            if max_d < 25.0:
                return []
            mask = diff > max(26.0, max_d * 0.44)

        mh, mw = mask.shape
        # 按列投影切分字符
        col_sum = mask.sum(axis=0)
        in_seg = False
        raw_segs = []
        start_x = 0
        for x in range(mw):
            if col_sum[x] >= 1 and not in_seg:
                in_seg = True
                start_x = x
            elif col_sum[x] == 0 and in_seg:
                in_seg = False
                if x - start_x >= 2:
                    raw_segs.append((start_x, x))
        if in_seg and mw - start_x >= 2:
            raw_segs.append((start_x, mw))

        # 过滤微小噪点并拆分可能粘连的双数字
        glyphs = []
        for x0, x1 in raw_segs:
            sub = mask[:, x0:x1]
            ys = np.where(sub.sum(axis=1) > 0)[0]
            if len(ys) < 4:
                continue
            y0, y1 = int(ys[0]), int(ys[-1]) + 1
            gh, gw = y1 - y0, x1 - x0
            if gh < max(5, mh * 0.30):
                continue
            # 过滤贯穿整个截图顶到底的细竖线（例如房间卡片之间的深色边框缝隙，防止被误读成数字 1）
            if y0 == 0 and y1 >= mh and gw < gh * 0.45:
                continue
            if gw > gh * 1.15:
                mid_l = x0 + max(2, gw // 3)
                mid_r = x1 - max(2, gw // 3)
                if mid_r > mid_l:
                    split_x = mid_l + int(np.argmin(col_sum[mid_l:mid_r]))
                    parts = [(x0, split_x), (split_x, x1)]
                else:
                    parts = [(x0, x1)]
            else:
                parts = [(x0, x1)]

            for px0, px1 in parts:
                if px1 - px0 < 2:
                    continue
                p_sub = mask[:, px0:px1]
                pys = np.where(p_sub.sum(axis=1) > 0)[0]
                if len(pys) < 4:
                    continue
                crop = p_sub[int(pys[0]) : int(pys[-1]) + 1, :]
                glyphs.append(self._normalize_glyph(crop))
        return glyphs

    def read_number(self, roi_img: Image.Image):
        """识别火苗整数，返回 (value: int | None, avg_score: float, glyph_count: int)"""
        glyphs = self.segment_digits(roi_img)
        if not glyphs or len(glyphs) > 6:
            return None, 0.0, len(glyphs)

        digits = []
        scores = []
        for g in glyphs:
            v = self._vec_norm(g)
            best_d = None
            best_s = -1.0
            # 优先匹配用户校准过的游戏原生字体样本（加权 +0.08 优先）
            for d, tv in self.custom_templates:
                s = float(np.dot(v, tv)) + 0.08
                if s > best_s:
                    best_s = s
                    best_d = d
            for d, tv in self.builtin_templates:
                s = float(np.dot(v, tv))
                if s > best_s:
                    best_s = s
                    best_d = d
            if best_d is None or best_s < 0.35:
                return None, best_s, len(glyphs)
            digits.append(best_d)
            scores.append(min(1.0, best_s))

        try:
            val = int("".join(digits))
            return val, float(np.mean(scores)), len(glyphs)
        except ValueError:
            return None, 0.0, len(glyphs)

    def calibrate(self, roi_img: Image.Image, true_text: str):
        """将当前火苗截图切分出的每个字形对应保存为真实数字样本"""
        clean = "".join(ch for ch in true_text.strip() if ch in "0123456789")
        if not clean:
            return False, "请输入纯数字（例如 50、125、350）！"
        glyphs = self.segment_digits(roi_img)
        if len(glyphs) != len(clean):
            return False, f"画面中切分出 {len(glyphs)} 个数字字符，但你输入了 {len(clean)} 位数字。\n请重新更贴合数字边缘地框选一下【实时火苗数字监测区】！"
        ts = int(time.time() * 1000)
        for idx, (ch, g) in enumerate(zip(clean, glyphs)):
            img = Image.fromarray(np.clip(g * 255, 0, 255).astype(np.uint8), mode="L")
            img.save(os.path.join(self.custom_dir, f"{ch}_{ts}_{idx}.png"))
        self.reload_custom_templates()
        return True, f"成功校准并保存了数字样本【{clean}】（现有原生样本数：{len(self.custom_templates)}）"


FIRE_OCR = FireEnergyOCR(FIRE_DIGIT_DIR)


def auto_locate_fire_roi(img: Image.Image, deck_cards: list = None, viewport_box=None):
    """
    自动定位战斗画面左上角【火苗数字框】[l, t, r, b]（耗时 ~5-15ms，适配任意分辨率与任意带卡数量）：
    四重联合特征：
      1. 位于画面顶部左侧栏（优先在首张卡片左侧窄带内搜索，未命中时自动扩大到左上 60%×28%）；
      2. 米白色水平圆角矩形框（宽长比 1.65~5.5，填充度 >= 0.42）；
      3. 正上方紧贴亮橙金火苗徽章圆盘，周边紧邻蓝色顶栏边框；
      4. 框内数字必须通过 FIRE_OCR 清晰识别为合法整数（排除卡费与其他无关白块）。
    返回: (roi_box [l, t, r, b], fire_val, score) 或 (None, None, -1.0)
    """
    if img is None:
        return None, None, -1.0
    iw, ih = img.size
    if iw < 200 or ih < 120:
        return None, None, -1.0

    vp = viewport_box
    if not vp or len(vp) != 4:
        try:
            vp = auto_detect_game_viewport(img)
        except Exception:
            vp = None
    vx0, vy0, vx1, vy1 = vp if (vp and len(vp) == 4) else (0, 0, iw, ih)
    vw = max(200, vx1 - vx0)
    vh = max(120, vy1 - vy0)

    min_card_x = None
    if deck_cards:
        cxs = [int(c["x"]) for c in deck_cards if "x" in c and "铲" not in c.get("name", "")]
        if cxs:
            min_card_x = min(cxs)

    def _scan_region(sx0: int, sy0: int, sx1: int, sy1: int, enforce_left_of_card: bool):
        sx0, sy0 = max(0, sx0), max(0, sy0)
        sx1, sy1 = min(iw, sx1), min(ih, sy1)
        if sx1 - sx0 < 40 or sy1 - sy0 < 25:
            return None, None, -1.0

        crop_rgb = np.asarray(img.crop((sx0, sy0, sx1, sy1)).convert("RGB"), dtype=np.float32)
        r, g, b = crop_rgb[:, :, 0], crop_rgb[:, :, 1], crop_rgb[:, :, 2]
        cream = (
            (r > 175.0)
            & (g > 170.0)
            & (b > 130.0)
            & (np.abs(r - g) < 32.0)
            & ((r - b) > -20.0)
            & ((r - b) < 68.0)
        )
        sh, sw = cream.shape
        ds = max(2, sw // 180) if (sw >= 220 and sh >= 100) else 1
        c_ds = cream[::ds, ::ds]
        dh, dw = c_ds.shape
        vis = np.zeros((dh, dw), dtype=np.uint8)
        boxes = []
        ys_all, xs_all = np.where(c_ds)
        for idx in range(len(ys_all)):
            y0 = int(ys_all[idx])
            x0 = int(xs_all[idx])
            if vis[y0, x0]:
                continue
            stack = [(y0, x0)]
            vis[y0, x0] = 1
            min_y = max_y = y0
            min_x = max_x = x0
            area = 0
            while stack:
                cy, cx = stack.pop()
                area += 1
                if cy < min_y:
                    min_y = cy
                if cy > max_y:
                    max_y = cy
                if cx < min_x:
                    min_x = cx
                if cx > max_x:
                    max_x = cx
                for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                    if 0 <= ny < dh and 0 <= nx < dw and not vis[ny, nx] and c_ds[ny, nx]:
                        vis[ny, nx] = 1
                        stack.append((ny, nx))
            bw = (max_x - min_x + 1) * ds
            bh = (max_y - min_y + 1) * ds
            if bw < max(28, int(vw * 0.025)) or bw > int(vw * 0.12):
                continue
            if bh < max(10, int(vh * 0.014)) or bh > int(vh * 0.065):
                continue
            aspect = bw / float(bh)
            if aspect < 1.65 or aspect > 5.5:
                continue
            fill = (area * ds * ds) / float(bw * bh)
            if fill < 0.42:
                continue
            boxes.append((min_x * ds, min_y * ds, min(sw, (max_x + 1) * ds), min(sh, (max_y + 1) * ds), aspect))

        best = (None, None, -1.0)
        for bx0, by0, bx1, by1, aspect in boxes:
            bw = bx1 - bx0
            bh = by1 - by0
            above_y0 = max(0, by0 - int(bh * 2.8))
            above_y1 = max(0, by0 - 2)
            if above_y1 - above_y0 < max(6, bh // 2):
                continue
            above = crop_rgb[above_y0:above_y1, bx0:bx1]
            ar, ag, ab = above[:, :, 0], above[:, :, 1], above[:, :, 2]
            flame_gold = float(((ar > 195.0) & (ag > 130.0) & ((ar - ab) > 45.0)).mean())
            medallion_bright = float(((ar > 180.0) & (ag > 165.0) & (ab > 120.0)).mean())
            if flame_gold < 0.04 or medallion_bright < 0.12:
                continue

            ring_x0 = max(0, bx0 - max(6, bw // 6))
            ring_x1 = min(sw, bx1 + max(6, bw // 6))
            ring_y0 = max(0, by0 - 4)
            ring_y1 = min(sh, by1 + max(6, bh // 2))
            ring = crop_rgb[ring_y0:ring_y1, ring_x0:ring_x1]
            rr, rb = ring[:, :, 0], ring[:, :, 2]
            blue_bar = float(((rb > 110.0) & ((rb - rr) > 28.0)).mean())
            if blue_bar < 0.04:
                continue

            pad_x = max(3, int(bw * 0.06))
            pad_y = max(3, int(bh * 0.14))
            gl = max(0, sx0 + bx0 - pad_x)
            gt = max(0, sy0 + by0 - pad_y)
            gr = min(iw, sx0 + bx1 + pad_x)
            gb = min(ih, sy0 + by1 + pad_y)
            val, ocr_sc, gcnt = FIRE_OCR.read_number(img.crop((gl, gt, gr, gb)))
            if val is None or ocr_sc < 0.48 or gcnt < 1 or gcnt > 5:
                continue

            score = ocr_sc * 2.0 + min(0.5, flame_gold * 2.0) + min(0.3, blue_bar * 1.5)
            if 2.2 <= aspect <= 4.2:
                score += 0.25
            if enforce_left_of_card and min_card_x is not None:
                if gr <= min_card_x + 15:
                    dist = min_card_x - gr
                    if 0 <= dist <= max(240, int(vw * 0.16)):
                        score += 0.5
                else:
                    score -= 0.85
            if score > best[2]:
                best = ([gl, gt, gr, gb], val, score)
        return best

    # Pass 1: 若有已录卡片，先在首张卡紧左侧窄带内极速搜索 (~3ms)
    if min_card_x is not None:
        nx0 = max(vx0, min_card_x - int(vw * 0.28))
        nx1 = min(vx1, min_card_x + 20)
        res1 = _scan_region(nx0, vy0, nx1, vy0 + int(vh * 0.28), enforce_left_of_card=True)
        if res1[0] is not None:
            return res1

    # Pass 2: 兜底扫描整个游戏画面左上区域（兼容未录卡组或换卡数大幅偏移场景）
    return _scan_region(vx0, vy0, vx0 + int(vw * 0.60), vy0 + int(vh * 0.28), enforce_left_of_card=False)


def _make_blank_deck() -> dict:
    return {
        "enter_clicks": [],
        "hero": {
            "enabled": True,
            "on_continue": False,
            "on_start": False,
            "x": 960,
            "y": 660,
            "wait_before": 3.0,
            "wait_after": 6.0,
            "clicks": 2,
        },
        "cards": [],
        "placements": [],
        "moving_anchors": [],
        "options": {
            "auto_collect_fire": False,
            "wait_for_fire": True,
            "verify_placed": True,
            "loop_placements": False,
            "continue_resets_battle": False,
            "moving_tiles_mode": False,
        },
    }


def _make_preset_stage(sid: str, cat: str, name: str, sx: int, sy: int, default_deck: str = "", pre_clicks=None) -> dict:
    """构造带实测坐标（2560x1366）的单刷/房主建房与组队队员入房路线的内置关卡条目"""
    prefix = list(pre_clicks or [])
    stage_click = {"type": "click", "name": f"打开关卡【{name}】", "x": sx, "y": sy, "delay": 1.6}
    return {
        "id": sid,
        "category": cat,
        "name": name,
        "default_deck": default_deck,
        "ocr_keyword": name,
        "enter_steps": prefix + [
            stage_click,
            {"type": "click", "name": "创建房间", "x": 1500, "y": 992, "delay": 2.2},
        ],
        "team_host_steps": prefix + [
            stage_click,
            {"type": "click", "name": "房主创建房间", "x": 1500, "y": 992, "delay": 2.2},
        ],
        "team_member_steps": prefix + [
            stage_click,
            {"type": "team_join_room", "name": "精准进房号/快速加入", "x": 1500, "y": 745, "delay": 2.2},
        ],
        "exit_steps": [],
    }


def _default_stage_catalog() -> dict:
    """内置按岛屿/副本名称分类的完整实测关卡库（2560x1366 实机截图校验，含单刷/房主建房与组队队员入房路线）"""
    categories = {
        "美味岛": {
            "enter_steps": [
                {"type": "click", "name": "打开世界地图", "x": 2050, "y": 115, "delay": 1.3},
                {"type": "click", "name": "进入美味岛", "x": 860, "y": 505, "delay": 2.2},
            ],
        },
        "火山岛": {
            "enter_steps": [
                {"type": "click", "name": "打开世界地图", "x": 2050, "y": 115, "delay": 1.3},
                {"type": "click", "name": "进入火山岛", "x": 1600, "y": 910, "delay": 2.2},
            ],
        },
        "火山遗迹": {
            "enter_steps": [
                {"type": "click", "name": "打开世界地图", "x": 2050, "y": 115, "delay": 1.3},
                {"type": "click", "name": "进入火山遗迹", "x": 1825, "y": 860, "delay": 2.2},
            ],
        },
        "海底漩涡": {
            "enter_steps": [
                {"type": "click", "name": "打开世界地图", "x": 2050, "y": 115, "delay": 1.3},
                {"type": "click", "name": "进入海底漩涡", "x": 1735, "y": 515, "delay": 2.2},
            ],
        },
        "星际穿越": {
            "enter_steps": [
                {"type": "click", "name": "打开世界地图", "x": 2050, "y": 115, "delay": 1.3},
                {"type": "click", "name": "进入星际穿越", "x": 1860, "y": 275, "delay": 2.2},
            ],
        },
        "探险营地": {
            "enter_steps": [
                {"type": "click", "name": "打开世界地图", "x": 2050, "y": 115, "delay": 1.3},
                {"type": "click", "name": "进入探险营地", "x": 1470, "y": 625, "delay": 2.2},
            ],
        },
        "雷城雪山": {
            "enter_steps": [
                {"type": "click", "name": "打开世界地图", "x": 2050, "y": 115, "delay": 1.3},
                {"type": "click", "name": "进入探险营地", "x": 1470, "y": 625, "delay": 2.0},
                {"type": "click", "name": "进入探险港口", "x": 1565, "y": 765, "delay": 1.8},
                {"type": "click", "name": "前往雷城探险", "x": 1540, "y": 605, "delay": 2.2},
            ],
        },
        "龙渊秘境": {
            "enter_steps": [
                {"type": "click", "name": "打开世界地图", "x": 2050, "y": 115, "delay": 1.3},
                {"type": "click", "name": "返回美味镇", "x": 1325, "y": 430, "delay": 2.0},
                {"type": "click", "name": "点击出海探险", "x": 1750, "y": 900, "delay": 2.2},
            ],
        },
        "活动副本": {
            "enter_steps": [],
        },
    }

    raw_stages = [
        # --- 美味岛 (16 关) ---
        ("mw_quqi", "美味岛", "曲奇岛", 1665, 340, ""),
        ("mw_selalu", "美味岛", "色拉岛(陆)", 1742, 535, ""),
        ("mw_selashui", "美味岛", "色拉岛(水)", 1775, 705, ""),
        ("mw_musi", "美味岛", "慕斯岛", 1670, 815, ""),
        ("mw_xiangbinlu", "美味岛", "香槟岛(陆)", 1400, 930, ""),
        ("mw_xiangbinshui", "美味岛", "香槟岛(水)", 1190, 860, ""),
        ("mw_buding_d", "美味岛", "布丁岛(日)", 650, 805, ""),
        ("mw_buding_n", "美味岛", "布丁岛(夜)", 515, 650, ""),
        ("mw_keke_d", "美味岛", "可可岛(日)", 585, 535, ""),
        ("mw_keke_n", "美味岛", "可可岛(夜)", 635, 405, ""),
        ("mw_gali_d", "美味岛", "咖喱岛(日)", 715, 290, ""),
        ("mw_gali_n", "美味岛", "咖喱岛(夜)", 855, 250, ""),
        ("mw_shendian", "美味岛", "神殿", 915, 810, "神殿"),
        ("mw_shenyuan", "美味岛", "深渊岛", 1048, 210, "深渊"),
        ("mw_tianmi", "美味岛", "甜蜜岛", 555, 295, ""),
        ("mw_jiuba", "美味岛", "酒吧秘境", 405, 430, ""),
        # --- 火山岛 (12 关) ---
        ("hs_jiemo_d", "火山岛", "芥末小屋(日)", 1785, 515, ""),
        ("hs_jiemo_n", "火山岛", "芥末小屋(夜)", 1635, 600, ""),
        ("hs_bohe_d", "火山岛", "薄荷海滩(日)", 1750, 725, ""),
        ("hs_bohe_n", "火山岛", "薄荷海滩(夜)", 1615, 815, ""),
        ("hs_zhishi_n", "火山岛", "芝士城堡(夜)", 1410, 845, ""),
        ("hs_tanshao_d", "火山岛", "炭烧雨林(日)", 1060, 810, ""),
        ("hs_tanshao_n", "火山岛", "炭烧雨林(夜)", 915, 755, ""),
        ("hs_mocha_d", "火山岛", "抹茶庄园(日)", 790, 530, ""),
        ("hs_mocha_n", "火山岛", "抹茶庄园(夜)", 920, 480, ""),
        ("hs_guojiang_d", "火山岛", "果酱部落(日)", 765, 270, ""),
        ("hs_mianhua_d", "火山岛", "棉花糖天空(日)", 1095, 315, ""),
        ("hs_mianhua_n", "火山岛", "棉花糖天空(夜)", 945, 315, ""),
        # --- 火山遗迹 (6 关) ---
        ("yj_guoren_d", "火山遗迹", "果仁瀑布(日)", 1640, 710, ""),
        ("yj_zhenzi_d", "火山遗迹", "榛子瀑布(日)", 1465, 755, ""),
        ("yj_heiti_d", "火山遗迹", "黑提丛林(日)", 950, 745, ""),
        ("yj_lanmei_d", "火山遗迹", "蓝莓丛林(日)", 805, 735, ""),
        ("yj_naixi_n", "火山遗迹", "奶昔基地(夜)", 1025, 250, ""),
        ("yj_shengdai_n", "火山遗迹", "圣代基地(夜)", 1210, 220, ""),
        # --- 海底漩涡 (7 关) ---
        ("hd_jinqiangyu", "海底漩涡", "金枪鱼洋流", 660, 315, ""),
        ("hd_shanhu_d", "海底漩涡", "珊瑚洋流(日)", 540, 610, ""),
        ("hd_shanhu_n", "海底漩涡", "珊瑚洋流(夜)", 815, 570, ""),
        ("hd_beijibei", "海底漩涡", "北极贝湍流", 1135, 755, ""),
        ("hd_haikui_d", "海底漩涡", "海葵洋流(日)", 1405, 705, ""),
        ("hd_haikui_n", "海底漩涡", "海葵洋流(夜)", 1535, 915, ""),
        ("hd_tianfuluo", "海底漩涡", "天妇罗漩涡", 1850, 540, ""),
        # --- 星际穿越 (10 关) ---
        ("xj_tangqiu_d", "星际穿越", "糖球空间站(日)", 1025, 275, ""),
        ("xj_tangqiu_n", "星际穿越", "糖球空间站(夜)", 1265, 325, ""),
        ("xj_duonazi_n", "星际穿越", "多拿滋星云(夜)", 725, 390, ""),
        ("xj_suda_d", "星际穿越", "苏打水星(日)", 810, 635, ""),
        ("xj_suda_n", "星际穿越", "苏打水星(夜)", 1015, 725, ""),
        ("xj_hanbao_n", "星际穿越", "汉堡王星(夜)", 1345, 720, ""),
        ("xj_lengcui_d", "星际穿越", "冷萃星环(日)", 1625, 355, ""),
        ("xj_lengcui_n", "星际穿越", "冷萃星环(夜)", 1445, 285, ""),
        ("xj_badanmu_d", "星际穿越", "巴旦木星(日)", 1660, 595, ""),
        ("xj_badanmu_n", "星际穿越", "巴旦木星(夜)", 1815, 475, ""),
        # --- 探险营地 (6 关) ---
        ("tx_weifeng_d", "探险营地", "威风营地(日)", 905, 650, ""),
        ("tx_weifeng_n", "探险营地", "威风营地(夜)", 815, 395, ""),
        ("tx_bingpi_d", "探险营地", "冰啤酒吧(日)", 1025, 285, ""),
        ("tx_bingpi_n", "探险营地", "冰啤酒吧(夜)", 1325, 265, ""),
        ("tx_jianguo_d", "探险营地", "坚果高台(日)", 1545, 245, ""),
        ("tx_jianguo_n", "探险营地", "坚果高台(夜)", 1710, 275, ""),
        # --- 雷城雪山 (11 关) ---
        ("lc_donggan_d", "雷城雪山", "动感街区(日)", 885, 745, ""),
        ("lc_donggan_n", "雷城雪山", "动感街区(夜)", 980, 635, ""),
        ("lc_dangao_d", "雷城雪山", "蛋糕钟楼(日)", 775, 515, ""),
        ("lc_dangao_n", "雷城雪山", "蛋糕钟楼(夜)", 735, 360, ""),
        ("lc_meimei_d", "雷城雪山", "莓莓音乐节(日)", 925, 360, ""),
        ("lc_meimei_n", "雷城雪山", "莓莓音乐节(夜)", 1105, 425, ""),
        ("lc_xuebao_d", "雷城雪山", "雪宝棒棒冰(日)", 1255, 260, ""),
        ("lc_xuebao_n", "雷城雪山", "雪宝棒棒冰(夜)", 1415, 285, ""),
        ("lc_bingjuren_d", "雷城雪山", "冰巨人雪芭(日)", 1630, 315, ""),
        ("lc_bingjuren_n", "雷城雪山", "冰巨人雪芭(夜)", 1725, 505, ""),
        ("lc_aisha_n", "雷城雪山", "爱莎星冰乐(夜)", 1565, 655, ""),
        # --- 龙渊秘境 (11 关) ---
        ("ly_chixia_d", "龙渊秘境", "赤霞渡(日)", 650, 655, ""),
        ("ly_chixia_n", "龙渊秘境", "赤霞渡(夜)", 805, 745, ""),
        ("ly_naigai_n", "龙渊秘境", "奶盖桥(夜)", 920, 640, ""),
        ("ly_baiwei_n", "龙渊秘境", "百味关(夜)", 765, 455, ""),
        ("ly_songlu_d", "龙渊秘境", "松露大厅(日)", 1045, 255, ""),
        ("ly_songlu_n", "龙渊秘境", "松露大厅(夜)", 1030, 395, ""),
        ("ly_chungui_d", "龙渊秘境", "春归谷仓(日)", 1145, 725, ""),
        ("ly_chungui_n", "龙渊秘境", "春归谷仓(夜)", 1240, 580, ""),
        ("ly_zhenglong_d", "龙渊秘境", "蒸笼塔(日)", 1390, 465, ""),
        ("ly_zhenglong_n", "龙渊秘境", "蒸笼塔(夜)", 1535, 550, ""),
        ("ly_suzhai_n", "龙渊秘境", "素斋宫(夜)", 1750, 425, ""),
    ]

    stages = [_make_preset_stage(*row) for row in raw_stages]
    return {
        "exit_room_steps": [
            {"type": "click", "name": "退出房间(后退)", "x": 2164, "y": 1135, "delay": 2.0},
        ],
        "team_join_steps": [],
        "categories": categories,
        "stages": stages,
    }


DISCONNECT_KEYWORDS = (
    "其他地点登录",
    "其他地方登录",
    "异地登录",
    "在别处登录",
    "已被迫下线",
    "被迫下线",
    "强制下线",
    "挤下线",
    "与服务器断开",
    "服务器断开",
    "断开连接",
    "连接断开",
    "连接已断开",
    "网络断开",
    "网络异常",
    "连接超时",
    "登录超时",
    "掉线",
    "请重新登录",
    "重新登陆",
    "数据异常",
    "通信异常",
    "加载失败",
    "页面崩溃",
)


def ocr_read_text_winrt(pil_img: Image.Image, timeout: float = 5.0) -> str:
    """调用 Windows 10/11 原生离线 OCR 提取图片全部文本（供掉线弹窗检测、房号识别等使用）"""
    if pil_img is None:
        return ""
    tmp_path = os.path.join(DATA_DIR, f"_tmp_ocrt_{os.getpid()}_{int(time.time()*1000)%100000}.png")
    try:
        pil_img.convert("RGB").save(tmp_path)
        ps = (
            "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
            "Add-Type -AssemblyName System.Runtime.WindowsRuntime;"
            "$asTaskGeneric=([System.WindowsRuntimeSystemExtensions].GetMethods()|Where-Object{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0];"
            "Function Await($t,$r){$m=$asTaskGeneric.MakeGenericMethod($r);$n=$m.Invoke($null,@($t));$n.Wait(-1)|Out-Null;$n.Result};"
            "[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]|Out-Null;"
            "[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]|Out-Null;"
            "[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]|Out-Null;"
            "[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]|Out-Null;"
            f"$f=Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync('{tmp_path.replace(chr(39), chr(39)*2)}')) ([Windows.Storage.StorageFile]);"
            "$s=Await ($f.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream]);"
            "$d=Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($s)) ([Windows.Graphics.Imaging.BitmapDecoder]);"
            "$b=Await ($d.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap]);"
            "$e=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages();"
            "$r=Await ($e.RecognizeAsync($b)) ([Windows.Media.Ocr.OcrResult]);"
            "$r.Text"
        )
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
            capture_output=True, text=True, encoding="utf-8", errors="ignore",
            timeout=timeout, startupinfo=si, creationflags=0x08000000,
        )
        return (proc.stdout or "").strip()
    except Exception:
        return ""
    finally:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass


def ocr_find_text_winrt(pil_img: Image.Image, keyword: str, lang: str = "zh-Hans-CN", timeout: float = 6.0):
    """调用 Windows 10/11 原生离线 OCR 在截图中查找中文/英文关卡名或按钮文字，返回 (found, cx, cy, matched_text)"""
    kw = re.sub(r"\s+", "", (keyword or "").strip()).lower()
    if pil_img is None or not kw:
        return False, 0, 0, ""
    tmp_path = os.path.join(DATA_DIR, f"_tmp_ocr_{os.getpid()}_{int(time.time()*1000)%100000}.png")
    try:
        pil_img.convert("RGB").save(tmp_path)
        ps_script = (
            "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
            "Add-Type -AssemblyName System.Runtime.WindowsRuntime;"
            "$asTaskGeneric=([System.WindowsRuntimeSystemExtensions].GetMethods()|Where-Object{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0];"
            "Function Await($WinRtTask,$ResultType){$asTask=$asTaskGeneric.MakeGenericMethod($ResultType);$netTask=$asTask.Invoke($null,@($WinRtTask));$netTask.Wait(-1)|Out-Null;$netTask.Result};"
            "[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]|Out-Null;"
            "[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]|Out-Null;"
            "[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]|Out-Null;"
            "[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]|Out-Null;"
            f"$file=Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync('{tmp_path.replace(chr(39), chr(39)*2)}')) ([Windows.Storage.StorageFile]);"
            "$stream=Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream]);"
            "$dec=Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder]);"
            "$bmp=Await ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap]);"
            "$eng=$null;try{$langObj=[Windows.Globalization.Language]::new('" + lang + "');$eng=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($langObj)}catch{};"
            "if(-not $eng){$eng=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages();}"
            "$res=Await ($eng.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult]);"
            "$out=@();"
            "foreach($ln in $res.Lines){"
            "$ws=@();"
            "foreach($w in $ln.Words){$r=$w.BoundingRect;$ws+=@{t=$w.Text;x=[int]$r.X;y=[int]$r.Y;w=[int]$r.Width;h=[int]$r.Height}};"
            "$out+=@{text=$ln.Text;words=$ws}"
            "};"
            "$out|ConvertTo-Json -Depth 4 -Compress"
        )
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=timeout,
            startupinfo=si,
            creationflags=0x08000000,
        )
        raw = (proc.stdout or "").strip()
        if not raw:
            return False, 0, 0, ""
        data = json.loads(raw)
        if isinstance(data, dict):
            data = [data]
        if not isinstance(data, list):
            return False, 0, 0, ""
        best = None
        for ln in data:
            if not isinstance(ln, dict):
                continue
            words = ln.get("words") or []
            if not isinstance(words, list) or not words:
                continue
            clean_words = []
            for w in words:
                wt = re.sub(r"\s+", "", str(w.get("t", ""))).lower()
                if wt:
                    clean_words.append((wt, int(w.get("x", 0)), int(w.get("y", 0)), int(w.get("w", 0)), int(w.get("h", 0))))
            if not clean_words:
                continue
            joined = "".join(cw[0] for cw in clean_words)
            pos = joined.find(kw)
            if pos >= 0:
                end_pos = pos + len(kw)
                cur = 0
                xs0, ys0, xs1, ys1 = [], [], [], []
                for wt, wx, wy, ww, wh in clean_words:
                    nxt = cur + len(wt)
                    if nxt > pos and cur < end_pos:
                        xs0.append(wx)
                        ys0.append(wy)
                        xs1.append(wx + max(1, ww))
                        ys1.append(wy + max(1, wh))
                    cur = nxt
                if xs0:
                    cx = (min(xs0) + max(xs1)) // 2
                    cy = (min(ys0) + max(ys1)) // 2
                    exact_bonus = 1 if joined == kw else 0
                    cand = (exact_bonus, -abs(len(joined) - len(kw)), cx, cy, str(ln.get("text", "")).strip())
                    if best is None or cand[:2] > best[:2]:
                        best = cand
        if best is not None:
            return True, best[2], best[3], best[4]
        return False, 0, 0, ""
    except Exception:
        return False, 0, 0, ""
    finally:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass


# ==================== 4. 默认配置（已按 2560x1342 画面预填 6 套预设卡组与开始按钮） ====================
def build_default_config():
    preset_decks_xy = [
        ("159", 1170, 266),
        ("次元", 1352, 266),
        ("城堡", 1534, 266),
        ("别西卜", 1716, 266),
        ("双蛇", 1898, 266),
        ("三岛", 2080, 266),
    ]
    decks = {}
    for dname, dx, dy in preset_decks_xy:
        decks[dname] = {
            "enter_clicks": [
                {"name": f"选择卡组【{dname}】", "x": dx, "y": dy, "delay": 0.6},
                {"name": "点击【开始】进入战斗", "x": 2161, "y": 1085, "delay": 2.0},
            ],
            "hero": {
                "enabled": True,
                "on_continue": True,
                "on_start": False,
                "x": 960,
                "y": 660,
                "wait_before": 3.0,
                "wait_after": 4.0,
                "clicks": 2,
            },
            "cards": [],       # [{"name": "小火炉", "x": ..., "y": ..., "color": "#ff7043", "icon": "xxx.png"}]
            "placements": [],  # [{"card_name": "小火炉", "x": ..., "y": ..., "delay": 1.2, "enabled": True}]
        }
    return {
        "hwnd": 0,
        "active_deck": "三岛",
        "decks": decks,
        "auto_collect_fire": False,
        "wait_for_fire": True,
        "verify_placed": True,
        "loop_placements": False,
        "continue_resets_battle": False,
        "fire_ocr_roi": None,  # [x0, y0, x1, y1] 实时火苗数字框区域
        "fire_area": [420, 240, 2150, 1200],
        "template_threshold": 0.84,
        "ffbrowser_path": "",
        "login_url": DEFAULT_LOGIN_URL,
        "accounts": [],
        "active_account_id": "",
        "login_points": {
            "open_xy": None,
            "tab_xy": None,
            "user_xy": None,
            "pass_xy": None,
            "submit_xy": None,
            "after_clicks": [],
        },
        "auto_login_on_bot": False,
        "auto_reopen_on_disconnect": True,
        "finish_extra_clicks": [
            {"name": "翻牌位置1", "x": 960, "y": 650, "delay": 0.8},
            {"name": "翻牌位置2", "x": 1280, "y": 650, "delay": 0.8},
            {"name": "结算确定/离开", "x": 1280, "y": 1020, "delay": 1.2},
        ],
        "stage_catalog": _default_stage_catalog(),
        "stage_plan": [],
        "stage_plan_enabled": False,
        "selected_stage_id": "",
        "team_follow_host_plan": True,
    }


class CollapsibleSection(ttk.Frame):
    """可折叠展开的分类功能框（自动同步主题配色，折叠时右侧显示关键状态摘要）"""

    def __init__(
        self,
        parent,
        title: str,
        expanded: bool = True,
        summary: str = "",
        expand_when_open: bool = False,
        on_toggle=None,
    ):
        super().__init__(parent)
        self._title = title
        self._summary = summary
        self._expanded = bool(expanded)
        self._expand_when_open = bool(expand_when_open)
        self._on_toggle = on_toggle

        self.header = tk.Frame(self, cursor="hand2", bd=0, highlightthickness=1)
        self.header.pack(fill="x", pady=(1, 0))

        self.lbl_arrow = tk.Label(
            self.header,
            text="▾" if self._expanded else "▸",
            font=("Microsoft YaHei", 9, "bold"),
            cursor="hand2",
        )
        self.lbl_arrow.pack(side="left", padx=(6, 2), pady=3)

        self.lbl_title = tk.Label(
            self.header,
            text=title,
            font=("Microsoft YaHei", 9, "bold"),
            cursor="hand2",
        )
        self.lbl_title.pack(side="left", padx=2, pady=3)

        self.lbl_summary = tk.Label(
            self.header,
            text=summary,
            font=("Microsoft YaHei", 8),
            cursor="hand2",
        )
        self.lbl_summary.pack(side="right", padx=(4, 8), pady=3)

        self.body = ttk.Frame(self, padding=(5, 4, 5, 4))
        if self._expanded:
            self.body.pack(fill="both" if self._expand_when_open else "x", expand=self._expand_when_open)

        for w in (self.header, self.lbl_arrow, self.lbl_title, self.lbl_summary):
            w.bind("<Button-1>", lambda _e: self.toggle())

    def is_expanded(self) -> bool:
        return self._expanded

    def set_expanded(self, expanded: bool):
        expanded = bool(expanded)
        if self._expanded == expanded:
            return
        self._expanded = expanded
        self.lbl_arrow.configure(text="▾" if self._expanded else "▸")
        if self._expanded:
            self.body.pack(fill="both" if self._expand_when_open else "x", expand=self._expand_when_open)
        else:
            self.body.pack_forget()
        if self._expand_when_open:
            try:
                self.pack_configure(fill="both" if self._expanded else "x", expand=self._expanded)
            except Exception:
                pass
        if callable(self._on_toggle):
            try:
                self._on_toggle(self._expanded)
            except Exception:
                pass

    def toggle(self):
        self.set_expanded(not self._expanded)

    def set_summary(self, text: str):
        self._summary = text or ""
        try:
            self.lbl_summary.configure(text=self._summary)
        except Exception:
            pass

    def apply_theme(self, theme: dict):
        bg = theme.get("th_bg", "#243046")
        fg = theme.get("fg", "#e2e8f0")
        muted = theme.get("muted", "#94a3b8")
        accent = theme.get("accent", "#3b82f6")
        border = theme.get("border", "#2e3b52")
        self.header.configure(bg=bg, highlightbackground=border, highlightcolor=accent)
        self.lbl_arrow.configure(bg=bg, fg=accent)
        self.lbl_title.configure(bg=bg, fg=fg)
        self.lbl_summary.configure(bg=bg, fg=muted)


# ==================== 5. 主界面类 ====================
class MeishiBotGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"刷关模拟器 {APP_VERSION} (Flash) - 美食大战老鼠后台自动助手")
        # 按当前屏幕物理分辨率自适应初始窗口尺寸（适配 2K/4K 高分屏，小窗下所有按钮也完整可见）
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        init_w = min(1760, max(1200, int(sw * 0.76)))
        init_h = min(1060, max(780, int(sh * 0.78)))
        self.root.geometry(f"{init_w}x{init_h}")

        self.config = self.load_config()
        self.hwnd = int(self.config.get("hwnd", 0))
        self.running = False
        self.team_running = False
        self._run_token = 0
        self._runs_lock = threading.Lock()
        self._active_runs = {}
        self._active_tokens = set()
        self.worker_thread = None
        self.worker_threads = []
        self._team_lock = threading.Lock()
        self._team_member_ready = {}
        self._team_member_ids = []
        self._team_host_id = ""
        self._team_host_finished = False
        self._team_host_finish_msg = ""
        self._team_status = {}
        # 组队自动换关同步状态（房主换关建房 -> 队员退房跟随入房 -> 准备开战）
        self._team_stage_seq = 0
        self._team_stage_target = None
        self._team_stage_plan_item = None
        self._team_room_number = ""
        self._team_host_room_ready = False
        self._team_members_exited = set()
        self._collapsible_sections = []
        self.clear_count = 0
        self._last_clear_ts = 0.0
        self._account_clear_counts = {}
        self._account_clear_names = {}
        self._account_last_clear_ts = {}
        self._stealth_active = False
        self._stealth_root_hwnd = 0
        self._stealth_orig_exstyle = None
        self._stealth_entries = []  # [(root_hwnd, saved_state), ...] 支持多开同时隐身全部游戏窗口
        atexit.register(self._restore_stealth_on_exit)

        # 实时画面与画布状态
        self.current_pil_img = None
        self.orig_w = 0
        self.orig_h = 0
        self.canvas_w = 640
        self.canvas_h = 440
        self.preview_scale = 1.0
        self.view_ox = 0
        self.view_oy = 0
        self.canvas_ox = 0
        self.canvas_oy = 0
        self._auto_crop_tried = False
        self.canvas_img_id = None
        self.overlay_ids = []
        self.drag_start = None
        self.drag_rect_id = None
        self._preview_busy = False
        self._alive = True
        self._fps_count = 0
        self._fps_last_ts = time.perf_counter()
        self._last_fire_check_ts = 0.0
        self.latest_fire_val = None
        self._last_wait_fire_log_ts = 0.0
        self._last_autobind_ts = 0.0
        self._logging_in_accounts = set()
        self._account_last_reopen_ts = {}

        # 交互模式与选中卡片
        self.click_pick_mode = tk.StringVar(value="test_click")
        self.var_live_preview = tk.BooleanVar(value=True)
        self.var_target_fps = tk.StringVar(value="30 FPS")
        self.var_show_markers = tk.BooleanVar(value=True)
        self.var_active_account = tk.StringVar(value="默认")
        self.var_active_deck = tk.StringVar(value=self.config.get("active_deck", "三岛"))
        self.var_selected_card = tk.StringVar(value="")
        self.var_quick_stage = tk.StringVar(value="(当前房·不换关)")
        self.var_stage_plan_enabled = tk.BooleanVar(value=False)
        self.var_active_plan_name = tk.StringVar(value="默认计划")
        self.var_team_follow_plan = tk.BooleanVar(value=bool(self.config.get("team_follow_host_plan", True)))
        self.var_stage_cat_filter = tk.StringVar(value="全部分类")
        self.var_nav_route_scope = tk.StringVar(value="stage_enter")
        self.var_login_url = tk.StringVar(value=self.config.get("login_url") or DEFAULT_LOGIN_URL)
        self.var_pick_mode_disp = tk.StringVar(value="当前模式：🖱测试点击")
        self._settings_win = None
        self._update_badge_ver = ""
        self._switching_account = False
        self._icon_refs = {}  # 防止 PhotoImage 被垃圾回收
        self._card_icon_vec_cache = {}  # 缓存 32x32 卡牌图标归一化向量（0.4ms 判定是否在真实战斗画面）
        self._indicator_photos = None
        theme_k = self.config.get("ui_theme", "dark")
        self.ui_theme_key = theme_k if theme_k in UI_THEMES else "dark"
        self.style = ttk.Style(self.root)

        self._build_ui()
        self._apply_ui_theme(self.ui_theme_key, save=False)
        self._sync_account_combo_ui()
        self._update_checking = False
        self._refresh_window_list()
        self._refresh_deck_ui()
        self._sync_target_clears_ui()
        self._refresh_stage_catalog_ui()
        self._refresh_stage_plan_ui()
        self._start_hotkey_listener()
        self._start_live_preview_loop()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        # 启动 2.8 秒后在后台静默检查一次是否有新版本（断网无弹窗打扰）
        self.root.after(2800, lambda: self.check_for_updates(manual=False))

    @staticmethod
    def _widget_alive(w) -> bool:
        try:
            return w is not None and bool(w.winfo_exists())
        except Exception:
            return False

    def _refresh_settings_badge(self):
        if not self._widget_alive(getattr(self, "btn_settings", None)):
            return
        th = self._cur_theme()
        tags = []
        if self._stealth_active:
            tags.append("隐身中")
        if self._update_badge_ver:
            tags.append(f"🆕v{self._update_badge_ver}")
        txt = f"⚙ 系统设置 ({'·'.join(tags)})" if tags else "⚙ 系统设置"
        bg = th["stealth_on_bg"] if self._stealth_active else th["btn_bg"]
        fg = "#ffffff" if self._stealth_active else th["fg"]
        self.btn_settings.configure(text=txt, bg=bg, fg=fg, activebackground=th["btn_hover"], activeforeground=fg)

    def _cur_theme(self) -> dict:
        return UI_THEMES.get(self.ui_theme_key, UI_THEMES["dark"])

    def _cycle_ui_theme(self):
        idx = (THEME_ORDER.index(self.ui_theme_key) + 1) % len(THEME_ORDER)
        next_key = THEME_ORDER[idx]
        self._apply_ui_theme(next_key, save=True)
        self.log(f"🎨 已切换界面皮肤为【{UI_THEMES[next_key]['label']}】")

    def _apply_ui_theme(self, theme_key: str, save: bool = True):
        if theme_key not in UI_THEMES:
            theme_key = "dark"
        self.ui_theme_key = theme_key
        t = UI_THEMES[theme_key]
        self.config["ui_theme"] = theme_key

        try:
            self.style.theme_use("clam")
        except Exception:
            pass

        self.root.configure(bg=t["bg"])
        self.root.option_add("*TCombobox*Listbox.background", t["input_bg"])
        self.root.option_add("*TCombobox*Listbox.foreground", t["input_fg"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", t["accent"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", t["accent_fg"])

        s = self.style
        s.configure(
            ".",
            background=t["card"],
            foreground=t["fg"],
            bordercolor=t["border"],
            troughcolor=t["input_bg"],
            focuscolor=t["accent"],
            font=("Microsoft YaHei", 9),
        )
        s.configure("TFrame", background=t["card"])
        s.configure("Root.TFrame", background=t["bg"])
        s.configure("TPanedwindow", background=t["bg"])
        s.configure("Sash", sashthickness=5, gripcount=0, background=t["bg"])
        s.configure(
            "TLabelframe",
            background=t["card"],
            bordercolor=t["border"],
            lightcolor=t["border"],
            darkcolor=t["border"],
            relief="solid",
            borderwidth=1,
        )
        s.configure(
            "TLabelframe.Label",
            background=t["card"],
            foreground=t["accent"],
            font=("Microsoft YaHei", 9, "bold"),
        )
        s.configure("TLabel", background=t["card"], foreground=t["fg"])
        s.configure(
            "TButton",
            background=t["btn_bg"],
            foreground=t["btn_fg"],
            bordercolor=t["border"],
            lightcolor=t["btn_bg"],
            darkcolor=t["btn_bg"],
            padding=(6, 3),
            relief="flat",
        )
        s.map(
            "TButton",
            background=[("active", t["btn_hover"]), ("pressed", t["accent"])],
            foreground=[("pressed", t["accent_fg"])],
            bordercolor=[("active", t["accent"])],
        )
        try:
            dpi_scale = max(1.0, float(self.root.winfo_fpixels("1i")) / 96.0)
        except Exception:
            dpi_scale = 1.25
        ind_sz = max(15, min(24, int(round(14.5 * dpi_scale))))
        ind_imgs = _make_modern_indicators(t, sz=ind_sz)
        if self._indicator_photos is None:
            self._indicator_photos = {k: ImageTk.PhotoImage(v) for k, v in ind_imgs.items()}
            try:
                s.element_create(
                    "Modern.Check.indicator",
                    "image",
                    self._indicator_photos["chk_off"],
                    ("selected", self._indicator_photos["chk_on"]),
                    ("active", self._indicator_photos["chk_hov"]),
                    width=ind_sz + 5,
                    sticky="w",
                )
                s.layout(
                    "TCheckbutton",
                    [
                        (
                            "Checkbutton.padding",
                            {
                                "sticky": "nswe",
                                "children": [
                                    ("Modern.Check.indicator", {"side": "left", "sticky": ""}),
                                    ("Checkbutton.label", {"sticky": "nswe"}),
                                ],
                            },
                        )
                    ],
                )
                s.element_create(
                    "Modern.Radio.indicator",
                    "image",
                    self._indicator_photos["rad_off"],
                    ("selected", self._indicator_photos["rad_on"]),
                    ("active", self._indicator_photos["rad_hov"]),
                    width=ind_sz + 5,
                    sticky="w",
                )
                s.layout(
                    "TRadiobutton",
                    [
                        (
                            "Radiobutton.padding",
                            {
                                "sticky": "nswe",
                                "children": [
                                    ("Modern.Radio.indicator", {"side": "left", "sticky": ""}),
                                    ("Radiobutton.label", {"sticky": "nswe"}),
                                ],
                            },
                        )
                    ],
                )
            except Exception:
                pass
        else:
            for k, pil_im in ind_imgs.items():
                self._indicator_photos[k].paste(pil_im)

        s.configure(
            "TCheckbutton",
            background=t["card"],
            foreground=t["fg"],
            padding=(2, 2),
        )
        s.map(
            "TCheckbutton",
            background=[("active", t["card"])],
            foreground=[("active", t["accent"])],
        )
        s.configure(
            "TRadiobutton",
            background=t["card"],
            foreground=t["fg"],
            padding=(2, 2),
        )
        s.map(
            "TRadiobutton",
            background=[("active", t["card"])],
            foreground=[("active", t["accent"])],
        )
        s.configure(
            "TEntry",
            fieldbackground=t["input_bg"],
            foreground=t["input_fg"],
            insertcolor=t["fg"],
            bordercolor=t["input_border"],
            lightcolor=t["input_border"],
            darkcolor=t["input_border"],
            padding=(4, 2),
        )
        s.configure(
            "TCombobox",
            fieldbackground=t["input_bg"],
            foreground=t["input_fg"],
            background=t["btn_bg"],
            arrowcolor=t["fg"],
            bordercolor=t["input_border"],
            lightcolor=t["input_border"],
            darkcolor=t["input_border"],
            padding=(4, 2),
        )
        s.map(
            "TCombobox",
            fieldbackground=[("readonly", t["input_bg"]), ("disabled", t["card"])],
            foreground=[("readonly", t["input_fg"])],
            selectbackground=[("readonly", t["input_bg"])],
            selectforeground=[("readonly", t["input_fg"])],
            background=[("active", t["btn_hover"])],
        )
        s.configure("TNotebook", background=t["bg"], bordercolor=t["border"], tabmargins=(2, 2, 2, 0))
        s.configure(
            "TNotebook.Tab",
            background=t["tab_bg"],
            foreground=t["tab_fg"],
            padding=(10, 5),
            borderwidth=0,
            font=("Microsoft YaHei", 9, "bold"),
        )
        s.map(
            "TNotebook.Tab",
            background=[("selected", t["tab_sel_bg"]), ("active", t["btn_hover"])],
            foreground=[("selected", t["tab_sel_fg"]), ("active", t["fg"])],
        )
        try:
            dpi_scale = max(1.0, float(self.root.winfo_fpixels("1i")) / 96.0)
        except Exception:
            dpi_scale = 1.25
        std_rh = max(28, int(round(25 * dpi_scale)))
        card_rh = max(38, int(round(32 * dpi_scale)))
        for tv_style, rh in [("Treeview", std_rh), ("Cards.Treeview", card_rh)]:
            s.configure(
                tv_style,
                background=t["row_odd"],
                fieldbackground=t["row_odd"],
                foreground=t["fg"],
                bordercolor=t["border"],
                lightcolor=t["border"],
                darkcolor=t["border"],
                rowheight=rh,
                font=("Microsoft YaHei", 9),
            )
            s.map(
                tv_style,
                background=[("selected", t["row_sel"])],
                foreground=[("selected", t["row_sel_fg"])],
            )
            s.configure(
                f"{tv_style}.Heading",
                background=t["th_bg"],
                foreground=t["th_fg"],
                bordercolor=t["border"],
                relief="flat",
                font=("Microsoft YaHei", 9, "bold"),
                padding=(4, 4),
            )
            s.map(f"{tv_style}.Heading", background=[("active", t["btn_hover"])])

        s.configure(
            "Vertical.TScrollbar",
            background=t["btn_bg"],
            troughcolor=t["input_bg"],
            bordercolor=t["border"],
            arrowcolor=t["muted"],
        )

        # 更新经典 tk 控件、语义文字与彩色日志标签
        if hasattr(self, "canvas"):
            self.canvas.configure(
                bg=t["canvas_bg"], highlightbackground=t["border"], highlightcolor=t["accent"], highlightthickness=1
            )
        if hasattr(self, "txt_log"):
            self.txt_log.configure(
                bg=t["log_bg"],
                fg=t["log_fg"],
                insertbackground=t["fg"],
                selectbackground=t["accent"],
                selectforeground=t["accent_fg"],
                highlightbackground=t["border"],
                highlightcolor=t["accent"],
                highlightthickness=1,
                relief="flat",
                bd=0,
                padx=6,
                pady=4,
            )
            self.txt_log.tag_configure("ts", foreground=t["log_ts"])
            self.txt_log.tag_configure("ok", foreground=t["log_ok"])
            self.txt_log.tag_configure("fire", foreground=t["log_fire"])
            self.txt_log.tag_configure("warn", foreground=t["log_warn"])
            self.txt_log.tag_configure("trophy", foreground=t["log_trophy"], font=("Consolas", 9, "bold"))
            self.txt_log.tag_configure("info", foreground=t["log_info"])
            self.txt_log.tag_configure("normal", foreground=t["log_fg"])

        if hasattr(self, "btn_start") or hasattr(self, "btn_team_start"):
            self._refresh_run_buttons(refresh_tree=False)
        if self._widget_alive(getattr(self, "btn_stealth", None)):
            bg_st = t["stealth_on_bg"] if self._stealth_active else t["stealth_bg"]
            self.btn_stealth.configure(bg=bg_st, fg="#ffffff", activebackground=bg_st, activeforeground="#ffffff", relief="flat", bd=0, cursor="hand2")
        if self._widget_alive(getattr(self, "btn_theme", None)):
            self.btn_theme.configure(text=f"🎨{t['label']}")
        if self._widget_alive(getattr(self, "btn_crop_view", None)):
            self._update_crop_btn_label()
        self._refresh_settings_badge()
        if self._widget_alive(getattr(self, "_settings_win", None)):
            self._settings_win.configure(bg=t["card"])
            apply_win11_titlebar(self._settings_win, t)
        if hasattr(self, "lbl_fps"):
            self.lbl_fps.configure(foreground=t["fps_fg"])
        if hasattr(self, "lbl_hwnd"):
            self.lbl_hwnd.configure(foreground=t["hwnd_fg"])
        if hasattr(self, "lbl_fire_live"):
            self.lbl_fire_live.configure(foreground=t["fire_fg"])
        if hasattr(self, "lbl_cur_card_hint"):
            self.lbl_cur_card_hint.configure(foreground=t["muted"])
        if hasattr(self, "lbl_clear_count"):
            self.lbl_clear_count.configure(foreground=t["clear_fg"])
        if hasattr(self, "lbl_bot_progress"):
            self.lbl_bot_progress.configure(foreground=t["prog_fg"])
        if hasattr(self, "lbl_hero_xy"):
            self.lbl_hero_xy.configure(foreground=t["hero_fg"])
        if hasattr(self, "lbl_templates"):
            self.lbl_templates.configure(foreground=t["hwnd_fg"])
        if hasattr(self, "lbl_cards_tip"):
            self.lbl_cards_tip.configure(foreground=t["tip_fg"])
        if hasattr(self, "lbl_finish_tip"):
            self.lbl_finish_tip.configure(foreground=t["muted"])
        if hasattr(self, "place_menu"):
            self.place_menu.configure(
                bg=t["card"], fg=t["fg"], activebackground=t["accent"], activeforeground=t["accent_fg"]
            )

        for tv_name in (
            "tree_cards", "tree_place", "tree_enter", "tree_finish", "tree_accounts",
            "tree_stage_plan", "tree_stages", "tree_nav_steps",
        ):
            tv = getattr(self, tv_name, None)
            if tv is not None:
                tv.tag_configure("odd", background=t["row_odd"], foreground=t["fg"])
                tv.tag_configure("even", background=t["row_even"], foreground=t["fg"])

        for sec in getattr(self, "_collapsible_sections", []):
            try:
                sec.apply_theme(t)
            except Exception:
                pass

        if hasattr(self, "quick_cards_box"):
            self._reload_quick_card_buttons()

        apply_win11_titlebar(self.root, t)
        if save:
            self.save_config(silent=True)

    def _restore_stealth_on_exit(self):
        if self._stealth_active:
            entries = list(self._stealth_entries)
            if not entries and self._stealth_root_hwnd:
                entries = [(self._stealth_root_hwnd, self._stealth_orig_exstyle)]
            for rh, st in entries:
                try:
                    set_window_stealth(rh, False, st)
                except Exception:
                    pass
            self._stealth_active = False
            self._stealth_root_hwnd = 0
            self._stealth_orig_exstyle = None
            self._stealth_entries = []

    def _on_close(self):
        self._alive = False
        self._stop_all_bots(silent=True)
        self._restore_stealth_on_exit()
        self.save_config(silent=True)
        CAPTURER.close()
        self.root.destroy()

    def load_config(self):
        default_cfg = build_default_config()
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                # 兼容旧版配置结构自动升级
                if "decks" not in data:
                    default_cfg["hwnd"] = data.get("hwnd", 0)
                    default_cfg["auto_collect_fire"] = data.get("auto_collect_fire", True)
                    default_cfg["finish_extra_clicks"] = data.get("finish_extra_clicks", default_cfg["finish_extra_clicks"])
                    return default_cfg
                for k, v in default_cfg.items():
                    data.setdefault(k, v)
                self._migrate_decks_to_accounts(data)
                return data
            except Exception:
                pass
        self._migrate_decks_to_accounts(default_cfg)
        return default_cfg

    def _migrate_decks_to_accounts(self, data: dict):
        """
        平滑无损迁移：若已有账号列表且尚未按账号拆分布阵，则自动把旧全局 decks 原封不动归属到第 1 个账号，
        其余账号分配各自独立的新卡组库，彻底实现每个账号独立卡组与布阵！
        """
        accs = data.get("accounts") or []
        if not accs:
            return
        any_has_decks = any(isinstance(a.get("decks"), dict) and a.get("decks") for a in accs)
        if not any_has_decks:
            old_decks = copy.deepcopy(data.get("decks") or {"默认关卡": _make_blank_deck()})
            old_active = data.get("active_deck") or next(iter(old_decks.keys()))
            accs[0]["decks"] = old_decks
            accs[0]["active_deck"] = old_active if old_active in old_decks else next(iter(old_decks.keys()))
        for a in accs:
            if not isinstance(a.get("decks"), dict) or not a.get("decks"):
                a["decks"] = {"默认关卡": _make_blank_deck()}
            if a.get("active_deck") not in a["decks"]:
                a["active_deck"] = next(iter(a["decks"].keys()))
        active_id = data.get("active_account_id", "")
        if not any(a.get("id") == active_id for a in accs):
            data["active_account_id"] = accs[0].get("id", "")

    def _get_active_decks_store(self):
        """返回 (当前生效的 decks 字典, 归属对象 dict, 账号显示名)"""
        accs = self.config.get("accounts") or []
        if accs:
            aid = self.config.get("active_account_id", "")
            target = None
            for a in accs:
                if a.get("id") == aid:
                    target = a
                    break
            if target is None:
                target = accs[0]
                self.config["active_account_id"] = target.get("id", "")
            decks = target.setdefault("decks", {})
            if not decks:
                decks["默认关卡"] = _make_blank_deck()
            return decks, target, target.get("name", "")
        decks = self.config.setdefault("decks", {})
        if not decks:
            decks["默认关卡"] = _make_blank_deck()
        return decks, self.config, ""

    def save_config(self, silent: bool = False):
        self.config["hwnd"] = self.hwnd
        _, owner, _ = self._get_active_decks_store()
        owner["active_deck"] = self.var_active_deck.get()
        if owner is self.config:
            self.config["active_deck"] = self.var_active_deck.get()
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
            if not silent:
                self.log("配置与卡组数据已保存到 meishi_config.json")
        except Exception as e:
            if not silent:
                self.log(f"保存配置失败: {e}")

    def get_cur_deck(self) -> dict:
        decks, owner, _ = self._get_active_decks_store()
        name = self.var_active_deck.get()
        if name not in decks:
            saved_name = owner.get("active_deck", "")
            if saved_name in decks:
                name = saved_name
            elif decks:
                name = next(iter(decks.keys()))
            else:
                decks["默认关卡"] = _make_blank_deck()
                name = "默认关卡"
            self.var_active_deck.set(name)
        owner["active_deck"] = name
        deck = decks[name]
        deck.setdefault("enter_clicks", [])
        deck.setdefault("cards", [])
        deck.setdefault("placements", [])
        deck.setdefault(
            "hero",
            {
                "enabled": True,
                "on_continue": False,
                "on_start": False,
                "x": 960,
                "y": 660,
                "wait_before": 3.0,
                "wait_after": 4.0,
                "clicks": 2,
            },
        )
        deck["hero"].setdefault("wait_after", 4.0)
        # 每个关卡方案独立保存自己的收尾步骤与战斗开关（首次自动从旧全局配置平滑继承）
        if "finish_clicks" not in deck:
            deck["finish_clicks"] = copy.deepcopy(self.config.get("finish_extra_clicks", []))
        opts = deck.setdefault("options", {})
        opts.setdefault("auto_collect_fire", bool(self.config.get("auto_collect_fire", False)))
        opts.setdefault("wait_for_fire", bool(self.config.get("wait_for_fire", True)))
        opts.setdefault("verify_placed", bool(self.config.get("verify_placed", True)))
        opts.setdefault("loop_placements", bool(self.config.get("loop_placements", False)))
        opts.setdefault("continue_resets_battle", bool(self.config.get("continue_resets_battle", False)))
        return deck

    def get_cur_options(self) -> dict:
        return self.get_cur_deck()["options"]

    def _get_profile_tpl_dir(self, profile_name: str = None) -> str:
        pname = profile_name if profile_name is not None else self.var_active_deck.get()
        d = os.path.join(PROFILE_TPL_ROOT, _safe_profile_dirname(pname))
        os.makedirs(d, exist_ok=True)
        return d

    def _resolve_template(self, fname: str, profile_name: str = None) -> str:
        """优先使用当前(或指定)关卡方案的专属模板，若未单独截取则回退到公共模板"""
        p_path = os.path.join(self._get_profile_tpl_dir(profile_name), fname)
        if os.path.exists(p_path):
            return p_path
        return os.path.join(TEMPLATE_DIR, fname)

    def get_card_by_name(self, card_name: str):
        for c in self.get_cur_deck().get("cards", []):
            if c["name"] == card_name:
                return c
        return None

    def _make_section(
        self,
        parent,
        title: str,
        expanded: bool = True,
        summary: str = "",
        expand_when_open: bool = False,
        pack_side: str = "top",
        pady=(2, 2),
    ) -> CollapsibleSection:
        sec = CollapsibleSection(
            parent,
            title=title,
            expanded=expanded,
            summary=summary,
            expand_when_open=expand_when_open,
        )
        sec.pack(
            side=pack_side,
            fill="both" if (expand_when_open and expanded) else "x",
            expand=bool(expand_when_open and expanded),
            pady=pady,
        )
        self._collapsible_sections.append(sec)
        return sec

    # ==================== UI 构建（六大功能区：左侧游戏预览 | 右侧1/2/3三页签共享工作区 | 右上角独立设置区 | 底部固定日志区） ====================
    def _build_ui(self):
        # 顶部极简核心栏：窗口绑定 + 当前账号/方案 + 实时火苗 + [Zone 4 独立设置小区域]
        top_frame = ttk.Frame(self.root)
        top_frame.pack(fill="x", padx=8, pady=(5, 3))

        left_top = ttk.Frame(top_frame)
        left_top.pack(side="left", fill="x", expand=True)

        self.win_combo = ttk.Combobox(left_top, width=20, state="readonly")
        self.win_combo.pack(side="left", padx=2)
        self.win_combo.bind("<<ComboboxSelected>>", self._on_combo_select)
        ttk.Button(left_top, text="刷新", width=5, command=self._refresh_window_list).pack(side="left", padx=2)

        ttk.Label(left_top, text="👤:", font=("Microsoft YaHei", 9, "bold")).pack(side="left", padx=(6, 0))
        self.account_combo = ttk.Combobox(left_top, textvariable=self.var_active_account, width=9, state="readonly")
        self.account_combo.pack(side="left", padx=2)
        self.account_combo.bind("<<ComboboxSelected>>", self._on_account_combo_select)

        ttk.Label(left_top, text="方案:", font=("Microsoft YaHei", 9, "bold")).pack(side="left", padx=(4, 1))
        self.deck_combo = ttk.Combobox(left_top, textvariable=self.var_active_deck, width=11, state="readonly")
        self.deck_combo.pack(side="left", padx=2)
        self.deck_combo.bind("<<ComboboxSelected>>", lambda _: self._refresh_deck_ui())

        self.lbl_fire_live = ttk.Label(
            left_top, text="🔥火苗:进战自动锁", foreground="#e65100", font=("Microsoft YaHei", 9, "bold")
        )
        self.lbl_fire_live.pack(side="left", padx=6)

        self.lbl_hwnd = ttk.Label(left_top, text="未绑定(按F8锁定)", foreground="blue")
        self.lbl_hwnd.pack(side="left", padx=4)

        # Zone 4: 独立设置小区域（集中收纳颜色主题 / 显示全图 / 标记 / 预览FPS / 隐身穿透 / 火苗校准 / 检查更新等全部基础设置）
        settings_zone = ttk.Frame(top_frame)
        settings_zone.pack(side="right", padx=(6, 0))
        ttk.Button(settings_zone, text="💾保存", width=6, command=self.save_config).pack(side="left", padx=2)
        self.btn_settings = tk.Button(
            settings_zone,
            text="⚙ 系统设置",
            bg="#283347",
            fg="#e2e8f0",
            font=("Microsoft YaHei", 9, "bold"),
            relief="flat",
            bd=0,
            padx=10,
            pady=3,
            cursor="hand2",
            command=self._open_settings_dialog,
        )
        self.btn_settings.pack(side="left", padx=2)

        # Zone 5: 独立固定运行日志区（专用于记录放卡日志、后台点击、组队协同与掉线自愈）
        log_frame = ttk.LabelFrame(
            self.root,
            text="📜 运行日志（放卡记录 / 后台点击 / 组队与掉线自愈 | 全局快捷键：F8锁窗 · F10隐身 · F11启停）",
            padding=4,
        )
        log_frame.pack(side="bottom", fill="x", padx=8, pady=(2, 5))

        log_head = ttk.Frame(log_frame)
        log_head.pack(fill="x", pady=(0, 2))
        self.lbl_bot_progress = ttk.Label(
            log_head, text="执行进度：未运行", foreground="#d84315", font=("Microsoft YaHei", 9, "bold")
        )
        self.lbl_bot_progress.pack(side="left", padx=4)
        ttk.Button(log_head, text="📄日志文件", width=9, command=self._open_log_file).pack(side="right", padx=2)
        ttk.Button(log_head, text="🧹清空", width=6, command=self._clear_log_box).pack(side="right", padx=2)

        self.txt_log = tk.Text(log_frame, height=5, font=("Consolas", 9))
        self.txt_log.pack(fill="x", pady=1)
        self.log(
            f"欢迎使用刷关模拟器 {APP_VERSION}！右侧三大工作区已整合【1.卡组配置】【2.账号管理】【3.刷关计划】，基础外观与隐身/更新请点右上角【⚙ 系统设置】。"
        )

        # 中部主工作区：左侧 Zone 6 游戏实时画面 | 右侧 Zones 1/2/3 三页签共享区域
        mid_pane = ttk.PanedWindow(self.root, orient="horizontal")
        mid_pane.pack(fill="both", expand=True, padx=8, pady=2)

        # --- Zone 6: 左侧纯净游戏内画面预览区 ---
        left_frame = ttk.LabelFrame(mid_pane, text="🎮 游戏实时画面（右键拖拽可框选识别模板 / 导航图标 / 移动锚点）", padding=5)
        mid_pane.add(left_frame, weight=3)

        canvas_bar = ttk.Frame(left_frame)
        canvas_bar.pack(fill="x", pady=(0, 2))
        self.lbl_pick_mode_bar = ttk.Label(
            canvas_bar, textvariable=self.var_pick_mode_disp, font=("Microsoft YaHei", 9, "bold")
        )
        self.lbl_pick_mode_bar.pack(side="left", padx=2)
        ttk.Button(
            canvas_bar, text="🖱恢复测点", width=9, command=lambda: self._switch_pick_mode("test_click")
        ).pack(side="left", padx=4)
        self.lbl_cur_card_hint = ttk.Label(
            canvas_bar, text="画笔:未选", foreground="#555555", font=("Microsoft YaHei", 9)
        )
        self.lbl_cur_card_hint.pack(side="left", padx=6)
        ttk.Button(canvas_bar, text="📷截图", width=6, command=self.save_snapshot_for_ai).pack(side="right", padx=2)
        self.lbl_fps = ttk.Label(canvas_bar, text="[0 FPS]", foreground="#2e7d32", width=8)
        self.lbl_fps.pack(side="right", padx=2)

        self.canvas = tk.Canvas(left_frame, bg="#1e1e1e", width=660, height=480, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True, pady=1)
        self.canvas.bind("<Button-1>", self._on_canvas_left_click)
        self.canvas.bind("<ButtonPress-3>", self._on_canvas_right_down)
        self.canvas.bind("<B3-Motion>", self._on_canvas_right_drag)
        self.canvas.bind("<ButtonRelease-3>", self._on_canvas_right_up)
        self.canvas.bind("<Configure>", self._on_canvas_resize)

        # --- Zones 1, 2, 3 共用右侧主区域（3 个清晰页签 + 内部按分类折叠展开框） ---
        right_frame = ttk.Frame(mid_pane)
        mid_pane.add(right_frame, weight=2)

        self.notebook = ttk.Notebook(right_frame)
        self.notebook.pack(fill="both", expand=True)

        self._build_tab_deck_config()
        self._build_tab_accounts()
        self._build_tab_stage_plan()

    # ---- Zone 1: 卡组配置区（方案管理 + 录入卡片库 + 布阵落点 + 角色/火苗/移动板块 + 进图开战/模板/结算） ----
    def _build_tab_deck_config(self):
        tab = ttk.Frame(self.notebook, padding=5)
        self.tab_deck_cfg = tab
        self.notebook.add(tab, text="1.卡组配置")

        # 折叠框 A：卡组方案管理
        self.sec_deck_mgr = self._make_section(
            tab,
            "📁 方案管理（新建 / 复制 / 改名 / 导入导出）",
            expanded=False,
            summary="切换或管理当前账号卡组方案",
            pady=(1, 2),
        )
        drow = ttk.Frame(self.sec_deck_mgr.body)
        drow.pack(fill="x", pady=1)
        ttk.Button(drow, text="➕新建", width=6, command=self._create_deck).pack(side="left", padx=1)
        ttk.Button(drow, text="📑复制", width=6, command=self._clone_deck).pack(side="left", padx=1)
        ttk.Button(drow, text="✏改名", width=6, command=self._rename_deck).pack(side="left", padx=1)
        ttk.Button(drow, text="🗑删", width=4, command=self._delete_deck).pack(side="left", padx=1)
        ttk.Button(drow, text="💾导出", width=6, command=self._export_deck).pack(side="left", padx=1)
        ttk.Button(drow, text="📂导入", width=6, command=self._import_deck).pack(side="left", padx=1)

        # 折叠框 B：卡片库（录入新卡 / 改坐标 / 火苗 / 分层）
        self.sec_cards = self._make_section(
            tab,
            "🃏 卡片库（录入新卡 / 火苗消耗 / 补阵分层）",
            expanded=False,
            summary="点击展开录入或编辑卡片",
            expand_when_open=True,
            pady=(2, 2),
        )
        self.lbl_cards_tip = ttk.Label(
            self.sec_cards.body,
            text="📌 点下方【➕录新卡】后，直接左键点击左侧战斗顶栏卡槽即可保存",
            foreground="#006600",
        )
        self.lbl_cards_tip.pack(anchor="w", pady=1)

        cbar2 = ttk.Frame(self.sec_cards.body)
        cbar2.pack(side="bottom", fill="x", pady=1)
        ttk.Button(cbar2, text="🏷切分层", command=self._edit_card_role).pack(side="left", padx=2)
        ttk.Button(cbar2, text="⚡测点卡槽", command=self._test_click_card).pack(side="left", padx=2)
        ttk.Button(cbar2, text="➡用选中卡去布阵", command=self._go_place_with_selected_card).pack(side="left", padx=2)

        cbar1 = ttk.Frame(self.sec_cards.body)
        cbar1.pack(side="bottom", fill="x", pady=1)
        ttk.Button(cbar1, text="➕录新卡", command=lambda: self._switch_pick_mode("add_card")).pack(side="left", padx=2)
        ttk.Button(cbar1, text="✏改名/火苗", command=self._rename_card).pack(side="left", padx=2)
        ttk.Button(cbar1, text="🔄改坐标", command=lambda: self._switch_pick_mode("update_card_xy")).pack(side="left", padx=2)
        ttk.Button(cbar1, text="🗑删卡", command=self._delete_card).pack(side="left", padx=2)

        self.tree_cards = ttk.Treeview(
            self.sec_cards.body, columns=("name", "role", "cost", "xy"), show="tree headings", height=5
        )
        self.tree_cards.heading("#0", text="图标")
        self.tree_cards.column("#0", width=44, anchor="center")
        self.tree_cards.heading("name", text="卡片名")
        self.tree_cards.column("name", width=76, anchor="center")
        self.tree_cards.heading("role", text="补阵定位")
        self.tree_cards.column("role", width=92, anchor="center")
        self.tree_cards.heading("cost", text="火苗")
        self.tree_cards.column("cost", width=48, anchor="center")
        self.tree_cards.heading("xy", text="卡槽坐标")
        self.tree_cards.column("xy", width=80, anchor="center")
        self.tree_cards.bind("<Double-1>", lambda _e: self._edit_card_role())
        style = ttk.Style()
        style.configure("Cards.Treeview", rowheight=34)
        self.tree_cards.configure(style="Cards.Treeview")
        self.tree_cards.pack(fill="both", expand=True, pady=2)
        self.tree_cards.bind("<<TreeviewSelect>>", self._on_card_tree_select)

        # 折叠框 C：放卡布阵主工作区（默认展开，给步骤列表最大空间）
        self.sec_placements = self._make_section(
            tab,
            "🎯 放卡布阵（选卡画笔 / 加放卡点 / 批量编辑）",
            expanded=True,
            summary="0 步",
            expand_when_open=True,
            pady=(2, 2),
        )
        self.quick_cards_box = ttk.Frame(self.sec_placements.body)
        self.quick_cards_box.pack(fill="x", pady=(0, 2))

        erow3 = ttk.Frame(self.sec_placements.body)
        erow3.pack(side="bottom", fill="x", pady=1)
        self.var_insert_after = tk.BooleanVar(value=True)
        ttk.Checkbutton(erow3, text="📌新步插在选中后", variable=self.var_insert_after).pack(side="left", padx=2)
        ttk.Button(erow3, text="📐对齐坐标", command=self._open_rescale_coords_dialog).pack(side="right", padx=1)
        ttk.Button(erow3, text="🔄批量换卡", command=self._batch_replace_place_card).pack(side="right", padx=1)

        erow2 = ttk.Frame(self.sec_placements.body)
        erow2.pack(side="bottom", fill="x", pady=1)
        ttk.Button(erow2, text="🟢加放卡", width=7, command=lambda: self._switch_pick_mode("add_place")).pack(side="left", padx=1)
        ttk.Button(erow2, text="🔵改点", width=6, command=lambda: self._switch_pick_mode("update_place_xy")).pack(side="left", padx=1)
        ttk.Button(erow2, text="⬆", width=3, command=lambda: self._move_place_step(-1)).pack(side="left", padx=1)
        ttk.Button(erow2, text="⬇", width=3, command=lambda: self._move_place_step(1)).pack(side="left", padx=1)
        ttk.Button(erow2, text="🎯移至", width=6, command=self._move_place_to_index).pack(side="left", padx=1)
        ttk.Button(erow2, text="⏯开关", width=5, command=self._toggle_place_enabled).pack(side="left", padx=1)
        ttk.Button(erow2, text="🗑删", width=4, command=self._del_place_step).pack(side="left", padx=1)
        ttk.Button(erow2, text="⏱全改", width=5, command=self._batch_set_delay).pack(side="left", padx=1)
        ttk.Button(erow2, text="⚡测", width=4, command=self._test_single_place).pack(side="left", padx=1)

        erow1 = ttk.Frame(self.sec_placements.body)
        erow1.pack(side="bottom", fill="x", pady=1)
        ttk.Label(erow1, text="卡:").pack(side="left")
        self.edit_card_combo = ttk.Combobox(erow1, width=10, state="readonly")
        self.edit_card_combo.pack(side="left", padx=2)
        ttk.Label(erow1, text="X:").pack(side="left")
        self.ent_px = ttk.Entry(erow1, width=5)
        self.ent_px.pack(side="left", padx=1)
        ttk.Label(erow1, text="Y:").pack(side="left")
        self.ent_py = ttk.Entry(erow1, width=5)
        self.ent_py.pack(side="left", padx=1)
        ttk.Label(erow1, text="等:").pack(side="left")
        self.ent_delay = ttk.Entry(erow1, width=4)
        self.ent_delay.pack(side="left", padx=1)
        ttk.Button(erow1, text="✔应用", width=6, command=self._apply_place_edit).pack(side="left", padx=2)

        self.tree_place = ttk.Treeview(
            self.sec_placements.body, columns=("idx", "enabled", "card", "pos", "delay"), show="headings", height=6
        )
        for col, title, w in [
            ("idx", "序", 30),
            ("enabled", "启", 30),
            ("card", "点击哪张卡", 132),
            ("pos", "放到哪里", 90),
            ("delay", "等(s)", 46),
        ]:
            self.tree_place.heading(col, text=title)
            self.tree_place.column(col, width=w, anchor="center")
        self.tree_place.pack(fill="both", expand=True, pady=2)
        self.tree_place.bind("<<TreeviewSelect>>", self._on_place_tree_select)
        self.tree_place.bind("<Button-3>", self._show_place_context_menu)

        self.place_menu = tk.Menu(self.root, tearoff=0)
        self.place_menu.add_command(label="🎯 移动到指定序号...", command=self._move_place_to_index)
        self.place_menu.add_command(label="📋 在下方复制这一步", command=self._duplicate_place_step)
        self.place_menu.add_command(label="🔁 设补阵替换卡（复制卡改补本体）...", command=self._set_place_repair_card)
        self.place_menu.add_command(label="🔄 将本卡所有落点批量换为...", command=self._batch_replace_place_card)
        self.place_menu.add_command(label="⏯ 启用 / 禁用", command=self._toggle_place_enabled)
        self.place_menu.add_separator()
        self.place_menu.add_command(label="🗑 删除这一步", command=self._del_place_step)

        # 折叠框 D：开局角色、火苗补阵与移动板块设置
        self.sec_hero = self._make_section(
            tab,
            "🧑 开局角色、火苗策略与移动板块追踪",
            expanded=False,
            summary="点击展开调整",
            pady=(2, 2),
        )
        hrow1 = ttk.Frame(self.sec_hero.body)
        hrow1.pack(fill="x", pady=1)
        self.var_hero_en = tk.BooleanVar(value=True)
        self.var_hero_cont = tk.BooleanVar(value=True)
        self.var_hero_start = tk.BooleanVar(value=False)
        ttk.Checkbutton(hrow1, text="开局先放角色", variable=self.var_hero_en, command=self._save_hero_ui).pack(side="left", padx=2)
        ttk.Checkbutton(hrow1, text="继续后也放", variable=self.var_hero_cont, command=self._save_hero_ui).pack(side="left", padx=2)
        ttk.Checkbutton(hrow1, text="启动立即放", variable=self.var_hero_start, command=self._save_hero_ui).pack(side="left", padx=2)

        hrow2 = ttk.Frame(self.sec_hero.body)
        hrow2.pack(fill="x", pady=1)
        self.lbl_hero_xy = ttk.Label(hrow2, text="落点:(960,660)", foreground="#e65100", font=("Microsoft YaHei", 9, "bold"))
        self.lbl_hero_xy.pack(side="left", padx=2)
        ttk.Label(hrow2, text="前等:").pack(side="left")
        self.ent_hero_wait = ttk.Entry(hrow2, width=4)
        self.ent_hero_wait.pack(side="left", padx=1)
        ttk.Label(hrow2, text="后等:").pack(side="left")
        self.ent_hero_wait_after = ttk.Entry(hrow2, width=4)
        self.ent_hero_wait_after.pack(side="left", padx=1)
        ttk.Label(hrow2, text="点:").pack(side="left")
        self.ent_hero_clicks = ttk.Entry(hrow2, width=2)
        self.ent_hero_clicks.pack(side="left", padx=1)
        ttk.Button(hrow2, text="存", width=3, command=self._save_hero_ui).pack(side="left", padx=1)
        ttk.Button(hrow2, text="🧑设位", width=6, command=lambda: self._switch_pick_mode("set_hero")).pack(side="left", padx=1)
        ttk.Button(hrow2, text="⚡测", width=4, command=self._test_place_hero).pack(side="left", padx=1)

        self.var_auto_fire = tk.BooleanVar(value=self.config.get("auto_collect_fire", False))
        self.var_wait_fire = tk.BooleanVar(value=self.config.get("wait_for_fire", True))
        self.var_verify_placed = tk.BooleanVar(value=self.config.get("verify_placed", True))
        self.var_loop_place = tk.BooleanVar(value=self.config.get("loop_placements", False))
        self.var_moving_tiles = tk.BooleanVar(value=False)
        self.var_bind_anchor = tk.StringVar(value="(固定坐标)")

        frow1 = ttk.Frame(self.sec_hero.body)
        frow1.pack(fill="x", pady=(3, 1))
        ttk.Checkbutton(frow1, text="后台扫火", variable=self.var_auto_fire, command=self._update_fire_cfg).pack(side="left", padx=2)
        ttk.Checkbutton(frow1, text="🔥等火", variable=self.var_wait_fire, command=self._update_fire_cfg).pack(side="left", padx=3)
        ttk.Checkbutton(frow1, text="🧠验亮防重", variable=self.var_verify_placed, command=self._update_fire_cfg).pack(side="left", padx=3)
        ttk.Checkbutton(frow1, text="🔁三层补阵", variable=self.var_loop_place, command=self._update_fire_cfg).pack(side="left", padx=3)

        # 内嵌移动板块折叠子区
        self.sec_moving_tiles = self._make_section(
            self.sec_hero.body,
            "🛸 移动板块追踪（浮空岛 / 星际专用）",
            expanded=False,
            summary="未启用",
            pady=(3, 0),
        )
        mrow1 = ttk.Frame(self.sec_moving_tiles.body)
        mrow1.pack(fill="x", pady=1)
        ttk.Checkbutton(mrow1, text="延后队列防漏", variable=self.var_moving_tiles, command=self._update_fire_cfg).pack(side="left", padx=2)
        ttk.Label(mrow1, text="板块:").pack(side="left", padx=(4, 1))
        self.bind_anchor_combo = ttk.Combobox(
            mrow1, textvariable=self.var_bind_anchor, values=["(固定坐标)"], width=12, state="readonly"
        )
        self.bind_anchor_combo.pack(side="left", padx=1)
        ttk.Button(mrow1, text="🔗绑选中步", width=9, command=self._bind_selected_place_to_anchor).pack(side="right", padx=1)

        mrow2 = ttk.Frame(self.sec_moving_tiles.body)
        mrow2.pack(fill="x", pady=1)
        ttk.Button(mrow2, text="➕框锚点", width=8, command=lambda: self._switch_pick_mode("add_moving_anchor")).pack(side="left", padx=1)
        ttk.Button(mrow2, text="📐框轨道", width=8, command=lambda: self._switch_pick_mode("set_anchor_corridor")).pack(side="left", padx=1)
        ttk.Button(mrow2, text="🗑删板块", width=7, command=self._delete_selected_anchor).pack(side="left", padx=1)
        ttk.Button(mrow2, text="⚡测追踪", width=7, command=self._test_track_selected_anchor).pack(side="right", padx=1)

        # 折叠框 E：进图开战、识别模板与结算收尾
        self.sec_enter_finish = self._make_section(
            tab,
            "🚀 进图开战、识别模板与结算收尾",
            expanded=False,
            summary="选卡开战 / 模板 / 翻牌收尾",
            expand_when_open=True,
            pady=(2, 1),
        )
        ef_body = self.sec_enter_finish.body
        # 模板状态条
        tpl_bar = ttk.Frame(ef_body)
        tpl_bar.pack(fill="x", pady=1)
        self.lbl_templates = ttk.Label(tpl_bar, text="", foreground="blue")
        self.lbl_templates.pack(side="left")
        ttk.Button(tpl_bar, text="清专属", width=6, command=self._clear_profile_templates).pack(side="right", padx=1)
        self._refresh_template_status()

        self.var_continue_resets = tk.BooleanVar(value=self.config.get("continue_resets_battle", False))
        ttk.Checkbutton(
            ef_body,
            text="点【继续战斗】后视为新一局重摆(深渊等连战图别勾！)",
            variable=self.var_continue_resets,
            command=self._update_fire_cfg,
        ).pack(anchor="w", pady=1)

        # 进图开战步骤
        ent_hdr = ttk.Frame(ef_body)
        ent_hdr.pack(fill="x", pady=(2, 0))
        ttk.Label(ent_hdr, text="📌 房间选卡开战步骤:", font=("Microsoft YaHei", 8, "bold")).pack(side="left")
        ttk.Button(ent_hdr, text="🚀测开战", width=7, command=self._test_run_enter).pack(side="right", padx=1)
        ttk.Button(ent_hdr, text="🗑删", width=4, command=self._del_enter_step).pack(side="right", padx=1)
        ttk.Button(ent_hdr, text="➕加进图", width=8, command=lambda: self._switch_pick_mode("add_enter")).pack(side="right", padx=1)

        self.tree_enter = ttk.Treeview(ef_body, columns=("name", "x", "y", "delay"), show="headings", height=3)
        for col, title, w in [("name", "开战步骤", 145), ("x", "X", 50), ("y", "Y", 50), ("delay", "等(s)", 46)]:
            self.tree_enter.heading(col, text=title)
            self.tree_enter.column(col, width=w, anchor="center")
        self.tree_enter.pack(fill="both", expand=True, pady=1)

        # 结束收尾步骤
        fin_hdr = ttk.Frame(ef_body)
        fin_hdr.pack(fill="x", pady=(3, 0))
        ttk.Label(fin_hdr, text="🏁 结算翻牌收尾步骤(全关通用):", font=("Microsoft YaHei", 8, "bold")).pack(side="left")
        ttk.Button(fin_hdr, text="⚡测收尾", width=7, command=self._test_run_finish).pack(side="right", padx=1)
        ttk.Button(fin_hdr, text="🗑删", width=4, command=self._del_finish_step).pack(side="right", padx=1)
        ttk.Button(fin_hdr, text="⏱改等", width=5, command=self._edit_finish_delay).pack(side="right", padx=1)
        ttk.Button(fin_hdr, text="➕加收尾", width=8, command=lambda: self._switch_pick_mode("add_finish")).pack(side="right", padx=1)

        self.tree_finish = ttk.Treeview(ef_body, columns=("name", "x", "y", "delay"), show="headings", height=3)
        for col, title, w in [("name", "收尾步骤", 130), ("x", "X", 50), ("y", "Y", 50), ("delay", "等(s)", 46)]:
            self.tree_finish.heading(col, text=title)
            self.tree_finish.column(col, width=w, anchor="center")
        self.tree_finish.pack(fill="both", expand=True, pady=1)
        self._reload_finish_tree()

    # ---- Zone 2: 账号管理区（多账号管理 + 独立浏览器启动 + 自动登录 + 掉线自动重启重登） ----
    def _build_tab_accounts(self):
        tab = ttk.Frame(self.notebook, padding=5)
        self.tab_accounts = tab
        self.notebook.add(tab, text="2.账号管理")

        detected = detect_ffbrowser_exe(self.config.get("ffbrowser_path", ""))
        if detected and not self.config.get("ffbrowser_path"):
            self.config["ffbrowser_path"] = detected

        # 折叠框 1：多账号列表、浏览器启动与一键登录（默认展开占主空间）
        self.sec_accounts = self._make_section(
            tab,
            "👥 账号管理、独立浏览器启动与后台自动登录",
            expanded=True,
            summary="",
            expand_when_open=True,
            pady=(1, 2),
        )
        abar2 = ttk.Frame(self.sec_accounts.body)
        abar2.pack(side="bottom", fill="x", pady=2)
        ttk.Button(abar2, text="🚀启动FFBrowser", command=self._launch_selected_account_browser).pack(side="left", padx=2)
        ttk.Button(abar2, text="👁看此号", width=7, command=self._view_selected_account_window).pack(side="left", padx=1)
        ttk.Button(abar2, text="🔑自动登录", width=9, command=self._run_selected_account_login).pack(side="left", padx=1)
        ttk.Button(abar2, text="🔄重开重登", width=9, command=self._manual_reopen_selected_account).pack(side="left", padx=1)

        abar1 = ttk.Frame(self.sec_accounts.body)
        abar1.pack(side="bottom", fill="x", pady=2)
        ttk.Button(abar1, text="➕加号", width=6, command=self._add_account).pack(side="left", padx=1)
        ttk.Button(abar1, text="✏改", width=4, command=self._edit_account).pack(side="left", padx=1)
        ttk.Button(abar1, text="🗑删", width=4, command=self._delete_account).pack(side="left", padx=1)
        ttk.Button(abar1, text="👑切角色", width=8, command=self._cycle_account_role).pack(side="left", padx=2)
        ttk.Button(abar1, text="☑选联刷", width=8, command=self._toggle_account_team_enabled).pack(side="left", padx=1)
        ttk.Button(abar1, text="📋跨号复制", width=9, command=self._copy_deck_from_other_account).pack(side="right", padx=1)

        self.tree_accounts = ttk.Treeview(
            self.sec_accounts.body,
            columns=("name", "user", "role", "team", "pwd"),
            show="headings",
            height=7,
        )
        for col, title, w in [
            ("name", "账号备注", 74),
            ("user", "7k7k账号", 95),
            ("role", "组队角色", 62),
            ("team", "联刷", 42),
            ("pwd", "密码", 58),
        ]:
            self.tree_accounts.heading(col, text=title)
            self.tree_accounts.column(col, width=w, anchor="center")
        self.tree_accounts.pack(fill="both", expand=True, pady=2)
        self.tree_accounts.bind("<<TreeviewSelect>>", self._on_account_select)
        self.tree_accounts.bind("<Double-1>", lambda _: self._view_selected_account_window())

        # 折叠框 2：自动登录点位与掉线重登设置（默认展开或折叠，底部固定）
        self.sec_login_pts = self._make_section(
            tab,
            "🔑 自动登录点位与掉线自动重登",
            expanded=False,
            summary="点击展开录点",
            pack_side="bottom",
            pady=(2, 1),
        )
        self.lbl_login_pts = ttk.Label(self.sec_login_pts.body, text="", font=("Microsoft YaHei", 8))
        self.lbl_login_pts.pack(anchor="w", pady=1)

        prow1 = ttk.Frame(self.sec_login_pts.body)
        prow1.pack(fill="x", pady=1)
        ttk.Button(prow1, text="📍弹登录", width=7, command=lambda: self._switch_pick_mode("pick_login_open")).pack(side="left", padx=1)
        ttk.Button(prow1, text="📍切登录", width=7, command=lambda: self._switch_pick_mode("pick_login_tab")).pack(side="left", padx=1)
        ttk.Button(prow1, text="📍账号框", width=7, command=lambda: self._switch_pick_mode("pick_login_user")).pack(side="left", padx=1)
        ttk.Button(prow1, text="📍密码框", width=7, command=lambda: self._switch_pick_mode("pick_login_pass")).pack(side="left", padx=1)
        ttk.Button(prow1, text="📍登录钮", width=7, command=lambda: self._switch_pick_mode("pick_login_submit")).pack(side="left", padx=1)
        ttk.Button(prow1, text="➕进服", width=6, command=lambda: self._switch_pick_mode("add_login_after")).pack(side="left", padx=1)
        ttk.Button(prow1, text="🗑清", width=3, command=self._clear_login_after_clicks).pack(side="left", padx=1)

        prow2 = ttk.Frame(self.sec_login_pts.body)
        prow2.pack(fill="x", pady=1)
        self.var_auto_reopen_disconnect = tk.BooleanVar(
            value=bool(self.config.get("auto_reopen_on_disconnect", True))
        )
        ttk.Checkbutton(
            prow2,
            text="🔌 掉线(异地登录/断开连接)自动关网页重启→重登→回关",
            variable=self.var_auto_reopen_disconnect,
            command=self._save_auto_login_flag,
        ).pack(side="left", padx=2)

        prow3 = ttk.Frame(self.sec_login_pts.body)
        prow3.pack(fill="x", pady=1)
        self.var_auto_login_bot = tk.BooleanVar(value=bool(self.config.get("auto_login_on_bot", False)))
        ttk.Checkbutton(
            prow3,
            text="挂机识别到【登录页】模板(stage_login.png)自动填账号重登",
            variable=self.var_auto_login_bot,
            command=self._save_auto_login_flag,
        ).pack(side="left", padx=2)

        self._reload_accounts_tree()
        self._refresh_login_pts_label()

    # ---- Zone 3: 计划刷关 / 直接刷关区（直接启动 + 多套命名刷关计划 + 双人同步不同卡组 + 分类关卡库） ----
    def _build_tab_stage_plan(self):
        tab = ttk.Frame(self.notebook, padding=5)
        self.tab_stage_plan = tab
        self.notebook.add(tab, text="3.刷关计划")

        # 顶部常驻：直接刷关与双人组队启停区
        run_card = ttk.LabelFrame(tab, text="▶ 直接刷关 / 双人同步联刷控制", padding=5)
        run_card.pack(fill="x", pady=(1, 3))

        rrow1 = ttk.Frame(run_card)
        rrow1.pack(fill="x", pady=1)
        self.btn_start = tk.Button(
            rrow1,
            text="▶ 启动后台自动闯关 (F11)",
            bg="#28a745",
            fg="white",
            font=("Microsoft YaHei", 10, "bold"),
            relief="flat",
            bd=0,
            padx=12,
            pady=4,
            cursor="hand2",
            command=self.toggle_bot,
        )
        self.btn_start.pack(side="left", padx=2)
        self.btn_team_start = tk.Button(
            rrow1,
            text="🤝 双人组队联刷",
            bg="#2563eb",
            fg="white",
            font=("Microsoft YaHei", 10, "bold"),
            relief="flat",
            bd=0,
            padx=10,
            pady=4,
            cursor="hand2",
            command=self.toggle_team_bot,
        )
        self.btn_team_start.pack(side="left", padx=4)
        self.lbl_clear_count = ttk.Label(
            rrow1, text="🏆 已刷: 0 次", foreground="#1565c0", font=("Microsoft YaHei", 9, "bold")
        )
        self.lbl_clear_count.pack(side="left", padx=4)
        ttk.Button(rrow1, text="清零", width=4, command=self._reset_clear_count).pack(side="right", padx=1)

        rrow2 = ttk.Frame(run_card)
        rrow2.pack(fill="x", pady=(3, 1))
        ttk.Label(rrow2, text="🗺直接选关:", font=("Microsoft YaHei", 9)).pack(side="left", padx=(2, 2))
        self.quick_stage_combo = ttk.Combobox(
            rrow2, textvariable=self.var_quick_stage, width=16, state="readonly"
        )
        self.quick_stage_combo.pack(side="left", padx=2, fill="x", expand=True)
        self.quick_stage_combo.bind("<<ComboboxSelected>>", self._on_quick_stage_select)

        ttk.Label(rrow2, text="目标次数:", font=("Microsoft YaHei", 9)).pack(side="left", padx=(6, 1))
        self.var_target_clears = tk.StringVar(value="0")
        self.spn_target_clears = ttk.Spinbox(
            rrow2, from_=0, to=9999, width=4, textvariable=self.var_target_clears,
            command=self._on_target_clears_change,
        )
        self.spn_target_clears.pack(side="left", padx=1)
        self.spn_target_clears.bind("<Return>", lambda _: self._on_target_clears_change())
        self.spn_target_clears.bind("<FocusOut>", lambda _: self._on_target_clears_change())
        self.spn_target_clears.bind("<KeyRelease>", lambda _: self._on_target_clears_change(silent_invalid=True))
        ttk.Label(rrow2, text="(0无限)", foreground="#777777", font=("Microsoft YaHei", 8)).pack(side="left", padx=(1, 2))

        # 折叠框 1：多套命名刷关计划队列（支持创建不同计划 + 双人同步各自指定不同卡组）
        self.sec_stage_plan = self._make_section(
            tab,
            "🎯 计划刷关队列（可建多套计划 / 双人可用不同卡组）",
            expanded=True,
            summary="未启用队列",
            expand_when_open=True,
            pady=(2, 2),
        )
        plan_sel_bar = ttk.Frame(self.sec_stage_plan.body)
        plan_sel_bar.pack(fill="x", pady=1)
        ttk.Label(plan_sel_bar, text="当前计划:").pack(side="left", padx=2)
        self.plan_name_combo = ttk.Combobox(
            plan_sel_bar, textvariable=self.var_active_plan_name, width=13, state="readonly"
        )
        self.plan_name_combo.pack(side="left", padx=2)
        self.plan_name_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_plan_name_select())
        ttk.Button(plan_sel_bar, text="➕新计划", width=7, command=self._create_named_stage_plan).pack(side="left", padx=1)
        ttk.Button(plan_sel_bar, text="✏改名", width=5, command=self._rename_named_stage_plan).pack(side="left", padx=1)
        ttk.Button(plan_sel_bar, text="🗑删", width=4, command=self._delete_named_stage_plan).pack(side="left", padx=1)

        prow_top = ttk.Frame(self.sec_stage_plan.body)
        prow_top.pack(fill="x", pady=1)
        ttk.Checkbutton(
            prow_top,
            text="启用当前计划自动换关",
            variable=self.var_stage_plan_enabled,
            command=self._on_toggle_stage_plan_enabled,
        ).pack(side="left", padx=2)
        ttk.Checkbutton(
            prow_top,
            text="🤝双人队员跟随房主换关",
            variable=self.var_team_follow_plan,
            command=self._on_toggle_team_follow_plan,
        ).pack(side="left", padx=6)

        pbar = ttk.Frame(self.sec_stage_plan.body)
        pbar.pack(side="bottom", fill="x", pady=2)
        ttk.Button(pbar, text="➕加关卡", width=8, command=self._add_stage_plan_item).pack(side="left", padx=1)
        ttk.Button(pbar, text="✏改次数/卡组", width=11, command=self._edit_stage_plan_item).pack(side="left", padx=1)
        ttk.Button(pbar, text="⬆", width=3, command=lambda: self._move_stage_plan_item(-1)).pack(side="left", padx=1)
        ttk.Button(pbar, text="⬇", width=3, command=lambda: self._move_stage_plan_item(1)).pack(side="left", padx=1)
        ttk.Button(pbar, text="⏯开关", width=5, command=self._toggle_stage_plan_item).pack(side="left", padx=1)
        ttk.Button(pbar, text="🗑删", width=4, command=self._delete_stage_plan_item).pack(side="left", padx=1)
        ttk.Button(pbar, text="🔄清进度", width=7, command=self._reset_stage_plan_progress).pack(side="right", padx=1)

        self.tree_stage_plan = ttk.Treeview(
            self.sec_stage_plan.body,
            columns=("idx", "stage", "deck", "mdeck", "progress", "state"),
            show="headings",
            height=5,
        )
        for col, title, w in [
            ("idx", "序", 26),
            ("stage", "分类 / 关卡名", 118),
            ("deck", "房主/单刷卡组", 74),
            ("mdeck", "队员卡组", 68),
            ("progress", "进度", 54),
            ("state", "状态", 48),
        ]:
            self.tree_stage_plan.heading(col, text=title)
            self.tree_stage_plan.column(col, width=w, anchor="center")
        self.tree_stage_plan.pack(fill="both", expand=True, pady=2)
        self.tree_stage_plan.bind("<Double-1>", lambda _e: self._edit_stage_plan_item())

        # 折叠框 2：按名字分类的关卡库（默认折叠，点开可增删分类/关卡或加入计划）
        self.sec_stage_catalog = self._make_section(
            tab,
            "📂 关卡分类库（按岛屿/副本分类，内置 79 关）",
            expanded=False,
            summary="9 分类 / 79 关卡",
            expand_when_open=True,
            pady=(2, 2),
        )
        cat_bar = ttk.Frame(self.sec_stage_catalog.body)
        cat_bar.pack(fill="x", pady=1)
        ttk.Label(cat_bar, text="分类:").pack(side="left", padx=2)
        self.stage_cat_combo = ttk.Combobox(
            cat_bar, textvariable=self.var_stage_cat_filter, width=11, state="readonly"
        )
        self.stage_cat_combo.pack(side="left", padx=2)
        self.stage_cat_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_stage_cat_filter_change())
        ttk.Button(cat_bar, text="➕新类", width=6, command=self._add_stage_category).pack(side="left", padx=1)
        ttk.Button(cat_bar, text="✏改类", width=5, command=self._rename_stage_category).pack(side="left", padx=1)
        ttk.Button(cat_bar, text="🗑删类", width=5, command=self._delete_stage_category).pack(side="left", padx=1)
        ttk.Button(cat_bar, text="📥内置全关", width=9, command=self._import_builtin_stage_catalog).pack(side="right", padx=1)

        sbar = ttk.Frame(self.sec_stage_catalog.body)
        sbar.pack(side="bottom", fill="x", pady=2)
        ttk.Button(sbar, text="➕加关", width=6, command=self._add_stage_entry).pack(side="left", padx=1)
        ttk.Button(sbar, text="✏改关", width=5, command=self._edit_stage_entry).pack(side="left", padx=1)
        ttk.Button(sbar, text="🗑删关", width=5, command=self._delete_stage_entry).pack(side="left", padx=1)
        ttk.Button(sbar, text="➡加进计划", width=9, command=self._quick_add_selected_stage_to_plan).pack(side="left", padx=2)
        ttk.Button(sbar, text="🧭编路线", width=7, command=self._open_nav_editor_for_selected).pack(side="left", padx=1)
        ttk.Button(sbar, text="🧪测进关", width=7, command=self._test_navigate_selected_stage).pack(side="right", padx=1)

        self.tree_stages = ttk.Treeview(
            self.sec_stage_catalog.body,
            columns=("cat", "name", "deck", "nav"),
            show="headings",
            height=4,
        )
        for col, title, w in [
            ("cat", "分类", 68),
            ("name", "关卡名", 104),
            ("deck", "默认卡组", 76),
            ("nav", "导航路线", 102),
        ]:
            self.tree_stages.heading(col, text=title)
            self.tree_stages.column(col, width=w, anchor="center")
        self.tree_stages.pack(fill="both", expand=True, pady=2)
        self.tree_stages.bind("<<TreeviewSelect>>", lambda _e: self._reload_nav_steps_tree())
        self.tree_stages.bind("<Double-1>", lambda _e: self._open_nav_editor_for_selected())

        # 折叠框 3：进关 / 退房 / 组队入房 导航步骤录制
        self.sec_stage_nav = self._make_section(
            tab,
            "🧭 自动找关 / 退房 / 组队入房 路线录制",
            expanded=False,
            summary="支持坐标 / 识图 / 中文识字(OCR)",
            expand_when_open=True,
            pady=(2, 1),
        )
        nrow1 = ttk.Frame(self.sec_stage_nav.body)
        nrow1.pack(fill="x", pady=1)
        ttk.Label(nrow1, text="路线:").pack(side="left", padx=2)
        self._nav_scope_labels = [
            ("stage_enter", "🚪 选中关卡进房(单刷/默认)"),
            ("cat_enter", "📂 所属分类进岛(同分类共享)"),
            ("stage_host", "👑 选中关卡房主建房(可选)"),
            ("stage_member", "🙋 选中关卡队员入房(可选)"),
            ("global_member", "🤝 全局队员跟随入房(共用)"),
            ("global_exit", "🔙 全局退房回地图(换关共用)"),
        ]
        self.nav_scope_combo = ttk.Combobox(
            nrow1,
            values=[lbl for _, lbl in self._nav_scope_labels],
            width=26,
            state="readonly",
        )
        self.nav_scope_combo.current(0)
        self.nav_scope_combo.pack(side="left", padx=2, fill="x", expand=True)
        self.nav_scope_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_nav_scope_change())
        ttk.Button(nrow1, text="🧪测路线", width=7, command=self._test_current_nav_route).pack(side="right", padx=1)

        nbar = ttk.Frame(self.sec_stage_nav.body)
        nbar.pack(side="bottom", fill="x", pady=2)
        ttk.Button(nbar, text="📍录坐标", width=7, command=lambda: self._switch_pick_mode("add_nav_click")).pack(side="left", padx=1)
        ttk.Button(nbar, text="🖼框找图", width=7, command=lambda: self._switch_pick_mode("add_nav_template")).pack(side="left", padx=1)
        ttk.Button(nbar, text="🔤识字找关", width=9, command=self._add_nav_ocr_step).pack(side="left", padx=1)
        ttk.Button(nbar, text="⏱改等", width=5, command=self._edit_nav_step_delay).pack(side="left", padx=1)
        ttk.Button(nbar, text="⬆", width=3, command=lambda: self._move_nav_step(-1)).pack(side="left", padx=1)
        ttk.Button(nbar, text="⬇", width=3, command=lambda: self._move_nav_step(1)).pack(side="left", padx=1)
        ttk.Button(nbar, text="🗑删", width=4, command=self._delete_nav_step).pack(side="left", padx=1)

        self.tree_nav_steps = ttk.Treeview(
            self.sec_stage_nav.body,
            columns=("idx", "type", "name", "target", "delay"),
            show="headings",
            height=4,
        )
        for col, title, w in [
            ("idx", "序", 26),
            ("type", "方式", 52),
            ("name", "步骤说明", 110),
            ("target", "坐标 / 模板 / 文字", 120),
            ("delay", "等(s)", 44),
        ]:
            self.tree_nav_steps.heading(col, text=title)
            self.tree_nav_steps.column(col, width=w, anchor="center")
        self.tree_nav_steps.pack(fill="both", expand=True, pady=2)

    # ---- Zone 4: 独立【⚙ 系统设置】统一配置弹窗 ----
    def _open_settings_dialog(self):
        if self._widget_alive(getattr(self, "_settings_win", None)):
            self._settings_win.lift()
            self._settings_win.focus_force()
            return
        th = self._cur_theme()
        win = tk.Toplevel(self.root)
        self._settings_win = win
        win.title(f"⚙ 系统设置 - 刷关模拟器 {APP_VERSION}")
        win.geometry("560x520")
        win.resizable(True, True)
        win.configure(bg=th["card"])
        apply_win11_titlebar(win, th)
        win.transient(self.root)

        outer = ttk.Frame(win, padding=12)
        outer.pack(fill="both", expand=True)

        # 1. 外观主题配色
        f_theme = ttk.LabelFrame(outer, text="🎨 界面外观与主题配色", padding=8)
        f_theme.pack(fill="x", pady=4)
        t_row = ttk.Frame(f_theme)
        t_row.pack(fill="x")
        var_th = tk.StringVar(value=self.ui_theme_key)
        for k, td in UI_THEMES.items():
            ttk.Radiobutton(
                t_row,
                text=td["label"],
                value=k,
                variable=var_th,
                command=lambda kk=k: self._apply_ui_theme(kk, save=True),
            ).pack(side="left", padx=8)
        self.btn_theme = ttk.Button(t_row, text=f"🎨{th['label']}", width=10, command=lambda: (self._cycle_ui_theme(), var_th.set(self.ui_theme_key)))
        self.btn_theme.pack(side="right", padx=2)

        # 2. 画面预览与显示
        f_view = ttk.LabelFrame(outer, text="🖼 画面预览、显示全图与坐标标记", padding=8)
        f_view.pack(fill="x", pady=4)
        vr1 = ttk.Frame(f_view)
        vr1.pack(fill="x", pady=2)
        ttk.Checkbutton(vr1, text="开启实时画面预览", variable=self.var_live_preview).pack(side="left", padx=4)
        ttk.Label(vr1, text="帧率:").pack(side="left", padx=(10, 2))
        self.fps_combo = ttk.Combobox(
            vr1, textvariable=self.var_target_fps, values=["15 FPS", "30 FPS", "60 FPS"], width=8, state="readonly"
        )
        self.fps_combo.pack(side="left", padx=2)
        ttk.Checkbutton(
            vr1, text="显示落点与坐标标记", variable=self.var_show_markers, command=self._redraw_canvas_overlays
        ).pack(side="left", padx=10)

        vr2 = ttk.Frame(f_view)
        vr2.pack(fill="x", pady=3)
        self.btn_crop_view = ttk.Button(vr2, text="✂去白边", width=11, command=self._toggle_preview_crop)
        self.btn_crop_view.pack(side="left", padx=4)
        self._update_crop_btn_label()
        ttk.Button(vr2, text="📷保存当前截图", width=13, command=self.save_snapshot_for_ai).pack(side="left", padx=4)
        ttk.Button(vr2, text="🔍自动寻火苗区", width=13, command=self._manual_auto_locate_fire_roi).pack(side="left", padx=4)
        ttk.Button(vr2, text="🎯校准火苗数字", width=13, command=self._open_fire_calibrate_dialog).pack(side="left", padx=4)

        # 3. 隐身穿透与全局快捷键
        f_st = ttk.LabelFrame(outer, text="👻 隐身穿透与全局快捷键", padding=8)
        f_st.pack(fill="x", pady=4)
        sr1 = ttk.Frame(f_st)
        sr1.pack(fill="x", pady=2)
        bg_st = th["stealth_on_bg"] if self._stealth_active else th["stealth_bg"]
        txt_st = "👁恢复显示(F10)" if self._stealth_active else "👻隐身穿透(F10)"
        self.btn_stealth = tk.Button(
            sr1,
            text=txt_st,
            bg=bg_st,
            fg="#ffffff",
            activebackground=bg_st,
            activeforeground="#ffffff",
            font=("Microsoft YaHei", 9, "bold"),
            relief="flat",
            bd=0,
            padx=12,
            pady=4,
            cursor="hand2",
            command=self.toggle_stealth,
        )
        self.btn_stealth.pack(side="left", padx=4)
        ttk.Label(sr1, text="快捷键：F8 = 锁定游戏窗口  |  F10 = 隐身穿透/恢复  |  F11 = 启动/暂停挂机").pack(side="left", padx=8)

        # 4. 浏览器路径、网址与数据目录
        f_br = ttk.LabelFrame(outer, text="🌐 独立 Flash 浏览器与数据目录", padding=8)
        f_br.pack(fill="x", pady=4)
        detected = detect_ffbrowser_exe(self.config.get("ffbrowser_path", ""))
        br1 = ttk.Frame(f_br)
        br1.pack(fill="x", pady=2)
        self.lbl_ff_path = ttk.Label(
            br1,
            text=f"浏览器: {os.path.basename(detected) if detected else '未找到FFBrowser'}",
            font=("Microsoft YaHei", 9, "bold"),
        )
        self.lbl_ff_path.pack(side="left", padx=4)
        ttk.Button(br1, text="📂打开数据目录", width=13, command=lambda: os.startfile(DATA_DIR)).pack(side="right", padx=2)
        ttk.Button(br1, text="📥继承旧版数据", width=13, command=self._import_legacy_version_data).pack(side="right", padx=2)
        ttk.Button(br1, text="📂选择浏览器", width=11, command=self._choose_ffbrowser_path).pack(side="right", padx=2)

        br2 = ttk.Frame(f_br)
        br2.pack(fill="x", pady=2)
        ttk.Label(br2, text="登录网址:").pack(side="left", padx=4)
        self.ent_login_url = ttk.Entry(br2, textvariable=self.var_login_url)
        self.ent_login_url.pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(br2, text="保存网址", width=9, command=self._save_login_url).pack(side="left", padx=2)

        # 5. 版本与在线检查更新
        f_upd = ttk.LabelFrame(outer, text="🔄 版本信息与在线更新", padding=8)
        f_upd.pack(fill="x", pady=4)
        ur1 = ttk.Frame(f_upd)
        ur1.pack(fill="x", pady=2)
        ttk.Label(ur1, text=f"当前版本：刷关模拟器 v{APP_VERSION} (Flash)", font=("Microsoft YaHei", 9, "bold")).pack(side="left", padx=4)
        upd_txt = f"🆕v{self._update_badge_ver}" if self._update_badge_ver else "🔄检查更新"
        self.btn_update = ttk.Button(ur1, text=upd_txt, width=12, command=lambda: self.check_for_updates(manual=True))
        self.btn_update.pack(side="right", padx=4)

        ttk.Button(outer, text="关闭设置", width=12, command=win.destroy).pack(pady=(8, 0))

    def _clear_log_box(self):
        if self._widget_alive(getattr(self, "txt_log", None)):
            self.txt_log.delete("1.0", "end")

    def _open_log_file(self):
        try:
            if not os.path.exists(LOG_FILE):
                with open(LOG_FILE, "a", encoding="utf-8"):
                    pass
            os.startfile(LOG_FILE)
        except Exception as e:
            self.log(f"⚠ 无法打开日志文件: {e}")

    def log(self, msg: str):
        ts = time.strftime("%H:%M:%S")
        line = f"[{ts}] {msg}\n"
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(line)
        except Exception:
            pass
        if "🏆" in msg:
            tag = "trophy"
        elif "✅" in msg or "🎉" in msg:
            tag = "ok"
        elif "🔥" in msg:
            tag = "fire"
        elif "⚠" in msg or "失败" in msg or "异常" in msg:
            tag = "warn"
        elif any(k in msg for k in ("🚀", "⏹", "👻", "👁", "🎨")):
            tag = "info"
        else:
            tag = "normal"

        def _append():
            self.txt_log.insert("end", f"[{ts}] ", "ts")
            self.txt_log.insert("end", f"{msg}\n", tag)
            self.txt_log.see("end")

        self.root.after(0, _append)

    def _switch_pick_mode(self, mode: str):
        self.click_pick_mode.set(mode)
        mode_labels = {
            "test_click": "🖱测试点击",
            "set_hero": "🧑设角色位",
            "add_card": "🃏录入新卡",
            "update_card_xy": "🔄改卡坐标",
            "add_place": f"🟢加放卡({self.var_selected_card.get() or '请先选卡'})",
            "update_place_xy": "🔵改选中落点",
            "add_enter": "📌加进图步",
            "add_finish": "🏁加收尾步",
            "add_nav_click": "🧭录导航点击",
            "add_nav_template": "🖼右键框选导航图标",
            "add_moving_anchor": "🛸右键框选板块锚点",
            "set_anchor_corridor": "📐右键框选活动轨道",
            "pick_login_open": "📍弹登录钮",
            "pick_login_tab": "📍切登录标签",
            "pick_login_user": "📍账号输入框",
            "pick_login_pass": "📍密码输入框",
            "pick_login_submit": "📍登录按钮",
            "add_login_after": "➕进服点击",
        }
        if hasattr(self, "var_pick_mode_disp"):
            self.var_pick_mode_disp.set(f"当前模式：{mode_labels.get(mode, mode)}")
        hints = {
            "set_hero": "已切换为【设定开局角色放置点】模式：请直接左键点击左侧实时游戏画面中要放人物的格子！",
            "add_card": "已切换为【录入新卡片】模式：请直接左键点击左侧实时画面顶部的一张卡片槽！",
            "update_card_xy": "已切换为【更新卡片坐标】模式：请左键点击左侧画面中该卡的新卡槽位置！",
            "add_place": f"已切换为【放置卡片】模式：当前选中【{self.var_selected_card.get()}】，请左键点击左侧游戏场地添加落点！",
            "update_place_xy": "已切换为【修改放卡新位置】模式：请左键点击左侧游戏场地的新格子位置！",
            "add_enter": "已切换为【添加选卡/进图步骤】模式：请左键点击左侧画面按钮！",
            "add_finish": "已切换为【添加结束收尾步骤】模式：请左键点击左侧画面翻牌/确定位置！",
            "add_nav_click": "已切换为【录制关卡导航点击】模式：请左键点击左侧画面中要点击的大地图/岛屿/关卡/按钮位置！",
            "add_nav_template": "已切换为【框选关卡导航图标】模式：请在左侧画面中【右键拖拽】框选岛屿或关卡图标！",
            "add_moving_anchor": "已切换为【框选移动板块锚点】模式：请在左侧画面【右键拖拽】框选该移动板块上不会被卡片盖住的边角/特征！",
            "set_anchor_corridor": "已切换为【框选移动板块活动轨道】模式：请在左侧画面【右键拖拽】框选该板块会移动经过的整条轨道区域（隔离同款板块）！",
            "pick_login_open": "已切换为【设定弹出登录框按钮(可选)】：请左键点击网页左上角【登录】或中间【PLAY】按钮！",
            "pick_login_tab": "已切换为【设定切回账号登录标签(防误进注册页)】：请左键点击弹窗里的【登录/账号登录】切换标签！",
            "pick_login_user": "已切换为【设定7k7k账号输入框】：请直接左键点击左侧登录画面中的【账号输入框】！",
            "pick_login_pass": "已切换为【设定7k7k密码输入框】：请直接左键点击左侧登录画面中的【密码输入框】！",
            "pick_login_submit": "已切换为【设定7k7k登录按钮】：请直接左键点击左侧登录画面中的【登录按钮】！",
            "add_login_after": "已切换为【添加登录后进服点】：请左键点击登录成功后需要点击的【进入游戏/区服】位置！",
        }
        if mode in hints:
            self.log(hints[mode])

    # ==================== 独立关卡方案增删改 / 复制 / 导出 / 导入（按当前账号隔离） ====================
    def _refresh_deck_ui(self):
        decks, owner, _ = self._get_active_decks_store()
        names = list(decks.keys())
        self.deck_combo["values"] = names
        cur = self.var_active_deck.get()
        if cur not in decks and names:
            saved = owner.get("active_deck", "")
            self.var_active_deck.set(saved if saved in decks else names[0])
        owner["active_deck"] = self.var_active_deck.get()
        self._reload_hero_ui()
        self._reload_options_ui()
        self._reload_cards_tree()
        self._reload_quick_card_buttons()
        self._reload_place_tree()
        self._reload_enter_tree()
        self._reload_finish_tree()
        self._refresh_template_status()
        self._redraw_canvas_overlays()

    def _reload_options_ui(self):
        opts = self.get_cur_options()
        self.var_auto_fire.set(bool(opts.get("auto_collect_fire", False)))
        self.var_wait_fire.set(bool(opts.get("wait_for_fire", True)))
        self.var_verify_placed.set(bool(opts.get("verify_placed", True)))
        self.var_loop_place.set(bool(opts.get("loop_placements", False)))
        self.var_continue_resets.set(bool(opts.get("continue_resets_battle", False)))
        if hasattr(self, "var_moving_tiles"):
            self.var_moving_tiles.set(bool(opts.get("moving_tiles_mode", False)))
        self._refresh_moving_anchors_ui()
        if hasattr(self, "sec_fire_opts"):
            tags = []
            if opts.get("verify_placed", True):
                tags.append("验亮✓")
            if opts.get("wait_for_fire", True):
                tags.append("等火✓")
            if opts.get("loop_placements", False):
                tags.append("补阵✓")
            if opts.get("auto_collect_fire", False):
                tags.append("扫火✓")
            self.sec_fire_opts.set_summary(" ".join(tags) if tags else "全部未开")

    def _reload_hero_ui(self):
        h = self.get_cur_deck()["hero"]
        self.var_hero_en.set(bool(h.get("enabled", True)))
        self.var_hero_cont.set(bool(h.get("on_continue", True)))
        self.var_hero_start.set(bool(h.get("on_start", False)))
        xy_txt = f"({h.get('x', 960)},{h.get('y', 660)})"
        self.lbl_hero_xy.config(text=f"落点:{xy_txt}")
        if hasattr(self, "sec_hero"):
            self.sec_hero.set_summary(f"{'已启用' if h.get('enabled', True) else '未启用'} {xy_txt}")
        self.ent_hero_wait.delete(0, "end")
        self.ent_hero_wait.insert(0, str(h.get("wait_before", 3.0)))
        self.ent_hero_wait_after.delete(0, "end")
        self.ent_hero_wait_after.insert(0, str(h.get("wait_after", 4.0)))
        self.ent_hero_clicks.delete(0, "end")
        self.ent_hero_clicks.insert(0, str(h.get("clicks", 2)))

    def _save_hero_ui(self):
        h = self.get_cur_deck()["hero"]
        h["enabled"] = bool(self.var_hero_en.get())
        h["on_continue"] = bool(self.var_hero_cont.get())
        h["on_start"] = bool(self.var_hero_start.get())
        try:
            h["wait_before"] = max(0.0, float(self.ent_hero_wait.get().strip()))
        except Exception:
            pass
        try:
            h["wait_after"] = max(0.0, float(self.ent_hero_wait_after.get().strip()))
        except Exception:
            pass
        try:
            h["clicks"] = max(1, int(self.ent_hero_clicks.get().strip()))
        except Exception:
            pass
        if hasattr(self, "sec_hero"):
            self.sec_hero.set_summary(f"{'已启用' if h.get('enabled', True) else '未启用'} ({h.get('x', 960)},{h.get('y', 660)})")
        self._redraw_canvas_overlays()
        self.save_config(silent=True)

    def _test_place_hero(self):
        threading.Thread(target=self._exec_place_hero, kwargs={"wait": False, "wait_after": False}, daemon=True).start()

    def _create_deck(self):
        decks, _, acc_lbl = self._get_active_decks_store()
        scope = f"（归属账号：{acc_lbl}）" if acc_lbl else ""
        name = simpledialog.askstring("新建独立关卡方案", f"请输入新关卡方案名称{scope}（如：城堡、海盗船、魔塔）：")
        if not name:
            return
        name = name.strip()
        if name in decks:
            messagebox.showwarning("提示", "该账号下已存在同名方案！")
            return
        decks[name] = _make_blank_deck()
        self.var_active_deck.set(name)
        self._refresh_deck_ui()
        self.save_config()

        self.log(f"✅ 已新建独立关卡方案【{name}】{scope}")

    def _clone_deck(self):
        decks, _, acc_lbl = self._get_active_decks_store()
        src_name = self.var_active_deck.get()
        new_name = simpledialog.askstring(
            "复制当前关卡方案",
            f"将【{src_name}】的卡组、布阵、开关与专属模板完整复制为新方案：",
            initialvalue=f"{src_name}_副本",
        )
        if not new_name:
            return
        new_name = new_name.strip()
        if new_name in decks:
            messagebox.showwarning("提示", "目标名称已存在！")
            return
        decks[new_name] = copy.deepcopy(self.get_cur_deck())
        # 同步复制专属模板目录
        src_tpl = os.path.join(PROFILE_TPL_ROOT, _safe_profile_dirname(src_name))
        dst_tpl = os.path.join(PROFILE_TPL_ROOT, _safe_profile_dirname(new_name))
        if os.path.isdir(src_tpl):
            os.makedirs(dst_tpl, exist_ok=True)
            for fn in os.listdir(src_tpl):
                sp = os.path.join(src_tpl, fn)
                if os.path.isfile(sp):
                    shutil.copy2(sp, os.path.join(dst_tpl, fn))
        self.var_active_deck.set(new_name)
        self._refresh_deck_ui()
        self.save_config()

        self.log(f"📑 已完整复制方案【{src_name}】->【{new_name}】")

    def _rename_deck(self):
        decks, _, _ = self._get_active_decks_store()
        old_name = self.var_active_deck.get()
        new_name = simpledialog.askstring("重命名关卡方案", "请输入新的方案名称：", initialvalue=old_name)
        if not new_name or new_name.strip() == old_name:
            return
        new_name = new_name.strip()
        if new_name in decks:
            messagebox.showwarning("提示", "目标名称已存在！")
            return
        decks[new_name] = decks.pop(old_name)
        old_tpl = os.path.join(PROFILE_TPL_ROOT, _safe_profile_dirname(old_name))
        new_tpl = os.path.join(PROFILE_TPL_ROOT, _safe_profile_dirname(new_name))
        if os.path.isdir(old_tpl) and not os.path.exists(new_tpl):
            try:
                os.rename(old_tpl, new_tpl)
            except Exception:
                pass
        self.var_active_deck.set(new_name)
        self._refresh_deck_ui()
        self.save_config()


    def _delete_deck(self):
        decks, _, _ = self._get_active_decks_store()
        if len(decks) <= 1:
            messagebox.showwarning("提示", "当前账号至少保留一套关卡方案！")
            return
        name = self.var_active_deck.get()
        if messagebox.askyesno("确认删除", f"确定删除关卡方案【{name}】及其专属配置吗？"):
            del decks[name]
            self.var_active_deck.set(next(iter(decks.keys())))
            self._refresh_deck_ui()
            self.save_config()

    def _export_deck(self):
        name = self.var_active_deck.get()
        ts = time.strftime("%Y%m%d_%H%M%S")
        default_file = f"关卡方案_{_safe_profile_dirname(name)}_{ts}.json"
        save_path = filedialog.asksaveasfilename(
            title="导出备份当前关卡方案",
            initialdir=BACKUP_DIR,
            initialfile=default_file,
            defaultextension=".json",
            filetypes=[("关卡方案配置 (*.json)", "*.json")],
        )
        if not save_path:
            return
        payload = {
            "profile_name": name,
            "deck": copy.deepcopy(self.get_cur_deck()),
            "fire_ocr_roi": self.config.get("fire_ocr_roi"),
        }
        try:
            with open(save_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            self.log(f"💾 已导出关卡方案【{name}】到 {save_path}")
            messagebox.showinfo("导出成功", f"已成功备份方案【{name}】到：\n{save_path}")
        except Exception as e:
            messagebox.showerror("导出失败", str(e))

    def _import_deck(self):
        open_path = filedialog.askopenfilename(
            title="导入关卡方案 (.json)",
            initialdir=BACKUP_DIR,
            filetypes=[("关卡方案配置 (*.json)", "*.json")],
        )
        if not open_path:
            return
        try:
            with open(open_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            if "deck" not in payload:
                messagebox.showwarning("格式提示", "所选文件不是有效的单关卡方案导出文件！")
                return
            init_name = payload.get("profile_name", "导入方案")
            name = simpledialog.askstring("导入关卡方案", "请为导入的关卡方案命名：", initialvalue=init_name)
            if not name:
                return
            name = name.strip()
            decks, _, acc_lbl = self._get_active_decks_store()
            if name in decks and not messagebox.askyesno("覆盖确认", f"方案【{name}】已存在，是否覆盖？"):
                return
            decks[name] = payload["deck"]
            if payload.get("fire_ocr_roi") and not self.config.get("fire_ocr_roi"):
                self.config["fire_ocr_roi"] = payload["fire_ocr_roi"]
            self.var_active_deck.set(name)
            self._refresh_deck_ui()
            self.save_config()
            scope = f"到账号【{acc_lbl}】" if acc_lbl else ""
            self.log(f"📂 已成功导入关卡方案【{name}】{scope}")
        except Exception as e:
            messagebox.showerror("导入失败", str(e))

    def _get_profile_to_name_map(self) -> dict:
        mp = {}
        for a in self.config.get("accounts", []):
            pk = _safe_profile_dirname(a.get("profile_dir") or a.get("id") or "").lower()
            if pk:
                mp[pk] = a.get("name") or pk
        return mp

    # ==================== 窗口绑定与热键 ====================
    def _refresh_window_list(self, silent: bool = False):
        self.win_candidates = find_fcbrowser_windows(self._get_profile_to_name_map())
        items = [desc for _, desc, _, _ in self.win_candidates]
        self.win_combo["values"] = items
        if self.win_candidates:
            # 按智能评分选出最优游戏渲染层（优先 FCBrowser/FFBrowser + 美食大战老鼠 + 最大可见子渲染层）
            best_idx = max(range(len(self.win_candidates)), key=lambda i: self.win_candidates[i][2])
            best_hwnd, best_desc, best_score, best_prof = self.win_candidates[best_idx]
            prev_hwnd = self.hwnd
            self.win_combo.current(best_idx)
            self.hwnd = best_hwnd
            cls = get_class_name(best_hwnd)
            acc_lbl = self._get_profile_to_name_map().get(best_prof, "")
            tag = f"【{acc_lbl}】" if acc_lbl else ""
            self.lbl_hwnd.config(text=f"已自动绑定{tag} HWND: {self.hwnd} ({cls})")
            if best_hwnd != prev_hwnd:
                self._auto_crop_tried = False
                CAPTURER.reset_cache(best_hwnd)
                if not silent:
                    self.log(f"🎯 已自动检测到游戏画面并锁定{tag} HWND={best_hwnd} ({cls})")
        else:
            self.hwnd = 0
            self.lbl_hwnd.config(text="等待检测游戏画面（打开浏览器自动锁定，或按 F8）")

    def _on_combo_select(self, _):
        idx = self.win_combo.current()
        if 0 <= idx < len(self.win_candidates):
            self.hwnd = self.win_candidates[idx][0]
            prof_k = self.win_candidates[idx][3]
            acc_lbl = self._get_profile_to_name_map().get(prof_k, "")
            tag = f"【{acc_lbl}】" if acc_lbl else ""
            self._auto_crop_tried = False
            self.lbl_hwnd.config(text=f"当前绑定{tag} HWND: {self.hwnd} ({get_class_name(self.hwnd)})")
            self.refresh_preview()

    def toggle_stealth(self):
        """一键开启/关闭全部已打开游戏浏览器窗口的【隐身透明 + 鼠标穿透 + 沉底】（兼容单开与双号/多号多开！）"""
        if self._stealth_active:
            entries = list(self._stealth_entries)
            if not entries and self._stealth_root_hwnd:
                entries = [(self._stealth_root_hwnd, self._stealth_orig_exstyle)]
            restored = 0
            for rh, st in entries:
                ok, _ = set_window_stealth(rh, False, st)
                if ok:
                    restored += 1
            self._stealth_active = False
            self._stealth_root_hwnd = 0
            self._stealth_orig_exstyle = None
            self._stealth_entries = []
            if self._widget_alive(getattr(self, "btn_stealth", None)):
                self.btn_stealth.config(
                    text="👻隐身穿透(F10)",
                    bg=self._cur_theme()["stealth_bg"],
                    activebackground=self._cur_theme()["stealth_bg"],
                )
            self._refresh_settings_badge()
            self.log(f"👁 已恢复 {restored} 个游戏浏览器窗口的正常显示与鼠标操作。")
        else:
            if not self.hwnd or not user32.IsWindow(self.hwnd):
                self._refresh_window_list()
            my_root = 0
            try:
                my_root = get_root_window(self.root.winfo_id())
            except Exception:
                pass

            # 仅收集真正的游戏浏览器顶层窗口（FFBrowser / FCBrowser / FlashPlayer），绝不误隐藏 Antigravity/IDE/桌面软件！
            root_set = []
            cands = find_fcbrowser_windows(self._get_profile_to_name_map())
            for h, _, _, _ in cands:
                rh = get_root_window(h)
                if rh and rh != my_root and rh not in root_set and user32.IsWindow(rh):
                    pn = _get_proc_name_by_hwnd(rh)
                    if ("ffbrowser" in pn or "fcbrowser" in pn or "flashplayer" in pn) and not _is_non_game_proc(pn):
                        root_set.append(rh)
            if self.hwnd and user32.IsWindow(self.hwnd):
                cur_r = get_root_window(self.hwnd)
                if cur_r and cur_r != my_root and cur_r not in root_set:
                    pn_cur = _get_proc_name_by_hwnd(cur_r)
                    if not _is_non_game_proc(pn_cur):
                        root_set.append(cur_r)

            if not root_set:
                messagebox.showwarning("提示", "尚未检测到游戏浏览器窗口，请先打开游戏或按 F8 锁定！")
                return

            entries = []
            for rh in root_set:
                ok, saved = set_window_stealth(rh, True, None)
                if ok:
                    entries.append((rh, saved))

            if entries:
                self._stealth_active = True
                self._stealth_entries = entries
                self._stealth_root_hwnd = entries[0][0]
                self._stealth_orig_exstyle = entries[0][1]
                if self._widget_alive(getattr(self, "btn_stealth", None)):
                    self.btn_stealth.config(
                        text="👁恢复显示(F10)",
                        bg=self._cur_theme()["stealth_on_bg"],
                        activebackground=self._cur_theme()["stealth_on_bg"],
                    )
                self._refresh_settings_badge()
                self.log(f"👻 已将全部 {len(entries)} 个游戏浏览器窗口设为【彻底隐身 + 鼠标穿透】！随时按 F10 或关闭本程序自动恢复。")
            else:
                self.log("⚠ 隐身穿透开启失败，请先重新按 F8 绑定游戏窗口。")

    def _start_hotkey_listener(self):
        VK_F8, VK_F10, VK_F11 = 0x77, 0x79, 0x7A

        def loop():
            f8_down = False
            f10_down = False
            f11_down = False
            while self._alive:
                if user32.GetAsyncKeyState(VK_F8) & 0x8000:
                    if not f8_down:
                        f8_down = True
                        pt = wintypes.POINT()
                        user32.GetCursorPos(ctypes.byref(pt))
                        raw_hwnd = user32.WindowFromPoint(pt)
                        if raw_hwnd:
                            pid_f8 = wintypes.DWORD()
                            user32.GetWindowThreadProcessId(raw_hwnd, ctypes.byref(pid_f8))
                            if pid_f8.value == os.getpid():
                                self.log("⚠ 请把鼠标移到【FCBrowser 游戏画面】上再按 F8，不能绑定脚本自身窗口！")
                            else:
                                root_h = user32.GetAncestor(raw_hwnd, GA_ROOT) or raw_hwnd
                                target_h = get_deepest_child_at_screen_point(root_h, pt.x, pt.y)
                                self.hwnd = target_h
                                self._auto_crop_tried = False
                                cls = get_class_name(target_h)
                                self.root.after(
                                    0,
                                    lambda h=target_h, c=cls: (
                                        self.lbl_hwnd.config(text=f"已 F8 锁定 HWND: {h} ({c})"),
                                        self.refresh_preview(),
                                    ),
                                )
                                self.log(f"已锁定游戏渲染窗口 HWND={target_h} (类名={cls})")
                else:
                    f8_down = False

                if user32.GetAsyncKeyState(VK_F10) & 0x8000:
                    if not f10_down:
                        f10_down = True
                        self.root.after(0, self.toggle_stealth)
                else:
                    f10_down = False

                if user32.GetAsyncKeyState(VK_F11) & 0x8000:
                    if not f11_down:
                        f11_down = True
                        self.root.after(0, self.toggle_bot)
                else:
                    f11_down = False
                time.sleep(0.05)

        threading.Thread(target=loop, daemon=True).start()

    # ==================== 实时画面同步 (30~60 FPS GDI 加速) & 布阵落点可视化叠加 ====================
    def _update_crop_btn_label(self):
        if not self._widget_alive(getattr(self, "btn_crop_view", None)):
            return
        if self.config.get("preview_crop"):
            self.btn_crop_view.configure(text="↩显示全图")
        else:
            self.btn_crop_view.configure(text="✂去白边")

    def _toggle_preview_crop(self):
        """一键切换【自动裁去左右/底部多余网页白边】与【显示完整浏览器画面】（纯视觉优化，绝不改任何坐标）"""
        if self.config.get("preview_crop"):
            self.config["preview_crop"] = None
            self.config["auto_crop_preview"] = False
            self._update_crop_btn_label()
            self.save_config(silent=True)
            self.log("↩ 已还原完整窗口预览画面。")
            return

        full_img = CAPTURER.capture_full(self.hwnd) if (self.hwnd and user32.IsWindow(self.hwnd)) else self.current_pil_img
        if full_img is None:
            messagebox.showinfo("提示", "请先按 F8 绑定 FCBrowser 游戏画面！")
            return
        crop = auto_detect_game_viewport(full_img)
        if not crop:
            messagebox.showinfo("提示", "未检测到明显白边，你也可以在左侧画面上【按住鼠标右键】框选游戏区域，选择设为预览裁剪区！")
            return
        self.config["preview_crop"] = crop
        self.config["auto_crop_preview"] = True
        self._update_crop_btn_label()
        self.save_config(silent=True)
        self.log(f"✂ 已自动裁去多余网页背景，仅展示游戏主体区域 {crop}（所有已保存坐标不受影响）！")

    def _on_canvas_resize(self, event):
        if event.width > 100 and event.height > 100:
            self.canvas_w = event.width
            self.canvas_h = event.height
        self._redraw_canvas_overlays()

    def _get_target_frame_interval(self) -> float:
        txt = self.var_target_fps.get()
        if "60" in txt:
            return 1.0 / 60.0
        if "30" in txt:
            return 1.0 / 30.0
        return 1.0 / 15.0

    def _auto_detect_and_bind_if_needed(self):
        """后台静默检测：当尚未绑定、浏览器刚打开、重启或切换标签页导致旧渲染层失效时，自动重新锁定游戏画面！"""
        cur_ok = bool(self.hwnd and user32.IsWindow(self.hwnd))
        if cur_ok and (not self._stealth_active):
            # 若用户切了标签页导致旧的 Chrome_RenderWidgetHostHWND 变成不可见，也自动跟进到当前可见标签页！
            if not user32.IsWindowVisible(self.hwnd):
                cur_ok = False
        if cur_ok:
            return
        pmap = self._get_profile_to_name_map()
        cands = find_fcbrowser_windows(pmap)
        if not cands:
            return
        # 优先重连当前选中账号自己的新标签页窗口，绝不随意串跳到别的账号画面！
        cur_acc, _ = self._get_selected_account()
        cur_prof = _safe_profile_dirname(cur_acc.get("profile_dir") or cur_acc.get("id") or "").lower() if cur_acc else ""
        same_acc = [i for i, c in enumerate(cands) if cur_prof and c[3] == cur_prof]
        if same_acc:
            best_idx = max(same_acc, key=lambda i: cands[i][2])
        else:
            best_idx = max(range(len(cands)), key=lambda i: cands[i][2])
        best_hwnd, _, best_score, best_prof = cands[best_idx]
        # 只自动绑定明确属于 FCBrowser / FFBrowser / 美食大战老鼠 的高置信度窗口
        if best_score < 600:
            return
        self.hwnd = best_hwnd
        self._auto_crop_tried = False
        CAPTURER.reset_cache(best_hwnd)
        cls = get_class_name(best_hwnd)
        acc_lbl = pmap.get(best_prof, "")
        tag = f"【{acc_lbl}】" if acc_lbl else ""

        def _sync_ui():
            self.win_candidates = cands
            self.win_combo["values"] = [desc for _, desc, _, _ in cands]
            self.win_combo.current(best_idx)
            self.lbl_hwnd.config(text=f"已自动绑定{tag} HWND: {best_hwnd} ({cls})")

        self.root.after(0, _sync_ui)
        self.log(f"🎯 自动检测到《美食大战老鼠》游戏画面，已自动锁定{tag} HWND={best_hwnd} ({cls})")

    def _start_live_preview_loop(self):
        def loop():
            while self._alive:
                t0 = time.perf_counter()
                interval = self._get_target_frame_interval()
                # 每 1.5 秒检查一次：若未绑定或浏览器重启/切标签页，全自动重新锁定游戏画面（无需按 F8）
                if t0 - self._last_autobind_ts >= 1.5:
                    self._last_autobind_ts = t0
                    try:
                        self._auto_detect_and_bind_if_needed()
                    except Exception:
                        pass
                if (
                    self.var_live_preview.get()
                    and self.hwnd
                    and user32.IsWindow(self.hwnd)
                    and self.drag_start is None
                    and not self._preview_busy
                ):
                    try:
                        # 首次绑定时自动检测并裁去左右多余网页背景（随时可点顶部【↩显示全图】关闭）
                        if self.config.get("auto_crop_preview", True) and not self.config.get("preview_crop") and not self._auto_crop_tried:
                            self._auto_crop_tried = True
                            full0 = CAPTURER.capture_full(self.hwnd)
                            if full0 is not None:
                                det = auto_detect_game_viewport(full0)
                                if det:
                                    self.config["preview_crop"] = det
                                    self.root.after(0, self._update_crop_btn_label)

                        res = CAPTURER.capture_preview(
                            self.hwnd,
                            max(320, self.canvas_w),
                            max(240, self.canvas_h),
                            view_crop=self.config.get("preview_crop"),
                        )
                        if res is not None:
                            resized, ow, oh, scale, vox, voy = res
                            self._preview_busy = True
                            self.root.after(
                                0,
                                lambda r=resized, w=ow, h=oh, s=scale, x0=vox, y0=voy: self._apply_preview_frame(r, w, h, s, x0, y0),
                            )

                        # 每 0.25 秒同步一次实时火苗数值（只抓小框，不影响帧率）
                        roi = self._ctx_fire_roi()
                        now_t = time.perf_counter()
                        if roi and len(roi) == 4 and (now_t - self._last_fire_check_ts >= 0.25):
                            self._last_fire_check_ts = now_t
                            roi_img = CAPTURER.capture_roi(self.hwnd, roi[0], roi[1], roi[2], roi[3])
                            if roi_img is not None:
                                val, score, _ = FIRE_OCR.read_number(roi_img)
                                self.latest_fire_val = val
                                txt = f"🔥 实时火苗: {val}" if val is not None else "🔥 实时火苗: 识别中..."
                                self.root.after(0, lambda t=txt: self.lbl_fire_live.config(text=t))
                    except Exception:
                        pass
                elapsed = time.perf_counter() - t0
                sleep_s = interval - elapsed
                if sleep_s > 0.002:
                    time.sleep(sleep_s)
                else:
                    time.sleep(0.002)

        threading.Thread(target=loop, daemon=True).start()

    def _game_to_canvas_xy(self, gx: float, gy: float):
        cx = int(round(self.canvas_ox + (gx - self.view_ox) * self.preview_scale))
        cy = int(round(self.canvas_oy + (gy - self.view_oy) * self.preview_scale))
        return cx, cy

    def _apply_preview_frame(self, resized_img: Image.Image, ow: int, oh: int, scale: float, vox: int = 0, voy: int = 0):
        try:
            dw, dh = resized_img.size
            cox = max(0, (self.canvas_w - dw) // 2)
            coy = max(0, (self.canvas_h - dh) // 2)
            geom_changed = (
                abs(scale - self.preview_scale) > 1e-4
                or vox != self.view_ox
                or voy != self.view_oy
                or cox != self.canvas_ox
                or coy != self.canvas_oy
                or self.canvas_img_id is None
            )
            self.orig_w = ow
            self.orig_h = oh
            self.preview_scale = scale
            self.view_ox = vox
            self.view_oy = voy
            self.canvas_ox = cox
            self.canvas_oy = coy
            self.tk_img = ImageTk.PhotoImage(resized_img)
            if self.canvas_img_id is None:
                self.canvas_img_id = self.canvas.create_image(cox, coy, anchor="nw", image=self.tk_img)
                self.canvas.tag_lower(self.canvas_img_id)
            else:
                self.canvas.itemconfig(self.canvas_img_id, image=self.tk_img)
                if geom_changed:
                    self.canvas.coords(self.canvas_img_id, cox, coy)
            if geom_changed:
                self._redraw_canvas_overlays()

            # 统计真实渲染帧率
            self._fps_count += 1
            now = time.perf_counter()
            if now - self._fps_last_ts >= 0.8:
                fps = int(round(self._fps_count / (now - self._fps_last_ts)))
                self.lbl_fps.config(text=f"[{fps} FPS]")
                self._fps_count = 0
                self._fps_last_ts = now
        finally:
            self._preview_busy = False

    def _redraw_canvas_overlays(self):
        """在实时画面上叠加显示已保存的卡片槽位置 & 编号放卡落点"""
        for oid in self.overlay_ids:
            self.canvas.delete(oid)
        self.overlay_ids.clear()

        if not self.var_show_markers.get() or self.preview_scale <= 0 or self.orig_w <= 0:
            return

        deck = self.get_cur_deck()

        # -1. 绘制实时火苗监测框（橙色虚线，按当前账号独立显示）
        roi = self._ctx_fire_roi()
        if roi and len(roi) == 4:
            fx0, fy0 = self._game_to_canvas_xy(roi[0], roi[1])
            fx1, fy1 = self._game_to_canvas_xy(roi[2], roi[3])
            oid_f1 = self.canvas.create_rectangle(fx0, fy0, fx1, fy1, outline="#ff9100", width=2, dash=(4, 2))
            oid_f2 = self.canvas.create_text(
                (fx0 + fx1) // 2, max(8, fy0 - 8), text="🔥火苗区", fill="#ffab40", font=("Microsoft YaHei", 8, "bold")
            )
            self.overlay_ids.extend([oid_f1, oid_f2])

        # 0. 绘制开局角色放置点（醒目金色 ★角色）
        hero = deck.get("hero", {})
        if hero.get("enabled", False):
            hx, hy = self._game_to_canvas_xy(hero.get("x", 0), hero.get("y", 0))
            oid_h1 = self.canvas.create_oval(
                hx - 14, hy - 14, hx + 14, hy + 14, outline="#ffd600", fill="#ff6f00", stipple="gray50", width=3
            )
            oid_h2 = self.canvas.create_text(hx + 1, hy + 1, text="★角色", fill="black", font=("Microsoft YaHei", 9, "bold"))
            oid_h3 = self.canvas.create_text(hx, hy, text="★角色", fill="#ffff00", font=("Microsoft YaHei", 9, "bold"))
            self.overlay_ids.extend([oid_h1, oid_h2, oid_h3])

        # 1. 绘制已保存卡片槽的淡青色方框标签
        for card in deck.get("cards", []):
            cx, cy = self._game_to_canvas_xy(card["x"], card["y"])
            col = card.get("color", "#42a5f5")
            oid1 = self.canvas.create_rectangle(cx - 10, cy - 12, cx + 10, cy + 12, outline=col, width=2)
            oid2 = self.canvas.create_text(
                cx, cy - 18, text=card["name"], fill="white", font=("Microsoft YaHei", 8, "bold")
            )
            self.overlay_ids.extend([oid1, oid2])

        # 2. 绘制所有放卡落点（带序号 + 卡片名称）
        for i, p in enumerate(deck.get("placements", []), start=1):
            px, py = self._game_to_canvas_xy(p["x"], p["y"])
            card = self.get_card_by_name(p.get("card_name", ""))
            col = card.get("color", "#ffeb3b") if card else "#ffeb3b"
            enabled = p.get("enabled", True)
            outline_col = col if enabled else "#888888"
            dash = () if enabled else (3, 3)

            oid1 = self.canvas.create_oval(
                px - 10, py - 10, px + 10, py + 10, outline=outline_col, fill=col if enabled else "", stipple="gray50", width=2, dash=dash
            )
            label = f"{i}.{p.get('card_name', '?')}"
            oid2 = self.canvas.create_text(px + 1, py + 1, text=label, fill="black", font=("Microsoft YaHei", 8, "bold"))
            oid3 = self.canvas.create_text(px, py, text=label, fill="white", font=("Microsoft YaHei", 8, "bold"))
            self.overlay_ids.extend([oid1, oid2, oid3])

    def refresh_preview(self):
        if not self.hwnd or not user32.IsWindow(self.hwnd):
            messagebox.showwarning("提示", "请先绑定有效的 FCBrowser 窗口（鼠标指着游戏画面按 F8）")
            return
        CAPTURER.reset_cache(self.hwnd)
        img = CAPTURER.capture_full(self.hwnd)
        if img is None:
            self.log("后台截图失败，请确认 FCBrowser 没有被最小化到任务栏。")
            return
        self.current_pil_img = img
        iw, ih = img.size
        if self.config.get("auto_crop_preview", True) and not self.config.get("preview_crop"):
            det = auto_detect_game_viewport(img)
            if det:
                self.config["preview_crop"] = det
                self._update_crop_btn_label()
        vc = self.config.get("preview_crop")
        vox, voy = 0, 0
        view_img = img
        if vc and len(vc) == 4:
            cx0, cy0, cx1, cy1 = [int(v) for v in vc]
            cx0 = max(0, min(iw - 100, cx0))
            cy0 = max(0, min(ih - 100, cy0))
            cx1 = max(cx0 + 100, min(iw, cx1))
            cy1 = max(cy0 + 100, min(ih, cy1))
            vox, voy = cx0, cy0
            view_img = img.crop((cx0, cy0, cx1, cy1))
        vw, vh = view_img.size
        scale = min(max(320, self.canvas_w) / vw, max(240, self.canvas_h) / vh)
        resized = view_img.resize((max(1, int(vw * scale)), max(1, int(vh * scale))), Image.Resampling.BILINEAR)
        self._apply_preview_frame(resized, iw, ih, scale, vox, voy)
        self._redraw_canvas_overlays()
        self.save_snapshot_for_ai(silent=True)
        self.log(f"已刷新并开启高帧率同步！窗口分辨率: {iw}x{ih}" + (f" (已自动裁去白边展示 {vw}x{vh})" if vc else ""))

    def save_snapshot_for_ai(self, silent: bool = False):
        img = CAPTURER.capture_full(self.hwnd) if self.hwnd else self.current_pil_img
        if img is None:
            if not silent:
                self.log("请先绑定 FCBrowser 窗口后再截图。")
            return
        self.current_pil_img = img
        path = os.path.join(DATA_DIR, "current_game_screen.png")
        try:
            img.save(path)
            if not silent:
                self.log(f"已保存全分辨率当前画面到 {path}")
        except Exception as e:
            if not silent:
                self.log(f"保存截图失败: {e}")

    def _canvas_to_game_xy(self, cx: int, cy: int):
        if self.orig_w <= 0 or self.orig_h <= 0 or self.preview_scale <= 0:
            return None, None
        gx = int(round(self.view_ox + (cx - self.canvas_ox) / self.preview_scale))
        gy = int(round(self.view_oy + (cy - self.canvas_oy) / self.preview_scale))
        if 0 <= gx < self.orig_w and 0 <= gy < self.orig_h:
            return gx, gy
        return None, None

    def _crop_card_icon(self, gx: int, gy: int, card_name: str) -> str:
        """自动以点击的卡槽坐标为中心，从原始分辨率截图裁剪一张卡片缩略图并保存到 card_icons/"""
        full_img = CAPTURER.capture_full(self.hwnd) or self.current_pil_img
        if full_img is None:
            return ""
        self.current_pil_img = full_img
        iw, ih = full_img.size
        rx = max(24, int(iw * 0.022))
        ry = max(28, int(ih * 0.036))
        box = (max(0, gx - rx), max(0, gy - ry), min(iw, gx + rx), min(ih, gy + ry))
        crop = full_img.crop(box).resize((32, 32), Image.Resampling.LANCZOS)
        safe_name = f"card_{int(time.time()*1000)}.png"
        path = os.path.join(CARD_ICON_DIR, safe_name)
        try:
            crop.save(path)
            return safe_name
        except Exception:
            return ""

    # ==================== 画布鼠标点击/拖拽事件 ====================
    def _on_canvas_left_click(self, event):
        gx, gy = self._canvas_to_game_xy(event.x, event.y)
        if gx is None:
            return

        # 0.5 秒闪现点击反馈圈
        r = 7
        dot_id = self.canvas.create_oval(event.x - r, event.y - r, event.x + r, event.y + r, outline="#ff3333", width=2)
        self.root.after(500, lambda d=dot_id: self.canvas.delete(d))

        mode = self.click_pick_mode.get()
        deck = self.get_cur_deck()

        if mode == "test_click":
            threading.Thread(target=bg_click, args=(self.hwnd, gx, gy), daemon=True).start()
            self.log(f"[测试后台点击] 坐标 ({gx}, {gy})（物理鼠标未移动）")

        elif mode == "set_hero":
            hero = deck["hero"]
            hero["x"], hero["y"] = gx, gy
            hero["enabled"] = True
            self._reload_hero_ui()
            self._redraw_canvas_overlays()
            self.save_config()
            self.log(f"✅ 已设定当前卡组的【开局角色放置点】为 ({gx}, {gy})（画面已用金色 ★角色 标出）")

        elif mode == "add_card":
            idx = len(deck["cards"]) + 1
            res_info = self._ask_card_name_and_cost(
                title="录入卡组卡片",
                prompt_hint=f"已锁定卡槽坐标 ({gx}, {gy})",
                init_name=f"卡片{idx}",
                init_cost=0,
            )
            if not res_info:
                return
            name, cost = res_info
            if self.get_card_by_name(name):
                messagebox.showwarning("提示", f"卡组里已经有叫【{name}】的卡片了，请换个名字！")
                return
            color = CARD_PALETTE[(idx - 1) % len(CARD_PALETTE)]
            icon_file = self._crop_card_icon(gx, gy, name)
            deck["cards"].append({"name": name, "cost": cost, "x": gx, "y": gy, "color": color, "icon": icon_file})
            self.var_selected_card.set(name)
            self._reload_cards_tree()
            self._reload_quick_card_buttons()
            self._redraw_canvas_overlays()
            self.save_config()
            self.log(f"✅ 已保存卡片【{name}】(消耗:{cost}火)，卡槽坐标 ({gx}, {gy})")

        elif mode == "update_card_xy":
            sel = self.tree_cards.selection()
            if not sel:
                messagebox.showinfo("提示", "请先在右侧【1.卡组卡片库】里选中一张要更新坐标的卡片！")
                return
            idx = self.tree_cards.index(sel[0])
            card = deck["cards"][idx]
            card["x"], card["y"] = gx, gy
            icon_file = self._crop_card_icon(gx, gy, card["name"])
            if icon_file:
                card["icon"] = icon_file
            self._reload_cards_tree()
            self._reload_quick_card_buttons()
            self._redraw_canvas_overlays()
            self.save_config()
            self.log(f"✅ 已更新卡片【{card['name']}】的卡槽坐标为 ({gx}, {gy})")

        elif mode == "add_place":
            card_name = self.var_selected_card.get()
            if not card_name or not self.get_card_by_name(card_name):
                messagebox.showinfo("提示", "请先在【1.卡组卡片库】录入卡片，并在【2.自由放卡布阵】顶部选中一张卡片！")
                return
            plist = deck["placements"]
            sel = self.tree_place.selection()
            default_delay = 0.3 if plist else 1.2
            cur_anc = self._get_selected_moving_anchor()
            new_step = {"card_name": card_name, "x": gx, "y": gy, "delay": default_delay, "enabled": True}
            if cur_anc:
                new_step["anchor_id"] = cur_anc["id"]
            if sel and self.var_insert_after.get():
                cur_idx = self.tree_place.index(sel[0])
                new_step["delay"] = float(plist[cur_idx].get("delay", 0.3))
                insert_idx = cur_idx + 1
                plist.insert(insert_idx, new_step)
            else:
                if plist:
                    new_step["delay"] = float(plist[-1].get("delay", 0.3))
                insert_idx = len(plist)
                plist.append(new_step)
            self._reload_place_tree()
            # 自动选中刚插入的新行，方便连续在中间插入多步！
            items = self.tree_place.get_children()
            if 0 <= insert_idx < len(items):
                self.tree_place.selection_set(items[insert_idx])
                self.tree_place.see(items[insert_idx])
            self._redraw_canvas_overlays()
            self.save_config()
            anc_tag = f" [追:{cur_anc['name']}]" if cur_anc else ""
            self.log(f"✅ 已在第 {insert_idx+1} 步插入：【{card_name}】{anc_tag} -> ({gx}, {gy})")

        elif mode == "update_place_xy":
            sel = self.tree_place.selection()
            if not sel:
                messagebox.showinfo("提示", "请先在右侧【2.自由放卡布阵】列表中选中要调整位置的那一行！")
                return
            idx = self.tree_place.index(sel[0])
            deck["placements"][idx]["x"] = gx
            deck["placements"][idx]["y"] = gy
            self._reload_place_tree()
            self._redraw_canvas_overlays()
            self.save_config()
            self.log(f"✅ 已将第 {idx+1} 步【{deck['placements'][idx]['card_name']}】的新落点改为 ({gx}, {gy})")

        elif mode == "add_enter":
            name = simpledialog.askstring("添加选卡/进图点击", f"坐标 ({gx}, {gy}) 的说明：", initialvalue="点击预设卡组/开始")
            if name:
                deck["enter_clicks"].append({"name": name, "x": gx, "y": gy, "delay": 0.8})
                self._reload_enter_tree()
                self.save_config()

        elif mode == "add_finish":
            name = simpledialog.askstring("添加收尾点击(全关卡通用)", f"坐标 ({gx}, {gy}) 的说明：", initialvalue="翻牌/点击确定")
            if name:
                self.config.setdefault("finish_extra_clicks", []).append({"name": name, "x": gx, "y": gy, "delay": 2.0})
                self._reload_finish_tree()
                self.save_config()

        elif mode == "add_nav_click":
            steps_list, scope_desc = self._get_active_nav_steps_list()
            if steps_list is None:
                messagebox.showinfo("提示", "请先在【4.关卡计划】中选中一个关卡或切换为全局路线（退房/跟房）！")
                return
            name = simpledialog.askstring(
                "添加关卡导航点击",
                f"路线【{scope_desc}】\n坐标 ({gx}, {gy}) 的操作说明：",
                initialvalue="点击关卡/按钮",
            )
            if name:
                delay_s = simpledialog.askfloat(
                    "点击后等待", "点击后等待画面加载秒数：", initialvalue=1.2, minvalue=0.1, maxvalue=20.0
                )
                steps_list.append(
                    {
                        "type": "click",
                        "name": name.strip(),
                        "x": int(gx),
                        "y": int(gy),
                        "delay": round(float(delay_s or 1.2), 2),
                    }
                )
                self._reload_nav_steps_tree()
                self._refresh_stage_catalog_ui()
                self.save_config()
                self.log(f"✅ 已向【{scope_desc}】添加导航点击：{name} ({gx}, {gy})")

        elif mode in ("pick_login_open", "pick_login_tab", "pick_login_user", "pick_login_pass", "pick_login_submit"):
            pts = self._get_login_points()
            key_map = {
                "pick_login_open": ("open_xy", "弹出登录框按钮"),
                "pick_login_tab": ("tab_xy", "切回登录页标签"),
                "pick_login_user": ("user_xy", "账号输入框"),
                "pick_login_pass": ("pass_xy", "密码输入框"),
                "pick_login_submit": ("submit_xy", "登录按钮"),
            }
            k, label = key_map[mode]
            pts[k] = [gx, gy]
            self.click_pick_mode.set("test_click")
            self._refresh_login_pts_label()
            self.save_config()
            self.log(f"✅ 已设定登录页【{label}】坐标为 ({gx}, {gy})")

        elif mode == "add_login_after":
            pts = self._get_login_points()
            name = simpledialog.askstring("添加登录后进服点击", f"坐标 ({gx}, {gy}) 的说明：", initialvalue="进入游戏/选区")
            if name:
                delay_s = simpledialog.askfloat("点击前等待", "点击前等待秒数（等待登录跳转加载）：", initialvalue=2.5, minvalue=0.2, maxvalue=30.0)
                pts.setdefault("after_clicks", []).append({"name": name, "x": gx, "y": gy, "delay": round(float(delay_s or 2.5), 2)})
                self.click_pick_mode.set("test_click")
                self._refresh_login_pts_label()
                self.save_config()
                self.log(f"✅ 已添加登录后进服点：【{name}】({gx}, {gy})")

    def _on_canvas_right_down(self, event):
        self.drag_start = (event.x, event.y)
        if self.drag_rect_id:
            self.canvas.delete(self.drag_rect_id)
            self.drag_rect_id = None

    def _on_canvas_right_drag(self, event):
        if not self.drag_start:
            return
        if self.drag_rect_id:
            self.canvas.delete(self.drag_rect_id)
        x0, y0 = self.drag_start
        self.drag_rect_id = self.canvas.create_rectangle(x0, y0, event.x, event.y, outline="#00ff00", width=2)

    def _on_canvas_right_up(self, event):
        if not self.drag_start or self.orig_w <= 0:
            self.drag_start = None
            return
        x0, y0 = self.drag_start
        x1, y1 = event.x, event.y
        self.drag_start = None
        if self.drag_rect_id:
            self.canvas.delete(self.drag_rect_id)
            self.drag_rect_id = None

        gx0, gy0 = self._canvas_to_game_xy(min(x0, x1), min(y0, y1))
        gx1, gy1 = self._canvas_to_game_xy(max(x0, x1), max(y0, y1))
        if gx0 is None or gx1 is None or (gx1 - gx0) < 10 or (gy1 - gy0) < 10:
            return

        full_img = CAPTURER.capture_full(self.hwnd) or self.current_pil_img
        if full_img is None:
            return
        self.current_pil_img = full_img
        crop_img = full_img.crop((gx0, gy0, gx1, gy1))
        win = tk.Toplevel(self.root)
        win.title("保存框选区域 / 识别模板")
        win.resizable(True, True)
        win.configure(bg=self._cur_theme()["card"])
        apply_win11_titlebar(win, self._cur_theme())
        body = ttk.Frame(win, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"已框选区域 ({gx0},{gy0}) -> ({gx1},{gy1})\n请选择将该框选区域用作什么功能：").pack(pady=6)

        cur_pick = self.click_pick_mode.get()
        if cur_pick == "add_nav_template":
            default_choice = "__nav_template__"
        elif cur_pick == "add_moving_anchor":
            default_choice = "__moving_anchor__"
        elif cur_pick == "set_anchor_corridor":
            default_choice = "__anchor_corridor__"
        else:
            default_choice = "__fire_roi__"
        choice = tk.StringVar(value=default_choice)
        opts = [
            ("🧭 添加为【关卡导航识图步骤】(自动找图点击图标/按钮)", "__nav_template__"),
            ("🛸 保存为【移动板块锚点】(浮空岛/星际追踪板块位移)", "__moving_anchor__"),
            ("📐 设定为【选中板块的活动轨道框】(隔离同款移动板块)", "__anchor_corridor__"),
            ("🔥 设定为【实时火苗数字监测区】(包含外框也能自动识别)", "__fire_roi__"),
            ("✂ 设定为【预览裁剪区】(只隐藏画面两侧白边，不影响坐标)", "__preview_crop__"),
            ("🧑 开局【请放置角色】提示标志 (stage_place_hero.png)", "stage_place_hero.png"),
            ("▶ 闯关途中【继续战斗】按钮 (btn_continue.png)", "btn_continue.png"),
            ("📋 房间/房主【开始】标志 (stage_select.png)", "stage_select.png"),
            ("🙋 组队队员【准备】按钮 (stage_ready.png，小号专用)", "stage_ready.png"),
            ("🏁 【战斗结束/翻牌结算】标志 (stage_finish.png)", "stage_finish.png"),
            ("💀 【战斗失败/退出重开】按钮 (stage_fail.png，翻车自动回房)", "stage_fail.png"),
            ("🔌 【掉线/断开连接弹窗】标志 (stage_disconnect.png，辅助秒检掉线)", "stage_disconnect.png"),
            ("🔑 【7k7k 登录界面】标志 (stage_login.png，用于自动重登)", "stage_login.png"),
        ]
        for txt, val in opts:
            ttk.Radiobutton(body, text=txt, value=val, variable=choice).pack(anchor="w", padx=8, pady=3)

        cur_pname = self.var_active_deck.get()
        var_only_cur = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            body,
            text=f"🔒 仅保存为当前方案【{cur_pname}】专属模板（不勾则所有关卡通用，推荐不勾）",
            variable=var_only_cur,
        ).pack(anchor="w", padx=8, pady=6)

        def save_tpl():
            val = choice.get()
            if val == "__nav_template__":
                steps_list, scope_desc = self._get_active_nav_steps_list()
                if steps_list is None:
                    messagebox.showwarning("提示", "请先到【4.关卡计划】选中一个关卡或选择全局导航路线！", parent=win)
                    return
                step_name = simpledialog.askstring(
                    "保存关卡导航图标",
                    f"将添加到路线【{scope_desc}】\n请输入图标/按钮名称：",
                    initialvalue="找图点击入口",
                    parent=win,
                )
                if not step_name:
                    return
                delay_s = simpledialog.askfloat(
                    "点击后等待", "找到并点击后等待秒数：", initialvalue=1.5, minvalue=0.1, maxvalue=20.0, parent=win
                )
                fname = f"nav_{int(time.time()*1000)}.png"
                os.makedirs(NAV_TEMPLATE_DIR, exist_ok=True)
                crop_img.save(os.path.join(NAV_TEMPLATE_DIR, fname))
                cx_fb = (gx0 + gx1) // 2
                cy_fb = (gy0 + gy1) // 2
                steps_list.append(
                    {
                        "type": "template",
                        "name": step_name.strip(),
                        "template": fname,
                        "x": int(cx_fb),
                        "y": int(cy_fb),
                        "delay": round(float(delay_s or 1.5), 2),
                        "thresh": 0.78,
                        "wait_timeout": 8.0,
                    }
                )
                self._reload_nav_steps_tree()
                self._refresh_stage_catalog_ui()
                self.save_config()
                self.log(f"✅ 已向【{scope_desc}】添加识图导航步：{step_name} ({fname})")
                win.destroy()
                return
            if val == "__moving_anchor__":
                deck = self.get_cur_deck()
                anchors = deck.setdefault("moving_anchors", [])
                aname = simpledialog.askstring(
                    "保存移动板块锚点",
                    "请输入该移动板块名称（如：板块1、左竹筏、上轨道）：",
                    initialvalue=f"板块{len(anchors) + 1}",
                    parent=win,
                )
                if not aname or not aname.strip():
                    return
                aname = aname.strip()
                aid = f"anc_{int(time.time()*1000)}"
                fname = f"{aid}.png"
                os.makedirs(NAV_TEMPLATE_DIR, exist_ok=True)
                crop_img.save(os.path.join(NAV_TEMPLATE_DIR, fname))
                anchors.append(
                    {
                        "id": aid,
                        "name": aname,
                        "template": fname,
                        "base_x": int((gx0 + gx1) // 2),
                        "base_y": int((gy0 + gy1) // 2),
                        "corridor": None,
                        "thresh": 0.72,
                        "use_local_track": True,
                    }
                )
                deck.setdefault("options", {})["moving_tiles_mode"] = True
                self.var_moving_tiles.set(True)
                self.var_bind_anchor.set(aname)
                self._refresh_moving_anchors_ui()
                self.click_pick_mode.set("add_place")
                self.save_config()
                self.log(
                    f"🛸 已保存移动板块锚点【{aname}】(基准点 {(gx0+gx1)//2},{(gy0+gy1)//2})！"
                    "现在直接点左侧板块上的格子加放卡点，就会自动跟随该板块移动！"
                )
                win.destroy()
                return
            if val == "__anchor_corridor__":
                cur_anc = self._get_selected_moving_anchor()
                if not cur_anc:
                    messagebox.showwarning("提示", "请先在【🛸 移动板块追踪】的【绑定板块】下拉框中选中要设置轨道的板块！", parent=win)
                    return
                cur_anc["corridor"] = [int(gx0), int(gy0), int(gx1), int(gy1)]
                self._refresh_moving_anchors_ui()
                self.click_pick_mode.set("test_click")
                self.save_config()
                self.log(f"📐 已为【{cur_anc['name']}】设定活动轨道范围 ({gx0},{gy0})->({gx1},{gy1})，多块同款板块绝不互串！")
                win.destroy()
                return
            if val == "__preview_crop__":
                if (gx1 - gx0) < 120 or (gy1 - gy0) < 120:
                    messagebox.showwarning("提示", "预览裁剪区太小，请框选完整的游戏画面区域！", parent=win)
                    return
                self.config["preview_crop"] = [gx0, gy0, gx1, gy1]
                self.config["auto_crop_preview"] = True
                self._update_crop_btn_label()
                self.save_config()
                self.log(f"✂ 已手动设置预览裁剪区 ({gx0},{gy0})-({gx1},{gy1})，原有坐标保持不变！")
                win.destroy()
                return
            if val == "__fire_roi__":
                new_roi = [gx0, gy0, gx1, gy1]
                cur_deck = self.get_cur_deck()
                cur_deck["fire_ocr_roi"] = new_roi
                _, owner, acc_name = self._get_active_decks_store()
                if not owner.get("fire_ocr_roi"):
                    owner["fire_ocr_roi"] = new_roi
                if not self.config.get("fire_ocr_roi") or owner is self.config:
                    self.config["fire_ocr_roi"] = new_roi
                self.save_config()
                self._redraw_canvas_overlays()
                num, sc, cnt = FIRE_OCR.read_number(crop_img)
                self.latest_fire_val = num
                dname = self.var_active_deck.get()
                who = f"【{acc_name} · {dname}】专属" if acc_name else f"方案【{dname}】专属"
                if num is not None:
                    self.lbl_fire_live.config(text=f"🔥 实时火苗: {num}")
                    self.log(f"🔥 已设定{who}实时火苗监测区 ({gx0},{gy0})-({gx1},{gy1})，当前立即识别到火苗: {num} (置信度={sc:.2f})")
                else:
                    self.lbl_fire_live.config(text="🔥 实时火苗: 请校准")
                    self.log(f"🔥 已设定{who}实时火苗监测区 ({gx0},{gy0})-({gx1},{gy1})，切分出 {cnt} 位字符，请点击顶部【🎯 校准火苗数字】！")
                win.destroy()
                return
            save_dir = self._get_profile_tpl_dir() if var_only_cur.get() else TEMPLATE_DIR
            crop_img.save(os.path.join(save_dir, val))
            self._refresh_template_status()
            self._refresh_login_pts_label()
            scope = f"方案【{cur_pname}】专属模板" if var_only_cur.get() else "公共模板"
            self.log(f"✅ 已保存{scope}: {val}")
            win.destroy()

        ttk.Button(body, text="确定保存", command=save_tpl).pack(pady=10)

    def _ask_card_name_and_cost(self, title: str, prompt_hint: str, init_name: str, init_cost: int):
        """弹出简洁对话框同时输入卡片名称与火苗消耗（自适应高分屏尺寸）"""
        res = []
        win = tk.Toplevel(self.root)
        win.title(title)
        win.resizable(True, True)
        win.configure(bg=self._cur_theme()["card"])
        apply_win11_titlebar(win, self._cur_theme())
        win.transient(self.root)
        win.grab_set()

        body = ttk.Frame(win, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=prompt_hint, foreground=self._cur_theme()["tip_fg"]).pack(pady=4)
        f1 = ttk.Frame(body)
        f1.pack(fill="x", pady=4)
        ttk.Label(f1, text="卡片名称:", width=10).pack(side="left")
        e_name = ttk.Entry(f1, width=22)
        e_name.insert(0, init_name)
        e_name.pack(side="left", fill="x", expand=True)

        f2 = ttk.Frame(body)
        f2.pack(fill="x", pady=4)
        ttk.Label(f2, text="火苗消耗:", width=10).pack(side="left")
        e_cost = ttk.Entry(f2, width=22)
        e_cost.insert(0, str(init_cost))
        e_cost.pack(side="left", fill="x", expand=True)

        def ok(_=None):
            nm = e_name.get().strip()
            if not nm:
                return
            try:
                ct = max(0, int(e_cost.get().strip() or "0"))
            except ValueError:
                messagebox.showwarning("提示", "火苗消耗请填写整数（如 0、50、150、350）", parent=win)
                return
            res.append((nm, ct))
            win.destroy()

        f3 = ttk.Frame(body)
        f3.pack(pady=10)
        ttk.Button(f3, text="确定", command=ok).pack(side="left", padx=8)
        ttk.Button(f3, text="取消", command=win.destroy).pack(side="left", padx=8)
        e_name.focus_set()
        e_name.select_range(0, "end")
        win.bind("<Return>", ok)
        self.root.wait_window(win)
        return res[0] if res else None

    def _open_fire_calibrate_dialog(self):
        """一键采集当前火苗数字画面并让用户输入真实数值（高分屏自适应大小，不遮挡按钮）"""
        roi = self._ctx_fire_roi()
        if not roi or len(roi) != 4:
            messagebox.showinfo(
                "尚未框选火苗监测区",
                "请先进入战斗画面，在左侧实时画面上【按住鼠标右键】框选出火苗数字区域，\n"
                "然后选择【🔥 设定为实时火苗数字监测区】！",
            )
            return
        roi_img = CAPTURER.capture_roi(self.hwnd, roi[0], roi[1], roi[2], roi[3])
        if roi_img is None:
            messagebox.showwarning("提示", "截取火苗区域失败，请确认已绑定 FCBrowser 且未最小化！")
            return

        cur_val, sc, cnt = FIRE_OCR.read_number(roi_img)
        win = tk.Toplevel(self.root)
        win.title("🎯 校准游戏火苗数字字体")
        win.resizable(True, True)
        win.configure(bg=self._cur_theme()["card"])
        apply_win11_titlebar(win, self._cur_theme())
        win.transient(self.root)
        win.grab_set()

        body = ttk.Frame(win, padding=14)
        body.pack(fill="both", expand=True)

        ttk.Label(body, text="当前实时抓取到的火苗数字框画面：", font=("Microsoft YaHei", 9, "bold")).pack(pady=4)
        # 限制预览图最大宽度，防止 2K 屏下把下方输入框顶出窗口
        scale_p = min(2.0, 260 / max(1, roi_img.width), 90 / max(1, roi_img.height))
        preview = roi_img.resize(
            (max(80, int(roi_img.width * scale_p)), max(32, int(roi_img.height * scale_p))),
            Image.Resampling.NEAREST,
        )
        tk_roi = ImageTk.PhotoImage(preview)
        lbl_img = ttk.Label(body, image=tk_roi)
        lbl_img.image = tk_roi
        lbl_img.pack(pady=6)

        ttk.Label(
            body,
            text=f"当前程序识别为：{cur_val}（切分出 {cnt} 位数字，匹配度 {sc:.2f}）\n若读错，请输入上方实际显示的火苗数字（如 685）：",
        ).pack(pady=4)

        ent = ttk.Entry(body, width=18, font=("Consolas", 12, "bold"), justify="center")
        if cur_val is not None:
            ent.insert(0, str(cur_val))
        ent.pack(pady=6)
        ent.focus_set()

        def do_cal(_=None):
            ok, msg = FIRE_OCR.calibrate(roi_img, ent.get())
            if ok:
                self.log(f"🎯 {msg}")
                val2, _, _ = FIRE_OCR.read_number(roi_img)
                if val2 is not None:
                    self.lbl_fire_live.config(text=f"🔥 实时火苗: {val2}")
                messagebox.showinfo("校准成功", msg, parent=win)
                win.destroy()
            else:
                messagebox.showwarning("校准提示", msg, parent=win)

        bbar = ttk.Frame(body)
        bbar.pack(pady=8)
        ttk.Button(bbar, text="✔ 保存样本完成校准", command=do_cal).pack(side="left", padx=8)
        ttk.Button(bbar, text="取消", command=win.destroy).pack(side="left", padx=8)
        win.bind("<Return>", do_cal)

    # ==================== 卡片库管理逻辑 ====================
    def _load_card_tk_icon(self, icon_name: str):
        if not icon_name:
            return None
        path = os.path.join(CARD_ICON_DIR, icon_name)
        if not os.path.exists(path):
            return None
        if icon_name not in self._icon_refs:
            try:
                img = Image.open(path).resize((30, 30), Image.Resampling.LANCZOS)
                self._icon_refs[icon_name] = ImageTk.PhotoImage(img)
            except Exception:
                return None
        return self._icon_refs[icon_name]

    def _reload_cards_tree(self):
        self.tree_cards.delete(*self.tree_cards.get_children())
        cards = self.get_cur_deck().get("cards", [])
        card_names = []
        for idx_c, c in enumerate(cards):
            card_names.append(c["name"])
            tk_icon = self._load_card_tk_icon(c.get("icon", ""))
            kwargs = {"image": tk_icon} if tk_icon else {}
            cost = int(c.get("cost", 0))
            cost_txt = f"{cost} 🔥"
            role_key = _get_card_role(c)
            role_txt = CARD_ROLE_LABEL.get(role_key, "⚔主力层")
            ztag = "even" if (idx_c % 2 == 1) else "odd"
            self.tree_cards.insert(
                "", "end", values=(c["name"], role_txt, cost_txt, f"({c['x']}, {c['y']})"), tags=(ztag,), **kwargs
            )

        self.edit_card_combo["values"] = card_names
        if card_names and self.var_selected_card.get() not in card_names:
            self.var_selected_card.set(card_names[0])
        elif not card_names:
            self.var_selected_card.set("")
        self._update_selected_card_hint()

    def _reload_quick_card_buttons(self):
        for w in self.quick_cards_box.winfo_children():
            w.destroy()
        cards = self.get_cur_deck().get("cards", [])
        if not cards:
            ttk.Label(
                self.quick_cards_box, text="尚未录入卡片，请先在【1.卡组卡片库】点击卡槽录入你卡组里的卡片！", foreground="gray"
            ).pack(anchor="w", padx=4, pady=4)
            return

        t = self._cur_theme()
        cur_sel = self.var_selected_card.get()
        row_frame = None
        for i, c in enumerate(cards):
            if i % 4 == 0:
                row_frame = ttk.Frame(self.quick_cards_box)
                row_frame.pack(fill="x", pady=2)
            cname = c["name"]
            is_sel = (cname == cur_sel)
            tk_icon = self._load_card_tk_icon(c.get("icon", ""))
            btn_bg = c.get("color", t["accent"]) if is_sel else t["qbtn_bg"]
            btn_fg = "#ffffff" if is_sel else t["qbtn_fg"]
            btn = tk.Button(
                row_frame,
                text=f" {cname}",
                image=tk_icon if tk_icon else "",
                compound="left",
                bg=btn_bg,
                fg=btn_fg,
                activebackground=btn_bg,
                activeforeground=btn_fg,
                relief="flat",
                bd=1 if not is_sel else 0,
                highlightthickness=1,
                highlightbackground=t["accent"] if is_sel else t["border"],
                cursor="hand2",
                font=("Microsoft YaHei", 9, "bold" if is_sel else "normal"),
                padx=6,
                pady=2,
                command=lambda n=cname: self._select_card_for_placing(n),
            )
            btn.pack(side="left", padx=3)

    def _select_card_for_placing(self, card_name: str):
        self.var_selected_card.set(card_name)
        self.click_pick_mode.set("add_place")
        if hasattr(self, "var_pick_mode_disp"):
            self.var_pick_mode_disp.set(f"当前模式：🟢加放卡({card_name})")
        self._reload_quick_card_buttons()
        self._update_selected_card_hint()
        self.log(f"已选中卡片【{card_name}】，现在直接左键点击左侧实时游戏场地，即可把【{card_name}】放到那个位置！")

    def _update_selected_card_hint(self):
        c = self.var_selected_card.get()
        self.lbl_cur_card_hint.config(text=f"画笔:{c if c else '未选'}")

    def _on_card_tree_select(self, _):
        sel = self.tree_cards.selection()
        if not sel:
            return
        idx = self.tree_cards.index(sel[0])
        cards = self.get_cur_deck().get("cards", [])
        if 0 <= idx < len(cards):
            self.var_selected_card.set(cards[idx]["name"])
            self._reload_quick_card_buttons()
            self._update_selected_card_hint()

    def _rename_card(self):
        sel = self.tree_cards.selection()
        if not sel:
            messagebox.showinfo("提示", "请先在卡片列表中选中一张卡片！")
            return
        idx = self.tree_cards.index(sel[0])
        deck = self.get_cur_deck()
        card = deck["cards"][idx]
        old_name = card["name"]
        old_cost = int(card.get("cost", 0))
        res_info = self._ask_card_name_and_cost(
            title="修改卡片名称与火苗消耗",
            prompt_hint=f"修改卡片【{old_name}】的名称或火苗消耗：",
            init_name=old_name,
            init_cost=old_cost,
        )
        if not res_info:
            return
        new_name, new_cost = res_info
        if new_name != old_name and self.get_card_by_name(new_name):
            messagebox.showwarning("提示", "该卡片名已存在！")
            return
        card["name"] = new_name
        card["cost"] = new_cost
        if new_name != old_name:
            for p in deck["placements"]:
                if p.get("card_name") == old_name:
                    p["card_name"] = new_name
            if self.var_selected_card.get() == old_name:
                self.var_selected_card.set(new_name)
        self._refresh_deck_ui()
        self.save_config()

        self.log(f"✅ 已更新卡片【{new_name}】(火苗消耗: {new_cost})")

    def _edit_card_role(self):
        """一键循环切换选中卡片的三层补阵分层：🧱基础层 → ⚡辅助层 → ⚔主力层 → 🚫不补阵"""
        sel = self.tree_cards.selection()
        if not sel:
            messagebox.showinfo("提示", "请先在【1.卡片库】中选中一张卡片！")
            return
        idx = self.tree_cards.index(sel[0])
        deck = self.get_cur_deck()
        card = deck["cards"][idx]
        cname = card["name"]
        order = ["base", "support", "main", "skip"]
        cur = _get_card_role(card)
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "main"
        card["role"] = nxt
        self._reload_cards_tree()
        children = self.tree_cards.get_children()
        if 0 <= idx < len(children):
            self.tree_cards.selection_set(children[idx])
        self.save_config()
        self.log(f"🏷 已将卡片【{cname}】补阵分层切为：{CARD_ROLE_LABEL.get(nxt, nxt)}")

    def _delete_card(self):
        sel = self.tree_cards.selection()
        if not sel:
            return
        idx = self.tree_cards.index(sel[0])
        deck = self.get_cur_deck()
        cname = deck["cards"][idx]["name"]
        if messagebox.askyesno("确认删除", f"确定从当前卡组删除卡片【{cname}】吗？"):
            del deck["cards"][idx]
            self._refresh_deck_ui()
            self.save_config()

    def _test_click_card(self):
        sel = self.tree_cards.selection()
        if not sel:
            messagebox.showinfo("提示", "请先选中一张卡片！")
            return
        idx = self.tree_cards.index(sel[0])
        c = self.get_cur_deck()["cards"][idx]
        threading.Thread(target=bg_click, args=(self.hwnd, c["x"], c["y"]), daemon=True).start()
        self.log(f"[测试点击卡片] 后台点击【{c['name']}】({c['x']}, {c['y']})")

    def _go_place_with_selected_card(self):
        sel = self.tree_cards.selection()
        if sel:
            idx = self.tree_cards.index(sel[0])
            cname = self.get_cur_deck()["cards"][idx]["name"]
            if hasattr(self, "tab_deck_cfg"):
                self.notebook.select(self.tab_deck_cfg)
            if hasattr(self, "sec_cards"):
                self.sec_cards.set_expanded(False)
            if hasattr(self, "sec_placements"):
                self.sec_placements.set_expanded(True)
            self._select_card_for_placing(cname)
        else:
            messagebox.showinfo("提示", "请先在列表中选中一张卡片！")

    # ==================== 自由放卡布阵管理逻辑 ====================
    def _resolve_step_repair_card(self, placements: list, idx_zero: int, cur_deck: dict = None) -> str:
        """
        解析某一步在【三层智能补阵】阶段实际应该补种哪张卡：
        - 显式设置了 repair_card == "__skip__" -> 返回 ""（跳过）
        - 显式设置了 repair_card -> 直接返回该指定本体卡名
        - 未手动指定时：若为【百变/幻鸡】等复制卡，自动取相邻本体卡；否则返回原卡名
        """
        if idx_zero < 0 or idx_zero >= len(placements):
            return ""
        p = placements[idx_zero]
        rc = (p.get("repair_card") or "").strip()
        if rc == "__skip__":
            return ""
        if rc:
            return rc
        cname = p.get("card_name", "")
        deck = cur_deck if cur_deck is not None else self.get_cur_deck()
        cards_by_name = {c["name"]: c for c in deck.get("cards", [])}

        def _role_of(name: str) -> str:
            c = cards_by_name.get(name)
            return _get_card_role(c) if c else _infer_card_role(name)

        if _role_of(cname) == "skip":
            return ""
        if "百变" in cname:
            for j in range(idx_zero + 1, len(placements)):
                cand = placements[j].get("card_name", "")
                if _role_of(cand) != "skip" and ("百变" not in cand) and ("幻鸡" not in cand):
                    return cand
            return ""
        if "幻鸡" in cname:
            for j in range(idx_zero - 1, -1, -1):
                cand = placements[j].get("card_name", "")
                if _role_of(cand) != "skip" and ("百变" not in cand) and ("幻鸡" not in cand):
                    return cand
            return ""
        return cname

    def _reload_place_tree(self):
        self.tree_place.delete(*self.tree_place.get_children())
        deck = self.get_cur_deck()
        placements = deck.get("placements", [])
        anc_map = {a.get("id"): a.get("name", "板块") for a in (deck.get("moving_anchors") or [])}
        for idx0, p in enumerate(placements):
            i = idx0 + 1
            en = "✅" if p.get("enabled", True) else "⏸"
            cname = p.get("card_name", "?")
            card = self.get_card_by_name(cname)
            cost = int(card.get("cost", 0)) if card else 0
            rc = (p.get("repair_card") or "").strip()
            if rc == "__skip__":
                c_disp = f"{cname}→补:跳过"
            elif rc:
                c_disp = f"{cname}→补:{rc}"
            elif ("百变" in cname) or ("幻鸡" in cname):
                auto_t = self._resolve_step_repair_card(placements, idx0, deck)
                c_disp = f"{cname}→补:{auto_t}" if auto_t else f"{cname}({cost}🔥)"
            else:
                c_disp = f"{cname}({cost}🔥)"
            anc_id = p.get("anchor_id", "")
            pos_disp = f"🛸{anc_map[anc_id]}" if anc_id in anc_map else f"({p['x']}, {p['y']})"
            ztag = "even" if (i % 2 == 0) else "odd"
            self.tree_place.insert("", "end", values=(i, en, c_disp, pos_disp, p.get("delay", 1.2)), tags=(ztag,))
        if hasattr(self, "sec_placements"):
            en_n = sum(1 for p in placements if p.get("enabled", True))
            self.sec_placements.set_summary(f"共 {len(placements)} 步（启用 {en_n}）")
        if hasattr(self, "sec_cards"):
            self.sec_cards.set_summary(f"共 {len(deck.get('cards', []))} 张卡")

    def _set_place_repair_card(self):
        """为选中放卡步骤指定【三层补阵】时实际要补种的本体卡（专门用于百变/幻鸡等复制卡！）"""
        sel = self.tree_place.selection()
        if not sel:
            messagebox.showinfo("提示", "请先在放卡步骤列表中选中一步（可右键点击对应行）！")
            return
        idx = self.tree_place.index(sel[0])
        deck = self.get_cur_deck()
        p = deck["placements"][idx]
        orig_name = p.get("card_name", "")
        cur_rc = (p.get("repair_card") or "").strip()
        card_names = [c["name"] for c in deck.get("cards", [])]

        win = tk.Toplevel(self.root)
        win.title(f"🔁 设置第 {idx+1} 步补阵替换卡")
        win.resizable(False, False)
        win.configure(bg=self._cur_theme()["card"])
        apply_win11_titlebar(win, self._cur_theme())
        win.transient(self.root)
        win.grab_set()

        body = ttk.Frame(win, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(
            body,
            text=f"第 {idx+1} 步开局放【{orig_name}】({p['x']},{p['y']})\n补阵阶段这一格应该改种哪张本体卡？",
            font=("Microsoft YaHei", 9, "bold"),
        ).pack(anchor="w", pady=(0, 8))

        OPT_AUTO = "✨ 默认（普通卡同原卡 / 百变幻鸡自动推断）"
        OPT_SKIP = "🚫 补阵跳过这一格"
        choices = [OPT_AUTO, OPT_SKIP] + card_names
        cmb = ttk.Combobox(body, values=choices, width=32, state="readonly")
        if cur_rc == "__skip__":
            cmb.set(OPT_SKIP)
        elif cur_rc in card_names:
            cmb.set(cur_rc)
        else:
            cmb.set(OPT_AUTO)
        cmb.pack(fill="x", pady=4)

        def do_ok():
            val = cmb.get()
            if val == OPT_AUTO:
                p.pop("repair_card", None)
                desc = "默认自动"
            elif val == OPT_SKIP:
                p["repair_card"] = "__skip__"
                desc = "补阵跳过"
            else:
                p["repair_card"] = val
                desc = f"补阵改种【{val}】"
            self._reload_place_tree()
            children = self.tree_place.get_children()
            if 0 <= idx < len(children):
                self.tree_place.selection_set(children[idx])
            self.save_config()
            self.log(f"🔁 第 {idx+1} 步【{orig_name}】已设为：{desc}")
            win.destroy()

        bbar = ttk.Frame(body)
        bbar.pack(fill="x", pady=(8, 0))
        ttk.Button(bbar, text="✔ 保存", command=do_ok).pack(side="left", padx=4)
        ttk.Button(bbar, text="取消", command=win.destroy).pack(side="left", padx=4)
        win.bind("<Return>", lambda _e: do_ok())
        win.bind("<Escape>", lambda _e: win.destroy())
        win.update_idletasks()
        px = self.root.winfo_x() + max(20, (self.root.winfo_width() - win.winfo_width()) // 2)
        py = self.root.winfo_y() + max(20, (self.root.winfo_height() - win.winfo_height()) // 2)
        win.geometry(f"+{px}+{py}")

    def _on_place_tree_select(self, _):
        sel = self.tree_place.selection()
        if not sel:
            return
        idx = self.tree_place.index(sel[0])
        p = self.get_cur_deck()["placements"][idx]
        self.edit_card_combo.set(p.get("card_name", ""))
        self.ent_px.delete(0, "end")
        self.ent_px.insert(0, str(p["x"]))
        self.ent_py.delete(0, "end")
        self.ent_py.insert(0, str(p["y"]))
        self.ent_delay.delete(0, "end")
        self.ent_delay.insert(0, str(p.get("delay", 1.2)))

    def _apply_place_edit(self):
        sel = self.tree_place.selection()
        if not sel:
            messagebox.showinfo("提示", "请先在放卡列表选中要修改的一行！")
            return
        idx = self.tree_place.index(sel[0])
        try:
            nx = int(self.ent_px.get().strip())
            ny = int(self.ent_py.get().strip())
            nd = float(self.ent_delay.get().strip())
        except ValueError:
            messagebox.showwarning("提示", "X、Y 坐标必须是整数，间隔必须是数字！")
            return
        new_card = self.edit_card_combo.get().strip()
        p = self.get_cur_deck()["placements"][idx]
        if new_card:
            p["card_name"] = new_card
        p["x"], p["y"], p["delay"] = nx, ny, nd
        self._reload_place_tree()
        self._redraw_canvas_overlays()
        self.save_config()
        self.log(f"✅ 已修改第 {idx+1} 步：改为点击【{p['card_name']}】放到 ({nx}, {ny})，间隔 {nd}s")

    def _batch_replace_place_card(self):
        """一键将当前方案布阵中某张旧卡的全部落点（及可选的补阵替换指向）批量替换为另一张卡"""
        deck = self.get_cur_deck()
        placements = deck.get("placements") or []
        if not placements:
            messagebox.showinfo("提示", "当前方案还没有任何放卡步骤！")
            return
        lib_names = [c["name"] for c in deck.get("cards", []) if c.get("name")]
        if not lib_names:
            messagebox.showinfo("提示", "请先在【1.卡片库】录入你要替换成的目标新卡！")
            return

        # 统计布阵与补阵替换中出现过的所有卡名（即使旧卡已从卡片库删掉也能选中替换！）
        used_counts = {}
        for p in placements:
            cn = p.get("card_name", "")
            if cn:
                used_counts[cn] = used_counts.get(cn, 0) + 1
            rc = p.get("repair_card", "")
            if rc and rc != "__skip__" and rc not in used_counts:
                used_counts[rc] = 0
        old_choices = [f"{nm}（布阵 {cnt} 步）" for nm, cnt in used_counts.items()]
        old_raw_list = list(used_counts.keys())

        # 若当前选中了某一行，自动预选该行的卡名作为“原卡片”
        default_old_idx = 0
        sel = self.tree_place.selection()
        if sel:
            s_idx = self.tree_place.index(sel[0])
            if 0 <= s_idx < len(placements):
                s_cn = placements[s_idx].get("card_name", "")
                if s_cn in old_raw_list:
                    default_old_idx = old_raw_list.index(s_cn)

        win = tk.Toplevel(self.root)
        win.title("🔄 批量换卡（一键替换某张卡的全部落点）")
        win.resizable(False, False)
        th = self._cur_theme()
        win.configure(bg=th["card"])
        apply_win11_titlebar(win, th)
        win.transient(self.root)
        win.grab_set()

        body = ttk.Frame(win, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(
            body,
            text="改卡组后无需重录坐标！将当前方案中旧卡的所有放卡点一次性换为新卡：",
            foreground=th["tip_fg"],
        ).pack(anchor="w", pady=(0, 8))

        r1 = ttk.Frame(body)
        r1.pack(fill="x", pady=4)
        ttk.Label(r1, text="要被替换的旧卡：", width=16).pack(side="left")
        var_old = tk.StringVar(value=old_choices[default_old_idx])
        cb_old = ttk.Combobox(r1, textvariable=var_old, values=old_choices, width=24, state="readonly")
        cb_old.pack(side="left", fill="x", expand=True)

        r2 = ttk.Frame(body)
        r2.pack(fill="x", pady=4)
        ttk.Label(r2, text="全部替换为新卡：", width=16).pack(side="left")
        default_new = next((n for n in lib_names if n != old_raw_list[default_old_idx]), lib_names[0])
        var_new = tk.StringVar(value=default_new)
        cb_new = ttk.Combobox(r2, textvariable=var_new, values=lib_names, width=24, state="readonly")
        cb_new.pack(side="left", fill="x", expand=True)

        var_sync_repair = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            body,
            text="同时把复制卡（百变/幻鸡）指向该旧卡的【补阵替换卡】也一并改为新卡",
            variable=var_sync_repair,
        ).pack(anchor="w", pady=(6, 4))

        def do_replace():
            oi = cb_old.current()
            if oi < 0 or oi >= len(old_raw_list):
                return
            old_nm = old_raw_list[oi]
            new_nm = var_new.get().strip()
            if not new_nm:
                return
            if old_nm == new_nm:
                messagebox.showinfo("提示", "旧卡与新卡名称相同，无需替换！", parent=win)
                return
            changed_steps = 0
            changed_repairs = 0
            sync_rep = bool(var_sync_repair.get())
            for p in placements:
                if p.get("card_name") == old_nm:
                    p["card_name"] = new_nm
                    changed_steps += 1
                if sync_rep and p.get("repair_card") == old_nm:
                    p["repair_card"] = new_nm
                    changed_repairs += 1
            self._reload_place_tree()
            self._redraw_canvas_overlays()
            self.save_config()
            extra = f"（另同步更新 {changed_repairs} 个补阵替换指向）" if changed_repairs else ""
            self.log(f"🔄 批量换卡完成：已将全部 {changed_steps} 步【{old_nm}】替换为【{new_nm}】{extra}！")
            win.destroy()

        bf = ttk.Frame(body)
        bf.pack(fill="x", pady=(10, 0))
        ttk.Button(bf, text="✔ 确认全部替换", command=do_replace).pack(side="left", padx=4)
        ttk.Button(bf, text="取消", command=win.destroy).pack(side="left", padx=4)
        win.bind("<Return>", lambda _e: do_replace())
        win.bind("<Escape>", lambda _e: win.destroy())
        win.update_idletasks()
        px = self.root.winfo_x() + max(20, (self.root.winfo_width() - win.winfo_width()) // 2)
        py = self.root.winfo_y() + max(20, (self.root.winfo_height() - win.winfo_height()) // 2)
        win.geometry(f"+{px}+{py}")

    def _move_place_step(self, delta: int):
        sel = self.tree_place.selection()
        if not sel:
            return
        idx = self.tree_place.index(sel[0])
        plist = self.get_cur_deck()["placements"]
        new_idx = idx + delta
        if 0 <= new_idx < len(plist):
            plist[idx], plist[new_idx] = plist[new_idx], plist[idx]
            self._reload_place_tree()
            items = self.tree_place.get_children()
            self.tree_place.selection_set(items[new_idx])
            self.tree_place.see(items[new_idx])
            self._redraw_canvas_overlays()
            self.save_config(silent=True)

    def _show_place_context_menu(self, event):
        row = self.tree_place.identify_row(event.y)
        if row:
            self.tree_place.selection_set(row)
            self.place_menu.tk_popup(event.x_root, event.y_root)

    def _move_place_to_index(self):
        sel = self.tree_place.selection()
        if not sel:
            messagebox.showinfo("提示", "请先选中要移动的那一步！")
            return
        idx = self.tree_place.index(sel[0])
        plist = self.get_cur_deck()["placements"]
        n = len(plist)
        target_num = simpledialog.askinteger(
            "一键移动到指定序号",
            f"当前为第 {idx+1} 步【{plist[idx]['card_name']}】\n请输入要移动到的目标序号（1 ~ {n}）：",
            initialvalue=idx + 1,
            minvalue=1,
            maxvalue=n,
        )
        if target_num is None:
            return
        new_idx = target_num - 1
        if new_idx == idx:
            return
        item = plist.pop(idx)
        plist.insert(new_idx, item)
        self._reload_place_tree()
        items = self.tree_place.get_children()
        self.tree_place.selection_set(items[new_idx])
        self.tree_place.see(items[new_idx])
        self._redraw_canvas_overlays()
        self.save_config()
        self.log(f"✅ 已将【{item['card_name']}】从第 {idx+1} 步一键移至第 {new_idx+1} 步")

    def _duplicate_place_step(self):
        sel = self.tree_place.selection()
        if not sel:
            return
        idx = self.tree_place.index(sel[0])
        plist = self.get_cur_deck()["placements"]
        dup = dict(plist[idx])
        plist.insert(idx + 1, dup)
        self._reload_place_tree()
        items = self.tree_place.get_children()
        self.tree_place.selection_set(items[idx + 1])
        self.tree_place.see(items[idx + 1])
        self._redraw_canvas_overlays()
        self.save_config()
        self.log(f"✅ 已在第 {idx+2} 步复制【{dup['card_name']}】")

    def _toggle_place_enabled(self):
        sel = self.tree_place.selection()
        if not sel:
            return
        idx = self.tree_place.index(sel[0])
        p = self.get_cur_deck()["placements"][idx]
        p["enabled"] = not p.get("enabled", True)
        self._reload_place_tree()
        self._redraw_canvas_overlays()
        self.save_config(silent=True)

    def _del_place_step(self):
        sel = self.tree_place.selection()
        if not sel:
            return
        idx = self.tree_place.index(sel[0])
        del self.get_cur_deck()["placements"][idx]
        self._reload_place_tree()
        self._redraw_canvas_overlays()
        self.save_config()

    def _test_single_place(self):
        sel = self.tree_place.selection()
        if not sel:
            messagebox.showinfo("提示", "请先在列表中选中一步放卡动作！")
            return
        idx = self.tree_place.index(sel[0])
        step = self.get_cur_deck()["placements"][idx]
        threading.Thread(target=self._exec_single_placement, args=(step,), daemon=True).start()

    def _batch_set_delay(self):
        val = simpledialog.askfloat("批量修改间隔", "请输入要统一设置给当前卡组所有放卡步骤的间隔(秒)：", initialvalue=0.6, minvalue=0.1, maxvalue=60.0)
        if val is None:
            return
        for p in self.get_cur_deck().get("placements", []):
            p["delay"] = round(float(val), 2)
        self._reload_place_tree()
        self.save_config()
        self.log(f"✅ 已将当前卡组所有放卡步骤的间隔统一设为 {val:.2f}s")

    def _open_rescale_coords_dialog(self):
        """
        一键按比例无损对齐坐标（专治换浏览器 FCBrowser -> FFBrowser 或换分辨率导致的整体等比偏移）：
        自动检测当前浏览器中的 Flash 游戏主体画框，按旧画框 -> 新画框做线性坐标映射并自动备份！
        """
        full_img = CAPTURER.capture_full(self.hwnd) if (self.hwnd and user32.IsWindow(self.hwnd)) else self.current_pil_img
        if full_img is None:
            messagebox.showinfo("提示", "请先绑定正在显示游戏画面的浏览器窗口（不要最小化）！")
            return
        new_box = auto_detect_game_viewport(full_img) or [0, 0, full_img.width, full_img.height]
        deck = self.get_cur_deck()
        old_box = deck.get("ref_viewport") or [232, 0, 2328, 1312]

        win = tk.Toplevel(self.root)
        win.title("📐 一键对齐新浏览器 / 新分辨率坐标")
        win.resizable(True, True)
        win.configure(bg=self._cur_theme()["card"])
        apply_win11_titlebar(win, self._cur_theme())
        win.transient(self.root)
        win.grab_set()

        body = ttk.Frame(win, padding=14)
        body.pack(fill="both", expand=True)

        ow, oh = old_box[2] - old_box[0], old_box[3] - old_box[1]
        nw, nh = new_box[2] - new_box[0], new_box[3] - new_box[1]
        ttk.Label(
            body,
            text=(
                f"原录入画框 (默认旧 FCBrowser)：{old_box}  ({ow}×{oh})\n"
                f"当前检测画框 (实时游戏主体)  ：{new_box}  ({nw}×{nh})\n"
                f"缩放比例：X = {nw/max(1,ow):.4f}，Y = {nh/max(1,oh):.4f}"
            ),
            foreground=self._cur_theme()["tip_fg"],
            font=("Microsoft YaHei", 9, "bold"),
        ).pack(anchor="w", pady=(0, 8))

        f_old = ttk.Frame(body)
        f_old.pack(fill="x", pady=2)
        ttk.Label(f_old, text="旧画框(x0,y0,x1,y1):", width=18).pack(side="left")
        e_old = ttk.Entry(f_old, width=26)
        e_old.insert(0, ",".join(str(v) for v in old_box))
        e_old.pack(side="left", fill="x", expand=True)

        f_new = ttk.Frame(body)
        f_new.pack(fill="x", pady=2)
        ttk.Label(f_new, text="新画框(x0,y0,x1,y1):", width=18).pack(side="left")
        e_new = ttk.Entry(f_new, width=26)
        e_new.insert(0, ",".join(str(v) for v in new_box))
        e_new.pack(side="left", fill="x", expand=True)

        var_do_board = tk.BooleanVar(value=True)
        var_do_cards = tk.BooleanVar(value=True)
        var_do_global = tk.BooleanVar(value=False)
        ttk.Checkbutton(body, text="对齐当前方案的【放卡落点 + 开局角色点 + 进图点】", variable=var_do_board).pack(anchor="w", pady=2)
        ttk.Checkbutton(body, text="同时对齐当前方案的【顶部卡槽坐标】（若该号卡槽总数不同，可对齐后再微调卡槽）", variable=var_do_cards).pack(anchor="w", pady=2)
        ttk.Checkbutton(body, text="同时对齐全局【火苗监测区 + 通用收尾步骤】（切去新浏览器首次勾选一次即可！）", variable=var_do_global).pack(anchor="w", pady=2)

        def do_apply():
            try:
                ob = [int(x.strip()) for x in e_old.get().split(",")]
                nb = [int(x.strip()) for x in e_new.get().split(",")]
                if len(ob) != 4 or len(nb) != 4 or ob[2] <= ob[0] or ob[3] <= ob[1] or nb[2] <= nb[0] or nb[3] <= nb[1]:
                    raise ValueError("画框格式需为 x0,y0,x1,y1 且宽高 > 0")
            except Exception as ex:
                messagebox.showwarning("格式错误", str(ex), parent=win)
                return

            # 转换前自动备份一份配置
            try:
                if os.path.isfile(CONFIG_FILE):
                    ts = time.strftime("%Y%m%d_%H%M%S")
                    shutil.copy2(CONFIG_FILE, os.path.join(BACKUP_DIR, f"before_rescale_{ts}.json"))
            except Exception:
                pass

            def _map_xy(x, y):
                nx = int(round(nb[0] + (x - ob[0]) * (nb[2] - nb[0]) / (ob[2] - ob[0])))
                ny = int(round(nb[1] + (y - ob[1]) * (nb[3] - nb[1]) / (ob[3] - ob[1])))
                return nx, ny

            if var_do_board.get():
                for p in deck.get("placements", []):
                    p["x"], p["y"] = _map_xy(p["x"], p["y"])
                hero = deck.get("hero")
                if hero and "x" in hero and "y" in hero:
                    hero["x"], hero["y"] = _map_xy(hero["x"], hero["y"])
                for e in deck.get("enter_clicks", []):
                    e["x"], e["y"] = _map_xy(e["x"], e["y"])
            if var_do_cards.get():
                for c in deck.get("cards", []):
                    c["x"], c["y"] = _map_xy(c["x"], c["y"])
                d_roi = deck.get("fire_ocr_roi")
                if d_roi and len(d_roi) == 4:
                    x0, y0 = _map_xy(d_roi[0], d_roi[1])
                    x1, y1 = _map_xy(d_roi[2], d_roi[3])
                    deck["fire_ocr_roi"] = [x0, y0, x1, y1]
            if var_do_global.get():
                roi = self.config.get("fire_ocr_roi")
                if roi and len(roi) == 4:
                    x0, y0 = _map_xy(roi[0], roi[1])
                    x1, y1 = _map_xy(roi[2], roi[3])
                    self.config["fire_ocr_roi"] = [x0, y0, x1, y1]
                for fstep in self.config.get("finish_extra_clicks", []):
                    fstep["x"], fstep["y"] = _map_xy(fstep["x"], fstep["y"])
                self.config["ref_viewport"] = nb

            deck["ref_viewport"] = nb
            self.config["preview_crop"] = nb
            self._update_crop_btn_label()
            self._refresh_deck_ui()
            self._reload_finish_tree()
            self._redraw_canvas_overlays()
            self.save_config()
            self.log(f"📐 已按画框 {ob} -> {nb} 一键完成坐标比例对齐（原配置已自动备份至 backups/）！")
            win.destroy()

        bf = ttk.Frame(body)
        bf.pack(pady=10)
        ttk.Button(bf, text="✔ 立即一键对齐", command=do_apply).pack(side="left", padx=8)
        ttk.Button(bf, text="取消", command=win.destroy).pack(side="left", padx=8)

    def _update_fire_cfg(self):
        opts = self.get_cur_options()
        opts["auto_collect_fire"] = bool(self.var_auto_fire.get())
        opts["wait_for_fire"] = bool(self.var_wait_fire.get())
        opts["verify_placed"] = bool(self.var_verify_placed.get())
        opts["loop_placements"] = bool(self.var_loop_place.get())
        opts["continue_resets_battle"] = bool(self.var_continue_resets.get())
        if hasattr(self, "var_moving_tiles"):
            opts["moving_tiles_mode"] = bool(self.var_moving_tiles.get())
        self._refresh_moving_anchors_ui()
        if hasattr(self, "sec_fire_opts"):
            tags = []
            if opts["verify_placed"]:
                tags.append("验亮✓")
            if opts["wait_for_fire"]:
                tags.append("等火✓")
            if opts["loop_placements"]:
                tags.append("补阵✓")
            if opts["auto_collect_fire"]:
                tags.append("扫火✓")
            self.sec_fire_opts.set_summary(" ".join(tags) if tags else "全部未开")
        self.save_config(silent=True)

    # ==================== 进图 & 收尾列表逻辑（均已按关卡方案彻底独立） ====================
    def _reload_enter_tree(self):
        self.tree_enter.delete(*self.tree_enter.get_children())
        for idx_e, item in enumerate(self.get_cur_deck().get("enter_clicks", [])):
            ztag = "even" if (idx_e % 2 == 1) else "odd"
            self.tree_enter.insert("", "end", values=(item["name"], item["x"], item["y"], item["delay"]), tags=(ztag,))

    def _del_enter_step(self):
        sel = self.tree_enter.selection()
        if sel:
            idx = self.tree_enter.index(sel[0])
            del self.get_cur_deck()["enter_clicks"][idx]
            self._reload_enter_tree()
            self.save_config()

    def _test_run_enter(self):
        threading.Thread(target=self._exec_enter_sequence, daemon=True).start()

    def _reload_finish_tree(self):
        self.tree_finish.delete(*self.tree_finish.get_children())
        for idx_f, item in enumerate(self.config.get("finish_extra_clicks", [])):
            ztag = "even" if (idx_f % 2 == 1) else "odd"
            self.tree_finish.insert("", "end", values=(item["name"], item["x"], item["y"], item["delay"]), tags=(ztag,))

    def _edit_finish_delay(self):
        sel = self.tree_finish.selection()
        if not sel:
            messagebox.showinfo("提示", "请先在收尾列表选中一行！")
            return
        idx = self.tree_finish.index(sel[0])
        item = self.config["finish_extra_clicks"][idx]
        val = simpledialog.askfloat(
            "修改等待时间",
            f"步骤【{item['name']}】点击后的等待秒数：\n（例如“开始洗牌”后建议等 4.5 秒，“翻牌”后建议等 2.0 秒）",
            initialvalue=float(item.get("delay", 1.5)),
            minvalue=0.1,
            maxvalue=30.0,
        )
        if val is not None:
            item["delay"] = round(float(val), 2)
            self._reload_finish_tree()
            self.save_config()

    def _del_finish_step(self):
        sel = self.tree_finish.selection()
        if sel:
            idx = self.tree_finish.index(sel[0])
            del self.config["finish_extra_clicks"][idx]
            self._reload_finish_tree()
            self.save_config()

    def _test_run_finish(self):
        threading.Thread(target=self._exec_finish_sequence, daemon=True).start()

    # ==================== 账号管理、独立 FFBrowser 启动 & 后台自动登录 ====================
    def _get_login_points(self) -> dict:
        pts = self.config.setdefault("login_points", {})
        pts.setdefault("open_xy", None)
        pts.setdefault("tab_xy", None)
        pts.setdefault("user_xy", None)
        pts.setdefault("pass_xy", None)
        pts.setdefault("submit_xy", None)
        pts.setdefault("after_clicks", [])
        return pts

    def _choose_ffbrowser_path(self):
        path = filedialog.askopenfilename(
            title="选择完整版 Flash 浏览器 (FFBrowser.exe)",
            filetypes=[("浏览器程序 (*.exe)", "*.exe"), ("所有文件", "*.*")],
        )
        if not path:
            return
        self.config["ffbrowser_path"] = path
        if self._widget_alive(getattr(self, "lbl_ff_path", None)):
            self.lbl_ff_path.config(text=f"浏览器: {os.path.basename(path)}")
        self.save_config()
        self.log(f"✅ 已设置浏览器路径: {path}")

    def _save_login_url(self):
        url = (self.var_login_url.get() if hasattr(self, "var_login_url") else "").strip() or DEFAULT_LOGIN_URL
        self.var_login_url.set(url)
        self.config["login_url"] = url
        self.save_config()
        self.log(f"✅ 已保存登录网址: {url}")

    def _save_auto_login_flag(self):
        self.config["auto_login_on_bot"] = bool(self.var_auto_login_bot.get())
        if hasattr(self, "var_auto_reopen_disconnect"):
            self.config["auto_reopen_on_disconnect"] = bool(self.var_auto_reopen_disconnect.get())
        self._refresh_login_pts_label()
        self.save_config(silent=True)

    def _refresh_login_pts_label(self):
        if not hasattr(self, "lbl_login_pts"):
            return
        pts = self._get_login_points()
        o = f"({pts['open_xy'][0]},{pts['open_xy'][1]})" if pts.get("open_xy") else "可选"
        tb = f"({pts['tab_xy'][0]},{pts['tab_xy'][1]})" if pts.get("tab_xy") else "可选"
        u = f"({pts['user_xy'][0]},{pts['user_xy'][1]})" if pts.get("user_xy") else "未设"
        p = f"({pts['pass_xy'][0]},{pts['pass_xy'][1]})" if pts.get("pass_xy") else "未设"
        s = f"({pts['submit_xy'][0]},{pts['submit_xy'][1]})" if pts.get("submit_xy") else "未设"
        ac = len(pts.get("after_clicks") or [])
        tpl_ok = "已录" if os.path.exists(os.path.join(TEMPLATE_DIR, "stage_login.png")) else "未录"
        disc_on = "✓" if self.config.get("auto_reopen_on_disconnect", True) else "关"
        self.lbl_login_pts.config(text=f"弹:{o}|切:{tb}|账:{u}|密:{p}|登:{s}|服:{ac}|模:{tpl_ok}|掉线重开:{disc_on}")
        if hasattr(self, "sec_login_pts"):
            done_cnt = sum(1 for k in ("user_xy", "pass_xy", "submit_xy") if pts.get(k))
            self.sec_login_pts.set_summary(f"掉线重开:{disc_on} | 点位:{done_cnt}/3")

    def _clear_login_after_clicks(self):
        pts = self._get_login_points()
        pts["after_clicks"] = []
        self._refresh_login_pts_label()
        self.save_config()
        self.log("已清空登录后进服点击步骤。")

    def _reload_accounts_tree(self):
        if not hasattr(self, "tree_accounts"):
            return
        prev_sw = self._switching_account
        self._switching_account = True
        try:
            self.tree_accounts.delete(*self.tree_accounts.get_children())
            accs = self.config.setdefault("accounts", [])
            active_id = self.config.get("active_account_id", "")
            with self._runs_lock:
                running_ids = set(self._active_runs.keys())
            sel_iid = None
            role_disp = {"host": "👑房主", "member": "🙋队员", "solo": "单刷"}
            for i, a in enumerate(accs):
                if "role" not in a:
                    a["role"] = "host" if i == 0 else "member"
                if "team_enabled" not in a:
                    a["team_enabled"] = (i < 2)
                pwd_status = "🔒已存" if a.get("password_enc") else "未填"
                r_txt = role_disp.get(a.get("role", "member"), "🙋队员")
                t_txt = "✅" if a.get("team_enabled", False) else "—"
                disp_name = a.get("name", "")
                if a.get("id", "") in running_ids:
                    disp_name = f"🟢 {disp_name}"
                ztag = "even" if (i % 2 == 1) else "odd"
                iid = self.tree_accounts.insert(
                    "", "end",
                    values=(disp_name, a.get("username", ""), r_txt, t_txt, pwd_status),
                    tags=(ztag,),
                )
                if a.get("id") == active_id:
                    sel_iid = iid
            children = self.tree_accounts.get_children()
            if sel_iid:
                self.tree_accounts.selection_set(sel_iid)
            elif children:
                self.tree_accounts.selection_set(children[0])
                self.config["active_account_id"] = accs[0].get("id", "")
        finally:
            self._switching_account = prev_sw

    def _cycle_account_role(self):
        acc, idx = self._get_selected_account()
        if not acc:
            messagebox.showinfo("提示", "请先在账号列表中选中一个账号！")
            return
        order = ["host", "member", "solo"]
        cur = acc.get("role", "member")
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "host"
        acc["role"] = nxt
        labels = {"host": "👑房主（等队员准备后再点开始）", "member": "🙋队员（回房先点准备通知房主）", "solo": "单刷（独立开战）"}
        self._reload_accounts_tree()
        children = self.tree_accounts.get_children()
        if 0 <= idx < len(children):
            self.tree_accounts.selection_set(children[idx])
        self.save_config()
        self.log(f"👑 已将账号【{acc.get('name', '')}】组队角色设为：{labels[nxt]}")

    def _toggle_account_team_enabled(self):
        acc, idx = self._get_selected_account()
        if not acc:
            messagebox.showinfo("提示", "请先在账号列表中选中一个账号！")
            return
        acc["team_enabled"] = not bool(acc.get("team_enabled", False))
        self._reload_accounts_tree()
        children = self.tree_accounts.get_children()
        if 0 <= idx < len(children):
            self.tree_accounts.selection_set(children[idx])
        self.save_config()
        state = "已加入组队联刷" if acc["team_enabled"] else "已移出组队联刷"
        self.log(f"☑ 账号【{acc.get('name', '')}】{state}。")

    def _get_selected_account(self):
        accs = self.config.setdefault("accounts", [])
        if not accs:
            return None, -1
        if hasattr(self, "tree_accounts"):
            sel = self.tree_accounts.selection()
            if sel:
                idx = self.tree_accounts.index(sel[0])
                if 0 <= idx < len(accs):
                    return accs[idx], idx
        active_id = self.config.get("active_account_id", "")
        for i, a in enumerate(accs):
            if a.get("id") == active_id:
                return a, i
        return accs[0], 0

    def _switch_to_account_window(self, acc: dict, warn_if_missing: bool = False) -> bool:
        """按账号的独立目录名精准定位并切换左侧实时预览到该账号的 FFBrowser 窗口"""
        if not acc:
            return False
        target_prof = _safe_profile_dirname(acc.get("profile_dir") or acc.get("id") or "").lower()
        pmap = self._get_profile_to_name_map()
        cands = find_fcbrowser_windows(pmap)
        matched = [i for i, c in enumerate(cands) if c[3] == target_prof]
        if not matched:
            if warn_if_missing:
                self.log(f"⏳ 账号【{acc.get('name', '')}】的独立浏览器尚未打开，请先点【🚀启动独立FFBrowser】！")
            return False
        best_idx = max(matched, key=lambda i: cands[i][2])
        best_hwnd = cands[best_idx][0]
        self.win_candidates = cands
        self.win_combo["values"] = [desc for _, desc, _, _ in cands]
        self.win_combo.current(best_idx)
        changed = (best_hwnd != self.hwnd)
        self.hwnd = best_hwnd
        self._auto_crop_tried = False
        CAPTURER.reset_cache(best_hwnd)
        cls = get_class_name(best_hwnd)
        self.lbl_hwnd.config(text=f"当前账号【{acc.get('name', '')}】HWND: {best_hwnd} ({cls})")
        if changed or warn_if_missing:
            self.refresh_preview()
            self.log(f"👁 已将实时画面切换到账号【{acc.get('name', '')}】(HWND={best_hwnd})")
        return True

    def _view_selected_account_window(self):
        acc, _ = self._get_selected_account()
        if not acc:
            messagebox.showinfo("提示", "请先在账号列表中选中一个账号！")
            return
        self._switch_to_account_window(acc, warn_if_missing=True)

    def _sync_account_combo_ui(self):
        if not hasattr(self, "account_combo"):
            return
        accs = self.config.get("accounts") or []
        if not accs:
            self.account_combo["values"] = ["默认"]
            self.var_active_account.set("默认")
            return
        labels = [a.get("name") or a.get("username") or a.get("id", "") for a in accs]
        self.account_combo["values"] = labels
        aid = self.config.get("active_account_id", "")
        sel_idx = 0
        for i, a in enumerate(accs):
            if a.get("id") == aid:
                sel_idx = i
                break
        self.config["active_account_id"] = accs[sel_idx].get("id", "")
        self.var_active_account.set(labels[sel_idx])

    def _on_account_combo_select(self, _):
        accs = self.config.get("accounts") or []
        if not accs:
            return
        idx = self.account_combo.current()
        if 0 <= idx < len(accs):
            self._switch_active_account(accs[idx].get("id", ""), switch_window=True)

    def _switch_active_account(self, acc_id: str, switch_window: bool = True):
        """切换当前活动账号：联动切换该账号专属卡组库 + 同步下拉框/列表选中 + 切换左侧实时画面"""
        if self._switching_account:
            return
        accs = self.config.get("accounts") or []
        target_idx = -1
        for i, a in enumerate(accs):
            if a.get("id") == acc_id:
                target_idx = i
                break
        if target_idx < 0:
            return
        self._switching_account = True
        try:
            # 切走前先记住旧账号的当前方案
            _, old_owner, _ = self._get_active_decks_store()
            old_owner["active_deck"] = self.var_active_deck.get()

            acc = accs[target_idx]
            self.config["active_account_id"] = acc.get("id", "")
            self._sync_account_combo_ui()
            if hasattr(self, "tree_accounts"):
                children = self.tree_accounts.get_children()
                if 0 <= target_idx < len(children):
                    self.tree_accounts.selection_set(children[target_idx])
                    self.tree_accounts.see(children[target_idx])

            decks = acc.setdefault("decks", {"默认关卡": _make_blank_deck()})
            if not decks:
                decks["默认关卡"] = _make_blank_deck()
            nxt_deck = acc.get("active_deck", "")
            if nxt_deck not in decks:
                nxt_deck = next(iter(decks.keys()))
            self.var_active_deck.set(nxt_deck)
            self._refresh_deck_ui()
            self.save_config(silent=True)
            if switch_window:
                self._switch_to_account_window(acc, warn_if_missing=False)
            self._sync_target_clears_ui()
            self._refresh_stage_catalog_ui()
            self._refresh_stage_plan_ui()
            self._refresh_run_buttons(refresh_tree=False)
            self.log(f"👤 已切换到账号【{acc.get('name', '')}】专属卡组库（当前方案：{nxt_deck}，共 {len(decks)} 套方案）")
        finally:
            self._switching_account = False

    def _on_account_select(self, _):
        if self._switching_account:
            return
        acc, _ = self._get_selected_account()
        if acc and acc.get("id") != self.config.get("active_account_id"):
            self._switch_active_account(acc.get("id", ""), switch_window=True)
        elif acc:
            self._switch_to_account_window(acc, warn_if_missing=False)

    def _copy_deck_from_other_account(self):
        """跨账号复制卡组方案：把任意账号的某套关卡卡组与布阵完整复制到当前选中账号"""
        accs = self.config.get("accounts") or []
        if len(accs) < 2:
            messagebox.showinfo("提示", "请先添加至少 2 个账号，才能跨账号复制卡组！")
            return
        cur_decks, cur_owner, cur_name = self._get_active_decks_store()
        cur_id = cur_owner.get("id", "")

        choices = []
        for a in accs:
            if a.get("id") == cur_id:
                continue
            aname = a.get("name", "")
            for dname, ddata in (a.get("decks") or {}).items():
                choices.append((f"【{aname}】-> {dname} ({len(ddata.get('cards', []))}卡/{len(ddata.get('placements', []))}步)", a, dname, ddata))
        if not choices:
            messagebox.showinfo("提示", "其他账号下暂时没有可复制的卡组方案！")
            return

        win = tk.Toplevel(self.root)
        win.title(f"跨账号复制卡组到【{cur_name}】")
        win.resizable(True, True)
        win.configure(bg=self._cur_theme()["card"])
        apply_win11_titlebar(win, self._cur_theme())
        win.transient(self.root)
        win.grab_set()

        body = ttk.Frame(win, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"选择要复制到账号【{cur_name}】的源方案：", foreground=self._cur_theme()["tip_fg"]).pack(anchor="w", pady=4)
        var_src = tk.StringVar(value=choices[0][0])
        cb = ttk.Combobox(body, textvariable=var_src, values=[c[0] for c in choices], width=42, state="readonly")
        cb.pack(fill="x", pady=4)

        f2 = ttk.Frame(body)
        f2.pack(fill="x", pady=6)
        ttk.Label(f2, text="新方案名称:").pack(side="left")
        e_new = ttk.Entry(f2, width=22)
        e_new.insert(0, choices[0][2])
        e_new.pack(side="left", fill="x", expand=True, padx=4)

        def _on_src(_):
            idx = cb.current()
            if 0 <= idx < len(choices):
                e_new.delete(0, "end")
                e_new.insert(0, choices[idx][2])

        cb.bind("<<ComboboxSelected>>", _on_src)

        def do_copy():
            idx = cb.current()
            if idx < 0:
                return
            _, src_acc, src_dname, src_data = choices[idx]
            new_nm = e_new.get().strip() or src_dname
            if new_nm in cur_decks and not messagebox.askyesno("覆盖确认", f"当前账号【{cur_name}】已有方案【{new_nm}】，是否覆盖？", parent=win):
                return
            cur_decks[new_nm] = copy.deepcopy(src_data)
            self.var_active_deck.set(new_nm)
            self._refresh_deck_ui()
            self.save_config()
            self.log(f"📋 已从账号【{src_acc.get('name', '')}】复制方案【{src_dname}】到当前账号【{cur_name}】->【{new_nm}】！")
            win.destroy()

        bf = ttk.Frame(body)
        bf.pack(pady=8)
        ttk.Button(bf, text="✔ 确认复制", command=do_copy).pack(side="left", padx=8)
        ttk.Button(bf, text="取消", command=win.destroy).pack(side="left", padx=8)

    def _import_legacy_version_data(self):
        """一键继承旧版本文件夹的全部个人数据（配置、模板、卡片图标、火苗字形、可选独立浏览器目录），更新版本零重录！"""
        src_dir = filedialog.askdirectory(title="请选择旧版刷关模拟器文件夹（包含 meishi_config.json）")
        if not src_dir:
            return
        if os.path.abspath(src_dir) == os.path.abspath(DATA_DIR):
            messagebox.showinfo("提示", "你选择的就是当前正在使用的本机数据目录，无需导入。")
            return
        src_cfg = os.path.join(src_dir, "meishi_config.json")
        if not os.path.isfile(src_cfg):
            messagebox.showwarning("提示", "所选文件夹里没有找到 meishi_config.json，请确认选对了旧版目录！")
            return
        if not messagebox.askyesno(
            "确认一键继承旧版数据",
            f"将从以下目录无损导入配置、识别模板、卡片图标与火苗字形库到本机固定数据目录：\n{src_dir}\n  -> {DATA_DIR}\n\n"
            "导入前会自动把当前配置备份到 backups/ 目录，确认继续？",
        ):
            return
        try:
            # 1. 自动备份当前配置
            if os.path.isfile(CONFIG_FILE):
                ts = time.strftime("%Y%m%d_%H%M%S")
                shutil.copy2(CONFIG_FILE, os.path.join(BACKUP_DIR, f"before_migrate_{ts}.json"))

            # 2. 复制配置文件与资源文件夹（跳过浏览器锁文件防报错）
            ign = shutil.ignore_patterns("LOCK", "lockfile", "*.tmp", "SingletonLock", "SingletonCookie", "SingletonSocket")
            shutil.copy2(src_cfg, CONFIG_FILE)
            copied_items = ["meishi_config.json"]
            for sub in ("meishi_templates", "card_icons", "fire_digits"):
                s_sub = os.path.join(src_dir, sub)
                d_sub = os.path.join(DATA_DIR, sub)
                if os.path.isdir(s_sub):
                    shutil.copytree(s_sub, d_sub, dirs_exist_ok=True, ignore=ign)
                    copied_items.append(sub + "/")

            s_ff = os.path.join(src_dir, "ff_profiles")
            if os.path.isdir(s_ff) and os.listdir(s_ff):
                if messagebox.askyesno("浏览器登录态", "旧版文件夹中检测到 ff_profiles（多账号登录态目录），是否一并复制过来？"):
                    shutil.copytree(s_ff, FF_PROFILE_ROOT, dirs_exist_ok=True, ignore=ign)
                    copied_items.append("ff_profiles/")

            # 3. 实时重载内存配置与界面
            self.config = self.load_config()
            self._icon_refs.clear()
            FIRE_OCR.reload_custom_templates()
            self._reload_accounts_tree()
            self._sync_account_combo_ui()
            self._refresh_deck_ui()
            self._reload_finish_tree()
            self._refresh_template_status()
            self._refresh_login_pts_label()
            self._apply_ui_theme(self.config.get("ui_theme", self.ui_theme_key), save=False)
            self.save_config(silent=True)
            self.log(f"✅ 已成功继承旧版全部数据（{', '.join(copied_items)}），无需重新录入任何内容！")
            messagebox.showinfo("继承成功", f"已成功导入：{', '.join(copied_items)}\n全部卡组、模板、图标与设置已立刻生效！")
        except Exception as e:
            messagebox.showerror("继承失败", f"导入旧版数据时出错：\n{e}")

    def _ask_account_dialog(self, title: str, init_name="", init_user="", init_pass="", init_profile=""):
        res = []
        win = tk.Toplevel(self.root)
        win.title(title)
        win.resizable(True, True)
        win.configure(bg=self._cur_theme()["card"])
        apply_win11_titlebar(win, self._cur_theme())
        win.transient(self.root)
        win.grab_set()

        body = ttk.Frame(win, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(
            body,
            text="密码使用本机 Windows DPAPI 加密保存（仅当前电脑当前系统账户可解密）",
            foreground=self._cur_theme()["tip_fg"],
        ).pack(pady=(0, 8))

        def _row(label_txt, init_val, show_char=""):
            f = ttk.Frame(body)
            f.pack(fill="x", pady=4)
            ttk.Label(f, text=label_txt, width=10).pack(side="left")
            ent = ttk.Entry(f, width=26, show=show_char)
            ent.insert(0, init_val)
            ent.pack(side="left", fill="x", expand=True)
            return ent

        e_name = _row("账号备注:", init_name)
        e_user = _row("7k7k账号:", init_user)
        e_pass = _row("登录密码:", init_pass, show_char="*")
        e_prof = _row("独立目录:", init_profile)

        def ok(_=None):
            nm = e_name.get().strip() or e_user.get().strip()
            us = e_user.get().strip()
            pw = e_pass.get()
            pf = _safe_profile_dirname(e_prof.get().strip() or nm or f"acc_{int(time.time())}")
            if not us:
                messagebox.showwarning("提示", "请填写 7k7k 登录账号！", parent=win)
                return
            res.append((nm, us, pw, pf))
            win.destroy()

        bf = ttk.Frame(body)
        bf.pack(pady=10)
        ttk.Button(bf, text="✔ 保存", command=ok).pack(side="left", padx=8)
        ttk.Button(bf, text="取消", command=win.destroy).pack(side="left", padx=8)
        e_name.focus_set()
        win.bind("<Return>", ok)
        self.root.wait_window(win)
        return res[0] if res else None

    def _add_account(self):
        accs = self.config.setdefault("accounts", [])
        n = len(accs) + 1
        info = self._ask_account_dialog("新增 7k7k 账号", init_name=f"账号{n}", init_profile=f"acc_{n}")
        if not info:
            return
        nm, us, pw, pf = info
        acc_id = f"acc_{int(time.time() * 1000)}"
        # 若这是新增的第一个账号，自动平滑继承此前录好的全部全局卡组；后续新账号获得各自独立的干净卡组库
        if len(accs) == 0 and self.config.get("decks"):
            init_decks = copy.deepcopy(self.config["decks"])
            init_active = self.var_active_deck.get() if self.var_active_deck.get() in init_decks else next(iter(init_decks.keys()))
        else:
            init_decks = {"默认关卡": _make_blank_deck()}
            init_active = "默认关卡"
        accs.append({
            "id": acc_id,
            "name": nm,
            "username": us,
            "password_enc": encrypt_secret(pw) if pw else "",
            "profile_dir": pf,
            "decks": init_decks,
            "active_deck": init_active,
        })
        self._reload_accounts_tree()
        self._switch_active_account(acc_id, switch_window=False)
        self.save_config()
        self.log(f"✅ 已新增账号【{nm}】({us})，已分配独立卡组库与目录 ff_profiles/{pf}")

    def _edit_account(self):
        acc, idx = self._get_selected_account()
        if not acc:
            messagebox.showinfo("提示", "请先在账号列表中选中一个账号！")
            return
        cur_pwd = decrypt_secret(acc.get("password_enc", ""))
        info = self._ask_account_dialog(
            f"编辑账号【{acc.get('name', '')}】",
            init_name=acc.get("name", ""),
            init_user=acc.get("username", ""),
            init_pass=cur_pwd,
            init_profile=acc.get("profile_dir", ""),
        )
        if not info:
            return
        nm, us, pw, pf = info
        acc["name"] = nm
        acc["username"] = us
        acc["password_enc"] = encrypt_secret(pw) if pw else ""
        acc["profile_dir"] = pf
        self._reload_accounts_tree()
        self._sync_account_combo_ui()
        self.save_config()
        self.log(f"✅ 已更新账号【{nm}】({us}) 加密配置。")

    def _delete_account(self):
        acc, idx = self._get_selected_account()
        if not acc:
            return
        if messagebox.askyesno("确认删除", f"确定删除账号【{acc.get('name', '')}】及其名下卡组吗？（不会删掉其浏览器缓存目录）"):
            del self.config["accounts"][idx]
            self._reload_accounts_tree()
            self._sync_account_combo_ui()
            if self.config["accounts"]:
                self._switch_active_account(self.config["accounts"][0].get("id", ""), switch_window=False)
            else:
                self._refresh_deck_ui()
            self.save_config()

    def _launch_account_browser_process(self, acc: dict, auto_switch_ui: bool = True):
        """启动指定账号的独立 FFBrowser 进程并自动最大化，返回 (ok, proc_or_errmsg)"""
        if not acc:
            return False, "未指定账号"
        exe = detect_ffbrowser_exe(self.config.get("ffbrowser_path", ""))
        if not exe:
            return False, "未找到 FFBrowser.exe，请先点【📂选浏览器】选择完整版 Flash 浏览器程序！"
        self.config["ffbrowser_path"] = exe
        if self._widget_alive(getattr(self, "lbl_ff_path", None)):
            self.root.after(0, lambda e=exe: self.lbl_ff_path.config(text=f"浏览器: {os.path.basename(e)}") if self._widget_alive(getattr(self, "lbl_ff_path", None)) else None)
        url = (
            (self.var_login_url.get().strip() if hasattr(self, "var_login_url") else "")
            or self.config.get("login_url")
            or DEFAULT_LOGIN_URL
        )
        self.config["login_url"] = url
        prof_dir = os.path.join(FF_PROFILE_ROOT, _safe_profile_dirname(acc.get("profile_dir") or acc.get("id") or "acc_1"))
        os.makedirs(prof_dir, exist_ok=True)
        # 提前关闭“设为默认浏览器”检查，防止顶部弹出白条把登录框与游戏坐标整体顶歪！
        try:
            def_dir = os.path.join(prof_dir, "Default")
            os.makedirs(def_dir, exist_ok=True)
            pref_path = os.path.join(def_dir, "Preferences")
            prefs = {}
            if os.path.isfile(pref_path):
                with open(pref_path, "r", encoding="utf-8") as f:
                    prefs = json.load(f)
            prefs.setdefault("browser", {})["check_default_browser"] = False
            prefs["browser"]["show_home_button"] = False
            with open(pref_path, "w", encoding="utf-8") as f:
                json.dump(prefs, f, ensure_ascii=False)
        except Exception:
            pass

        cmd = [
            exe,
            f"--user-data-dir={prof_dir}",
            "--no-proxy-server",
            "--start-maximized",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-infobars",
            "--disable-session-crashed-bubble",
            "--disable-background-timer-throttling",
            "--disable-backgrounding-occluded-windows",
            "--disable-renderer-backgrounding",
            "--disable-features=CalculateNativeWinOcclusion,IntensiveWakeUpThrottling,UseEcoQoSForBackgroundProcess",
            "--new-window",
            url,
        ]
        try:
            proc = subprocess.Popen(cmd)
            self.log(f"🚀 已启动账号【{acc['name']}】的独立 FFBrowser（目录: ff_profiles/{os.path.basename(prof_dir)}，已屏蔽默认浏览器提示条 + 自动最大化）！")

            def _ensure_max(pid_target=proc.pid):
                for _ in range(14):
                    time.sleep(0.4)
                    found_h = []
                    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HWND, wintypes.LPARAM)

                    def _cb(h, __):
                        if user32.IsWindowVisible(h):
                            p = wintypes.DWORD()
                            user32.GetWindowThreadProcessId(h, ctypes.byref(p))
                            if p.value == pid_target and "Chrome_WidgetWin" in get_class_name(h):
                                found_h.append(h)
                        return 1

                    user32.EnumWindows(WNDENUMPROC(_cb), 0)
                    if found_h:
                        user32.ShowWindow(found_h[0], SW_MAXIMIZE)
                        if auto_switch_ui:
                            time.sleep(0.5)
                            self.root.after(0, lambda a=acc: self._switch_to_account_window(a, warn_if_missing=False))
                        return

            threading.Thread(target=_ensure_max, daemon=True).start()
            return True, proc
        except Exception as e:
            return False, str(e)

    def _launch_selected_account_browser(self):
        acc, _ = self._get_selected_account()
        if not acc:
            messagebox.showinfo("提示", "请先点【➕加账号】添加一个 7k7k 账号！")
            return
        ok, res = self._launch_account_browser_process(acc, auto_switch_ui=True)
        if not ok:
            messagebox.showwarning("启动失败", str(res))

    def _close_account_browser(self, acc: dict = None, hwnd: int = 0) -> bool:
        """精准关闭指定账号对应的 FFBrowser 浏览器窗口与进程（严禁波及其他同时运行的账号！）"""
        WM_CLOSE = 0x0010
        root_h = 0
        root_pid = 0
        if hwnd and user32.IsWindow(hwnd):
            root_h = user32.GetAncestor(hwnd, 2) or hwnd
            p = wintypes.DWORD()
            user32.GetWindowThreadProcessId(root_h, ctypes.byref(p))
            root_pid = int(p.value or 0)
            try:
                user32.PostMessageW(root_h, WM_CLOSE, 0, 0)
            except Exception:
                pass

        # 等待最多 2.2 秒让浏览器优雅退出并释放缓存锁
        deadline = time.time() + 2.2
        while root_h and user32.IsWindow(root_h) and time.time() < deadline:
            time.sleep(0.2)

        # 按该账号独立配置目录名精确清理残留子进程（绝不误杀其他账号的 FFBrowser！）
        prof_marker = ""
        if isinstance(acc, dict):
            prof_name = _safe_profile_dirname(acc.get("profile_dir") or acc.get("id") or "")
            if prof_name:
                prof_marker = os.path.normpath(os.path.join(FF_PROFILE_ROOT, prof_name)).lower()

        killed = 0
        for proc in psutil.process_iter(["pid", "name", "cmdline"]):
            try:
                pname = (proc.info.get("name") or "").lower()
                if pname not in ("ffbrowser.exe", "fcbrowser.exe"):
                    continue
                matched = False
                if prof_marker:
                    cmd_str = " ".join(proc.info.get("cmdline") or []).lower()
                    if prof_marker in os.path.normpath(cmd_str) or prof_marker.replace("\\", "/") in cmd_str.replace("\\", "/"):
                        matched = True
                elif root_pid and int(proc.info.get("pid") or 0) == root_pid:
                    matched = True
                if matched:
                    proc.terminate()
                    killed += 1
            except Exception:
                pass
        if killed > 0:
            time.sleep(1.0)
        return True

    def _detect_disconnect_popup(self, screen: Image.Image, cur_deck_name: str = "", allow_ocr: bool = True):
        """
        双引擎掉线检测（覆盖【账号在其他地点登录】【与服务器断开连接】等一切掉线弹窗）：
        1. 若录有 stage_disconnect.png，先用 ~5ms 模板秒检；
        2. allow_ocr=True 时，对屏幕中央弹窗区域 (28%~72% x 24%~74%) 做 Windows 原生离线中文 OCR 关键词匹配。
        返回: (is_disconnected: bool, reason: str)
        """
        if screen is None:
            return False, ""
        # 1) 模板秒检（可选增强）
        tpl_disc = self._resolve_template("stage_disconnect.png", cur_deck_name)
        if os.path.exists(tpl_disc):
            ok_t, _, _, sc_t = match_template_numpy(screen, tpl_disc, 0.78)
            if ok_t:
                return True, f"命中掉线模板(匹配度={sc_t:.2f})"
        if not allow_ocr:
            return False, ""
        # 2) 屏幕中央区域离线中文 OCR（无需任何配置，天然识别“账号在其他地点登录”“与服务器断开连接”等提示）
        w, h = screen.size
        if w < 400 or h < 300:
            return False, ""
        crop = screen.crop((int(w * 0.28), int(h * 0.24), int(w * 0.72), int(h * 0.74)))
        txt_raw = ocr_read_text_winrt(crop, timeout=5.0)
        if not txt_raw:
            return False, ""
        clean_txt = re.sub(r"\s+", "", txt_raw)
        for kw in DISCONNECT_KEYWORDS:
            if kw in clean_txt:
                return True, f"屏幕中央检测到「{kw}」"
        return False, ""

    def _exec_disconnect_reopen_and_relogin(self, acc: dict = None, old_hwnd: int = 0, token=None, ctx=None, reason: str = "") -> int:
        """
        掉线自愈全流程（官方修复刷新后唯一最优解）：
        关闭该账号网页窗口 → 重启独立 FFBrowser → 自动登录进服 → 关系统提示 → 若配有关卡计划则自动导航回关卡房间继续刷！
        返回新绑定的渲染层 HWND（失败返回 0）。
        """
        if acc is None:
            if ctx and isinstance(ctx.get("acc"), dict):
                acc = ctx["acc"]
            else:
                acc, _ = self._get_selected_account()
        if not acc:
            self.log("⚠ 检测到掉线，但当前未绑定任何账号，无法自动关闭网页并重新登录！")
            return 0
        acc_id = acc.get("id") or acc.get("name", "")
        acc_name = acc.get("name", "当前账号")
        pfx = self._ctx_prefix(ctx)
        now_t = time.time()
        last_t = self._account_last_reopen_ts.get(acc_id, 0.0)
        if now_t - last_t < 45.0:
            self.log(f"{pfx}⏳ 账号【{acc_name}】距离上次掉线重开不足 45 秒，暂缓重复重启。")
            return old_hwnd
        self._account_last_reopen_ts[acc_id] = now_t

        self.log(f"{pfx}🔌 检测到掉线（{reason or '连接断开'}）！正在关闭【{acc_name}】网页并重新打开自动登录...")
        # 1. 仅关闭当前账号浏览器，绝不干扰其他多开号
        self._close_account_browser(acc=acc, hwnd=old_hwnd)
        if not self._is_active(token):
            return 0
        self._sleep_interruptible(1.2, token)
        if not self._is_active(token):
            return 0

        # 2. 重新启动该账号独立 FFBrowser
        ok_launch, res_launch = self._launch_account_browser_process(acc, auto_switch_ui=False)
        if not ok_launch:
            self.log(f"{pfx}⚠ 掉线重启浏览器失败：{res_launch}")
            return 0

        # 3. 等待新浏览器渲染层 HWND 出现并确保最大化
        new_hwnd = 0
        wait_dl = time.time() + 25.0
        while self._is_active(token) and time.time() < wait_dl:
            cand_h = self._find_hwnd_for_account(acc)
            if cand_h and user32.IsWindow(cand_h):
                new_hwnd = cand_h
                root_h = user32.GetAncestor(new_hwnd, 2) or new_hwnd
                user32.ShowWindow(root_h, SW_MAXIMIZE)
                break
            self._sleep_interruptible(0.5, token)
        if not new_hwnd or not self._is_active(token):
            self.log(f"{pfx}⚠ 重启浏览器后未检测到渲染窗口，请检查网络或浏览器路径。")
            return 0

        # 绑定新 HWND 到 ctx 与运行表
        if ctx is not None:
            ctx["hwnd"] = new_hwnd
            with self._runs_lock:
                rinfo = self._active_runs.get(ctx.get("run_key", ""))
                if rinfo and (token is None or rinfo.get("token") == token):
                    rinfo["hwnd"] = new_hwnd
        if acc_id == self.config.get("active_account_id", ""):
            self.hwnd = new_hwnd
        self.log(f"{pfx}🌐 已重启【{acc_name}】浏览器 (HWND:{new_hwnd})，等待页面加载后自动登录...")
        self._sleep_interruptible(5.5, token)
        if not self._is_active(token):
            return new_hwnd

        # 4. 自动填入账密登录 + 执行进服点击
        new_hwnd = self._find_hwnd_for_account(acc) or new_hwnd
        self._exec_auto_login(acc=acc, token=token, target_hwnd=new_hwnd)
        if not self._is_active(token):
            return new_hwnd

        # 5. 等待进游戏主界面并追踪登录后的新渲染层 HWND
        self._sleep_interruptible(6.5, token)
        if not self._is_active(token):
            return new_hwnd
        final_hwnd = self._find_hwnd_for_account(acc) or new_hwnd
        if ctx is not None:
            ctx["hwnd"] = final_hwnd
            with self._runs_lock:
                rinfo = self._active_runs.get(ctx.get("run_key", ""))
                if rinfo and (token is None or rinfo.get("token") == token):
                    rinfo["hwnd"] = final_hwnd
        if acc_id == self.config.get("active_account_id", ""):
            self.hwnd = final_hwnd

        # 6. 自动关掉进游戏后弹出的【系统提示 / 防沉迷】确定弹窗
        cap = self._ctx_cap(ctx)
        scr_home = cap.capture_full(final_hwnd)
        if scr_home is not None:
            sw, sh = scr_home.size
            mid_txt = re.sub(r"\s+", "", ocr_read_text_winrt(scr_home.crop((int(sw * 0.34), int(sh * 0.25), int(sw * 0.66), int(sh * 0.65))), timeout=4.0))
            if any(k in mid_txt for k in ("系统提示", "抵制不良", "合理安排时间", "健康生活")):
                bg_click(final_hwnd, int(round(1182 * sw / 2560.0)), int(round(740 * sh / 1366.0)))
                self.log(f"{pfx}✅ 已自动关闭进游戏【系统提示】弹窗！")
                self._sleep_interruptible(1.2, token)

        # 7. 若配置了当前关卡计划或预设关卡，掉线重登后直接自动找关进房无缝续刷！
        if self._is_active(token):
            p_owner, _ = self._get_plan_owner_for_ctx(ctx)
            _, p_item, tgt_stage, _, _ = self._get_active_plan_entry(p_owner)
            if tgt_stage is None and p_owner and not p_owner.get("stage_plan_enabled", False):
                tgt_stage = self._get_stage_by_id(p_owner.get("selected_stage_id", ""))
            if tgt_stage is None and ctx and ctx.get("is_team") and ctx.get("role") == "member":
                with self._team_lock:
                    tgt_stage = getattr(self, "_team_stage_target", None)
                    p_item = getattr(self, "_team_stage_plan_item", None)
            if tgt_stage is not None:
                role = ctx.get("role", "solo") if ctx else "solo"
                self._apply_stage_deck_for_ctx(ctx, tgt_stage, p_item)
                self.log(f"{pfx}🧭 掉线重登成功！正在自动返回关卡【[{tgt_stage.get('category', '')}] {tgt_stage.get('name', '')}】继续刷关...")
                self._navigate_to_stage(tgt_stage, role=role, token=token, ctx=ctx)
                if ctx and ctx.get("is_team") and role == "host":
                    rn_now = self._read_room_number_from_screen(ctx=ctx)
                    with self._team_lock:
                        self._team_room_number = rn_now
                        self._team_host_room_ready = True
                    if rn_now:
                        self.log(f"{pfx}👑 房主掉线重开房间已就位（房号: {rn_now}）！")
            else:
                self.log(f"{pfx}✅ 账号【{acc_name}】掉线重登已完成！（提示：在【4.关卡计划】选好关卡后，掉线重登还能自动进房续刷）")
        return final_hwnd

    def _manual_reopen_selected_account(self):
        acc, _ = self._get_selected_account()
        if not acc:
            messagebox.showinfo("提示", "请先在账号列表中选中一个账号！")
            return
        old_h = self._find_hwnd_for_account(acc) or self.hwnd
        self._account_last_reopen_ts.pop(acc.get("id") or acc.get("name", ""), None)
        threading.Thread(
            target=self._exec_disconnect_reopen_and_relogin,
            kwargs={"acc": acc, "old_hwnd": old_h, "token": None, "ctx": None, "reason": "手动测试重开重登"},
            daemon=True,
        ).start()

    def _find_hwnd_for_account(self, acc: dict) -> int:
        """精准查找指定账号(按独立目录名)当前可见的最优渲染层 HWND，不修改全局 self.hwnd"""
        if not acc:
            return 0
        target_prof = _safe_profile_dirname(acc.get("profile_dir") or acc.get("id") or "").lower()
        cands = find_fcbrowser_windows(self._get_profile_to_name_map())
        matched = [c for c in cands if c[3] == target_prof]
        if not matched:
            return 0
        best = max(matched, key=lambda c: c[2])
        return best[0]

    def _exec_auto_login(self, acc: dict = None, token=None, target_hwnd: int = 0) -> bool:
        if acc is None:
            acc, _ = self._get_selected_account()
        if not acc:
            self.log("⚠ 未选中任何账号，请先在【5.账号登录】添加并选中账号！")
            return False
        acc_id = acc.get("id") or acc.get("name", "")
        acc_name = acc.get("name", "")
        if acc_id in self._logging_in_accounts:
            self.log(f"⏳ 账号【{acc_name}】正在登录中，跳过重复点击。")
            return False

        # 锁定本线程专属的目标窗口 HWND（绝不共用会随界面切换变化的 self.hwnd，支持多账号同时并行登录！）
        hwnd = int(target_hwnd or self._find_hwnd_for_account(acc) or self.hwnd)
        if not hwnd or not user32.IsWindow(hwnd):
            self.log(f"⚠ 账号【{acc_name}】尚未找到有效浏览器窗口，无法执行后台自动登录！")
            return False
        pts = copy.deepcopy(self._get_login_points())
        u_xy = pts.get("user_xy")
        p_xy = pts.get("pass_xy")
        s_xy = pts.get("submit_xy")
        if not (u_xy and p_xy and s_xy):
            self.log("⚠ 请先在登录画面依次点【📍账号框】【📍密码框】【📍登录钮】完成坐标录入！")
            return False
        username = acc.get("username", "").strip()
        password = decrypt_secret(acc.get("password_enc", ""))
        if not username or not password:
            self.log(f"⚠ 账号【{acc_name}】缺少用户名或密码，请先点【✏改账密】补全！")
            return False

        self._logging_in_accounts.add(acc_id)
        try:
            self.log(f"🔑 [{acc_name}] 开始在专属窗口 HWND={hwnd} 执行后台自动填账密登录...")
            o_xy = pts.get("open_xy")
            if o_xy:
                bg_click_fast(hwnd, int(o_xy[0]), int(o_xy[1]))
                self.log(f"  [{acc_name}][弹出登录框] 后台点击 ({o_xy[0]}, {o_xy[1]})，等待弹窗加载...")
                if token is not None:
                    self._sleep_interruptible(1.2, token)
                    if not self._is_active(token):
                        return False
                else:
                    time.sleep(1.2)
            t_xy = pts.get("tab_xy")
            if t_xy:
                bg_click_fast(hwnd, int(t_xy[0]), int(t_xy[1]))
                self.log(f"  [{acc_name}][切回登录页] 后台点击 ({t_xy[0]}, {t_xy[1]})")
                if token is not None:
                    self._sleep_interruptible(0.45, token)
                    if not self._is_active(token):
                        return False
                else:
                    time.sleep(0.45)
            bg_clear_and_type(hwnd, int(u_xy[0]), int(u_xy[1]), username)
            if token is not None and not self._is_active(token):
                return False
            time.sleep(0.18)
            bg_clear_and_type(hwnd, int(p_xy[0]), int(p_xy[1]), password)
            if token is not None and not self._is_active(token):
                return False
            time.sleep(0.2)
            bg_click_fast(hwnd, int(s_xy[0]), int(s_xy[1]))
            self.log(f"  ✅ [{acc_name}] 已后台填入账密并点击【登录】({s_xy[0]}, {s_xy[1]})")

            for step in pts.get("after_clicks") or []:
                wait_s = float(step.get("delay", 2.5))
                if token is not None:
                    self._sleep_interruptible(wait_s, token)
                    if not self._is_active(token):
                        return False
                else:
                    time.sleep(wait_s)
                # 若点登录后该账号打开了新标签页，自动追踪同一账号的新可见渲染层，绝不点到别的账号！
                if not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd):
                    new_h = self._find_hwnd_for_account(acc)
                    if new_h:
                        hwnd = new_h
                bg_click(hwnd, int(step["x"]), int(step["y"]))
                self.log(f"  [{acc_name}][进服] 后台点击 {step.get('name', '进服点')} ({step['x']}, {step['y']})")
            return True
        finally:
            self._logging_in_accounts.discard(acc_id)

    def _run_selected_account_login(self):
        acc, _ = self._get_selected_account()
        if not acc:
            messagebox.showinfo("提示", "请先在【5.账号登录】添加并选中一个账号！")
            return
        # 精准定位该账号自己的专属窗口 HWND（锁定后传给独立线程，切走看别的号也互不干扰！）
        acc_hwnd = self._find_hwnd_for_account(acc)
        if acc_hwnd:
            self._switch_to_account_window(acc, warn_if_missing=False)
        else:
            if not self.hwnd or not user32.IsWindow(self.hwnd):
                self._refresh_window_list()
            acc_hwnd = self.hwnd
        if not acc_hwnd or not user32.IsWindow(acc_hwnd):
            messagebox.showwarning("提示", f"尚未检测到账号【{acc.get('name', '')}】的浏览器窗口，请先点【🚀启动独立FFBrowser】！")
            return
        pts = self._get_login_points()
        if not (pts.get("user_xy") and pts.get("pass_xy") and pts.get("submit_xy")):
            messagebox.showinfo(
                "尚未录制登录页点位",
                "请先把浏览器打开到 7k7k 登录页面，然后在下方依次点击：\n"
                "【📍账号框】-> 点左侧画面账号输入框\n"
                "【📍密码框】-> 点左侧画面密码输入框\n"
                "【📍登录钮】-> 点左侧画面登录按钮\n"
                "录好一次后，所有账号即可一键后台自动登录！",
            )
            return
        threading.Thread(target=self._exec_auto_login, args=(copy.deepcopy(acc), None, acc_hwnd), daemon=True).start()

    def _clear_profile_templates(self):
        pname = self.var_active_deck.get()
        pdir = self._get_profile_tpl_dir(pname)
        if messagebox.askyesno("清除专属模板", f"确定清除方案【{pname}】的专属模板（清除后将自动回退使用公共模板）吗？"):
            for fn in os.listdir(pdir):
                fp = os.path.join(pdir, fn)
                if os.path.isfile(fp):
                    try:
                        os.remove(fp)
                    except Exception:
                        pass
            self._refresh_template_status()
            self.log(f"🗑 已清除方案【{pname}】的专属模板")

    def _refresh_template_status(self):
        pdir = self._get_profile_tpl_dir()
        status = []
        for title, fname in [
            ("选卡", "stage_select.png"),
            ("准备", "stage_ready.png"),
            ("放角色", "stage_place_hero.png"),
            ("继续", "btn_continue.png"),
            ("结束", "stage_finish.png"),
            ("失败", "stage_fail.png"),
        ]:
            if os.path.exists(os.path.join(pdir, fname)):
                tag = "🔒专属"
            elif os.path.exists(os.path.join(TEMPLATE_DIR, fname)):
                tag = "✅公共"
            else:
                tag = "❌"
            status.append(f"{title}:{tag}")
        self.lbl_templates.config(text=" | ".join(status))
        if hasattr(self, "sec_tpls"):
            ok_cnt = sum(1 for s in status if "❌" not in s)
            self.sec_tpls.set_summary(f"已就绪 {ok_cnt}/{len(status)}")

    # ==================== 关卡分类库 & 预设刷关计划队列（单刷 + 组队自动找关/换关） ====================
    def _get_stage_catalog(self) -> dict:
        cat = self.config.get("stage_catalog")
        if not isinstance(cat, dict):
            cat = _default_stage_catalog()
            self.config["stage_catalog"] = cat
            return cat
        cat.setdefault("exit_room_steps", [])
        cat.setdefault("team_join_steps", [])
        if not isinstance(cat.get("categories"), dict) or not cat["categories"]:
            cat["categories"] = _default_stage_catalog()["categories"]
        cat.setdefault("stages", [])
        # 兼容老配置首次升级：若关卡库为空，自动导入内置实测全关卡（不覆盖用户后续修改）
        if not cat["stages"] and not cat.get("_builtin_seeded"):
            self._merge_builtin_stages_into(cat)
            cat["_builtin_seeded"] = True
        return cat

    def _merge_builtin_stages_into(self, cat: dict) -> int:
        """将内置实测关卡库增量合并进现有 stage_catalog，不覆盖用户已自定义的步骤"""
        builtin = _default_stage_catalog()
        if not cat.get("exit_room_steps"):
            cat["exit_room_steps"] = copy.deepcopy(builtin["exit_room_steps"])
        for cname, cdata in builtin["categories"].items():
            if cname not in cat["categories"]:
                cat["categories"][cname] = copy.deepcopy(cdata)
            elif not cat["categories"][cname].get("enter_steps"):
                cat["categories"][cname]["enter_steps"] = copy.deepcopy(cdata["enter_steps"])
        exist_ids = {st.get("id") for st in cat.get("stages") or []}
        exist_pairs = {(st.get("category"), st.get("name")) for st in cat.get("stages") or []}
        added = 0
        for st in builtin["stages"]:
            if st["id"] not in exist_ids and (st["category"], st["name"]) not in exist_pairs:
                cat["stages"].append(copy.deepcopy(st))
                added += 1
        return added

    def _import_builtin_stage_catalog(self):
        cat = self._get_stage_catalog()
        added = self._merge_builtin_stages_into(cat)
        cat["_builtin_seeded"] = True
        self._refresh_stage_catalog_ui()
        self.save_config()
        if added > 0:
            self.log(f"✅ 已补充导入 {added} 个内置实测关卡与全岛路线（现有自定义关卡与路线完整保留）！")
        else:
            self.log("✅ 所有内置实测关卡均已在关卡库中，无需重复导入。")

    def _get_stage_by_id(self, stage_id: str):
        if not stage_id:
            return None
        for st in self._get_stage_catalog().get("stages", []):
            if st.get("id") == stage_id:
                return st
        return None

    def _get_stage_by_name(self, stage_name: str, category: str = ""):
        sn = (stage_name or "").strip()
        if not sn:
            return None
        for st in self._get_stage_catalog().get("stages", []):
            if st.get("name") == sn and (not category or st.get("category") == category):
                return st
        for st in self._get_stage_catalog().get("stages", []):
            if st.get("name") == sn:
                return st
        return None

    def _get_plan_owner(self, acc=None) -> dict:
        if isinstance(acc, dict):
            owner = acc
        else:
            _, owner, _ = self._get_active_decks_store()
        owner.setdefault("stage_plan_enabled", False)
        owner.setdefault("selected_stage_id", "")
        plans = owner.get("stage_plans")
        if not isinstance(plans, dict) or not plans:
            legacy = owner.get("stage_plan") if isinstance(owner.get("stage_plan"), list) else []
            plans = {"默认计划": legacy}
            owner["stage_plans"] = plans
        act = owner.get("active_stage_plan")
        if not act or act not in plans:
            act = next(iter(plans.keys()))
            owner["active_stage_plan"] = act
        # 始终保持 owner["stage_plan"] 指向当前激活计划列表，100% 兼容既有逻辑
        if not isinstance(plans[act], list):
            plans[act] = []
        owner["stage_plan"] = plans[act]
        return owner

    def _open_stage_plan_tab(self):
        if hasattr(self, "tab_stage_plan"):
            self.notebook.select(self.tab_stage_plan)

    def _get_selected_stage_entry(self):
        if not hasattr(self, "tree_stages"):
            return None
        sel = self.tree_stages.selection()
        if not sel:
            return None
        sid = str(sel[0])
        return self._get_stage_by_id(sid)

    def _stage_nav_summary(self, st: dict) -> str:
        cat_obj = self._get_stage_catalog()["categories"].get(st.get("category", ""), {})
        c_n = len(cat_obj.get("enter_steps") or [])
        s_n = len(st.get("enter_steps") or [])
        h_n = len(st.get("team_host_steps") or [])
        m_n = len(st.get("team_member_steps") or [])
        ocr_kw = (st.get("ocr_keyword") or "").strip()
        parts = []
        if c_n:
            parts.append(f"岛{c_n}步")
        if s_n:
            parts.append(f"关{s_n}步")
        elif ocr_kw:
            parts.append(f"字:{ocr_kw[:6]}")
        if h_n:
            parts.append(f"主{h_n}")
        if m_n:
            parts.append(f"队{m_n}")
        return "+".join(parts) if parts else "未录路线"

    def _refresh_stage_catalog_ui(self):
        cat = self._get_stage_catalog()
        cats = list(cat["categories"].keys())
        stages = cat.get("stages") or []

        if hasattr(self, "stage_cat_combo"):
            vals = ["全部分类"] + cats
            self.stage_cat_combo["values"] = vals
            if self.var_stage_cat_filter.get() not in vals:
                self.var_stage_cat_filter.set("全部分类")

        if hasattr(self, "tree_stages"):
            prev_sel = self.tree_stages.selection()
            prev_sid = str(prev_sel[0]) if prev_sel else ""
            self.tree_stages.delete(*self.tree_stages.get_children())
            flt = self.var_stage_cat_filter.get()
            idx_row = 0
            for st in stages:
                if flt != "全部分类" and st.get("category") != flt:
                    continue
                sid = st.get("id") or f"stg_{idx_row}"
                st["id"] = sid
                ztag = "even" if (idx_row % 2 == 1) else "odd"
                self.tree_stages.insert(
                    "",
                    "end",
                    iid=sid,
                    values=(
                        st.get("category", ""),
                        st.get("name", ""),
                        st.get("default_deck", "") or "(跟随当前)",
                        self._stage_nav_summary(st),
                    ),
                    tags=(ztag,),
                )
                idx_row += 1
            if prev_sid and self.tree_stages.exists(prev_sid):
                self.tree_stages.selection_set(prev_sid)

        if hasattr(self, "sec_stage_catalog"):
            self.sec_stage_catalog.set_summary(f"{len(cats)} 分类 / {len(stages)} 关卡")

        # 同步底部快捷【🗺关卡】下拉框（把关卡名直接融入预设刷关次数栏）
        if hasattr(self, "quick_stage_combo"):
            self._quick_stage_map = {"(当前房·不换关)": ""}
            q_vals = ["(当前房·不换关)"]
            for st in stages:
                lbl = f"[{st.get('category', '未分类')}] {st.get('name', '')}"
                if lbl in self._quick_stage_map:
                    lbl = f"{lbl} ({st.get('id', '')[-4:]})"
                self._quick_stage_map[lbl] = st.get("id", "")
                q_vals.append(lbl)
            self.quick_stage_combo["values"] = q_vals
            owner = self._get_plan_owner()
            sel_sid = owner.get("selected_stage_id", "")
            matched_lbl = "(当前房·不换关)"
            for lbl, sid in self._quick_stage_map.items():
                if sid == sel_sid and sel_sid:
                    matched_lbl = lbl
                    break
            self.var_quick_stage.set(matched_lbl)

        self._reload_nav_steps_tree()

    def _on_stage_cat_filter_change(self):
        self._refresh_stage_catalog_ui()

    def _on_quick_stage_select(self, _event=None):
        lbl = self.var_quick_stage.get()
        sid = getattr(self, "_quick_stage_map", {}).get(lbl, "")
        owner = self._get_plan_owner()
        owner["selected_stage_id"] = sid
        st = self._get_stage_by_id(sid)
        if st:
            decks, _, _ = self._get_active_decks_store()
            d_deck = (st.get("default_deck") or "").strip()
            if d_deck and d_deck in decks and self.var_active_deck.get() != d_deck:
                self.var_active_deck.set(d_deck)
                self._refresh_deck_ui()
                self.log(f"🗺 已选择预设关卡【[{st.get('category')}] {st.get('name')}】，并自动切换卡组方案【{d_deck}】！")
            else:
                self.log(f"🗺 已选择预设关卡【[{st.get('category')}] {st.get('name')}】！")
        else:
            self.log("🗺 已切换为【当前房·不换关】模式。")
        self.save_config(silent=True)

    def _refresh_stage_plan_ui(self):
        owner = self._get_plan_owner()
        plans = owner.get("stage_plans") or {"默认计划": []}
        act_name = owner.get("active_stage_plan") or next(iter(plans.keys()))
        plan = owner.get("stage_plan") or []
        enabled = bool(owner.get("stage_plan_enabled", False))
        self.var_stage_plan_enabled.set(enabled)
        self.var_team_follow_plan.set(bool(self.config.get("team_follow_host_plan", True)))

        if hasattr(self, "plan_name_combo"):
            pnames = list(plans.keys())
            self.plan_name_combo["values"] = pnames
            self.var_active_plan_name.set(act_name if act_name in pnames else pnames[0])

        if hasattr(self, "tree_stage_plan"):
            prev_sel = self.tree_stage_plan.selection()
            prev_idx = self.tree_stage_plan.index(prev_sel[0]) if prev_sel else -1
            self.tree_stage_plan.delete(*self.tree_stage_plan.get_children())
            active_cnt = 0
            done_cnt = 0
            for i, item in enumerate(plan):
                en = bool(item.get("enabled", True))
                tgt = max(0, int(item.get("target", 0) or 0))
                done = max(0, int(item.get("done", 0) or 0))
                if en:
                    active_cnt += 1
                    if tgt > 0 and done >= tgt:
                        done_cnt += 1
                cat_n = item.get("category", "")
                st_n = item.get("stage_name", "")
                disp_st = f"[{cat_n}] {st_n}" if cat_n else st_n
                prog = f"{done}/{tgt}" if tgt > 0 else f"{done}/∞"
                if not en:
                    state_txt = "⏸禁用"
                elif tgt > 0 and done >= tgt:
                    state_txt = "✅完成"
                else:
                    state_txt = "▶待刷"
                ztag = "even" if (i % 2 == 1) else "odd"
                self.tree_stage_plan.insert(
                    "",
                    "end",
                    values=(
                        i + 1,
                        disp_st,
                        item.get("deck", "") or "(默认)",
                        item.get("member_deck", "") or "(跟随)",
                        prog,
                        state_txt,
                    ),
                    tags=(ztag,),
                )
            items = self.tree_stage_plan.get_children()
            if 0 <= prev_idx < len(items):
                self.tree_stage_plan.selection_set(items[prev_idx])
            if hasattr(self, "sec_stage_plan"):
                if enabled and active_cnt > 0:
                    self.sec_stage_plan.set_summary(f"✅【{act_name}】完成 {done_cnt}/{active_cnt} 关")
                elif active_cnt > 0:
                    self.sec_stage_plan.set_summary(f"【{act_name}】已配 {active_cnt} 关(未启用)")
                else:
                    self.sec_stage_plan.set_summary(f"【{act_name}】为空（点下方➕加关卡）")

    def _on_plan_name_select(self):
        owner = self._get_plan_owner()
        sel = self.var_active_plan_name.get().strip()
        plans = owner.get("stage_plans") or {}
        if sel in plans:
            owner["active_stage_plan"] = sel
            owner["stage_plan"] = plans[sel]
            self._refresh_stage_plan_ui()
            self._refresh_clear_count_ui()
            self.save_config(silent=True)
            self.log(f"📋 已切换刷关计划为：【{sel}】({len(plans[sel])} 关)")

    def _create_named_stage_plan(self):
        owner = self._get_plan_owner()
        plans = owner.get("stage_plans") or {}
        name = simpledialog.askstring("新建刷关计划", "请输入新计划名称（如：日常双人、周末刷深渊、活动全清）：")
        if not name or not name.strip():
            return
        name = name.strip()
        if name in plans:
            messagebox.showinfo("提示", f"计划【{name}】已存在！")
            return
        plans[name] = []
        owner["active_stage_plan"] = name
        owner["stage_plan"] = plans[name]
        self._refresh_stage_plan_ui()
        self._refresh_clear_count_ui()
        self.save_config()
        self.log(f"✅ 已新建刷关计划：【{name}】")

    def _rename_named_stage_plan(self):
        owner = self._get_plan_owner()
        plans = owner.get("stage_plans") or {}
        cur = owner.get("active_stage_plan", "")
        if not cur or cur not in plans:
            return
        new_name = simpledialog.askstring("计划改名", f"将刷关计划【{cur}】改名为：", initialvalue=cur)
        if not new_name or not new_name.strip() or new_name.strip() == cur:
            return
        new_name = new_name.strip()
        if new_name in plans:
            messagebox.showwarning("提示", f"计划【{new_name}】已存在！")
            return
        plans[new_name] = plans.pop(cur)
        owner["active_stage_plan"] = new_name
        owner["stage_plan"] = plans[new_name]
        self._refresh_stage_plan_ui()
        self.save_config()
        self.log(f"✅ 已将刷关计划【{cur}】改名为【{new_name}】")

    def _delete_named_stage_plan(self):
        owner = self._get_plan_owner()
        plans = owner.get("stage_plans") or {}
        cur = owner.get("active_stage_plan", "")
        if len(plans) <= 1:
            messagebox.showwarning("提示", "至少保留 1 套刷关计划！")
            return
        if not messagebox.askyesno("确认删除", f"确定删除刷关计划【{cur}】吗？"):
            return
        plans.pop(cur, None)
        nxt = next(iter(plans.keys()))
        owner["active_stage_plan"] = nxt
        owner["stage_plan"] = plans[nxt]
        self._refresh_stage_plan_ui()
        self._refresh_clear_count_ui()
        self.save_config()
        self.log(f"🗑 已删除刷关计划【{cur}】，已切回【{nxt}】")

    def _on_toggle_stage_plan_enabled(self):
        owner = self._get_plan_owner()
        owner["stage_plan_enabled"] = bool(self.var_stage_plan_enabled.get())
        self._refresh_stage_plan_ui()
        self._refresh_clear_count_ui()
        self.save_config(silent=True)

    def _on_toggle_team_follow_plan(self):
        self.config["team_follow_host_plan"] = bool(self.var_team_follow_plan.get())
        self.save_config(silent=True)

    def _add_stage_category(self):
        name = simpledialog.askstring("新建关卡分类", "请输入分类/岛屿名称（如：火山岛、浮空岛、海底世界、深渊）：")
        if not name or not name.strip():
            return
        name = name.strip()
        cat = self._get_stage_catalog()
        if name in cat["categories"]:
            messagebox.showinfo("提示", f"分类【{name}】已存在！")
            return
        cat["categories"][name] = {"enter_steps": []}
        self.var_stage_cat_filter.set(name)
        self._refresh_stage_catalog_ui()
        self.save_config()
        self.log(f"✅ 已新增关卡分类：【{name}】")

    def _rename_stage_category(self):
        cur_cat = self.var_stage_cat_filter.get()
        if not cur_cat or cur_cat == "全部分类":
            messagebox.showinfo("提示", "请先在左侧【分类】下拉框中选中要改名的具体分类！")
            return
        new_name = simpledialog.askstring("分类改名", f"将分类【{cur_cat}】改名为：", initialvalue=cur_cat)
        if not new_name or not new_name.strip() or new_name.strip() == cur_cat:
            return
        new_name = new_name.strip()
        cat = self._get_stage_catalog()
        if new_name in cat["categories"]:
            messagebox.showwarning("提示", f"分类【{new_name}】已存在！")
            return
        cat["categories"][new_name] = cat["categories"].pop(cur_cat)
        for st in cat["stages"]:
            if st.get("category") == cur_cat:
                st["category"] = new_name
        for owner in [self.config] + list(self.config.get("accounts") or []):
            for p in owner.get("stage_plan") or []:
                if p.get("category") == cur_cat:
                    p["category"] = new_name
        self.var_stage_cat_filter.set(new_name)
        self._refresh_stage_catalog_ui()
        self._refresh_stage_plan_ui()
        self.save_config()
        self.log(f"✅ 已将关卡分类【{cur_cat}】改名为【{new_name}】")

    def _delete_stage_category(self):
        cur_cat = self.var_stage_cat_filter.get()
        if not cur_cat or cur_cat == "全部分类":
            messagebox.showinfo("提示", "请先在【分类】下拉框中选中要删除的具体分类！")
            return
        cat = self._get_stage_catalog()
        if len(cat["categories"]) <= 1:
            messagebox.showwarning("提示", "至少保留 1 个关卡分类！")
            return
        cnt = sum(1 for st in cat["stages"] if st.get("category") == cur_cat)
        if not messagebox.askyesno("确认删除分类", f"确定删除分类【{cur_cat}】及其下 {cnt} 个关卡吗？"):
            return
        cat["categories"].pop(cur_cat, None)
        cat["stages"] = [st for st in cat["stages"] if st.get("category") != cur_cat]
        self.var_stage_cat_filter.set("全部分类")
        self._refresh_stage_catalog_ui()
        self.save_config()
        self.log(f"🗑 已删除关卡分类【{cur_cat}】")

    def _ask_stage_dialog(self, title: str, init_st: dict = None):
        cat = self._get_stage_catalog()
        cats = list(cat["categories"].keys())
        decks, _, _ = self._get_active_decks_store()
        deck_names = ["(跟随当前)"] + list(decks.keys())
        cur_flt = self.var_stage_cat_filter.get()
        init_cat = (init_st.get("category") if init_st else (cur_flt if cur_flt in cats else cats[0]))
        init_name = init_st.get("name", "") if init_st else ""
        init_deck = (init_st.get("default_deck", "") if init_st else self.var_active_deck.get()) or "(跟随当前)"
        if init_deck not in deck_names:
            init_deck = "(跟随当前)"
        init_ocr = init_st.get("ocr_keyword", "") if init_st else ""

        res = []
        win = tk.Toplevel(self.root)
        win.title(title)
        win.resizable(False, False)
        win.configure(bg=self._cur_theme()["card"])
        apply_win11_titlebar(win, self._cur_theme())
        body = ttk.Frame(win, padding=14)
        body.pack(fill="both", expand=True)

        v_cat = tk.StringVar(value=init_cat)
        v_name = tk.StringVar(value=init_name)
        v_deck = tk.StringVar(value=init_deck)
        v_ocr = tk.StringVar(value=init_ocr)

        for row_i, (lbl, widget_fn) in enumerate([
            ("所属分类(岛屿):", lambda p: ttk.Combobox(p, textvariable=v_cat, values=cats, width=22, state="readonly")),
            ("关卡名称:", lambda p: ttk.Entry(p, textvariable=v_name, width=24)),
            ("默认使用卡组:", lambda p: ttk.Combobox(p, textvariable=v_deck, values=deck_names, width=22, state="readonly")),
            ("自动识字关键词(可选):", lambda p: ttk.Entry(p, textvariable=v_ocr, width=24)),
        ]):
            ttk.Label(body, text=lbl).grid(row=row_i, column=0, sticky="e", padx=4, pady=5)
            w = widget_fn(body)
            w.grid(row=row_i, column=1, sticky="w", padx=4, pady=5)
            if row_i == 1:
                w.focus_set()

        ttk.Label(
            body,
            text="💡 若不录坐标/图标，填好【自动识字关键词】(如界面上显示的关卡名)\n    进岛后将自动调用 Windows 离线中文 OCR 找到文字并点击！",
            foreground=self._cur_theme()["muted"],
            font=("Microsoft YaHei", 8),
        ).grid(row=4, column=0, columnspan=2, sticky="w", padx=4, pady=4)

        def on_ok():
            nm = v_name.get().strip()
            if not nm:
                messagebox.showwarning("提示", "请输入关卡名称！", parent=win)
                return
            dk = v_deck.get().strip()
            res.append({
                "category": v_cat.get().strip() or cats[0],
                "name": nm,
                "default_deck": "" if dk == "(跟随当前)" else dk,
                "ocr_keyword": v_ocr.get().strip(),
            })
            win.destroy()

        btn_f = ttk.Frame(body)
        btn_f.grid(row=5, column=0, columnspan=2, pady=8)
        ttk.Button(btn_f, text="确定保存", command=on_ok).pack(side="left", padx=6)
        ttk.Button(btn_f, text="取消", command=win.destroy).pack(side="left", padx=6)
        win.bind("<Return>", lambda _e: on_ok())
        win.transient(self.root)
        win.grab_set()
        self.root.wait_window(win)
        return res[0] if res else None

    def _add_stage_entry(self):
        info = self._ask_stage_dialog("新建关卡条目")
        if not info:
            return
        cat = self._get_stage_catalog()
        sid = f"stg_{int(time.time()*1000)}"
        st = {
            "id": sid,
            "category": info["category"],
            "name": info["name"],
            "default_deck": info["default_deck"],
            "ocr_keyword": info["ocr_keyword"],
            "enter_steps": [],
            "team_host_steps": [],
            "team_member_steps": [],
            "exit_steps": [],
        }
        cat["stages"].append(st)
        self._refresh_stage_catalog_ui()
        if hasattr(self, "tree_stages") and self.tree_stages.exists(sid):
            self.tree_stages.selection_set(sid)
            self.tree_stages.see(sid)
        self.save_config()
        self.log(f"✅ 已新增关卡：【[{st['category']}] {st['name']}】")

    def _edit_stage_entry(self):
        st = self._get_selected_stage_entry()
        if not st:
            messagebox.showinfo("提示", "请先在【关卡库】中选中一个关卡！")
            return
        info = self._ask_stage_dialog(f"编辑关卡 - {st.get('name', '')}", init_st=st)
        if not info:
            return
        st["category"] = info["category"]
        st["name"] = info["name"]
        st["default_deck"] = info["default_deck"]
        st["ocr_keyword"] = info["ocr_keyword"]
        # 同步更新计划中引用该关卡的名称与分类
        for owner in [self.config] + list(self.config.get("accounts") or []):
            for p in owner.get("stage_plan") or []:
                if p.get("stage_id") == st.get("id"):
                    p["category"] = st["category"]
                    p["stage_name"] = st["name"]
        self._refresh_stage_catalog_ui()
        self._refresh_stage_plan_ui()
        self.save_config()
        self.log(f"✅ 已更新关卡：【[{st['category']}] {st['name']}】")

    def _delete_stage_entry(self):
        st = self._get_selected_stage_entry()
        if not st:
            messagebox.showinfo("提示", "请先选中要删除的关卡！")
            return
        if not messagebox.askyesno("确认删除", f"确定删除关卡【[{st.get('category')}] {st.get('name')}】吗？"):
            return
        cat = self._get_stage_catalog()
        cat["stages"] = [x for x in cat["stages"] if x.get("id") != st.get("id")]
        self._refresh_stage_catalog_ui()
        self.save_config()
        self.log(f"🗑 已删除关卡：【{st.get('name')}】")

    def _ask_plan_item_dialog(self, title: str, init_item: dict = None):
        cat = self._get_stage_catalog()
        stages = cat.get("stages") or []
        if not stages:
            messagebox.showinfo("提示", "关卡库里还没有关卡，请先在下方【📂 关卡库】点击【➕加关卡】添加关卡！")
            return None
        decks, _, _ = self._get_active_decks_store()
        deck_names = ["(使用关卡默认/当前)"] + list(decks.keys())
        # 汇总所有账号可用卡组供队员卡组选择
        all_member_decks = ["(跟随队员默认/当前)"]
        for acc in self.config.get("accounts") or []:
            for dn in (acc.get("decks") or {}).keys():
                if dn not in all_member_decks:
                    all_member_decks.append(dn)

        cats = ["全部分类"] + list(cat["categories"].keys())
        res = []
        win = tk.Toplevel(self.root)
        win.title(title)
        win.resizable(False, False)
        win.configure(bg=self._cur_theme()["card"])
        apply_win11_titlebar(win, self._cur_theme())
        body = ttk.Frame(win, padding=14)
        body.pack(fill="both", expand=True)

        init_cat = (init_item.get("category") if init_item else "全部分类")
        if init_cat not in cats:
            init_cat = "全部分类"
        v_cat = tk.StringVar(value=init_cat)
        v_stage = tk.StringVar(value="")
        v_deck = tk.StringVar(value=(init_item.get("deck") if init_item else "") or "(使用关卡默认/当前)")
        v_mdeck = tk.StringVar(value=(init_item.get("member_deck") if init_item else "") or "(跟随队员默认/当前)")
        v_tgt = tk.StringVar(value=str(int(init_item.get("target", 10) if init_item else 10)))

        ttk.Label(body, text="按分类筛选:").grid(row=0, column=0, sticky="e", padx=4, pady=4)
        cb_cat = ttk.Combobox(body, textvariable=v_cat, values=cats, width=22, state="readonly")
        cb_cat.grid(row=0, column=1, sticky="w", padx=4, pady=4)

        ttk.Label(body, text="选择关卡:").grid(row=1, column=0, sticky="e", padx=4, pady=4)
        cb_st = ttk.Combobox(body, textvariable=v_stage, width=22, state="readonly")
        cb_st.grid(row=1, column=1, sticky="w", padx=4, pady=4)

        stage_label_map = {}

        def _fill_stages(_e=None):
            flt = v_cat.get()
            stage_label_map.clear()
            vals = []
            for st in stages:
                if flt != "全部分类" and st.get("category") != flt:
                    continue
                lbl = f"[{st.get('category')}] {st.get('name')}"
                stage_label_map[lbl] = st
                vals.append(lbl)
            cb_st["values"] = vals
            target_sid = init_item.get("stage_id", "") if init_item else ""
            chosen = vals[0] if vals else ""
            for lbl, st in stage_label_map.items():
                if st.get("id") == target_sid:
                    chosen = lbl
                    break
            v_stage.set(chosen)
            if chosen and not init_item:
                st0 = stage_label_map.get(chosen)
                if st0 and st0.get("default_deck") in deck_names:
                    v_deck.set(st0["default_deck"])

        def _on_st_pick(_e=None):
            st0 = stage_label_map.get(v_stage.get())
            if st0 and st0.get("default_deck") in deck_names:
                v_deck.set(st0["default_deck"])

        cb_cat.bind("<<ComboboxSelected>>", _fill_stages)
        cb_st.bind("<<ComboboxSelected>>", _on_st_pick)
        _fill_stages()

        ttk.Label(body, text="使用卡组(单刷/房主):").grid(row=2, column=0, sticky="e", padx=4, pady=4)
        ttk.Combobox(body, textvariable=v_deck, values=deck_names, width=22, state="readonly").grid(row=2, column=1, sticky="w", padx=4, pady=4)

        ttk.Label(body, text="组队队员卡组(可选):").grid(row=3, column=0, sticky="e", padx=4, pady=4)
        ttk.Combobox(body, textvariable=v_mdeck, values=all_member_decks, width=22, state="readonly").grid(row=3, column=1, sticky="w", padx=4, pady=4)

        ttk.Label(body, text="预设刷关次数(0无限):").grid(row=4, column=0, sticky="e", padx=4, pady=4)
        spn = ttk.Spinbox(body, from_=0, to=9999, textvariable=v_tgt, width=10)
        spn.grid(row=4, column=1, sticky="w", padx=4, pady=4)

        def on_ok():
            st_obj = stage_label_map.get(v_stage.get())
            if not st_obj:
                messagebox.showwarning("提示", "请选择一个关卡！", parent=win)
                return
            try:
                tgt_val = max(0, int(v_tgt.get().strip()))
            except Exception:
                messagebox.showwarning("提示", "预设次数必须为非负整数！", parent=win)
                return
            dk = v_deck.get().strip()
            mdk = v_mdeck.get().strip()
            res.append({
                "stage_id": st_obj["id"],
                "category": st_obj.get("category", ""),
                "stage_name": st_obj.get("name", ""),
                "deck": "" if dk == "(使用关卡默认/当前)" else dk,
                "member_deck": "" if mdk == "(跟随队员默认/当前)" else mdk,
                "target": tgt_val,
                "done": int(init_item.get("done", 0)) if init_item else 0,
                "enabled": bool(init_item.get("enabled", True)) if init_item else True,
            })
            win.destroy()

        btn_f = ttk.Frame(body)
        btn_f.grid(row=5, column=0, columnspan=2, pady=8)
        ttk.Button(btn_f, text="确定保存", command=on_ok).pack(side="left", padx=6)
        ttk.Button(btn_f, text="取消", command=win.destroy).pack(side="left", padx=6)
        win.bind("<Return>", lambda _e: on_ok())
        win.transient(self.root)
        win.grab_set()
        self.root.wait_window(win)
        return res[0] if res else None

    def _add_stage_plan_item(self):
        item = self._ask_plan_item_dialog("添加关卡到预设刷关计划")
        if not item:
            return
        owner = self._get_plan_owner()
        owner["stage_plan"].append(item)
        owner["stage_plan_enabled"] = True
        self._refresh_stage_plan_ui()
        self._refresh_clear_count_ui()
        self.save_config()
        self.log(f"✅ 已加入刷关计划：【[{item['category']}] {item['stage_name']}】目标 {item['target']} 次")

    def _quick_add_selected_stage_to_plan(self):
        st = self._get_selected_stage_entry()
        if not st:
            messagebox.showinfo("提示", "请先在【📂 关卡库】中选中一个关卡！")
            return
        init_item = {
            "stage_id": st["id"],
            "category": st.get("category", ""),
            "stage_name": st.get("name", ""),
            "deck": st.get("default_deck", ""),
            "member_deck": "",
            "target": 10,
            "done": 0,
            "enabled": True,
        }
        item = self._ask_plan_item_dialog(f"加入计划 - {st.get('name', '')}", init_item=init_item)
        if not item:
            return
        owner = self._get_plan_owner()
        owner["stage_plan"].append(item)
        owner["stage_plan_enabled"] = True
        self._refresh_stage_plan_ui()
        self._refresh_clear_count_ui()
        self.save_config()
        self.log(f"✅ 已加入刷关计划：【[{item['category']}] {item['stage_name']}】目标 {item['target']} 次")

    def _edit_stage_plan_item(self):
        sel = self.tree_stage_plan.selection()
        if not sel:
            messagebox.showinfo("提示", "请先在【预设刷关计划队列】中选中一行！")
            return
        idx = self.tree_stage_plan.index(sel[0])
        owner = self._get_plan_owner()
        plan = owner.get("stage_plan") or []
        if not (0 <= idx < len(plan)):
            return
        item = self._ask_plan_item_dialog("编辑刷关计划条目", init_item=plan[idx])
        if not item:
            return
        plan[idx] = item
        self._refresh_stage_plan_ui()
        self._refresh_clear_count_ui()
        self.save_config()

    def _move_stage_plan_item(self, delta: int):
        sel = self.tree_stage_plan.selection()
        if not sel:
            return
        idx = self.tree_stage_plan.index(sel[0])
        owner = self._get_plan_owner()
        plan = owner.get("stage_plan") or []
        nxt = idx + delta
        if 0 <= idx < len(plan) and 0 <= nxt < len(plan):
            plan[idx], plan[nxt] = plan[nxt], plan[idx]
            self._refresh_stage_plan_ui()
            items = self.tree_stage_plan.get_children()
            if 0 <= nxt < len(items):
                self.tree_stage_plan.selection_set(items[nxt])
            self.save_config(silent=True)

    def _toggle_stage_plan_item(self):
        sel = self.tree_stage_plan.selection()
        if not sel:
            return
        idx = self.tree_stage_plan.index(sel[0])
        owner = self._get_plan_owner()
        plan = owner.get("stage_plan") or []
        if 0 <= idx < len(plan):
            plan[idx]["enabled"] = not bool(plan[idx].get("enabled", True))
            self._refresh_stage_plan_ui()
            self.save_config(silent=True)

    def _delete_stage_plan_item(self):
        sel = self.tree_stage_plan.selection()
        if not sel:
            return
        idx = self.tree_stage_plan.index(sel[0])
        owner = self._get_plan_owner()
        plan = owner.get("stage_plan") or []
        if 0 <= idx < len(plan):
            removed = plan.pop(idx)
            self._refresh_stage_plan_ui()
            self._refresh_clear_count_ui()
            self.save_config()
            self.log(f"🗑 已从刷关计划移除：【{removed.get('stage_name', '')}】")

    def _reset_stage_plan_progress(self):
        owner = self._get_plan_owner()
        for item in owner.get("stage_plan") or []:
            item["done"] = 0
        self._refresh_stage_plan_ui()
        self._refresh_clear_count_ui()
        self.save_config(silent=True)
        self.log("🔄 已重置当前账号所有计划关卡的已完成进度！")

    def _open_nav_editor_for_selected(self):
        if hasattr(self, "sec_stage_nav"):
            self.sec_stage_nav.set_expanded(True)
        self._reload_nav_steps_tree()

    def _current_nav_scope_key(self) -> str:
        if hasattr(self, "nav_scope_combo"):
            idx = self.nav_scope_combo.current()
            if 0 <= idx < len(self._nav_scope_labels):
                return self._nav_scope_labels[idx][0]
        return "stage_enter"

    def _on_nav_scope_change(self):
        self._reload_nav_steps_tree()

    def _get_active_nav_steps_list(self):
        cat = self._get_stage_catalog()
        scope = self._current_nav_scope_key()
        if scope == "global_exit":
            return cat.setdefault("exit_room_steps", []), "全局退房回地图"
        if scope == "global_member":
            return cat.setdefault("team_join_steps", []), "全局队员跟随入房"
        st = self._get_selected_stage_entry()
        if scope == "cat_enter":
            cname = st.get("category") if st else self.var_stage_cat_filter.get()
            if not cname or cname == "全部分类":
                cats = list(cat["categories"].keys())
                cname = cats[0] if cats else ""
            if cname and cname in cat["categories"]:
                return cat["categories"][cname].setdefault("enter_steps", []), f"分类【{cname}】进岛路线"
            return None, ""
        if not st:
            return None, ""
        if scope == "stage_enter":
            return st.setdefault("enter_steps", []), f"关卡【{st.get('name')}】进房路线"
        if scope == "stage_host":
            return st.setdefault("team_host_steps", []), f"关卡【{st.get('name')}】房主建房路线"
        if scope == "stage_member":
            return st.setdefault("team_member_steps", []), f"关卡【{st.get('name')}】队员入房路线"
        return None, ""

    def _reload_nav_steps_tree(self):
        if not hasattr(self, "tree_nav_steps"):
            return
        self.tree_nav_steps.delete(*self.tree_nav_steps.get_children())
        steps, scope_desc = self._get_active_nav_steps_list()
        if hasattr(self, "sec_stage_nav"):
            if steps is None:
                self.sec_stage_nav.set_summary("请先在上方选中一个关卡")
            else:
                self.sec_stage_nav.set_summary(f"{scope_desc} ({len(steps)} 步)")
        if not steps:
            return
        type_map = {"click": "📍坐标", "template": "🖼识图", "ocr": "🔤识字", "team_join_room": "🤝进房"}
        for i, step in enumerate(steps):
            stype = step.get("type", "click")
            if stype == "template":
                tgt_txt = f"{step.get('template', '')} ({step.get('x', 0)},{step.get('y', 0)})"
            elif stype == "ocr":
                tgt_txt = f"找字「{step.get('text', '')}」"
            elif stype == "team_join_room":
                tgt_txt = f"房号→兜底快速加入({step.get('x', 1500)},{step.get('y', 745)})"
            else:
                tgt_txt = f"({step.get('x', 0)}, {step.get('y', 0)})"
            ztag = "even" if (i % 2 == 1) else "odd"
            self.tree_nav_steps.insert(
                "",
                "end",
                values=(i + 1, type_map.get(stype, stype), step.get("name", ""), tgt_txt, step.get("delay", 1.2)),
                tags=(ztag,),
            )

    def _add_nav_ocr_step(self):
        steps, scope_desc = self._get_active_nav_steps_list()
        if steps is None:
            messagebox.showinfo("提示", "请先选中一个关卡，或切换为全局路线！")
            return
        st = self._get_selected_stage_entry()
        init_kw = st.get("name", "") if st else ""
        kw = simpledialog.askstring(
            "添加中文识字找关步骤 (Windows 原生 OCR)",
            f"将添加到路线【{scope_desc}】\n请输入要识别并点击的界面中文/文字（如关卡名或按钮文字）：",
            initialvalue=init_kw,
        )
        if not kw or not kw.strip():
            return
        kw = kw.strip()
        delay_s = simpledialog.askfloat("点击后等待", "找到文字并点击后等待秒数：", initialvalue=1.5, minvalue=0.1, maxvalue=20.0)
        steps.append(
            {
                "type": "ocr",
                "name": f"识字点击【{kw}】",
                "text": kw,
                "delay": round(float(delay_s or 1.5), 2),
                "wait_timeout": 8.0,
            }
        )
        self._reload_nav_steps_tree()
        self._refresh_stage_catalog_ui()
        self.save_config()
        self.log(f"✅ 已向【{scope_desc}】添加识字找关步骤：「{kw}」")

    def _edit_nav_step_delay(self):
        sel = self.tree_nav_steps.selection()
        steps, _ = self._get_active_nav_steps_list()
        if not sel or steps is None:
            return
        idx = self.tree_nav_steps.index(sel[0])
        if not (0 <= idx < len(steps)):
            return
        cur_d = float(steps[idx].get("delay", 1.2))
        val = simpledialog.askfloat("修改等待秒数", f"步骤【{steps[idx].get('name', '')}】点击后等待(秒)：", initialvalue=cur_d, minvalue=0.1, maxvalue=30.0)
        if val is not None:
            steps[idx]["delay"] = round(float(val), 2)
            self._reload_nav_steps_tree()
            self.save_config(silent=True)

    def _move_nav_step(self, delta: int):
        sel = self.tree_nav_steps.selection()
        steps, _ = self._get_active_nav_steps_list()
        if not sel or steps is None:
            return
        idx = self.tree_nav_steps.index(sel[0])
        nxt = idx + delta
        if 0 <= idx < len(steps) and 0 <= nxt < len(steps):
            steps[idx], steps[nxt] = steps[nxt], steps[idx]
            self._reload_nav_steps_tree()
            items = self.tree_nav_steps.get_children()
            if 0 <= nxt < len(items):
                self.tree_nav_steps.selection_set(items[nxt])
            self.save_config(silent=True)

    def _delete_nav_step(self):
        sel = self.tree_nav_steps.selection()
        steps, _ = self._get_active_nav_steps_list()
        if not sel or steps is None:
            return
        idx = self.tree_nav_steps.index(sel[0])
        if 0 <= idx < len(steps):
            steps.pop(idx)
            self._reload_nav_steps_tree()
            self._refresh_stage_catalog_ui()
            self.save_config()

    def _test_current_nav_route(self):
        steps, scope_desc = self._get_active_nav_steps_list()
        if not steps:
            messagebox.showinfo("提示", "当前路线还没有任何步骤！")
            return
        self.log(f"🧪 开始测试执行导航路线：【{scope_desc}】({len(steps)} 步)...")
        threading.Thread(
            target=lambda: self._exec_nav_steps(list(steps), label=scope_desc, token=None, ctx=None),
            daemon=True,
        ).start()

    def _test_navigate_selected_stage(self):
        st = self._get_selected_stage_entry()
        if not st:
            messagebox.showinfo("提示", "请先在【📂 关卡库】中选中一个关卡！")
            return
        self.log(f"🧪 开始测试自动寻找并进入关卡：【[{st.get('category')}] {st.get('name')}】...")
        threading.Thread(
            target=lambda: self._navigate_to_stage(st, role="solo", token=None, ctx=None),
            daemon=True,
        ).start()

    # ==================== 移动板块锚点管理 & 连续局部追踪引擎（浮空岛 / 星际专用） ====================
    def _get_moving_anchors(self, deck: dict = None) -> list:
        d = deck if isinstance(deck, dict) else self.get_cur_deck()
        ancs = d.get("moving_anchors")
        if not isinstance(ancs, list):
            ancs = []
            d["moving_anchors"] = ancs
        return ancs

    def _get_selected_moving_anchor(self):
        nm = (self.var_bind_anchor.get() if hasattr(self, "var_bind_anchor") else "").strip()
        if not nm or nm == "(固定坐标)":
            return None
        for a in self._get_moving_anchors():
            if a.get("name") == nm:
                return a
        return None

    def _refresh_moving_anchors_ui(self):
        deck = self.get_cur_deck()
        ancs = self._get_moving_anchors(deck)
        names = ["(固定坐标)"] + [a.get("name", "板块") for a in ancs]
        if hasattr(self, "bind_anchor_combo"):
            self.bind_anchor_combo["values"] = names
            if self.var_bind_anchor.get() not in names:
                self.var_bind_anchor.set("(固定坐标)")
        if hasattr(self, "sec_moving_tiles"):
            en = bool(deck.get("options", {}).get("moving_tiles_mode", False))
            if ancs or en:
                corr_n = sum(1 for a in ancs if a.get("corridor"))
                parts = []
                if en:
                    parts.append("延后队列✓")
                if ancs:
                    parts.append(f"{len(ancs)}板块(轨道{corr_n})")
                self.sec_moving_tiles.set_summary(" · ".join(parts))
            else:
                self.sec_moving_tiles.set_summary("未启用")

    def _bind_selected_place_to_anchor(self):
        sel = self.tree_place.selection()
        if not sel:
            messagebox.showinfo("提示", "请先在【2.放卡布阵】列表中选中要绑定的放卡步骤！")
            return
        cur_anc = self._get_selected_moving_anchor()
        deck = self.get_cur_deck()
        plist = deck.get("placements", [])
        for iid in sel:
            idx = self.tree_place.index(iid)
            if 0 <= idx < len(plist):
                if cur_anc:
                    plist[idx]["anchor_id"] = cur_anc["id"]
                else:
                    plist[idx].pop("anchor_id", None)
        self._reload_place_tree()
        self.save_config()
        if cur_anc:
            self.log(f"🔗 已将选中的 {len(sel)} 个放卡步骤绑定到移动板块【{cur_anc['name']}】！")
        else:
            self.log(f"🔗 已将选中的 {len(sel)} 个放卡步骤恢复为【固定坐标】模式。")

    def _delete_selected_anchor(self):
        cur_anc = self._get_selected_moving_anchor()
        if not cur_anc:
            messagebox.showinfo("提示", "请先在【绑定板块】下拉框中选择要删除的移动板块！")
            return
        if not messagebox.askyesno("确认删除", f"确定删除移动板块锚点【{cur_anc['name']}】吗？绑定到该板块的步骤将恢复为固定坐标。"):
            return
        deck = self.get_cur_deck()
        aid = cur_anc["id"]
        deck["moving_anchors"] = [a for a in self._get_moving_anchors(deck) if a.get("id") != aid]
        for p in deck.get("placements", []):
            if p.get("anchor_id") == aid:
                p.pop("anchor_id", None)
        self.var_bind_anchor.set("(固定坐标)")
        self._refresh_moving_anchors_ui()
        self._reload_place_tree()
        self.save_config()
        self.log(f"🗑 已删除移动板块锚点【{cur_anc['name']}】。")

    def _test_track_selected_anchor(self):
        cur_anc = self._get_selected_moving_anchor()
        if not cur_anc:
            messagebox.showinfo("提示", "请先在【绑定板块】下拉框中选择一个移动板块锚点！")
            return

        def _run():
            fake_ctx = {"hwnd": self.hwnd, "capturer": FastWindowCapturer(), "anchor_state": {}}
            ok, ax, ay, vx, vy, sc = self._locate_anchor_live(cur_anc, ctx=fake_ctx)
            if ok:
                dx = ax - int(cur_anc.get("base_x", ax))
                dy = ay - int(cur_anc.get("base_y", ay))
                self.log(
                    f"🛸 [测追踪成功] 板块【{cur_anc['name']}】当前坐标 ({ax}, {ay})，"
                    f"相对基准偏移 ({dx:+d}, {dy:+d})，匹配度={sc:.2f}"
                )
            else:
                self.log(f"⚠ [测追踪未命中] 板块【{cur_anc['name']}】当前画面未找到锚点（匹配度={sc:.2f}），请确认画面已进入战斗或适当扩大轨道范围！")

        threading.Thread(target=_run, daemon=True).start()

    def _locate_anchor_live(self, anchor: dict, ctx=None, screen: Image.Image = None):
        """
        【移动板块刚体锚点实时追踪】：
        1. 若配置了活动轨道框 corridor，只在轨道内搜索（彻底隔离长得一模一样的相邻板块）；
        2. 启用连续局部追踪时，优先在上一帧速度外推预测位置的 ±85px 窗口内锁定（~1.5ms，绝不跨板跳变）；
        3. 自动维护 EMA 瞬时速度 (vx, vy) 供提前量补偿。
        返回: (found, ax, ay, vx, vy, score)
        """
        tpl_name = anchor.get("template", "")
        tpl_path = os.path.join(NAV_TEMPLATE_DIR, tpl_name) if tpl_name else ""
        if not tpl_path or not os.path.exists(tpl_path):
            return False, 0, 0, 0.0, 0.0, 0.0
        hwnd = self._ctx_hwnd(ctx)
        cap = self._ctx_cap(ctx)
        scr = screen if screen is not None else cap.capture_full(hwnd)
        if scr is None:
            return False, 0, 0, 0.0, 0.0, 0.0
        sw, sh = scr.size
        thresh = float(anchor.get("thresh", 0.72) or 0.72)
        corr = anchor.get("corridor")
        if corr and len(corr) == 4:
            bx0 = max(0, min(sw - 1, int(corr[0])))
            by0 = max(0, min(sh - 1, int(corr[1])))
            bx1 = max(bx0 + 20, min(sw, int(corr[2])))
            by1 = max(by0 + 20, min(sh, int(corr[3])))
        else:
            bx0, by0, bx1, by1 = 0, 0, sw, sh

        aid = anchor.get("id", anchor.get("name", ""))
        st_map = ctx.setdefault("anchor_state", {}) if isinstance(ctx, dict) else {}
        prev = st_map.get(aid)
        now_t = time.perf_counter()

        found, ax, ay, sc = False, 0, 0, 0.0
        # 第一步：连续帧局部预测窗口追踪（防同轨道长得一模一样的板块互串！）
        if anchor.get("use_local_track", True) and prev is not None and (now_t - prev["ts"]) <= 2.5:
            dt_pred = max(0.0, now_t - prev["ts"])
            px = int(round(prev["x"] + prev["vx"] * dt_pred))
            py = int(round(prev["y"] + prev["vy"] * dt_pred))
            pad = 90
            lx0 = max(bx0, px - pad)
            ly0 = max(by0, py - pad)
            lx1 = min(bx1, px + pad)
            ly1 = min(by1, py + pad)
            if (lx1 - lx0) >= 24 and (ly1 - ly0) >= 24:
                ok_l, mx, my, sc_l = match_template_numpy(scr.crop((lx0, ly0, lx1, ly1)), tpl_path, thresh)
                if ok_l:
                    found, ax, ay, sc = True, lx0 + mx, ly0 + my, sc_l

        # 第二步：若局部窗口未命中或首次锁定，在完整轨道范围内搜
        if not found:
            ok_g, mx, my, sc_g = match_template_numpy(scr.crop((bx0, by0, bx1, by1)), tpl_path, thresh)
            sc = sc_g
            if ok_g:
                found, ax, ay = True, bx0 + mx, by0 + my

        if not found:
            return False, 0, 0, 0.0, 0.0, sc

        vx, vy = 0.0, 0.0
        if prev is not None:
            dt = now_t - prev["ts"]
            if 0.015 <= dt <= 1.5:
                inst_vx = (ax - prev["x"]) / dt
                inst_vy = (ay - prev["y"]) / dt
                vx = 0.65 * inst_vx + 0.35 * prev.get("vx", 0.0)
                vy = 0.65 * inst_vy + 0.35 * prev.get("vy", 0.0)
        st_map[aid] = {"x": ax, "y": ay, "ts": now_t, "vx": vx, "vy": vy}
        return True, ax, ay, vx, vy, sc

    def _resolve_step_xy(self, step: dict, cur_deck: dict, ctx=None):
        """解析放卡步骤此刻的真实目标坐标：固定步骤直接返回 (x,y)；绑定移动板块时实时追锚点并加提前量补偿"""
        aid = (step.get("anchor_id") or "").strip()
        if not aid:
            return True, int(step["x"]), int(step["y"]), ""
        anchor = None
        for a in (cur_deck.get("moving_anchors") or []):
            if a.get("id") == aid:
                anchor = a
                break
        if anchor is None:
            return True, int(step["x"]), int(step["y"]), ""

        ok1, ax, ay, vx, vy, sc = self._locate_anchor_live(anchor, ctx=ctx)
        if not ok1:
            return False, 0, 0, f"板块[{anchor.get('name', aid)}]未锁定({sc:.2f})"
        # 若首次锁定尚无速度估计，隔 45ms 补采一帧算出实时移动速度以防高速板块落偏
        st_map = ctx.setdefault("anchor_state", {}) if isinstance(ctx, dict) else {}
        if abs(vx) < 1.0 and abs(vy) < 1.0 and not st_map.get(f"_vel_init_{aid}"):
            time.sleep(0.045)
            ok2, ax2, ay2, vx2, vy2, sc2 = self._locate_anchor_live(anchor, ctx=ctx)
            if ok2:
                ax, ay, vx, vy, sc = ax2, ay2, vx2, vy2, sc2
            st_map[f"_vel_init_{aid}"] = True

        # 点击卡槽 -> 落子耗时约 85ms，保守施加提前量补偿（上限 ±38px 防抖动飞出）
        lead_x = max(-38.0, min(38.0, vx * 0.085))
        lead_y = max(-38.0, min(38.0, vy * 0.085))
        dx_rel = int(step["x"]) - int(anchor.get("base_x", step["x"]))
        dy_rel = int(step["y"]) - int(anchor.get("base_y", step["y"]))
        tx = int(round(ax + dx_rel + lead_x))
        ty = int(round(ay + dy_rel + lead_y))
        hwnd = self._ctx_hwnd(ctx)
        l, t, r, b = get_window_rect(hwnd)
        iw, ih = r - l, b - t
        if iw > 100 and ih > 100 and not (20 <= tx < iw - 20 and 20 <= ty < ih - 20):
            return False, 0, 0, f"板块[{anchor.get('name', aid)}]暂漂出画面"
        return True, tx, ty, f"追[{anchor.get('name', aid)}]({ax},{ay})"

    # ==================== 后台自动执行动作 ====================
    def _is_active(self, token=None) -> bool:
        if token is None:
            return True
        return self.running and (token in self._active_tokens)

    def _ctx_hwnd(self, ctx=None) -> int:
        return int(ctx["hwnd"]) if (ctx and ctx.get("hwnd")) else self.hwnd

    def _ctx_cap(self, ctx=None):
        return ctx["capturer"] if (ctx and ctx.get("capturer") is not None) else CAPTURER

    def _ctx_deck(self, ctx=None) -> dict:
        if ctx and ctx.get("acc") is not None:
            acc = ctx["acc"]
            decks = acc.get("decks") or {}
            dname = ctx.get("deck_name") or acc.get("active_deck") or ""
            if dname in decks:
                d = decks[dname]
                d.setdefault("enter_clicks", [])
                d.setdefault("cards", [])
                d.setdefault("placements", [])
                d.setdefault("hero", {"enabled": True, "on_continue": False, "on_start": False, "x": 960, "y": 660, "wait_before": 3.0, "wait_after": 4.0, "clicks": 2})
                opts = d.setdefault("options", {})
                opts.setdefault("auto_collect_fire", False)
                opts.setdefault("wait_for_fire", True)
                opts.setdefault("verify_placed", True)
                opts.setdefault("loop_placements", False)
                opts.setdefault("continue_resets_battle", False)
                return d
        return self.get_cur_deck()

    def _ctx_fire_roi(self, ctx=None):
        """
        火苗监测区四级优先级（每局进战斗自动锁定最准，适配不同卡数与分辨率）：
        1. 本局进战斗自动锁定的 ctx["auto_fire_roi"]
        2. 当前卡组方案专属 deck["fire_ocr_roi"]
        3. 当前账号默认 acc["fire_ocr_roi"]
        4. 全局兜底 config["fire_ocr_roi"]
        """
        if ctx:
            auto_r = ctx.get("auto_fire_roi")
            if auto_r and len(auto_r) == 4:
                return auto_r
        deck = self._ctx_deck(ctx)
        d_roi = deck.get("fire_ocr_roi")
        if d_roi and len(d_roi) == 4:
            return d_roi
        if ctx and ctx.get("acc") is not None:
            a_roi = ctx["acc"].get("fire_ocr_roi")
            if a_roi and len(a_roi) == 4:
                return a_roi
        else:
            _, owner, _ = self._get_active_decks_store()
            a_roi = owner.get("fire_ocr_roi")
            if a_roi and len(a_roi) == 4:
                return a_roi
        return self.config.get("fire_ocr_roi")

    def _auto_lock_fire_roi_for_battle(self, ctx=None, screen: Image.Image = None, save_to_deck: bool = True):
        """进入战斗后自动定位并锁定本局火苗数字框 [l, t, r, b]，返回 (roi, fire_val) 或 (None, None)"""
        hwnd = self._ctx_hwnd(ctx)
        cap = self._ctx_cap(ctx)
        img = screen if screen is not None else (cap.capture_full(hwnd) if (hwnd and user32.IsWindow(hwnd)) else None)
        if img is None:
            return None, None
        cur_deck = self._ctx_deck(ctx)
        roi, val, _ = auto_locate_fire_roi(img, deck_cards=cur_deck.get("cards"))
        if roi is None:
            return None, None
        if ctx is not None:
            ctx["auto_fire_roi"] = list(roi)
        if save_to_deck:
            old_r = cur_deck.get("fire_ocr_roi")
            if old_r != list(roi):
                cur_deck["fire_ocr_roi"] = list(roi)
                try:
                    self.root.after(0, lambda: self.save_config(silent=True))
                except Exception:
                    pass
        ctx_aid = ctx.get("acc_id", "") if ctx else ""
        if (not ctx_aid) or (ctx_aid == self.config.get("active_account_id")):
            self.latest_fire_val = val
            try:
                self.root.after(0, lambda v=val: (self.lbl_fire_live.config(text=f"🔥 实时火苗: {v}"), self._redraw_canvas_overlays()))
            except Exception:
                pass
        pfx = self._ctx_prefix(ctx)
        self.log(f"{pfx}🎯 [自动锁火苗] 本局已自动锁定火苗位置 {roi}（当前火苗: {val}）")
        return roi, val

    def _manual_auto_locate_fire_roi(self):
        """手动点击【🔍寻火】立即自动扫描当前战斗画面并锁定火苗区"""
        img = CAPTURER.capture_full(self.hwnd) or self.current_pil_img
        if img is None:
            messagebox.showinfo("提示", "尚未获取到游戏画面，请先打开游戏并进入战斗！")
            return
        roi, val = self._auto_lock_fire_roi_for_battle(ctx=None, screen=img, save_to_deck=True)
        if roi is None:
            messagebox.showinfo("未检测到战斗火苗框", "当前画面未识别到战斗左上角的火苗数字框。\n请在【已进入战斗且顶栏可见】时再试，或右键手动框选。")
        else:
            self._redraw_canvas_overlays()
            messagebox.showinfo("自动锁定成功", f"已自动定位并锁定火苗区：{roi}\n当前识别火苗数值：{val}\n\n（挂机时每次进入战斗也会自动重新锁定！）")

    def _ctx_card(self, card_name: str, ctx=None):
        for c in self._ctx_deck(ctx).get("cards", []):
            if c["name"] == card_name:
                return c
        return None

    def _ctx_prefix(self, ctx=None) -> str:
        if ctx and ctx.get("acc_name") and (ctx.get("is_team") or len(self._active_runs) > 1):
            r_tag = {"host": "房主", "member": "队员", "solo": "单刷"}.get(ctx.get("role", ""), "")
            return f"[{r_tag}:{ctx.get('acc_name', '')}] "
        return ""

    def _update_team_progress_ui(self, acc_name: str, short_status: str):
        with self._team_lock:
            self._team_status[acc_name] = short_status
            summary = " | ".join(f"{k}:{v}" for k, v in self._team_status.items())
        hdr = "🤝 联刷中" if self.team_running else "⚡ 多号运行中"
        self.root.after(0, lambda t=f"{hdr} · {summary}": self.lbl_bot_progress.config(text=t))

    def _exec_enter_sequence(self, token=None, ctx=None):
        hwnd = self._ctx_hwnd(ctx)
        deck = self._ctx_deck(ctx)
        deck_name = ctx.get("deck_name", "") if ctx else self.var_active_deck.get()
        pfx = self._ctx_prefix(ctx)
        self.log(f"{pfx}>>> 执行【选卡组({deck_name}) & 开战/准备】...")
        for step in deck.get("enter_clicks", []):
            if not self._is_active(token):
                return
            bg_click(hwnd, step["x"], step["y"])
            self.log(f"  {pfx}[进图] 后台点击 {step['name']} ({step['x']}, {step['y']})")
            self._sleep_interruptible(float(step.get("delay", 0.8)), token)

    def _sleep_interruptible(self, seconds: float, token=None):
        end_t = time.time() + max(0.0, seconds)
        while time.time() < end_t:
            if token is not None:
                if not self._is_active(token):
                    return
            elif not self.running:
                return
            time.sleep(0.08)

    def _bg_glide_and_click(self, x: int, y: int, hwnd: int = 0):
        """带虚拟鼠标平滑移入与较长按住时间的点击（专门适配 Flash 角色放置与灵敏度高的控件）"""
        h = int(hwnd or self.hwnd)
        bg_move(h, max(10, x - 60), y)
        time.sleep(0.05)
        bg_move(h, max(10, x - 20), y)
        time.sleep(0.05)
        cx, cy = _to_client_xy(h, x, y)
        lparam = make_lparam(cx, cy)
        user32.PostMessageW(h, WM_MOUSEMOVE, 0, lparam)
        time.sleep(0.08)
        user32.PostMessageW(h, WM_LBUTTONDOWN, MK_LBUTTON, lparam)
        time.sleep(0.08)
        user32.PostMessageW(h, WM_LBUTTONUP, 0, lparam)

    def _exec_place_hero(self, wait: bool = True, wait_after: bool = True, token=None, ctx=None):
        hwnd = self._ctx_hwnd(ctx)
        pfx = self._ctx_prefix(ctx)
        hero = self._ctx_deck(ctx).get("hero", {})
        if not hero.get("enabled", False):
            return
        hx, hy = int(hero.get("x", 960)), int(hero.get("y", 660))
        wait_s = float(hero.get("wait_before", 3.0)) if wait else 0.0
        after_s = float(hero.get("wait_after", 4.0)) if wait_after else 0.0
        clicks = max(1, int(hero.get("clicks", 2)))
        if wait_s > 0:
            self.log(f"{pfx}>>> 等待地图加载 {wait_s:.1f}s 后放置角色到 ({hx}, {hy})...")
            self._sleep_interruptible(wait_s, token)
            if not self._is_active(token):
                return
        for i in range(clicks):
            if not self._is_active(token):
                return
            self._bg_glide_and_click(hx, hy, hwnd=hwnd)
            self.log(f"  {pfx}[放角色] 第 {i+1}/{clicks} 次平滑移入并点击角色落点 ({hx}, {hy})")
            if i < clicks - 1:
                self._sleep_interruptible(0.45, token)
        if after_s > 0 and self._is_active(token):
            self.log(f"{pfx}>>> 角色已放置，等待开局倒计时/动画 {after_s:.1f}s 后开始放卡...")
            self._sleep_interruptible(after_s, token)

    def _wait_battle_and_place_hero(self, tpl_hero: str, max_wait: float = 45.0, token=None, ctx=None):
        """
        点完【开始】或【继续战斗】后，耐心等待战斗加载与【请放置您的角色】真正出现：
        - 已截取 stage_place_hero.png 时：严格死等【请放置您的角色】真正弹出(兼容初次加载慢，最长等 45s)，
          绝不因为顶部先出现“火苗=50”或加载画面而抢跑漏放！
        - 放完后还会确认提示是否消失，若仍在则补点，确保 100% 稳放人物！
        """
        hwnd = self._ctx_hwnd(ctx)
        cap = self._ctx_cap(ctx)
        pfx = self._ctx_prefix(ctx)
        has_tpl = os.path.exists(tpl_hero)
        if not has_tpl:
            self._exec_place_hero(wait=True, wait_after=True, token=token, ctx=ctx)
            return

        self.log(f"{pfx}>>> 正在等待地图加载并监测【请放置您的角色】弹出（初次加载较慢也会耐心等待，最长 {int(max_wait)}s）...")
        deadline = time.time() + max_wait
        best_h_seen = 0.0
        last_wait_log = time.time()

        # 先等 0.8s 让房间界面切走
        self._sleep_interruptible(0.8, token)
        while self._is_active(token) and time.time() < deadline:
            sc_now = cap.capture_full(hwnd)
            if sc_now is not None:
                ok_h, _, _, sc_h = match_template_numpy(sc_now, tpl_hero, 0.58)
                if sc_h > best_h_seen:
                    best_h_seen = sc_h
                if ok_h:
                    if not self._is_active(token):
                        return
                    self.log(f"{pfx}🎯 捕捉到【请放置您的角色】(匹配度={sc_h:.2f})，立刻放置角色！")
                    self._sleep_interruptible(0.25, token)
                    self._exec_place_hero(wait=False, wait_after=False, token=token, ctx=ctx)
                    # 二次确认：若 0.35s 后【请放置您的角色】提示仍在，补点一次确保 100% 落位！
                    self._sleep_interruptible(0.35, token)
                    if not self._is_active(token):
                        return
                    sc_chk = cap.capture_full(hwnd)
                    if sc_chk is not None:
                        still_there, _, _, _ = match_template_numpy(sc_chk, tpl_hero, 0.58)
                        if still_there and self._is_active(token):
                            hero = self._ctx_deck(ctx).get("hero", {})
                            hx, hy = int(hero.get("x", 960)), int(hero.get("y", 660))
                            self.log(f"  {pfx}[放角色] 提示仍在，自动补点确认落位...")
                            self._bg_glide_and_click(hx, hy, hwnd=hwnd)
                    # 角色确认落位后再执行放后等待
                    after_s = float(self._ctx_deck(ctx).get("hero", {}).get("wait_after", 4.0))
                    if after_s > 0 and self._is_active(token):
                        self.log(f"{pfx}>>> 角色已稳妥放置，等待开局倒计时/动画 {after_s:.1f}s 后开始放卡...")
                        self._sleep_interruptible(after_s, token)
                    return

            if time.time() - last_wait_log >= 5.0:
                last_wait_log = time.time()
                self.log(f"{pfx}⏳ 仍在等待进图/【请放置您的角色】出现...（当前最高匹配={best_h_seen:.2f}）")
            self._sleep_interruptible(0.20, token)

        if self._is_active(token):
            self.log(f"{pfx}⚠ 等待【请放置您的角色】超时(最高匹配={best_h_seen:.2f})，执行兜底放置角色。")
            self._exec_place_hero(wait=False, wait_after=True, token=token, ctx=ctx)

    def _sample_slot_brightness(self, img: Image.Image, cx: int, cy: int) -> float:
        """采样卡槽上半部卡面区域的平均亮度（冷却遮罩总从顶部开始覆盖，检测最灵敏准确）"""
        if img is None:
            return -1.0
        iw, ih = img.size
        box = (max(0, cx - 22), max(0, cy - 28), min(iw, cx + 22), min(ih, cy + 16))
        if box[2] <= box[0] or box[3] <= box[1]:
            return -1.0
        arr = np.asarray(img.crop(box).convert("L"), dtype=np.float32)
        return float(arr.mean())

    def _read_fire_from_img(self, img: Image.Image, ctx=None):
        roi = self._ctx_fire_roi(ctx)
        if not roi or len(roi) != 4 or img is None:
            return None
        val, _, _ = FIRE_OCR.read_number(img.crop((roi[0], roi[1], roi[2], roi[3])))
        return val

    def _capture_slot_rgb_roi(self, cx: int, cy: int, ctx=None):
        """
        极速局部 ROI 采集卡槽 RGB 图像与代表亮度（专防飞向左上角的巨型火苗光球干扰）：
        - 仅在真正被巨型金黄火球大面积遮挡 (>55%) 时稍等 0.16s 待火球飞过再重采，
          避免金黄配色卡（如【蜜糖】）每次都被误判为火球白等 0.16s！
        - 返回 (rgb_float32, median_gray, orb_ratio)；失败返回 (None, -1.0, 0.0)
        """
        hwnd = self._ctx_hwnd(ctx)
        cap = self._ctx_cap(ctx)
        rgb = None
        gray = None
        orb_ratio = 0.0
        for attempt in range(2):
            roi_img = cap.capture_roi(hwnd, max(0, cx - 22), max(0, cy - 28), cx + 22, cy + 16)
            if roi_img is None:
                return None, -1.0, 0.0
            rgb = np.asarray(roi_img.convert("RGB"), dtype=np.float32)
            r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
            gray = 0.299 * r + 0.587 * g + 0.114 * b
            is_fire_orb = (r > 215.0) & (g > 155.0) & ((r - b) > 45.0)
            orb_ratio = float(is_fire_orb.mean())
            if attempt == 0 and orb_ratio > 0.55:
                time.sleep(0.16)
                continue
            if orb_ratio > 0.45:
                valid = gray[~is_fire_orb]
                med = float(np.median(valid)) if valid.size >= gray.size * 0.25 else float(np.percentile(gray, 20))
            else:
                med = float(np.median(gray))
            return rgb, med, orb_ratio
        if rgb is None or gray is None:
            return None, -1.0, 0.0
        return rgb, float(np.percentile(gray, 20)), orb_ratio

    def _compare_slot_darkened(self, rgb_before, rgb_after) -> dict:
        """
        【逐像素成对验灰算法】：
        直接比较点击前/后同一块卡槽中完全相同位置的像素，彻底解决以下两大顽疾：
        1. 避免高光/白底卡（如【软糖】）或暗底带火卡（如【火盆】、【蜜糖】）因自身亮黄像素
           在入 CD 变暗后退出火球掩码、被重新计入中位数而人为拉高 b_mid/b_final 导致漏检；
        2. 利用 ~(orb0 ^ orb1) 同步屏蔽飞入或飞出的真实火苗光球，零误报且哪怕只暗 10%~15%
           （全场 >72% 像素同步变暗）也能 100% 精准检出入 CD 或粘卡反向变亮！
        """
        empty = {
            "darkened": False,
            "brightened": False,
            "base_med": -1.0,
            "after_med": -1.0,
            "med_drop": 0.0,
            "rel_drop": 0.0,
            "dark_frac": 0.0,
            "bright_frac": 0.0,
        }
        if rgb_before is None or rgb_after is None or rgb_before.shape != rgb_after.shape:
            return empty
        r0, g0, b0 = rgb_before[:, :, 0], rgb_before[:, :, 1], rgb_before[:, :, 2]
        r1, g1, b1 = rgb_after[:, :, 0], rgb_after[:, :, 1], rgb_after[:, :, 2]
        gr0 = 0.299 * r0 + 0.587 * g0 + 0.114 * b0
        gr1 = 0.299 * r1 + 0.587 * g1 + 0.114 * b1
        orb0 = (r0 > 215.0) & (g0 > 155.0) & ((r0 - b0) > 45.0)
        orb1 = (r1 > 215.0) & (g1 > 155.0) & ((r1 - b1) > 45.0)
        valid = ~(orb0 ^ orb1)
        if int(valid.sum()) < int(gr0.size * 0.25):
            valid = np.ones_like(gr0, dtype=bool)
        g0v = gr0[valid]
        g1v = gr1[valid]
        d = g0v - g1v
        base_med = float(np.median(g0v))
        after_med = float(np.median(g1v))
        med_drop = float(np.median(d))
        rel_drop = med_drop / max(1.0, base_med)
        dark_frac = float((d >= 6.0).mean())
        bright_frac = float((d <= -6.0).mean())
        darkened = (
            base_med > 30.0
            and bright_frac <= 0.35
            and dark_frac >= bright_frac * 2.0
            and (
                (med_drop >= 8.0 and rel_drop >= 0.075 and dark_frac >= 0.52)
                or (med_drop >= 5.5 and dark_frac >= 0.70)
            )
        )
        brightened = (
            base_med > 30.0
            and dark_frac <= 0.30
            and bright_frac >= dark_frac * 2.0
            and med_drop <= -7.0
            and bright_frac >= 0.55
        )
        return {
            "darkened": darkened,
            "brightened": brightened,
            "base_med": base_med,
            "after_med": after_med,
            "med_drop": med_drop,
            "rel_drop": rel_drop,
            "dark_frac": dark_frac,
            "bright_frac": bright_frac,
        }

    def _sample_slot_brightness_roi(self, cx: int, cy: int, ctx=None) -> float:
        """兼容旧调用：返回卡槽局部 ROI 的代表亮度中位数"""
        _, med, _ = self._capture_slot_rgb_roi(cx, cy, ctx=ctx)
        return med

    def _read_fire_fast(self, ctx=None):
        """极速局部 ROI 识别实时火苗（耗时 ~1ms，按账号独立火苗区）"""
        roi = self._ctx_fire_roi(ctx)
        if not roi or len(roi) != 4:
            return None
        hwnd = self._ctx_hwnd(ctx)
        cap = self._ctx_cap(ctx)
        roi_img = cap.capture_roi(hwnd, roi[0], roi[1], roi[2], roi[3])
        if roi_img is None:
            return None
        val, _, _ = FIRE_OCR.read_number(roi_img)
        return val

    def _get_card_icon_vec(self, icon_name: str):
        """加载并缓存卡槽 32x32 图标的零均值单位向量（用于 0.4ms 判定顶栏卡片是否仍在战斗画面中）"""
        if not icon_name:
            return None
        key = os.path.basename(icon_name)
        if key in self._card_icon_vec_cache:
            return self._card_icon_vec_cache[key]
        path = os.path.join(CARD_ICON_DIR, key)
        if not os.path.exists(path):
            self._card_icon_vec_cache[key] = None
            return None
        try:
            with Image.open(path) as im:
                arr = np.asarray(im.convert("RGB").resize((32, 32), Image.Resampling.BILINEAR), dtype=np.float32).ravel()
            arr = arr - float(arr.mean())
            norm = float(np.linalg.norm(arr))
            vec = (arr / norm) if norm > 1e-6 else None
        except Exception:
            vec = None
        self._card_icon_vec_cache[key] = vec
        return vec

    def _card_slot_icon_score(self, card: dict, hwnd: int, cap):
        """计算当前画面卡槽位置与已保存卡片图标的 RGB 归一化相关度 (-1~1)；无图标时返回 None"""
        vec = self._get_card_icon_vec(card.get("icon", ""))
        if vec is None:
            return None
        l, t, r, b = get_window_rect(hwnd)
        iw, ih = r - l, b - t
        if iw < 100 or ih < 100:
            return None
        rx = max(24, int(iw * 0.022))
        ry = max(28, int(ih * 0.036))
        cx, cy = int(card["x"]), int(card["y"])
        crop = cap.capture_roi(hwnd, max(0, cx - rx), max(0, cy - ry), min(iw, cx + rx), min(ih, cy + ry))
        if crop is None:
            return None
        arr = np.asarray(crop.convert("RGB").resize((32, 32), Image.Resampling.BILINEAR), dtype=np.float32).ravel()
        arr = arr - float(arr.mean())
        norm = float(np.linalg.norm(arr))
        if norm <= 1e-6:
            return 0.0
        return float(np.dot(arr / norm, vec))

    def _is_battle_card_bar_visible(self, card: dict, ctx=None) -> bool:
        """
        卡槽视觉指纹锁（专防翻宝箱/结算/房间列表等亮色非战斗界面误点！）：
        - 真实战斗画面（含卡片冷却变灰）时，卡槽与原卡片图标 RGB 相关度通常在 0.70~0.98；
        - 一旦切到【翻宝箱】或【选卡房间】，顶栏被蓝色边框/其他界面覆盖，相关度骤降到 < 0.35！
        - 若当前卡因飞过金黄火球短暂低于 0.45，再抽查 1 张距离最远的参考卡；两张都不匹配则 100% 确认已离场，零误点立刻交回阶段识别！
        """
        hwnd = self._ctx_hwnd(ctx)
        cap = self._ctx_cap(ctx)
        sc1 = self._card_slot_icon_score(card, hwnd, cap)
        if sc1 is None:
            return True
        if sc1 >= 0.45:
            return True
        # 防止飞向左上角的巨型火苗光球刚好盖住单张卡：抽查距离最远的另一张带图标卡片
        deck = self._ctx_deck(ctx)
        best_other = None
        best_dist = -1
        cx = int(card["x"])
        for other in deck.get("cards", []):
            if other is card or other.get("name") == card.get("name"):
                continue
            if not other.get("icon"):
                continue
            dist = abs(int(other.get("x", 0)) - cx)
            if dist > best_dist:
                best_dist = dist
                best_other = other
        if best_other is not None:
            sc2 = self._card_slot_icon_score(best_other, hwnd, cap)
            if sc2 is not None and sc2 >= 0.45:
                return True
        return False

    def _exec_single_placement(self, step: dict, verify: bool = False, screen_before: Image.Image = None, ctx=None, fast: bool = False):
        """
        【抗火球干扰 + 安全回点卡槽验亮法】：
        返回状态码:
          - "ok"        : 确认放卡成功
          - "cd"        : 卡片仍在冷却 CD 中（未拿起，未做第3下回点）
          - "bounced"   : 卡片明明就绪拿起来了，但该格子放不下去（已干净退回卡槽）
        """
        hwnd = self._ctx_hwnd(ctx)
        pfx = self._ctx_prefix(ctx)
        cname = step.get("card_name", "")
        card = self._ctx_card(cname, ctx)
        if not card:
            self.log(f"{pfx}⚠ 找不到卡片【{cname}】的卡槽坐标，跳过该步！")
            return "ok"
        cx, cy = card["x"], card["y"]
        gx, gy = step["x"], step["y"]
        card_cost = int(card.get("cost", 0))

        # 铲子专属逻辑：无火苗消耗、无CD，点铲子 -> 点目标格 -> 补一次右键防空地粘铲子
        if "铲" in cname:
            if step.get("anchor_id"):
                ok_a, gx, gy, _ = self._resolve_step_xy(step, self._ctx_deck(ctx), ctx=ctx)
                if not ok_a:
                    return "anchor_miss"
            bg_click_fast(hwnd, cx, cy)
            time.sleep(0.065)
            bg_click_fast(hwnd, gx, gy)
            time.sleep(0.055)
            bg_right_click(hwnd, gx, gy)
            self.log(f"  {pfx}✅ [铲除卡片] 【{cname}】({cx},{cy}) -> ({gx},{gy})")
            return "ok"

        # 1) 卡槽视觉指纹锁（0.4ms 零开销）：一旦切到【翻宝箱/房间/结算】等亮色非战斗界面，卡槽图标消失，立刻中止点击绝不误点宝箱！
        if verify and not self._is_battle_card_bar_visible(card, ctx=ctx):
            return "modal"

        rgb_init, b_init, orb_init = self._capture_slot_rgb_roi(cx, cy, ctx=ctx) if verify else (None, -1.0, 0.0)
        # 2) 弹窗黑幕双重守卫（1ms 零开销）：
        #    a) 结算/继续战斗黑幕会瞬间压暗顶栏卡槽 (b_init < 72)；
        #    b) 也会瞬间压暗左上角白底火苗框（正常白底 p90 > 180，弹窗黑幕下会骤降到 < 135）！
        #    一旦检测到黑幕，立刻中止点击，绝不误点【领取奖励】或【提前翻牌】！
        cur_froi = self._ctx_fire_roi(ctx)
        has_fire_roi = bool(cur_froi and len(cur_froi) == 4)
        if verify:
            if fast and 0.0 <= b_init < 72.0:
                return "modal"
            if has_fire_roi:
                f_roi_img = self._ctx_cap(ctx).capture_roi(
                    hwnd, cur_froi[0], cur_froi[1], cur_froi[2], cur_froi[3]
                )
                if f_roi_img is not None:
                    f_p90 = float(np.percentile(np.asarray(f_roi_img.convert("L"), dtype=np.float32), 90))
                    if f_p90 < 135.0:
                        return "modal"

        # 3) 就绪像素前置 CD 门禁（专防 0 火卡如【软糖】在 CD 结束前最后 70ms 误点造成“前暗后暗”漏判已放下！）：
        #    若本局已记录该卡就绪时的正常卡槽图像 ready_rgb，且此刻逐像素对比明显仍处于暗态，直接零点击返回 "cd"；
        #    超过 10s 安全阀（例如昼夜/雾气光照突变）自动放行试探点击并刷新基线，绝不死锁！
        if verify and ctx is not None and rgb_init is not None:
            ready_rgb_map = ctx.setdefault("card_ready_rgb", {})
            skip_map = ctx.setdefault("card_cd_skip_since", {})
            ready_rgb = ready_rgb_map.get(cname)
            if ready_rgb is not None:
                cmp_cd = self._compare_slot_darkened(ready_rgb, rgb_init)
                if cmp_cd["darkened"]:
                    now_m = time.perf_counter()
                    since = skip_map.get(cname)
                    if since is None:
                        skip_map[cname] = now_m
                        since = now_m
                    if (now_m - since) < 10.0:
                        ctx["last_cd_info"] = f"待CD {cmp_cd['after_med']:.0f}/{cmp_cd['base_med']:.0f},暗{int(cmp_cd['dark_frac'] * 100)}%"
                        return "cd"
                    # 超过 10s 安全阀：清空旧基线允许试探一次
                    ready_rgb_map.pop(cname, None)
                    skip_map.pop(cname, None)
                else:
                    skip_map.pop(cname, None)

        fire_init = self._read_fire_fast(ctx=ctx) if (verify and has_fire_roi) else None

        # 4) 移动板块刚体锚点实时解算（固定坐标步骤 0 开销；若板块暂未锁定/漂出画面，零点击直接返回 "anchor_miss"！）
        if step.get("anchor_id"):
            ok_anc, gx, gy, anc_info = self._resolve_step_xy(step, self._ctx_deck(ctx), ctx=ctx)
            if not ok_anc:
                if ctx is not None:
                    ctx["last_cd_info"] = anc_info
                return "anchor_miss"

        # 1. 点击卡槽拿卡 -> 点击场地放卡
        bg_click_fast(hwnd, cx, cy)
        time.sleep(0.048 if fast else 0.065)
        bg_click_fast(hwnd, gx, gy)

        if not verify:
            self.log(f"  {pfx}[放卡] 选【{cname}】({cx},{cy}) -> 放 ({gx},{gy})")
            return "ok"

        # 2. 等待 2~3 个 Flash 渲染帧再逐像素验暗与验扣火，防止高特效掉帧时抢在变灰前截屏！
        time.sleep(0.090 if fast else 0.105)
        rgb_mid, b_mid, _ = self._capture_slot_rgb_roi(cx, cy, ctx=ctx)
        # 若顶栏在 90ms 内骤降超过 75 且跌破 72（例如 195->36 / 181->67），说明刚好弹出结算/继续黑幕，立刻停止补阵！
        if fast and 0.0 <= b_mid < 72.0 and (b_init - b_mid) >= 75.0:
            return "modal"
        fire_mid = self._read_fire_fast(ctx=ctx) if has_fire_roi else None
        cmp_mid = self._compare_slot_darkened(rgb_init, rgb_mid)

        # 合理扣火区间：若卡片填了真实消耗 (card_cost > 0)，严格按 card_cost 校验防单帧 OCR 抖动误判；
        # 若卡片未填消耗 (card_cost == 0)，则要求第2/3步扣火一致且 >= 50，防止 0 火卡(如软糖/盘子)被偶发 OCR 抖动误判已放下！
        min_drop = max(25, card_cost - 125) if card_cost > 0 else 50
        max_drop = (card_cost + 60) if card_cost > 0 else 650
        fire_mid_dropped = (
            fire_init is not None
            and fire_mid is not None
            and min_drop <= (fire_init - fire_mid) <= max_drop
        )

        # 粘卡自愈：若点完卡槽后卡槽反而大面积变亮，说明刚才鼠标上粘着该卡、刚才这一下正好把卡退回卡槽！
        if cmp_mid["brightened"] and not fire_mid_dropped:
            if ctx is not None and rgb_mid is not None and b_mid > 45.0:
                ctx.setdefault("card_ready_rgb", {})[cname] = rgb_mid
                ctx["last_cd_info"] = f"退回粘卡 {b_init:.0f}->{b_mid:.0f}"
            return "unstuck"

        # 首轮布阵对掉帧宽容：若 0 火卡或已现变暗趋势但尚未完全渲染，补等 75ms 再采样一次，绝不漏检刚入 CD 的卡！
        if (not fast) and (not (cmp_mid["darkened"] or fire_mid_dropped)):
            if card_cost == 0 or cmp_mid["med_drop"] >= 3.0 or cmp_mid["dark_frac"] >= 0.35:
                time.sleep(0.075)
                rgb_mid2, b_mid2, _ = self._capture_slot_rgb_roi(cx, cy, ctx=ctx)
                cmp_mid2 = self._compare_slot_darkened(rgb_init, rgb_mid2)
                if cmp_mid2["darkened"]:
                    rgb_mid, b_mid, cmp_mid = rgb_mid2, b_mid2, cmp_mid2
                    if has_fire_roi:
                        fire_mid = self._read_fire_fast(ctx=ctx)
                        fire_mid_dropped = (
                            fire_init is not None
                            and fire_mid is not None
                            and min_drop <= (fire_init - fire_mid) <= max_drop
                        )

        became_grey = cmp_mid["darkened"]
        if not (became_grey or fire_mid_dropped):
            if ctx is not None:
                br_tag = f",亮{int(cmp_mid['bright_frac'] * 100)}%" if cmp_mid["bright_frac"] >= 0.10 else ""
                ctx["last_cd_info"] = f"{b_init:.0f}->{b_mid:.0f},暗{int(cmp_mid['dark_frac'] * 100)}%{br_tag}"
            return "cd"

        # 3. 确认拿起/扣火了 -> 左键回点卡槽取消未放下的卡（Flash 中右键不能取消拿起的卡！），并立刻移开鼠标防止悬浮动画遮挡卡槽！
        bg_click_fast(hwnd, cx, cy)
        time.sleep(0.018 if fast else 0.02)
        bg_move(hwnd, gx, gy)
        time.sleep(0.075 if fast else 0.09)
        rgb_final, b_final, _ = self._capture_slot_rgb_roi(cx, cy, ctx=ctx)
        fire_final = self._read_fire_fast(ctx=ctx) if has_fire_roi else None
        if fire_final is not None:
            ctx_aid = ctx.get("acc_id", "") if ctx else ""
            if (not ctx_aid) or (ctx_aid == self.config.get("active_account_id")):
                self.latest_fire_val = fire_final
                self.root.after(0, lambda v=fire_final: self.lbl_fire_live.config(text=f"🔥 实时火苗: {v}"))

        cmp_final = self._compare_slot_darkened(rgb_init, rgb_final)
        stayed_grey_in_cd = cmp_final["darkened"]
        # 记录已证实的卡片就绪图像基线（仅当本次确实从亮态成功拿起且非大火球遮挡时更新）
        if ctx is not None and became_grey and rgb_init is not None and b_init > 45.0 and orb_init < 0.45:
            ctx.setdefault("card_ready_rgb", {})[cname] = rgb_init
            ctx.setdefault("card_cd_skip_since", {}).pop(cname, None)

        # 回点退卡后，如果火苗依然净减少合理区间 (未退回)，说明卡片已真正种下；
        # 当 card_cost == 0 时额外要求 fire_mid 也稳定扣火（避免 0 火卡因单帧 OCR 错读假成功！）
        fire_still_spent = (
            fire_init is not None
            and fire_final is not None
            and min_drop <= (fire_init - fire_final) <= max_drop
            and (card_cost > 0 or fire_mid_dropped)
        )
        if stayed_grey_in_cd or fire_still_spent:
            if ctx is not None:
                ctx["last_cd_info"] = ""
            reason = (
                f"验灰入CD({cmp_final['base_med']:.0f}->{cmp_final['after_med']:.0f},暗{int(cmp_final['dark_frac'] * 100)}%)"
                if stayed_grey_in_cd
                else f"回点后净扣火({fire_init}->{fire_final})"
            )
            if fast:
                self.log(f"  {pfx}🔧 [补阵成功/{reason}] 【{cname}】 -> ({gx},{gy})")
            else:
                self.log(f"  {pfx}✅ [放卡成功/{reason}] 【{cname}】 -> ({gx},{gy})")
            return "ok"

        return "bounced"

    # ==================== 三层简洁补阵引擎（🧱基础层 → ⚡辅助层 → ⚔主力层） ====================
    def _build_repair_plan(self, cur_deck: dict, active_steps: list) -> list:
        """
        将第 1 轮布阵整理为严格三层顺序的极速补阵队列（跳过【🚫不补阵】如铲子）：
          1. 🧱基础层（盘子、软糖等解决地图限制的卡）
          2. ⚡辅助层（火盆、坩埚、冰沙等增幅辅助卡）
          3. ⚔主力层（法师蛇、炎凰马、烤串、蜜糖等核心卡）
        对于开局用来骗 CD 的【百变 / 幻鸡】格子，补阵时自动替换为对应相邻本体卡，绝不会变错成废卡！
        """
        cards_by_name = {c["name"]: c for c in cur_deck.get("cards", [])}

        def _role_of(name: str) -> str:
            c = cards_by_name.get(name)
            return _get_card_role(c) if c else _infer_card_role(name)

        tiers = {"base": [], "support": [], "main": []}
        seen = set()

        for i, st in enumerate(active_steps):
            xy = (int(st["x"]), int(st["y"]))
            target = self._resolve_step_repair_card(active_steps, i, cur_deck)
            if not target:
                continue

            tr = _role_of(target)
            if tr not in tiers:
                continue
            key = (tr, target, xy[0], xy[1])
            if key in seen:
                continue
            seen.add(key)
            tiers[tr].append((tr, CARD_ROLE_LABEL.get(tr, tr), target, xy[0], xy[1]))

        return tiers["base"] + tiers["support"] + tiers["main"]

    def _exec_smart_repair_burst(
        self,
        my_token: int,
        ctx: dict,
        cur_deck: dict,
        active_steps: list,
        repair_state: dict,
        set_prog,
        max_slice_s: float = 1.6,
    ):
        """
        三层极速非阻塞补阵（每次最多跑 1.6s 就交回主循环检测继续/结算/战败，绝不漏判结算！）：
        - 严格按【🧱基础层 → ⚡辅助层 → ⚔主力层】巡检空位；
        - 自动跳过冷却中或火苗暂不够的卡（绝不卡在单一步），空位立刻补种、已有卡干净退回不粘手。
        """
        cd_until = repair_state.setdefault("cd_until", {})
        opts = cur_deck["options"]
        wait_fire = bool(opts.get("wait_for_fire", True))
        fire_roi = self._ctx_fire_roi(ctx)
        use_fire = bool(wait_fire and fire_roi and len(fire_roi) == 4)
        slice_deadline = time.perf_counter() + max_slice_s

        tasks = repair_state.get("tasks")
        cursor = int(repair_state.get("cursor", 0))
        if not tasks or cursor >= len(tasks):
            tasks = self._build_repair_plan(cur_deck, active_steps)
            repair_state["tasks"] = tasks
            cursor = 0
            repair_state["cursor"] = 0

        if not tasks:
            return

        while cursor < len(tasks) and self._is_active(my_token) and time.perf_counter() < slice_deadline:
            _, tlabel, cname, tx, ty = tasks[cursor]
            cursor += 1
            repair_state["cursor"] = cursor

            now_m = time.perf_counter()
            if now_m < cd_until.get(cname, 0.0):
                continue
            card = self._ctx_card(cname, ctx)
            if not card:
                continue
            cost = int(card.get("cost", 0))
            if use_fire:
                cf = self._read_fire_fast(ctx=ctx)
                if cf is None:
                    return "modal"  # 不在战斗画面，立刻交回主循环检测结算/继续战斗
                if cost > 0 and cf < cost:
                    continue

            set_prog(f"补阵:{tlabel}[{cname}]", f"🔁 三层补阵：{tlabel}【{cname}】({tx},{ty})")
            res = self._exec_single_placement(
                {"card_name": cname, "x": tx, "y": ty}, verify=True, ctx=ctx, fast=True
            )
            if res == "modal":
                return "modal"
            if res == "cd":
                cd_until[cname] = time.perf_counter() + 2.2
            elif res == "ok":
                cd_until[cname] = time.perf_counter() + 3.0
        return "ok"

    def _exec_collect_fire(self, ctx=None):
        # 扫火苗前先右键取消一次，确保绝对不会拖着未放下的卡片满屏绕圈！
        hwnd = self._ctx_hwnd(ctx)
        l, t, r, b = self.config.get("fire_area", [420, 240, 2150, 1200])
        bg_right_click(hwnd, (l + r) // 2, (t + b) // 2)
        time.sleep(0.03)
        for y in range(t, b, 150):
            for x in range(l, r, 180):
                bg_move(hwnd, x, y)
                time.sleep(0.006)

    def _park_cursor_left(self, ctx=None):
        """将后台虚拟鼠标移至窗口最左侧边缘（不动真实鼠标），防止一局结束回房后悬停触发老鼠详情介绍挡住【开始】按钮"""
        hwnd = self._ctx_hwnd(ctx)
        if not hwnd or not user32.IsWindow(hwnd):
            return
        try:
            l, t, r, b = get_window_rect(hwnd)
            ih = max(200, b - t)
            bg_move(hwnd, 8, ih // 3)
        except Exception:
            bg_move(hwnd, 8, 300)

    def _exec_finish_sequence(self, token=None, ctx=None):
        hwnd = self._ctx_hwnd(ctx)
        pfx = self._ctx_prefix(ctx)
        self.log(f"{pfx}>>> 执行【全关卡通用 · 战斗结束翻牌与收尾】...")
        steps = self.config.get("finish_extra_clicks", [])
        for idx, step in enumerate(steps):
            if not self._is_active(token):
                return
            bg_click(hwnd, step["x"], step["y"])
            self.log(f"  {pfx}[收尾] 后台点击 {step['name']} ({step['x']}, {step['y']})")
            # 最后一步（通常是【完成】）点完立刻把虚拟鼠标移到最左侧，避免回房时悬停到老鼠详情页遮挡【开始】
            if idx == len(steps) - 1:
                time.sleep(0.05)
                self._park_cursor_left(ctx=ctx)
            self._sleep_interruptible(float(step.get("delay", 1.5)), token)
        if self._is_active(token):
            self._park_cursor_left(ctx=ctx)

    # ==================== 主状态机 ====================
    def _get_target_clears_for_key(self, key: str = "", acc: dict = None, include_team_fallback: bool = True) -> int:
        """读取指定账号预设的目标刷关次数（0 = 无限刷；组队联刷队员未单独设目标时自动继承房主目标）"""
        own_val = 0
        if isinstance(acc, dict):
            try:
                own_val = max(0, int(acc.get("target_clears", 0) or 0))
            except Exception:
                own_val = 0
        elif key and key != "default":
            for a in self.config.get("accounts") or []:
                if a.get("id") == key:
                    try:
                        own_val = max(0, int(a.get("target_clears", 0) or 0))
                    except Exception:
                        own_val = 0
                    break
        else:
            _, owner, _ = self._get_active_decks_store()
            try:
                own_val = max(0, int(owner.get("target_clears", self.config.get("target_clears", 0)) or 0))
            except Exception:
                own_val = 0

        if own_val > 0 or not include_team_fallback:
            return own_val

        # 组队联刷联动：队员自身目标为 0（未单独设置）时，自动跟随当前联刷房主的预设目标
        host_id = getattr(self, "_team_host_id", "")
        if host_id and key and key != host_id:
            is_member = key in (getattr(self, "_team_member_ids", None) or [])
            if not is_member and isinstance(acc, dict):
                is_member = bool(acc.get("team_enabled", False) and acc.get("role") == "member" and self.team_running)
            if is_member:
                return self._get_target_clears_for_key(host_id, include_team_fallback=False)
        return 0

    def _sync_target_clears_ui(self):
        """切换账号或启动时同步底部【目标】刷关次数输入框与显示"""
        if not hasattr(self, "var_target_clears"):
            return
        _, owner, _ = self._get_active_decks_store()
        try:
            val = max(0, int(owner.get("target_clears", self.config.get("target_clears", 0)) or 0))
        except Exception:
            val = 0
        self.var_target_clears.set(str(val))
        self._refresh_clear_count_ui()

    def _on_target_clears_change(self, silent_invalid: bool = False):
        """实时保存当前账号的预设刷关次数（支持挂机中途动态修改，0=无限）"""
        raw = (self.var_target_clears.get() if hasattr(self, "var_target_clears") else "").strip()
        if raw == "":
            if silent_invalid:
                return
            val = 0
        else:
            try:
                val = max(0, min(9999, int(raw)))
            except ValueError:
                if silent_invalid:
                    return
                val = 0
        _, owner, _ = self._get_active_decks_store()
        old_val = int(owner.get("target_clears", 0) or 0)
        owner["target_clears"] = val
        if owner is self.config:
            self.config["target_clears"] = val
        if not silent_invalid:
            self.var_target_clears.set(str(val))
        if val != old_val:
            self.save_config(silent=True)
        self._refresh_clear_count_ui()

    def _read_room_number_from_screen(self, ctx=None) -> str:
        """从房间左上角【房间:XXXX】区域用 3 倍放大 WinRT OCR 精准读取当前房号（供组队队员精准入房）"""
        hwnd = self._ctx_hwnd(ctx)
        cap = self._ctx_cap(ctx)
        scr = cap.capture_full(hwnd)
        if scr is None:
            return ""
        w, h = scr.size
        if w < 800 or h < 400:
            return ""
        # 2560x1366 下房号位于 (540, 35, 730, 95)，按窗口比例自适应兼容
        sx = w / 2560.0
        sy = h / 1366.0
        box = (int(540 * sx), int(35 * sy), int(730 * sx), int(95 * sy))
        crop = scr.crop(box)
        up = crop.resize((crop.width * 3, crop.height * 3), Image.Resampling.BICUBIC)
        # 借用 ocr_find_text_winrt 扫描任意数字（先用常见前缀或直接提取全部行）
        tmp_path = os.path.join(DATA_DIR, f"_tmp_rn_{os.getpid()}_{int(time.time()*1000)%100000}.png")
        try:
            up.convert("RGB").save(tmp_path)
            ps = (
                "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
                "Add-Type -AssemblyName System.Runtime.WindowsRuntime;"
                "$asTaskGeneric=([System.WindowsRuntimeSystemExtensions].GetMethods()|Where-Object{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0];"
                "Function Await($t,$r){$m=$asTaskGeneric.MakeGenericMethod($r);$n=$m.Invoke($null,@($t));$n.Wait(-1)|Out-Null;$n.Result};"
                "[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]|Out-Null;"
                "[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]|Out-Null;"
                "[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]|Out-Null;"
                "[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]|Out-Null;"
                f"$f=Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync('{tmp_path.replace(chr(39), chr(39)*2)}')) ([Windows.Storage.StorageFile]);"
                "$s=Await ($f.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream]);"
                "$d=Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($s)) ([Windows.Graphics.Imaging.BitmapDecoder]);"
                "$b=Await ($d.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap]);"
                "$e=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages();"
                "$r=Await ($e.RecognizeAsync($b)) ([Windows.Media.Ocr.OcrResult]);"
                "$r.Text"
            )
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            proc = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
                capture_output=True, text=True, encoding="utf-8", errors="ignore",
                timeout=6.0, startupinfo=si, creationflags=0x08000000,
            )
            m = re.search(r"\d{3,6}", proc.stdout or "")
            return m.group(0) if m else ""
        except Exception:
            return ""
        finally:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except Exception:
                pass

    # ==================== 自动找关 / 进关 / 退房 / 单刷与组队自动换关引擎 ====================
    def _exec_nav_steps(self, steps: list, label: str = "", token=None, ctx=None) -> bool:
        """执行一段关卡导航步骤（支持坐标点击 / 识图找图标 / Windows 原生中文 OCR 识字找关）"""
        if not steps:
            return True
        hwnd = self._ctx_hwnd(ctx)
        cap = self._ctx_cap(ctx)
        pfx = self._ctx_prefix(ctx)
        thresh_def = float(self.config.get("template_threshold", 0.80))
        all_ok = True
        for i, step in enumerate(steps):
            if not self._is_active(token):
                return False
            stype = step.get("type", "click")
            sname = step.get("name") or f"步骤{i+1}"
            delay = max(0.05, float(step.get("delay", 1.2) or 1.2))
            if stype == "click":
                gx, gy = int(step.get("x", 0)), int(step.get("y", 0))
                if gx > 0 or gy > 0:
                    bg_click(hwnd, gx, gy)
                    self.log(f"{pfx}🧭 [{label or '导航'}] ({i+1}/{len(steps)}) 点击【{sname}】({gx}, {gy})")
                self._sleep_interruptible(delay, token)
            elif stype == "template":
                tpl_name = step.get("template", "")
                tpl_path = os.path.join(NAV_TEMPLATE_DIR, tpl_name) if tpl_name else ""
                if tpl_path and not os.path.exists(tpl_path):
                    tpl_path = os.path.join(TEMPLATE_DIR, tpl_name)
                wait_to = max(1.0, float(step.get("wait_timeout", 8.0) or 8.0))
                st_thresh = float(step.get("thresh", min(thresh_def, 0.78)) or 0.78)
                deadline = time.time() + wait_to
                matched = False
                while self._is_active(token) and time.time() < deadline:
                    scr = cap.capture_full(hwnd)
                    if scr is not None and tpl_path and os.path.exists(tpl_path):
                        ok, mx, my, sc = match_template_numpy(scr, tpl_path, st_thresh)
                        if ok:
                            bg_click(hwnd, mx, my)
                            self.log(f"{pfx}🧭 [{label or '导航'}] ({i+1}/{len(steps)}) 识图命中【{sname}】({mx},{my}, 匹配={sc:.2f})")
                            matched = True
                            break
                    self._sleep_interruptible(0.35, token)
                if not matched and self._is_active(token):
                    fbx, fby = int(step.get("x", 0)), int(step.get("y", 0))
                    if fbx > 0 or fby > 0:
                        bg_click(hwnd, fbx, fby)
                        self.log(f"{pfx}⚠ [{label or '导航'}] 识图【{sname}】超时，回退点击预设坐标 ({fbx}, {fby})")
                    else:
                        self.log(f"{pfx}⚠ [{label or '导航'}] 识图【{sname}】未找到目标，跳过此步")
                        all_ok = False
                self._sleep_interruptible(delay, token)
            elif stype == "ocr":
                kw = (step.get("text") or sname).strip()
                wait_to = max(1.5, float(step.get("wait_timeout", 8.0) or 8.0))
                deadline = time.time() + wait_to
                matched = False
                while self._is_active(token) and time.time() < deadline:
                    scr = cap.capture_full(hwnd)
                    if scr is not None:
                        ok, mx, my, txt_got = ocr_find_text_winrt(scr, kw)
                        if ok:
                            bg_click(hwnd, mx, my)
                            self.log(f"{pfx}🧭 [{label or '导航'}] ({i+1}/{len(steps)}) 识字命中「{txt_got}」({mx},{my})")
                            matched = True
                            break
                    self._sleep_interruptible(0.5, token)
                if not matched and self._is_active(token):
                    fbx, fby = int(step.get("x", 0)), int(step.get("y", 0))
                    if fbx > 0 or fby > 0:
                        bg_click(hwnd, fbx, fby)
                        self.log(f"{pfx}⚠ [{label or '导航'}] 识字「{kw}」超时，回退点击预设坐标 ({fbx}, {fby})")
                    else:
                        self.log(f"{pfx}⚠ [{label or '导航'}] 识字未找到「{kw}」")
                        all_ok = False
                self._sleep_interruptible(delay, token)
            elif stype == "team_join_room":
                # 组队队员专属入房步骤：若已获取房主精准房号，直接填【请输入房间号】(1200,160)+点【进入房间】(1445,155)；
                # 若无房号或未进房，自动兜底点击【快速加入】(1500,745)！
                with self._team_lock:
                    rnum = str(getattr(self, "_team_room_number", "") or "").strip()
                joined_by_num = False
                if rnum:
                    self.log(f"{pfx}🤝 [{label or '队员入房'}] 填入房主房号 [{rnum}] 并点击【进入房间】...")
                    bg_clear_and_type(hwnd, 1200, 160, rnum)
                    self._sleep_interruptible(0.25, token)
                    if self._is_active(token):
                        bg_click(hwnd, 1445, 155)
                        self._sleep_interruptible(1.8, token)
                        if self._is_already_in_room_or_battle(ctx=ctx):
                            joined_by_num = True
                if not joined_by_num and self._is_active(token):
                    fbx = int(step.get("x", 1500) or 1500)
                    fby = int(step.get("y", 745) or 745)
                    bg_click(hwnd, fbx, fby)
                    self.log(f"{pfx}🤝 [{label or '队员入房'}] 点击【快速加入】({fbx}, {fby})")
                    self._sleep_interruptible(delay, token)
        if self._is_active(token):
            self._park_cursor_left(ctx=ctx)
        return all_ok

    def _build_stage_nav_route(self, stage_obj: dict, role: str = "solo") -> list:
        """按角色（单刷 / 组队房主 / 组队队员）拼装完整自动找关进房路线"""
        if not isinstance(stage_obj, dict):
            return []
        cat = self._get_stage_catalog()
        cat_name = stage_obj.get("category", "")
        cat_steps = list((cat.get("categories") or {}).get(cat_name, {}).get("enter_steps") or [])
        enter_steps = list(stage_obj.get("enter_steps") or [])
        host_steps = list(stage_obj.get("team_host_steps") or [])
        member_steps = list(stage_obj.get("team_member_steps") or [])
        global_member = list(cat.get("team_join_steps") or [])
        ocr_kw = (stage_obj.get("ocr_keyword") or "").strip()

        if role == "member":
            if member_steps:
                uses_island = any(st.get("type") == "team_join_room" for st in member_steps)
                return (cat_steps + member_steps) if uses_island else member_steps
            if global_member:
                return global_member
            if enter_steps:
                return cat_steps + enter_steps
            if ocr_kw:
                return cat_steps + [{"type": "ocr", "name": f"识字找关【{ocr_kw}】", "text": ocr_kw, "delay": 1.5}]
            return cat_steps

        if role == "host":
            core = host_steps if host_steps else enter_steps
            if not core and ocr_kw:
                core = [{"type": "ocr", "name": f"识字找关【{ocr_kw}】", "text": ocr_kw, "delay": 1.5}]
            return cat_steps + core

        # solo
        core = enter_steps
        if not core and ocr_kw:
            core = [{"type": "ocr", "name": f"识字找关【{ocr_kw}】", "text": ocr_kw, "delay": 1.5}]
        return cat_steps + core

    def _exit_current_room(self, stage_obj: dict = None, token=None, ctx=None) -> bool:
        """自动退出当前房间回到大地图/选关界面（为换关做准备）"""
        cat = self._get_stage_catalog()
        steps = list((stage_obj or {}).get("exit_steps") or []) or list(cat.get("exit_room_steps") or [])
        if not steps:
            self.log(f"{self._ctx_prefix(ctx)}💡 未录制【全局退房回地图】步骤，跳过退房直接执行进关导航。")
            return True
        return self._exec_nav_steps(steps, label="退房回地图", token=token, ctx=ctx)

    def _is_already_in_room_or_battle(self, ctx=None) -> bool:
        """判断当前账号画面是否已经处于【选卡房间】或【战斗内】，避免启动时重复执行导航"""
        hwnd = self._ctx_hwnd(ctx)
        cap = self._ctx_cap(ctx)
        cur_deck_name = ctx.get("deck_name") if (ctx and ctx.get("deck_name")) else self.var_active_deck.get()
        thresh = float(self.config.get("template_threshold", 0.84))
        scr = cap.capture_full(hwnd)
        if scr is None:
            return False
        for tpl_fn, th in [
            ("stage_select.png", thresh),
            ("stage_ready.png", thresh),
            ("stage_place_hero.png", 0.58),
            ("btn_continue.png", thresh),
            ("stage_finish.png", thresh),
        ]:
            tp = self._resolve_template(tpl_fn, cur_deck_name)
            if os.path.exists(tp):
                ok, _, _, _ = match_template_numpy(scr, tp, th)
                if ok:
                    return True
        if self._read_fire_fast(ctx=ctx) is not None:
            return True
        return False

    def _navigate_to_stage(self, stage_obj: dict, role: str = "solo", token=None, ctx=None) -> bool:
        """执行指定关卡的自动寻找与进入流程，并等待房间界面就绪"""
        if not stage_obj:
            return False
        pfx = self._ctx_prefix(ctx)
        st_label = f"[{stage_obj.get('category', '')}] {stage_obj.get('name', '')}"
        route = self._build_stage_nav_route(stage_obj, role=role)
        if not route:
            self.log(f"{pfx}⚠ 关卡【{st_label}】尚未配置进关路线或识字关键词，请先在【4.关卡计划】中录制！")
            return False
        self.log(f"{pfx}🧭 开始自动寻找并进入关卡【{st_label}】({len(route)} 步)...")
        ok = self._exec_nav_steps(route, label=f"进关:{stage_obj.get('name', '')}", token=token, ctx=ctx)
        # 进入后最多等 6 秒确认已到达房间（识别到开始/准备按钮即提前放行）
        hwnd = self._ctx_hwnd(ctx)
        cap = self._ctx_cap(ctx)
        cur_deck_name = ctx.get("deck_name") if (ctx and ctx.get("deck_name")) else self.var_active_deck.get()
        thresh = float(self.config.get("template_threshold", 0.84))
        tpl_sel = self._resolve_template("stage_select.png", cur_deck_name)
        tpl_rdy = self._resolve_template("stage_ready.png", cur_deck_name)
        deadline = time.time() + 6.0
        while self._is_active(token) and time.time() < deadline:
            scr = cap.capture_full(hwnd)
            if scr is not None:
                if role == "member" and os.path.exists(tpl_rdy):
                    f_r, _, _, _ = match_template_numpy(scr, tpl_rdy, thresh)
                    if f_r:
                        self.log(f"{pfx}✅ 已成功进入关卡【{st_label}】房间（检测到准备按钮）！")
                        return True
                if os.path.exists(tpl_sel):
                    f_s, _, _, _ = match_template_numpy(scr, tpl_sel, thresh)
                    if f_s:
                        self.log(f"{pfx}✅ 已成功进入关卡【{st_label}】房间（检测到开战按钮）！")
                        return True
            self._sleep_interruptible(0.4, token)
        return ok

    def _get_plan_owner_for_ctx(self, ctx=None):
        """解析该运行上下文应使用的关卡计划归属对象（组队队员开启跟随时自动共享房主计划）"""
        if ctx and ctx.get("is_team") and ctx.get("role") == "member":
            if self.config.get("team_follow_host_plan", True):
                host_id = getattr(self, "_team_host_id", "")
                if host_id:
                    for a in self.config.get("accounts") or []:
                        if a.get("id") == host_id:
                            return self._get_plan_owner(a), True
        if ctx and isinstance(ctx.get("acc"), dict):
            return self._get_plan_owner(ctx["acc"]), False
        return self._get_plan_owner(), False

    def _get_active_plan_entry(self, owner: dict):
        """返回 (active_index, plan_item, stage_obj, enabled_total, active_rank)；未启用计划队列时返回 (None, None, None, 0, 0)"""
        if not isinstance(owner, dict) or not owner.get("stage_plan_enabled", False):
            return None, None, None, 0, 0
        plan = owner.get("stage_plan") or []
        enabled_indices = [i for i, it in enumerate(plan) if it.get("enabled", True)]
        if not enabled_indices:
            return None, None, None, 0, 0
        for rank, i in enumerate(enabled_indices, start=1):
            it = plan[i]
            tgt = max(0, int(it.get("target", 0) or 0))
            done = max(0, int(it.get("done", 0) or 0))
            if tgt == 0 or done < tgt:
                st = self._get_stage_by_id(it.get("stage_id", "")) or self._get_stage_by_name(
                    it.get("stage_name", ""), it.get("category", "")
                )
                return i, it, st, len(enabled_indices), rank
        return -1, None, None, len(enabled_indices), len(enabled_indices)

    def _apply_stage_deck_for_ctx(self, ctx, stage_obj: dict = None, plan_item: dict = None):
        """按关卡计划/默认卡组自动切换当前账号的卡组方案（若账号中存在该方案名）"""
        if not ctx:
            return
        role = ctx.get("role", "solo")
        acc = ctx.get("acc")
        decks = (acc.get("decks") if isinstance(acc, dict) else self.config.get("decks")) or {}
        candidates = []
        if role == "member":
            if plan_item and plan_item.get("member_deck"):
                candidates.append(plan_item["member_deck"])
            if stage_obj and stage_obj.get("default_deck"):
                candidates.append(stage_obj["default_deck"])
            if stage_obj and stage_obj.get("name"):
                candidates.append(stage_obj["name"])
        else:
            if plan_item and plan_item.get("deck"):
                candidates.append(plan_item["deck"])
            if stage_obj and stage_obj.get("default_deck"):
                candidates.append(stage_obj["default_deck"])
            if stage_obj and stage_obj.get("name"):
                candidates.append(stage_obj["name"])
        chosen = ""
        for cand in candidates:
            c = (cand or "").strip()
            if c and c in decks:
                chosen = c
                break
        if chosen and ctx.get("deck_name") != chosen:
            ctx["deck_name"] = chosen
            if isinstance(acc, dict):
                acc["active_deck"] = chosen
            elif acc is None:
                self.config["active_deck"] = chosen
            # 如果界面当前正看着这个账号，同步刷新下拉框显示
            cur_acc_id = self.config.get("active_account_id", "")
            if (not ctx.get("acc_id")) or ctx.get("acc_id") == cur_acc_id:
                self.root.after(0, lambda d=chosen: (self.var_active_deck.set(d), self._refresh_deck_ui()))
            self.log(f"{self._ctx_prefix(ctx)}🃏 已为新关卡自动切换卡组方案：【{chosen}】")

    def _refresh_clear_count_ui(self):
        """按账号分别展示刷关次数与目标进度（启用关卡计划队列时附带当前关卡名与队列进度）"""
        if not hasattr(self, "lbl_clear_count"):
            return
        cur_k, cur_acc, _ = self._get_current_run_key()
        cur_owner = self._get_plan_owner(cur_acc) if cur_acc else self._get_plan_owner()
        p_idx, p_item, _, p_tot, p_rank = self._get_active_plan_entry(cur_owner)
        if p_item is not None and p_tot > 0:
            st_nm = p_item.get("stage_name", "关卡")
            d_cnt = int(p_item.get("done", 0) or 0)
            t_cnt = int(p_item.get("target", 0) or 0)
            frac = f"{d_cnt}/{t_cnt}" if t_cnt > 0 else f"{d_cnt}"
            self.lbl_clear_count.config(text=f"🏆 {st_nm}: {frac} [{p_rank}/{p_tot}]")
            return
        with self._team_lock:
            items = [
                (k, self._account_clear_names.get(k, k), cnt)
                for k, cnt in self._account_clear_counts.items()
                if cnt > 0
            ]
        if not items:
            tgt = self._get_target_clears_for_key(cur_k, acc=cur_acc)
            sel_st = self._get_stage_by_id(cur_owner.get("selected_stage_id", ""))
            st_pre = f"{sel_st['name']} " if sel_st else ""
            txt = f"🏆 {st_pre}0/{tgt} 次" if tgt > 0 else f"🏆 {st_pre}已刷: 0 次"
        elif len(items) == 1:
            k, nm, cnt = items[0]
            tgt = self._get_target_clears_for_key(k)
            frac = f"{cnt}/{tgt}" if tgt > 0 else f"{cnt}"
            txt = f"🏆 {nm}: {frac} 次" if (nm and nm != "default") else f"🏆 已刷: {frac} 次"
        else:
            parts = []
            for k, nm, cnt in items:
                tgt = self._get_target_clears_for_key(k)
                frac = f"{cnt}/{tgt}" if tgt > 0 else f"{cnt}"
                parts.append(f"{nm}:{frac}")
            txt = "🏆 " + " | ".join(parts)
        self.lbl_clear_count.config(text=txt)

    def _reset_clear_count(self):
        cur_key, _, cur_name = self._get_current_run_key()
        with self._team_lock:
            nonzero_keys = [k for k, c in self._account_clear_counts.items() if c > 0]
            if len(nonzero_keys) >= 2 and self._account_clear_counts.get(cur_key, 0) > 0:
                self._account_clear_counts.pop(cur_key, None)
                self._account_last_clear_ts.pop(cur_key, None)
                self.clear_count = sum(self._account_clear_counts.values())
                msg = f"已清零账号【{cur_name or cur_key}】的刷关次数（其他账号统计保留，再点一次可全部清零）。"
            else:
                self._account_clear_counts.clear()
                self._account_clear_names.clear()
                self._account_last_clear_ts.clear()
                self.clear_count = 0
                self._last_clear_ts = 0.0
                msg = "已将全部账号的刷关次数统计清零。"
        self._refresh_clear_count_ui()
        self.log(msg)

    def _on_target_clears_reached(self, run_key: str, acc_name: str, cnt: int, tgt: int):
        """某个账号达到预设目标次数后在主线程优雅收尾 UI 状态（绝不影响其他未达标账号！）"""
        self._stop_single_bot(run_key, custom_log=(
            f"🎯 账号【{acc_name or '当前窗口'}】已完成预设目标 {cnt}/{tgt} 次，已自动停止该账号挂机！"
        ))
        self._refresh_clear_count_ui()

    def _increment_clear_count(self, ctx=None) -> bool:
        """为当前账号 +1 刷关计数；若达到该账号预设目标次数，立即停掉该账号并返回 True"""
        key = "default"
        acc_name = ""
        acc_obj = None
        run_key = ""
        if ctx:
            key = ctx.get("acc_id") or ctx.get("run_key") or "default"
            run_key = ctx.get("run_key") or key
            acc_name = ctx.get("acc_name") or ""
            acc_obj = ctx.get("acc")
        else:
            cur_k, cur_acc, cur_n = self._get_current_run_key()
            key = cur_k or "default"
            run_key = key
            acc_name = cur_n or ""
            acc_obj = cur_acc
        pfx = self._ctx_prefix(ctx)
        with self._team_lock:
            now = time.time()
            # 按账号独立 15 秒防抖：防止同一号结算动画重复计次，同时不同号同时结算互不影响！
            if now - self._account_last_clear_ts.get(key, 0.0) < 15.0:
                return False
            self._account_last_clear_ts[key] = now
            self._last_clear_ts = now
            cnt = self._account_clear_counts.get(key, 0) + 1
            self._account_clear_counts[key] = cnt
            self._account_clear_names[key] = acc_name or key
            self.clear_count = sum(self._account_clear_counts.values())
        tgt = self._get_target_clears_for_key(key, acc=acc_obj)
        is_team_host = bool(ctx and ctx.get("is_team") and ctx.get("role") == "host")
        is_team_member = bool(ctx and ctx.get("is_team") and ctx.get("role") == "member")

        # 优先检查【关卡计划队列】（单刷 / 组队房主按队列逐关推进并自动换关）
        plan_owner, followed_host = self._get_plan_owner_for_ctx(ctx)
        if plan_owner and plan_owner.get("stage_plan_enabled", False) and (not followed_host):
            p_idx, p_item, cur_stage, p_tot, p_rank = self._get_active_plan_entry(plan_owner)
            if p_item is not None and p_tot > 0:
                p_item["done"] = int(p_item.get("done", 0) or 0) + 1
                p_done = p_item["done"]
                p_tgt = max(0, int(p_item.get("target", 0) or 0))
                st_nm = p_item.get("stage_name", "当前关卡")
                self.root.after(0, self._refresh_stage_plan_ui)
                self.root.after(0, self._refresh_clear_count_ui)
                self.root.after(0, lambda: self.save_config(silent=True))
                t_str = f"/{p_tgt}" if p_tgt > 0 else ""
                self.log(f"{pfx}🏆 计划关卡【{st_nm}】({p_rank}/{p_tot}) 已刷完第 {p_done}{t_str} 次！")

                if p_tgt > 0 and p_done >= p_tgt:
                    nxt_idx, nxt_item, nxt_stage, _, nxt_rank = self._get_active_plan_entry(plan_owner)
                    if nxt_item is not None and nxt_idx is not None and nxt_idx >= 0:
                        # 还有下一关：挂起自动换关指令（绝不停机！）
                        if ctx is not None:
                            ctx["pending_stage_switch"] = {
                                "prev_stage": cur_stage,
                                "prev_name": st_nm,
                                "next_stage": nxt_stage,
                                "next_item": nxt_item,
                                "next_rank": nxt_rank,
                                "total": p_tot,
                            }
                        if is_team_host:
                            with self._team_lock:
                                self._team_stage_seq += 1
                                self._team_stage_target = nxt_stage
                                self._team_stage_plan_item = nxt_item
                                self._team_room_number = ""
                                self._team_host_room_ready = False
                                self._team_members_exited.clear()
                                for mid in self._team_member_ids:
                                    self._team_member_ready[mid] = False
                        self.log(
                            f"{pfx}🔄 计划关卡【{st_nm}】已刷满 {p_done}/{p_tgt} 次，"
                            f"即将自动换关至下一关【{nxt_item.get('stage_name', '')}】({nxt_rank}/{p_tot})！"
                        )
                        return False
                    # 整个关卡计划队列全部完成 -> 优雅停机（组队时通知队员同步停机）
                    if is_team_host:
                        with self._team_lock:
                            self._team_host_finished = True
                            self._team_host_finish_msg = f"房主【{acc_name or '房主'}】已完成全部 {p_tot} 个计划关卡"
                    with self._runs_lock:
                        rinfo = self._active_runs.get(run_key)
                        if rinfo:
                            self._active_tokens.discard(rinfo["token"])
                    self.root.after(0, lambda rk=run_key, nm=acc_name, pt=p_tot: (
                        self._stop_single_bot(rk, custom_log=f"🎉 账号【{nm or '当前窗口'}】已全部完成预设的 {pt} 个关卡刷关计划，已自动停止挂机！"),
                        self._refresh_clear_count_ui(),
                        self._refresh_stage_plan_ui(),
                    ))
                    return True
                return False

        self.root.after(0, self._refresh_clear_count_ui)
        if acc_name:
            t_str = f"/{tgt}" if tgt > 0 else ""
            self.log(f"{pfx}🏆 账号【{acc_name}】累计已刷完第 {cnt}{t_str} 次！")
        else:
            t_str = f"/{tgt}" if tgt > 0 else ""
            self.log(f"{pfx}🏆 本次累计已刷完第 {cnt}{t_str} 次！")

        if tgt > 0 and cnt >= tgt and not (is_team_member and followed_host and plan_owner.get("stage_plan_enabled", False)):
            if is_team_host:
                with self._team_lock:
                    self._team_host_finished = True
                    self._team_host_finish_msg = f"房主【{acc_name or '房主'}】已完成预设目标 {cnt}/{tgt} 次"
            # 立刻作废当前账号 token，防止主线程回调执行前开启下一局
            with self._runs_lock:
                rinfo = self._active_runs.get(run_key)
                if rinfo:
                    self._active_tokens.discard(rinfo["token"])
            self.root.after(0, lambda rk=run_key, nm=acc_name, c=cnt, t=tgt: self._on_target_clears_reached(rk, nm, c, t))
            return True

        # 组队队员兜底：若房主已经达标停机（哪怕队员计次因故少 1 次），本局结算翻牌完毕后立刻同步停机，绝不空等下一局！
        if is_team_member and getattr(self, "_team_host_finished", False):
            reason_msg = getattr(self, "_team_host_finish_msg", "") or "房主已完成预设目标"
            with self._runs_lock:
                rinfo = self._active_runs.get(run_key)
                if rinfo:
                    self._active_tokens.discard(rinfo["token"])
            self.root.after(0, lambda rk=run_key, nm=acc_name, rm=reason_msg: (
                self._stop_single_bot(rk, custom_log=f"🎯 {rm}，队员【{nm or '队员'}】本局结算完毕已同步自动停止！"),
                self._refresh_clear_count_ui(),
            ))
            return True
        return False

    def _get_current_run_key(self):
        """返回当前界面选中账号的唯一运行键、账号对象、账号显示名"""
        _, owner, acc_name = self._get_active_decks_store()
        pinned_acc = owner if (owner is not self.config) else None
        if pinned_acc and pinned_acc.get("id"):
            return pinned_acc["id"], pinned_acc, (acc_name or pinned_acc.get("name", ""))
        return f"hwnd:{int(self.hwnd or 0)}", None, (acc_name or "")

    def _refresh_run_buttons(self, refresh_tree: bool = True):
        """按当前选中账号的运行状态实时刷新顶部启停按钮与账号列表运行标记"""
        th = self._cur_theme()
        with self._runs_lock:
            active_keys = set(self._active_runs.keys())
            total = len(self._active_runs)
        cur_key, _, cur_name = self._get_current_run_key()
        cur_running = cur_key in active_keys
        if hasattr(self, "btn_start"):
            if cur_running:
                s_txt = f"⏹ 停止【{cur_name}】 (F11)" if cur_name else "⏹ 停止后台挂机 (F11)"
                s_bg = th["stop_bg"]
            else:
                if total > 0:
                    s_txt = f"▶ 追加启动【{cur_name}】 (F11)" if cur_name else "▶ 追加启动当前号 (F11)"
                else:
                    s_txt = "▶ 启动后台自动闯关 (F11)"
                s_bg = th["start_bg"]
            self.btn_start.configure(
                text=s_txt, bg=s_bg, fg="#ffffff", activebackground=s_bg,
                activeforeground="#ffffff", relief="flat", bd=0, cursor="hand2",
            )
        if hasattr(self, "btn_team_start"):
            if total > 0:
                tm_txt = f"⏹ 停止全部 ({total}号)" if total >= 2 else "⏹ 停止全部挂机"
                tm_bg = th["stop_bg"]
            else:
                tm_txt = "🤝 组队联刷"
                tm_bg = th["accent"]
            self.btn_team_start.configure(
                text=tm_txt, bg=tm_bg, fg="#ffffff", activebackground=tm_bg,
                activeforeground="#ffffff", relief="flat", bd=0, cursor="hand2",
            )
        if refresh_tree:
            self._reload_accounts_tree()

    def _stop_single_bot(self, run_key: str, custom_log: str = ""):
        """单独停止某一个正在运行的账号，不影响其他并行运行中的账号"""
        with self._runs_lock:
            info = self._active_runs.pop(run_key, None)
            if info:
                self._active_tokens.discard(info["token"])
            rem = len(self._active_runs)
            self.running = rem > 0
            if rem == 0:
                self.team_running = False
                self.worker_threads = []
        if not info:
            self._refresh_run_buttons()
            if custom_log:
                self.log(custom_log)
            return
        with self._team_lock:
            self._team_status.pop(info.get("acc_name", ""), None)
            aid = info.get("acc_id", "")
            if aid:
                self._team_member_ready.pop(aid, None)
                if aid in self._team_member_ids:
                    self._team_member_ids = [x for x in self._team_member_ids if x != aid]
            summary = " | ".join(f"{k}:{v}" for k, v in self._team_status.items())
        self._refresh_run_buttons()
        if rem == 0:
            self.lbl_bot_progress.config(text="执行进度：已达目标自动停止" if custom_log else "执行进度：已暂停")
            self.log(custom_log or f"⏹ 已暂停账号【{info.get('acc_name') or '当前窗口'}】的后台自动闯关。")
        else:
            hdr = "🤝 联刷中" if self.team_running else "⚡ 运行中"
            self.lbl_bot_progress.config(text=f"{hdr} · {summary}" if summary else f"{hdr} ({rem}号)")
            self.log(custom_log or f"⏹ 已单独停止账号【{info.get('acc_name') or '当前窗口'}】，其余 {rem} 个账号继续运行中！")

    def _stop_all_bots(self, silent: bool = False):
        """统一彻底停止所有正在运行的单刷/联刷后台线程并恢复按钮状态"""
        with self._runs_lock:
            prev_cnt = len(self._active_runs)
            was_team = self.team_running
            self._run_token += 1
            self._active_tokens.clear()
            self._active_runs.clear()
            self.running = False
            self.team_running = False
            self.worker_threads = []
        with self._team_lock:
            self._team_member_ready.clear()
            self._team_member_ids = []
            self._team_host_id = ""
            self._team_host_finished = False
            self._team_host_finish_msg = ""
            self._team_stage_seq = 0
            self._team_stage_target = None
            self._team_stage_plan_item = None
            self._team_room_number = ""
            self._team_host_room_ready = False
            self._team_members_exited.clear()
            self._team_status.clear()
        if not silent:
            self._refresh_run_buttons()
            self.lbl_bot_progress.config(text="执行进度：已暂停")
            if prev_cnt >= 2 or was_team:
                self.log(f"⏹ 已停止全部运行中的账号（共 {max(prev_cnt, 1)} 个），所有线程已安全退出。")
            else:
                self.log("⏹ 已暂停后台自动闯关。")

    def toggle_bot(self):
        """按当前选中账号独立启停：当前号在跑就只停当前号；没在跑就直接追加启动，不影响已开的其他号！"""
        cur_key, pinned_acc, acc_name = self._get_current_run_key()
        with self._runs_lock:
            is_cur_running = cur_key in self._active_runs
        if is_cur_running:
            self._stop_single_bot(cur_key)
            return

        # 优先取该账号绑定的独立浏览器窗口，避免切换账号后还没切窗口误拿旧 HWND
        pinned_hwnd = 0
        if pinned_acc is not None:
            found_h = self._find_hwnd_for_account(pinned_acc)
            if found_h and user32.IsWindow(found_h):
                pinned_hwnd = found_h
        if not pinned_hwnd:
            if not self.hwnd or not user32.IsWindow(self.hwnd):
                self._refresh_window_list()
            pinned_hwnd = int(self.hwnd or 0)
        if not pinned_hwnd or not user32.IsWindow(pinned_hwnd):
            messagebox.showwarning("提示", "尚未检测到该账号的游戏窗口，请先打开独立浏览器或按 F8 锁定窗口！")
            return

        # 严防两个账号线程抢占同一个游戏窗口 HWND
        with self._runs_lock:
            for _, rinfo in self._active_runs.items():
                if rinfo.get("hwnd") == pinned_hwnd:
                    messagebox.showwarning(
                        "窗口已被占用",
                        f"当前窗口 (HWND:{pinned_hwnd}) 正由账号【{rinfo.get('acc_name') or '另一个账号'}】自动刷关中！\n\n"
                        f"请先到【5.账号登录】选中【{acc_name or '本账号'}】并点击【🌐启动独立FFBrowser】打开它自己的独立窗口，再启动即可并行单刷。",
                    )
                    return

        pinned_deck = self.var_active_deck.get()
        if cur_key.startswith("hwnd:"):
            cur_key = f"hwnd:{pinned_hwnd}"
        disp_name = acc_name or f"窗口{pinned_hwnd}"
        # 若上次计划队列已全部刷完，本次重新启动时自动归零计划进度开新一轮
        solo_plan_owner = self._get_plan_owner(pinned_acc) if pinned_acc else self._get_plan_owner()
        if solo_plan_owner.get("stage_plan_enabled", False):
            p_idx0, _, _, p_tot0, _ = self._get_active_plan_entry(solo_plan_owner)
            if p_tot0 > 0 and p_idx0 == -1:
                for it0 in solo_plan_owner.get("stage_plan") or []:
                    it0["done"] = 0
                self._refresh_stage_plan_ui()
                self.log(f"🔄 账号【{disp_name}】上次关卡计划已全部完成，本次启动已自动重置进度开新一轮！")
        # 若该账号上次已达预设刷关目标，重新启动时自动归零本账号计数方便开新一轮
        self._on_target_clears_change()
        tgt_clears = self._get_target_clears_for_key(cur_key, acc=pinned_acc)
        if tgt_clears > 0:
            with self._team_lock:
                prev_cnt = self._account_clear_counts.get(cur_key, 0)
                if prev_cnt >= tgt_clears:
                    self._account_clear_counts[cur_key] = 0
                    self._account_last_clear_ts.pop(cur_key, None)
                    self.clear_count = sum(self._account_clear_counts.values())
                    self.log(f"🔄 账号【{disp_name}】上次已达预设目标 {tgt_clears}/{tgt_clears}，本次启动已自动重新计次！")
            self._refresh_clear_count_ui()
        with self._runs_lock:
            self._run_token += 1
            my_token = self._run_token
            self._active_tokens.add(my_token)
            self.running = True
            solo_ctx = {
                "is_team": False,
                "run_key": cur_key,
                "acc": pinned_acc,
                "acc_id": pinned_acc.get("id", "") if pinned_acc else "",
                "acc_name": disp_name,
                "role": "solo",
                "hwnd": pinned_hwnd,
                "deck_name": pinned_deck,
                "capturer": FastWindowCapturer(),
            }
            th = threading.Thread(target=self._bot_main_loop, args=(my_token, solo_ctx), daemon=True)
            self._active_runs[cur_key] = {
                "token": my_token,
                "acc_id": solo_ctx["acc_id"],
                "acc_name": disp_name,
                "hwnd": pinned_hwnd,
                "role": "solo",
                "is_team": False,
                "thread": th,
            }
            self.worker_thread = th
            self.worker_threads.append(th)
            total_now = len(self._active_runs)
        with self._team_lock:
            self._team_status[disp_name] = "启动中"
        self._refresh_run_buttons()
        who = f"账号【{acc_name}】" if acc_name else f"窗口(HWND:{pinned_hwnd})"
        if total_now >= 2:
            self.log(f"🚀 已追加启动 {who}（方案：{pinned_deck} / HWND:{pinned_hwnd}），当前共 {total_now} 个账号并行独立运行中！")
        else:
            self.log(f"🚀 已启动单号后台自动闯关（已锁定 {who} / 方案：{pinned_deck} / HWND:{pinned_hwnd}），切去别的号按 F11 可随时追加并行单刷！")
        th.start()

    def toggle_team_bot(self):
        """启动多账号联刷 / 一键停止全部运行中的账号"""
        if self.running:
            self._stop_all_bots()
            return

        accounts = self.config.get("accounts", [])
        team_accs = [a for a in accounts if a.get("team_enabled", False)]
        if len(team_accs) < 2:
            messagebox.showwarning(
                "尚未勾选多开账号",
                "请先到右侧【5.账号登录】标签页中：\n"
                "1. 分别选中要同时刷关的账号，点【☑选联刷】打勾（至少 2 个账号）；\n"
                "2. 点【👑切角色】设置角色：\n"
                "   • 组队刷同一房：开房号设【👑房主】，小号设【🙋队员】；\n"
                "   • 各自独立单刷：把参与的号都设为【单刷】，或者直接切号逐个按 F11 随时追加启动！\n"
                "3. 确认每个号都已用【🌐启动独立FFBrowser】打开各自浏览器窗口。",
            )
            return

        # 校验每个参与账号是否都有自己独立的存活浏览器窗口
        team_specs = []
        missing_wins = []
        for acc in team_accs:
            hwnd = self._find_hwnd_for_account(acc)
            if not hwnd or not user32.IsWindow(hwnd):
                missing_wins.append(acc.get("name", acc.get("id", "未知")))
                continue
            decks = acc.get("decks") or {}
            dname = acc.get("active_deck") or ""
            if dname not in decks and decks:
                dname = next(iter(decks.keys()))
            role = acc.get("role", "solo")
            if role not in ("host", "member", "solo"):
                role = "solo"
            team_specs.append([acc, role, hwnd, dname])

        if missing_wins:
            messagebox.showwarning(
                "部分账号窗口未打开",
                f"以下已勾选的账号尚未检测到独立浏览器窗口：\n  • "
                + "\n  • ".join(missing_wins)
                + "\n\n请先在【5.账号登录】中选中对应账号并点击【🌐启动独立FFBrowser】打开各自窗口！",
            )
            return

        # 尊重用户设为【单刷(solo)】的账号，绝不强行改成房主/队员！
        # 仅当存在【队员(member)】但忘了设任何【房主(host)】时，才自动把第一个队员升为房主
        has_host = any(sp[1] == "host" for sp in team_specs)
        has_member = any(sp[1] == "member" for sp in team_specs)
        if has_member and not has_host:
            for sp in team_specs:
                if sp[1] == "member":
                    sp[1] = "host"
                    self.log(f"💡 检测到有队员但未指定房主，已自动将【{sp[0]['name']}】设为👑房主。")
                    break

        # 防止多个窗口误绑定成同一个 HWND
        seen_hwnds = {}
        for acc, role, hwnd, _ in team_specs:
            if hwnd in seen_hwnds:
                messagebox.showwarning(
                    "窗口冲突",
                    f"账号【{acc['name']}】与【{seen_hwnds[hwnd]}】匹配到了同一个浏览器窗口！\n"
                    "请确保每个账号都是通过【🌐启动独立FFBrowser】分别启动的独立窗口。",
                )
                return
            seen_hwnds[hwnd] = acc["name"]

        self._on_target_clears_change()
        host_id = next((sp[0]["id"] for sp in team_specs if sp[1] == "host"), "")
        member_ids = [sp[0]["id"] for sp in team_specs if sp[1] == "member"]
        inherited_members = []
        with self._team_lock:
            self._team_host_id = host_id
            self._team_host_finished = False
            self._team_host_finish_msg = ""
            self._team_stage_seq = 0
            self._team_stage_target = None
            self._team_stage_plan_item = None
            self._team_room_number = ""
            self._team_host_room_ready = False
            self._team_members_exited.clear()
            self._team_member_ids = list(member_ids)
            self._team_member_ready = {mid: False for mid in member_ids}
            self._team_status = {sp[0]["name"]: "启动中" for sp in team_specs}
            host_tgt = self._get_target_clears_for_key(host_id, include_team_fallback=False) if host_id else 0
            for acc, role, _, _ in team_specs:
                aid = acc["id"]
                p_own = self._get_plan_owner(acc)
                if p_own.get("stage_plan_enabled", False):
                    pi0, _, _, pt0, _ = self._get_active_plan_entry(p_own)
                    if pt0 > 0 and pi0 == -1:
                        for it0 in p_own.get("stage_plan") or []:
                            it0["done"] = 0
                        self.log(f"🔄 账号【{acc['name']}】上次关卡计划已全部完成，本次联刷已自动重置进度！")
                own_tc = self._get_target_clears_for_key(aid, acc=acc, include_team_fallback=False)
                t_c = self._get_target_clears_for_key(aid, acc=acc)
                if role == "member" and own_tc == 0 and host_tgt > 0:
                    inherited_members.append(acc.get("name", aid))
                if t_c > 0 and self._account_clear_counts.get(aid, 0) >= t_c:
                    self._account_clear_counts[aid] = 0
                    self._account_last_clear_ts.pop(aid, None)
                    self.log(f"🔄 账号【{acc['name']}】上次已达预设目标 {t_c}/{t_c}，本次启动已自动重新计次！")
            self.clear_count = sum(self._account_clear_counts.values())
        if inherited_members and host_tgt > 0:
            self.log(f"🎯 组队目标同步：队员【{'、'.join(inherited_members)}】未单独设目标，已自动跟随房主预设目标 {host_tgt} 次同步停机！")
        self._refresh_clear_count_ui()

        threads_to_start = []
        with self._runs_lock:
            self.running = True
            self.team_running = True
            self.worker_threads = []
            for acc, role, hwnd, dname in team_specs:
                self._run_token += 1
                my_token = self._run_token
                self._active_tokens.add(my_token)
                rkey = acc["id"]
                ctx = {
                    "is_team": True,
                    "run_key": rkey,
                    "acc": acc,
                    "acc_id": acc["id"],
                    "acc_name": acc["name"],
                    "role": role,
                    "hwnd": hwnd,
                    "deck_name": dname,
                    "capturer": FastWindowCapturer(),
                }
                th = threading.Thread(target=self._bot_main_loop, args=(my_token, ctx), daemon=True)
                self._active_runs[rkey] = {
                    "token": my_token,
                    "acc_id": acc["id"],
                    "acc_name": acc["name"],
                    "hwnd": hwnd,
                    "role": role,
                    "is_team": True,
                    "thread": th,
                }
                self.worker_threads.append(th)
                threads_to_start.append(th)

        self._refresh_run_buttons()

        r_label_map = {"host": "👑房主", "member": "🙋队员", "solo": "⚡独立单刷"}
        desc_parts = []
        for acc, role, hwnd, dname in team_specs:
            desc_parts.append(f"{r_label_map.get(role, role)}:{acc['name']}(方案:{dname}, HWND:{hwnd})")
        all_solo = all(sp[1] == "solo" for sp in team_specs)
        if all_solo:
            self.log("⚡ 已启动【多账号并行独立单刷】！参与账号：" + " | ".join(desc_parts))
            self.log("💡 各账号完全隔离窗口、卡组与进图节奏，互不干扰、互不等待！")
        else:
            self.log("🤝 已启动【多账号联刷】！参与成员：" + " | ".join(desc_parts))
            if member_ids:
                self.log("💡 联刷机制：队员回房先点【准备】→ 通知房主点【开始】；单刷角色各自独立开战互不干扰！")

        for th in threads_to_start:
            th.start()

    def _bot_main_loop(self, my_token: int, ctx: dict = None):
        is_team = bool(ctx and ctx.get("is_team"))
        role = ctx.get("role", "solo") if ctx else "solo"
        acc_id = ctx.get("acc_id", "") if ctx else ""
        acc_name = ctx.get("acc_name", "") if ctx else ""
        pfx = self._ctx_prefix(ctx)

        place_idx = 0
        first_pass_done = False
        repair_state = {}
        deferred_queue = []
        bounce_count = 0
        last_retry_log_ts = 0.0
        last_wait_fire_log_ts = 0.0
        last_stage_scan_ts = 0.0
        last_auto_login_ts = 0.0
        last_disconnect_ocr_ts = 0.0
        last_place_ok_ts = time.perf_counter()
        local_latest_fire = None
        has_entered_battle = False
        actively_placing = False
        battle_fire_locked = False
        last_auto_fire_try_ts = 0.0
        loop_start_mono = time.perf_counter()
        thresh = float(self.config.get("template_threshold", 0.84))

        def _reset_battle_fire_lock():
            nonlocal battle_fire_locked, last_auto_fire_try_ts
            battle_fire_locked = False
            last_auto_fire_try_ts = 0.0
            deferred_queue.clear()
            if ctx is not None:
                ctx["auto_fire_roi"] = None
                ctx["card_ready_rgb"] = {}
                ctx["card_cd_skip_since"] = {}
                ctx["anchor_state"] = {}
                ctx["last_cd_info"] = ""

        def _try_lock_battle_fire(screen_img=None):
            nonlocal battle_fire_locked, last_auto_fire_try_ts
            last_auto_fire_try_ts = time.perf_counter()
            roi, _ = self._auto_lock_fire_roi_for_battle(ctx=ctx, screen=screen_img, save_to_deck=True)
            if roi is not None:
                battle_fire_locked = True
                return True
            return False

        def _set_prog(short_txt: str, full_txt: str = None):
            if is_team or len(self._active_runs) > 1:
                self._update_team_progress_ui(acc_name or "当前号", short_txt)
            else:
                if acc_name:
                    with self._team_lock:
                        self._team_status[acc_name] = short_txt
                self.root.after(0, lambda t=(full_txt or short_txt): self.lbl_bot_progress.config(text=t))

        try:
            # 启动前关卡计划 / 预设关卡自动找关进房（已在房间或战斗内则自动跳过，绝不重复折腾！）
            if ctx is not None:
                ctx.setdefault("team_stage_seq", 0)
            p_owner0, _ = self._get_plan_owner_for_ctx(ctx)
            _, init_p_item, init_stage, _, _ = self._get_active_plan_entry(p_owner0)
            if init_stage is None and p_owner0 and not p_owner0.get("stage_plan_enabled", False):
                init_stage = self._get_stage_by_id(p_owner0.get("selected_stage_id", ""))
            if init_stage is not None and self._is_active(my_token):
                self._apply_stage_deck_for_ctx(ctx, init_stage, init_p_item)
                if not self._is_already_in_room_or_battle(ctx=ctx):
                    if is_team and role == "member":
                        _set_prog("等房主建房")
                        wait_dl = time.time() + 35.0
                        while self._is_active(my_token) and time.time() < wait_dl:
                            with self._team_lock:
                                hr = bool(self._team_host_room_ready)
                            if hr:
                                break
                            self._sleep_interruptible(0.4, my_token)
                        if self._is_active(my_token):
                            _set_prog(f"进房:{init_stage.get('name', '')}")
                            self._navigate_to_stage(init_stage, role="member", token=my_token, ctx=ctx)
                    else:
                        if is_team and role == "host":
                            with self._team_lock:
                                self._team_host_room_ready = False
                        _set_prog(f"找关:{init_stage.get('name', '')}")
                        self._navigate_to_stage(
                            init_stage,
                            role=("host" if (is_team and role == "host") else "solo"),
                            token=my_token,
                            ctx=ctx,
                        )
                        if is_team and role == "host":
                            rn_now = self._read_room_number_from_screen(ctx=ctx)
                            with self._team_lock:
                                self._team_room_number = rn_now
                                self._team_host_room_ready = True
                            if rn_now:
                                self.log(f"{pfx}👑 房主已就位（房间号: {rn_now}），已通知队员精准入房！")
                elif is_team and role == "host":
                    rn_now = self._read_room_number_from_screen(ctx=ctx)
                    with self._team_lock:
                        self._team_room_number = rn_now
                        self._team_host_room_ready = True
            elif is_team and role == "host":
                rn_now = self._read_room_number_from_screen(ctx=ctx)
                with self._team_lock:
                    self._team_room_number = rn_now
                    self._team_host_room_ready = True

            # 如果勾选了“启动立即先放角色”，开跑前先放人物并等待开局倒计时
            hero_cfg = self._ctx_deck(ctx).get("hero", {})
            if hero_cfg.get("enabled", False) and hero_cfg.get("on_start", False):
                self._exec_place_hero(wait=False, wait_after=True, token=my_token, ctx=ctx)
                if self._is_active(my_token):
                    _try_lock_battle_fire()

            while self._is_active(my_token):
                try:
                    # A. 单刷 / 组队房主：上一关刚刷满目标次数 -> 自动退房、切卡组、找下一关进房！
                    if ctx is not None and ctx.get("pending_stage_switch"):
                        sw = ctx.pop("pending_stage_switch", None)
                        if sw and self._is_active(my_token):
                            nxt_st = sw.get("next_stage")
                            nxt_it = sw.get("next_item")
                            nxt_nm = (nxt_it or {}).get("stage_name") or (nxt_st or {}).get("name", "下一关")
                            _set_prog(f"换关:{nxt_nm}")
                            self._exit_current_room(sw.get("prev_stage"), token=my_token, ctx=ctx)
                            if not self._is_active(my_token):
                                break
                            self._apply_stage_deck_for_ctx(ctx, nxt_st, nxt_it)
                            if nxt_st is not None:
                                self._navigate_to_stage(
                                    nxt_st,
                                    role=("host" if (is_team and role == "host") else "solo"),
                                    token=my_token,
                                    ctx=ctx,
                                )
                            if is_team and role == "host":
                                rn_now = self._read_room_number_from_screen(ctx=ctx)
                                with self._team_lock:
                                    self._team_room_number = rn_now
                                    self._team_host_room_ready = True
                                rn_hint = f"（房间号: {rn_now}）" if rn_now else ""
                                self.log(f"{pfx}👑 房主已进入新关卡【{nxt_nm}】房间{rn_hint}，已通知队员跟随入房！")
                            place_idx = 0
                            first_pass_done = False
                            repair_state.clear()
                            _reset_battle_fire_lock()
                            has_entered_battle = False
                            last_stage_scan_ts = 0.0
                            continue

                    # B. 组队队员：检测到房主发出自动换关指令 -> 退旧房 -> 等房主新房就绪 -> 切队员卡组 -> 跟随入房！
                    if is_team and role == "member" and self.config.get("team_follow_host_plan", True):
                        with self._team_lock:
                            t_seq = int(getattr(self, "_team_stage_seq", 0))
                            t_st = getattr(self, "_team_stage_target", None)
                            t_it = getattr(self, "_team_stage_plan_item", None)
                        cur_m_seq = int(ctx.get("team_stage_seq", 0)) if ctx else 0
                        if t_seq > cur_m_seq and t_st is not None and (not has_entered_battle or not actively_placing):
                            if ctx is not None:
                                ctx["team_stage_seq"] = t_seq
                            with self._team_lock:
                                self._team_member_ready[acc_id] = False
                            nxt_nm = (t_it or {}).get("stage_name") or t_st.get("name", "新关卡")
                            self.log(f"{pfx}🤝 收到房主自动换关指令 -> 退出旧房并准备跟随进入【{nxt_nm}】！")
                            _set_prog(f"退房等:{nxt_nm}")
                            self._exit_current_room(None, token=my_token, ctx=ctx)
                            if not self._is_active(my_token):
                                break
                            with self._team_lock:
                                self._team_members_exited.add(acc_id)
                            wait_dl = time.time() + 45.0
                            while self._is_active(my_token) and time.time() < wait_dl:
                                with self._team_lock:
                                    hr = bool(self._team_host_room_ready)
                                    hf = bool(self._team_host_finished)
                                if hr or hf:
                                    break
                                self._sleep_interruptible(0.4, my_token)
                            if not self._is_active(my_token):
                                break
                            if getattr(self, "_team_host_finished", False):
                                continue
                            self._apply_stage_deck_for_ctx(ctx, t_st, t_it)
                            _set_prog(f"跟房:{nxt_nm}")
                            self._navigate_to_stage(t_st, role="member", token=my_token, ctx=ctx)
                            place_idx = 0
                            first_pass_done = False
                            repair_state.clear()
                            _reset_battle_fire_lock()
                            has_entered_battle = False
                            last_stage_scan_ts = 0.0
                            continue

                    hwnd = self._ctx_hwnd(ctx)
                    cap = self._ctx_cap(ctx)
                    if not hwnd or not user32.IsWindow(hwnd):
                        if ctx and ctx.get("acc"):
                            new_h = self._find_hwnd_for_account(ctx["acc"])
                            if new_h and user32.IsWindow(new_h):
                                ctx["hwnd"] = new_h
                                with self._runs_lock:
                                    rinfo = self._active_runs.get(ctx.get("run_key", ""))
                                    if rinfo and rinfo.get("token") == my_token:
                                        rinfo["hwnd"] = new_h
                                hwnd = new_h
                                self.log(f"{pfx}🔗 已自动重新绑定浏览器窗口 (HWND:{hwnd})")
                            else:
                                _set_prog("窗口离线")
                                self._sleep_interruptible(1.5, my_token)
                                continue
                        else:
                            self._sleep_interruptible(1.0, my_token)
                            continue

                    cur_deck = self._ctx_deck(ctx)
                    cur_deck_name = ctx.get("deck_name") if (ctx and ctx.get("deck_name")) else self.var_active_deck.get()
                    opts = cur_deck["options"]
                    tpl_select = self._resolve_template("stage_select.png", cur_deck_name)
                    tpl_ready = self._resolve_template("stage_ready.png", cur_deck_name)
                    tpl_hero = self._resolve_template("stage_place_hero.png", cur_deck_name)
                    tpl_continue = self._resolve_template("btn_continue.png", cur_deck_name)
                    tpl_finish = self._resolve_template("stage_finish.png", cur_deck_name)
                    tpl_fail = self._resolve_template("stage_fail.png", cur_deck_name)

                    active_steps = [p for p in cur_deck.get("placements", []) if p.get("enabled", True)]
                    loop_mode = bool(opts.get("loop_placements", False))
                    actively_placing = bool(active_steps and (not first_pass_done or loop_mode))

                    # 极速优化：第 1 轮连放期间每 1.8s 扫描一次全屏阶段模板；
                    # 连续铲卡步骤（已确认进战斗时）延后至 6.0s 扫描一次，避免每铲两下就被全屏识图打断停顿；
                    # 第 2 轮补阵期间缩短到 0.55s，防止补阵误点刚弹出的结算/继续窗口！
                    now_mono = time.perf_counter()
                    in_repair_mode = bool(active_steps and first_pass_done and loop_mode)
                    cur_step_name = (
                        active_steps[place_idx % len(active_steps)].get("card_name", "")
                        if (actively_placing and not first_pass_done)
                        else ""
                    )
                    in_shovel_burst = bool(
                        ("铲" in cur_step_name) and (has_entered_battle or battle_fire_locked)
                    )
                    scan_gap = 0.55 if in_repair_mode else (6.0 if in_shovel_burst else 1.8)
                    need_stage_scan = (not actively_placing) or (now_mono - last_stage_scan_ts >= scan_gap)
                    if need_stage_scan:
                        last_stage_scan_ts = now_mono
                        screen = cap.capture_full(hwnd)
                        if not self._is_active(my_token):
                            break
                        if screen is not None:
                            # -2. 掉线自动检测与重启重登（覆盖【账号在其他地点登录】【与服务器断开连接】等弹窗）：
                            #     模板(stage_disconnect.png)每次 ~5ms 秒检；屏幕中央离线中文 OCR 仅在空闲/卡顿/未见火苗时每 12s 抽检，正常战斗 0 开销！
                            if self.config.get("auto_reopen_on_disconnect", True):
                                allow_disc_ocr = (
                                    (now_mono - last_disconnect_ocr_ts >= 12.0)
                                    and (
                                        (not actively_placing)
                                        or (not battle_fire_locked)
                                        or (now_mono - last_place_ok_ts >= 10.0)
                                        or (self._read_fire_fast(ctx=ctx) is None)
                                    )
                                )
                                if allow_disc_ocr:
                                    last_disconnect_ocr_ts = now_mono
                                is_disc, disc_reason = self._detect_disconnect_popup(
                                    screen, cur_deck_name=cur_deck_name, allow_ocr=allow_disc_ocr
                                )
                                if is_disc and self._is_active(my_token):
                                    if is_team and role == "member":
                                        with self._team_lock:
                                            self._team_member_ready[acc_id] = False
                                    _set_prog("掉线重开")
                                    self._exec_disconnect_reopen_and_relogin(
                                        acc=(ctx.get("acc") if ctx else None),
                                        old_hwnd=hwnd,
                                        token=my_token,
                                        ctx=ctx,
                                        reason=disc_reason,
                                    )
                                    place_idx = 0
                                    first_pass_done = False
                                    repair_state.clear()
                                    _reset_battle_fire_lock()
                                    has_entered_battle = False
                                    last_stage_scan_ts = 0.0
                                    last_disconnect_ocr_ts = time.perf_counter()
                                    last_place_ok_ts = time.perf_counter()
                                    continue

                            # -1. 若勾选掉线自动重登且录入了登录页模板 (stage_login.png)，自动填账密重登（20s 冷却防刷屏）
                            if self.config.get("auto_login_on_bot", False) and (now_mono - last_auto_login_ts >= 20.0):
                                tpl_login = os.path.join(TEMPLATE_DIR, "stage_login.png")
                                if os.path.exists(tpl_login):
                                    found_login, _, _, l_score = match_template_numpy(screen, tpl_login, thresh)
                                    if found_login and self._is_active(my_token):
                                        last_auto_login_ts = now_mono
                                        self.log(f"{pfx}🔑 检测到【7k7k 登录界面】(匹配度={l_score:.2f})，自动填入账号密码重登！")
                                        _set_prog("自动重登")
                                        self._exec_auto_login(
                                            acc=(ctx.get("acc") if ctx else None),
                                            token=my_token,
                                            target_hwnd=hwnd,
                                        )
                                        last_stage_scan_ts = 0.0
                                        self._sleep_interruptible(4.0, my_token)
                                        continue

                            # 0. 精准识图检测【请放置您的角色】提示
                            if cur_deck.get("hero", {}).get("enabled", False):
                                found_hero, _, _, score = match_template_numpy(screen, tpl_hero, 0.58)
                                if found_hero and self._is_active(my_token):
                                    has_entered_battle = True
                                    if is_team and role == "member":
                                        with self._team_lock:
                                            self._team_member_ready[acc_id] = False
                                    self.log(f"{pfx}检测到【请放置您的角色】(匹配度={score:.2f})，立刻放置角色！")
                                    _set_prog("放角色")
                                    self._exec_place_hero(wait=False, wait_after=True, token=my_token, ctx=ctx)
                                    _reset_battle_fire_lock()
                                    locked_now = self._is_active(my_token) and _try_lock_battle_fire()
                                    place_idx = 0
                                    first_pass_done = False
                                    repair_state.clear()
                                    last_stage_scan_ts = time.perf_counter() if locked_now else 0.0
                                    continue

                            # 1. 继续战斗（组队时仅随机一人出现此按钮，双号各自独立监测，谁看到谁点！）
                            found_cont, cx, cy, score = match_template_numpy(screen, tpl_continue, thresh)
                            if found_cont and self._is_active(my_token):
                                resets = bool(opts.get("continue_resets_battle", False))
                                if resets:
                                    self.log(f"{pfx}检测到【继续战斗】(匹配度={score:.2f})，后台点击 ({cx}, {cy})（已开启重摆：准备进入下一局）")
                                    bg_click(hwnd, cx, cy)
                                    if self._increment_clear_count(ctx=ctx):
                                        break
                                    place_idx = 0
                                    first_pass_done = False
                                    _reset_battle_fire_lock()
                                    _set_prog("继续→重摆")
                                    h_cfg = cur_deck.get("hero", {})
                                    if h_cfg.get("enabled", False) and h_cfg.get("on_continue", True):
                                        self._wait_battle_and_place_hero(tpl_hero, max_wait=45.0, token=my_token, ctx=ctx)
                                        if self._is_active(my_token):
                                            _try_lock_battle_fire()
                                    else:
                                        self._sleep_interruptible(2.0, my_token)
                                else:
                                    self.log(f"{pfx}检测到【继续战斗】(匹配度={score:.2f})，后台点击 ({cx}, {cy})（连战保留当前阵型，继续下一波）")
                                    bg_click(hwnd, cx, cy)
                                    _set_prog("已点继续", "▶ 已点继续战斗，继续连战中...")
                                    self._sleep_interruptible(2.5, my_token)
                                last_stage_scan_ts = 0.0
                                continue

                            # 2. 战斗结束收尾（组队结算点完后双方自动回到同一房间）
                            found_fin, _, _, score = match_template_numpy(screen, tpl_finish, thresh)
                            if found_fin and self._is_active(my_token):
                                if is_team and role == "member":
                                    with self._team_lock:
                                        self._team_member_ready[acc_id] = False
                                self.log(f"{pfx}检测到【战斗结束】(匹配度={score:.2f})，执行翻牌与收尾！")
                                _set_prog("结算收尾")
                                self._exec_finish_sequence(token=my_token, ctx=ctx)
                                if self._is_active(my_token):
                                    if self._increment_clear_count(ctx=ctx):
                                        break
                                place_idx = 0
                                first_pass_done = False
                                repair_state.clear()
                                _reset_battle_fire_lock()
                                has_entered_battle = False
                                last_stage_scan_ts = 0.0
                                self._sleep_interruptible(2.0, my_token)
                                if self._is_active(my_token):
                                    self._park_cursor_left(ctx=ctx)
                                continue

                            # 2.5 战斗失败兜底（翻车时自动点回房/重开，不计入刷关次数）
                            if os.path.exists(tpl_fail):
                                found_fail, fx, fy, f_score = match_template_numpy(screen, tpl_fail, thresh)
                                if found_fail and self._is_active(my_token):
                                    if is_team and role == "member":
                                        with self._team_lock:
                                            self._team_member_ready[acc_id] = False
                                    self.log(f"{pfx}💀 检测到【战斗失败】(匹配度={f_score:.2f})，自动点击 ({fx}, {fy}) 返回重开！")
                                    _set_prog("失败重开")
                                    bg_click(hwnd, fx, fy)
                                    time.sleep(0.05)
                                    self._park_cursor_left(ctx=ctx)
                                    place_idx = 0
                                    first_pass_done = False
                                    repair_state.clear()
                                    _reset_battle_fire_lock()
                                    last_stage_scan_ts = 0.0
                                    self._sleep_interruptible(2.5, my_token)
                                    if self._is_active(my_token):
                                        self._park_cursor_left(ctx=ctx)
                                    continue

                            # 3. 选卡 / 组队房间同步界面
                            if is_team and role == "member":
                                # 房主若已达预设刷关目标自动停机，队员回到房间后直接同步停机，不再点【准备】空等！
                                if getattr(self, "_team_host_finished", False):
                                    reason_msg = getattr(self, "_team_host_finish_msg", "") or "房主已完成预设目标"
                                    rk_now = (ctx.get("run_key") or acc_id) if ctx else acc_id
                                    with self._runs_lock:
                                        rinfo = self._active_runs.get(rk_now)
                                        if rinfo:
                                            self._active_tokens.discard(rinfo["token"])
                                    self.root.after(0, lambda rk=rk_now, nm=acc_name, rm=reason_msg: (
                                        self._stop_single_bot(rk, custom_log=f"🎯 {rm}，队员【{nm or '队员'}】已同步自动停止挂机！"),
                                        self._refresh_clear_count_ui(),
                                    ))
                                    break
                                # 若房主已切到下一关，队员立刻停止在旧房点【准备】，回到循环顶部执行退房跟进！
                                if self.config.get("team_follow_host_plan", True):
                                    with self._team_lock:
                                        pending_seq = int(getattr(self, "_team_stage_seq", 0))
                                    if pending_seq > int((ctx or {}).get("team_stage_seq", 0)):
                                        has_entered_battle = False
                                        last_stage_scan_ts = 0.0
                                        continue
                                # 队员优先匹配专属【准备】按钮 (stage_ready.png)，未截时回退到 stage_select.png
                                clicked_ready = False
                                if os.path.exists(tpl_ready):
                                    found_r, rx, ry, r_score = match_template_numpy(screen, tpl_ready, thresh)
                                    if found_r and self._is_active(my_token):
                                        self.log(f"{pfx}🙋 检测到房间【准备】按钮(匹配度={r_score:.2f})，执行准备！")
                                        if cur_deck.get("enter_clicks"):
                                            self._exec_enter_sequence(token=my_token, ctx=ctx)
                                        else:
                                            bg_click(hwnd, rx, ry)
                                            self.log(f"  {pfx}[队员准备] 直接后台点击准备按钮 ({rx}, {ry})")
                                        clicked_ready = True
                                else:
                                    found_sel, _, _, score = match_template_numpy(screen, tpl_select, thresh)
                                    if found_sel and self._is_active(my_token):
                                        self.log(f"{pfx}🙋 检测到【选卡/房间界面】(匹配度={score:.2f})，执行队员进图/准备步骤！")
                                        self._exec_enter_sequence(token=my_token, ctx=ctx)
                                        clicked_ready = True

                                if clicked_ready and self._is_active(my_token):
                                    with self._team_lock:
                                        self._team_member_ready[acc_id] = True
                                    self.log(f"{pfx}✅ 队员已准备就绪，已通知房主点击【开始】！")
                                    _set_prog("已准备✓")
                                    place_idx = 0
                                    first_pass_done = False
                                    repair_state.clear()
                                    _reset_battle_fire_lock()
                                    last_stage_scan_ts = 0.0
                                    self._sleep_interruptible(2.5, my_token)
                                    continue

                                # 首局防死锁兜底：若开跑前玩家已手动点过“准备”（按钮已变成“取消准备”），4s 后自动通知房主放行！
                                if (not has_entered_battle) and (now_mono - loop_start_mono >= 4.0):
                                    with self._team_lock:
                                        already_r = self._team_member_ready.get(acc_id, False)
                                    if not already_r:
                                        fire_peek = self._read_fire_fast(ctx=ctx)
                                        if fire_peek is None:
                                            with self._team_lock:
                                                self._team_member_ready[acc_id] = True
                                            self.log(f"{pfx}💡 开局前可能已处于准备状态，自动放行通知房主开战！")
                                            _set_prog("已准备✓")
                            else:
                                found_sel, _, _, score = match_template_numpy(screen, tpl_select, thresh)
                                if found_sel and self._is_active(my_token):
                                    # 组队房主：在点击【开始】前，先等所有队员完成【准备】！
                                    if is_team and role == "host" and self._team_member_ids:
                                        _set_prog("等队员准备")
                                        wait_deadline = time.time() + 25.0
                                        last_wlog = 0.0
                                        while self._is_active(my_token):
                                            with self._team_lock:
                                                all_ready = all(
                                                    self._team_member_ready.get(mid, False)
                                                    for mid in self._team_member_ids
                                                )
                                            if all_ready:
                                                self.log(f"{pfx}🤝 所有队员均已准备就绪，房主立刻点击开战！")
                                                break
                                            if time.time() >= wait_deadline:
                                                self.log(f"{pfx}⚠ 等待队员准备超时(25s)，执行兜底开战！")
                                                break
                                            if time.time() - last_wlog >= 3.5:
                                                last_wlog = time.time()
                                                self.log(f"{pfx}⏳ 房主已在房间就位，正在等待队员点击【准备】...")
                                            self._sleep_interruptible(0.35, my_token)
                                        if not self._is_active(my_token):
                                            break
                                        with self._team_lock:
                                            for mid in self._team_member_ids:
                                                self._team_member_ready[mid] = False

                                    self.log(f"{pfx}检测到【选卡/房间界面】(匹配度={score:.2f})，自动选择当前卡组并开战！")
                                    _set_prog("开战进图")
                                    self._exec_enter_sequence(token=my_token, ctx=ctx)
                                    place_idx = 0
                                    first_pass_done = False
                                    repair_state.clear()
                                    _reset_battle_fire_lock()
                                    last_stage_scan_ts = 0.0
                                    h_cfg = cur_deck.get("hero", {})
                                    if h_cfg.get("enabled", False) and self._is_active(my_token):
                                        self._wait_battle_and_place_hero(tpl_hero, max_wait=45.0, token=my_token, ctx=ctx)
                                        if self._is_active(my_token) and _try_lock_battle_fire():
                                            last_stage_scan_ts = time.perf_counter()
                                    else:
                                        self._sleep_interruptible(1.5, my_token)
                                    continue

                    if not self._is_active(my_token):
                        break

                    # 4. 战斗内极速按序放卡（每局进战斗先自动锁定火苗位置；第 1 轮按序放卡，第 2 轮起三层智能补阵！）
                    if actively_placing:
                        if not battle_fire_locked and (time.perf_counter() - last_auto_fire_try_ts >= 0.65):
                            _try_lock_battle_fire()
                        if first_pass_done and loop_mode:
                            r_ret = self._exec_smart_repair_burst(
                                my_token, ctx, cur_deck, active_steps, repair_state, _set_prog, max_slice_s=0.45
                            )
                            if r_ret == "modal":
                                # 检测到顶栏变暗/弹窗切屏/离场回房，先将虚拟鼠标移到最左侧防悬停弹窗，立刻切回阶段检测！
                                self._park_cursor_left(ctx=ctx)
                                last_stage_scan_ts = 0.0
                                self._sleep_interruptible(0.12, my_token)
                                continue
                            if opts.get("auto_collect_fire", False) and self._is_active(my_token):
                                self._exec_collect_fire(ctx=ctx)
                            self._sleep_interruptible(0.12, my_token)
                            continue

                        # 移动板块延后重试队列：当某步板块暂漂走/锚点未锁定时不阻塞后续步骤，先放其他格，每 0.35s 顺手插队补种！
                        moving_mode = bool(opts.get("moving_tiles_mode", False))
                        now_m_pick = time.perf_counter()
                        # 清理超过 30 秒仍无法落地的延后步骤，防死循环
                        while deferred_queue and (now_m_pick - deferred_queue[0]["first_ts"] > 30.0):
                            expired = deferred_queue.pop(0)
                            self.log(f"{pfx}⚠ 延后步骤 #{expired['orig_no']}【{expired['step'].get('card_name', '')}】超过 30s 仍未落地，已跳过。")
                        is_deferred = False
                        def_entry = None
                        if deferred_queue and (
                            place_idx >= len(active_steps) or now_m_pick >= deferred_queue[0]["next_try"]
                        ):
                            def_entry = deferred_queue[0]
                            step = def_entry["step"]
                            step_no = def_entry["orig_no"]
                            is_deferred = True
                        elif place_idx >= len(active_steps):
                            first_pass_done = True
                            if not loop_mode:
                                _set_prog("布阵完成✓", "🎉 本轮布阵已完成，监测继续/结算中...")
                                self.log(f"{pfx}🎉 本轮全部 {len(active_steps)} 步布阵已完成！正在后台监测【继续战斗】与【战斗结束】...")
                            self._sleep_interruptible(0.2, my_token)
                            continue
                        else:
                            step = active_steps[place_idx]
                            step_no = place_idx + 1
                        cname = step.get("card_name", "")
                        card = self._ctx_card(cname, ctx)
                        card_cost = 0 if ("铲" in cname) else (int(card.get("cost", 0)) if card else 0)
                        fire_roi = self._ctx_fire_roi(ctx)
                        _set_prog(
                            f"{'🛸' if is_deferred else ''}{step_no}/{len(active_steps)}[{cname}]",
                            f"▶ 正在执行：{'[移动补种] ' if is_deferred else ''}第 {step_no}/{len(active_steps)} 步【{cname}】",
                        )

                        # (a) 1ms 局部 ROI 读取火苗（不在战斗界面或火苗不足时原地等待）
                        need_wait_fire = False
                        if opts.get("wait_for_fire", True) and fire_roi and len(fire_roi) == 4:
                            cur_fire = self._read_fire_fast(ctx=ctx)
                            if cur_fire is None:
                                need_wait_fire = True
                                if in_shovel_burst:
                                    last_stage_scan_ts = 0.0
                                now_ts = time.time()
                                if now_ts - last_wait_fire_log_ts >= 3.0:
                                    last_wait_fire_log_ts = now_ts
                                    self.log(f"{pfx}⏳ 尚未检测到战斗火苗数值(可能正在加载/等待开战)，原地等待不跳步...")
                            else:
                                has_entered_battle = True
                                if is_team and role == "member":
                                    with self._team_lock:
                                        if self._team_member_ready.get(acc_id, False):
                                            self._team_member_ready[acc_id] = False
                                local_latest_fire = cur_fire
                                if (not acc_id) or (acc_id == self.config.get("active_account_id")):
                                    self.latest_fire_val = cur_fire
                                    self.root.after(0, lambda v=cur_fire: self.lbl_fire_live.config(text=f"🔥 实时火苗: {v}"))
                                if card_cost > 0 and cur_fire < card_cost:
                                    need_wait_fire = True
                                    now_ts = time.time()
                                    if now_ts - last_wait_fire_log_ts >= 3.0:
                                        last_wait_fire_log_ts = now_ts
                                        self.log(f"{pfx}🔥 第 {place_idx+1} 步【{cname}】需要 {card_cost} 火，当前 {cur_fire} 火，等待攒火...")

                        if need_wait_fire:
                            if opts.get("auto_collect_fire", False) and local_latest_fire is not None:
                                self._exec_collect_fire(ctx=ctx)
                            self._sleep_interruptible(0.22, my_token)
                            continue

                        if not self._is_active(my_token):
                            break

                        # (b) 第一轮布阵开启“抗火球干扰 + 回点卡槽验亮法”
                        should_verify = bool(opts.get("verify_placed", True)) and (not first_pass_done)
                        res_status = self._exec_single_placement(step, verify=should_verify, ctx=ctx)
                        if res_status == "modal":
                            self._park_cursor_left(ctx=ctx)
                            last_stage_scan_ts = 0.0
                            self._sleep_interruptible(0.12, my_token)
                            continue
                        if res_status == "unstuck":
                            self._sleep_interruptible(0.10, my_token)
                            continue
                        if res_status != "ok":
                            # 移动板块锚点暂未锁定 OR 开启移动地块模式且 2 次落不下 -> 放入延后队列，绝不卡死后续步骤！
                            use_defer = bool(moving_mode or step.get("anchor_id"))
                            if res_status == "anchor_miss" or (use_defer and res_status == "bounced" and (is_deferred or bounce_count >= 1)):
                                if is_deferred and def_entry is not None:
                                    deferred_queue.pop(0)
                                    def_entry["next_try"] = time.perf_counter() + 0.38
                                    deferred_queue.append(def_entry)
                                else:
                                    deferred_queue.append({
                                        "step": step,
                                        "orig_no": step_no,
                                        "first_ts": time.perf_counter(),
                                        "next_try": time.perf_counter() + 0.40,
                                    })
                                    self.log(f"{pfx}🛸 第 {step_no} 步【{cname}】板块暂未到位，已转入延后队列先种后续格！")
                                    bounce_count = 0
                                    place_idx += 1
                                self._sleep_interruptible(0.15, my_token)
                                continue
                            if res_status == "bounced":
                                bounce_count += 1
                                # 若卡片明明就绪(非CD、火也够)却连续 5 次落不下去退回卡槽，说明该格已被占用/已种过，自动跳过防卡死！
                                if bounce_count >= 5:
                                    self.log(f"{pfx}⚠ 第 {step_no} 步【{cname}】连续 5 次就绪退卡(该格可能已被占用)，自动进入下一步防卡死！")
                                    bounce_count = 0
                                    if is_deferred and deferred_queue:
                                        deferred_queue.pop(0)
                                    else:
                                        place_idx += 1
                                    if place_idx >= len(active_steps) and not deferred_queue and not first_pass_done:
                                        first_pass_done = True
                                    self._sleep_interruptible(0.25, my_token)
                                    continue
                            else:
                                bounce_count = 0
                            now_ts = time.time()
                            if now_ts - last_retry_log_ts >= 3.0:
                                last_retry_log_ts = now_ts
                                cd_info = (ctx.get("last_cd_info", "") if ctx else "")
                                cd_suffix = f" {cd_info}" if (res_status == "cd" and cd_info) else ""
                                why = f"卡槽仍在冷却CD中{cd_suffix}" if res_status == "cd" else f"卡片退回卡槽({bounce_count}/5)"
                                self.log(f"{pfx}⏳ 第 {step_no} 步【{cname}】暂未放下({why})，等待重试...")
                            self._sleep_interruptible(0.22, my_token)
                            continue

                        bounce_count = 0
                        last_place_ok_ts = time.perf_counter()
                        if is_deferred and deferred_queue:
                            deferred_queue.pop(0)
                            self.log(f"{pfx}✅ 延后移动格 #{step_no}【{cname}】已成功补种到位！")
                        else:
                            place_idx += 1
                        if place_idx >= len(active_steps) and not deferred_queue and not first_pass_done:
                            first_pass_done = True
                            if not loop_mode:
                                _set_prog("布阵完成✓", "🎉 本轮布阵已完成，监测继续/结算中...")
                                self.log(f"{pfx}🎉 本轮全部 {len(active_steps)} 步布阵已完成！正在后台监测【继续战斗】与【战斗结束】...")
                        wait_s = float(step.get("delay", 0.3))
                    else:
                        wait_s = 0.7

                    if opts.get("auto_collect_fire", False) and self._is_active(my_token):
                        self._exec_collect_fire(ctx=ctx)

                    self._sleep_interruptible(wait_s, my_token)

                except Exception as e:
                    self.log(f"{pfx}循环异常: {e}")
                    time.sleep(1.0)
        finally:
            if ctx and ctx.get("capturer") is not None:
                try:
                    ctx["capturer"].close()
                except Exception:
                    pass
            rkey = ctx.get("run_key", "") if ctx else ""
            if rkey:
                removed = False
                with self._runs_lock:
                    info = self._active_runs.get(rkey)
                    if info and info.get("token") == my_token:
                        self._active_runs.pop(rkey, None)
                        self._active_tokens.discard(my_token)
                        self.running = bool(self._active_tokens)
                        if not self.running:
                            self.team_running = False
                        removed = True
                if removed and self._alive:
                    with self._team_lock:
                        self._team_status.pop(acc_name, None)
                    try:
                        self.root.after(0, self._refresh_run_buttons)
                    except Exception:
                        pass


    # ==================== 在线自动更新（GitHub + 多国内加速源自动轮询） ====================
    def check_for_updates(self, manual: bool = False):
        """检查远程仓库是否有新版本（启动时静默检查，点顶部【🔄更新】时弹窗反馈）"""
        if self._update_checking:
            if manual:
                self.log("⏳ 正在检查更新中，请稍候...")
            return
        self._update_checking = True
        if manual:
            self.log(f"🔄 正在联网检查更新（当前版本 v{APP_VERSION}）...")

        def _worker():
            try:
                raw, src_name, errs = _fetch_from_mirrors(
                    "version.json", ref=UPDATE_BRANCH, cache_bust=True, timeout=6.5
                )
                if not raw:
                    if manual:
                        err_brief = "\n".join(f"• {e}" for e in errs[:4])
                        self.root.after(
                            0,
                            lambda eb=err_brief: (
                                self.log("⚠ 检查更新失败：所有加速源暂时均无法连接。"),
                                messagebox.showwarning(
                                    "检查更新失败",
                                    f"当前未能连接到更新服务器（请检查网络后重试）：\n\n{eb}",
                                ),
                            ),
                        )
                    return

                manifest = json.loads(raw.decode("utf-8"))
                remote_ver = str(manifest.get("version", "")).strip()
                if not remote_ver:
                    if manual:
                        self.root.after(0, lambda: messagebox.showwarning("提示", "远端版本清单格式异常，请稍后再试。"))
                    return

                if _parse_version_tuple(remote_ver) > _parse_version_tuple(APP_VERSION):
                    self.root.after(0, lambda m=manifest, sn=src_name: self._on_new_version_found(m, sn))
                else:
                    if manual:
                        self.root.after(
                            0,
                            lambda rv=remote_ver, sn=src_name: (
                                self.log(f"✅ 当前已是最新版本 v{APP_VERSION}（来源：{sn}）"),
                                messagebox.showinfo(
                                    "已是最新版本",
                                    f"当前版本：v{APP_VERSION}\n远端最新：v{rv}\n检测线路：{sn}\n\n无需更新！",
                                ),
                            ),
                        )
            except Exception as e:
                if manual:
                    self.root.after(0, lambda err=str(e): messagebox.showwarning("检查更新异常", f"解析更新信息失败：\n{err}"))
            finally:
                self._update_checking = False

        threading.Thread(target=_worker, daemon=True).start()

    def _on_new_version_found(self, manifest: dict, src_name: str):
        remote_ver = str(manifest.get("version", "")).strip()
        self._update_badge_ver = remote_ver
        if self._widget_alive(getattr(self, "btn_update", None)):
            self.btn_update.config(text=f"🆕v{remote_ver}", width=max(7, len(remote_ver) + 3))
        self._refresh_settings_badge()
        self.log(f"🆕 发现新版本 v{remote_ver}（当前 v{APP_VERSION}，检测线路：{src_name}）！")
        self._show_update_dialog(manifest, src_name)

    def _show_update_dialog(self, manifest: dict, src_name: str):
        remote_ver = str(manifest.get("version", "")).strip()
        released_at = str(manifest.get("released_at", "")).strip()
        notes = str(manifest.get("notes", "本次更新包含稳定性与功能优化。")).strip()

        win = tk.Toplevel(self.root)
        win.title(f"发现新版本 v{remote_ver}")
        win.geometry("540x390")
        win.resizable(True, True)
        th = self._cur_theme()
        win.configure(bg=th["card"])
        apply_win11_titlebar(win, th)
        win.transient(self.root)
        win.grab_set()

        body = ttk.Frame(win, padding=14)
        body.pack(fill="both", expand=True)

        hdr = f"🎉 发现新版本：v{APP_VERSION}  →  v{remote_ver}"
        if released_at:
            hdr += f"   ({released_at})"
        ttk.Label(body, text=hdr, font=("Microsoft YaHei", 11, "bold"), foreground=th["accent"]).pack(anchor="w", pady=(0, 6))
        ttk.Label(
            body,
            text=f"检测线路：{src_name}（个人账号、卡组、模板保存在独立数据目录，更新完全不丢配置！）",
            foreground=th["muted"],
            font=("Microsoft YaHei", 8),
        ).pack(anchor="w", pady=(0, 6))

        txt = tk.Text(
            body, height=11, wrap="word", font=("Microsoft YaHei", 9),
            bg=th["input_bg"], fg=th["input_fg"], relief="solid", bd=1,
        )
        txt.insert("1.0", notes)
        txt.config(state="disabled")
        txt.pack(fill="both", expand=True, pady=4)

        lbl_prog = ttk.Label(body, text="点击下方按钮后将自动下载、SHA256 校验并重启软件。", foreground=th["tip_fg"])
        lbl_prog.pack(anchor="w", pady=(4, 6))

        bf = ttk.Frame(body)
        bf.pack(fill="x", pady=(2, 0))
        btn_go = tk.Button(
            bf,
            text=f"⬇ 立即一键更新到 v{remote_ver} 并重启",
            bg=th["start_bg"],
            fg="#ffffff",
            activebackground=th["start_bg"],
            activeforeground="#ffffff",
            font=("Microsoft YaHei", 10, "bold"),
            relief="flat",
            bd=0,
            padx=14,
            pady=5,
            cursor="hand2",
        )
        btn_go.pack(side="left", padx=(0, 8))
        btn_later = ttk.Button(bf, text="稍后再说", command=win.destroy)
        btn_later.pack(side="left")

        def _start_dl():
            btn_go.config(state="disabled", text="⏳ 正在下载并校验更新...")
            btn_later.config(state="disabled")
            lbl_prog.config(text="正在通过高速加速源下载 meishi_bot.py，请稍候...")

            def _dl_worker():
                ok, msg = self._apply_remote_update(manifest)
                if ok:
                    self.root.after(
                        0,
                        lambda m=msg: (
                            lbl_prog.config(text=f"✅ {m}，正在自动重启..."),
                            win.destroy(),
                            self._restart_app_after_update(),
                        ),
                    )
                else:
                    self.root.after(
                        0,
                        lambda m=msg: (
                            btn_go.config(state="normal", text=f"⬇ 重新尝试更新到 v{remote_ver}"),
                            btn_later.config(state="normal"),
                            lbl_prog.config(text="更新失败，原程序未受任何影响。"),
                            messagebox.showerror("更新失败", m, parent=win),
                        ),
                    )

            threading.Thread(target=_dl_worker, daemon=True).start()

        btn_go.config(command=_start_dl)

    def _apply_remote_update(self, manifest: dict):
        """安全下载、SHA256 校验、语法检查、自动备份旧版并原子覆盖 meishi_bot.py"""
        remote_ver = str(manifest.get("version", "")).strip()
        tag_ref = str(manifest.get("tag", "")).strip() or UPDATE_BRANCH
        files_meta = manifest.get("files") or {}
        py_meta = files_meta.get("meishi_bot.py") or {}
        py_sha = str(py_meta.get("sha256", "")).strip()

        # 优先按精确版本 tag 下载（CDN 零缓存延迟），失败再回退到 main 分支
        raw_py, src_used, errs = _fetch_from_mirrors(
            "meishi_bot.py", ref=tag_ref, expected_sha256=py_sha, cache_bust=(tag_ref == UPDATE_BRANCH), timeout=12.0
        )
        if not raw_py and tag_ref != UPDATE_BRANCH:
            raw_py, src_used, errs2 = _fetch_from_mirrors(
                "meishi_bot.py", ref=UPDATE_BRANCH, expected_sha256=py_sha, cache_bust=True, timeout=12.0
            )
            errs.extend(errs2)
        if not raw_py:
            return False, "下载新版主程序失败（所有线路均不可用或校验未通过）：\n" + "\n".join(errs[:5])

        # 替换前先验证 UTF-8 解码与静态 AST 语法解析，防止写坏主程序且不触发杀软动态编译误报
        try:
            code_str = raw_py.decode("utf-8")
            ast.parse(code_str)
        except Exception as e:
            return False, f"下载的新版脚本完整性或语法校验未通过，已中止更新：\n{e}"

        script_path = os.path.abspath(__file__)
        app_dir = os.path.dirname(script_path)
        ts = time.strftime("%Y%m%d_%H%M%S")
        try:
            os.makedirs(BACKUP_DIR, exist_ok=True)
            if os.path.isfile(script_path):
                shutil.copy2(script_path, os.path.join(BACKUP_DIR, f"meishi_bot_before_v{remote_ver}_{ts}.py"))
        except Exception:
            pass

        tmp_py = script_path + ".new"
        try:
            with open(tmp_py, "wb") as f:
                f.write(raw_py)
            os.replace(tmp_py, script_path)
        except Exception as e:
            try:
                if os.path.exists(tmp_py):
                    os.remove(tmp_py)
            except Exception:
                pass
            return False, f"写入新版主程序失败（请确认程序目录有写权限）：\n{e}"

        # 若本目录为标准分享版（存在使用说明.txt），顺带同步更新说明文档（不覆盖作者本地手写文档）
        has_guide = os.path.isfile(os.path.join(app_dir, "使用说明.txt"))
        if has_guide:
            for doc_name in ("使用说明.txt", "更新说明.txt"):
                dmeta = files_meta.get(doc_name)
                if not isinstance(dmeta, dict):
                    continue
                d_sha = str(dmeta.get("sha256", "")).strip()
                d_raw, _, _ = _fetch_from_mirrors(doc_name, ref=tag_ref, expected_sha256=d_sha, timeout=8.0)
                if d_raw:
                    try:
                        d_dst = os.path.join(app_dir, doc_name)
                        d_tmp = d_dst + ".new"
                        with open(d_tmp, "wb") as f:
                            f.write(d_raw)
                        os.replace(d_tmp, d_dst)
                    except Exception:
                        pass

        self.log(f"✅ 已通过【{src_used}】完成 v{remote_ver} 下载、校验与自动备份！")
        return True, f"已成功更新至 v{remote_ver}（来源：{src_used}）"

    def _restart_app_after_update(self):
        """释放单实例互斥锁、清理窗口并拉起刚更新的新版脚本"""
        script_path = os.path.abspath(__file__)
        app_dir = os.path.dirname(script_path)
        self._alive = False
        self._stop_all_bots(silent=True)
        self._restore_stealth_on_exit()
        self.save_config(silent=True)
        CAPTURER.close()
        _release_single_instance_mutex()
        try:
            subprocess.Popen([sys.executable, script_path], cwd=app_dir)
        except Exception as e:
            try:
                messagebox.showinfo("更新完成", f"已更新完成，但自动重启失败：{e}\n请手动重新双击启动脚本即可！")
            except Exception:
                pass
        try:
            self.root.destroy()
        except Exception:
            pass


_SINGLE_INSTANCE_MUTEX = None
_SINGLE_INSTANCE_K32 = None


def _release_single_instance_mutex():
    """显式释放单实例互斥锁（供在线更新自动重启前调用，避免新进程被旧锁拦截）"""
    global _SINGLE_INSTANCE_MUTEX, _SINGLE_INSTANCE_K32
    if _SINGLE_INSTANCE_MUTEX:
        try:
            k32 = _SINGLE_INSTANCE_K32 or ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CloseHandle(_SINGLE_INSTANCE_MUTEX)
        except Exception:
            pass
        _SINGLE_INSTANCE_MUTEX = None


def _activate_existing_meishi_window() -> bool:
    """找到已在运行的刷关模拟器主窗口并恢复置前"""
    my_pid = os.getpid()
    found_hwnd = [0]
    enum_proc_t = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    @enum_proc_t
    def _cb(hwnd, _lp):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == my_pid:
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value
        if "刷关模拟器" in title and "美食大战老鼠" in title:
            found_hwnd[0] = hwnd
            return False
        return True

    try:
        user32.EnumWindows(_cb, 0)
    except Exception:
        pass

    target = found_hwnd[0]
    if target and user32.IsWindow(target):
        try:
            SW_RESTORE = 9
            SW_SHOW = 5
            if user32.IsIconic(target):
                user32.ShowWindow(target, SW_RESTORE)
            else:
                user32.ShowWindow(target, SW_SHOW)
            user32.BringWindowToTop(target)
            user32.SetForegroundWindow(target)
        except Exception:
            pass
        return True
    return False


def _acquire_single_instance_or_activate(show_popup: bool = True) -> bool:
    """
    使用 Windows 内核命名互斥锁（Mutex）防止重复多开：
    - 进程异常崩溃/被强杀时系统会自动释放锁，不会残留死锁文件；
    - 检测到已有实例在运行时，自动激活并切回原窗口，防止双脚本抢控冲突。
    """
    global _SINGLE_INSTANCE_MUTEX, _SINGLE_INSTANCE_K32
    ERROR_ALREADY_EXISTS = 183
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    k32.CreateMutexW.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.CloseHandle.restype = wintypes.BOOL

    handle = k32.CreateMutexW(None, False, "Local\\MeishiBot_SingleInstance_Mutex_v2")
    last_err = ctypes.get_last_error()
    if not handle:
        return True

    if last_err == ERROR_ALREADY_EXISTS:
        k32.CloseHandle(handle)
        activated = _activate_existing_meishi_window()
        if show_popup:
            msg = (
                "刷关模拟器已经在运行中，已自动为您切回原窗口！\n\n"
                "（本程序内置多账号独立多开与组队联刷功能，无需重复启动多个脚本）"
                if activated
                else "刷关模拟器已经在后台运行中，请勿重复启动！"
            )
            try:
                user32.MessageBoxW(0, msg, "刷关模拟器 - 防止重复启动", 0x40 | 0x40000)
            except Exception:
                pass
        return False

    _SINGLE_INSTANCE_MUTEX = handle
    _SINGLE_INSTANCE_K32 = k32
    atexit.register(_release_single_instance_mutex)
    return True


if __name__ == "__main__":
    if not _acquire_single_instance_or_activate(show_popup=True):
        sys.exit(0)
    root = tk.Tk()
    app = MeishiBotGUI(root)
    root.mainloop()
