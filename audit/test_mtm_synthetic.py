# -*- coding: utf-8 -*-
"""
audit/test_mtm_synthetic.py

10 個手算合成測試案例，同時餵給 src/mtm_engine.py（simulate_mtm）與
audit/mtm_engine_ref.py（simulate）兩份獨立實作，比對兩者是否一致，並與
手算的期望值比對。每個案例的算式寫在對應函式的註解中。

執行：python audit/test_mtm_synthetic.py
"""
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "v3_validation", "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mtm_engine import simulate_mtm  # noqa: E402  (src 版本)
import mtm_engine_ref as ref  # noqa: E402  (獨立重寫版本)

TOL = 1e-9
results = []


def mkdf(dates, closes, opens=None, highs=None, lows=None):
    dates = pd.to_datetime(dates)
    opens = opens or closes
    highs = highs or closes
    lows = lows or closes
    return pd.DataFrame(dict(date=dates, open=opens, high=highs, low=lows, close=closes,
                              volume=[1_000_000] * len(dates)))


def run_both(trades, dfs, cal_dates, maxslots=6):
    def get_df(sym):
        return dfs[sym]
    a = simulate_mtm(trades, get_df, lambda: cal_dates, maxslots=maxslots)
    b = ref.simulate(trades, get_df, cal_dates, maxslots=maxslots)
    return a, b


def check(name, a, b, expected_returns, note=""):
    """expected_returns: list of (date, expected_daily_return) 手算期望值。"""
    a_idx = a.set_index("date")["portfolio_return"]
    b_idx = b.set_index("date")["portfolio_return"]
    max_diff_ab = float(np.max(np.abs(a_idx.values - b_idx.values))) if len(a_idx) else 0.0

    exp_diffs = []
    for d, exp_r in expected_returns:
        d = pd.Timestamp(d)
        got_a = a_idx.get(d, None)
        got_b = b_idx.get(d, None)
        if got_a is None or got_b is None:
            exp_diffs.append((d, exp_r, got_a, got_b, "MISSING"))
            continue
        diff_a = abs(got_a - exp_r)
        diff_b = abs(got_b - exp_r)
        ok = diff_a < 1e-6 and diff_b < 1e-6
        exp_diffs.append((d, exp_r, got_a, got_b, "PASS" if ok else "FAIL"))

    all_pass = max_diff_ab < TOL and all(row[-1] == "PASS" for row in exp_diffs)
    results.append(dict(name=name, max_diff_ab=max_diff_ab, exp_diffs=exp_diffs,
                         all_pass=all_pass, note=note))
    return all_pass


# ─────────────────────── 案例 1：單一部位持有 3 天，100→110→95→105 ───────────────────────
def case1():
    """
    entry_idx=0, entry_price=100（=close[0]，進場當日報酬為 0）
    close: [100, 110, 95, 105]，exit_idx=3（第 3 天出場）
    毛報酬（無成本調整）= 105/100 - 1 = 0.05，設 net_return=0.05 使出場日校準後
    不受成本影響，單純測試逐日價格路徑是否正確還原。

    手算：
      day0 (進場日) = 100/100 - 1 = 0
      day1 (中間日) = 110/100 - 1 = 0.10
      day2 (中間日) = 95/110 - 1 = -0.1363636...
      day3 (出場日，校準) = (1+0.05)/(95/100) - 1 = 1.05/0.95 - 1 = 0.1052631...
      驗算連乘積 = 1 * 1.10 * 0.8636364 * 1.1052632 = 1.05  ✓
    """
    dates = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"]
    df = mkdf(dates, [100, 110, 95, 105])
    dfs = {"T1": df}
    cal_dates = list(pd.to_datetime(dates))
    trades = pd.DataFrame([dict(symbol="T1", entry_date=dates[0], entry_idx=0, entry_price=100.0,
                                 exit_idx=3, exit_price=105.0, return_pct=0.05, turnover=1e8)])
    a, b = run_both(trades, dfs, cal_dates, maxslots=1)
    expected = [(dates[0], 0.0), (dates[1], 0.10), (dates[2], 95 / 110 - 1), (dates[3], 1.05 / 0.95 - 1)]
    return check("案例1_三日持有價格路徑", a, b, expected)


