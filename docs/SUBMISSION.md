# Fireline submission checklist

Volente Dynamics · OTY167 · Ooty Hacks 2026 · Mission 01, The Fireline

## Review package

| Item | Material |
|---|---|
| Code | [Public repository](https://github.com/Don-Gabriel/fireline) and [local start guide](../README.md) |
| Portal copy | [Short descriptions and scoring criteria](ROUND1.md) |
| Presentation | [17-slide PDF](deck/Fireline.pdf), [captioned 4K film](demo/Fireline-4K.mp4) and [timed pitch with forty questions](QUESTIONS.md) |
| Methods | [Technical guide](TECHNICAL.md), [operator exercise](USER_GUIDE.md), [model card](MODEL_CARD.md) and [replication](REPRODUCE.md) |
| Provenance | [Data sheet](DATA.md), [Adaption usage](ADAPTION.md), [AI and library disclosure](DISCLOSURE.md) and [project notice](../LICENSE) |
| Live comparison | [One-page brief](Live-Trial.pdf) · [Demo and 1,800 simulated cases](TRIALS.md) · [Protocol](TRIAL_PROTOCOL.md). Load the participant ZIP in Blackout before demonstrating the measured models. |
| Official test | [Frozen protocol](TEST_PROTOCOL.md). The [bonus reference comparison](ORGANISERS_TEST.md) and [Blackout forecasts](BLACKOUT.md) have been generated. Blind scoring remains open. |

## What the team can defend

On the 400 reference simulations, the strongest baseline and minimum cut both averaged 5.1 hectares burned. Minimum cut used 6.2 actions per fire against 21.3, with 24 minutes less to containment. The 52% reduction applies to the comparison with nearest flame on 80 worst-day simulations. The additional district cases expose a trade-off between area and containment. None of these simulations measures real-world lives, money or land saved.

## Before submitting

1. Check the portal's actual fields, upload limits, speaking time and deadline. The team plan records 22 December 2026 at 23:59 IST, with a 20:00 internal target.
2. Check whether the portal requests a separate Blackout upload or a specific CSV schema. The local ZIP contains predictions, orders, diagnostics and development metrics. Use the [test protocol](TEST_PROTOCOL.md) for any separate main dataset. Keep raw test files private.
3. Confirm that the linked revision passes [GitHub Actions](https://github.com/Don-Gabriel/fireline/actions/workflows/tests.yml). Keep the demo available as a download. There is no public incident server.
4. Check the order on a real phone with a fluent Tamil reader. Rehearse twice against the confirmed speaking limit. Review the warning labels before demonstrating.
5. Keep an offline copy of the repository, slides and film on both laptop and USB. Open the copies with the network disconnected.
6. Confirm the upload and retain a screenshot of the receipt. Tag the exact submitted revision `v1.0-submission`.

## Local packaging

The Windows build is optional. On a Windows checkout with Python 3.11 and Git, install `requirements-run.txt` and `pyinstaller` in a dedicated virtual environment, then run `python scripts/build_windows.py` in that environment. The builder includes tracked copies of the maps, measurements and web export. It writes `outputs/windows/Fireline.exe`. The program keeps its incident database and caches under `%LOCALAPPDATA%\Fireline`. The local executable is unsigned.

For a container with dependencies already downloaded, supply a directory of Linux Python 3.11 wheels for the target architecture with `docker build --build-context wheels=./linux-wheels -t fireline .`. The ordinary build downloads its own dependencies. Use the loopback-only run command in the README.
