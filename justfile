# The whole example on this machine: the compose stack in compose/, sqlib loaded with the
# query libraries in queries/ and the index-definition library in index-config/, and the
# site at /: wrybill with the site's settings and pages in wrybill/.
#
#   just up        build wrybill and sqlib's UI if needed, start the stack, load sqlib, return it to read-only
#   just dev       the same, in dev mode: requirement marks and /dev/requirements
#   just req-sync  write req/requirements.json from pm3
#   just test    run the query and index-config tests against the running stack
#   just open    print the URLs
#   just down    stop the stack, keeping sqlib's volume
#   just reset   stop the stack and delete its volumes
#
# Settings come from the environment, then from compose/.env (see compose/example.env).
# Scripts run under taskset and nice, and compose/compose.cpus.yaml pins the containers,
# so a run leaves the rest of the machine usable.

set shell := ["bash", "-euo", "pipefail", "-c"]
set dotenv-load
set dotenv-path := "compose/.env"

# Host ports. The defaults avoid 8080, 8443 and 3000, which other local servers often hold;
# `up` checks each before starting.
export HTTP_PORT := env("HTTP_PORT", "8180")
export HTTPS_PORT := env("HTTPS_PORT", "8543")
site := "http://localhost:" + HTTP_PORT
export WRYBILL_ORIGIN := env("WRYBILL_ORIGIN", site)
# Where the writable sqlib listens on 127.0.0.1 while `up` loads it.
export SQLIB_SEED_PORT := env("SQLIB_SEED_PORT", "3250")
seed_sqlib := "http://127.0.0.1:" + SQLIB_SEED_PORT
export DEMO_CPUS := env("DEMO_CPUS", "0-9")
# The fork's demo image, pinned: revision ff15690 is the first with sideways facet counts.
# The stack uses it for its Fuseki UI and admin lockdown, and serves the birds dataset with it.
export FUSEKI_IMAGE := env("FUSEKI_IMAGE", "ghcr.io/kurrawong/fuseki-lucene-shacl-demo:sha-ff15690")
run := "taskset -c " + DEMO_CPUS + " nice -n 10"

# The birds dataset (https://github.com/recalcitrantsupplant/birds-dataset) at this release.
# compose/birds/birds.sha256 holds each asset's hash, so a changed download is refused.
export BIRDS_TAG := env("BIRDS_TAG", "v0.6.0")
birds_url := "https://github.com/recalcitrantsupplant/birds-dataset/releases/download/" + BIRDS_TAG
endpoint_path := "/birds/sparql"

# The compose project's name. Another name, with other ports, runs a second stack beside this one.
project := env("DEMO_PROJECT", "jena-lucene-demo")
# Where the index-design MCP server (mcp-app/) listens on 127.0.0.1.
export INDEX_DESIGN_PORT := env("INDEX_DESIGN_PORT", "3260")
compose := "docker compose -p " + project + " --project-directory compose -f compose/compose.yaml -f compose/compose.cpus.yaml -f compose/compose.mcp.yaml"
seed := compose + " -f compose/compose.seed.yaml"

