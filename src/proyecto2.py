
import pandas as pd
import os
from sqlalchemy import create_engine
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy.engine import URL

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier


from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
    classification_report
)


# Buscar y cargar el archivo .env desde la carpeta principal
project_root = Path(__file__).resolve().parent.parent
load_dotenv(project_root / ".env")

# Leer datos de conexión
usuario = os.getenv("DB_USER")
contrasena = os.getenv("DB_PASSWORD")
host = os.getenv("DB_HOST")
puerto = int(os.getenv("DB_PORT", 3306))
base_datos = os.getenv("DB_NAME")

# Verificar que las variables estén configuradas
if not all([usuario, contrasena is not None, host, base_datos]):
    raise ValueError("Faltan datos de conexión en el archivo .env")

# Crear conexión
url = URL.create(
    "mysql+pymysql",
    username=usuario,
    password=contrasena,
    host=host,
    port=puerto,
    database=base_datos
)

conexion = create_engine(url)

# Comprobar conexión
try:
    with conexion.connect() as conn:
        print("¡Conexión exitosa con MySQL!")

    # Consultar cantidad de clientes
    df = pd.read_sql("SELECT * FROM customers LIMIT 5", conexion)

    print("\nPrimeros 5 clientes:")
    print(df)

except Exception as e:
    print("Error de conexión:")
    print(e)

# ==========================================
# CONSTRUCCION DEL DATASET PARA MACHINE LEARNING
# ==========================================
#- Información histórica: pagos, sesiones, horas y tickets se consideran únicamente hasta el 30 de junio.
#- Variable churn: vale 1 si el cliente canceló entre julio y septiembre, y 0 si no lo hizo.
#- Identificadores: conservamos customer_id para identificar registros, pero no lo utilizaremos como característica predictiva.
# El código también evita multiplicar registros al unir tablas que tienen varios pagos, sesiones o tickets por cliente.

query = """
SELECT
    c.customer_id,
    c.age,
    c.region,
    c.acquisition_channel,

    s.plan_type,
    s.contract_type,

    DATEDIFF('2026-06-30', s.start_date) AS antiguedad_dias,

    COALESCE(p.total_pagos, 0) AS total_pagos,
    COALESCE(p.pagos_exitosos, 0) AS pagos_exitosos,
    COALESCE(p.pagos_fallidos, 0) AS pagos_fallidos,
    COALESCE(p.gasto_total, 0) AS gasto_total,

    COALESCE(u.total_sesiones, 0) AS total_sesiones,
    COALESCE(u.total_horas, 0) AS total_horas,

    COALESCE(t.cantidad_tickets, 0) AS cantidad_tickets,

    CASE
        WHEN s.end_date BETWEEN '2026-07-01' AND '2026-09-30'
        THEN 1
        ELSE 0
    END AS churn

FROM customers c

INNER JOIN subscriptions s
    ON c.customer_id = s.customer_id

LEFT JOIN (
    SELECT
        subscription_id,
        COUNT(*) AS total_pagos,
        SUM(payment_status = 'paid') AS pagos_exitosos,
        SUM(payment_status = 'failed') AS pagos_fallidos,
        SUM(
            CASE
                WHEN payment_status = 'paid' THEN amount
                ELSE 0
            END
        ) AS gasto_total
    FROM payments
    WHERE payment_date <= '2026-06-30'
    GROUP BY subscription_id
) p ON s.subscription_id = p.subscription_id

LEFT JOIN (
    SELECT
        subscription_id,
        SUM(sessions) AS total_sesiones,
        SUM(hours_used) AS total_horas
    FROM service_usage
    WHERE usage_month <= '2026-06-30'
    GROUP BY subscription_id
) u ON s.subscription_id = u.subscription_id

LEFT JOIN (
    SELECT
        customer_id,
        COUNT(*) AS cantidad_tickets
    FROM support_tickets
    WHERE ticket_date <= '2026-06-30'
    GROUP BY customer_id
) t ON c.customer_id = t.customer_id

WHERE
    s.start_date <= '2026-06-30'
    AND (
        s.end_date IS NULL
        OR s.end_date > '2026-06-30'
    );
"""

