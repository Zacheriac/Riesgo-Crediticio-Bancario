# Análisis de riesgo crediticio bancario

Base de datos y proceso ETL en PostgreSQL para analizar el incumplimiento de pago (*default*) en una cartera de préstamos de Lima Metropolitana.

> **Los datos son sintéticos**, generados con Python (Faker, semilla 42). No corresponden a clientes ni a ningún banco real.

## Pregunta de negocio

¿Qué perfiles de cliente concentran más incumplimiento?
Se define *default* como más de 90 días de atraso en alguna de las primeras 12 cuotas.

## Resultados (fecha de corte: 12/12/2026)

De 5 694 préstamos con ventana observable, 539 cayeron en default (**9,47 %**).

| Tipo de contrato | Préstamos | Default |
|---|---:|---:|
| Practicante | 471 | 19,5 % |
| Por locación | 592 | 11,1 % |
| Independiente | 942 | 10,0 % |
| Plazo fijo | 1 242 | 8,8 % |
| Plazo indefinido | 2 447 | 7,3 % |

| Score al solicitar | Préstamos | Default |
|---|---:|---:|
| Menor a 600 | 42 | 19,0 % |
| 600 a 699 | 873 | 15,0 % |
| 700 o más | 4 779 | 8,4 % |

Al ser datos simulados, estos patrones reflejan las reglas del generador y no el mercado peruano. El grupo con score menor a 600 es muy pequeño para sacar conclusiones.

## Flujo

`generar_datos_raw.py` → CSV crudos → `cargar_etl.py` (limpieza y validación) → PostgreSQL → vistas de análisis

## Calidad de datos

Los datos incluyen errores a propósito. De 15 000 clientes leídos se cargan 14 640 y se rechazan 360:

- 90 por DNI duplicado
- 90 por DNI inválido
- 90 por edad fuera de rango
- 90 por salario nulo o no positivo

Los rechazos quedan registrados en `etl_rechazos` y cada ejecución en `etl_log`. Los registros asociados a clientes rechazados también se descartan.

## Modelo de datos

- **Clientes:** `clientes`, `scores_crediticios`
- **Créditos:** `solicitudes`, `prestamos`, `cuotas`, `pagos`
- **Catálogos:** `distritos`, `sucursales`, `ocupaciones`, `clasificacion_sbs`
- **Vistas:**
  - `vw_cuotas_estado`: días de atraso y estado de cada cuota
  - `vw_historial_credito`: historial por cliente
  - `vw_target_default`: variable de default a 12 cuotas

## Cómo ejecutarlo

Requiere Python y una base PostgreSQL (usé Neon).

```bash
pip install pandas numpy faker "psycopg[binary]" python-dotenv
```

Crea un archivo `.env` con `DATABASE_URL=tu_cadena_de_conexion` y ejecuta:

```bash
python crear_esquema.py
python etl/cargar_etl.py
```

Los CSV ya están en `data/raw/`. `crear_esquema.py` borra y vuelve a crear las tablas: úsalo en una base de pruebas.

## Estructura

| Ruta | Contenido |
|---|---|
| `etl/` | Generador de datos y carga |
| `sql/01_esquema_postgres.sql` | Esquema y vistas (versión actual) |
| `sql/BancoRiesgoCredito*.sql` | Primera versión en SQL Server |
| `data/raw/` | Datos de entrada |

## Próximos pasos

- Dashboard en Power BI
- Modelo para estimar la probabilidad de default
