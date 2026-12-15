pm project: jena-facet

- This repository demonstrates the Kurrawong/faceted-search-for-apache-jena fork. It uses the fork's published images (`ghcr.io/kurrawong/fuseki-lucene-shacl*`) and SPARQL endpoint. Nothing here goes into the fork, and the fork never names this repository, sqlib or wrybill.
- Use sqlib from its `main` branch or its GHCR image.
- Every SPARQL query in `queries/parameterised/` and `index-config/` is a sqlib parameterised query: values are `VALUES ?x { UNDEF }` or `LIMIT 000n` / `OFFSET 000n` parameters, including values inside `luc:` property-function argument lists. Where text cannot be a parameter, say so in a comment on the query.
- Use only existing vocabulary (`sh:`, `idx:`, `text:`, `luc:`). Add no convenience predicates.
- The hosted example accepts no writes: Fuseki and sqlib refuse them. A visitor's edits on the Index configuration and Search pages stay in their browser.
- Work on a branch and open a pull request to `main`. The owner merges.
- Each directory in the README's layout belongs to one piece of work. Touch only your own directory, plus `README.md` lines about it.
- Each report lists what did not run.
