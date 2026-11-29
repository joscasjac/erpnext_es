"""Fixed demo data: Grupo El Martillo, a hardware store chain in Guatemala. All names are made up."""

PARENT = ("Grupo El Martillo, S.A.", "GEM")
MAIN = ("Ferretería El Martillo, S.A.", "FEM")  # stores and main warehouse; created by the setup wizard
WHOLESALE = ("Distribuidora El Martillo, S.A.", "DEM")  # wholesale, sells to the stores
SERVICES = ("Servicios El Martillo, S.A.", "SEM")  # deliveries and installations

# (warehouse name, company key, is quarantine)
WAREHOUSES = [
	("Bodega Central", "main", 0),
	("Tienda Zona 1", "main", 0),
	("Tienda Mixco", "main", 0),
	("Cuarentena", "main", 1),
	("Bodega Distribuidora", "wholesale", 0),
]

ITEM_GROUPS = [
	"Herramientas manuales",
	"Herramientas eléctricas",
	"Tornillería y fijación",
	"Plomería",
	"Electricidad",
	"Pinturas",
	"Construcción",
	"Jardinería",
	"Seguridad industrial",
	"Kits",
]

# code, name, group, uom, cost, price, daily demand weight, supplier key
ITEMS = [
	("FER-001", "Martillo de uña 16 oz", "Herramientas manuales", "Unidad", 52, 85, 3, "herr"),
	("FER-002", "Desarmador Phillips #2", "Herramientas manuales", "Unidad", 14, 25, 4, "herr"),
	("FER-003", "Juego de desarmadores 6 piezas", "Herramientas manuales", "Unidad", 58, 95, 2, "herr"),
	("FER-004", "Alicate universal 8 pulgadas", "Herramientas manuales", "Unidad", 39, 65, 2, "herr"),
	("FER-005", "Llave ajustable 10 pulgadas", "Herramientas manuales", "Unidad", 55, 90, 2, "herr"),
	("FER-006", "Cinta métrica 5 m", "Herramientas manuales", "Unidad", 26, 45, 4, "herr"),
	("FER-007", "Nivel de aluminio 24 pulgadas", "Herramientas manuales", "Unidad", 68, 110, 1, "herr"),
	("FER-008", "Serrucho 20 pulgadas", "Herramientas manuales", "Unidad", 57, 95, 1, "herr"),
	("FER-009", "Taladro percutor 1/2 pulgada 650 W", "Herramientas eléctricas", "Unidad", 430, 650, 1, "herr"),
	("FER-010", "Esmeriladora angular 4-1/2 pulgadas", "Herramientas eléctricas", "Unidad", 345, 520, 1, "herr"),
	("FER-011", "Sierra circular 7-1/4 pulgadas", "Herramientas eléctricas", "Unidad", 680, 995, 1, "herr"),
	("FER-012", "Juego de brocas 13 piezas", "Herramientas eléctricas", "Unidad", 72, 120, 2, "herr"),
	("FER-013", "Tornillo para tablayeso 1 pulgada (caja 100)", "Tornillería y fijación", "Caja", 19, 35, 5, "imp"),
	("FER-014", "Clavo de acero 2 pulgadas (libra)", "Tornillería y fijación", "Libra", 7, 12, 8, "imp"),
	("FER-015", "Tarugo plástico 1/4 pulgada (bolsa 100)", "Tornillería y fijación", "Bolsa", 13, 25, 4, "imp"),
	("FER-016", "Perno hexagonal 3/8 x 2 pulgadas", "Tornillería y fijación", "Unidad", 1.8, 3.5, 10, "imp"),
	("FER-017", "Tubo PVC 1/2 pulgada x 6 m", "Plomería", "Unidad", 24, 38, 6, "plas"),
	("FER-018", "Tubo PVC 4 pulgadas drenaje x 6 m", "Plomería", "Unidad", 140, 210, 2, "plas"),
	("FER-019", "Codo PVC 1/2 pulgada", "Plomería", "Unidad", 1.5, 3, 12, "plas"),
	("FER-020", "Pegamento PVC 1/4 galón", "Plomería", "Unidad", 46, 75, 3, "plas"),
	("FER-021", "Llave de chorro 1/2 pulgada", "Plomería", "Unidad", 33, 55, 3, "plas"),
	("FER-022", "Sifón para lavamanos", "Plomería", "Unidad", 27, 45, 2, "plas"),
	("FER-023", "Cinta teflón", "Plomería", "Unidad", 2.5, 5, 10, "plas"),
	("FER-024", "Cable THHN calibre 12 (metro)", "Electricidad", "Metro", 4, 6.5, 25, "elec"),
	("FER-025", "Tomacorriente doble", "Electricidad", "Unidad", 12, 22, 5, "elec"),
	("FER-026", "Interruptor sencillo", "Electricidad", "Unidad", 10, 18, 5, "elec"),
	("FER-027", "Foco LED 9 W", "Electricidad", "Unidad", 11, 20, 8, "elec"),
	("FER-028", "Caja rectangular metálica", "Electricidad", "Unidad", 3.2, 6, 6, "elec"),
	("FER-029", "Clavija macho 15 A", "Electricidad", "Unidad", 6, 12, 3, "elec"),
	("FER-030", "Pintura látex blanca (galón)", "Pinturas", "Galón", 105, 165, 4, "pint"),
	("FER-031", "Pintura látex blanca (cubeta 5 galones)", "Pinturas", "Cubeta", 480, 750, 1, "pint"),
	("FER-032", "Brocha 3 pulgadas", "Pinturas", "Unidad", 12, 22, 4, "pint"),
	("FER-033", "Rodillo 9 pulgadas con bandeja", "Pinturas", "Unidad", 38, 65, 2, "pint"),
	("FER-034", "Thinner (galón)", "Pinturas", "Galón", 38, 60, 2, "pint"),
	("FER-035", "Cemento gris 42.5 kg", "Construcción", "Saco", 68, 82, 15, "cem"),
	("FER-036", "Varilla de hierro 3/8 pulgada x 6 m", "Construcción", "Unidad", 33, 42, 12, "acero"),
	("FER-037", "Block de concreto 15x20x40", "Construcción", "Unidad", 4.2, 5.5, 40, "cem"),
	("FER-038", "Alambre de amarre (libra)", "Construcción", "Libra", 6, 9, 6, "acero"),
	("FER-039", "Manguera 1/2 pulgada 15 m", "Jardinería", "Unidad", 75, 120, 1, "imp"),
	("FER-040", "Pala cuadrada", "Jardinería", "Unidad", 58, 95, 1, "herr"),
	("FER-041", "Machete 22 pulgadas", "Jardinería", "Unidad", 33, 55, 2, "herr"),
	("FER-042", "Guantes de cuero", "Seguridad industrial", "Par", 20, 35, 3, "imp"),
	("FER-043", "Lentes de seguridad", "Seguridad industrial", "Unidad", 14, 25, 2, "imp"),
	("FER-044", "Casco de seguridad", "Seguridad industrial", "Unidad", 36, 60, 1, "imp"),
]

