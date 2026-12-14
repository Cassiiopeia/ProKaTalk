#!/usr/bin/env node
// npm front door for the Python CLI: first run installs the same version from PyPI into its own environment
'use strict';

const { spawnSync } = require('child_process');
const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');

const PACKAGE_VERSION = require('../package.json').version;
const IS_WINDOWS = process.platform === 'win32';
const MINIMUM_PYTHON_CHECK = 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)';
// pip install target; CI and contributors point it at a checkout to try unpublished code
const SOURCE_OVERRIDE = process.env.PRO_KATALK_NPM_SOURCE;
const INSTALL_SPEC = SOURCE_OVERRIDE || `pro-katalk==${PACKAGE_VERSION}`;

// One environment per version, under the same home folder as the rest of the tool
function resolveRuntimeFolder() {
  const home = process.env.PRO_KATALK_HOME || path.join(os.homedir(), '.pro-katalk');
  const key = SOURCE_OVERRIDE
    ? `source-${crypto.createHash('sha1').update(SOURCE_OVERRIDE).digest('hex').slice(0, 8)}`
    : PACKAGE_VERSION;
  return path.resolve(home, 'npm-runtime', key);
}

function environmentPython(folder) {
  return IS_WINDOWS ? path.join(folder, 'Scripts', 'python.exe') : path.join(folder, 'bin', 'python');
}

// Windows looks in the current folder first, so the executable is picked from PATH here
function resolveExecutable(name) {
  if (!IS_WINDOWS) return name;
  for (const folder of (process.env.PATH || '').split(path.delimiter)) {
    if (!path.isAbsolute(folder) || path.resolve(folder) === process.cwd()) continue;
    const executable = path.join(folder, `${name}.exe`);
    if (fs.existsSync(executable)) return executable;
  }
  return null;
}

// First Python 3.10+ on PATH, as [executable, leading arguments]
function findSystemPython() {
  const candidates = IS_WINDOWS
    ? [['python'], ['py', '-3'], ['python3']]
    : [['python3'], ['python3.13'], ['python3.12'], ['python3.11'], ['python3.10'], ['python']];
  for (const [name, ...leading] of candidates) {
    const executable = resolveExecutable(name);
    if (!executable) continue;
    const probe = spawnSync(executable, [...leading, '-I', '-c', MINIMUM_PYTHON_CHECK], { stdio: 'ignore' });
    if (probe.status === 0) return [executable, leading];
  }
  return null;
}

// Same JSON shape as every pro-katalk command, so an agent can branch on the code
function failWith(code, summary, nextSteps) {
  const result = { ok: false, code, summary, data: {}, next: nextSteps, hints: [] };
  process.stdout.write(`${JSON.stringify(result, null, 2)}\n`);
  process.exit(1);
}

// Installer output goes to stderr: stdout stays one JSON object
function runInstallStep(executable, commandArguments) {
  return spawnSync(executable, commandArguments, { stdio: ['ignore', 2, 2] }).status === 0;
}

// Build beside the final folder, then rename: an interrupted or parallel first run leaves no half install
function installRuntime(runtimeFolder) {
  const systemPython = findSystemPython();
  if (!systemPython) {
    failWith('python_not_found', 'pro-katalk needs Python 3.10 or newer on PATH', [
      IS_WINDOWS ? 'winget install Python.Python.3.13' : 'brew install python',
      'Run the same command again',
    ]);
  }
  const [executable, leading] = systemPython;
  const stagingFolder = `${runtimeFolder}.tmp-${process.pid}`;
  process.stderr.write(`pro-katalk: first run, installing ${INSTALL_SPEC} (one time)\n`);
  fs.mkdirSync(path.dirname(runtimeFolder), { recursive: true });

  const isInstalled =
    runInstallStep(executable, [...leading, '-I', '-m', 'venv', stagingFolder]) &&
    runInstallStep(environmentPython(stagingFolder), ['-I', '-m', 'pip', 'install', '--disable-pip-version-check', '--quiet', INSTALL_SPEC]);
  if (!isInstalled) {
    fs.rmSync(stagingFolder, { recursive: true, force: true });
    failWith('install_failed', `Could not install ${INSTALL_SPEC}; the pip error is above`, [
      ...(IS_WINDOWS ? [] : ['brew install sqlcipher']),
      'Check the network, then run the same command again',
    ]);
  }
  publishRuntime(stagingFolder, runtimeFolder);
}

function publishRuntime(stagingFolder, runtimeFolder) {
  // A folder without a working Python is left over from a removed or upgraded Python
  if (!fs.existsSync(environmentPython(runtimeFolder))) fs.rmSync(runtimeFolder, { recursive: true, force: true });
  try {
    fs.renameSync(stagingFolder, runtimeFolder);
  } catch (error) {
    // Another first run finished earlier
    fs.rmSync(stagingFolder, { recursive: true, force: true });
    if (!fs.existsSync(environmentPython(runtimeFolder))) throw error;
  }
}

function main() {
  const runtimeFolder = resolveRuntimeFolder();
  if (!fs.existsSync(environmentPython(runtimeFolder))) installRuntime(runtimeFolder);
  // -I keeps modules in the current folder and PYTHON* variables out; -m survives the rename above
  const run = spawnSync(
    environmentPython(runtimeFolder),
    ['-I', '-X', 'utf8', '-m', 'pro_katalk.cli.main', ...process.argv.slice(2)],
    { stdio: 'inherit' },
  );
  if (run.error) failWith('runtime_unusable', `Could not start ${runtimeFolder}`, ['Delete that folder and run the command again']);
  process.exit(run.status === null ? 1 : run.status);
}

main();
