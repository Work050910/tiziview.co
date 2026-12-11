# -*- coding: utf-8 -*-
"""Submit updated or all sitemap URLs to the IndexNow API for tiziview.co."""

import argparse
import glob
import json
import os
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

HOST = "tiziview.co"
DOMAIN = f"https://{HOST}"
INDEXNOW_ENDPOINT = "https://api.indexnow.org/indexnow"
SITEMAP_PATH = "public/sitemap.xml"


def find_key_file():
    """Locate the 32-char hex IndexNow key file under static/."""
    for path in sorted(glob.glob("static/*.txt")):
        name = os.path.basename(path)
        stem, _ = os.path.splitext(name)
        if re.fullmatch(r"[0-9a-fA-F]{8,128}", stem):
            with open(path, "r", encoding="utf-8") as f:
                content = f.read().strip()
            if content == stem:
                return stem, path
    raise FileNotFoundError("未在 static/ 下找到有效的 IndexNow 密钥文件 (<key>.txt)")


def load_urls(sitemap_path, lastmod_filter=None):
    """Parse public/sitemap.xml and optionally filter URLs by lastmod date."""
    if not os.path.exists(sitemap_path):
        raise FileNotFoundError(f"未找到 {sitemap_path}，请先运行 python3 scripts/build.py")

    tree = ET.parse(sitemap_path)
    root = tree.getroot()
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}

    urls = []
    for url_node in root.findall("sm:url", ns):
        loc_node = url_node.find("sm:loc", ns)
        lm_node = url_node.find("sm:lastmod", ns)
        if loc_node is None or not loc_node.text:
            continue
        loc = loc_node.text.strip()
        lm = lm_node.text.strip() if (lm_node is not None and lm_node.text) else ""
        if lastmod_filter and not lm.startswith(lastmod_filter):
            continue
        urls.append(loc)
    return urls


def verify_key_online(key):
    """Check that https://tiziview.co/<key>.txt is reachable and matches key."""
    key_url = f"{DOMAIN}/{key}.txt"
    req = urllib.request.Request(key_url, headers={"User-Agent": "tiziview-indexnow/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            status = resp.getcode()
            body = resp.read().decode("utf-8", errors="replace").strip()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"线上密钥校验失败: {key_url} 返回 HTTP {e.code}（请确认已部署上线）") from e
    except Exception as e:
        raise RuntimeError(f"线上密钥校验无法连接: {key_url} -> {e}") from e

    if status != 200 or body != key:
        raise RuntimeError(f"线上密钥内容不匹配: {key_url} (HTTP {status})")


def submit_indexnow(key, url_list):
    """Send batch URL submission to IndexNow API."""
    payload = {
        "host": HOST,
        "key": key,
        "keyLocation": f"{DOMAIN}/{key}.txt",
        "urlList": url_list,
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        INDEXNOW_ENDPOINT,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.getcode(), resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"IndexNow 提交失败: HTTP {e.code} - {err_body}") from e


def main():
    parser = argparse.ArgumentParser(description="推送 tiziview.co URL 到 IndexNow")
    parser.add_argument("--lastmod", default="", help="仅推送指定 lastmod 日期前缀的 URL，如 2026-12-09")
    parser.add_argument("--all", action="store_true", help="推送 sitemap.xml 中的全部 URL")
    parser.add_argument("--dry-run", action="store_true", help="仅打印待推送载荷，不实际请求网络")
    parser.add_argument("--skip-verify", action="store_true", help="跳过线上 <key>.txt 可达性预检")
    args = parser.parse_args()

    if not args.all and not args.lastmod:
        parser.error("请指定 --lastmod <YYYY-MM-DD> 或 --all")

    key, key_path = find_key_file()
    urls = load_urls(SITEMAP_PATH, None if args.all else args.lastmod)
    if not urls:
        print("未匹配到任何待推送 URL，已退出。")
        return 0

    print(f"密钥文件: {key_path}")
    print(f"待推送 URL 数量: {len(urls)}")

    if args.dry_run:
        preview = {
            "host": HOST,
            "key": key,
            "keyLocation": f"{DOMAIN}/{key}.txt",
            "urlList_sample": urls[:5],
            "total": len(urls),
        }
        print(json.dumps(preview, ensure_ascii=False, indent=2))
        return 0

    if not args.skip_verify:
        verify_key_online(key)
        print(f"线上密钥校验通过: {DOMAIN}/{key}.txt")

    code, resp_text = submit_indexnow(key, urls)
    print(f"IndexNow 提交完成: HTTP {code} {resp_text}".strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
