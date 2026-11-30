"""Seed a demo site with a Guatemalan hardware store chain (Grupo El Martillo).

Safe to run again: every step checks what already exists, and finished steps are skipped.
Runs only where site_config has "questflows_demo_seed": 1.

    bench --site <site> execute erpnext_es.demo.seed.run_now          # all steps, in this process
    bench --site <site> execute erpnext_es.demo.seed.run_now --kwargs '{"steps": ["crm"]}'
    frappe.call("erpnext_es.demo.seed.start")                         # from the browser, as Administrator
    frappe.call("erpnext_es.demo.seed.status")
"""

import random
import traceback
from datetime import date, timedelta

import frappe
from frappe.utils import add_days, add_months, flt, get_first_day, get_last_day, getdate, nowdate

from erpnext_es.demo import data as D

LOG_KEY = "qf_demo_seed_log"
DONE_PREFIX = "qf_demo_seed_done:"
HISTORY_DAYS = 120  # sales history length

STEPS = [
	"setup",
	"masters",
	"stock_and_sales",
	"buying",
	"manufacturing",
	"hr",
	"crm",
	"apps",
	# second part (extras.py): the rest of the Nov 27 walkthrough
	"pos_extras",
	"inventory_extras",
	"manufacturing_extras",
	"quality_extras",
	"sales_extras",
	"accounting_extras",
	"crm_extras",
	"projects",
	"hr_extras",
	"vista",
	"finish",
]


# --------------------------------------------------------------------------- running


ALLOWED_KEY = "qf_demo_seed_allowed"


def _guard():
	if frappe.conf.get("questflows_demo_seed") or frappe.db.get_default(ALLOWED_KEY) == frappe.local.site:
		return
	frappe.throw(
		'Demo data is only for demo sites. Add "questflows_demo_seed": 1 to site_config.json, '
		"or call start with confirm_site set to this site's name."
	)


def log(msg):
	line = f"{frappe.utils.now()[:19]} {msg}"
	print(line, flush=True)
	lines = frappe.cache.get_value(LOG_KEY) or []
	lines.append(line)
	frappe.cache.set_value(LOG_KEY, lines[-400:], expires_in_sec=7 * 86400)


@frappe.whitelist()
def start(steps=None, force=0, confirm_site=None):
	"""Queue the seed as a background job (long queue). System Manager only.

	confirm_site: this site's name (e.g. "questflows-testing.ash.frappe.cloud"), to allow the seed here
	without editing site_config. It adds fake companies, sales and people: never on a client site."""
	frappe.only_for("System Manager")
	if confirm_site:
		if confirm_site != frappe.local.site:
			frappe.throw(f"confirm_site must be this site's name: {frappe.local.site}")
		frappe.db.set_default(ALLOWED_KEY, frappe.local.site)
		frappe.db.commit()
	_guard()
	frappe.cache.delete_value(LOG_KEY)
	frappe.enqueue(
		"erpnext_es.demo.seed.run_now",
		queue="long",
		timeout=4 * 3600,
		steps=frappe.parse_json(steps) if steps else None,
		force=int(force),
		job_id=f"qf_demo_seed::{frappe.local.site}",
		deduplicate=True,
	)
	return "queued"


@frappe.whitelist()
def status():
	frappe.only_for("System Manager")
	done = [s for s in STEPS if frappe.db.get_default(DONE_PREFIX + s)]
	return {"done": done, "log": frappe.cache.get_value(LOG_KEY) or []}


def run_now(steps=None, force=0):
	_guard()
	frappe.set_user("Administrator")
	frappe.flags.mute_emails = True
	frappe.flags.in_demo_seed = True
	for step in steps or STEPS:
		if not int(force) and frappe.db.get_default(DONE_PREFIX + step):
			log(f"{step}: already done, skipped")
			continue
		log(f"{step}: starting")
		try:
			fn = globals().get(f"step_{step}")
			if not fn:
				from erpnext_es.demo import extras

				fn = getattr(extras, f"step_{step}")
			fn()
			frappe.db.set_default(DONE_PREFIX + step, nowdate())
			frappe.db.commit()
			log(f"{step}: done")
		except Exception:
			frappe.db.rollback()
			log(f"{step}: FAILED\n{traceback.format_exc()[-3000:]}")
			frappe.log_error(title=f"Demo seed step {step} failed")
			raise
	frappe.flags.mute_emails = False


# --------------------------------------------------------------------------- helpers


def rng(salt=""):
	return random.Random(f"el-martillo-{salt}")


def today():
	return getdate(nowdate())


def history_start():
	return add_days(today(), -HISTORY_DAYS)


def make(doctype, values, name=None, filters=None, submit=False):
	"""Get or create. Unknown fields are dropped, so small schema differences between versions don't break the seed."""
	existing = name if name and frappe.db.exists(doctype, name) else None
	if not existing and filters:
		existing = frappe.db.get_value(doctype, filters, "name")
	if existing:
		return frappe.get_doc(doctype, existing)
	doc = frappe.new_doc(doctype)
	_set_known(doc, values)
	doc.insert(ignore_permissions=True)
	if submit:
		doc.submit()
	return doc


def _set_known(doc, values):
	meta = doc.meta
	for key, value in values.items():
		if key in ("doctype", "name", "__newname"):
			if key == "__newname" or (key == "name" and meta.autoname in ("prompt", "Prompt")):
				doc.name = value
			continue
		df = meta.get_field(key)
		if not df:
			continue
		if df.fieldtype in frappe.model.table_fields:
			child_meta = frappe.get_meta(df.options)
			for row in value or []:
				doc.append(key, {k: v for k, v in row.items() if child_meta.has_field(k)})
		else:
			doc.set(key, value)


def first(doctype, filters=None, order_by="creation asc"):
	return frappe.db.get_value(doctype, filters or {}, "name", order_by=order_by)


def company(key):
	return {"parent": D.PARENT, "main": D.MAIN, "wholesale": D.WHOLESALE, "services": D.SERVICES}[key][0]


def abbr(key):
	return {"parent": D.PARENT, "main": D.MAIN, "wholesale": D.WHOLESALE, "services": D.SERVICES}[key][1]


def wh(name, key="main"):
	return f"{name} - {abbr(key)}"


def cost_center(key="main"):
	return frappe.get_cached_value("Company", company(key), "cost_center")


def nit(seed_text):
	"""A NIT with a valid SAT check digit (made up)."""
	r = rng("nit" + seed_text)
	body = str(r.randint(1000000, 99999999))
	total = sum(int(d) * w for w, d in enumerate(reversed(body), start=2))
	check = (11 - total % 11) % 11
	return body + ("K" if check == 10 else str(check))


def _ean_next():
	return ean13(500 + frappe.db.count("Item Barcode"))


def ean13(n):
	body = f"740{n:09d}"
	total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(body))
	return body + str((10 - total % 10) % 10)


def photo(rel_path, doctype=None, docname=None, field=None):
	"""Upload a bundled photo (erpnext_es/public/demo/<rel_path>) as a public File; its URL, or None if missing."""
	import os

	path = frappe.get_app_path("erpnext_es", "public", "demo", rel_path)
	if not os.path.exists(path):
		return None
	file_name = "demo-" + rel_path.replace("/", "-")
	filters = {"file_name": file_name}
	if docname:
		filters.update({"attached_to_doctype": doctype, "attached_to_name": docname})
	existing = frappe.db.get_value("File", filters, "file_url")
	if existing:
		return existing
	with open(path, "rb") as f:
		content = f.read()
	doc = frappe.get_doc({"doctype": "File", "file_name": file_name, "content": content, "is_private": 0,
		"attached_to_doctype": doctype, "attached_to_name": docname, "attached_to_field": field})
	doc.flags.ignore_permissions = True
	doc.insert()
	return doc.file_url


def chart_name():
	if "l10n_guatemala" in frappe.get_installed_apps():
		try:
			from l10n_guatemala.overrides.company import CHART_NAME

			return CHART_NAME
		except ImportError:
			pass
	return "Guatemala - Cuentas"


def ensure_fiscal_years(start, end):
	from erpnext.accounts.utils import get_fiscal_year

	year = getdate(start).year
	while year <= getdate(end).year:
		try:
			get_fiscal_year(date(year, 6, 1), company=company("main"))
		except Exception:
			fy = frappe.new_doc("Fiscal Year")
			fy.year = str(year)
			fy.year_start_date = date(year, 1, 1)
			fy.year_end_date = date(year, 12, 31)
			fy.insert(ignore_permissions=True)
		year += 1


def posted(doc, posting_date, posting_time=None):
	doc.set_posting_time = 1
	doc.posting_date = posting_date
	if doc.meta.has_field("posting_time"):
		doc.posting_time = posting_time or "10:00:00"
	return doc


# --------------------------------------------------------------------------- 1. setup


def step_setup():
	if not frappe.is_setup_complete():
		from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

		# A half-finished wizard (first stage marked complete, the rest rolled back) re-reads the
		# region from System Settings, so save it there first.
		for field, value in {"country": "Guatemala", "time_zone": "America/Guatemala", "currency": "GTQ",
				"language": "es", "date_format": "dd-mm-yyyy", "time_format": "HH:mm:ss"}.items():
			frappe.db.set_single_value("System Settings", field, value)
		frappe.db.commit()
		frappe.clear_cache(doctype="System Settings")
		year = today().year
		result = setup_complete(
			{
				"language": "es",
				"country": "Guatemala",
				"timezone": "America/Guatemala",
				"currency": "GTQ",
				"company_name": company("main"),
				"company_abbr": abbr("main"),
				"chart_of_accounts": chart_name(),
				"fy_start_date": f"{year}-01-01",
				"fy_end_date": f"{year}-12-31",
				"setup_demo": 0,
			}
		)
		frappe.db.commit()
		if not frappe.is_setup_complete():
			raise Exception(f"Setup wizard did not finish: {result}")
		log("setup wizard finished")

	ensure_fiscal_years(history_start(), today())
	for doctype, values in {
		"System Settings": {"language": "es", "country": "Guatemala", "time_zone": "America/Guatemala",
			"currency": "GTQ", "date_format": "dd-mm-yyyy", "number_format": "#,###.##", "float_precision": 3},
		"Stock Settings": {"allow_negative_stock": 0, "show_barcode_field": 1, "valuation_method": "FIFO",
			"auto_create_serial_and_batch_bundle_for_outward": 1, "pick_serial_and_batch_based_on": "FIFO",
			"enable_serial_and_batch_no_for_item": 1},
		"Selling Settings": {"so_required": "No", "dn_required": "No", "allow_multiple_items": 1},
		"Buying Settings": {"po_required": "No", "pr_required": "No"},
		"Accounts Settings": {"over_billing_allowance": 0},
		"POS Settings": {"invoice_type": "Sales Invoice"},
	}.items():
		if not frappe.db.exists("DocType", doctype):
			continue
		doc = frappe.get_single(doctype)
		_set_known(doc, values)
		doc.flags.ignore_mandatory = True
		doc.save(ignore_permissions=True)

	if not frappe.db.exists("Company", company("main")):
		# the wizard was finished by hand with another company: add ours next to it
		_new_company("main")
	main = frappe.get_doc("Company", company("main"))
	# Parent company (group) first, then the main company under it, then the siblings.
	if not frappe.db.exists("Company", company("parent")):
		_new_company("parent", is_group=1)
	if main.parent_company != company("parent"):
		main.reload()
		main.parent_company = company("parent")
	main.tax_id = main.tax_id or nit("FEM")
	main.phone_no = "+502 2333-4455"
	main.email = "info@elmartillo.demo.questflows.com"
	main.website = "https://testing.questflows.com"
	main.save(ignore_permissions=True)
	for key in ("wholesale", "services"):
		if not frappe.db.exists("Company", company(key)):
			_new_company(key, parent=company("parent"))

	frappe.db.set_default("company", company("main"))
	frappe.db.set_single_value("Global Defaults", "default_company", company("main"))
	frappe.db.commit()


