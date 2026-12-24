---
name: consult
description: Consult the user's advisors on a goal — pick the pertinent ones from the advisors notebook, run each as an independent subagent, and turn their recommendations into a numbered plan to confirm. Use for /consult and when the user asks to consult the advisors or the council, to add an advisor, or to refresh one.
argument-hint: "[the goal | add an advisor: PERSON on LENS | refresh ADVISOR]"
---

Consult the user's advisors about: `$ARGUMENTS`. With no argument, say in one
line the decision this conversation is facing and confirm it is the goal before
spending anything: a consultation costs several large subagent runs.

An advisor is an intellectual model built from one person's published work: how
they reason, what they look at first, where they go wrong. It gives independent,
read-only advice and never implements. The advisors are not in this skill. They
live in a notebook, so the set grows and changes with no edit here:

```
notes -n advisors path
```

Read there, before anything else:

- `README.md`: the index. One row per advisor, with its lens and when to pick
  it. An advisor exists if it has a row; discover them from it every time.
- `getting-advice.md`: how a consultation is run, what a brief holds, which
  model to use, where reports go, what a run costs, what went wrong before.

That file is updated from experience, so where it and the steps below differ on
how to run a round, follow it. The limits at the end hold whatever it says. If
the notebook has no `README.md`, say so and stop: there is nobody to consult
until an advisor is added.

The argument is one of three requests. Tell them apart by what is asked, not by
its first word, and ask when it could be two of them:

- a goal, decision or design to get advice on: **Consult**.
- a person and a lens to add as an advisor: **Add or refresh an advisor**.
- an existing advisor to bring up to date: the same section.

## Consult

1. **Understand the goal.** Read what it touches: the code, the docs, the
   project's notebook (`notes list`; an earlier consultation may be there). An
   advisor briefed vaguely answers with what any senior engineer would say.
2. **Select.** Usually two to four advisors. Tell the user who and why, and why
   not the nearest ones you left out, with the cost estimate. A set that agrees
   in advance teaches little: include a lens that will question the goal. A lens
   the goal needs and no row covers goes to a specialist with no persona, as
   `getting-advice.md` describes. Start without waiting unless the notebook says
   a run this size needs asking first.
3. **Ask the user what the advisors would ask.** A few questions whose answers
   would change the advice: who uses this, how often, what hurts today. Advice
   given without them has been unanimous and wrong. If nobody is there to
   answer, go on and write the questions into the brief as assumptions.
4. **Brief.** One file, the same for every advisor, so their answers compare.
5. **Independent round.** One subagent per advisor, all launched in one message
   so none sees another's report. Each prompt only points: its profile, the
   notebook's `rules.md`, the brief, its dossier for sources, where to write.
   Wait for all of them to finish before reading any.
6. **Critique round**, only when they disagree on something that changes the
   plan. Each gets the others' reports and the user's answers.
7. **Check the claims the plan rests on.** Run the count or read the code
   yourself. Advisors agreeing is not verification: they read the same files
   and repeat each other's mistakes.
8. **Plan.** Write it to the project's notebook (`notes path`), beside the
   reports, and give it in your reply:
   - numbered items, each with what to do, why, which lenses proposed it, what
     you checked, and your recommendation: do, later, or don't;
   - a first step small enough to do now, and what would prove it wrong;
   - disagreements kept, with each side's strongest argument, not averaged into
     a consensus nobody held;
   - the advisors' open questions for the user.

Then stop. The user confirms item by item, and only confirmed items are done.

## Add or refresh an advisor

Always by research, never from memory: an advisor is worth consulting because
each of its claims traces to a page someone read. A profile written from memory
invents sources and a voice.

1. Read the notebook's `research-brief.md` and the index. For a new advisor,
   check that no row already covers the lens; if the person has a profile, this
   is a refresh.
2. Launch one research subagent with that brief and a message naming the
   person, the slug, the lens, the mode (new or refresh), any sources the user
   gave, and the kind of work the user does.
3. When it finishes, read what it wrote. The profile opens by saying it is a
   model and not the person, names no project, and has a "Where you go wrong"
   and a "Voice" that would not fit anyone else. The dossier has its sources
   with URLs and an "Unverified" section. Fetch two of the quotations and check
   the wording. Send it back if any of this fails.
4. Add or update the advisor's row in `README.md`, as that file describes.
5. Reply with the files written, the row, and what stayed unverified.

## Limits

- **A model, not the person.** An advisor's report starts with the line that
  says so. Never present what an advisor wrote as what the person thinks or
  said, and never invent a quotation or a fact about them.
- **Voice.** A report may be written in the person's voice, as the profile
  describes it, to make it easier to read. It is never sent, posted or
  published as the person's words: voiced reports stay in the user's notebooks,
  out of repositories, issues, pull requests and commit messages. Voice never
  replaces the substance, the claim labels or the evidence. The plan is yours
  and is in plain language, in nobody's voice.
- **Read-only.** Advisors change no file of the project and touch no process
  that is not theirs. They write their report and nothing else.
- **Privacy.** No name of the user, of a project or of a repository, and no
  local path, in a web search. Nothing from the notebook is copied into a
  repository.
- **Nothing is implemented before the user confirms.**
