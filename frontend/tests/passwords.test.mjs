// Generated staff passwords and the username rule (src/lib/passwords.ts).
// Run: npm test
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { generatePassword, isValidStaffUsername, STAFF_PASSWORD_MIN } from '../src/lib/passwords.ts';

test('a generated password meets the API minimum and avoids look-alike characters', () => {
  for (let i = 0; i < 200; i++) {
    const p = generatePassword();
    assert.ok(p.length >= STAFF_PASSWORD_MIN);
    assert.match(p, /^[abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789]+$/);
  }
});

test('a short length is raised to the minimum, a longer one is kept', () => {
  assert.equal(generatePassword(4).length, STAFF_PASSWORD_MIN);
  assert.equal(generatePassword(20).length, 20);
});

test('generated passwords differ from each other', () => {
  const set = new Set(Array.from({ length: 50 }, () => generatePassword()));
  assert.equal(set.size, 50);
});

test('username rule matches the API', () => {
  for (const ok of ['sara', 'omar.ali', 'a_b-c', 'user123']) assert.equal(isValidStaffUsername(ok), true, ok);
  for (const bad of ['ab', 'Sara', 'has space', 'x'.repeat(33), 'سارة', '']) assert.equal(isValidStaffUsername(bad), false, bad);
});
