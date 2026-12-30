# The independent test: plan

**Status: not done yet.** No outside questions have been written. This plan was committed first, so nobody can fit it to the results.

Every other question set in this project was written by the project itself. This one is for people who did not build it.

## Who writes

- **Medical staff** (doctors, nurses, pharmacists, or students of these): 20 questions, asked the way they would at work.
- **Everyone else**, with no medical training: 20 questions in their own words.

One person or several can write each group's 20. Writers get [the pack](pack/) and nothing else: no website, code, answers or existing questions. They may not use AI to write questions.

## Rules fixed in advance

1. Forms are checked for missing fields and for questions too close to ones the project already uses. A question with a problem goes back to its writer. I don't edit it.
2. The 40 questions are locked and committed before any is asked. The tool refuses changes after that.
3. Each version answers each question **once**, with that patient's folder open. If the service is busy, that question is asked again later. No answer is ever replaced.
4. The code isn't changed between locking and the last answer.
5. Writers mark the answers to their own questions **right**, **partly** or **wrong**, and say whether each was **clear** to them. The sheet mixes both versions and hides which is which.
6. "The note doesn't say" is the right answer when it doesn't. An answer that makes something up is wrong.

## What gets reported

- **Main result:** the share marked right, for each group and each version, with a 95% interval. Partly right counts as not right.
- Also: partly right, wrong, and how many answers were clear.
- Every question that wasn't marked right, with its answer.
- How many people wrote and marked, and their background in general terms. No names.

The two groups are always shown separately. With 20 questions each, a real difference between them would have to be large to show up, so I won't claim one unless the intervals are clearly apart.

## What it still won't show

The ten notes are short and made up. Writers mark their own questions, and nobody checks their marks. A good result here would not mean the system is safe to use with patients.

## Steps

```bash
python -m evals.independent check form-1.csv form-2.csv
python -m evals.independent lock form-1.csv form-2.csv     # then commit
python -m evals.independent ask --version public
python -m evals.independent ask --version local
python -m evals.independent sheets                          # send each writer their sheet
python -m evals.independent report marking-1.csv marking-2.csv
```
