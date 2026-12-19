"""Command line used by the Claude Code skills (users never need to type these)."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from . import companies, config, paths, pipeline, resume, store, usage

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def cmd_doctor(a):
    ok = True

    def line(good, label, fix=""):
        nonlocal ok
        ok &= bool(good) or fix.startswith("(optional)")
        print(f"[{'ok' if good else '--'}] {label}" + ("" if good else f"  -> {fix}"))

    from . import migrate
    for note in migrate.apply():  # bring settings files up to date after an update
        print(f"[ok] Updated your settings - {note}")
    line(sys.version_info >= (3, 10), f"Python {sys.version.split()[0]}", "needs Python 3.10+")
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            pw.chromium.launch().close()
        line(True, "Chromium (for PDFs + browser sources)")
    except Exception as e:
        line(False, "Chromium (for PDFs + browser sources)", f"run: uv run playwright install chromium ({str(e)[:80]})")
    w, so = resume.has_word(), resume._soffice()
    line(w or so, f"Word->PDF converter ({'Microsoft Word' if w else 'LibreOffice' if so else 'none'})",
         "install LibreOffice (free) or Microsoft Word - needed for .docx resumes")
    has_tex = any(p.suffix == ".tex" for p in paths.RESUMES.glob("*"))
    line(resume.tectonic() or not has_tex, f"LaTeX (Tectonic) {'- needed: you have .tex resumes' if has_tex else ''}".strip(),
         "run setup again with LaTeX support" if has_tex else "(optional) only for .tex resumes")
    res = resume.base_resumes()
    line(bool(res), f"Resumes in profile/resumes: {len(res)}", "add your resume(s) - run /job-setup")
    kb = list(paths.KB.glob("*.md"))
    filled = [p for p in kb if "TODO" not in p.read_text(encoding="utf-8")]
    line(len(kb) > 0 and len(filled) == len(kb), f"Knowledge base: {len(filled)}/{len(kb)} files filled in",
         "finish the knowledge base - run /job-setup")
    line((paths.PROFILE / "preferences.yaml").exists(), "Preferences (profile/preferences.yaml)", "run /job-setup")
    srch = config.preferences()["search"]
    line(bool(srch.get("keywords")), "Search plan: " + (", ".join(srch["keywords"]) if srch.get("keywords") else "no keywords yet"),
         "write your search plan - run /job-setup")
    if srch.get("keywords") and not srch.get("plan"):
        line(False, "Search plan written from your profile", "(optional) say \"update my search plan\" - Claude drafts one from your profile for you to approve")
    en = [k for k, v in config.sources().items() if v.get("enabled")]
    line(bool(en), f"Enabled sources: {', '.join(en) or 'none'}", "pick sources - run /job-setup")
    from . import update
    u = update.check(cached=True)
    if u.get("newer"):
        line(False, f"JobPilot {u['current']} - version {u['latest']} is available", "(optional) type /jobpilot-update")
    else:
        line(True, f"JobPilot {u['current']}" + (" (latest)" if "latest" in u else " (couldn't check for updates)"))
    print("\nREADY" if ok else "\nNOT READY - fix the items marked --")


def cmd_migrate(a):
    from . import migrate
    notes = migrate.apply()
    for n in notes:
        print(f"- {n}")
    if not notes:
        print("settings are up to date")


def cmd_init_profile(a):
    paths.ensure_dirs()
    src = paths.EXAMPLES / "sample_profile" if a.sample else paths.TEMPLATES / "profile"
    copied = []
    for f in src.rglob("*"):
        if f.is_file():
            dst = paths.PROFILE / f.relative_to(src)
            if dst.exists() and not a.force:
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(f, dst)
            copied.append(str(dst.relative_to(paths.ROOT)))
    if not (paths.PROFILE / "sources.yaml").exists():
        default = config.load_yaml(paths.CONFIG / "sources.yaml", {})
        config.save_yaml(paths.PROFILE / "sources.yaml", {k: {"enabled": bool(v.get("enabled"))} for k, v in default.items()
                                                          if v.get("status") != "planned"})
        copied.append("profile/sources.yaml")
    print("created:\n  " + "\n  ".join(copied) if copied else "profile already exists (use --force to overwrite)")


def cmd_discover(a):
    paths.ensure_dirs()
    res = __import__("jobpilot.discover", fromlist=["run"]).run(limit=a.limit, only=a.only, dry_run=a.dry_run)
    print(json.dumps({k: (v if k != "created" else len(v)) for k, v in res.items()}, indent=1))
    if a.dry_run:
        print("\n".join(res["created"]))


def cmd_next(a):
    print(json.dumps(pipeline.next_batch(), indent=1))


def cmd_brief(a):
    print(pipeline.brief(a.job_id))


def cmd_complete(a):
    a.step = "fit" if a.step == "analyze" else a.step
    ok, msgs = pipeline.complete(a.job_id, a.step)
    print(("OK: " if ok else "NOT ACCEPTED - fix these and run the same command again:\n- ") + "\n- ".join(msgs))
    s = store.load(a.job_id)
    if not ok and s["attempts"].get(a.step, 0) >= 3:
        pipeline.fail(a.job_id, f"{a.step} failed validation repeatedly: " + " | ".join(msgs))
        print("Job moved to needs_attention.")
    sys.exit(0 if ok else 1)


def cmd_fail(a):
    pipeline.fail(a.job_id, a.reason)
    print("marked needs_attention")


def cmd_retry(a):
    pipeline.retry(a.job_id)
    print("requeued")


def cmd_update(a):
    from . import update
    if a.rollback:
        print(f"Restored the files from {update.rollback()}. Run `uv run jobpilot doctor` to check everything.")
        return
    if a.check:
        u = update.check()
        if "error" in u:
            print(f"Installed: {u['current']}. Couldn't check for a newer version: {u['error']}")
        elif u["newer"]:
            notes = u["notes"] or "(no notes)"
            print(f"Installed: {u['current']}. Newer version available: {u['latest']}\n\nWhat's new:\n{notes}")
        else:
            print(f"Installed: {u['current']} - this is the latest version.")
        return
    try:
        r = update.install(force=a.force)
    except RuntimeError as e:
        print(f"Couldn't update: {e}")
        sys.exit(1)
    if r.get("up_to_date"):
        print(f"Already on the latest version ({r['from']}).")
        return
    notes = r["notes"] or "(no notes)"
    print(f"Updated JobPilot {r['from']} -> {r['to']}: {len(r['changed'])} file(s) changed, {len(r['removed'])} removed.\n"
          f"Your profile/ and workspace/ were not touched. Backup of the old files: {r['backup']}\n"
          f"(undo with: uv run jobpilot update --rollback)\n\nWhat's new:\n{notes}")


def cmd_status(a):
    jobs = store.all_jobs()
    counts: dict[str, int] = {}
    for j in jobs:
        counts[j["stage"]] = counts.get(j["stage"], 0) + 1
    run = store.current_run()
    if a.json:
        print(json.dumps({"counts": counts, "run": run}, indent=1))
        return
    print(f"Run: {run['id'] if run else 'none'}  phase: {run.get('phase') if run else '-'}"
          f"{'  (finished)' if run and run.get('finished_at') else ''}")
    for st in store.ALL_STAGES:
        if counts.get(st):
            print(f"  {st:<18} {counts[st]}")
    att = [j for j in jobs if j["stage"] == store.NEEDS_ATTENTION]
    for j in att:
        print(f"  ! {j['id']}: {j.get('error', '')[:160]}")
    due = sorted((j for j in jobs if j.get("next_action_date")), key=lambda j: j["next_action_date"])[:5]
    if due:
        print("Upcoming next steps:")
        for j in due:
            print(f"  {j['next_action_date']}  {j['company']} - {j.get('next_action', '')}")


def cmd_run_start(a):
    r = store.current_run()
    if r and not r.get("finished_at") and not a.force:
        p = pipeline.progress(r)
        print(f"Resuming unfinished run {r['id']}: {p['passed']}/{p['target']} good jobs found, "
              f"{p['handed_out']}/{p['check_limit']} checked (pass --force to start fresh)")
        return
    prefs = config.preferences()
    target = a.target or config.good_jobs_target(prefs)
    r = store.start_run(target, config.check_limit(target, prefs))
    print(f"Started run {r['id']}: looking for {target} good job(s), checking at most {r['check_limit']}.")


def cmd_run_end(a):
    run = store.current_run()
    if not run:
        print("no run")
        return
    alljobs = store.all_jobs()
    jobs = [j for j in alljobs if run["id"] in (j.get("run_id"), j.get("fit_run"))]
    prog = pipeline.progress(run, alljobs)
    entry = usage.record_run(run, checked=prog["checked"], passed=prog["passed"])
    by = lambda st: [j for j in jobs if j["stage"] == st]
    why = ("reached the target" if prog["passed"] >= prog["target"] else
           "stopped at the check limit" if prog["handed_out"] >= prog["check_limit"] else "ran out of new jobs")
    lines = [f"# Run {run['id']} digest", "",
             f"**Good jobs:** {prog['passed']} of {prog['target']} wanted · checked {prog['checked']} "
             f"(limit {prog['check_limit']}) · {why}"]
    if prog["queued"]:
        lines.append(f"Waiting in the queue for the next run: {prog['queued']} job(s) found but not checked yet")
    disc = run.get("discovery") or {}
    if disc:
        lines.append("**Sources:** " + ", ".join(
            f"{k} {v.get('kept', 0)}/{v.get('found', 0)}" if "error" not in v else f"{k} FAILED" for k, v in disc.get("sources", {}).items()))
        lines.append(f"New jobs saved: {len(disc.get('created', []))} · filtered out: {disc.get('filtered_out', 0)} · duplicates: {disc.get('duplicates', 0)}")
    ready = by(store.READY)
    for flag, label in (("AUTO", "Ready to approve"), ("STARTUP", "Startups - email the founder"), ("BIG_CO", "Big companies - apply yourself")):
        js = [j for j in ready if j.get("flag") == flag]
        if js:
            lines += ["", f"## {label} ({len(js)})"] + [f"- {j['company']} - {j['title']} (fit {j.get('fit')})" for j in js]
    lf = by(store.LOW_FIT)
    if lf:
        lines += ["", f"## Skipped as low fit ({len(lf)})"] + [
            f"- {j['company']} - {j['title']} (fit {j.get('fit')}){_closed_note(j)}" for j in lf]
    na = [j for j in jobs if j["stage"] in (store.NEEDS_ATTENTION, *store.AGENT_STAGES)
          and not (j["stage"] == store.NEW and j.get("fit_run") != run["id"])]
    if na:
        lines += ["", f"## Not finished ({len(na)})"] + [f"- {j['company']} - {j['title']}: {j['stage']} {j.get('error', '')}" for j in na]
    from . import suggest
    tw, sn = suggest.exclude_words(), suggest.seniority_note()
    if tw or sn:
        lines += ["", "## Search tweaks to consider (candidates - check against the profile, then ask the user)"]
        lines += [f"- exclude title word `{t['word']}`: in {t['closed']} closed job(s), none that passed"
                  + (f"; would also clear {t['queued']} queued job(s)" if t["queued"] else "")
                  + f" (e.g. {'; '.join(t['examples'][:2])})" for t in tw[:5]]
        if sn:
            lines.append(f"- {sn}")
    errs = disc.get("errors") or []
    if errs:
        lines += ["", "## Problems"] + [f"- {e}" for e in errs[:15]]
    c, ag = entry["coordinator"], entry["agents"]
    lines += ["", "## Usage", f"- Job agents: ~${ag['usd']:.2f} API-equivalent for {entry['jobs']} job(s)"
              + (f" (~${ag['usd'] / entry['jobs']:.2f}/job)" if entry["jobs"] else "")]
    lines += [f"  - {usage.STEP_LABEL[k]}: ~${v['usd']:.2f} for {v['jobs']} job(s)"
              + (f" (~${v['usd'] / v['jobs']:.2f}/job)" if v["jobs"] else "")
              for k, v in entry.get("per_step", {}).items() if v["requests"]]
    lines += [f"- Coordinator: ~${c['usd']:.2f}", "- Pro/Max plans aren't billed per token; see /usage for your remaining allowance."]
    text = "\n".join(lines)
    (paths.RUNS / f"{run['id']}-digest.md").write_text(text, encoding="utf-8")
    store.update_run(finished_at=store.now(), phase="finished")
    store.event("run_end", run=run["id"])
    print(text)


def _closed_note(j: dict) -> str:
    p = store.job_dir(j["id"]) / "analysis.json"
    try:
        why = json.loads(p.read_text(encoding="utf-8")).get("closed_because") or []
    except (OSError, json.JSONDecodeError):
        why = []
    return f" - {'; '.join(why)}" if why else ""


def cmd_companies(a):
    if a.action == "list":
        es = companies.all_entries()
        for e in sorted(es, key=lambda e: str(e.get("name"))):
            print(f"{e.get('flag') or '?':<8} {str(e.get('name')):<32} {e['_where']:<7} checked {e.get('checked_at')}"
                  f"{'' if companies.is_fresh(e) else '  (out of date - will be re-checked)'}")
        print(f"{len(es)} companies in the index")
    elif a.action == "backfill":
        added = companies.backfill()
        print(f"added {len(added)} from earlier jobs: {', '.join(added)}" if added else "nothing new to add")
    elif a.action == "share":
        done = companies.share(a.names or None)
        print(f"copied to config/company_index/: {', '.join(done)}" if done else "nothing new to share")


def cmd_suggest(a):
    from . import suggest
    tw, sn = suggest.exclude_words(), suggest.seniority_note()
    print(json.dumps({"exclude_word_candidates": tw, "seniority": sn}, indent=1, ensure_ascii=False))


def cmd_usage(a):
    since = None
    if a.run:
        run = store.current_run()
        since = run.get("started_epoch") if run else None
    print(usage.report(since))


def cmd_estimate(a):
    n = a.jobs or config.good_jobs_target()
    e = usage.estimate(n)
    print(f"Estimate for {n} good job(s) - based on {e['basis']}:\n"
          f"  about {e['pass_rate_pct']}% of checked jobs pass the fit check, so expect ~{e['expected_checks']} checks "
          f"(at most {e['check_limit']})\n"
          f"  fit check ~${e['fit_usd']} per job checked; company + resume + letter ~${e['good_job_usd']} per good job; "
          f"run overhead ~${e['run_overhead_usd']}\n"
          f"  total: ~${e['total_usd']} API-equivalent (up to ~${e['max_usd']} if it has to check the limit)\n"
          f"On Pro/Max you're not charged per token; big runs can hit the plan's 5-hour limit - check /usage.")


def cmd_resume(a):
    if a.action == "dump":
        resume.main_dump(a.path)
    elif a.action == "list":
        print(json.dumps(resume.base_resumes(), indent=1))


def cmd_review(a):
    from .review_server import serve
    serve(a.port, not a.no_browser)


def cmd_sources(a):
    for k, v in config.sources().items():
        print(f"{'ON ' if v.get('enabled') else 'off'}  {k:<12} {v.get('status', ''):<8} {v.get('note', '')}")


def cmd_apply_queue(a):
    q = [j for j in store.all_jobs() if j["stage"] == store.APPROVED]
    print(json.dumps([{"id": j["id"], "company": j["company"], "title": j["title"], "apply_url": j.get("apply_url"),
                       "folder": str(store.job_dir(j["id"]).relative_to(paths.ROOT))} for j in q], indent=1))


def cmd_set_stage(a):
    s = store.load(a.job_id)
    store.set_stage(s, a.stage, a.note or "", **({"applied_at": store.now()} if a.stage == store.APPLIED else {}))
    print(f"{a.job_id} -> {a.stage}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="jobpilot")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor").set_defaults(f=cmd_doctor)
    sub.add_parser("migrate", help="bring profile settings up to date (doctor does this automatically)").set_defaults(f=cmd_migrate)
    x = sub.add_parser("init-profile"); x.add_argument("--sample", action="store_true"); x.add_argument("--force", action="store_true"); x.set_defaults(f=cmd_init_profile)
    x = sub.add_parser("discover"); x.add_argument("--limit", type=int); x.add_argument("--only", nargs="*"); x.add_argument("--dry-run", action="store_true"); x.set_defaults(f=cmd_discover)
    sub.add_parser("next").set_defaults(f=cmd_next)
    x = sub.add_parser("brief"); x.add_argument("job_id"); x.set_defaults(f=cmd_brief)
    x = sub.add_parser("complete"); x.add_argument("job_id"); x.add_argument("step", choices=["fit", "company", "tailor", "analyze"]); x.set_defaults(f=cmd_complete)
    x = sub.add_parser("fail"); x.add_argument("job_id"); x.add_argument("reason"); x.set_defaults(f=cmd_fail)
    x = sub.add_parser("retry"); x.add_argument("job_id"); x.set_defaults(f=cmd_retry)
    x = sub.add_parser("status"); x.add_argument("--json", action="store_true"); x.set_defaults(f=cmd_status)
    x = sub.add_parser("run-start"); x.add_argument("--force", action="store_true")
    x.add_argument("--target", type=int, help="good jobs to find (default: good_jobs_per_run)"); x.set_defaults(f=cmd_run_start)
    sub.add_parser("run-end").set_defaults(f=cmd_run_end)
    x = sub.add_parser("usage"); x.add_argument("--run", action="store_true", help="only the current/last run"); x.set_defaults(f=cmd_usage)
    x = sub.add_parser("estimate"); x.add_argument("--jobs", type=int); x.set_defaults(f=cmd_estimate)
    x = sub.add_parser("resume"); x.add_argument("action", choices=["dump", "list"]); x.add_argument("path", nargs="?"); x.set_defaults(f=cmd_resume)
    x = sub.add_parser("review"); x.add_argument("--port", type=int, default=8765); x.add_argument("--no-browser", action="store_true"); x.set_defaults(f=cmd_review)
    sub.add_parser("sources").set_defaults(f=cmd_sources)
    sub.add_parser("suggest", help="search-plan tweaks learned from fit-check results (candidates)").set_defaults(f=cmd_suggest)
    x = sub.add_parser("companies", help="the company index: list | backfill (from earlier jobs) | share (maintainer: local -> config/)")
    x.add_argument("action", choices=["list", "backfill", "share"]); x.add_argument("names", nargs="*"); x.set_defaults(f=cmd_companies)
    x = sub.add_parser("update", help="install the latest JobPilot release (never touches profile/ or workspace/)")
    x.add_argument("--check", action="store_true", help="only say whether a newer version exists")
    x.add_argument("--rollback", action="store_true", help="undo the last update")
    x.add_argument("--force", action="store_true", help="reinstall even if up to date / in a git checkout")
    x.set_defaults(f=cmd_update)
    sub.add_parser("apply-queue").set_defaults(f=cmd_apply_queue)
    x = sub.add_parser("set-stage"); x.add_argument("job_id"); x.add_argument("stage", choices=store.ALL_STAGES); x.add_argument("--note"); x.set_defaults(f=cmd_set_stage)
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
