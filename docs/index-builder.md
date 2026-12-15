# Index builder: design

The index builder is the start of the site's Index configuration page. It builds a `text:TextIndexShacl` definition for the Kurrawong/faceted-search-for-apache-jena fork from the data that will be indexed: it lists the classes in a sample, profiles each class's properties on request, and lets the reader choose which classes become shapes, which properties or paths feed which fields, and what type each field has. The result is a whole Fuseki configuration file, `config.ttl`, that `fuseki-server --config` runs.

The code is generic and lives in wrybill (`packages/core/src/indexconfig/` and `packages/app/src/index-builder.ts`, route `/index-builder`). This repository supplies the index-config library that edits and checks the definition, as a sqlib export bundle, and the site's settings that point wrybill at it.

Owner decisions of 2026-11-19 that shape it (pm3 project `jena-facet`): no server holds a reader's index definition; the export is the whole assembler file; validators are SPARQL only; a new index defaults to TDB2 and a Lucene directory on disk, with the IRI `urn:index:<slug>`; only existing vocabulary is used.

## Data source

The builder profiles the source open in wrybill, whatever its kind: Turtle loaded into the page from the Open page (paste, file or URL), or a SPARQL endpoint the browser queries directly. On the demo site the default source is the site's own endpoint, `/mining/query`, which holds the mining sample. Nothing about the source or the definition is sent to a server other than the profiling queries themselves, which go to the source.

## Queries

### Profiling

Three SELECT queries in wrybill's own library (`packages/core/src/sparql/queries.ts`), run by name through the source's runner. Every value is a `VALUES ?x { UNDEF }` or `LIMIT 000n` parameter. Labels for classes, properties and example instances come from the label cache, not from the queries.

| Query | Parameters | Returns | When it runs |
| --- | --- | --- | --- |
| `wrybill-profile-classes` | `LIMIT 0001` (classes, default 200) | One row per class: `?class`, `?instances`, `?example` (one instance) | When the page opens |
| `wrybill-profile-properties` | `?class`, `LIMIT 0001` (instances sampled, default 1,000) | One row per property used by the sampled instances: subjects that have it, values, IRI, literal and blank-node values, distinct values, datatypes, average and longest literal length, and three sample values | When a class card is expanded |
| `wrybill-profile-next` | `?class`, `?property`, `LIMIT 0001` | The same columns for the properties of the values reached through `?property` from sampled instances: the second step of a path | When a property's step button is pressed |
| `wrybill-profile-next2` | `?class`, `?property1`, `?property2`, `LIMIT 0001` | The same, for the third step | When **Next ›** is pressed on a second-step row |
| `wrybill-profile-inverse` | `?class`, `LIMIT 0001` | The properties whose objects are sampled instances, with how many instances each reaches | When **Linked from ‹** is pressed |
| `wrybill-profile-schemes` | `?class`, `?property`, `LIMIT 0001` | The schemes of the terms a property reaches, with term counts | When **Index these terms for lookup?** is accepted |

The profile columns gain `?terms`, the values that are `skos:Concept` or have `skos:inScheme`, which decides whether a row offers the reference index.

The share shown for a property is subjects that have it divided by the instances sampled, labelled "of N sampled". The sample is the first N instances the source returns, without ordering, because ordering a large class to pick a random sample costs more than the profile itself.

### Definition

The definition is edited only by the index-config library's parameterised updates and checked only by its `check-*` queries, run in the page by `@sparql-query-lib/runtime` over an Oxigraph store (`@sparql-query-lib/runtime-oxigraph`). The library is exported with its updates (`sqlib export --updates`, from recalcitrantsupplant/sqlib#232) to [`index-config/bundle.json`](../index-config/bundle.json), which `just -f index-config/justfile bundle` rebuilds and the site serves beside wrybill.

| Builder action | Library call |
| --- | --- |
| New index (name, Lucene directory, TDB2 directory, service name) | `put-index`, then `export-assembler` once, whose service and dataset triples are added to the store |
| Index a class | `add-shape` |
| Skip an indexed class | `remove-shape` |
| Tick a property, or add a path, with a field | `put-field` when the field is new, then `bind-field` |
| Untick | `unbind-field` |
| Change a field's type or flags | **Edit** in the field view opens the field editor of the earlier index-config form, shared by both; **Save field** runs `put-field` with the flags that differ from the fork's defaults; a field marked "not editable here" cannot be changed, because `put-field` would replace its analyzer without the analyzer's settings |
| Delete a field no shape uses | `remove-field` |
| Checks | every `check-*` query, each with no `?index` argument |
| Index terms for lookup | `put-index` and `add-shape` for the reference index with its fields, once; then `add-dataset-index`, a new update in the library that appends an index to the dataset's `text:indexes`, turning a single value into a list |

