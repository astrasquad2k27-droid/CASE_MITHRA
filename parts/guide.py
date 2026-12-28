"""MEMBER 5: GUIDE. Tells the officer what to do next and makes the one-page report.

next_steps()   a written decision tree: first the lead level, then the kind of theft
make_report()  the same facts on one PDF page, with private numbers hidden
"""
import re
from datetime import datetime

from fpdf import FPDF

from parts import fir, linker, matcher, messy, reader, rules

NOTE = "A match is a lead, not proof."
SHARED = {"suspect_vehicle": "vehicle number", "suspect_phone": "phone number", "suspect_account": "account or UPI"}


# ---------- Next steps ----------
def _shared(links):
    """[(old case, what is shared, the number)]. The new case can be first or second in a link."""
    return [(b if a == "NEW" else a, SHARED.get(field, field), value) for a, b, field, value in links]


def _join(words, most=3):
    words = list(dict.fromkeys(words))
    return ", ".join(words[:most]) + (f" and {len(words) - most} more" if len(words) > most else "")


def next_steps(mo, level, matches, links):
    """First ask: how strong is the lead? Then ask: what kind of theft is it?"""
    close = [m["case"]["record_id"] for m in matches if m["score"] >= matcher.WEAK]
    shared = _shared(links)
    cases, details = _join(s[0] for s in shared), _join(s[1] for s in shared)

    if mo.get("doubt"):  # missing is not the same as stolen
        steps = ["Find out if the property was taken, lost, kept somewhere else or given to someone.",
                 "Ask when it was last definitely there, and who could have moved it."]
        if shared: steps.append(f"Check the shared {details} in {cases} with its official record.")
    elif level == "Strong lead":
        steps = [f"Compare the evidence of this case with {cases or _join(close)}.",
                 f"Check the shared {details or 'detail'} with its official record. It may be stolen, borrowed or fake.",
                 "Tell the officers of those cases, and agree who will lead the work."]
    elif level == "Medium lead" and shared:  # a number is shared, but not in a case with a high score
        steps = [f"Check the shared {details} with its official record. It may be stolen, borrowed or fake.",
                 f"Read {cases}. The method can be different, so look for one more detail that confirms the link."]
    elif level == "Medium lead":  # a high score, but no shared number
        steps = [f"Read the closest case first: {close[0]}." if close else "Read the closest case first.",
                 "Ask for one more detail that can confirm the link, such as a vehicle or phone number."]
    elif level == "Weak lead":
        steps = ["Finish the local work first. Do not depend on the similar case yet.",
                 f"Keep {close[0]} in mind, and compare again when you learn more." if close else "Compare again when you learn more."]
    elif mo.get("method"):
        steps = ["Start a fresh investigation. No old case is close to this one.",
                 "Keep this case on the watch list, so the next similar theft gives an alert."]
    else:  # nothing matched because we do not know how it was done
        steps = ["Start a fresh investigation, and first find out how the theft was done.",
                 "Add the method to the case and search again."]

    if mo.get("theft_type") == "Chain snatching":
        steps.append("Collect CCTV from both ends of the road.")
    if mo.get("doubt"): return steps + ["Record the report as it was given. An officer decides if it must be registered as a theft."] + rules.next_steps(mo, [])
    return steps + rules.next_steps(mo, [])  # the shared rules add CCTV, IMEI, fingerprints and missing details


