#!/usr/bin/env python3
"""Turn a copy of compose/wrybill/ into the GitHub Pages site.

    configure.py SITE_DIR BASE FUSEKI_URL SQLIB_URL

SITE_DIR holds a wrybill build made with SITE_BASE=BASE (such as /faceted-search-for-apache-jena-demo/), the
site's files from wrybill/, and sqlib's web UI at sqlib-ui/. On Pages the site is static, and
Fuseki and sqlib have their own hosts. This script:

- sets wrybill.json `endpoint` to FUSEKI_URL/birds/sparql and `sqlib` to SQLIB_URL, and
  writes sqlib-ui/config.json so that sqlib's web UI calls SQLIB_URL;
- writes the hosted addresses of Fuseki and sqlib into the Docs page's Tools table;
- writes 404.html, which Pages serves for every path with no file. It is the app's
  index.html with a script first in its head that does what compose/Caddyfile's routes do:
  the old addresses and /fuseki/ redirect, and a path under sqlib-ui/ loads sqlib's web UI
  from its 200.html in place of the app;
- moves the files in wrybill.json `site.pages` into site-pages/. Pages answers /docs with
  docs.html when that file exists, which would serve the bare page fragment in place of the
  app on a reload or a Back from another site;
- writes .nojekyll, so Pages serves the files as they are.
"""
import json
import sys
from pathlib import Path


def main() -> None:
    site, base, fuseki, sqlib = Path(sys.argv[1]), sys.argv[2].rstrip("/"), sys.argv[3].rstrip("/"), sys.argv[4].rstrip("/")

    path = site / "wrybill.json"
    cfg = json.loads(path.read_text())
    cfg["endpoint"] = f"{fuseki}/birds/sparql"
    cfg["sqlib"] = sqlib
    pages = cfg.get("site", {}).get("pages", {})
    (site / "site-pages").mkdir(exist_ok=True)
    for route, file in pages.items():
        moved = f"site-pages/{Path(file).name}"
        (site / file).rename(site / moved)
        pages[route] = moved
    path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
    (site / "sqlib-ui" / "config.json").write_text(json.dumps({"apiBaseUrl": sqlib}) + "\n")

    docs = site / "site-pages" / "docs.html"
    text = docs.read_text()
    for old, new in [('>/sqlib/', f'>{sqlib}/'),
                     ('<code>/birds/sparql</code>', f'<code>{fuseki}/birds/sparql</code>'),
                     ('href="/fuseki/"', f'href="{fuseki}/"')]:
        if old not in text:
            raise SystemExit(f"configure.py: {old!r} is not in docs.html")
        text = text.replace(old, new)
    docs.write_text(text)

    routes = {"/start": "/", "/start/": "/", "/search/design": "/search", "/index-config": "/index-builder"}
    # Runs before anything else on the page. For a path under sqlib-ui/, the <plaintext> element
    # turns the rest of this page into inert text, so the app's scripts never load, and sqlib's
    # web UI then replaces the document.
    script = f"""<script>(() => {{
  const base = {json.dumps(base)}, routes = {json.dumps(routes)}, fuseki = {json.dumps(fuseki + "/")};
  const p = location.pathname.startsWith(base + "/") ? location.pathname.slice(base.length) : location.pathname;
  if (routes[p]) return location.replace(base + routes[p] + location.search + location.hash);
  if (p === "/fuseki" || p.startsWith("/fuseki/")) return location.replace(fuseki);
  if (p.startsWith("/sqlib-ui/")) {{
    document.write('<plaintext style="display:none">');
    fetch(base + "/sqlib-ui/200.html").then(r => r.text()).then(html => {{
      document.open(); document.write(html); document.close();
    }});
  }}
}})();</script>"""
    index = (site / "index.html").read_text()
    if "<head>" not in index:
        raise SystemExit("configure.py: index.html has no <head>")
    (site / "404.html").write_text(index.replace("<head>", "<head>\n" + script, 1))
    (site / ".nojekyll").write_text("")


if __name__ == "__main__":
    main()
