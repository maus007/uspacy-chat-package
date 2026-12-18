// Traffic-capture hook for reverse-engineering the uspacy web client.
//
// Pass the whole file as `initScript` to chrome-devtools `navigate_page`
// (it runs before the page's own scripts on the NEXT navigation only).
// It records, inside the page, everything the SPA sends/receives:
//   - XHR / fetch  (method, url, request body, status, response body)
//   - WebSocket frames (Socket.IO: "42[...]" = event, "42<n>[...]" = event with ack
//     id <n>, "43<n>[...]" = the ack reply)
// Use it instead of list_network_requests/get_network_request, which dump the
// full JWT in every request header and cannot see WebSocket frames.
//
// Then read results with evaluate_script, e.g.
//   () => { window.__mark = window.__log.length; /* ...click something... */ }
//   () => window.__dump()
//
// Helpers exposed on window:
//   __log          raw array of captured entries
//   __mark         index; __dump() prints entries after it (set it before each action)
//   __dump(from?)  compact, JWT-redacted, noise-filtered strings
//   __clickAt(x,y) dispatch a full pointer/mouse click at viewport coords (works on <svg>
//                  icons that have no .click())
//   __menu()       text of currently open MUI menu items / dialogs
(() => {
  if (window.__hooked) return;
  window.__hooked = true;
  window.__log = [];
  window.__mark = 0;
  const push = (e) => { try { window.__log.push(e); } catch (_) {} };

  const OWS = window.WebSocket;
  window.WebSocket = function (...a) {
    const ws = new OWS(...a);
    const url = a[0];
    push({ t: 'ws-open', url });
    const send = ws.send.bind(ws);
    ws.send = (d) => { push({ t: 'ws-out', url, d: String(d).slice(0, 3000) }); return send(d); };
    ws.addEventListener('message', (ev) => push({ t: 'ws-in', url, d: String(ev.data).slice(0, 3000) }));
    return ws;
  };
  window.WebSocket.prototype = OWS.prototype;
  Object.assign(window.WebSocket, { CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3 });

  const OF = window.fetch;
  window.fetch = async (...a) => {
    const [u, o] = a;
    const r = await OF(...a);
    try {
      r.clone().text().then((b) => push({
        t: 'fetch', m: (o && o.method) || 'GET', u: String((u && u.url) || u),
        body: o && typeof o.body === 'string' ? o.body.slice(0, 2000) : undefined,
        s: r.status, resp: b.slice(0, 3000),
      }));
    } catch (_) {}
    return r;
  };

  const OO = XMLHttpRequest.prototype.open;
  const OS = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (m, u) { this.__m = m; this.__u = u; return OO.apply(this, arguments); };
  XMLHttpRequest.prototype.send = function (b) {
    this.addEventListener('loadend', () => {
      let resp = '';
      try { resp = (this.responseText || '').slice(0, 3000); } catch (_) {}
      push({
        t: 'xhr', m: this.__m, u: this.__u,
        body: typeof b === 'string' ? b.slice(0, 2000) : (b ? '[binary/form]' : undefined),
        s: this.status, resp,
      });
    });
    return OS.apply(this, arguments);
  };

  const NOISE = /localization|intercom|facebook|favicon|googleapis|announces|\.png|\.ico|ReactionsAPI/;
  window.__dump = (from) => window.__log
    .slice(from === undefined ? window.__mark : from)
    .filter((x) => !NOISE.test(x.u || x.url || ''))
    .filter((x) => !/"d":"[23]"/.test(JSON.stringify(x)))   // socket.io ping/pong
    .map((x) => JSON.stringify(x).replace(/eyJ[\w-]+\.[\w-]+\.[\w-]+/g, '<JWT>').slice(0, 1200));

  window.__clickAt = (x, y) => {
    const el = document.elementFromPoint(x, y);
    const t = el.closest('button,[role=button],li,a') || el;
    for (const ty of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
      t.dispatchEvent(new MouseEvent(ty, { bubbles: true, cancelable: true, view: window, clientX: x, clientY: y }));
    }
    return t.tagName + ':' + (t.innerText || '').slice(0, 40);
  };

  window.__menu = () => [...document.querySelectorAll('[role=menu] li,[role=menuitem],[role=dialog]')]
    .map((e) => e.innerText.trim().slice(0, 200));
})();
