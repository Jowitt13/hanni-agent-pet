// Minimal OpenCode plugin for Hanni Agent Pet.
// Copy to ~/.config/opencode/plugins/hanni-pet.js or <project>/.opencode/plugins/hanni-pet.js

const PORT = process.env.HANNI_PET_PORT || '47621';
const URL = (process.env.HANNI_PET_URL || `http://127.0.0.1:${PORT}`).replace(/\/+$/, '');

async function pushState(state, message = '', durationSec) {
  try {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), 350);
    await fetch(`${URL}/state`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        state,
        source: 'opencode',
        message,
        ...(durationSec ? { durationSec } : {}),
      }),
      signal: ctrl.signal,
    });
    clearTimeout(t);
  } catch {}
}

export const HanniPetPlugin = async () => ({
  event: async ({ event }) => {
    const type = String(event?.type || '');
    if (type === 'session.busy' || type === 'message.updated') {
      await pushState('thinking');
    } else if (type === 'session.idle') {
      await pushState('happy', 'done!', 4.5);
    } else if (type === 'session.error') {
      await pushState('error', 'error', 5.0);
    } else if (type === 'session.compacted') {
      await pushState('compacting', 'compacting...', 3.0);
    }
  },
  'tool.execute.before': async (input) => {
    const tool = String(input?.tool || '').toLowerCase();
    if (tool.includes('bash') || tool.includes('shell')) {
      await pushState('building', tool);
    } else if (tool.includes('edit') || tool.includes('write') || tool.includes('patch')) {
      await pushState('typing', tool);
    } else {
      await pushState('thinking', tool);
    }
  },
});