# wrybill is built at this commit, on wrybill main: the index builder editing hierarchies, nested
# blocks and alternative paths, editing fields in place, page tours (wrybill.json `tours`),
# tutorials that build an index step by step (wrybill.json `tutorials`), and the index builder
# opening on the site's config.ttl (indexBuilder.config), with tutorials that start from empty,
# with meta-classes hidden, settings in the config.ttl panel, three main field flags, and a
# class filter that each tutorial sets, config.ttl in a right-edge drawer as Turtle 1.2, and
# classes and fields side by side, joined by lines for the picked class, field or path, with
# its config.ttl lines marked, and tour steps that make an edit on arrival. Canvas and Stepped
# (/browse, formerly Browse) are separate views with no switch between them, and tutorial
# actions that open Linked from, nest a class's linked resources, bind their fields and
# close the open class card (Done), Import config.ttl in place of Open config.ttl, and a
# Search intro that says a hit is one Lucene document and facet counts come from luc:facet.
# Site data in browser storage is kept per base path, and a site with lucene.fixed offers only
# Jena-Lucene search whatever source the browser stored. The SPARQL popover shows a string
# argument that holds JSON, such as a facet list or a CQL2 filter, laid out and highlighted.
wrybill_rev := "6fb5e02a932db9becae0e5b8227e1ddda7299406"
# sqlib's runtime packages, @sparql-query-lib/runtime and runtime-oxigraph, which wrybill links
# from ../sqlib, are built from sqlib main at this commit, which has the runtime that runs a
# library's exported updates (sqlib#232) and reads format-version-2 bundles. They are not on npm
# yet; when they are published, wrybill depends on them from npm and this fetch goes.
sqlib_runtime_rev := "dc51cce4c59b7a63d8d8cfe22b0d199c1e0c0fe5"
# sqlib's web UI, built from sqlib at this commit for the path /sqlib-ui/. The published
# sqlib-web image works only at the root of a host (sqlib docs/guides/deploying.md).
sqlib_ui_rev := "d04ca2550ce1bf8dd894dd820ed73d43516f8600"
# Where the sources are fetched from, each at its pinned commit: GitHub by default, or a local
# checkout (WRYBILL_DIR, SQLIB_DIR) that has the commit.
wrybill_src := env("WRYBILL_DIR", "https://github.com/Kurrawong/wrybill.git")
sqlib_src := env("SQLIB_DIR", "https://github.com/recalcitrantsupplant/sqlib.git")
# disaster-resilience-explorer at the commit that holds the 2026-12-16 benchmark's queries and
# measured calls (benchmarks/qlever-2026-12-16.md), for `bench-libraries`.
dre_rev := "9126d80d683a909c15fed8207b1b24f5c4e6931b"
dre_src := "https://github.com/Kurrawong/disaster-resilience-explorer.git"
build := justfile_directory() / ".build"
# The path the site is served under: / for the compose stack, /faceted-search-for-apache-jena-demo/ on GitHub Pages
# (pages/). wrybill and sqlib's web UI are rebuilt when it changes; each build's .base records it.
export SITE_BASE := env("SITE_BASE", "/")

default:
    @just --list

# Dev mode serves /dev/requirements and the requirement marks (compose/Caddyfile). Only `just dev` sets it.
export DEMO_DEV := env("DEMO_DEV", "0")

# Build wrybill and sqlib's UI if needed, start the stack, load sqlib's libraries, then return sqlib to read-only.
[no-exit-message]
up: birds wrybill sqlib-ui mcp-app-kit
    @just _port HTTP_PORT {{HTTP_PORT}}
    @just _port HTTPS_PORT {{HTTPS_PORT}}
    @just _port SQLIB_SEED_PORT {{SQLIB_SEED_PORT}}
    @just _port INDEX_DESIGN_PORT {{INDEX_DESIGN_PORT}}
    {{seed}} up -d --build
    just _wait '{{site}}/$/ping'
    just _wait '{{seed_sqlib}}/health'
    {{run}} just -f queries/justfile sqlib_url={{seed_sqlib}} backend_endpoint=http://fuseki:3030{{endpoint_path}} load
    {{run}} just -f index-config/justfile sqlib={{seed_sqlib}} load-library luc
    {{run}} just bench-libraries {{seed_sqlib}}
    @echo "Returning sqlib to read-only; its restart publishes the libraries' tools."
    {{compose}} up -d
    just _wait '{{site}}/sqlib/health'
    just _check-read-only
    @just open

# `just up` in dev mode: the requirement marks and /dev/requirements. Refused on a public site address.
dev:
    DEMO_DEV=1 just up

# Write req/requirements.json from pm3: `pm3` is the URL of pm3's `show` tool route, and PM3_TOKEN its bearer token.
req-sync pm3=env("PM3_SHOW_URL", ""):
    python3 req/sync.py --pm3 '{{pm3}}'