# ─────────────────────── 案例 2：同日進場同日出場 ───────────────────────
def case2():
    """
    entry_idx = exit_idx = 0，net_return = 0.02。
    規格：同日進出，直接回傳 net_return 作為當日報酬，不涉及價格路徑。
    手算：day0 = 0.02
    """
    dates = ["2024-01-01", "2024-01-02"]
    df = mkdf(dates, [100, 101])
    dfs = {"T2": df}
    cal_dates = list(pd.to_datetime(dates))
    trades = pd.DataFrame([dict(symbol="T2", entry_date=dates[0], entry_idx=0, entry_price=100.0,
                                 exit_idx=0, exit_price=102.0, return_pct=0.02, turnover=1e8)])
    a, b = run_both(trades, dfs, cal_dates, maxslots=1)
    expected = [(dates[0], 0.02)]
    return check("案例2_同日進出", a, b, expected)


# ─────────────────────── 案例 3：兩部位重疊，一賺一賠 ───────────────────────
def case3():
    """
    兩檔股票同日進場，各持有 1 天（entry_idx=0, exit_idx=1）。
    A: entry_price=100=close[0]，net_return=+0.08
    B: entry_price=50=close[0]，net_return=-0.05
    6 槽等權，equity 初始=1.0，故每筆 alloc = 1/6。

    手算：
      day0（進場日）：A、B 當日報酬皆為 0（entry_price=close[0]），
                     equity 不變 = 1.0，portfolio_return = 0
      day1（出場日，1 日持有 -> exit_idx=entry_idx+1，故 exit 日報酬直接
            等於 net_return，因為「中間日」迴圈是空的，gross_to_day_before_exit
            維持初始值 close[0]/entry_price = 1）：
        A 部位市值 = (1/6) * 1.08 = 0.18
        B 部位市值 = (1/6) * 0.95 = 0.1583333...
        cash = 1 - 2/6 = 0.6666667
        equity = 0.6666667 + 0.18 + 0.1583333 = 1.005
        portfolio_return = 1.005/1.0 - 1 = 0.005（+0.5%）
    """
    dates = ["2024-01-01", "2024-01-02"]
    dfA = mkdf(dates, [100, 108])
    dfB = mkdf(dates, [50, 47])
    dfs = {"A3": dfA, "B3": dfB}
    cal_dates = list(pd.to_datetime(dates))
    trades = pd.DataFrame([
        dict(symbol="A3", entry_date=dates[0], entry_idx=0, entry_price=100.0,
             exit_idx=1, exit_price=108.0, return_pct=0.08, turnover=2e8),
        dict(symbol="B3", entry_date=dates[0], entry_idx=0, entry_price=50.0,
             exit_idx=1, exit_price=47.0, return_pct=-0.05, turnover=1e8),
    ])
    a, b = run_both(trades, dfs, cal_dates)
    expected = [(dates[0], 0.0), (dates[1], 0.005)]
    return check("案例3_重疊部位一賺一賠", a, b, expected)


# ─────────────────────── 案例 4：完全空手期間 ───────────────────────
def case4():
    """
    無任何交易，5 個交易日。
    手算：equity 每天恰好等於 1.0（現金），逐日報酬恰好等於 0，無波動。
    """
    dates = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]
    dfs = {}
    cal_dates = list(pd.to_datetime(dates))
    trades = pd.DataFrame(columns=["symbol", "entry_date", "entry_idx", "entry_price",
                                    "exit_idx", "exit_price", "return_pct", "turnover"])
    a, b = run_both(trades, dfs, cal_dates)
    expected = [(d, 0.0) for d in dates]
    ok = check("案例4_完全空手", a, b, expected)
    eq_a = (1 + a["portfolio_return"]).cumprod()
    eq_b = (1 + b["portfolio_return"]).cumprod()
    extra_ok = np.allclose(eq_a.values, 1.0) and np.allclose(eq_b.values, 1.0)
    results[-1]["note"] = f"equity 全程恆等於 1.0：{'通過' if extra_ok else '失敗'}"
    return ok and extra_ok


