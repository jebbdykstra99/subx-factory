import { getBehindBy, getMergeBase, resolveRef, testMergeTree, git } from "../git.mjs";

export function runG3(ctx) {
  const { repoRoot, baseRef, config } = ctx;
  const findings = [];
  const baseSha = resolveRef(repoRoot, baseRef);

  if (!baseSha) {
    return {
      id: "G3",
      status: "warn",
      meta: { merge_tree: "unknown", behind_by: 0 },
      findings: [{ file: ".", line: 0, severity: "warn", msg: `Base ref ${baseRef} not found locally` }]
    };
  }

  const behindBy = getBehindBy(repoRoot, baseRef);
  const mergeBase = getMergeBase(repoRoot, baseRef);
  const mt = testMergeTree(repoRoot, baseRef);

  if (!mt.ok) {
    if (mt.conflicts.length > 0) {
      for (const c of mt.conflicts) {
        findings.push({
          file: c,
          line: 0,
          severity: "fail",
          msg: `Merge conflict with ${baseRef}`
        });
      }
    } else {
      findings.push({
        file: ".",
        line: 0,
        severity: "fail",
        msg: `git merge-tree failed against ${baseRef}: ${(mt.raw || "").slice(0, 200)}`
      });
    }
  } else if (behindBy > 0) {
    // Check if base moved and merge changes any pinned file
    const pinFiles = new Set((config.pins || []).map(p => p.file).filter(Boolean));
    if (pinFiles.size > 0 && mergeBase && mergeBase !== baseSha) {
      const diff = git(repoRoot, ["diff", "--name-only", mergeBase, baseSha]);
      if (diff.ok) {
        const movedFiles = diff.stdout.split("\n").filter(Boolean);
        for (const mf of movedFiles) {
          if (pinFiles.has(mf)) {
            findings.push({
              file: mf,
              line: 0,
              severity: "fail",
              msg: `Branch is behind ${baseRef} by ${behindBy} commit(s) and main changed pinned file ${mf}`
            });
          }
        }
      }
    }
    if (findings.length === 0) {
      findings.push({
        file: ".",
        line: 0,
        severity: "warn",
        msg: `Branch is behind ${baseRef} by ${behindBy} commit(s); run G4/G5/G10 on merge result`
      });
    }
  }

  const hasFail = findings.some(f => f.severity === "fail");
  return {
    id: "G3",
    status: hasFail ? "fail" : findings.length > 0 ? "warn" : "pass",
    meta: { merge_tree: mt.treeSha, behind_by: behindBy, merge_base: mergeBase },
    findings
  };
}
