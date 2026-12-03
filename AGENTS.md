# pr-tunes for coding agents

You are setting up pr-tunes for your user. It is one Python file, read-only against
Spotify and GitHub, and it needs the human for exactly two things: a Spotify Client ID
and one click in the browser. Do not try to automate those.

## Steps

1. Check prerequisites: `python3 --version` (3.9+) and either `gh auth status` succeeds
   or `GITHUB_TOKEN` is set. If neither, ask the user to run `gh auth login` or export a token.
2. Ask the user for a Spotify **Client ID**. If they do not have one, give them these words:
   "Open https://developer.spotify.com/dashboard, Create app, any name, redirect URI
   `http://127.0.0.1:8765/callback`, API: Web API, Save, then copy the Client ID."
3. Run `SPOTIFY_CLIENT_ID=<id> python3 pr_tunes.py login` and tell the user a browser tab
   will open asking them to approve. Wait for the command to print `connected`.
4. Run `python3 pr_tunes.py collect`. Expect `N new plays`.
5. Run `python3 pr_tunes.py report 30` and show the output to the user as is.
6. Ask whether they want it to keep collecting in the background. If yes, run
   `python3 pr_tunes.py cron`. Tell them how to remove it (the command prints it).
7. Mention the GDPR export (`import`) if they want history older than today.

## Rules

- Never read, print or paste `~/.pr-tunes/spotify.json`. It holds the user's Spotify tokens.
- Never pass the Client ID to anything but the `login` command.
- Do not add dependencies, a virtualenv, Docker or a web server. One file is the point.
- If `report` says "no plays yet", the user has to actually listen to something first,
  or import an export. There is no bug to fix.
