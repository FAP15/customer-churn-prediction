CREATE DATABASE cliente_churn_db;
SELECT DATABASE ();
USE cliente_churn_db;
-- 1. Clientes
CREATE TABLE customers (
    customer_id INT AUTO_INCREMENT PRIMARY KEY,
    signup_date DATE NOT NULL,
    age INT CHECK (age >= 18 AND age <= 100),
    region VARCHAR(50),
    acquisition_channel VARCHAR(50)
);

-- 2. Suscripciones
CREATE TABLE subscriptions (
    subscription_id INT AUTO_INCREMENT PRIMARY KEY,
    customer_id INT NOT NULL REFERENCES customers(customer_id),
    plan_type VARCHAR(30) NOT NULL,
    contract_type VARCHAR(30) NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE,
    status VARCHAR(20) NOT NULL
        CHECK (status IN ('active', 'canceled', 'paused'))
);

-- 3. Pagos
CREATE TABLE payments (
    payment_id INT AUTO_INCREMENT PRIMARY KEY,
    subscription_id INT NOT NULL
        REFERENCES subscriptions(subscription_id),
    payment_date DATE NOT NULL,
    amount NUMERIC(10, 2) NOT NULL CHECK (amount >= 0),
    payment_status VARCHAR(20) NOT NULL
        CHECK (payment_status IN ('paid', 'failed', 'refunded')),
    payment_method VARCHAR(30)
);

-- 4. Uso del servicio
CREATE TABLE service_usage (
    usage_id INT AUTO_INCREMENT PRIMARY KEY,
    subscription_id INT NOT NULL
        REFERENCES subscriptions(subscription_id),
    usage_month DATE NOT NULL,
    sessions INT DEFAULT 0 CHECK (sessions >= 0),
    hours_used NUMERIC(10, 2) DEFAULT 0
        CHECK (hours_used >= 0),
    UNIQUE (subscription_id, usage_month)
);

-- ALTER TABLE service_usage
-- RENAME COLUMN subscripcion_id TO subscription_id;

-- 5. Tickets
CREATE TABLE support_tickets (
    ticket_id INT AUTO_INCREMENT PRIMARY KEY,
    customer_id INT NOT NULL,
    ticket_date DATE NOT NULL,
    category VARCHAR(50),
    priority VARCHAR(20),
    ticket_status VARCHAR(20),
    FOREIGN KEY (customer_id)
        REFERENCES customers(customer_id)
);

-- 6. Hacemos consultas
-- Un cliente abandonó cuando su suscripción tiene estado canceled.
-- Un cliente permanece cuando su suscripción tiene estado active.
-- Las suscripciones paused no se consideran en el cálculo de abandono.
-- Para el gasto, contamos solamente pagos con estado paid.
-- Cuando hablamos de antigüedad, medimos el tiempo desde el inicio de la suscripción.

-- Clientes por tipo de plan y su tasa de abandono
SELECT
    plan_type,
    COUNT(*) AS total_clientes,
    SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) AS activos,
    SUM(CASE WHEN status = 'canceled' THEN 1 ELSE 0 END) AS cancelados,
    SUM(CASE WHEN status = 'paused' THEN 1 ELSE 0 END) AS pausados,
    ROUND(
        100.0 * SUM(CASE WHEN status = 'canceled' THEN 1 ELSE 0 END) /
        NULLIF(SUM(CASE WHEN status IN ('active', 'canceled') THEN 1 ELSE 0 END), 0),
        2
    ) AS tasa_abandono
FROM subscriptions
GROUP BY plan_type
ORDER BY tasa_abandono DESC;

-- Gasto promedio
-- Esta consulta devuelve el gasto promedio por cliente, calculado sobre sus pagos registrados.
SELECT
    s.plan_type,
    ROUND(AVG(p.amount), 2) AS gasto_promedio,
    COUNT(p.payment_id) AS cantidad_pagos
FROM subscriptions s
JOIN payments p
    ON s.subscription_id = p.subscription_id
WHERE p.payment_status = 'paid'
GROUP BY s.plan_type
ORDER BY gasto_promedio DESC;

-- Clientes con mayor utilizacion
-- Queremos identificar qué clientes utilizan más el servicio.
-- En este caso, utilizaremos las horas de uso y la cantidad de sesiones.
-- Obtendremos los diez clientes con mayor cantidad de horas de utilización.
SELECT
    s.subscription_id,
    s.plan_type,
    s.status,
    SUM(u.sessions) AS total_sesiones,
    ROUND(SUM(u.hours_used), 2) AS total_horas
FROM subscriptions s
JOIN service_usage u
    ON s.subscription_id = u.subscription_id
