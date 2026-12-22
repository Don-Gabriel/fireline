# Fireline submission checklist

Volente Dynamics · OTY167 · Ooty Hacks 2026 · Mission 01, The Fireline

## Final schedule

The organisers’ final announcement sets two different deadlines. All dates are in December 2026 and all times are IST.

| When | Milestone | Team action |
|---|---|---|
| Mon 21, 08:15 | 12th-Hour Bonus Mission release | See [Blackout](BLACKOUT.md) and the [frozen reference evaluation](ORGANISERS_TEST.md). |
| **Tue 22, 23:59** | **Development ends** | Finish development, testing and refinements. Record the final commit and checksums for the completed files. |
| **Thu 24, 23:59** | **Submission portal closes** | Submit the completed build and save the receipt. The extra window is for submission only. |
| Fri 25 | Evaluation begins | AI-based evaluation and panel review determine the top 60 teams for re-evaluation. |
| Sat 26 | Final results | Results follow completion of re-evaluation. |

The organisers will send portal details, credentials and a demonstration video separately. Keep credentials private. The team’s internal target is a tested package by **20:00 on Tuesday 22 December**. Submit as soon as portal access and the required fields are confirmed. The organisers have ruled out further extensions.

## Review package

| Item | Material |
|---|---|
| Code | [Public repository](https://github.com/Don-Gabriel/fireline) and [local start guide](../README.md) |
| Portal copy | [Short descriptions and scoring criteria](ROUND1.md) |
| Presentation | [17-slide PDF](deck/Fireline.pdf), [captioned 4K film](demo/Fireline-4K.mp4) and [timed pitch with forty questions](QUESTIONS.md) |
| Methods | [Technical guide](TECHNICAL.md), [operator exercise](USER_GUIDE.md), [model card](MODEL_CARD.md) and [replication](REPRODUCE.md) |
| Provenance | [Data sheet](DATA.md), [Adaption usage](ADAPTION.md), [AI and library disclosure](DISCLOSURE.md) and [project notice](../LICENSE) |
| Live comparison | [One-page brief](Live-Trial.pdf) · [Demo and 1,800 simulated cases](TRIALS.md) · [Protocol](TRIAL_PROTOCOL.md). Load the participant ZIP in Blackout before demonstrating the measured models. |
| Engineering checks | [Dispatch outcomes](DISPATCH_STUDY.md) · [Effort correction and evidence log](ENGINEERING_LOG.md) · [Ignition validation on 120 scenarios](TRANSITIONS.md) |
| Official test | [Frozen protocol](TEST_PROTOCOL.md). The [bonus reference comparison](ORGANISERS_TEST.md) and [Blackout forecasts](BLACKOUT.md) have been generated. Blind scoring remains open. |

## What the team can defend

On the organisers’ reference grid, Fireline and nearest flame each reached one hectare and 100 minutes to containment. Travel was 3.00 versus 18.75 km. On 400 separate Nilgiris simulations, Fireline averaged 5.12 ha against 5.14 for greedy line. Fireline used 71% fewer actions, travelled 57% less and reached containment 24 minutes earlier. Greedy line burned less at three of four sites. The 52% reduction applies to the comparison with nearest flame on 80 worst-day simulations. The additional district cases expose a trade-off between area and containment. None of these simulations measures real-world lives, money or land saved.

In the separate [Blackout edge comparison](TRIALS.md), the submitted forecast reduced mean area reached at eight hours by 0.96 ha, or 0.15%, across 360 simulated wind turns with partial sensor loss. The 95% interval was 0.23 to 1.76 ha. Neither forecast achieved a full stop in those cases. [Two dispatch alternatives](DISPATCH_STUDY.md) increased average area, so the submission keeps the original dispatch rule. The larger terrain result belongs to an experiment. Blind accuracy is unknown.

## Before submitting

1. Watch the organisers’ portal walkthrough. Check the required fields, upload limits, allowed file types and any speaking limit. Confirm the team ID is OTY167.
2. Check whether the portal requests a separate Blackout upload or a specific CSV schema. The local ZIP contains predictions, orders, diagnostics and development metrics. Use the [test protocol](TEST_PROTOCOL.md) for any separate main dataset. Keep raw test files private.
3. Confirm that the linked revision passes [GitHub Actions](https://github.com/Don-Gabriel/fireline/actions/workflows/tests.yml). Keep the demo available as a download. There is no public incident server.
4. Check the order on a real phone with a fluent Tamil reader. Rehearse twice against the confirmed speaking limit. Review the warning labels before demonstrating.
5. Keep an offline copy of the repository, slides and film on both laptop and USB. Open the copies with the network disconnected.
6. Match the upload to the recorded commit and checksums. Retain the portal receipt and record the exact submitted revision under `v1.0-submission`.

## Local packaging

The Windows build is optional. On a Windows checkout with Python 3.11 and Git, install `requirements-run.txt` and `pyinstaller` in a dedicated virtual environment, then run `python scripts/build_windows.py` in that environment. The builder includes tracked copies of the maps, measurements and web export. It writes `outputs/windows/Fireline.exe`. The program keeps its incident database and caches under `%LOCALAPPDATA%\Fireline`. The local executable is unsigned.

For a container with dependencies already downloaded, supply a directory of Linux Python 3.11 wheels for the target architecture with `docker build --build-context wheels=./linux-wheels -t fireline .`. The ordinary build downloads its own dependencies. Use the loopback-only run command in the README.
