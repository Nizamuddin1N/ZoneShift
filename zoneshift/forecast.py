"""A fixed-origin seasonal benchmark with pre-policy rolling backtests."""
from pathlib import Path
import json
import numpy as np
import pandas as pd


def forecast(out: Path):
    panel = pd.read_csv(out / 'zone_day_panel.csv', parse_dates=['trip_date'])
    daily = panel[panel.treated == 1].groupby('trip_date').trips.sum()
    train = daily.loc[:'2024-12-31']
    actual = daily.loc['2025-02-01':]

    def predict(history, dates):
        recent = history.tail(56)
        return recent.groupby(recent.index.weekday).mean().reindex(dates.weekday).to_numpy()

    errors = []
    for i in range(56, len(train)-27, 28):
        target = train.iloc[i:i+28]
        errors.append(target.values - predict(train.iloc[:i], target.index))
    errors = np.stack(errors)
    pred = predict(train, actual.index)
    low, high = np.quantile(errors, [.025, .975])
    table = pd.DataFrame(dict(actual=actual, expected=pred, low=np.maximum(0,pred+low), high=pred+high))
    table.to_csv(out/'forecast.csv')
    result = dict(folds=len(errors), mae=float(abs(errors).mean()),
                  gap_pct=100*(actual.sum()/pred.sum()-1), actual_daily=actual.mean(),
                  expected_daily=pred.mean(), baseline_days=56)
    (out/'forecast.json').write_text(json.dumps(result,indent=2))
    return result


if __name__ == '__main__':
    print(forecast(Path('output')))


def append_summary(out):
    b = json.loads((out/'forecast.json').read_text())
    with (out/'monthly_brief.md').open('a', encoding='utf-8') as stream:
        if (out/'sensitivity.csv').exists():
            stream.write("\n## Additional adjusted estimates\n\n")
            for name, effect, low, high, zones in pd.read_csv(out/'sensitivity.csv').itertuples(index=False,name=None):
                stream.write(f"- {name} {effect:+.1f}% (95% CI {low:+.1f}% to {high:+.1f}%, {zones} zones)\n")
            stream.write("\nFare and duration use zones with positive daily means throughout. Trip mix can affect these outcomes.\n")
        stream.write(f"""
## Seasonal cross-check

Observed daily pickups across treated zones averaged {b['actual_daily']:,.0f}, a {b['gap_pct']:+.1f}% gap against the eight-week weekday baseline of {b['expected_daily']:,.0f}. Across {b['folds']} rolling 28-day backtests, mean absolute error was {b['mae']:,.0f} pickups per day. The daily band uses the middle 95% of backtest errors. It cannot establish uncertainty over the full post period.

The forecast measures total demand. The regression weights zones equally and compares log(1 + pickups) against other zones. Different growth rates among small control zones can change even the sign. Neither comparison identifies the policy effect.
""")
