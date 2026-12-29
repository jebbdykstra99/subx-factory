import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export function git(cwd, args, opts = {}) {
  try {
    const out = execFileSync("git", args, {
      cwd,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "pipe"],
      maxBuffer: 32 * 1024 * 1024,
      ...opts
    });
    return { ok: true, stdout: out, stderr: "", status: 0 };
  } catch (err) {
    return {
      ok: false,
      stdout: err.stdout ? String(err.stdout) : "",
      stderr: err.stderr ? String(err.stderr) : String(err.message),
      status: typeof err.status === "number" ? err.status : 1
    };
  }
}

export function getHeadSha(cwd) {
  const r = git(cwd, ["rev-parse", "HEAD"]);
  return r.ok ? r.stdout.trim() : "unknown";
}

export function resolveRef(cwd, ref) {
  const r = git(cwd, ["rev-parse", "--verify", ref]);
  return r.ok ? r.stdout.trim() : null;
}

export function getMergeBase(cwd, baseRef) {
  const r = git(cwd, ["merge-base", baseRef, "HEAD"]);
  return r.ok ? r.stdout.trim() : null;
}

export function getBehindBy(cwd, baseRef) {
  const r = git(cwd, ["rev-list", "--count", `HEAD..${baseRef}`]);
  return r.ok ? parseInt(r.stdout.trim(), 10) || 0 : 0;
}

export function getTrackedFiles(cwd) {
  const r = git(cwd, ["ls-files", "-z"]);
  if (!r.ok) return [];
  return r.stdout.split("\0").filter(Boolean);
}

export function getStagedFiles(cwd) {
  const r = git(cwd, ["diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"]);
  if (!r.ok) return [];
  return r.stdout.split("\0").filter(Boolean);
}

export function getChangedFiles(cwd, baseRef) {
  const r = git(cwd, ["diff", "--name-only", "--diff-filter=ACMR", `${baseRef}...HEAD`, "-z"]);
  if (!r.ok) return [];
  return r.stdout.split("\0").filter(Boolean);
}

export function getAddedLinesByFile(cwd, baseRef, staged = false) {
  const args = staged
    ? ["diff", "--cached", "-U0", "--no-color"]
    : ["diff", "-U0", "--no-color", `${baseRef}...HEAD`];
  const r = git(cwd, args);
  if (!r.ok) return new Map();
  const map = new Map();
  let curFile = null;
  let curLine = 0;
  for (const line of r.stdout.split("\n")) {
    if (line.startsWith("+++ b/")) {
      curFile = line.slice(6);
      if (!map.has(curFile)) map.set(curFile, []);
    } else if (line.startsWith("@@ ")) {
      const m = line.match(/\+(\d+)(?:,(\d+))?/);
      if (m) curLine = parseInt(m[1], 10);
    } else if (line.startsWith("+") && !line.startsWith("+++")) {
      if (curFile) {
        map.get(curFile).push({ line: curLine, text: line.slice(1) });
      }
      curLine++;
    }
  }
  return map;
}

export function testMergeTree(cwd, baseRef) {
  const r = git(cwd, ["merge-tree", "--write-tree", baseRef, "HEAD"]);
  if (r.ok) {
    const treeSha = r.stdout.trim().split("\n")[0].trim();
    return { ok: true, treeSha, conflicts: [] };
  }
  const combined = (r.stdout + "\n" + r.stderr).split("\n");
  const conflicts = [];
  for (const l of combined) {
    const m = l.match(/^CONFLICT \([^)]+\):.*?(?:in|at) (.+)$/);
    if (m) conflicts.push(m[1].trim());
  }
  return { ok: false, treeSha: "conflict", conflicts, raw: combined.slice(0, 20).join("\n") };
}

export function withTempMergeWorktree(cwd, baseRef, fn) {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "subx-gate-merge-"));
  const baseSha = resolveRef(cwd, baseRef) || getHeadSha(cwd);
  const headSha = getHeadSha(cwd);
  const add = git(cwd, ["worktree", "add", "--detach", tmpDir, baseSha]);
  if (!add.ok) {
    fs.rmSync(tmpDir, { recursive: true, force: true });
    return { ok: false, error: "worktree add failed: " + add.stderr };
  }
  try {
    if (baseSha !== headSha) {
      const m = git(tmpDir, [
        "-c", "user.name=SubX Gate",
        "-c", "user.email=gate@subx.local",
        "merge", "--no-commit", "--no-ff", headSha
      ]);
      if (!m.ok) {
        const st = git(tmpDir, ["diff", "--name-only", "--diff-filter=U"]);
        const conflicts = st.ok ? st.stdout.trim().split("\n").filter(Boolean) : [];
        return { ok: false, conflict: true, conflicts, error: m.stderr || m.stdout };
      }
    }
    for (const nm of ["node_modules", "app/node_modules", "functions/node_modules", "arena-functions/node_modules"]) {
      const srcNm = path.join(cwd, nm);
      const dstNm = path.join(tmpDir, nm);
      if (fs.existsSync(srcNm) && !fs.existsSync(dstNm) && fs.existsSync(path.dirname(dstNm))) {
        try { fs.symlinkSync(srcNm, dstNm, "dir"); } catch {}
      }
    }
    const result = fn(tmpDir);
    return { ok: true, result };
  } finally {
    git(cwd, ["worktree", "remove", "--force", tmpDir]);
    if (fs.existsSync(tmpDir)) fs.rmSync(tmpDir, { recursive: true, force: true });
  }
}
