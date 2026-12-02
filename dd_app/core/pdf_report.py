"""PDF management report for an approved early-payment plan (fpdf2, core fonts)."""
import datetime as dt

from fpdf import FPDF

NAVY, BLUE, MUTED, INK = (15, 33, 71), (30, 94, 255), (91, 107, 136), (15, 27, 51)
GREEN, AMBER, SLATE, RED = (18, 183, 106), (245, 165, 36), (148, 163, 184), (240, 68, 56)


def _latin(text):
    text = str(text).replace("–", "-").replace("—", "-").replace("→", "->").replace("’", "'")
    return text.encode("latin-1", "replace").decode("latin-1")


class _Doc(FPDF):
    def header(self):
        self.set_fill_color(*NAVY); self.rect(0, 0, 210, 26, "F")
        self.set_xy(14, 8); self.set_text_color(255, 255, 255); self.set_font("Helvetica", "B", 15)
        self.cell(0, 7, "Early-Payment Plan - Management Report")
        self.set_xy(14, 16); self.set_font("Helvetica", "", 9); self.set_text_color(191, 211, 255)
        self.cell(0, 5, _latin(self.subtitle))
        self.set_y(32)

    def footer(self):
        self.set_y(-12); self.set_font("Helvetica", "", 8); self.set_text_color(*MUTED)
        self.cell(0, 5, f"DD Optimizer  |  page {self.page_no()}", align="C")


