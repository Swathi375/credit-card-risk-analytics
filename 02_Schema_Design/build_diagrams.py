"""Generates star_schema.drawio (editable in draw.io), star_schema.png and architecture.png."""
from pathlib import Path
from xml.sax.saxutils import escape
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

HERE = Path(__file__).resolve().parent
T = {  # name: (x, y, colour, rows)
 "DimDate": (40, 40, "#dae8fc", ["PK DateKey INT (YYYYMMDD)", "FullDate DATE", "DayOfMonth, DayName", "MonthNumber, MonthName, MonthShort",
                                 "YearMonth CHAR(7)", "Quarter, QuarterName, Year", "IsMonthEnd, IsWeekend", "Role-playing: Statement / Observation"]),
 "DimRepaymentStatus": (40, 420, "#dae8fc", ["PK RepaymentStatusKey INT", "StatusCode SMALLINT (-2..8)", "StatusDescription", "StatusGroup", "IsDelinquent BIT", "Static reference, SCD Type 0"]),
 "FactMonthlyStatement": (430, 160, "#ffe6cc", ["PK StatementFactID BIGINT", "FK DateKey", "FK CustomerKey", "FK RepaymentStatusKey",
                         "BillAmount  [semi-additive]", "CreditLimitAmount  [semi-additive]", "PaymentAmount  [additive]",
                         "IsDelinquent  [additive flag]", "IsCreditBalance  [additive flag]", "StatementCount  [additive]", "MonthsPastDue  [non-additive]",
                         "GRAIN: 1 row per customer per month", "UQ (CustomerKey, DateKey)"]),
 "DimCustomer": (840, 40, "#d5e8d4", ["PK CustomerKey INT IDENTITY", "CustomerID (business key)", "Gender  [SCD0]", "Education  [SCD1]", "MaritalStatus  [SCD2]",
                                      "Age, AgeBand", "CreditLimit  [SCD2]", "CreditLimitBand", "EffectiveFrom, EffectiveTo", "IsCurrent BIT"]),
 "FactCreditOutcome": (840, 420, "#ffe6cc", ["PK/FK ObservationDateKey", "PK/FK CustomerKey", "DefaultFlag  [additive; AVG = rate]",
                        "LatestBillAmount  [semi-additive]", "CreditLimitAmount  [semi-additive]", "TotalPayment6M  [additive]",
                        "DelinquentMonths6M  [additive]", "MaxMonthsPastDue6M  [non-additive]", "CustomerCount  [additive]",
                        "GRAIN: 1 row per customer per observation"]),
}
EDGES = [("FactMonthlyStatement", "DimDate"), ("FactMonthlyStatement", "DimRepaymentStatus"),
         ("FactMonthlyStatement", "DimCustomer"), ("FactCreditOutcome", "DimCustomer"), ("FactCreditOutcome", "DimDate")]
W, RH, HH = 330, 22, 30

# ---------------- draw.io XML ----------------
cells, ids = [], {}
n = 2
for name, (x, y, col, rows) in T.items():
    h = HH + RH * len(rows)
    ids[name] = n
    cells.append(f'<mxCell id="{n}" value="{escape(name)}" style="swimlane;fontStyle=1;startSize={HH};fillColor={col};strokeColor=#333333;rounded=1;" vertex="1" parent="1"><mxGeometry x="{x}" y="{y}" width="{W}" height="{h}" as="geometry"/></mxCell>')
    parent = n; n += 1
    for i, r in enumerate(rows):
        bold = "fontStyle=1;" if r.startswith(("PK", "FK", "GRAIN")) else ""
        cells.append(f'<mxCell id="{n}" value="{escape(r)}" style="text;align=left;spacingLeft=6;{bold}" vertex="1" parent="{parent}"><mxGeometry y="{HH + i*RH}" width="{W}" height="{RH}" as="geometry"/></mxCell>')
        n += 1
for a, b in EDGES:
    cells.append(f'<mxCell id="{n}" style="edgeStyle=orthogonalEdgeStyle;endArrow=ERmandOne;startArrow=ERmany;html=1;" edge="1" parent="1" source="{ids[a]}" target="{ids[b]}"><mxGeometry relative="1" as="geometry"/></mxCell>')
    n += 1
