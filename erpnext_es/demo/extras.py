"""Demo data, second part: everything the Nov 27 walkthrough touched beyond the basics.

Each part runs inside a savepoint: a part that fails is rolled back, logged and listed in the
step's result, and the other parts still run (a demo site with one gap beats no demo site).
"""

from datetime import date

import frappe
from frappe.utils import add_days, add_months, flt, get_first_day, get_last_day, getdate, nowdate

from erpnext_es.demo import data as D
from erpnext_es.demo.seed import (
	CF,
	MOP_CASH,
	MOP_TRANSFER,
	POS_PROFILES,
	PRICE_BUYING,
	PRICE_RETAIL,
	PRICE_WHOLESALE,
	SUPPLIER_GROUP,
	_address,
	_contact,
	_ean_next,
	_pay,
	_price,
	_set_known,
	_taxes,
	abbr,
	company,
	cost_center,
	dept,
	first,
	history_start,
	log,
	make,
	nit,
	phone,
	photo,
	posted,
	rng,
	slug,
	store_cc,
	today,
	wh,
	wh_cc,
)

FAILED_KEY = "qf_demo_seed_failed_parts"


def part(label, fn, *args):
	frappe.db.savepoint("qf_demo_part")
	try:
		fn(*args)
		frappe.db.commit()
	except Exception:
		frappe.db.rollback(save_point="qf_demo_part")
		failed = frappe.parse_json(frappe.db.get_default(FAILED_KEY) or "[]")
		if label not in failed:
			failed.append(label)
		frappe.db.set_default(FAILED_KEY, frappe.as_json(failed))
		frappe.db.commit()
		log(f"  part '{label}' FAILED: {frappe.get_traceback().strip().splitlines()[-1][:300]}")
		frappe.log_error(title=f"Demo seed part {label} failed")
		return
	failed = frappe.parse_json(frappe.db.get_default(FAILED_KEY) or "[]")
	if label in failed:
		failed.remove(label)
		frappe.db.set_default(FAILED_KEY, frappe.as_json(failed))
	log(f"  part '{label}' ok")


def new_item(code, name, group, uom, cost, price, brand="El Martillo", **extra):
	if brand:
		make("Brand", {"brand": brand}, name=brand)
	if not frappe.db.exists("Item", code):
		item = frappe.new_doc("Item")
		_set_known(item, {"item_code": code, "item_name": name, "item_group": group, "stock_uom": uom,
			"is_stock_item": 1, "include_item_in_manufacturing": 1, "valuation_rate": cost, "description": name,
			"brand": brand, "barcodes": [{"barcode": _ean_next(), "barcode_type": "EAN"}],
			"item_defaults": [{"company": company("main"), "default_warehouse": wh("Bodega Central"), "default_price_list": PRICE_RETAIL}],
			**extra})
		item.insert(ignore_permissions=True)
	if price:
		_price(code, PRICE_RETAIL, price)
		_price(code, PRICE_WHOLESALE, round(price * 0.88, 2))
	if cost:
		_price(code, PRICE_BUYING, cost)
	pic = photo(f"items/{code.lower()}.jpg", "Item", code, "image")
	if pic:
		frappe.db.set_value("Item", code, "image", pic, update_modified=False)
	return code


def supplier(name, **extra):
	if not frappe.db.exists("Supplier", name):
		make("Supplier", {"supplier_name": name, "supplier_group": SUPPLIER_GROUP, "country": "Guatemala",
			"tax_id": nit(name), "supplier_type": "Company", **extra}, name=name)
	return name


def receipt(supplier_name, day, rows, warehouse=None, submit=True, time="08:30:00"):
	"""Purchase Receipt; rows = [(item, qty, rate)]."""
	warehouse = warehouse or wh("Bodega Central")
	pr = frappe.new_doc("Purchase Receipt")
	pr.company = company("main")
	pr.supplier = supplier_name
	posted(pr, day, time)
	pr.set_warehouse = warehouse
	pr.buying_price_list = PRICE_BUYING
	for code, qty, rate in rows:
		pr.append("items", {"item_code": code, "qty": qty, "rate": rate, "warehouse": warehouse,
			"cost_center": cost_center()})
	pr.set_missing_values()
	_taxes(pr, "Purchase Taxes and Charges Template")
	pr.insert(ignore_permissions=True)
	if submit:
		pr.submit()
	return pr


def sell(customer, day, rows, warehouse=None, price_list=PRICE_RETAIL, key="main", time="11:00:00", submit=True, **extra):
	warehouse = warehouse or wh("Bodega Central")
	si = frappe.new_doc("Sales Invoice")
	si.company = company(key)
	si.customer = customer
	posted(si, day, time)
	si.due_date = add_days(day, 30)
	si.update_stock = 1
	si.set_warehouse = warehouse
	si.selling_price_list = price_list
	si.cost_center = extra.pop("cost_center", None) or wh_cc(warehouse, key)
	for code, qty, rate in rows:
		si.append("items", {"item_code": code, "qty": qty, "rate": rate, "price_list_rate": rate, "warehouse": warehouse,
			"cost_center": si.cost_center})
	si.update(extra)
	si.set_missing_values()
	_taxes(si, "Sales Taxes and Charges Template")
	si.insert(ignore_permissions=True)
	if submit:
		si.submit()
	return si


def done_marker(key):
	return frappe.db.get_default(f"qf_demo_part:{key}")


def mark(key):
	frappe.db.set_default(f"qf_demo_part:{key}", nowdate())


# =========================================================================== POS


def step_pos_extras():
	part("loyalty program", _loyalty)
	part("coupon code", _coupon)
	part("held POS orders", _held_orders)