# ─────────────────────── 案例 5：除權息日（揭露既有限制，非通過/失敗測試）───────────────────────
def case5():
    """
    模擬一檔股票在持有期間遇到除息：day1 收盤 102，day2 因除息「帳面」跌到 97
    （模擬每股配息 5 元，但現金股利未入帳）。
    entry_idx=0（entry_price=100=close[0]），exit_idx=3，net_return 給定為 0.03
    （不影響本測試重點，重點在中間日 day2 的報酬計算）。

    手算 day2（中間日）＝ close[2]/close[1] - 1 = 97/102 - 1 = -0.0490196...

    這不是一個「通過/失敗」測試，而是驗證兩份實作在遇到除權息時的行為是否
    一致（一致，但都沒有把現金股利加回，見 task1 報告）。
    """
    dates = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"]
    df = mkdf(dates, [100, 102, 97, 100])
    dfs = {"XDR": df}
    cal_dates = list(pd.to_datetime(dates))
    trades = pd.DataFrame([dict(symbol="XDR", entry_date=dates[0], entry_idx=0, entry_price=100.0,
                                 exit_idx=3, exit_price=100.0, return_pct=0.03, turnover=1e8)])
    a, b = run_both(trades, dfs, cal_dates, maxslots=1)
    expected_day2 = 97 / 102 - 1
    expected = [(dates[2], expected_day2)]
    ok = check("案例5_除權息日", a, b, expected,
               note=f"day2 報酬 = {expected_day2:+.4%}，來自除息造成的帳面價格下跌，"
                    f"對應的現金股利完全未入帳（幻影虧損，見 task1 報告 5 之量化）")
    return ok


# ─────────────────────── 案例 6：停牌日（無報價日應延續前值）───────────────────────
def case6():
    """
    交易日曆有 4 天 [d0,d1,d2,d3]，但股票自己的價格表「跳過」d1（模擬停牌，
    當天完全沒有報價紀錄）。股票自身列索引：0=d0(close100), 1=d2(close105),
    2=d3(close108)。entry_idx=0, exit_idx=2（股票自身列索引），net_return=0.08。

    手算：
      d0（進場日）= 100/100 - 1 = 0
      d1（停牌日，股票日期序列中不存在此日期）：
        兩份實作對「找不到報價的日子」都是用 dict.get(day, 0.0) 取值，
        故該日部位市值原地不動，報酬視為 0（非缺失、非內插）
      d2（股票自身列索引1，中間日迴圈涵蓋）= close[1]/close[0] - 1 = 105/100-1 = 0.05
        （這一步的價格比例本來就是「停牌前 -> 停牌後」直接跳過停牌日，屬正確行為）
      d3（出場日，股票自身列索引2，校準）
        = (1+0.08)/(105/100) - 1 = 1.08/1.05 - 1 = 0.0285714...
      驗算連乘積 = 1 * 1.0 * 1.05 * 1.0285714 = 1.08  ✓
    """
    all_dates = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"]
    stock_dates = ["2024-01-01", "2024-01-03", "2024-01-04"]  # 跳過 d1
    df = mkdf(stock_dates, [100, 105, 108])
    dfs = {"HALT": df}
    cal_dates = list(pd.to_datetime(all_dates))
    trades = pd.DataFrame([dict(symbol="HALT", entry_date=stock_dates[0], entry_idx=0, entry_price=100.0,
                                 exit_idx=2, exit_price=108.0, return_pct=0.08, turnover=1e8)])
    a, b = run_both(trades, dfs, cal_dates, maxslots=1)
    expected = [
        (all_dates[0], 0.0),
        (all_dates[1], 0.0),  # 停牌日：原地不動
        (all_dates[2], 105 / 100 - 1),
        (all_dates[3], 1.08 / 1.05 - 1),
    ]
    return check("案例6_停牌日延續前值", a, b, expected)


