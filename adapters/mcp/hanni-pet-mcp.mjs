#!/usr/bin/env node
/**
 * Universal zero-dependency MCP Server (stdio JSON-RPC 2.0) for Hanni Agent Pet.
 * Works with any MCP-compatible AI client: Antigravity, Claude Desktop, Claude Code,
 * Cursor, Windsurf, Cline, Roo Code, Cherry Studio, Zed, OpenCode, etc.
 *
 * Requires Node.js 18+ (no npm install required).
 */

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import readline from 'node:readline';

const DEFAULT_PORT = process.env.HANNI_PET_PORT || '47621';
const BASE_URL = (process.env.HANNI_PET_URL || `http://127.0.0.1:${DEFAULT_PORT}`).replace(/\/+$/, '');
const STATE_FILE = path.join(os.homedir(), '.hanni-agent-pet', 'state.json');

const VALID_STATES = [
  'idle', 'idle-look', 'idle-wave', 'idle-laptop',
  'thinking', 'typing', 'building', 'compacting',
  'music', 'conducting', 'happy', 'notification',
  'error', 'sleeping', 'waking',
  'poke-left', 'poke-right', 'tickle', 'drag',
];

const TOOLS = [
  {
    name: 'pet_set_state',
    description: 'Change the Hanni desktop pet animation state and optional speech bubble message.',
    inputSchema: {
      type: 'object',
      properties: {
        state: {
          type: 'string',
          enum: VALID_STATES,
          description: 'Animation state to display on Hanni desktop pet.',
        },
        message: {
          type: 'string',
          description: 'Optional short status bubble text (max ~22 visible chars recommended).',
        },
        source: {
          type: 'string',
          description: 'Optional agent name label (e.g. claude, cursor, antigravity).',
        },
        durationSec: {
          type: 'number',
          description: 'Optional hold time in seconds before returning to idle.',
        },
      },
      required: ['state'],
    },
  },
  {
    name: 'pet_get_status',
    description: 'Read current Hanni desktop pet animation state and whether the local bridge is running.',
    inputSchema: { type: 'object', properties: {} },
  },
  {
    name: 'pet_reset',
    description: 'Reset Hanni desktop pet back to automatic idle mode.',
    inputSchema: { type: 'object', properties: {} },
  },
];

function writeStateFile(payload) {
  fs.mkdirSync(path.dirname(STATE_FILE), { recursive: true });
  const tmp = `${STATE_FILE}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify({ ...payload, updatedAt: Date.now() / 1000 }) + '\n', 'utf8');
  fs.renameSync(tmp, STATE_FILE);
}

async function fetchJson(endpoint, opts = {}) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 800);
  try {
    const resp = await fetch(`${BASE_URL}${endpoint}`, { ...opts, signal: ctrl.signal });
    const data = await resp.json().catch(() => ({}));
    return { ok: resp.ok, status: resp.status, data };
  } catch (err) {
    return { ok: false, status: 0, error: String(err?.message || err) };
  } finally {
    clearTimeout(timer);
  }
}

async function handleToolCall(name, args = {}) {
  if (name === 'pet_get_status') {
    const res = await fetchJson('/status');
    if (res.ok) {
      return { content: [{ type: 'text', text: JSON.stringify({ online: true, ...res.data }, null, 2) }] };
    }
    return {
      content: [{
        type: 'text',
        text: JSON.stringify({
          online: false,
          bridgeUrl: BASE_URL,
          hint: 'Start desktop pet with: python desktop/hanni_pet.py',
          validStates: VALID_STATES,
        }, null, 2),
      }],
    };
  }

  if (name === 'pet_reset') {
    const res = await fetchJson('/reset', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    if (!res.ok) {
      try { writeStateFile({ state: 'idle', source: 'mcp', message: '' }); } catch {}
    }
    return {
      content: [{ type: 'text', text: res.ok ? 'Hanni pet reset to idle.' : 'Bridge offline; wrote idle state to fallback file.' }],
    };
  }

  if (name === 'pet_set_state') {
    const state = String(args.state || '').trim();
    if (!VALID_STATES.includes(state)) {
      return {
        isError: true,
        content: [{ type: 'text', text: `Invalid state "${state}". Valid states: ${VALID_STATES.join(', ')}` }],
      };
    }
    const payload = {
      state,
      source: String(args.source || 'mcp'),
      message: String(args.message || ''),
      ...(typeof args.durationSec === 'number' && args.durationSec > 0 ? { durationSec: args.durationSec } : {}),
    };
    const res = await fetchJson('/state', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      try { writeStateFile(payload); } catch {}
      return {
        content: [{ type: 'text', text: `Bridge offline (${BASE_URL}); queued state "${state}" to ${STATE_FILE}.` }],
      };
    }
    return {
      content: [{ type: 'text', text: `Hanni pet switched to "${state}"${payload.message ? ` (${payload.message})` : ''}.` }],
    };
  }

  return { isError: true, content: [{ type: 'text', text: `Unknown tool: ${name}` }] };
}

function send(msg) {
  process.stdout.write(JSON.stringify(msg) + '\n');
}

async function processLine(line) {
  const trimmed = line.trim();
  if (!trimmed) return;
  let msg;
  try {
    msg = JSON.parse(trimmed);
  } catch {
    return;
  }
  const hasId = Object.prototype.hasOwnProperty.call(msg, 'id') && msg.id !== undefined;
  if (!hasId) return; // Ignore notifications

  const { id, method, params } = msg;
  try {
    if (method === 'initialize') {
      const reqVer = typeof params?.protocolVersion === 'string' ? params.protocolVersion : '2025-03-26';
      send({
        jsonrpc: '2.0',
        id,
        result: {
          protocolVersion: reqVer,
          capabilities: { tools: {} },
          serverInfo: { name: 'hanni-agent-pet', version: '1.0.0' },
        },
      });
      return;
    }
    if (method === 'ping') {
      send({ jsonrpc: '2.0', id, result: {} });
      return;
    }
    if (method === 'tools/list') {
      send({ jsonrpc: '2.0', id, result: { tools: TOOLS } });
      return;
    }
    if (method === 'tools/call') {
      const result = await handleToolCall(params?.name, params?.arguments);
      send({ jsonrpc: '2.0', id, result });
      return;
    }
    send({ jsonrpc: '2.0', id, error: { code: -32601, message: `Method not found: ${method}` } });
  } catch (err) {
    send({ jsonrpc: '2.0', id, error: { code: -32603, message: String(err?.message || err) } });
  }
}

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
let queue = Promise.resolve();
rl.on('line', (line) => {
  queue = queue.then(() => processLine(line));
});
