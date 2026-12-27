"""Sign-in lockout per email address (ADR 0059 C2, ADR 0067).

The first four failures cost nothing. From the fifth on, every attempt first
takes a lock, and only the request that got the lock may check a password. That
keeps a burst of parallel guesses to one per lock period. The lock is keyed on
the typed address, known or not, so it says nothing about who has an account.
"""

FREE_ATTEMPTS = 4
# (failures so far, lock in seconds): 1 minute, then 5, then 15.
LOCK_STEPS = ((10, 15 * 60), (8, 5 * 60), (5, 60))
FAILURE_WINDOW_SECONDS = 24 * 60 * 60
NOTICE_AT_FAILURES = 10

FAILURES_SCOPE = "login_failures"
LOCK_SCOPE = "login_lock"


def lock_seconds(attempt: int) -> int:
    """How long the account is locked when this attempt turns out wrong."""
    for failures, seconds in LOCK_STEPS:
        if attempt >= failures:
            return seconds
    return 0