# Run the query and index-config tests against the running stack, through Caddy.
test:
    just -f queries/justfile sqlib_url={{site}}/sqlib endpoint={{site}}{{endpoint_path}} test
    just -f index-config/justfile sqlib={{site}}/sqlib slug=luc clear-definitions demo refusals
    just mcp-app-test http://127.0.0.1:{{INDEX_DESIGN_PORT}}/mcp
    just _check-read-only

# Run mcp-app's tests: its unit tests, and with `url` its test against the running index-design server.
mcp-app-test url="": mcp-app-kit
    cd mcp-app && npm ci --no-audit --no-fund --silent && INDEX_DESIGN_URL='{{url}}' {{run}} npm test --silent

# Print the URLs the stack serves.
open:
    @echo "Site           {{site}}/"
    @echo "Index config   {{site}}/index-builder"
    @echo "Search         {{site}}/search?scope=lucene"
    @echo "Queries        {{site}}/queries"
    @echo "SPARQL         {{site}}{{endpoint_path}}"
    @echo "Fuseki UI      {{site}}/fuseki/"
    @echo "sqlib UI       {{site}}/sqlib-ui/"
    @echo "sqlib API      {{site}}/sqlib/"
    @if [ "$DEMO_DEV" = 1 ]; then echo "Requirements   {{site}}/dev/requirements"; fi
    @echo "MCP            {{site}}/sqlib/mcp/luc (search and index design)  {{site}}/sqlib/mcp/luc-raw (example queries)"
    @echo "Index design   http://127.0.0.1:{{INDEX_DESIGN_PORT}}/mcp (MCP, with a view for MCP Apps clients)"

# Stop the stack. sqlib's volume, with the loaded libraries, is kept.
down:
    {{compose}} down

# Stop the stack and delete its volumes, so the next `up` loads the birds data and sqlib from nothing.
reset:
    {{compose}} down -v

