# pr-tunes

How many pull requests do you ship per hour of Spotify?

One Python file, no dependencies, two minutes to set up. It collects what you play on
Spotify, pulls your pull requests from GitHub, and prints the correlation, your most
productive hours, the artists that were playing in the two hours before you shipped,
and whether you code better in silence.

```
pr-tunes · last 30 days · 41 PRs · 63.4 h of Spotify
=> 0.65 PRs per hour of music

day          music  PRs  music / PRs
2026-11-04    3.2h    4  ##############       | ########
2026-11-05    0.0h    1                       | ##
...
correlation music/PRs across days: r = +0.41  (music ships code)

your shipping soundtrack (playing in the 2 h before a PR):
   17  Nils Frahm
   11  Daft Punk
```

Read-only everywhere: it never writes to Spotify or GitHub. Data stays in `~/.pr-tunes/`.

## Setup (2 minutes)

1. **Spotify app** (one time). Go to <https://developer.spotify.com/dashboard>, *Create app*,
   any name, redirect URI exactly `http://127.0.0.1:8765/callback`, API: *Web API*. Copy the
   **Client ID**.

2. **Connect**:
   ```sh
   git clone https://github.com/<you>/pr-tunes && cd pr-tunes
   SPOTIFY_CLIENT_ID=<your client id> python3 pr_tunes.py login
   ```
   The browser opens once, you approve, done. Tokens go to `~/.pr-tunes/spotify.json` (mode 600).

3. **GitHub**: nothing to do if the [`gh` CLI](https://cli.github.com) is logged in
   (`gh auth status`). Otherwise `export GITHUB_TOKEN=<a token with no scopes>`.

4. **Collect, then report**:
   ```sh
   python3 pr_tunes.py collect        # saves your recent plays
   python3 pr_tunes.py report 30      # PRs vs music, last 30 days
   ```

## Keep it running

Spotify's API only returns your **last 50 plays**. To build a history, collect every 30 minutes:

```sh
python3 pr_tunes.py cron
```

On macOS this installs a launchd job, on Linux a crontab line. Works on a laptop, a
server, a Raspberry Pi: anything with Python 3 and network. The command prints how to remove it.

## Want the full history today?

Spotify > *Account* > *Privacy settings* > *Download your data* > tick **Extended streaming
history**. The ZIP arrives by email (up to 30 days, usually less). Then:

```sh
python3 pr_tunes.py import ~/Downloads/my_spotify_data/
```

Plays shorter than 30 seconds are skipped. From there `report 365` works.

## Commands

| Command | What it does |
|---|---|
| `login` | Connect Spotify (PKCE, no client secret). |
| `collect` | Append new plays to `~/.pr-tunes/plays.jsonl`. Idempotent. |
| `import DIR\|FILE` | Load a Spotify GDPR export into the same file. |
| `report [DAYS]` | PRs vs music for the last DAYS days (default 30). |
| `cron` | Run `collect` every 30 min via launchd (macOS) or crontab (Linux). |

Set `PR_TUNES_HOME` to move the data folder.

## How it reads your data

- Plays: `GET /v1/me/player/recently-played` (scope `user-read-recently-played`), or the GDPR export.
- PRs: `GET /search/issues?q=is:pr author:@me created:>=DATE`, through `gh api` or `GITHUB_TOKEN`.
- Everything is bucketed by day and hour in your local timezone. The correlation is Pearson's r
  across days. The "shipping soundtrack" counts artists played in the 2 hours before each PR.

Nothing leaves your machine except those two API calls.

## For agents

See [AGENTS.md](AGENTS.md): a step list a coding agent can follow to install and run this
for its user, including what to ask the human for.

## License

MIT.
