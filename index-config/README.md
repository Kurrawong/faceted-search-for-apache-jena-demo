# index-config

A [sqlib](https://github.com/recalcitrantsupplant/sqlib) library that builds a SHACL-mode index definition (`text:TextIndexShacl` with `text:shapes`) for the [Kurrawong/faceted-search-for-apache-jena](https://github.com/Kurrawong/faceted-search-for-apache-jena) fork, checks it against the rules the fork's assembler enforces when Fuseki loads it, and exports it as assembler RDF. sqlib publishes each query as a tool at `/mcp/index-config` (MCP) and `/tools/index-config/{name}` (HTTP), so an MCP client or a form can build a definition with tool calls alone.

## Prerequisites

- Docker with the compose plugin, able to pull `ghcr.io/recalcitrantsupplant/sqlib:latest` and `ghcr.io/kurrawong/fuseki-lucene-shacl:latest`
- [`just`](https://github.com/casey/just) and Python 3 (standard library only)
- Free local ports 3240 (sqlib), 3242 and 3243 (Fuseki in the tests)

## Build a definition through MCP

From this directory:

```bash
just all
```

`just all` runs these recipes in order:

1. `reset` removes any earlier containers and the stored library.
2. `load` starts sqlib, loads [`library.json`](library.json) with [`scripts/load_library.py`](scripts/load_library.py), and restarts sqlib, which publishes tools only at startup.
3. `demo` runs the MCP tool calls in [`examples/books.calls.json`](examples/books.calls.json): one index, one shape for `ex:Book`, a `title` text field on `rdfs:label`, and an `authorName` facetable keyword field on the sequence path `( ex:author ex:name )`, then exports the definition and the whole Fuseki configuration. The export is written to `test/out/books.ttl`; [`examples/books.export.ttl`](examples/books.export.ttl) is a copy from one run.
4. `structures` runs [`examples/structures.calls.json`](examples/structures.calls.json) on the books definition: a title fed from two alternative predicates, a named `genre` facet hierarchy, and a nested block of reviews with its own unnamed hierarchy, with a refusal for each new tool. It then starts the fork's Fuseki on the export.
5. `refusals` runs [`examples/refusals.calls.json`](examples/refusals.calls.json): one call for each reason a tool refuses, then edits that use every tool on a second index.
6. `export-test` starts the fork's Fuseki on `test/out/books.ttl` with [`test/sample-books.ttl`](test/sample-books.ttl), then runs a search, a keyword filter and a facet count through sqlib.

Loading also stores each tool's first call in [`examples/books.calls.json`](examples/books.calls.json) as the query's browser-default argument set, which the demo site's Index configuration page fills its forms with.

`load-library` loads `library.json` into the sqlib at `sqlib` without starting or restarting it, and `clear-definitions` empties the library's store; `just up` and `just test` at the repository root use them, with `demo` and `refusals`, against the compose stack.

To connect an MCP client, run `just load` and point the client at `http://localhost:3240/mcp/index-config`. The demo stack at the repository root loads these queries into its `luc` library instead (`just load-library luc`), so there they are at `/sqlib/mcp/luc`. Auth is disabled in [`compose.yaml`](compose.yaml), so use it only on your own machine.

## Tools

| Tool | Does |
| --- | --- |
| `put-index` | Creates an index, or replaces its `text:directory`, `text:indexId` and `text:storeValues` |
| `add-shape` | Creates a shape with one `sh:targetClass` and appends it to the index's `text:shapes` list |
| `add-target-class` | Adds a further `sh:targetClass` to a shape |
| `put-field` | Creates a field, or replaces all its `idx:` properties |
| `bind-field` | Adds an occurrence: the field fed from a path of one to three steps, or from the focus node (`idx:self`) |
| `unbind-field` | Removes a field's occurrences from a shape |
| `remove-field` | Deletes a field that no shape binds |
| `remove-shape` | Removes a shape from its index and deletes it with its occurrences, nested blocks and unnamed hierarchies |
| `bind-field-alternatives` | Adds an occurrence fed from any of two to four predicates (`sh:alternativePath`) |
| `put-hierarchy` | Gives a shape or nested block a facet hierarchy of two to five level fields, broadest first: a named dimension with `idx:levels`, or an unnamed list |
| `remove-hierarchy` | Removes a named hierarchy, or a shape's or block's unnamed ones; a dimension's levels go when nothing else uses it |
| `add-nested` | Adds an `idx:nested` block to a shape, with an `idx:joinPath` of one to three steps |
| `bind-nested-field` | Adds an `idx:property` occurrence to a nested block: a field fed from a path from the child record |
| `unbind-nested-field` | Removes a field's occurrences from a nested block |
| `remove-nested` | Removes a nested block with its join path, occurrences and unnamed hierarchies |
| `add-dataset-index` | Adds an index to the `text:TextDataset`'s `text:indexes`, turning a single index there into a list, so one dataset feeds two indexes |
| `check-definition` | Returns one row for each breach of any rule in `queries/checks/` |
| `export-definition` | Returns the index, shapes, occurrences and fields as RDF |
| `export-assembler` | Returns a whole Fuseki configuration for the index, to run with `fuseki-server --config`: the server, a service with query, update and Graph Store endpoints, a `text:TextDataset` over a TDB2 database (`location`) or an in-memory dataset (optionally loading `dataFile`), and the definition |

Each query's description, its tool description and the message for each refusal are in [`library.json`](library.json); the query files carry no comments except where some text cannot be a parameter. Each query in [`queries/`](queries/) is a sqlib parameterised query, and every value it takes is a `VALUES ?x { UNDEF }` parameter.

## Rules

Each file in [`queries/checks/`](queries/checks/) checks one rule that the fork's assembler enforces when Fuseki loads an index, and returns one row per breach with `?index ?rule ?focus ?detail`. Its entry under `checks.rules` in [`library.json`](library.json) says what it checks, names the fork class that refuses the breach, and gives its config part. Each query takes `?index` as its only parameter and runs every index when it is left out. The checks use SPARQL only; there are no SHACL shapes.

The loader stores each check as a query named after its file, such as `check-field-name-missing`, and tags it `check` and its config part:

| Part | Rules |
| --- | --- |
| `index` | 9 |
| `shape` | 19, including `idx:nested`, `idx:externalSource` and `idx:facetHierarchy` |
| `occurrence` | 16, including `sh:node` steps and `idx:column` bindings |
| `field` | 10, including analyzers and `text:minGram` / `text:maxGram` |

A rule that compares two items, such as `docIdFieldDiffers`, has the part of the item it reports.

The checks are not published as tools. The `check-definition` tool runs them all: the loader builds its query from the files in `queries/checks/`, one `UNION` branch per check, so adding a file adds a rule without changing the tool. A sqlib query group cannot do this, because a group's end node merges RDF results only, not SELECT rows. To see the built query without loading it, run `python3 scripts/load_library.py --print-combined`.

The updates refuse input that would break the rules within their reach, with sqlib's `FILTER(?ok)` refusal form. Two tests cover the rules:

```bash
just check-rules
just agreement
```

[`test/rule_cases.py`](test/rule_cases.py) holds a failing and a passing definition for each rule. `check-rules` loads all of them into one graph and expects each check query to report its own failing definition and nothing else, and `check-definition` to return the rows of all the checks together. `agreement` starts the fork's Fuseki on each definition alone: it must refuse each failing one with the assembler's message and serve each passing one.

## Limits

- A path has at most three predicate steps, each of which may be inverse. The length of a sequence path is part of the query text, so it cannot be a parameter; [`queries/bind-field.rq`](queries/bind-field.rq) says so in a comment.
- An alternative path has two to four predicates, and its alternatives are single predicates. Binding a field once for each path feeds it from every path as well.
- A hierarchy has two to five levels. A nested block's join path and its fields' paths have one to three steps.
- An analyzer is written as a resource of the given class with no settings, so `text:tokenized`, `text:minGram` and `text:maxGram` cannot be set.
- The tools do not write `idx:externalSource`, `idx:docIdField`, `text:analyzer` on the index, or value constraints other than `sh:class`, `sh:datatype` and `sh:nodeKind`. The checks cover those parts all the same.
- No check covers these refusals of the assembler: `idx:delta`, `idx:onError` and `idx:delimiter` values, a column bound by position while `idx:headerless` is false or the reverse, one field bound to two columns, a step that leads back to its own shape, and occurrences inside a step's `sh:node` shape.
- `remove-field` and `remove-shape` keep field definitions that other shapes use; there is no tool that deletes an index.
