#!/usr/bin/env python3
"""Fetch the original Clash subscription, strip info nodes, update a GitHub Gist."""
import json
import os
import re
import sys
import urllib.request

ORIGIN_URL = os.environ["ORIGIN_URL"]
GIST_ID = os.environ.get("GIST_ID", "")
GIST_TOKEN = os.environ.get("GIST_TOKEN", "")
GIST_FILENAME = os.environ.get("GIST_FILENAME", "clash.yaml")
DROP = re.compile(r"剩余流量|套餐到期|官网[:：]|客服")


def fetch_origin() -> str:
    req = urllib.request.Request(
        ORIGIN_URL,
        headers={"User-Agent": "clash-verge/v2.0.0", "Accept": "*/*"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


def filter_clash_yaml(text: str) -> str:
    lines = text.replace("\r\n", "\n").split("\n")
    sections = []
    for line in lines:
        m = re.match(r"^([A-Za-z0-9_-]+):", line)
        if m or not sections:
            sections.append({"key": m.group(1) if m else "", "lines": [line]})
        else:
            sections[-1]["lines"].append(line)

    out = []
    for sec in sections:
        sec_lines = sec["lines"]
        if sec["key"] == "proxies":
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
                if any(re.match(r"^\s*(?:-\s+)?name:", l) and DROP.search(l) for l in b):
                    continue
                kept.extend(b)
            out.append(sec_lines[0])
            out.extend(kept)
        elif sec["key"] == "proxy-groups":
            out.append(sec_lines[0])
            for line in sec_lines[1:]:
                if re.match(r"^\s+-\s+", line) and DROP.search(line):
                    continue
                out.append(line)
        else:
            out.extend(sec_lines)
    return "\n".join(out)


def update_gist(content: str) -> None:
    body = json.dumps({"files": {GIST_FILENAME: {"content": content}}}).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.github.com/gists/{GIST_ID}",
        data=body,
        method="PATCH",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {GIST_TOKEN}",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "sub-clean-action",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    print("gist updated:", data.get("html_url"))


def main() -> int:
    raw = fetch_origin()
    cleaned = filter_clash_yaml(raw)
    if "proxies:" not in cleaned or "proxy-groups:" not in cleaned:
        print("filtered content looks invalid, abort", file=sys.stderr)
        return 1
    if DROP.search(cleaned):
        print("info nodes still present, abort", file=sys.stderr)
        return 1
    print(f"raw {len(raw)} chars -> cleaned {len(cleaned)} chars")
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
