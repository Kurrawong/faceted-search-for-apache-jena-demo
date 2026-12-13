#!/usr/bin/env python3
"""Load the query libraries in queries/raw and queries/parameterised into a sqlib
server, and run every query in them against the server's backend.

  sqlib_libraries.py load --sqlib URL --endpoint URL
  sqlib_libraries.py test --sqlib URL [--endpoint URL] [--repeat N]

`load` creates or updates one sqlib library per directory, one query per .rq file,
with the description given for it in that directory's tools.json, and one http backend for the SPARQL endpoint as sqlib reaches it. A query gets a new
version only when its text or tool definition changed, and a stored query whose
.rq file is gone is deleted. Each library has a slug and
publishes every query as a tool, served at /mcp/{slug} and /tools/{slug}/{name}
after sqlib restarts.

`test` runs each query through POST /execute with the example arguments in
queries/parameterised/tools.json, and through GET /tools/{slug}/{name} when the
tools are published, then once more for each entry under the query's "cases" in
tools.json, which checks an exact row count. With --endpoint, it also sends each raw
query straight to the SPARQL endpoint. It prints each query's row count and times,
and exits 1 when any query fails, returns no rows, or a case's count differs.

Standard library only, so it runs with any Python 3.10 or later.
"""

import argparse
import json
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

QUERIES = Path(__file__).resolve().parent.parent
XSD = "http://www.w3.org/2001/XMLSchema#"
BACKEND_NAME = "Kurrawong jena: birds dataset"

LIBRARIES = [
    {
        "dir": "raw",
        "name": "Kurrawong jena search: raw examples",
        "slug": "luc-raw",
        "description": "Example luc:query, luc:facet, luc:match, luc:nestedMatch, "
        "luc:fields, luc:config and luc:stats queries with their values written in.",
    },
    {
        "dir": "parameterised",
        "name": "Kurrawong jena search: parameterised",
        "slug": "luc",
        "description": "The same kinds of query as luc-raw, with every value a parameter, "
                       "and the index-config tools that build, check and export an index definition.",
    },
]


class HttpError(Exception):
    def __init__(self, status, body):
        super().__init__(f"HTTP {status}: {body[:600]}")
        self.status = status


def request(method, url, body=None, accept="application/json", content_type="application/json"):
    data = None
    headers = {"Accept": accept}
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            raw = resp.read()
            ctype = resp.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        raise HttpError(e.code, e.read().decode(errors="replace")) from None
    if "json" in ctype and raw:
        return json.loads(raw)
    return raw.decode(errors="replace")


def library_queries(lib):
    folder = QUERIES / lib["dir"]
    tools = {}
    tools_file = folder / "tools.json"
    if tools_file.exists():
        tools = json.loads(tools_file.read_text())
    out = []
    for path in sorted(folder.glob("*.rq")):
        text = path.read_text()
        name = path.stem
        spec = tools.get(name, {})
        description = spec.get("description")
        if not description:
            sys.exit(f"{lib['dir']}/tools.json has no description for {name}")
        tool = {"name": tool_name(name), "description": description}
        if spec.get("params"):
            tool["params"] = spec["params"]
        out.append({"name": name, "text": text, "description": description,
                    "tool": tool, "example": spec.get("example", {}), "cases": spec.get("cases", [])})
    unknown = set(tools) - {q["name"] for q in out}
    if unknown:
        sys.exit(f"{lib['dir']}/tools.json names no .rq file: {', '.join(sorted(unknown))}")
    return out


def tool_name(stem):
    # A tool name must match [A-Za-z0-9_-]{1,64}; the file stems already do.
    return stem[:64]


# --------------------------------------------------------------------------- load

def find_or_create_backend(sqlib, endpoint):
    for backend in request("GET", f"{sqlib}/backends/"):
        if backend.get("name") == BACKEND_NAME:
            if backend.get("endpoint") != endpoint:
                request("PUT", f"{sqlib}/backends/{q(backend['id'])}",
                        {"name": BACKEND_NAME, "backendType": "http", "endpoint": endpoint})
            return backend["id"]
    created = request("POST", f"{sqlib}/backends/",
                      {"name": BACKEND_NAME, "backendType": "http", "endpoint": endpoint,
                       "description": "Fuseki with the Kurrawong jena fork, dataset /birds"})
    return created["id"]


def find_or_create_library(sqlib, lib, backend_id):
    existing = [x for x in request("GET", f"{sqlib}/libraries/") if x.get("slug") == lib["slug"]
                or x.get("name") == lib["name"]]
    if existing:
        lib_id = existing[0]["id"]
    else:
        lib_id = request("POST", f"{sqlib}/libraries/",
                         {"name": lib["name"], "description": lib["description"]})["id"]
    request("PUT", f"{sqlib}/libraries/{q(lib_id)}",
            {"name": lib["name"], "description": lib["description"], "slug": lib["slug"],
             # Every query here carries a tool object, so publishAll is not needed. It stays
             # off because index-config/scripts/load_library.py adds rule-check queries to luc
             # that are not tools.
             "publishAll": False, "defaultBackend": backend_id})
    return lib_id


