# pr-tunes

How many pull requests do you ship per hour of music?

One Python file, no dependencies, no accounts, no API keys. It is a **local scrobbler**: every
30 seconds it asks the Spotify (or Apple Music) desktop app what is playing and keeps the list
on your disk. Then it pulls your pull requests from GitHub and tells you whether music ships
code, which hours you ship in, which artists were playing in the two hours before you opened a
PR, and how much you ship in silence.

Nothing leaves your machine except one GitHub call to list your own PRs.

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

## Setup (2 minutes)

```sh
git clone https://github.com/<you>/pr-tunes && cd pr-tunes
python3 pr_tunes.py now        # what is playing right now
python3 pr_tunes.py install    # record in the background, from now on and at every login
```

On macOS the first `now` makes the system ask "Terminal wants to control Spotify": click OK,
once. GitHub needs nothing if the [`gh` CLI](https://cli.github.com) is logged in
(`gh auth status`); otherwise `export GITHUB_TOKEN=<a token, no scopes needed>`.

Then listen to music and ship. When you want the numbers:

```sh
python3 pr_tunes.py report 30
```

## Commands

| Command | What it does |
|---|---|
| `now` | Print what the player reports. Use it once to grant the macOS permission. |
| `watch` | Record plays in the foreground until Ctrl-C. |
| `install` | Run `watch` in the background and at login (launchd on macOS, systemd user unit on Linux). |
| `uninstall` | Stop and remove the background job. Your data stays. |
| `report [DAYS]` | PRs vs music for the last DAYS days (default 30). |
| `json [DAYS]` | Same numbers plus top artists, tracks, repos and the PR list, in `pr-tunes.json`. Feed it to [WRAPPED.md](WRAPPED.md). |
| `import DIR\|FILE` | Load a Spotify "Extended streaming history" export, for the months before you installed this. |

Data lives in `~/.pr-tunes/plays.jsonl`, one line per play: when, track, artist, how many
milliseconds you listened, which player. Set `PR_TUNES_HOME` to move it. Delete the file to forget.

## Your Wrapped

`python3 pr_tunes.py json 365`, then hand [WRAPPED.md](WRAPPED.md) to a coding agent. It builds a
single `wrapped.html`: full-screen cards in the style of a year-end recap, your PRs per hour of
music, the day you pushed hardest, the hour you ship in, the artist that shipped the most code.

## History before today

Recording starts when you install. For the past, ask Spotify for your data (*Account* >
*Privacy settings* > *Download your data*, tick **Extended streaming history**; the ZIP arrives by
email within a few days) and run `python3 pr_tunes.py import ~/Downloads/my_spotify_data/`.
Plays shorter than 30 seconds are skipped, duplicates too.

## How it works

- **Players**: on macOS, AppleScript (`osascript`) asks Spotify, then Apple Music, for track,
  artist, duration and position. It checks the app is running first and never launches it.
  On Linux, any MPRIS player through `playerctl`.
- **Scrobble rule**: a play is written when the track changes or stops, with the seconds you
  actually listened, if at least 30. Pausing does not end a play; skipping after 20 s drops it.
- **PRs**: GitHub search `is:pr author:@me created:>=DATE`, through `gh api` or `GITHUB_TOKEN`.
- **Stats**: by day and by hour in your local timezone. Correlation is Pearson's r across days.
  The shipping soundtrack counts tracks played in the 2 hours before each PR.

What it misses: music on your phone, the Spotify web player, and anything playing while the
Mac sleeps. For "music while coding" that is the right scope.

## For agents

[AGENTS.md](AGENTS.md) is the step list a coding agent follows to set this up for its user.

## License

MIT.
