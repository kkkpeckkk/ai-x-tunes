# ai-x-tunes for coding agents

You are setting up ai-x-tunes for your user. One Python file, read-only against GitHub. The
default path needs no account and no key: the Spotify desktop app open, the script watching it.
Only offer the other two sources (Spotify API, Spotify export) when the user asks for plays with
the computer off or for their past.

## Always

1. Check `python3 --version` (3.9+) and that `gh auth status` succeeds or `GITHUB_TOKEN` is set.
   If neither, ask the user to run `gh auth login`.

## Default: Local source

2. Ask the user to open the Spotify desktop app (or Apple Music) and play something, from the
   computer or from their phone: with the app open it mirrors the phone too.
3. Run `python3 tunes.py now`. On macOS the first run triggers a system popup "Terminal wants
   to control Spotify": tell the user to click OK, then run `now` again. It must print the track.
   If it prints the Automation error, the user clicked Don't Allow: send them to
   System Settings > Privacy & Security > Automation and run `now` again.
4. Run `python3 tunes.py install`. Recording starts now and at every login.

## If asked: plays with the computer off (Spotify API source)

5. Ask the user for a Spotify **Client ID**. If they have none, say: "Open
   https://developer.spotify.com/dashboard, Create app, any name, redirect URI
   `http://127.0.0.1:8765/callback`, API: Web API, Save, copy the Client ID. I do not need the secret."
6. Run `SPOTIFY_CLIENT_ID=<id> python3 tunes.py login`. Tell the user a browser tab opens asking
   them to approve. Wait for `connected`.
7. Run `python3 tunes.py collect` once (expect `N new plays`), then `python3 tunes.py install`
   so the background job fetches every 30 minutes (run it even if step 4 already did: it restarts
   the job with the API enabled).

## If asked: history before today (export)

8. Tell the user: Spotify > Account > Privacy settings > Download your data > tick Extended
   streaming history. When the ZIP arrives (days), unzip it and run
   `python3 tunes.py import <folder>`.

## Then

9. `python3 tunes.py report 30` and show the output exactly as printed. If it says no plays
   yet, the user has to listen first (or wait for the export). There is no bug to fix.
10. Offer the Wrapped: `python3 tunes.py json 90`, then follow [WRAPPED.md](WRAPPED.md) and open
    the resulting `wrapped.html` for them.
11. Offer the daily mood: `python3 daily.py` at the end of a working day. Open the HTML it names
    (or the PDF next to it) and tell the user the headline: PRs per hour with music vs in silence.
    It reads their Claude Code transcripts locally; say so, and that nothing is sent anywhere.

## Rules

- Never launch Spotify or Music yourself. The script checks they run and never opens them.
- Never read, print or paste `~/.ai-x-tunes/spotify.json`. It holds the user's Spotify tokens.
- Pass the Client ID only to the `login` command, never into a file in the repository.
- Do not add dependencies, a virtualenv, Docker or a server. One file is the point.
- Do not post the user's numbers anywhere. They decide what to share. The carousel PDF is theirs to upload.
