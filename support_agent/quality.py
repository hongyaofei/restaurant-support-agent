"""List the records that cannot be fully relied on, and why."""

from support_agent.data import Dataset, Note, ToolResult, record_notes


def list_issues(dataset: Dataset) -> ToolResult:
    found = [note for record in dataset.records for note in record_notes(record)]
    flagged = [note.params for note in found if note.kind == "flagged_record"]
    merged = [note.params for note in found if note.kind == "merged"]
    # The model gets two counts only: code appends the listing to the reply.
    return ToolResult(
        {"flagged_records": len(flagged), "merged_orders": len(merged)},
        [Note("issue_listing", {"count": len(flagged), "flagged": flagged, "merged": merged})],
    )