# ─────────────────────── 案例 7：漲停鎖死無法成交（範圍澄清 + 穩健性檢查）───────────────────────
def case7():
    """
    本案例實際上測試的是交易建構邏輯（例如 E0 的 low[j] <= limit 判斷），而非
    MTM 引擎本身：引擎的職責是把「已經確定成交」的紀錄逐日重新估價，它不會、
    也不應該重新驗證某筆進場在當天是否真的可能成交。

    這裡改成測試一個相鄰但真實存在的風險：如果不小心餵給引擎一筆 entry_price
    不在當日 [low, high] 範圍內的異常紀錄（模擬「鎖死根本不可能用這個價格成交」
    的資料錯誤），引擎是否會靜默接受、產生一條看似正常但其實基於不可能發生的
    成交價的權益曲線，而不會主動報錯。

    手算：entry_price=100，但當天 low=110（股價當天最低也有 110，代表 100 這個
    進場價根本不可能成交）。exit_idx=1，net_return=0.05。
      day0 = close[0]/entry_price - 1 = 112/100 - 1 = 0.12（引擎會算出這個數字，
             即使 100 這個進場價本來就不該存在）
      day1（出場日）= (1.05)/(112/100) - 1 = 1.05/1.12 - 1 = -0.0625
    """
    dates = ["2024-01-01", "2024-01-02"]
    df = mkdf(dates, [112, 115], opens=[111, 113], highs=[113, 116], lows=[110, 112])
    dfs = {"LOCK": df}
    cal_dates = list(pd.to_datetime(dates))
    trades = pd.DataFrame([dict(symbol="LOCK", entry_date=dates[0], entry_idx=0, entry_price=100.0,
                                 exit_idx=1, exit_price=115.0, return_pct=0.05, turnover=1e8)])
    a, b = run_both(trades, dfs, cal_dates, maxslots=1)
    expected = [(dates[0], 112 / 100 - 1), (dates[1], 1.05 / 1.12 - 1)]
    ok = check("案例7_鎖死無法成交_範圍澄清與穩健性", a, b, expected,
               note="引擎對 entry_price 不在當日 low/high 範圍內的異常紀錄沒有任何"
                    "斷言或報錯，靜默接受並計算出數字，見 task1 報告建議")
    return ok