def _new_company(key, is_group=0, parent=None):
	doc = frappe.new_doc("Company")
	doc.company_name = company(key)
	doc.abbr = abbr(key)
	doc.country = "Guatemala"
	doc.default_currency = "GTQ"
	doc.chart_of_accounts = chart_name()
	doc.create_chart_of_accounts_based_on = "Standard Template"
	doc.is_group = is_group
	doc.parent_company = parent
	doc.tax_id = nit(doc.abbr)
	doc.insert(ignore_permissions=True)
	log(f"company {doc.name} created")
	return doc


# --------------------------------------------------------------------------- 2. masters

PRICE_RETAIL = "Precio público"
PRICE_WHOLESALE = "Precio mayoreo"
PRICE_BUYING = "Precio de compra"
PRICE_INTERCOMPANY = "Precio entre empresas"
CG_COMPANY = "Empresas"
CG_PERSON = "Personas"
CG_INTERNAL = "Empresas del grupo"
SUPPLIER_GROUP = "Proveedores locales"
MOP_CASH = "Efectivo"
MOP_CARD = "Tarjeta"
MOP_TRANSFER = "Transferencia"
CF = "Consumidor Final"
TERRITORIES = ["Ciudad de Guatemala", "Mixco", "Villa Nueva", "Sacatepéquez", "Chimaltenango", "Alta Verapaz"]
CITY_TERRITORY = {
	"Guatemala": "Ciudad de Guatemala", "Mixco": "Mixco", "Villa Nueva": "Villa Nueva",
	"Antigua Guatemala": "Sacatepéquez", "San Lucas Sacatepéquez": "Sacatepéquez",
	"Santa Catarina Pinula": "Ciudad de Guatemala", "Chimaltenango": "Chimaltenango", "Cobán": "Alta Verapaz",
}
GROUP_COLORS = {
	"Herramientas manuales": "#c2410c", "Herramientas eléctricas": "#1d4ed8", "Tornillería y fijación": "#475569",
	"Plomería": "#0e7490", "Electricidad": "#ca8a04", "Pinturas": "#be185d", "Construcción": "#57534e",
	"Jardinería": "#15803d", "Seguridad industrial": "#ea580c", "Kits": "#7c3aed",
}
POS_PROFILES = {"Caja Tienda Zona 1": "Tienda Zona 1", "Caja Tienda Mixco": "Tienda Mixco"}


def step_masters():
	_roles_and_users()
	_cost_centers()
	_warehouses()
	_uoms_and_groups()
	_price_lists()
	_modes_of_payment()
	_items()
	_bundles_and_promotions()
	_parties()
	_pos_profiles()


def _roles_and_users():
	for _state, role, _limit in D.PO_TIERS:
		make("Role", {"role_name": role, "desk_access": 1}, name=role)
	for email, first_name, last_name, roles in D.USERS:
		if frappe.db.exists("User", email):
			continue
		user = frappe.new_doc("User")
		user.update({"email": email, "first_name": first_name, "last_name": last_name, "language": "es",
			"send_welcome_email": 0, "user_type": "System User", "time_zone": "America/Guatemala"})
		for role in roles:
			if frappe.db.exists("Role", role):
				user.append("roles", {"role": role})
		user.insert(ignore_permissions=True)


STORE_CC = {"Tienda Zona 1": "Tienda Zona 1", "Tienda Mixco": "Tienda Mixco", "Bodega Central": "Bodega y distribución"}


def _cost_centers():
	main = company("main")
	root = frappe.db.get_value("Cost Center", {"company": main, "is_group": 1}, "name", order_by="lft asc")
	for cc in STORE_CC.values():
		if not frappe.db.exists("Cost Center", f"{cc} - {abbr('main')}"):
			make("Cost Center", {"cost_center_name": cc, "company": main, "parent_cost_center": root, "is_group": 0})


def store_cc(store):
	name = f"{STORE_CC.get(store, store)} - {abbr('main')}"
	return name if frappe.db.exists("Cost Center", name) else cost_center()


def wh_cc(warehouse, key="main"):
	"""Cost center of a sale shipped from this warehouse: the store's (or Bodega y distribución), so store
	reports never show a sale as "no store". Other companies keep their default cost center."""
	if key != "main" or not warehouse:
		return cost_center(key)
	return store_cc(warehouse.rsplit(" - ", 1)[0])


def sales_users():
	return [u[0] for u in D.USERS[:2]] + [D.USERS[3][0]]


def _warehouses():
	for name, key, quarantine in D.WAREHOUSES:
		if frappe.db.exists("Warehouse", wh(name, key)):
			continue
		doc = frappe.new_doc("Warehouse")
		doc.warehouse_name = name
		doc.company = company(key)
		doc.parent_warehouse = f"All Warehouses - {abbr(key)}" if frappe.db.exists("Warehouse", f"All Warehouses - {abbr(key)}") else None
		if quarantine and doc.meta.has_field("is_rejected_warehouse"):
			doc.is_rejected_warehouse = 1
		doc.city = "Mixco" if "Mixco" in name else "Guatemala"
		doc.insert(ignore_permissions=True)


def _uoms_and_groups():
	for uom, whole in [("Unidad", 1), ("Caja", 1), ("Bolsa", 1), ("Cubeta", 1), ("Saco", 1), ("Par", 1),
			("Libra", 0), ("Metro", 0), ("Galón", 0)]:
		make("UOM", {"uom_name": uom, "must_be_whole_number": whole}, name=uom)
	make("Item Group", {"item_group_name": "Ferretería", "is_group": 1, "parent_item_group": "All Item Groups"}, name="Ferretería")
	for group in D.ITEM_GROUPS:
		make("Item Group", {"item_group_name": group, "parent_item_group": "Ferretería"}, name=group)
	for group in (CG_COMPANY, CG_PERSON, CG_INTERNAL):
		make("Customer Group", {"customer_group_name": group, "parent_customer_group": "All Customer Groups"}, name=group)
	make("Supplier Group", {"supplier_group_name": SUPPLIER_GROUP, "parent_supplier_group": "All Supplier Groups"}, name=SUPPLIER_GROUP)
	for t in TERRITORIES:
		make("Territory", {"territory_name": t, "parent_territory": "All Territories"}, name=t)


def _price_lists():
	make("Price List", {"price_list_name": PRICE_RETAIL, "selling": 1, "currency": "GTQ", "enabled": 1}, name=PRICE_RETAIL)
	make("Price List", {"price_list_name": PRICE_WHOLESALE, "selling": 1, "currency": "GTQ", "enabled": 1}, name=PRICE_WHOLESALE)
	make("Price List", {"price_list_name": PRICE_BUYING, "buying": 1, "currency": "GTQ", "enabled": 1}, name=PRICE_BUYING)
	make("Price List", {"price_list_name": PRICE_INTERCOMPANY, "buying": 1, "selling": 1, "currency": "GTQ", "enabled": 1}, name=PRICE_INTERCOMPANY)
	selling = frappe.get_single("Selling Settings")
	selling.selling_price_list = PRICE_RETAIL
	selling.customer_group = CG_PERSON
	selling.territory = "Ciudad de Guatemala"
	selling.flags.ignore_mandatory = True
	selling.save(ignore_permissions=True)
	buying = frappe.get_single("Buying Settings")
	buying.buying_price_list = PRICE_BUYING
	buying.supplier_group = SUPPLIER_GROUP
	buying.flags.ignore_mandatory = True
	buying.save(ignore_permissions=True)


def _modes_of_payment():
	for mop, kind, account_field in [(MOP_CASH, "Cash", "default_cash_account"), (MOP_CARD, "Bank", "default_bank_account"),
			(MOP_TRANSFER, "Bank", "default_bank_account")]:
		doc = make("Mode of Payment", {"mode_of_payment": mop, "type": kind, "enabled": 1}, name=mop)
		have = {row.company for row in doc.accounts}
		changed = False
		for key in ("main", "wholesale", "services"):
			account = frappe.get_cached_value("Company", company(key), account_field)
			if company(key) not in have and account:
				doc.append("accounts", {"company": company(key), "default_account": account})
				changed = True
		if changed:
			doc.save(ignore_permissions=True)


def _item_image(code, name, group):
	"""The bundled product photo when there is one, else a generated tile with the item's name."""
	import os

	url = photo(f"items/{code.lower()}.jpg", "Item", code, "image")
	if url:
		return url
	file_name = f"{code.lower()}.svg"
	existing = frappe.db.get_value("File", {"file_name": file_name, "attached_to_doctype": "Item", "attached_to_name": code}, "file_url")
	if existing:
		return existing
	color = GROUP_COLORS.get(group, "#334155")
	words = name.split(" ")
	lines, line = [], ""
	for word in words:
		if len(line) + len(word) > 16:
			lines.append(line.strip())
			line = ""
		line += word + " "
	lines.append(line.strip())
	text = "".join(f'<text x="200" y="{190 + i * 34 - len(lines) * 17}" font-size="28">{frappe.utils.escape_html(t)}</text>' for i, t in enumerate(lines[:4]))
	svg = (
		'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400" viewBox="0 0 400 400">'
		f'<rect width="400" height="400" rx="24" fill="{color}"/>'
		'<circle cx="200" cy="96" r="44" fill="#ffffff" fill-opacity=".18"/>'
		f'<g fill="#fff" font-family="Arial, sans-serif" text-anchor="middle" font-weight="700">{text}</g>'
		f'<text x="200" y="370" fill="#fff" fill-opacity=".75" font-family="Arial" font-size="20" text-anchor="middle">{code}</text>'
		"</svg>"
	)
	f = frappe.get_doc({"doctype": "File", "file_name": file_name, "content": svg, "is_private": 0,
		"attached_to_doctype": "Item", "attached_to_name": code, "attached_to_field": "image"})
	f.flags.ignore_permissions = True
	f.insert()
	return f.file_url


