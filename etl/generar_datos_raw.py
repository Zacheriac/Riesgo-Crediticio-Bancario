"""
Generador de datos sinteticos bancarios (Lima Metropolitana) con reglas SBS.
Genera archivos CSV en data/raw/ incluyendo ~3% de registros sucios para
poner a prueba el proceso ETL (limpieza, validacion y auditoria en etl_rechazos).
"""
import os
import random
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker

# Semilla para reproducibilidad
SEED = 42
random.seed(SEED)
np.random.seed(SEED)
fake = Faker("es_ES")
Faker.seed(SEED)

# Configuracion
N_CLIENTES = 15000
FECHA_CORTE = date.today()
RAW_DIR = Path("data/raw")
RAW_DIR.mkdir(parents=True, exist_ok=True)

# -------------------------------------------------------------------------
# 1. CATALOGOS ALINEADOS CON 01_esquema_postgres.sql (LIMA METROPOLITANA)
# -------------------------------------------------------------------------
# (id_distrito, nombre, nivel_socioeconomico_factor, id_sucursal_cercana)
DISTRITOS_LIMA = [
    (1, "Miraflores", 1.45, 1),
    (2, "San Isidro", 1.55, 2),
    (3, "San Borja", 1.40, 3),
    (4, "Santiago de Surco", 1.35, 4),
    (5, "La Molina", 1.40, 5),
    (6, "Jesus Maria", 1.15, 6),
    (7, "Lince", 1.10, 6),
    (8, "Magdalena del Mar", 1.15, 7),
    (9, "Pueblo Libre", 1.12, 7),
    (10, "San Miguel", 1.12, 7),
    (11, "Cercado de Lima", 0.95, 8),
    (12, "Los Olivos", 0.92, 10),
    (13, "Independencia", 0.85, 9),
    (14, "San Martin de Porres", 0.88, 10),
    (15, "Comas", 0.80, 9),
    (16, "San Juan de Lurigancho", 0.82, 11),
    (17, "Ate", 0.85, 12),
    (18, "Santa Anita", 0.88, 12),
    (19, "Chorrillos", 0.92, 13),
    (20, "San Juan de Miraflores", 0.83, 14),
    (21, "Villa El Salvador", 0.78, 14),
    (22, "Villa Maria del Triunfo", 0.78, 14),
    (23, "Callao", 0.86, 15),
]

# (id_ocupacion, salario_base_pen, riesgo_base)
OCUPACIONES = [
    (1, 4800, 0.04),   # Ingenieria
    (2, 4200, 0.04),   # Contabilidad y finanzas
    (3, 4500, 0.05),   # Derecho
    (4, 5200, 0.03),   # Salud (profesional)
    (5, 2800, 0.05),   # Educacion
    (6, 5000, 0.04),   # Tecnologia
    (7, 4100, 0.06),   # Arquitectura y diseno
    (8, 8500, 0.02),   # Gerencia o direccion
    (9, 3600, 0.05),   # Administracion
    (10, 2400, 0.08),  # Tecnico
    (11, 2200, 0.07),  # Salud (tecnico)
    (12, 1750, 0.12),  # Ventas y atencion
    (13, 2900, 0.13),  # Comerciante
    (14, 5500, 0.09),  # Empresario
    (15, 3800, 0.10),  # Consultor independiente
    (16, 1150, 0.16),  # Estudiante
    (17, 1300, 0.14),  # Practicante
]

EMPRESAS_PERU = [
    "BCP", "Interbank", "BBVA Peru", "Scotiabank", "Alicorp", "Backus",
    "Rimac Seguros", "Pacifico Seguros", "Telefonica", "Claro Peru",
    "Entel", "Supermercados Peruanos", "Saga Falabella", "Ripley",
    "Tottus", "Sodimac", "Clinica Internacional", "Clinica Ricardo Palma",
    "EsSalud", "MINSA", "SUNAT", "Municipalidad de Lima", "Ferreyros",
    "Gloria SA", "Luz del Sur", "Enel Peru", "Negocio Propio", "Independiente"
]

