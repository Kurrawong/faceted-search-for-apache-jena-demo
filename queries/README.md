# Search query libraries

Two [sqlib](https://github.com/recalcitrantsupplant/sqlib) query libraries for the SHACL entity search in [Kurrawong/faceted-search-for-apache-jena](https://github.com/Kurrawong/faceted-search-for-apache-jena), and a test that runs every query against the birds dataset in the compose stack at the repository root.

| Directory | sqlib slug | Contents |
| --- | --- | --- |
| `raw/` | `luc-raw` | 47 queries with their values written in, one feature each; `tools.json` describes each |
| `parameterised/` | `luc` | 8 queries in which every value is a sqlib parameter; `tools.json` describes each, types its parameters and gives the example arguments and cases the test uses |
| `scripts/sqlib_libraries.py` | | Loads both libraries into sqlib, and runs and times every query |

The queries cover `luc:query` (text, field restriction, Lucene syntax, CQL2-JSON filters, spatial filters, sorting, offset and cursor paging, `?totalHits` and `?rank`), `luc:facet` (flat, range, hierarchical and nested-hierarchy facets, sideways and drill-down counts), `luc:match`, `luc:nestedMatch`, `luc:fields`, `luc:config` and `luc:stats`. Each query's description, which says what it shows, is in its directory's `tools.json`; `load` stores it as the query's sqlib description and the tool's description. The query text has no prose. A `luc:` property function is written on three rows, its subject list, the function, and its argument list, with variables named after the arguments in the API reference. The fork's property functions are described in its SPARQL API reference, `docs/02-sparql-api.md` in the fork.

## Run it

`just up` at the repository root starts the stack, loads both libraries into sqlib and returns sqlib to read-only, which publishes them. The root [README](../README.md) lists what it needs. With the stack running, run every query:

```bash
just -f queries/justfile
```

The test prints each query's row count and its median time over five runs through sqlib's `POST /execute`, through the published tool at `GET /tools/{slug}/{name}`, and, for raw queries, sent straight to Fuseki. It runs on CPUs 0 to 9 under `nice`. It fails when a query errors or returns no rows.

`load` also stores each parameterised query's example arguments from `tools.json` in sqlib, as an argument set that is the query's browser default, so a form on the query, such as the site's query page, starts with them. A query whose stored set already holds those values keeps it.

The published queries are MCP tools at `http://localhost:8180/sqlib/mcp/luc` and `http://localhost:8180/sqlib/mcp/luc-raw`. The root `just up` also loads the index-config queries into `luc`, tagged `index-config`; `load` leaves queries with that tag in place. The recipes take sqlib's URL, the SPARQL endpoint as sqlib reaches it and the SPARQL endpoint as the test reaches it as the variables `sqlib_url`, `backend_endpoint` and `endpoint`. They default to the stack on port 8180; `just up` and `just test` at the repository root set them for the ports the stack uses. The stack's sqlib is read-only once `just up` has finished, so `load` needs the URL of a writable sqlib, such as the one `just up` starts on 127.0.0.1 while it loads. To load the libraries into another sqlib server, run `scripts/sqlib_libraries.py load --sqlib <url> --endpoint <SPARQL endpoint as that server reaches it>`, then restart that server.

The `birds` index has 2,270 entities and the `vocab` index 397, from a dataset of 73,063 triples, so the times show the overhead of each kind of query on a small index, not how it scales.

## The parameterised queries

| Query | Property functions | Replaces |
| --- | --- | --- |
| `search` | `luc:query` | text search, field restriction, filters, sorting, offset and cursor paging |
| `search-matches` | `luc:query`, `luc:match` | the fields and values each hit matched |
| `facets` | `luc:facet` | flat, range and hierarchy counts, sideways or drill-down |
| `search-page` | `luc:query`, `luc:facet` | a page of hits and its counts in one call |
| `field-values` | `luc:query`, `luc:fields` | a stored field's values for a page of entities |
| `nested-records` | `luc:query`, `luc:nestedMatch` | the nested records a filter matched |
| `index-config` | `luc:config` | an index's shapes, fields and field settings, as triples |
| `index-stats` | `luc:stats` | figures about an index's contents |

Each query has one parameter, a `VALUES` clause with one row of `UNDEF`s naming every argument, such as `VALUES (?index ?fields ?text ?filter ?sort ?limit ?offset ?after) { (UNDEF …) }`. sqlib publishes each variable as a named tool argument. Every argument is required, because `luc:query` and `luc:facet` refuse an unbound argument: the caller passes `"default"` for the index's default search fields, `""` for no filter or sort, `"*"` for every entity, and `"*"` as `?after` for the first page.

The caller builds every structured argument as JSON with a JSON library: the CQL2-JSON `?filter`, the `?sort` object or array, the `?fields` list and the `?facets` list of field IRIs, range requests and hierarchy dimensions. The queries pass them to the property functions unchanged, so a value with a newline, a quote or a backslash reaches the index intact; `search` has a test case whose filter contains all three. The raw library writes each filter, sort and facet shape out in full.

`search` and `search-page` always pass `?after`, so every hit binds `?cursor`. With `"*"` the page is the one `?offset` selects; hits with equal scores are ordered by entity IRI, where a search without the cursor argument orders them by Lucene document.

`search-page` wraps its `UNION` in `LATERAL`. Without it Jena evaluates the branches with the parameters unbound, and `luc:query` refuses an unbound index selector.

`field-values` and `nested-records` write the keywords `"default"`, `""` and `"*"` into their `luc:query` call, because they read the entities a filter selects and take no text or sort.

None of the queries reads `rdfs:label`. A page that shows these results takes labels for the returned IRIs from the label cache (`@rdf-label-cache/client`).

## Not covered

- `luc:match` returning a typed or language-tagged literal. The labels carry language tags in the data, such as `"Kuaka"@mi`, but the `label` and `text` fields do not set `idx:storeLiteralMetadata`, so `luc:match` returns their values as plain literals. The field that sets it, `date`, is not matched by a text query. `luc:fields` returns `date` as an `xsd:date` literal.