def _items():
	main = company("main")
	all_items = [(c, n, g, u, cost, price, w, s) for c, n, g, u, cost, price, w, s in D.ITEMS]
	code, name, group, uom, price, _bom = D.MANUFACTURED
	all_items.append((code, name, group, uom, 0, price, 0, None))
	for brand in set(D.BRANDS.values()):
		make("Brand", {"brand": brand}, name=brand)
	for i, (code, name, group, uom, cost, price, _w, supplier) in enumerate(all_items, start=1):
		if not frappe.db.exists("Item", code):
			item = frappe.new_doc("Item")
			_set_known(item, {
				"item_code": code, "item_name": name, "item_group": group, "stock_uom": uom,
				"is_stock_item": 1, "include_item_in_manufacturing": 1, "valuation_rate": cost,
				"description": name, "country_of_origin": "Guatemala",
				"barcodes": [{"barcode": ean13(i), "barcode_type": "EAN"}],
				"item_defaults": [{"company": main, "default_warehouse": wh("Bodega Central"),
					"default_price_list": PRICE_RETAIL}],
				"is_purchase_item": 1 if supplier else 0, "is_sales_item": 1, "brand": D.BRANDS.get(supplier),
			})
			item.insert(ignore_permissions=True)
		image = _item_image(code, name, group)
		frappe.db.set_value("Item", code, "image", image, update_modified=False)
		_price(code, PRICE_RETAIL, price)
		_price(code, PRICE_WHOLESALE, round(price * 0.88, 2))
		_price(code, PRICE_INTERCOMPANY, round(price * 0.88, 2))
		if cost:
			_price(code, PRICE_BUYING, cost)


def _price(item, price_list, rate):
	if not frappe.db.exists("Item Price", {"item_code": item, "price_list": price_list}):
		make("Item Price", {"item_code": item, "price_list": price_list, "price_list_rate": rate, "currency": "GTQ"})


def _bundles_and_promotions():
	for i, (code, name, price, parts) in enumerate(D.BUNDLES, start=90):
		if not frappe.db.exists("Item", code):
			item = frappe.new_doc("Item")
			_set_known(item, {"item_code": code, "item_name": name, "item_group": "Kits", "stock_uom": "Unidad", "brand": "El Martillo",
				"is_stock_item": 0, "description": name, "barcodes": [{"barcode": ean13(i), "barcode_type": "EAN"}]})
			item.insert(ignore_permissions=True)
		frappe.db.set_value("Item", code, "image", _item_image(code, name, "Kits"), update_modified=False)
		_price(code, PRICE_RETAIL, price)
		if not frappe.db.exists("Product Bundle", {"new_item_code": code}):
			make("Product Bundle", {"new_item_code": code, "description": name,
				"items": [{"item_code": c, "qty": q} for c, q in parts]})

	start = add_days(today(), -21)
	if not frappe.db.exists("Pricing Rule", {"title": "Temporada de pintura: 10% en pinturas"}):
		make("Pricing Rule", {
			"title": "Temporada de pintura: 10% en pinturas", "apply_on": "Item Group",
			"price_or_product_discount": "Price", "item_groups": [{"item_group": "Pinturas"}],
			"selling": 1, "company": company("main"), "currency": "GTQ",
			"rate_or_discount": "Discount Percentage", "discount_percentage": 10,
			"valid_from": start, "valid_upto": add_days(today(), 30), "priority": "1",
		})
	if frappe.db.exists("DocType", "POS Offer") and not frappe.db.exists("POS Offer", "Lleve 3 focos LED y pague 2"):
		make("POS Offer", {
			"title": "Lleve 3 focos LED y pague 2", "description": "Promoción de caja: por cada 3 focos LED 9 W, uno gratis.",
			"apply_on": "Item Code", "offer": "Give Product", "company": company("main"), "item": "FER-027",
			"valid_from": start, "valid_upto": add_days(today(), 45), "auto": 1, "min_qty": 3,
			"apply_type": "Item Code", "apply_item_code": "FER-027", "given_qty": 1,
			"discount_type": "Discount Percentage", "discount_percentage": 100,
		})


def _address(party_type, party, city, phone=None, email=None):
	title = party[:100]
	if frappe.db.exists("Address", {"address_title": title}):
		return
	r = rng("addr" + party)
	make("Address", {
		"address_title": title, "address_type": "Billing",
		"address_line1": f"{r.randint(1, 30)}a. avenida {r.randint(1, 40)}-{r.randint(10, 99)}, zona {r.randint(1, 18)}",
		"city": city, "country": "Guatemala", "phone": phone, "email_id": email, "is_primary_address": 1,
		"links": [{"link_doctype": party_type, "link_name": party}],
	})


def _contact(party_type, party, first_name, last_name, phone, email):
	if frappe.db.exists("Contact", {"email_id": email}):
		return
	make("Contact", {
		"first_name": first_name, "last_name": last_name,
		"email_ids": [{"email_id": email, "is_primary": 1}],
		"phone_nos": [{"phone": phone, "is_primary_mobile_no": 1}],
		"links": [{"link_doctype": party_type, "link_name": party}],
	})


def slug(text):
	import unicodedata

	plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
	return "".join(c for c in plain.lower() if c.isalnum())[:30]


def phone(seed):
	r = rng("tel" + seed)
	return f"+502 {r.choice('2345')}{r.randint(100, 999)}-{r.randint(1000, 9999)}"


def _parties():
	make("Customer", {"customer_name": CF, "customer_type": "Individual", "customer_group": CG_PERSON,
		"territory": "Ciudad de Guatemala", "tax_id": "CF"}, name=CF)
	for i, (name, ctype, group, city) in enumerate(D.CUSTOMERS):
		if not frappe.db.exists("Customer", name):
			make("Customer", {"customer_name": name, "customer_type": ctype,
				"customer_group": CG_COMPANY if group == "empresa" else CG_PERSON,
				"territory": CITY_TERRITORY.get(city, "Ciudad de Guatemala"), "tax_id": nit(name),
				"default_price_list": PRICE_WHOLESALE if group == "empresa" and i < 4 else None,
				"payment_terms": None})
		mail = f"compras@{slug(name)}.demo.questflows.com" if ctype == "Company" else f"{slug(name)}@demo.questflows.com"
		_address("Customer", name, city, phone(name), mail)
		r = rng("c" + name)
		fn, ln = (name.split(" ")[0], name.split(" ")[-1]) if ctype == "Individual" else (r.choice(D.FIRST), r.choice(D.LAST))
		_contact("Customer", name, fn, ln, phone(name + "m"), mail)

	for key, name in D.SUPPLIERS.items():
		make("Supplier", {"supplier_name": name, "supplier_group": SUPPLIER_GROUP, "country": "Guatemala",
			"tax_id": nit(name), "supplier_type": "Company"}, name=name)
		mail = f"ventas@{slug(name)}.demo.questflows.com"
		_address("Supplier", name, "Guatemala", phone(name), mail)
		r = rng("s" + name)
		_contact("Supplier", name, r.choice(D.FIRST), r.choice(D.LAST), phone(name + "m"), mail)

	# Inter-company: the wholesaler sells to the stores.
	main, wholesale = company("main"), company("wholesale")
	if not frappe.db.exists("Customer", main):
		make("Customer", {"customer_name": main, "customer_type": "Company", "customer_group": CG_INTERNAL,
			"territory": "Ciudad de Guatemala", "is_internal_customer": 1, "represents_company": main,
			"companies": [{"company": wholesale}], "default_price_list": PRICE_INTERCOMPANY}, name=main)
	if not frappe.db.exists("Supplier", wholesale):
		make("Supplier", {"supplier_name": wholesale, "supplier_group": SUPPLIER_GROUP, "country": "Guatemala",
			"is_internal_supplier": 1, "represents_company": wholesale, "companies": [{"company": main}]}, name=wholesale)


def _pos_profiles():
	main = company("main")
	for n, (profile, warehouse) in enumerate(POS_PROFILES.items()):
		if frappe.db.exists("POS Profile", profile):
			continue
		make("POS Profile", {
			"__newname": profile, "company": main, "customer": CF, "currency": "GTQ",
			"warehouse": wh(warehouse), "selling_price_list": PRICE_RETAIL, "update_stock": 1,
			"write_off_account": frappe.get_cached_value("Company", main, "write_off_account")
				or frappe.get_cached_value("Company", main, "round_off_account"),
			"write_off_cost_center": store_cc(warehouse), "cost_center": store_cc(warehouse),
			"taxes_and_charges": first("Sales Taxes and Charges Template", {"company": main, "is_default": 1}),
			"payments": [{"mode_of_payment": MOP_CASH, "default": 1}, {"mode_of_payment": MOP_CARD},
				{"mode_of_payment": MOP_TRANSFER}],
			"applicable_for_users": [{"user": "Administrator", "default": int(n == 0)}]
				+ [{"user": u, "default": int(n == 0)} for u in sales_users()]
				+ [{"user": D.CASHIERS[profile], "default": 1}],
			"item_groups": [], "write_off_limit": 1,
		})


# --------------------------------------------------------------------------- 3. stock and sales history

PROGRESS_KEY = "qf_demo_seed_sales_until"
STORES = ["Tienda Zona 1", "Tienda Mixco"]
BULK = {"FER-014": 5, "FER-016": 12, "FER-019": 10, "FER-023": 3, "FER-024": 30, "FER-028": 6,
	"FER-035": 10, "FER-036": 12, "FER-037": 60, "FER-038": 5}
WHOLESALE_ITEMS = ["FER-035", "FER-036", "FER-037", "FER-038", "FER-017", "FER-024"]


class Stock:
	"""Quantities per (item, warehouse), kept in memory so the seed never sells what isn't there."""

	def __init__(self):
		self.qty = {}
		for b in frappe.get_all("Bin", fields=["item_code", "warehouse", "actual_qty"]):
			self.qty[(b.item_code, b.warehouse)] = flt(b.actual_qty)

	def get(self, item, warehouse):
		return self.qty.get((item, warehouse), 0)

	def add(self, item, warehouse, qty):
		self.qty[(item, warehouse)] = self.get(item, warehouse) + qty


def items_by_code():
	return {i[0]: i for i in D.ITEMS}


def step_stock_and_sales():
	frappe.db.set_single_value("Global Defaults", "disable_rounded_total", 1)
	start = getdate(history_start())
	done_until = frappe.db.get_default(PROGRESS_KEY)
	stock = Stock()
	if not done_until:
		_opening_stock(start, stock)
		frappe.db.set_default(PROGRESS_KEY, str(start))
		frappe.db.commit()
		done_until = str(start)
	day = getdate(add_days(done_until, 1))
	end = getdate(add_days(today(), -1))
	while day <= end:
		for attempt in range(4):
			try:
				_simulate_day(day, stock)
				break
			except (frappe.QueryDeadlockError, frappe.QueryTimeoutError):
				# another process touched the same rows (e.g. a worker updating the company): redo the day
				frappe.db.rollback()
				stock = Stock()
				if attempt == 3:
					raise
				log(f"stock_and_sales: {day} retried after a lock conflict")
		frappe.db.set_default(PROGRESS_KEY, str(day))
		frappe.db.commit()
		if day.day == 1 or day == end:
			log(f"stock_and_sales: through {day}")
		day = getdate(add_days(day, 1))
	_settle_old_purchases()
	frappe.db.commit()