# Configuracion realista de productos bancarios en Peru
PRODUCTOS = {
    "Consumo":     {"tasa": (28.0, 48.0), "monto": (1500, 15000),   "plazos": [6, 12, 18, 24],      "garantia": "Ninguna"},
    "Personal":    {"tasa": (16.0, 32.0), "monto": (5000, 50000),   "plazos": [12, 24, 36, 48],     "garantia": "Ninguna"},
    "Tarjeta":     {"tasa": (35.0, 65.0), "monto": (1000, 20000),   "plazos": [12, 24],             "garantia": "Ninguna"},
    "Vehicular":   {"tasa": (10.5, 16.5), "monto": (25000, 95000),  "plazos": [36, 48, 60],         "garantia": "Vehicular"},
    "Empresarial": {"tasa": (14.0, 26.0), "monto": (15000, 150000), "plazos": [12, 24, 36, 48],     "garantia": "Aval"},
    "Hipotecario": {"tasa": (7.5, 10.5),  "monto": (180000, 650000),"plazos": [120, 180, 240],      "garantia": "Hipotecaria"},
}


def calcular_cuota_francesa(monto: float, tasa_anual: float, plazo_meses: int) -> float:
    tem = (1 + tasa_anual / 100.0) ** (1 / 12.0) - 1
    if tem == 0:
        return round(monto / plazo_meses, 2)
    cuota = monto * (tem * (1 + tem) ** plazo_meses) / ((1 + tem) ** plazo_meses - 1)
    return round(cuota, 2)


