/* KATS + KAT ART unified site server (zero dependencies)
 * Run: node server.js   (or set PORT=xxxx)
 * Serves the website and stores feedback tickets in tickets.json.
 */
const http = require('http');
const fs = require('fs');
const path = require('path');

const ROOT = __dirname;
const PORT = Number(process.env.PORT) || 3000;
const TICKETS_FILE = path.join(ROOT, 'tickets.json');
const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.webp': 'image/webp',
  '.gif': 'image/gif',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
  '.kat': 'application/json'
};

function readTickets() {
  try {
    const data = JSON.parse(fs.readFileSync(TICKETS_FILE, 'utf8'));
    return Array.isArray(data) ? data : [];
  } catch (_) { return []; }
}
function writeTickets(tickets) {
  const tmp = TICKETS_FILE + '.tmp';
  fs.writeFileSync(tmp, JSON.stringify(tickets, null, 2), 'utf8');
  fs.renameSync(tmp, TICKETS_FILE);
}
function sendJSON(res, code, obj) {
  const body = JSON.stringify(obj);
  res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
  res.end(body);
}
function readBody(req) {
  return new Promise((resolve, reject) => {
    let data = '';
    req.on('data', chunk => {
      data += chunk;
      if (data.length > 20000) { reject(new Error('Payload too large')); req.destroy(); }
    });
    req.on('end', () => resolve(data));
    req.on('error', reject);
  });
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
  let pathname;
  try { pathname = decodeURIComponent(url.pathname); } catch (_) { return sendJSON(res, 400, { error: 'Bad path' }); }

  if (pathname === '/api/tickets' && req.method === 'GET') {
    return sendJSON(res, 200, { tickets: readTickets() });
  }
  if (pathname === '/api/tickets' && req.method === 'POST') {
    try {
      const body = JSON.parse(await readBody(req));
      const message = String(body.message || '').trim();
      if (!message || message.length > 2000) return sendJSON(res, 400, { error: 'Message must be 1-2000 characters.' });
      const ticket = {
        id: 'KAT-' + Math.random().toString(36).slice(2, 6).toUpperCase(),
        name: String(body.name || 'Anonymous').trim().slice(0, 60) || 'Anonymous',
        category: ['Bug', 'Feature', 'General'].includes(body.category) ? body.category : 'General',
        message,
        page: String(body.page || '').slice(0, 200),
        createdAt: new Date().toISOString(),
        stored: 'server'
      };
      const tickets = readTickets();
      tickets.push(ticket);
      writeTickets(tickets.slice(-500));
      return sendJSON(res, 201, { ticket });
    } catch (err) {
      return sendJSON(res, 400, { error: err.message || 'Invalid ticket' });
    }
  }

  if (req.method !== 'GET' && req.method !== 'HEAD') {
    res.writeHead(405); return res.end('Method not allowed');
  }
  if (pathname.endsWith('/')) pathname += 'index.html';
  const filePath = path.resolve(ROOT, '.' + pathname);
  if (!filePath.startsWith(ROOT + path.sep) && filePath !== ROOT) {
    res.writeHead(403); return res.end('Forbidden');
  }
  fs.readFile(filePath, (err, data) => {
    if (err) { res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' }); return res.end('Not found'); }
    res.writeHead(200, { 'Content-Type': MIME[path.extname(filePath).toLowerCase()] || 'application/octet-stream' });
    res.end(req.method === 'HEAD' ? undefined : data);
  });
});

if (!fs.existsSync(TICKETS_FILE)) writeTickets([]);
server.listen(PORT, () => console.log(`KATS + KAT ART server running at http://localhost:${PORT}`));
