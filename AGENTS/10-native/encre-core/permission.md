# `native/crates/encre-core/src/permission.rs`

| Field | Value |
|---|---|
| Size | 3269 lines |
| Source | [permission.rs](../../../native/crates/encre-core/src/permission.rs) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `PermissionDecision` | `pub enum PermissionDecision` |
| `behavior_str` | `pub fn behavior_str(&self) -> &'static str` |
| `PolicyValue` | `pub enum PolicyValue` |
| `PolicySource` | `pub enum PolicySource` |
| `LearnedPolicy` | `pub struct LearnedPolicy` |
| `PolicyState` | `pub struct PolicyState` |
| `tool_capabilities` | `pub fn tool_capabilities(name: &str) -> &'static [&'static str]` |
| `ToolDanger` | `pub enum ToolDanger` |
| `tool_danger_level` | `pub fn tool_danger_level(name: &str) -> ToolDanger` |
| `matches_immune_path` | `pub fn matches_immune_path(raw_path: &str) -> Option<String>` |
| `permission_check_immune` | `pub fn permission_check_immune(tool_name: &str, args: &str) -> Option<String>` |
| `permission_check_immune_path` | `pub fn permission_check_immune_path(path: &str) -> Option<String>` |
| `StaticVerdict` | `pub struct StaticVerdict { tier: &'static str, confidence: f64, reason: String }` |
| `permission_static_verdict` | `pub fn permission_static_verdict(tool_name: &str, args: &str) -> StaticVerdict` — model-free pre-filter for auto approval (`safe`/`low`/`medium`/`high`/`critical`/`block`/`unknown`) |
| `permission_register_protected_path` | `pub fn permission_register_protected_path(path: &str) -> bool` — extend the immune floor with an absolute control-surface path (config/rules/hooks/prompts/plugins) |
| `permission_clear_protected_paths` | `pub fn permission_clear_protected_paths() -> usize` |
| `permission_clamp_mode` | `pub fn permission_clamp_mode(parent: &str, requested: &str) -> String` — child agent privilege ⊆ parent (`bypass` > `auto` > `custom`/`default`) |
| `is_write_tool` | `pub fn is_write_tool(tool_name: &str) -> bool` |
| `split_shell_command` | `pub fn split_shell_command(command: &str) -> Vec<String>` |
| `permission_set_policies` | `pub fn permission_set_policies(mut state: PolicyState)` |
| `permission_get_policies` | `pub fn permission_get_policies() -> PolicyState` |
| `permission_set_learned_policies` | `pub fn permission_set_learned_policies(entries: Vec<LearnedPolicy>)` |
| `permission_get_learned_policies` | `pub fn permission_get_learned_policies() -> Vec<LearnedPolicy>` |
| `permission_record_decision` | `pub fn permission_record_decision(tool_name: &str, policy: &str)` |
| `permission_set_mode` | `pub fn permission_set_mode(mode: &str)` |
| `permission_set_dangerous_patterns` | `pub fn permission_set_dangerous_patterns(text: &str)` |
| `permission_set_tool_danger_levels` | `pub fn permission_set_tool_danger_levels(levels: HashMap<String, String>)` |
| `permission_check_dangerous` | `pub fn permission_check_dangerous(tool_name: &str, args: &str) -> Option<String>` |
| `permission_dangerous_verdict` | `pub fn permission_dangerous_verdict(` |
| `permission_dangerous_matches` | `pub fn permission_dangerous_matches(` |
| `permission_capability_policy` | `pub fn permission_capability_policy(capability: &str) -> String` |
| `permission_add_plugin_policy` | `pub fn permission_add_plugin_policy(plugin: &str, rules: &str) -> usize` |
| `permission_remove_plugin_policies` | `pub fn permission_remove_plugin_policies(plugin: &str) -> usize` |
| `permission_plugin_vote` | `pub fn permission_plugin_vote(tool_name: &str) -> Option<bool>` |
| `permission_get_plugin_policies` | `pub fn permission_get_plugin_policies() -> String` |
| `permission_set_plugin_resources` | `pub fn permission_set_plugin_resources(plugin: &str, resources_json: &str) -> usize` |
| `permission_remove_plugin_resources` | `pub fn permission_remove_plugin_resources(plugin: &str) -> bool` |
| `permission_check_plugin_resource` | `pub fn permission_check_plugin_resource(plugin: &str, kind: &str, target: &str) -> String` |
| `permission_get_plugin_resources` | `pub fn permission_get_plugin_resources() -> String` |
| `permission_register_plugin_tool` | `pub fn permission_register_plugin_tool(tool: &str, plugin: &str) -> bool` |
| `permission_set_plugin_tools_active` | `pub fn permission_set_plugin_tools_active(plugin: &str, active: bool) -> usize` |
| `permission_plugin_tool_owner` | `pub fn permission_plugin_tool_owner(tool: &str) -> String` |
| `permission_set_plugin_ui` | `pub fn permission_set_plugin_ui(plugin: &str, payload: &str, trusted: bool) -> bool` |
| `permission_remove_plugin_ui` | `pub fn permission_remove_plugin_ui(plugin: &str) -> bool` |
| `permission_check_plugin_ui` | `pub fn permission_check_plugin_ui(plugin: &str, face: &str, kind: &str) -> bool` |
| `permission_check` | `pub fn permission_check(tool_name: &str, args: &str) -> PermissionDecision` |
| `permission_check_mode` | `pub fn permission_check_mode(tool_name: &str, args: &str, mode: &str, overrides: Option<&PolicyOverrides>) -> PermissionDecision` |
| `PermissionRule` | `pub struct PermissionRule { tool, pattern, effect }` — one `permissions.rules` entry; fnmatch tool, `"<tool>(<primary_arg>)"` pattern, `allow`/`ask`/`deny` effect |
| `RuleState` | `pub struct RuleState { rules, default_effect }` — ordered rule list plus the no-match effect (`ask` defers) |
| `PolicyOverrides` | `pub struct PolicyOverrides { tools, capabilities, rules, default_effect }` — per-call session policy context; `None` on a check keeps the process-wide tables |
| `permission_set_rules` | `pub fn permission_set_rules(json: &str) -> usize` — install the process-wide rule table; unknown effects degrade to `ask` |
| `permission_get_rules` | `pub fn permission_get_rules() -> String` |
| `evaluate_rules` | `fn evaluate_rules(tool_name: &str, args: &str, overrides: Option<&PolicyOverrides>) -> Option<PermissionDecision>` |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `from_str` | `fn from_str(value: &str) -> Self` |
| `precedence` | `fn precedence() -> &'static [PolicySource]` |
| `resolve_tool` | `fn resolve_tool(&self, key: &str, session_only: bool) -> Option<PolicyValue>` |
| `resolve_capability` | `fn resolve_capability(&self, key: &str, session_only: bool) -> Option<PolicyValue>` |
| `resolve_policy` | `fn resolve_policy(` |
| `is_edit_family` | `fn is_edit_family(name: &str) -> bool` |
| `resolve_tool_danger` | `fn resolve_tool_danger(name: &str, dynamic: &HashMap<String, ToolDanger>) -> ToolDanger` |
| `IMMUNE_PATH_FRAGMENTS` | `const IMMUNE_PATH_FRAGMENTS: &[&str] = &[` |
| `IMMUNE_PATH_BASENAMES` | `const IMMUNE_PATH_BASENAMES: &[&str] = &[` |
| `WRITE_TOOLS` | `const WRITE_TOOLS: &[&str] = &[` |
| `home_dir` | `fn home_dir() -> Option<String>` |
| `normalize_path_for_immune` | `fn normalize_path_for_immune(raw: &str) -> String` |
| `ImmuneRegexes` | `struct ImmuneRegexes` |
| `immune_regexes` | `fn immune_regexes() -> &'static ImmuneRegexes` |
| `RE` | `static RE: OnceLock<ImmuneRegexes> = OnceLock::new();` |
| `extract_immune_candidate_paths` | `fn extract_immune_candidate_paths(args: &str) -> Vec<String>` |
| `check_immune_args` | `fn check_immune_args(args: &str) -> Option<String>` |
| `flush_subcommand` | `fn flush_subcommand(parts: &mut Vec<String>, current: &mut String)` |
| `extract_bash_command` | `fn extract_bash_command(args: &str) -> Option<String>` |
| `extract_bash_terminal` | `fn extract_bash_terminal(args: &str) -> Option<String>` |
| `extract_generic_command` | `fn extract_generic_command(args: &str) -> Option<String>` |
| `normalize_command_text` | `fn normalize_command_text(raw: &str) -> String` |
| `DangerousRule` | `struct DangerousRule` |
| `DANGER_DEFAULT_SEVERITY` | `const DANGER_DEFAULT_SEVERITY: &str = "high";` |
| `DangerousTable` | `struct DangerousTable` |
| `load_from_file` | `fn load_from_file(path: &Path) -> Self` |
| `load_from_text` | `fn load_from_text(text: &str) -> Self` |
| `find` | `fn find(&self, command: &str, tags: &[&str]) -> Option<&DangerousRule>` |
| `findall` | `fn findall<'a>(&'a self, command: &str, tags: &[&str]) -> Vec<&'a DangerousRule>` |
| `shell_family_tags` | `fn shell_family_tags(terminal: &str) -> &'static [&'static str]` |
| `danger_tags` | `fn danger_tags(args: &str) -> Vec<&'static str>` |
| `current_platform_tag` | `fn current_platform_tag() -> &'static str` |
| `ManagerInner` | `struct ManagerInner` |
| `PluginUiPermissions` | `struct PluginUiPermissions` |
| `ToolOwnership` | `struct ToolOwnership` |
| `MANAGER` | `static MANAGER: OnceLock<RwLock<ManagerInner>> = OnceLock::new();` |
| `manager` | `fn manager() -> &'static RwLock<ManagerInner>` |
| `find_dangerous_file` | `fn find_dangerous_file() -> Option<std::path::PathBuf>` |
| `sanitize_learned` | `fn sanitize_learned(entries: Vec<LearnedPolicy>) -> Vec<LearnedPolicy>` |
| `SystemInfoGrant` | `enum SystemInfoGrant` |
| `PluginResources` | `struct PluginResources` |
| `CLIPBOARD_READ` | `const CLIPBOARD_READ: u8 = 1;` |
| `CLIPBOARD_WRITE` | `const CLIPBOARD_WRITE: u8 = 2;` |
| `parse_clipboard` | `fn parse_clipboard(raw: Option<&str>) -> u8` |
| `is_secret_env_name` | `fn is_secret_env_name(name: &str) -> bool` |
| `SECRET_FRAGMENTS` | `const SECRET_FRAGMENTS: [&str; 9] = [` |
| `name_allowed` | `fn name_allowed(patterns: &[String], name: &str) -> bool` |
| `parse_listen_endpoint` | `fn parse_listen_endpoint(raw: &str) -> (String, String)` |
| `listen_allowed` | `fn listen_allowed(patterns: &[String], host: &str, port: &str) -> bool` |
| `program_allowed` | `fn program_allowed(patterns: &[String], target: &str) -> bool` |
| `normalize_resource_path` | `fn normalize_resource_path(raw: &str) -> String` |
| `glob_match` | `fn glob_match(pattern: &str, target: &str) -> bool` |
| `rec` | `fn rec(p: &[char], mut pi: usize, t: &[char], mut ti: usize) -> bool` |
| `extract_host` | `fn extract_host(target: &str) -> String` |
| `host_allowed` | `fn host_allowed(patterns: &[String], host: &str) -> bool` |
| `match_dangerous` | `fn match_dangerous(g: &ManagerInner, tool_name: &str, args: &str) -> Option<String>` |
| `match_dangerous_rule` | `fn match_dangerous_rule(g: &ManagerInner, tool_name: &str, args: &str) -> Option<DangerousRule>` |
| `normalize_scope` | `fn normalize_scope(raw: &str) -> String` |
| `extract_input_paths` | `fn extract_input_paths(args: &str) -> Vec<String>` |
| `match_learned` | `fn match_learned(g: &ManagerInner, tool_name: &str, args: &str) -> Option<PermissionDecision>` |
| `strictest` | `fn strictest(` |
| `default_rule_wildcard` | `fn default_rule_wildcard() -> String` |
| `default_rule_effect` | `fn default_rule_effect() -> String` |
| `rule_state` | `fn rule_state() -> &'static RwLock<RuleState>` |
| `rule_state_read` | `fn rule_state_read() -> RwLockReadGuard<'static, RuleState>` |
| `rule_state_write` | `fn rule_state_write() -> RwLockWriteGuard<'static, RuleState>` |
| `has_rule_wildcard` | `fn has_rule_wildcard(text: &str) -> bool` |
| `fnmatch_match` | `fn fnmatch_match(pattern: &str, target: &str) -> bool` — `*` crosses `/` (differs from `glob_match`, which is path-scoped) |
| `RULE_PRIMARY_ARG_KEYS` | `const RULE_PRIMARY_ARG_KEYS: &[&str] = &["command", "path", "file_path", "url", "query", "code", "pattern", "text", "name"]` |
| `extract_primary_arg` | `fn extract_primary_arg(args: &str) -> String` |
| `rule_decision` | `fn rule_decision(rule: &PermissionRule) -> PermissionDecision` |
| `evaluate_rule_list` | `fn evaluate_rule_list(tool_name, args, rules, default_effect) -> Option<PermissionDecision>` |
| `resolve_override` | `fn resolve_override(map: &HashMap<String, PolicyValue>, key: &str) -> Option<PolicyValue>` |
| `ALWAYS_ALLOW` | `const ALWAYS_ALLOW: &[&str] = &[` |
| `decision_from_policy` | `fn decision_from_policy(p: &PolicyValue, tool_name: &str) -> PermissionDecision` |
| `test_capabilities` | `fn test_capabilities()` |
| `test_default_allows` | `fn test_default_allows()` |
| `test_deny_short_circuits` | `fn test_deny_short_circuits()` |
| `test_universal_section_applies_on_every_host` | `fn test_universal_section_applies_on_every_host()` |
| `test_macos_still_inherits_linux_section` | `fn test_macos_still_inherits_linux_section()` |
| `test_directives_attach_severity_and_category` | `fn test_directives_attach_severity_and_category()` |
| `test_metadata_absent_keeps_historical_behaviour` | `fn test_metadata_absent_keeps_historical_behaviour()` |
| `DANGER_TABLE_LOCK` | `static DANGER_TABLE_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());` |
| `lock_danger_table` | `fn lock_danger_table() -> std::sync::MutexGuard<'static, ()>` |
| `test_verdict_reports_metadata_end_to_end` | `fn test_verdict_reports_metadata_end_to_end()` |
| `test_pipe_to_shell_is_matched_despite_subcommand_splitting` | `fn test_pipe_to_shell_is_matched_despite_subcommand_splitting()` |
| `test_matches_can_span_sections_for_inspection` | `fn test_matches_can_span_sections_for_inspection()` |
| `test_shell_family_tag_mapping` | `fn test_shell_family_tag_mapping()` |
| `test_danger_tags_widen_for_the_requested_shell` | `fn test_danger_tags_widen_for_the_requested_shell()` |
| `test_posix_rm_rf_is_caught_on_a_non_posix_host` | `fn test_posix_rm_rf_is_caught_on_a_non_posix_host()` |

## Behavior notes

- `normalize_command_text` removes benign output-discard redirects to
  `/dev/null`, `/dev/stdout`, and `/dev/stderr` before dangerous-pattern
  matching; redirects to real devices and system paths still match the table.
- `extract_immune_candidate_paths` inspects parsed mutation targets
  (write/append redirects, `mv`/`cp` destinations, `rm`/`rmdir`, and `sed -i`).
  It does not treat arbitrary read-command arguments as writes.
- `matches_immune_path` treats an exact `.git` directory path as immune while
  read-only tools such as `file_read` remain outside the write-tool floor.
