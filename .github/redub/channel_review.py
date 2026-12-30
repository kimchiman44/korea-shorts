"""Review future private uploads without revealing their titles or identifiers."""
import base64
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys

root = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("channel", root / "daily/channel.py")
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
FILE = "daily/redub-20261230.json"
URL = "https://api.github.com/repos/" + c.REPO + "/contents/" + FILE


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def pages(token, endpoint, **params):
    for _ in range(10):
        result = c.yt(token, endpoint, maxResults=50, **params)
        yield from result["items"]
        if not result.get("nextPageToken"):
            return
        params["pageToken"] = result["nextPageToken"]
    raise c.Closed("Incomplete inventory")


def fetch(token, ids):
    result = {}
    for start in range(0, len(ids), 50):
        group = ids[start:start+50]
        items = c.yt(token, "videos", part="snippet,status,contentDetails", id=",".join(group))["items"]
        for video in items:
            c.check(video["id"] in group and video["snippet"]["channelId"] == c.CHANNEL, "Unexpected owner")
            result[video["id"]] = video
    c.check(set(ids) == set(result), "Partial video response")
    return result


def inventory(token):
    playlist = c.channel(token)
    uploads = {row["contentDetails"]["videoId"] for row in pages(
        token, "playlistItems", playlistId=playlist, part="contentDetails")}
    try:
        extra = {row["id"]["videoId"] for row in pages(
            token,"search",part="id",type="video",forMine="true",order="date")}
    except c.Closed:
        print("::notice title=Inventory::Owner search unavailable, verify against reservations")
        extra = set()
    print(f"::notice title=Inventory::Uploads {len(uploads)}, additional owner results {len(extra-uploads)}")
    return fetch(token, sorted(uploads | extra))


def scheduled(video, now):
    status = video["status"]
    return (status["privacyStatus"] == "private" and bool(status.get("publishAt"))
            and c.parse(status["publishAt"]) > now and video["snippet"]["channelId"] == c.CHANNEL
            and video["snippet"].get("liveBroadcastContent", "none") == "none")


def record(v):
    s = v["snippet"]
    types = [t[3:] for t in s.get("tags", []) if re.fullmatch("kd-[0-9a-f]{24}", t)]
    return dict(key=digest(v["id"]), slot=c.parse(v["status"]["publishAt"]).isoformat(),
                title=c.fingerprint(s["title"]), topic=types[0] if len(types)==1 else None,
                captions=v["contentDetails"].get("caption")=="true")


def snapshot(token):
    videos = inventory(token)
    now = dt.datetime.now(c.KST)
    rows = sorted([record(v) for v in videos.values() if scheduled(v,now)], key=lambda r:(r["slot"],r["key"]))
    c.check(len({r["key"] for r in rows})==len(rows), "Duplicate key")
    doc = dict(version=1, reviewed=now.isoformat(), reservations=rows)
    raw = (json.dumps(doc,indent=1,sort_keys=True)+"\n").encode()
    print(f"::notice title=Inventory::Future private {len(rows)}, tagged {sum(bool(r['topic']) for r in rows)}, caption flag {sum(r['captions'] for r in rows)}")
    c.request(URL,"PUT",token=os.environ["GH_STATE"],label="Save reservation hashes",
              body=dict(branch="main",message="Record pre-redub reservation fingerprints only [skip ci]",
                        content=base64.b64encode(raw).decode()))


def main():
    c.check(os.environ.get("GITHUB_REPOSITORY")==c.REPO and c.redubbing(), "Wrong repository or queue active")
    c.check(os.environ.get("GITHUB_REF")=="refs/tags/check-redub-20261230-01","Unexpected ref")
    snapshot(c.auth())


if __name__=="__main__":
    try:
        main()
    except c.Closed as err:
        print("::error::"+str(err))
        sys.exit(1)
    except Exception as err:
        print("::error::Reservation check stopped ("+type(err).__name__+")")
        sys.exit(1)
