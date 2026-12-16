// Load the queries of the Fuseki and QLever benchmark of 2026-12-16 (../qlever-2026-12-16.md) into
// sqlib, each with the arguments of one call that the benchmark measured as its browser default, so
// a reader of sqlib's web UI can see what each store ran.
//
//   node load.mjs SQLIB_URL DRE_DIR
//
// DRE_DIR is a checkout of Kurrawong/disaster-resilience-explorer at the commit the justfile pins
// (dre_rev). It writes:
//
// - two backends, for the benchmark's Fuseki and QLever. Neither is hosted: their endpoints are
//   .invalid addresses, so a run fails at once;
// - the library `bench-fuseki`: the stored queries of pattern/kg/queries that the measured calls
//   ran, with the descriptions pattern/kg/bootstrap.mjs gives them;
// - the library `bench-qlever`: every query of pattern/kg/qlever/queries, described by its first
//   comment line;
// - for each query that a measured call ran, an argument set with that call's arguments, as the
//   query's browser default. The call is the first measured one in pattern/kg/measurements/
//   qlever-bench-2026-12-15/measured.json.gz, renamed as below, that ran the query, preferring calls
//   that occur in one session only. Fuseki's arguments are the call's URL parameters, as compare.mjs fills them, or
//   the arguments it posted to /execute;
//   QLever's come from translate() below, a copy of compare.mjs's.
//
// Neither library publishes tools. Running it again changes only what differs.
import { readFileSync, readdirSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [api, dre] = [process.argv[2].replace(/\/$/, ''), process.argv[3]];
const kg = join(dre, 'pattern/kg');
const NS = 'urn:jena-lucene-demo:bench-2026-12-15';  // kept, so a reload updates the same libraries
const RUN = '2026-12-16';
const SOURCE = 'Kurrawong/disaster-resilience-explorer';

async function call(method, path, body) {
  const res = await fetch(api + path, {
    method, headers: { accept: 'application/json', ...(body ? { 'content-type': 'application/json' } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  if (res.status === 404 && method === 'GET') return null;
  if (!res.ok) throw new Error(`${method} ${path} → ${res.status}: ${text.slice(0, 400)}`);
  return text ? JSON.parse(text) : null;
}
const at = (id) => encodeURIComponent(id);
const items = (x) => (Array.isArray(x) ? x : x?.items ?? x?.data ?? []);
const canon = (v) => JSON.stringify(v, (_k, x) => (x && typeof x === 'object' && !Array.isArray(x) ? Object.fromEntries(Object.entries(x).sort()) : x));

async function upsert(path, body) {
  const have = await call('GET', `${path}/${at(body.id)}`);
  if (!have) { await call('POST', path, body); return 'created'; }
  const { id, ...rest } = body;
  if (Object.entries(rest).some(([k, v]) => canon(have[k]) !== canon(v))) { await call('PUT', `${path}/${at(id)}`, rest); return 'updated'; }
  return 'unchanged';
}

// ------------------------------------------------------------- translate --
// From pattern/kg/qlever/compare.mjs at the pinned commit: the QLever queries and arguments for one
// app call. Keep it the same as there.
const F = 'urn:jena:lucene:field#';
const PARTS = { 'pattern-export-rdf': ['pattern-export-rdf', 'pattern-export-rdf-geometry'] };
const lit = (v) => ({ type: 'literal', value: String(v) });
const iri = (v) => ({ type: 'uri', value: v });
const rows = (vars, list) => ({ head: { vars }, results: { bindings: list.map((r) => Object.fromEntries(vars.map((v, i) => [v, r[i]]).filter(([, x]) => x !== undefined))) } });
function words(q) {
  if (!q || q === '*') return [];
  const terms = q.replace(/\b\w+:/g, ' ').replace(/[()]/g, ' ').split(/\s+/)
    .filter((t) => t && t !== 'AND' && t !== 'OR' && !/~\d+$/.test(t)).map((t) => t.replace(/\^\d+$/, '').toLowerCase())
    // A match-all term (`*`, or `docAll:*` once its field is gone) is no search word: the call takes the 0-word query.
    .filter((t) => t && t !== '*');
  const out = new Map();
  for (const t of terms) {
    const stem = t.replace(/\*$/, '');
    if (!out.has(stem) || t.endsWith('*')) out.set(stem, t);
  }
  return [...out.values()].slice(0, 2);
}

/** The CQL2-JSON filter as QLever parameters. */
function filters(f, p = {}) {
  if (!f) return p;
  if (f.op === 'and') { for (const x of f.args) filters(x, p); return p; }
  const field = f.args[0].property?.replace(F, '');
  const v = f.args[1];
  if (f.op === 's_intersects') p.bbox = v.bbox;
  else if (f.op === 'in') p[field] = v;
  else if (f.op === '=') p[field] = [v];
  else throw new Error(`filter ${f.op}`);
  return p;
}

/** The QLever queries and arguments for one tool call: [{ file, args, limits, total? }]. */
function translate(name, params) {
  const get = (k) => params.get(k);
  // facet and documents-query name their Lucene index: the reference index holds the features and
  // the classification items, the instance index the text items and the addresses.
  const ref = (get('index') ?? (name === 'facet' ? 'reference' : 'instance')) === 'reference';
  if (name === 'facet') name = ref ? 'features-facet' : 'documents-facet';
  else if (name === 'documents-query' && ref) name = 'reference-documents-query';
  const w = words(get('query'));
  const p = filters(get('filter') ? JSON.parse(get('filter')) : null);
  const wordArgs = w.map((x, i) => rows([`000w${i + 1}`], [[lit(x)]]));
  const bbox = p.bbox ?? p.location ?? p.addrLocation;
  const dbl = (x) => ({ type: 'literal', value: String(x), datatype: 'http://www.w3.org/2001/XMLSchema#double' });
  const int = (x) => ({ type: 'literal', value: String(x), datatype: 'http://www.w3.org/2001/XMLSchema#integer' });
  const box = bbox ? [rows(['x0', 'y0', 'x1', 'y1'], [bbox.map(dbl)])] : [];
  const fbox = box;
  const one = (v, list, mk) => (list ? [rows([v], list.map((x) => [mk(x)]))] : []);
  const n = w.length;
  if (name.startsWith('features-')) {
    const args = [...wordArgs, ...fbox, ...one('layer', p.layer, lit), ...one('fid', p.fid, int), ...one('anc', p.ancSte, iri)];
    const sfx = `${n}${bbox ? '-box' : ''}${p.ancSte ? '-anc' : ''}`;
    if (name === 'features-query') return [{ file: `features-query-${sfx}`, args, limits: [{ name: '1', value: Number(get('limit') ?? 50) }] }, { file: `features-count-${sfx}`, args, total: true }];
    // The facet's branches take the layer and ancestor lists again, under names of their own (gen.py).
    if (name === 'features-facet') return [{ file: `features-facet-${sfx}`, args: [...args, ...(p.ancSte ? [...one('layer2', p.layer, lit), ...one('anc2', p.ancSte, iri)] : [])] }];
    if (name === 'features-fids') return [{ file: 'features-fids', args, limits: [{ name: '1', value: Number(get('limit') ?? 200000) }] }];
  }
  if (name === 'addresses-query') {
    // With no words, the box is four constant parameters (addresses-query-0-box).
    const cbox = bbox && n === 0 ? ['x0', 'y0', 'x1', 'y1'].map((v, i) => rows([`000${v}`], [[dbl(bbox[i])]])) : box;
    const args = [...wordArgs, ...cbox, ...one('ste', p.addrSte, iri)];
    const sfx = `${n}${bbox ? '-box' : ''}`;
    return [{ file: `addresses-query-${sfx}`, args, limits: [{ name: '1', value: Number(get('limit') ?? 50) }] }, { file: `addresses-count-${sfx}`, args, total: true }];
  }
  if (name.startsWith('documents-') || name === 'reference-documents-query') {
    // The classes of the documents in Fuseki's reference and instance indexes (config.ttl).
    const REFERENCE = ['https://example.org/asgs/stat/def#ClassificationItem'];
    const INSTANCE = ['https://example.org/asgs/text/def#WikipediaArticle', 'https://example.org/asgs/places/def#HeritagePlace', 'https://example.org/asgs/places/def#DisasterEvent'];
    // Fuseki's reference index holds the classification items: QLever finds them by their type.
    if (name.startsWith('reference-')) p.docType ??= ['https://example.org/asgs/stat/def#ClassificationItem'];
    const args = [...wordArgs, ...one('class', name.startsWith('reference-') ? REFERENCE : INSTANCE, iri), ...one('type', p.docType, iri), ...one('area', p.docSa2, iri)];
    const sfx = `${n}${p.docSa2 ? '-area' : ''}`;
    if (name.endsWith('documents-query')) return [{ file: `documents-query-${sfx}`, args, limits: [{ name: '1', value: Number(get('limit') ?? 50) }] }, { file: `documents-count-${sfx}`, args, total: true }];
    return [{ file: `documents-facet-${sfx}`, args }];
  }
  return null; // runs unchanged (queries/<name>.rq)
}

/** Fuseki's arguments for a call: each URL parameter fills the VALUES variable of its name, as
 *  compare.mjs jenaArgs() does. */
async function fusekiArgs(text, params) {
  const groups = (await call('POST', '/detect-inputs', { query: text })).valuesInputs;
  const val = (v) => (/^https?:\/\//.test(v) ? iri(v) : lit(v));
  const out = [];
  for (const g of groups) {
    if (!g.some((v) => params.has(v))) continue;
    if (g.length === 1) out.push(rows(g, params.getAll(g[0]).map((v) => [val(v)])));
    else out.push(rows(g, [g.map((v) => (params.has(v) ? val(params.get(v)) : undefined))]));
  }
  return out;
}

/** A measured call's Fuseki arguments: a GET to a published tool names them as URL parameters; a
 *  POST to /execute carries them as SPARQL results tables. */
async function callArgs(c, text) {
  if (c.request.method === 'POST') return c.request.body.arguments ?? [];
  return fusekiArgs(text, new URL(c.request.url, 'http://x').searchParams);
}

/** SPARQL results tables and LIMIT values as an argument set's bindings. */
const bindings = (args, limits = []) => ({
  tupleBindings: args.map((a) => ({ variables: a.head.vars, rows: a.results.bindings.map((values) => ({ values })) })),
  scalarBindings: limits.map((l) => ({ parameterKind: 'limit', parameterName: l.name, numericValue: l.value })),
});
const sameBindings = (stored, b) =>
  canon((stored.tupleBindings ?? []).map((t) => [t.variables, (t.rows ?? []).map((r) => r.values)])) === canon(b.tupleBindings.map((t) => [t.variables, t.rows.map((r) => r.values)]))
  && canon((stored.scalarBindings ?? []).map((s) => [s.parameterKind, s.parameterName, s.numericValue])) === canon(b.scalarBindings.map((s) => [s.parameterKind, s.parameterName, s.numericValue]));

async function setDefault(libId, queryId, label, b) {
  const current = (await call('GET', `/queries/${at(queryId)}/browser-defaults`))?.argumentSet;
  if (current && sameBindings(await call('GET', `/argument-sets/${at(current)}`), b)) return 'unchanged';
  const created = await call('POST', '/argument-sets', { name: label, libraryId: libId, scope: 'query', targetId: queryId, ...b });
  await call('PUT', `/queries/${at(queryId)}/browser-defaults`, { argumentSet: created.id });
  if (current) await call('DELETE', `/argument-sets/${at(current)}`);
  return current ? 'replaced' : 'set';
}

async function ensureQuery(libId, backendId, id, name, description, text) {
  let outcome = await upsert('/queries', { id, name, description, isPartOf: [libId], defaultBackend: backendId });
  const versions = items(await call('GET', `/queries/${at(id)}/versions`));
  if (versions.at(-1)?.queryString !== text) {
    await call('POST', `/queries/${at(id)}/versions`, { queryVersion: { queryString: text, comment: `${SOURCE} pattern/kg, benchmark of ${RUN}` } });
    if (outcome === 'unchanged') outcome = 'versioned';
  }
  return outcome;
}

// ------------------------------------------------------------------ main --
// The 2026-12-16 run measured the calls of 2026-12-15 (pattern/kg/qlever/pool.py has a fixed seed and
// the KG did not change; the two runs' warm-*.json list the same 364 calls in the same order). Its
// recording renamed the 14 calls of the three merged queries and gave them the index argument
// (disaster-resilience-explorer 3a9c7b8); the same rename applies here to the measured calls.
const MERGED = { 'features-facet': ['facet', 'reference'], 'documents-facet': ['facet', 'instance'], 'reference-documents-query': ['documents-query', 'reference'] };
function merged(c) {
  const to = MERGED[c.name];
  if (!to) return c;
  const u = new URL(c.request.url, 'http://x');
  const params = new URLSearchParams([['index', to[1]], ...u.searchParams]);
  const url = `${u.pathname.replace(/[^/]+$/, to[0])}?${params}`;
  return { ...c, name: to[0], request: { ...c.request, url } };
}
const measured = JSON.parse(gunzipSync(readFileSync(join(kg, 'measurements/qlever-bench-2026-12-15/measured.json.gz'))))
  .map(merged)
  .sort((a, b) => (a.repeat ? 1 : 0) - (b.repeat ? 1 : 0) || a.order - b.order);
const { TOOLS, texts } = await import(pathToFileURL(join(kg, 'bootstrap.mjs')).href);
const fusekiTexts = texts();
const report = { backends: {}, libraries: {}, fuseki: {}, qlever: {}, removed: [] };
const loaded = new Set();

const stores = {
  fuseki: { name: `Benchmark ${RUN}: Fuseki (not hosted)`, endpoint: 'http://bench-fuseki.invalid/pattern/sparql',
    description: `Fuseki with Lucene and the national KG of ${SOURCE} snapshot f0a27655dfdbc210, 169 million quads, used for the benchmark of ${RUN} and not hosted: a run fails.` },
  qlever: { name: `Benchmark ${RUN}: QLever (not hosted)`, endpoint: 'http://bench-qlever.invalid/',
    description: `QLever with the same KG, its materialised views and BM25 text index (${SOURCE} pattern/kg/qlever), used for the benchmark of ${RUN} and not hosted: a run fails.` },
};
const libs = {
  fuseki: { slug: 'bench-fuseki', name: `Benchmark ${RUN}: Fuseki queries`,
    description: `The stored queries Fuseki ran in the Fuseki and QLever benchmark of ${RUN} (${SOURCE} pattern/kg/queries). Each query's browser default holds the arguments of one measured call. Not runnable here: the benchmark's stores are not hosted.` },
  qlever: { slug: 'bench-qlever', name: `Benchmark ${RUN}: QLever queries`,
    description: `The QLever queries that answered the same calls in the benchmark of ${RUN} (${SOURCE} pattern/kg/qlever/queries, written by gen.py and by hand): one per call shape, word count and filter. ?000w1 and ?000w2 are constant parameters. Calls that run the same query on both stores, such as the area statistics, ran the Fuseki library's query. Each query that a measured call ran has that call's arguments as its browser default. Not runnable here.` },
};
for (const s of ['fuseki', 'qlever']) {
  const backend = `${NS}:backend:${s}`, lib = `${NS}:library:${s}`;
  report.backends[s] = await upsert('/backends', { id: backend, backendType: 'http', queryMethod: 'post', ...stores[s] });
  report.libraries[s] = await upsert('/libraries', { id: lib, ...libs[s], publishAll: false, defaultBackend: backend });
}

// Fuseki: the queries the measured calls ran.
const fLib = `${NS}:library:fuseki`, fBackend = `${NS}:backend:fuseki`;
for (const name of [...new Set(measured.map((c) => c.name))].sort()) {
  const text = fusekiTexts.get(name);
  if (!text) throw new Error(`no pattern/kg/queries/${name}.rq`);
  const id = `${NS}:fuseki:${name}`;
  loaded.add(id);
  const outcome = await ensureQuery(fLib, fBackend, id, name, TOOLS[name]?.description ?? '', text);
  const c = measured.find((x) => x.name === name);
  const def = await setDefault(fLib, id, `Measured call ${c.order} (session ${c.session})`, bindings(await callArgs(c, text)));
  report.fuseki[name] = `${outcome}, default ${def}`;
}

// QLever: every generated query, and the first measured call that ran each.
const qLib = `${NS}:library:qlever`, qBackend = `${NS}:backend:qlever`;
const qdir = join(kg, 'qlever/queries');
const firstCall = new Map();
for (const c of measured) {
  const params = new URL(c.request.url, 'http://x').searchParams;
  for (const t of (c.request.method === 'GET' && translate(c.name, params)) || (PARTS[c.name] ?? [c.name]).map((file) => ({ file, args: null }))) {
    if (!firstCall.has(t.file)) firstCall.set(t.file, { c, t });
  }
}
for (const f of readdirSync(qdir).filter((x) => x.endsWith('.rq')).sort()) {
  const name = f.slice(0, -3), text = readFileSync(join(qdir, f), 'utf8');
  const id = `${NS}:qlever:${name}`;
  loaded.add(id);
  const outcome = await ensureQuery(qLib, qBackend, id, name, text.match(/^# (.*)$/m)?.[1] ?? '', text);
  const hit = firstCall.get(name);
  let def = 'none (no measured call ran it)';
  if (hit) {
    // A query that runs unchanged on both stores takes Fuseki's arguments.
    const args = hit.t.args ?? await callArgs(hit.c, text);
    def = await setDefault(qLib, id, `Measured call ${hit.c.order} (session ${hit.c.session})`, bindings(args, hit.t.limits));
  }
  report.qlever[name] = `${outcome}, default ${def}`;
}

// A query that an earlier run loaded and this one did not, such as a query the benchmark merged
// into another, is removed with its browser default.
for (const q of items(await call('GET', '/queries'))) {
  if (loaded.has(q.id) || !(q.isPartOf ?? []).some((l) => l === fLib || l === qLib)) continue;
  const current = (await call('GET', `/queries/${at(q.id)}/browser-defaults`))?.argumentSet;
  await call('DELETE', `/queries/${at(q.id)}`);
  if (current) await call('DELETE', `/argument-sets/${at(current)}`).catch(() => {});
  report.removed.push(q.name);
}
console.log(JSON.stringify(report, null, 2));
