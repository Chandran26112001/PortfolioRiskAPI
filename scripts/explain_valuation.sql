-- Execution plan of the valuation query (ValuationRepository.position_values).
-- Run in DBeaver as the risk_app user: select both statements and press Alt+X.
-- The app sends bind variables (:fund_id_1, :as_of_date_1), but literals are used here
-- so DBeaver doesn't prompt for values. 42 is GLOBAL-EQ's id in the local database; check
-- it with: SELECT id FROM funds WHERE code = 'GLOBAL-EQ'

EXPLAIN PLAN FOR
SELECT securities.symbol, securities.sector, positions.quantity, prices.close,
       positions.quantity * prices.close AS market_value,
       (positions.quantity * prices.close)
         / NULLIF(SUM(positions.quantity * prices.close) OVER (), 0) AS weight
FROM positions
JOIN securities ON securities.id = positions.security_id
LEFT OUTER JOIN prices ON prices.security_id = positions.security_id
                      AND prices.price_date = positions.as_of_date
WHERE positions.fund_id = 42
  AND positions.as_of_date = DATE '2026-11-27'
ORDER BY securities.symbol;

SELECT plan_table_output
FROM TABLE(DBMS_XPLAN.DISPLAY(format => 'BASIC +PREDICATE +ROWS +COST'));
