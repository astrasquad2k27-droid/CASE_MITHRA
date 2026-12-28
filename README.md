# MO Matcher
Finds theft cases with a similar method. All data is made up.

## Start (Windows Command Prompt)
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python manage.py setup
python manage.py adduser yourname supervisor
python app.py
```
Open http://127.0.0.1:5000

## Who owns what
| Member | Branch | Files | Goal test |
|---|---|---|---|
| 1 Reader | member1-reader | parts/reader.py, templates/complaint.html, templates/base.html, static/style.css, data/fresh_complaints.csv | tests/goal_1_reader.py |
| 2 Matcher | member2-matcher | parts/matcher.py, templates/matches.html, app.py | tests/goal_2_matcher.py |
| 3 Grouper | member3-grouper | parts/grouper.py, templates/groups.html | tests/goal_3_grouper.py |
| 4 Linker | member4-linker | parts/linker.py, templates/links.html, data/theft_firs.csv | tests/goal_4_linker.py |
| 5 Guide | member5-guide | parts/guide.py, templates/steps.html | tests/goal_5_guide.py |

`parts/rules.py`, `parts/security.py` and `manage.py` are shared. Ask the team before changing them.

## Tests
- `python -m pytest` must always pass before a merge.
- `python -m pytest tests/goal_1_reader.py` fails now. It passes when Member 1's part works. Use your own number.

## Rules
- Never upload `.env`, the database or backups. `.gitignore` already blocks them.
- This is a student demo. Do not put real police data in it.
- The app runs offline on one computer. `AI_MODE=groq` is only for made-up cases.
- AI is optional. It helps read a complaint and writes a short summary. The app checks the summary for added numbers, names, areas and places, and the officer must still check it. Try it with `python manage.py aitest`.
- Use only made-up names and numbers.
