/*
 * Gouly Lights pattern maker card.
 *
 *   type: custom:gouly-pattern-card
 *   entity: light.backyard_x_lights_back      # or entities: [light.a, light.b]
 *
 * A pattern is a list of slots, each [red, green, blue, white] 0-255, repeated along the
 * string. Warm white is the white channel only, cool white is RGB at full, pure white is both.
 */

const EFFECTS = ["static", "breathing", "gradual", "follow", "scroll", "stream", "encircle",
  "star", "layer", "phantom", "pixel chase", "undulation", "multi pulse", "expanse", "spectrum",
  "spotlight", "flicker", "glitch", "burst", "drift", "sync fade", "roll", "extend", "flame"];
const MAX_SLOTS = 16;
// Older names for the same effects.
const ALIASES = { fade: "gradual", chase: "pixel chase", "effect 4": "follow" };
const DIRECTIONS = ["Right", "Left", "Mid to side", "Side to mid", "Out in"];
const ON_OFF = ["", "1-1", "1-2", "1-3", "1-4", "1-5", "2-1", "2-2", "2-3", "2-4", "2-5", "3-1", "3-2", "3-3", "3-4", "3-5"];
const QUICK = [
  { label: "Warm 100%", c: [0, 0, 0, 255] },
  { label: "Warm 10%", c: [0, 0, 0, 26] },
  { label: "Off", c: [0, 0, 0, 0] },
  { label: "Red", c: [255, 0, 0, 0] },
  { label: "Green", c: [0, 255, 0, 0] },
  { label: "Blue", c: [0, 0, 255, 0] },
  { label: "Amber", c: [255, 163, 0, 0] },
  { label: "Cool white", c: [255, 255, 255, 0] },
  { label: "Pure white", c: [255, 255, 255, 255] },
];
const PREVIEW_PIXELS = 48;
// How the white channel looks on screen (warm white).
const WARM = [255, 197, 125];

