"""ツイキャスの配信履歴を拾って data/twicas.json に合体させる。

アーカイブが非公開（残っていない）配信も履歴ページには出るので、
日付・時刻・タイトルだけを記録として残す。既存の記録は消さない。
"""
import html
import json
import re
import time
import urllib.request
from pathlib import Path

ACCOUNTS = ["nknalm6", "nakanoalma6"]
DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "twicas.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; aruma-db/1.0)"}


def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as res:
        return res.read().decode("utf-8", "ignore")


def parse_entries(page_html, account):
    entries = []
    # 各エントリは /{account}/movie/{id} へのリンクで始まる
    parts = re.split(r'href="/' + account + r'/movie/(\d+)"', page_html)
    # parts: [前置き, id1, 本文1, id2, 本文2, ...]
    for i in range(1, len(parts) - 1, 2):
        movie_id, body = parts[i], parts[i + 1]
        m = re.search(r'alt="(\d{4})/(\d{2})/(\d{2}) (\d{2}):(\d{2}):\d{2}"', body)
        if not m:
            m = re.search(r'(\d{4})/(\d{2})/(\d{2}) (\d{2}):(\d{2})', body)
        if not m:
            continue
        y, mo, d, hh, mm = m.groups()
        title = ""
        tm = re.search(r'tw-movie-thumbnail2-title"[^>]*>(.*?)</span>', body, re.S)
        if tm:
            title = html.unescape(re.sub(r"<[^>]+>", "", tm.group(1))).strip()
        if title.startswith("モイ！iPhoneからキャス配信中"):
            title = title.replace("モイ！iPhoneからキャス配信中", "").strip(" -")
        entries.append({
            "date": f"{y}-{mo}-{d}",
            "time": f"{hh}:{mm}",
            "title": title,
            "type": "TWICAS",
            "platform": "ツイキャス",
            "url": "",
            "movieId": movie_id,
            "account": account,
        })
    return entries


def page_links(page_html, account):
    links = re.findall(r'href="(/' + account + r'/archive\?[^"]*page=[^"]*)"', page_html)
    return [html.unescape(u) for u in links]


def fetch_account(account):
    start = f"https://twitcasting.tv/{account}/archive/?month=&watchable=1&watchable=0&type=history"
    queue = [start]
    visited = set()
    found = {}
    while queue:
        url = queue.pop(0)
        if url in visited:
            continue
        visited.add(url)
        try:
            page_html = fetch(url)
        except Exception as e:
            print(f"{account}: fetch failed {url}: {e}")
            continue
        for e in parse_entries(page_html, account):
            found[e["movieId"]] = e
        for link in page_links(page_html, account):
            full = "https://twitcasting.tv" + link
            if full not in visited and full not in queue:
                queue.append(full)
        time.sleep(0.5)
    print(f"{account}: {len(found)} entries from {len(visited)} pages")
    return list(found.values())


def main():
    existing = []
    if DATA_PATH.exists():
        try:
            existing = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        except Exception:
            existing = []
    by_key = {}
    for e in existing:
        key = e.get("movieId") or f"{e.get('date')} {e.get('time','').zfill(5)}"
        by_key[key] = e
    for account in ACCOUNTS:
        for e in fetch_account(account):
            datetime_key = f"{e['date']} {e['time']}"
            old = by_key.get(e["movieId"]) or by_key.get(datetime_key)
            if old and old.get("title") and not e["title"]:
                e["title"] = old["title"]  # 手で付けたタイトルは残す
            # movieId のない旧形式の同じ配信が残ると二重表示になるので消す
            by_key.pop(datetime_key, None)
            by_key[e["movieId"]] = e
    rows = sorted(by_key.values(), key=lambda x: (x["date"], x.get("time", "")), reverse=True)
    DATA_PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"total {len(rows)} twicas records")


if __name__ == "__main__":
    main()
