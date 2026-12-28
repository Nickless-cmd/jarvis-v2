"""Synthetic reviewer of a known two-file fixture. No worker launcher or credentials."""

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys


def main():
    database, aid, projection, requirements = sys.argv[1:]
    db = Path(database).resolve()
    root = Path.cwd().resolve()
    assert db.is_relative_to(root) and Path(projection).resolve().is_relative_to(root)
    con = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        con.execute("BEGIN")
        basis = con.execute(
            "SELECT * FROM agent_review_basis WHERE reviewer_assignment_id=?", (aid,)
        ).fetchone()
        assert basis and basis["requirements_sha256"] == hashlib.sha256(requirements.encode()).hexdigest()
        out = {}
        for item in con.execute(
            "SELECT * FROM agent_artifacts WHERE run_id=? AND assignment_id=? AND owner_user_id=? "
            "AND name IN ('review_basis.json','review_diff.patch')",
            (basis["builder_run_id"], basis["builder_assignment_id"], "owner"),
        ):
            path = Path(item["path"]).resolve()
            assert path.is_relative_to(root)
            raw = path.read_bytes()
            assert hashlib.sha256(raw).hexdigest() == item["sha256"]
            out[item["name"]] = raw
    finally:
        con.close()
    manifest = json.loads(out["review_basis.json"])
    for key in ("builder_assignment_id", "builder_run_id", "diff_sha256", "requirements_sha256"):
        assert manifest[key] == basis[key]
    assert set(manifest["files"]) == {"a.txt", "ny.py"}
    assert Path(manifest["source_gitdir"]).resolve().is_relative_to(root)
    git = ["git", "--git-dir", manifest["source_gitdir"]]
    diff = subprocess.check_output(git + ["diff", "--binary", "--no-ext-diff",
                                          manifest["base_sha"] + ".." + manifest["source_sha"]])
    assert diff == out["review_diff.patch"] and hashlib.sha256(diff).hexdigest() == basis["diff_sha256"]
    tree = subprocess.check_output(git + ["rev-parse", manifest["source_sha"] + "^{tree}"])
    assert tree.decode().strip() == manifest["tree_sha"]
    for filename in manifest["files"]:
        projected = (Path(projection) / filename).read_bytes()
        source = subprocess.check_output(git + ["show", manifest["source_sha"] + ":" + filename])
        if projected != source:
            print(json.dumps({"pid": os.getpid(), "text": "DOM: changes_requested", "verified": False}))
            return
    assert (Path(projection) / "ny.py").read_text() == "print('ny')\n"
    assert (Path(projection) / "a.txt").read_text() == "linje 1\nAGENTENS linje 2\nlinje 3\n"
    print(json.dumps({"pid": os.getpid(), "verified": True, "text": "DOM: approved",
                      "sha256": basis["diff_sha256"], "files": len(manifest["files"])}))


if __name__ == "__main__":
    main()