def _opening_stock(start, stock):
	items = items_by_code()
	rows_main, rows_dem = [], []
	for code, (_c, _n, _g, _u, cost, _p, weight, _s) in items.items():
		rows_main.append({"item_code": code, "warehouse": wh("Bodega Central"), "qty": max(weight * 45, 20), "valuation_rate": cost})
		for store in STORES:
			rows_main.append({"item_code": code, "warehouse": wh(store), "qty": max(weight * 12, 6), "valuation_rate": cost})
		if code in WHOLESALE_ITEMS:
			rows_dem.append({"item_code": code, "warehouse": wh("Bodega Distribuidora", "wholesale"), "qty": weight * 150, "valuation_rate": round(cost * 0.92, 2)})
	by_warehouse = {}
	for row in rows_main + rows_dem:
		by_warehouse.setdefault(row["warehouse"], []).append(row)
	for warehouse, rows in by_warehouse.items():
		if frappe.db.exists("Stock Ledger Entry", {"warehouse": warehouse, "is_cancelled": 0}):
			continue
		key = "wholesale" if warehouse.endswith(" - " + abbr("wholesale")) else "main"
		doc = frappe.new_doc("Stock Reconciliation")
		doc.company = company(key)
		doc.purpose = "Opening Stock"
		posted(doc, add_days(start, -1), "08:00:00")
		temp = first("Account", {"company": company(key), "account_type": "Temporary", "is_group": 0})
		if temp:
			doc.expense_account = temp
		doc.cost_center = cost_center(key)
		for row in rows:
			doc.append("items", row)
		doc.insert(ignore_permissions=True)
		doc.submit()
		for row in rows:
			stock.add(row["item_code"], row["warehouse"], row["qty"])
	log("opening stock posted")


def _simulate_day(day, stock):
	r = rng(f"day{day}")
	weekday = day.weekday()  # 0 Monday
	if weekday == 0:
		_restock_stores(day, stock)
	if weekday == 2:
		_buy_from_suppliers(day, stock, r)
	if day.day in (3, 17):
		_intercompany_sale(day, stock, r)
	if weekday in (1, 4):
		_credit_sale(day, stock, r)
	if day == getdate(add_days(history_start(), 60)):
		_quarantine(day, stock)
	per_store = {6: (1, 2), 5: (3, 5)}.get(weekday, (2, 3))
	times = sorted(f"{r.randint(8, 18):02d}:{r.randint(0, 59):02d}:{r.randint(0, 59):02d}" for _ in range(per_store[1] * 2))
	n = 0
	for store in STORES:
		for _ in range(r.randint(*per_store)):
			_pos_sale(day, times[min(n, len(times) - 1)], store, stock, r)
			n += 1
	_collect_credit_sales(day, r)


def _pick_lines(r, stock, warehouse, max_lines=4, wholesale=False):
	items = items_by_code()
	codes = list(items)
	weights = [items[c][6] for c in codes]
	lines = {}
	for _ in range(r.randint(1, max_lines)):
		code = r.choices(codes, weights=weights)[0]
		base = BULK.get(code, 1)
		qty = r.randint(1, max(1, base)) * (r.choice([5, 10, 20]) if wholesale else 1)
		if items[code][3] in ("Metro", "Libra"):
			qty = r.choice([5, 10, 15, 20, 25, 30]) if items[code][3] == "Metro" else r.randint(1, 5)
		available = stock.get(code, warehouse) - lines.get(code, 0)
		qty = min(qty, available)
		if qty > 0:
			lines[code] = lines.get(code, 0) + qty
	return lines


def _sell_row(code, qty, warehouse, price_list, day):
	"""A sales row with its price set here: server-side inserts don't fetch price-list rates for new rows."""
	item = items_by_code().get(code) or (code, "", "", "", 0, D.MANUFACTURED[4], 0, None)
	price = item[5] if price_list == PRICE_RETAIL else round(item[5] * 0.88, 2)
	discount = 0
	promo_start, promo_end = add_days(today(), -21), add_days(today(), 30)
	if price_list == PRICE_RETAIL and item[2] == "Pinturas" and getdate(promo_start) <= getdate(day) <= getdate(promo_end):
		discount = 10
	rate = round(price * (100 - discount) / 100, 2)
	return {"item_code": code, "qty": qty, "warehouse": warehouse, "price_list_rate": price,
		"discount_percentage": discount, "rate": rate}


def _taxes(doc, template_doctype, is_default_filter=True):
	"""Default tax template of the company. Sales prices in Guatemala include IVA."""
	template = first(template_doctype, {"company": doc.company, "is_default": 1})
	if not template:
		return
	from erpnext.controllers.accounts_controller import get_taxes_and_charges

	doc.taxes_and_charges = template
	doc.set("taxes", [])
	for tax in get_taxes_and_charges(template_doctype, template):
		if template_doctype == "Sales Taxes and Charges Template":
			tax["included_in_print_rate"] = 1
		doc.append("taxes", tax)
	if doc.meta.has_field("disable_rounded_total"):
		doc.disable_rounded_total = 1


def _pos_sale(day, time, store, stock, r):
	warehouse = wh(store)
	lines = _pick_lines(r, stock, warehouse)
	if not lines:
		return
	profile = next(p for p, s in POS_PROFILES.items() if s == store)
	customer = CF if r.random() < 0.75 else r.choice([c[0] for c in D.CUSTOMERS])
	si = frappe.new_doc("Sales Invoice")
	si.company = company("main")
	si.customer = customer
	posted(si, day, time)
	si.due_date = day
	si.is_pos = 1
	si.pos_profile = profile
	si.update_stock = 1
	si.set_warehouse = warehouse
	si.selling_price_list = PRICE_RETAIL
	si.cost_center = store_cc(store)
	si.owner = D.CASHIERS.get(profile, "Administrator")
	for code, qty in lines.items():
		row = _sell_row(code, qty, warehouse, PRICE_RETAIL, day)
		row["cost_center"] = store_cc(store)
		si.append("items", row)
	si.set_missing_values()
	_taxes(si, "Sales Taxes and Charges Template", True)
	si.set("payments", [])
	mop = r.choices([MOP_CASH, MOP_CARD, MOP_TRANSFER], weights=[6, 3, 1])[0]
	si.append("payments", {"mode_of_payment": mop, "amount": 0, "default": 1})
	si.insert(ignore_permissions=True)
	if flt(si.payments[0].amount) != flt(si.grand_total):
		si.payments[0].amount = si.grand_total
		si.save(ignore_permissions=True)
	si.submit()
	for code, qty in lines.items():
		stock.add(code, warehouse, -qty)


def _restock_stores(day, stock):
	central = wh("Bodega Central")
	for store in STORES:
		target = wh(store)
		rows = []
		for code, item in items_by_code().items():
			want = max(item[6] * 12, 6)
			have = stock.get(code, target)
			qty = min(want - have, stock.get(code, central))
			if have < want * 0.5 and qty > 0:
				rows.append({"item_code": code, "qty": qty, "s_warehouse": central, "t_warehouse": target})
		if not rows:
			continue
		se = frappe.new_doc("Stock Entry")
		se.stock_entry_type = "Material Transfer"
		se.purpose = "Material Transfer"
		se.company = company("main")
		posted(se, day, "07:00:00")
		se.remarks = f"Reabastecimiento semanal {store}"
		for row in rows:
			se.append("items", row)
		se.insert(ignore_permissions=True)
		se.submit()
		for row in rows:
			stock.add(row["item_code"], central, -row["qty"])
			stock.add(row["item_code"], target, row["qty"])


def _buy_from_suppliers(day, stock, r):
	central = wh("Bodega Central")
	per_supplier = {}
	for code, item in items_by_code().items():
		level = max(item[6] * 45, 20)
		if stock.get(code, central) < level * 0.6:
			per_supplier.setdefault(item[7], []).append((code, level - stock.get(code, central), item[4]))
	for key, rows in per_supplier.items():
		pi = frappe.new_doc("Purchase Invoice")
		pi.company = company("main")
		pi.supplier = D.SUPPLIERS[key]
		posted(pi, day, "07:30:00")
		pi.bill_no = f"{r.choice('ABCDEFGH')}-{r.randint(10000, 99999)}"
		pi.bill_date = day
		pi.due_date = add_days(day, 30)
		pi.update_stock = 1
		pi.set_warehouse = central
		pi.buying_price_list = PRICE_BUYING
		pi.cost_center = cost_center()
		for code, qty, cost in rows:
			pi.append("items", {"item_code": code, "qty": qty, "rate": cost, "warehouse": central})
		pi.set_missing_values()
		_taxes(pi, "Purchase Taxes and Charges Template", True)
		pi.insert(ignore_permissions=True)
		pi.submit()
		for code, qty, _cost in rows:
			stock.add(code, central, qty)


def _intercompany_sale(day, stock, r):
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_inter_company_purchase_invoice

	source = wh("Bodega Distribuidora", "wholesale")
	lines = {}
	for code in r.sample(WHOLESALE_ITEMS, 3):
		qty = min(items_by_code()[code][6] * r.randint(8, 15), stock.get(code, source))
		if qty > 0:
			lines[code] = qty
	if not lines:
		return
	si = frappe.new_doc("Sales Invoice")
	si.company = company("wholesale")
	si.customer = company("main")
	posted(si, day, "09:00:00")
	si.due_date = add_days(day, 30)
	si.update_stock = 1
	si.set_warehouse = source
	si.selling_price_list = PRICE_INTERCOMPANY
	si.cost_center = cost_center("wholesale")
	for code, qty in lines.items():
		si.append("items", _sell_row(code, qty, source, PRICE_INTERCOMPANY, day))
	si.set_missing_values()
	_taxes(si, "Sales Taxes and Charges Template", True)
	si.insert(ignore_permissions=True)
	si.submit()
	for code, qty in lines.items():
		stock.add(code, source, -qty)

	pi = make_inter_company_purchase_invoice(si.name)
	posted(pi, day, "16:00:00")
	pi.bill_no = si.name
	pi.bill_date = day
	pi.update_stock = 1
	pi.set_warehouse = wh("Bodega Central")
	for row in pi.items:
		row.warehouse = wh("Bodega Central")
		row.cost_center = cost_center()
	pi.cost_center = cost_center()
	pi.insert(ignore_permissions=True)
	pi.submit()
	for code, qty in lines.items():
		stock.add(code, wh("Bodega Central"), qty)


def _credit_sale(day, stock, r):
	customer = r.choice([c[0] for c in D.CUSTOMERS if c[2] == "empresa"])
	key = "wholesale" if r.random() < 0.3 else "main"
	warehouse = wh("Bodega Distribuidora", "wholesale") if key == "wholesale" else wh("Bodega Central")
	lines = _pick_lines(r, stock, warehouse, max_lines=5, wholesale=True)
	if not lines:
		return
	si = frappe.new_doc("Sales Invoice")
	si.company = company(key)
	si.customer = customer
	posted(si, day, "11:00:00")
	si.due_date = add_days(day, 30)
	si.update_stock = 1
	si.set_warehouse = warehouse
	si.selling_price_list = PRICE_WHOLESALE
	si.cost_center = wh_cc(warehouse, key)
	si.remarks = "Venta al crédito 30 días"
	for code, qty in lines.items():
		si.append("items", {**_sell_row(code, qty, warehouse, PRICE_WHOLESALE, day), "cost_center": si.cost_center})
	si.set_missing_values()
	_taxes(si, "Sales Taxes and Charges Template", True)
	si.insert(ignore_permissions=True)
	si.submit()
	for code, qty in lines.items():
		stock.add(code, warehouse, -qty)


def _pay(dt, dn, day, mop=MOP_TRANSFER):
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	pe = get_payment_entry(dt, dn)
	pe.posting_date = day
	pe.mode_of_payment = mop
	pe.reference_no = f"TRF-{frappe.generate_hash(length=6).upper()}"
	pe.reference_date = day
	pe.insert(ignore_permissions=True)
	pe.submit()