An update whose checks refuse its arguments writes nothing. The runtime returns no refusal reason, so the builder compares the store's size before and after and shows "Not applied".

## One page

The Index configuration link opens the builder at `/index-builder`. The earlier form at `/index-config`, which ran the index-config tools on the sqlib server, is no longer a page of the site: Caddy redirects its address to the builder, and the builder's field view uses its field editor.

## Layout

The page has two panels side by side, with the configuration file below them or beside them on a wide screen. On a phone the panels stack. **Swap** exchanges the two panels. Each index has one colour, used everywhere that index appears: its panel's edge, its chips on fields, its lines in `config.ttl` and its entry in the checks.

| Part | Colour | Contents |
| --- | --- | --- |
| Instance index (left by default) | The accent colour | The target classes as cards, as before: label, count, one instance, Index or Skip. Expanding a card lists its properties. |
| Reference index (right, opened on demand) | A second colour, teal | One card per term set: the concept scheme, its label, how many terms, and the instance fields whose values are in it, worked out from the data. The index itself is one shape for `skos:Concept` with a label field, a prefix field for typeahead, an exact-label field and a scheme facet, as in the fork's demo configuration. |
| `config.ttl` | Each index's lines marked with its colour | The whole file as it is built, updated after each change, with **Download** beside it. **Hide** closes it; `ttl=0` in the address keeps it closed. |

### Reference index

When the source has concept schemes and there is no reference index, the page opens with the reference panel first (`first=ref` in the address) and proposes the standard term shape for every scheme it found, in one click: **Index N schemes for lookup**. After that the instance panel comes first, and a bound field whose values are terms in those schemes shows them as covered. A source with no schemes starts with the instance panel.

The two indexes need no link: a search looks a term up in the reference index and queries the instance index by the term's IRI. The builder warns, apart from the checks, when a bound instance field's sampled values are terms of a scheme that no reference index covers, naming the field and the scheme. The warning reads the definition and the data sample, so it runs in the builder rather than in the library's `check-*` queries, and it does not change "Checks pass".

When a property's values are mostly controlled terms (typed `skos:Concept`, or in a scheme with `skos:inScheme`), its row shows **Index these terms for lookup?** instead of offering the terms' own properties as further steps. Accepting creates the reference index if there is none, with its shape and fields, and adds it to the dataset's `text:indexes`. A term set is keyed by its scheme, not by the path that reached it: `commodity` on sites and `commodity` on reports both point to the Commodities set.

The term sets are worked out from the data on the page and cannot be chosen one by one. The fork's `IndexProfile` holds only a shape's `sh:targetClass` values, and the value constraints and the `sh:node` occurrence filters from Kurrawong/faceted-search-for-apache-jena#195 act on an occurrence's values, not on which focus nodes become documents (`docs/03-configuration.md`, "Value constraints" and "Steps"). So every `skos:Concept` in the dataset is indexed, and the scheme field narrows a lookup to one set. The configuration has no predicate for "this field's values are looked up in that index", and the builder adds none. `skos:Concept`, which the reference index targets, shows in the instance panel as "In the reference index" rather than as a class to index.

The uncovered-terms warning counts, per scheme, the sampled terms that are instances of a class the reference index targets. With no reference index it counts none, so every term-valued field warns. With one, a term in a scheme but not typed `skos:Concept` is uncovered; a test in wrybill (`test/index-builder.test.ts`, "term coverage") checks both.

### Rows

A property row shows its label, a share bar with the percentage, the kind (IRI, text, number, date, term, blank node) and the distinct count, in one line. The IRI is on hover and links to the resource page. Examples are hidden; **Examples** in the panel's header shows them for every row (`ex=1` in the address).

The field column of a row has three states, each drawn differently:

| State | Drawn as |
| --- | --- |
| Nothing chosen | An empty dashed box |
| Suggested | A dashed chip in the muted colour, reading "Suggested: Keyword, facet". Its rule, "Rule: IRI values, 20 distinct → Keyword", shows on hover and focus. The instance panel's header has a key, a dashed chip "Suggested" by a **rule**, which opens the list of rules, so that nobody takes a suggestion for a model's guess and no row carries an extra line. |
| Chosen | A solid chip in the index's colour with the field's name and type |

