import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_field

ACTION = "Revert Approval"
FROM_STATE = "Pending For Audit"
TO_STATE = "Pending"
ROLE = "Accounts Mid"
FIELD = "custom_mid_approved_by"
CONDITION = f"doc.{FIELD} == frappe.session.user"


def execute():
    """Let the Accounts Mid user who approved a Journal Entry send it back from
    'Pending For Audit' to 'Pending'. The Journal Entry workflow is defined per site, not
    shipped as a fixture, so add the transition only where that workflow exists.

    Fixtures sync after post_model_sync patches, so create the custom field here as
    well; the fixture sync then finds it in place. This app ships no workflow fixtures,
    so the 'Revert Approval' action is created here only."""
    workflow = frappe.db.get_value("Workflow", {"document_type": "Journal Entry", "is_active": 1}, "name")
    if not workflow:
        return

    wf = frappe.get_doc("Workflow", workflow)
    states = {s.state for s in wf.states}
    if not {FROM_STATE, TO_STATE} <= states or not frappe.db.exists("Role", ROLE):
        return

    create_custom_field(
        "Journal Entry",
        {
            "fieldname": FIELD,
            "label": "Mid Approved By",
            "fieldtype": "Link",
            "options": "User",
            "insert_after": "posting_date",
            "read_only": 1,
            "no_copy": 1,
            "depends_on": f"eval:doc.{FIELD}",
            "description": "User who moved this entry to Pending For Audit. Only this user can revert the approval.",
            "module": "Acc Egypt Cust",
        },
    )

    if not frappe.db.exists("Workflow Action Master", ACTION):
        frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": ACTION}).insert(
            ignore_permissions=True
        )

    backfill_mid_approver(wf.workflow_state_field)

    if any(t.state == FROM_STATE and t.action == ACTION for t in wf.transitions):
        return

    wf.append(
        "transitions",
        {
            "state": FROM_STATE,
            "action": ACTION,
            "next_state": TO_STATE,
            "allowed": ROLE,
            "allow_self_approval": 1,
            "condition": CONDITION,
        },
    )
    wf.save(ignore_permissions=True)


def backfill_mid_approver(state_field):
    """Entries already in 'Pending For Audit': take the user from the latest workflow
    comment that moved them there."""
    frappe.db.sql(
        f"""
        update `tabJournal Entry` je
        set je.`{FIELD}` = (
            select c.owner from `tabComment` c
            where c.reference_doctype = 'Journal Entry' and c.reference_name = je.name
                and c.comment_type = 'Workflow' and c.content = %(state)s
            order by c.creation desc limit 1
        )
        where je.docstatus = 0 and je.`{state_field}` = %(state)s and ifnull(je.`{FIELD}`, '') = ''
        """,
        {"state": FROM_STATE},
    )