def _collect_credit_sales(day, r):
	"""Customers pay most credit invoices 15-40 days later; a few stay overdue."""
	for inv in frappe.get_all("Sales Invoice", filters={"docstatus": 1, "is_pos": 0, "outstanding_amount": [">", 0],
			"posting_date": ["<=", add_days(day, -15)], "customer": ["!=", company("main")]}, fields=["name", "posting_date"]):
		rr = rng("pay" + inv.name)
		wait = rr.randint(15, 40)
		if rr.random() < 0.2:
			continue  # this one stays unpaid (overdue in the aging report)
		if getdate(add_days(inv.posting_date, wait)) == day:
			_pay("Sales Invoice", inv.name, day)


def _settle_old_purchases():
	"""Pay supplier and inter-company invoices older than 25 days, except a few left open."""
	cutoff = add_days(today(), -25)
	for inv in frappe.get_all("Purchase Invoice", filters={"docstatus": 1, "outstanding_amount": [">", 0],
			"posting_date": ["<=", cutoff]}, fields=["name", "posting_date", "company"]):
		if rng("ppay" + inv.name).random() < 0.15:
			continue
		_pay("Purchase Invoice", inv.name, add_days(inv.posting_date, 28) if getdate(add_days(inv.posting_date, 28)) < today() else today())
	for inv in frappe.get_all("Sales Invoice", filters={"docstatus": 1, "outstanding_amount": [">", 0],
			"customer": company("main"), "posting_date": ["<=", cutoff]}, fields=["name", "posting_date"]):
		for pi in frappe.get_all("Purchase Invoice", filters={"bill_no": inv.name, "docstatus": 1}, pluck="name"):
			pass
		_pay("Sales Invoice", inv.name, add_days(inv.posting_date, 28) if getdate(add_days(inv.posting_date, 28)) < today() else today())


def _quarantine(day, stock):
	central, quarantine = wh("Bodega Central"), wh("Cuarentena")
	qty = min(8, stock.get("FER-035", central))
	if qty <= 0:
		return
	se = frappe.new_doc("Stock Entry")
	se.stock_entry_type = "Material Transfer"
	se.purpose = "Material Transfer"
	se.company = company("main")
	posted(se, day, "15:00:00")
	se.remarks = "Sacos de cemento húmedos en la recepción: a cuarentena hasta que el proveedor los revise."
	se.append("items", {"item_code": "FER-035", "qty": qty, "s_warehouse": central, "t_warehouse": quarantine})
	se.insert(ignore_permissions=True)
	se.submit()
	stock.add("FER-035", central, -qty)
	stock.add("FER-035", quarantine, qty)


# --------------------------------------------------------------------------- 4. buying

PO_WORKFLOW = "Aprobación de órdenes de compra"
RFQ_SUPPLIERS = [("cem", 66.0, 5), ("imp", 64.5, 12), ("roca", 67.8, 3)]


def step_buying():
	_supplier_quotations()
	_po_workflow()
	_purchase_orders()


def _supplier_quotations():
	item, qty = "FER-035", 600
	if frappe.db.exists("Request for Quotation", {"docstatus": 1}):
		return
	day = add_days(today(), -6)
	rfq = frappe.new_doc("Request for Quotation")
	rfq.company = company("main")
	rfq.transaction_date = day
	rfq.schedule_date = add_days(today(), 10)
	rfq.message_for_supplier = "Solicitamos cotización de 600 sacos de cemento gris 42.5 kg puestos en Bodega Central, entrega en dos partes."
	rfq.send_document_print = 0
	for key, _rate, _lead in RFQ_SUPPLIERS:
		rfq.append("suppliers", {"supplier": D.SUPPLIERS[key], "send_email": 0})
	rfq.append("items", {"item_code": item, "qty": qty, "uom": "Saco", "conversion_factor": 1,
		"warehouse": wh("Bodega Central"), "schedule_date": add_days(today(), 10)})
	rfq.insert(ignore_permissions=True)
	rfq.submit()
	for i, (key, rate, lead) in enumerate(RFQ_SUPPLIERS):
		sq = frappe.new_doc("Supplier Quotation")
		sq.company = company("main")
		sq.supplier = D.SUPPLIERS[key]
		sq.transaction_date = add_days(day, i + 1)
		sq.valid_till = add_days(today(), 20)
		sq.buying_price_list = PRICE_BUYING
		sq.append("items", {"item_code": item, "qty": qty, "rate": rate, "warehouse": wh("Bodega Central"),
			"request_for_quotation": rfq.name, "lead_time_days": lead, "uom": "Saco", "conversion_factor": 1})
		sq.set_missing_values() if hasattr(sq, "set_missing_values") else None
		sq.insert(ignore_permissions=True)
		sq.submit()


def _po_workflow():
	if frappe.db.exists("Workflow", PO_WORKFLOW):
		return
	for state, style in [("Borrador", ""), ("Aprobada", "Success"), ("Rechazada", "Danger")] + [(s, "Warning") for s, _r, _l in D.PO_TIERS]:
		make("Workflow State", {"workflow_state_name": state, "style": style}, name=state)
	for action in ("Enviar a aprobación", "Aprobar", "Rechazar"):
		make("Workflow Action Master", {"workflow_action_name": action}, name=action)
	states = [{"state": "Borrador", "doc_status": "0", "allow_edit": "Purchase User"},
		{"state": "Rechazada", "doc_status": "0", "allow_edit": "Purchase User"},
		{"state": "Aprobada", "doc_status": "1", "allow_edit": "Purchase Manager"}]
	transitions = []
	low = 0
	for state, role, limit in D.PO_TIERS:
		states.append({"state": state, "doc_status": "0", "allow_edit": role})
		cond = f"doc.grand_total > {low}" + (f" and doc.grand_total <= {limit}" if limit else "")
		transitions.append({"state": "Borrador", "action": "Enviar a aprobación", "next_state": state,
			"allowed": "Purchase User", "condition": cond, "allow_self_approval": 1})
		transitions.append({"state": state, "action": "Aprobar", "next_state": "Aprobada", "allowed": role, "allow_self_approval": 1})
		transitions.append({"state": state, "action": "Rechazar", "next_state": "Rechazada", "allowed": role, "allow_self_approval": 1})
		low = limit or low
	transitions.append({"state": "Rechazada", "action": "Enviar a aprobación", "next_state": "Borrador",
		"allowed": "Purchase User", "allow_self_approval": 1})
	wf = frappe.new_doc("Workflow")
	wf.workflow_name = PO_WORKFLOW
	wf.document_type = "Purchase Order"
	wf.workflow_state_field = "workflow_state"
	wf.is_active = 1
	wf.send_email_alert = 0
	for row in states:
		wf.append("states", row)
	for row in transitions:
		wf.append("transitions", row)
	wf.insert(ignore_permissions=True)


def _purchase_orders():
	from frappe.model.workflow import apply_workflow

	if frappe.db.count("Purchase Order") >= 8:
		return
	# (supplier key, [(item, qty)], actions after creation, days ago)
	plan = [
		("herr", [("FER-001", 40), ("FER-006", 60)], ["Enviar a aprobación", "Aprobar"], 12),
		("elec", [("FER-024", 1200), ("FER-027", 150)], ["Enviar a aprobación"], 2),
		("pint", [("FER-030", 120), ("FER-031", 10)], ["Enviar a aprobación", "Aprobar"], 9),
		("plas", [("FER-017", 300), ("FER-018", 120), ("FER-020", 60)], ["Enviar a aprobación"], 3),
		("cem", [("FER-035", 600), ("FER-037", 3000)], ["Enviar a aprobación"], 1),
		("acero", [("FER-036", 2100)], ["Enviar a aprobación", "Aprobar"], 7),
		("herr", [("FER-009", 80), ("FER-010", 80), ("FER-011", 80)], ["Enviar a aprobación"], 1),
		("imp", [("FER-042", 300), ("FER-043", 200), ("FER-044", 120)], ["Enviar a aprobación", "Rechazar"], 5),
		("imp", [("FER-016", 500), ("FER-013", 80)], [], 0),
	]
	items = items_by_code()
	for key, lines, actions, ago in plan:
		po = frappe.new_doc("Purchase Order")
		po.company = company("main")
		po.supplier = D.SUPPLIERS[key]
		po.transaction_date = add_days(today(), -ago)
		po.schedule_date = add_days(today(), 7 + ago % 5)
		po.set_warehouse = wh("Bodega Central")
		po.buying_price_list = PRICE_BUYING
		for code, qty in lines:
			po.append("items", {"item_code": code, "qty": qty, "rate": items[code][4],
				"schedule_date": po.schedule_date, "warehouse": wh("Bodega Central")})
		po.set_missing_values()
		_taxes(po, "Purchase Taxes and Charges Template", True)
		po.insert(ignore_permissions=True)
		for action in actions:
			po.reload()
			apply_workflow(po, action)


# --------------------------------------------------------------------------- 5. manufacturing and quality


def step_manufacturing():
	from erpnext.manufacturing.doctype.work_order.work_order import make_stock_entry

	code, name, _g, _u, _p, parts = D.MANUFACTURED
	bom = frappe.db.get_value("BOM", {"item": code, "docstatus": 1, "is_default": 1})
	if not bom:
		doc = frappe.new_doc("BOM")
		doc.item = code
		doc.company = company("main")
		doc.quantity = 1
		doc.is_default = 1
		doc.rm_cost_as_per = "Valuation Rate"
		for c, q in parts:
			doc.append("items", {"item_code": c, "qty": q})
		doc.insert(ignore_permissions=True)
		doc.submit()
		bom = doc.name
	if not frappe.db.exists("Work Order", {"production_item": code}):
		for qty, produce in ((10, 10), (20, 8)):
			wo = frappe.new_doc("Work Order")
			wo.production_item = code
			wo.bom_no = bom
			wo.company = company("main")
			wo.qty = qty
			wo.planned_start_date = add_days(today(), -3 if produce == 10 else -1)
			wo.expected_delivery_date = add_days(today(), 2)
			wo.source_warehouse = wh("Bodega Central")
			wo.wip_warehouse = wh("Bodega Central")
			wo.fg_warehouse = wh("Bodega Central")
			wo.skip_transfer = 1
			wo.description = "Armado de extensiones en taller de Bodega Central"
			wo.insert(ignore_permissions=True)
			wo.submit()
			se = frappe.get_doc(make_stock_entry(wo.name, "Manufacture", produce))
			se.insert(ignore_permissions=True)
			se.submit()
		frappe.db.set_value("Item", code, "default_bom", bom)
		# a third one waiting to start
		wo = frappe.new_doc("Work Order")
		wo.update({"production_item": code, "bom_no": bom, "company": company("main"), "qty": 15,
			"planned_start_date": add_days(today(), 2), "source_warehouse": wh("Bodega Central"),
			"wip_warehouse": wh("Bodega Central"), "fg_warehouse": wh("Bodega Central"), "skip_transfer": 1})
		wo.insert(ignore_permissions=True)
		wo.submit()
	_quality()


