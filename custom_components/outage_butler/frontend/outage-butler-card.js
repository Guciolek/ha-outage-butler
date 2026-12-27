/* Outage Butler card: the grid, the batteries and what to do in an outage. */
const LINKS = [
  ["buycoffee.to", "https://buycoffee.to/guciolek"],
  ["Buy Me a Coffee", "https://buymeacoffee.com/guciolek"],
];
const TEXT = {
  en: {
    grid: "Power from the grid", outage: "Power outage", test: "Test", no_data: "No data about the grid",
    gridHint: "Everything is fine", since: "Since", expected: "expected back", testHint: "Nothing is switched off. Ends at",
    noDataHint: "Check the entity chosen in the settings", lost: "The entity that shows the grid does not answer now.",
    left: "left", leftGrid: "would last", unknown: "no estimate yet", load: "Load", used: "Used", lasted: "Duration",
    battery: "Battery", offline: "no connection", consumers: "What takes the most", saves: "off = {t} more",
    off: "Switched off in an outage", waiting: "will be switched back on", restore: "Switch back on now",
    essential: "Essential", planned: "Planned outage", reported: "Reported outage", none: "–",
    last: "Last outage", older: "Earlier outages", about: "about", lowest: "lowest level", nothing: "No outages so far",
    start: "Run a test", end: "End test", sure: "Send test notifications?", settings: "Settings",
    support: "Support the project:", missing: "Add the Outage Butler integration first: Settings → Devices & services → Add integration.",
    device: "Outage Butler (when there is more than one)", title: "Title", show_support: "Show support links",
    description: "Power outage: battery, time left, devices and history.",
  },
  pl: {
    grid: "Prąd z sieci", outage: "Brak prądu", test: "Test", no_data: "Brak danych o sieci",
    gridHint: "Wszystko w porządku", since: "Od", expected: "ma wrócić", testHint: "Nic nie zostaje wyłączone. Koniec o",
    noDataHint: "Sprawdź encję wybraną w ustawieniach", lost: "Encja, która pokazuje prąd w sieci, teraz nie odpowiada.",
    left: "zostało", leftGrid: "wystarczy na", unknown: "jeszcze nie wiadomo", load: "Pobór", used: "Zużyto", lasted: "Trwa",
    battery: "Bateria", offline: "brak połączenia", consumers: "Co bierze najwięcej", saves: "bez tego {t} więcej",
    off: "Wyłączane podczas awarii", waiting: "włączy się z powrotem", restore: "Włącz z powrotem teraz",
    essential: "Najważniejsze", planned: "Planowane wyłączenie", reported: "Zgłoszona awaria", none: "–",
    last: "Ostatnia awaria", older: "Wcześniejsze awarie", about: "około", lowest: "najniższy poziom", nothing: "Jeszcze żadnej awarii",
    start: "Zrób test", end: "Zakończ test", sure: "Wysłać testowe powiadomienia?", settings: "Ustawienia",
    support: "Wesprzyj projekt:", missing: "Najpierw dodaj integrację Outage Butler: Ustawienia → Urządzenia i usługi → Dodaj integrację.",
    device: "Outage Butler (gdy jest więcej niż jeden)", title: "Tytuł", show_support: "Pokaż linki wsparcia",
    description: "Brak prądu: bateria, pozostały czas, urządzenia i historia.",
  },
};
const texts = (language) => TEXT[(language ?? "en").split("-")[0]] ?? TEXT.en;
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const span = (minutes) => {
  const total = Math.max(0, Math.round(minutes));
  const hours = Math.floor(total / 60);
  if (hours >= 48) return `${Math.round(hours / 24)} d`;
  if (!hours) return `${total} min`;
  return total % 60 ? `${hours} h ${total % 60} min` : `${hours} h`;
};

