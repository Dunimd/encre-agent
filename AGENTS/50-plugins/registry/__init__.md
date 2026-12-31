# `ea-cwh/ea_cwh/__init__.py`

**Purpose** — ea-cwh — the Encre Agent plugin market central index.

| Field | Value |
|---|---|
| Package | `ea-cwh.ea_cwh` |
| Size | 332 lines |
| Tag | — |
| `__all__` | — |
| Source | [__init__.py](../../../ea-cwh/ea_cwh/__init__.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `catalog_path` | function | `def catalog_path() -> Path` | Absolute path of the bundled ``catalog.json``. | PUBLIC |
| `load_raw` | function | `def load_raw() -> dict[str, Any]` | Parse and return the whole catalog document. | PUBLIC |
| `catalog` | function | `def catalog() -> dict[str, Any]` | Return the validated catalog document. | PUBLIC |
| `plugins` | function | `def plugins(*, include_yanked: bool=False) -> list[dict[str, Any]]` | Return catalog entries, yanked ones dropped unless requested. | PUBLIC |
| `get` | function | `def get(name: str) -> dict[str, Any] \| None` | Look one entry up by plugin manifest name (None when absent). | PUBLIC |
| `by_pypi_package` | function | `def by_pypi_package(pypi_package: str) -> dict[str, Any] \| None` | Look one entry up by its PyPI distribution name. | PUBLIC |
| `index_version` | function | `def index_version() -> str` | Version of this ea-cwh distribution (the index build stamp). | PUBLIC |
| `validate_catalog` | function | `def validate_catalog(doc: Any) -> list[str]` | Check a catalog document against the entry schema. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `SCHEMA_VERSION` | `1` |
| `RESERVED_PREFIXES` | `('ea-plugin-', 'ea-connector-', 'ea-tool-', 'ea-skill-')` |
| `_SHA256_RE` | `re.compile('^[0-9a-f]{64}$')` |
| `_VERSION_RE` | `re.compile('^\\d+[!+.a-zA-Z0-9]*$')` |
| `_README_MAX_BYTES` | `256 * 1024` |
| `_CATALOG_FILE` | `Path(__file__).resolve().parent / 'catalog.json'` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `catalog_path` | `def catalog_path() -> Path` | Absolute path of the bundled ``catalog.json``. | PUBLIC |
| `load_raw` | `def load_raw() -> dict[str, Any]` | Parse and return the whole catalog document. | PUBLIC |
| `catalog` | `def catalog() -> dict[str, Any]` | Return the validated catalog document. | PUBLIC |
| `plugins` | `def plugins(*, include_yanked: bool=False) -> list[dict[str, Any]]` | Return catalog entries, yanked ones dropped unless requested. | PUBLIC |
| `get` | `def get(name: str) -> dict[str, Any] \| None` | Look one entry up by plugin manifest name (None when absent). | PUBLIC |
| `by_pypi_package` | `def by_pypi_package(pypi_package: str) -> dict[str, Any] \| None` | Look one entry up by its PyPI distribution name. | PUBLIC |
| `index_version` | `def index_version() -> str` | Version of this ea-cwh distribution (the index build stamp). | PUBLIC |
| `validate_catalog` | `def validate_catalog(doc: Any) -> list[str]` | Check a catalog document against the entry schema. | PUBLIC |