def _quality():
	params = [("Peso del saco (kg)", 1, 42.0, 43.0, None), ("Humedad", 0, None, None, "Seco"),
		("Empaque íntegro", 0, None, None, "Sí")]
	for p, *_rest in params:
		make("Quality Inspection Parameter", {"parameter": p}, name=p)
	template = "Recepción de cemento"
	make("Quality Inspection Template", {"quality_inspection_template_name": template,
		"item_quality_inspection_parameter": [{"specification": p, "numeric": n, "min_value": lo, "max_value": hi, "value": v}
			for p, n, lo, hi, v in params]}, name=template)
	# From now on cement can't be received without an inspection (the history above was posted before).
	frappe.db.set_value("Item", "FER-035", {"quality_inspection_template": template, "inspection_required_before_purchase": 1})
	if frappe.db.exists("Quality Inspection", {"item_code": "FER-035"}):
		return
	invoices = frappe.get_all("Purchase Invoice Item", filters={"item_code": "FER-035", "docstatus": 1},
		fields=["parent", "name"], order_by="creation desc", limit=2)
	for n, row in enumerate(invoices):
		qi = frappe.new_doc("Quality Inspection")
		qi.inspection_type = "Incoming"
		qi.reference_type = "Purchase Invoice"
		qi.reference_name = row.parent
		qi.item_code = "FER-035"
		qi.sample_size = 5
		qi.report_date = frappe.db.get_value("Purchase Invoice", row.parent, "posting_date")
		qi.inspected_by = "Administrator"
		qi.quality_inspection_template = template
		qi.manual_inspection = 1
		qi.get_item_specification_details()
		ok = n == 0
		for r in qi.readings:
			if r.numeric:
				r.reading_1, r.reading_2, r.reading_3 = ("42.6", "42.4", "42.7") if ok else ("41.2", "40.8", "42.1")
			else:
				r.reading_value = r.value if ok else ("Húmedo" if r.specification == "Humedad" else r.value)
			r.status = "Accepted" if ok or r.specification == "Empaque íntegro" else "Rejected"
		qi.status = "Accepted" if ok else "Rejected"
		qi.remarks = "" if ok else "Lote con sacos húmedos: enviado a Cuarentena para reclamo al proveedor."
		qi.flags.ignore_links = True
		qi.insert(ignore_permissions=True)
		qi.submit()


# --------------------------------------------------------------------------- 6. HR and payroll

DEPARTMENTS = ["Administración", "Ventas", "Bodega", "Compras"]
BRANCHES = {"Ventas": "Tienda Zona 1", "Bodega": "Bodega Central"}


def dept(name, key="main"):
	return f"{name} - {abbr(key)}"


def employee_photo(n):
	return photo(f"people/emp-{n:02d}.jpg")


def step_hr():
	if "hrms" not in frappe.get_installed_apps():
		log("hr: HRMS not installed, skipped")
		return
	root = first("Department", {"is_group": 1, "parent_department": ["in", ["", None]]}) or "All Departments"
	for key in ("main", "wholesale"):
		for d in DEPARTMENTS:
			if not frappe.db.exists("Department", dept(d, key)):
				make("Department", {"department_name": d, "company": company(key), "parent_department": root})
	for b in ["Tienda Zona 1", "Tienda Mixco", "Bodega Central", "Distribuidora"]:
		make("Branch", {"branch": b}, name=b)
	for des in sorted({e[1] for e in D.EMPLOYEES}):
		make("Designation", {"designation_name": des}, name=des)

	holiday_list = _holidays()
	for key in ("main", "wholesale", "services"):
		frappe.db.set_value("Company", company(key), "default_holiday_list", holiday_list)
		if frappe.db.exists("DocType", "Holiday List Assignment") and not frappe.db.exists(
			"Holiday List Assignment", {"assigned_to": company(key), "docstatus": 1}):
			hla = frappe.new_doc("Holiday List Assignment")
			_set_known(hla, {"applicable_for": "Company", "assigned_to": company(key), "holiday_list": holiday_list,
				"from_date": frappe.db.get_value("Holiday List", holiday_list, "from_date")})
			hla.insert(ignore_permissions=True)
			hla.submit()

	users = {f"{u[1]} {u[2]}": u[0] for u in D.USERS}
	ids = {}
	for n, (d, des, fn, ln, gender, salary, key) in enumerate(D.EMPLOYEES, start=1):
		full = f"{fn} {ln}"
		existing = frappe.db.get_value("Employee", {"first_name": fn, "last_name": ln})
		if existing:
			ids[full] = existing
			continue
		r = rng("emp" + full)
		emp = frappe.new_doc("Employee")
		_set_known(emp, {
			"first_name": fn, "last_name": ln, "gender": gender, "company": company(key),
			"date_of_birth": date(r.randint(1972, 2002), r.randint(1, 12), r.randint(1, 28)),
			"date_of_joining": date(r.randint(2016, 2025), r.randint(1, 12), r.randint(1, 28)),
			"department": dept(d, key), "designation": des, "status": "Active",
			"branch": "Distribuidora" if key == "wholesale" else ("Tienda Mixco" if n in (6, 9, 11) else BRANCHES.get(d, "Tienda Zona 1")),
			"holiday_list": holiday_list, "cell_number": phone(full),
			"personal_email": f"{slug(fn)}.{slug(ln)}@correo.demo.questflows.com",
			"company_email": users.get(full), "prefered_contact_email": "Company Email" if users.get(full) else None,
			"user_id": users.get(full), "image": employee_photo(n), "ctc": salary * 14,
			"employment_type": first("Employment Type", {"name": "Full-time"}) or None,
		})
		emp.insert(ignore_permissions=True)
		ids[full] = emp.name
	boss = ids.get("Ricardo Monterroso")
	for d, des, fn, ln, *_ in D.EMPLOYEES:
		full = f"{fn} {ln}"
		manager = boss if des in ("Contador", "Jefe de Compras", "Gerente de Tienda", "Auxiliar Administrativo") else (
			ids.get("Paola Juárez") if d == "Ventas" else ids.get("Fernando Orellana") if d == "Bodega" else None)
		if manager and manager != ids[full]:
			frappe.db.set_value("Employee", ids[full], "reports_to", manager, update_modified=False)
	frappe.db.commit()
	_payroll(ids)
	_recruiting()


def _holidays():
	name = f"Feriados Guatemala {today().year}"
	if frappe.db.exists("Holiday List", name):
		return name
	start, end = date(getdate(history_start()).year, 1, 1), date(today().year, 12, 31)
	hl = frappe.new_doc("Holiday List")
	hl.holiday_list_name = name
	hl.from_date = start
	hl.to_date = end
	hl.weekly_off = "Sunday"
	hl.get_weekly_off_dates()
	for year in range(start.year, end.year + 1):
		for md, title in D.GT_HOLIDAYS:
			day = getdate(f"{year}-{md}")
			if not any(getdate(h.holiday_date) == day for h in hl.holidays):
				hl.append("holidays", {"holiday_date": day, "description": title})
	hl.insert(ignore_permissions=True)
	return name


def _payroll(ids):
	main = company("main")
	try:
		from l10n_guatemala.setup.payroll import setup_gt_payroll

		structure = setup_gt_payroll(main)
	except ImportError:
		log("hr: l10n_guatemala payroll not found, payroll skipped")
		return
	from_date = get_first_day(add_months(today(), -2))
	for d, des, fn, ln, gender, salary, key in D.EMPLOYEES:
		if key != "main":
			continue
		emp = ids[f"{fn} {ln}"]
		if frappe.db.exists("Salary Structure Assignment", {"employee": emp, "docstatus": 1}):
			continue
		ssa = frappe.new_doc("Salary Structure Assignment")
		_set_known(ssa, {"employee": emp, "salary_structure": structure, "company": main, "from_date": from_date,
			"base": salary, "currency": "GTQ",
			"payroll_payable_account": frappe.get_cached_value("Company", main, "default_payroll_payable_account")})
		ssa.insert(ignore_permissions=True)
		ssa.submit()

	month_start = get_first_day(add_months(today(), -1))
	month_end = get_last_day(month_start)
	if frappe.db.exists("Payroll Entry", {"company": main, "start_date": month_start, "docstatus": 1}):
		return
	pe = frappe.new_doc("Payroll Entry")
	_set_known(pe, {"company": main, "posting_date": month_end, "payroll_frequency": "Monthly",
		"start_date": month_start, "end_date": month_end, "currency": "GTQ", "exchange_rate": 1,
		"cost_center": cost_center(), "payroll_payable_account": frappe.get_cached_value("Company", main, "default_payroll_payable_account"),
		"payment_account": frappe.get_cached_value("Company", main, "default_bank_account")})
	pe.insert(ignore_permissions=True)
	pe.fill_employee_details()
	pe.save(ignore_permissions=True)
	pe.submit()
	pe.reload()
	if not frappe.db.count("Salary Slip", {"payroll_entry": pe.name}):
		pe.create_salary_slips()
	pe.reload()
	pe.submit_salary_slips()
	log(f"hr: payroll {pe.name} with {frappe.db.count('Salary Slip', {'payroll_entry': pe.name, 'docstatus': 1})} submitted slips")


def _recruiting():
	main = company("main")
	plan_name = f"Plan de personal {today().year + 1} - Ventas"
	if not frappe.db.exists("Staffing Plan", plan_name):
		current = {des: sum(1 for e in D.EMPLOYEES if e[1] == des and e[6] == "main") for des in ("Vendedor", "Cajero", "Bodeguero")}
		sp = frappe.new_doc("Staffing Plan")
		sp.name = plan_name
		sp.company = main
		sp.department = dept("Ventas")
		sp.from_date = add_days(today(), 1)
		sp.to_date = date(today().year + 1, 6, 30)
		for des, total, cost in (("Vendedor", current["Vendedor"] + 2, 5200), ("Cajero", 5, 4800),
				("Bodeguero", current["Bodeguero"] + 1, 4600)):
			sp.append("staffing_details", {"designation": des, "number_of_positions": total,
				"estimated_cost_per_position": cost, "current_count": current[des], "vacancies": total - current[des]})
		sp.flags.name_set = True
		sp.insert(ignore_permissions=True, set_name=plan_name)
		sp.submit()
	opening = frappe.db.get_value("Job Opening", {"designation": "Vendedor", "company": main})
	if not opening:
		jo = frappe.new_doc("Job Opening")
		_set_known(jo, {"job_title": "Vendedor de mostrador - Tienda Mixco", "company": main, "designation": "Vendedor",
			"department": dept("Ventas"), "staffing_plan": plan_name, "planned_vacancies": 2, "vacancies": 2,
			"status": "Open", "publish": 1, "route": "empleos/vendedor-mostrador-mixco", "currency": "GTQ",
			"lower_range": 4300, "upper_range": 5500, "publish_salary_range": 1, "location": "Tienda Mixco",
			"posted_on": add_days(today(), -10), "closes_on": add_days(today(), 20),
			"description": "<p>Buscamos vendedores de mostrador con experiencia en ferretería o materiales de construcción.</p>"
				"<ul><li>Atención al cliente y asesoría técnica básica</li><li>Manejo de caja y facturación electrónica</li>"
				"<li>Diversificado completo; deseable conocimiento de plomería y electricidad</li></ul>"})
		jo.insert(ignore_permissions=True)
		opening = jo.name
	source = first("Job Applicant Source")
	for n, (status, rating) in enumerate([("Open", 0.6), ("Open", 0.4), ("Replied", 0.7), ("Shortlisted", 0.8),
			("Shortlisted", 0.9), ("Hold", 0.5), ("Rejected", 0.2), ("Accepted", 1.0)]):
		r = rng(f"app{n}")
		name = f"{D.FIRST[(n * 7 + 3) % 20]} {D.LAST[(n * 5 + 2) % 20]}"
		email = f"{slug(name)}{n}@correo.demo.questflows.com"
		if frappe.db.exists("Job Applicant", {"email_id": email}):
			continue
		make("Job Applicant", {"applicant_name": name, "email_id": email, "status": status, "job_title": opening,
			"designation": "Vendedor", "phone_number": phone(name), "country": "Guatemala", "source": source,
			"applicant_rating": rating, "lower_range": 4300, "upper_range": 5500, "currency": "GTQ",
			"notes": r.choice(["3 años en ferretería en zona 18", "Experiencia en caja de supermercado",
				"Técnico en electricidad, busca cambio de área", "Referido por Carlos Pérez"])})


