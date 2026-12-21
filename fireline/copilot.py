"""Optional online extra: a hosted language model (Adaption inference) rewrites the dispatch.

The platform never depends on it. With no key, no connection, a slow answer, or an answer that fails the
number check, the caller keeps the template text, which is correct by construction.

Only the simulator's own incident state is sent. The API key is read from the environment (or the Windows
user environment) and is never logged or returned.
"""
from __future__ import annotations

import os
import re
import sys
import time

from .briefing import unsupported_numbers

MODEL = "gemma-4-31b-it"
TIMEOUT_S = 25.0
RULES = (
    "You write wildfire incident briefings for an incident commander. Use only the facts in the incident "
    "state. Keep every number exactly as given, in digits, and never introduce a number, time, place or unit "
    "name that is not in the incident state. Write plain sentences with no headings and no bullet points, "
    "between 60 and 130 words. Cover: what the fire is doing, any threat to the settlement, the plan, what "
    "has been done so far, and the state of the units."
)
LANGUAGES = {"en": "", "ta": " Write the briefing in Tamil. Keep unit names such as Crew 1 and Helicopter 5 as "
                             "they are, and keep all numbers in digits with their units (ha, km, m/s, min)."}


def _key() -> str | None:
    key = os.environ.get("ADAPTION_API_KEY")
    if not key and sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                key = winreg.QueryValueEx(k, "ADAPTION_API_KEY")[0]
        except OSError:
            key = None
    return key.strip() if key else None


def configured() -> bool:
    """True if a key is set and the client library is installed. Says nothing about the connection."""
    if os.environ.get("FIRELINE_OFFLINE") == "1" or not _key():
        return False
    try:
        import adaption  # noqa: F401
    except ImportError:
        return False
    return True


def rewrite(prompt: str, language: str = "en", model: str = MODEL, *, report: bool = False) -> dict:
    """Ask the hosted model for a briefing of this incident state and check every number in the answer.

    Returns {"ok": bool, "text", "unsupported_numbers", "model", "seconds", "credits", "reason"}.
    ok is True only if an answer came back and every number in it is in the incident state.
    """
    if language not in LANGUAGES:
        return {"ok": False, "reason": "unknown language"}
    if not configured():
        return {"ok": False, "reason": "no key on this machine"}
    from adaption import Adaption
    t0 = time.perf_counter()
    try:
        r = Adaption(api_key=_key(), max_retries=0).responses.create(
            model=model, instructions=(("Write a short after-action summary in the past tense. "
                "Describe every outcome as simulated. Never add advice, names or new numbers. "
                "Use only the supplied measurements and preserve units. Keep it under 80 words.")
                if report else RULES) + LANGUAGES[language], input=prompt, max_output_tokens=700,
            temperature=0.2, store=False, timeout=TIMEOUT_S)
    except Exception as e:                                   # noqa: BLE001  (offline, timeout, quota: all mean "no")
        wait = re.search(r"[Rr]etry after (\d+)", str(e))                   # a rate limit says how long to wait
        return {"ok": False, "reason": f"no answer ({type(e).__name__})", "seconds": round(time.perf_counter() - t0, 1),
                "retry_after_s": int(wait.group(1)) if wait else None}
    text = (getattr(r, "output_text", None) or "").strip()
    usage = getattr(r, "usage", None)
    out = {"text": text, "model": model, "language": language, "seconds": round(time.perf_counter() - t0, 1),
           "credits": float(getattr(usage, "cost", 0.0) or 0.0)}
    if not text:
        return {**out, "ok": False, "reason": "empty answer"}
    bad = unsupported_numbers(prompt, text)
    return {**out, "ok": not bad, "unsupported_numbers": bad,
            "reason": "" if not bad else "the answer contains numbers that are not in the incident state"}