def q(iri):
    return urllib.parse.quote(iri, safe="")


def load(args):
    sqlib = args.sqlib.rstrip("/")
    backend_id = find_or_create_backend(sqlib, args.endpoint)
    all_queries = request("GET", f"{sqlib}/queries/")
    for lib in LIBRARIES:
        lib_id = find_or_create_library(sqlib, lib, backend_id)
        by_name = {x["name"]: x for x in all_queries if lib_id in (x.get("isPartOf") or [])}
        created = updated = unchanged = 0
        for query in library_queries(lib):
            existing = by_name.get(query["name"])
            if existing is None:
                query_id = request("POST", f"{sqlib}/queries/",
                                   {"name": query["name"], "description": query["description"],
                                    "isPartOf": [lib_id], "defaultBackend": backend_id})["id"]
                current = None
                created += 1
            else:
                query_id = existing["id"]
                current = None
                if existing.get("description") != query["description"]:
                    request("PUT", f"{sqlib}/queries/{q(query_id)}", {"description": query["description"]})
                if existing.get("currentVersion"):
                    versions = request("GET", f"{sqlib}/queries/{q(query_id)}/versions")
                    current = next((v for v in versions if v.get("id") == existing["currentVersion"]), None)
            set_example(sqlib, lib_id, query_id, query)
            if current and current.get("queryString") == query["text"] and current.get("tool") == query["tool"]:
                unchanged += 1
                continue
            request("POST", f"{sqlib}/queries/{q(query_id)}/versions",
                    {"queryVersion": {"queryString": query["text"], "tool": query["tool"],
                                      "comment": "Loaded from jena-lucene-demo queries/" + lib["dir"]}})
            if existing is not None:
                updated += 1
        # index-config/scripts/load_library.py loads the index-design queries into the luc
        # library, tagged "index-config"; they are its own and stay.
        kept_tags = {t["id"] for t in request("GET", f"{sqlib}/tags/") if t.get("name") == "index-config"}
        removed = sorted(name for name in set(by_name) - {x["name"] for x in library_queries(lib)}
                         if not kept_tags & set(by_name[name].get("tags") or []))
        for name in removed:
            request("DELETE", f"{sqlib}/queries/{q(by_name[name]['id'])}")
        print(f"{lib['slug']}: {created} created, {updated} updated, {unchanged} unchanged, "
              f"{len(removed)} deleted ({lib_id})")
    print(f"backend: {backend_id} -> {args.endpoint}")
    print("Restart sqlib to publish the tools at /mcp/{slug} and /tools/{slug}/{name}.")


def values_groups(text):
    """The variables of each parameter of the query: each VALUES clause whose only row is all UNDEF."""
    groups = []
    for m in re.finditer(r"VALUES\s*(\?\w+|\((?:\s*\?\w+)+\s*\))\s*\{\s*(UNDEF|\((?:\s*UNDEF)+\s*\))\s*\}", text):
        groups.append(re.findall(r"\?(\w+)", m.group(1)))
    return groups


def example_slots(query):
    """The example's table arguments, one per parameter: (variables, rows), where each row maps a
    variable to its value. A one-variable parameter takes a list as several rows; a parameter of
    several variables takes one row."""
    example = query["example"]
    slots = []
    for group in values_groups(query["text"]):
        given = [v for v in group if v in example]
        if not given:
            continue
        if len(group) == 1:
            value = example[group[0]]
            slots.append((group, [{group[0]: v} for v in (value if isinstance(value, list) else [value])]))
        else:
            slots.append((group, [{v: example[v] for v in given}]))
    return slots


def example_bindings(query):
    """The query's example arguments as an argument set's tuple and scalar bindings."""
    params = query["tool"].get("params", {})
    tuples, scalars = [], []
    for name, value in query["example"].items():
        if name.isdigit():
            kind = "limit" if f"LIMIT {name.zfill(4)}" in query["text"] else "offset"
            scalars.append({"parameterKind": kind, "parameterName": name, "numericValue": int(value)})
    for group, rows in example_slots(query):
        tuples.append({"variables": group,
                       "rows": [{"values": {n: to_term(params[n]["kind"], v) for n, v in row.items()}} for row in rows]})
    return tuples, scalars


