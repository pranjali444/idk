"""WattWise: know your electricity bill before it arrives."""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from logic import appliance_usage, bill_amount, forecast, slab_alert

st.set_page_config(page_title="WattWise", page_icon="⚡", layout="wide")

EMPTY = {
    "readings": {"date": "datetime64[ns]", "reading": "float"},
    "appliances": {"appliance": "object", "watts": "float", "quantity": "float", "hours": "float"},
    "history": {"month": "object", "units": "float", "actual_bill": "float"},
}
COLUMNS = {
    "readings": {"date": st.column_config.DateColumn("Date", required=True),
                 "reading": st.column_config.NumberColumn("Meter reading (kWh)", min_value=0.0)},
    "appliances": {"appliance": st.column_config.TextColumn("Appliance"),
                   "watts": st.column_config.NumberColumn("Watts", min_value=0.0),
                   "quantity": st.column_config.NumberColumn("Quantity", min_value=0.0),
                   "hours": st.column_config.NumberColumn("Hours per day", min_value=0.0, max_value=24.0)},
    "history": {"month": st.column_config.TextColumn("Month (YYYY-MM)", validate=r"^\d{4}-\d{2}$"),
                "units": st.column_config.NumberColumn("Units", min_value=0.0),
                "actual_bill": st.column_config.NumberColumn("Actual bill (₹)", min_value=0.0)},
}


def editable_table(name):
    """A table the user can type into, upload as CSV and download again."""
    base_key, version_key = f"{name}_base", f"{name}_version"
    if base_key not in st.session_state:
        empty = {col: pd.Series(dtype=t) for col, t in EMPTY[name].items()}
        st.session_state[base_key] = pd.DataFrame(empty)
        st.session_state[version_key] = 0

    file = st.file_uploader(f"Load saved {name} (CSV)", type="csv", key=f"{name}_file")
    if file is not None and st.button("Load file", key=f"{name}_load"):
        try:
            df = pd.read_csv(file)[list(EMPTY[name])]
            if "date" in df:
                df["date"] = pd.to_datetime(df["date"])
            st.session_state[base_key] = df.astype(EMPTY[name])
            st.session_state[version_key] += 1
        except (KeyError, ValueError):
            st.error(f"The CSV needs these columns: {', '.join(EMPTY[name])}")

    edited = st.data_editor(
        st.session_state[base_key], num_rows="dynamic", hide_index=True,
        column_config=COLUMNS[name], key=f"{name}_{st.session_state[version_key]}",
    )
    st.download_button(f"Save {name} as CSV", edited.to_csv(index=False),
                       f"{name}.csv", "text/csv", key=f"{name}_save")
    return edited


# ---------- Sidebar: tariff settings ----------
st.sidebar.header("Your tariff")
st.sidebar.caption("Example rates. Replace them with the rates printed on your bill.")
slabs = st.sidebar.data_editor(
    pd.DataFrame({"upto": [100.0, 200.0, np.nan], "rate": [4.0, 6.0, 8.0]}),
    num_rows="dynamic", hide_index=True,
    column_config={"upto": "Up to units (blank = above)", "rate": "₹ per unit"},
)
method = st.sidebar.radio("Billing method", ["Each slab at its own rate", "All units at the highest slab reached"])
telescopic = method == "Each slab at its own rate"
fixed = st.sidebar.number_input("Fixed charge (₹)", 0.0, value=0.0, step=10.0)
tax = st.sidebar.number_input("Tax / duty (%)", 0.0, 50.0, 0.0)
cycle = st.sidebar.number_input("Days in billing cycle", 15, 90, 30)

if slabs["rate"].dropna().empty:
    st.warning("Add at least one slab rate in the sidebar.")
    st.stop()


def bill(units):
    return bill_amount(units, slabs, telescopic, fixed, tax)


st.title("⚡ WattWise")
st.write("Know your electricity bill **before** it arrives.")
tab_alert, tab_apps, tab_history = st.tabs(["Slab alert", "Appliances and savings", "Bill history"])