def main():
    print(f"Generando {N_CLIENTES:,} clientes sinteticos en {RAW_DIR}...")

    clientes = []
    scores = []
    solicitudes = []
    prestamos = []
    cuotas = []
    pagos = []

    dnis_usados = set()
    correos_usados = set()

    id_score = 1
    id_solicitud = 1
    id_prestamo = 1
    id_cuota = 1
    id_pago = 1

    for id_cli in range(1, N_CLIENTES + 1):
        genero = random.choice(["Masculino", "Femenino"])
        nombre = fake.first_name_male() if genero == "Masculino" else fake.first_name_female()
        ap_pat = fake.last_name()
        ap_mat = fake.last_name()

        # DNI peruano de 8 digitos unico
        while True:
            dni = f"{random.randint(10000000, 79999999)}"
            if dni not in dnis_usados:
                dnis_usados.add(dni)
                break

        edad = int(np.clip(np.random.normal(38, 11), 19, 72))
        fecha_nac = FECHA_CORTE - timedelta(days=edad * 365 + random.randint(0, 364))

        correo_base = f"{nombre.lower()}.{ap_pat.lower()}{id_cli}@gmail.com".replace(" ", "")
        correos_usados.add(correo_base)
        telefono = f"9{random.randint(10000000, 99999999)}"

        dist_id, _, factor_dist, suc_default = random.choice(DISTRITOS_LIMA)
        # 80% acude a su agencia cercana, 20% a otra agencia de Lima
        id_sucursal = suc_default if random.random() < 0.80 else random.randint(1, 15)

        ocup_id, sal_base, riesgo_ocup = random.choice(OCUPACIONES)

        # Nivel educativo coherente con ocupacion
        if ocup_id in [1, 2, 3, 4, 5, 6, 7, 9]:
            nivel_edu = np.random.choice(["Superior universitaria", "Posgrado"], p=[0.8, 0.2])
        elif ocup_id == 8:
            nivel_edu = np.random.choice(["Superior universitaria", "Posgrado"], p=[0.4, 0.6])
        elif ocup_id in [10, 11]:
            nivel_edu = "Superior tecnica"
        elif ocup_id in [16, 17]:
            nivel_edu = np.random.choice(["Secundaria", "Superior universitaria"], p=[0.3, 0.7])
        else:
            nivel_edu = np.random.choice(["Secundaria", "Superior tecnica", "Superior universitaria"], p=[0.5, 0.3, 0.2])

        # Tipo de contrato y antiguedad
        if ocup_id in [13, 14, 15]:
            tipo_contrato = "Independiente"
        elif ocup_id in [16, 17]:
            tipo_contrato = "Practicante"
        else:
            tipo_contrato = np.random.choice(
                ["Plazo indefinido", "Plazo fijo", "Por locacion"],
                p=[0.55, 0.30, 0.15]
            )

        max_ant = max(1, (edad - 18) * 12)
        antiguedad_meses = int(np.clip(np.random.exponential(42), 0, min(max_ant, 300)))

        # Salario realista en soles (PEN)
        ruido_sal = np.random.lognormal(0, 0.28)
        salario = round(max(1130.0, sal_base * factor_dist * ruido_sal), 2)
        ingresos_otros = round(salario * random.uniform(0.1, 0.4), 2) if random.random() < 0.25 else 0.0

        estado_civil = np.random.choice(
            ["Soltero", "Casado", "Conviviente", "Divorciado", "Viudo"],
            p=[0.42, 0.32, 0.18, 0.06, 0.02]
        )
        dependientes = int(np.clip(np.random.poisson(1.2 if estado_civil in ["Casado", "Conviviente"] else 0.3), 0, 6))
        tipo_vivienda = np.random.choice(
            ["Familiar", "Alquilada", "Propia", "Hipotecada"],
            p=[0.35, 0.30, 0.25, 0.10]
        )

        # El cliente solo puede registrarse (y pedir creditos) despues de cumplir 18 anios.
        fecha_18 = fecha_nac + timedelta(days=18 * 366)
        dias_desde_18 = (FECHA_CORTE - fecha_18).days
        fecha_registro = FECHA_CORTE - timedelta(days=random.randint(60, max(60, min(1460, dias_desde_18))))

        # Calcular probabilidad latente de riesgo del cliente (para coherencia)
        prob_riesgo = riesgo_ocup
        if tipo_contrato in ["Plazo fijo", "Por locacion", "Practicante"]:
            prob_riesgo += 0.05
        if antiguedad_meses < 12:
            prob_riesgo += 0.04
        if tipo_vivienda == "Propia":
            prob_riesgo -= 0.02
        if salario > 5000:
            prob_riesgo -= 0.03
        prob_riesgo = float(np.clip(prob_riesgo + np.random.normal(0, 0.03), 0.01, 0.65))

        # Score Infocorp correlacionado inversamente con el riesgo
        score_val = int(np.clip(820 - (prob_riesgo * 750) + np.random.normal(0, 35), 310, 850))

        clientes.append({
            "id_cliente": id_cli,
            "nombre": nombre,
            "apellido_paterno": ap_pat,
            "apellido_materno": ap_mat,
            "dni": dni,
            "fecha_nacimiento": fecha_nac.isoformat(),
            "genero": genero,
            "correo": correo_base,
            "telefono": telefono,
            "direccion": f"Av. {fake.street_name()} {random.randint(100, 2999)}",
            "id_distrito": dist_id,
            "estado_civil": estado_civil,
            "nivel_educacion": nivel_edu,
            "numero_dependientes": dependientes,
            "tipo_vivienda": tipo_vivienda,
            "id_ocupacion": ocup_id,
            "empresa_actual": "Independiente" if tipo_contrato == "Independiente" else random.choice(EMPRESAS_PERU),
            "tipo_contrato": tipo_contrato,
            "antiguedad_laboral_meses": antiguedad_meses,
            "salario": salario,
            "ingresos_otros": ingresos_otros,
            "id_sucursal": id_sucursal,
            "fecha_registro": fecha_registro.isoformat(),
        })

        # Historial de score Infocorp al registro
        scores.append({
            "id_score": id_score,
            "id_cliente": id_cli,
            "fecha_consulta": fecha_registro.isoformat(),
            "score": score_val,
            "fuente": "Infocorp",
        })
        id_score += 1

        # -----------------------------------------------------------------
        # SOLICITUDES Y PRESTAMOS (1 a 2 solicitudes por cliente)
        # -----------------------------------------------------------------
        n_sol = 1 if random.random() < 0.75 else 2
        for _ in range(n_sol):
            # Elegir producto segun capacidad salarial
            if salario >= 5500 and random.random() < 0.22:
                prod = "Hipotecario"
            elif salario >= 3500 and random.random() < 0.25:
                prod = "Vehicular"
            elif ocup_id in [13, 14] and random.random() < 0.45:
                prod = "Empresarial"
            else:
                prod = np.random.choice(["Consumo", "Personal", "Tarjeta"], p=[0.45, 0.35, 0.20])

            cfg = PRODUCTOS[prod]
            plazo = random.choice(cfg["plazos"])
            monto_sol = round(random.uniform(*cfg["monto"]), -2)
            # Limitar monto solicitado a capacidad logica del cliente
            if prod != "Hipotecario":
                monto_sol = min(monto_sol, round(salario * 12, -2))
                monto_sol = max(1000.0, monto_sol)

            dias_desde_reg = (FECHA_CORTE - fecha_registro).days
            fecha_sol = fecha_registro + timedelta(days=random.randint(0, max(1, dias_desde_reg - 15)))
            fecha_res = fecha_sol + timedelta(days=random.randint(1, 5))

            tasa = round(random.uniform(*cfg["tasa"]), 2)
            cuota_est = calcular_cuota_francesa(monto_sol, tasa, plazo)
            ratio_cuota_ing = cuota_est / (salario + ingresos_otros)

            # Reglas reales de admision bancaria (politica de riesgo)
            motivo_rechazo = None
            if score_val < 460:
                motivo_rechazo = "Score Infocorp debajo del minimo permitido"
            elif ratio_cuota_ing > 0.45:
                motivo_rechazo = "Sobreendeudamiento: ratio cuota/ingreso supera 45%"
            elif antiguedad_meses < 3 and tipo_contrato != "Plazo indefinido":
                motivo_rechazo = "Continuidad laboral insuficiente"

            if motivo_rechazo:
                estado_sol = "Rechazada"
            else:
                estado_sol = "Aprobada"

            solicitudes.append({
                "id_solicitud": id_solicitud,
                "id_cliente": id_cli,
                "tipo_prestamo": prod,
                "monto_solicitado": monto_sol,
                "plazo_solicitado_meses": plazo,
                "ingreso_declarado": salario,
                "fecha_solicitud": fecha_sol.isoformat(),
                "fecha_resolucion": fecha_res.isoformat(),
                "estado_solicitud": estado_sol,
                "motivo_rechazo": motivo_rechazo,
            })

            # Si fue aprobada, generar prestamo, cronograma de cuotas y pagos reales
            if estado_sol == "Aprobada":
                monto_aprob = monto_sol if ratio_cuota_ing <= 0.35 else round(monto_sol * 0.85, -2)
                cuota_mensual = calcular_cuota_francesa(monto_aprob, tasa, plazo)
                fecha_desemb = fecha_res + timedelta(days=random.randint(1, 3))
                fecha_venc_final = fecha_desemb + timedelta(days=plazo * 30)

                tipo_gar = cfg["garantia"]
                val_gar = round(monto_aprob * random.uniform(1.2, 1.5), 2) if tipo_gar != "Ninguna" else 0.0

                # Ajustar riesgo especifico de este prestamo segun cuota/ingreso
                riesgo_prestamo = prob_riesgo + (cuota_mensual / salario) * 0.25

                # Determinar comportamiento de pago del cliente en este credito
                p_mora = float(np.clip(riesgo_prestamo * 0.55, 0.01, 0.25))
                p_leve = float(np.clip(riesgo_prestamo * 0.85, 0.02, 0.35))
                p_puntual = max(0.0, 1.0 - p_mora - p_leve)
                probs = np.array([p_puntual, p_leve, p_mora], dtype=float)
                probs /= probs.sum()  # garantiza suma exacta = 1.0

                perfil_pagador = np.random.choice(
                    ["Puntual", "Atraso_Leve", "Mora_Grave"],
                    p=probs,
                )

                # Punto de quiebre si cae en mora grave (entre cuota 2 y cuota 10)
                cuota_quiebre = random.randint(2, min(10, plazo)) if perfil_pagador == "Mora_Grave" else 999

                tem = (1 + tasa / 100.0) ** (1 / 12.0) - 1
                saldo = monto_aprob
                max_atraso_prestamo = 0
                cuotas_pagadas = 0

                for num_c in range(1, plazo + 1):
                    f_venc = fecha_desemb + timedelta(days=30 * num_c)
                    interes_c = round(saldo * tem, 2)
                    capital_c = round(cuota_mensual - interes_c, 2)
                    if num_c == plazo:
                        capital_c = round(saldo, 2)
                        cuota_c = round(capital_c + interes_c, 2)
                    else:
                        cuota_c = cuota_mensual
                    saldo = max(0.0, round(saldo - capital_c, 2))

                    cuotas.append({
                        "id_cuota": id_cuota,
                        "id_prestamo": id_prestamo,
                        "numero_cuota": num_c,
                        "fecha_vencimiento": f_venc.isoformat(),
                        "monto_capital": capital_c,
                        "monto_interes": interes_c,
                        "monto_cuota": cuota_c,
                        "saldo_pendiente": saldo,
                    })

                    # Simular pagos solo para cuotas ya vencidas (o proximas a vencer)
                    if f_venc <= FECHA_CORTE:
                        if num_c < cuota_quiebre:
                            if perfil_pagador == "Puntual":
                                delta_dias = random.randint(-4, 3)  # Normal SBS (0-8 dias)
                            else:
                                delta_dias = random.randint(5, 28)  # CPP SBS (9-30 dias)
                            f_pago = f_venc + timedelta(days=delta_dias)
                            if f_pago <= FECHA_CORTE:
                                pagos.append({
                                    "id_pago": id_pago,
                                    "id_cuota": id_cuota,
                                    "fecha_pago": f_pago.isoformat(),
                                    "monto_pagado": cuota_c,
                                    "canal": np.random.choice(["App", "Debito automatico", "Ventanilla", "Agente"], p=[0.45, 0.30, 0.15, 0.10]),
                                })
                                id_pago += 1
                                cuotas_pagadas += 1
                                max_atraso_prestamo = max(max_atraso_prestamo, max(0, delta_dias))
                            else:
                                max_atraso_prestamo = max(max_atraso_prestamo, (FECHA_CORTE - f_venc).days)
                        else:
                            # Dejo de pagar a partir de la cuota de quiebre
                            atraso_actual = (FECHA_CORTE - f_venc).days
                            max_atraso_prestamo = max(max_atraso_prestamo, atraso_actual)

                    id_cuota += 1

                # Estado final del prestamo segun reglas SBS
                if cuotas_pagadas == plazo:
                    est_prestamo = "Cancelado"
                elif max_atraso_prestamo > 120:
                    est_prestamo = "Castigado"
                elif max_atraso_prestamo > 30:
                    est_prestamo = "Mora"
                else:
                    est_prestamo = "Activo"

                prestamos.append({
                    "id_prestamo": id_prestamo,
                    "id_solicitud": id_solicitud,
                    "id_cliente": id_cli,
                    "tipo_prestamo": prod,
                    "moneda": "PEN",
                    "monto_aprobado": monto_aprob,
                    "tasa_interes_anual": tasa,
                    "plazo_meses": plazo,
                    "cuota_mensual": cuota_mensual,
                    "tipo_garantia": tipo_gar,
                    "valor_garantia": val_gar,
                    "fecha_desembolso": fecha_desemb.isoformat(),
                    "fecha_vencimiento": fecha_venc_final.isoformat(),
                    "estado_prestamo": est_prestamo,
                })
                id_prestamo += 1

            id_solicitud += 1

    # -----------------------------------------------------------------
    # INYECTAR SUCIEDAD CONTROLADA (~3% EN CLIENTES) PARA PROBAR EL ETL
    # -----------------------------------------------------------------
    df_clientes = pd.DataFrame(clientes)
    n_sucios = int(N_CLIENTES * 0.03)
    indices_sucios = np.random.choice(df_clientes.index, size=n_sucios, replace=False)

    for i, idx in enumerate(indices_sucios):
        tipo_error = i % 5
        if tipo_error == 0:
            # DNI invalido (7 digitos o letras)
            df_clientes.loc[idx, "dni"] = "123456A"
        elif tipo_error == 1:
            # Salario nulo o negativo
            df_clientes.loc[idx, "salario"] = -500.00 if i % 2 == 0 else np.nan
        elif tipo_error == 2:
            # Menor de edad (16 anos)
            df_clientes.loc[idx, "fecha_nacimiento"] = (FECHA_CORTE - timedelta(days=16 * 365)).isoformat()
        elif tipo_error == 3:
            # DNI duplicado
            df_clientes.loc[idx, "dni"] = df_clientes.loc[0, "dni"]
        elif tipo_error == 4:
            # Espacios sucios y mayusculas/minusculas desordenadas (reparable por ETL)
            df_clientes.loc[idx, "nombre"] = f"  {df_clientes.loc[idx, 'nombre'].lower()}   "
            df_clientes.loc[idx, "correo"] = f"  {df_clientes.loc[idx, 'correo'].upper()} "

    # Guardar archivos CSV en data/raw/
    df_clientes.to_csv(RAW_DIR / "clientes_raw.csv", index=False)
    pd.DataFrame(scores).to_csv(RAW_DIR / "scores_raw.csv", index=False)
    pd.DataFrame(solicitudes).to_csv(RAW_DIR / "solicitudes_raw.csv", index=False)
    pd.DataFrame(prestamos).to_csv(RAW_DIR / "prestamos_raw.csv", index=False)
    pd.DataFrame(cuotas).to_csv(RAW_DIR / "cuotas_raw.csv", index=False)
    pd.DataFrame(pagos).to_csv(RAW_DIR / "pagos_raw.csv", index=False)

    print("Archivos generados exitosamente en data/raw/:")
    print(f" - Clientes:    {len(df_clientes):,} (incluye ~{n_sucios} registros con anomalias para ETL)")
    print(f" - Scores:      {len(scores):,}")
    print(f" - Solicitudes: {len(solicitudes):,}")
    print(f" - Prestamos:   {len(prestamos):,}")
    print(f" - Cuotas:      {len(cuotas):,}")
    print(f" - Pagos:       {len(pagos):,}")


if __name__ == "__main__":
    main()