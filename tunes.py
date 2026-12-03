#!/usr/bin/env python3
"""ai-x-tunes: how many pull requests do you ship per hour of music?

One file, no dependencies, Python 3.9+. Three ways to know what you played, use any:
  local   asks the Spotify / Apple Music desktop app every 30 s (no account, no key)
  api     asks Spotify's API every 30 min for your last 50 plays, phone included
  export  loads Spotify's "extended streaming history" ZIP for the past
Your pull requests come from GitHub. Everything is kept on your disk.

  tunes.py now              what the desktop player reports right now
  tunes.py watch            record (local every 30 s, api every 30 min if connected)
  tunes.py install          run `watch` in the background, start at login
  tunes.py uninstall        stop and remove the background job
  tunes.py login            connect the Spotify API (needs SPOTIFY_CLIENT_ID, once)
  tunes.py collect          fetch the last 50 plays from the Spotify API now
  tunes.py import DIR|FILE  load a Spotify export
  tunes.py report [DAYS]    PRs vs music, last DAYS days (default 30)
  tunes.py json [DAYS]      same numbers as JSON in ai-x-tunes.json (for WRAPPED.md)

Data: ~/.ai-x-tunes/plays.jsonl (set AI_X_TUNES_HOME to move it).
"""
import base64, hashlib, http.server, json, math, os, secrets, shutil, subprocess, sys, time, webbrowser
import urllib.parse, urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

HOME = Path(os.environ.get("AI_X_TUNES_HOME", Path.home() / ".ai-x-tunes"))
PLAYS = HOME / "plays.jsonl"
STATE = HOME / "now.json"
TOKENS = HOME / "spotify.json"
REDIRECT = "http://127.0.0.1:8765/callback"
COLLECT_EVERY = 1800  # seconds between two Spotify API fetches inside `watch`
TICK = 30          # seconds between two looks at the player
MIN_PLAY = 30      # a track counts once you listened to it for 30 s


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def now_utc():
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- the player
def running(app):
    return subprocess.run(["pgrep", "-x", app], capture_output=True).returncode == 0


def osascript(app):
    """Ask a macOS player what it is doing. Never launches the app: we check it runs first."""
    if not running(app):
        return None
    script = (f'tell application "{app}" to if player state is playing then '
              f'get (name of current track) & "\\t" & (artist of current track) & "\\t" & '
              f'(duration of current track) & "\\t" & (player position)')
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if r.returncode != 0:
        if "-1743" in r.stderr:
            die(f"macOS blocked Automation for {app}. Run `tunes.py now` once from Terminal "
                "and click OK on the permission popup (System Settings > Privacy & Security > Automation).")
        return None
    out = r.stdout.strip()
    if not out:
        return None
    name, artist, dur, pos = out.split("\t")
    num = lambda x: float(x.replace(",", "."))  # Italian & co. locales print 103,46
    dur = num(dur)
    if app == "Spotify":
        dur /= 1000  # Spotify reports ms, Music reports s
    return {"track": name, "artist": artist, "duration": dur, "position": num(pos), "app": app}


