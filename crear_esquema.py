"""Ejecuta un archivo .sql contra la base de Neon (usa DATABASE_URL del .env).

Uso:
    python crear_esquema.py                          # usa sql/01_esquema_postgres.sql
    python crear_esquema.py ruta/al/archivo.sql
"""
import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

load_dotenv()

ruta = Path(sys.argv[1] if len(sys.argv) > 1 else "sql/01_esquema_postgres.sql")
if not ruta.exists():
    sys.exit(f"No encuentro el archivo: {ruta}")

sql = ruta.read_text(encoding="utf-8")

# El 'with' hace commit si todo sale bien y rollback si algo falla,
# asi nunca queda el esquema a medias.
with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    conn.execute(sql)
    filas = conn.execute(
        "SELECT table_name, table_type FROM information_schema.tables "
        "WHERE table_schema = 'public' ORDER BY table_type, table_name"
    ).fetchall()

print(f"Ejecutado: {ruta}\n")
for nombre, tipo in filas:
    print(f"{tipo:<11} {nombre}")