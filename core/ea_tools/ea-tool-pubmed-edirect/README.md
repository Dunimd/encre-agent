# PubMed EDirect

Searches and retrieves NCBI literature and molecular data using EDirect.

## What it does

A skill that wraps NCBI **EDirect** (`esearch` / `efetch` / `elink`) to search and retrieve across publication, sequence, structure, gene, variation, and expression databases. It is the entry point for querying PubMed, dbSNP, GEO, and related NCBI databases from the agent.

> **Security advisory:** EDirect's install script is downloaded from the NCBI FTP and executed, and it modifies `PATH` and installs Perl modules. Review the script content before running it; installation is manual and must be approved by the operator.

## How to use

Trigger it when the user needs to search or retrieve from PubMed or another NCBI database. Review the install script first, install EDirect manually, then run the search/retrieve commands.

## Configuration

None required beyond the EDirect installation.

## Requirements

Bundled with Encre Agent; requires EDirect installed (with Perl and its modules), reviewed before execution.
