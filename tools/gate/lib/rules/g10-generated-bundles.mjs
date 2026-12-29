import { execSync } from "node:child_process";

export function runG10(ctx) {
  const { repoRoot, config, skipRepro } = ctx;
  const checks = config.reproChecks || [];
  const findings = [];

  if (skipRepro || checks.length === 0) {
    return { id: "G10", status: "pass", findings };
  }

  for (const check of checks) {
    const name = typeof check === "string" ? check : (check.name || check.cmd);
    const cmd = typeof check === "string" ? check : check.cmd;
    const cwd = typeof check === "object" && check.cwd ? `${repoRoot}/${check.cwd}` : repoRoot;
    try {
      execSync(cmd, { cwd, stdio: "pipe", timeout: 180000, encoding: "utf8" });
    } catch (err) {
      const out = ((err.stdout || "") + "\n" + (err.stderr || "")).trim().split("\n").slice(-6).join(" | ");
      findings.push({
        file: name,
        line: 0,
        severity: "fail",
        msg: `Generated/repro check failed (${cmd}): ${out.slice(0, 240)}`
      });
    }
  }

  return { id: "G10", status: findings.length > 0 ? "fail" : "pass", findings };
}