# Made in-house (BOM + work order): code, name, group, uom, price, [(component, qty)]
MANUFACTURED = (
	"FER-050",
	"Extensión eléctrica 10 m armada",
	"Electricidad",
	"Unidad",
	95,
	[("FER-024", 20), ("FER-025", 1), ("FER-029", 1)],
)

# Product bundles (non-stock parent): code, name, price, [(component, qty)]
BUNDLES = [
	("KIT-001", "Kit de pintura básica", 230, [("FER-030", 1), ("FER-032", 1), ("FER-033", 1)]),
	("KIT-002", "Kit de plomería para lavamanos", 165, [("FER-021", 1), ("FER-022", 1), ("FER-023", 2), ("FER-020", 1)]),
]

SUPPLIERS = {
	"herr": "Herramientas Industriales GT, S.A.",
	"imp": "Importadora Ferretera del Sur, S.A.",
	"plas": "Plásticos y Tuberías de Guatemala, S.A.",
	"elec": "Eléctrica Centroamericana, S.A.",
	"pint": "Pinturas Volcán, S.A.",
	"cem": "Cementera del Pacífico, S.A.",
	"acero": "Aceros del Norte, S.A.",
	"roca": "Materiales de Construcción La Roca, S.A.",
}

CUSTOMERS = [
	# name, type, group key, city
	("Constructora Los Álamos, S.A.", "Company", "empresa", "Guatemala"),
	("Inmobiliaria Vista Hermosa, S.A.", "Company", "empresa", "Guatemala"),
	("Hotel Casa Antigua", "Company", "empresa", "Antigua Guatemala"),
	("Colegio San José de Mixco", "Company", "empresa", "Mixco"),
	("Taller Mecánico El Rayo", "Company", "empresa", "Villa Nueva"),
	("Condominio Las Flores", "Company", "empresa", "Mixco"),
	("Restaurante El Fogón", "Company", "empresa", "Guatemala"),
	("Pinturas y Acabados Pérez", "Company", "empresa", "Guatemala"),
	("Carpintería Hermanos García", "Company", "empresa", "San Lucas Sacatepéquez"),
	("Instalaciones Eléctricas Morales", "Company", "empresa", "Guatemala"),
	("Fontanería Rápida", "Company", "empresa", "Villa Nueva"),
	("Jardines del Valle", "Company", "empresa", "Santa Catarina Pinula"),
	("Roberto Méndez", "Individual", "persona", "Guatemala"),
	("Lucía Barrios", "Individual", "persona", "Mixco"),
	("José Ajcip", "Individual", "persona", "Chimaltenango"),
	("Ana María Castañeda", "Individual", "persona", "Guatemala"),
	("Mario Xol", "Individual", "persona", "Cobán"),
	("Gabriela Monterroso", "Individual", "persona", "Mixco"),
]

