-- cheat-guardian detections in SQL
-- Runs as-is on SQLite 3.25+ (window functions). Snowflake notes are inline.
-- Table: events(ts, account, device, ip, session, action, map_id, x, y, item_uid, balance, counterparty, amount)
-- Every query returns: rule, account, evidence. Results feed the analyst review queue; nothing auto-bans.

-- 1. SPEED HACK: distance / time between consecutive moves in the same session and map
--    Snowflake: replace SQRT(...) as-is; LAG works identically.
WITH moves AS (
  SELECT account, session, map_id, ts, x, y,
         LAG(ts) OVER w AS pts, LAG(x) OVER w AS px, LAG(y) OVER w AS py,
         LAG(session) OVER w AS psession, LAG(map_id) OVER w AS pmap
  FROM events WHERE action = 'move'
  WINDOW w AS (PARTITION BY account ORDER BY ts)
)
SELECT 'speed_hack' AS rule, account,
       'peak ' || CAST(MAX(SQRT((x - px) * (x - px) + (y - py) * (y - py)) / MAX(ts - pts, 0.05)) AS INTEGER) || ' units/s' AS evidence
FROM moves
WHERE pts IS NOT NULL AND session = psession AND map_id = pmap
GROUP BY account
HAVING MAX(SQRT((x - px) * (x - px) + (y - py) * (y - py)) / MAX(ts - pts, 0.05)) > 400;

-- 2. BOT CADENCE: timing spread (coefficient of variation) of gaps under 15 minutes
--    Snowflake: use STDDEV_POP(gap) / AVG(gap) directly.
WITH gaps AS (
  SELECT account, ts - LAG(ts) OVER (PARTITION BY account ORDER BY ts) AS gap FROM events
), g AS (
  SELECT account, COUNT(*) AS n, AVG(gap) AS m, AVG(gap * gap) AS m2
  FROM gaps WHERE gap IS NOT NULL AND gap < 900 GROUP BY account
)
SELECT 'bot_cadence' AS rule, account,
       n || ' actions, timing spread ' || ROUND(SQRT(MAX(m2 - m * m, 0)) / m, 3) AS evidence
FROM g
WHERE n >= 39 AND SQRT(MAX(m2 - m * m, 0)) / m < 0.05;

-- 3. MARATHON SESSION: longest stretch of play with no 15-minute break (gaps-and-islands)
WITH t AS (
  SELECT account, ts,
         CASE WHEN ts - LAG(ts) OVER (PARTITION BY account ORDER BY ts) >= 900 THEN 1 ELSE 0 END AS brk
  FROM events
), isl AS (
  SELECT account, ts, SUM(brk) OVER (PARTITION BY account ORDER BY ts) AS island FROM t
)
SELECT 'marathon_session' AS rule, account,
       ROUND(MAX(span) / 3600.0, 1) || ' hours without a break' AS evidence
FROM (SELECT account, island, MAX(ts) - MIN(ts) AS span FROM isl GROUP BY account, island)
GROUP BY account
HAVING MAX(span) >= 16 * 3600;

-- 4. ITEM DUPE: one unique item acquired by more than one account
WITH holders AS (
  SELECT DISTINCT item_uid, account FROM events
  WHERE item_uid <> '' AND action IN ('item_acquire', 'craft', 'loot')
), dup AS (
  SELECT item_uid FROM holders GROUP BY item_uid HAVING COUNT(*) > 1
)
SELECT 'item_dupe' AS rule, h.account, 'unique item ' || h.item_uid || ' held by multiple accounts' AS evidence
FROM holders h JOIN dup d ON h.item_uid = d.item_uid;

-- 5. INTEGER OVERFLOW: balance at the 32-bit ceiling or negative
SELECT 'integer_overflow' AS rule, account, 'balance reached ' || MAX(balance) AS evidence
FROM events
GROUP BY account
HAVING MAX(balance) >= 2147483000 OR MIN(balance) < 0;

-- 6. RMT FUNNEL: many distinct senders, large total, into one account
SELECT 'rmt_funnel' AS rule, account,
       'received ' || SUM(amount) || ' from ' || COUNT(DISTINCT counterparty) || ' accounts' AS evidence
FROM events
WHERE action = 'trade_in' AND counterparty <> ''
GROUP BY account
HAVING COUNT(DISTINCT counterparty) >= 5 AND SUM(amount) >= 100000000;

-- 7. SHARED DEVICE: four or more accounts on one device
WITH rings AS (
  SELECT device FROM events GROUP BY device HAVING COUNT(DISTINCT account) >= 4
)
SELECT DISTINCT 'shared_device' AS rule, e.account, 'device ' || e.device || ' drives 4+ accounts' AS evidence
FROM events e JOIN rings r ON e.device = r.device;
