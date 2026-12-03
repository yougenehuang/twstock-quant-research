# -*- coding: utf-8 -*-
"""
mtm_engine_ref.py -- 獨立重寫的 mark-to-market 模擬器，用於對抗性稽核
src/mtm_engine.py。本檔案在撰寫時未重新閱讀 src/mtm_engine.py 的程式碼本體
（僅記得先前推導出的規格），刻意採用不同的資料結構與迴圈組織方式，讓兩份
實作構成獨立的交叉驗證，而非同一份邏輯的謄寫。

============================== 規格（先寫規格，再實作）==============================

輸入：
  - 一組交易紀錄，每筆包含：symbol（股票代號）、entry_idx（進場日在該股票
    自身 OHLC 表中的列索引）、entry_price（進場成交價）、exit_idx（出場日列
    索引）、exit_price（出場成交價，僅供參考，不直接用於逐日報酬計算）、
    net_return（已知的、含手續費與交易稅的正確總報酬，來自本專案既有的
    net_return() 函式）、turnover（用於同日搶槽位排序的優先權依據）。
  - 每檔股票的日線 OHLC 表（date, open, high, low, close），可用 symbol 查詢。
  - 交易日曆（一組日期，通常取自大盤指數的交易日）。
  - 最大同時持有槽位數（本專案固定為 6）。

輸出：
  - 一條逐日帳戶淨值序列（從 1.0 起算），以及對應的逐日報酬率、持倉數。

核心規則：

1. 逐日真實還原（不得用平滑固定利率近似整段持有期的報酬）：
   - 進場當日：以「進場價 -> 當日收盤」的比例計算當日報酬。
   - 中間日（若持有超過 1 天）：以「前一日收盤 -> 當日收盤」計算。
   - 出場當日：報酬率經校準，使得「進場日報酬 x 中間日報酬 x ... x 出場日
     報酬」的連乘積剛好等於 net_return（因為手續費與交易稅是在出場交易的
     那一刻才真正發生的一次性成本，用出場日吸收這個校準是唯一能讓逐日路徑
     與已驗證正確的總報酬完全一致、又不竄改中間日真實股價的做法）。
   - 若進場日與出場日為同一天，直接回傳 net_return 作為當日報酬。

2. 資金配置（6 槽輪動、成交值優先）：
   - 每個交易日開始時，先將前一日仍持有的部位按當日報酬重新估值（mark）。
   - 若某部位「今天已經是它的最後一個有報酬紀錄的日期」，將其市值轉為現金
     （部位平倉入袋）。
   - 剩餘現金與尚未平倉部位的市值加總為當日權益（equity）。
   - 當日新進場的候選（依 entry_idx 對應的日曆日）按 turnover 由高到低排序，
     依序配置「權益 / 6」的資金，直到槽位滿 6 個或現金用盡為止；若某候選
     當日就有報酬（例如進場當日已經收盤），須把當日報酬也計入其起始市值。
   - 找不到報價的日子（該股票當天沒有收盤價紀錄，例如停牌）：部位市值原地
     不動（報酬視為 0），不得補 0 造成虛假下跌，也不得用內插捏造價格。

3. 邊界情況：
   - 完全空手期間：equity 應精確等於現金，逐日報酬應精確為 0，不應有任何
     來自「沒有部位」的虛假波動。
   - 首日與末日：第一天若剛好有新部位進場，須正確反映當日報酬；資料期間
     結束時仍未平倉的部位，其市值仍應計入每一天的 equity（不須強制平倉），
     只是不會有平倉入袋現金的那個動作。

已知不在本次稽核範圍內、但於報告中揭露的簡化：
   - 手續費與交易稅全數在出場日一次性反映，不拆分進場日的手續費與出場日的
     手續費與交易稅分開入帳的真實時序（詳見 task1 報告的說明與量化）。
   - 股價資料未做除權息還原，逐日報酬計算直接使用原始收盤價（詳見 task1
     報告的除權息測試案例與量化）。
"""
import numpy as np
import pandas as pd

MAXSLOTS = 6


