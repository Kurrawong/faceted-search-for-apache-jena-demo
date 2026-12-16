# faceted-search-for-apache-jena-demo

Demonstrations of the SHACL entity indexing and faceted search in [Kurrawong/faceted-search-for-apache-jena](https://github.com/Kurrawong/faceted-search-for-apache-jena), a fork of Apache Jena. This repository depends on the fork's published Docker images. The fork does not depend on this repository.

## Layout

| Directory | Contents |
| --- | --- |
| `compose/` | The docker compose file and Caddy configuration |
| `queries/raw/` | Example SPARQL queries with their values written in. [queries/README.md](queries/README.md) says how to load and test them |
| `queries/parameterised/` | The same kinds of query as sqlib parameterised queries |
| `index-config/` | A sqlib library that builds and validates a `text:shapes` index definition, and `bundle.json`, its export with updates, which the site's index builder runs in the page |
| `mcp-app/` | An MCP server for designing an index in a chat: the index-config tools and a view for clients that render MCP Apps. [mcp-app/README.md](mcp-app/README.md) |
| `docs/` | [index-builder.md](docs/index-builder.md), the design of the Index configuration page's index builder |
| `benchmarks/` | Fuseki against QLever benchmark records: [qlever-2026-12-16.md](benchmarks/qlever-2026-12-16.md), the run the Home page's comparison shows; [qlever-2026-12-15.md](benchmarks/qlever-2026-12-15.md), the run before the fairness fixes |
| `wrybill/` | The site's settings, home and Docs pages, and birds search form, which `just up` puts beside the wrybill build |
| `req/` | The site's copy of the pm3 requirements for dev mode, the marks map, and the script that writes the copy |
| `tutorial/` | From an index definition to a search page |
| `pages/` | `configure.py`, which turns the build into the GitHub Pages site; [.github/workflows/pages.yml](.github/workflows/pages.yml) builds and deploys it |

Each directory is filled by its own piece of work and may still be empty.

## The hosted site

https://kurrawong.github.io/faceted-search-for-apache-jena-demo/ is this site on GitHub Pages. A push to `main` builds it with `SITE_BASE=/faceted-search-for-apache-jena-demo/` and deploys it ([.github/workflows/pages.yml](.github/workflows/pages.yml)). Its queries go to a read-only Fuseki and sqlib hosted on Azure Container Apps, named by the repository variables `FUSEKI_URL` and `SQLIB_URL`. Pages has no server routes, so `404.html` loads the app for each page's path, and its first script sends the old addresses and `/fuseki/` on and loads sqlib's web UI for paths under `/sqlib-ui/` ([pages/configure.py](pages/configure.py)).

## Run the example locally

Requires Docker with the compose plugin, [`just`](https://github.com/casey/just), Python 3.10 or later, git, and, to build wrybill, Node 26 and pnpm. The build fetches [wrybill](https://github.com/Kurrawong/wrybill) and [sqlib](https://github.com/recalcitrantsupplant/sqlib) from GitHub, each at the commit the [justfile](justfile) pins, into `.build/`; no checkout of either is needed beside this one. `WRYBILL_DIR` and `SQLIB_DIR` name a local checkout to fetch from instead, which must have the pinned commit. sqlib's runtime packages, which wrybill links, are built from sqlib at `sqlib_runtime_rev` because they are not on npm yet. sqlib's web UI is built from sqlib at `sqlib_ui_rev` with Docker.

```bash
just up
```

`just up` builds wrybill at the commit named in the [justfile](justfile) into `compose/wrybill/`, and sqlib's web UI at the commit named there into `compose/sqlib-ui/`, skipping each build when that commit is already there. It copies the site's files from [wrybill/](wrybill/) beside the wrybill build. It downloads the [birds dataset](https://github.com/recalcitrantsupplant/birds-dataset) release named by `BIRDS_TAG`, checks it against `compose/birds/birds.sha256`, and unpacks it into `compose/birds/release/`; the first start loads it into Fuseki and builds its indexes. It then starts the stack with sqlib writable on 127.0.0.1, loads the two query libraries from `queries/`, the index-definition library from `index-config/` and a backend for the demo Fuseki, and restarts sqlib read-only, which also publishes the libraries' tools. The loaders store each query's example arguments in sqlib as its browser default, which the site's query pages start from. `up` ends by checking that sqlib refuses a write and that Caddy refuses a SPARQL update, and prints the URLs.

The site is one website with one header on every page:

| Page | Path |
| --- | --- |
| Home: motivation, design, and the comparison with QLever | http://localhost:8180/ |
| Index configuration: the index builder, which lists the birds dataset's classes, profiles their properties on request and builds a `text:shapes` definition from them in the browser, with the index-config library's updates and checks run in the page, and downloads a whole Fuseki configuration file ([docs/index-builder.md](docs/index-builder.md)) | http://localhost:8180/index-builder (`/index-config` redirects here) |
| Search, over the `birds` index, with the form from `wrybill/birds-search.jsonld`; the designer is closed, `design=1` opens it, and `/search/design` redirects here | http://localhost:8180/search?scope=lucene |
| Example queries, both libraries, with a page per query that shows its SPARQL and runs it with its example arguments | http://localhost:8180/queries |
| Reference data, which opens on Canvas, the reference schemes on a canvas; Stepped, the same schemes in columns, is at `/browse`. Linked from Docs, and out of the header | http://localhost:8180/canvas |
| Docs: the fork's documentation, the tools below, the features on this site, and terminology | http://localhost:8180/docs |
| sqlib's own UI, read-only, linked from Docs and from each query page | http://localhost:8180/sqlib-ui/ |

| Tool | Path |
| --- | --- |
| Fuseki UI | http://localhost:8180/fuseki/ |
| SPARQL query | http://localhost:8180/birds/sparql |
| sqlib API, and MCP at `/sqlib/mcp/luc` (search and index design) and `/sqlib/mcp/luc-raw` (example queries) | http://localhost:8180/sqlib/ |

Each page's path names it, and its state, such as a query's arguments, the search text and filters, the scheme in Reference data or the index being configured, is in the address, so back, reload and a copied link return to it. The fork's search app (`/demo`) is not served, and `/start/` redirects to `/`. wrybill's [docs/site.md](https://github.com/recalcitrantsupplant/wrybill/blob/main/docs/site.md) describes the site settings in [wrybill/wrybill.json](wrybill/wrybill.json).

| Command | Does |
| --- | --- |
| `just test` | Runs every query in `queries/` and the index-config MCP calls (`demo`, `refusals`) against the running stack through Caddy, then the read-only checks |
| `just open` | Prints the URLs |
| `just dev` | `just up` in dev mode: a **Marks** toggle that shows which part of each page serves which requirement, and http://localhost:8180/dev/requirements, which lists each `jena-facet` requirement the demo serves. Without dev mode `/dev/` answers 404, and Caddy refuses dev mode when `SITE_ADDRESS` is a domain name |
| `just req-sync` | Writes `req/requirements.json` from pm3 with `req/sync.py`. It needs the URL of pm3's `show` tool route in `PM3_SHOW_URL` and a bearer token in `PM3_TOKEN` |
| `just down` | Stops the stack and keeps sqlib's volume |
| `just reset` | Stops the stack and deletes its volumes |

The fork's demo image is pinned to `sha-ff15690`, the first with sideways facet counts; `FUSEKI_IMAGE` changes it. Settings come from the environment or `compose/.env`; [compose/example.env](compose/example.env) lists them. The site is on port 8180 (`HTTP_PORT`, and `HTTPS_PORT` 8543), and while `up` runs the writable sqlib is on 127.0.0.1:3250 (`SQLIB_SEED_PORT`). `up` stops with the name of the setting when one of these ports is taken by something other than this stack. `DEMO_PROJECT` (default `jena-lucene-demo`) names the compose project, so a second stack with other ports can run beside the first. The containers run on CPUs 0 to 9 (`DEMO_CPUS`). [compose/README.md](compose/README.md) lists what each path serves and what is refused.

`just test` leaves out two index-config tests, `check-rules` and `export-test`, because they register a backend or a data graph in sqlib, which a read-only sqlib refuses; `export-test` also needs its own Fuseki. `just -f index-config/justfile all` runs `export-test` with index-config's own containers.

`just up` loads the index-config queries into the `luc` library, so one MCP endpoint, `/sqlib/mcp/luc`, serves the search tools and the index-config tools. Each index-config query names the library's Oxigraph store as its own default backend, which sqlib prefers to the library's default, the birds Fuseki; each is tagged `index-config`, and the `luc` loader leaves queries with that tag in place. The index-config tools work against the local stack: read-only sqlib refuses writes to its own libraries, queries and backends, and still runs updates on a backend whose store accepts them, here the Oxigraph store. `just test` empties that store. The Index configuration page needs nothing from sqlib, because the index builder runs the library from `index-config.bundle.json` in the browser.

### Where each feature is shown

| Feature | Search page | Example query in `queries/raw/` |
| --- | --- | --- |
| `luc:query` text search and ranking | Search box, Relevance | `01` |
| Field restriction | Default fields menu | `02` |
| CQL2-JSON filters | Ticked terms | `07`, `10` |
| Ranges | Year, Body mass | `08`, `09` |
| Sorting | Relevance menu | `22` |
| Total hit count | Hit count | `25` |
| Offset paging | | `25` |
| Cursor paging | Pager, shown in its Search SPARQL drawer | `45` |
| `luc:facet` flat | Red List, Migration | `26` |
| Range facets | Year, Body mass histograms | `29` |
| Hierarchical facets | Order ▸ Family, Region ▸ Subregion | `31`, `32` |
| Sideways counts | A ticked list keeps its other terms | `46` |
| `luc:match` | Matched fields on each card, with the search's words marked | `35` |
| `luc:nestedMatch` | | `38` |
| Reference-index search | Order, Region and the other lists, which list the terms of a scheme from the `vocab` index; Reference data (Canvas at `/canvas`, Stepped at `/browse`) shows the reference data itself | `47` |
| `luc:config` | Indexes | `40`, `42` |

Docs links each example query to its page in the site. wrybill computes a list's sideways counts with one `luc:facet` call per list, so the counts on the page do not show which mode the server used; `46-facet-sideways.rq` runs both modes.
