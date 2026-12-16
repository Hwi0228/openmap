'use strict';

const uri = process.env.MONGODB_URL || '';
const schemeEnd = uri.indexOf('://');
if (schemeEnd < 0) {
  process.stderr.write('Invalid MONGODB_URL scheme.\n');
  process.exit(1);
}

const scheme = uri.slice(0, schemeEnd + 3);
if (!/^mongodb(?:\+srv)?:\/\/$/i.test(scheme)) {
  process.stderr.write('MONGODB_URL must use mongodb:// or mongodb+srv://.\n');
  process.exit(1);
}

const authorityStart = scheme.length;
const separator = uri.lastIndexOf('@');
if (separator < authorityStart) {
  process.stdout.write(uri);
  process.exit(0);
}

const userInfo = uri.slice(authorityStart, separator);
const colon = userInfo.indexOf(':');
if (colon < 0) {
  process.stderr.write('MONGODB_URL credentials are malformed.\n');
  process.exit(1);
}

function decodeOnce(value) {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

function encodeCredential(value) {
  return encodeURIComponent(decodeOnce(value)).replace(/[!'()*]/g, char =>
    `%${char.charCodeAt(0).toString(16).toUpperCase()}`
  );
}

const username = userInfo.slice(0, colon);
const password = userInfo.slice(colon + 1);
const normalized =
  uri.slice(0, authorityStart) +
  encodeCredential(username) + ':' +
  encodeCredential(password) + '@' +
  uri.slice(separator + 1);

process.stdout.write(normalized);
