// Erzeugt dist/sw.js mit versionierter Precache-Liste (nach `vite build`).
import { createHash } from 'node:crypto';
import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const scriptDir = fileURLToPath(new URL('.', import.meta.url));
const dist = join(scriptDir, '..', 'dist');

if (!existsSync(dist)) {
  console.error('dist/ nicht gefunden – zuerst `vite build` ausführen.');
  process.exit(1);
}

function walk(dir, base = dir) {
  const out = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const full = join(dir, entry.name);
    if (entry.isDirectory()) out.push(...walk(full, base));
    else if (entry.isFile()) out.push(full.slice(base.length + 1).split('\\').join('/'));
  }
  return out;
}

const files = walk(dist)
  .filter((f) => f !== 'sw.js')
  .sort();

const hash = createHash('sha256');
for (const f of files) {
  const st = statSync(join(dist, f));
  hash.update(`${f}:${st.size}`);
}
const version = hash.digest('hex').slice(0, 12);

const precache = [...new Set(['/index.html', ...files.map((f) => `/${f}`)])];
const template = readFileSync(join(scriptDir, 'sw.template.js'), 'utf8');
const output = template
  .replace('__VERSION__', version)
  .replace('__PRECACHE__', JSON.stringify(precache));

writeFileSync(join(dist, 'sw.js'), output);
console.log(`sw.js geschrieben: Version ${version}, ${precache.length} Dateien im Precache`);
