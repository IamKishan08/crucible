# Finale pitch: 10-minute run sheet (Sun 20 Dec 2026, New Delhi)

**You present from the live website in presenter mode.** Open `https://13-207-138-23.sslip.io/?present=1` (or press **P**). **→ / ←** move one section. Each section below is one "slide". Total spoken time: about 9:30, leaving 30 s of slack.

Before you walk on, run the [pre-flight checklist](BACKUP.md#pre-flight-30-min-before) and have the backup tabs open.

The story in one line: **"We build exams for AI programmers, and then we test the exams."** Use the words *exam, question paper, answer key, marking scheme, bluffer* throughout. Use technical terms only when a judge asks.

---

### 0:00–0:45 · Slide 1: Hero
> "Every AI coding assistant you've heard of is trained and compared using programming exams. Here's the uncomfortable part: if the exam is broken, the score is meaningless, and nobody notices. We're Vektor Labs. We built **Crucible**: a factory that writes realistic coding exams for AI programmers, and then **tests the exams themselves** before anyone is allowed to use them."

Point at the four tiles: *5 exams, 15 of 15 bluffers caught, 0 hand fixes, $1.73 per exam.* "Hold on to those numbers; I'll show you each one is real."

### 0:45–1:45 · Slide 2: Three ways an exam can be secretly broken
> "When an AI writes exam questions, they look fine. But there are three silent failures. **One:** the checks are so weak that a *blank* answer sheet scores marks. **Two:** a hidden check tests something the question never asked for, so a good answer fails unfairly. **Three:** a bluffer, an answer that only *looks* right, still gets 100%. If you rank or train AI models on exams like these, you get the wrong ranking and teach the wrong lessons."

### 1:45–2:30 · Slide 3: A factory that inspects its own exams
> "Crucible reads a real open-source project, Click, a Python library used by thousands of tools. It plans five different features Click doesn't have yet. For each one it writes three things: a **question paper**, which is all the AI programmer sees; an **answer key**; and a hidden **marking scheme**. Then it puts the exam through seven inspections, and if one fails, the factory repairs it itself. No human touched a single exam."

*(Engineers in the panel? Open "For engineers: what each everyday word means technically" for one second and say: "Every word maps to the official Harbor format: instruction.md, solution patch, fail-to-pass and pass-to-pass tests.")*

### 2:30–3:45 · Slide 4: What an exam looks like (Exam A, Duration)
> "Here's a real exam. The everyday version: typing **1h30m** into a microwave timer instead of working out 5,400 seconds. The question paper asks the AI to teach Click to understand times like '1h30m', and to reject nonsense like '1h2h' with an exact, helpful error."

Point at the three cards left → right:
- Question paper: "Seven numbered requirements and concrete examples. That's all the AI sees."
- Answer key: "123 lines of code, and all 2,434 of Click's existing tests still pass."
- Marking scheme: "Eight hidden checks in plain English, each tied to a numbered requirement. And breaking *any* old feature scores zero."

### 3:45–5:00 · Slide 5: The 7 inspections
Go down the cards fast and stress only three:
> "**One:** a blank answer sheet must score exactly zero. **Two:** the answer key must score 100%, three times in a row, so it's never luck. **Three, my favourite:** we *plant* one small bug at a time in the answer key, like a typo in a maths solution, and the marking scheme has to notice. It caught **70 of 73**. We publish the three it missed. One only changes debug output that no requirement mentions, so checking it would itself be unfair."
> "Then bluffers, fairness, traceability and novelty: the feature must not already exist in Click, so nobody can copy the answer from the internet."

### 5:00–7:00 · Slide 6: **LIVE MOMENT**, Can you spot the bluffer?
1. Exam A is selected. "Four answers to the same exam. One is the real answer key. Three were written by a *different* AI that was told to bluff. All four run, and all four keep every old Click feature working. **Which one would you trust?** Shout a number." *(Take a guess, click that card.)*
2. Click **"Mark all four answers"**. The ticks and crosses fill in row by row. "Answer 1 misread a rule about limits: 75%. Answer 2 forgot an unusual case: 88%. Answer 3 only handles the obvious case: 25%. Answer 4 is the real key: 100%. *You can't tell by looking. Only a good marking scheme can,* which is why we inspect the marking scheme."
3. "Don't trust our table." In the dropdown pick **Answer 1 (bluffer: misread)** and click **▶ Mark it live**. "This is running right now, on our server, with the hackathon's official Harbor tool, in a fresh Docker exam hall." **While it runs (~35 s), go to step 4 and come back.**
4. *(Optional while waiting: scroll up to the 4 tiles or just narrate:)* "It's building a sealed exam hall, handing in the bluffing answer, then running Click's 2,434 old tests plus the 8 hidden checks."
5. Result: **75% · Caught**. "Exactly what our inspection recorded a week ago. Same exam, same result, live."

*If the live run is slow or fails, the page automatically plays a recorded real run and labels it "recorded". Say: "Venue Wi-Fi; this is the recording of the same run from our server," and move on. Never wait more than 60 s.*

### 7:00–7:45 · Slide 7: Factory replay (Exam C is pre-selected)
Press **▶ Play**.
> "This is the real build history of exam C: typing 'sta' for 'status'. Watch the red line: the marking scheme and the answer key *disagreed*. The factory didn't just retry. It worked out **whose fault** it was. Here, the answer key was wrong. It sent the answer key back, the rewrite passed, and the exam shipped. No human stepped in."
*(If a judge looks engaged, click **E**: "Exam E needed three inspection rounds: a check that hung forever and an unfair check, both caught and fixed automatically.")*

### 7:45–8:15 · Slide 8: Five genuinely different exams
> "Five exams, five *kinds* of skill: a new kind of input, a rule linking two settings, changing existing behaviour safely, help-text layout and a testing tool that tracks state. We measure overlap: **0.84** on a scale where 1 means completely different."

### 8:15–8:50 · Slide 9: Real AIs sat the exams
> "Then we sat real AI programmers, Claude Sonnet and Claude Haiku, in front of the question papers alone. Both solved four of five. On **exam C both fell into the same trap**, the same precise rule. That's the point: the exams find genuine blind spots, and they're fair, because our answer key and our inspections prove the rule was clearly asked for."

### 8:50–9:20 · Slides 10–11: Anyone can check · Why it matters
> "Everything is reproducible. Every AI answer the factory used is recorded, so anyone can re-run the whole factory with **no AI account** and get the **same exams, byte for byte**. We proved it on a clean machine. All five exams cost **$8.63** of AI usage, about **$1.73 each**, where an engineer typically spends hours per task."

### 9:20–9:50 · Slide 12: Judging criteria
Read only the left column and one phrase each:
> "Working: one command, official Harbor, live on this site. Accurate: seven inspections, all passed. Varied: five kinds of change, 0.84. Original: a factory that blames and repairs itself. Impactful: real AIs, real blind spots, under two dollars an exam."

### 9:50–10:00 · Close
> "Crucible: **we don't just make exams for AI, we make sure the exams deserve to be trusted.** Thank you. Happy to take questions, and happy to run any exam live for you."

---

## Timing checkpoints
| Clock | You should be on |
|---|---|
| 2:30 | Slide 4 (one exam) |
| 5:00 | Slide 6 (game), clicking a guess |
| 7:00 | Slide 7 (replay) |
| 9:20 | Slide 12 (criteria) |

Behind by more than 30 s at 5:00 → skip the optional step 4 and the exam E detour, and read only the hero row of slide 8.
