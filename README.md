# pr-tunes

How many pull requests do you ship per hour of music?

One Python file, no dependencies, two minutes to set up. It reads your scrobbles from
Last.fm and your pull requests from GitHub, then tells you whether music ships code, which
hours you ship in, which artists were playing in the two hours before you opened a PR, and
how much you ship in silence.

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

Read-only everywhere. Two GET calls, nothing stored, nothing sent anywhere else.

## Setup (2 minutes)

1. **Last.fm account** at <https://www.last.fm/join> if you do not have one. Then connect
   your player at <https://www.last.fm/settings/applications>: Spotify, Apple Music, YouTube
   Music, most desktop players. From now on every track you play is recorded, forever.
2. **API key**: fill the form at <https://www.last.fm/api/account/create> (any name, no
   callback URL). Copy the *API key*. You do not need the secret.
3. **GitHub**: nothing to do if the [`gh` CLI](https://cli.github.com) is logged in
   (`gh auth status`). Otherwise `export GITHUB_TOKEN=<a token, no scopes needed>`.
4. **Run**:
   ```sh
   git clone https://github.com/<you>/pr-tunes && cd pr-tunes
   export LASTFM_USER=<your last.fm username> LASTFM_KEY=<your api key>
   python3 pr_tunes.py report 30
   ```

That is all. No login flow, no background job, no files on disk.

## Commands

| Command | What it does |
|---|---|
| `report [DAYS]` | PRs vs music for the last DAYS days (default 30), in the terminal. |
| `json [DAYS]` | Same numbers plus top artists, tracks, repos and the PR list, written to `pr-tunes.json`. Feed it to [WRAPPED.md](WRAPPED.md). |

## Your Wrapped

`python3 pr_tunes.py json 365` then hand [WRAPPED.md](WRAPPED.md) to a coding agent. It builds a
single `wrapped.html`, full-screen cards in the style of a year-end recap: your PRs per hour of
music, the day you pushed hardest, the hour you ship in, the artist that shipped the most code.

## History before today

Last.fm starts recording when you connect it. If you want your past as well, Spotify's
*Download your data* export (Extended streaming history) can be imported into Last.fm
with community tools such as [lastfm-scrobbler-import](https://github.com/search?q=spotify+lastfm+import).
pr-tunes itself does not touch Spotify.

## How it reads your data

- Scrobbles: `user.getRecentTracks` on the Last.fm API, 200 per page, from DAYS ago.
  Last.fm has no play length, so a scrobble counts as 3.5 minutes (`TRACK_MIN`).
- PRs: GitHub search `is:pr author:@me created:>=DATE`, through `gh api` or `GITHUB_TOKEN`.
- Everything is bucketed by day and by hour in your local timezone. The correlation is Pearson's
  r across days. The shipping soundtrack counts tracks played in the 2 hours before each PR.

## For agents

[AGENTS.md](AGENTS.md) is the step list a coding agent follows to set this up for its user.

## License

MIT.
