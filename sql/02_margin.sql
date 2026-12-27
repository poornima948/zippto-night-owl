-- Unit economics.
-- contribution = 22% * (GMV - discount) + delivery fee - rider - packaging - night store share
-- Net revenue follows cost_sheet.json, which does not deduct refunds; the refund sensitivity is in src/analysis.py (refund_sensitivity).
-- Night store cost: Rs 2,300 per night-enabled store per night since launch, INCLUDING store-nights with no orders.
CREATE OR REPLACE TABLE store_nights AS
SELECT s.store_id, s.city, CAST(d.d AS DATE) AS order_date, 2300.0 AS night_cost
FROM stores s,
     (SELECT UNNEST(generate_series(DATE '2026-09-28', (SELECT MAX(order_date) FROM orders), INTERVAL 1 DAY)) AS d) d
WHERE s.night_enabled;

CREATE OR REPLACE TABLE order_econ AS
WITH night_cnt AS (
  SELECT store_id, order_date, COUNT(*) AS n FROM orders
  WHERE period='night' AND since_launch GROUP BY 1,2),
-- cost of store-nights with no order, spread over that city's night orders so no rupee is lost
empty_nights AS (
  SELECT sn.city, SUM(sn.night_cost) AS cost FROM store_nights sn
  LEFT JOIN night_cnt n USING (store_id, order_date) WHERE n.n IS NULL GROUP BY 1),
city_nights AS (
  SELECT city, COUNT(*) AS n FROM orders WHERE period='night' AND since_launch GROUP BY 1),
base AS (
  SELECT o.*,
         0.22*(o.gmv - o.discount) + o.delivery_fee AS net_revenue,
         r.rider_cost_per_order AS rider_cost,
         7.0 AS packaging_cost,
         CASE WHEN o.period='night' AND o.since_launch
              THEN 2300.0/n.n + COALESCE(e.cost,0)/c.n ELSE 0 END AS store_cost
  FROM orders o
  JOIN rider_cost r ON r.hour = o.hr
  LEFT JOIN night_cnt n USING (store_id, order_date)
  LEFT JOIN empty_nights e ON e.city = o.city
  LEFT JOIN city_nights c ON c.city = o.city)
SELECT *, net_revenue - rider_cost - packaging_cost - store_cost AS contribution FROM base;
