# 🗄️ Diseño de Bases de Datos

Documentación completa de los modelos de datos utilizados en el proyecto.

---

## 📊 Modelo Conceptual
```
┌─────────────┐
│   OFERTA    │
├─────────────┤
│ ID          │ (PK)
│ Empresa     │
│ Título      │
│ Carrera     │
│ Ubicación   │
│ Distrito    │
│ Subvención  │
│ Vacantes    │
│ Fecha       │
│ URL         │
└─────────────┘
```

**Entidad**: Oferta Laboral  
**Atributos**:
- ID: Identificador único (MD5 de URL + timestamp)
- Empresa: Nombre de la empresa contratante
- Título: Descripción del puesto
- Carrera: Ingeniería Sistemas | Administración
- Ubicación: Ciudad (siempre "Lima" en este caso)
- Distrito: Sub-localización específica
- Subvención: Monto mensual en soles (S/.)
- Vacantes: Número de plazas disponibles
- Fecha: Timestamp del scraping
- URL: Link a la oferta original

---

## 🔷 Modelo Lógico

### DynamoDB: Diseño NoSQL para Consultas Rápidas

**Decisión de diseño**: Modelo desnormalizado para optimizar queries por carrera.
```
TABLA: ofertas_activas

Partition Key: carrera (String)
Sort Key: fecha_scraping (String, ISO 8601)

Justificación:
- PK por carrera → Permite queries rápidas por carrera
- SK por fecha → Ordenamiento natural más reciente primero
- GSI por empresa → Queries alternativas por empleador
```

**Patrón de acceso**:
1. Query: Obtener todas las ofertas de una carrera
2. Query: Obtener ofertas de una carrera en rango de fechas
3. Query: Obtener ofertas de una empresa específica (GSI)
4. Scan: Obtener todas las ofertas (uso limitado)

**Global Secondary Index (GSI)**:
```
GSI: GSI_EMPRESA
PK: empresa (String)
SK: fecha_scraping (String)

Permite: Buscar ofertas por empresa sin scan
```

---

### Cassandra: Diseño para Series Temporales

**Decisión de diseño**: Optimizado para queries de histórico cronológico.
```
TABLA: ofertas_historico

PRIMARY KEY: ((carrera), fecha_scraping DESC, oferta_id)

Componentes:
- Partition Key: carrera
  → Distribuye datos por carrera (balanceo de carga)
  
- Clustering Key 1: fecha_scraping (DESC)
  → Ordena por fecha más reciente primero
  
- Clustering Key 2: oferta_id
  → Garantiza unicidad cuando hay múltiples ofertas al mismo timestamp

Tipo de partition: Wide row
Uso: Time-series queries eficientes
```

**Patrón de acceso**:
1. Query: Últimas N ofertas de una carrera
2. Query: Ofertas de una carrera en rango de fechas
3. Query: Serie temporal completa por carrera
```
TABLA: estadisticas_mensuales

PRIMARY KEY: ((carrera, mes_anio))

Counter type: num_ofertas

Uso: Agregaciones pre-calculadas
Ventaja: Incrementos atómicos sin race conditions
```

---

## 🔧 Modelo Físico

### DynamoDB: ofertas_activas
```json
{
  "TableName": "ofertas_activas",
  "KeySchema": [
    {
      "AttributeName": "carrera",
      "KeyType": "HASH"
    },
    {
      "AttributeName": "fecha_scraping",
      "KeyType": "RANGE"
    }
  ],
  "AttributeDefinitions": [
    {
      "AttributeName": "carrera",
      "AttributeType": "S"
    },
    {
      "AttributeName": "fecha_scraping",
      "AttributeType": "S"
    },
    {
      "AttributeName": "empresa",
      "AttributeType": "S"
    }
  ],
  "GlobalSecondaryIndexes": [
    {
      "IndexName": "GSI_EMPRESA",
      "KeySchema": [
        {
          "AttributeName": "empresa",
          "KeyType": "HASH"
        },
        {
          "AttributeName": "fecha_scraping",
          "KeyType": "RANGE"
        }
      ],
      "Projection": {
        "ProjectionType": "ALL"
      }
    }
  ],
  "BillingMode": "PAY_PER_REQUEST",
  "TimeToLiveSpecification": {
    "Enabled": true,
    "AttributeName": "ttl"
  }
}
```

**Ejemplo de Item**:
```json
{
  "carrera": "sistemas",
  "fecha_scraping": "2025-11-06T04:10:52",
  "oferta_id": "a3f8e9d2c1b4a5f6",
  "empresa": "CENCOSUD",
  "titulo": "Practicante de People Analytics",
  "distrito": "san_borja",
  "subvencion_num": 1000,
  "vacantes": 1,
  "url": "https://...",
  "requisitos": "Excel avanzado, Power BI...",
  "actividades": "Análisis de datos...",
  "mes_anio": "2025-11",
  "modalidad": "Pre-Profesional",
  "timestamp_insert": "2025-11-06T07:25:30",
  "ttl": 1741824330
}
```

