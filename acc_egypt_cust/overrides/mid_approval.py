import frappe

MID_APPROVED_STATE = "Pending For Audit"
MID_APPROVED_BY_FIELD = "custom_mid_approved_by"


def track_mid_approval(doc, method=None):
    """Record who moved the document to 'Pending For Audit', and clear it when the
    document goes back to an earlier state. The workflow's 'Revert Approval' transition
    is limited to this user. Hooked on Journal Entry, Payment Entry and Purchase Invoice."""
    if doc.is_new() or not doc.meta.has_field(MID_APPROVED_BY_FIELD):
        return
    workflow = doc.meta.get_workflow()
    if not workflow:
        return

    field = frappe.get_cached_value("Workflow", workflow, "workflow_state_field")
    before = doc.get_doc_before_save()
    old_state, new_state = before and before.get(field), doc.get(field)
    if old_state == new_state:
        return

    if new_state == MID_APPROVED_STATE:
        doc.set(MID_APPROVED_BY_FIELD, frappe.session.user)
    elif doc.docstatus == 0:
        doc.set(MID_APPROVED_BY_FIELD, None)
