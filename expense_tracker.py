import streamlit as st
import json, os, uuid
from datetime import datetime
import pandas as pd

DATA_FILE = "expense_data.json"

FIXED_DEFAULTS = [
    {"name": "Wifi",      "amount": 47,   "half": "1H"},
    {"name": "Grocery",   "amount": 500,  "half": "2H"},
    {"name": "Insurance", "amount": 217,  "half": "1H"},
    {"name": "Phone",     "amount": 94,   "half": "1H"},
    {"name": "Hydro",     "amount": 56,   "half": "2H"},
    {"name": "Laundry",   "amount": 25,   "half": "1H"},
    {"name": "Rent",      "amount": 2300, "half": "1H"},
    {"name": "Loan",      "amount": 500,  "half": "2H"},
    {"name": "Saving",    "amount": 1500, "half": "2H"},
    {"name": "Eat Out",   "amount": 500,  "half": "2H"},
]

# ── PERSISTENCE ──────────────────────────────────────────────

def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE) as f:
                data = json.load(f)
        except Exception:
            data = {}
    else:
        data = {}
    if not data.get("current"):
        data["current"] = create_month()
    # migrate older data missing cash fields
    cur = data["current"]
    cur.setdefault("cashOnHand", 0)
    cur.setdefault("cashDeductions", [])
    return data

def save_data():
    with open(DATA_FILE, "w") as f:
        json.dump(st.session_state.data, f, indent=2)

# ── FACTORIES ────────────────────────────────────────────────

def new_id():
    return str(uuid.uuid4())

def create_month(fixed_amounts=None):
    items = []
    for f in FIXED_DEFAULTS:
        amt = fixed_amounts.get(f["name"], f["amount"]) if fixed_amounts else f["amount"]
        items.append({
            "id": new_id(), "name": f["name"], "amount": float(amt),
            "half": f["half"], "status": "Pending", "note": "", "fixed": True,
        })
    return {
        "label": datetime.now().strftime("%B %Y"),
        "pay1h": 2154.0, "pay2h": 2154.0,
        "items": items, "cashOnHand": 0.0, "cashDeductions": [],
    }

def next_month_label(label):
    dt = datetime.strptime(label, "%B %Y")
    month, year = dt.month + 1, dt.year
    if month > 12:
        month, year = 1, year + 1
    return datetime(year, month, 1).strftime("%B %Y")

# ── CALCULATIONS ─────────────────────────────────────────────

def calc(m):
    i1 = [i for i in m["items"] if i["half"] == "1H"]
    i2 = [i for i in m["items"] if i["half"] == "2H"]
    e1 = sum(float(i["amount"] or 0) for i in i1)
    e2 = sum(float(i["amount"] or 0) for i in i2)
    n1 = float(m["pay1h"] or 0) - e1
    n2 = float(m["pay2h"] or 0) - e2
    paid = sum(float(i["amount"] or 0) for i in m["items"] if i["status"] == "Done")
    pend = sum(float(i["amount"] or 0) for i in m["items"] if i["status"] == "Pending")
    coh  = float(m.get("cashOnHand") or 0)
    cded = sum(float(d["amount"] or 0) for d in m.get("cashDeductions", []))
    return dict(net1h=n1, net2h=n2, overall=n1+n2, exp1h=e1, exp2h=e2,
                paid=paid, pending=pend, cash_net=coh-cded)

def f(n):
    sign = "-" if n < 0 else ""
    return f"{sign}${abs(n):,.2f} CAD"

# ── CLOSE MONTH ──────────────────────────────────────────────

def do_close_month():
    data = st.session_state.data
    old = data["current"]
    fixed_amounts = {i["name"]: float(i["amount"]) for i in old["items"] if i["fixed"]}
    new_m = create_month(fixed_amounts)
    new_m["label"] = next_month_label(old["label"])
    data["previous"] = old
    data["current"]  = new_m
    save_data()

# ── RENDER HELPERS ───────────────────────────────────────────

