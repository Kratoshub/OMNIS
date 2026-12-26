#!/usr/bin/env node
/**
 * Cross-platform PyInstaller sidecar builder for OMNIS Desktop (Windows, macOS, Linux).
 * Replaces platform-specific shell wrappers so `npm run build:backend` works identically
 * on Windows x64, macOS Apple Silicon (arm64), macOS Intel (x64), and Linux.
 */
import { execFileSync, spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const repositoryRoot = path.resolve(__dirname, "..", "..");
const isWin = process.platform === "win32";

function resolvePythonExecutable() {
  const explicit = (process.env.OMNIS_BUILD_PYTHON || "").trim();
  if (explicit) return explicit;

  const venvRel = isWin
    ? path.join(".venv", "Scripts", "python.exe")
    : path.join(".venv", "bin", "python");

  const localVenv = path.join(repositoryRoot, venvRel);
  if (fs.existsSync(localVenv)) return localVenv;

  try {
    const commonGitDir = execFileSync("git", ["-C", repositoryRoot, "rev-parse", "--git-common-dir"], {
      encoding: "utf-8",
      stdio: ["ignore", "pipe", "ignore"],
    }).trim();
    if (commonGitDir) {
      const resolvedGitDir = path.isAbsolute(commonGitDir)
        ? commonGitDir
        : path.resolve(repositoryRoot, commonGitDir);
      const sharedVenv = path.join(path.dirname(resolvedGitDir), venvRel);
      if (fs.existsSync(sharedVenv)) return sharedVenv;
    }
  } catch {
    // Ignore when building outside a git worktree.
  }

  return isWin ? "python" : "python3";
}

const pythonExecutable = resolvePythonExecutable();
const backendDistRoot = path.join(repositoryRoot, "desktop", "backend-dist");
const backendOutput = path.join(backendDistRoot, "omnis-backend");

if (fs.existsSync(backendOutput)) {
  fs.rmSync(backendOutput, { recursive: true, force: true });
}

const dataSep = path.delimiter; // ";" on Windows, ":" on macOS/Linux
const omnisUiPath = path.join(repositoryRoot, "app", "omnis_ui");
const omnisLogoPath = path.join(repositoryRoot, "assets", "omnis-logo.png");
const omnisOfficialLogoPath = path.join(repositoryRoot, "assets", "brand", "omnis-logo-official-1024.png");
const workPath = path.join(os.tmpdir(), "omnis-pyinstaller-work");
const specPath = path.join(os.tmpdir(), "omnis-pyinstaller-spec");

const pyiArgs = [
  "-m",
  "PyInstaller",
  "--clean",
  "--noconfirm",
  "--onedir",
  "--name",
  "omnis-backend",
  "--distpath",
  backendDistRoot,
  "--workpath",
  workPath,
  "--specpath",
  specPath,
  "--add-data",
  `${omnisUiPath}${dataSep}${path.join("app", "omnis_ui")}`,
  "--add-data",
  `${omnisLogoPath}${dataSep}assets`,
];

if (fs.existsSync(omnisOfficialLogoPath)) {
  pyiArgs.push("--add-data", `${omnisOfficialLogoPath}${dataSep}${path.join("assets", "brand")}`);
}

pyiArgs.push(
  "--collect-all",
  "certifi",
  "--collect-all",
  "fastapi",
  "--collect-all",
  "httpcore",
  "--collect-all",
  "httpx",
  "--collect-all",
  "PIL",
  "--collect-all",
  "pydantic",
  "--collect-all",
  "pydantic_settings",
  "--collect-all",
  "pypdf",
  "--collect-all",
  "sqlalchemy",
  "--collect-all",
  "uvicorn",
  "--hidden-import",
  "uvicorn.logging",
  "--hidden-import",
  "uvicorn.loops.auto",
  "--hidden-import",
  "uvicorn.protocols.http.auto",
  "--hidden-import",
  "uvicorn.protocols.http.h11_impl",
  "--hidden-import",
  "uvicorn.protocols.http.httptools_impl",
  "--hidden-import",
  "uvicorn.lifespan.on",
  "--collect-submodules",
  "app",
  path.join("scripts", "start_backend.py"),
);

console.log(`[build-backend] Building OMNIS sidecar on ${process.platform}/${process.arch} using ${pythonExecutable}`);
const result = spawnSync(pythonExecutable, pyiArgs, {
  cwd: repositoryRoot,
  stdio: "inherit",
});

if (result.error) {
  console.error(`[build-backend] Failed to spawn Python (${pythonExecutable}): ${result.error.message}`);
  process.exit(1);
}
if (result.status !== 0) {
  process.exit(result.status ?? 1);
}

const backendExecutable = path.join(backendOutput, isWin ? "omnis-backend.exe" : "omnis-backend");
if (!fs.existsSync(backendExecutable)) {
  console.error(`[build-backend] FATAL: PyInstaller completed without producing ${backendExecutable}`);
  process.exit(1);
}
if (!isWin) {
  fs.chmodSync(backendExecutable, 0o755);
}

const sizeMb = (fs.statSync(backendExecutable).size / (1024 * 1024)).toFixed(2);
console.log(`[build-backend] Built OMNIS backend sidecar: ${backendExecutable} (${sizeMb} MB)`);
