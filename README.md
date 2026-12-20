<div align="center">

# Every home's calendar

*What's on across the homes drasticstatic looks after, in one view: each gathering marked with its home, each
linking straight to that home's own calendar.*

[![Calendar](https://img.shields.io/badge/Calendar-every_home-800020?style=for-the-badge)](https://drasticstatic.github.io/calendar/)
![Changed](https://img.shields.io/badge/Changed-2026--12--20-5c1a2b?style=flat-square)
![Needs](https://img.shields.io/badge/Needs-Python_3.11+_only-1a1a2e?style=flat-square)

**You are here:** drasticstatic › `calendar` · public · live at <https://drasticstatic.github.io/calendar/>

</div>

## TL;DR

1. **One page for every home's gatherings.** ORG, PIR®, Entheo Community and Psanctuary today; each home joins when
   its own calendar opens. Each home has its own tab, there is a search field at the top ("Find a gathering": every
   word typed must be in a gathering's title, description, place or home), and the list or the month shows times in
   your own zone.
   **Psanctuary's tab** shows Psanctuary's own calendar (nothing published there yet) and the gatherings other homes
   list for Psanctuary, such as the Sunday service on ORG's calendar, still marked with the home that lists them
   (`also_when_titled` in `homes.toml`). Psanctuary Church's own calendar is not gathered here yet.
2. **Each home keeps its own calendar.** This page only gathers their published `feeds/events.json`; every
   gathering links to its home's page, and every card to the home's calendar, where "Add this calendar to yours"
   starts with Google Calendar.
3. **Read at build time, never in the page.** `publish.yml` builds every morning, on every push and by hand, so the
   page asks no other address for anything.
4. **When a home cannot be read,** the build uses the last copy kept in `feeds/<home>/events.json` and the home's
   card says so ("as of" that day); with no copy at all, the card says it could not be read today, and the rest of
   the page still builds. `python3 -I tools/combine.py refresh` keeps fresh copies (only what the page shows).

## What is in it

| Path | What |
| --- | --- |
| `homes.toml` | the homes, each with its calendar's address, one line for its card and, if it wants them, the words that file other homes' gatherings under its tab too (`also_when_titled`) |
| `tools/combine.py` | `build` (the page, into `dist/`) and `refresh` (the kept copies) |
| `feeds/<home>/events.json` | the last copy of each home's feed, used when the home cannot be read |
| `tools/calgen.py`, `tools/page.py`, `tools/web/` | the calendar template's own generator pieces, stylesheet and script |
| `tests/` | `python3 -I -m unittest discover -s tests -v`, and `tests/check_built.py dist` |

## Add a home

When a home's calendar is live at `https://<home>.github.io/calendar/`, add a `[[home]]` to `homes.toml`, run
`python3 -I tools/combine.py refresh`, build, and commit. The calendar template is
[`drasticstatic/calendar-template`](https://github.com/drasticstatic/calendar-template).

## Suggest a change

Open an issue or a pull request here.