# ─────────────────────── 案例 8：手續費與交易稅計入的時點 ───────────────────────
def case8():
    """
    量化「全數在出場日吸收成本」與「進場日計入買方手續費、出場日計入賣方
    手續費與交易稅」兩種時點安排的差異。

    價格路徑同案例1：100 -> 110 -> 95 -> 105（3 日持有）。
    CONFIG：fee_rate=0.001425, fee_discount=0.6, tax_rate=0.003
    買方成本率 = 0.001425*0.6 = 0.000855（0.0855%）
    賣方成本率 = 0.000855 + 0.003 = 0.003855（0.3855%）

    net_return（含真實成本）= (105*(1-0.003855) - 100*(1+0.000855)) / 100
      = (105*0.996145 - 100.0855) / 100 = (104.595225 - 100.0855)/100 = 0.0450975

    本次實作（成本全在出場日校準）：
      day0=0, day1=0.10, day2=95/110-1=-0.1363636
      day3(出場校準) = (1.0450975)/(0.95) - 1 = 0.1001026...

    另一種時點安排（買方成本在進場日、賣方成本在出場日，僅供比較，不是本次
    程式碼的實作）：
      day0_alt = 100/(100*1.000855) - 1 = 1/1.000855 - 1 = -0.0008543
      day1=0.10, day2=-0.1363636（不變，中間日不受影響）
      day3_alt = 105*(1-0.003855)/95 - 1 = 104.595225/95 - 1 = 0.1010024...

    差異：day0 相差 0.0008543（0.085 個百分點），day3 相差約 0.0009（0.09 個
    百分點）。屬於小於千分之一的差異，對 CAGR 完全無影響（總報酬相同），對
    MDD/beta 的影響量級遠小於其他已發現的 bug，判定為揭露但不列入 bug 計數
    的建模簡化。
    """
    dates = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"]
    df = mkdf(dates, [100, 110, 95, 105])
    dfs = {"FEE": df}
    cal_dates = list(pd.to_datetime(dates))
    net_return = (105 * (1 - 0.003855) - 100 * (1 + 0.000855)) / 100
    trades = pd.DataFrame([dict(symbol="FEE", entry_date=dates[0], entry_idx=0, entry_price=100.0,
                                 exit_idx=3, exit_price=105.0, return_pct=net_return, turnover=1e8)])
    a, b = run_both(trades, dfs, cal_dates, maxslots=1)
    exit_calibrated = (1 + net_return) / 0.95 - 1
    expected = [(dates[0], 0.0), (dates[1], 0.10), (dates[2], 95 / 110 - 1), (dates[3], exit_calibrated)]
    day0_alt = 100 / (100 * 1.000855) - 1
    day3_alt = 105 * (1 - 0.003855) / 95 - 1
    ok = check("案例8_成本入帳時點", a, b, expected,
               note=f"目前實作 day0={0.0:+.4%}/day3={exit_calibrated:+.4%}；"
                    f"另一時點安排 day0={day0_alt:+.4%}/day3={day3_alt:+.4%}；"
                    f"差異 {abs(exit_calibrated-day3_alt):.4%}（<0.1個百分點），已揭露、不計入 bug")
    return ok


# ─────────────────────── 案例 9：部分成交 ───────────────────────
def case9():
    """
    目前整個專案（E0-E3）從未實作流動性限制下的部分成交模型，本測試僅確認
    引擎底層的資金配置數學在收到「非標準（較小）配置金額」時，是否仍正確按
    比例追蹤損益。

    手算：maxslots 設為 1（簡化），equity 初始 1.0，一般情況下該部位會拿到
    全部 equity/1=1.0；改為手動指定較小的候選池讓它與另一檔股票競爭，模擬
    只吃到一半資金的情境。

    做法：maxslots=2，兩檔股票同時進場，故 A 只能拿到 equity/2=0.5（模擬其
    「本來想要全倉、但因為槽位限制只吃到一半」的部分成交概念）。
    A: entry_price=100=close[0]，1 日持有，net_return=+0.10
    B: entry_price=200=close[0]，1 日持有，net_return=+0.10（相同報酬率，
       用來確認等比例配置下兩者對 equity 的貢獻是成比例的）

    手算：
      day0 = 0（兩者進場日報酬皆 0）
      day1 = 0.5*1.10 + 0.5*1.10 = 1.10，equity=1.10，return=+0.10
      （若拿到全額 1.0 的部位單獨持有，也會是恰好 +0.10，證明配置金額大小
       不影響報酬率的正確性，只影響金額本身，符合線性配置的預期）
    """
    dates = ["2024-01-01", "2024-01-02"]
    dfA = mkdf(dates, [100, 110])
    dfB = mkdf(dates, [200, 220])
    dfs = {"A9": dfA, "B9": dfB}
    cal_dates = list(pd.to_datetime(dates))
    trades = pd.DataFrame([
        dict(symbol="A9", entry_date=dates[0], entry_idx=0, entry_price=100.0,
             exit_idx=1, exit_price=110.0, return_pct=0.10, turnover=2e8),
        dict(symbol="B9", entry_date=dates[0], entry_idx=0, entry_price=200.0,
             exit_idx=1, exit_price=220.0, return_pct=0.10, turnover=1e8),
    ])
    a, b = run_both(trades, dfs, cal_dates, maxslots=2)
    expected = [(dates[0], 0.0), (dates[1], 0.10)]
    ok = check("案例9_部分成交_配置比例正確性", a, b, expected,
               note="專案從未實作真正的部分成交流動性模型，此測試僅確認底層資金配置數學正確")
    return ok


