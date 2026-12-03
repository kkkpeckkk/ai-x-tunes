# pr-tunes for coding agents

You are setting up pr-tunes for your user. One Python file, read-only against Last.fm and
GitHub. The human has to do two things you cannot: connect their music player to Last.fm
and get an API key. Ask for them, do not try to automate them.

## Steps

1. Check `python3 --version` (3.9+) and that `gh auth status` succeeds or `GITHUB_TOKEN` is set.
   If neither, ask the user to run `gh auth login`.
2. Ask the user for their **Last.fm username** and **API key**. If they have neither, say:
   "Create an account at last.fm/join, connect Spotify (or your player) at
   last.fm/settings/applications, then get a free key at last.fm/api/account/create.
   I only need the API key, not the secret."
3. Run `LASTFM_USER=<user> LASTFM_KEY=<key> python3 pr_tunes.py report 30` and show the
   output to the user exactly as printed.
4. If the output says Last.fm returned no scrobbles, the user connected Last.fm just now and
   has not played anything yet. Tell them so. There is nothing to fix.
5. Offer the Wrapped: run `python3 pr_tunes.py json 90`, then follow [WRAPPED.md](WRAPPED.md)
   to build `wrapped.html` and open it for them.

## Rules

- Never put the API key in a file inside the repository. Environment variables only.
- Do not add dependencies, a virtualenv, Docker or a server. One file is the point.
- Do not post the user's numbers anywhere. They decide what to share.