xml = ('<mxfile host="app.diagrams.net"><diagram name="CreditRiskDW Star Schema"><mxGraphModel dx="1200" dy="800" grid="1" gridSize="10">'
       '<root><mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(cells) + '</root></mxGraphModel></diagram></mxfile>')
(HERE / "star_schema.drawio").write_text(xml)

# ---------------- PNG render ----------------
fig, ax = plt.subplots(figsize=(15, 9.6)); ax.set_xlim(0, 1210); ax.set_ylim(830, 0); ax.axis("off")
centre = {}
for name, (x, y, col, rows) in T.items():
    h = HH + RH * len(rows)
    centre[name] = (x + W / 2, y + h / 2, x, y, h)
for a, b in EDGES:
    xa, ya, *_ = centre[a]; xb, yb, *_ = centre[b]
    if (a, b) == ("FactCreditOutcome", "DimDate"):   # route around the other fact table
        x0, y0 = T[a][0] + W / 2, centre[a][3] + centre[a][4]
        ax.plot([x0, x0, 15, 15, T[b][0]], [y0, 818, 818, 180, 180], color="#555", lw=1.4, zorder=0)
        ax.text(500, 812, "ObservationDateKey → DimDate (role-playing)", fontsize=8.5, color="#555")
        continue
    ax.plot([xa, xb], [ya, yb], color="#555", lw=1.4, zorder=0)
for name, (x, y, col, rows) in T.items():
    h = HH + RH * len(rows)
    ax.add_patch(FancyBboxPatch((x, y), W, h, boxstyle="round,pad=2", fc="white", ec="#333", lw=1.2, zorder=1))
    ax.add_patch(FancyBboxPatch((x, y), W, HH, boxstyle="round,pad=2", fc=col, ec="#333", lw=1.2, zorder=2))
    ax.text(x + W / 2, y + HH / 2, name, ha="center", va="center", fontweight="bold", fontsize=11, zorder=3)
    for i, r in enumerate(rows):
        ax.text(x + 8, y + HH + RH * i + RH / 2, r, va="center", fontsize=8.6, zorder=3,
                fontweight="bold" if r.startswith(("PK", "FK", "GRAIN")) else "normal",
                color="#9c2a00" if r.startswith("GRAIN") else "black")
ax.set_title("CreditRiskDW – Star Schema (fact constellation with conformed DimDate & DimCustomer)", fontsize=13, fontweight="bold")
fig.tight_layout(); fig.savefig(HERE / "star_schema.png", dpi=130); plt.close(fig)

# ---------------- Architecture ----------------
fig, ax = plt.subplots(figsize=(15, 4.2)); ax.set_xlim(0, 15); ax.set_ylim(0, 4.2); ax.axis("off")
boxes = [(0.2, "Source system\n(CSV extracts)\ncustomers\nmonthly_statements\ndefault_outcomes\ncustomer_changes", "#f5f5f5"),
         (3.1, "SSIS: Extract\nFlat File Source →\nOLE DB Destination\n(CreditRisk_Staging)", "#fff2cc"),
         (6.0, "SSIS: Transform & Load\nExecute SQL Tasks →\nstored procedures\n(cleanse, SCD1/2,\nkey lookups, audit)", "#fff2cc"),
         (8.9, "CreditRiskDW\n(SQL Server)\n3 dimensions\n2 fact tables\nreporting procs/views", "#dae8fc"),
         (11.8, "Consumption\nSSRS – 3 reports\nTableau – live dashboard\nPython – Part B ML\n(vw_ML_CustomerFeatures)", "#d5e8d4")]
for x, txt, col in boxes:
    ax.add_patch(FancyBboxPatch((x, 0.5), 2.6, 3.1, boxstyle="round,pad=0.05", fc=col, ec="#333"))
    ax.text(x + 1.3, 2.05, txt, ha="center", va="center", fontsize=9.5)
for x in [2.85, 5.75, 8.65, 11.55]:
    ax.annotate("", xy=(x + 0.22, 2.05), xytext=(x, 2.05), arrowprops=dict(arrowstyle="-|>", lw=2))
ax.set_title("End-to-end data architecture", fontweight="bold", fontsize=13)
fig.tight_layout(); fig.savefig(HERE / "architecture.png", dpi=130); plt.close(fig)
print("diagrams written")
