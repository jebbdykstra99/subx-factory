import fs from "node:fs";
import path from "node:path";

export function runG1(ctx) {
  const { repoRoot, files, config } = ctx;
  const exts = new Set(config.textExtensions || []);
  const findings = [];

  for (const rel of files) {
    const ext = path.extname(rel).toLowerCase();
    if (!exts.has(ext)) continue;
    const full = path.join(repoRoot, rel);
    if (!fs.existsSync(full) || !fs.statSync(full).isFile()) continue;
    const buf = fs.readFileSync(full);
    let line = 1;
    let fileHits = 0;
    for (let i = 0; i < buf.length; i++) {
      const b = buf[i];
      if (b === 0x0a) {
        line++;
        continue;
      }
      if ((b < 0x20 && b !== 0x09 && b !== 0x0d) || b === 0x7f) {
        const hex = "0x" + b.toString(16).padStart(2, "0");
        findings.push({
          file: rel,
          line,
          severity: "fail",
          msg: `Control byte ${hex} found in source file`
        });
        fileHits++;
        if (fileHits >= 10) break;
      }
    }
  }

  return {
    id: "G1",
    status: findings.length > 0 ? "fail" : "pass",
    findings
  };
}