Ticking a row takes the suggestion; **Change** on the chip opens the field editor, the same one the field view uses, before or after binding. No control is preselected: an empty input stays empty and has no placeholder, and a suggested value is shown beside it as a suggestion.

### Paths

Every path is built from the data; nothing is typed.

- A property whose values are blank nodes opens their properties as sequence-path steps at once, since a blank node has nothing else to show.
- Any other step comes from the walker: **Next ›** on an IRI-valued row lists the properties of the resources it reaches, with their profiles, and **Next ›** again on one of those reaches a third step, the limit of `bind-field`. A filter box narrows a step's list as you type.
- **Linked from ‹** on a class card lists the properties that point at its instances, for an inverse first step. Inverse steps are not looked for on their own: each class would cost one more query, run whether or not anyone wants an inverse path.
- The typed-path form is removed.

### Prefixes

A prefix registry kept in this browser (`wrybill.prefixes`), on the pattern of sqlib's Prefix Manager: built-in prefixes (rdf, rdfs, owl, xsd, skos, sh, dcterms, schema, geo, prov, and the Jena ones: text, idx, fuseki, ja, tdb2), prefixes declared in Turtle loaded into the page or uploaded as `config.ttl`, and prefixes the user adds. Each has an on/off switch and its source. Conflicts resolve as in sqlib: the longest namespace wins a prefix, and a namespace with two prefixes keeps the built-in one, else the first added. **Prefixes** in the page header opens the list, with an **Abbreviate** switch. Every compact name is a link to its full IRI, which shows on hover. An IRI with no prefix is shown whole. A source without declarations, such as the demo's endpoint, gets no invented prefixes.

## Views

| View | Contents |
| --- | --- |
| Classes (default) | The two panels above |
| Fields | One row per field, with its index's colour: name, type, flags, and the shapes and paths that feed it. **Edit** opens the field editor. |

### Suggested field types

Each property gets a suggested field, shown as the default in its picker with the reason in a tooltip. The rules, first match wins, read the sampled values:

| Values | Suggestion | Reason shown |
| --- | --- | --- |
| Mostly IRIs | `KeywordField`, facetable | IRI values |
| `geo:wktLiteral` | `LatLonField` | WKT geometry |
| `xsd:date`, `xsd:dateTime`, `xsd:gYear` | `TemporalField`, sortable, with literal metadata (required) | Dates |
| `xsd:integer` and its subtypes | `LongField`, sortable | Integers |
| `xsd:decimal`, `xsd:double`, `xsd:float` | `DoubleField`, sortable | Decimal numbers |
| Strings with at most 30 distinct values, repeated across instances | `KeywordField`, facetable | Few distinct values |
| Strings with no spaces, containing a digit, averaging 30 characters or fewer, mostly distinct | `TextField` with `text:EdgeNGramAnalyzer` | Identifier-like |
| Strings averaging over 40 characters | `TextField`, default search | Long text |
| Other strings | `TextField`, default search | Short text |

A property with more values than instances in the sample is also `idx:multiValued`: without it the fork indexes only the first value, and logs a warning for each entity. Building against the mining sample showed this on `ex:commodity`, where sites have several commodities: the Copper facet counted 11 sites without the flag and 23 with it.

The rules follow the fork's guidance in `docs/03-configuration.md` ("Choosing an Analyzer for a TEXT Field"): edge n-grams for identifiers typed from memory, keywords with facets for closed vocabularies, plain text for words.

## State model

| State | Where it lives |
| --- | --- |
| The definition, with the configuration around it | An Oxigraph store in a Web Worker, so its updates and the checks run off the page's main thread; after every change the page reads it once into a snapshot that every view draws from, and saves its N-Triples and the prefixes in local storage (`wrybill.index-builder`), reloaded on the next visit |
| Profiles | Memory only, per source and class; discarded when the source changes |
| Expanded cards, the field view | The address (`open=`, `view=`) |
| Labels | The label cache's browser cache |

The definition is independent of the source: changing the source keeps the definition and re-profiles.

## Round trip

Upload replaces the store with a `config.ttl`. The rules:

