---
name: pubmed-edirect
description: "NCBI EDirect CLI (esearch, efetch, elink, efilter, einfo, esummary, epost, xtract, transmute, rchive, nquire) for PubMed/PMC biomedical literature and Entrez database search, citation links, sequence/protein/gene retrieval and XML/JSON field extraction."
aliases:
  - pubmed-edirect
  - pubmed
  - edirect
  - ncbi
  - entrez
  - eutils
  - e-utilities
  - pubmed-search
  - literature-search
  - biomedical-literature
when_to_use: "Search or retrieve PubMed/PMC articles, abstracts, PMIDs, metadata or citation links; query NCBI Entrez databases such as gene, nuccore, protein, taxonomy, snp, mesh, structure or pubchem; fetch sequences in FASTA/GenBank or XML; extract fields from PubMed or Entrez records with xtract."
metadata:
  requires:
    bins:
      - esearch
      - efetch
      - elink
      - efilter
      - einfo
      - esummary
      - epost
      - xtract
      - transmute
      - rchive
      - nquire
  cliHelp: "esearch -help"
---

# PubMed EDirect (NCBI Entrez Direct)

Use NCBI EDirect commands through the `terminal` tool. EDirect is a composable Unix pipeline toolkit: search, link, filter or post produce an Entrez message on stdout, and `efetch` / `xtract` / `transmute` consume that message through pipes. Run `esearch -help`, `efetch -help`, `elink -help`, `xtract -help` or another command with `-help` when exact flags are needed.

## Ground rules

- **Do not reinstall or configure EDirect from this skill.** The host installs EDirect, provides `NCBI_API_KEY`, and enforces readiness. Never edit PATH, download installers, or write credential files from a command.
- **Never print or echo `NCBI_API_KEY`.** The host injects it into the environment; refer to it only as an environment variable if needed.
- **Keep queries narrow and outputs readable.** Bound retrieval with `efetch -start <first> -stop <last>` (1-based, inclusive) unless the user asks for a full dataset. EDirect 27 `esearch` does not accept `-retmax` or `-retstart`; narrow broad topics with field/date filters instead. Parse records with `xtract` or format filters before printing; do not dump large XML/JSON streams into the reply.
- **Report only retrieved facts.** Quote PMIDs, PMCIDs, accessions, titles, authors, journals, dates, DOIs and counts from command output; never invent missing metadata. If a search returns zero records or an NCBI error, say so and show the error or broaden the query.
- **Respect NCBI etiquette.** Prefer one EDirect pipeline over many separate requests; EDirect handles batching and retries internally. Do not bypass rate limits or retry loops with shell loops.

## Choose the command

| Need | Command |
|---|---|
| Search a database or build an Entrez history message | `esearch -db <database> -query "<query>"` |
| Retrieve full records, abstracts, summaries, FASTA or XML | `efetch -db <database> ... -format <format>` |
| Fetch document summaries by ID | `esummary -db <database> -id <uid>` |
| Find related records, linked databases or citations | `elink -db <database> -target <database> ...` |
| Filter results by organism, source, country, etc. | `efilter -organism <name> ...` |
| Inspect databases, fields or links | `einfo -db <database>` |
| Upload a UID list to the Entrez history server | `epost -db <database> -id <uids>` |
| Extract XML/JSON fields into rows or tables | `xtract -pattern <node> -element <fields>` |
| Convert or extract nucleotide/protein subsequences | `transmute -cds2prot ...` or `transmute -extract ...` |
| Manage local record archives | `rchive ...` |
| Request a URL or list an FTP directory | `nquire -get <url>` or `nquire -lst <url>` |

Databases commonly used with EDirect include `pubmed` (literature), `pmc` (full text), `gene`, `nuccore` (nucleotide), `protein`, `taxonomy`, `snp`, `mesh`, `structure`, `pubchem` and `clinvar`. Use `einfo -dbs` or `einfo -db <database>` to inspect supported names and fields.

## Search and retrieve literature

### Search PubMed with esearch

```shell
esearch -db pubmed -query "CRISPR[TIAB] AND cancer[TIAB] AND 2025:2026[PDAT]"
esearch -db pubmed -query "Garber ED [AUTH] AND PNAS [JOUR]" |
  efetch -format docsum -start 1 -stop 20
esearch -db pubmed -query "metformin[TIAB] AND diabetes[TIAB]" -mindate 2024 -maxdate 2026 -datetype PDAT |
  efetch -format docsum -start 1 -stop 30
```

