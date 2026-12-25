"""Pure financial simulation calculations separating observed baseline from modelled scenarios."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class BaselineNightParameters:
    """Observed historical 8-week night metrics (since launch)."""

    scope_label: str
    nights_count: int
    active_stores: int
    orders: int
    aov: float
    avg_discount: float
    avg_delivery_fee: float
    gross_margin_rate: float
    rider_cost_per_order: float
    packaging_cost_per_order: float
    night_store_cost_per_night: float
    refund_rate_pct: float

    @property
    def store_nights(self) -> int:
        return self.active_stores * self.nights_count

    @property
    def net_revenue_per_order(self) -> float:
        return self.gross_margin_rate * max(self.aov - self.avg_discount, 0.0) + self.avg_delivery_fee

    @property
    def variable_cost_per_order(self) -> float:
        return self.rider_cost_per_order + self.packaging_cost_per_order

    @property
    def variable_contribution_per_order(self) -> float:
        return self.net_revenue_per_order - self.variable_cost_per_order

    @property
    def total_net_revenue(self) -> float:
        return self.orders * self.net_revenue_per_order

    @property
    def total_variable_cost(self) -> float:
        return self.orders * self.variable_cost_per_order

    @property
    def total_variable_contribution(self) -> float:
        return self.orders * self.variable_contribution_per_order

    @property
    def total_fixed_store_cost(self) -> float:
        return self.store_nights * self.night_store_cost_per_night

    @property
    def total_contribution(self) -> float:
        return self.total_variable_contribution - self.total_fixed_store_cost

    @property
    def contribution_per_order(self) -> float:
        return self.total_contribution / self.orders if self.orders > 0 else 0.0

    @property
    def breakeven_orders_total(self) -> float | None:
        vc = self.variable_contribution_per_order
        if vc <= 0:
            return None
        return self.total_fixed_store_cost / vc

    @property
    def breakeven_orders_per_store_night(self) -> float | None:
        vc = self.variable_contribution_per_order
        if vc <= 0:
            return None
        return self.night_store_cost_per_night / vc


@dataclass(frozen=True)
class ScenarioAssumptions:
    """User-defined simulation inputs (explicitly separated from observed metrics)."""

    delivery_fee: float
    discount_amount: float
    rider_cost_per_order: float
    packaging_cost_per_order: float
    night_store_cost_per_night: float
    active_stores: int
    order_volume: int
    aov: float
    gross_margin_rate: float = 0.22
    nights_count: int = 56


@dataclass(frozen=True)
class SimulationComparison:
    """Comparison of Observed Baseline vs Modelled Scenario."""

    baseline: BaselineNightParameters
    simulated: BaselineNightParameters
    delta_contribution: float
    delta_contribution_per_order: float
    delta_variable_contribution: float
    delta_fixed_cost: float
    breakdown_df: pd.DataFrame


def build_baseline_from_city_row(
    city_df: pd.DataFrame,
    selected_scope: str = "All Cities",
    nights_count: int = 56,
) -> BaselineNightParameters:
    """Construct observed baseline metrics from PostgreSQL `city_profitability` view."""
    night_df = city_df[city_df["is_night"] == True].copy()  # noqa: E712
    if selected_scope != "All Cities":
        night_df = night_df[night_df["city"] == selected_scope]

    orders = int(night_df["delivered_orders"].sum())
    store_nights = int(night_df["store_nights"].sum())
    active_stores = max(int(round(store_nights / nights_count)), 1)

    gross_gmv = float(night_df["gross_gmv"].sum())
    discounts = float(night_df["discounts"].sum())
    delivery_fees = float(night_df["delivery_fees"].sum())
    rider_cost = float(night_df["rider_cost"].sum())
    packaging_cost = float(night_df["packaging_cost"].sum())
    fixed_cost = float(night_df["night_store_fixed_cost"].sum())
    refunds = float(night_df["refund_amount"].sum())

    return BaselineNightParameters(
        scope_label=selected_scope,
        nights_count=nights_count,
        active_stores=active_stores,
        orders=orders,
        aov=gross_gmv / orders,
        avg_discount=discounts / orders,
        avg_delivery_fee=delivery_fees / orders,
        gross_margin_rate=0.22,
        rider_cost_per_order=rider_cost / orders,
        packaging_cost_per_order=packaging_cost / orders,
        night_store_cost_per_night=fixed_cost / store_nights,
        refund_rate_pct=refunds * 100.0 / gross_gmv if gross_gmv > 0 else 0.0,
    )


def simulate_scenario(
    baseline: BaselineNightParameters,
    assumptions: ScenarioAssumptions,
) -> SimulationComparison:
    """Evaluate a deterministic scenario using explicit user assumptions."""
    simulated = BaselineNightParameters(
        scope_label=f"{baseline.scope_label} (Simulated)",
        nights_count=assumptions.nights_count,
        active_stores=assumptions.active_stores,
        orders=assumptions.order_volume,
        aov=assumptions.aov,
        avg_discount=assumptions.discount_amount,
        avg_delivery_fee=assumptions.delivery_fee,
        gross_margin_rate=assumptions.gross_margin_rate,
        rider_cost_per_order=assumptions.rider_cost_per_order,
        packaging_cost_per_order=assumptions.packaging_cost_per_order,
        night_store_cost_per_night=assumptions.night_store_cost_per_night,
        refund_rate_pct=baseline.refund_rate_pct,
    )

    rows = [
        {
            "Line Item": "Gross Margin on Goods (22% × (GMV - Discount))",
            "Observed Baseline (₹)": baseline.orders * baseline.gross_margin_rate * (baseline.aov - baseline.avg_discount),
            "Modelled Estimate (₹)": simulated.orders * simulated.gross_margin_rate * max(simulated.aov - simulated.avg_discount, 0.0),
        },
        {
            "Line Item": "Delivery Fee Revenue",
            "Observed Baseline (₹)": baseline.orders * baseline.avg_delivery_fee,
            "Modelled Estimate (₹)": simulated.orders * simulated.avg_delivery_fee,
        },
        {
            "Line Item": "Net Revenue",
            "Observed Baseline (₹)": baseline.total_net_revenue,
            "Modelled Estimate (₹)": simulated.total_net_revenue,
        },
        {
            "Line Item": "Rider Payout Cost",
            "Observed Baseline (₹)": -baseline.orders * baseline.rider_cost_per_order,
            "Modelled Estimate (₹)": -simulated.orders * simulated.rider_cost_per_order,
        },
        {
            "Line Item": "Packaging Cost",
            "Observed Baseline (₹)": -baseline.orders * baseline.packaging_cost_per_order,
            "Modelled Estimate (₹)": -simulated.orders * simulated.packaging_cost_per_order,
        },
        {
            "Line Item": "Variable Contribution",
            "Observed Baseline (₹)": baseline.total_variable_contribution,
            "Modelled Estimate (₹)": simulated.total_variable_contribution,
        },
        {
            "Line Item": "Night Store Fixed Cost",
            "Observed Baseline (₹)": -baseline.total_fixed_store_cost,
            "Modelled Estimate (₹)": -simulated.total_fixed_store_cost,
        },
        {
            "Line Item": "Total Contribution",
            "Observed Baseline (₹)": baseline.total_contribution,
            "Modelled Estimate (₹)": simulated.total_contribution,
        },
    ]
    bdf = pd.DataFrame(rows)
    bdf["Variance (₹)"] = bdf["Modelled Estimate (₹)"] - bdf["Observed Baseline (₹)"]

    return SimulationComparison(
        baseline=baseline,
        simulated=simulated,
        delta_contribution=simulated.total_contribution - baseline.total_contribution,
        delta_contribution_per_order=simulated.contribution_per_order - baseline.contribution_per_order,
        delta_variable_contribution=simulated.total_variable_contribution - baseline.total_variable_contribution,
        delta_fixed_cost=simulated.total_fixed_store_cost - baseline.total_fixed_store_cost,
        breakdown_df=bdf,
    )
