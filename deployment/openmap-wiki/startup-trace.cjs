'use strict';

const Module = require('node:module');
const net = require('node:net');
const childProcess = require('node:child_process');
const fs = require('node:fs');

const started = process.hrtime.bigint();
const sinceStartMs = () => Number(process.hrtime.bigint() - started) / 1e6;
const log = message => process.stdout.write(`[startup-trace +${sinceStartMs().toFixed(0)}ms] ${message}\n`);

log('Node preload active');

const originalLoad = Module._load;
Module._load = function tracedLoad(request, parent, isMain) {
  const begin = process.hrtime.bigint();
  try {
    const value = originalLoad.apply(this, arguments);
    const elapsed = Number(process.hrtime.bigint() - begin) / 1e6;
    if (elapsed >= 100 && sinceStartMs() < 180000) {
      log(`module loaded: ${String(request).slice(0, 96)} (${elapsed.toFixed(0)}ms)`);
    }
    return value;
  } catch (error) {
    if (sinceStartMs() < 180000) {
      log(`module load failed: ${String(request).slice(0, 96)} (${error?.name || 'Error'})`);
    }
    throw error;
  }
};

const originalListen = net.Server.prototype.listen;
net.Server.prototype.listen = function tracedListen(...args) {
  log('net.Server.listen invoked');
  return originalListen.apply(this, args);
};

const originalExecSync = childProcess.execSync;
childProcess.execSync = function tracedExecSync(command, ...args) {
  const begin = process.hrtime.bigint();
  const commandText = String(command).trim();
  const cmd = commandText.split(/\s+/, 1)[0].slice(0, 32);
  const caller = (new Error().stack || '').split('\n').slice(2, 6).map(line => line.trim()).join(' <- ');
  if (sinceStartMs() < 180000) log(`execSync started: ${cmd}; caller=${caller}`);
  try {
    return originalExecSync.call(this, command, ...args);
  } finally {
    const elapsed = Number(process.hrtime.bigint() - begin) / 1e6;
    if (sinceStartMs() < 180000) log(`execSync finished: ${cmd} (${elapsed.toFixed(0)}ms)`);
  }
};

for (const method of ['readdirSync', 'readFileSync', 'statSync', 'copyFileSync']) {
  const original = fs[method];
  if (typeof original !== 'function') continue;
  fs[method] = function tracedFsCall(...args) {
    const begin = process.hrtime.bigint();
    try {
      return original.apply(this, args);
    } finally {
      const elapsed = Number(process.hrtime.bigint() - begin) / 1e6;
      if (elapsed >= 250 && sinceStartMs() < 180000) log(`fs.${method} took ${elapsed.toFixed(0)}ms`);
    }
  };
}

const heartbeat = setInterval(() => {
  if (sinceStartMs() < 180000) log(`event loop alive; uptime=${process.uptime().toFixed(0)}s`);
}, 15000);
heartbeat.unref();

process.on('uncaughtExceptionMonitor', error => {
  log(`uncaught exception: ${error?.name || 'Error'} code=${error?.code || 'none'}`);
});
process.on('unhandledRejection', reason => {
  const error = reason instanceof Error ? reason : null;
  log(`unhandled rejection: ${error?.name || typeof reason} code=${error?.code || 'none'}`);
});