GROUP BY
    s.subscription_id,
    s.plan_type,
    s.status
ORDER BY total_horas DESC
LIMIT 10;

-- Tasa de abandono por plan
-- Queremos investigar si los clientes que llevan menos tiempo utilizando el servicio tienen mayor probabilidad de abandonarlo.
-- Vamos a clasificarlos en grupos según la antigüedad de su suscripción.
-- Esta consulta nos permitirá estudiar si existe una relación entre la antigüedad y el abandono.
SELECT
    CASE
        WHEN TIMESTAMPDIFF(MONTH, start_date,
            COALESCE(end_date, CURDATE())) < 3 THEN 'Menos de 3 meses'
        WHEN TIMESTAMPDIFF(MONTH, start_date,
            COALESCE(end_date, CURDATE())) < 6 THEN 'Entre 3 y 5 meses'
        WHEN TIMESTAMPDIFF(MONTH, start_date,
            COALESCE(end_date, CURDATE())) < 12 THEN 'Entre 6 y 11 meses'
        ELSE '12 meses o más'
    END AS antiguedad,
    COUNT(*) AS total_clientes,
    SUM(CASE WHEN status = 'canceled' THEN 1 ELSE 0 END) AS cancelados,
    ROUND(
        100.0 * SUM(CASE WHEN status = 'canceled' THEN 1 ELSE 0 END) /
        NULLIF(SUM(CASE WHEN status IN ('active', 'canceled') THEN 1 ELSE 0 END), 0),
        2
    ) AS tasa_abandono
FROM subscriptions
GROUP BY antiguedad
ORDER BY
    CASE antiguedad
        WHEN 'Menos de 3 meses' THEN 1
        WHEN 'Entre 3 y 5 meses' THEN 2
        WHEN 'Entre 6 y 11 meses' THEN 3
        ELSE 4
    END;
    
-- Abandono segun cantidad de tickets
SELECT
    CASE
        WHEN cantidad_tickets = 0 THEN 'Sin tickets'
        WHEN cantidad_tickets = 1 THEN '1 ticket'
        WHEN cantidad_tickets BETWEEN 2 AND 3 THEN '2 a 3 tickets'
        ELSE '4 o más tickets'
    END AS grupo_tickets,
    COUNT(*) AS total_clientes,
    SUM(CASE WHEN status = 'canceled' THEN 1 ELSE 0 END) AS cancelados,
    ROUND(
        100.0 * SUM(CASE WHEN status = 'canceled' THEN 1 ELSE 0 END) /
        NULLIF(SUM(CASE WHEN status IN ('active', 'canceled') THEN 1 ELSE 0 END), 0),
        2
    ) AS tasa_abandono
FROM (
    SELECT
        s.customer_id,
        s.status,
        COUNT(t.ticket_id) AS cantidad_tickets
    FROM subscriptions s
    LEFT JOIN support_tickets t
        ON s.customer_id = t.customer_id
    GROUP BY s.customer_id, s.status
) AS clientes_tickets
GROUP BY grupo_tickets
ORDER BY
    CASE grupo_tickets
        WHEN 'Sin tickets' THEN 1
        WHEN '1 ticket' THEN 2
        WHEN '2 a 3 tickets' THEN 3
        ELSE 4
    END;
    
-- Gasto promedio: clientes que abandonaron vs permanecieron
SELECT
    s.status,
    COUNT(*) AS total_clientes,
    ROUND(AVG(gasto_total), 2) AS gasto_promedio_cliente
FROM subscriptions s
JOIN (
    SELECT
        subscription_id,
        SUM(amount) AS gasto_total
    FROM payments
    WHERE payment_status = 'paid'
    GROUP BY subscription_id
) AS pagos
    ON s.subscription_id = pagos.subscription_id
WHERE s.status IN ('active', 'canceled')
GROUP BY s.status;

-- Evolucion mensual
WITH pagos_mensuales AS (
    SELECT
        DATE_FORMAT(payment_date, '%Y-%m') AS mes,
        COUNT(*) AS cantidad_pagos,
        ROUND(SUM(amount), 2) AS ingresos
    FROM payments
    WHERE payment_status = 'paid'
    GROUP BY DATE_FORMAT(payment_date, '%Y-%m')
),
uso_mensual AS (
    SELECT
        DATE_FORMAT(usage_month, '%Y-%m') AS mes,
        SUM(sessions) AS total_sesiones,
        ROUND(SUM(hours_used), 2) AS total_horas
    FROM service_usage
    GROUP BY DATE_FORMAT(usage_month, '%Y-%m')
),
meses AS (
    SELECT mes FROM pagos_mensuales
    UNION
    SELECT mes FROM uso_mensual
)
SELECT
    m.mes,
    COALESCE(p.cantidad_pagos, 0) AS cantidad_pagos,
    COALESCE(p.ingresos, 0) AS ingresos,
    COALESCE(u.total_sesiones, 0) AS total_sesiones,
    COALESCE(u.total_horas, 0) AS total_horas
