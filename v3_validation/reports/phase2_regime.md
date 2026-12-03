# Phase 2.1: Regime Split

Bull = TAIEX>200MA & 5d-slope(200MA)>0 & not crossed in trailing 20d. Bear = TAIEX<200MA. Choppy = everything else (incl. TAIEX>200MA with flat/negative slope, or a 200MA cross within the trailing 20 days). Trade population = **portfolio-realized (filled) trades only**, n=1,495 (see Phase 0 point 3 on filled vs. candidate population).

| Regime | n | WR | EV | PF | Calendar days | % of sample |
|---|---|---|---|---|---|---|
| Bull | 866 | 55.8% | +1.23% | 1.50 | 647 | 49.3% |
| Bear | 406 | 53.9% | +1.45% | 1.88 | 481 | 36.6% |
| Choppy | 223 | 60.5% | +1.79% | 1.95 | 185 | 14.1% |

### Secondary cut: TAIEX 20-day realized volatility terciles

| Vol tercile | n | WR | EV | PF |
|---|---|---|---|---|
| Low | 546 | 55.7% | +1.41% | 1.76 |
| Mid | 500 | 50.4% | +0.93% | 1.63 |
| High | 449 | 62.6% | +1.82% | 1.49 |