const STYLE = `
  ha-card { overflow: hidden; container-type: inline-size; }
  button { font: inherit; color: inherit; background: none; border: 0; padding: 0; cursor: pointer; }
  button:focus-visible, a:focus-visible, summary:focus-visible { outline: 3px solid var(--primary-color); outline-offset: 2px; }
  h2 { margin: 0; padding: 16px 16px 0; font-size: 20px; font-weight: 500; }
  h3 { margin: 0 0 6px; font-size: 14px; font-weight: 500; }
  .head { display: flex; align-items: center; gap: 16px; padding: 16px; --tone: var(--success-color, #43a047); }
  .head.outage { --tone: var(--error-color, #db4437); }
  .head.test { --tone: var(--info-color, #039be5); }
  .head.no_data { --tone: var(--warning-color, #ffa600); }
  .head.outage, .head.test { background: color-mix(in srgb, var(--tone) 12%, transparent); }
  .icon { flex: none; width: 48px; height: 48px; border-radius: 50%; display: grid; place-items: center; color: var(--tone);
    background: color-mix(in srgb, var(--tone) 18%, transparent); --mdc-icon-size: 28px; }
  .head b { display: block; font-size: 20px; font-weight: 500; line-height: 1.3; }
  .muted { color: var(--secondary-text-color); font-size: 14px; }
  section { padding: 12px 16px; border-top: 1px solid var(--divider-color); }
  .energy { display: flex; align-items: center; gap: 20px; margin-bottom: 8px; }
  .gauge { flex: none; position: relative; width: 112px; height: 112px; }
  .gauge svg { width: 100%; height: 100%; transform: rotate(-90deg); }
  .gauge circle { fill: none; stroke-width: 10; stroke: var(--divider-color); }
  .gauge .level { stroke: var(--tone); stroke-linecap: round; transition: stroke-dashoffset .5s; }
  .gauge span { position: absolute; inset: 0; display: grid; place-items: center; font-size: 26px; font-weight: 500; }
  .time { font-size: 28px; font-weight: 500; line-height: 1.2; }
  .numbers { display: flex; flex-wrap: wrap; gap: 2px 16px; margin-top: 6px; }
  .row { display: flex; justify-content: space-between; gap: 12px; padding: 4px 0; }
  .row > :first-child { min-width: 0; overflow-wrap: anywhere; }
  .row > :last-child { flex: none; max-width: 60%; text-align: end; }
  .bar { height: 6px; border-radius: 3px; background: var(--divider-color); overflow: hidden; margin-bottom: 6px; }
  .bar i { display: block; height: 100%; border-radius: 3px; background: var(--primary-color); }
  .note { margin: 0 16px 12px; padding: 12px; border-radius: 12px; font-size: 14px;
    background: color-mix(in srgb, var(--warning-color, #ffa600) 18%, transparent); }
  .link { text-decoration: underline; min-height: 44px; }
  summary { cursor: pointer; min-height: 32px; display: list-item; align-content: center; font-size: 14px; }
  .foot { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 0 16px; padding: 4px 16px;
    border-top: 1px solid var(--divider-color); font-size: 14px; }
  .foot a, .support a { min-height: 44px; display: inline-flex; align-items: center; }
  .support { display: flex; flex-wrap: wrap; gap: 0 10px; align-items: center; padding: 0 16px; font-size: 12px;
    color: var(--secondary-text-color); border-top: 1px solid var(--divider-color); }
  a { color: inherit; }
  .missing { padding: 16px; }
  @container (max-width: 340px) { .gauge { width: 88px; height: 88px; } .energy { gap: 14px; } .time { font-size: 24px; } }
`;

class OutageButlerCard extends HTMLElement {
  setConfig(config) {
    this._config = config ?? {};
    this._html = undefined;
    this._update();
  }

  set hass(hass) {
    this._hass = hass;
    this._update();
  }

