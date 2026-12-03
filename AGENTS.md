# pr-tunes for coding agents

You are setting up pr-tunes for your user. One Python file, a local scrobbler for the Spotify
or Apple Music desktop app, read-only against GitHub. No accounts, no keys. The only thing you
cannot do is click the macOS permission popup: the user does that.

## Steps

1. Check `python3 --version` (3.9+) and that `gh auth status` succeeds or `GITHUB_TOKEN` is set.
   If neither, ask the user to run `gh auth login`.
2. Ask the user to open Spotify (or Apple Music) and play something.
3. Run `python3 pr_tunes.py now`. On macOS the first run triggers a system popup "Terminal wants
   to control Spotify": tell the user to click OK, then run `now` again. It must print the track.
   If it prints the Automation error, the user clicked Don't Allow: send them to
   System Settings > Privacy & Security > Automation and run `now` again.
4. Run `python3 pr_tunes.py install`. It starts recording now and at every login.
5. Explain that `report` needs data: come back after a few days of music and PRs, or run
   `python3 pr_tunes.py import <folder>` on a Spotify export if they have one.
6. When there is data: `python3 pr_tunes.py report 30` and show the output as printed.
7. Offer the Wrapped: `python3 pr_tunes.py json 90`, then follow [WRAPPED.md](WRAPPED.md) and open
   the resulting `wrapped.html` for them.

## Rules

- Never launch Spotify or Music yourself. The script checks they run and never opens them.
- Do not add dependencies, a virtualenv, Docker or a server. One file is the point.
- Do not read `~/.pr-tunes/plays.jsonl` aloud or post the user's numbers anywhere. They decide.
- On Linux, `playerctl` must be installed for `now` and `watch` to see the player.
