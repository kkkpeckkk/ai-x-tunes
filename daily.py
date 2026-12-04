#!/usr/bin/env python3
"""ai-x-tunes daily mood: one day of music vs everything else, as a square slide deck.

    python3 daily.py                 # today
    python3 daily.py 2026-12-03      # a given day
    python3 daily.py --no-pdf        # skip the Chrome PDF export
    python3 daily.py --png           # also one 1080x1080 PNG per slide, in daily-<date>/

Writes daily-<date>.html next to this file (open it: arrow keys, "Download PDF" button) and,
when Chrome or Chromium is installed, daily-<date>.pdf: ten 1080x1080 pages, a LinkedIn carousel
(post it as a document). --png gives the same slides as images, for a multi-photo post instead, plus
daily-<date>-flat.pdf (the images bound as a PDF, when Pillow is installed): upload that one when a
document upload refuses the Chrome PDF.

Sources, all local and read-only:
  ~/.ai-x-tunes/plays.jsonl      what you listened to (recorded by tunes.py)
  gh api                       pull requests you opened or merged that day
  ~/.claude/projects/*.jsonl   Claude Code transcripts: sessions, agents in parallel, the messages
                               you typed, token usage (priced at API list price, nothing is billed)
Without Claude Code transcripts the agent, kindness and token slides are skipped.
No dependencies. Python 3.9+.
"""
import collections, json, os, re, shutil, subprocess, sys, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path(os.environ.get("AI_X_TUNES_HOME", Path.home() / ".ai-x-tunes"))
PLAYS = HOME / "plays.jsonl"
CLAUDE = Path.home() / ".claude" / "projects"
TZ = datetime.now().astimezone().tzinfo
BUCKET = 5  # minutes
NB = 24 * 60 // BUCKET

# USD per 1M tokens: input, output, cache read, cache write. Anthropic list prices, Nov 2026.
PRICE = {
    "claude-fable-5-2": (8, 40, 0.2, 10), "claude-fable-5-1": (10, 50, 1.0, 12.5), "claude-fable-5": (10, 50, 1.0, 12.5),
    "claude-opus-5-5": (4, 20, 0.2, 5), "claude-opus-5": (5, 25, 0.5, 6.25), "claude-opus-4": (5, 25, 0.5, 6.25),
    "claude-sonnet-5-5": (2, 10, 0.1, 2.5), "claude-sonnet-5": (2, 10, 0.2, 2.5), "claude-sonnet-4": (3, 15, 0.3, 3.75),
    "claude-haiku-5-5": (0.1, 0.5, 0.01, 0.125), "claude-haiku-4": (1, 5, 0.1, 1.25),
}
NICE = {"thanks": 3, "thank you": 3, "please": 3, "grazie": 3, "per favore": 3, "merci": 3, "gracias": 3, "danke": 3,
        "great": 2, "perfect": 2, "nice": 2, "awesome": 2, "love it": 3, "well done": 3, "sorry": 2, "scusa": 2,
        "bro": 1, "brotha": 2, "brother": 1, "mate": 1, "figo": 2, "perfetto": 2, "ottimo": 2, "bravo": 2,
        "haha": 1, "ahah": 1, "ahaha": 1, "ahahah": 1, "lol": 1, "<3": 3, "wow": 2}
RUDE = {"fuck": 2, "fucking": 2, "shit": 2, "damn": 1, "stupid": 2, "idiot": 3, "wtf": 2, "useless": 2, "sucks": 2,
        "cazzo": 2, "merda": 2, "porco": 2, "stronzo": 3, "coglione": 3, "minchia": 2, "fa schifo": 3, "schifo": 2, "ma che": 1}
SKIP_PREFIX = ("This session is being continued", "Base directory for this skill", "Another Claude session sent",
               "<pasted_content", "[Request interrupted", "<command-name", "<local-command")