1. Every triple of the file is kept. Triples the builder reads are the index's settings and shapes list, each shape's target classes and occurrences, each occurrence's field, path and self flag, and each field's `idx:` properties. Anything else on those resources, such as `idx:nested`, `idx:facetHierarchy` or an analyzer's settings, is shown on its card or field as "not editable here", and is written back unchanged.
2. The server, service, dataset and security triples are not edited; they are written back as read.
3. Blank nodes that the builder addresses by parameter (indexes, shapes and fields) are given IRIs `urn:wrybill:bnode:<n>` on import, because a sqlib argument cannot be a blank node. Other blank nodes (occurrences, paths, list cells, analyzers, the service) stay blank: the library's `unbind-field` and `remove-shape` find occurrences and path nodes with `isBlank`. On export the `urn:wrybill:bnode:` IRIs become blank nodes again, and a blank node used once is written in place as `[ … ]`, a list as `( … )`.
4. Relative IRIs such as `<#index>` are resolved against a fixed base on import and written relative again on export.

A test in wrybill (`test/index-builder.test.ts`) imports a configuration written from the examples in the fork's `docs/03-configuration.md` (a dataset wrapper, the Example section's index, fields and shape, and a nested block from Pattern 1) and checks that the export parses to an isomorphic graph.

## What was checked

On 2026-11-19, against the mining sample on the demo's Fuseki (209 reports, 207 boreholes, 117 sites): an index named Mining, a shape for `ex:Site` with `commodity` (keyword, facetable, multi-valued) and `label` (text, default search), and a shape for `ex:MiningReport` with the same `label` and `authoredByName` on the path `ex:authoredBy / ex:name` (keyword, facetable). The checks passed. The downloaded `config.ttl` started `ghcr.io/kurrawong/fuseki-lucene-shacl:latest` (revision 3928057) with `--config` alone, the sample loaded through the service's `data` endpoint was indexed, a `luc:query` for "copper" on `label` returned 20 reports, and `luc:facet` counted `commodity` and `authoredByName`.

### Second review (2026-11-19)

Built against the mining sample on the demo's Fuseki, in wrybill's builder at d2fd25e: an index named Mining, with `commodity` on Mining Report accepted for lookup, which made the reference index and the Commodities term set. Author got `‹ Authored by › label`, an inverse path, which the builder suggested as multi-valued text. The checks passed. The downloaded `config.ttl`, with `text:indexes ( <urn:index:mining> <urn:index:reference> )`, started the fork's Fuseki with `--config` alone and no warnings from the index. The reference index found the Copper concept for "copper", and for "copp" through the typeahead field. The inverse-path field found authors by their reports' titles.

Two things this run changed in the builder:

- The mining concepts are labelled with `rdfs:label`, not `skos:prefLabel`, so the reference fields are fed from the label properties the concepts in the source have.
- An inverse path gives each author many report titles. Before the change, the field was not multi-valued and Fuseki warned once per author, 216 times.

Timed in the browser with a MutationObserver from the action to the updated page, at 1200 px: Create 35 ms (checks done at 56 ms), Index 12 ms, bind 12 ms, accepting the term offer 27 ms (checks 42 ms), Next 9 ms, switching views 1–3 ms, and no long tasks.

## Limits

- A path has at most three steps, the limit of `bind-field`. An inverse step can only be the first.
- The service name, TDB2 location and Lucene directory are set when the index is created. Changing them later means editing the downloaded file.
- While a change runs the page shows Working… and takes no other edit. The index box keeps one height before and after Create, so the class cards do not move.
- One index per configuration.
- sqlib#232 is not merged. `just up` builds wrybill against the sqlib checkout at `SQLIB_DIR`, which must have that branch's runtime packages built until it merges; the bundle was exported by that branch.

## Open questions

- Reference data that is not SKOS. In the mining sample, operators and authors are entities with labels that a search would look up like terms, but only SKOS concepts and schemes are offered for the reference index. A later pass could offer a class whose instances have an `rdfs:label`, and are the values of an instance field, as a lookup set: a reference shape targeting that class, with the same label, typeahead and exact-label fields, keyed by class instead of by scheme.

- Should the sample be random rather than the first N instances, at the cost of an ORDER BY over the class?
- Should Skip on an indexed class ask before it removes the shape and its bindings?
- Should the builder offer `idx:nested` blocks, or leave them "not editable here" until the form from the site's Index configuration page can edit them?
- When the LLM assistant arrives, it fills the same cards: should its suggestions replace the rule-based ones, or appear beside them?
