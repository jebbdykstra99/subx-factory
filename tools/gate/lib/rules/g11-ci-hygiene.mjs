import fs from "node:fs";
import path from "node:path";

const SHA_RE = /^[^@\s]+@[0-9a-f]{40}$/;

function* iterSteps(lines) {
  const idx = [];
  for (let i = 0; i < lines.length; i++) {
    if (/^\s*- /.test(lines[i])) idx.push(i);
  }
  for (const i of idx) {
    const ind = lines[i].length - lines[i].trimStart().length;
    let j = i + 1;
    while (j < lines.length && (!lines[j].trim() || (lines[j].length - lines[j].trimStart().length) > ind)) {
      j++;
    }
    yield { startLine: i + 1, block: lines.slice(i, j).join("\n") };
  }
}

export function runG11(ctx) {
  const { repoRoot, files } = ctx;
  const findings = [];
  const wfFiles = files.filter(f => /^\.github\/workflows\/[^/]+\.ya?ml$/.test(f));

  let anyUploadsGateReport = false;

  for (const rel of wfFiles) {
    const full = path.join(repoRoot, rel);
    if (!fs.existsSync(full) || !fs.statSync(full).isFile()) continue;
    const content = fs.readFileSync(full, "utf8");
    const lines = content.split("\n");

    if (content.includes("gate-report.json") && content.includes("upload-artifact")) {
      anyUploadsGateReport = true;
    }

    for (let i = 0; i < lines.length; i++) {
      const l = lines[i];
      const lineNum = i + 1;

      const usesM = l.match(/^\s*(?:- )?uses:\s*(\S+)/);
      if (usesM) {
        const ref = usesM[1].replace(/^["']|["']$/g, "");
        if (!ref.startsWith("./") && !SHA_RE.test(ref)) {
          findings.push({
            file: rel, line: lineNum, severity: "fail",
            msg: `Action not pinned to a 40-char SHA: ${ref}`
          });
        }
      }

      if (/\bnpm\s+(install|i)\b/.test(l) && !l.trimStart().startsWith("#")) {
        findings.push({
          file: rel, line: lineNum, severity: "fail",
          msg: "Bare npm install/i in workflow (use npm ci)"
        });
      }

      const nodeM = l.match(/node-version:\s*['"]?(\d+)/);
      if (nodeM && parseInt(nodeM[1], 10) < 22) {
        findings.push({
          file: rel, line: lineNum, severity: "fail",
          msg: `node-version ${nodeM[1]} < 22`
        });
      }
    }

    for (const { startLine, block } of iterSteps(lines)) {
      if (/uses:\s*actions\/checkout@/.test(block) && !/persist-credentials:\s*false/.test(block)) {
        findings.push({
          file: rel, line: startLine, severity: "fail",
          msg: "actions/checkout without persist-credentials: false"
        });
      }
    }
  }

  if (wfFiles.length > 0 && !anyUploadsGateReport && !ctx.stagedOnly) {
    findings.push({
      file: ".github/workflows",
      line: 0,
      severity: "warn",
      msg: "No workflow uploads gate-report.json as an artifact"
    });
  }

  const hasFail = findings.some(f => f.severity === "fail");
  return {
    id: "G11",
    status: hasFail ? "fail" : findings.length > 0 ? "warn" : "pass",
    findings
  };
}
