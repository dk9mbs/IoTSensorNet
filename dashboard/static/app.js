'use strict';
(() => {
  const FLOORS = ['EG', 'OG', 'DG', 'KG', 'AUSSEN'];
  const FEED_SIZE = 100;
  const layout = JSON.parse(document.body.dataset.layout);
  const $ = (id) => document.getElementById(id);
  const state = { rooms: [], datapoints: new Map(), sensors: new Map(), widgets: [], feed: [], status: {}, connected: false, view: null, last: null, errors: new Map() };

  const el = (tag, className, ...children) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.append(...children.filter((child) => child !== null && child !== undefined));
    return node;
  };
  const icon = (paths, className) => {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    if (className) svg.setAttribute('class', className);
    for (const d of paths) {
      const path = document.createElementNS(ns, 'path');
      path.setAttribute('d', d);
      svg.append(path);
    }
    return svg;
  };
  const LAMP = ['M8.5 15.5c-1.8-1.2-3-3.1-3-5.5a6.5 6.5 0 0 1 13 0c0 2.4-1.2 4.300-3 5.500V18h-7z', 'M9.500 21h5'];
  const WINDOW = ['M5 4h14v16H5z', 'M12 4v16', 'M5 12h14'];
  const WINDOW_OPEN = ['M5 4h14v16H5z', 'M5 4l8 3v16l-8-3'];
  const DOOR = ['M7 3h10v18H7z', 'M4 21h16', 'M14 12v1'];
  const DOOR_OPEN = ['M7 3h10v18', 'M4 21h16', 'M7 3l7 3v17l-7-2z', 'M11.500 13v1'];
  const THERMOMETER = ['M10 13.500V5a2 2 0 0 1 4 0v8.500a4 4 0 1 1-4 0z', 'M12 9v7'];

  const word = (value) => (value === 'on' ? 'an' : value === 'off' ? 'aus' : 'unbekannt');
  const time = (iso) => {
    if (!iso) return '';
    const date = new Date(iso);
    const today = date.toDateString() === new Date().toDateString();
    return today ? date.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' })
      : date.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit' });
  };
  const number = (sensor) => {
    const value = sensor && sensor.value !== null ? Number(sensor.value) : NaN;
    return Number.isFinite(value) ? value : null;
  };
  const show = (sensor, digits = 1) => {
    const value = number(sensor);
    if (value === null) return '–';
    const unit = (sensor.unit || '').replace('C°', '°C').replace('Bar', 'bar');
    return value.toLocaleString('de-DE', { minimumFractionDigits: digits, maximumFractionDigits: digits }) + ' ' + unit;
  };

  // Sensors of one device: device id -> {role: sensor}
  const devices = (group) => {
    const result = new Map();
    for (const sensor of state.sensors.values()) {
      if (sensor.group !== group) continue;
      if (!result.has(sensor.device)) result.set(sensor.device, {});
      result.get(sensor.device)[sensor.role] = sensor;
    }
    return result;
  };

  const smokeText = () => {
    const all = [...devices('smoke').values()];
    if (!all.length) return ['Keine Daten', true];
    const alarms = all.filter((d) => number(d.alarm) === 1);
    if (alarms.length) return ['ALARM: ' + alarms.map((d) => d.alarm.name).join(', '), true];
    const limit = Date.now() - layout.smoke_max_age_min * 60000;
    const ok = all.filter((d) => number(d.online) === 1 && number(d.alarm) === 0 && d.alarm.on && new Date(d.alarm.on) >= limit);
    if (ok.length < all.length) return [`${all.length - ok.length} von ${all.length} ohne aktuelle Meldung`, true];
    const faults = all.filter((d) => ['fault', 'battery', 'lifeend'].some((role) => number(d[role]) !== 0));
    if (faults.length) return [`Kein Alarm, ${faults.length} mit Störung oder Batterie schwach`, true];
    return [`${all.length} online, kein Alarm`, false];
  };

  // null without any contact. One that has not reported yet is not counted as closed
  const contactText = () => {
    const all = [...state.datapoints.values()].filter((d) => d.capability === 'contact');
    if (!all.length) return null;
    const open = all.filter((d) => d.actual_value === 'open').length;
    const unknown = all.filter((d) => !d.actual_value).length;
    if (!open && !unknown) return 'Alle geschlossen';
    return [open && `${open} von ${all.length} offen`, unknown && `${unknown} ohne Meldung`].filter(Boolean).join(', ');
  };

  const renderSummary = () => {
    const item = (label, text, bad) => el('div', bad ? 'problem' : '', el('span', 'muted', label), el('strong', bad ? 'bad' : '', text));
    const lamps = [...state.datapoints.values()].filter((d) => d.capability === 'switch');
    const nack = lamps.filter((d) => d.ack_state === 'nack').length;
    const [smoke, bad] = smokeText();
    const contacts = contactText();
    $('summary').replaceChildren(
      item('Rauchmelder', smoke, bad),
      ...(contacts ? [item('Fenster und Türen', contacts)] : []),
      item('Eingeschaltet', `${lamps.filter((d) => d.actual_value === 'on').length} von ${lamps.length}`),
      item('Ohne Bestätigung', String(nack), nack > 0),
      ...state.widgets.filter((w) => w.summary).map((w) => item(w.title, w.summary)),
      ...layout.header.map((h) => item(h.label, h.sensors.map((id) => show(state.sensors.get(id))).join(' bei ')))
    );
  };

  const lampRow = (lamp) => {
    const busy = lamp.ack_state === 'pending';
    const failed = lamp.ack_state === 'nack';
    const on = lamp.actual_value === 'on';
    const online = state.connected && state.status.restapi;
    let note = lamp.actual_value ? `${on ? 'An' : 'Aus'} seit ${time(lamp.actual_on)}` : 'Noch keine Rückmeldung';
    if (busy) note = `Wartet auf Gerät, Soll ${word(lamp.target_value)}`;
    if (failed) note = `Keine Antwort, Ist ${word(lamp.actual_value)} (${time(lamp.ack_on)})`;
    if (state.errors.has(lamp.id)) note = state.errors.get(lamp.id);

    const button = el('button', 'switch', el('span', '', el('i')));
    button.type = 'button';
    button.dataset.id = lamp.id;
    button.setAttribute('role', 'switch');
    // The switch shows the target value, the lamp the actual value
    button.setAttribute('aria-checked', String((busy || failed ? lamp.target_value : lamp.actual_value) === 'on'));
    button.setAttribute('aria-label', `${lamp.name} schalten`);
    if (busy || !online) button.setAttribute('aria-disabled', 'true');
    button.addEventListener('click', () => { if (!busy && online) send(lamp.id, on ? 'off' : 'on'); });

    return el('div', 'row' + (failed || state.errors.has(lamp.id) ? ' nack' : busy ? ' pending' : '') + (online ? '' : ' offline'),
      icon(LAMP, on ? 'is-on' : ''),
      el('div', 'grow', el('div', 'name', lamp.name), el('div', 'note', note)), button);
  };

  const thermostatRow = (trv) => el('div', 'row', icon(THERMOMETER),
    el('div', 'grow', el('div', 'name', 'Thermostat'), el('div', 'note', 'Batterie ' + show(trv.battery, 0))),
    el('div', 'right', el('div', 'name', 'Soll ' + show(trv.target)), el('div', 'muted', 'Ist ' + show(trv.current))));

  // Window or door, reported by the device, nothing to switch
  const contactRow = (contact) => {
    const open = contact.actual_value === 'open';
    const door = /tür|tor/i.test(contact.name);
    const text = open ? 'Offen' : contact.actual_value === 'closed' ? 'Geschlossen' : '–';
    const note = contact.actual_value ? `Seit ${time(contact.actual_on)}` : 'Noch keine Meldung';
    return el('div', 'row' + (open ? ' open' : ''), icon(door ? (open ? DOOR_OPEN : DOOR) : (open ? WINDOW_OPEN : WINDOW)),
      el('div', 'grow', el('div', 'name', contact.name), el('div', 'note', note)),
      el('div', 'right', el('div', 'name', text)));
  };

  // Tiles of other solutions, the fields are described in README.md
  const relativeDay = (date) => {
    const now = new Date();
    const days = Math.round((date - new Date(now.getFullYear(), now.getMonth(), now.getDate())) / 86400000);
    if (days >= -1 && days <= 1) return ['Gestern', 'Heute', 'Morgen'][days + 1];
    return days > 1 && days <= 14 ? `in ${days} Tagen` : null;
  };
  const widgetRow = (entry) => {
    const date = entry.date && new Date(entry.date + 'T00:00:00');
    const day = date && date.toLocaleDateString('de-DE', { weekday: 'short', day: '2-digit', month: '2-digit' });
    const relative = date && relativeDay(date);
    const lines = [entry.value, relative, day].filter(Boolean);
    const dot = entry.color ? el('span', 'dot') : null;
    if (dot) dot.style.backgroundColor = entry.color;
    return el('div', 'row' + (entry.state ? ' state-' + entry.state : ''), dot,
      el('div', 'grow', el('div', 'name', entry.text), entry.note && el('div', 'note', entry.note)),
      lines.length ? el('div', 'right', el('div', 'name', lines[0]), lines.length > 1 ? el('div', 'muted', lines.slice(1).join(', ')) : null) : null);
  };
  const renderWidgets = (visible) => {
    $('widgets').hidden = !visible || !state.widgets.length;
    $('widgets').replaceChildren(...state.widgets.map((widget) => {
      const card = el('section', 'panel room', el('div', 'room-head', el('h2', '', widget.title)),
        el('div', 'items', ...widget.items.map(widgetRow)));
      card.style.setProperty('--n', Math.max(1, widget.items.length));
      return card;
    }));
  };

  const renderRooms = () => {
    const focused = document.activeElement && document.activeElement.dataset.id;
    const thermostats = [...devices('trv').values()];
    const shown = [];
    const rooms = [...state.rooms, { id: null, name: 'Ohne Raum', floor: null }];
    const position = (room) => { const i = FLOORS.indexOf(room.floor); return i < 0 ? FLOORS.length : i; };
    rooms.sort((a, b) => position(a) - position(b));

    for (const room of rooms) {
      const lamps = [...state.datapoints.values()].filter((d) => d.capability === 'switch' && d.room_id === room.id);
      const contacts = [...state.datapoints.values()].filter((d) => d.capability === 'contact' && d.room_id === room.id);
      const trvs = room.id === null ? [] : thermostats.filter((t) => t.current && t.current.room_id === room.id);
      const map = layout.rooms[String(room.id)] || {};
      const own = state.sensors.get(map.temperature);
      const humidity = state.sensors.get(map.humidity);
      const temperature = own || (trvs[0] && trvs[0].current);
      if (!lamps.length && !contacts.length && !trvs.length && !temperature && !humidity) continue;

      const byName = (a, b) => a.name.localeCompare(b.name, 'de');
      lamps.sort(byName);
      contacts.sort(byName);
      const climate = [humidity && 'Feuchte ' + show(humidity, 0), !own && temperature && 'Temperatur vom Thermostat'].filter(Boolean).join(', ');
      const items = [...trvs.map(thermostatRow), ...contacts.map(contactRow), ...lamps.map(lampRow)];
      const card = el('section', 'panel room',
        el('div', 'room-head', el('h2', '', room.name), temperature ? el('strong', '', show(temperature)) : null),
        el('div', 'muted climate', climate), el('div', 'items', ...items));
      // Wide screens: the room is as wide as its number of tiles needs
      card.style.setProperty('--n', Math.max(1, items.length));
      shown.push({ room, key: String(room.id), card });
    }
    // Selection: null = all, room id, 'floor:<id>' or 'log'. Before the first
    // data a selected room is not known yet.
    const matches = (entry, selection) => entry.key === selection || 'floor:' + entry.room.floor === selection;
    const selected = state.view === 'log' || shown.some((s) => matches(s, state.view)) ? state.view : null;
    document.body.classList.toggle('filtered', selected !== null);
    renderWidgets(selected === null);
    $('rooms').hidden = selected === 'log';
    $('log').hidden = selected !== 'log';
    $('rooms').replaceChildren(...shown.filter((s) => selected === null || matches(s, selected)).map((s) => s.card));
    // Without preventScroll the browser scrolls back to the switch on every message
    if (focused) { const again = $('rooms').querySelector(`[data-id="${focused}"]`); if (again) again.focus({ preventScroll: true }); }

    renderRoomBar(shown.map((s) => s.room), selected);
  };

  // Built again only if the rooms change, so the scroll position stays
  const renderRoomBar = (rooms, selected) => {
    const bar = $('roombar');
    const key = JSON.stringify(rooms.map((r) => [r.id, r.name, r.floor]));
    const rebuilt = bar.dataset.key !== key;
    if (rebuilt) {
      bar.dataset.key = key;
      const button = (view, label) => {
        const node = el('button', '', label);
        node.type = 'button';
        node.dataset.view = view;
        node.addEventListener('click', () => selectView(view));
        return node;
      };
      const group = (...children) => el('div', '', ...children);
      const nodes = [button('', 'Alle')];
      let floor = '';
      for (const room of rooms) {
        const node = button(String(room.id), room.name);
        if (room.floor === floor) {
          nodes.push(node);
          continue;
        }
        // The floor shows all its rooms, it stays in one line with the first one
        floor = room.floor;
        if (floor) {
          const all = button('floor:' + floor, floor.length <= 2 ? floor : room.floor_name);
          all.className = 'floor';
          all.title = room.floor_name + ', alle Räume';
          all.setAttribute('aria-label', all.title);
          nodes.push(group(all, node));
        } else {
          nodes.push(group(node));
        }
      }
      nodes.push(group(button('log', 'Protokoll')));
      bar.replaceChildren(...nodes);
    }
    for (const node of bar.querySelectorAll('button')) {
      const active = node.dataset.view === (selected || '');
      if (active && (rebuilt || node.getAttribute('aria-pressed') !== 'true')) {
        bar.scrollTo({ left: node.offsetLeft - (bar.clientWidth - node.offsetWidth) / 2 });
      }
      node.setAttribute('aria-pressed', String(active));
    }
  };

  // The selected room or floor is kept in the browser, the log is not
  const selectView = (view) => {
    state.view = view || null;
    try { if (view !== 'log') localStorage.setItem('room', view); } catch (error) { /* not allowed */ }
    window.scrollTo({ top: 0 });
    render();
  };

  const logTime = (iso) => {
    const date = new Date(iso);
    const day = date.toDateString() === new Date().toDateString() ? '' : date.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit' }) + ' ';
    return day + date.toLocaleTimeString('de-DE');
  };

  const renderFeed = () => {
    const entries = state.feed.map((e) => el('div', 'feed',
      el('div', 'feed-head', el('span', 'name', e.name), el('span', 'muted', logTime(e.on))),
      el('div', 'note k-' + e.kind, e.text), el('code', '', e.source)));
    $('feed').replaceChildren(...(entries.length ? entries : [el('p', 'muted', 'Noch keine Meldung seit dem Start')]));
  };

  const renderStatus = () => {
    let text = 'MQTT verbunden';
    if (!state.connected) text = 'Keine Verbindung zum Dashboard, Anzeige ist veraltet';
    else if (!state.status.restapi) text = state.status.loaded ? 'restapi nicht erreichbar' : 'Daten werden geladen';
    else if (!state.status.mqtt) text = 'MQTT getrennt, Rückmeldungen verzögert';
    else if (state.status.mqtt_hint) text = 'MQTT ohne Rückmeldung: ' + state.status.mqtt_hint;
    $('connection').textContent = text;
    $('connection').className = text === 'MQTT verbunden' ? '' : 'bad';
    $('last').textContent = state.last ? 'Letzte Meldung ' + state.last.toLocaleTimeString('de-DE') : '';
  };

  try { state.view = localStorage.getItem('room') || null; } catch (error) { /* not allowed */ }

  // Wide screens: the log ends at the lower edge of the window and scrolls itself
  const fitLog = () => {
    const free = window.innerHeight - window.scrollY - $('log').getBoundingClientRect().top - 16;
    $('log').style.setProperty('--log-height', Math.max(200, Math.floor(free)) + 'px');
  };
  window.addEventListener('resize', fitLog);

  let planned = false;
  const render = () => {
    if (planned) return;
    planned = true;
    setTimeout(() => { planned = false; renderStatus(); renderSummary(); renderRooms(); renderFeed(); fitLog(); }, 50);
  };

  const send = async (id, value) => {
    state.errors.delete(id);
    try {
      const response = await fetch(document.body.dataset.set.replace(/0$/, id), {
        method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Dashboard': '1' }, body: JSON.stringify({ value })
      });
      if (!response.ok) throw new Error();
    } catch (error) {
      state.errors.set(id, 'Befehl nicht angenommen');
      setTimeout(() => { state.errors.delete(id); render(); }, 8000);
    }
    render();
  };

  const source = new EventSource(document.body.dataset.stream);
  const on = (name, handler, live = true) => source.addEventListener(name, (event) => {
    handler(JSON.parse(event.data));
    if (live) state.last = new Date();
    render();
  });
  on('snapshot', (data) => {
    state.connected = true;
    state.status = data.status;
    state.rooms = data.rooms;
    state.datapoints = new Map(data.datapoints.map((d) => [d.id, d]));
    state.sensors = new Map(data.sensors.map((s) => [s.id, s]));
    state.widgets = data.widgets;
    state.feed = data.feed;
  }, false);
  on('status', (data) => { state.status = data; }, false);
  on('rooms', (data) => { state.rooms = data; }, false);
  on('widgets', (data) => { state.widgets = data; }, false);
  on('datapoint', (data) => { state.datapoints.set(data.id, data); });
  on('datapoint_deleted', (data) => { state.datapoints.delete(data.id); }, false);
  on('sensor', (data) => { state.sensors.set(data.id, data); });
  on('feed', (data) => { state.feed.unshift(data); state.feed.length = Math.min(state.feed.length, FEED_SIZE); });
  source.onerror = () => {
    state.connected = false;
    render();
    // After an HTTP error the browser does not try again by itself
    if (source.readyState === EventSource.CLOSED) setTimeout(() => location.reload(), 10000);
  };
  setInterval(render, 60000);
  render();
})();
