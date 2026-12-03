#!/usr/bin/env python3
"""pr-tunes: how many pull requests do you ship per hour of Spotify?

One file, no dependencies. Python 3.9+.

  pr_tunes.py login            connect Spotify (opens the browser once)
  pr_tunes.py collect          save what you played since last time (run often)
  pr_tunes.py import DIR|FILE  load a Spotify GDPR export (full history)
  pr_tunes.py report [DAYS]    PRs vs listening, last DAYS days (default 30)
  pr_tunes.py cron             run `collect` every 30 min (launchd or crontab)
"""
import base64, hashlib, http.server, json, math, os, secrets, subprocess, sys, time
import urllib.parse, urllib.request, webbrowser
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

HOME = Path(os.environ.get("PR_TUNES_HOME", Path.home() / ".pr-tunes"))
TOKENS = HOME / "spotify.json"
PLAYS = HOME / "plays.jsonl"
REDIRECT = "http://127.0.0.1:8765/callback"
SCOPES = "user-read-recently-played"


# ---------------------------------------------------------------- helpers
def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def http(url, data=None, headers=None, form=False):
    body = None
    headers = dict(headers or {})
    if data is not None:
        if form:
            body = urllib.parse.urlencode(data).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            body = json.dumps(data).encode()
            headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        die(f"{url} -> {e.code} {e.read()[:300].decode(errors='ignore')}")


def load_plays():
    if not PLAYS.exists():
        return {}
    out = {}
    for line in PLAYS.read_text().splitlines():
        if line.strip():
            p = json.loads(line)
            out[p["at"]] = p
    return out


def save_plays(plays):
    HOME.mkdir(parents=True, exist_ok=True)
    with PLAYS.open("w") as f:
        for at in sorted(plays):
            f.write(json.dumps(plays[at]) + "\n")


# ---------------------------------------------------------------- spotify
def client_id():
    cid = os.environ.get("SPOTIFY_CLIENT_ID")
    if not cid and TOKENS.exists():
        cid = json.loads(TOKENS.read_text()).get("client_id")
    if not cid:
        die("set SPOTIFY_CLIENT_ID (create an app at https://developer.spotify.com/dashboard, "
            f"redirect URI {REDIRECT})")
    return cid


def login():
    cid = client_id()
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    url = "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode({
        "client_id": cid, "response_type": "code", "redirect_uri": REDIRECT,
        "scope": SCOPES, "code_challenge_method": "S256", "code_challenge": challenge,
    })
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            got.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"pr-tunes: connected, you can close this tab.")

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 8765), H)
    print("opening the browser to connect Spotify...")
    if not webbrowser.open(url):
        print("open this URL yourself:\n" + url)
    while "code" not in got and "error" not in got:
        srv.handle_request()
    srv.server_close()
    if "error" in got:
        die(f"spotify refused: {got['error']}")
    tok = http("https://accounts.spotify.com/api/token", {
        "client_id": cid, "grant_type": "authorization_code", "code": got["code"],
        "redirect_uri": REDIRECT, "code_verifier": verifier}, form=True)
    tok["client_id"] = cid
    tok["expires_at"] = time.time() + tok.get("expires_in", 3600) - 60
    HOME.mkdir(parents=True, exist_ok=True)
    TOKENS.write_text(json.dumps(tok))
    TOKENS.chmod(0o600)
    print(f"connected. tokens in {TOKENS}")


def access_token():
    if not TOKENS.exists():
        die("not connected: run `pr_tunes.py login` first")
    tok = json.loads(TOKENS.read_text())
    if time.time() >= tok.get("expires_at", 0):
        new = http("https://accounts.spotify.com/api/token", {
            "client_id": tok["client_id"], "grant_type": "refresh_token",
            "refresh_token": tok["refresh_token"]}, form=True)
        tok.update(new)
        tok["expires_at"] = time.time() + new.get("expires_in", 3600) - 60
        TOKENS.write_text(json.dumps(tok))
    return tok["access_token"]