def playerctl():
    """Linux: any MPRIS player through playerctl."""
    if not shutil.which("playerctl"):
        return None
    r = subprocess.run(["playerctl", "metadata", "--format",
                        "{{status}}\t{{title}}\t{{artist}}\t{{mpris:length}}\t{{position}}"],
                       capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        return None
    status, name, artist, length, pos = r.stdout.strip().split("\t")
    if status != "Playing" or not name:
        return None
    return {"track": name, "artist": artist, "duration": float(length or 0) / 1e6,
            "position": float(pos or 0) / 1e6, "app": "mpris"}


def now_playing():
    if sys.platform == "darwin":
        return osascript("Spotify") or osascript("Music")
    return playerctl()


# ---------------------------------------------------------------- the scrobbler
def load_plays():
    if not PLAYS.exists():
        return []
    return [json.loads(l) for l in PLAYS.read_text().splitlines() if l.strip()]


def append_play(p):
    HOME.mkdir(parents=True, exist_ok=True)
    with PLAYS.open("a") as f:
        f.write(json.dumps(p) + "\n")


def tick():
    """One look at the player. A play is written when the track changes or stops,
    with the seconds you actually listened. Same rule as scrobbling, done at home."""
    cur = now_playing()
    st = json.loads(STATE.read_text()) if STATE.exists() else None
    t = now_utc()
    same = cur and st and cur["track"] == st["track"] and cur["artist"] == st["artist"]
    if same and cur["position"] >= st["position"] - TICK * 2:
        st["position"] = cur["position"]
        st["listened"] = min(st["listened"] + TICK, st["duration"] or 1e9)
        st["last"] = t.isoformat()
    else:
        if st and st["listened"] >= MIN_PLAY:
            append_play({"at": st["started"], "track": st["track"], "artist": st["artist"],
                         "ms": int(st["listened"] * 1000), "app": st["app"]})
        st = cur and {**cur, "started": t.isoformat(), "last": t.isoformat(), "listened": 0}
    HOME.mkdir(parents=True, exist_ok=True)
    if st:
        STATE.write_text(json.dumps(st))
    elif STATE.exists():
        STATE.unlink()


def watch():
    api = TOKENS.exists()
    print(f"recording to {PLAYS}: player every {TICK}s"
          + (f", Spotify API every {COLLECT_EVERY // 60} min" if api else "") + ". Ctrl-C to stop.")
    last_collect = 0
    while True:
        try:
            tick()
            if api and time.time() - last_collect >= COLLECT_EVERY:
                collect()
                last_collect = time.time()
        except SystemExit:
            raise
        except Exception as e:  # never die in the background for one bad read
            print(f"{now_utc():%H:%M} {e}", file=sys.stderr)
        time.sleep(TICK)


def import_export(path):
    """Spotify > Privacy > Download your data > 'Extended streaming history'."""
    p = Path(path)
    files = sorted(p.glob("Streaming_History_Audio_*.json")) if p.is_dir() else [p]
    if not files:
        die(f"no Streaming_History_Audio_*.json in {p}")
    seen = {pl["at"] for pl in load_plays()}
    n = 0
    for f in files:
        for row in json.loads(f.read_text()):
            if not row.get("master_metadata_track_name") or row.get("ms_played", 0) < MIN_PLAY * 1000:
                continue
            if row["ts"] in seen:
                continue
            seen.add(row["ts"])
            append_play({"at": row["ts"], "track": row["master_metadata_track_name"],
                         "artist": row.get("master_metadata_album_artist_name") or "?",
                         "ms": row["ms_played"], "app": "spotify-export"})
            n += 1
    print(f"imported {n} plays from {len(files)} file(s), {len(seen)} total in {PLAYS}")


# ---------------------------------------------------------------- spotify api
def http(url, data=None, headers=None):
    body = urllib.parse.urlencode(data).encode() if data else None
    headers = dict(headers or {})
    if body:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        die(f"{url.split('?')[0]} -> {e.code} {e.read()[:300].decode(errors='ignore')}")


def login():
    """PKCE flow: no client secret, one browser approval, tokens in ~/.ai-x-tunes/spotify.json."""
    cid = os.environ.get("SPOTIFY_CLIENT_ID") or die(
        "set SPOTIFY_CLIENT_ID: create an app at https://developer.spotify.com/dashboard "
        f"with redirect URI {REDIRECT}")
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    url = "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode({
        "client_id": cid, "response_type": "code", "redirect_uri": REDIRECT,
        "scope": "user-read-recently-played", "code_challenge_method": "S256", "code_challenge": challenge})
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            got.update({k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()})
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ai-x-tunes: connected, you can close this tab.")

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 8765), H)
    print("opening the browser to approve ai-x-tunes on Spotify...")
    if not webbrowser.open(url):
        print("open this URL yourself:\n" + url)
    while "code" not in got and "error" not in got:
        srv.handle_request()
    srv.server_close()
    if "error" in got:
        die(f"spotify refused: {got['error']}")
    tok = http("https://accounts.spotify.com/api/token", {
        "client_id": cid, "grant_type": "authorization_code", "code": got["code"],
        "redirect_uri": REDIRECT, "code_verifier": verifier})
    tok.update(client_id=cid, expires_at=time.time() + tok.get("expires_in", 3600) - 60)
    HOME.mkdir(parents=True, exist_ok=True)
    TOKENS.write_text(json.dumps(tok))
    TOKENS.chmod(0o600)
    print(f"connected. `watch` will now also fetch your plays from the Spotify API every "
          f"{COLLECT_EVERY // 60} min. Run `collect` to fetch once now.")


