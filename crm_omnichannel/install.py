"""Install / uninstall lifecycle for crm_omnichannel.

Frappe's uninstall automatically removes records whose ``module`` field matches
this app's module ("Omnichannel") — that covers every DocType this app owns and
its module-tagged fixtures.  Roles have no ``module`` link, so they are swept
explicitly here to avoid orphan residue (a lesson carried over from the other apps).
"""

import frappe

_APP_ROLES = ("Omnichannel Agent", "Omnichannel Supervisor", "Omnichannel Admin")


def after_install():
	seed_channel_types()


def seed_channel_types():
	"""Register the built-in channel types declared in the ``omnichannel_adapters`` hook.

	Idempotent — safe to re-run on every install/migrate.
	"""
	adapters = frappe.get_hooks("omnichannel_adapters") or {}
	# get_hooks merges across apps into dict-of-lists; take the last writer per key.
	flat = {k: (v[-1] if isinstance(v, (list, tuple)) else v) for k, v in adapters.items()}

	for type_name, adapter_path in flat.items():
		if frappe.db.exists("Omnichannel Channel Type", type_name):
			frappe.db.set_value(
				"Omnichannel Channel Type", type_name, "adapter_path", adapter_path,
				update_modified=False,
			)
			continue
		frappe.get_doc({
			"doctype": "Omnichannel Channel Type",
			"type_name": type_name,
			"adapter_path": adapter_path,
			"enabled": 1,
		}).insert(ignore_permissions=True)
	frappe.db.commit()


def before_uninstall():
	for role in _APP_ROLES:
		if frappe.db.exists("Role", role):
			try:
				# force=True also clears the associated Has Role assignments.
				frappe.delete_doc("Role", role, force=True, ignore_permissions=True)
			except Exception:
				frappe.log_error(title=f"crm_omnichannel uninstall: failed to delete Role {role}")
	frappe.db.commit()