# Ejecutar consulta y obtener dataset
df = pd.read_sql(query, conexion)

# Mostrar resultados
print("\nDimensiones del dataset:")
print(df.shape)

print("\nPrimeras filas:")
print(df.head())

print("\nDistribucion de la variable objetivo:")
print(df["churn"].value_counts())

# Guardar dataset
df.to_csv("dataset_machine_learning.csv", index=False)

print("\nDataset generado correctamente.")



# ==========================================
# EXPLORACION Y CONTROL DE CALIDAD
# revisamos que los datos esten ordenados y limpios
# ==========================================

print("\n--- INFORMACION GENERAL ---")
df.info()

print("\n--- VALORES FALTANTES ---")
print(df.isnull().sum())

print("\n--- REGISTROS DUPLICADOS ---")
print(df.duplicated().sum())

print("\n--- ESTADISTICAS NUMERICAS ---")
print(df.describe())

print("\n--- DISTRIBUCION DE CHURN ---")
print(df["churn"].value_counts(normalize=True) * 100)


print("\n--- CONTROL DE IDENTIFICADORES ---")
print("Clientes únicos:", df["customer_id"].nunique())
print("Total de registros:", len(df))



# ==========================================
# SEPARACION DE VARIABLES
# ==========================================

# Variable objetivo
y = df["churn"]

# Variables predictoras
X = df.drop(columns=["customer_id", "churn"])

print("\n--- VARIABLES PREDICTORAS ---")
print(X.columns.tolist())

print("\nCantidad de variables predictoras:", X.shape[1])

print("\n--- VARIABLE OBJETIVO ---")
print(y.value_counts())


from sklearn.model_selection import train_test_split

X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.20,
    random_state=42,
    stratify=y
)

print("\n--- DIVISION DE DATOS ---")
print("Entrenamiento:", X_train.shape)
print("Prueba:", X_test.shape)

print("\nAbandonos en entrenamiento:")
print(y_train.value_counts())

print("\nAbandonos en prueba:")
print(y_test.value_counts())


# ==========================================
# PREPARACION DE VARIABLES
# ==========================================

# Variables numericas
columnas_numericas = [
    "age",
    "antiguedad_dias",
    "total_pagos",
    "pagos_exitosos",
    "pagos_fallidos",
    "gasto_total",
    "total_sesiones",
    "total_horas",
    "cantidad_tickets"
]

# Variables categoricas
columnas_categoricas = [
    "region",
    "acquisition_channel",
    "plan_type",
    "contract_type"
]

# Transformacion de variables numericas
transformador_numerico = Pipeline(steps=[
    ("imputacion", SimpleImputer(strategy="median")),
    ("escalado", StandardScaler())
])

# Transformacion de variables categoricas
transformador_categorico = Pipeline(steps=[
    ("imputacion", SimpleImputer(strategy="most_frequent")),
    ("codificacion", OneHotEncoder(handle_unknown="ignore"))
])

# Combinar transformaciones
preprocesador = ColumnTransformer(transformers=[
    ("numericas", transformador_numerico, columnas_numericas),
    ("categoricas", transformador_categorico, columnas_categoricas)
])

print("\nPreprocesador configurado correctamente.")
print("Variables numericas:", len(columnas_numericas))
print("Variables categoricas:", len(columnas_categoricas))


# ==========================================
# ENTRENAMIENTO DE MODELOS
# ==========================================

# Modelo 1: Regresion Logistica
modelo_logistico = Pipeline(steps=[
    ("preprocesamiento", preprocesador),
    ("clasificador", LogisticRegression(
        class_weight="balanced",
        max_iter=1000,
        random_state=42
    ))
])

# Modelo 2: Random Forest
modelo_random_forest = Pipeline(steps=[
    ("preprocesamiento", preprocesador),
    ("clasificador", RandomForestClassifier(
        n_estimators=200,
        class_weight="balanced",
        random_state=42
    ))
])

