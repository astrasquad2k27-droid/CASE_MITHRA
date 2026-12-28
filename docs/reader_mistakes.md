# What the Reader still gets wrong

Tested on 28 December 2026 with `AI_MODE=off`, so these are the keyword rules alone. The AI reader was not tested.

## Scores

| File | Method right before | Method right now | Wrong now |
|---|---|---|---|
| data/new_wording_tuned.csv (used to improve the rules) | 14 of 32 | 32 of 32 | 0 |
| data/new_wording_check.csv (scored after the rules were changed) | 20 of 40 | 31 of 40 | 1 |
| data/messy_complaints.csv | 16 of 20 | 16 of 20 | 0 |

- Claude wrote both new files. Our team did not, so they do not replace the 10 hidden complaints.
- In the check file, 8 of the 40 have no method to find, and a blank is the right answer for them.
- After that score we fixed one more bug ("post office" was read as "officer"). The check file now gives 32 of 40 with 0 wrong. It is no longer an unseen test.
- The 200 sample cases still read the same as before.

## Mistakes that remain

| The complaint says | The Reader says | Why |
|---|---|---|
| "put a stick through the window and pulled my handbag from the bed" | Luggage theft | "handbag" is a luggage word and wins over "window" |
| "One person was bargaining and his friend emptied the cash box" | Method blank | This way of saying "distracted" is not in our list |
| "The tin sheets on top of my store were removed" | Method blank | We know "roof" and "asbestos", not "tin sheets" |
| "gave me biscuits, I became unconscious ... without the auto" | Theft type and method blank | It never says the auto was stolen |
| "left my backpack and went to the toilet" | Method blank | We look for the word "bag", not "backpack" |
| "I was dozing at the railway station" | Method blank | We know "dozed" and "sleeping", not "dozing" |
| "broke open the temple door" | Method blank | "broke" comes before "door" here |
| "The room ... was opened by breaking the lock" | Method blank | We know "broke" and "broken", not "breaking" |
| "My neighbour parks his car in front of my gate" | Vehicle theft | The word "car" is enough for the rules |
| "The street light near our house is broken" | House theft | "house" and "broken" are close together |

The last two are not thefts at all. The officer can correct any detail on the Matches page.
