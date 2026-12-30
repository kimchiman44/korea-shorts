"""Cancel the reviewed private schedules only. Never publish or remove videos."""
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import time

root = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("channel", root / "daily/channel.py")
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
FILE = "daily/redub-20261230.json"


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


SNAPSHOT = "501434fce66f0c05d9ad3e40abdee982f3388c8cbe89d40f577b536d727f19ad"
WRITABLE = ("privacyStatus", "license", "embeddable", "publicStatsViewable",
            "selfDeclaredMadeForKids", "containsSyntheticMedia")


def preserved(video):
    return {name: video["status"][name] for name in WRITABLE if name in video["status"]}


def matches(video, saved):
    return scheduled(video, dt.datetime.now(c.KST)) and record(video) == saved


def private(video):
    return (video["status"]["privacyStatus"] == "private"
            and not video["status"].get("publishAt")
            and video["snippet"]["channelId"] == c.CHANNEL)


def cancel_one(token, vid, saved):
    before = fetch(token, [vid])[vid]
    c.check(matches(before, saved), "Reservation changed before update")
    status = preserved(before)
    c.check(set(WRITABLE[:4]) <= status.keys(), "Missing status settings")
    headers = {"If-Match": before["etag"]} if before.get("etag") else {}
    # Omission clears publishAt, while YouTube preserves an omitted audience
    # designation and synthetic-media disclosure. Never guess those values.
    receipt = c.request(c.API+"videos?part=status", "PUT", token=token, headers=headers,
                        body={"id":vid, "status":status}, label="Unschedule")
    c.check(receipt.get("id")==vid, "Unschedule receipt ID mismatch")
    written = receipt.get("status", {})
    # videos.list does not reliably return containsSyntheticMedia. If it was
    # visible before the write, require the write response to confirm it.
    if "containsSyntheticMedia" in status:
        c.check(written.get("containsSyntheticMedia")==status["containsSyntheticMedia"],
                "Synthetic-media setting not confirmed by write receipt")

    # API reads can lag behind a successful write. Retry reads only, never PUT.
    for delay in (0, 1, 2, 4, 8, 12):
        if delay:
            time.sleep(delay)
        after = fetch(token, [vid])[vid]
        current = after["status"]
        c.check(current.get("privacyStatus")=="private", "Unexpected privacy after unschedule")
        if current.get("publishAt"):
            c.check(c.parse(current["publishAt"])==c.parse(before["status"]["publishAt"]),
                    "Reservation changed during verification")
            continue
        # Compare the settings we could actually read before the update,
        # not newly materialized optional fields or write-only properties.
        changed = [name for name in status if name != "containsSyntheticMedia"
                   and current.get(name) != status[name]]
        if ("containsSyntheticMedia" in status and "containsSyntheticMedia" in current
                and current["containsSyntheticMedia"] != status["containsSyntheticMedia"]):
            changed.append("containsSyntheticMedia")
        if ("madeForKids" in before["status"] and
                current.get("madeForKids") != before["status"]["madeForKids"]):
            changed.append("madeForKids")
        if private(after) and not changed:
            return
        # Field names only: never expose private video identifiers or values.
        if changed:
            print("::notice title=Redub::Waiting for status confirmation: "+", ".join(changed), flush=True)
    raise c.Closed("Private status not confirmed after read-only retries")


def roster():
    data = (root/FILE).read_bytes()
    c.check(hashlib.sha256(data).hexdigest()==SNAPSHOT, "Unreviewed reservations")
    expected = {r["key"]:r for r in json.loads(data)["reservations"]}
    c.check(len(expected)==62, "Unexpected count")
    return expected


def cancel(token, *, can_edit):
    expected = roster()
    videos = inventory(token)
    lookup = {digest(k):k for k in videos}
    c.check(expected.keys()<=lookup.keys(), "Missing original videos")
    targets = []
    already_public = set()
    for key,row in expected.items():
        vid = lookup[key]
        if videos[vid]["status"]["privacyStatus"] == "public":
            already_public.add(vid)
            continue
        if private(videos[vid]):
            continue
        c.check(matches(videos[vid],row), "Reviewed video changed, stop")
        targets.append((vid,row))
    print(f"::notice title=Redub::Matched {len(expected)}, scheduled {len(targets)}",flush=True)
    if targets and not can_edit:
        print("::warning title=Redub::YouTube edit scope required. Existing schedules are still active.")
        return False
    done = 0
    try:
        for vid,row in targets:
            cancel_one(token, vid, row)
            done += 1
            if done==1 or done%10==0:
                print(f"::notice title=Redub::Verified private without schedule {done}",flush=True)
    finally:
        print(f"::notice title=Redub::Verified updates {done} of {len(targets)}",flush=True)
    actual = inventory(token)
    originals = fetch(token,[lookup[key] for key in expected])
    confirmed = sum(private(v) for v in originals.values())
    left = sum(scheduled(v,dt.datetime.now(c.KST)) for v in actual.values())
    print(f"::notice title=Redub::Originals private without schedule {confirmed}, remaining channel reservations {left}")
    c.check(confirmed+len(already_public)==len(expected) and not left, "Final comparison incomplete")
    return True


def session():
    grant=c.grant()
    scopes=set(grant.get('scope','').split())
    can_edit=any('https://www.googleapis.com/auth/'+name in scopes
                 for name in ('youtube','youtube.force-ssl','youtubepartner'))
    print('::notice title=YouTube access::Edit scope confirmed '+str(can_edit).lower())
    return grant['access_token'], can_edit


def main():
    c.check(os.environ.get("GITHUB_REPOSITORY")==c.REPO and c.redubbing(), "Wrong repository or queue active")
    c.check(os.environ.get('GITHUB_REF')=='refs/heads/main', 'Main only')
    c.check(sys.argv[1:]==['check'], 'Read-only permission check expected')
    token,_=session()
    c.channel(token)


if __name__=="__main__":
    try:
        main()
    except c.Closed as err:
        print("::error::"+str(err))
        sys.exit(1)
    except Exception as err:
        print("::error::Reservation check stopped ("+type(err).__name__+")")
        sys.exit(1)