  static getStubConfig() {
    return {};
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "device", selector: { device: { filter: [{ integration: "outage_butler" }] } } },
        { name: "show_support", default: true, selector: { boolean: {} } },
      ],
      computeLabel: (schema) => texts(document.querySelector("home-assistant")?.hass?.language)[schema.name],
    };
  }

  getCardSize() {
    return 8;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  /* All sensors of the chosen Outage Butler by their translation key. */
  _states() {
    const all = Object.values(this._hass.entities ?? {}).filter(
      (entity) => entity.platform === "outage_butler" && entity.entity_id.startsWith("sensor.")
    );
    const device = this._config.device ?? all[0]?.device_id;
    const found = {};
    for (const entity of all) {
      if (entity.device_id === device) found[entity.translation_key] = this._hass.states[entity.entity_id];
    }
    return found;
  }

  _name(id) {
    return this._hass.states[id]?.attributes.friendly_name ?? id;
  }

  _format(state) {
    if (!state) return texts(this._hass.language).offline;
    return this._hass.formatEntityState?.(state) ?? state.state;
  }

  _time(value) {
    const moment = new Date(value);
    if (!value || Number.isNaN(moment.getTime())) return "–";
    const zone = { timeZone: this._hass.config.time_zone };
    const day = (date) => date.toLocaleDateString("en-CA", zone);
    const format = this._hass.locale?.time_format;
    const options = { ...zone, hour: "numeric", minute: "2-digit" };
    if (format === "12" || format === "24") options.hour12 = format === "12";
    if (day(moment) !== day(new Date())) Object.assign(options, { day: "numeric", month: "short" });
    return moment.toLocaleString(this._hass.language, options);
  }

  _range(start, end) {
    if (!end) return this._time(start);
    const zone = { timeZone: this._hass.config.time_zone };
    const day = (date) => new Date(date).toLocaleDateString("en-CA", zone);
    const last = day(start) === day(end)
      ? new Date(end).toLocaleTimeString(this._hass.language, { ...zone, hour: "numeric", minute: "2-digit",
          ...(["12", "24"].includes(this._hass.locale?.time_format) && { hour12: this._hass.locale.time_format === "12" }) })
      : this._time(end);
    return `${this._time(start)} – ${last}`;
  }

  _update() {
    if (!this._hass || !this._config) return;
    const states = this._states();
    const html = states.status?.attributes.config_entry ? this._render(states) : `<div class="missing">${texts(this._hass.language).missing}</div>`;
    if (html === this._html) return;
    this._html = html;
    this.shadowRoot ?? this.attachShadow({ mode: "open" });
    const open = !!this.shadowRoot.querySelector("details")?.open;
    this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card>${html}</ha-card>`;
    const details = this.shadowRoot.querySelector("details");
    if (details) details.open = open;
    this.shadowRoot.querySelectorAll("button[data-action]").forEach((button) =>
      button.addEventListener("click", () => this._act(button.dataset.action, states.status.attributes.config_entry))
    );
  }

  _act(action, entry) {
    if (action === "start_test" && !confirm(texts(this._hass.language).sure)) return;
    this._hass.callService("outage_butler", action, { config_entry: entry });
  }

  _render(states) {
    const t = texts(this._hass.language);
    const status = states.status.state in t ? states.status.state : "no_data";
    const data = states.status.attributes;
    const number = (state) => (Number.isFinite(parseFloat(state?.state)) ? parseFloat(state.state) : null);
    const out = [];
    const icons = { grid: "mdi:transmission-tower", outage: "mdi:transmission-tower-off", test: "mdi:test-tube", no_data: "mdi:help" };
    const hint = {
      grid: t.gridHint,
      outage: `${t.since} ${this._time(data.since)}${data.expected_end ? `, ${t.expected} ${this._time(data.expected_end)}` : ""}`,
      test: `${t.testHint} ${this._time(data.test_until)}`,
      no_data: t.noDataHint,
    }[status];
    if (this._config.title) out.push(`<h2>${esc(this._config.title)}</h2>`);
    out.push(`<div class="head ${status}" role="status"><div class="icon"><ha-icon icon="${icons[status]}"></ha-icon></div>
      <div><b>${t[status]}</b><span class="muted">${esc(hint)}</span></div></div>`);
    if (!data.grid_readable && status !== "no_data") out.push(`<div class="note">${t.lost}</div>`);

    if (data.battery !== null) {
      const tone = data.battery <= 20 ? "--error-color, #db4437" : data.battery <= 40 ? "--warning-color, #ffa600" : "--success-color, #43a047";
      const length = 2 * Math.PI * 45;
      const numbers = [data.load === null ? "" : `${t.load}: ${data.load} W`];
      if (status === "outage") {
        const used = number(states.energy_used);
        numbers.push(`${t.lasted}: ${span(number(states.outage_duration) ?? 0)}`);
        if (used) numbers.push(`${t.used}: ${(used / 1000).toFixed(2)} kWh`);
      }
      out.push(`<section><div class="energy" style="--tone: var(${tone})"><div class="gauge" role="img" aria-label="${t.battery} ${data.battery}%">
        <svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="45"/><circle class="level" cx="50" cy="50" r="45"
        stroke-dasharray="${length}" stroke-dashoffset="${length * (1 - data.battery / 100)}"/></svg><span>${data.battery}%</span></div>
        <div><div class="muted">${status === "outage" ? t.left : t.leftGrid}</div>
        <div class="time">${data.runtime === null ? t.none : span(data.runtime)}</div>
        <div class="muted numbers">${data.runtime === null ? `<span>${t.unknown}</span>` : ""}${numbers.filter(Boolean).map((n) => `<span>${n}</span>`).join("")}</div></div></div>
        ${data.batteries.length > 1 || data.batteries.some((b) => !b.connected) ? data.batteries.map((b) =>
          `<div class="row"><span>${esc(b.name)}</span><span>${b.connected ? "" : `${t.offline} · `}${b.level ?? "–"}%${b.power === null ? "" : ` · ${b.power} W`}</span></div>`).join("") : ""}
      </section>`);
    }

    for (const item of data.announced.slice(0, 2)) {
      const title = new Date(item.start) > new Date() ? t.planned : t.reported;
      if (status === "outage" && title === t.reported) continue;
      out.push(`<section><h3>${title}</h3><div>${esc(this._range(item.start, item.end))}</div><div class="muted">${esc(item.summary)}</div></section>`);
    }

    if (data.consumers.length) {
      const most = data.consumers[0].power;
      out.push(`<section><h3>${t.consumers}</h3>${data.consumers.map((item) =>
        `<div class="row"><span>${esc(item.name)}</span><span>${item.power} W${item.saves >= 5
          ? ` <span class="muted">· ${t.saves.replace("{t}", span(item.saves))}</span>` : ""}</span></div>
        <div class="bar"><i style="width:${(item.power / most) * 100}%"></i></div>`).join("")}</section>`);
    }

    if (data.switch_off.length) {
      const waiting = data.switch_off.some((item) => item.waiting);
      out.push(`<section><h3>${t.off}</h3>${data.switch_off.map((item) =>
        `<div class="row"><span>${esc(this._name(item.entity_id))}</span><span class="muted">${esc(item.waiting ? t.waiting
          : this._format(this._hass.states[item.entity_id]))}</span></div>`).join("")}
        ${waiting ? `<button class="link" data-action="restore_now">${t.restore}</button>` : ""}</section>`);
    }

    if (data.essential.length) {
      out.push(`<section><h3>${t.essential}</h3>${data.essential.map((id) =>
        `<div class="row"><span>${esc(this._name(id))}</span><span class="muted">${esc(this._format(this._hass.states[id]))}</span></div>`).join("")}</section>`);
    }

    const history = states.last_outage?.attributes.history ?? [];
    const report = (item) => {
      const facts = [`${item.approximate ? `${t.about} ` : ""}${span(item.minutes)}`];
      if (item.used_percent !== null) facts.push(`${item.used_percent}%${item.used_wh ? ` (${(item.used_wh / 1000).toFixed(2)} kWh)` : ""}`);
      if (item.lowest !== null) facts.push(`${t.lowest} ${item.lowest}%`);
      return `<div class="row"><span>${esc(this._time(item.start))}</span><span class="muted">${facts.join(" · ")}</span></div>`;
    };
    out.push(`<section><h3>${t.last}</h3>${history.length ? report(history[0]) : `<div class="muted">${t.nothing}</div>`}
      ${history.length > 1 ? `<details><summary>${t.older} (${history.length - 1})</summary>${history.slice(1).map(report).join("")}</details>` : ""}</section>`);

    const test = status === "outage" ? "<span></span>"
      : `<button class="link" data-action="${status === "test" ? "end_test" : "start_test"}">${status === "test" ? t.end : t.start}</button>`;
    out.push(`<div class="foot">${test}${this._hass.user?.is_admin
      ? `<a href="/config/integrations/integration/outage_butler">${t.settings}</a>` : ""}</div>`);
    if (this._config.show_support !== false) {
      out.push(`<div class="support">${t.support} ${LINKS.map(([name, url]) =>
        `<a href="${url}" target="_blank" rel="noopener noreferrer">${name}</a>`).join("")}</div>`);
    }
    return out.join("");
  }
}

// Home Assistant replaces the registry of custom elements while it starts. A card
// that is defined before that moment gets lost, so wait for the app itself.
customElements.whenDefined("home-assistant").then(() => {
  if (customElements.get("outage-butler-card")) return;
  customElements.define("outage-butler-card", OutageButlerCard);
  window.customCards = window.customCards ?? [];
  window.customCards.push({
    type: "outage-butler-card",
    name: "Outage Butler",
    description: texts(navigator.language).description,
    preview: true,
    documentationURL: "https://github.com/Guciolek/ha-outage-butler",
  });
});