# ─────────────────────── 案例 10：資金曲線首日與末日邊界 ───────────────────────
def case10():
    """
    (a) 第一天就有新部位進場：entry_idx 對應到 calendar 的第一天，確認正確
        反映進場日報酬。
    (b) 資料期間結束時仍未平倉：交易的 exit_idx 對應日期在模擬的 calendar
        範圍「之後」（模擬資料還沒跑完就被截斷），確認該部位市值持續正確計入
        每一天的 equity，不會被憑空拿掉或造成錯誤。

    設計：股票自身資料有 5 天 [d0..d4]，entry_idx=0（=d0，剛好是模擬期間第
    一天），exit_idx=4（=d4）。但模擬用的 calendar 只到 d2（模擬資料在第三天
    就被截斷，交易還沒真正出場）。

    手算：
      d0（進場日，也是資料第一天）= close[0]/entry_price - 1 = 100/100-1 = 0
      d1（中間日）= close[1]/close[0] - 1 = 105/100-1 = 0.05
      d2（模擬截斷的最後一天，部位仍未平倉，只是逐日重估價，非出場校準）
        = close[2]/close[1] - 1 = 103/105-1 = -0.0190476...
      （d2 這天用的是「中間日」公式，因為 calendar 根本沒跑到 exit_idx 對應
       的 d4，引擎不會強制在 calendar 結束時把它當成出場日處理）
    """
    stock_dates = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]
    df = mkdf(stock_dates, [100, 105, 103, 108, 111])
    dfs = {"BOUND": df}
    cal_dates = list(pd.to_datetime(stock_dates[:3]))  # calendar 只到 d2，模擬資料被截斷
    trades = pd.DataFrame([dict(symbol="BOUND", entry_date=stock_dates[0], entry_idx=0, entry_price=100.0,
                                 exit_idx=4, exit_price=111.0, return_pct=0.11, turnover=1e8)])
    a, b = run_both(trades, dfs, cal_dates, maxslots=1)
    expected = [
        (stock_dates[0], 0.0),
        (stock_dates[1], 105 / 100 - 1),
        (stock_dates[2], 103 / 105 - 1),
    ]
    ok = check("案例10_首末日邊界", a, b, expected,
               note="calendar 截斷於出場日之前，部位持續以中間日公式逐日重估價，未被强制平倉")
    return ok


def main():
    fns = [case1, case2, case3, case4, case5, case6, case7, case8, case9, case10]
    all_ok = True
    for fn in fns:
        ok = fn()
        all_ok = all_ok and ok

    print("=" * 100)
    for r in results:
        status = "PASS" if r["all_pass"] else "FAIL"
        print(f"[{status}] {r['name']}  兩實作最大絕對差={r['max_diff_ab']:.2e}")
        for d, exp, got_a, got_b, s in r["exp_diffs"]:
            print(f"    {d.date()}: 期望={exp:+.6f}  src={got_a:+.6f}  ref={got_b:+.6f}  [{s}]")
        if r["note"]:
            print(f"    備註：{r['note']}")
    print("=" * 100)
    print(f"總計：{sum(1 for r in results if r['all_pass'])}/{len(results)} 案例通過")
    return all_ok, results


if __name__ == "__main__":
    ok, _ = main()
    sys.exit(0 if ok else 1)
