import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { git } from "../git.mjs";

function sha256Buf(buf) {
  return crypto.createHash("sha256").update(buf).digest("hex");
}

function md5Buf(buf) {
  return crypto.createHash("md5").update(buf).digest("hex");
}

function normalizeLegalHtml(text) {
  return text.replace(/\?v=[0-9a-f]+/gi, "?v=<asset>");
}

export function runG4(ctx) {
  const { repoRoot, baseRef, config } = ctx;
  const findings = [];
  const pins = config.pins || [];

  for (const pin of pins) {
    const pinFile = path.join(repoRoot, pin.file);
    if (!fs.existsSync(pinFile)) {
      if (pin.optional) continue;
      findings.push({ file: pin.file, line: 0, severity: "fail", msg: `Pin file missing: ${pin.file}` });
      continue;
    }

    if (pin.type === "shell-json") {
      try {
        const data = JSON.parse(fs.readFileSync(pinFile, "utf8"));
        const dir = path.dirname(pinFile);
        for (const [name, meta] of Object.entries(data.files || {})) {
          const target = path.join(dir, name);
          if (!fs.existsSync(target)) {
            findings.push({ file: pin.file, line: 0, severity: "fail", msg: `Pinned shell file missing: ${name}` });
            continue;
          }
          const buf = fs.readFileSync(target);
          const actual = sha256Buf(buf);
          if (meta.sha256 && actual !== meta.sha256) {
            findings.push({
              file: pin.file,
              line: 0,
              severity: "fail",
              msg: `SHA-256 mismatch for ${name}: pinned ${meta.sha256.slice(0, 12)}..., actual ${actual.slice(0, 12)}...`
            });
          }
          if (typeof meta.bytes === "number" && buf.length !== meta.bytes) {
            findings.push({
              file: pin.file,
              line: 0,
              severity: "fail",
              msg: `Byte-length mismatch for ${name}: pinned ${meta.bytes}, actual ${buf.length}`
            });
          }
        }
      } catch (err) {
        findings.push({ file: pin.file, line: 0, severity: "fail", msg: `Invalid SHELL.json: ${err.message}` });
      }
    } else if (pin.type === "factory-lock") {
      try {
        const data = JSON.parse(fs.readFileSync(pinFile, "utf8"));
        for (const [name, expected] of Object.entries(data.files || {})) {
          const target = path.join(repoRoot, name);
          if (!fs.existsSync(target)) {
            findings.push({ file: pin.file, line: 0, severity: "fail", msg: `FACTORY.lock target missing: ${name}` });
            continue;
          }
          const actual = sha256Buf(fs.readFileSync(target));
          if (actual !== expected) {
            findings.push({
              file: pin.file,
              line: 0,
              severity: "fail",
              msg: `FACTORY.lock SHA-256 mismatch for ${name}: pinned ${expected.slice(0, 12)}..., actual ${actual.slice(0, 12)}...`
            });
          }
        }
      } catch (err) {
        findings.push({ file: pin.file, line: 0, severity: "fail", msg: `Invalid FACTORY.lock: ${err.message}` });
      }
    } else if (pin.type === "manifest-md5") {
      const lines = fs.readFileSync(pinFile, "utf8").split("\n");
      for (let i = 0; i < lines.length; i++) {
        const l = lines[i].trim();
        if (!l || l.startsWith("#")) continue;
        const m = l.match(/^([0-9a-f]{32})\s+(.+)$/i);
        if (!m) continue;
        const expected = m[1].toLowerCase();
        const relTarget = m[2].replace(/^\.\//, "");
        const target = path.join(repoRoot, relTarget);
        if (!fs.existsSync(target)) {
          findings.push({ file: pin.file, line: i + 1, severity: "fail", msg: `Manifest MD5 target missing: ${relTarget}` });
          continue;
        }
        const actual = md5Buf(fs.readFileSync(target));
        if (actual !== expected) {
          findings.push({
            file: pin.file,
            line: i + 1,
            severity: "fail",
            msg: `MD5 mismatch for ${relTarget}: pinned ${expected.slice(0, 10)}..., actual ${actual.slice(0, 10)}...`
          });
        }
      }
    } else if (pin.type === "legal-approvals") {
      try {
        const cur = JSON.parse(fs.readFileSync(pinFile, "utf8"));
        const entries = Array.isArray(cur.approvals) ? cur.approvals : (Array.isArray(cur) ? cur : []);
        // Verify latest hash for each target file (supports normalized_sha256 and raw sha256)
        const latestByTarget = new Map();
        for (const e of entries) {
          if (e.target) latestByTarget.set(e.target, e);
        }
        for (const [targetRel, e] of latestByTarget.entries()) {
          const targetFull = path.join(repoRoot, targetRel);
          if (!fs.existsSync(targetFull)) {
            findings.push({ file: pin.file, line: 0, severity: "fail", msg: `Legal pin target missing: ${targetRel}` });
            continue;
          }
          const rawBuf = fs.readFileSync(targetFull);
          if (e.normalized_sha256) {
            const normHash = sha256Buf(Buffer.from(normalizeLegalHtml(rawBuf.toString("utf8")), "utf8"));
            if (normHash !== e.normalized_sha256) {
              findings.push({
                file: pin.file,
                line: 0,
                severity: "fail",
                msg: `Legal normalized SHA-256 mismatch for ${targetRel}: pinned ${e.normalized_sha256.slice(0, 12)}..., actual ${normHash.slice(0, 12)}...`
              });
            }
          }
          if (e.sha256) {
            const rawHash = sha256Buf(rawBuf);
            if (rawHash !== e.sha256) {
              findings.push({
                file: pin.file,
                line: 0,
                severity: "fail",
                msg: `Legal raw SHA-256 mismatch for ${targetRel}: pinned ${e.sha256.slice(0, 12)}..., actual ${rawHash.slice(0, 12)}...`
              });
            }
          }
        }
        // Append-only check against baseRef
        if (baseRef) {
          const prevRes = git(repoRoot, ["show", `${baseRef}:${pin.file}`]);
          if (prevRes.ok && prevRes.stdout.trim()) {
            const prev = JSON.parse(prevRes.stdout);
            const prevEntries = Array.isArray(prev.approvals) ? prev.approvals : (Array.isArray(prev) ? prev : []);
            if (entries.length < prevEntries.length) {
              findings.push({
                file: pin.file,
                line: 0,
                severity: "fail",
                msg: `Approval history shrank from ${prevEntries.length} to ${entries.length} (must be append-only)`
              });
            } else {
              for (let i = 0; i < prevEntries.length; i++) {
                if (JSON.stringify(entries[i]) !== JSON.stringify(prevEntries[i])) {
                  findings.push({
                    file: pin.file,
                    line: 0,
                    severity: "fail",
                    msg: `Prior approval entry [${i}] was edited (approval history is append-only)`
                  });
                }
              }
            }
          }
        }
      } catch (err) {
        findings.push({ file: pin.file, line: 0, severity: "fail", msg: `Invalid LEGAL_APPROVALS.json: ${err.message}` });
      }
    }
  }

  const hasFail = findings.some(f => f.severity === "fail");
  return { id: "G4", status: hasFail ? "fail" : findings.length > 0 ? "warn" : "pass", findings };
}