def same_bindings(stored, tuples, scalars):
    def norm_t(ts):
        return sorted(json.dumps({"variables": t["variables"], "rows": [r["values"] for r in t.get("rows", [])]}, sort_keys=True) for t in ts)

    def norm_s(ss):
        return sorted((x["parameterKind"], x["parameterName"], x["numericValue"]) for x in ss)
    return norm_t(stored.get("tupleBindings", [])) == norm_t(tuples) and norm_s(stored.get("scalarBindings", [])) == norm_s(scalars)


def set_example(sqlib, lib_id, query_id, query):
    """Stores the query's example arguments as its browser-default argument set, which the site's
    query page fills its form with. Leaves an equal set in place."""
    if not query["example"]:
        return
    tuples, scalars = example_bindings(query)
    current = request("GET", f"{sqlib}/queries/{q(query_id)}/browser-defaults").get("argumentSet")
    if current and same_bindings(request("GET", f"{sqlib}/argument-sets/{q(current)}"), tuples, scalars):
        return
    created = request("POST", f"{sqlib}/argument-sets",
                      {"name": f"{query['name']} example", "libraryId": lib_id, "scope": "query",
                       "targetId": query_id, "tupleBindings": tuples, "scalarBindings": scalars})
    request("PUT", f"{sqlib}/queries/{q(query_id)}/browser-defaults", {"argumentSet": created["id"]})
    if current:
        request("DELETE", f"{sqlib}/argument-sets/{q(current)}")


# --------------------------------------------------------------------------- test

def to_term(kind, value):
    if isinstance(value, dict):
        if "iri" in value:
            return {"type": "uri", "value": value["iri"]}
        term = {"type": "literal", "value": value["value"]}
        if "lang" in value:
            term["xml:lang"] = value["lang"]
        if "datatype" in value:
            term["datatype"] = value["datatype"]
        return term
    if kind == "iri":
        return {"type": "uri", "value": value}
    datatype = {"integer": "integer", "decimal": "decimal", "boolean": "boolean",
                "date": "date", "dateTime": "dateTime"}.get(kind)
    if kind == "boolean":
        value = "true" if value else "false"
    term = {"type": "literal", "value": str(value)}
    if datatype:
        term["datatype"] = XSD + datatype
    return term


def execute_body(query_id, backend_id, query):
    params = query["tool"].get("params", {})
    arguments, limits, offsets = [], [], []
    text = query["text"]
    for name, value in query["example"].items():
        if name.isdigit():
            target = limits if f"LIMIT {name.zfill(4)}" in text else offsets
            target.append({"name": name, "value": int(value)})
    for group, rows in example_slots(query):
        arguments.append({"head": {"vars": group},
                          "results": {"bindings": [{n: to_term(params[n]["kind"], v) for n, v in row.items()}
                                                   for row in rows]}})
    body = {"targetId": query_id, "backendId": backend_id, "arguments": arguments}
    if limits:
        body["limits"] = limits
    if offsets:
        body["offsets"] = offsets
    return body


def tool_url(sqlib, slug, query):
    pairs = []
    for name, value in query["example"].items():
        for v in value if isinstance(value, list) else [value]:
            pairs.append((name, json.dumps(v) if isinstance(v, dict) else str(v)))
    return f"{sqlib}/tools/{slug}/{query['tool']['name']}?{urllib.parse.urlencode(pairs)}"


def count_rows(result):
    if isinstance(result, dict):
        if "results" in result:
            return len(result["results"]["bindings"])
        if "boolean" in result:
            return 1 if result["boolean"] else 0
    if isinstance(result, str):
        return sum(1 for line in result.splitlines() if line.strip() and not line.startswith("@prefix"))
    return 0


def timed(fn, repeat):
    """Run fn once to warm up, then `repeat` times. Returns (result, [ms, ...])."""
    result = fn()
    times = []
    for _ in range(repeat):
        start = time.perf_counter()
        result = fn()
        times.append((time.perf_counter() - start) * 1000)
    return result, times


def is_construct(text):
    body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(("#", "PREFIX")))
    return body.lstrip().upper().startswith("CONSTRUCT")


