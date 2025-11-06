# 📊 Ejemplos de Queries

Guía práctica de queries comunes para DynamoDB y Cassandra.

---

## DynamoDB

### Query 1: Ofertas recientes de una carrera
```python
table.query(
    KeyConditionExpression='carrera = :c AND fecha_scraping > :f',
    ExpressionAttributeValues={
        ':c': 'sistemas',
        ':f': '2025-11-01T00:00:00'
    }
)
```

### Query 2: Buscar por empresa (GSI)
```python
table.query(
    IndexName='GSI_EMPRESA',
    KeyConditionExpression='empresa = :e',
    ExpressionAttributeValues={':e': 'CENCOSUD'}
)
```

### Query 3: Filtrar por subvención mínima
```python
table.query(
    KeyConditionExpression='carrera = :c',
    FilterExpression='subvencion_num >= :min_sal',
    ExpressionAttributeValues={
        ':c': 'sistemas',
        ':min_sal': Decimal('1500')
    }
)
```

---

## Cassandra

### Query 1: Últimas N ofertas
```sql
SELECT * FROM ofertas_historico
WHERE carrera = 'sistemas'
LIMIT 10;
```

### Query 2: Rango de fechas
```sql
SELECT * FROM ofertas_historico
WHERE carrera = 'sistemas'
  AND fecha_scraping >= '2025-11-01'
  AND fecha_scraping < '2025-12-01';
```

### Query 3: Estadísticas mensuales
```sql
SELECT * FROM estadisticas_mensuales
WHERE carrera = 'sistemas'
  AND mes_anio = '2025-11';
```
```

---

## 🎯 RESUMEN FINAL DE ESTRUCTURA
```
ofertas-laborales-aws/
├── README.md                           ✅
├── ARCHITECTURE.md                     ✅
├── SETUP.md                            ✅
├── LICENSE                             ✅
├── .gitignore                          ✅
├── run_pipeline.sh                     ✅
│
├── docs/
│   ├── database-design.md              ✅
│   ├── queries-examples.md             ✅
│   └── cost-analysis.md                (opcional)
│
├── scripts/
│   ├── 01_scraping/
│   │   └── scraper_aws.py              ✅
│   ├── 02_processing/
│   │   └── process_local.py            ✅
│   ├── 03_loading/
│   │   ├── load_dynamodb.py            ✅
│   │   └── load_cassandra.py           ✅
│   └── 04_validation/
│       ├── test_dynamodb.py            ✅
│       └── test_cassandra.py           ✅
│
├── sql/
│   ├── dynamodb/
│   │   ├── create_table.json           ✅
│   │   └── sample_queries.py           ✅
│   └── cassandra/
│       ├── schema.cql                  ✅
│       └── sample_queries.cql          ✅
│
├── config/
│   ├── requirements.txt                ✅
│   └── aws_config.template.json        ✅
│
└── sample_data/                        (opcional)
    ├── ofertas_sample_raw.json
    └── ofertas_sample_processed.csv
```

---

## ✅ CHECKLIST FINAL
```
✅ README.md completo con badges
✅ ARCHITECTURE.md con diagramas
✅ SETUP.md paso a paso
✅ Scripts Python con comentarios profesionales
✅ SQL schemas documentados
✅ Config files con templates
✅ .gitignore configurado
✅ run_pipeline.sh automatizado
✅ Tests de validación
✅ Documentación de queries