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

## Start on a server without a command line (Render)
Set `SECRET_KEY`, `DATA_KEY`, `MO_DB`, `FIRST_USER` and `FIRST_PASSWORD` (10 characters or more) in the server's environment settings.
The app adds `FIRST_USER` as a supervisor when it starts, but only while there are no users. Never write the password in a file here.

## Where things are
| Menu | What it is for | Old pages that moved here |
|---|---|---|
| Command Centre | What needs work now | |
| All Cases | Saved cases and sample cases, with filters | Records |
| Investigation Workspace | Active cases by stage. One case opens with six tabs | Case result, Matches, Next steps, Missing details |
| Intelligence & Patterns | Case network, crime map, patterns, shared numbers, method map | Groups, Connections, Link graph |
| Evidence Management | Files and physical items, checks and history | |
| Reports & Analytics | Charts, case reports (PDF) and the case register (CSV) | Overview |
| Administration (supervisors) | Users, activity log, AI status, records check, backup, technical details | Activity log, AI status |

The old addresses still work. `Ctrl + K` finds a case or a page. The button at the top changes between the dark and the white theme.

## Who owns what
| Member | Branch | Files | Goal test |
|---|---|---|---|
| 1 Reader | member1-reader | parts/reader.py, templates/complaint.html, templates/base.html, templates/tab_questions.html, static/style.css, data/fresh_complaints.csv | tests/goal_1_reader.py |
| 2 Matcher | member2-matcher | parts/matcher.py, templates/tab_similar.html, app.py | tests/goal_2_matcher.py |
| 3 Grouper | member3-grouper | parts/grouper.py, templates/intelligence.html (Patterns, Method map) | tests/goal_3_grouper.py |
| 4 Linker | member4-linker | parts/linker.py, templates/intelligence.html (Case network, Shared numbers), data/theft_firs.csv | tests/goal_4_linker.py |
| 5 Guide | member5-guide | parts/guide.py, templates/tab_overview.html | tests/goal_5_guide.py |

Added after the five parts, and shared by the team:
- `parts/intake.py`: what the complaint says, what is missing and what does not fit
- `parts/explain.py`: explanations for and against, and what to check next
- `parts/connect.py`: exact, partial and similar connections between cases
- `parts/ai.py`: one place for Ollama and Groq, shown on the AI status page
- `static/graph.js`: draws the graphs
- `parts/fir.py`: reads a long, formal complaint. What is not said stays "Not stated"
- `parts/questions.py`: questions that fit this complaint, and why each one is asked
- `parts/workflow.py`: the stage of a case, pending work, the next step and why a case needs attention
- `parts/leads.py`: things to follow up, each with an officer, a due date and a result. Every change is a history line
- `templates/case.html` and `templates/tab_*.html`: one case with its six tabs
- `static/scene.js`: the 3D case network and crime map, with a 2D view
- `tests/scenarios.json` and `run_scenarios.py`: test complaints and their expected results

`parts/rules.py`, `parts/security.py` and `manage.py` are shared. Ask the team before changing them.

## Tests
- `python -m pytest` must always pass before a merge.
- `python -m pytest tests/goal_1_reader.py` fails now. It passes when Member 1's part works. Use your own number.
- `python run_scenarios.py` runs every test complaint through the real pages in a temporary database and writes `docs/scenario_report.md`.

## Rules
- Never upload `.env`, the database or backups. `.gitignore` already blocks them.
- This is a student demo. Do not put real police data in it.
- The app runs offline on one computer. `AI_MODE=groq` is only for made-up cases.
- AI is optional. It helps read a complaint and writes a short summary. The app checks the summary for added numbers, names, areas and places, and the officer must still check it. Try it with `python manage.py aitest`.
- Use only made-up names and numbers.
