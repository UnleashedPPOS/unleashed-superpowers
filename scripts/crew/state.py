"""One rule for what a skill is called. features/unityHome/crew/state.ts in the app is the same rule;
tests/crew/state_cases.json is copied there so the two cannot drift."""
from datetime import datetime, timedelta

LASTS = timedelta(days=30)
CHECKS = ("turns_up", "stays_out", "does_job")


def _at(value):
    return value if isinstance(value, datetime) else datetime.fromisoformat(value.replace("Z", "+00:00"))


def state_of(version, proof, paused, brain_now, now):
    """'works' | 'not_tested' | 'broken' | 'paused', and why in plain words.

    A proof only counts for the exact version and the exact AI it was made on."""
    if paused:
        return "paused", "You paused it"
    if not proof:
        return "not_tested", "Never proved"
    if proof["version"] != version:
        return "not_tested", "New version"
    if brain_now and proof.get("brain") != brain_now:
        return "not_tested", "The AI underneath changed"
    if not all(proof["checks"].get(c) is True for c in CHECKS):
        return "broken", "It failed its test"
    if _at(now) - _at(proof["at"]) >= LASTS:
        return "not_tested", "Last proved over 30 days ago"
    if proof["checks"].get("earns_place") is not True:
        return "paused", "Not needed: no better with it"
    return "works", "Passed all four tests"
