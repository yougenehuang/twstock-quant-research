KILL（結案，不投入真錢，不再開發）：
  以下任一成立
  - Task 1 找到第四個實質 bug
  - deflated t(alpha) < 2.0
  - 帳戶總資金基準（含閒置現金）CAGR <= 0050 買進持有 CAGR

CONDITIONAL（僅限 paper trade，不放真錢，六個月後重評）：
  - 2.0 <= deflated t(alpha) < 2.5
  - 且帳戶總資金基準 CAGR 勝過 0050 但差距 < 5 個百分點

ALIVE（可進入 Phase 5）：
  - deflated t(alpha) >= 2.5
  - 且帳戶總資金基準 CAGR 勝過 0050 >= 5 個百分點
  - 且 true-MTM Calmar >= 2.0

---

附註（非原始規則逐字內容，執行前經使用者確認的邊界情況判定原則）：

上述三個分類之間存在未定義的邊界情況，例如 deflated t(alpha) 落在 [2.0, 2.5) 但 CAGR
勝過 0050 達 5 個百分點以上（不滿足 CONDITIONAL 的「差距 < 5pp」但也不滿足 ALIVE 的
「t >= 2.5」）；或 t >= 2.5 但 CAGR 勝過幅度 < 5pp 或 Calmar < 2.0（不滿足 ALIVE 的完整
交集條件，但也不落在 CONDITIONAL 的 t 值範圍內）。

經使用者確認：任何未完整滿足 ALIVE 全部三項條件的結果一律降級為 CONDITIONAL；任何未
完整滿足 CONDITIONAL 全部條件的結果一律降級為 KILL。即以「就低不就高」為原則，不讓
邊界模糊成為结果從寬認定的理由。
