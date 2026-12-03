# Build the Wrapped

A guide for a coding agent (or a human with an hour) to turn `ai-x-tunes.json` into
`wrapped.html`: a single self-contained page of full-screen cards in the style of a
year-end music recap, about the user's pull requests and the music behind them.

Input: `python3 tunes.py json 365` (or 90, or 30) writes `ai-x-tunes.json` next to the script.
Output: one `wrapped.html` file. No build step, no framework, no external requests. Open it
in a browser, done.

## The data

```jsonc
{
  "period_days": 365, "since": "2025-12-03", "generated": "2026-12-03T18:40",
  "plays": 9120, "music_hours": 532.0, "prs": 418,
  "prs_per_music_hour": 0.79,
  "correlation": 0.41, "verdict": "music ships code",        // or null when too few days
  "prs_per_day_with_music": 1.6, "prs_per_day_without_music": 0.7,
  "prs_in_silence": 38,
  "best_day":    {"date": "2026-06-12", "prs": 9, "music_hours": 4.5},   // most PRs
  "loudest_day": {"date": "2026-03-02", "prs": 2, "music_hours": 7.1},   // most music
  "days":  [{"date": "2026-01-05", "music_hours": 2.1, "prs": 3}, ...],  // every active day
  "hours": [{"hour": 0, "music_hours": 1.2, "prs": 0}, ... 24 rows],
  "top_artists":      [{"artist": "Nils Frahm", "plays": 412}, ...],    // 10
  "top_tracks":       [{"track": "Artist – Title", "plays": 61}, ...],  // 10
  "shipping_artists": [{"artist": "Daft Punk", "plays_before_prs": 77}, ...],  // in the 2 h before a PR
  "shipping_tracks":  [{"track": "Artist – Title", "plays_before_prs": 19}, ...],
  "repos":    [{"repo": "org/name", "prs": 120}, ...],
  "prs_list": [{"at": "...", "title": "...", "url": "...", "repo": "..."}, ...]
}
```

Everything is in the user's local timezone. `music_hours` is real listening time.

## The cards, in order

Each card is one full viewport (`100svh`), one idea, one big number. Scroll or arrow keys
move to the next. Build these, skip any whose data is missing or null:

1. **Cover**. "Your year in pull requests", the period (`since` to `generated`), a "scroll" hint.
2. **The headline**. `prs` PRs, `music_hours` hours of music. Below, huge: `prs_per_music_hour`
   "PRs per hour of music".
3. **The verdict**. `verdict` as the title, `correlation` as "r = +0.41" underneath, one line
   of plain explanation: "on days with more music you opened more PRs" (positive), "your best
   days were quiet ones" (negative) or "no relation, you just like both" (near zero).
4. **With and without**. Two numbers side by side: `prs_per_day_with_music` vs
   `prs_per_day_without_music`. Caption: "PRs per day". Add `prs_in_silence` as a footnote:
   "N PRs shipped in silence".
5. **The day you pushed hardest**. `best_day.date` written out ("Thursday 12 June"), `prs` PRs,
   `music_hours` hours of music that day. If `prs_list` has titles for that date, list up to five.
6. **The loudest day**. `loudest_day`, same layout, inverted colors.
7. **Your hours**. A horizontal bar chart from `hours`: 24 rows, two bars per row (music, PRs),
   each series normalized to its own max. Title: the hour with the most PRs, written as
   "You ship at 18:00". Label only 00, 06, 12, 18.
8. **The year**. A small-multiples strip or a calendar heatmap from `days`: one cell per day,
   fill by `prs`, a dot or ring when `music_hours > 0`. A year fits on one row of 52 weeks × 7.
9. **Shipping soundtrack**. Top 5 `shipping_artists` as a numbered list, 1 huge, 2 to 5 smaller.
   Subtitle: "playing in the two hours before you opened a PR".
10. **The shipping track**. `shipping_tracks[0]` alone on the card. "The song that shipped the most code."
11. **Where it went**. `repos` top 5 as a numbered list with PR counts.
12. **Top artists overall**. `top_artists` top 5, so the user sees the difference from card 9.
13. **Share card**. A square 1080×1080 block that repeats cards 2, 3 and 9 in one frame, with
    "ai-x-tunes" small at the bottom. Add a button that draws it to a `<canvas>` and downloads a PNG,
    all in page JavaScript, no library.

## Look

- Dark background, one bright accent per card, rotating through four or five accents
  (for example a lime, a hot pink, an electric blue, an orange, a violet). High contrast text.
- Type does the work: numbers at 20 to 30 vw, labels small and uppercase with letter spacing.
  System font stack is fine (`system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`).
- Charts are the same ink as the text. Two series means two tones of the card's accent, not two
  colors. No gridlines, no legends boxes, no 3D, no animation that blocks reading.
- Say once, small, that music is what played on this computer: phone listening is not counted.
- Works on a phone: cards stack, the share card scales down with `aspect-ratio: 1`.
- Respect `prefers-reduced-motion`: no scroll snapping animation if set.

## Code shape

- One `<script>` at the bottom with the JSON inlined as `const DATA = {...}` so the file is
  portable. Read `ai-x-tunes.json` at build time and paste it in. Do not `fetch()` it: `file://`
  pages cannot.
- Render cards from DATA with small functions, one per card, each returning an HTML string.
  Skip a card when its data is null or empty.
- Charts as inline SVG built in JavaScript. Bars are `<rect>`, the heatmap is `<rect>` per day.
- Zero external requests. The page must work offline, from a USB stick, in 2030.

## Do not

- Do not invent numbers. If a field is missing, drop the card.
- Do not add the user's Last.fm username or GitHub login to the page unless they ask.
- Do not add tracking, fonts from a CDN, or a framework.
- Do not use the word "wrapped" in the page title. That word belongs to someone else.
  "Your year in pull requests" is fine.

## Done when

`open wrapped.html` shows card 1, arrow keys walk all cards, the PNG downloads, and the file
is under 200 KB.