# Entrenar ambos modelos
print("\nEntrenando Regresion Logistica...")
modelo_logistico.fit(X_train, y_train)

print("Entrenando Random Forest...")
modelo_random_forest.fit(X_train, y_train)
# Obtener probabilidades de abandono
probabilidades_logistico = modelo_logistico.predict_proba(X_test)[:, 1]
print("\nAmbos modelos fueron entrenados correctamente.")


# ==========================================
# EVALUACION DE MODELOS
# ==========================================
# Generar predicciones
pred_logistico = modelo_logistico.predict(X_test)
pred_random_forest = modelo_random_forest.predict(X_test)

# Funcion para mostrar resultados
def evaluar_modelo(nombre, y_real, y_pred):

    print(f"\n========== {nombre} ==========")

    print("Accuracy:", round(accuracy_score(y_real, y_pred), 4))
    print("Precision:", round(precision_score(y_real, y_pred, zero_division=0), 4))
    print("Recall:", round(recall_score(y_real, y_pred, zero_division=0), 4))
    print("F1-score:", round(f1_score(y_real, y_pred, zero_division=0), 4))

    print("\nMatriz de confusion:")
    print(confusion_matrix(y_real, y_pred))

    print("\nReporte de clasificacion:")
    print(classification_report(y_real, y_pred, zero_division=0))


# Evaluar ambos modelos
evaluar_modelo("REGRESION LOGISTICA", y_test, pred_logistico)

evaluar_modelo("RANDOM FOREST", y_test, pred_random_forest)

# Evaluar distintos umbrales
for umbral in [0.5, 0.4, 0.3]:

    predicciones = (probabilidades_logistico >= umbral).astype(int)

    precision = precision_score(y_test, predicciones)
    recall = recall_score(y_test, predicciones)
    f1 = f1_score(y_test, predicciones)

    matriz = confusion_matrix(y_test, predicciones)

    print(f"\nUmbral: {umbral}")
    print(f"Precision: {precision:.4f}")
    print(f"Recall: {recall:.4f}")
    print(f"F1: {f1:.4f}")
    print("Matriz de confusión:")
    print(matriz)

# Obtener nombres de las variables después del preprocesamiento
nombres_variables = modelo_logistico.named_steps[
    "preprocesamiento"
].get_feature_names_out()

# Obtener coeficientes de la regresión logística
coeficientes = modelo_logistico.named_steps[
    "clasificador"
].coef_[0]

# Crear tabla de coeficientes
tabla_coeficientes = pd.DataFrame({
    "variable": nombres_variables,
    "coeficiente": coeficientes
})

# Ordenar por importancia absoluta
tabla_coeficientes["valor_absoluto"] = (
    tabla_coeficientes["coeficiente"].abs()
)

tabla_coeficientes = tabla_coeficientes.sort_values(
    by="valor_absoluto",
    ascending=False
)

print("\nCOEFICIENTES DE REGRESION LOGISTICA")
print(tabla_coeficientes.to_string(index=False))

# Matriz de correlación de variables numéricas
correlaciones = X[columnas_numericas].corr()

print("\nCORRELACIONES ENTRE VARIABLES NUMERICAS")
print(correlaciones.round(2).to_string())


# ANALIZAMOS RANDOM FOREST
# Obtener nombres de las variables transformadas
nombres_variables_rf = modelo_random_forest.named_steps[
    "preprocesamiento"
].get_feature_names_out()

# Obtener importancia de las variables
importancias_rf = modelo_random_forest.named_steps[
    "clasificador"
].feature_importances_

# Crear tabla
tabla_importancias_rf = pd.DataFrame({
    "variable": nombres_variables_rf,
    "importancia": importancias_rf
})

# Ordenar de mayor a menor
tabla_importancias_rf = tabla_importancias_rf.sort_values(
    by="importancia",
    ascending=False
)

print("\nIMPORTANCIA DE VARIABLES - RANDOM FOREST")
print(tabla_importancias_rf.to_string(index=False))

# HACEMOS GRAFICOS
# distribucion churn
import matplotlib.pyplot as plt
import os