def test(args):
    sqlib = args.sqlib.rstrip("/")
    backends = [b for b in request("GET", f"{sqlib}/backends/") if b.get("name") == BACKEND_NAME]
    if not backends:
        sys.exit(f"No backend named {BACKEND_NAME!r} on {sqlib}; run load first.")
    backend_id = backends[0]["id"]
    libraries = {x.get("slug"): x["id"] for x in request("GET", f"{sqlib}/libraries/")}
    all_queries = request("GET", f"{sqlib}/queries/")

    failures = []
    rows_out = []
    print(f"Each time is the median of {args.repeat} runs after one warm-up run, in ms.")
    print(f"{'query':<52} {'rows':>5} {'execute':>8} {'tool':>8} {'direct':>8}  result")
    for lib in LIBRARIES:
        slug = lib["slug"]
        lib_id = libraries.get(slug)
        if lib_id is None:
            sys.exit(f"No library with slug {slug!r}; run load first.")
        by_name = {x["name"]: x for x in all_queries if lib_id in (x.get("isPartOf") or [])}
        try:
            request("GET", f"{sqlib}/tools/{slug}/openapi.json")
            published = True
        except HttpError:
            published = False
        print(f"-- {slug} ({lib['dir']}): tools {'published' if published else 'not published (restart sqlib)'}")
        runs = []
        for query in library_queries(lib):
            runs.append(query)
            # A case runs the same query with other arguments and checks its row count.
            runs += [dict(query, example=case["arguments"], case=case) for case in query["cases"]]
        for query in runs:
            label = f"{lib['dir']}/{query['name']}.rq"
            if "case" in query:
                label += f" [{query['case']['label']}]"
            stored = by_name.get(query["name"])
            if stored is None:
                failures.append((label, "not loaded"))
                print(f"{label:<52} {'-':>5} {'-':>8} {'-':>8} {'-':>8}  FAIL not loaded")
                continue
            accept = "application/n-triples" if is_construct(query["text"]) else "application/sparql-results+json"
            entry = {"query": label, "rows": None, "execute": None, "tool": None, "direct": None}
            problems = []
            try:
                body = execute_body(stored["id"], backend_id, query)
                result, times = timed(lambda: request("POST", f"{sqlib}/execute/", body, accept=accept), args.repeat)
                entry["rows"] = count_rows(result)
                entry["execute"] = statistics.median(times)
                entry["execute_max"] = max(times)
                expected = query.get("case", {}).get("rows")
                if expected is not None and entry["rows"] != expected:
                    problems.append(f"{entry['rows']} rows, expected {expected}")
                elif entry["rows"] == 0:
                    problems.append("no rows")
            except HttpError as e:
                problems.append(f"execute: {e}")
            if published and not problems:
                try:
                    result, times = timed(lambda: request("GET", tool_url(sqlib, slug, query), accept=accept), args.repeat)
                    entry["tool"] = statistics.median(times)
                    tool_rows = count_rows(result)
                    if tool_rows != entry["rows"]:
                        problems.append(f"tool route returned {tool_rows} rows, /execute {entry['rows']}")
                except HttpError as e:
                    problems.append(f"tool: {e}")
            if args.endpoint and lib["dir"] == "raw" and "case" not in query and not problems:
                try:
                    form = urllib.parse.urlencode({"query": query["text"]}).encode()
                    result, times = timed(lambda: request("POST", args.endpoint, form, accept=accept,
                                                          content_type="application/x-www-form-urlencoded"), args.repeat)
                    entry["direct"] = statistics.median(times)
                    if count_rows(result) != entry["rows"]:
                        problems.append(f"endpoint returned {count_rows(result)} rows, sqlib {entry['rows']}")
                except HttpError as e:
                    problems.append(f"direct: {e}")
            status = "ok" if not problems else "FAIL " + "; ".join(problems)
            if problems:
                failures.append((label, "; ".join(problems)))
            rows_out.append(entry)
            fmt = lambda v: "-" if v is None else f"{v:.1f}"
            print(f"{label:<52} {fmt(entry['rows']) if entry['rows'] is None else str(entry['rows']):>5} "
                  f"{fmt(entry['execute']):>8} {fmt(entry['tool']):>8} {fmt(entry['direct']):>8}  {status}")

    timed_rows = [r for r in rows_out if r["execute"] is not None]
    print()
    print("Slowest through POST /execute:")
    for r in sorted(timed_rows, key=lambda r: r["execute"], reverse=True)[:5]:
        print(f"  {r['query']:<52} median {r['execute']:.1f} ms, max {r['execute_max']:.1f} ms")
    print(f"\n{len(rows_out)} queries, {len(failures)} failed.")
    if args.json:
        Path(args.json).write_text(json.dumps(rows_out, indent=2))
    if failures:
        for label, why in failures:
            print(f"FAIL {label}: {why}", file=sys.stderr)
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p_load = sub.add_parser("load", help="create or update both libraries in sqlib")
    p_load.add_argument("--sqlib", required=True, help="sqlib API base URL")
    p_load.add_argument("--endpoint", required=True, help="SPARQL query endpoint, as sqlib reaches it")
    p_test = sub.add_parser("test", help="run every query and report rows and times")
    p_test.add_argument("--sqlib", required=True, help="sqlib API base URL")
    p_test.add_argument("--endpoint", help="SPARQL query endpoint, as this script reaches it; "
                        "raw queries are also timed against it directly")
    p_test.add_argument("--repeat", type=int, default=5, help="timed runs per query (default 5)")
    p_test.add_argument("--json", help="also write the results to this file")
    args = parser.parse_args()
    {"load": load, "test": test}[args.command](args)


if __name__ == "__main__":
    main()
