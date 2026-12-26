"""Memory and evolution SDK facade."""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    'ARCHIVE_DECAY_THRESHOLD': 'encre.memdir.layers',
    'AgentConfig': 'encre.config',
    'BRANCH_SUFFIX_RE': 'encre.memdir.system',
    'COMMITMENT_DEADLINE_KEY': 'encre.memdir._memdir_models',
    'COMMITMENT_MAX_REMINDS_DEFAULT': 'encre.memdir._memdir_models',
    'COMMITMENT_MAX_REMINDS_KEY': 'encre.memdir._memdir_models',
    'COMMITMENT_REMIND_BEFORE_DEFAULT': 'encre.memdir._memdir_models',
    'COMMITMENT_REMIND_BEFORE_KEY': 'encre.memdir._memdir_models',
    'COMMITMENT_REMIND_REPEAT_DEFAULT': 'encre.memdir._memdir_models',
    'COMMITMENT_REMIND_REPEAT_KEY': 'encre.memdir._memdir_models',
    'COMMITMENT_STAGE_KEY': 'encre.memdir._memdir_models',
    'COMMITMENT_STATUS_ACTIVE': 'encre.memdir._memdir_models',
    'COMMITMENT_STATUS_DONE': 'encre.memdir._memdir_models',
    'COMMITMENT_STATUS_EXPIRED': 'encre.memdir._memdir_models',
    'COMMITMENT_STATUS_KEY': 'encre.memdir._memdir_models',
    'DECAY_HALF_LIFE_SECONDS': 'encre.memdir.layers',
    'DECAY_HALF_LIVES': 'encre.memdir.layers',
    'DEFAULT_RELATION_WEIGHTS': 'encre.memdir.recall',
    'DURABLE_MEMORY_TYPES': 'encre.memdir.layers',
    'DecayState': 'encre.memdir.layers',
    'ENTRYPOINT_NAME': 'encre.memdir.system',
    'EmbeddingBackend': 'encre.memdir.recall',
    'EncreConfig': 'encre.config',
    'EncreMemorySystem': 'encre.memdir.system',
    'EntrypointResult': 'encre.memdir.system',
    'Experience': 'encre.memdir.judgment',
    'FRONTMATTER_MAX_LINES': 'encre.memdir.system',
    'LinkRelation': 'encre.memdir.layers',
    'MAX_ENTRYPOINT_BYTES': 'encre.memdir.system',
    'MAX_ENTRYPOINT_LINES': 'encre.memdir.system',
    'MAX_MEMORY_FILES': 'encre.memdir.system',
    'MAX_MEMORY_FILE_CHARS': 'encre.memdir.system',
    'MemoryCandidate': 'encre.memdir.judgment',
    'MemoryEntry': 'encre.memdir.layers',
    'MemoryHeader': 'encre.memdir.system',
    'MemoryLayerStore': 'encre.memdir.layers',
    'MemoryLink': 'encre.memdir.layers',
    'MemorySearchHit': 'encre.memdir.layers',
    'MemoryType': 'encre.memdir.layers',
    'ModelConfig': 'encre.config',
    'ProviderConfig': 'encre.config',
    'REPLAY_SIGNIFICANCE_LO': 'encre.memdir.judgment',
    'RecallEngine': 'encre.memdir.recall',
    'RecallHit': 'encre.memdir.recall',
    'SelfEvolutionEngine': 'encre.improve.evolution.engine',
    'SignificanceJudge': 'encre.memdir.judgment',
    'SubAgentConfig': 'encre.config',
    'bridge_gateway_hooks': 'encre.improve.evolution.engine',
    'build_profile_system': 'encre.pluginapi.memory',
    'cfg_get': 'encre.config',
    'data_root': 'encre.paths',
    'decay_half_life_seconds': 'encre.memdir.layers',
    'emit_gateway_hook': 'encre.improve.evolution.engine',
    'get_data_dir': 'encre.config',
    'get_env_value': 'encre.config',
    'get_logger': 'encre.memdir.system',
    'get_shared_evolution_engine': 'encre.improve.evolution.engine',
    'get_store': 'encre.memdir.system',
    'iter_due_commitments': 'encre.memdir._memdir_models',
    'lexicon_tokenize': ('encre.pluginapi.memory', 'lexicon_tokenize'),
    'load_entrypoint_raw': 'encre.memdir.system',
    'load_env_store': 'encre.config',
    'looks_like_correction': 'encre.memdir.judgment',
    'memory_age_days': 'encre.memdir.age',
    'memory_age_text': 'encre.memdir.system',
    'memory_freshness_text': 'encre.memdir.system',
    'model_pool_key': 'encre.config',
    'project_scope': 'encre.memdir.layers',
    'provider_pool_key': 'encre.config',
    'retention_reference': 'encre.memdir.layers',
    'save_env_value': 'encre.config',
    'set_data_root': 'encre.paths',
}
__all__ = sorted(_EXPORTS)


def lexicon_tokenize(text: str) -> list[str]:
    """Tokenize *text* with the harness memory lexicon tokenizer."""
    import importlib

    return importlib.import_module("encre.memdir.judgment")._lexicon_tokenize(text)


def build_profile_system(config):
    """Build the profile system for memory hooks (optional product bridge)."""
    import importlib

    return importlib.import_module("encre_agent.profile.system").build_profile_system(config)


install_facade(globals(), _EXPORTS, __all__)
