// Render exposes PORT as a string. Node interprets a string passed to
// server.listen() as a Unix socket path, not a TCP port. Convert numeric
// strings to numbers so TheTree binds to Render's public TCP port.
const net = require('node:net');

const originalListen = net.Server.prototype.listen;

net.Server.prototype.listen = function (...args) {
  if (typeof args[0] === 'string' && /^\d+$/.test(args[0])) {
    args[0] = Number(args[0]);
  }

  return originalListen.apply(this, args);
};
