"""Run the SQL end to end: python src/build.py  (raw CSVs in data/; cleaning is in clean.py)"""
import pathlib, runpy, duckdb

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

def connect():
    """Clean in pandas (src/clean.py), then load the tables into DuckDB for the SQL steps."""
    ns = runpy.run_path(str(ROOT / "src" / "clean.py"), init_globals={"DATA": DATA})
    con = duckdb.connect()
    for table, name in [("raw_orders", "raw"), ("typed", "typed"), ("dedup", "dedup"), ("orders", "orders"),
                        ("stores", "stores"), ("experiment_assignment", "experiment"), ("rider_cost", "rider_cost")]:
        con.register("frame", ns[name])
        con.execute(f"CREATE TABLE {table} AS SELECT * FROM frame")
        con.unregister("frame")
    con.register("frame", ns["summary"])
    con.execute("CREATE TABLE data_quality AS SELECT * FROM frame")
    con.unregister("frame")
    con.execute((ROOT / "sql" / "02_margin.sql").read_text())
    return con

def answers(con):
    sql = (ROOT / "sql" / "03_questions.sql").read_text()
    out = {}
    for block in sql.split("-- Q")[1:]:
        num, q = block.split("\n", 1)
        out["Q" + num] = (q.strip(), con.execute(q).df())
    return out

if __name__ == "__main__":
    con = connect()
    for k, (_, df) in answers(con).items():
        print(k); print(df.to_string(index=False))
    (ROOT / "data_clean").mkdir(exist_ok=True)
    con.execute(f"COPY order_econ TO '{(ROOT/'data_clean'/'order_econ.parquet').as_posix()}' (FORMAT parquet, COMPRESSION zstd)")
    con.execute(f"COPY experiment_assignment TO '{(ROOT/'data_clean'/'assignment.parquet').as_posix()}' (FORMAT parquet)")
