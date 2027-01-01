# Analytics

## Forecast

For each bin, four methods compete on that bin's own history: moving average, exponential smoothing, Holt-Winters with a weekly pattern, and gradient boosting. Each predicts two weeks that are already known, up to four times. The one with the smallest error makes the forecast. Single extraordinary days, such as a theft, are capped first.

The dashboard shows the expected run-out date and an early and late date that should contain the real one about 8 times in 10.

### How good is it?

90 invented items the models had never seen, 120 days of history each, 8 to 25 days of stock left:

| Kind of demand | Average error of the run-out date |
|---|---|
| Factory parts, steady with a weekly pattern | 4.4 % |
| Retail, busy weekends | 8.4 % |
| Spices, few pieces a day | 9.9 % |
| **All** | **7.6 %** (target: under 15 %) |

The worst single case was 47.5 %, a slow item where one or two sales change the picture. The real date fell inside the shown range in 96 % of cases.

**These numbers come from simulated demand.** Real customers have holidays, promotions and supply gaps. Repeat `backend/tests/kpi_report.py` on pilot data before you quote a figure to a customer.

## Reorder

- Safety stock = z × daily error × √(delivery days + 1)
- Reorder point = expected use over (delivery days + 1) + safety stock
- Quantity = use over delivery days + cover days + safety stock, minus stock here and on order, rounded up to full packs

The "chance of not running out" set for the item gives z: 95 % is 1.64.

StockSense suggests and records orders. It does not send anything to a supplier.

## Discrepancies

| Check | Rule |
|---|---|
| No card | Weight removed without a known card in the last 30 s |
| Bulk | Removal at or above the limit of the bin |
| After hours | Removal outside the site's opening hours |
| Unusual amount | More than the median plus six robust standard deviations of the last 200 removals, once 20 are known |
| Changed while offline | The count after a restart differs from before by at least 2 units and 2 % |
| Record against shelf | The record only changes with authorised movements. The difference is what is missing |

When a manager closes an alert as "a loss", it stays in the loss report. When it is "legitimate", it moves to normal use.
