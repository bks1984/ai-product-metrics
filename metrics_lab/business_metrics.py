"""Top floor: business metrics -- *Does that value pay off for the company?*

Seen from the **vendor's** side (the company that builds and sells the AI
product), not the customer whose employees use it.

Revenue, MRR / ARR, ARPU, CAC, LTV (simple and churn-based), LTV:CAC,
CAC payback and profit margin.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Mapping, Sequence


@dataclass
class Account:
    """A paying customer account on a per-seat licence plus a one-time setup fee."""

    account_id: str
    signed: date
    seats: int
    price_per_seat: float
    implementation_fee: float = 0.0
    churned: date | None = None

    def active_in(self, month: date) -> bool:
        m = month.replace(day=1)
        start = self.signed.replace(day=1)
        end = self.churned.replace(day=1) if self.churned else None
        return start <= m and (end is None or m < end)

    @property
    def monthly_licence(self) -> float:
        return self.seats * self.price_per_seat


def _same_month(a: date, b: date) -> bool:
    return (a.year, a.month) == (b.year, b.month)


def mrr(accounts: Sequence[Account], month: date) -> float:
    """Monthly recurring revenue: billable seats x price. Excludes one-time fees."""
    return sum(a.monthly_licence for a in accounts if a.active_in(month))


def arr(mrr_value: float) -> float:
    """Annual run rate = current MRR x 12. A projection, available any month."""
    return mrr_value * 12


def revenue(accounts: Sequence[Account], month: date) -> float:
    """All income in the month, including one-time implementation fees."""
    one_time = sum(a.implementation_fee for a in accounts if _same_month(a.signed, month))
    return mrr(accounts, month) + one_time


def one_time_revenue(accounts: Sequence[Account], month: date) -> float:
    return revenue(accounts, month) - mrr(accounts, month)


def arpu(revenue_value: float, users: int) -> float:
    """Revenue for a period / users (seats or accounts) in the same period."""
    return revenue_value / users if users else 0.0


def cac(acquisition_spend: float, new_customers: int) -> float:
    """Sales + marketing + presales spend / new paying accounts, same period."""
    if new_customers == 0:
        raise ValueError("no new customers in the period: CAC is undefined")
    return acquisition_spend / new_customers


def ltv_simple(monthly_revenue_per_customer: float, years: float) -> float:
    """Monthly revenue x 12 x expected years."""
    return monthly_revenue_per_customer * 12 * years


def ltv_from_churn(arpa_monthly: float, monthly_churn: float, gross_margin: float = 1.0) -> float:
    """ARPA x gross margin / monthly churn. Expected lifetime = 1 / churn months."""
    if monthly_churn <= 0:
        raise ValueError("monthly churn must be > 0")
    return arpa_monthly * gross_margin / monthly_churn


def ltv_to_cac(ltv: float, cac_value: float) -> float:
    """3:1 or better is the usual bar for a healthy go-to-market."""
    return ltv / cac_value


def cac_payback_months(cac_value: float, arpa_monthly: float, gross_margin: float = 1.0) -> float:
    return cac_value / (arpa_monthly * gross_margin)


@dataclass
class PnL:
    revenue: float
    expenses: Mapping[str, float] = field(default_factory=dict)

    @property
    def total_expenses(self) -> float:
        return sum(self.expenses.values())

    @property
    def profit(self) -> float:
        return self.revenue - self.total_expenses

    @property
    def margin(self) -> float:
        """Profit / revenue: how much of every 100 earned the company keeps."""
        return self.profit / self.revenue if self.revenue else 0.0


def inr(amount: float) -> str:
    """Format rupees in lakh / crore, the way the session's examples are written."""
    def trim(x: str) -> str:
        return x.rstrip("0").rstrip(".") if "." in x else x

    if abs(amount) >= 1e7:
        return f"₹{trim(f'{amount / 1e7:,.2f}')} cr"
    if abs(amount) >= 1e5:
        return f"₹{trim(f'{amount / 1e5:,.1f}')} L"
    return f"₹{amount:,.0f}"
