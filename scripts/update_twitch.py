import json
import os
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode

CLIENT_ID = os.environ["TWITCH_CLIENT_ID"]
CLIENT_SECRET = os.environ["TWITCH_CLIENT_SECRET"]

TWITCH_USER = "nakanoalma"

OUT = Path("data/twitch.json")


def request_json(url, headers=None, data=None):
    req = Request(
        url,
        headers=headers or {},
        method="POST" if data else "GET"
    )

    with urlopen(req, data=data) as response:
        return json.load(response)


# =========================
# アクセストークン取得
# =========================

token_url = "https://id.twitch.tv/oauth2/token"

token_data = urlencode({
    "client_id": CLIENT_ID,
    "client_secret": CLIENT_SECRET,
    "grant_type": "client_credentials"
}).encode()

token = request_json(
    token_url,
    data=token_data
)

access_token = token["access_token"]


headers = {
    "Client-ID": CLIENT_ID,
    "Authorization": f"Bearer {access_token}"
}


# =========================
# ユーザー情報
# =========================

user_url = (
    "https://api.twitch.tv/helix/users?"
    + urlencode({"login": TWITCH_USER})
)

user_data = request_json(
    user_url,
    headers=headers
)

users = user_data.get("data", [])

if not users:
    raise SystemExit("Twitch user not found")

user_id = users[0]["id"]


# =========================
# 過去の配信を取得
# =========================

videos = []
cursor = None

while True:

    params = {
        "user_id": user_id,
        "type": "archive",
        "first": 100
    }

    if cursor:
        params["after"] = cursor

    url = (
        "https://api.twitch.tv/helix/videos?"
        + urlencode(params)
    )

    data = request_json(
        url,
        headers=headers
    )

    for item in data.get("data", []):

        videos.append({
            "date": item["created_at"][:10],
            "title": item.get("title", ""),
            "type": "TWITCH",
            "platform": "Twitch",
            "game": item.get("game_name", ""),
            "participants": [],
            "url": item.get(
                "url",
                f"https://www.twitch.tv/{TWITCH_USER}"
            ),
            "videoId": item.get("id", ""),
            "thumbnail": item.get("thumbnail_url", ""),
            "archiveAvailable": True
        })

    cursor = data.get("pagination", {}).get("cursor")

    if not cursor:
        break


# =========================
# 現在配信中か確認
# =========================

stream_url = (
    "https://api.twitch.tv/helix/streams?"
    + urlencode({"user_id": user_id})
)

stream_data = request_json(
    stream_url,
    headers=headers
)

streams = stream_data.get("data", [])

if streams:

    stream = streams[0]

    videos.insert(0, {
        "date": stream["started_at"][:10],
        "title": stream.get("title", ""),
        "type": "TWITCH",
        "platform": "Twitch",
        "game": stream.get("game_name", ""),
        "participants": [],
        "url": f"https://www.twitch.tv/{TWITCH_USER}",
        # アーカイブが残らなくても「配信していた事実」を残すため、
        # 配信開始時刻から仮のIDを作る
        "videoId": f"live-{stream['started_at']}",
        "thumbnail": "",
        "archiveAvailable": False,
        "isLive": True
    })


# =========================
# 既存データと合体（重複削除）
# Twitchのアーカイブは一定期間で消えるため、
# 「今残っている分」で上書きすると過去の記録まで消えてしまう。
# 既存の data/twitch.json を読み込み、新しく取れた分と合体させる。
# APIが空を返しても、既存の記録はそのまま残る。
# =========================

# 今回の取得でアーカイブとして確認できたID（合体前に控えておく）
fresh_archive_ids = {
    v["videoId"] for v in videos if v.get("archiveAvailable")
}
fresh_live_ids = {
    v["videoId"] for v in videos if v.get("isLive")
}

existing = []

if OUT.exists():
    try:
        loaded = json.loads(OUT.read_text(encoding="utf-8"))
        if isinstance(loaded, list):
            existing = loaded
    except (json.JSONDecodeError, OSError):
        existing = []

unique = {}

# 先に既存データを入れ、同じ videoId は新しい取得結果で上書きする
for video in existing + videos:

    video_id = video.get("videoId")

    if video_id:
        unique[video_id] = video


videos = list(unique.values())

current_archive_ids = fresh_archive_ids
# アーカイブが付いた配信の (日付, タイトル)
archived_keys = {
    (v.get("date"), v.get("title")) for v in videos
    if v.get("videoId") in current_archive_ids
}

cleaned = []
for video in videos:
    video_id = str(video.get("videoId", ""))

    # 配信中として記録した仮データに、後からアーカイブが付いたら
    # アーカイブ側だけを残す（同じ配信が2件にならないように）
    if video_id.startswith("live-") and (video.get("date"), video.get("title")) in archived_keys:
        continue

    # 今回確認できなかった古いアーカイブは「消えた」印を付ける。
    # 記録自体（日付・タイトル）は消さない。
    if video_id and not video_id.startswith("live-") and video_id not in current_archive_ids:
        video["archiveAvailable"] = False

    # 配信中フラグは、今回実際に配信中だったもの以外は下ろす
    if video_id not in fresh_live_ids:
        video.pop("isLive", None)

    cleaned.append(video)

videos = cleaned


# =========================
# 日付順
# =========================

videos.sort(
    key=lambda x: x["date"],
    reverse=True
)


# =========================
# 保存
# =========================

OUT.parent.mkdir(
    parents=True,
    exist_ok=True
)

OUT.write_text(
    json.dumps(
        videos,
        ensure_ascii=False,
        indent=2
    ),
    encoding="utf-8"
)

print(
    f"Wrote {len(videos)} Twitch videos to {OUT}"
)
