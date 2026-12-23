"""Copy what the M1-planning workflows hold only in their journals into plain files beside their outputs.

    python docs/build/m1-planning/snapshot_journals.py

Safe to run at any time, as often as wanted: it only reads the journals and rewrites its own three files.
- inputs/critics-findings.json   the gather critics' findings (input to the fix step)
- errata/fold-results.json       every fold:* and check:* agent's report, plus all cross-section notes
- progress.json                  per workflow: which agents finished, which were running, which never started
A workflow resumed in another session can't replay its journal, so these files are the durable record.
"""
import json
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
SESSION = Path(r"C:\Users\david\.claude\projects\c--repos-VoxPop\0d2c1463-8958-40b1-975b-1859db45a4c0")
RUNS = {"gather": "wf_9d60d677-729", "fold": "wf_bccbe317-0da", "spec_v2": "wf_87b689f7-0d3"}


def read(run):
    path = SESSION / "subagents" / "workflows" / run / "journal.jsonl"
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    labels, results, last_start = {}, {}, {}
    for e in events:
        if e.get("type") == "started":
            labels[e.get("key")] = e.get("label")
            last_start[e.get("label")] = e.get("key")
        elif e.get("type") == "result":
            results[labels.get(e.get("key"), "?")] = e.get("result", e.get("value"))
    running = sorted(lab for lab, key in last_start.items() if lab not in results)
    return results, running


def main():
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    progress = {"written": now}
    gather, g_running = read(RUNS["gather"])
    fold, f_running = read(RUNS["fold"])

    critics = {lab.split(":", 1)[1]: (res or {}).get("findings", []) for lab, res in gather.items() if lab.startswith("critic:")}
    (HERE / "inputs" / "critics-findings.json").write_text(
        json.dumps({"written": now, "findings": critics}, indent=1, ensure_ascii=False), encoding="utf-8")

    reports = {lab: res for lab, res in fold.items() if lab.startswith(("fold:", "check:", "assemble", "review:", "fix:"))}
    cross = []
    for lab, res in reports.items():
        for note in (res or {}).get("cross_section", []) or []:
            cross.append({"from": lab, **note})
    (HERE / "errata" / "fold-results.json").write_text(
        json.dumps({"written": now, "reports": reports, "cross_section_notes": cross}, indent=1, ensure_ascii=False),
        encoding="utf-8")

    runs = {"gather": (gather, g_running), "fold": (fold, f_running)}
    if (SESSION / "subagents" / "workflows" / RUNS["spec_v2"] / "journal.jsonl").exists():
        v2, v2_running = read(RUNS["spec_v2"])
        runs["spec_v2"] = (v2, v2_running)
        (HERE / "spec-v2").mkdir(exist_ok=True)
        (HERE / "spec-v2" / "agent-results.json").write_text(
            json.dumps({"written": now, "results": v2}, indent=1, ensure_ascii=False), encoding="utf-8")
    for name, (res, running) in runs.items():
        progress[name] = {"run": RUNS[name], "finished": sorted(res), "running_or_cut_off": running}
    (HERE / "progress.json").write_text(json.dumps(progress, indent=1), encoding="utf-8")

    print(f"critics: {', '.join(f'{k} {len(v)}' for k, v in critics.items()) or 'none yet'}")
    print(f"fold reports: {len(reports)}; cross-section notes: {len(cross)}")
    for name in runs:
        p = progress[name]
        print(f"{name}: {len(p['finished'])} finished; running or cut off: {', '.join(p['running_or_cut_off']) or 'none'}")


if __name__ == "__main__":
    main()
