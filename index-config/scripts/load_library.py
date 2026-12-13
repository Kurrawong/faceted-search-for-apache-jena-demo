#!/usr/bin/env python3
"""Load index-config/library.json into a sqlib server through its REST API.

Creates the library with its slug, a writable Oxigraph backend as the
library's default backend and each query's default backend, and one query per
manifest entry. Every query is tagged "index-config".

With --slug naming another library, such as luc, the queries go into that
library, which must exist, so that one MCP endpoint serves both. The library's
name, description and default backend are left as they are; each query still
names the Oxigraph store as its own default backend, which sqlib prefers to the
library's. Each query gets
a new version carrying its `tool` object, so sqlib publishes it at
/mcp/{slug} and /tools/{slug}/{name} after the server restarts.

The manifest's "checks" section names a directory of check queries, one per
rule, and gives each rule's description and config part under "rules". Each
check is loaded as its own query, tagged "check" and with its part, and is not
published as a tool. The loader then builds one query from all of them, a
UNION of each check as a subquery, and publishes it under the tool name given
in "checks.combined".

Running it again finds the library by slug and the queries by name, and saves
a new version of each query only when its text or tool object changed.

Each tool's first call in the examples file (examples/books.calls.json) becomes
the query's browser-default argument set, which a form on the tools, such as the
demo site's Index configuration page, starts from.

Usage: load_library.py [--url http://localhost:3240] [--slug luc] [--manifest library.json]
                       [--examples examples/books.calls.json] [--print-combined]
"""
import argparse
import json
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request


