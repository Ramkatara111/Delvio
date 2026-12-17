# CHALLENGES.md — Problems faced and how they were solved

This file records **real** challenges met while building the project. Nothing is added here in advance; an entry is written only after the problem actually happened.

## How to add an entry

Copy this template, give it the next number, and fill it in:

```markdown
## C-001: <short title>
- **Date:** YYYY-MM-DD
- **Phase / task:** <from PLAN.md>
- **Symptom:** what went wrong (error message, wrong output, slowness…)
- **Cause:** why it happened, explained simply
- **Solution:** what was changed
- **Verification:** how we confirmed it is fixed (test, command, output)
- **Lesson:** what to remember for next time
- **Status:** Open / Fixed
```

---

## Log

## C-001: ChromaDB folder cannot be deleted while Python is still running (Windows)
- **Date:** 2026-12-17
- **Phase / task:** Phase 0 — confirm Python 3.14 works with ChromaDB and sentence-transformers
- **Symptom:** The compatibility test found the correct answer, then crashed with `PermissionError: [WinError 32] The process cannot access the file because it is being used by another process: ...\data_level0.bin` when the temporary ChromaDB folder was deleted.
- **Cause:** ChromaDB keeps its data files open while the program runs. Windows does not allow deleting a file that is open (Linux and macOS do), and `del client` did not release the files.
- **Solution:** In the test, used `tempfile.TemporaryDirectory(ignore_cleanup_errors=True)` so the leftover temp folder does not fail the test.
- **Verification:** Re-ran the test: `RESULT: PASS`, exit code 0.
- **Lesson:** In our real tests (Phase 4 and 7), do not rely on deleting a ChromaDB folder inside the same Python process on Windows. Use pytest temp folders with tolerant cleanup, or reset the data through ChromaDB itself (e.g. delete the collection) instead of deleting files.
- **Status:** Fixed (for the check script); lesson to apply in later phases.

## C-002: `load_dotenv()` crashed when the script was piped into Python
- **Date:** 2026-12-17
- **Phase / task:** Phase 0 — check the API keys load
- **Symptom:** `AssertionError` inside `dotenv/main.py` (`find_dotenv` → `assert frame.f_back is not None`) before the key check even ran.
- **Cause:** With no argument, `load_dotenv()` searches for `.env` starting from the folder of the script that called it. The check script was piped into Python through standard input, so there was no script file to start from.
- **Solution:** Pass the path explicitly: `load_dotenv(".env")`.
- **Verification:** Re-ran the check: the Gemini key was accepted (29 models listed).
- **Lesson:** Project code will always give `load_dotenv` an explicit path (built from the project root), so it works however the program is started.
- **Status:** Fixed

## C-003: Gemini key did not match the expected `AIza` prefix (false alarm)
- **Date:** 2026-12-17
- **Phase / task:** Phase 0 — check the API keys load
- **Symptom:** Our format check reported the Gemini key "does not start with 'AIza'" (53 characters).
- **Cause:** Our check assumed the older Google key format. Newer Gemini keys use a different format.
- **Solution:** Instead of trusting the prefix, asked Google directly by listing models with the key.
- **Verification:** Key accepted; 29 models available.
- **Lesson:** Validate API keys with a real (free) API call, not by guessing their format.
- **Status:** Fixed (no change needed to the key)