FROM meses m
LEFT JOIN pagos_mensuales p ON m.mes = p.mes
LEFT JOIN uso_mensual u ON m.mes = u.mes
ORDER BY m.mes;

-- Ranking de clientes segun metricas
-- Mayor gasto acumulado. Mayor cantidad de horas de uso. Mayor cantidad de sesiones.
WITH gastos AS (
    SELECT
        subscription_id,
        SUM(amount) AS gasto_total
    FROM payments
    WHERE payment_status = 'paid'
    GROUP BY subscription_id
),
utilizacion AS (
    SELECT
        subscription_id,
        SUM(sessions) AS total_sesiones,
        ROUND(SUM(hours_used), 2) AS total_horas
    FROM service_usage
    GROUP BY subscription_id
),
tickets AS (
    SELECT
        customer_id,
        COUNT(*) AS cantidad_tickets
    FROM support_tickets
    GROUP BY customer_id
),
clientes AS (
    SELECT
        s.subscription_id,
        s.customer_id,
        s.plan_type,
        s.status,
        ROUND(COALESCE(g.gasto_total, 0), 2) AS gasto_total,
        COALESCE(u.total_sesiones, 0) AS total_sesiones,
        COALESCE(u.total_horas, 0) AS total_horas,
        COALESCE(t.cantidad_tickets, 0) AS cantidad_tickets
    FROM subscriptions s
    LEFT JOIN gastos g
        ON s.subscription_id = g.subscription_id
    LEFT JOIN utilizacion u
        ON s.subscription_id = u.subscription_id
    LEFT JOIN tickets t
        ON s.customer_id = t.customer_id
)
SELECT
    RANK() OVER (ORDER BY gasto_total DESC) AS ranking,
    subscription_id,
    plan_type,
    status,
    gasto_total,
    total_sesiones,
    total_horas,
    cantidad_tickets
FROM clientes
ORDER BY gasto_total DESC
LIMIT 10;

-- comprobamos que se cargaron todos los datos
SELECT 'customers' AS tabla, COUNT(*) AS registros
FROM customers

UNION ALL

SELECT 'subscriptions', COUNT(*)
FROM subscriptions

UNION ALL

SELECT 'payments', COUNT(*)
FROM payments

UNION ALL

SELECT 'service_usage', COUNT(*)
FROM service_usage

UNION ALL

SELECT 'support_tickets', COUNT(*)
FROM support_tickets;

-- DELETE FROM payments;
-- DELETE FROM service_usage;
-- DELETE FROM subscriptions;

-- DROP TABLE IF EXISTS subscriptions_import;

-- importamos datos a tabla suscripciones

CREATE TABLE subscriptions_import (
    subscription_id INT,
    customer_id INT,
    plan_type VARCHAR(30),
    contract_type VARCHAR(30),
    start_date VARCHAR(20),
    end_date VARCHAR(20),
    status VARCHAR(20)
);

DELETE FROM subscriptions_import;

SELECT COUNT(*) AS total
FROM payments;

INSERT INTO subscriptions (
    subscription_id,
    customer_id,
    plan_type,
    contract_type,
    start_date,
    end_date,
    status
)
SELECT
    subscription_id,
    customer_id,
    plan_type,
    contract_type,
    STR_TO_DATE(start_date, '%d/%m/%Y'),
    STR_TO_DATE(
        NULLIF(NULLIF(TRIM(end_date), '\\N'), ''),
        '%d/%m/%Y'
    ),
    status
FROM subscriptions_import;

SELECT
    status,
    COUNT(*) AS cantidad
FROM subscriptions
GROUP BY status;

-- vemos cuantos clientes cancelaron de julio a septiembre 2026
USE cliente_churn_db;

SELECT
    COUNT(*) AS clientes_con_inicio_hasta_junio,

    SUM(
        end_date <= '2026-06-30'
        AND end_date IS NOT NULL
    ) AS cancelados_antes_del_corte,

    SUM(
        end_date > '2026-06-30'
        AND end_date <= '2026-09-30'
    ) AS cancelados_en_periodo_objetivo,

    SUM(
        end_date IS NULL
        OR end_date > '2026-09-30'
    ) AS sin_cancelacion_hasta_septiembre

FROM subscriptions
WHERE start_date <= '2026-06-30';