FIRST = ["Carlos", "María", "José", "Ana", "Luis", "Sofía", "Jorge", "Lucía", "Pedro", "Andrea",
		"Miguel", "Gabriela", "Juan", "Karla", "Diego", "Paola", "Fernando", "Silvia", "Óscar", "Rosa"]
LAST = ["Pérez", "López", "García", "Hernández", "Morales", "Ramírez", "Castillo", "Ajú", "Xol", "Barrios",
		"Monterroso", "Cifuentes", "Chávez", "Juárez", "Cojulún", "Estrada", "Orellana", "Sic", "Tzul", "Mejía"]

# HR: department, designation, first, last, gender, monthly salary, company key
EMPLOYEES = [
	("Administración", "Gerente General", "Ricardo", "Monterroso", "Male", 18000, "main"),
	("Administración", "Contador", "Silvia", "Cifuentes", "Female", 9500, "main"),
	("Administración", "Auxiliar Administrativo", "Karla", "Estrada", "Female", 4800, "main"),
	("Compras", "Jefe de Compras", "Fernando", "Orellana", "Male", 9000, "main"),
	("Ventas", "Gerente de Tienda", "Paola", "Juárez", "Female", 8500, "main"),
	("Ventas", "Gerente de Tienda", "Óscar", "Chávez", "Male", 8500, "main"),
	("Ventas", "Vendedor", "Carlos", "Pérez", "Male", 4500, "main"),
	("Ventas", "Vendedor", "María", "López", "Female", 4500, "main"),
	("Ventas", "Vendedor", "Diego", "Ramírez", "Male", 4300, "main"),
	("Ventas", "Cajero", "Andrea", "Sic", "Female", 4100, "main"),
	("Ventas", "Cajero", "Rosa", "Tzul", "Female", 4100, "main"),
	("Bodega", "Bodeguero", "Luis", "Ajú", "Male", 4000, "main"),
	("Bodega", "Bodeguero", "Pedro", "Xol", "Male", 4000, "main"),
	("Bodega", "Piloto", "Jorge", "Cojulún", "Male", 4400, "main"),
	("Ventas", "Vendedor", "Miguel", "Hernández", "Male", 5200, "wholesale"),
]

