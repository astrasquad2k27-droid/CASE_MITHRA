# Test of the Matcher

Tested on 28 December 2026 on main (a063483) with the updated Reader and `AI_MODE=off`.

## What works

| Test | Result |
|---|---|
| Lead level for scores 100, 85, 84, 50, 49 and 0, with and without a shared detail | All 12 follow the table in the plan |
| Meter staff complaint | Medium lead, best cases DEMO-134, DEMO-128 and DEMO-125 with 90 |
| Telugu bike complaint in English letters | Weak lead, 70, same method (lock broken) |
| Matches are in order, highest first | Yes, in all 6 complaints tried |
| Each sample case compared with the other 199 | The closest case had the same method for 199 of 200 |
| A second drone case against the watch list | Alert for the first case, no alert for a phone theft |

## What fails

**1. "New method" cannot appear for a method the app knows.**
Theft type gives 20 points and method gives 35. That is already 55 when both match. All 29 methods are in the sample cases, so any complaint with a known method scores at least 50.

**2. The drone theft does not go on the watch list.**
The app has no word for a drone, so the method stays blank, and `app.py` saves a case only when its method is known. We tried two versions:

- With the area (Madhurawada): Weak lead, 50.
- Without the area: score 45, and the screen says "Need more details".

So the demo step "paste the drone theft and show New method" will not work today.

**Ideas for Lakshitha (not changed here)**
- Save a case on the watch list when the officer says the method is new, even if we have no word for it.
- Or add a "Something else" choice to the method list. That changes `parts/rules.py`, so ask the team first.