def collect():
    """Spotify only keeps the last 50 plays: call this every 30 minutes and nothing is lost."""
    plays = load_plays()
    r = http("https://api.spotify.com/v1/me/player/recently-played?limit=50",
             headers={"Authorization": "Bearer " + access_token()})
    new = 0
    for it in r.get("items", []):
        t = it["track"]
        at = it["played_at"]
        if at not in plays:
            plays[at] = {"at": at, "track": t["name"],
                         "artist": ", ".join(a["name"] for a in t["artists"]),
                         "ms": t["duration_ms"]}
            new += 1
    save_plays(plays)
    print(f"{new} new plays, {len(plays)} total in {PLAYS}")


def import_export(path):
    """Spotify > Privacy > Download your data: 'Extended streaming history' JSON files."""
    p = Path(path)
    files = sorted(p.glob("Streaming_History_Audio_*.json")) if p.is_dir() else [p]
    if not files:
        die(f"no Streaming_History_Audio_*.json in {p}")
    plays = load_plays()
    n = 0
    for f in files:
        for row in json.loads(f.read_text()):
            if not row.get("master_metadata_track_name") or row.get("ms_played", 0) < 30000:
                continue
            at = row["ts"]
            if at not in plays:
                plays[at] = {"at": at, "track": row["master_metadata_track_name"],
                             "artist": row.get("master_metadata_album_artist_name") or "?",
                             "ms": row["ms_played"]}
                n += 1
    save_plays(plays)
    print(f"imported {n} plays from {len(files)} file(s), {len(plays)} total")


# ---------------------------------------------------------------- github
def github_prs(since):
    """Your PRs created since `since` (UTC date). Uses `gh` if logged in, else GITHUB_TOKEN."""
    q = f"is:pr author:@me created:>={since:%Y-%m-%d}"
    prs, page = [], 1
    while True:
        url = ("https://api.github.com/search/issues?" +
               urllib.parse.urlencode({"q": q, "per_page": 100, "page": page}))
        if os.environ.get("GITHUB_TOKEN"):
            r = http(url, headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                                   "Accept": "application/vnd.github+json"})
        else:
            try:
                out = subprocess.run(["gh", "api", url.replace("https://api.github.com/", "")],
                                     capture_output=True, text=True, check=True).stdout
            except (FileNotFoundError, subprocess.CalledProcessError) as e:
                die("GitHub: install+login `gh` or set GITHUB_TOKEN "
                    f"({getattr(e, 'stderr', '') or e})")
            r = json.loads(out)
        items = r.get("items", [])
        prs += [{"at": i["created_at"], "title": i["title"], "url": i["html_url"],
                 "repo": i["repository_url"].rsplit("/", 2)[-2] + "/" + i["repository_url"].rsplit("/", 1)[-1]}
                for i in items]
        if len(items) < 100 or page >= 10:
            return prs
        page += 1


# ---------------------------------------------------------------- report
def local(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()


def bar(v, vmax, width=24):
    n = 0 if vmax == 0 else round(width * v / vmax)
    return "#" * n


def pearson(xs, ys):
    n = len(xs)
    if n < 3:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if sx == 0 or sy == 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy)


