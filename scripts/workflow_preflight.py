#!/usr/bin/env python3
"""PocketPro workflow preflight (Deo 2026-12-27, standard 11).

One command before the ONE approval card: verify manifest blobs,
compile every Python file, syntax-check every shell script, scan
the batch files for real-looking secrets, and read the batch
checklist percent -- all counts dynamic from the actual tree, never
hardcoded. Ready means the only unchecked boxes left are merge go,
live proof, and reclaim-last. A timed-out card then costs one tap
to renew, not a re-verification.

Usage:
    python scripts/workflow_preflight.py --manifest <manifest.txt> \
        --checklist BUILD_CHECKLIST.md --section "optimized workflow" \
        --folder "/d/2024 RESET/dvoid-WhiteLabelRag/whitelabel-rag"
    python scripts/workflow_preflight.py --manifest m.txt --json
"""
import argparse
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
import time

ALLOWED_UNCHECKED = ("merge", "live proof", "reclaim")
PLACEHOLDER_WORDS = ("placeholder", "example", "your-", "your_", "xxx",
                     "test", "stub", "changeme", "replace", "<", "${")
SECRET_RE = re.compile(
    r"""(?i)(api[_-]?key|secret|token|password)\s*=\s*['"]([^'"]{12,})['"]""")


def git_blob_sha(path):
    """Git blob SHA of a file, same value `git hash-object` prints."""
    data = pathlib.Path(path).read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def verify_manifest(root, manifest_path):
    """Compare every manifest line `path sha` against the tree."""
    root = pathlib.Path(root)
    matched, mismatched, missing = [], [], []
    for line in pathlib.Path(manifest_path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.rsplit(None, 1)
        if len(parts) != 2:
            mismatched.append(line)
            continue
        rel, want = parts
        target = root / rel
        if not target.is_file():
            missing.append(rel)
        elif git_blob_sha(target) == want:
            matched.append(rel)
        else:
            mismatched.append(rel)
    return {"matched": matched, "mismatched": mismatched,
            "missing": missing, "total": len(matched) + len(mismatched)
            + len(missing)}


def parse_checklist(text, section=""):
    """Checked/total/percent dynamic from checkbox lines.

    With `section`, only the batch section whose heading contains it
    (case-insensitive) is counted, up to the next top-level heading.
    """
    if section:
        lines = text.splitlines()
        start = None
        for i, line in enumerate(lines):
            if line.startswith("# ") and section.lower() in line.lower():
                start = i
                break
        if start is None:
            return {"checked": 0, "total": 0, "percent": 0,
                    "unchecked": [f"section not found: {section}"]}
        end = len(lines)
        for i in range(start + 1, len(lines)):
            if lines[i].startswith("# "):
                end = i
                break
        text = "\n".join(lines[start:end])
    checked = len(re.findall(r"^- \[x\]", text, re.M | re.I))
    unchecked = re.findall(r"^- \[ \] (.+)$", text, re.M)
    total = checked + len(unchecked)
    return {"checked": checked, "total": total,
            "percent": round(100 * checked / total) if total else 0,
            "unchecked": [u.strip() for u in unchecked]}


def compile_tree(root, dirs=("app", "scripts", "tests", "backend")):
    """Compile every .py under the given dirs; count is dynamic."""
    root = pathlib.Path(root)
    errors, count = [], 0
    for d in dirs:
        base = root / d
        if not base.is_dir():
            continue
        for f in sorted(base.rglob("*.py")):
            if "__pycache__" in f.parts:
                continue
            count += 1
            try:
                compile(f.read_bytes(), str(f), "exec")
            except SyntaxError as e:
                errors.append(f"{f.relative_to(root)}:{e.lineno} {e.msg}")
    return {"compiled": count, "errors": errors}


def shell_syntax(root):
    """bash -n every *.sh in the tree (dynamic count)."""
    root = pathlib.Path(root)
    bash = shutil.which("bash")
    scripts = [f for f in sorted(root.rglob("*.sh"))
               if "__pycache__" not in f.parts and "node_modules" not in f.parts]
    if not bash:
        return {"checked": 0, "errors": [], "note": "bash not found, skipped"}
    errors = []
    for f in scripts:
        r = subprocess.run([bash, "-n", str(f)], capture_output=True,
                           text=True, timeout=30)
        if r.returncode != 0:
            errors.append(f"{f.relative_to(root)}: {r.stderr.strip()[:200]}")
    return {"checked": len(scripts), "errors": errors}


def secret_scan(root, rel_paths):
    """Flag real-looking secret assignments in the batch files only.

    Placeholders/examples/test stubs are allowed; real keys live in
    the local .env, never in the repo.
    """
    root = pathlib.Path(root)
    hits = []
    for rel in rel_paths:
        target = root / rel
        if not target.is_file():
            continue
        text = target.read_text(errors="ignore")
        for m in SECRET_RE.finditer(text):
            value = m.group(2)
            if any(w in value.lower() for w in PLACEHOLDER_WORDS):
                continue
            hits.append(f"{rel}: {m.group(1)} assignment looks real")
    return hits


def live_proof_lines(folder):
    """Exact Git Bash live-proof lines, one line at a time."""
    return [f'cd "{folder}"', "git pull origin main", "./start.sh --build"]


def preflight(root, manifest=None, checklist=None, section="", folder=""):
    started = time.time()
    root = pathlib.Path(root)
    manifest_result = (verify_manifest(root, manifest) if manifest
                       else {"matched": [], "mismatched": [], "missing": [],
                             "total": 0})
    batch_files = (manifest_result["matched"] + manifest_result["mismatched"])
    checklist_result = (parse_checklist(
        pathlib.Path(checklist).read_text(), section) if checklist
        else {"checked": 0, "total": 0, "percent": 0, "unchecked": []})
    blocking_unchecked = [
        u for u in checklist_result["unchecked"]
        if not any(k in u.lower() for k in ALLOWED_UNCHECKED)]
    compiled = compile_tree(root)
    shell = shell_syntax(root)
    secrets = secret_scan(root, batch_files)
    test_files = len([f for f in (root / "tests").rglob("test_*.py")
                      if "__pycache__" not in f.parts]) \
        if (root / "tests").is_dir() else 0
    blockers = (manifest_result["mismatched"] + manifest_result["missing"]
                + compiled["errors"] + shell["errors"] + secrets
                + blocking_unchecked)
    return {
        "ready": not blockers,
        "blockers": blockers,
        "manifest": {k: (len(v) if isinstance(v, list) else v)
                     for k, v in manifest_result.items()},
        "checklist": checklist_result,
        "compiled_py": compiled["compiled"],
        "shell_checked": shell["checked"],
        "test_files": test_files,
        "secret_hits": secrets,
        "approvals_needed": 1,
        "live_proof": live_proof_lines(folder) if folder else [],
        "elapsed_s": round(time.time() - started, 2),
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", default=".")
    p.add_argument("--manifest")
    p.add_argument("--checklist")
    p.add_argument("--section", default="")
    p.add_argument("--folder", default="")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    result = preflight(a.root, a.manifest, a.checklist, a.section, a.folder)
    if a.json:
        print(json.dumps(result, indent=2))
    else:
        m, c = result["manifest"], result["checklist"]
        print("READY for one approval" if result["ready"]
              else "NOT READY")
        print(f"manifest blobs {m['matched']}/{m['total']} matched, "
              f"{m['mismatched']} mismatched, {m['missing']} missing")
        print(f"checklist {c['checked']}/{c['total']} = {c['percent']}% "
              f"unchecked: {'; '.join(c['unchecked']) or 'none'}")
        print(f"compiled {result['compiled_py']} py, "
              f"bash -n {result['shell_checked']} sh, "
              f"{result['test_files']} test files, "
              f"secret hits {len(result['secret_hits'])}, "
              f"{result['elapsed_s']}s")
        for b in result["blockers"]:
            print(f"BLOCKER: {b}")
        if result["live_proof"]:
            print("Live proof, Git Bash one line at a time:")
            for line in result["live_proof"]:
                print(line)
    return 0 if result["ready"] else 2


if __name__ == "__main__":
    sys.exit(main())