const clamp = (v) => Math.max(0, Math.min(255, Math.round(v)));
const hex2 = (v) => v.toString(16).padStart(2, "0");
const toHex = (c) => "#" + hex2(c[0]) + hex2(c[1]) + hex2(c[2]);
const toHexW = (c) => toHex(c) + (c[3] ? hex2(c[3]) : "");
// "#ff8800", "ff8800", "#f80" or "#ff8800ff" (last pair = white). Null if not valid.
function parseHex(text) {
  let h = text.trim().replace(/^#/, "");
  if (/^[0-9a-f]{3}$/i.test(h)) h = h.split("").map((x) => x + x).join("");
  if (!/^([0-9a-f]{6}|[0-9a-f]{8})$/i.test(h)) return null;
  const v = [0, 2, 4, 6].map((i) => (i < h.length ? parseInt(h.slice(i, i + 2), 16) : null));
  return v;
}
const fromHex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
function cssColour(c, level = 1) {
  const w = c[3] / 255;
  const rgb = [0, 1, 2].map((i) => clamp((c[i] + WARM[i] * w) * level));
  return `rgb(${rgb.join(",")})`;
}

class GoulyPatternCard extends HTMLElement {
  setConfig(config) {
    const entities = config.entities || (config.entity ? [config.entity] : []);
    if (!entities.length) throw new Error("Set entity (or entities) to a Gouly Lights light");
    this._config = { title: "Pattern maker", ...config, entities };
    this._slots = [[0, 0, 0, 255], [0, 0, 0, 26], [0, 0, 0, 26], [0, 0, 0, 26]];
    this._effect = "static";
    this._speed = 5;
    this._direction = "Right";
    this._bg = [0, 0, 0, 0];
    this._onOff = "";
    this._selected = 0;
    this._name = "";
    this._tick = 0;
    this._status = "";
    if (!this._root) {
      this._root = this.attachShadow({ mode: "open" });
    }
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._render();
    else this._renderPatternList();
  }

  connectedCallback() {
    this._timer = setInterval(() => {
      this._tick++;
      this._renderPreview();
    }, 120);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
  }

  getCardSize() {
    return 8;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  static getStubConfig(hass) {
    const light = Object.keys(hass.states).find(
      (id) => id.startsWith("light.") && hass.states[id].attributes.pattern_colours !== undefined
    );
    return { entity: light || "light.example" };
  }

  // ---- actions ----

  _light() {
    return this._hass && this._hass.states[this._config.entities[0]];
  }

  _loadCurrent() {
    const st = this._light();
    const a = st && st.attributes;
    if (!a || !a.pattern_colours) {
      this._setStatus("Nothing to load yet: pick a pattern first.");
      return;
    }
    this._slots = a.pattern_colours.map((c) => c.slice(0, 4));
    const raw = (a.pattern_effect || "").toLowerCase();
    const eff = ALIASES[raw] || raw;
    this._effect = EFFECTS.includes(eff) ? eff : "static";
    this._speed = a.speed || 5;
    this._direction = DIRECTIONS.includes(a.pattern_direction) ? a.pattern_direction : "Right";
    this._bg = (a.pattern_background || [0, 0, 0, 0]).slice(0, 4);
    this._onOff = a.pattern_on_off || "";
    this._name = a.effect || "";
    this._selected = 0;
    this._render();
    this._setStatus(`Loaded ${a.effect || "the current pattern"}.`);
  }

  async _playSaved(name) {
    if (!name) return;
    await this._hass.callService("light", "turn_on", {
      entity_id: this._config.entities,
      effect: name,
    });
    // Give the state a moment to update, then load it into the editor.
    setTimeout(() => this._loadCurrent(), 800);
  }

  async _send(saveAs) {
    const data = {
      entity_id: this._config.entities,
      colours: this._slots,
      effect: this._effect,
      speed: this._speed,
    };
    if (this._effect === "sync fade" && this._onOff) data.on_off = this._onOff;
    else data.direction = this._direction;
    if (this._bg.some((v) => v)) data.background = this._bg;
    if (saveAs) data.save_as = saveAs;
    try {
      await this._hass.callService("gouly_lights", "set_pattern", data);
      this._setStatus(saveAs ? `Saved "${saveAs}" and sent it.` : "Sent to the lights.");
    } catch (err) {
      this._setStatus(`Failed: ${err.message || err}`);
    }
  }

  async _solid() {
    const c = this._slots[this._selected];
    try {
      await this._hass.callService("light", "turn_on", {
        entity_id: this._config.entities,
        rgbw_color: c,
      });
      this._setStatus(`Whole string set to ${toHexW(c)}.`);
    } catch (err) {
      this._setStatus(`Failed: ${err.message || err}`);
    }
  }

  async _delete() {
    const name = this._name.trim();
    if (!name) return;
    try {
      await this._hass.callService("gouly_lights", "delete_pattern", { name });
      this._setStatus(`Deleted "${name}".`);
    } catch (err) {
      this._setStatus(`Failed: ${err.message || err}`);
    }
  }

  _setStatus(text) {
    this._status = text;
    const el = this._root.getElementById("status");
    if (el) el.textContent = text;
  }

  // ---- rendering ----

  _render() {
    if (!this._root || !this._config) return;
    const s = this._slots[this._selected] || [0, 0, 0, 0];
    this._root.innerHTML = `
      <style>
        ha-card { padding: 16px; }
        h2 { margin: 0 0 12px; font-size: 1.2em; font-weight: 500; }
        .row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin: 10px 0; }
        .label { font-size: 0.85em; color: var(--secondary-text-color); min-width: 64px; }
        .preview { display: flex; gap: 2px; padding: 8px; background: #111; border-radius: 8px; overflow: hidden; }
        .px { flex: 1; aspect-ratio: 1; border-radius: 50%; min-width: 4px; }
        .slots { display: flex; gap: 6px; flex-wrap: wrap; }
        .slot { width: 36px; height: 36px; border-radius: 8px; border: 2px solid var(--divider-color); cursor: pointer; position: relative; }
        .slot.sel { border-color: var(--primary-color); box-shadow: 0 0 0 2px var(--primary-color); }
        .slot span { position: absolute; bottom: -16px; left: 0; right: 0; text-align: center; font-size: 10px; color: var(--secondary-text-color); }
        .editor { border: 1px solid var(--divider-color); border-radius: 8px; padding: 10px; margin-top: 18px; }
        input[type=range] { flex: 1; min-width: 120px; }
        input[type=color] { width: 48px; height: 32px; border: none; background: none; padding: 0; }
        button, select, input[type=text] {
          font: inherit; padding: 6px 10px; border-radius: 6px; border: 1px solid var(--divider-color);
          background: var(--card-background-color); color: var(--primary-text-color);
        }
        button { cursor: pointer; }
        button.primary { background: var(--primary-color); color: var(--text-primary-color, #fff); border: none; }
        .chip { font-size: 0.8em; padding: 4px 8px; display: inline-flex; gap: 6px; align-items: center; }
        .dot { width: 12px; height: 12px; border-radius: 50%; display: inline-block; border: 1px solid #555; }
        #status { font-size: 0.85em; color: var(--secondary-text-color); min-height: 1.2em; }
        .hex { width: 7.5em; font-family: monospace; }
        .hex.bad { border-color: var(--error-color, #c00); }
        .numin { width: 4.5em; text-align: right; }
        .num { width: 3.5em; text-align: right; font-variant-numeric: tabular-nums; }
      </style>
      <ha-card>
        <h2>${this._config.title}</h2>

        <div class="preview" id="preview"></div>

        <div class="row">
          <span class="label">Start from</span>
          <select id="saved"><option value="">Pick a pattern\u2026</option></select>
          <button id="load">Load what's on now</button>
        </div>

        <div class="row"><span class="label">Slots</span>
          <div class="slots" id="slots"></div>
          <button id="add" title="Add a slot">+</button>
        </div>

        <div class="editor">
          <div class="row"><span class="label">Slot ${this._selected + 1}</span>
            <input type="color" id="rgb" value="${toHex(s)}" title="Pick a colour">
            <input type="text" id="hex" class="hex" value="${toHexW(s)}" spellcheck="false"
              title="#RRGGBB, or #RRGGBBWW to set white too">
            <button id="dup">Duplicate</button>
            <button id="del" ${this._slots.length < 2 ? "disabled" : ""}>Remove</button>
            <button id="left">\u25C0</button><button id="right">\u25B6</button>
          </div>
          ${["Red", "Green", "Blue", "White"].map((n, i) => `
            <div class="row"><span class="label">${n}</span>
              <input type="range" min="0" max="255" value="${s[i]}" data-ch="${i}">
              <input type="number" class="numin" min="0" max="255" step="1" value="${s[i]}" data-num="${i}">
            </div>`).join("")}
          <div class="row"><span class="label">Quick</span>
            ${QUICK.map((q, i) => `<button class="chip" data-q="${i}"><i class="dot" style="background:${cssColour(q.c)}"></i>${q.label}</button>`).join("")}
          </div>
        </div>

        <div class="row"><span class="label">Effect</span>
          <select id="effect">${EFFECTS.map((e) => `<option value="${e}" ${e === this._effect ? "selected" : ""}>${e.replace(/\b\w/g, (m) => m.toUpperCase())}</option>`).join("")}</select>
          <span class="label">Speed</span>
          <input type="range" id="speed" min="1" max="10" value="${this._speed}">
          <span class="num" id="speedv">${this._speed}</span>
        </div>

        <div class="row"><span class="label">Direction</span>
          <select id="direction">${DIRECTIONS.map((d) => `<option ${d === this._direction ? "selected" : ""}>${d}</option>`).join("")}</select>
          <span class="label" id="onofflabel" ${this._effect === "sync fade" ? "" : "hidden"}>On / off</span>
          <select id="onoff" ${this._effect === "sync fade" ? "" : "hidden"}>${ON_OFF.map((o) => `<option value="${o}" ${o === this._onOff ? "selected" : ""}>${o ? o.replace("-", " on, ") + " off" : "Off"}</option>`).join("")}</select>
        </div>
        <div class="row"><span class="label">BG colour</span>
          <input type="color" id="bgrgb" value="${toHex(this._bg)}" title="Background colour">
          <input type="text" id="bghex" class="hex" value="${toHexW(this._bg)}" spellcheck="false" title="#RRGGBB or #RRGGBBWW; #000000 for none">
          <button id="bgnone">None</button>
        </div>

        <div class="row">
          <button class="primary" id="send">Try it on the lights</button>
          <button id="solid" title="Every pixel in the selected slot's colour">Whole string in slot colour</button>
        </div>
        <div class="row">
          <input type="text" id="name" placeholder="Pattern name" value="${this._name.replace(/"/g, "&quot;")}">
          <button id="save">Save</button>
          <button id="remove">Delete saved</button>
        </div>
        <div id="status">${this._status}</div>
      </ha-card>`;

    this._renderSlots();
    this._renderPatternList();
    this._renderPreview();
    this._bind();
  }

  _renderSlots() {
    const box = this._root.getElementById("slots");
    if (!box) return;
    box.innerHTML = this._slots
      .map((c, i) => `<div class="slot ${i === this._selected ? "sel" : ""}" data-i="${i}" style="background:${cssColour(c)}"><span>${i + 1}</span></div>`)
      .join("");
    box.querySelectorAll(".slot").forEach((el) =>
      el.addEventListener("click", () => {
        this._selected = Number(el.dataset.i);
        this._render();
      })
    );
  }

  _renderPatternList() {
    const sel = this._root && this._root.getElementById("saved");
    const st = this._light();
    if (!sel || !st) return;
    const names = st.attributes.effect_list || [];
    const key = names.join("|");
    if (sel.dataset.key === key) return;
    sel.dataset.key = key;
    sel.innerHTML = `<option value="">Pick a pattern\u2026</option>` +
      names.map((n) => `<option>${n.replace(/</g, "&lt;")}</option>`).join("");
  }

  _renderPreview() {
    const box = this._root && this._root.getElementById("preview");
    if (!box) return;
    const n = this._slots.length;
    const t = this._tick * (this._speed / 5);
    const px = [];
    for (let i = 0; i < PREVIEW_PIXELS; i++) {
      let c, level = 1;
      if (["pixel chase", "follow", "scroll", "stream", "encircle", "roll", "extend", "drift", "expanse"].includes(this._effect)) {
        c = this._slots[((i - Math.floor(t / 2)) % n + n) % n];
      } else if (["gradual", "breathing", "sync fade", "undulation", "multi pulse", "phantom", "spectrum", "layer"].includes(this._effect)) {
        const pos = t / 25;
        const a = this._slots[Math.floor(pos) % n], b = this._slots[(Math.floor(pos) + 1) % n];
        const f = pos - Math.floor(pos);
        c = a.map((v, k) => v + (b[k] - v) * f);
      } else if (["star", "flicker", "glitch", "burst", "flame", "spotlight"].includes(this._effect)) {
        c = this._slots[i % n];
        const phase = Math.sin(t / 6 + i * 2.39996) * Math.sin(t / 11 + i * 1.3);
        level = 0.25 + 0.75 * Math.max(0, phase);
      } else {
        c = this._slots[i % n];
      }
      px.push(`<div class="px" style="background:${cssColour(c, level)}"></div>`);
    }
    box.innerHTML = px.join("");
  }

  _bind() {
    const $ = (id) => this._root.getElementById(id);
    const cur = () => this._slots[this._selected];
    const refresh = () => {
      this._renderSlots();
      this._renderPreview();
      const c = cur();
      const active = this._root.activeElement;
      $("rgb").value = toHex(c);
      if (active !== $("hex")) { $("hex").value = toHexW(c); $("hex").classList.remove("bad"); }
      c.forEach((v, i) => {
        this._root.querySelector(`input[data-ch="${i}"]`).value = v;
        const n = this._root.querySelector(`input[data-num="${i}"]`);
        if (active !== n) n.value = v;
      });
    };

    $("rgb").addEventListener("input", (e) => {
      const [r, g, b] = fromHex(e.target.value);
      const c = cur();
      c[0] = r; c[1] = g; c[2] = b;
      refresh();
    });
    this._root.querySelectorAll("input[data-ch]").forEach((el) =>
      el.addEventListener("input", (e) => {
        cur()[Number(e.target.dataset.ch)] = Number(e.target.value);
        refresh();
      })
    );
    $("hex").addEventListener("input", (e) => {
      const v = parseHex(e.target.value);
      e.target.classList.toggle("bad", !v);
      if (!v) return;
      const c = cur();
      c[0] = v[0]; c[1] = v[1]; c[2] = v[2];
      if (v[3] !== null) c[3] = v[3];
      refresh();
    });
    $("hex").addEventListener("change", () => refresh());
    this._root.querySelectorAll("input[data-num]").forEach((el) =>
      el.addEventListener("input", (e) => {
        if (e.target.value === "") return;
        const v = clamp(Number(e.target.value));
        if (Number.isNaN(v)) return;
        cur()[Number(e.target.dataset.num)] = v;
        refresh();
      })
    );
    this._root.querySelectorAll("button[data-q]").forEach((el) =>
      el.addEventListener("click", () => {
        this._slots[this._selected] = QUICK[Number(el.dataset.q)].c.slice();
        refresh();
      })
    );
    $("add").addEventListener("click", () => {
      if (this._slots.length >= MAX_SLOTS) { this._setStatus("The controller takes up to 16 colours."); return; }
      this._slots.push(cur().slice());
      this._selected = this._slots.length - 1;
      this._render();
    });
    $("dup").addEventListener("click", () => {
      if (this._slots.length >= MAX_SLOTS) { this._setStatus("The controller takes up to 16 colours."); return; }
      this._slots.splice(this._selected + 1, 0, cur().slice());
      this._selected++;
      this._render();
    });
    $("del").addEventListener("click", () => {
      if (this._slots.length < 2) return;
      this._slots.splice(this._selected, 1);
      this._selected = Math.min(this._selected, this._slots.length - 1);
      this._render();
    });
    const move = (d) => {
      const j = this._selected + d;
      if (j < 0 || j >= this._slots.length) return;
      [this._slots[j], this._slots[this._selected]] = [this._slots[this._selected], this._slots[j]];
      this._selected = j;
      this._render();
    };
    $("left").addEventListener("click", () => move(-1));
    $("right").addEventListener("click", () => move(1));
    $("effect").addEventListener("change", (e) => {
      this._effect = e.target.value;
      const sync = this._effect === "sync fade";
      $("onoff").hidden = !sync; $("onofflabel").hidden = !sync;
      this._renderPreview();
    });
    $("direction").addEventListener("change", (e) => { this._direction = e.target.value; });
    $("onoff").addEventListener("change", (e) => { this._onOff = e.target.value; });
    const setBg = (c) => {
      this._bg = c;
      $("bgrgb").value = toHex(c);
      if (this._root.activeElement !== $("bghex")) $("bghex").value = toHexW(c);
    };
    $("bgrgb").addEventListener("input", (e) => setBg([...fromHex(e.target.value), this._bg[3]]));
    $("bghex").addEventListener("input", (e) => {
      const v = parseHex(e.target.value);
      e.target.classList.toggle("bad", !v);
      if (v) setBg([v[0], v[1], v[2], v[3] === null ? 0 : v[3]]);
    });
    $("bgnone").addEventListener("click", () => { setBg([0, 0, 0, 0]); $("bghex").value = toHexW(this._bg); });
    $("speed").addEventListener("input", (e) => {
      this._speed = Number(e.target.value);
      $("speedv").textContent = this._speed;
    });
    $("name").addEventListener("input", (e) => { this._name = e.target.value; });
    $("saved").addEventListener("change", (e) => this._playSaved(e.target.value));
    $("load").addEventListener("click", () => this._loadCurrent());
    $("send").addEventListener("click", () => this._send(null));
    $("solid").addEventListener("click", () => this._solid());
    $("save").addEventListener("click", () => {
      const name = this._name.trim();
      if (!name) { this._setStatus("Give the pattern a name first."); return; }
      this._send(name);
    });
    $("remove").addEventListener("click", () => this._delete());
  }
}

customElements.define("gouly-pattern-card", GoulyPatternCard);
window.customCards = window.customCards || [];
window.customCards.push({
  type: "gouly-pattern-card",
  name: "Gouly pattern maker",
  description: "Build, preview, try and save patterns for Gouly Lights controllers.",
});
