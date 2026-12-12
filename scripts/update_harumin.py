"""はるみんHQのYouTube動画を拾って data/harumin.json に合体させる。"""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

API_KEY = os.environ["YOUTUBE_API_KEY"]
CHANNEL_ID = "UC-A12Ldn5svWCI-s-J3uE8Q"  # はるみんHQ
OUT = Path(__file__).resolve().parent.parent / "data" / "harumin.json"
JST = timezone(timedelta(hours=9))


def api(endpoint, params):
    params = dict(params)
    params["key"] = API_KEY
    url = "https://www.googleapis.com/youtube/v3/" + endpoint + "?" + urlencode(params)
    with urlopen(url) as r:
        return json.load(r)


def main():
    channel = api("channels", {"part": "contentDetails", "id": CHANNEL_ID})
    uploads_id = channel["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    rows = {}
    if OUT.exists():
        try:
            for e in json.loads(OUT.read_text(encoding="utf-8")):
                rows[e["videoId"]] = e
        except Exception:
            pass
    token = None
    while True:
        params = {"part": "snippet", "playlistId": uploads_id, "maxResults": 50}
        if token:
            params["pageToken"] = token
        data = api("playlistItems", params)
        for item in data.get("items", []):
            sn = item["snippet"]
            vid = sn["resourceId"]["videoId"]
            published = datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00")).astimezone(JST)
            rows[vid] = {
                "date": published.strftime("%Y-%m-%d"),
                "time": published.strftime("%H:%M"),
                "title": sn["title"],
                "videoId": vid,
                "url": f"https://www.youtube.com/watch?v={vid}",
            }
        token = data.get("nextPageToken")
        if not token:
            break
    result = sorted(rows.values(), key=lambda x: (x["date"], x["time"]), reverse=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"harumin: {len(result)} videos")


if __name__ == "__main__":
    main()