def access_token():
    if not TOKENS.exists():
        die("Spotify API not connected: run `tunes.py login` first")
    tok = json.loads(TOKENS.read_text())
    if time.time() >= tok.get("expires_at", 0):
        new = http("https://accounts.spotify.com/api/token", {
            "client_id": tok["client_id"], "grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})
        tok.update(new, expires_at=time.time() + new.get("expires_in", 3600) - 60)
        TOKENS.write_text(json.dumps(tok))
    return tok["access_token"]


def collect():
    """Spotify keeps your last 50 plays, every device. Fetch them, skip what we already have."""
    r = http("https://api.spotify.com/v1/me/player/recently-played?limit=50",
             headers={"Authorization": "Bearer " + access_token()})
    plays = load_plays()
    have_at = {p["at"] for p in plays}
    new = 0
    for it in r.get("items", []):
        t, at = it["track"], it["played_at"]
        if at in have_at:
            continue
        # the local scrobbler may have the same play under its own start time: same song within 10 min
        t_at = local(at)
        if any(p["track"] == t["name"] and p["artist"].split(",")[0] == t["artists"][0]["name"]
               and abs((local(p["at"]) - t_at).total_seconds()) < 600 for p in plays):
            continue
        append_play({"at": at, "track": t["name"], "artist": ", ".join(a["name"] for a in t["artists"]),
                     "ms": t["duration_ms"], "app": "spotify-api"})
        new += 1
    print(f"{now_utc():%H:%M} spotify api: {new} new plays")


# ---------------------------------------------------------------- background job
LABEL = "com.ai-x-tunes.watch"


def install():
    me, py = Path(__file__).resolve(), sys.executable
    HOME.mkdir(parents=True, exist_ok=True)
    if sys.platform == "darwin":
        plist = Path.home() / f"Library/LaunchAgents/{LABEL}.plist"
        plist.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{LABEL}</string>
  <key>ProgramArguments</key><array><string>{py}</string><string>{me}</string><string>watch</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>{HOME}/watch.log</string>
  <key>StandardErrorPath</key><string>{HOME}/watch.log</string>
</dict></plist>
""")
        subprocess.run(["launchctl", "unload", str(plist)], capture_output=True)
        subprocess.run(["launchctl", "load", str(plist)], check=True)
        print(f"running in the background and at every login. log: {HOME}/watch.log\n"
              f"stop with: tunes.py uninstall")
    else:
        unit = Path.home() / ".config/systemd/user/ai-x-tunes.service"
        unit.parent.mkdir(parents=True, exist_ok=True)
        unit.write_text(f"[Unit]\nDescription=ai-x-tunes local scrobbler\n\n[Service]\n"
                        f"ExecStart={py} {me} watch\nRestart=always\n\n[Install]\nWantedBy=default.target\n")
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
        subprocess.run(["systemctl", "--user", "enable", "--now", "ai-x-tunes"], check=True)
        print("systemd user service ai-x-tunes enabled. stop with: tunes.py uninstall")


def uninstall():
    if sys.platform == "darwin":
        plist = Path.home() / f"Library/LaunchAgents/{LABEL}.plist"
        subprocess.run(["launchctl", "unload", str(plist)], capture_output=True)
        plist.unlink(missing_ok=True)
    else:
        subprocess.run(["systemctl", "--user", "disable", "--now", "ai-x-tunes"], capture_output=True)
        (Path.home() / ".config/systemd/user/ai-x-tunes.service").unlink(missing_ok=True)
    print(f"background job removed. your data is still in {PLAYS}")


# ---------------------------------------------------------------- github
def get(url, headers):
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        die(f"{url.split('?')[0]} -> {e.code} {e.read()[:300].decode(errors='ignore')}")


def prs(since):
    """Your PRs created since `since`. Uses `gh api` if logged in, else GITHUB_TOKEN."""
    q = f"is:pr author:@me created:>={since:%Y-%m-%d}"
    out, page = [], 1
    while True:
        path = "search/issues?" + urllib.parse.urlencode({"q": q, "per_page": 100, "page": page})
        if os.environ.get("GITHUB_TOKEN"):
            r = get("https://api.github.com/" + path,
                    {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                     "Accept": "application/vnd.github+json", "User-Agent": "ai-x-tunes"})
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
    since = now_utc() - timedelta(days=days)
    plays = [p for p in load_plays() if local(p["at"]) >= since.astimezone()]
    pulls = prs(since)
    if not plays:
        die("no plays recorded yet: run `watch` (or `install`) and listen to something, "
            "or `import` a Spotify export")
    day_h, day_pr = defaultdict(float), Counter()
    hour_h, hour_pr = defaultdict(float), Counter()
    artists, tracks = Counter(), Counter()
    for p in plays:
        t, h = local(p["at"]), p["ms"] / 3.6e6
        day_h[str(t.date())] += h
        hour_h[t.hour] += h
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
        "period_days": days, "since": since.date().isoformat(),
        "generated": datetime.now().isoformat(timespec="minutes"),
        "plays": len(plays), "music_hours": round(hours, 1), "prs": len(pulls),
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
    print(f"\nai-x-tunes · last {days} days · {s['prs']} PRs · {s['music_hours']} h of music ({s['plays']} tracks)")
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
    arg = sys.argv[2] if len(sys.argv) > 2 else None
    if cmd == "watch":
        watch()
    elif cmd == "install":
        install()
    elif cmd == "uninstall":
        uninstall()
    elif cmd == "login":
        login()
    elif cmd == "collect":
        collect()
    elif cmd == "report":
        report(int(arg or 30))
    elif cmd == "json":
        Path("ai-x-tunes.json").write_text(json.dumps(stats(int(arg or 30)), indent=1))
        print("wrote ai-x-tunes.json")
    elif cmd == "import":
        import_export(arg or die("import needs a path"))
    elif cmd == "now":
        print(now_playing() or "nothing playing (or no supported player running)")
    else:
        print(__doc__)
