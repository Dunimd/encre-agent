# `harness/encre/capabilities/document_manager.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.capabilities` |
| Size | 572 lines |
| Tag | — |
| `__all__` | — |
| Source | [document_manager.py](../../../harness/encre/capabilities/document_manager.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `LibraryNode` | class | `class LibraryNode` | One node of the knowledge-library tree. | PUBLIC |
| `crawl_url_to_text` | function | `def crawl_url_to_text(name: str, url: str) -> str` | Fetch a web page and crawl up to ``_MAX_CRAWL_PAGES`` same-domain links. | PUBLIC |
| `EncreLibraryManager` | class | `class EncreLibraryManager` | Manage the knowledge-library tree: CRUD, persistence and retrieval. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_LIBRARY_CONTENT_TYPES`, `_MAX_CRAWL_PAGES`, `_HTML_SCRIPT_RE`, `_HTML_STYLE_RE`, `_HTML_NAV_RE`, `_HTML_FOOTER_RE`, `_HTML_TAG_RE`, `_HTML_WS_RE`, `_HTML_HREF_RE`, `_strip_html`, `_extract_same_domain_links`

## Module constants

| Name | Value |
|---|---|
| `LIBRARY_NODE_TYPES` | `('space', 'folder', 'doc', 'sheet', 'clip', 'md', 'attachment')` |
| `_LIBRARY_CONTENT_TYPES` | `('doc', 'sheet', 'clip', 'md', 'attachment')` |
| `_MAX_CRAWL_PAGES` | `30` |
| `_HTML_SCRIPT_RE` | `re.compile('<script[^>]*>.*?</script>', re.DOTALL \| re.IGNORECASE)` |
| `_HTML_STYLE_RE` | `re.compile('<style[^>]*>.*?</style>', re.DOTALL \| re.IGNORECASE)` |
| `_HTML_NAV_RE` | `re.compile('<nav[^>]*>.*?</nav>', re.DOTALL \| re.IGNORECASE)` |
| `_HTML_FOOTER_RE` | `re.compile('<footer[^>]*>.*?</footer>', re.DOTALL \| re.IGNORECASE)` |
| `_HTML_TAG_RE` | `re.compile('<[^>]+>')` |
| `_HTML_WS_RE` | `re.compile('\\s+')` |
| `_HTML_HREF_RE` | `re.compile('href=["\\\']([^"\\\']+)["\\\']', re.IGNORECASE)` |

## Classes

### `LibraryNode`

Visibility: **PUBLIC** · One node of the knowledge-library tree.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(id: str='', parent_id: str='', type: str='folder', name: str='', order: int=0, created_at: float=0.0, status: str='ready', original_url: str='', original_path: str='', content_path: str='', file_type: str='', size: int=0, updated_at: float=0.0, favorite: bool=False, deleted_at: float=0.0) -> None` |  | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialise the node to the manifest payload (leaf fields included). | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> LibraryNode` | Reconstruct a :class:`LibraryNode` from manifest JSON. | PUBLIC |

### `EncreLibraryManager`

Visibility: **PUBLIC** · Manage the knowledge-library tree: CRUD, persistence and retrieval.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(data_dir: str) -> None` | Initialise storage paths and load the persisted tree manifest. | PUBLIC |
| `_ensure_dirs` | `def _ensure_dirs() -> None` | Create the ``files/`` storage directory if it does not exist. | INTERNAL |
| `_load` | `def _load() -> None` | Load the library manifest, migrating a legacy flat index once. | INTERNAL |
| `_migrate_legacy_index` | `def _migrate_legacy_index() -> None` | Fold a pre-tree flat ``index.json`` into the tree, zero-cost. | INTERNAL |
| `_save` | `def _save() -> None` | Persist the tree manifest to ``library.json``. | INTERNAL |
| `_children_of` | `def _children_of(parent_id: str, include_deleted: bool=False) -> list[LibraryNode]` | Return the children of ``parent_id`` ordered by their ``order``. | INTERNAL |
| `_subtree` | `def _subtree(node_id: str) -> list[LibraryNode]` | Return ``node_id`` and every descendant, regardless of trash state. | INTERNAL |
| `_next_order` | `def _next_order(parent_id: str) -> int` | Return the next sibling order value under ``parent_id``. | INTERNAL |
| `_is_descendant` | `def _is_descendant(node_id: str, maybe_ancestor_id: str) -> bool` | Whether ``node_id`` sits inside the subtree of ``maybe_ancestor_id``. | INTERNAL |
| `_require_parent` | `def _require_parent(parent_id: str) -> None` | Validate that ``parent_id`` is root or an existing space/folder. | INTERNAL |
| `nodes` | `def nodes() -> list[dict[str, Any]]` | Return every tree node, including recycle-bin entries, as dicts. | PUBLIC |
| `get` | `def get(node_id: str) -> dict[str, Any] \| None` | Return one node's dict, or ``None`` when unknown. | PUBLIC |
| `create_node` | `def create_node(parent_id: str, node_type: str, name: str) -> dict[str, Any]` | Create a structural node or a self-contained content leaf. | PUBLIC |
| `add_file` | `def add_file(parent_id: str, name: str, file_path: str) -> dict[str, Any]` | Import a local file as a ``md`` or ``attachment`` leaf. | PUBLIC |
| `add_clip_pending` | `def add_clip_pending(parent_id: str, name: str, url: str) -> dict[str, Any]` | Register a web-clip leaf with ``status="loading"`` for async crawl. | PUBLIC |
| `finish_clip` | `def finish_clip(node_id: str, text: str) -> dict[str, Any] \| None` | Finalise a pending web clip once crawling completes. | PUBLIC |
| `move` | `def move(node_id: str, new_parent_id: str, index: int) -> dict[str, Any]` | Move a node (with its subtree) under ``new_parent_id`` at ``index``. | PUBLIC |
| `rename` | `def rename(node_id: str, name: str) -> dict[str, Any]` | Rename a tree node. | PUBLIC |
| `delete` | `def delete(node_id: str) -> bool` | Move a node and its subtree into the recycle bin (soft delete). | PUBLIC |
| `restore` | `def restore(node_id: str) -> dict[str, Any] \| None` | Restore a recycled node (and its subtree) back into the tree. | PUBLIC |
| `_hard_delete` | `def _hard_delete(node_id: str) -> bool` | Permanently remove a node, its subtree and their body files. | INTERNAL |
| `purge` | `def purge(node_id: str) -> bool` | Permanently delete a recycled node and its subtree. | PUBLIC |
| `empty_trash` | `def empty_trash() -> int` | Permanently delete every recycled node; returns the removed count. | PUBLIC |
| `set_favorite` | `def set_favorite(node_id: str, favorite: bool) -> dict[str, Any] \| None` | Mark or unmark an active library node as a favorite. | PUBLIC |
| `read_content` | `def read_content(node_id: str) -> str` | Read a leaf node's body text from its stored file. | PUBLIC |
| `write_content` | `def write_content(node_id: str, content: str) -> dict[str, Any]` | Overwrite a leaf node's body file and refresh its size. | PUBLIC |
| `build_context` | `def build_context() -> str` | Render all leaves (depth-first, tree order) into a context string. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `crawl_url_to_text` | `def crawl_url_to_text(name: str, url: str) -> str` | Fetch a web page and crawl up to ``_MAX_CRAWL_PAGES`` same-domain links. | PUBLIC |
