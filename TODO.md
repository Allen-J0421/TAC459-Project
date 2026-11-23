# TODO (deferred data work)

Raw sources are in place. Laws 11, 12, 14 are converted; MV-Foul is not downloaded yet.

- [x] **Laws → Markdown.** Laws 11, 12, 14 extracted from the PDF into `rules/laws/*.md` with
      `rules/tools/extract_law.py` (word-level check: every source word present). The Law 14 summary
      table was transcribed by hand.
- [ ] **Hand-check Law 12** (`rules/laws/law-12-fouls-and-misconduct.md`) against the PDF
      (pp. 115–129), especially list nesting and the order of sections in 12.4.
- [ ] *(Optional)* Add more Laws (e.g. Law 13 Free Kicks: `extract_law.py PDF 65 66 13 "Free Kicks"`,
      then add `L13` to `RULE_IDS`).
- [ ] **MV-Foul download.** Sign the SoccerNet NDA, set `SOCCERNET_PASSWORD`, download the
      **test** split into `data/mvfoul/` (see `data/mvfoul/README.md`), inspect `annotations.json`.
- [ ] **MV-Foul import.** Write `backend/scripts/import_mvfoul.py`: import a curated, labelled subset
      (~30 actions balanced by severity) as `source='mvfoul'` cases with all view paths and the
      expert label (`cases.expert_label`), then pre-run the pipeline so trainees never wait.
      This turns on the "Expert" column in training feedback and multi-view analysis.
- [ ] **Deploy to Railway** (see README → Deploy) and test on a phone via the QR code.
- [ ] **NDA check** before serving MV-Foul clips on the public site; if not allowed, public build
      uses uploaded clips only.
