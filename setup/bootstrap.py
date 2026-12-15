import argparse
import base64
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

EXPECTED_TABLES = {
    "categories", "customer_customer_demo", "customer_demographics",
    "customers", "employees", "employee_territories", "order_details",
    "orders", "products", "region", "shippers", "suppliers",
    "territories", "us_states",
}


def bootstrap_postgres():
    import psycopg2

    sql_file = Path(__file__).resolve().parent / "sql/postgres/01-northwind.sql"

    if not sql_file.is_file():
        raise FileNotFoundError(f"Northwind SQL not found: {sql_file}")

    with closing(psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "postgres"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )) as connection:
        with connection:
            with connection.cursor() as cursor:
                cursor.execute("CREATE SCHEMA IF NOT EXISTS raw")
                cursor.execute("""
                    SELECT tablename
                    FROM pg_catalog.pg_tables
                    WHERE schemaname = 'raw'
                """)
                existing = {row[0] for row in cursor.fetchall()}

                if EXPECTED_TABLES.issubset(existing):
                    print("Northwind already initialized; skipping.")
                    return

                if existing:
                    raise RuntimeError(
                        "Schema raw contains some tables but not the "
                        "complete Northwind dataset. Aborting."
                    )

                cursor.execute("SET LOCAL search_path TO raw, pg_catalog")
                cursor.execute(sql_file.read_text(encoding="utf-8-sig"))

                cursor.execute("""
                    SELECT
                        (SELECT COUNT(*) FROM raw.orders),
                        (SELECT COUNT(*) FROM raw.order_details)
                """)
                orders, items = cursor.fetchone()

                if (orders, items) != (830, 2155):
                    raise RuntimeError(
                        f"Unexpected row counts: orders={orders}, "
                        f"order_details={items}"
                    )

    print("Northwind loaded successfully into PostgreSQL schema raw.")


def read_bigquery_tables(tables):
    """Convert the bundled Northwind dump locally, without running cloud SQL.

    Only CREATE TABLE and single-line INSERT statements from this repository's
    dump are supported. SQLite decodes SQL literals, including escaped quotes.
    """
    sql_file = Path(__file__).resolve().parent / "sql/postgres/01-northwind.sql"
    sql = sql_file.read_text(encoding="utf-8-sig")
    type_map = {
        "smallint": ("INTEGER", "INTEGER"),
        "integer": ("INTEGER", "INTEGER"),
        "real": ("FLOAT", "REAL"),
        "date": ("DATE", "TEXT"),
        "bytea": ("BYTES", "TEXT"),
        "text": ("STRING", "TEXT"),
        "bpchar": ("STRING", "TEXT"),
    }
    result = {}
    for table in tables:
        if table not in EXPECTED_TABLES:
            raise ValueError(f"Unknown Northwind table: {table}")
        definition = re.search(
            rf"^CREATE TABLE {table} \((.*?)\n\);", sql, re.MULTILINE | re.DOTALL
        )
        if definition is None:
            raise ValueError(f"Missing table definition: {table}")
        schema = []
        local_columns = []
        for column in definition.group(1).strip().split(","):
            name, sql_type = column.strip().split(maxsplit=1)
            required = sql_type.endswith(" NOT NULL")
            sql_type = sql_type.removesuffix(" NOT NULL")
            if re.fullmatch(r"character varying\(\d+\)", sql_type):
                field_type, local_type = "STRING", "TEXT"
            else:
                field_type, local_type = type_map[sql_type]
            schema.append((name, field_type, "REQUIRED" if required else "NULLABLE"))
            local_columns.append(f'"{name}" {local_type}')

        with closing(sqlite3.connect(":memory:")) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute(f'CREATE TABLE "{table}" ({", ".join(local_columns)})')
            for line in sql.splitlines():
                if line.startswith(f"INSERT INTO {table} VALUES "):
                    connection.execute(line)
            rows = [dict(row) for row in connection.execute(f'SELECT * FROM "{table}"')]

        for row in rows:
            for name, field_type, _ in schema:
                if field_type == "BYTES" and row[name] is not None:
                    value = row[name]
                    if not value.startswith("\\x"):
                        raise ValueError(f"Unsupported bytea encoding: {table}.{name}")
                    row[name] = base64.b64encode(bytes.fromhex(value[2:])).decode("ascii")
        result[table] = (schema, rows)
    return result


def bootstrap_bigquery(project, dataset, location, tables):
    from google.api_core.exceptions import NotFound
    from google.cloud import bigquery
    from google.oauth2.credentials import Credentials

    # Validate/convert all selected data before making any cloud changes.
    data = read_bigquery_tables(tables)
    token = os.getenv("DBT_ENV_SECRET_GCP_TOKEN")
    credentials = Credentials(token=token) if token else None
    with closing(bigquery.Client(project=project, credentials=credentials)) as client:
        dataset_id = f"{client.project}.{dataset}"
        destination = bigquery.Dataset(dataset_id)
        destination.location = location
        destination = client.create_dataset(destination, exists_ok=True)

        for table, (fields, rows) in data.items():
            table_id = f"{dataset_id}.{table}"
            try:
                existing = client.get_table(table_id)
            except NotFound:
                existing = None
            if existing is not None and existing.num_rows:
                print(f"{table_id} already contains data; skipping.")
                continue

            schema = [bigquery.SchemaField(*field) for field in fields]
            if not rows:
                client.create_table(bigquery.Table(table_id, schema=schema), exists_ok=True)
            else:
                config = bigquery.LoadJobConfig(
                    schema=schema,
                    write_disposition=bigquery.WriteDisposition.WRITE_EMPTY,
                )
                client.load_table_from_json(
                    rows, table_id, job_config=config, location=destination.location,
                ).result()
            print(f"{table_id}: loaded {len(rows)} rows.")


def main():
    parser = argparse.ArgumentParser(description="Bootstrap Northwind raw data")
    parser.add_argument(
        "--target",
        choices=["postgres", "bigquery"],
        required=True,
    )
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--tables", nargs="+", choices=sorted(EXPECTED_TABLES),
        help="BigQuery: load only these tables (space-separated).",
    )
    selection.add_argument(
        "--all-tables", action="store_true", help="BigQuery: load all Northwind tables.",
    )
    parser.add_argument(
        "--project",
        help="BigQuery project (defaults to GOOGLE_CLOUD_PROJECT or ADC).",
    )
    parser.add_argument("--dataset", default="raw", help="BigQuery dataset (default: raw).")
    parser.add_argument("--location", help="Location for a new dataset (defaults to DBT_BIGQUERY_LOCATION or EU).")
    args = parser.parse_args()

    if args.target == "postgres":
        if args.tables or args.all_tables or args.project or args.dataset != "raw" or args.location not in (None, "EU"):
            parser.error("Table selection and BigQuery options require --target bigquery.")
        bootstrap_postgres()
    else:
        if not args.tables and not args.all_tables:
            parser.error("BigQuery requires --tables TABLE [TABLE ...] or --all-tables.")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,1023}", args.dataset):
            parser.error("--dataset must be a dataset name, without a project prefix.")
        tables = sorted(EXPECTED_TABLES) if args.all_tables else list(dict.fromkeys(args.tables))
        bootstrap_bigquery(
            args.project or os.getenv("GOOGLE_CLOUD_PROJECT"), args.dataset,
            args.location or os.getenv("DBT_BIGQUERY_LOCATION", "EU"), tables,
        )


if __name__ == "__main__":
    main()
