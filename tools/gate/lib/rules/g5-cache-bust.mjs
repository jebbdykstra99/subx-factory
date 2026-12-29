import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { git } from "../git.mjs";

const REF_RE = /(["'`(])((?:\/|\.\/|\.\.\/)?[A-Za-z0-9_./-]+\.(?:js|mjs|css|svg|png|jpg|jpeg|webp|json|ico|woff2))\?v=([A-Za-z0-9._-]+)\1/g;

function sha256Hex(buf) {
  return crypto.createHash("sha256").update(buf).digest("hex");
}

function resolveAsset(repoRoot, referrerRel, refPath, assetRoots) {
  const clean = refPath.replace(/^\//, "");
  const candidates = [];
  if (refPath.startsWith("./") || refPath.startsWith("../")) {
    candidates.push(path.resolve(repoRoot, path.dirname(referrerRel), refPath));
  }
  for (const root of assetRoots || ["."]) {
    candidates.push(path.resolve(repoRoot, root, clean));
  }
  candidates.push(path.resolve(repoRoot, path.dirname(referrerRel), clean));
  for (const c of candidates) {
    if (fs.existsSync(c) && fs.statSync(c).isFile()) {
      return c;
    }
  }
  return null;
}

export function runG5(ctx) {
  const { repoRoot, files, baseRef, config } = ctx;
  const findings = [];
  const exts = new Set([".html", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".py", ".njk", ".ejs"]);
  const assetRoots = config.assetRoots || ["."];

  for (const rel of files) {
    const ext = path.extname(rel).toLowerCase();
    if (!exts.has(ext) || rel === "tools/gate/selftest.mjs") continue;
    const full = path.join(repoRoot, rel);
    if (!fs.existsSync(full) || !fs.statSync(full).isFile()) continue;
    const src = fs.readFileSync(full, "utf8");
    const lines = src.split("\n");

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      REF_RE.lastIndex = 0;
      let m;
      while ((m = REF_RE.exec(line)) !== null) {
        const refPath = m[2];
        const token = m[3];
        if (refPath.includes("http://") || refPath.includes("https://") || refPath.includes("$") || refPath.includes("{")) {
          continue;
        }
        const resolved = resolveAsset(repoRoot, rel, refPath, assetRoots);
        if (!resolved) {
          findings.push({
            file: rel,
            line: i + 1,
            severity: "fail",
            msg: `Cache-bust reference ${refPath}?v=${token} points to missing file`
          });
          continue;
        }
        const buf = fs.readFileSync(resolved);
        if (/^[0-9a-f]{10}$/.test(token)) {
          const actual10 = sha256Hex(buf).slice(0, 10);
          if (actual10 !== token) {
            findings.push({
              file: rel,
              line: i + 1,
              severity: "fail",
              msg: `Cache-bust ?v=${token} for ${refPath} does not match sha256[:10] (${actual10})`
            });
          }
        } else if (baseRef) {
          // Non-10-hex scheme (e.g. ?v=s10a): check if target changed vs baseRef while token stayed same
          const targetRel = path.relative(repoRoot, resolved).replace(/\\/g, "/");
          const prevTarget = git(repoRoot, ["show", `${baseRef}:${targetRel}`]);
          const prevRef = git(repoRoot, ["show", `${baseRef}:${rel}`]);
          if (prevTarget.ok && prevRef.ok) {
            const prevHash = sha256Hex(Buffer.from(prevTarget.stdout, "utf8"));
            const curHash = sha256Hex(buf);
            if (prevHash !== curHash && prevRef.stdout.includes(`${refPath}?v=${token}`)) {
              findings.push({
                file: rel,
                line: i + 1,
                severity: "fail",
                msg: `Referenced file ${targetRel} changed since ${baseRef} but cache-bust ?v=${token} was not bumped`
              });
            }
          }
        }
      }
    }
  }

  return {
    id: "G5",
    status: findings.length > 0 ? "fail" : "pass",
    findings
  };
}
