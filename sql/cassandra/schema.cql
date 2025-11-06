-- ============================================================================
-- Schema Cassandra - Mercado Laboral
-- ============================================================================
-- 
-- Descripción: Schema completo para almacenamiento de ofertas laborales
-- Autor: Cesar Sanchez
-- Fecha: 2025-11-06
-- Versión: 2.0
--
-- Uso:
--   docker exec -i cassandra-ofertas cqlsh < schema.cql
--
-- ============================================================================

-- Crear keyspace si no existe
CREATE KEYSPACE IF NOT EXISTS mercado_laboral
WITH replication = {
  'class': 'SimpleStrategy',
  'replication_factor': 1
}
AND durable_writes = true;

-- Usar keyspace
USE mercado_laboral;

-- ============================================================================
-- TABLA 1: ofertas_historico
-- ============================================================================
-- Propósito: Almacenar histórico completo de ofertas scrapeadas
-- Modelo: Serie temporal (time-series)
-- Partition Key: carrera (distribuye carga entre nodos)
-- Clustering Keys: fecha_scraping DESC (más recientes primero), oferta_id
-- ============================================================================

CREATE TABLE IF NOT EXISTS ofertas_historico (
    -- Partition Key
    carrera TEXT,
    
    -- Clustering Keys (ordenamiento)
    fecha_scraping TIMESTAMP,
    oferta_id UUID,
    
    -- Atributos
    empresa TEXT,
    titulo TEXT,
    distrito TEXT,
    subvencion_num DECIMAL,
    vacantes INT,
    url TEXT,
    
    -- Primary Key
    PRIMARY KEY ((carrera), fecha_scraping, oferta_id)
    
) WITH CLUSTERING ORDER BY (fecha_scraping DESC, oferta_id ASC)
  AND comment = 'Histórico completo de ofertas laborales ordenado por fecha'
  AND compaction = {
    'class': 'TimeWindowCompactionStrategy',
    'compaction_window_size': 7,
    'compaction_window_unit': 'DAYS'
  }
  AND gc_grace_seconds = 864000  -- 10 días
  AND default_time_to_live = 0;  -- Sin TTL (mantener histórico completo)

-- Índice secundario para búsquedas por empresa (opcional)
-- Nota: En producción evaluar si se necesita o usar tabla desnormalizada
-- CREATE INDEX IF NOT EXISTS idx_empresa ON ofertas_historico (empresa);


-- ============================================================================
-- TABLA 2: estadisticas_mensuales
-- ============================================================================
-- Propósito: Agregaciones pre-calculadas por carrera y mes
-- Modelo: Counter table (incrementos atómicos)
-- Partition Key: (carrera, mes_anio) - compuesta para distribuir bien
-- ============================================================================

CREATE TABLE IF NOT EXISTS estadisticas_mensuales (
    -- Partition Key compuesta
    carrera TEXT,
    mes_anio TEXT,  -- Formato: "YYYY-MM" (ej: "2025-11")
    
    -- Counter
    num_ofertas COUNTER,
    
    -- Primary Key
    PRIMARY KEY ((carrera, mes_anio))
    
) WITH comment = 'Contadores de ofertas por carrera y mes'
  AND compaction = {
    'class': 'SizeTieredCompactionStrategy',
    'min_threshold': 4,
    'max_threshold': 32
  }
  AND default_time_to_live = 0;  -- Sin TTL (mantener histórico)


-- ============================================================================
-- TABLA 3: ofertas_por_empresa (OPCIONAL - para uso futuro)
-- ============================================================================
-- Propósito: Vista desnormalizada para queries rápidas por empresa
-- Modelo: Datos duplicados optimizados para patrón de acceso específico
-- ============================================================================

/*
CREATE TABLE IF NOT EXISTS ofertas_por_empresa (
    -- Partition Key
    empresa TEXT,
    
    -- Clustering Keys
    fecha_scraping TIMESTAMP,
    oferta_id UUID,
    
    -- Atributos
    carrera TEXT,
    titulo TEXT,
    distrito TEXT,
    subvencion_num DECIMAL,
    vacantes INT,
    url TEXT,
    
    PRIMARY KEY ((empresa), fecha_scraping, oferta_id)
    
) WITH CLUSTERING ORDER BY (fecha_scraping DESC, oferta_id ASC)
  AND comment = 'Vista desnormalizada para queries por empresa';
*/


-- ============================================================================
-- VERIFICACIÓN
-- ============================================================================

-- Listar tablas creadas
DESCRIBE TABLES;

-- Ver estructura de ofertas_historico
DESCRIBE TABLE ofertas_historico;

-- Ver estructura de estadisticas_mensuales
DESCRIBE TABLE estadisticas_mensuales;


-- ============================================================================
-- NOTAS DE DISEÑO
-- ============================================================================

-- OFERTAS_HISTORICO:
-- - Clustering Order DESC: Queries típicas piden "últimas N ofertas"
-- - TimeWindowCompactionStrategy: Óptimo para time-series
-- - Sin TTL: Mantener histórico completo para análisis
-- - Partition size: ~1000 registros/carrera (óptimo, <100MB)

-- ESTADISTICAS_MENSUALES:
-- - Counter type: Incrementos atómicos thread-safe
-- - Partition key compuesta: Evita hot partitions
-- - Read-modify-write atómico sin race conditions
-- - Ideal para dashboards de métricas agregadas

-- PERFORMANCE TIPS:
-- 1. Siempre incluir partition key en WHERE clause
-- 2. Usar LIMIT en queries exploratorias
-- 3. Evitar ALLOW FILTERING en producción
-- 4. Monitorear tamaño de partitions (idealmente <100MB)
-- 5. Considerar TTL para datos muy antiguos si storage es limitado

-- ============================================================================
-- FIN DEL SCHEMA
-- ============================================================================