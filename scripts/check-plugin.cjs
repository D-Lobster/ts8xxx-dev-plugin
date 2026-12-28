const fs = require('fs');
const path = require('path');

const root = path.resolve(__dirname, '..');
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8')
  .replace(/^\uFEFF/, '')
  .replace(/\r\n/g, '\n')
  .trimEnd();

const errors = [];
const standard = read('RULES/CODING_STANDARD.md');
const checklist = read('RULES/REVIEW_CHECKLIST.md');
const manifest = JSON.parse(read('workflow.manifest.json'));
const pkg = JSON.parse(read('package.json'));
const version = read('VERSION');

function requireFile(file, label = file) {
  if (!fs.existsSync(path.join(root, file))) errors.push('missing ' + label + ': ' + file);
}

if (pkg.version !== version || pkg.version !== manifest.workflow_version) {
  errors.push('version mismatch: package=' + pkg.version +
    ', VERSION=' + version + ', manifest=' + manifest.workflow_version);
}

if (manifest.skills.length !== 27) {
  errors.push('expected 27 DSH skills for this release; found ' + manifest.skills.length);
}

const skillNames = new Set();
const skillSources = new Set();
for (const skill of manifest.skills) {
  if (skillNames.has(skill.name)) errors.push('duplicate skill name: ' + skill.name);
  if (skillSources.has(skill.source)) errors.push('duplicate skill source: ' + skill.source);
  skillNames.add(skill.name);
  skillSources.add(skill.source);

  if (!skill.source.startsWith('_hook_skills/')) {
    errors.push('non-DSH skill source leaked into bundle: ' + skill.source);
  }
  const file = path.join(root, skill.source, 'SKILL.md');
  if (!fs.existsSync(file)) {
    errors.push('missing skill ' + skill.name + ': ' + file);
  } else {
    const body = fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, '');
    const expectedName = 'name: ' + skill.name;
    if (!body.split(/\r?\n/).some((line) => line.trim() === expectedName)) {
      errors.push('skill name/frontmatter mismatch: ' + skill.name);
    }
  }
}

const skillsDir = path.join(root, '_hook_skills');
const packagedDirs = fs.readdirSync(skillsDir, { withFileTypes: true })
  .filter((entry) => entry.isDirectory())
  .map((entry) => '_hook_skills/' + entry.name);
for (const source of packagedDirs) {
  if (!skillSources.has(source)) errors.push('unregistered skill directory in package: ' + source);
}
for (const source of skillSources) {
  if (!packagedDirs.includes(source)) errors.push('registered skill directory missing: ' + source);
}

for (const [hook, names] of Object.entries(manifest.hooks || {})) {
  for (const name of names) {
    if (!skillNames.has(name)) errors.push('unknown hook skill ' + hook + ': ' + name);
  }
}
for (const [policy, file] of Object.entries(manifest.policies || {})) {
  requireFile(file, 'policy ' + policy);
}
for (const file of pkg.files || []) requireFile(file, 'package entry');

const checklistRules = new Set();
for (const match of checklist.matchAll(/R(\d{2})(?:-R(\d{2}))?/g)) {
  const first = Number(match[1]);
  const last = Number(match[2] || match[1]);
  for (let number = first; number <= last; number++) {
    checklistRules.add('R' + String(number).padStart(2, '0'));
  }
}
for (let i = 1; i <= 30; i++) {
  const id = 'R' + String(i).padStart(2, '0');
  if (!standard.includes('| ' + id + ' |')) errors.push('missing coding rule ' + id);
  if (!checklistRules.has(id)) errors.push('missing review checklist coverage ' + id);
}

for (const file of ['AGENTS.md', 'WORKFLOW.md', 'GPT_REMOTE.md', 'cordis.patch.yml',
  'install.ps1', 'check_preset_patch.mjs', 'scripts/audit-app.cjs',
  'scripts/check-plugin.cjs', 'scripts/test-audit.cjs']) {
  requireFile(file);
}

if (!manifest.hosts || !manifest.hosts.deepseek ||
    !manifest.hosts.deepseek.instructions ||
    !fs.existsSync(path.join(root, manifest.hosts.deepseek.instructions))) {
  errors.push('DeepSeek host instructions missing');
}
if (!manifest.hosts || !manifest.hosts.gpt ||
    !manifest.hosts.gpt.instructions ||
    !fs.existsSync(path.join(root, manifest.hosts.gpt.instructions))) {
  errors.push('GPT Remote instructions missing');
}

const patch = read('cordis.patch.yml');
if (!patch.includes('customSkillDirs') || !patch.includes("resolve('ts8xxx-dev-plugin')")) {
  errors.push('plugin-manager skill auto-registration is missing');
}
if (patch.includes('SDK V1.5–V1.6')) errors.push('stale SDK support range remains in DSH preset');

const readme = read('README.md');

if (!readme.includes('TS8001 / TS8100') || !readme.includes('SDK 1.x / 2.0.x')) {
  errors.push('README support matrix is stale');
}
if (readme.includes('SDK V1.5–V1.6')) errors.push('README contains obsolete SDK range');

const uartDir = path.join(root, '_hook_skills', 'ts800x-uart-download');
for (const obsolete of ['soft_reset.c', 'soft_reset.h']) {
  if (fs.existsSync(path.join(uartDir, obsolete))) {
    errors.push('obsolete A0/A1 software-reset sample present: ' + obsolete);
  }
}

const cacheEntries = [];
function walk(dir) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      if (entry.name === '__pycache__' || entry.name === '.pytest_cache') {
        cacheEntries.push(full);
      } else {
        walk(full);
      }
    } else if (/\.py[cod]$/.test(entry.name)) {
      cacheEntries.push(full);
    }
  }
}
// npm excludes .npmignore from the published archive.
const sourceCheckout = fs.existsSync(path.join(root, '.git'));
const ignorePresent = fs.existsSync(path.join(root, '.npmignore'));
if (sourceCheckout && !ignorePresent) errors.push('source checkout missing .npmignore');
if (ignorePresent) {
  const excludes = read('.npmignore').split('\n').map(line => line.trim());
  for (const pattern of ['__pycache__/', '*.py[cod]', '.pytest_cache/']) {
    if (!excludes.includes(pattern)) errors.push('missing npm exclusion: ' + pattern);
  }
}
if (!sourceCheckout) {
  walk(root);
  for (const entry of cacheEntries) errors.push('unexpected package cache: ' + path.relative(root, entry));
}

if (errors.length) {
  console.error(errors.map((error) => 'FAIL: ' + error).join('\n'));
  process.exitCode = 1;
} else {
  const base = require('node:path').resolve(__dirname, '..');
  const io = require('node:fs');
  const checkStatusFiles = (rel) => {
    const full = require('node:path').join(base, rel);
    const oldName = /\b(?:memory|progress|todo)(?:_template)?[.]md\b/i;
    if (oldName.test(rel)) throw Error(rel);
    if (io.statSync(full).isDirectory()) {
      for (const child of io.readdirSync(full)) checkStatusFiles(rel + '/' + child);
    } else if (/[.](md|yml|json)$/i.test(rel) && oldName.test(io.readFileSync(full, 'utf8'))) throw Error(rel);
  };
  for (const file of require('../package.json').files) checkStatusFiles(file);
  io.accessSync(base + '/TEMPLATES/PROJECT_HANDOFF_TEMPLATE.md');
  console.log('PASS: version, 27 DSH skills, hooks, R01-R30, package entries, host docs, SDK matrix and UART cleanup');
}
