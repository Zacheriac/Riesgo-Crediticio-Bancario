"""
Pipeline ETL: Extraccion desde data/raw/, limpieza, validacion de reglas de negocio,
auditoria en etl_log / etl_rechazos y carga masiva a PostgreSQL (Neon).
"""
import io
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv

load_dotenv()
RAW_DIR = Path("data/raw")
FECHA_CORTE = date.today()


def calcular_edad(fecha_nac_str: str) -> int:
    try:
        fn = date.fromisoformat(str(fecha_nac_str)[:10])
        return (FECHA_CORTE - fn).days // 365
    except Exception:
        return -1


def limpiar_y_validar_clientes(df: pd.DataFrame):
    """Separa registros limpios (o reparables) de registros rechazados con su motivo."""
    rechazos = []
    indices_validos = []

    # 1. Reparaciones automaticas (Trim y estandarizacion)
    df["nombre"] = df["nombre"].astype(str).str.strip().str.title()
    df["apellido_paterno"] = df["apellido_paterno"].astype(str).str.strip().str.title()
    df["apellido_materno"] = df["apellido_materno"].astype(str).str.strip().str.title()
    # "string" conserva los nulos como <NA>; con astype(str) un correo vacio se volvia el texto 'nan'
    df["correo"] = df["correo"].astype("string").str.strip().str.lower()
    df["dni"] = df["dni"].astype(str).str.strip()

    dnis_vistos = set()
    correos_vistos = set()

    for idx, row in df.iterrows():
        motivo = None
        dni = row["dni"]
        correo = row["correo"]
        salario = row["salario"]
        edad = calcular_edad(row["fecha_nacimiento"])

        if not re.match(r"^[0-9]{8}$", dni):
            motivo = f"DNI invalido ({dni})"
        elif dni in dnis_vistos:
            motivo = f"DNI duplicado ({dni})"
        elif pd.isna(salario) or float(salario) <= 0:
            motivo = f"Salario nulo o no positivo ({salario})"
        elif edad < 18 or edad > 100:
            motivo = f"Edad fuera de rango permitido ({edad} anios)"
        elif pd.notna(correo) and correo in correos_vistos:
            motivo = f"Correo duplicado ({correo})"

        if motivo:
            rechazos.append({
                "tabla_destino": "clientes",
                "registro_origen": f"id_cliente={row['id_cliente']}, dni={dni}",
                "motivo": motivo,
            })
        else:
            dnis_vistos.add(dni)
            if pd.notna(correo):
                correos_vistos.add(correo)
            indices_validos.append(idx)

    df_limpio = df.loc[indices_validos].copy()
    return df_limpio, rechazos


def copy_dataframe(conn: psycopg.Connection, df: pd.DataFrame, table_name: str):
    """Carga masiva ultrarrapida a PostgreSQL usando COPY FROM STDIN."""
    if df.empty:
        return
    buffer = io.StringIO()
    df.to_csv(buffer, index=False, header=False, na_rep="\\N")
    buffer.seek(0)
    cols = ", ".join(df.columns)
    sql_copy = f"COPY {table_name} ({cols}) FROM STDIN WITH (FORMAT CSV, NULL '\\N')"
    with conn.cursor() as cur:
        with cur.copy(sql_copy) as copy:
            copy.write(buffer.getvalue())


