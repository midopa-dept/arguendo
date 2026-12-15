English · [한국어 전문 (Full Korean README)](README.ko.md)

# arguendo

*arguendo* is a Latin legal term meaning "for the sake of argument."

**A solo training workflow and toolkit for preparing for the Sungkyunkwan University (SKKU) Law School oral interview with Claude.** Built for applicants who cannot join an in-person mock-interview study group. Point Claude at this repository and it plays the interviewing professor — asking follow-up challenges, pressing weak premises, and revising your answers sentence by sentence.

> **Language note:** All tutoring prompts, evaluation rulers, practice sets, and handout templates are written in **Korean** for the Korean law school oral interview. See [README.ko.md](README.ko.md) for the full Korean guide.

## What Is Inside

| Path | Description |
|---|---|
| [TUTOR.md](TUTOR.md) | Operating instructions for Claude: professor-role Q&A, sentence-level critique, and post-mock / post-interview debriefs |
| [docs/timeline.md](docs/timeline.md) | End-to-end schedule from Day 1 through mock interviews, the night before, interview morning, and debrief |
| [docs/format.md](docs/format.md) | Interview format and what evaluators check |
| [docs/rulers.md](docs/rulers.md) | Case-analysis "rulers": choosing two analytical lenses from the prompt's operative verbs |
| [docs/memo.md](docs/memo.md) | How to structure the 20-minute prep window and memo layout |
| [docs/answer.md](docs/answer.md) | Structure for delivering the opening answer |
| [docs/followup.md](docs/followup.md) | Handling adversarial follow-up questions |
| [docs/personal.md](docs/personal.md) | Preparing for personal / motivation questions |
| [problems/](problems/) | Three original practice sets with professor-side follow-up prompts |
| [speech/](speech/) | Local speech-analysis helper to transcribe recordings and measure speaking pace and pauses |
| [handout/](handout/) | One-page waiting-room summary sheet template |

## Quick Start

1. Clone or download this repository.
2. Open Claude Code in this folder and tell it (in Korean):
   ```
   TUTOR.md 를 읽고 그대로 진행해 줘. 면접은 ○월 ○일이고 하루에 ○시간 쓸 수 있어.
   ```
   If you do not use Claude Code, upload `TUTOR.md`, `docs/`, and `problems/` into a `claude.ai` conversation (Q&A works the same, though local recording analysis and file generation are unavailable).
3. Provide your own past-exam materials if you have them (see **Not Included** below).
4. Do **not** read all of `docs/` up front — start only with `docs/timeline.md` and `docs/format.md`, and read the rest when Claude directs you after completing each stage.
5. Store your personal notes, recordings, and essays under `notes/` (ignored by `.gitignore`).

## Not Included

- **Published past exam questions or model answers:** Excluded due to copyright and exam-recall sourcing. You can feed your own materials to Claude using the same workflow, or practice with the three original sets in `problems/`.
- **Canonical "right answers":** The oral interview tests reasoning rather than conclusions; `problems/` provides pressure points rather than answer keys.

## Limits & Caveats

- Built by one applicant over six days of preparation; not validated across a large cohort.
- Interview formats shift slightly each year — always verify current official applicant instructions.
- The analytical rulers in `docs/` are distilled from recurring structures and are **not** official school rubrics.
- Claude's critique is not an admissions committee's evaluation.

## License

- Prose and practice problems: **CC BY 4.0**
- Code (`speech/`, `handout/`): **MIT License**

See [LICENSE](LICENSE) for details.
