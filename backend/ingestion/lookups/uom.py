"""
lookups/uom.py — SAP Unit of Measure mappings

SAP uses its own internal UoM codes that differ from SI units.
These are the codes you'll actually see in MB51/ME2M exports.

Source: SAP Help documentation + real-world export experience.
We map to our ActivityUnit choices. Unknown codes get flagged.

Conversion factors: to normalize everything to a base unit.
Fuel → liters
Mass → kg
Energy → kWh
"""

# SAP UoM code → (our ActivityUnit, conversion_factor_to_base)
# Base units: liters for liquid fuel, kg for solid/gas, kWh for energy
SAP_UOM_MAP = {
    # Liquid volumes → liters
    'L':    ('liters', 1.0),
    'LT':   ('liters', 1.0),    # alternate SAP code for liter
    'ML':   ('liters', 0.001),
    'GAL':  ('liters', 3.78541),  # US gallon
    'GL':   ('liters', 3.78541),  # SAP code for gallon
    'M3':   ('m3', 1.0),          # cubic meter — keep as m3, not converted to liters
    'CM3':  ('liters', 0.001),

    # Mass → kg
    'KG':   ('kg', 1.0),
    'G':    ('kg', 0.001),
    'MG':   ('kg', 0.000001),
    'TO':   ('tonnes', 1.0),      # metric tonne in SAP
    'T':    ('tonnes', 1.0),
    'LB':   ('kg', 0.453592),
    'OZ':   ('kg', 0.0283495),

    # Energy → kWh
    'KWH':  ('kWh', 1.0),
    'MWH':  ('kWh', 1000.0),
    'GJ':   ('kWh', 277.778),
    'MJ':   ('kWh', 0.277778),
    'BTU':  ('kWh', 0.000293071),
    'MMBTU': ('kWh', 293.071),
}

# SAP Movement Types relevant to fuel/procurement consumption
# 101 = Goods Receipt — this is INBOUND stock, NOT consumption
# 201 = Goods Issue to Cost Center — this IS consumption (Scope 1 relevant)
# 261 = Goods Issue to Production Order — consumption
# 541 = Transfer Posting — neither inbound nor outbound, just movement

CONSUMPTION_MOVEMENT_TYPES = {'201', '261', '551', '601'}
RECEIPT_MOVEMENT_TYPES = {'101', '501', '521'}
TRANSFER_MOVEMENT_TYPES = {'301', '311', '541'}

# Materials that indicate fuel (Scope 1 combustion)
# In real SAP, you'd query the material master. We use description heuristics.
FUEL_KEYWORDS = [
    'diesel', 'petrol', 'gasoline', 'hsd', 'furnace oil', 'lng', 'lpg',
    'cng', 'natural gas', 'fuel oil', 'kerosene', 'aviation fuel', 'atf',
    'coal', 'wood', 'biomass', 'fuel'
]

def classify_sap_material(material_desc: str) -> str:
    """
    Infer emission category from material description.
    Returns Category choice string.
    In production: this would use the material master + commodity code.
    """
    desc = material_desc.lower()
    for keyword in FUEL_KEYWORDS:
        if keyword in desc:
            return 'FUEL_COMBUSTION'
    return 'PURCHASED_GOODS'