# ---------- Tab 1: readings, forecast and alert ----------
with tab_alert:
    st.subheader("Meter readings")
    st.caption("Make the first row the reading on the day your billing cycle started.")
    readings = editable_table("readings")
    try:
        f = forecast(readings, cycle)
    except ValueError as error:
        st.info(str(error))
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Used so far", f"{f['used']:.0f} units")
        c2.metric("Average per day", f"{f['rate']:.1f} units")
        c3.metric("Projected for cycle", f"{f['projected']:.0f} units")
        c4.metric("Projected bill", f"₹{bill(f['projected']):,.0f}")

        alert = slab_alert(f, slabs)
        if alert is None:
            st.error("You are already in the highest slab.")
        elif alert["will_cross"]:
            st.warning(f"At this rate you will cross {alert['limit']:.0f} units in about "
                       f"{alert['days']} day(s). Use {alert['cut_per_day']:.1f} fewer units per day to stay within it.")
            saved = bill(f["projected"]) - bill(alert["limit"])
            st.success(f"Staying at {alert['limit']:.0f} units saves about ₹{saved:,.0f}.")
        else:
            st.success(f"You are on track to stay within {alert['limit']:.0f} units.")

        data = f["data"]
        end_date = data["date"].iloc[0] + pd.Timedelta(days=int(max(cycle, f["elapsed"])))
        fig = go.Figure()
        fig.add_scatter(x=data["date"], y=data["used"], name="Actual", mode="lines+markers")
        fig.add_scatter(x=[data["date"].iloc[-1], end_date], y=[f["used"], f["projected"]],
                        name="Projected", line=dict(dash="dash"))
        if alert:
            fig.add_hline(y=alert["limit"], line_color="red", annotation_text="Next slab limit")
        fig.update_layout(title="Units used in this cycle", xaxis_title="Date", yaxis_title="Units")
        st.plotly_chart(fig)

        st.plotly_chart(px.bar(data.dropna(), x="date", y="units_per_day",
                               title="Daily usage between readings"))

# ---------- Tab 2: appliance estimate and what-if ----------
with tab_apps:
    st.subheader("Your appliances")
    st.caption("The wattage is usually printed on the appliance label.")
    usage = appliance_usage(editable_table("appliances"), cycle)
    if usage.empty or usage["units"].sum() == 0:
        st.info("Fill in all four columns for at least one appliance.")
    else:
        total = usage["units"].sum()
        c1, c2 = st.columns(2)
        c1.metric("Estimated units per cycle", f"{total:.0f}")
        c2.metric("Estimated bill", f"₹{bill(total):,.0f}")

        left, right = st.columns(2)
        left.plotly_chart(px.bar(usage, x="appliance", y="units", title="Units by appliance"))
        pie, ax = plt.subplots()
        ax.pie(usage["units"], labels=usage["appliance"], autopct="%1.0f%%", startangle=90)
        ax.set_title("Share of usage")
        right.pyplot(pie)
        plt.close(pie)
        st.dataframe(usage.round(1), hide_index=True)

        st.subheader("What if you use something less?")
        row = st.selectbox("Appliance", usage.index, format_func=lambda i: str(usage.loc[i, "appliance"]))
        item = usage.loc[row]
        less = st.slider("Hours to cut per day", 0.0, float(min(item["hours"], 24)), 0.0, 0.5)
        new_total = total - item["watts"] * item["quantity"] * less * cycle / 1000
        c1, c2, c3 = st.columns(3)
        c1.metric("Bill before", f"₹{bill(total):,.0f}")
        c2.metric("Bill after", f"₹{bill(new_total):,.0f}")
        c3.metric("You save", f"₹{bill(total) - bill(new_total):,.0f}")

# ---------- Tab 3: past bills ----------
with tab_history:
    st.subheader("Past bills")
    history = editable_table("history").dropna().sort_values("month")
    if history.empty:
        st.info("Add a past month with its units and bill amount.")
    else:
        history["calculated_bill"] = history["units"].apply(bill)
        st.plotly_chart(px.bar(history, x="month", y="units", title="Units per month")
                        .update_xaxes(type="category"))
        st.plotly_chart(px.line(history, x="month", y=["actual_bill", "calculated_bill"], markers=True,
                                title="Actual vs calculated bill (₹)").update_xaxes(type="category"))
        top = history.loc[history["units"].idxmax()]
        c1, c2, c3 = st.columns(3)
        c1.metric("Average units", f"{np.mean(history['units']):.0f}")
        c2.metric("Highest month", str(top["month"]), f"{top['units']:.0f} units", delta_color="off")
        c3.metric("Total paid", f"₹{history['actual_bill'].sum():,.0f}")
        st.dataframe(history.describe().round(1))
