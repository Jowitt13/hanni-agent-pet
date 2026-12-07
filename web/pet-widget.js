/* Hanni Agent Pet — Embeddable Web / OBS Sprite Widget (zero dependencies). */
(function (global) {
  'use strict';

  class HanniPetWidget {
    constructor(mountEl, options = {}) {
      this.mountEl = mountEl;
      this.spritesBase = (options.spritesBase || '/assets/sprites').replace(/\/+$/, '');
      this.bridgeBase = options.bridgeBase !== undefined ? options.bridgeBase : '';
      this.scale = Number(options.scale || 1.25);
      this.inkColor = options.inkColor || '#dde3f0';
      this.onStateChange = typeof options.onStateChange === 'function' ? options.onStateChange : null;

      this.manifest = null;
      this.currentKey = 'idle';
      this.frame = 0;
      this.timer = null;
      this.pollTimer = null;
      this.bridgeConnected = false;
      this.clicks = [];
      this.reactionUntil = 0;
      this.dragging = false;
      this.manualKey = null;
      this.lastMessage = '';

      this._buildDom();
    }

    _buildDom() {
      this.mountEl.innerHTML = '';
      this.root = document.createElement('div');
      this.root.className = 'hanni-pet-stage';
      this.root.style.position = 'relative';
      this.root.style.display = 'inline-flex';
      this.root.style.flexDirection = 'column';
      this.root.style.alignItems = 'center';
      this.root.style.userSelect = 'none';

      this.bubble = document.createElement('div');
      this.bubble.className = 'hanni-pet-bubble';
      this.bubble.style.display = 'none';

      this.viewport = document.createElement('div');
      this.viewport.className = 'hanni-pet-viewport';
      this.viewport.style.position = 'relative';
      this.viewport.style.overflow = 'hidden';
      this.viewport.style.cursor = 'grab';
      this.viewport.style.touchAction = 'none';

      this.bodyStrip = document.createElement('div');
      this.bodyStrip.style.position = 'absolute';
      this.bodyStrip.style.left = '0';
      this.bodyStrip.style.top = '0';
      this.bodyStrip.style.backgroundRepeat = 'no-repeat';
      this.bodyStrip.style.willChange = 'transform';

      this.inkStrip = document.createElement('div');
      this.inkStrip.style.position = 'absolute';
      this.inkStrip.style.inset = '0';
      this.inkStrip.style.backgroundColor = this.inkColor;
      this.inkStrip.style.webkitMaskRepeat = 'no-repeat';
      this.inkStrip.style.maskRepeat = 'no-repeat';
      this.inkStrip.style.webkitMaskSize = '100% 100%';
      this.inkStrip.style.maskSize = '100% 100%';

      this.bodyStrip.appendChild(this.inkStrip);
      this.viewport.appendChild(this.bodyStrip);
      this.root.appendChild(this.bubble);
      this.root.appendChild(this.viewport);
      this.mountEl.appendChild(this.root);

      this._bindPointer();
    }

    _bindPointer() {
      let down = null;
      this.viewport.addEventListener('pointerdown', (ev) => {
        if (ev.button !== 0) return;
        down = { id: ev.pointerId, x: ev.clientX, y: ev.clientY, dragged: false };
        this.viewport.style.cursor = 'grabbing';
        try { this.viewport.setPointerCapture(ev.pointerId); } catch {}
      });
      this.viewport.addEventListener('pointermove', (ev) => {
        if (!down || ev.pointerId !== down.id) return;
        if (!down.dragged && Math.hypot(ev.clientX - down.x, ev.clientY - down.y) >= 6) {
          down.dragged = true;
          this.dragging = true;
          this.clicks = [];
          this.showState('drag', { reactionMs: 60000 });
        }
      });
      const finish = (ev, allowClick) => {
        if (!down || ev.pointerId !== down.id) return;
        const wasDrag = down.dragged;
        down = null;
        this.viewport.style.cursor = 'grab';
        try { this.viewport.releasePointerCapture(ev.pointerId); } catch {}
        if (wasDrag) {
          this.dragging = false;
          this.reactionUntil = 0;
          this.showState(this.manualKey || 'idle');
          return;
        }
        if (!allowClick) return;
        const now = Date.now();
        this.clicks = this.clicks.filter((t) => now - t <= 480);
        this.clicks.push(now);
        if (this.clicks.length >= 4) {
          this.clicks = [];
          this.triggerReaction('tickle');
          return;
        }
        const rect = this.viewport.getBoundingClientRect();
        this.triggerReaction(ev.clientX - rect.left < rect.width / 2 ? 'poke-left' : 'poke-right');
      };
      this.viewport.addEventListener('pointerup', (ev) => finish(ev, true));
      this.viewport.addEventListener('pointercancel', (ev) => finish(ev, false));
    }

    async init() {
      const resp = await fetch(`${this.spritesBase}/manifest.json`, { cache: 'no-cache' });
      if (!resp.ok) throw new Error(`Failed to load manifest.json (${resp.status})`);
      this.manifest = await resp.json();
      this.setScale(this.scale);
      this.showState('idle');
      this._startAnimLoop();
      this._startBridgePoll();
      return this.manifest;
    }

    setScale(scale) {
      this.scale = Math.max(0.4, Math.min(3.5, Number(scale) || 1));
      if (!this.manifest) return;
      this.viewport.style.width = `${Math.round(this.manifest.innerWidth * this.scale)}px`;
      this.viewport.style.height = `${Math.round(this.manifest.innerHeight * this.scale)}px`;
      this._applySheetStyle(this.currentKey);
      this._renderFrame();
    }

    setInkColor(color) {
      this.inkColor = color;
      this.inkStrip.style.backgroundColor = color;
    }

    setBubble(text) {
      const clean = String(text || '').trim();
      if (clean === this.lastMessage) return;
      this.lastMessage = clean;
      if (!clean) {
        this.bubble.style.display = 'none';
        this.bubble.textContent = '';
      } else {
        this.bubble.style.display = 'inline-block';
        this.bubble.textContent = clean;
      }
    }

    setManualState(key) {
      this.manualKey = key || null;
      this.reactionUntil = 0;
      if (key) {
        this.showState(key);
        if (this.bridgeConnected) {
          fetch(`${this.bridgeBase}/state`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ state: key, source: 'web-widget', durationSec: 30 }),
          }).catch(() => {});
        }
      } else {
        this.showState('idle');
        if (this.bridgeConnected) {
          fetch(`${this.bridgeBase}/reset`, { method: 'POST' }).catch(() => {});
        }
      }
    }

    triggerReaction(key) {
      if (!this.manifest || !this.manifest.states[key]) return;
      const ms = this.manifest.states[key].frames * this.manifest.frameMs;
      this.showState(key, { reactionMs: ms });
      if (this.bridgeConnected) {
        fetch(`${this.bridgeBase}/reaction`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ state: key }),
        }).catch(() => {});
      }
    }

    showState(key, opts = {}) {
      if (!this.manifest || !this.manifest.states[key]) return;
      if (opts.reactionMs) {
        this.reactionUntil = Date.now() + opts.reactionMs;
      }
      if (this.currentKey !== key || opts.resetFrame) {
        this.currentKey = key;
        this.frame = 0;
        this._applySheetStyle(key);
        this._renderFrame();
        if (this.onStateChange) this.onStateChange(key, this.bridgeConnected);
      }
    }

    _applySheetStyle(key) {
      const m = this.manifest;
      const st = m.states[key];
      const sw = m.columns * m.cellWidth * this.scale;
      const sh = st.rows * m.cellHeight * this.scale;
      const bodyUrl = `${this.spritesBase}/${st.body}`;
      const inkUrl = `${this.spritesBase}/${st.ink}`;
      this.bodyStrip.style.width = `${sw}px`;
      this.bodyStrip.style.height = `${sh}px`;
      this.bodyStrip.style.backgroundImage = `url("${bodyUrl}")`;
      this.bodyStrip.style.backgroundSize = `${sw}px ${sh}px`;
      this.inkStrip.style.webkitMaskImage = `url("${inkUrl}")`;
      this.inkStrip.style.maskImage = `url("${inkUrl}")`;
    }

    _renderFrame() {
      const m = this.manifest;
      const st = m.states[this.currentKey];
      if (!st) return;
      const f = this.frame % st.frames;
      const col = f % m.columns;
      const row = Math.floor(f / m.columns);
      const tx = -(col * m.cellWidth + m.gutterPx) * this.scale;
      const ty = -(row * m.cellHeight + m.gutterPx) * this.scale;
      this.bodyStrip.style.transform = `translate3d(${tx}px, ${ty}px, 0)`;
    }

    _startAnimLoop() {
      if (this.timer) clearInterval(this.timer);
      this.timer = setInterval(() => {
        if (!this.manifest) return;
        const now = Date.now();
        if (this.reactionUntil > 0 && now >= this.reactionUntil && !this.dragging) {
          this.reactionUntil = 0;
          this.showState(this.manualKey || 'idle');
        }
        const st = this.manifest.states[this.currentKey];
        this.frame = (this.frame + 1) % st.frames;
        this._renderFrame();
      }, this.manifest.frameMs);
    }

    _startBridgePoll() {
      if (this.bridgeBase === null) return;
      const poll = async () => {
        try {
          const resp = await fetch(`${this.bridgeBase}/status`, { cache: 'no-store' });
          if (!resp.ok) throw new Error('status');
          const data = await resp.json();
          const wasConn = this.bridgeConnected;
          this.bridgeConnected = true;
          if (!this.dragging && Date.now() >= this.reactionUntil && data.state && this.manifest.states[data.state]) {
            this.showState(data.state);
          }
          const msg = data.message || (data.source && data.source !== 'manual' && data.state !== 'idle' ? `${data.source} · ${data.state}` : '');
          this.setBubble(msg);
          if (!wasConn && this.onStateChange) this.onStateChange(this.currentKey, true);
        } catch {
          const wasConn = this.bridgeConnected;
          this.bridgeConnected = false;
          if (wasConn && this.onStateChange) this.onStateChange(this.currentKey, false);
        }
      };
      poll();
      this.pollTimer = setInterval(poll, 350);
    }

    destroy() {
      if (this.timer) clearInterval(this.timer);
      if (this.pollTimer) clearInterval(this.pollTimer);
    }
  }

  global.HanniPetWidget = HanniPetWidget;
})(window);