# Demo users (no password: set one from the user list to sign in as them)
USERS = [
	("carlos.perez@demo.questflows.com", "Carlos", "Pérez", ["Sales User", "Sales Manager"]),
	("maria.lopez@demo.questflows.com", "María", "López", ["Sales User"]),
	("fernando.orellana@demo.questflows.com", "Fernando", "Orellana", ["Purchase User", "Purchase Manager", "Stock User", "Jefe de Compras"]),
	("paola.juarez@demo.questflows.com", "Paola", "Juárez", ["Sales Manager", "Stock User", "Gerente de Operaciones"]),
	("ricardo.monterroso@demo.questflows.com", "Ricardo", "Monterroso", ["System Manager", "Accounts Manager", "Gerente General", "HR Manager"]),
	("silvia.cifuentes@demo.questflows.com", "Silvia", "Cifuentes", ["Accounts Manager", "Accounts User", "Director Financiero"]),
	("andrea.sic@demo.questflows.com", "Andrea", "Sic", ["Sales User", "Stock User"]),
	("rosa.tzul@demo.questflows.com", "Rosa", "Tzul", ["Sales User", "Stock User"]),
	("karla.estrada@demo.questflows.com", "Karla", "Estrada", ["HR User", "HR Manager", "Projects User"]),
]

# Cashier per register: POS profile -> user email
CASHIERS = {"Caja Tienda Zona 1": "andrea.sic@demo.questflows.com", "Caja Tienda Mixco": "rosa.tzul@demo.questflows.com"}

# Made-up brands per supplier key (Vista shows revenue by brand)
BRANDS = {"herr": "Herramax", "imp": "Fijatodo", "plas": "Tubomax", "elec": "Lumina", "pint": "Volcán",
	"cem": "Pacífico", "acero": "Acerosa", None: "El Martillo"}

# Purchase order approval tiers (grand total in GTQ): state, role, upper limit
PO_TIERS = [
	("Pendiente Jefe de Compras", "Jefe de Compras", 10000),
	("Pendiente Gerente de Operaciones", "Gerente de Operaciones", 50000),
	("Pendiente Gerente General", "Gerente General", 100000),
	("Pendiente Director Financiero", "Director Financiero", None),
]

GT_HOLIDAYS = [
	("01-01", "Año Nuevo"),
	("05-01", "Día del Trabajo"),
	("06-30", "Día del Ejército"),
	("09-15", "Día de la Independencia"),
	("10-20", "Día de la Revolución"),
	("11-01", "Día de Todos los Santos"),
	("12-24", "Nochebuena (medio día)"),
	("12-25", "Navidad"),
	("12-31", "Fin de año (medio día)"),
]

CRM_ORGS = [
	("Constructora Los Álamos, S.A.", "51-200", 12000000),
	("Inmobiliaria Vista Hermosa, S.A.", "11-50", 6500000),
	("Hotel Casa Antigua", "51-200", 9000000),
	("Colegio San José de Mixco", "51-200", 4000000),
	("Desarrollos Urbanos Cayalá Norte", "201-500", 45000000),
	("Municipalidad de San Juan (proyecto escuelas)", "201-500", 20000000),
	("Agroindustrias La Ceiba", "51-200", 15000000),
	("Clínicas Familiares Santa Elena", "11-50", 3000000),
]

REVIEWS = [
	(5, "Excelente atención, encontré todo para remodelar mi baño y me ayudaron a escoger la tubería.", "Positive"),
	(5, "Siempre tienen cemento y varilla, y la entrega a domicilio llegó el mismo día.", "Positive"),
	(4, "Buenos precios en pintura. La fila en caja estaba un poco larga el sábado.", "Positive"),
	(5, "Don Luis en bodega muy amable, me cargó los sacos al carro.", "Positive"),
	(3, "Tienen variedad, pero no había el taladro que buscaba y tuve que esperar una semana.", "Mixed"),
	(2, "Me cobraron un precio distinto al de la estantería. Lo corrigieron pero me tardaron.", "Negative"),
	(4, "La mezcla de pintura a la medida quedó perfecta, el color exacto.", "Positive"),
	(1, "Pedí entrega para las 8 y llegó a las 2 de la tarde, sin aviso. Perdí el día de trabajo del albañil.", "Negative"),
	(5, "La mejor ferretería de Mixco, el personal sabe de lo que habla.", "Positive"),
	(3, "Bien en general, el parqueo es pequeño.", "Mixed"),
	(4, "Me asesoraron para la instalación eléctrica de mi local. Recomendado.", "Positive"),
	(2, "El cajero no sabía cómo hacer la factura con mi NIT y tuve que esperar al gerente.", "Negative"),
	(5, "Precios de mayoreo muy buenos para constructores. Gracias por el crédito a 30 días.", "Positive"),
	(4, "Rápidos y ordenados. Ojalá abrieran más temprano los domingos.", "Positive"),
]