def call(base, method, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    # sqlib refuses a JSON content type on a request with no body, such as DELETE.
    headers = {"accept": "application/json"}
    if data is not None:
        headers["content-type"] = "application/json"
    request = urllib.request.Request(base + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request) as response:
            text = response.read().decode()
            return json.loads(text) if text else None
    except urllib.error.HTTPError as error:
        sys.exit(f"{method} {path} answered {error.code}: {error.read().decode()}")


def quoted(iri):
    return urllib.parse.quote(iri, safe="")


def items(listing):
    """sqlib lists are bare arrays on some routes and wrapped on others."""
    if isinstance(listing, list):
        return listing
    for key in ("items", "data", "results"):
        if isinstance(listing, dict) and isinstance(listing.get(key), list):
            return listing[key]
    return []


def term(kind, value):
    if kind == "iri":
        return {"type": "uri", "value": value}
    if kind == "boolean":
        return {"type": "literal", "value": "true" if value else "false", "datatype": "http://www.w3.org/2001/XMLSchema#boolean"}
    if kind == "integer":
        return {"type": "literal", "value": str(value), "datatype": "http://www.w3.org/2001/XMLSchema#integer"}
    return {"type": "literal", "value": str(value)}


def set_example(base, library_id, query_id, tool, arguments):
    """Stores a tool's example arguments as the query's browser-default argument set, leaving an equal set in place."""
    if not arguments:
        return
    params = tool.get("params", {})
    tuples = [{"variables": [name], "rows": [{"values": {name: term(params[name]["kind"], v)}} for v in (value if isinstance(value, list) else [value])]}
              for name, value in arguments.items()]
    current = call(base, "GET", f"/queries/{quoted(query_id)}/browser-defaults").get("argumentSet")
    if current:
        stored = call(base, "GET", f"/argument-sets/{quoted(current)}")
        norm = lambda ts: sorted(json.dumps({"v": t["variables"], "r": [r["values"] for r in t.get("rows", [])]}, sort_keys=True) for t in ts)
        if norm(stored.get("tupleBindings", [])) == norm(tuples):
            return
    created = call(base, "POST", "/argument-sets", {
        "name": f"{tool['name']} example", "libraryId": library_id, "scope": "query",
        "targetId": query_id, "tupleBindings": tuples, "scalarBindings": [],
    })
    call(base, "PUT", f"/queries/{quoted(query_id)}/browser-defaults", {"argumentSet": created["id"]})
    if current:
        call(base, "DELETE", f"/argument-sets/{quoted(current)}")


def combined_check(paths):
    """One SELECT that runs every check query as a subquery of a UNION.

    Each check's text is kept as written, without its `VALUES ?index { UNDEF }`
    line; the combined query declares that parameter once, outside the UNION.
    The query carries no comments; its description is in the manifest.
    """
    prefixes = {}
    branches = []
    for path in paths:
        text = path.read_text()
        for name, iri in re.findall(r"^PREFIX (\w+): <([^>]+)>$", text, re.MULTILINE):
            prefixes[name] = iri
        body = text[text.index("WHERE {") + len("WHERE {"):text.rstrip().rindex("}")]
        body = body.replace("  VALUES ?index { UNDEF }\n", "", 1)
        indented = "\n".join("    " + line if line.strip() else line for line in body.strip("\n").splitlines())
        branches.append(f"  {{\n    SELECT DISTINCT ?index ?rule ?focus ?detail WHERE {{\n"
                        f"{indented}\n    }}\n  }}")
    return ("".join(f"PREFIX {name}: <{iri}>\n" for name, iri in prefixes.items())
            + "SELECT ?index ?rule ?focus ?detail\nWHERE {\n  VALUES ?index { UNDEF }\n"
            + "\n  UNION\n".join(branches)
            + "\n}\nORDER BY ?index ?rule STR(?focus)\n")


def ensure_tags(base, library_id, names):
    existing = {t["name"]: t["id"] for t in items(call(base, "GET", "/tags"))
                if t.get("isPartOf") == library_id or library_id in (t.get("isPartOf") or [])}
    for name in names:
        if name not in existing:
            existing[name] = call(base, "POST", "/tags", {"name": name, "isPartOf": [library_id]})["id"]
    return existing


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:3240")
    here = pathlib.Path(__file__).resolve().parent.parent
    parser.add_argument("--manifest", default=str(here / "library.json"))
    parser.add_argument("--examples", default=str(here / "examples" / "books.calls.json"))
    parser.add_argument("--slug", help="the library to load into; default the manifest's slug")
    parser.add_argument("--print-combined", action="store_true",
                        help="print the combined check query and exit, without calling sqlib")
    args = parser.parse_args()
    examples = {}
    for c in json.loads(pathlib.Path(args.examples).read_text()):
        examples.setdefault(c["tool"], c["arguments"])
    base = args.url.rstrip("/")
    manifest_path = pathlib.Path(args.manifest)
    manifest = json.loads(manifest_path.read_text())
    root = manifest_path.parent

    entries = list(manifest["queries"])
    checks = manifest.get("checks")
    if checks:
        check_paths = sorted((root / checks["directory"]).glob("*.rq"))
        rules = checks["rules"]
        stems = {path.stem for path in check_paths}
        if stems != set(rules):
            sys.exit(f"checks.rules and {checks['directory']} differ: "
                     f"no file for {sorted(set(rules) - stems)}, no entry for {sorted(stems - set(rules))}")
        for path in check_paths:
            rule = rules[path.stem]
            entries.append({"file": str(path.relative_to(root)), "name": path.stem,
                            "description": rule["description"], "tool": False,
                            "tags": [checks["tag"], rule["part"]]})
        combined = dict(checks["combined"])
        combined["text"] = combined_check(check_paths)
        combined["tags"] = [checks["tag"]]
        entries.append(combined)
        if args.print_combined:
            print(combined["text"], end="")
            return

    spec = manifest["library"]
    slug = args.slug or spec["slug"]
    own = slug == spec["slug"]
    library = next((entry for entry in items(call(base, "GET", "/libraries"))
                    if entry.get("slug") == slug), None)
    if library is None:
        if not own:
            sys.exit(f"no library with slug {slug!r} at {base}; load it first")
        library = call(base, "POST", "/libraries",
                       {"name": spec["name"], "description": spec["description"]})
        print(f"created library {library['id']}")
    library_id = library["id"]

    backend_spec = manifest["backend"]
    backend_id = library.get("defaultBackend") if own else None
    if not backend_id:
        backend_id = next((b["id"] for b in items(call(base, "GET", "/backends"))
                           if b.get("name") == backend_spec["name"]), None)
    if not backend_id:
        backend = call(base, "POST", "/backends", {
            "name": backend_spec["name"],
            "description": backend_spec["description"],
            "backendType": backend_spec["backendType"],
            "oxigraphConfig": json.dumps(backend_spec["oxigraphConfig"]),
        })
        backend_id = backend["id"]
        print(f"created backend {backend_id}")

    if own:
        call(base, "PUT", f"/libraries/{quoted(library_id)}", {
            "name": spec["name"], "description": spec["description"],
            "slug": spec["slug"], "defaultBackend": backend_id,
        })
    for entry in entries:
        entry["tags"] = ["index-config", *entry.get("tags", [])]

    tag_ids = ensure_tags(base, library_id, sorted({t for e in entries for t in e.get("tags", [])}))
    existing = {entry["name"]: entry for entry in items(call(base, "GET", "/queries"))
                if library_id in (entry.get("isPartOf") or [])}
    for entry in entries:
        text = entry["text"] if "text" in entry else (root / entry["file"]).read_text()
        tags = [tag_ids[t] for t in entry.get("tags", [])]
        query = existing.get(entry["name"])
        if query is None:
            query = call(base, "POST", "/queries", {
                "name": entry["name"], "description": entry["description"],
                "isPartOf": [library_id], "tags": tags, "defaultBackend": backend_id,
            })
            current = None
        else:
            if (sorted(query.get("tags") or []) != sorted(tags) or query.get("description") != entry["description"]
                    or query.get("defaultBackend") != backend_id):
                call(base, "PUT", f"/queries/{quoted(query['id'])}",
                     {"tags": tags, "description": entry["description"], "defaultBackend": backend_id})
            current = None
            if query.get("currentVersion"):
                versions = items(call(base, "GET", f"/queries/{quoted(query['id'])}/versions"))
                current = next((v for v in versions if v.get("id") == query["currentVersion"]), None)
        set_example(base, library_id, query["id"], entry["tool"], examples.get(entry["name"]))
        if current and current.get("queryString") == text and current.get("tool") == entry["tool"]:
            print(f"unchanged {entry['name']}")
            continue
        call(base, "POST", f"/queries/{quoted(query['id'])}/versions", {
            "queryVersion": {"queryString": text, "comment": f"from {entry.get('file', 'queries/checks/')}",
                             "tool": entry["tool"]},
        })
        print(f"saved {entry['name']}")

    print(json.dumps({"library": library_id, "slug": slug, "backend": backend_id}))


if __name__ == "__main__":
    main()