# ---------- Report ----------
# A sentence that blames a person may hold a name, so the report leaves it out.
BLAME = r"\b(suspect\w*|doubt\w*|blam\w*|accus\w*|culprit\w*|anumana\w*)\b"
LEFT_OUT = "[Sentence about a possible suspect left out. Read it in the app.]"
SIGNS = {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u2026": "...", "\u20b9": "Rs ", "\u00a0": " "}


def _plain(text):
    """The built-in PDF font knows only English letters. Say so when other letters are left out."""
    text = "".join(SIGNS.get(c, c) for c in str(text or ""))
    text = re.sub(r"[^\x00-\x7f]+(\s+[^\x00-\x7f]+)*", "[other script]", text)
    return " ".join(text.split())


def _safe(text):
    """The complaint without private numbers and without sentences that blame someone."""
    text = str(text or "")
    for field, number in messy.find_numbers(text):  # also finds "AP 711B" and "last 4 digits 7788"
        if field == "suspect_vehicle":
            loose = r"[ .\-/]?".join(map(re.escape, re.sub(r"[^A-Z0-9]", "", number.upper())))
            text = re.sub(rf"(?<![A-Za-z0-9]){loose}(?![A-Za-z0-9])", "[VEHICLE]", text, flags=re.I)
    sentences = re.split(r"(?<=[.!?])\s+|\n+", reader.hide_private(text))
    kept = [LEFT_OUT if re.search(BLAME, s, re.I) else s for s in sentences]
    return _plain(" ".join(s for i, s in enumerate(kept) if s != LEFT_OUT or LEFT_OUT not in kept[:i]))


def _cut(text, most):
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + " ... (full complaint is in the app)"


def _draw(case, level, matches, links, steps, most):
    mo = case.get("mo", {})
    pdf = FPDF(format="A4")
    pdf.set_margins(16, 14)
    pdf.set_auto_page_break(True, 12)
    pdf.set_title("Case Mithra report " + _plain(case.get("record_id")))
    pdf.add_page()

    def line(text, bold=False, size=10, height=5):
        pdf.set_font("Helvetica", "B" if bold else "", size)
        pdf.multi_cell(0, height, _plain(text), align="L", new_x="LMARGIN", new_y="NEXT")

    def heading(text):
        pdf.ln(2.5)
        line(text, True, 11.5, 6)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
        pdf.ln(1.2)

    line("Case Mithra: case report", True, 16, 8)
    line(f"Case {case.get('record_id', '')}   |   Report made {datetime.now():%d %b %Y, %I:%M %p}   |   Downloaded by {case.get('officer') or 'not known'}")
    pdf.ln(1.5)
    line("Lead level: " + ("Need more details" if level == "New method" and not mo.get("method") else level), True, 13, 7)
    line(NOTE + " The officer must check every point.", True)

    heading("Complaint")
    line(_cut(_safe(fir.public(case.get("fir_contents") or "")), most))

    heading("Details found")
    for field, name in rules.FIELDS.items():
        value = _safe(mo.get(field)) if field == "item" else rules.pretty(mo.get(field))  # property can be typed by hand
        line(f"{name}: {value or 'Not found'}")
    extra = [x for x in (mo.get("area"), messy.nice_date(mo.get("date"))) if x]
    if extra: line("Area and date of theft: " + ", ".join(extra))

    heading("Closest old cases")
    for m in matches[:3]:
        far = "" if m["score"] >= matcher.WEAK else " (not a close match)"
        line(f"{m['case']['record_id']}, score {m['score']} of 100{far}: " + ("; ".join(m["reasons"]) or "nothing in common"))
    if not matches: line("No old case to compare.")

    heading("Shared details")
    shared = _shared(links)
    for old, name, number in shared[:4]:
        line(f"Same {name} as {old}: {linker.hide_number(number)}")
    if len(shared) > 4: line(f"And {len(shared) - 4} more. See the link graph in the app.")
    if not shared: line("No shared vehicle, phone or account number.")

    heading("Next steps")
    for i, step in enumerate(steps, 1):
        line(f"{i}. {step}")
    return pdf


def make_report(case, level, matches, links, steps):
    """Return a one-page PDF as bytes. A long complaint is cut until everything fits."""
    for most in (900, 600, 300, 120):
        pdf = _draw(case, level, matches, links, steps, most)
        if pdf.page == 1: break
    return bytes(pdf.output())
