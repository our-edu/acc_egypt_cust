import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_field

DOCTYPES = ("Payment Entry", "Purchase Invoice")
ACTION = "Revert Approval"
FROM_STATE = "Pending For Audit"
TO_STATE = "Pending"
ROLE = "Accounts Mid"
FIELD = "custom_mid_approved_by"
CONDITION = f"doc.{FIELD} == frappe.session.user"


def execute():
    """Same as add_je_mid_revert_approval_transition, for Payment Entry and Purchase
    Invoice: let the Accounts Mid user who approved the document send it back from
    'Pending For Audit' to 'Pending'. Add the transition only to an active workflow that
    has both states.

    Fixtures sync after post_model_sync patches, so create the custom field and the
    workflow action here as well; the fixture sync then finds them in place."""
    if not frappe.db.exists("Role", ROLE):
        return
    for doctype in DOCTYPES:
        add_revert_transition(doctype)


def add_revert_transition(doctype):
    workflow = frappe.db.get_value("Workflow", {"document_type": doctype, "is_active": 1}, "name")
    if not workflow:
        return

    wf = frappe.get_doc("Workflow", workflow)
    if not {FROM_STATE, TO_STATE} <= {s.state for s in wf.states}:
        return

    create_custom_field(
        doctype,
        {
            "fieldname": FIELD,
            "label": "Mid Approved By",
            "fieldtype": "Link",
            "options": "User",
            "insert_after": "posting_date",
            "read_only": 1,
            "no_copy": 1,
            "depends_on": f"eval:doc.{FIELD}",
            "description": "User who moved this document to Pending For Audit. Only this user can revert the approval.",
            "module": "Acc Egypt Cust",
        },
    )

    if not frappe.db.exists("Workflow Action Master", ACTION):
        frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": ACTION}).insert(
            ignore_permissions=True
        )

    backfill_mid_approver(doctype, wf.workflow_state_field)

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


def backfill_mid_approver(doctype, state_field):
    """Documents already in 'Pending For Audit': take the user from the latest workflow
    comment that moved them there."""
    frappe.db.sql(
        f"""
        update `tab{doctype}` d
        set d.`{FIELD}` = (
            select c.owner from `tabComment` c
            where c.reference_doctype = %(doctype)s and c.reference_name = d.name
                and c.comment_type = 'Workflow' and c.content = %(state)s
            order by c.creation desc limit 1
        )
        where d.docstatus = 0 and d.`{state_field}` = %(state)s and ifnull(d.`{FIELD}`, '') = ''
        """,
        {"doctype": doctype, "state": FROM_STATE},
    )
