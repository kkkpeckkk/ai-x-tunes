# ai-x-tunes

What does music do to a day of work with AI agents? How many pull requests do you ship per hour of music?

One Python file, no dependencies. It records what you listen to, pulls your pull requests
from GitHub, and tells you whether music ships code, which hours you ship in, which artists were
playing in the two hours before you opened a PR, and how much you ship in silence.

```
ai-x-tunes · last 30 days · 41 PRs · 63.4 h of music (1087 tracks)
=> 0.65 PRs per hour of music

day          music  PRs  music | PRs
2026-11-04    3.2h    4  ##############       | ########
2026-11-05    0.0h    1                       | ##
...
correlation music/PRs across days: r = +0.41  (music ships code)

your shipping soundtrack (playing in the 2 h before a PR):
   17  Nils Frahm
   11  Daft Punk
```

Everything is kept on your disk, in `~/.ai-x-tunes/plays.jsonl`. No third-party service.

## Setup (2 minutes)

Open the Spotify desktop app on your computer. Play something, from the computer or from your
phone: with the app open, it mirrors whatever your account is playing anywhere. Then:

```sh
git clone https://github.com/kkkpeckkk/ai-x-tunes && cd ai-x-tunes
python3 tunes.py now        # prints the track that is playing
python3 tunes.py install    # record in the background, now and at every login
```

On macOS the first `now` makes the system ask "Terminal wants to control Spotify": click
**Allow**, once. If no popup appears and you get an Automation error, open System Settings >
Privacy & Security > Automation and switch Spotify on under Terminal (or your editor).

That is the whole setup. Keep Spotify open while you work, listen, ship. After a few days:

```sh
python3 tunes.py report 30
```

How it records: every 30 seconds it asks the player what is playing, through AppleScript on
macOS (Spotify, then Apple Music; it never launches them) or `playerctl` on Linux. A play is
written when the track changes or stops, with the seconds you actually listened, if at least 30.
No account, no key, nothing sent anywhere.

## Other sources

Two more ways to get plays into the same file, for the cases the local source misses.
They never duplicate a play.

| | **Local** (default) | **Spotify API** | **Spotify export** |
|---|---|---|---|
| What it covers | Whatever the open Spotify desktop app shows, phone included | Your last 50 plays, every device, even with the computer off | Your whole history, every device |
| From when | Install onwards | Login onwards | Day one of your account |
| Setup | 1 click | 2 minutes, a Spotify developer app | 1 click, then an email |
| Who sees your data | Nobody | Spotify (they have it already) | Nobody |

### Spotify API (computer off, Spotify closed)

1. Go to <https://developer.spotify.com/dashboard>, *Create app*: any name, redirect URI exactly
   `http://127.0.0.1:8765/callback`, API *Web API*. Copy the **Client ID**. No secret needed.
2. ```sh
   SPOTIFY_CLIENT_ID=<your client id> python3 tunes.py login
   ```
   The browser opens once, you approve, done. Tokens land in `~/.ai-x-tunes/spotify.json` (mode 600).
3. Run `python3 tunes.py install` again. From now on the background job also asks Spotify
   every 30 minutes for your last 50 plays. `python3 tunes.py collect` fetches once by hand.

### Spotify export (the past)

Spotify > *Account* > *Privacy settings* > *Download your data*, tick **Extended streaming
history**. The ZIP arrives by email within days. Then:

```sh
python3 tunes.py import ~/Downloads/my_spotify_data/
```

Plays shorter than 30 seconds are skipped, duplicates too. `report 365` works right after.

## GitHub

Nothing to do if the [`gh` CLI](https://cli.github.com) is logged in (`gh auth status`).
Otherwise `export GITHUB_TOKEN=<a token, no scopes needed>`. ai-x-tunes searches
`is:pr author:@me`, so only PRs you opened count. One API call, read-only.

## The numbers

```sh
python3 tunes.py report 30     # terminal
python3 tunes.py json 365      # ai-x-tunes.json, for the Wrapped
```

## Your Wrapped

`python3 tunes.py json 365`, then hand [WRAPPED.md](WRAPPED.md) to a coding agent. It builds a
single `wrapped.html`: full-screen cards in the style of a year-end recap, your PRs per hour of
music, the day you pushed hardest, the hour you ship in, the artist that shipped the most code.

## Daily mood (the carousel)

```sh
python3 daily.py            # today, or: python3 daily.py 2026-12-03
```

Ten square slides about one day, every number read **with music vs in silence**, per active hour:
PRs per hour, agents run in parallel, how kind you were to them, tokens burned at API list
price, the track that was playing before your pull requests, your mood of the day. It opens as a
deck (arrow keys) with a **Download PDF (carousel)** button: ten 1080×1080 pages, the format
LinkedIn documents want. With Chrome installed the PDF is also written next to the HTML.

Where the extra numbers come from, all local and read-only:

| Slide | Source |
|---|---|
| Music, soundtrack, mood | `~/.ai-x-tunes/plays.jsonl` |
| Pull requests | `gh api`, PRs you opened or merged that day |
| Agents in parallel, kindness, tokens | your Claude Code transcripts in `~/.claude/projects` (sessions, the messages you typed, `usage` per reply priced at Anthropic list prices; nothing is billed, it is what the day would have cost on the API). Without them these slides are skipped. |

Kindness counts kind and rude words (English and Italian) in the messages you typed, weighted,
as a share. Costs are shown in EUR by default (`AI_X_TUNES_CURRENCY=USD` to change; the rate
comes from frankfurter.dev, USD if offline). Only Claude Code transcripts are read today;
a PR adding Codex, Cursor or OpenCode logs is welcome.

## Commands

| Command | What it does |
|---|---|
| `now` | Print what the desktop player reports. Run once to grant the macOS permission. |
| `watch` | Record in the foreground: player every 30 s, Spotify API every 30 min if connected. |
| `install` | Run `watch` in the background and at login (launchd on macOS, systemd user unit on Linux). |
| `uninstall` | Stop and remove the background job. Your data stays. |
| `login` | Connect the Spotify API (PKCE, no client secret). Needs `SPOTIFY_CLIENT_ID`. |
| `collect` | Fetch your last 50 plays from the Spotify API once. |
| `import DIR\|FILE` | Load a Spotify "Extended streaming history" export. |
| `report [DAYS]` | PRs vs music for the last DAYS days (default 30). |
| `json [DAYS]` | Same numbers plus top artists, tracks, repos and the PR list, in `ai-x-tunes.json`. |
| `daily.py [DATE]` | The daily mood deck: music vs silence across PRs, agents, kindness and tokens, as a carousel PDF. |

Set `AI_X_TUNES_HOME` to move the data folder. Delete it to forget everything.

## How it works

- **Dedup**: the API skips a play the local source already holds (same song within 10 minutes);
  the export skips timestamps already present.
- **Stats**: by day and by hour in your local timezone. Correlation is Pearson's r across days.
  The shipping soundtrack counts tracks played in the 2 hours before each PR.

## For agents

[AGENTS.md](AGENTS.md) is the step list a coding agent follows to set this up for its user.

## License

MIT.
