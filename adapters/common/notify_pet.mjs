#!/usr/bin/env node
// Zero-dependency Node.js 18+ notifier for Hanni Agent Pet.
// Usage: node notify_pet.mjs <state|reset> [--source name] [--message text] [--duration sec]

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const DEFAULT_PORT = process.env.HANNI_PET_PORT || '47621';
const BASE_URL = (process.env.HANNI_PET_URL || `http://127.0.0.1:${DEFAULT_PORT}`).replace(/\/+$/, '');
const STATE_FILE = path.join(os.homedir(), '.hanni-agent-pet', 'state.json');

function parseArgs(argv) {
  const out = { state: '', source: '', message: '', durationSec: undefined, strict: false };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--source' && argv[i + 1]) out.source = argv[++i];
    else if (a === '--message' && argv[i + 1]) out.message = argv[++i];
    else if (a === '--duration' && argv[i + 1]) out.durationSec = Number(argv[++i]);
    else if (a === '--strict') out.strict = true;
    else if (!out.state && !a.startsWith('--')) out.state = a;
  }
  return out;
}

function writeFallback(payload) {
  try {
    fs.mkdirSync(path.dirname(STATE_FILE), { recursive: true });
    const tmp = `${STATE_FILE}.tmp`;
    fs.writeFileSync(tmp, JSON.stringify({ ...payload, updatedAt: Date.now() / 1000 }) + '\n', 'utf8');
    fs.renameSync(tmp, STATE_FILE);
  } catch {}
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (!args.state) return;

  const isReset = args.state.toLowerCase() === 'reset';
  const endpoint = isReset ? '/reset' : '/state';
  const body = isReset
    ? {}
    : {
        state: args.state,
        source: args.source,
        message: args.message,
        ...(Number.isFinite(args.durationSec) ? { durationSec: args.durationSec } : {}),
      };

  let ok = false;
  try {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), 450);
    const resp = await fetch(`${BASE_URL}${endpoint}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: ctrl.signal,
    });
    clearTimeout(t);
    ok = resp.ok;
  } catch {}

  if (!ok) {
    writeFallback(isReset ? { state: 'idle', source: args.source, message: '' } : body);
  }
  if (!ok && args.strict) process.exit(1);
}

main().catch(() => {});
