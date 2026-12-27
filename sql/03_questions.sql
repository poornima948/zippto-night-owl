-- Q1
SELECT COUNT(*) AS delivered_orders FROM orders;
-- Q2
SELECT city, ROUND(SUM(gmv - refunded_gmv),2) AS net_gmv FROM orders WHERE since_launch GROUP BY city ORDER BY net_gmv DESC;
-- Q3
SELECT ROUND(100.0*AVG(CASE WHEN period='night' THEN 1 ELSE 0 END),2) AS night_share_pct FROM orders WHERE since_launch;
-- Q4
SELECT period, ROUND(AVG(gmv),2) AS aov FROM orders WHERE since_launch GROUP BY period ORDER BY period;
-- Q5
SELECT period, ROUND(100.0*AVG(on_time),2) AS on_time_pct FROM orders WHERE since_launch GROUP BY period ORDER BY period;
-- Q6
SELECT period, ROUND(SUM(contribution)/COUNT(*),2) AS cm_per_order FROM order_econ WHERE since_launch GROUP BY period ORDER BY period;
-- Q7
SELECT city, ROUND(SUM(contribution)/COUNT(*),2) AS cm_per_night_order FROM order_econ WHERE since_launch AND period='night' GROUP BY city ORDER BY cm_per_night_order;
-- Q8
WITH c AS (SELECT customer_id, COUNT(*) AS n FROM orders WHERE since_launch AND period='night' GROUP BY 1)
SELECT ROUND(100.0*SUM(CASE WHEN n>=2 THEN 1 ELSE 0 END)/COUNT(*),2) AS night_repeat_pct FROM c;
-- Q9
SELECT period, ROUND(100.0*SUM(refunded_gmv)/SUM(gmv),2) AS refund_rate_pct FROM orders WHERE since_launch GROUP BY period ORDER BY period;
-- Q10
SELECT (SELECT COUNT(*) FROM typed) - (SELECT COUNT(*) FROM dedup) AS duplicate_rows_removed;
-- Q11
SELECT COUNT(*) AS utc_rows FROM raw_orders WHERE created_at LIKE '%Z';
-- Q12
WITH users AS (SELECT experiment_group, COUNT(*) AS assigned FROM experiment_assignment GROUP BY 1),
n AS (SELECT experiment_group, COUNT(*) AS night_orders FROM orders WHERE since_launch AND period='night' GROUP BY 1),
r AS (SELECT experiment_group, night_orders*1.0/assigned AS per_user FROM users JOIN n USING (experiment_group))
SELECT experiment_group, ROUND(per_user,4) AS night_orders_per_user,
       ROUND(100.0*(per_user/(SELECT per_user FROM r WHERE experiment_group='control')-1),2) AS lift_pct
FROM r ORDER BY experiment_group;