def render_header(m, readonly):
    cv = calc(m)
    label_suffix = " *(read-only)*" if readonly else ""
    st.markdown(f"## {m['label']}{label_suffix}")

    c1, c2 = st.columns(2)
    lbl = "pay1h"
    if not readonly:
        new1 = c1.number_input("💵 1H Paycheque (CAD)", value=float(m["pay1h"]),
                               min_value=0.0, step=100.0, format="%.2f",
                               key=f"pay1h_{m['label']}")
        new2 = c2.number_input("💵 2H Paycheque (CAD)", value=float(m["pay2h"]),
                               min_value=0.0, step=100.0, format="%.2f",
                               key=f"pay2h_{m['label']}")
        if new1 != m["pay1h"] or new2 != m["pay2h"]:
            m["pay1h"], m["pay2h"] = new1, new2
            save_data()
            st.rerun()
    else:
        c1.metric("1H Paycheque", f(m["pay1h"]))
        c2.metric("2H Paycheque", f(m["pay2h"]))

    cv = calc(m)
    net_color = "#4ade80" if cv["overall"] >= 0 else "#f87171"
    st.markdown(
        f"<div style='text-align:center;padding:10px 0'>"
        f"<p style='color:#888;font-size:12px;letter-spacing:1px;margin:0'>OVERALL NET BALANCE</p>"
        f"<p style='color:{net_color};font-size:2.6rem;font-weight:700;margin:0'>{f(cv['overall'])}</p>"
        f"</div>",
        unsafe_allow_html=True,
    )

    ca, cb = st.columns(2)
    ca.metric("✅ Total Paid",    f(cv["paid"]))
    cb.metric("⏳ Total Pending", f(cv["pending"]))


def render_cash(m, readonly):
    cv = calc(m)
    st.markdown("#### 💰 Cash Available")

    if not readonly:
        new_coh = st.number_input("Cash on Hand (CAD)", value=float(m.get("cashOnHand") or 0),
                                  min_value=0.0, step=100.0, format="%.2f",
                                  key=f"coh_{m['label']}")
        if new_coh != m.get("cashOnHand"):
            m["cashOnHand"] = new_coh
            save_data()
            st.rerun()
    else:
        st.metric("Cash on Hand", f(float(m.get("cashOnHand") or 0)))

    deds = m.get("cashDeductions", [])
    if deds:
        st.markdown("**Reserved / Set Aside:**")
    for ded in list(deds):
        dc1, dc2, dc3 = st.columns([3, 2, 0.5])
        if not readonly:
            new_name = dc1.text_input("Name", value=ded["name"],
                                      key=f"dn_{ded['id']}", label_visibility="collapsed")
            new_amt  = dc2.number_input("Amt", value=float(ded["amount"] or 0),
                                        min_value=0.0, step=100.0, format="%.2f",
                                        key=f"da_{ded['id']}", label_visibility="collapsed")
            if dc3.button("×", key=f"dd_{ded['id']}"):
                m["cashDeductions"] = [d for d in deds if d["id"] != ded["id"]]
                save_data(); st.rerun()
            if new_name != ded["name"] or new_amt != ded["amount"]:
                ded["name"], ded["amount"] = new_name, new_amt
                save_data()
        else:
            dc1.write(ded["name"])
            dc2.write(f(float(ded["amount"] or 0)))

    if not readonly:
        if st.button("＋ Add Line", key=f"add_ded_{m['label']}"):
            m.setdefault("cashDeductions", []).append(
                {"id": new_id(), "name": "New Item", "amount": 0.0}
            )
            save_data(); st.rerun()

    cv = calc(m)
    net_color = "#4ade80" if cv["cash_net"] >= 0 else "#f87171"
    st.markdown(
        f"<div style='display:flex;justify-content:space-between;align-items:center;"
        f"border-top:1px solid #333;margin-top:8px;padding-top:8px'>"
        f"<span style='color:#888'>Net Available</span>"
        f"<strong style='color:{net_color};font-size:1.3rem'>{f(cv['cash_net'])}</strong>"
        f"</div>",
        unsafe_allow_html=True,
    )


