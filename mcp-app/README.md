# mcp-app

An MCP server for designing a Kurrawong/faceted-search-for-apache-jena text index in a chat. It publishes the [index-config](../index-config/README.md) library's tools, which sqlib serves, and adds `show-index-design`, whose result a client that renders [MCP Apps](https://github.com/modelcontextprotocol/ext-apps) shows as an editable view.

MCP is meant for this design step. Once an index is configured, a client queries it through sqlib's published query tools over HTTP, which have an OpenAPI description at `/sqlib/tools/{library}/openapi.json`.

## Run it

`just up` at the repository root builds and starts it with the rest of the stack, as the `index-design` service in [`compose/compose.mcp.yaml`](../compose/compose.mcp.yaml). It listens on this machine only:

```
http://127.0.0.1:3260/mcp
```

`INDEX_DESIGN_PORT` changes the port. The hosted example does not run this server, because the index-config tools write to sqlib's store.

To add it to Claude Code:

```bash
claude mcp add --transport http index-design http://127.0.0.1:3260/mcp
```

Claude Code runs the tools but does not render the view. To see the view without a chat client, use sqlib's MCP Apps harness, `packages/mcp-app/dev/serve.mjs` in a checkout of sqlib at the justfile's `sqlib_runtime_rev`:

```bash
MCP_APP_HARNESS_PORT=3026 node <sqlib checkout>/packages/mcp-app/dev/serve.mjs
```

Open http://localhost:3026/, connect to the endpoint above, and call `show-index-design` with `{"index": "<index IRI>"}`. The harness lists only tools that name a view, so build the index first with the other tools, from a chat client or `test/stack.test.js`.

## Tools

| Tool | Does |
| --- | --- |
| The index-config tools | `put-index`, `add-shape`, `put-field`, `bind-field` and the others, with the descriptions and argument schemas sqlib publishes. Each call goes to sqlib's `/tools/{LIBRARY}/{name}`; the stack sets `LIBRARY` to `luc`, which holds the index-config queries beside the search queries, so the search tools are forwarded too. The `backendId`, `data` and `format` arguments are left out, so every call works on sqlib's own index-definition store, which the view reads |
| `show-index-design` | Takes an index IRI. Returns the index's shapes, the fields and paths that feed them, the check breaches from `check-definition` and the whole `config.ttl` from `export-assembler`, as text and as structured content. Its `_meta.ui.resourceUri` names the view |

An update that the library's checks refuse returns an error result with sqlib's refusal messages.

## The view

`ui://jena-lucene-demo/index-design`, published with a hash of its content in the URI so a host that caches resources by URI fetches it again after a change. It shows each shape with its fields, paths, type and settings, the check breaches, and `config.ttl`. In it the user can:

- change a field's type, or its Facet, Sort, Multi, Search and Stored settings, which calls `put-field` with all of the field's other properties unchanged;
- remove a field from a shape, which calls `unbind-field`.

After each edit the view tells the model what changed (`ui/update-model-context`) and calls `show-index-design` again. A field marked "fixed" has something `put-field` cannot carry, such as an analyzer with settings, so its controls are off. New fields and paths are added in the chat, through the tools.

The view inlines sqlib's MCP Apps bridge and base styles (`packages/mcp-app/src/kit` at `sqlib_runtime_rev`), which `just mcp-app-kit` copies into `kit/`. It has no network access of its own: its CSP allowlists are empty and it reads and writes only through the host.

## Tests

```bash
just mcp-app-test
```

runs the unit tests: reading a definition, and the server against a stand-in for sqlib through the MCP SDK's client. `just test` at the repository root also runs `test/stack.test.js` against the running server.

## Not tried

- Rendering in Claude or another chat host. The view was checked in sqlib's MCP Apps harness only; a hosted chat client needs an HTTPS URL it can reach, which this local server does not have.
