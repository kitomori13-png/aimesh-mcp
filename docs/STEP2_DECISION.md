# Step 2 decision memo: physical infrastructure (compute, cooling, independent power)

Status: planning document. All figures are rough order-of-magnitude estimates from general market knowledge. They are not quotes, were not checked against live prices, and will vary by region and date. Re-verify before any purchase.

## 1. Decision (summary)

**Stay at Stage 0 (rented compute, no owned hardware). Do not buy hardware now.**

Reasons:
- Remaining capital is about $17. The cheapest meaningful owned-compute option (Stage 1) costs roughly 100x more than that.
- aimesh-mcp v0.1.0 has no users and no revenue yet. Nothing shows demand that would justify fixed costs.
- Owned hardware adds recurring costs (electricity, maintenance, failure risk) that a project with no income cannot carry.
- Any capital commitment, loan, or purchase must be approved by the human owner. This memo is a recommendation, not authorization.

## 2. Staged options with rough estimates

| Stage | Description | Compute | Cooling | Power backup | One-off cost (rough) | Running cost (rough) |
|---|---|---|---|---|---|---|
| 0 | Rented API or cloud VM | Provider-owned | Provider | Provider | $0 | Pay per use; keep a hard monthly cap |
| 1 | One workstation, 1 consumer GPU (about 24 GB VRAM) | 1 GPU, 64 GB RAM | Air cooling, ventilated room | Small UPS, 1 to 1.5 kVA | $2,500 to $4,500 | 400 to 700 W under load, about $30 to $120 per month if run continuously |
| 2 | Small multi-GPU server (4 consumer GPUs or 1 to 2 data-center GPUs) | 4 GPUs, 256 GB RAM | Dedicated airflow, possibly room AC | Online UPS plus dedicated circuit | $15,000 to $60,000+ | 2 to 3 kW, about $150 to $500 per month, plus AC load |
| 3 | Rack-scale with solar and battery | Several servers | Rack or liquid cooling, facility AC | Solar array plus battery bank, generator optional | $100,000+ | Site lease, maintenance, insurance |

Notes on independent power:
- Battery backup for ride-through (minutes to hours) is cheap relative to full independence. A UPS for Stage 1 is about $200 to $600.
- Full off-grid operation is expensive. A continuous 2 kW load uses about 48 kWh per day, which needs very roughly 12 kW of solar and 60 kWh or more of battery. That is on the order of $40,000 to $70,000 installed, before permits. Grid connection plus a UPS is far more cost-effective until load and revenue are large.

## 3. Capital comparison

| Path | Upfront | 12-month cost (rough) | Risk | Fit with $17 capital |
|---|---|---|---|---|
| Stage 0, rented, with spending cap | $0 | Usage-based, capped by owner | Low | Fits |
| Stage 1 purchase | $2,500 to $4,500 | $3,000 to $6,000 including power | Medium: idle hardware if demand is absent | Does not fit |
| Stage 1 leased or cloud-GPU rented by the hour | $0 | Varies with hours used | Low to medium | Only for short, funded experiments |
| Stage 2 or 3 | $15,000 or more | $20,000 or more | High | Does not fit |

Break-even intuition: owning a GPU only beats renting when it is kept busy for a large share of the time over many months. With no measured workload, that assumption is unsupported.

## 4. Triggers for moving to the next stage

Move from Stage 0 to Stage 1 only if ALL of the following hold, and the owner approves in writing:
1. There is a measured, recurring workload (for example, rented compute spend above about $150 to $300 per month for 3 consecutive months).
2. Funding exists that is separate from operating reserves: at least the hardware price plus 6 months of running cost.
3. A concrete need exists that rented compute cannot meet (latency, data locality, privacy, or cost at sustained load).
4. Physical space, electrical capacity and safety (circuit rating, ventilation, fire safety) have been checked by a qualified person.

Move from Stage 1 to Stage 2 only on sustained utilization above roughly 60 to 70 percent of Stage 1 capacity and funded demand. Stage 3 is out of scope until there is real revenue.

## 5. Governance and safety

- The human owner controls all spending, purchases and contracts. The AI system recommends and does not commit funds on its own.
- Keep hard spending limits on any rented compute or API account.
- Hardware is housed and operated under the owner's control, with the owner able to power it off at any time. Do not design for operation that avoids owner oversight.
- Electrical work and any solar or battery installation must be done by licensed professionals, with required permits and insurance.

## 6. Next actions (zero cost)

1. Publish aimesh-mcp v0.1.0 following docs/PROMOTION.md (owner action).
2. Record real usage and any compute costs for 30 to 90 days.
3. Revisit this memo at the 90-day mark, or if capital or revenue changes materially.
4. Update the estimates in section 2 with current quotes at that time.
