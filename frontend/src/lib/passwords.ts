// A random password for a new staff account (Settings → Staff). Letters and
// digits without look-alikes (no 0/O, 1/l/I) so it can be read out or typed
// from a message; at least 10 characters, which is what the API requires.

export const STAFF_PASSWORD_MIN = 10;

const ALPHABET = 'abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789';

/** Uniform pick (rejection sampling, so no modulo bias). */
function randomIndex(limit: number): number {
  const max = Math.floor(0x100000000 / limit) * limit;
  const buf = new Uint32Array(1);
  do {
    crypto.getRandomValues(buf);
  } while (buf[0] >= max);
  return buf[0] % limit;
}

export function generatePassword(length = 14): string {
  const size = Math.max(length, STAFF_PASSWORD_MIN);
  let out = '';
  for (let i = 0; i < size; i++) out += ALPHABET[randomIndex(ALPHABET.length)];
  return out;
}

/** Same rule as the API (username: lower-case letters, digits, . _ -). */
export function isValidStaffUsername(value: string): boolean {
  return /^[a-z0-9._-]{3,32}$/.test(value);
}