# Crear carpeta para guardar los gráficos
os.makedirs("images", exist_ok=True)

# Contar clientes por categoría
conteo = df["churn"].value_counts().sort_index()

etiquetas = ["No abandonaron", "Abandonaron"]
valores = [conteo.get(0, 0), conteo.get(1, 0)]

# Crear gráfico
fig, ax = plt.subplots(figsize=(8, 5))

barras = ax.bar(etiquetas, valores)

ax.set_title("Distribución de clientes según abandono")
ax.set_xlabel("Estado del cliente")
ax.set_ylabel("Cantidad de clientes")

# Agregar cantidad y porcentaje sobre cada barra
for barra, valor in zip(barras, valores):
    porcentaje = valor / len(df) * 100
    etiqueta = f"{valor:,}".replace(",", ".") + f"\n({porcentaje:.1f}%)"
    ax.text(
        barra.get_x() + barra.get_width() / 2,
        barra.get_height(),
        etiqueta,
        ha="center",
        va="bottom"
    )

fig.tight_layout()

# Guardar imagen
fig.savefig("images/churn_distribution.png", dpi=300, bbox_inches="tight")

plt.show()
plt.close(fig)

# %%
# grafico comparacion modelos
import numpy as np

# Métricas obtenidas en la evaluación
metricas = ["Accuracy", "Precision", "Recall", "F1-score"]

regresion_logistica = [0.7747, 0.2535, 0.7397, 0.3776]
random_forest = [0.8810, 0.3220, 0.2603, 0.2879]

# Posiciones de las barras
x = np.arange(len(metricas))
ancho = 0.35

# Crear gráfico
fig, ax = plt.subplots(figsize=(9, 5))

barras1 = ax.bar(
    x - ancho / 2,
    regresion_logistica,
    ancho,
    label="Regresión Logística"
)

barras2 = ax.bar(
    x + ancho / 2,
    random_forest,
    ancho,
    label="Random Forest"
)

# Configuración
ax.set_title("Comparación del rendimiento de los modelos")
ax.set_ylabel("Valor de la métrica")
ax.set_xlabel("Métricas de evaluación")
ax.set_xticks(x)
ax.set_xticklabels(metricas)
ax.set_ylim(0, 1)
ax.legend()

# Mostrar valores sobre las barras
ax.bar_label(barras1, fmt="%.2f", padding=3)
ax.bar_label(barras2, fmt="%.2f", padding=3)

fig.tight_layout()

# Guardar imagen
fig.savefig("images/model_comparison.png", dpi=300, bbox_inches="tight")

plt.show()
plt.close(fig)

# importancia variables random forest
# %%
# %%
# %%
# %%

import matplotlib.pyplot as plt
import pandas as pd

# Obtener importancia de las variables
importancias_rf = modelo_random_forest.named_steps[
    "clasificador"
].feature_importances_

# Obtener nombres de las variables procesadas
nombres_variables_rf = modelo_random_forest.named_steps["preprocesamiento"].get_feature_names_out()

# Crear DataFrame
df_importancias = pd.DataFrame({
    "variable": nombres_variables_rf,
    "importancia": importancias_rf
})

# Seleccionar las 10 variables más importantes
top_10 = df_importancias.sort_values(
    by="importancia",
    ascending=False
).head(10)

# Ordenar para mostrar la más importante arriba
top_10 = top_10.sort_values(by="importancia", ascending=True)

# Crear gráfico
fig, ax = plt.subplots(figsize=(9, 6))

barras = ax.barh(
    top_10["variable"],
    top_10["importancia"]
)

ax.set_title("Top 10 variables más importantes - Random Forest")
ax.set_xlabel("Importancia")
ax.set_ylabel("Variables")

# Mostrar porcentajes
ax.bar_label(
    barras,
    labels=[f"{valor:.1%}" for valor in top_10["importancia"]],
    padding=3
)

fig.tight_layout()

# Guardar imagen
fig.savefig("images/feature_importance.png", dpi=300, bbox_inches="tight")

plt.show()
plt.close(fig)
