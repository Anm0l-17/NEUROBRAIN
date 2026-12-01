# Your part of the v5 test: 12 questions each

NeuroBrain saves notes. For a question, our small model picks **which saved lines answer it**. We need new test
questions that people wrote, to check the next version fairly. It takes about 30 to 45 minutes.

## What to do

1. Open `TEMPLATE.csv` in Google Sheets or Excel. It has 12 rows, two of each kind.
2. For every row, write one **question**, **five note lines**, and which line numbers answer it.
3. Save as CSV (in Excel choose **CSV UTF-8**) under the name you were given: `member1.csv` to `member4.csv`.
4. Send the file to Anmol.

## Columns

| Column | What to write |
|---|---|
| `kind` | Already filled in. Do not change it |
| `question` | The question someone would ask |
| `line1` … `line5` | Five short notes, all different. The wrong ones should be about the same topic, so it is not obvious |
| `answer` | The numbers of the lines to show, for example `3` or `1 4`, or `none` |
| `outdated` | Only for `update` rows: the number of the line with the old value. Otherwise leave it empty |

Put the right line in different places. Do not always make it line 1.

## The six kinds

| Kind | Write notes where… | `answer` | `outdated` |
|---|---|---|---|
| `direct` | one line states the answer | that line | empty |
| `several` | the full answer needs 2 or 3 lines (a broad "What is the …?" or a two-part question) | all of them | empty |
| `update` | a value changed, and the question asks what it is **now** | only the new line (or 2 lines if the new value needs both) | the old line |
| `original` | a value changed, and the question asks what it was **at first** | only the old line (2 if the old value needs both) | empty |
| `change` | the question asks **about the change** ("How did … change?") | the old and the new lines (2 or 3) | empty |
| `none` | a line **mentions** the topic, but **no line states the answer** | `none` | empty |

Only cite a line if it is needed. A line that just mentions the topic is not an answer.

## Example (do not reuse it)

Question: `When is the hockey practice now?` (kind `update`)

1. Hockey practice used to be Tuesdays at 5.
2. Bring your own shin pads.
3. Since March practice is on Thursdays at 6.
4. The coach is away next week.
5. Practice shirts cost 300 rupees.

`answer` = `3`, `outdated` = `1`

## Rules

- **Write them yourself. No AI tools**, including to polish the wording.
- Write the way you take notes: full sentences, short fragments, "it" or "she" are all fine.
- **Invent everything.** No real names, phone numbers, addresses or private details. The project repository is public.
- Pick your own topics. Do not show your questions to the other writers.
- Each line must be under 400 characters.
- The question and every line need at least two words. Do not start a cell with `-`, `=` or `+`: spreadsheets turn
  such cells into formulas. A cell holding only a number, time or date gets changed too.
- These words and names are already used elsewhere in the project and will be rejected: book, books, dues, Daniel,
  Aisha, Priya, Mira, Rohan, Yusuf, Elena, Marcus, Anika, Pablo, Ingrid, Kofi, Selin, Harbor Lights, Saffron Bridge,
  amber lighthouse, violet demonstration, pink submarine, teal harbour, Kestrel, Wren, Glass Orchard,
  Salt and Signal, Corner Grind, Wharf Road, Meeting Room B, library room fee, PostgreSQL, juniper, Copperfield,
  Westgate, Stonebridge, Larkspur, Thornbury, film society, pottery circle, climbing crew, debate team,
  "parking is free", and "extension" followed by a number.