**Tamaños**:
- Item size: ~1.5 KB promedio
- 68 items = ~100 KB total
- Throughput: On-demand (auto-scaling)

---

### Cassandra: Schema Completo
```sql
-- Keyspace
CREATE KEYSPACE IF NOT EXISTS mercado_laboral
WITH replication = {
  'class': 'SimpleStrategy',
  'replication_factor': 1
};

-- Tabla principal
CREATE TABLE IF NOT EXISTS mercado_laboral.ofertas_historico (
    carrera TEXT,
    fecha_scraping TIMESTAMP,
    oferta_id UUID,
    empresa TEXT,
    titulo TEXT,
    distrito TEXT,
    subvencion_num DECIMAL,
    vacantes INT,
    url TEXT,
    PRIMARY KEY ((carrera), fecha_scraping, oferta_id)
) WITH CLUSTERING ORDER BY (fecha_scraping DESC, oferta_id ASC)
  AND comment = 'Histórico completo de ofertas laborales'
  AND compaction = {
    'class': 'TimeWindowCompactionStrategy',
    'compaction_window_size': 7,
    'compaction_window_unit': 'DAYS'
  };

-- Tabla de contadores
CREATE TABLE IF NOT EXISTS mercado_laboral.estadisticas_mensuales (
    carrera TEXT,
    mes_anio TEXT,
    num_ofertas COUNTER,
    PRIMARY KEY ((carrera, mes_anio))
) WITH comment = 'Agregaciones mensuales por carrera';
```

**Ejemplo de Row**:
```
carrera     | fecha_scraping              | oferta_id                            | empresa   | titulo                    | distrito   | subvencion_num | vacantes
------------+-----------------------------+--------------------------------------+-----------+---------------------------+------------+----------------+----------
sistemas    | 2025-11-06 04:10:52.000000  | a3f8e9d2-c1b4-a5f6-8e7d-9c0b1a2e3f4 | CENCOSUD  | Practicante Analytics     | san_borja  | 1000           | 1
```

**Configuración de compactación**:
- Estrategia: TimeWindowCompactionStrategy (TWCS)
- Ventana: 7 días
- Razón: Datos time-series se escriben cronológicamente
- Beneficio: Compactación eficiente sin reescrituras masivas

---

## 📈 Comparativa de Modelos

| Aspecto | DynamoDB | Cassandra |
|---------|----------|-----------|
| **Tipo** | Document store | Wide-column store |
| **Consistencia** | Eventual (default) | Tunable (ONE, QUORUM, ALL) |
| **Particionamiento** | Hash-based (automático) | Consistent hashing (manual) |
| **Indexación** | PK + GSI | PK + índices secundarios |
| **Escalabilidad** | Auto-scaling | Manual (agregar nodos) |
| **Costo** | On-demand ($0.25/GB-mes) | Infraestructura propia |
| **Latencia** | <10ms (single-digit) | ~5ms (local) |
| **Backup** | Point-in-time recovery | Snapshots manuales |

---

## 🎯 Casos de Uso

### DynamoDB: Mejor para

✅ API de consultas en tiempo real  
✅ Aplicaciones web/móviles  
✅ Queries por carrera o empresa  
✅ Auto-scaling sin intervención  

**Query ejemplo**:
```python
table.query(
    KeyConditionExpression='carrera = :c AND fecha_scraping > :f',
    ExpressionAttributeValues={
        ':c': 'sistemas',
        ':f': '2025-11-01'
    }
)
```

### Cassandra: Mejor para

✅ Análisis de series temporales  
✅ Queries de rangos de fechas amplios  
✅ Agregaciones con contadores  
✅ Alto volumen de escrituras  

**Query ejemplo**:
```sql
SELECT * FROM ofertas_historico
WHERE carrera = 'sistemas'
  AND fecha_scraping >= '2025-11-01'
  AND fecha_scraping < '2025-12-01'
LIMIT 100;
```

---

## 💡 Optimizaciones Implementadas

### DynamoDB
1. **TTL habilitado**: Elimina registros automáticamente después de 60 días
2. **On-demand billing**: No paga por capacidad reservada sin usar
3. **GSI proyectado**: Copia todos los atributos para evitar queries adicionales

### Cassandra
4. **TWCS compaction**: Optimizado para datos time-series
5. **Partition size**: ~1000 registros por partition (carrera) - óptimo
6. **Counter tables**: Tabla separada para agregaciones atómicas

---

## 📚 Referencias

- [DynamoDB Best Practices](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/best-practices.html)
- [Cassandra Data Modeling](https://cassandra.apache.org/doc/latest/cassandra/data_modeling/)
- [NoSQL Design Patterns](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-general-nosql-design.html)