- `-db` and `-query` are required. Search field tags include `[TIAB]`, `[AUTH]`, `[JOUR]`, `[PDAT]`, `[MH]`, `[DOI]` and `[ACCN]`; combine terms with `AND`, `OR`, `NOT` and parentheses.
- Ordering and date limits: `-sort <choice>`, `-mindate YYYY/MM/DD`, `-maxdate YYYY/MM/DD` or `-reldate <days>`, with `-datetype` such as `PDAT`, `MDAT` or `EDAT`. PubMed sort choices include `Relevance`, `Pub Date`, `First Author`, `Journal`, `Last Author`, `Title` and `Recently Added` (see `esearch -help`).
- `esearch` emits an Entrez message (`ENTREZ_DIRECT`) with `Count`, `Db`, `Step` and, where the backend returns them, history/query fields; pipe it to `efetch`, `elink`, `efilter` or `xtract`. Subset retrieval belongs on `efetch` via `-start <first> -stop <last>`; `esearch` itself has no `-retmax` or `-retstart` option in EDirect 27.
- For PubMed, EDirect resolves the full matching UID set before `efetch` fetches records, so keep broad queries specific (terms, organism, date range) even when requesting a small `-start`/`-stop` subset.
- Count results with:

```shell
esearch -db pubmed -query "long COVID[TIAB]" | xtract -pattern ENTREZ_DIRECT -element Count
```

### Retrieve records with efetch

```shell
# PubMed XML for the first 5 hits from esearch
esearch -db pubmed -query "single-cell RNA-seq[TIAB] AND liver[TIAB]" |
  efetch -format xml -start 1 -stop 5

# Document summaries for a bounded search
esearch -db pubmed -query "CRISPR[TIAB] AND cancer[TIAB]" |
  efetch -format docsum -start 1 -stop 20

# Direct record retrieval by known PMID
efetch -db pubmed -id 31452104,31600197 -format docsum
efetch -db pubmed -id 31452104 -format abstract
efetch -db pubmed -id 31452104 -format medline
```

- `efetch` accepts a database and records either through stdin from `esearch`/`elink`/`esummary`, or directly with `-db`, `-id` (UIDs or accession), and `-input <file>`.
- Output is controlled by `-format` and `-mode`: common PubMed formats include `-format docsum`, `-format abstract`, `-format medline` and `-format xml`; sequence databases support formats such as `-format fasta`, `-format gbc` (GenBank) and `-format gb`. `-format docsum -mode json` or `-format docsum:json` returns JSON summaries.
- `esummary -db <database> -id <uid>` is a shorthand for `efetch -format docsum` and returns the `DocumentSummarySet` XML.
- For sequence ranges use `-seq_start`, `-seq_stop` and `-strand`; for subset retrieval use `-start <first> -stop <last>` (1-based, inclusive). EDirect resolves the full UID set from `esearch` before fetching, so keep the upstream query focused when using a small subset.

### Extract fields with xtract

```shell
esearch -db pubmed -query "CRISPR[TIAB] AND cancer[TIAB]" |
  efetch -format docsum -start 1 -stop 20 |
  xtract -pattern DocumentSummary -element Id PubDate Source Title Name
```

- `xtract -pattern <record-node> -element <field...>` emits one line per matching record; nested elements are located by name, so `Name` under `Author` appears for each author.
- Refine layout or selection with `-sep`, `-tab`, `-pfx`, `-sfx`, `-group`, `-block`, `-deq`, `-outline`, `-select`, `-equals`, `-numeric`, `-upper`, `-lower`, `-tag`, `-att`, `-cls` and `-end`.
- Extract article fields from full PubMed XML:

```shell
esearch -db pubmed -query "CRISPR[TIAB] AND cancer[TIAB]" |
  efetch -format xml -start 1 -stop 10 |
  xtract -pattern PubmedArticle -element PMID ArticleTitle AbstractText
```

- `xtract -outline 3` on an XML record shows the available element hierarchy; use it before writing complex extraction expressions.

## Link, filter and inspect databases

### elink: related records and citations

```shell
# PubMed papers related to a publication
efetch -db pubmed -id 31452104 -format docsum |
  elink -db pubmed -related |
  efetch -format docsum |
  xtract -pattern DocumentSummary -element Id Title

# Cross-database links: PubMed articles to genes
esearch -db pubmed -query "lycopene cyclase" |
  elink -target gene |
  efetch -format docsum -start 1 -stop 5 |
  xtract -pattern DocumentSummary -element Id Name Description

# Citation links: references (-cites) or citing papers (-cited)
efetch -db pubmed -id 31600197 -format docsum | elink -db pubmed -cites
efetch -db pubmed -id 31600197 -format docsum | elink -db pubmed -cited
```

