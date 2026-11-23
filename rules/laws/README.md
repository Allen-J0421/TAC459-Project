# Laws as Markdown (grounding for RefAI)

The backend loads every `*.md` file in this folder (except `README.md` and files starting with `_`)
and passes the Laws listed in `RULE_IDS` to Gemini. The model may only cite IDs that exist here
(citation guard). Until files exist, the app runs **ungrounded** and the UI says so.

## File format

One file per Law, e.g. `law-12-fouls-and-misconduct.md`:

```markdown
---
id: L12
title: Fouls and Misconduct
---

Optional intro text for the Law.

## L12.1 Direct free kick

A direct free kick is awarded if a player commits any of the following offences against an
opponent in a manner considered by the referee to be careless, reckless or using excessive force: ...

## L12.2 Indirect free kick

...
```

- Front-matter `id` must look like `L<number>`; `title` is the Law name.
- Each section is a `## ` heading that **starts with its section ID** (`L12.1`, `L12.3`, ...),
  followed by an optional dash and a title. Sub-headings (`###`) stay inside their section.
- Copy the text verbatim from `rules/source/` so citations stay faithful.
