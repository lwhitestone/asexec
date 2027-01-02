# AsExec actions an agent may take in a practice register without asking. Sourced by the launchers.
# The people there are fictional. Team registers never use this list. Deleting promises or
# evidence, changing people and archiving still ask.
PRACTICE_TOOLS=(
    list_experiments list_people get_experiment get_promise get_screen get_signing_packet
    get_history get_activity export_audit
    create_experiment add_promise edit_promise comment
    request_signatures submit_signature submit_evidence verify_experiment record_run
)
CLAUDE_PRACTICE_TOOLS=$(printf 'mcp__asexec__%s,' "${PRACTICE_TOOLS[@]}")
CLAUDE_PRACTICE_TOOLS=${CLAUDE_PRACTICE_TOOLS%,}
