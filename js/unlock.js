// Descifrado en el navegador (WebCrypto): AES-256-GCM, clave = PBKDF2-SHA256(contraseña, sal aleatoria, >= 600 000 iteraciones).
// Formato de cada archivo: iv(12) || ciphertext+tag(16); AAD = nombre del archivo + sufijo del índice. La contraseña nunca se envía a ningún servidor.
const enc = new TextEncoder(), dec = new TextDecoder();
const hex2u8 = h => Uint8Array.from(h.match(/../g).map(x => parseInt(x, 16)));

export async function openVault(base, password, onProgress = () => { }) {
  if (!globalThis.crypto?.subtle) throw new Error('Este navegador necesita HTTPS (o localhost) para usar WebCrypto.');
  const idx = await (await fetch(base + 'index.json', { cache: 'no-store' })).json();
  if (idx.v !== 1 || idx.kdf !== 'PBKDF2-SHA256' || idx.iterations < 600000) throw new Error('Formato de bóveda no soportado.');
  onProgress('Derivando clave…');
  const km = await crypto.subtle.importKey('raw', enc.encode(password), 'PBKDF2', false, ['deriveKey']);
  const key = await crypto.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt: hex2u8(idx.salt), iterations: idx.iterations }, km, { name: 'AES-GCM', length: 256 }, false, ['decrypt']);
  const cache = new Map();
  const get = async (name) => {
    if (!cache.has(name)) cache.set(name, (async () => {
      const r = await fetch(base + name); if (!r.ok) throw new Error('Falta ' + name);
      const buf = new Uint8Array(await r.arrayBuffer());
      return crypto.subtle.decrypt({ name: 'AES-GCM', iv: buf.slice(0, 12), additionalData: enc.encode(name + idx.aad_suffix) }, key, buf.slice(12));
    })());
    return cache.get(name);
  };
  let caseBuf;
  try { caseBuf = await get(idx.entry); } catch (e) { cache.clear(); throw new Error('Contraseña incorrecta.'); }
  const caseData = JSON.parse(dec.decode(caseBuf));
  const assets = caseData.assets || {};
  // Resolver de archivos del caso: nombre lógico -> bytes descifrados (gunzip si corresponde)
  const fetchBuf = async (file) => {
    const buf = await get(assets[file] || file);
    if (/\.gz$/i.test(file)) { const ds = new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))); return ds.arrayBuffer(); }
    return buf;
  };
  return { caseData, fetchBuf };
}