# --------------------------------------------------------------------------- 7. Frappe CRM


def step_crm():
	if "crm" not in frappe.get_installed_apps():
		log("crm: Frappe CRM not installed, skipped")
		return
	# Frappe CRM's ERPNext link (same site): adds CRM Deal.erpnext_customer, which Frappe CRM XT reads on
	# every deal save (deals can't be saved on a fresh site without it), and syncs items as CRM products.
	if frappe.db.exists("DocType", "ERPNext CRM Settings"):
		if frappe.get_meta("CRM Settings").has_field("enable_frappe_crm_data_synchronization"):
			frappe.db.set_single_value("CRM Settings", "enable_frappe_crm_data_synchronization", 1)
		crm_settings = frappe.get_single("ERPNext CRM Settings")
		if not crm_settings.enabled:
			_set_known(crm_settings, {"enabled": 1, "is_erpnext_in_different_site": 0, "erpnext_company": company("main"),
				"sync_products": 1, "create_customer_on_status_change": 1,
				"deal_status": first("CRM Deal Status", {"type": "Won"})})
			crm_settings.save(ignore_permissions=True)
	if frappe.db.count("CRM Lead") >= 10:
		return
	owners = sales_users()
	lead_status = frappe.get_all("CRM Lead Status", fields=["name", "type"], order_by="position asc")
	deal_status = frappe.get_all("CRM Deal Status", fields=["name", "type", "probability"], order_by="position asc")
	sources = frappe.get_all("CRM Lead Source", pluck="name") or [None]
	industry = make("CRM Industry", {"industry": "Construcción"}, name="Construcción").name if frappe.db.exists("DocType", "CRM Industry") else None
	territory = make("CRM Territory", {"territory_name": "Guatemala"}, name="Guatemala").name if frappe.db.exists("DocType", "CRM Territory") else None
	lost = None
	if frappe.db.exists("DocType", "CRM Lost Reason"):
		for reason in ("Precio más alto que la competencia", "Compró a otro proveedor", "Proyecto cancelado"):
			make("CRM Lost Reason", {"lost_reason": reason}, name=reason)
		lost = "Precio más alto que la competencia"
	for org, size, revenue in D.CRM_ORGS:
		make("CRM Organization", {"organization_name": org, "no_of_employees": size, "annual_revenue": revenue,
			"currency": "GTQ", "industry": industry, "territory": territory,
			"website": f"https://{slug(org)}.demo.questflows.com"}, name=org)

	needs = ["Cotización de 2,000 sacos de cemento para obra en zona 16", "Material eléctrico para 40 apartamentos",
		"Remodelación de 25 habitaciones: pintura y plomería", "Herramienta para taller de mantenimiento",
		"Contrato anual de suministro de tornillería", "Techado de bodega: lámina, perfiles y tornillos",
		"Kit de seguridad industrial para 60 trabajadores", "Tubería PVC para sistema de riego",
		"Mantenimiento de 6 escuelas", "Ampliación de clínica: block, varilla y cemento",
		"Pintura para fachada de condominio", "Cotización de extensiones eléctricas a la medida"]
	leads = []
	for n in range(14):
		r = rng(f"lead{n}")
		fn, ln = D.FIRST[(n * 3 + 1) % 20], D.LAST[(n * 7 + 4) % 20]
		org = D.CRM_ORGS[n % len(D.CRM_ORGS)][0] if n % 3 else r.choice(["Ferretería La Económica", "Constructora Pineda", "Arq. Estudio Volcán", "Hotel Las Gravileas"])
		status = lead_status[n % len(lead_status)]
		lead = make("CRM Lead", {"first_name": fn, "last_name": ln, "email": f"{slug(fn)}.{slug(ln)}@{slug(org)}.demo.questflows.com",
			"mobile_no": phone(fn + ln), "organization": org, "job_title": r.choice(["Gerente de compras", "Ingeniero residente", "Administrador", "Propietario", "Jefe de mantenimiento"]),
			"status": status.name, "lead_owner": owners[n % len(owners)], "source": sources[n % len(sources)],
			"industry": industry, "territory": territory, "no_of_employees": r.choice(["11-50", "51-200"]),
			"annual_revenue": r.choice([2000000, 5000000, 12000000]), "lead_temperature": r.choice(["Cold", "Warm", "Hot"]),
			"company_description": needs[n % len(needs)],
			"lost_reason": lost if status.type == "Lost" else None,
			"lost_notes": "Cotizó con otra ferretería 5% más barata." if status.type == "Lost" else None})
		leads.append(lead)
		_note("CRM Lead", lead.name, "Primer contacto", f"<p>{needs[n % len(needs)]}. Pidió visita a la tienda.</p>")

	deals = []
	plans = [(0, 85000), (1, 42000), (2, 160000), (3, 23000), (4, 310000), (2, 54000), (1, 12500), (5, 98000), (6, 37000), (3, 64000)]
	for n, (stage, value) in enumerate(plans):
		status = deal_status[min(stage, len(deal_status) - 1)]
		org = D.CRM_ORGS[n % len(D.CRM_ORGS)][0]
		fn, ln = D.FIRST[(n * 5 + 2) % 20], D.LAST[(n * 3 + 6) % 20]
		closing = add_days(today(), (n - 3) * 9)
		deal = make("CRM Deal", {"organization": org, "status": status.name, "deal_owner": owners[n % len(owners)],
			"deal_value": value, "expected_deal_value": value, "currency": "GTQ", "exchange_rate": 1,
			"probability": status.probability or [10, 25, 50, 70, 85, 100, 0][min(stage, 6)],
			"expected_closure_date": closing, "closed_date": closing if status.type in ("Won", "Lost") else None,
			"first_name": fn, "last_name": ln, "email": f"{slug(fn)}@{slug(org)}.demo.questflows.com",
			"mobile_no": phone(org + fn), "source": sources[(n + 2) % len(sources)], "territory": territory,
			"industry": industry, "next_step": ["Enviar cotización", "Visita a obra", "Negociar crédito a 30 días",
				"Confirmar fechas de entrega", "Firma de contrato"][n % 5],
			"lead": leads[n].name if n < len(leads) else None,
			"lost_reason": lost if status.type == "Lost" else None,
			"lost_notes": "El cliente pospuso la obra para el próximo año." if status.type == "Lost" else None})
		deals.append(deal)
		_note("CRM Deal", deal.name, "Resumen", f"<p>{needs[(n + 4) % len(needs)]}. Valor estimado Q{value:,.0f}.</p>")

	tasks = [("Llamar para confirmar cantidades", "High", "Todo", -2), ("Enviar cotización formal en PDF", "High", "In Progress", 0),
		("Visita técnica a la obra", "Medium", "Todo", 2), ("Revisar crédito con contabilidad", "Medium", "Backlog", 5),
		("Seguimiento a propuesta enviada", "Low", "Todo", 7), ("Coordinar entrega con bodega", "High", "Done", -5),
		("Pedir referencias comerciales", "Low", "Canceled", -8), ("Agendar demostración de herramienta", "Medium", "Todo", 3),
		("Actualizar precios de varilla", "High", "Todo", -1), ("Confirmar orden de compra del cliente", "High", "In Progress", 1),
		("Enviar catálogo de pinturas", "Low", "Done", -3), ("Llamar al ingeniero residente", "Medium", "Todo", 4)]
	for n, (title, prio, status, due) in enumerate(tasks):
		ref = deals[n % len(deals)] if n % 3 else leads[n % len(leads)]
		if frappe.db.exists("CRM Task", {"title": title, "reference_docname": ref.name}):
			continue
		make("CRM Task", {"title": title, "priority": prio, "status": status, "due_date": f"{add_days(today(), due)} 10:00:00",
			"start_date": add_days(today(), due - 2), "assigned_to": owners[n % len(owners)],
			"reference_doctype": ref.doctype, "reference_docname": ref.name,
			"description": f"<p>{title} — {ref.get('organization') or ref.get('lead_name') or ''}</p>"})


def _note(doctype, name, title, content):
	if frappe.db.exists("DocType", "FCRM Note") and not frappe.db.exists("FCRM Note", {"reference_docname": name, "title": title}):
		make("FCRM Note", {"title": title, "content": content, "reference_doctype": doctype, "reference_docname": name})


# --------------------------------------------------------------------------- 8. Reservas, Reseñas, AI employee


def step_apps():
	installed = frappe.get_installed_apps()
	if "reservas" in installed:
		_reservas()
	if "reputation" in installed:
		_reviews()
	if "ai_employees" in installed:
		_ai_employee()


