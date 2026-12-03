#!/usr/bin/env python3
"""pr-tunes: how many pull requests do you ship per hour of music?

One file, no dependencies, Python 3.9+. Reads your scrobbles from Last.fm and your
pull requests from GitHub. Writes nothing anywhere but stdout (and pr-tunes.json on `json`).

  LASTFM_USER=<you> LASTFM_KEY=<api key> python3 pr_tunes.py report [DAYS]
  LASTFM_USER=<you> LASTFM_KEY=<api key> python3 pr_tunes.py json   [DAYS]

DAYS defaults to 30. GitHub: `gh` logged in, or GITHUB_TOKEN set.
"""
import json, math, os, subprocess, sys, time
import urllib.parse, urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

TRACK_MIN = 3.5  # Last.fm has no play length; a scrobble counts as 3.5 minutes


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "pr-tunes"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        die(f"{url.split('?')[0]} -> {e.code} {e.read()[:300].decode(errors='ignore')}")


# ---------------------------------------------------------------- last.fm
def scrobbles(since):
    """Every track you played since `since`: [{at, track, artist}] in UTC ISO."""
    user, key = os.environ.get("LASTFM_USER"), os.environ.get("LASTFM_KEY")
    if not (user and key):
        die("set LASTFM_USER and LASTFM_KEY (free key: https://www.last.fm/api/account/create)")
    out, page = [], 1
    while True:
        r = get("https://ws.audioscrobbler.com/2.0/?" + urllib.parse.urlencode({
            "method": "user.getrecenttracks", "user": user, "api_key": key, "format": "json",
            "limit": 200, "page": page, "from": int(since.timestamp())}))
        if "error" in r:
            die(f"last.fm: {r.get('message')}")
        rt = r.get("recenttracks", {})
        for t in rt.get("track", []):
            if "date" not in t:  # the track playing right now has no date yet
                continue
            out.append({"at": datetime.fromtimestamp(int(t["date"]["uts"]), timezone.utc).isoformat(),
                        "track": t["name"], "artist": t["artist"]["#text"]})
        total = int(rt.get("@attr", {}).get("totalPages", 1))
        if page >= total:
            return out
        page += 1
        time.sleep(0.2)


# ---------------------------------------------------------------- github
def prs(since):
    """Your PRs created since `since`. Uses `gh api` if logged in, else GITHUB_TOKEN."""
    q = f"is:pr author:@me created:>={since:%Y-%m-%d}"
    out, page = [], 1
    while True:
        path = "search/issues?" + urllib.parse.urlencode({"q": q, "per_page": 100, "page": page})
        if os.environ.get("GITHUB_TOKEN"):
            r = get("https://api.github.com/" + path,
                    {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                     "Accept": "application/vnd.github+json", "User-Agent": "pr-tunes"})
        else:
            try:
                r = json.loads(subprocess.run(["gh", "api", path], capture_output=True,
                                              text=True, check=True).stdout)
            except (FileNotFoundError, subprocess.CalledProcessError) as e:
                die(f"GitHub: log in with `gh auth login` or set GITHUB_TOKEN ({getattr(e, 'stderr', '') or e})")
        items = r.get("items", [])
        for i in items:
            repo = "/".join(i["repository_url"].rsplit("/", 2)[-2:])
            out.append({"at": i["created_at"], "title": i["title"], "url": i["html_url"], "repo": repo})
        if len(items) < 100 or page >= 10:
            return out
        page += 1


# ---------------------------------------------------------------- stats
def local(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()


def pearson(xs, ys):
    n = len(xs)
    if n < 3:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    return None if sx == 0 or sy == 0 else sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy)