def render_half(m, half, readonly):
    """Render one half's expense table using st.data_editor for inline editing."""
    items_this_half = [i for i in m["items"] if i["half"] == half]
    other_items     = [i for i in m["items"] if i["half"] != half]

    if readonly:
        if not items_this_half:
            st.caption("No items")
            return
        rows = []
        for i in items_this_half:
            done = i["status"] == "Done"
            rows.append({
                "Type":   "Fixed" if i["fixed"] else "Custom",
                "Name":   i["name"],
                "Amount": float(i["amount"] or 0),
                "Status": i["status"],
                "Note":   i.get("note", ""),
            })
        st.dataframe(
            pd.DataFrame(rows),
            hide_index=True,
            use_container_width=True,
            column_config={
                "Amount": st.column_config.NumberColumn("Amount (CAD)", format="$%.2f"),
            },
        )
        return

    # Build DataFrame including hidden _id so we can reconcile after edit
    rows = []
    for i in items_this_half:
        rows.append({
            "_id":    i["id"],
            "Type":   "Fixed" if i["fixed"] else "Custom",
            "Name":   i["name"],
            "Amount": float(i["amount"] or 0),
            "Half":   i["half"],
            "Status": i["status"],
            "Note":   i.get("note", ""),
        })
    df = pd.DataFrame(rows) if rows else pd.DataFrame(
        columns=["_id","Type","Name","Amount","Half","Status","Note"]
    )

    edited = st.data_editor(
        df,
        column_config={
            "_id":    None,   # hidden
            "Type":   st.column_config.TextColumn("Type", disabled=True, width="small"),
            "Name":   st.column_config.TextColumn("Name", width="medium"),
            "Amount": st.column_config.NumberColumn("Amount (CAD)", format="$%.2f",
                                                    min_value=0, width="small"),
            "Half":   st.column_config.SelectboxColumn("Half", options=["1H","2H"], width="small"),
            "Status": st.column_config.SelectboxColumn("Status",
                                                       options=["Pending","Done"], width="small"),
            "Note":   st.column_config.TextColumn("Note", width="medium"),
        },
        num_rows="dynamic",
        hide_index=True,
        use_container_width=True,
        key=f"editor_{half}_{m['label']}",
    )

    # ── Reconcile edits back to items list ──
    original = {i["id"]: i for i in items_this_half}
    edited_ids = set(edited["_id"].dropna().tolist())

    reconciled = []
    for _, row in edited.iterrows():
        rid = row.get("_id")
        is_new = pd.isna(rid) or rid not in original

        name   = str(row.get("Name",   "New Item") or "New Item")
        amount = float(row.get("Amount", 0)  or 0)
        h      = str(row.get("Half",   half) or half)
        status = str(row.get("Status", "Pending") or "Pending")
        note   = str(row.get("Note",   "")   or "")

        if is_new:
            reconciled.append({
                "id": new_id(), "name": name, "amount": amount,
                "half": h, "status": status, "note": note, "fixed": False,
            })
        else:
            orig = original[rid]
            orig.update({"name": name, "amount": amount,
                         "half": h, "status": status, "note": note})
            reconciled.append(orig)

    m["items"] = other_items + reconciled
    save_data()


# ── MAIN ─────────────────────────────────────────────────────

def main():
    st.set_page_config(
        page_title="Expense Tracker",
        page_icon="💰",
        layout="centered",
        initial_sidebar_state="collapsed",
    )

    # Dark-ish theme tweaks
    st.markdown("""
    <style>
    .block-container { padding-top: 1rem; }
    div[data-testid="stMetricValue"] { font-size: 1.4rem; }
    div[data-testid="stMetricLabel"] { font-size: 0.75rem; }
    </style>
    """, unsafe_allow_html=True)

    if "data" not in st.session_state:
        st.session_state.data = load_data()

    data = st.session_state.data

    tab_curr, tab_prev = st.tabs(["📅 Current Month", "🗓 Previous Month"])

    # ── CURRENT MONTH ──
    with tab_curr:
        m  = data["current"]
        cv = calc(m)

        col_title, col_btn = st.columns([4, 1])
        with col_title:
            render_header(m, readonly=False)
        with col_btn:
            st.write("")
            st.write("")
            if st.button("Close Month", key="close_btn"):
                st.session_state["confirm_close"] = True

        st.divider()

        with st.expander("💰 Cash Available", expanded=True):
            render_cash(m, readonly=False)

        st.divider()

        cv = calc(m)
        with st.expander(
            f"1H Expenses — total {f(cv['exp1h'])}  |  net {f(cv['net1h'])}",
            expanded=True,
        ):
            render_half(m, "1H", readonly=False)

        cv = calc(m)
        with st.expander(
            f"2H Expenses — total {f(cv['exp2h'])}  |  net {f(cv['net2h'])}",
            expanded=True,
        ):
            render_half(m, "2H", readonly=False)

        # Confirm close
        if st.session_state.get("confirm_close"):
            st.warning(
                f"Archive **{m['label']}** and open a new month?  \n"
                "Fixed item amounts carry forward. Custom items and Cash data do not."
            )
            y, n = st.columns(2)
            if y.button("✅ Yes, close it", type="primary", key="confirm_yes"):
                do_close_month()
                st.session_state.pop("confirm_close", None)
                st.rerun()
            if n.button("❌ Cancel", key="confirm_no"):
                st.session_state.pop("confirm_close", None)
                st.rerun()

    # ── PREVIOUS MONTH ──
    with tab_prev:
        prev = data.get("previous")
        if not prev:
            st.info("No previous month yet. Use **Close Month** to archive the current one.")
        else:
            render_header(prev, readonly=True)
            st.divider()
            with st.expander("💰 Cash Available", expanded=True):
                render_cash(prev, readonly=True)
            st.divider()
            cv = calc(prev)
            with st.expander(
                f"1H Expenses — total {f(cv['exp1h'])}  |  net {f(cv['net1h'])}",
                expanded=True,
            ):
                render_half(prev, "1H", readonly=True)
            with st.expander(
                f"2H Expenses — total {f(cv['exp2h'])}  |  net {f(cv['net2h'])}",
                expanded=True,
            ):
                render_half(prev, "2H", readonly=True)


main()
