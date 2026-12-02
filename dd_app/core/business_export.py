"""Business Excel report for an approved payment plan (Summary with live formulas, plan, suppliers, cash calendar)."""
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .portfolio import schedule_table, supplier_table

F = "Arial"
HDR, HDR_FILL = Font(name=F, bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0F2147")
TITLE, BOLD, BODY = Font(name=F, bold=True, size=14), Font(name=F, bold=True), Font(name=F)
BLUE, NOTE = Font(name=F, color="0000FF"), Font(name=F, italic=True, color="595959", size=9)


def _table(ws, df, row=1, money=(), pct=(), dates=()):
    for j, c in enumerate(df.columns, start=1):
        cell = ws.cell(row=row, column=j, value=c)
        cell.font, cell.fill = HDR, HDR_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for i, rec in enumerate(df.itertuples(index=False), start=row + 1):
        for j, v in enumerate(rec, start=1):
            v = v.item() if hasattr(v, "item") else v
            cell = ws.cell(row=i, column=j, value=v)
            cell.font = BODY
            name = df.columns[j - 1]
            if name in money:
                cell.number_format = "#,##0.00;(#,##0.00);-"
            elif name in pct:
                cell.number_format = "0.0%"
            elif name in dates:
                cell.number_format = "yyyy-mm-dd"
    for j, c in enumerate(df.columns, start=1):
        ws.column_dimensions[get_column_letter(j)].width = max(12, min(28, len(str(c)) + 4))
    ws.freeze_panes = ws.cell(row=row + 1, column=1)
    return row + len(df)


def build_business_workbook(approved, settings, portfolio_name, comparison):
    """approved: invoice-level frame of the approved plan; comparison: dict option -> KPI dict."""
    cur = settings.get("currency", "")
    sched, sup = schedule_table(approved), supplier_table(approved)
    wb = Workbook()
    # Payment plan (data that the Summary formulas read)
    wp = wb.active; wp.title = "Payment Plan"
    last = _table(wp, sched, money=["Invoice amount", "Pay supplier", "Discount captured", "Financing cost", "Net saving"],
                  pct=["Discount %"], dates=["Payment date", "Invoice date", "Standard due date"])
    n = max(last, 2)
    # Summary
    ws = wb.create_sheet("Summary", 0)
    ws["A1"], ws["A1"].font = "Early-payment plan — summary", TITLE
    ws["A2"], ws["A2"].font = f"Portfolio: {portfolio_name} · amounts in {cur or 'portfolio currency'}", NOTE
    rows = [("Invoices paid early", f"=COUNTA('Payment Plan'!C2:C{n})", "0"),
            ("Cash paid to suppliers early", f"=SUM('Payment Plan'!I2:I{n})", "#,##0.00"),
            ("Invoice value accelerated", f"=SUM('Payment Plan'!G2:G{n})", "#,##0.00"),
            ("Discounts captured", f"=SUM('Payment Plan'!J2:J{n})", "#,##0.00"),
            ("Financing cost of paying early", f"=SUM('Payment Plan'!K2:K{n})", "#,##0.00"),
            ("Net saving", "=B7-B8", "#,##0.00"),
            ("Average discount", "=IF(B6>0,B7/B6,0)", "0.00%"),
            ("Return on cash paid early", "=IF(B5>0,B9/B5,0)", "0.00%"),
            ("Average days paid early", f"=IF(B4>0,AVERAGE('Payment Plan'!F2:F{n}),0)", "0.0")]
    ws["A3"], ws["A3"].font = "Key figures (live formulas over the Payment Plan sheet)", BOLD
    for i, (label, formula, fmt) in enumerate(rows, start=4):
        ws.cell(row=i, column=1, value=label).font = BODY
        c = ws.cell(row=i, column=2, value=formula); c.font = BODY; c.number_format = fmt
    ws["A15"], ws["A15"].font = "Settings used", BOLD
    srows = [("Daily early-payment budget", settings["daily_budget"], "#,##0"),
             ("Cost of capital (hurdle rate)", settings["cost_of_capital"], "0.0%"),
             ("Maximum discount", settings["max_discount"], "0.0%"),
             ("Maximum days paid early", settings["max_days_early"], "0"),
             ("Supplier market conditions (assumed)", settings["market"], "@"),
             ("Standard payment terms", "Net 60", "@")]
    for i, (label, v, fmt) in enumerate(srows, start=16):
        ws.cell(row=i, column=1, value=label).font = BODY
        c = ws.cell(row=i, column=2, value=v); c.font = BLUE; c.number_format = fmt
    ws["A22"], ws["A22"].font = ("Note: supplier urgency and supplier liquidity benefits are modelling assumptions derived from the "
                                 "predicted late-payment risk, not directly observed measurements."), NOTE
    ws["A23"], ws["A23"].font = "Comparison of options (computed by the platform)", BOLD
    hdr = ["Option", "Net saving", "Invoices paid early", "Cash paid early", "Avg days faster for suppliers"]
    for j, h in enumerate(hdr, start=1):
        c = ws.cell(row=24, column=j, value=h); c.font, c.fill = HDR, HDR_FILL
    for i, (name, k) in enumerate(comparison.items(), start=25):
        vals = [name, k["Buyer_Net_Savings"], k["Invoices_Paid_Early"], k["Early_Payment_Expenditure"], k["Value_Weighted_Days_Accelerated"]]
        for j, v in enumerate(vals, start=1):
            c = ws.cell(row=i, column=j, value=float(v) if j > 1 else v); c.font = BODY
            c.number_format = ["@", "#,##0.00", "0", "#,##0.00", "0.0"][j - 1]
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 38, 18
    for col in "CDE":
        ws.column_dimensions[col].width = 20
    # Suppliers & cash calendar
    _table(wb.create_sheet("By Customer Account"), sup.round(4), money=["Invoice value", "Paid early", "Discount", "Net saving"])
    cal = (approved[approved["Days_Early"] > 0].groupby("Payment_Date")
           .agg(Invoices=("invoiceNumber", "count"), Cash_out=("Supplier_Cash", "sum")).reset_index())
    cal["Daily budget"] = settings["daily_budget"]
    cal = cal.rename(columns={"Payment_Date": "Payment date", "Cash_out": "Cash out"})
    wc = wb.create_sheet("Cash Calendar")
    end = _table(wc, cal, money=["Cash out", "Daily budget"], dates=["Payment date"])
    wc.cell(row=1, column=5, value="Within budget").font, wc.cell(row=1, column=5).fill = HDR, HDR_FILL
    for i in range(2, end + 1):
        wc.cell(row=i, column=5, value=f'=IF(C{i}<=D{i}+0.000001,"Yes","No")').font = BODY
    for sheet in wb.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if cell.font is None or cell.font.name != F:
                    cell.font = Font(name=F, bold=cell.font.bold, color=cell.font.color)
    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue()
