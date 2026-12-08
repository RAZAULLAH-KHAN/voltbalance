"""Correctness check (FR-PAR-08, docs 04 §5.5): compare every run's metrics hash with the reference."""

from __future__ import annotations

from .spec import RunSummary


def verify(results: list[RunSummary], reference: list[RunSummary]) -> dict:
    ref = {r.run_key: r for r in reference}
    got = {r.run_key: r for r in results}
    mismatches, missing, failed = [], [], []
    for key, rr in ref.items():
        r = got.get(key)
        if r is None:
            missing.append(key)
        elif r.status != "done":
            failed.append(key)
        elif r.metrics_hash != rr.metrics_hash:
            mismatches.append({
                "run_key": key,
                "co2_kg": [rr.co2_kg, r.co2_kg],
                "energy_kwh": [rr.energy_kwh, r.energy_kwh],
                "jobs_on_time": [rr.jobs_on_time, r.jobs_on_time],
                "breach_slots": [rr.breach_slots, r.breach_slots],
            })
    extra = [k for k in got if k not in ref]
    timing_sensitive = sorted({r.run_key for r in list(results) + list(reference) if r.solver_timeouts > 0})
    ok = not mismatches and not missing and not failed and not extra
    return {
        "status": "pass" if ok else "fail",
        "n_runs": len(ref),
        "n_identical": len(ref) - len(mismatches) - len(missing) - len(failed),
        "mismatches": mismatches,
        "missing": missing,
        "failed": failed,
        "unexpected": extra,
        "timing_sensitive": timing_sensitive,
    }