def parse_ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(TZ)

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    day = datetime.fromisoformat(args[0]) if args else datetime.now()
    day0 = datetime(day.year, day.month, day.day, tzinfo=TZ); day1 = day0 + timedelta(days=1)
    DATE = day0.date().isoformat()
    bidx = lambda d: min(NB - 1, max(0, int((d - day0).total_seconds() // (BUCKET * 60))))
    btime = lambda i: (day0 + timedelta(minutes=BUCKET * i)).strftime("%H:%M")

    # ---- music
    plays = []
    if PLAYS.exists():
        for line in PLAYS.read_text().splitlines():
            if not line.strip(): continue
            p = json.loads(line); d = parse_ts(p["at"])
            if day0 <= d < day1: plays.append({**p, "dt": d})
    music = [0.0] * NB
    for q in plays:
        s, e = q["dt"], q["dt"] + timedelta(milliseconds=q["ms"])
        for i in range(bidx(s), bidx(e) + 1):
            b0 = day0 + timedelta(minutes=BUCKET * i); b1 = b0 + timedelta(minutes=BUCKET)
            ov = (min(e, b1) - max(s, b0)).total_seconds()
            if ov > 0: music[i] += ov
    MUS = [m > 0 for m in music]
    if not plays:
        print(f"no plays on {DATE} in {PLAYS}. Listen first (tunes.py install), or pick another day.")

    # ---- pull requests
    def gh(q):
        try:
            out = subprocess.run(["gh", "api", f"search/issues?q={q}&per_page=100", "--jq",
                                  '[.items[] | {created: .created_at, merged: .pull_request.merged_at, repo: (.repository_url|split("/")|last), title: .title}]'],
                                 capture_output=True, text=True, check=True).stdout
            return json.loads(out)
        except Exception as e:
            print("gh failed:", e); return []
    prs = [p for p in gh(f"is:pr+author:@me+created:{DATE}") if day0 <= parse_ts(p["created"]) < day1]
    merged = [p for p in gh(f"is:pr+author:@me+merged:{DATE}") if p["merged"] and day0 <= parse_ts(p["merged"]) < day1]
    for p in prs: p["dt"] = parse_ts(p["created"])
    repos = collections.Counter(p["repo"] for p in prs)
    PRB = collections.Counter(bidx(p["dt"]) for p in prs)

    # ---- Claude Code transcripts
    sessions, events, msgs, tok, usage = {}, collections.defaultdict(list), [], [], collections.defaultdict(collections.Counter)
    seen = set()
    if CLAUDE.exists():
        for f in CLAUDE.rglob("*.jsonl"):
            if datetime.fromtimestamp(f.stat().st_mtime, TZ) < day0: continue
            for line in open(f, errors="ignore"):
                try: d = json.loads(line)
                except Exception: continue
                if d.get("type") not in ("user", "assistant") or not d.get("timestamp"): continue
                dt = parse_ts(d["timestamp"])
                if not (day0 <= dt < day1): continue
                sid = d.get("sessionId") or f.stem
                s = sessions.setdefault(sid, {"entry": d.get("entrypoint"), "side": False})
                if d.get("isSidechain"): s["side"] = True
                m = d.get("message") or {}
                if d["type"] == "assistant":
                    events[sid].append(dt)
                    u, mid = m.get("usage"), m.get("id")
                    if u and mid and mid not in seen:
                        seen.add(mid)
                        tok.append((dt, m.get("model") or "", u.get("input_tokens", 0), u.get("output_tokens", 0),
                                    u.get("cache_read_input_tokens", 0), u.get("cache_creation_input_tokens", 0)))
                else:
                    c = m.get("content"); text = None
                    if isinstance(c, str): text = c
                    elif isinstance(c, list):
                        parts = [b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text"]
                        if parts and not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c): text = "\n".join(parts)
                    if not text or d.get("isSidechain") or d.get("userType") != "external": continue
                    text = text.strip()
                    if text.startswith("<") or text.startswith(SKIP_PREFIX): continue
                    events[sid].append(dt)
                    if d.get("entrypoint") != "sdk-cli": msgs.append((dt, text))  # typed by a human, not a headless prompt
    for s in sessions.values():
        s["kind"] = "subagent" if s["side"] else ("loop" if s["entry"] == "sdk-cli" else "chat")
    kinds = collections.Counter(s["kind"] for s in sessions.values())
    AG = [0] * NB; AGK = [collections.Counter() for _ in range(NB)]
    for sid, ts in events.items():
        hit = set()
        for t in ts:
            i = bidx(t)
            for j in range(max(0, i - 1), min(NB, i + 2)): hit.add(j)
        for j in hit: AG[j] += 1; AGK[j][sessions[sid]["kind"]] += 1
    peak_i = max(range(NB), key=lambda i: AG[i]) if any(AG) else None
    MSB = collections.Counter(bidx(d) for d, _ in msgs)

    # ---- tokens
    def price(model):
        for k in sorted(PRICE, key=len, reverse=True):
            if model.startswith(k): return PRICE[k]
        return PRICE["claude-opus-5-5"]
    fx = 1.0; cur = os.environ.get("AI_X_TUNES_CURRENCY", "EUR").upper()
    if cur != "USD":
        try:
            with urllib.request.urlopen(f"https://api.frankfurter.dev/v1/latest?base=USD&symbols={cur}", timeout=5) as r:
                fx = json.load(r)["rates"][cur]
        except Exception:
            cur, fx = "USD", 1.0
    SYM = {"EUR": "€", "USD": "$", "GBP": "£"}.get(cur, cur + " ")
    COST = [0.0] * NB
    for dt, model, i_, o, cr, cw in tok:
        pi, po, pr, pw = price(model); usd = (i_ * pi + o * po + cr * pr + cw * pw) / 1e6
        COST[bidx(dt)] += usd * fx
        c = usage[model]; c["usd"] += usd; c["tok"] += i_ + o + cr + cw; c["out"] += o; c["calls"] += 1
    tot_usd = sum(c["usd"] for c in usage.values()); tot_tok = sum(c["tok"] for c in usage.values())
    cache_share = round(100 * sum(t[4] for t in tok) / max(1, tot_tok))

    # ---- kindness
    W = lambda w, l: len(re.findall(r"(?<!\w)" + re.escape(w) + r"(?!\w)", l))
    def kind(ms):
        nc, rc = collections.Counter(), collections.Counter()
        for _, t in ms:
            l = t.lower()
            for w in NICE:
                n = W(w, l)
                if n: nc[w] += n
            for w in RUDE:
                n = W(w, l)
                if n: rc[w] += n
        npts = sum(NICE[w] * n for w, n in nc.items()); rpts = sum(RUDE[w] * n for w, n in rc.items())
        return {"msgs": len(ms), "nice": nc.most_common(8), "rude": rc.most_common(5), "nice_pts": npts, "rude_pts": rpts,
                "score": round(100 * npts / (npts + rpts)) if npts + rpts else None,
                "questions": sum(t.count("?") for _, t in ms), "excl": sum(t.count("!") for _, t in ms)}
    K_all, K_m, K_n = kind(msgs), kind([m for m in msgs if MUS[bidx(m[0])]]), kind([m for m in msgs if not MUS[bidx(m[0])]])
    def quote(ms):
        for d, t in ms:
            l = t.lower()
            if 15 < len(t) < 150 and "\n" not in t and any(W(w, l) for w in NICE) and not any(W(w, l) for w in RUDE):
                return {"t": d.strftime("%H:%M"), "q": t}
    quote_m = quote([m for m in msgs if MUS[bidx(m[0])]])

    # ---- active buckets: something going on, while you were around
    stamps = [d for d, _ in msgs] or [p["dt"] for p in prs] or [q["dt"] for q in plays]
    if not stamps: sys.exit(f"nothing happened on {DATE}: no plays, no PRs, no messages.")
    lo, hi = min(stamps) - timedelta(minutes=30), max(stamps) + timedelta(minutes=30)
    ACT = [(AG[i] > 0 or PRB[i] > 0 or MSB[i] > 0 or (not sessions and MUS[i])) and lo <= day0 + timedelta(minutes=BUCKET * i) <= hi for i in range(NB)]
    def side(flag):
        idx = [i for i in range(NB) if ACT[i] and MUS[i] == flag]; h = len(idx) * BUCKET / 60
        r = lambda v: round(v / h, 1) if h else None
        return {"hours": round(h, 1), "prs": sum(PRB[i] for i in idx), "prs_h": r(sum(PRB[i] for i in idx)),
                "agents_avg": round(sum(AG[i] for i in idx) / len(idx), 1) if idx else None,
                "msgs": sum(MSB[i] for i in idx), "msgs_h": r(sum(MSB[i] for i in idx)),
                "cost": round(sum(COST[i] for i in idx), 2), "cost_h": r(sum(COST[i] for i in idx))}
    A, B = side(True), side(False)

    # ---- soundtrack
    def before(dts, minutes):
        c = collections.Counter()
        for d in dts:
            for q in plays:
                if d - timedelta(minutes=minutes) <= q["dt"] <= d: c[f'{q["artist"].split(",")[0]} – {q["track"]}'] += 1
        return c.most_common(3)
    sound_prs = before([p["dt"] for p in prs], 20)
    nice_msgs = [d for d, t in msgs if MUS[bidx(d)] and any(W(w, t.lower()) for w in NICE)]
    sound_kind = before(nice_msgs, 5)
    mi = max((i for i in range(NB) if MUS[i]), key=lambda i: AG[i], default=None)
    sound_multi = None
    if mi is not None and AG[mi]:
        mid = day0 + timedelta(minutes=BUCKET * mi + 2)
        q = next((q for q in plays if q["dt"] <= mid <= q["dt"] + timedelta(milliseconds=q["ms"]) + timedelta(seconds=30)), None)
        if q: sound_multi = [f'{q["artist"].split(",")[0]} – {q["track"]}', AG[mi], btime(mi)]
    windows, cur_w = [], None
    for i in range(NB):
        if MUS[i] and cur_w is None: cur_w = [i, i]
        elif MUS[i]: cur_w[1] = i
        elif cur_w: windows.append((btime(cur_w[0]), btime(cur_w[1] + 1))); cur_w = None
    if cur_w: windows.append((btime(cur_w[0]), btime(min(NB - 1, cur_w[1] + 1))))
    tracks = collections.Counter(f'{q["artist"].split(",")[0]} – {q["track"]}' for q in plays)
    mood = (sound_prs[0][0] if sound_prs else tracks.most_common(1)[0][0] if tracks else "SILENCE").split(" – ")[-1]

    hours = [{"h": h, "music_min": round(sum(music[h * 12:(h + 1) * 12]) / 60), "prs": sum(PRB[i] for i in range(h * 12, h * 12 + 12)),
              "agents_peak": max(AG[h * 12:(h + 1) * 12]), "msgs": sum(MSB[i] for i in range(h * 12, h * 12 + 12))} for h in range(24)]
    first_h = next((h["h"] for h in hours if h["music_min"] or h["prs"] or h["agents_peak"] or h["msgs"]), 8)
    last_h = next((h["h"] for h in reversed(hours) if h["music_min"] or h["prs"] or h["agents_peak"] or h["msgs"]), 20)

    data = {
        "date": DATE, "date_long": day0.strftime("%-d %b %Y"), "currency": cur, "symbol": SYM, "fx": round(fx, 4), "tz": str(TZ),
        "has_agents": bool(sessions), "has_music": bool(plays),
        "music": {"plays": len(plays), "minutes": round(sum(music) / 60), "windows": windows,
                  "top_artists": collections.Counter(q["artist"].split(",")[0] for q in plays).most_common(5),
                  "share_of_active": round(100 * sum(1 for i in range(NB) if ACT[i] and MUS[i]) / max(1, sum(ACT)))},
        "prs": {"opened": len(prs), "merged": len(merged), "repos": repos.most_common()},
        "agents": {"sessions": sum(kinds.values()), "chat": kinds.get("chat", 0), "loop": kinds.get("loop", 0), "sub": kinds.get("subagent", 0),
                   "max_all": AG[peak_i] if peak_i is not None else 0, "peak_t": btime(peak_i) if peak_i is not None else None,
                   "peak_kinds": dict(AGK[peak_i]) if peak_i is not None else {},
                   "hours_active": round(sum(1 for a in AG if a) * BUCKET / 60, 1)},
        "kindness": {"all": K_all, "music": K_m, "nomusic": K_n, "quote_music": quote_m},
        "tokens": {"usd": round(tot_usd, 2), "cost": round(tot_usd * fx, 2), "total": tot_tok, "calls": sum(c["calls"] for c in usage.values()),
                   "cache_share": cache_share, "models": sorted([{"model": m, "cost": round(c["usd"] * fx, 2), "tok": c["tok"]} for m, c in usage.items()], key=lambda x: -x["cost"])},
        "with": A, "without": B, "active_hours": round(sum(ACT) * BUCKET / 60, 1),
        "soundtrack": {"prs": sound_prs, "kind": sound_kind, "multi": sound_multi}, "mood": mood,
        "hours": hours[first_h:last_h + 1],
    }
    html = (HERE / "daily.html").read_text().replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    out = HERE / f"daily-{DATE}.html"; out.write_text(html)
    print(f"{out}")
    print(f"music {data['music']['minutes']} min · PRs {len(prs)} · sessions {data['agents']['sessions']} · messages {len(msgs)} · "
          f"tokens {SYM}{data['tokens']['cost']} · with music {A['prs_h']} PR/h vs {B['prs_h']} without")
    if "--no-pdf" in sys.argv: return
    chrome = next((c for c in ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium",
                               shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser")] if c and Path(c).exists()), None)
    if not chrome:
        print("no Chrome found: open the HTML and press 'Download PDF' for the carousel."); return
    pdf = HERE / f"daily-{DATE}.pdf"
    subprocess.run([chrome, "--headless=new", "--disable-gpu", "--virtual-time-budget=2000", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf}", out.as_uri()], capture_output=True)
    if pdf.exists(): print(f"{pdf}  (10 square pages, upload it to LinkedIn as a document = carousel)")
    if "--png" in sys.argv:
        folder = HERE / f"daily-{DATE}"; folder.mkdir(exist_ok=True)
        n = html.count('S.push(`<div class="slide')  # upper bound; slides skipped at runtime leave no file
        made = 0
        for i in range(1, n + 1):
            png = folder / f"{i:02d}.png"
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--virtual-time-budget=1500",
                            "--window-size=1080,1080", f"--screenshot={png}", out.as_uri() + f"?slide={i}&bare=1"], capture_output=True)
            if png.exists():
                made += 1
                if made > 1 and png.read_bytes() == (folder / f"{made-1:02d}.png").read_bytes():  # past the last slide: same image again
                    png.unlink(); made -= 1; break
        print(f"{folder}/  ({made} PNG, 1080x1080: add them as photos to one LinkedIn post)")
        flat_pdf(folder, made)

def flat_pdf(folder, made):
    """An image-only PDF built from the PNGs: no fonts, no transparency groups, nothing a converter can
    choke on. Use this one when a document upload refuses the Chrome PDF. Needs Pillow (pip install pillow)."""
    try:
        from PIL import Image
    except ImportError:
        print("  (pip install pillow to also get the flattened PDF, the safest one for LinkedIn)"); return
    if made < 1: return
    ims = [Image.open(folder / f"{i:02d}.png").convert("RGB") for i in range(1, made + 1)]
    out = folder.parent / f"{folder.name}-flat.pdf"
    ims[0].save(out, save_all=True, append_images=ims[1:], resolution=96, quality=92)
    print(f"{out}  (same {made} pages, flattened to images: the one to upload if LinkedIn refuses the other)")

if __name__ == "__main__":
    main()