# Download the birds release BIRDS_TAG, check each asset against compose/birds/birds.sha256, and unpack it into compose/birds/release/.
birds:
    #!/usr/bin/env bash
    set -euo pipefail
    out=compose/birds/release
    if [ "$(cat "$out/.tag" 2>/dev/null)" = "{{BIRDS_TAG}}" ]; then exit 0; fi
    dl="{{build}}/birds-{{BIRDS_TAG}}"
    mkdir -p "$dl"
    for f in $(awk '{print $2}' compose/birds/birds.sha256); do
      [ -f "$dl/$f" ] || curl -fsSL -o "$dl/$f" "{{birds_url}}/$f"
    done
    (cd "$dl" && sha256sum --quiet -c "{{justfile_directory()}}/compose/birds/birds.sha256")
    rm -rf "$out" && mkdir -p "$out"
    for f in "$dl"/*.tar.gz; do tar xzf "$f" -C "$out"; done
    cp "$dl/catalogue.ttl" "$out/"
    echo "{{BIRDS_TAG}}" > "$out/.tag"
    echo "Unpacked birds {{BIRDS_TAG}} into $out"

# Build wrybill at wrybill_rev into compose/wrybill/ and add the site's settings, pages and search design. Skips the build when that commit is already there.
wrybill:
    #!/usr/bin/env bash
    set -euo pipefail
    out=compose/wrybill
    if [ "$(cat "$out/.rev" 2>/dev/null)" != "{{wrybill_rev}}" ] || [ "$(cat "$out/.base" 2>/dev/null || echo /)" != "{{SITE_BASE}}" ] || [ ! -f "$out/index.html" ]; then
      echo "Building wrybill {{wrybill_rev}} from {{wrybill_src}}, with sqlib's runtime {{sqlib_runtime_rev}} from {{sqlib_src}}"
      rm -rf "{{build}}/wrybill" "{{build}}/sqlib" "{{build}}/dist"
      just _fetch "{{wrybill_src}}" {{wrybill_rev}} "{{build}}/wrybill"
      # wrybill's pnpm-workspace.yaml links ../sqlib/packages/runtime and runtime-oxigraph.
      just _fetch "{{sqlib_src}}" {{sqlib_runtime_rev}} "{{build}}/sqlib"
      cd "{{build}}/sqlib"
      {{run}} pnpm install --frozen-lockfile --reporter=silent --filter "@sparql-query-lib/runtime..." --filter "@sparql-query-lib/runtime-oxigraph..."
      {{run}} pnpm --filter @sparql-query-lib/runtime --filter @sparql-query-lib/runtime-oxigraph build >/dev/null
      cd "{{build}}/wrybill"
      {{run}} pnpm install --frozen-lockfile --reporter=silent
      cd packages/app
      {{run}} pnpm exec vite build --base "{{SITE_BASE}}" --outDir "{{build}}/dist" --emptyOutDir --logLevel error
      cd "{{justfile_directory()}}"
      find "$out" -mindepth 1 ! -name .gitkeep -delete
      cp -r "{{build}}/dist/." "$out/"
      echo "{{wrybill_rev}}" > "$out/.rev"
      echo "{{SITE_BASE}}" > "$out/.base"
    fi
    cp wrybill/wrybill.json wrybill/birds-search.jsonld wrybill/home.html wrybill/docs.html "$out/"
    cp index-config/bundle.json "$out/index-config.bundle.json"
    # The index builder starts from the birds index as the release configures it (wrybill.json indexBuilder.config).
    cp compose/birds/release/fuseki/config.ttl "$out/birds-config.ttl"
    # The index builder reads the files Fuseki loads (load.sh) in the page (wrybill.json indexBuilder.data).
    rm -rf "$out/birds-data" && mkdir -p "$out/birds-data"
    (cd compose/birds/release && cp --parents ontology/*.ttl vocab/*.ttl data/*.ttl catalogue.ttl rules/expected/*.nt "{{justfile_directory()}}/$out/birds-data/")
    # N-Triples is Turtle; a .ttl name serves them as text/turtle, which Caddy compresses.
    for f in "$out"/birds-data/rules/expected/*.nt; do mv "$f" "${f%.nt}.ttl"; done
    # The requirements copy is served in dev mode only; Caddy also answers 404 for /dev/ without it.
    rm -rf "$out/dev"
    if [ "$DEMO_DEV" = 1 ]; then mkdir -p "$out/dev" && cp req/requirements.json "$out/dev/"; fi

# Copy the MCP Apps kit (bridge.js, base.css) for mcp-app/ from sqlib at sqlib_runtime_rev into mcp-app/kit/.
mcp-app-kit:
    #!/usr/bin/env bash
    set -euo pipefail
    out=mcp-app/kit
    if [ "$(cat "$out/.rev" 2>/dev/null)" = "{{sqlib_runtime_rev}}" ]; then exit 0; fi
    rm -rf "{{build}}/sqlib-kit"
    just _fetch "{{sqlib_src}}" {{sqlib_runtime_rev}} "{{build}}/sqlib-kit"
    mkdir -p "$out"
    cp "{{build}}/sqlib-kit/packages/mcp-app/src/kit/bridge.js" "{{build}}/sqlib-kit/packages/mcp-app/src/kit/base.css" "$out/"
    echo "{{sqlib_runtime_rev}}" > "$out/.rev"

# Load the queries of the Fuseki and QLever benchmark of 2026-12-16 into the sqlib at SQLIB, each
# with one measured call's arguments as its browser default (benchmarks/sqlib/load.mjs). The
# queries and calls come from disaster-resilience-explorer at dre_rev.
bench-libraries sqlib:
    #!/usr/bin/env bash
    set -euo pipefail
    dir="{{build}}/dre"
    if [ "$(git -C "$dir" rev-parse HEAD 2>/dev/null)" != "{{dre_rev}}" ]; then
      rm -rf "$dir"
      just _fetch "{{dre_src}}" {{dre_rev}} "$dir"
    fi
    node benchmarks/sqlib/load.mjs "{{sqlib}}" "$dir" > "{{build}}/bench-libraries.json"
    echo "Loaded the benchmark libraries bench-fuseki and bench-qlever into {{sqlib}} ({{build}}/bench-libraries.json)"

# Fetch one commit of a repository (a URL or a local checkout) into an empty directory.
_fetch src rev dest:
    mkdir -p "{{dest}}"
    git -C "{{dest}}" init --quiet
    git -C "{{dest}}" fetch --quiet --depth 1 "{{src}}" {{rev}}
    git -C "{{dest}}" checkout --quiet FETCH_HEAD

# Build sqlib's web UI at sqlib_ui_rev for /sqlib-ui/ into compose/sqlib-ui/. Skips the build when that commit is already there.
sqlib-ui:
    #!/usr/bin/env bash
    set -euo pipefail
    out=compose/sqlib-ui
    if [ "$(cat "$out/.rev" 2>/dev/null)" != "{{sqlib_ui_rev}}" ] || [ "$(cat "$out/.base" 2>/dev/null || echo /)" != "{{SITE_BASE}}" ] || [ ! -f "$out/index.html" ]; then
      echo "Building sqlib's web UI {{sqlib_ui_rev}} from {{sqlib_src}}"
      rm -rf "{{build}}/sqlib-src"
      just _fetch "{{sqlib_src}}" {{sqlib_ui_rev}} "{{build}}/sqlib-src"
      tag="{{project}}-sqlib-ui:{{sqlib_ui_rev}}"
      {{run}} docker build --quiet -f "{{build}}/sqlib-src/Dockerfile.web" --build-arg NUXT_APP_BASE_URL={{SITE_BASE}}sqlib-ui/ \
        --build-arg SOURCE_COMMIT={{sqlib_ui_rev}} -t "$tag" "{{build}}/sqlib-src" >/dev/null
      find "$out" -mindepth 1 ! -name .gitkeep -delete
      id=$(docker create "$tag")
      docker cp "$id":/site/. "$out/"
      docker rm "$id" >/dev/null
      echo "{{sqlib_ui_rev}}" > "$out/.rev"
      echo "{{SITE_BASE}}" > "$out/.base"
    fi
    # Caddy answers /sqlib-ui/config.json with this site's origin (compose/Caddyfile).
    rm -f "$out/config.json"

# Expect sqlib to refuse a write, and Caddy to refuse a SPARQL update.
_check-read-only:
    #!/usr/bin/env bash
    set -euo pipefail
    code=$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'content-type: application/json' -d '{"name":"x"}' '{{site}}/sqlib/libraries')
    [ "$code" = 405 ] || { echo "sqlib accepted or failed a write with HTTP $code; expected 405" >&2; exit 1; }
    code=$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'content-type: application/sparql-update' -d 'CLEAR ALL' '{{site}}/birds/update')
    [ "$code" = 403 ] || { echo "Caddy answered HTTP $code to a SPARQL update; expected 403" >&2; exit 1; }
    echo "Read-only: sqlib refused a write (405), Caddy refused a SPARQL update (403)."

# Fail with the setting's name when a port is taken by anything but this stack.
[no-exit-message]
_port name port:
    #!/usr/bin/env bash
    set -euo pipefail
    if docker ps --filter label=com.docker.compose.project={{project}} --format '{{{{.Ports}}' | grep -q ":{{port}}->"; then exit 0; fi
    if (exec 3<>/dev/tcp/127.0.0.1/{{port}}) 2>/dev/null; then
      echo "Port {{port}} is in use. Set {{name}} to a free port, for example: {{name}}=$(( {{port}} + 1 )) just up" >&2
      exit 1
    fi

_wait url:
    @for i in $(seq 1 90); do curl -sf -o /dev/null '{{url}}' && exit 0; sleep 2; done; echo "timed out waiting for {{url}}" >&2; exit 1