- Options: `-target <database>` for cross-database links, `-related` for same-database neighbors, `-name <link-name>` to restrict links, and `-cmd <choice>` for alternate output (`uid`, `neighbor`, `score`, `acheck`, `ncheck`, `lcheck`, `llinks`, `llibs`, `prlinks`); `elink -help` lists the exact choices.
- `-cited` and `-cites` use the NIH Open Citation Collection; do not claim exhaustive citation coverage.
- Chain `elink` with `efilter`, `efetch` and `xtract` as shown in the official examples:

```shell
esearch -db pubmed -query "lycopene cyclase" |
  elink -related |
  elink -target protein |
  efilter -organism rodents -source refseq |
  efetch -format docsum |
  xtract -pattern DocumentSummary -element AccessionVersion Title
```

### efilter, einfo and epost

```shell
# Filter linked records
esearch -db pubmed -query "lycopene cyclase" |
  elink -target protein |
  efilter -organism rodents -source refseq |
  efetch -format docsum

# Inspect a database
einfo -db pubmed
einfo -db pubmed -fields

# Put a small UID list on the history server for later steps
epost -db pubmed -id 31452104,31600197
```

- `efilter` applies organism, source and other Entrez filters to a pipeline message; the same shortcuts can be passed directly to `esearch`.
- `epost` emits an Entrez message carrying the history handle; pipe it into `efetch` or `elink` instead of repeating IDs.

## Sequences, genes, structures and other databases

```shell
# Nucleotide record by accession (FASTA)
efetch -db nuccore -id NM_000518.5 -format fasta

# Search nucleotide records and fetch a bounded range
esearch -db nuccore -query "NM_000518.5[ACCN]" |
  efetch -format fasta

# Protein sequence
efetch -db protein -id NP_000509.1 -format fasta

# Gene summaries
esearch -db gene -query "BRCA1[GENE] AND human[ORGN]" |
  efetch -format docsum -start 1 -stop 5 |
  xtract -pattern DocumentSummary -element Id Name Description Chromosome

# Taxonomy record
efetch -db taxonomy -id 9606 -format xml
```

- Use `[ACCN]` for accessions, `[GENE]` for gene symbols and `[ORGN]` for organism names.
- EDirect search examples: `esearch -db nuccore -query "MatK [GENE] AND NC_0:NC_999999999 [PACC]"`.
- Sequence translation and subsequence extraction:

```shell
efetch -db nuccore -id NM_000518.5 -format fasta |
  transmute -cds2prot -gcode 1 -all
```

- `transmute` options seen in official examples include `-cds2prot`, `-gcode`, `-all`, `-extract`, `-1-based`, `-loc <start..stop>`, `-every` and `-trim`; run `transmute -help` for the installed version.

## Pipelines for common tasks

### Batch abstracts for a list of PMIDs

```shell
efetch -db pubmed -id 31452104,31600197 -format abstract
```

For many IDs, write them one per line in the workspace and pass `-input <file>` to `efetch` or `epost`; keep the batch below NCBI limits and let EDirect batch the request.

### Latest reviews on a topic

```shell
esearch -db pubmed -query "machine learning[TIAB] AND diagnosis[TIAB] AND review[PT] AND 2024:2026[PDAT]" |
  efetch -format docsum -start 1 -stop 10 |
  xtract -pattern DocumentSummary -element Id PubDate Source Title Name
```

### Follow linked records across databases

```shell
esearch -db pubmed -query "lycopene cyclase" |
  elink -target protein |
  efilter -organism rodents -source refseq |
  efetch -format docsum -start 1 -stop 5 |
  xtract -pattern DocumentSummary -element AccessionVersion Title
```

### Request an external JSON endpoint with nquire

```shell
nquire -get "https://mygene.info/v3/gene/2652"
```

- `nquire -get <url>` fetches an HTTP URL and prints the response; `nquire -lst <ftp-url>` lists FTP directories. Prefer native EDirect commands (`esearch`/`efetch`/`elink`) when one exists.

### Local archives with rchive

`rchive` and the companion `archive-*` scripts build local Entrez archives for offline work. For normal online literature or sequence requests, use `esearch` / `efetch`; run `rchive -help` only when the user explicitly asks to build or query a local archive.

## Handling results

- Prefer structured output (`-format docsum`, `-format docsum -mode json`, or `-format xml`) and narrow with `xtract` before returning results.
- Keep full XML/JSON in workspace files when it is large; report the file path and a concise summary with key PMIDs/accessions.
- Use `esearch` `Count` to report how many records matched; do not confuse the returned subset (`efetch -start`/`-stop`) with the total count.
- If EDirect returns an error or no records, inspect stderr, verify the database name and query syntax with `einfo`, and retry once with a broader query rather than fabricating records.
- For current date-dependent queries ("recent", "last year"), compute actual dates from the current date instead of guessing.
