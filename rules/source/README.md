# Rule source

`laws-of-the-game-2026-27-double-pages.pdf` is the original IFAB Laws of the Game 2026/27
(double-page spreads), downloaded from:

https://downloads.theifab.com/downloads/laws-of-the-game-202627-double-pages?l=en

The PDF is git-ignored (23 MB). Re-download with:

```bash
curl -L -o rules/source/laws-of-the-game-2026-27-double-pages.pdf \
  "https://downloads.theifab.com/downloads/laws-of-the-game-202627-double-pages?l=en"
```

The app does **not** read this PDF. It reads the hand-checked Markdown files in `rules/laws/`
(see `TODO.md`).
