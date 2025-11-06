-- ============================================================================
-- Queries de Ejemplo - Cassandra
-- ============================================================================
-- Colección de queries comunes para ofertas laborales
-- ============================================================================

USE mercado_laboral;

-- ============================================================================
-- QUERIES BÁSICAS
-- ============================================================================

-- 1. Últimas 10 ofertas de sistemas
SELECT * FROM ofertas_historico
WHERE carrera = 'sistemas'
LIMIT 10;

-- 2. Todas las ofertas de administración
SELECT * FROM ofertas_historico
WHERE carrera = 'administracion';

-- 3. Contar ofertas por carrera
SELECT COUNT(*) FROM ofertas_historico
WHERE carrera = 'sistemas'
ALLOW FILTERING;


-- ============================================================================
-- QUERIES CON RANGOS DE FECHA
-- ============================================================================

-- 4. Ofertas de noviembre 2025
SELECT * FROM ofertas_historico
WHERE carrera = 'sistemas'
  AND fecha_scraping >= '2025-11-01'
  AND fecha_scraping < '2025-12-01';

-- 5. Últimas 5 ofertas de cada carrera
SELECT * FROM ofertas_historico
WHERE carrera = 'sistemas'
LIMIT 5;

SELECT * FROM ofertas_historico
WHERE carrera = 'administracion'
LIMIT 5;


-- ============================================================================
-- QUERIES DE ESTADÍSTICAS (COUNTERS)
-- ============================================================================

-- 6. Ver todas las estadísticas mensuales
SELECT * FROM estadisticas_mensuales;

-- 7. Estadísticas de sistemas en noviembre 2025
SELECT * FROM estadisticas_mensuales
WHERE carrera = 'sistemas'
  AND mes_anio = '2025-11';

-- 8. Total de ofertas por carrera (suma de contadores)
SELECT carrera, SUM(num_ofertas) AS total
FROM estadisticas_mensuales
GROUP BY carrera;


-- ============================================================================
-- QUERIES CON PROYECCIÓN (solo columnas específicas)
-- ============================================================================

-- 9. Solo empresa y título de ofertas recientes
SELECT empresa, titulo, fecha_scraping
FROM ofertas_historico
WHERE carrera = 'sistemas'
LIMIT 20;

-- 10. Solo información de subvención
SELECT empresa, titulo, subvencion_num, vacantes
FROM ofertas_historico
WHERE carrera = 'sistemas'
LIMIT 10;


-- ============================================================================
-- QUERIES CON FILTERING (usar con precaución en producción)
-- ============================================================================

-- 11. Buscar por empresa específica (requiere ALLOW FILTERING)
SELECT * FROM ofertas_historico
WHERE carrera = 'sistemas'
  AND empresa = 'CENCOSUD'
ALLOW FILTERING;

-- 12. Ofertas con subvención alta (requiere ALLOW FILTERING)
SELECT * FROM ofertas_historico
WHERE carrera = 'sistemas'
  AND subvencion_num > 1500
ALLOW FILTERING;

-- NOTA: ALLOW FILTERING hace full scan de la partition.
-- Para queries frecuentes, considerar crear tabla desnormalizada.


-- ============================================================================
-- QUERIES DE AGREGACIÓN
-- ============================================================================

-- 13. Total de ofertas por mes (usando contadores)
SELECT mes_anio, SUM(num_ofertas) AS total_mes
FROM estadisticas_mensuales
GROUP BY mes_anio;

-- 14. Promedio de ofertas por carrera-mes
SELECT carrera, AVG(num_ofertas) AS promedio
FROM estadisticas_mensuales
GROUP BY carrera;


-- ============================================================================
-- QUERIES PARA ANÁLISIS TEMPORAL
-- ============================================================================

-- 15. Últimas 100 ofertas ordenadas por fecha
SELECT fecha_scraping, empresa, titulo
FROM ofertas_historico
WHERE carrera = 'sistemas'
LIMIT 100;

-- 16. Ofertas de la última semana
SELECT * FROM ofertas_historico
WHERE carrera = 'sistemas'
  AND fecha_scraping >= '2025-11-01'
LIMIT 50;


-- ============================================================================
-- QUERIES DE MANTENIMIENTO
-- ============================================================================

-- 17. Ver tamaño de tablas (ejecutar desde nodetool)
-- nodetool tablestats mercado_laboral

-- 18. Ver estadísticas de compactación
-- nodetool compactionstats

-- 19. Flush memtables a SSTables
-- nodetool flush mercado_laboral ofertas_historico

-- 20. Verificar estructura de la tabla
DESCRIBE TABLE ofertas_historico;
DESCRIBE TABLE estadisticas_mensuales;


-- ============================================================================
-- QUERIES PARA DEBUGGING
-- ============================================================================

-- 21. Verificar duplicados de oferta_id
SELECT carrera, fecha_scraping, COUNT(*) AS duplicados
FROM ofertas_historico
GROUP BY carrera, fecha_scraping
ALLOW FILTERING;

-- 22. Ver distribución de ofertas por distrito
SELECT distrito, COUNT(*) AS total
FROM ofertas_historico
WHERE carrera = 'sistemas'
GROUP BY distrito
ALLOW FILTERING;


-- ============================================================================
-- NOTAS IMPORTANTES
-- ============================================================================

-- PERFORMANCE:
-- - Siempre incluir partition key (carrera) en WHERE
-- - LIMIT queries exploratorias para evitar timeouts
-- - ALLOW FILTERING solo para queries ad-hoc, NO en producción
-- - Clustering keys permiten queries de rango sin ALLOW FILTERING

-- BEST PRACTICES:
-- - Usar prepared statements en aplicaciones
-- - Batch inserts para mejor throughput
-- - Monitorear tamaño de partitions (max recomendado: 100MB)
-- - Configurar consistency level apropiado (ONE/QUORUM/ALL)

-- OPTIMIZACIONES:
-- - Para queries frecuentes por empresa, crear tabla desnormalizada
-- - Para agregaciones complejas, usar Spark + Cassandra connector
-- - Considerar materialized views para patrones de lectura específicos
-- - Implementar TTL si el histórico completo no es necesario

-- ============================================================================