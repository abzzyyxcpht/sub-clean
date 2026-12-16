#!/usr/bin/env python3
"""Fetch the original Clash subscription, drop ad nodes, update a GitHub Gist.

保留「剩余流量」和「套餐到期」信息节点：
- 剩余流量：根据响应的 subscription-userinfo 头显示已用/总量和字符进度条
- 套餐到期：附加剩余天数（北京时间）
只删除「官网 / 客服」等广告节点。
网络失败自动重试；内容未变化时不重复写入 Gist；失败时保留 Gist 旧内容。
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone

ORIGIN_URL = os.environ["ORIGIN_URL"]
GIST_ID = os.environ.get("GIST_ID", "")
GIST_TOKEN = os.environ.get("GIST_TOKEN", "")
GIST_FILENAME = os.environ.get("GIST_FILENAME", "clash.yaml")
DROP = re.compile(r"官网[:：]|客服")
DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
CN_TZ = timezone(timedelta(hours=8))
TIMEOUT = 15
RETRIES = 3


def fetch_origin() -> tuple[str, dict[str, int]]:
    last_err: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(
                ORIGIN_URL,
                headers={"User-Agent": "clash-verge/v2.0.0", "Accept": "*/*"},
            )
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                text = resp.read().decode("utf-8-sig", errors="replace")
                userinfo = parse_userinfo(resp.headers.get("subscription-userinfo"))
            if "proxies:" not in text or "proxy-groups:" not in text:
                raise ValueError("origin response is not a Clash YAML")
            return text, userinfo
        except Exception as e:
            last_err = e
            print(f"fetch origin attempt {attempt}/{RETRIES} failed: {e}", file=sys.stderr)
            if attempt < RETRIES:
                time.sleep(2 * attempt)
    raise RuntimeError(f"fetch origin failed after {RETRIES} attempts: {last_err}")


def parse_userinfo(header: str | None) -> dict[str, int]:
    """解析 subscription-userinfo 响应头：upload=..; download=..; total=..; expire=.."""
    info: dict[str, int] = {}
    if not header:
        return info
    for part in header.split(";"):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        try:
            info[k.strip()] = int(float(v.strip()))
        except ValueError:
            pass
    return info


def fmt_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(n)}B"
            s = f"{n:.1f}"
            if s.endswith(".0"):
                s = s[:-2]
            return f"{s}{unit}"
        n /= 1024
    return f"{n}B"


def usage_bar(percent: float, width: int = 10) -> str:
    percent = max(0.0, min(percent, 100.0))
    filled = max(0, min(width, int(round(percent / 100 * width))))
    return "█" * filled + "░" * (width - filled)


def usage_name(old: str, info: dict[str, int]) -> str:
    """把「剩余流量」节点名改成带用量和字符进度条的形式。"""
    total = info.get("total", 0)
    if total <= 0:
        return old
    used = info.get("upload", 0) + info.get("download", 0)
    pct = max(0.0, min(used / total * 100, 100.0))
    pct_str = "<0.01%" if 0 < pct < 0.01 else f"{pct:.1f}%"
    prefix = old.split("剩余流量", 1)[0]
    return f"{prefix}已用 {fmt_bytes(used)}/{fmt_bytes(total)} {usage_bar(pct)} {pct_str}"


def expiry_suffix(name: str, today: date) -> str:
    """给「套餐到期」节点名追加剩余天数，如：套餐到期：2027-01-15（剩余30天）"""
    if "到期" not in name:
        return name
    m = DATE_RE.search(name)
    if not m:
        return name
    try:
        expire = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return name
    days = (expire - today).days
    if days > 0:
        tip = f"剩余{days}天"
    elif days == 0:
        tip = "今天到期"
    else:
        tip = f"已过期{-days}天"
    base = re.sub(r"（(?:剩余\d+天|今天到期|已过期\d+天)）$", "", name)
    return f"{base}（{tip}）"


def filter_clash_yaml(
    text: str, userinfo: dict[str, int] | None = None, today: date | None = None
) -> str:
    if today is None:
        today = datetime.now(CN_TZ).date()
    lines = text.replace("\r\n", "\n").split("\n")
    sections = []
    for line in lines:
        m = re.match(r"^([A-Za-z0-9_-]+):", line)
        if m or not sections:
            sections.append({"key": m.group(1) if m else "", "lines": [line]})
        else:
            sections[-1]["lines"].append(line)

    renames: dict[str, str] = {}
    new_proxies_lines = None
    for sec in sections:
        if sec["key"] != "proxies":
            continue
        sec_lines = sec["lines"]
        blocks = []
        cur = None
        for line in sec_lines[1:]:
            if line.startswith("- "):
                cur = [line]
                blocks.append(cur)
            elif cur is not None:
                cur.append(line)
            else:
                blocks.append([line])
        kept = []
        for b in blocks:
            drop = False
            for i, line in enumerate(b):
                nm = re.match(r"^(\s*(?:-\s+)?name:\s*)(.*?)\s*$", line)
                if not nm:
                    continue
                old = nm.group(2)
                if DROP.search(old):
                    drop = True
                    break
                if userinfo and "剩余流量" in old:
                    new = usage_name(old, userinfo)
                else:
                    new = expiry_suffix(old, today)
                if new != old:
                    renames[old] = new
                    b[i] = f"{nm.group(1)}{new}"
            if not drop:
                kept.extend(b)
        new_proxies_lines = [sec_lines[0]] + kept
        break

    out = []
    for sec in sections:
        sec_lines = sec["lines"]
        if sec["key"] == "proxies" and new_proxies_lines is not None:
            out.extend(new_proxies_lines)
        elif sec["key"] == "proxy-groups":
            out.append(sec_lines[0])
            for line in sec_lines[1:]:
                m = re.match(r"^(\s+-\s+)(.*?)\s*$", line)
                if m:
                    item = m.group(2)
                    if DROP.search(item):
                        continue
                    if item in renames:
                        line = m.group(1) + renames[item]
                out.append(line)
        else:
            out.extend(sec_lines)
    return "\n".join(out)


def gist_headers() -> dict[str, str]:
    return {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {GIST_TOKEN}",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
        "User-Agent": "sub-clean-action",
    }


def current_gist_content() -> str | None:
    try:
        req = urllib.request.Request(
            f"https://api.github.com/gists/{GIST_ID}", headers=gist_headers()
        )
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        info = data.get("files", {}).get(GIST_FILENAME, {})
        if info.get("truncated"):
            return None
        return info.get("content")
    except Exception as e:
        print(f"read current gist failed (will still try to update): {e}", file=sys.stderr)
        return None


def update_gist(content: str) -> None:
    if current_gist_content() == content:
        print("gist content unchanged, skip update")
        return
    body = json.dumps({"files": {GIST_FILENAME: {"content": content}}}).encode("utf-8")
    last_err: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(
                f"https://api.github.com/gists/{GIST_ID}",
                data=body,
                method="PATCH",
                headers=gist_headers(),
            )
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            print("gist updated:", data.get("html_url"))
            return
        except Exception as e:
            last_err = e
            print(f"gist update attempt {attempt}/{RETRIES} failed: {e}", file=sys.stderr)
            if attempt < RETRIES:
                time.sleep(2 * attempt)
    raise RuntimeError(f"gist update failed after {RETRIES} attempts: {last_err}")


def main() -> int:
    raw, userinfo = fetch_origin()
    cleaned = filter_clash_yaml(raw, userinfo)
    if "proxies:" not in cleaned or "proxy-groups:" not in cleaned:
        print("filtered content looks invalid, abort", file=sys.stderr)
        return 1
    if DROP.search(cleaned):
        print("ad/info nodes still present, abort", file=sys.stderr)
        return 1
    print(f"raw {len(raw)} chars -> cleaned {len(cleaned)} chars")
    print("userinfo:", userinfo)
    out_file = os.environ.get("OUT_FILE")
    if out_file:
        with open(out_file, "w", encoding="utf-8", newline="\n") as f:
            f.write(cleaned)
        print("written:", out_file)
    if os.environ.get("DRY_RUN") == "1":
        print("DRY_RUN set, skip gist update")
        return 0
    update_gist(cleaned)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