def stats(days):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    plays, pulls = scrobbles(since), prs(since)
    if not plays:
        die("Last.fm returned no scrobbles for this period. Is Spotify connected at "
            "https://www.last.fm/settings/applications ?")
    day_h, day_pr = defaultdict(float), Counter()
    hour_h, hour_pr = defaultdict(float), Counter()
    artists, tracks = Counter(), Counter()
    for p in plays:
        t = local(p["at"])
        day_h[str(t.date())] += TRACK_MIN / 60
        hour_h[t.hour] += TRACK_MIN / 60
        artists[p["artist"]] += 1
        tracks[f"{p['artist']} – {p['track']}"] += 1
    for pr in pulls:
        t = local(pr["at"])
        day_pr[str(t.date())] += 1
        hour_pr[t.hour] += 1

    soundtrack, pr_tracks = Counter(), Counter()
    for pr in pulls:
        t = local(pr["at"])
        for p in plays:
            if 0 <= (t - local(p["at"])).total_seconds() <= 7200:
                soundtrack[p["artist"]] += 1
                pr_tracks[f"{p['artist']} – {p['track']}"] += 1

    all_days = sorted(set(day_h) | set(day_pr))
    hours = sum(day_h.values())
    r = pearson([day_h[d] for d in all_days], [day_pr[d] for d in all_days])
    music_days = [d for d in all_days if day_h[d] >= 0.25]
    quiet_days = [d for d in all_days if day_h[d] < 0.25]
    best_day = max(all_days, key=lambda d: (day_pr[d], day_h[d])) if all_days else None
    loudest = max(all_days, key=lambda d: day_h[d]) if all_days else None
    return {
        "period_days": days, "since": since.date().isoformat(), "generated": datetime.now().isoformat(timespec="minutes"),
        "scrobbles": len(plays), "music_hours": round(hours, 1), "prs": len(pulls),
        "prs_per_music_hour": round(len(pulls) / hours, 2) if hours else None,
        "correlation": None if r is None else round(r, 2),
        "verdict": None if r is None else ("music ships code" if r > 0.3 else
                                           "silence ships code" if r < -0.3 else "music and PRs ignore each other"),
        "prs_per_day_with_music": round(sum(day_pr[d] for d in music_days) / len(music_days), 2) if music_days else None,
        "prs_per_day_without_music": round(sum(day_pr[d] for d in quiet_days) / len(quiet_days), 2) if quiet_days else None,
        "prs_in_silence": sum(day_pr[d] for d in quiet_days),
        "best_day": best_day and {"date": best_day, "prs": day_pr[best_day], "music_hours": round(day_h[best_day], 1)},
        "loudest_day": loudest and {"date": loudest, "prs": day_pr[loudest], "music_hours": round(day_h[loudest], 1)},
        "days": [{"date": d, "music_hours": round(day_h[d], 2), "prs": day_pr[d]} for d in all_days],
        "hours": [{"hour": h, "music_hours": round(hour_h[h], 2), "prs": hour_pr[h]} for h in range(24)],
        "top_artists": [{"artist": a, "plays": n} for a, n in artists.most_common(10)],
        "top_tracks": [{"track": t, "plays": n} for t, n in tracks.most_common(10)],
        "shipping_artists": [{"artist": a, "plays_before_prs": n} for a, n in soundtrack.most_common(10)],
        "shipping_tracks": [{"track": t, "plays_before_prs": n} for t, n in pr_tracks.most_common(10)],
        "repos": [{"repo": r, "prs": n} for r, n in Counter(p["repo"] for p in pulls).most_common(10)],
        "prs_list": pulls,
    }


# ---------------------------------------------------------------- output
def bar(v, vmax, width):
    return "#" * (0 if not vmax else round(width * v / vmax))


def report(days):
    s = stats(days)
    print(f"\npr-tunes · last {days} days · {s['prs']} PRs · {s['music_hours']} h of music ({s['scrobbles']} tracks)")
    if s["prs_per_music_hour"] is not None:
        print(f"=> {s['prs_per_music_hour']} PRs per hour of music\n")
    print(f"{'day':<11}{'music':>7}  {'PRs':>3}  music | PRs")
    mmax = max((d["music_hours"] for d in s["days"]), default=0)
    pmax = max((d["prs"] for d in s["days"]), default=0)
    for d in s["days"]:
        print(f"{d['date']}  {d['music_hours']:5.1f}h  {d['prs']:3d}  "
              f"{bar(d['music_hours'], mmax, 20):<20} | {bar(d['prs'], pmax, 10)}")
    if s["correlation"] is not None:
        print(f"\ncorrelation music/PRs across days: r = {s['correlation']:+.2f}  ({s['verdict']})")
    print("\nby hour of day    music  PRs")
    hm = max(h["music_hours"] for h in s["hours"])
    hp = max(h["prs"] for h in s["hours"])
    for h in s["hours"]:
        if h["music_hours"] or h["prs"]:
            print(f"  {h['hour']:02d}:00  {h['music_hours']:5.1f}h  {h['prs']:3d}  "
                  f"{bar(h['music_hours'], hm, 15):<15} | {bar(h['prs'], hp, 8)}")
    if s["prs_per_day_with_music"] is not None:
        print(f"\nPRs/day with music: {s['prs_per_day_with_music']}   without: {s['prs_per_day_without_music']}")
    if s["prs_in_silence"]:
        print(f"PRs shipped in silence: {s['prs_in_silence']}")
    if s["shipping_artists"]:
        print("\nyour shipping soundtrack (playing in the 2 h before a PR):")
        for a in s["shipping_artists"][:5]:
            print(f"  {a['plays_before_prs']:3d}  {a['artist']}")
    print()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    days = int(sys.argv[2]) if len(sys.argv) > 2 else 30
    if cmd == "report":
        report(days)
    elif cmd == "json":
        with open("pr-tunes.json", "w") as f:
            json.dump(stats(days), f, indent=1)
        print("wrote pr-tunes.json")
    else:
        print(__doc__)