def report(days=30):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    plays = [p for p in load_plays().values() if local(p["at"]) >= since.astimezone()]
    prs = github_prs(since)
    if not plays:
        die("no plays yet: run `collect` (or `import` a Spotify export) first")

    day_music = defaultdict(float)  # hours
    day_prs = Counter()
    hour_music = defaultdict(float)
    hour_prs = Counter()
    for p in plays:
        t = local(p["at"])
        day_music[t.date()] += p["ms"] / 3.6e6
        hour_music[t.hour] += p["ms"] / 3.6e6
    for pr in prs:
        t = local(pr["at"])
        day_prs[t.date()] += 1
        hour_prs[t.hour] += 1

    # soundtrack: what was playing in the 2 h before each PR
    soundtrack = Counter()
    for pr in prs:
        t = local(pr["at"])
        for p in plays:
            if 0 <= (t - local(p["at"])).total_seconds() <= 7200:
                soundtrack[p["artist"]] += 1

    all_days = sorted(set(day_music) | set(day_prs))
    total_h = sum(day_music.values())
    print(f"\npr-tunes · last {days} days · {len(prs)} PRs · {total_h:.1f} h of Spotify")
    if total_h:
        print(f"=> {len(prs) / total_h:.2f} PRs per hour of music\n")
    print(f"{'day':<11}{'music':>7}  {'PRs':>3}  music / PRs")
    mmax = max(day_music.values(), default=0)
    pmax = max(day_prs.values(), default=0)
    for d in all_days:
        print(f"{d}  {day_music[d]:5.1f}h  {day_prs[d]:3d}  "
              f"{bar(day_music[d], mmax, 20):<20} | {bar(day_prs[d], pmax, 10)}")

    r = pearson([day_music[d] for d in all_days], [day_prs[d] for d in all_days])
    if r is not None:
        verdict = ("music ships code" if r > 0.3 else
                   "silence ships code" if r < -0.3 else "music and PRs ignore each other")
        print(f"\ncorrelation music/PRs across days: r = {r:+.2f}  ({verdict})")

    print("\nby hour of day    music  PRs")
    for h in range(24):
        if hour_music[h] or hour_prs[h]:
            print(f"  {h:02d}:00  {hour_music[h]:5.1f}h  {hour_prs[h]:3d}  "
                  f"{bar(hour_music[h], max(hour_music.values()), 15):<15} | "
                  f"{bar(hour_prs[h], max(hour_prs.values(), default=0), 8)}")

    silent = [d for d in all_days if day_prs[d] and day_music[d] < 0.25]
    with_music = [d for d in all_days if day_music[d] >= 0.25]
    if with_music:
        a = sum(day_prs[d] for d in with_music) / len(with_music)
        b_days = [d for d in all_days if day_music[d] < 0.25]
        b = sum(day_prs[d] for d in b_days) / len(b_days) if b_days else 0
        print(f"\nPRs/day with music: {a:.2f}   without: {b:.2f}")
    if silent:
        print(f"PRs shipped in silence: {sum(day_prs[d] for d in silent)}")
    if soundtrack:
        print("\nyour shipping soundtrack (playing in the 2 h before a PR):")
        for artist, n in soundtrack.most_common(5):
            print(f"  {n:3d}  {artist}")
    print()


# ---------------------------------------------------------------- cron
def cron():
    me = Path(__file__).resolve()
    py = sys.executable
    if sys.platform == "darwin":
        plist = Path.home() / "Library/LaunchAgents/com.pr-tunes.collect.plist"
        plist.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.pr-tunes.collect</string>
  <key>ProgramArguments</key><array><string>{py}</string><string>{me}</string><string>collect</string></array>
  <key>StartInterval</key><integer>1800</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>{HOME}/collect.log</string>
  <key>StandardErrorPath</key><string>{HOME}/collect.log</string>
</dict></plist>
""")
        subprocess.run(["launchctl", "unload", str(plist)], capture_output=True)
        subprocess.run(["launchctl", "load", str(plist)], check=True)
        print(f"launchd job installed: {plist}\nremove with: launchctl unload {plist} && rm {plist}")
    else:
        line = f"*/30 * * * * {py} {me} collect >> {HOME}/collect.log 2>&1"
        cur = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
        if "pr_tunes.py collect" in cur:
            print("crontab entry already present")
            return
        subprocess.run(["crontab", "-"], input=cur + line + "\n", text=True, check=True)
        print(f"crontab entry added:\n{line}")


# ---------------------------------------------------------------- main
if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    if cmd == "login":
        login()
    elif cmd == "collect":
        collect()
    elif cmd == "import":
        import_export(sys.argv[2] if len(sys.argv) > 2 else die("import needs a path"))
    elif cmd == "report":
        report(int(sys.argv[2]) if len(sys.argv) > 2 else 30)
    elif cmd == "cron":
        cron()
    else:
        print(__doc__)
