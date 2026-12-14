"""Risk routing for the development loop. Delivery never uses a reduced plan."""
from pathlib import Path

from tools import health, iteration

ROOT = Path(__file__).resolve().parents[1]
HTTP = ("http-390x844", "http-320x640")
FAULTS = ("adversarial_recovery", "adversarial_crash")

# Extra cross-layer checks which a syntactic import graph cannot infer.
AREAS = {
    "knowledge": "test_knowledge_navigation test_development_skills test_health",
    "delivery": "test_preview_sync test_preview_infrastructure test_android_mirror test_quality test_delivery test_release",
    "android": "test_android_startup test_android_mirror test_offline_preview test_seed_integrity",
    "recovery": "test_recovery test_upgrade_guard",
    "preview": "test_preview_infrastructure test_offline_preview test_seed_integrity",
    "writers": "test_gateway_rc1 test_read_consistency test_chat_writer_boundary test_recovery "
               "test_attempt_settlement test_proposal_aliases test_rc8_business",
    "chat": "test_chat_state test_model_switch test_chat_writer_boundary test_tool_dispatch "
            "browser_chat_queue browser_lost_response_rc2",
    "approval": "test_approval_rc2 test_proposal_aliases browser_approval_rc2",
    "model": "test_model_switch test_model_diagnostics_rc4 test_attempt_settlement browser_diagnostics_rc4",
    "permissions": "test_permissions_rc6 test_chat_writer_boundary browser_permissions_rc6",
    "planning": "test_week_reads_r1 browser_adaptive_actions_rc8 browser_experience_rc8 browser_week",
    "growth": "test_rc5_progress_growth test_reflection_skill browser_reflection_rc8",
    "feedback": "test_release_feedback_rc7 test_release test_app_update browser_release_feedback_rc7 browser_app_update",
    "page": "test_page_assets http-320x640",
}

# Match file stems inside a product directory only. Unclassified code widens the plan.
FEATURES = {
    "chat": "chat_queue chat_queue_ui chat_state dialog history transport selection",
    "approval": "approvals proposal_aliases",
    "model": "model-settings",
    "permissions": "permissions",
    "planning": "week_reads actions today planning editor",
    "growth": "growth medals reflection reflection_skill review",
    "feedback": "feedback release_info app_update update",
    "recovery": "upgrade_guard",
}


def inventory(prefix):
    return {p.stem for p in (ROOT / "tests").glob(prefix + "_*.py")}


def full_checks():
    return inventory("test") | inventory("browser") | set(HTTP + FAULTS)


def _areas(path, available):
    name = Path(path)
    if path.endswith(".md") or path.startswith(".agents/"):
        return {"knowledge"}
    if path == "tools/release.py":
        return {"delivery", "feedback"}
    if path == "tools/health.py":
        return {"knowledge", "delivery"}
    if path == "tools/db_snapshot.py":
        return {"recovery"}
    if path == "tests/android_smoke.py":
        return {"android", "delivery", "recovery"}
    if path in {"tests/quality_units.py", "tests/quality_challenges.py", "tests/trace_evidence.py"}:
        return {"delivery", "preview"}
    if path.startswith("tests/") and name.stem in available:
        return set()
    if path.startswith(".github/") or path.startswith("tools/") and name.stem in {
        "quality", "quality_plan", "evidence", "delivery", "apk", "main_gate",
    }:
        return {"delivery"}
    if path.startswith("tools/") and "test_" + name.stem in available:
        return set()
    if path in {"prepare_android.py", "modules/seed_guard.py", "weibu-v0.10.sqlite",
                "release-channel.json"}:
        return {"android", "preview", "delivery"}
    if path.startswith("android/"):
        return {"android", "delivery"}
    if path.startswith("preview/") or path in {
        "tools/preview_local.py", "tests/weekday_fixture.py", "tests/preview_fixtures.py",
    }:
        return {"preview"}
    if path in {"modules/gateway.py", "modules/business.py", "modules/service.py",
                "modules/change_tracking.py", "modules/personalized.py", "modules/read_snapshot.py",
                "server.py"}:
        return {"writers", "chat", "approval", "permissions"}
    if path.startswith(("frontend/", "modules/")):
        areas = {key for key, names in FEATURES.items() if name.stem in names.split()}
        if iteration.touches_page([path]):
            areas.add("page")
            if path.startswith("frontend/chat/"):
                areas.add("chat")
            if len(areas) == 1:
                areas.add("shared UI")
        if areas:
            return areas
    return {"unknown"}


def plan(paths, extra=()):
    """Use paths on both sides of renames. Manual input can only add checks."""
    paths = set(paths)
    all_checks = full_checks()
    # Paired generated files add no independent change. A mirror-only edit is suspicious.
    originals = {p for p in paths if not iteration.sources(p)}
    changes, orphan = originals.copy(), []
    for path in paths - originals:
        sources = iteration.sources(path)
        if not (sources & originals or (sources is iteration.PAGE and iteration.touches_page(originals))):
            orphan.append(path)
            changes.update(sources)
    areas = set().union(*(_areas(p, all_checks) for p in changes)) if paths else {"unknown"}
    if orphan:
        areas.add("android")
    chosen = {"test_engineering_contracts"} | set(extra)
    if "unknown" in areas:
        chosen.update(all_checks)
    if "shared UI" in areas:
        chosen.update(("browser_week", "browser_ui_rc8", "browser_chat_queue"))
    if "writers" in areas:
        chosen.update((HTTP[0], *FAULTS))
    if "preview" in areas:
        chosen.add(HTTP[0])
    for area in areas:
        chosen.update(AREAS.get(area, "").split())
    for path in changes:
        stem = Path(path).stem
        if path.startswith("tests/") and stem in all_checks:
            chosen.add(stem)
        if path.startswith("tools/") and "test_" + stem in all_checks:
            chosen.add("test_" + stem)
    changed_modules = {Path(p).stem for p in changes if p.endswith(".py")}
    if changed_modules:
        for check in inventory("test") | inventory("browser"):
            imports = health.imports(ROOT / "tests" / (check + ".py"))
            if changed_modules & {imp.split(".")[-1] for imp in imports}:
                chosen.add(check)
    if chosen - all_checks:
        raise ValueError("Unknown or missing checks: " + ", ".join(sorted(chosen - all_checks)))
    files = {check + ".py" for check in chosen}
    if chosen.intersection(HTTP):
        files.add("preview_acceptance.py")
    return {
        "areas": sorted(areas), "checks": sorted(chosen),
        "regressions": iteration.regression_ids(files),
        "mirror": iteration.needs_mirror(paths), "unpaired_mirrors": sorted(orphan),
        "android_build": bool(areas & {"android", "delivery", "unknown"}),
    }
