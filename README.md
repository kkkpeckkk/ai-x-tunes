# pr-tunes

How many pull requests do you ship per hour of music?

One Python file, no dependencies. It records what you listen to, pulls your pull requests
from GitHub, and tells you whether music ships code, which hours you ship in, which artists were
playing in the two hours before you opened a PR, and how much you ship in silence.

```
pr-tunes · last 30 days · 41 PRs · 63.4 h of music (1087 tracks)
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

Everything is kept on your disk, in `~/.pr-tunes/plays.jsonl`. No third-party service.

## Three ways to know what you played

Pick one, or all three: they write to the same file and never duplicate a play.

| | **Local** | **Spotify API** | **Spotify export** |
|---|---|---|---|
| What it covers | What the Spotify or Apple Music **desktop app** shows, phone included if the app is open | Your last 50 plays, **every device**, even with the computer off | Your **whole history**, every device |
| From when | Install onwards | Login onwards | Day one of your account |
| Setup | 1 click | 2 minutes, a Spotify developer app | 1 click, then wait for an email |
| Who sees your data | Nobody | Spotify (they have it already) | Nobody |
| Keeps running | Yes, every 30 s | Yes, every 30 min | One-off |

### 1. Local (no account, no key)

```sh
git clone https://github.com/<you>/pr-tunes && cd pr-tunes
python3 pr_tunes.py now        # what the desktop player plays right now
python3 pr_tunes.py install    # record in the background, now and at every login
```

On macOS the first `now` makes the system ask "Terminal wants to control Spotify": click OK, once.
It asks Spotify, then Apple Music, through AppleScript, and never launches them. On Linux it uses
`playerctl` (any MPRIS player). **Phone too**: keep the Spotify desktop app open while you play
on your phone and the app mirrors the phone's track, so the local source records it. Verified on
macOS with an iPhone. The API source below is for when the computer is off or Spotify is closed.

### 2. Spotify API (phone included)

1. Go to <https://developer.spotify.com/dashboard>, *Create app*: any name, redirect URI exactly
   `http://127.0.0.1:8765/callback`, API *Web API*. Copy the **Client ID**. No secret needed.
2. ```sh
   SPOTIFY_CLIENT_ID=<your client id> python3 pr_tunes.py login
   ```
   The browser opens once, you approve, done. Tokens land in `~/.pr-tunes/spotify.json` (mode 600).
3. From now on `watch` (and the job `install` set up) also asks Spotify every 30 minutes for your
   last 50 plays. `python3 pr_tunes.py collect` fetches once by hand. Restart the job if it was
   already running: `python3 pr_tunes.py install` again.

Spotify's API gives only the last 50 plays, which is why it runs every 30 minutes.

### 3. Spotify export (the past)

Spotify > *Account* > *Privacy settings* > *Download your data*, tick **Extended streaming
history**. The ZIP arrives by email within days. Then:

```sh
python3 pr_tunes.py import ~/Downloads/my_spotify_data/
```

Plays shorter than 30 seconds are skipped, duplicates too. `report 365` works right after.

## GitHub

Nothing to do if the [`gh` CLI](https://cli.github.com) is logged in (`gh auth status`).
Otherwise `export GITHUB_TOKEN=<a token, no scopes needed>`. pr-tunes searches
`is:pr author:@me`, so only PRs you opened count. One API call, read-only.

## The numbers

```sh
python3 pr_tunes.py report 30     # terminal
python3 pr_tunes.py json 365      # pr-tunes.json, for the Wrapped
```

## Your Wrapped

`python3 pr_tunes.py json 365`, then hand [WRAPPED.md](WRAPPED.md) to a coding agent. It builds a
single `wrapped.html`: full-screen cards in the style of a year-end recap, your PRs per hour of
music, the day you pushed hardest, the hour you ship in, the artist that shipped the most code.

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
| `json [DAYS]` | Same numbers plus top artists, tracks, repos and the PR list, in `pr-tunes.json`. |

Set `PR_TUNES_HOME` to move the data folder. Delete it to forget everything.

## How it works

- **Scrobble rule** (local): a play is written when the track changes or stops, with the
  seconds you actually listened, if at least 30. Pausing does not end a play.
- **Dedup**: the API skips a play the local source already holds (same song within 10 minutes);
  the export skips timestamps already present.
- **Stats**: by day and by hour in your local timezone. Correlation is Pearson's r across days.
  The shipping soundtrack counts tracks played in the 2 hours before each PR.

## For agents

[AGENTS.md](AGENTS.md) is the step list a coding agent follows to set this up for its user.

## License

MIT.
