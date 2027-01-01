# PubMed EDirect

Searches, links, retrieves and extracts records from PubMed/PMC and other NCBI Entrez databases using the official NCBI **EDirect** command-line toolkit.

## What it does

Registers the `pubmed-edirect` skill for `esearch`, `efetch`, `elink`, `efilter`, `einfo`, `esummary`, `epost`, `xtract`, `transmute`, `rchive` and `nquire`. The skill covers biomedical literature search, abstracts and XML, cross-database links and citation lookup, FASTA/GenBank sequence retrieval, and field extraction with `xtract`.

## Installation and authentication

The host manages EDirect installation and credentials:

- When any EDirect command is missing, activation runs the official NCBI installer from `https://ftp.ncbi.nlm.nih.gov/entrez/entrezdirect/` into `~/edirect`. On Windows it uses Git Bash and creates per-user `.cmd` launchers in `%LOCALAPPDATA%\Programs\edirect\bin` with a small `curl` shim (filters unsupported HTTP/2 flags, forces IPv4 and `--ssl-no-revoke`) so EDirect works with Git for Windows' Schannel curl; on Linux/macOS it links commands into `~/.local/bin`.
- Configure the **NCBI API key** in the plugin's configuration card. It is stored as an encrypted auth field and injected as `NCBI_API_KEY` (official E-utilities allow 10 requests/second with a key, 3/second without). Get a key from NCBI Account Settings.
- No `apply`, `status` probe or `logout` steps are needed: EDirect has no login command or credential store and reads `NCBI_API_KEY` from the environment.

## Requirements

- Unix shell tools (`bash`, Perl, `curl`, `awk`, `sed`, gzip/tar) — standard on Linux/macOS and provided by Git for Windows on Windows.
- Git for Windows (Git Bash) on Windows; EDirect is a Unix-shell toolkit and the official documentation supports Unix/macOS/Cygwin.
- No extra Encre installation step: the plugin is `system-default`, version `0.5.1`.

See the [official EDirect documentation](https://www.ncbi.nlm.nih.gov/books/NBK179288/) for the complete command reference.
