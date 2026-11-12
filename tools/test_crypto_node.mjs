// Verifica que el formato cifrado por build_real.py se descifra con WebCrypto (mismo API del navegador). No imprime la contraseña.
import fs from 'fs'; import { webcrypto as c } from 'crypto';
const pw = process.env.AR_MEDICO_PASSWORD; if (!pw) { console.log('sin contraseña'); process.exit(2); }
const dir = new URL('../real/', import.meta.url).pathname; const idx = JSON.parse(fs.readFileSync(dir + 'index.json'));
const hex = h => Uint8Array.from(h.match(/../g).map(x => parseInt(x, 16)));
const km = await c.subtle.importKey('raw', new TextEncoder().encode(pw), 'PBKDF2', false, ['deriveKey']);
const mk = async p => c.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt: hex(idx.salt), iterations: idx.iterations }, p, { name: 'AES-GCM', length: 256 }, false, ['decrypt']);
const key = await mk(km);
const dec = async (n, k) => { const b = new Uint8Array(fs.readFileSync(dir + n)); return c.subtle.decrypt({ name: 'AES-GCM', iv: b.slice(0, 12), additionalData: new TextEncoder().encode(n + idx.aad_suffix) }, k, b.slice(12)); };
const cj = JSON.parse(new TextDecoder().decode(await dec(idx.entry, key)));
console.log('caso descifrado OK; hallazgos:', cj.findings.length, '| iteraciones:', idx.iterations);
const m = await dec('m.bin', key); console.log('modelo GLB bytes:', m.byteLength, 'magic:', new TextDecoder().decode(new Uint8Array(m).slice(0, 4)));
const bad = await c.subtle.importKey('raw', new TextEncoder().encode(pw + 'x'), 'PBKDF2', false, ['deriveKey']);
try { await dec(idx.entry, await mk(bad)); console.log('ERROR: aceptó contraseña incorrecta'); } catch { console.log('contraseña incorrecta rechazada OK'); }
