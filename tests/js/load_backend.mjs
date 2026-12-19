// Loads js/backend.js in a sandbox with a fake Supabase client, so the schema-compatibility logic can be
// tested without a network. `db(req)` answers each request: return {data} or {error: {code, message}}.
import fs from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');

export function loadBackend(db, { demo = false } = {}) {
  const log = [];
  const builder = (base) => {
    const req = { ...base, ops: [] };
    const b = new Proxy({}, {
      get(_, k) {
        if (k === 'then') return (res, rej) => { log.push(req); return Promise.resolve().then(() => db(req)).then(r => ({ data: r.data ?? null, error: r.error ?? null })).then(res, rej) };
        return (...args) => { if (k === 'select' && !req.cols) req.cols = args[0]; req.ops.push([k, ...args]); return b };
      }
    });
    return b;
  };
  const client = {
    from: table => builder({ table }),
    rpc: (fn, args) => builder({ rpc: fn, args }),
    auth: { onAuthStateChange() { }, getSession: async () => ({ data: { session: { user: { id: 'u1', email: 'x@example.test' } } } }) },
  };
  const store = new Map();
  const sessionStorage = { getItem: k => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v)), removeItem: k => store.delete(k) };
  const window = {
    BH_CONFIG: demo ? {} : { supabaseUrl: 'https://example.supabase.co', supabaseAnonKey: 'test' },
    supabase: { createClient: () => client }, BHShip: { clean: v => v },
  };
  const warnings = [];
  const ctx = {
    window, sessionStorage, localStorage: sessionStorage, location: { origin: 'https://binderhub.test', pathname: '/' },
    console: { ...console, warn: (...a) => warnings.push(a) }, crypto: globalThis.crypto, fetch: async () => { throw new Error('no network in tests') },
    document: { createElement: () => ({}), head: { appendChild() { } } }, setTimeout, structuredClone,
  };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(ROOT, 'js/backend.js'), 'utf8'), ctx, { filename: 'backend.js' });
  return { BH: window.BH, log, warnings, store };
}
