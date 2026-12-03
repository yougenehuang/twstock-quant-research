# Phase B: Execution Variants

Fixed 2,582-candidate pool throughout (spec rule 7). Period=5 SMA (matching v3-mod's actual mechanism; MA period is Phase C's question). True daily mark-to-market via the corrected Phase A engine.

**Weak_open interpretation for E1/E2** (documented per rule 0.1, not a silent substitution): E0's weak_open exists to check for follow-through after an uncertain limit fill. E1/E2 decide using day j's already-known close, so the proximity-band condition itself is the confirmation gate. Strong/weak is still computed (`close[j]` vs `ma[j]*(1+MINUP)`) to decide TP/SL/hold-race vs next-day-open exit, preserving the exit structure's meaning -- but there's no analogous *additional* post-entry bail-out layered on top for these variants.

## E0: resting limit at prior-day MA (control)

n=797, participation=30.9%, deployment=33.8%, CAGR=+16.3%, MDD=-11.9%, Calmar=1.37, EV(gated)=+0.61%, WR(gated)=47.8%, return-on-deployed-capital=+48.4%

## E1: close proximity, fill at close

| Band | Penalty | n | Participation | Deployment | CAGR | MDD | Calmar | EV | WR | RoDC |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.5% | 0.00% | 415 | 72.4% | 5.2% | -8.7% | -38.8% | -0.22 | -0.76% | 21.4% | -165.5% |
| 0.5% | 0.10% | 415 | 72.4% | 5.2% | -9.8% | -42.9% | -0.23 | -0.86% | 18.8% | -187.4% |
| 0.5% | 0.20% | 415 | 72.4% | 5.2% | -11.0% | -46.7% | -0.23 | -0.96% | 15.9% | -209.0% |
| 0.5% | 0.30% | 415 | 72.4% | 5.2% | -12.1% | -50.2% | -0.24 | -1.05% | 14.0% | -230.2% |
| 1.0% | 0.00% | 764 | 73.4% | 9.6% | -16.1% | -61.3% | -0.26 | -0.78% | 20.5% | -167.6% |
| 1.0% | 0.10% | 764 | 73.4% | 9.6% | -18.0% | -65.8% | -0.27 | -0.88% | 17.7% | -187.6% |
| 1.0% | 0.20% | 764 | 73.4% | 9.6% | -19.9% | -69.8% | -0.28 | -0.98% | 15.4% | -207.2% |
| 1.0% | 0.30% | 764 | 73.4% | 9.6% | -21.7% | -73.4% | -0.30 | -1.07% | 13.9% | -226.2% |
| 1.5% | 0.00% | 1013 | 74.3% | 26.6% | -15.3% | -61.3% | -0.25 | -0.64% | 26.9% | -57.7% |
| 1.5% | 0.10% | 1013 | 74.3% | 26.7% | -18.1% | -67.6% | -0.27 | -0.75% | 24.5% | -68.1% |
| 1.5% | 0.20% | 1013 | 74.3% | 26.6% | -20.6% | -72.1% | -0.29 | -0.85% | 22.5% | -77.6% |
| 1.5% | 0.30% | 1013 | 74.3% | 26.3% | -22.8% | -75.9% | -0.30 | -0.94% | 21.0% | -86.9% |
| 2.0% | 0.00% | 1187 | 74.2% | 35.6% | -15.9% | -64.5% | -0.25 | -0.59% | 29.6% | -44.7% |
| 2.0% | 0.10% | 1187 | 74.2% | 35.7% | -18.7% | -70.2% | -0.27 | -0.69% | 27.5% | -52.2% |
| 2.0% | 0.20% | 1187 | 74.2% | 35.6% | -21.2% | -74.5% | -0.28 | -0.78% | 25.7% | -59.4% |
| 2.0% | 0.30% | 1187 | 74.2% | 35.4% | -23.1% | -77.6% | -0.30 | -0.86% | 24.3% | -65.4% |

The 0% penalty column is the 盤後定價交易 (closing-price auction) case -- legitimate but capacity-limited, not the headline number per spec §2 E1.


## E2: next-day open after confirmed touch

| Band | n | Participation | Deployment | CAGR | MDD | Calmar | EV | WR | RoDC | Gap mean | Gap P5/P95 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.5% | 415 | 72.4% | 5.3% | -9.1% | -42.5% | -0.21 | -0.75% | 29.9% | -172.5% | +0.16% | -1.48%/+2.11% |
| 1.0% | 764 | 73.4% | 9.6% | -18.6% | -68.1% | -0.27 | -0.89% | 29.2% | -193.9% | +0.14% | -1.70%/+2.10% |
| 1.5% | 1013 | 74.3% | 25.4% | -21.0% | -74.8% | -0.28 | -0.82% | 32.4% | -82.6% | +0.15% | -1.78%/+2.11% |
| 2.0% | 1187 | 74.2% | 34.6% | -22.4% | -77.4% | -0.29 | -0.81% | 33.7% | -64.9% | +0.16% | -1.82%/+2.12% |

## E3: limit with close fallback (band=1.0%, penalty=0.20% for the fallback leg)

n=1113 (1061 via limit, 432 via fallback), participation=43.1%, deployment=37.0%, CAGR=+6.6%, MDD=-18.0%, Calmar=0.37, EV(gated)=+0.19%, WR(gated)=39.0%, return-on-deployed-capital=+18.0%


**Fallback subset alone** (trades E0 would have missed entirely): n=316, EV=-0.88%, WR=16.8%


## Adverse-selection thesis: does E3 beat E0?

**No.** E3 Calmar 0.37 vs E0 1.37, CAGR +6.6% vs +16.3%. Forcing E0's missed trades at a worse price does not improve the result -- the thesis does not hold as stated. The fallback subset's own EV (-0.88%, WR 16.8%) is the direct evidence: weak or negative, meaning the trades E0 misses genuinely were the worse half after all.


## Best variant by Calmar: E0 (1.37)

**Gate B (best variant Calmar >= 3.0): FAIL**
 -- no execution variant tested clears the gate. Per spec §6, the strategy does not proceed to live capital, and per spec order step 5, this triggers writing `summary_v2.md` -- though Phases C/D still run per the spec's explicit order (step 3-4 precede step 5), to fully characterize what was tested.