def main():
    print("Iniciando proceso ETL hacia Neon...")
    inicio_etl = datetime.now(timezone.utc)

    # 1. Leer archivos crudos
    df_cli_raw = pd.read_csv(RAW_DIR / "clientes_raw.csv", dtype={"dni": str, "telefono": str})
    df_scores = pd.read_csv(RAW_DIR / "scores_raw.csv")
    df_sol = pd.read_csv(RAW_DIR / "solicitudes_raw.csv")
    df_prest = pd.read_csv(RAW_DIR / "prestamos_raw.csv")
    df_cuotas = pd.read_csv(RAW_DIR / "cuotas_raw.csv")
    df_pagos = pd.read_csv(RAW_DIR / "pagos_raw.csv")

    filas_leidas = len(df_cli_raw)

    # 2. Limpiar clientes y propagar integridad referencial hacia tablas hijas
    df_cli_clean, rechazos = limpiar_y_validar_clientes(df_cli_raw)
    ids_clientes_validos = set(df_cli_clean["id_cliente"])

    # Cuantas filas hijas se descartan por cascada (para dejarlo en etl_log, no en silencio)
    antes = {"scores": len(df_scores), "solicitudes": len(df_sol), "prestamos": len(df_prest),
             "cuotas": len(df_cuotas), "pagos": len(df_pagos)}

    df_scores = df_scores[df_scores["id_cliente"].isin(ids_clientes_validos)].copy()
    df_sol = df_sol[df_sol["id_cliente"].isin(ids_clientes_validos)].copy()

    ids_sol_validos = set(df_sol["id_solicitud"])
    df_prest = df_prest[df_prest["id_solicitud"].isin(ids_sol_validos)].copy()

    ids_prest_validos = set(df_prest["id_prestamo"])
    df_cuotas = df_cuotas[df_cuotas["id_prestamo"].isin(ids_prest_validos)].copy()

    ids_cuotas_validos = set(df_cuotas["id_cuota"])
    df_pagos = df_pagos[df_pagos["id_cuota"].isin(ids_cuotas_validos)].copy()

    despues = {"scores": len(df_scores), "solicitudes": len(df_sol), "prestamos": len(df_prest),
               "cuotas": len(df_cuotas), "pagos": len(df_pagos)}
    cascada = {k: antes[k] - despues[k] for k in antes}

    # 3. Conectar a Neon y ejecutar carga atomica con log de auditoria
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        # Limpiar datos previos si se re-ejecuta el ETL
        conn.execute("""
            TRUNCATE TABLE etl_rechazos, etl_log, predicciones, pagos, cuotas,
                           prestamos, solicitudes, scores_crediticios, clientes
            RESTART IDENTITY CASCADE;
        """)

        # La fecha de corte de las vistas debe ser la misma con la que se generaron los datos
        conn.execute("UPDATE parametros SET valor = %s WHERE clave = 'fecha_corte'",
                     (FECHA_CORTE.isoformat(),))

        # Crear registro inicial en etl_log
        id_log = conn.execute(
            """
            INSERT INTO etl_log (proceso, fecha_inicio, filas_leidas, estado)
            VALUES (%s, %s, %s, 'En curso') RETURNING id_log
            """,
            ("Carga inicial cartera Lima Metropolitana", inicio_etl, filas_leidas),
        ).fetchone()[0]

        # Cargar tablas en orden de dependencia
        print("Cargando tablas limpias via COPY...")
        copy_dataframe(conn, df_cli_clean, "clientes")
        copy_dataframe(conn, df_scores, "scores_crediticios")
        copy_dataframe(conn, df_sol, "solicitudes")
        copy_dataframe(conn, df_prest, "prestamos")
        copy_dataframe(conn, df_cuotas, "cuotas")
        copy_dataframe(conn, df_pagos, "pagos")

        # Registrar rechazos en etl_rechazos
        if rechazos:
            df_rechazos = pd.DataFrame(rechazos)
            df_rechazos["id_log"] = id_log
            df_rechazos = df_rechazos[["id_log", "tabla_destino", "registro_origen", "motivo"]]
            copy_dataframe(conn, df_rechazos, "etl_rechazos")

        # Sincronizar secuencias IDENTITY para futuros INSERTs sin ID explicito
        tablas_seq = [
            ("clientes", "id_cliente"),
            ("scores_crediticios", "id_score"),
            ("solicitudes", "id_solicitud"),
            ("prestamos", "id_prestamo"),
            ("cuotas", "id_cuota"),
            ("pagos", "id_pago"),
            ("etl_rechazos", "id_rechazo"),
        ]
        for tabla, col in tablas_seq:
            conn.execute(
                f"SELECT setval(pg_get_serial_sequence('{tabla}', '{col}'), "
                f"COALESCE((SELECT MAX({col}) FROM {tabla}), 1), true);"
            )

        # Actualizar etl_log con resultados finales
        fin_etl = datetime.now(timezone.utc)
        conn.execute(
            """
            UPDATE etl_log
            SET fecha_fin = %s,
                filas_cargadas = %s,
                filas_rechazadas = %s,
                estado = %s,
                detalle = %s
            WHERE id_log = %s
            """,
            (
                fin_etl,
                len(df_cli_clean),
                len(rechazos),
                "Con errores" if rechazos else "OK",
                (f"Cargados {len(df_prest)} prestamos y {len(df_pagos)} pagos. "
                 f"Descartados en cascada por clientes rechazados: {cascada}")[:500],
                id_log,
            ),
        )

    print("\n--- RESUMEN ETL ---")
    print(f"Clientes leidos:     {filas_leidas:,}")
    print(f"Clientes cargados:   {len(df_cli_clean):,}")
    print(f"Clientes rechazados: {len(rechazos):,} (auditados en tabla etl_rechazos)")
    print(f"Prestamos cargados:  {len(df_prest):,}")
    print(f"Cuotas generadas:    {len(df_cuotas):,}")
    print(f"Pagos registrados:   {len(df_pagos):,}")
    print(f"Descartados en cascada (hijos de clientes rechazados): {cascada}")


if __name__ == "__main__":
    main()