def daily_return_series(df, entry_idx, entry_price, exit_idx, net_return):
    """回傳一個 dict：{列索引: 當日報酬}，涵蓋 entry_idx 到 exit_idx（含頭尾）。

    採用「先算毛報酬路徑，再用出場日校準」的邏輯，但實作方式與可能的其他
    寫法不同：這裡先算出「進場日到出場日前一天」的毛報酬連乘積，再反推出場
    日應該是多少，而不是先假設出場日報酬等於裸價格比例再另外調整。
    """
    close = df["close"].values
    if exit_idx == entry_idx:
        return {entry_idx: net_return}

    rets = {}
    rets[entry_idx] = close[entry_idx] / entry_price - 1.0

    gross_to_day_before_exit = close[entry_idx] / entry_price
    for d in range(entry_idx + 1, exit_idx):
        rets[d] = close[d] / close[d - 1] - 1.0
        gross_to_day_before_exit *= close[d] / close[d - 1]

    # gross_to_day_before_exit 現在等於 close[exit_idx-1] / entry_price（毛報酬，未計成本）
    exit_day_return = (1.0 + net_return) / gross_to_day_before_exit - 1.0
    rets[exit_idx] = exit_day_return
    return rets


def build_symbol_date_index(df):
    """建立 日期 -> 列索引 的對照表，供逐日模擬查表用。"""
    dates = pd.to_datetime(df["date"]).dt.normalize()
    return {d: i for i, d in enumerate(dates)}


def simulate(trades, get_df, calendar_dates, maxslots=MAXSLOTS):
    """trades: DataFrame，需含 symbol, entry_date, entry_idx, entry_price,
    exit_idx, return_pct（即 net_return）, turnover。
    get_df(symbol): 回傳該股票的 OHLC DataFrame（含 date 欄位）。
    calendar_dates: 交易日曆（已排序的日期清單）。
    """
    # 每檔股票只需算一次日期索引表
    date_index_cache = {}

    def get_date_index(sym):
        if sym not in date_index_cache:
            date_index_cache[sym] = build_symbol_date_index(get_df(sym))
        return date_index_cache[sym]

    # 預先把每筆交易的逐日報酬路徑（以日曆日期為 key）算好
    trade_records = []
    for row in trades.itertuples(index=False):
        df = get_df(row.symbol)
        idx_map = get_date_index(row.symbol)
        ret_by_idx = daily_return_series(df, int(row.entry_idx), float(row.entry_price),
                                          int(row.exit_idx), float(row.return_pct))
        dates_arr = pd.to_datetime(df["date"]).dt.normalize().values
        ret_by_date = {}
        for idx, r in ret_by_idx.items():
            ret_by_date[pd.Timestamp(dates_arr[idx])] = r
        if not ret_by_date:
            continue
        trade_records.append(dict(symbol=row.symbol, entry_date=pd.Timestamp(row.entry_date).normalize(),
                                   turnover=float(row.turnover), ret_by_date=ret_by_date))

    cal = sorted(calendar_dates)
    cal_values = np.array([d.value for d in cal])

    def snap_forward(d):
        pos = np.searchsorted(cal_values, d.value, side="left")
        if pos >= len(cal):
            return None
        return cal[pos]

    entrants_by_day = {}
    for tr in trade_records:
        snapped = snap_forward(tr["entry_date"])
        if snapped is None:
            continue
        entrants_by_day.setdefault(snapped, []).append(tr)

    cash = 1.0
    open_positions = []  # list of dict(value=..., ret_by_date=..., last_date=...)
    equity_rows = []
    prior_equity = 1.0

    for today in cal:
        # 1) 先對既有部位做逐日重新估值
        for pos in open_positions:
            r_today = pos["ret_by_date"].get(today, 0.0)
            pos["value"] *= (1.0 + r_today)

        # 2) 平倉今天已到最後一個報酬紀錄日的部位
        still_open = []
        for pos in open_positions:
            if today >= pos["last_date"]:
                cash += pos["value"]
            else:
                still_open.append(pos)
        open_positions = still_open

        equity_now = cash + sum(p["value"] for p in open_positions)

        # 3) 依 turnover 高到低，把今天要進場的候選填入剩餘槽位
        candidates = sorted(entrants_by_day.get(today, []), key=lambda t: t["turnover"], reverse=True)
        for cand in candidates:
            if len(open_positions) >= maxslots or cash <= 1e-9:
                break
            alloc = min(cash, equity_now / maxslots)
            cash -= alloc
            r_entry_today = cand["ret_by_date"].get(today, 0.0)
            value_after_today = alloc * (1.0 + r_entry_today)
            open_positions.append(dict(value=value_after_today, ret_by_date=cand["ret_by_date"],
                                        last_date=max(cand["ret_by_date"].keys())))

        equity_now = cash + sum(p["value"] for p in open_positions)
        daily_ret = equity_now / prior_equity - 1.0 if prior_equity > 0 else 0.0
        equity_rows.append((today, daily_ret, len(open_positions), equity_now))
        prior_equity = equity_now

    return pd.DataFrame(equity_rows, columns=["date", "portfolio_return", "n_positions", "equity"])