def _loyalty():
	name = "Club El Martillo"
	main = company("main")
	if not frappe.db.exists("Loyalty Program", name):
		expense = frappe.get_cached_value("Company", main, "default_expense_account")
		make("Loyalty Program", {"loyalty_program_name": name, "loyalty_program_type": "Single Tier Program",
			"from_date": history_start(), "auto_opt_in": 1, "company": main, "cost_center": cost_center(),
			"expense_account": expense, "conversion_factor": 0.5, "expiry_duration": 365,
			"collection_rules": [{"tier_name": "Socio", "min_spent": 0, "collection_factor": 100}]}, name=name)
	persons = [c[0] for c in D.CUSTOMERS if c[1] == "Individual"]
	for customer in persons:
		frappe.db.set_value("Customer", customer, "loyalty_program", name, update_modified=False)
	if frappe.db.exists("Loyalty Point Entry", {"loyalty_program": name}):
		return
	for inv in frappe.get_all("Sales Invoice", filters={"customer": ["in", persons], "docstatus": 1, "company": main},
			fields=["name", "customer", "grand_total", "posting_date"]):
		points = int(flt(inv.grand_total) // 100)
		if points <= 0:
			continue
		lpe = frappe.new_doc("Loyalty Point Entry")
		_set_known(lpe, {"loyalty_program": name, "loyalty_program_tier": "Socio", "customer": inv.customer,
			"loyalty_points": points, "purchase_amount": inv.grand_total, "posting_date": inv.posting_date,
			"expiry_date": add_days(inv.posting_date, 365), "company": main, "invoice_type": "Sales Invoice", "invoice": inv.name})
		lpe.flags.ignore_permissions = True
		lpe.db_insert()


def _coupon():
	title = "Cupón MARTILLO10: 10% en compras desde Q500"
	rule = frappe.db.get_value("Pricing Rule", {"title": title})
	if not rule:
		rule = make("Pricing Rule", {"title": title, "apply_on": "Transaction", "price_or_product_discount": "Price",
			"selling": 1, "company": company("main"), "currency": "GTQ", "coupon_code_based": 1, "min_amt": 500,
			"rate_or_discount": "Discount Percentage", "discount_percentage": 10, "apply_discount_on": "Grand Total",
			"valid_from": add_days(today(), -7), "valid_upto": add_days(today(), 60)}).name
	if not frappe.db.exists("Coupon Code", "MARTILLO10"):
		make("Coupon Code", {"coupon_name": "MARTILLO10", "coupon_code": "MARTILLO10", "coupon_type": "Promotional",
			"pricing_rule": rule, "valid_from": add_days(today(), -7), "valid_upto": add_days(today(), 60),
			"maximum_use": 200, "description": "Cupón de redes sociales: 10% de descuento en compras desde Q500."})


def _held_orders():
	if frappe.db.exists("Sales Invoice", {"docstatus": 0, "is_pos": 1}):
		return
	orders = [("Caja Tienda Zona 1", "Roberto Méndez", [("FER-030", 2), ("FER-032", 2), ("FER-033", 1)], "Cliente fue por su carro"),
		("Caja Tienda Zona 1", CF, [("FER-035", 10), ("FER-036", 12)], "Esperando confirmación de entrega"),
		("Caja Tienda Mixco", "Lucía Barrios", [("FER-021", 1), ("FER-022", 1), ("FER-023", 2)], "Pagará con transferencia")]
	for profile, customer, lines, note in orders:
		store = POS_PROFILES[profile]
		si = frappe.new_doc("Sales Invoice")
		si.company = company("main")
		si.customer = customer
		si.is_pos = 1
		si.pos_profile = profile
		si.update_stock = 1
		si.set_warehouse = wh(store)
		si.selling_price_list = PRICE_RETAIL
		si.cost_center = store_cc(store)
		si.remarks = note
		for code, qty in lines:
			price = frappe.db.get_value("Item Price", {"item_code": code, "price_list": PRICE_RETAIL}, "price_list_rate")
			si.append("items", {"item_code": code, "qty": qty, "rate": price, "price_list_rate": price, "warehouse": wh(store)})
		si.set_missing_values()
		_taxes(si, "Sales Taxes and Charges Template")
		si.set("payments", [{"mode_of_payment": MOP_CASH, "amount": 0, "default": 1}])
		si.flags.ignore_mandatory = True
		si.insert(ignore_permissions=True)
		si.db_set("owner", D.CASHIERS[profile], update_modified=False)


# =========================================================================== Inventory

BATCH_ITEMS = [  # code, name, group, uom, cost, price, series, shelf life days
	("FER-060", "Pintura anticorrosiva roja (galón)", "Pinturas", "Galón", 118, 185, "PAR-.YY.-.####", 540),
	("FER-061", "Impermeabilizante acrílico (cubeta 4 L)", "Construcción", "Cubeta", 210, 320, "IMP-.YY.-.####", 365),
]
SERIAL_ITEMS = [  # code, name, cost, price, series, valuation
	("FER-070", "Rotomartillo SDS 800 W", 780, 1195, "RTM-.#####", "FIFO"),
	("FER-071", "Generador eléctrico 3,500 W", 3900, 5600, "GEN-.####", "LIFO"),
]
MA_ITEM = ("FER-072", "Lámina galvanizada calibre 26 x 12 pies", "Construcción", "Unidad", 92, 128)


def step_inventory_extras():
	part("goods in transit", _transit)
	part("material requests", _material_requests)
	part("reorder levels", _reorder_levels)
	part("Tienda Mixco reorder levels", _mixco_reorder_levels)
	part("Tienda Mixco weekend rush", _mixco_rush)
	part("batch, serial and valuation items", _tracked_items)


def _transit():
	from erpnext.stock.doctype.stock_entry.stock_entry import make_stock_in_entry

	transit = first("Warehouse", {"company": company("main"), "warehouse_type": "Transit"})
	if not transit or frappe.db.exists("Stock Entry", {"add_to_transit": 1}):
		return
	for n, (code, qty, days_ago, finish) in enumerate([("FER-017", 30, 6, True), ("FER-030", 12, 1, False)]):
		se = frappe.new_doc("Stock Entry")
		se.stock_entry_type = "Material Transfer"
		se.purpose = "Material Transfer"
		se.company = company("main")
		se.add_to_transit = 1
		posted(se, add_days(today(), -days_ago), "07:15:00")
		se.remarks = "Camión de reparto hacia Tienda Mixco"
		se.append("items", {"item_code": code, "qty": qty, "s_warehouse": wh("Bodega Central"), "t_warehouse": transit})
		se.insert(ignore_permissions=True)
		se.submit()
		if finish:
			se_in = frappe.get_doc(make_stock_in_entry(se.name))
			posted(se_in, add_days(today(), -days_ago), "11:40:00")
			for row in se_in.items:
				row.t_warehouse = wh("Tienda Mixco")
			se_in.insert(ignore_permissions=True)
			se_in.submit()


def _material_requests():
	if frappe.db.exists("Material Request", {"company": company("main")}):
		return
	plans = [("Purchase", [("FER-012", 40), ("FER-039", 25), ("FER-044", 30)], None, True, "Pedido para temporada de lluvias"),
		("Material Transfer", [("FER-027", 60), ("FER-025", 30)], "Tienda Mixco", True, "Tienda Mixco se quedó sin focos"),
		("Purchase", [("FER-035", 400)], None, False, "Borrador: cemento para proyecto Los Álamos")]
	for kind, lines, target, submit, note in plans:
		mr = frappe.new_doc("Material Request")
		mr.material_request_type = kind
		mr.company = company("main")
		mr.transaction_date = add_days(today(), -3)
		mr.schedule_date = add_days(today(), 7)
		if kind == "Material Transfer":
			mr.set_from_warehouse = wh("Bodega Central")
		mr.set_warehouse = wh(target) if target else wh("Bodega Central")
		for code, qty in lines:
			row = {"item_code": code, "qty": qty, "schedule_date": mr.schedule_date, "warehouse": mr.set_warehouse}
			if kind == "Material Transfer":
				row["from_warehouse"] = wh("Bodega Central")
			mr.append("items", row)
		_set_known(mr, {"title": note})
		mr.insert(ignore_permissions=True)
		if submit:
			mr.submit()


def _reorder_levels():
	from erpnext_es.demo.seed import items_by_code

	for code, item in list(items_by_code().items())[:24]:
		doc = frappe.get_doc("Item", code)
		if doc.get("reorder_levels"):
			continue
		doc.append("reorder_levels", {"warehouse": wh("Bodega Central"), "warehouse_reorder_level": item[6] * 30,
			"warehouse_reorder_qty": item[6] * 40, "material_request_type": "Purchase"})
		doc.append("reorder_levels", {"warehouse": wh("Tienda Zona 1"), "warehouse_reorder_level": item[6] * 6,
			"warehouse_reorder_qty": item[6] * 8, "material_request_type": "Transfer"})
		doc.save(ignore_permissions=True)


# Items Tienda Mixco doesn't keep on a reorder level: big-ticket power tools and the 5-gallon
# bucket are ordered by hand when a customer asks.
MIXCO_HAND_ORDERED = {"FER-009", "FER-011", "FER-031"}
# Rush order: Condominio Las Flores (Mixco) bought supplies for its rainy-season repairs at the store.
MIXCO_RUSH = ["FER-035", "FER-036", "FER-038", "FER-017", "FER-030", "FER-020"]


def mixco_levels(item):
	"""(reorder level, reorder qty) at Tienda Mixco for a D.ITEMS row.

	The weekly truck fills each store to max(weight x 12, 6) (seed._restock_stores). Mixco asks for
	a transfer at 60% of that shelf target (a bit before the truck's own 50% trigger, as the store
	sells out faster between trucks), and asks for enough to get back to the target."""
	from math import ceil

	target = max(item[6] * 12, 6)
	level = ceil(target * 0.6)
	return level, max(target - level + item[6] * 2, 4)


def _mixco_reorder_levels():
	from erpnext_es.demo.seed import items_by_code

	store = wh("Tienda Mixco")
	if not frappe.db.exists("Warehouse", store):
		return
	for code, item in items_by_code().items():
		if code in MIXCO_HAND_ORDERED or not frappe.db.exists("Item", code):
			continue
		if frappe.db.exists("Item Reorder", {"parenttype": "Item", "parent": code, "warehouse": store}):
			continue
		level, qty = mixco_levels(item)
		doc = frappe.get_doc("Item", code)
		doc.append("reorder_levels", {"warehouse": store, "warehouse_reorder_level": level,
			"warehouse_reorder_qty": qty, "material_request_type": "Transfer"})
		doc.save(ignore_permissions=True)


def _mixco_rush():
	"""A real sale at Tienda Mixco that leaves a few construction items below their reorder level,
	so the purchasing AI employee has something to ask the warehouse for (sold from what is on the shelf)."""
	from frappe.utils import nowtime

	from erpnext_es.demo.seed import items_by_code

	if done_marker("mixco_rush"):
		return
	store = wh("Tienda Mixco")
	customer = "Condominio Las Flores"
	if not frappe.db.exists("Customer", customer):
		customer = CF
	items = items_by_code()
	rows = []
	for code in MIXCO_RUSH:
		level, _qty = mixco_levels(items[code])
		have = flt(frappe.db.get_value("Bin", {"item_code": code, "warehouse": store}, "actual_qty"))
		keep = max(int(level * 0.4), 1)
		if have > level and have - keep > 0:
			rows.append((code, int(have - keep), _rate(code) or _rate(code, PRICE_RETAIL)))
	if rows:
		# posted now, after every stock movement there, so nothing later in the ledger can go negative
		sell(customer, today(), rows, warehouse=store, price_list=PRICE_WHOLESALE, time=nowtime(),
			cost_center=store_cc("Tienda Mixco"),
			remarks="Compra para reparaciones de temporada de lluvias, recogida en Tienda Mixco")
	mark("mixco_rush")


def mixco_below_level():
	"""Items at Tienda Mixco whose projected quantity is at or below their reorder level."""
	store = wh("Tienda Mixco")
	return frappe.db.sql(
		"""select r.parent as item_code, r.warehouse_reorder_level as level, r.warehouse_reorder_qty as qty,
			ifnull(b.projected_qty, 0) as projected_qty
		from `tabItem Reorder` r
		left join `tabBin` b on b.item_code = r.parent and b.warehouse = r.warehouse
		where r.parenttype = 'Item' and r.warehouse = %s and ifnull(b.projected_qty, 0) <= r.warehouse_reorder_level
		order by r.parent""",
		store,
		as_dict=True,
	)


@frappe.whitelist(methods=["POST"])
def mixco_reorder():
	"""Add Tienda Mixco's reorder levels (and the rush sale) on a site seeded before they existed.

	Safe to run again. System Manager only, and only on demo sites (same guard as the seed):
	    bench --site <site> execute erpnext_es.demo.extras.mixco_reorder
	    POST /api/method/erpnext_es.demo.extras.mixco_reorder   (as Administrator)"""
	from erpnext_es.demo.seed import _guard

	frappe.only_for("System Manager")
	_guard()
	user = frappe.session.user
	frappe.set_user("Administrator")
	frappe.flags.mute_emails = True
	frappe.flags.in_demo_seed = True
	try:
		part("Tienda Mixco reorder levels", _mixco_reorder_levels)
		part("Tienda Mixco weekend rush", _mixco_rush)
	finally:
		frappe.flags.mute_emails = False
		frappe.flags.in_demo_seed = False
		frappe.set_user(user)
	failed = frappe.parse_json(frappe.db.get_default(FAILED_KEY) or "[]")
	return {
		"levels": frappe.db.count("Item Reorder", {"parenttype": "Item", "warehouse": wh("Tienda Mixco")}),
		"below_level": mixco_below_level(),
		"failed": [f for f in failed if f.startswith("Tienda Mixco")],
	}


def _tracked_items():
	if done_marker("tracked_items"):
		return
	if frappe.get_meta("Stock Settings").has_field("enable_serial_and_batch_no_for_item"):
		frappe.db.set_single_value("Stock Settings", "enable_serial_and_batch_no_for_item", 1)
	for code, name, group, uom, cost, price, series, shelf in BATCH_ITEMS:
		new_item(code, name, group, uom, cost, price, brand="Volcán" if group == "Pinturas" else "Pacífico",
			has_batch_no=1, create_new_batch=1, batch_number_series=series, has_expiry_date=1, shelf_life_in_days=shelf)
	for code, name, cost, price, series, method in SERIAL_ITEMS:
		new_item(code, name, "Herramientas eléctricas", "Unidad", cost, price, brand="Herramax",
			has_serial_no=1, serial_no_series=series, valuation_method=method, warranty_period=365)
	code, name, group, uom, cost, price = MA_ITEM
	new_item(code, name, group, uom, cost, price, brand="Acerosa", valuation_method="Moving Average")
	new_item("FER-073", "Lámina galvanizada calibre 28 x 10 pies", group, uom, 74, 104, brand="Acerosa", valuation_method="FIFO")

	herr, acero, pint = D.SUPPLIERS["herr"], D.SUPPLIERS["acero"], D.SUPPLIERS["pint"]
	start = add_days(today(), -50)
	# three buys at rising cost, so FIFO, LIFO and moving average give different costs for the same sale
	for k, bump in enumerate((1.0, 1.06, 1.12)):
		day = add_days(start, k * 12)
		receipt(herr, day, [("FER-070", 4, round(780 * bump, 2)), ("FER-071", 2, round(3900 * bump, 2))])
		receipt(acero, day, [("FER-072", 150, round(92 * bump, 2)), ("FER-073", 150, round(74 * bump, 2))])
	receipt(pint, add_days(start, 5), [("FER-060", 36, 118)])
	receipt(pint, add_days(start, 30), [("FER-060", 24, 121)])
	for k, (customer, rows) in enumerate([("Constructora Los Álamos, S.A.", [("FER-072", 120, 128), ("FER-073", 80, 104)]),
			("Instalaciones Eléctricas Morales", [("FER-070", 2, 1195), ("FER-071", 1, 5600)]),
			("Pinturas y Acabados Pérez", [("FER-060", 12, 185)]),
			("Hotel Casa Antigua", [("FER-071", 1, 5600), ("FER-072", 40, 128)])]):
		sell(customer, add_days(start, 38 + k * 2), rows)
	mark("tracked_items")


# =========================================================================== Manufacturing

MFG_RAW = [  # code, name, uom, cost, price
	("FER-080", "Tubo cuadrado 1 pulgada x 6 m", "Unidad", 85, 120),
	("FER-081", "Electrodo 6013 (libra)", "Libra", 18, 28),
	("FER-082", "Bisagra de pesa 5/8 pulgada", "Unidad", 12, 20),
	("FER-083", "Pasador para portón", "Unidad", 35, 55),
	("FER-084", "Pintura anticorrosiva negra (galón)", "Galón", 110, 175),
]
SUB = ("FER-090", "Marco de portón soldado")
FG = ("FER-091", "Portón metálico 2 x 2 m", 2950)
SUBCON_FG = ("FER-092", "Marco de portón galvanizado")
SERVICE = ("SRV-001", "Servicio de galvanizado")
GALVANIZER = "Galvanizadora Industrial, S.A."
WORKSTATIONS = [("Mesa de corte", 45), ("Soldadura", 60), ("Cabina de pintura", 40), ("Mesa de armado", 35)]
OPERATIONS = [("Corte", "Mesa de corte"), ("Soldadura", "Soldadura"), ("Pintura", "Cabina de pintura"),
	("Armado", "Mesa de armado"), ("Inspección final", "Mesa de armado")]


def step_manufacturing_extras():
	part("workstations, operations, routing", _routing)
	part("multi-level BOM", _boms)
	part("work orders with job cards", _work_orders)
	part("make-to-order and production plan", _make_to_order)
	part("subcontracting", _subcontracting)


def _routing():
	for code, name, uom, cost, price in MFG_RAW:
		new_item(code, name, "Construcción", uom, cost, price, brand="Acerosa")
	new_item(SUB[0], SUB[1], "Construcción", "Unidad", 0, 0, is_purchase_item=0)
	new_item(FG[0], FG[1], "Construcción", "Unidad", 0, FG[2], is_purchase_item=0)
	for ws, rate in WORKSTATIONS:
		make("Workstation", {"workstation_name": ws, "hour_rate": rate, "production_capacity": 1,
			"holiday_list": frappe.db.get_value("Company", company("main"), "default_holiday_list"),
			"working_hours": [{"start_time": "08:00:00", "end_time": "17:00:00"}]}, name=ws)
	for op, ws in OPERATIONS:
		make("Operation", {"__newname": op, "workstation": ws, "description": op}, name=op)
	make("Routing", {"routing_name": "Ruta portón metálico", "operations": [
		{"operation": "Corte", "workstation": "Mesa de corte", "time_in_mins": 30, "sequence_id": 1},
		{"operation": "Soldadura", "workstation": "Soldadura", "time_in_mins": 90, "sequence_id": 2},
		{"operation": "Pintura", "workstation": "Cabina de pintura", "time_in_mins": 60, "sequence_id": 3},
		{"operation": "Armado", "workstation": "Mesa de armado", "time_in_mins": 45, "sequence_id": 4}]}, name="Ruta portón metálico")
	if not frappe.db.exists("Stock Ledger Entry", {"item_code": "FER-080", "is_cancelled": 0}):
		receipt(D.SUPPLIERS["acero"], add_days(today(), -20), [("FER-080", 60, 85), ("FER-081", 40, 18),
			("FER-082", 60, 12), ("FER-083", 20, 35), ("FER-084", 20, 110)])


def _bom(item, rows, operations, extra=None):
	existing = frappe.db.get_value("BOM", {"item": item, "docstatus": 1, "is_default": 1})
	if existing:
		return existing
	bom = frappe.new_doc("BOM")
	bom.item = item
	bom.company = company("main")
	bom.quantity = 1
	bom.is_default = 1
	bom.rm_cost_as_per = "Valuation Rate"
	bom.with_operations = 1 if operations else 0
	for row in rows:
		bom.append("items", row)
	for op, ws, mins in operations:
		bom.append("operations", {"operation": op, "workstation": ws, "time_in_mins": mins})
	bom.update(extra or {})
	bom.insert(ignore_permissions=True)
	bom.submit()
	return bom.name


def _boms():
	sub = _bom(SUB[0], [{"item_code": "FER-080", "qty": 4}, {"item_code": "FER-081", "qty": 2}],
		[("Corte", "Mesa de corte", 30), ("Soldadura", "Soldadura", 90)])
	_bom(FG[0], [{"item_code": SUB[0], "qty": 1, "bom_no": sub}, {"item_code": "FER-084", "qty": 1},
		{"item_code": "FER-082", "qty": 3}, {"item_code": "FER-083", "qty": 1}],
		[("Pintura", "Cabina de pintura", 60), ("Armado", "Mesa de armado", 45), ("Inspección final", "Mesa de armado", 10)])


def _wo(item, qty, start_days, so=None, so_item=None):
	wo = frappe.new_doc("Work Order")
	_set_known(wo, {"production_item": item, "bom_no": frappe.db.get_value("BOM", {"item": item, "is_default": 1, "docstatus": 1}),
		"company": company("main"), "qty": qty, "planned_start_date": f"{add_days(today(), start_days)} 08:00:00",
		"expected_delivery_date": add_days(today(), start_days + 5), "source_warehouse": wh("Bodega Central"),
		"wip_warehouse": wh("Bodega Central"), "fg_warehouse": wh("Bodega Central"), "skip_transfer": 1,
		"sales_order": so, "sales_order_item": so_item})
	# the desk fills these when the BOM is picked; a server-side insert has to ask
	if hasattr(wo, "set_work_order_operations"):
		wo.set_work_order_operations()
	if hasattr(wo, "set_required_items"):
		wo.set_required_items()
	wo.insert(ignore_permissions=True)
	wo.submit()
	return wo


def _finish_job_cards(wo, day, partial=False):
	cards = frappe.get_all("Job Card", filters={"work_order": wo.name, "docstatus": 0}, pluck="name", order_by="sequence_id asc, creation asc")
	for n, name in enumerate(cards):
		jc = frappe.get_doc("Job Card", name)
		if partial and n > 0:
			break
		minutes = int(flt(jc.get("time_required")) or 30)
		start = f"{day} {8 + n * 2:02d}:00:00"
		end = frappe.utils.add_to_date(start, minutes=minutes)
		jc.employee = []
		emp = first("Employee", {"designation": "Bodeguero"})
		if emp and jc.meta.has_field("employee"):
			jc.append("employee", {"employee": emp})
		jc.append("time_logs", {"from_time": start, "to_time": None if partial else end,
			"time_in_mins": 0 if partial else minutes, "completed_qty": 0 if partial else wo.qty})
		if partial:
			jc.save(ignore_permissions=True)
		else:
			jc.save(ignore_permissions=True)
			jc.submit()


def _work_orders():
	from erpnext.manufacturing.doctype.work_order.work_order import make_stock_entry

	if frappe.db.exists("Work Order", {"production_item": SUB[0]}):
		return
	# make to stock, completed: 2 frames, all job cards done
	wo = _wo(SUB[0], 2, -6)
	_finish_job_cards(wo, add_days(today(), -6))
	se = frappe.get_doc(make_stock_entry(wo.name, "Manufacture", 2))
	posted(se, add_days(today(), -5), "16:00:00")
	se.insert(ignore_permissions=True)
	se.submit()
	# in progress: 3 frames, cutting started
	wo2 = _wo(SUB[0], 3, -1)
	_finish_job_cards(wo2, today(), partial=True)


def _make_to_order():
	from erpnext.selling.doctype.sales_order.sales_order import make_work_orders  # noqa: F401  (availability check)

	if frappe.db.exists("Production Plan", {"company": company("main")}):
		return
	so = frappe.new_doc("Sales Order")
	so.company = company("main")
	so.customer = "Condominio Las Flores"
	so.transaction_date = add_days(today(), -2)
	so.delivery_date = add_days(today(), 12)
	so.selling_price_list = PRICE_RETAIL
	so.set_warehouse = wh("Bodega Central")
	so.append("items", {"item_code": FG[0], "qty": 2, "rate": FG[2], "price_list_rate": FG[2], "delivery_date": so.delivery_date,
		"warehouse": wh("Bodega Central")})
	so.po_no = "OC-LF-0457"
	so.set_missing_values()
	_taxes(so, "Sales Taxes and Charges Template")
	so.insert(ignore_permissions=True)
	so.submit()

	pp = frappe.new_doc("Production Plan")
	pp.company = company("main")
	pp.posting_date = today()
	pp.get_items_from = "Sales Order"
	pp.append("sales_orders", {"sales_order": so.name, "sales_order_date": so.transaction_date, "customer": so.customer,
		"grand_total": so.grand_total})
	pp.get_items()
	for row in pp.po_items:
		row.planned_start_date = f"{today()} 08:00:00"
		row.warehouse = wh("Bodega Central")
	pp.for_warehouse = wh("Bodega Central")
	pp.sub_assembly_warehouse = wh("Bodega Central")
	if hasattr(pp, "get_sub_assembly_items"):
		pp.get_sub_assembly_items()
	for row in pp.get("sub_assembly_items") or []:
		row.fg_warehouse = wh("Bodega Central")
	pp.insert(ignore_permissions=True)
	pp.submit()
	# the finished-good work order from the plan, linked to the sales order (make to order)
	wo = _wo(FG[0], 2, 1, so=so.name, so_item=so.items[0].name)
	frappe.db.set_value("Work Order", wo.name, "production_plan", pp.name, update_modified=False)


def _subcontracting():
	from erpnext.buying.doctype.purchase_order.purchase_order import make_subcontracting_order
	from frappe.model.workflow import apply_workflow

	if frappe.db.exists("Subcontracting Order", {"supplier": GALVANIZER}):
		return
	supplier(GALVANIZER)
	sup_wh = f"Galvanizadora Industrial (proveedor) - {abbr('main')}"
	if not frappe.db.exists("Warehouse", sup_wh):
		make("Warehouse", {"warehouse_name": "Galvanizadora Industrial (proveedor)", "company": company("main"),
			"parent_warehouse": first("Warehouse", {"company": company("main"), "is_group": 1})})
	new_item(SUBCON_FG[0], SUBCON_FG[1], "Construcción", "Unidad", 0, 0, is_purchase_item=1, is_sub_contracted_item=1)
	if not frappe.db.exists("Item", SERVICE[0]):
		make("Item", {"item_code": SERVICE[0], "item_name": SERVICE[1], "item_group": "Kits", "stock_uom": "Unidad",
			"is_stock_item": 0, "is_purchase_item": 1, "description": "Galvanizado en caliente de marcos metálicos (por pieza)"})
	fg_bom = _bom(SUBCON_FG[0], [{"item_code": SUB[0], "qty": 1}], [])
	if not frappe.db.exists("Subcontracting BOM", {"finished_good": SUBCON_FG[0]}):
		make("Subcontracting BOM", {"finished_good": SUBCON_FG[0], "finished_good_qty": 1, "finished_good_bom": fg_bom,
			"service_item": SERVICE[0], "service_item_qty": 1, "service_item_uom": "Unidad", "conversion_factor": 1})
	po = frappe.new_doc("Purchase Order")
	po.company = company("main")
	po.supplier = GALVANIZER
	po.is_subcontracted = 1
	po.transaction_date = add_days(today(), -2)
	po.schedule_date = add_days(today(), 8)
	po.set_warehouse = wh("Bodega Central")
	if po.meta.has_field("supplier_warehouse"):
		po.supplier_warehouse = sup_wh
	po.append("items", {"item_code": SERVICE[0], "qty": 2, "rate": 450, "fg_item": SUBCON_FG[0], "fg_item_qty": 2,
		"schedule_date": po.schedule_date, "warehouse": wh("Bodega Central")})
	po.set_missing_values()
	po.insert(ignore_permissions=True)
	if frappe.db.exists("Workflow", {"document_type": "Purchase Order", "is_active": 1}):
		for action in ("Enviar a aprobación", "Aprobar"):
			po.reload()
			apply_workflow(po, action)
	else:
		po.submit()
	sco = frappe.get_doc(make_subcontracting_order(po.name))
	sco.supplier_warehouse = sup_wh
	sco.insert(ignore_permissions=True)
	sco.submit()


# =========================================================================== Quality


def step_quality_extras():
	part("quality procedure, goal, review, non conformance", _quality_management)
	part("lot quarantine with incoming inspection", _quarantine_lot)


def _quality_management():
	proc = "Recepción de mercadería"
	make("Quality Procedure", {"quality_procedure_name": proc, "process_owner": D.USERS[2][0], "processes": [
		{"process_description": "Verificar la orden de compra y la factura del proveedor contra lo recibido."},
		{"process_description": "Inspeccionar una muestra según la plantilla del artículo (peso, humedad, empaque, vencimiento)."},
		{"process_description": "Lotes con observaciones van a Cuarentena hasta que Calidad los libere."},
		{"process_description": "Registrar la recepción y avisar a compras de cualquier diferencia."}]}, name=proc)
	goal = "Cero sacos dañados en recepción"
	make("Quality Goal", {"goal": goal, "procedure": proc, "frequency": "Monthly", "date": "1", "objectives": [
		{"objective": "Sacos de cemento rechazados por humedad", "target": "0", "uom": "Saco"},
		{"objective": "Recepciones inspeccionadas el mismo día", "target": "100", "uom": "Unidad"}]}, name=goal)
	if not frappe.db.exists("Non Conformance", {"procedure": proc}):
		make("Non Conformance", {"subject": "Lote de cemento con sacos húmedos (Cementera del Pacífico)", "procedure": proc,
			"status": "Open", "details": "Se recibieron 8 sacos con humedad visible. Se enviaron a Cuarentena y se pidió nota de crédito.",
			"corrective_action": "Reclamo al proveedor y reposición de los 8 sacos.",
			"preventive_action": "Inspección de humedad obligatoria en cada recepción de cemento; tarimas con plástico."})
		make("Non Conformance", {"subject": "Etiquetas de precio distintas a caja en pinturas", "procedure": proc,
			"status": "Resolved", "details": "Clientes reportaron diferencias entre estantería y caja.",
			"corrective_action": "Reimpresión de etiquetas desde la lista de precios.", "preventive_action": "Revisión semanal de etiquetas."})
	if not frappe.db.exists("Quality Review", {"goal": goal}):
		for months_ago, status, result in ((1, "Failed", "8"), (0, "Open", "")):
			make("Quality Review", {"goal": goal, "procedure": proc, "date": get_first_day(add_months(today(), -months_ago)),
				"status": status, "reviews": [{"objective": "Sacos de cemento rechazados por humedad", "target": "0", "uom": "Saco",
					"status": status if status != "Open" else "Open", "review": f"Resultado del mes: {result}" if result else ""}]})


def _quarantine_lot():
	from erpnext.stock.doctype.quality_inspection_template.quality_inspection_template import get_template_details  # noqa: F401

	code = "FER-061"
	if done_marker("quarantine_lot"):
		return
	params = [("Color uniforme", 0, None, None, "Sí"), ("Envase sellado", 0, None, None, "Sí"),
		("Viscosidad (segundos copa Ford #4)", 1, 40, 60, None), ("Fecha de vencimiento legible", 0, None, None, "Sí")]
	for p, *_r in params:
		make("Quality Inspection Parameter", {"parameter": p}, name=p)
	template = "Recepción de químicos"
	make("Quality Inspection Template", {"quality_inspection_template_name": template,
		"item_quality_inspection_parameter": [{"specification": p, "numeric": n, "min_value": lo, "max_value": hi, "value": v}
			for p, n, lo, hi, v in params]}, name=template)
	frappe.db.set_value("Item", code, {"quality_inspection_template": template, "inspection_required_before_purchase": 1})
	day = add_days(today(), -4)
	pr = receipt(D.SUPPLIERS["cem"], day, [(code, 40, 210)], warehouse=wh("Cuarentena"), submit=False)
	qi = frappe.new_doc("Quality Inspection")
	_set_known(qi, {"inspection_type": "Incoming", "reference_type": "Purchase Receipt", "reference_name": pr.name,
		"item_code": code, "sample_size": 3, "report_date": day, "inspected_by": "Administrator",
		"quality_inspection_template": template, "manual_inspection": 1, "child_row_reference": pr.items[0].name})
	qi.get_item_specification_details()
	for r in qi.readings:
		if r.numeric:
			r.reading_1, r.reading_2, r.reading_3 = "48", "51", "50"
		else:
			r.reading_value = r.value
		r.status = "Accepted"
	qi.status = "Accepted"
	qi.remarks = "Lote liberado: pasa de Cuarentena a Bodega Central."
	qi.insert(ignore_permissions=True)
	qi.submit()
	pr.reload()
	pr.items[0].quality_inspection = qi.name
	pr.save(ignore_permissions=True)
	pr.submit()
	# released after inspection: move most of the lot out of quarantine, keep 6 on hold
	se = frappe.new_doc("Stock Entry")
	se.stock_entry_type = "Material Transfer"
	se.purpose = "Material Transfer"
	se.company = company("main")
	posted(se, add_days(day, 1), "09:00:00")
	se.remarks = f"Liberado por inspección {qi.name}"
	se.append("items", {"item_code": code, "qty": 34, "s_warehouse": wh("Cuarentena"), "t_warehouse": wh("Bodega Central")})
	se.insert(ignore_permissions=True)
	se.submit()
	mark("quarantine_lot")


# =========================================================================== Sales and purchasing documents


def step_sales_extras():
	part("quotation to invoice chain", _sales_chain)
	part("purchase receipts from approved orders", _receipts_from_orders)


def _rate(code, price_list=PRICE_WHOLESALE):
	return frappe.db.get_value("Item Price", {"item_code": code, "price_list": price_list}, "price_list_rate") or 0


def _sales_chain():
	from erpnext.selling.doctype.quotation.quotation import make_sales_order
	from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note
	from erpnext.stock.doctype.delivery_note.delivery_note import make_sales_invoice

	if frappe.db.exists("Quotation", {"company": company("main")}):
		return
	plans = [("Constructora Los Álamos, S.A.", [("FER-035", 120), ("FER-036", 200), ("FER-038", 40)], "full", 14),
		("Inmobiliaria Vista Hermosa, S.A.", [("FER-024", 400), ("FER-025", 40), ("FER-026", 40), ("FER-028", 60)], "delivered", 9),
		("Hotel Casa Antigua", [("FER-030", 20), ("FER-033", 6), ("FER-032", 10)], "ordered", 5),
		("Colegio San José de Mixco", [("FER-027", 120), ("FER-026", 30)], "quoted", 3),
		("Restaurante El Fogón", [("FER-021", 6), ("FER-022", 6), ("FER-020", 2)], "lost", 20)]
	for customer, lines, stage, ago in plans:
		q = frappe.new_doc("Quotation")
		q.company = company("main")
		q.quotation_to = "Customer"
		q.party_name = customer
		q.transaction_date = add_days(today(), -ago)
		q.valid_till = add_days(today(), -ago + 15)
		q.selling_price_list = PRICE_WHOLESALE
		for code, qty in lines:
			q.append("items", {"item_code": code, "qty": qty, "rate": _rate(code), "price_list_rate": _rate(code)})
		q.set_missing_values() if hasattr(q, "set_missing_values") else None
		_taxes(q, "Sales Taxes and Charges Template")
		q.insert(ignore_permissions=True)
		q.submit()
		if stage == "lost":
			q.db_set("status", "Lost")
			continue
		if stage == "quoted":
			continue
		bodega_cc = wh_cc(wh("Bodega Central"))
		so = frappe.get_doc(make_sales_order(q.name))
		so.transaction_date = add_days(today(), -ago + 1)
		so.delivery_date = add_days(today(), -ago + 6)
		so.cost_center = bodega_cc
		for row in so.items:
			row.delivery_date = so.delivery_date
			row.warehouse = wh("Bodega Central")
			row.cost_center = bodega_cc
		so.insert(ignore_permissions=True)
		so.submit()
		if stage == "ordered":
			continue
		dn = frappe.get_doc(make_delivery_note(so.name))
		posted(dn, add_days(today(), -ago + 3), "10:00:00")
		dn.cost_center = bodega_cc
		for row in dn.items:
			row.warehouse = wh("Bodega Central")
			row.cost_center = bodega_cc
		dn.insert(ignore_permissions=True)
		dn.submit()
		if stage == "delivered":
			continue
		si = frappe.get_doc(make_sales_invoice(dn.name))
		posted(si, add_days(today(), -ago + 3), "15:00:00")
		si.due_date = add_days(si.posting_date, 30)
		si.cost_center = bodega_cc
		for row in si.items:
			row.cost_center = bodega_cc
		si.insert(ignore_permissions=True)
		si.submit()
		_pay("Sales Invoice", si.name, add_days(today(), -1))


def _receipts_from_orders():
	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt
	from erpnext.stock.doctype.purchase_receipt.purchase_receipt import make_purchase_invoice

	if frappe.db.exists("Purchase Receipt", {"docstatus": 1, "items": None}) and done_marker("receipts_from_orders"):
		return
	orders = frappe.get_all("Purchase Order", filters={"docstatus": 1, "is_subcontracted": 0, "per_received": ["<", 100],
		"company": company("main")}, pluck="name", order_by="transaction_date asc")
	for n, po in enumerate(orders[:2]):
		pr = frappe.get_doc(make_purchase_receipt(po))
		posted(pr, today(), f"0{8 + n}:00:00")
		if n == 1:  # partial delivery
			for row in pr.items:
				row.qty = max(1, round(row.qty / 2))
				row.received_qty = row.qty
		pr.insert(ignore_permissions=True)
		pr.submit()
		if n == 0:
			pi = frappe.get_doc(make_purchase_invoice(pr.name))
			pi.bill_no = f"FAC-{frappe.generate_hash(length=5).upper()}"
			pi.bill_date = today()
			posted(pi, today(), "12:00:00")
			pi.insert(ignore_permissions=True)
			pi.submit()
	mark("receipts_from_orders")


# =========================================================================== Accounting

USD_SUPPLIER = "Global Tools Supply Inc."
USD_CUSTOMER = "Ferretería La Unión, S.A. de C.V."
USD_RATE = 7.72
ASSETS = [  # item code, name, category, account number, months, cost, purchase date offset (months ago)
	("ACT-001", "Camión de reparto 3.5 toneladas", "Vehículos", "1.2.01.05", 60, 285000, 9),
	("ACT-002", "Computadoras de caja (lote de 4)", "Equipo de cómputo", "1.2.01.04", 36, 22400, 5),
	("ACT-003", "Estanterías metálicas industriales Bodega Central", "Mobiliario y estanterías", "1.2.01.03", 60, 48000, 8),
]


def step_accounting_extras():
	part("USD supplier and export customer", _usd)
	part("fixed assets with depreciation", _assets)
	part("contractor paid by purchase invoice", _contractor)


def _usd_account(kind):
	main = company("main")
	base = frappe.get_cached_value("Company", main, "default_payable_account" if kind == "Payable" else "default_receivable_account")
	parent = frappe.db.get_value("Account", base, "parent_account")
	label = "Proveedores del exterior (USD)" if kind == "Payable" else "Clientes del exterior (USD)"
	name = frappe.db.get_value("Account", {"account_name": label, "company": main})
	if name:
		return name
	acc = frappe.new_doc("Account")
	_set_known(acc, {"account_name": label, "company": main, "parent_account": parent, "account_type": kind,
		"account_currency": "USD", "is_group": 0})
	acc.flags.ignore_root_company_validation = True
	acc.insert(ignore_permissions=True)
	return acc.name


def _usd():
	main = company("main")
	for d in (history_start(), add_days(today(), -30), today()):
		if not frappe.db.exists("Currency Exchange", {"date": d, "from_currency": "USD", "to_currency": "GTQ"}):
			make("Currency Exchange", {"date": d, "from_currency": "USD", "to_currency": "GTQ", "exchange_rate": USD_RATE,
				"for_buying": 1, "for_selling": 1})
	if not frappe.db.exists("Supplier", USD_SUPPLIER):
		make("Supplier", {"supplier_name": USD_SUPPLIER, "supplier_group": SUPPLIER_GROUP, "country": "United States",
			"default_currency": "USD", "supplier_type": "Company", "gt_tax_id_type": "Extranjero",
			"accounts": [{"company": main, "account": _usd_account("Payable")}]}, name=USD_SUPPLIER)
	if not frappe.db.exists("Customer", USD_CUSTOMER):
		make("Customer", {"customer_name": USD_CUSTOMER, "customer_type": "Company", "customer_group": "Empresas",
			"territory": "All Territories", "default_currency": "USD",
			"accounts": [{"company": main, "account": _usd_account("Receivable")}]}, name=USD_CUSTOMER)
		_address("Customer", USD_CUSTOMER, "San Salvador", "+503 2250-7788", "compras@launion.demo.questflows.com")
	if frappe.db.exists("Purchase Invoice", {"supplier": USD_SUPPLIER}):
		return
	pi = frappe.new_doc("Purchase Invoice")
	pi.company = main
	pi.supplier = USD_SUPPLIER
	posted(pi, add_days(today(), -18), "09:00:00")
	pi.currency = "USD"
	pi.conversion_rate = USD_RATE
	pi.bill_no = "INV-88412"
	pi.bill_date = add_days(today(), -20)
	pi.due_date = add_days(today(), 25)
	pi.update_stock = 1
	pi.set_warehouse = wh("Bodega Central")
	for code, qty, usd in (("FER-011", 10, 82.5), ("FER-010", 12, 41.0), ("FER-012", 30, 8.75)):
		pi.append("items", {"item_code": code, "qty": qty, "rate": usd, "warehouse": wh("Bodega Central")})
	pi.set_missing_values()
	pi.insert(ignore_permissions=True)
	pi.submit()
	si = frappe.new_doc("Sales Invoice")
	si.company = main
	si.customer = USD_CUSTOMER
	posted(si, add_days(today(), -10), "10:00:00")
	si.currency = "USD"
	si.conversion_rate = USD_RATE
	si.due_date = add_days(today(), 20)
	si.update_stock = 1
	si.set_warehouse = wh("Bodega Central")
	si.cost_center = wh_cc(wh("Bodega Central"))
	export = frappe.db.get_value("Sales Taxes and Charges Template", {"company": main, "title": ["like", "Exento%"]})
	for code, qty, usd in (("FER-009", 6, 92.0), ("FER-040", 20, 13.5)):
		si.append("items", {"item_code": code, "qty": qty, "rate": usd, "warehouse": wh("Bodega Central"),
			"cost_center": si.cost_center})
	si.set_missing_values()
	if export:
		from erpnext.controllers.accounts_controller import get_taxes_and_charges

		si.taxes_and_charges = export
		si.set("taxes", get_taxes_and_charges("Sales Taxes and Charges Template", export))
	si.remarks = "Exportación a El Salvador"
	si.insert(ignore_permissions=True)
	si.submit()


def _assets():
	from erpnext.assets.doctype.asset.depreciation import post_depreciation_entries

	main = company("main")
	make("Location", {"location_name": "Bodega Central"}, name="Bodega Central")
	acc_dep = frappe.get_cached_value("Company", main, "accumulated_depreciation_account")
	dep_exp = frappe.get_cached_value("Company", main, "depreciation_expense_account")
	for code, name, category, number, months, cost, ago in ASSETS:
		fixed = frappe.db.get_value("Account", {"company": main, "account_number": number})
		make("Asset Category", {"asset_category_name": category, "accounts": [{"company_name": main,
			"fixed_asset_account": fixed, "accumulated_depreciation_account": acc_dep, "depreciation_expense_account": dep_exp}],
			"finance_books": [{"depreciation_method": "Straight Line", "total_number_of_depreciations": months, "frequency_of_depreciation": 1}]},
			name=category)
		if not frappe.db.exists("Item", code):
			make("Item", {"item_code": code, "item_name": name, "item_group": "Kits", "stock_uom": "Unidad", "is_stock_item": 0,
				"is_fixed_asset": 1, "asset_category": category, "description": name})
		if frappe.db.exists("Asset", {"item_code": code}):
			continue
		bought = get_first_day(add_months(today(), -ago))
		asset = frappe.new_doc("Asset")
		_set_known(asset, {"asset_name": name, "item_code": code, "asset_category": category, "company": main,
			"location": "Bodega Central", "purchase_date": bought, "available_for_use_date": bought,
			"is_existing_asset": 1, "gross_purchase_amount": cost, "purchase_amount": cost, "net_purchase_amount": cost, "cost_center": cost_center(),
			"calculate_depreciation": 1, "custodian": first("Employee", {"designation": "Piloto"}) if code == "ACT-001" else None,
			"finance_books": [{"depreciation_method": "Straight Line", "total_number_of_depreciations": months,
				"frequency_of_depreciation": 1, "depreciation_start_date": get_last_day(bought)}]})
		asset.insert(ignore_permissions=True)
		asset.submit()
	post_depreciation_entries(date=today())


def _contractor():
	name = "Juan Carlos Batz (electricista independiente)"
	if not frappe.db.exists("Supplier", name):
		make("Supplier", {"supplier_name": name, "supplier_group": SUPPLIER_GROUP, "country": "Guatemala",
			"supplier_type": "Individual", "tax_id": nit(name)}, name=name)
	if not frappe.db.exists("Item", "SRV-010"):
		make("Item", {"item_code": "SRV-010", "item_name": "Servicio de instalación eléctrica", "item_group": "Kits",
			"stock_uom": "Unidad", "is_stock_item": 0, "is_purchase_item": 1, "description": "Servicios profesionales por obra"})
	if frappe.db.exists("Purchase Invoice", {"supplier": name}):
		return
	for ago, amount, note in ((35, 3200, "Instalación eléctrica Tienda Mixco, fase 1"), (6, 2750, "Cableado de bodega nueva")):
		pi = frappe.new_doc("Purchase Invoice")
		pi.company = company("main")
		pi.supplier = name
		posted(pi, add_days(today(), -ago), "09:00:00")
		pi.bill_no = f"FACE-{63 + ago}"
		pi.bill_date = pi.posting_date
		pi.due_date = add_days(pi.posting_date, 15)
		pi.remarks = note
		pi.append("items", {"item_code": "SRV-010", "qty": 1, "rate": amount, "description": note,
			"expense_account": frappe.get_cached_value("Company", company("main"), "default_expense_account"),
			"cost_center": store_cc("Tienda Mixco")})
		pi.set_missing_values()
		pi.insert(ignore_permissions=True)
		pi.submit()
		if ago > 20:
			_pay("Purchase Invoice", pi.name, add_days(pi.posting_date, 10))


# =========================================================================== CRM


INDUSTRIES = ["Construcción", "Restaurantes", "Tecnología (gerentes de TI)", "Hotelería", "Educación", "Agroindustria"]


def step_crm_extras():
	part("industry segments and customer links", _crm_segments)
	part("dormant customers", _dormant_customers)


def _crm_segments():
	if not frappe.db.exists("DocType", "CRM Industry"):
		return
	for ind in INDUSTRIES:
		make("CRM Industry", {"industry": ind}, name=ind)
	org_industry = {"Constructora Los Álamos, S.A.": "Construcción", "Inmobiliaria Vista Hermosa, S.A.": "Construcción",
		"Hotel Casa Antigua": "Hotelería", "Colegio San José de Mixco": "Educación",
		"Desarrollos Urbanos Cayalá Norte": "Construcción", "Municipalidad de San Juan (proyecto escuelas)": "Educación",
		"Agroindustrias La Ceiba": "Agroindustria", "Clínicas Familiares Santa Elena": "Tecnología (gerentes de TI)"}
	for org, ind in org_industry.items():
		if frappe.db.exists("CRM Organization", org):
			frappe.db.set_value("CRM Organization", org, "industry", ind, update_modified=False)
	extra_orgs = {"Ferretería La Económica": "Construcción", "Constructora Pineda": "Construcción",
		"Arq. Estudio Volcán": "Construcción", "Hotel Las Gravileas": "Hotelería"}
	for n, lead in enumerate(frappe.get_all("CRM Lead", fields=["name", "organization", "job_title"], order_by="creation asc")):
		ind = org_industry.get(lead.organization) or extra_orgs.get(lead.organization) or INDUSTRIES[n % len(INDUSTRIES)]
		if n % 5 == 1:
			ind = "Restaurantes"
		if n % 7 == 3:
			ind = "Tecnología (gerentes de TI)"
			frappe.db.set_value("CRM Lead", lead.name, "job_title", "Gerente de TI", update_modified=False)
		frappe.db.set_value("CRM Lead", lead.name, "industry", ind, update_modified=False)
	for deal in frappe.get_all("CRM Deal", fields=["name", "organization"]):
		if deal.organization in org_industry:
			frappe.db.set_value("CRM Deal", deal.name, "industry", org_industry[deal.organization], update_modified=False)
	# Frappe CRM XT shows a customer's ERPNext purchases on its organization: link the ones that buy from us
	if frappe.get_meta("Customer").has_field("custom_crm_organization"):
		for org in org_industry:
			if frappe.db.exists("Customer", org) and frappe.db.exists("CRM Organization", org):
				frappe.db.set_value("Customer", org, "custom_crm_organization", org, update_modified=False)
	won = frappe.db.get_value("CRM Deal", {"status": ["in", frappe.get_all("CRM Deal Status", {"type": "Won"}, pluck="name")]},
		["name", "organization"], as_dict=True)
	if won and frappe.get_meta("CRM Deal").has_field("erpnext_customer") and frappe.db.exists("Customer", won.organization):
		frappe.db.set_value("CRM Deal", won.name, "erpnext_customer", won.organization, update_modified=False)


# Customers who used to buy on a regular rhythm and stopped, so a "reactivate dormant customers" campaign
# (CRM Purchases audience: not bought in 90 days, or the At risk / Lost segments) has people to reach.
# CRM Purchases rules (default settings): Lost = no purchase in 365 days; At risk = more than
# max(2 x usual interval, 45) days since the last purchase. So the At risk ones last bought 4-10 months
# ago and the Lost ones a little over a year ago. Two have no lead or deal on purpose: the campaign
# page lists them as "left out: no lead or deal".
# name, type, city, contact (first, last), with NIT, every (days), purchases, last bought (days ago), CRM, items
DORMANT = [
	("Constructora Hermanos Coc, S.A.", "Company", "Chimaltenango", ("Esteban", "Coc"), True, 30, 6, 125, "deal",
		[("FER-035", 60), ("FER-036", 90), ("FER-038", 12)]),
	("Ferretería San Cristóbal", "Company", "Mixco", ("Marta", "Yax"), True, 21, 8, 150, "lead",
		[("FER-014", 24), ("FER-016", 40), ("FER-019", 30), ("FER-024", 100)]),
	("Administración Condominio Bosques de San Nicolás", "Company", "Mixco", ("Gloria", "Monzón"), True, 45, 5, 200, "lead",
		[("FER-030", 6), ("FER-026", 10), ("FER-020", 2)]),
	("Mario Tzoc", "Individual", "Villa Nueva", ("Mario", "Tzoc"), False, 28, 5, 240, "lead",
		[("FER-024", 50), ("FER-025", 8), ("FER-001", 1)]),
	("Electricidad y Plomería Ruano", "Company", "Guatemala", ("Rodrigo", "Ruano"), True, 35, 5, 290, None,
		[("FER-021", 4), ("FER-022", 4), ("FER-016", 20)]),
	("Distribuidora de Materiales Santa Fe", "Company", "Cobán", ("Héctor", "Caal"), True, 30, 6, 400, "deal",
		[("FER-035", 80), ("FER-036", 120), ("FER-017", 10)]),
	("Sandra Xicará", "Individual", "Antigua Guatemala", ("Sandra", "Xicará"), False, 40, 4, 380, "lead",
		[("FER-030", 4), ("FER-033", 2), ("FER-032", 3)]),
	("Remodelaciones Galindo", "Company", "San Lucas Sacatepéquez", ("Óscar", "Galindo"), True, 30, 5, 420, None,
		[("FER-038", 10), ("FER-028", 12), ("FER-024", 60)]),
]


def _dormant_mail(name, ctype):
	return f"compras@{slug(name)}.demo.questflows.com" if ctype == "Company" else f"{slug(name)}@demo.questflows.com"


def _dormant_customers():
	from erpnext_es.demo.seed import CG_COMPANY, CG_PERSON, CITY_TERRITORY, ensure_fiscal_years

	oldest = max(row[7] + row[5] * (row[6] - 1) for row in DORMANT) + 10
	ensure_fiscal_years(add_days(today(), -oldest), today())
	for name, ctype, city, (fn, ln), with_nit, every, count, last_ago, crm, lines in DORMANT:
		if not frappe.db.exists("Customer", name):
			make("Customer", {"customer_name": name, "customer_type": ctype,
				"customer_group": CG_COMPANY if ctype == "Company" else CG_PERSON,
				"territory": CITY_TERRITORY.get(city, "Ciudad de Guatemala"),
				"tax_id": nit(name) if with_nit else None}, name=name)
		mail = _dormant_mail(name, ctype)
		_address("Customer", name, city, phone(name), mail)
		_contact("Customer", name, fn, ln, phone(name + "m"), mail)
		if not frappe.db.exists("Sales Invoice", {"customer": name, "docstatus": 1}):
			_dormant_invoices(name, every, count, last_ago, lines)
		if crm:
			_dormant_crm(name, ctype, fn, ln, mail, crm)
	# their purchase stats (segment, last purchase) now, with CRM Purchases' own calculation
	if "crm_purchases" in frappe.get_installed_apps():
		from crm_purchases import stats

		for row in DORMANT:
			stats.recompute(row[0])


def _dormant_invoices(customer, every, count, last_ago, lines):
	r = rng("dormant" + customer)
	for k in range(count):
		# a steady rhythm (a couple of days early or late), the last purchase exactly last_ago days back
		jitter = 0 if k == count - 1 else r.randint(-2, 2)
		day = add_days(today(), -(last_ago + every * (count - 1 - k)) + jitter)
		rows = [(code, max(1, round(qty * r.uniform(0.7, 1.3))), _rate(code) or _rate(code, PRICE_RETAIL))
			for code, qty in lines]
		si = sell(customer, day, rows, price_list=PRICE_WHOLESALE, time="10:30:00", update_stock=0,
			remarks="Compra de obra, entregada desde Bodega Central")
		_pay("Sales Invoice", si.name, add_days(day, r.randint(5, 20)), MOP_TRANSFER)


def _dormant_crm(customer, ctype, fn, ln, mail, kind):
	if "crm" not in frappe.get_installed_apps():
		return
	from erpnext_es.demo.seed import sales_users

	owners = sales_users()
	owner = owners[len(customer) % len(owners)] if owners else None
	mobile = phone(customer + "m")
	org = customer if ctype == "Company" else None
	if org:
		make("CRM Organization", {"organization_name": org, "currency": "GTQ",
			"website": f"https://{slug(org)}.demo.questflows.com"}, name=org)
	if kind == "lead":
		status = "Nurture" if frappe.db.exists("CRM Lead Status", "Nurture") else None
		make("CRM Lead", {"first_name": fn, "last_name": ln, "email": mail, "mobile_no": mobile,
			"organization": org, "job_title": "Propietario" if ctype == "Individual" else "Encargado de compras",
			"status": status, "lead_owner": owner, "lead_temperature": "Cold",
			"company_description": "Cliente que compraba seguido y dejó de comprar."},
			filters={"email": mail})
		return
	if frappe.db.exists("CRM Deal", {"organization": org}):
		return
	status = "Qualification" if frappe.db.exists("CRM Deal Status", "Qualification") else None
	deal = make("CRM Deal", {"organization": org, "status": status, "deal_owner": owner, "currency": "GTQ",
		"exchange_rate": 1, "first_name": fn, "last_name": ln, "email": mail, "mobile_no": mobile,
		"next_step": "Llamar para reactivar: ofrecer precio de mayoreo en cemento y varilla"})
	if frappe.get_meta("CRM Deal").has_field("erpnext_customer"):
		frappe.db.set_value("CRM Deal", deal.name, "erpnext_customer", customer, update_modified=False)


def dormant_summary():
	names = [row[0] for row in DORMANT if frappe.db.exists("Customer", row[0])]
	has_stats = frappe.get_meta("Customer").has_field("crmpu_segment")
	campaigns = None
	if "crm_purchases" in frappe.get_installed_apps():
		from crm_purchases import campaigns
	out = []
	for name in names:
		row = {"customer": name}
		if has_stats:
			row.update(frappe.db.get_value("Customer", name, ["crmpu_segment as segment",
				"crmpu_last_purchase_date as last_purchase", "crmpu_purchase_count as purchases",
				"crmpu_interval_days as every_days"], as_dict=True))
		if campaigns:
			cust = frappe.db.get_value("Customer", name, ["name", "customer_name", "tax_id", "mobile_no", "email_id",
				*[f for f in ("crm_deal", "custom_crm_organization") if frappe.get_meta("Customer").has_field(f)]], as_dict=True)
			match = campaigns.crm_record(cust)
			row["crm"] = f"{match[0]} {match[1]} (via {match[2]})" if match else None
		out.append(row)
	return out


@frappe.whitelist(methods=["POST"])
def dormant_customers():
	"""Add the dormant customers (At risk and Lost, with their old invoices and CRM leads or deals) on a
	site seeded before they existed, and recalculate their purchase stats in CRM Purchases.

	Safe to run again. System Manager only, and only on demo sites (same guard as the seed):
	    bench --site <site> execute erpnext_es.demo.extras.dormant_customers
	    POST /api/method/erpnext_es.demo.extras.dormant_customers   (as Administrator)"""
	from erpnext_es.demo.seed import _guard

	frappe.only_for("System Manager")
	_guard()
	user = frappe.session.user
	frappe.set_user("Administrator")
	frappe.flags.mute_emails = True
	frappe.flags.in_demo_seed = True
	try:
		part("dormant customers", _dormant_customers)
	finally:
		frappe.flags.mute_emails = False
		frappe.flags.in_demo_seed = False
		frappe.set_user(user)
	failed = frappe.parse_json(frappe.db.get_default(FAILED_KEY) or "[]")
	return {"customers": dormant_summary(), "failed": [f for f in failed if f == "dormant customers"]}


# =========================================================================== Projects (Pulse / ERPNext projects)

PROJECTS = [
	("Remodelación Tienda Mixco", -40, 35, "Paola Juárez", [
		("Diseño", [("Levantamiento de medidas", -40, -36, "Done", 100, None), ("Planos y presupuesto", -35, -28, "Done", 100, 0),
			("Aprobación de gerencia", -27, -25, "Done", 100, 1)]),
		("Obra gris", [("Demolición de mostrador viejo", -24, -20, "Done", 100, 2), ("Instalación eléctrica nueva", -19, -6, "In Progress", 70, 3),
			("Piso y paredes", -5, 6, "To Do", 0, 4)]),
		("Acabados y apertura", [("Pintura y rotulación", 7, 14, "Backlog", 0, 5), ("Montaje de estanterías", 10, 18, "Backlog", 0, 5),
			("Inventario inicial y caja", 19, 24, "Backlog", 0, 7), ("Reapertura con promoción", 25, 35, "Backlog", 0, 8)]),
	]),
	("Facturación electrónica y nuevo punto de venta", -25, 20, "Silvia Cifuentes", [
		("Preparación", [("Contrato con certificador FEL", -25, -20, "Done", 100, None), ("Carga de artículos y precios", -19, -10, "Done", 100, 0)]),
		("Pruebas", [("Pruebas de facturas en ambiente de pruebas SAT", -9, -2, "In Review", 90, 1),
			("Capacitación de cajeros", -1, 4, "In Progress", 30, 2), ("Pruebas de notas de crédito", 1, 6, "To Do", 0, 2)]),
		("Salida a producción", [("Cambio a producción", 7, 8, "Backlog", 0, 3), ("Acompañamiento primera semana", 8, 15, "Backlog", 0, 5),
			("Cierre y lecciones aprendidas", 16, 20, "Backlog", 0, 6)]),
	]),
]


def step_projects():
	part("projects with phases, tasks and dependencies", _projects)


def _user_of(full_name):
	return next((u[0] for u in D.USERS if f"{u[1]} {u[2]}" == full_name), "Administrator")


def _projects():
	has_pulse = "pulse" in frappe.get_installed_apps()
	task_meta = frappe.get_meta("Task")
	for title, start, end, lead_name, phases in PROJECTS:
		if frappe.db.exists("Project", {"project_name": title}):
			continue
		team = [u[0] for u in D.USERS[:6]]
		project = make("Project", {"project_name": title, "company": company("main"), "status": "Open",
			"users": [{"user": u} for u in team],
			"expected_start_date": add_days(today(), start), "expected_end_date": add_days(today(), end),
			"percent_complete_method": "Task Progress", "priority": "High", "cost_center": cost_center(),
			"notes": f"Responsable: {lead_name}"})
		tasks = []
		team = [u[0] for u in D.USERS[:6]]
		for p_index, (phase, rows) in enumerate(phases):
			module = None
			if has_pulse and frappe.db.exists("DocType", "Pulse Module"):
				module = make("Pulse Module", {"title": phase, "project": project.name, "lead": _user_of(lead_name),
					"status": "Completed" if all(r[3] == "Done" for r in rows) else ("In Progress" if any(r[3] != "Backlog" for r in rows) else "Planned"),
					"start_date": add_days(today(), rows[0][1]), "due_date": add_days(today(), rows[-1][2])}).name
			for subject, s, e, state, progress, dep in rows:
				values = {"subject": subject, "project": project.name, "exp_start_date": add_days(today(), s),
					"exp_end_date": add_days(today(), e), "progress": progress, "priority": "High" if dep is None or progress < 100 and s < 0 else "Medium",
					"status": {"Done": "Completed", "In Progress": "Working", "In Review": "Pending Review"}.get(state, "Open"),
					"description": f"<p>{subject} — fase {phase}.</p>"}
				if task_meta.has_field("workflow_state"):
					values["workflow_state"] = state
				if dep is not None and dep < len(tasks):
					values["depends_on"] = [{"task": tasks[dep]}]
				task = frappe.new_doc("Task")
				_set_known(task, values)
				task.flags.ignore_validate = state != "Done"
				task.insert(ignore_permissions=True)
				owner = team[len(tasks) % len(team)]
				frappe.db.set_value("Task", task.name, "_assign", frappe.as_json([owner]), update_modified=False)
				if dep is not None and dep < len(tasks) and frappe.db.exists("DocType", "Pulse Dependency"):
					make("Pulse Dependency", {"source_task": tasks[dep], "target_task": task.name, "dependency_type": "Finish-to-Start",
						"source_project": project.name, "target_project": project.name,
						"status": "Resolved" if state == "Done" else "Active"})
				if module:
					make("Pulse Module Task", {"module": module, "task": task.name, "project": project.name})
				tasks.append(task.name)
		if has_pulse and frappe.db.exists("DocType", "Pulse Document"):
			make("Pulse Document", {"title": f"{title}: alcance y acuerdos", "project": project.name, "is_published": 1,
				"content": f"<h2>{title}</h2><p><b>Responsable:</b> {lead_name}</p><h3>Objetivo</h3>"
					"<p>Terminar a tiempo y sin cerrar la tienda más de un fin de semana.</p><h3>Fases</h3><ul>"
					+ "".join(f"<li>{ph}</li>" for ph, _r in phases) + "</ul><h3>Riesgos</h3><ul><li>Lluvias en la obra gris</li>"
					"<li>Entrega tardía de estanterías</li></ul>"})
		try:
			frappe.get_doc("Project", project.name).update_percent_complete()
			frappe.get_doc("Project", project.name).save(ignore_permissions=True)
		except Exception:
			pass


# =========================================================================== HR


def step_hr_extras():
	part("shifts, check-ins and attendance", _attendance)
	part("leave allocations and applications", _leaves)
	part("interviews and job offer", _interviews)
	part("performance appraisal", _appraisals)


def _main_employees():
	return frappe.get_all("Employee", filters={"company": company("main"), "status": "Active"},
		fields=["name", "employee_name", "designation", "department"], order_by="name asc")


def _attendance():
	shift = "Turno tienda"
	if not frappe.db.exists("Shift Type", shift):
		make("Shift Type", {"__newname": shift, "start_time": "08:00:00", "end_time": "17:00:00", "enable_auto_attendance": 0,
			"holiday_list": frappe.db.get_value("Company", company("main"), "default_holiday_list"), "color": "Blue"})
	if frappe.db.exists("Attendance", {"company": company("main")}):
		return
	start = add_days(today(), -14)
	emps = _main_employees()
	for e in emps:
		if not frappe.db.exists("Shift Assignment", {"employee": e.name, "docstatus": 1}):
			sa = make("Shift Assignment", {"employee": e.name, "shift_type": shift, "company": company("main"), "start_date": start,
				"status": "Active"})
			sa.submit()
	holidays = set(str(h) for h in frappe.get_all("Holiday", filters={"parent": frappe.db.get_value("Company", company("main"), "default_holiday_list")}, pluck="holiday_date"))
	for d in range(14, 0, -1):
		day = getdate(add_days(today(), -d))
		if str(day) in holidays:
			continue
		for e in emps:
			r = rng(f"att{e.name}{day}")
			if r.random() < 0.04:
				status = "Absent"
			else:
				status = "Present"
			late = r.random() < 0.12
			if status == "Present" and d <= 5:
				for log_type, hh, mm in (("IN", 8 if late else 7, r.randint(16, 35) if late else r.randint(40, 59)), ("OUT", 17, r.randint(0, 25))):
					ck = frappe.new_doc("Employee Checkin")
					_set_known(ck, {"employee": e.name, "log_type": log_type, "time": f"{day} {hh:02d}:{mm:02d}:00", "shift": shift,
						"device_id": "Reloj Tienda Zona 1", "skip_auto_attendance": 1})
					ck.insert(ignore_permissions=True)
			att = frappe.new_doc("Attendance")
			_set_known(att, {"employee": e.name, "attendance_date": day, "status": status, "company": company("main"),
				"shift": shift, "late_entry": int(late and status == "Present"), "working_hours": 8.5 if status == "Present" else 0})
			att.insert(ignore_permissions=True)
			att.submit()


def _leaves():
	leave = "Vacaciones"
	if not frappe.db.exists("Leave Type", leave):
		make("Leave Type", {"__newname": leave, "leave_type_name": leave, "max_leaves_allowed": 15, "include_holiday": 0,
			"allow_negative": 0}, name=leave)
	year_start, year_end = date(today().year, 1, 1), date(today().year, 12, 31)
	emps = _main_employees()
	for e in emps:
		if not frappe.db.exists("Leave Allocation", {"employee": e.name, "leave_type": leave, "docstatus": 1}):
			la = make("Leave Allocation", {"employee": e.name, "leave_type": leave, "from_date": year_start, "to_date": year_end,
				"new_leaves_allocated": 15, "company": company("main")})
			la.submit()
	if frappe.db.exists("Leave Application", {"leave_type": leave}):
		return
	approver = D.USERS[4][0]
	plans = [(emps[6].name, -20, -16, "Approved", "Viaje familiar a Quetzaltenango"),
		(emps[8].name, 15, 19, "Approved", "Vacaciones de fin de año"),
		(emps[11].name, 22, 26, "Open", "Boda de mi hermana en Cobán")]
	for emp, s, e, status, reason in plans:
		app = frappe.new_doc("Leave Application")
		_set_known(app, {"employee": emp, "leave_type": leave, "from_date": add_days(today(), s), "to_date": add_days(today(), e),
			"posting_date": add_days(today(), min(s, 0) - 5), "status": status, "description": reason, "leave_approver": approver,
			"company": company("main"), "follow_via_email": 0})
		app.flags.ignore_permissions = True
		app.insert(ignore_permissions=True)
		if status == "Approved":
			app.submit()


def _interviews():
	opening = frappe.db.get_value("Job Opening", {"designation": "Vendedor", "company": company("main")})
	if not opening:
		return
	itype = "Entrevista presencial"
	skills = ["Atención al cliente", "Conocimiento de productos de ferretería", "Manejo de caja"]
	for sk in skills:
		make("Skill", {"skill_name": sk}, name=sk)
	if not frappe.db.exists("Interview Type", itype):
		doc = frappe.new_doc("Interview Type")
		doc.name = itype
		_set_known(doc, {"description": "Entrevista en tienda con el gerente",
			"expected_skill_set": [{"skill": sk, "description": sk} for sk in skills]})
		doc.flags.name_set = True
		doc.insert(ignore_permissions=True, set_name=itype)
	if frappe.db.exists("Interview", {"job_opening": opening}):
		return
	interviewer = D.USERS[3][0]
	for n, applicant in enumerate(frappe.get_all("Job Applicant", filters={"job_title": opening, "status": ["in", ["Shortlisted", "Accepted"]]},
			fields=["name", "applicant_name", "status"], order_by="creation asc")):
		when = add_days(today(), -6 if applicant.status == "Accepted" else 2 + n)
		iv = frappe.new_doc("Interview")
		_set_known(iv, {"job_applicant": applicant.name, "job_opening": opening, "interview_type": itype, "designation": "Vendedor",
			"scheduled_on": when, "from_time": f"{10 + n}:00:00", "to_time": f"{10 + n}:45:00",
			"status": "Cleared" if applicant.status == "Accepted" else "Pending", "expected_average_rating": 0.7,
			"interview_details": [{"interviewer": interviewer}],
			"interview_summary": "Buena actitud de servicio, conoce plomería básica." if applicant.status == "Accepted" else None})
		iv.flags.ignore_mandatory = True
		iv.insert(ignore_permissions=True)
		if applicant.status == "Accepted" and not frappe.db.exists("Job Offer", {"job_applicant": applicant.name}):
			offer = make("Job Offer", {"job_applicant": applicant.name, "applicant_name": applicant.applicant_name,
				"status": "Accepted", "offer_date": add_days(today(), -3), "designation": "Vendedor", "company": company("main"),
				"offer_terms": [{"offer_term": "Salario mensual", "value": "Q5,000 + bonificación incentivo Q250"}] if frappe.db.exists("Offer Term", "Salario mensual") else []})
			try:
				offer.submit()
			except Exception:
				frappe.clear_last_message()


def _appraisals():
	kras = [("Metas de venta", 50), ("Atención al cliente", 30), ("Puntualidad y orden", 20)]
	for k, _w in kras:
		make("KRA", {"title": k}, name=k)
	template = "Evaluación de vendedores"
	make("Appraisal Template", {"template_title": template, "description": "Evaluación semestral del equipo de ventas",
		"goals": [{"key_result_area": k, "per_weightage": w} for k, w in kras]}, name=template)
	cycle_name = f"Evaluación {today().year} - segundo semestre"
	if frappe.db.exists("Appraisal Cycle", cycle_name):
		return
	sellers = [e for e in _main_employees() if e.designation in ("Vendedor", "Cajero")]
	cycle = make("Appraisal Cycle", {"cycle_name": cycle_name, "company": company("main"), "start_date": date(today().year, 7, 1),
		"end_date": date(today().year, 12, 31), "kra_evaluation_method": "Manual Rating", "status": "Not Started",
		"appraisees": [{"employee": e.name, "appraisal_template": template} for e in sellers]}, name=cycle_name)
	cycle.reload()
	cycle.status = "In Progress"
	cycle.save(ignore_permissions=True)
	for n, e in enumerate(sellers[:3]):
		if frappe.db.exists("Appraisal", {"employee": e.name, "appraisal_cycle": cycle_name}):
			continue
		ap = frappe.new_doc("Appraisal")
		_set_known(ap, {"employee": e.name, "company": company("main"), "appraisal_cycle": cycle_name, "appraisal_template": template,
			"rate_goals_manually": 1, "remarks": ["Superó la meta de octubre.", "Muy buena atención, mejorar puntualidad.", "En proceso."][n]})
		ap.insert(ignore_permissions=True)
		for row in ap.get("appraisal_kra") or []:
			row.score = [4, 3.5, 3][n] if hasattr(row, "score") else None
		ap.save(ignore_permissions=True)


# =========================================================================== Vista


def step_vista():
	if "vista" not in frappe.get_installed_apps():
		return
	part("Vista dashboards and weekly report", _vista)


def _vista():
	from vista import starters

	made = {}
	for starter in ("executive", "retail", "receivables", "purchasing", "sales_forecast"):
		try:
			existing = frappe.db.get_value("Vista Dashboard", {"description": ["like", f"%{starter}%"]})
			if existing:
				continue
			result = starters.create_from_starter(starter, lang="es")
			made[starter] = result.get("slug") if isinstance(result, dict) else result
		except Exception:
			frappe.clear_last_message()
			log(f"  vista starter {starter} not created: {frappe.get_traceback().strip().splitlines()[-1][:200]}")
	for name in frappe.get_all("Vista Dashboard", filters={"is_published": 0}, pluck="name"):
		frappe.db.set_value("Vista Dashboard", name, "is_published", 1)
	slug = made.get("retail") or made.get("executive") or first("Vista Dashboard")
	if slug and not frappe.db.exists("Vista Report Schedule", {"dashboard": slug}):
		from vista import schedules

		try:
			schedules.save_schedule({"slug": slug, "enabled": 1, "frequency": "Weekly", "day_of_week": "Monday",
				"send_time": "07:00:00", "language": "Spanish", "include_summary": 1,
				"recipients": ["Administrator", D.USERS[4][0]]})
		except Exception:
			make("Vista Report Schedule", {"dashboard": slug, "enabled": 1, "frequency": "Weekly", "day_of_week": "Monday",
				"send_time": "07:00:00", "language": "Spanish", "recipients": [{"user": "Administrator"}, {"user": D.USERS[4][0]}]})