def build_pdf(portfolio_name, settings, mine, opts, checks, suppliers, cur="$"):
    """mine: KPI dict of the approved plan; opts: {name: KPI dict}; checks: compliance list; suppliers: supplier table."""
    cur = _latin(cur) if _latin(cur) == cur else ""
    m = lambda v, d=2: f"{'-' if v < 0 else ''}{cur}{abs(v):,.{d}f}"  # noqa: E731
    pdf = _Doc(format="A4")
    pdf.subtitle = f"{portfolio_name}  |  generated {dt.date.today():%d %B %Y}"
    pdf.set_auto_page_break(True, 16); pdf.add_page(); pdf.set_left_margin(14); pdf.set_right_margin(14)

    def h(t):
        pdf.ln(3); pdf.set_font("Helvetica", "B", 12); pdf.set_text_color(*INK); pdf.cell(0, 7, _latin(t), new_x="LMARGIN", new_y="NEXT")

    def p(t, size=9.5, color=INK):
        pdf.set_font("Helvetica", "", size); pdf.set_text_color(*color); pdf.multi_cell(0, 5, _latin(t), new_x="LMARGIN", new_y="NEXT")

    # KPI tiles
    tiles = [("Net saving", m(mine["Buyer_Net_Savings"]), "after financing cost"),
             ("Early-payment funding", m(mine["Early_Payment_Expenditure"], 0), f"{int(mine['Invoices_Paid_Early'])} invoices"),
             ("Discounts captured", m(mine["Discount_Savings"]), f"avg {mine['Avg_Discount_Rate_Early']:.2%}"),
             ("Suppliers paid sooner", f"{mine['Value_Weighted_Days_Accelerated']:.0f} days", "on average vs Net 60")]
    x0, y0, w = 14, pdf.get_y(), 44.5
    for i, (lbl, val, sub) in enumerate(tiles):
        x = x0 + i * (w + 1.5)
        pdf.set_fill_color(244, 247, 252); pdf.rect(x, y0, w, 24, "F"); pdf.set_fill_color(*BLUE); pdf.rect(x, y0, 1.2, 24, "F")
        pdf.set_xy(x + 4, y0 + 3); pdf.set_font("Helvetica", "B", 7); pdf.set_text_color(*MUTED); pdf.cell(w - 6, 4, lbl.upper())
        pdf.set_xy(x + 4, y0 + 8); pdf.set_font("Helvetica", "B", 14); pdf.set_text_color(*INK); pdf.cell(w - 6, 7, _latin(val))
        pdf.set_xy(x + 4, y0 + 16); pdf.set_font("Helvetica", "", 7.5); pdf.set_text_color(*MUTED); pdf.cell(w - 6, 4, _latin(sub))
    pdf.set_y(y0 + 28)

    fixed = opts["Fixed discount program"]
    h("Recommendation")
    p(f"Pay {int(mine['Invoices_Paid_Early'])} supplier invoices early ({m(mine['Early_Payment_Expenditure'], 0)}). The plan captures "
      f"{m(mine['Discount_Savings'])} in early-payment discounts for a financing cost of {m(mine['Buyer_Financing_Cost'])}, a net "
      f"saving of {m(mine['Buyer_Net_Savings'])} - {m(mine['Buyer_Net_Savings'] - fixed['Buyer_Net_Savings'])} more than a fixed "
      f"{settings['fixed_rate']:.0%} discount program. Every early payment earns more than the {settings['cost_of_capital']:.0%} "
      f"cost of capital and stays within the {m(settings['daily_budget'], 0)} daily budget.")

    h("Comparison of payment strategies")
    names, top = list(opts), max(max(v["Buyer_Net_Savings"] for v in opts.values()), 1e-9)
    colors = {"Your plan": BLUE, "Full recommendation": NAVY, "Fixed discount program": AMBER, "Standard terms": SLATE}
    pdf.set_font("Helvetica", "B", 8); pdf.set_text_color(*MUTED)
    for txt, wd in [("Option", 48), ("Net saving", 28), ("Paid early", 22), ("Funding", 28), ("Days sooner", 22)]:
        pdf.cell(wd, 6, txt, align="L" if txt == "Option" else "R")
    pdf.ln(6)
    for n in names:
        k = opts[n]
        y = pdf.get_y(); pdf.set_font("Helvetica", "B" if n == "Your plan" else "", 9); pdf.set_text_color(*INK)
        pdf.cell(48, 6, n); pdf.cell(28, 6, m(k["Buyer_Net_Savings"]), align="R"); pdf.cell(22, 6, f"{int(k['Invoices_Paid_Early'])}", align="R")
        pdf.cell(28, 6, m(k["Early_Payment_Expenditure"], 0), align="R"); pdf.cell(22, 6, f"{k['Value_Weighted_Days_Accelerated']:.1f}", align="R")
        bw = 26 * max(k["Buyer_Net_Savings"], 0) / top
        pdf.set_fill_color(*colors.get(n, BLUE)); pdf.rect(168, y + 1.5, max(bw, 0.3), 3, "F"); pdf.ln(6)

    h("Budget and rules check")
    for c in checks:
        pdf.set_font("Helvetica", "B", 9); pdf.set_text_color(*(GREEN if c["ok"] else RED)); pdf.cell(12, 5.5, "OK" if c["ok"] else "CHECK")
        pdf.set_text_color(*INK); pdf.cell(80, 5.5, _latin(c["rule"]))
        pdf.set_font("Helvetica", "", 8.5); pdf.set_text_color(*MUTED); pdf.cell(0, 5.5, _latin(c["detail"]), new_x="LMARGIN", new_y="NEXT")

    h("Largest customer accounts in the plan")
    pdf.set_font("Helvetica", "B", 8); pdf.set_text_color(*MUTED)
    for txt, wd in [("Customer account", 46), ("Invoices", 22), ("Paid early", 36), ("Discount", 30), ("Net saving", 30)]:
        pdf.cell(wd, 6, txt, align="L" if txt == "Customer account" else "R")
    pdf.ln(6); pdf.set_font("Helvetica", "", 9); pdf.set_text_color(*INK)
    for _, r in suppliers.head(10).iterrows():
        pdf.cell(46, 5.5, _latin(r["Customer account"])); pdf.cell(22, 5.5, f"{int(r['Invoices'])}", align="R")
        pdf.cell(36, 5.5, m(r["Paid early"]), align="R"); pdf.cell(30, 5.5, m(r["Discount"]), align="R")
        pdf.cell(30, 5.5, m(r["Net saving"], 3), align="R", new_x="LMARGIN", new_y="NEXT")

    h("Settings")
    p(f"Daily early-payment budget {m(settings['daily_budget'], 0)}  |  cost of capital {settings['cost_of_capital']:.0%}  |  "
      f"maximum discount {settings['max_discount']:.0%}  |  up to {settings['max_days_early']} days early  |  supplier conditions: "
      f"{settings['market']}  |  standard terms Net 60.", 8.5, MUTED)
    p("Only the customer's late-payment risk is predicted from data. Supplier urgency and supplier liquidity benefits (cash "
      "received sooner, supplier net benefit), acceptance limits and minimum cash are modelling assumptions derived from that "
      "risk, not directly observed measurements. Amounts are in the dataset's currency units.", 8, MUTED)
    return bytes(pdf.output())