def _reservas():
	hours = [{"weekday": d, "from_time": "08:00:00", "to_time": "17:00:00"} for d in
		("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")] + [{"weekday": "Saturday", "from_time": "08:00:00", "to_time": "13:00:00"}]
	schedule = make("Booking Schedule", {"schedule_name": "Horario de tienda", "hours": hours}, name="Horario de tienda").name
	luis, paola, pedro = "Luis Ajú (asesor de proyectos)", "Paola Juárez (Tienda Mixco)", "Pedro Xol (técnico)"
	saw, mixer, room = "Mesa de corte de madera", "Máquina mezcladora de pintura", "Sala de capacitación"
	for name, kind, cap in [(luis, "Person", 1), (paola, "Person", 1), (pedro, "Person", 1), (saw, "Equipment", 1),
			(mixer, "Equipment", 1), (room, "Room", 12)]:
		make("Booking Resource", {"resource_name": name, "resource_type": kind, "schedule": schedule, "hours": hours,
			"capacity": cap}, name=name)
	group = None
	if frappe.db.exists("DocType", "Booking Group"):
		group = make("Booking Group", {"group_name": "Servicios de ferretería",
			"description": "Asesoría, cortes, mezcla de pintura, visitas técnicas y talleres."}, name="Servicios de ferretería").name
	questions = [{"label": "¿Qué tipo de proyecto es?", "fieldtype": "Select", "options": "Baño\nCocina\nTecho\nInstalación eléctrica\nOtro", "reqd": 1, "key": "proyecto"},
		{"label": "Medidas aproximadas (m²)", "fieldtype": "Int", "key": "metros"},
		{"label": "Dirección de la obra", "fieldtype": "Small Text", "key": "direccion"}]
	# name, minutes, price, payment, staff, assignment, capacity, approval, buffer, photo, description, color
	services = [
		("Asesoría de proyecto de remodelación", 60, 0, "Nothing", [luis, paola], "Round robin", 1, 0, 15, "store/store-2.jpg",
			"Un asesor revisa contigo planos, materiales y presupuesto de tu remodelación.", "#c2410c"),
		("Corte de madera a la medida", 30, 25, "The full price", [saw], "First available", 1, 0, 10, "items/fer-008.jpg",
			"Trae tus medidas y cortamos tablero o madera mientras esperas.", "#57534e"),
		("Mezcla de pintura personalizada", 15, 0, "Nothing", [mixer], "First available", 1, 0, 5, "items/fer-030.jpg",
			"Igualamos el color de tu muestra en pintura látex o esmalte.", "#be185d"),
		("Visita técnica para instalación de calentador", 120, 350, "A deposit", [pedro, luis], "Everyone together", 1, 1, 30, "items/fer-021.jpg",
			"Un técnico y un asesor visitan tu casa, revisan la instalación y dejan el calentador funcionando. Confirmamos la visita por teléfono.", "#0e7490"),
		("Taller de pintura decorativa (sábados)", 90, 50, "The full price", [room], "First available", 10, 0, 0, "items/fer-033.jpg",
			"Taller en grupo de hasta 10 personas: técnicas de rodillo, brocha y texturas.", "#7c3aed"),
	]
	for name, minutes, price, rule, staff, assign, cap, approval, buffer, pic, desc, color in services:
		if frappe.db.exists("Booking Service", name):
			continue
		svc = make("Booking Service", {"service_name": name, "duration_minutes": minutes, "price": price, "currency": "GTQ",
			"payment_rule": rule, "deposit_percent": 50, "description": desc, "color": color, "group": group,
			"staff": [{"resource": r} for r in staff], "assignment": assign, "capacity": cap, "requires_approval": approval,
			"buffer_minutes": buffer, "location_type": "In person", "location": "Ferretería El Martillo, Tienda Zona 1",
			"cancellation_hours": 24, "min_notice_minutes": 120, "max_days_ahead": 45,
			"questions": questions if name.startswith(("Asesoría", "Visita")) else []}, name=name)
		cover = photo(pic, "Booking Service", svc.name, "cover_image")
		if cover:
			frappe.db.set_value("Booking Service", svc.name, "cover_image", cover, update_modified=False)
	if frappe.db.count("Booking") >= 8:
		return
	customers = [c[0] for c in D.CUSTOMERS if c[1] == "Individual"] + ["Hotel Casa Antigua", "Condominio Las Flores"]
	slots = {}
	for n in range(18):
		svc = services[n % len(services)]
		day = getdate(add_days(today(), n - 9))
		if day.weekday() == 6:
			day = getdate(add_days(day, 1))
		resource = svc[4][n % len(svc[4])] if svc[5] != "Everyone together" else svc[4][0]
		hour = 9 + (n % 5) * 1
		key = (resource, day, hour)
		while key in slots:
			hour += 2
			key = (resource, day, hour)
		slots[key] = 1
		starts = f"{day} {hour:02d}:{'30' if n % 2 else '00'}:00"
		customer = customers[n % len(customers)]
		status = "Completed" if day < today() else ("Pending" if svc[7] else "Confirmed")
		b = frappe.new_doc("Booking")
		_set_known(b, {"service": svc[0], "resource": resource, "starts_on": starts, "duration_minutes": svc[1],
			"team": [{"resource": r} for r in svc[4][1:]] if svc[5] == "Everyone together" else [],
			"customer_name": customer, "customer": customer if frappe.db.exists("Customer", customer) else None,
			"phone": phone(customer), "email": f"{slug(customer)}@demo.questflows.com", "language": "es",
			"status": status, "source": "Booking page" if n % 3 else "Desk",
			"amount_total": svc[2], "amount_due": 0 if status == "Completed" else (svc[2] / 2 if svc[3] == "A deposit" else 0),
			"currency": "GTQ", "paid": 1 if svc[2] and status == "Completed" else 0,
			"notes": ["Baño de 2x3 metros", "Tablero MDF 15 mm, 8 cortes", "Muestra de color en una cerámica", "Calentador de paso a gas", "Viene con su hija", ""][n % 6]})
		b.flags.from_flow = True
		b.insert(ignore_permissions=True)
	frappe.db.sql("update tabBooking set status='Cancelled', cancel_reason='El cliente reprogramó por lluvia' where name=(select name from (select name from tabBooking where status='Confirmed' order by starts_on desc limit 1) t)")


def _reviews():
	locations = ["El Martillo Zona 1", "El Martillo Mixco"]
	for loc in locations:
		make("Review Location", {"location_name": loc, "enabled": 1, "review_link": "https://testing.questflows.com/resenas",
			"owner_user": sales_users()[2]}, name=loc)
	settings = frappe.get_single("Review Settings")
	if not settings.business_name:
		_set_known(settings, {"business_name": "Ferretería El Martillo", "default_location": locations[0], "ai_enabled": 1,
			"tone": "Cercano y profesional, de usted, en español de Guatemala. Agradecer por nombre y ofrecer ayuda concreta.",
			"footer": "— Equipo de Ferretería El Martillo"})
		settings.set("reply_rules", [])
		for rating, mode, alert in ((5, "Auto", 0), (4, "Auto", 0), (3, "Draft", 0), (2, "Draft", 1), (1, "Off", 1)):
			settings.append("reply_rules", {"rating": rating, "mode": mode, "delay_minutes": 120, "alert": alert, "open_ticket": int(rating <= 2)})
		settings.flags.ignore_mandatory = True
		settings.save(ignore_permissions=True)
	if frappe.db.count("Review") >= 10:
		return
	for n, (rating, body, sentiment) in enumerate(D.REVIEWS):
		name = f"{D.FIRST[(n * 9 + 5) % 20]} {D.LAST[(n * 11 + 1) % 20][0]}."
		replied = rating >= 4 or n % 3 == 0
		status = "Replied" if replied else ("Needs you" if rating <= 2 else "Done")
		day = add_days(today(), -(n * 6 + 1))
		make("Review", {"platform": "Google" if n % 4 else "Facebook", "location": locations[n % 2], "reviewer_name": name,
			"rating": rating, "recommends": "Yes" if rating >= 4 else "No", "review_date": f"{day} 12:00:00", "body": body,
			"language": "es", "sentiment": sentiment, "status": status,
			"needs_reason": "Reseña negativa: requiere respuesta del gerente" if status == "Needs you" else None,
			"reply": (f"Gracias, {name.split(' ')[0]}. Nos alegra mucho que su experiencia haya sido buena. ¡Lo esperamos pronto!"
				if rating >= 4 else f"{name.split(' ')[0]}, lamentamos lo ocurrido. Ya hablamos con el equipo; escríbanos al WhatsApp de la tienda para resolverlo.")
				if replied else None,
			"replied_on": f"{add_days(day, 1)} 09:00:00" if replied else None, "replied_by": "Administrator" if replied else None,
			"ai_draft": "Lamentamos mucho la demora. Su caso ya está con el gerente de tienda y lo contactaremos hoy." if status == "Needs you" else None})
	for n, status in enumerate(["Sent", "Opened", "Reviewed", "Feedback", "Queued", "Reminded", "Skipped"]):
		customer = D.CUSTOMERS[n + 10][0] if n + 10 < len(D.CUSTOMERS) else D.CUSTOMERS[n][0]
		make("Review Request", {"customer_name": customer, "phone": phone(customer), "channel": ["WhatsApp", "SMS", "Email"][n % 3],
			"location": locations[n % 2], "status": status, "source": "Factura pagada", "send_after": f"{add_days(today(), -n)} 10:00:00",
			"sent_on": f"{add_days(today(), -n)} 10:05:00" if status not in ("Queued", "Skipped") else None,
			"feedback_rating": 2 if status == "Feedback" else None,
			"feedback": "El pedido llegó incompleto, faltaron 2 sacos." if status == "Feedback" else None,
			"skip_reason": "Cliente pidió no recibir mensajes" if status == "Skipped" else None})


BUSINESS_INFO = """Ferretería El Martillo (Grupo El Martillo, Guatemala).
Tiendas: Zona 1 (6a. avenida 12-40, zona 1) y Mixco (Calzada San Juan 25-10, zona 4 de Mixco). Bodega Central en zona 12.
Horario: lunes a viernes 7:30 a 18:00, sábado 7:30 a 13:00, domingo cerrado (Mixco abre domingo 8:00 a 12:00).
Entregas a domicilio: gratis en la capital en compras desde Q1,500; Mixco y Villa Nueva Q50; mismo día si se pide antes de las 11:00.
Devoluciones: 30 días con factura, producto sin usar y en su empaque; cemento y pintura mezclada no tienen devolución.
Crédito: empresas con 6 meses de historial pueden pedir crédito a 30 días (aprueba contabilidad).
Mayoreo: Distribuidora El Martillo atiende constructoras con precio de mayoreo."""


def _ai_employee():
	name = "Sofía"
	if frappe.db.exists("AI Employee", name):
		return
	job = next((j for j in ("Lead qualifier", "Receptionist", "Purchasing and inventory clerk") if frappe.db.exists("AI Job", j)), None) or first("AI Job")
	if not job:
		log("apps: no AI Job records, AI employee skipped")
		return
	make("AI Employee", {"employee_name": name, "job_title": "Asistente comercial", "job": job,
		"supervisor": D.USERS[0][0], "company": company("main"), "enabled": 1, "setup_done": 1, "avatar_color": "#c2410c",
		"job_summary": "Atiende prospectos nuevos, los califica y deja una nota con lo que necesitan.",
		"instructions": "Trabajas para Ferretería El Martillo. Responde siempre en español de Guatemala, de usted, cálida y breve.\n"
			"- Califica cada prospecto nuevo: tipo de obra, volumen, plazo y si es empresa (crédito) o persona.\n"
			"- Deja una nota en el prospecto y propón la siguiente tarea al vendedor asignado.\n"
			"- No prometas descuentos: los descuentos mayores al 5% los aprueba el gerente de tienda.\n\n" + BUSINESS_INFO,
		"daily_limit": 40, "approval_mode": "Ask"})


# --------------------------------------------------------------------------- 9. finish


def step_finish():
	main = company("main")
	frappe.db.set_default("company", main)
	for user in ["Administrator"] + [u[0] for u in D.USERS]:
		frappe.defaults.set_user_default("company", main, user)
	store_photo = photo("store/store-1.jpg", "Company", main, "company_logo")
	if store_photo:
		frappe.db.set_value("Company", main, "company_logo", store_photo, update_modified=False)
	frappe.clear_cache()
	counts = {dt: frappe.db.count(dt, {"docstatus": 1} if dt in ("Sales Invoice", "Purchase Invoice", "Payment Entry") else None)
		for dt in ("Item", "Customer", "Sales Invoice", "Purchase Invoice", "Payment Entry", "Employee", "CRM Lead", "CRM Deal")
		if frappe.db.exists("DocType", dt)}
	log(f"finish: {counts}")
	failed = frappe.db.get_default("qf_demo_seed_failed_parts")
	if failed and failed != "[]":
		log(f"finish: parts that could not be seeded: {failed}")
