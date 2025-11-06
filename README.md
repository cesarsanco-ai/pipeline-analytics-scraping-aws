# 🎯 Pipeline de Análisis de Ofertas Laborales en AWS

Sistema automatizado de web scraping, procesamiento ETL y almacenamiento distribuido de ofertas laborales para prácticas pre-profesionales en Perú, utilizando arquitectura multi-database NoSQL en AWS.

---

## 📊 Métricas del Proyecto

| Métrica | Valor |
|---------|-------|
| Ofertas procesadas | 68 |
| Empresas únicas | 20 |
| Carreras analizadas | 2 (Sistemas, Administración) |
| Costo AWS | $0.41 USD |
| Tiempo de ejecución | ~5 minutos |

---

## 🏗️ Arquitectura
```
Web → Scraper → S3 Raw → ETL → S3 Processed
                              ↓
                    ┌─────────┼─────────┐
                    ↓         ↓         ↓
                DynamoDB  Cassandra  Power BI
                (NoSQL)   (Series)   (CSV)
```

**Stack tecnológico**:
- **Compute**: EC2 t3.medium (Ubuntu 22.04)
- **Storage**: S3 (data lake)
- **Databases**: DynamoDB + Cassandra 4.0
- **Processing**: Python 3.10 (Pandas, BeautifulSoup, Boto3)
- **Visualization**: Power BI (CSV público)

---

## 🚀 Quick Start

### Prerrequisitos
```bash
# AWS CLI configurado
aws configure

# Python 3.10+
python3 --version

# Docker (para Cassandra)
docker --version
```

### Instalación
```bash
# 1. Clonar repositorio
git clone https://github.com/cesarsanco-ai/pipeline-analytics-scraping-aws.git
cd scraping-deploy-aws

# 2. Instalar dependencias
pip3 install -r config/requirements.txt

# 3. Configurar AWS
cp config/aws_config.template.json config/aws_config.json
# Editar con tus credenciales

# 4. Ejecutar pipeline completo
./run_pipeline.sh
```

---

## 📁 Estructura del Proyecto
```
scripts/
├── 01_scraping/scraper_aws.py      # Web scraping
├── 02_processing/process_local.py  # ETL
├── 03_loading/                     # Carga a DBs
└── 04_validation/                  # Tests

sql/
├── dynamodb/create_table.json      # Schema DynamoDB
└── cassandra/schema.cql            # Schema Cassandra

docs/
├── ARCHITECTURE.md                 # Arquitectura detallada
├── database-design.md              # Modelos de datos
└── SETUP.md                        # Guía paso a paso
```

---

## 🔧 Uso

### 1. Scraping
```bash
python3 scripts/01_scraping/scraper_aws.py
# Output: ofertas_YYYYMMDD_HHMMSS.json en S3
```

### 2. Procesamiento
```bash
python3 scripts/02_processing/process_local.py
# Output: ofertas_procesadas.json en S3
```

### 3. Carga a bases de datos
```bash
# DynamoDB
python3 scripts/03_loading/load_dynamodb.py

# Cassandra
python3 scripts/03_loading/load_cassandra.py
```

### 4. Validación
```bash
python3 scripts/04_validation/test_dynamodb.py
python3 scripts/04_validation/test_cassandra.py
```

---

## 📊 Power BI

**URL pública del CSV**:
```
https://practicas-scraping-2025.s3.us-east-1.amazonaws.com/data/ofertas_latest.csv
```

**Pasos en Power BI Desktop**:
1. Obtener datos → Web
2. Pegar URL pública
3. Autenticación: Anónima
4. Transformar datos según necesidad

---

## 🗄️ Modelos de Datos

### DynamoDB: `ofertas_activas`
```
PK: carrera (String)          # "sistemas" | "administracion"
SK: fecha_scraping (String)   # "2025-11-06T04:10:50"

Atributos:
├─ oferta_id (String)
├─ empresa (String)
├─ titulo (String)
├─ distrito (String)
├─ subvencion_num (Number)
├─ vacantes (Number)
└─ url (String)

GSI: GSI_EMPRESA
├─ PK: empresa
└─ SK: fecha_scraping
```

### Cassandra: `ofertas_historico`
```sql
PRIMARY KEY ((carrera), fecha_scraping DESC, oferta_id)

Columnas:
├─ carrera (text)
├─ fecha_scraping (timestamp)
├─ oferta_id (uuid)
├─ empresa (text)
├─ titulo (text)
├─ distrito (text)
├─ subvencion_num (decimal)
├─ vacantes (int)
└─ url (text)
```

### Cassandra: `estadisticas_mensuales`
```sql
PRIMARY KEY ((carrera, mes_anio))

Columnas:
├─ carrera (text)
├─ mes_anio (text)          # "2025-11"
└─ num_ofertas (counter)
```

---

## 💰 Costos AWS

| Servicio | Uso | Costo |
|----------|-----|-------|
| EC2 t3.medium | 7 horas | $0.29 |
| S3 | 70 KB + 50 requests | $0.01 |
| DynamoDB | 68 items (on-demand) | $0.01 |
| EMR | No usado | $0.00 |
| **Total** | | **$0.31** |

**Cassandra**: Sin costo (Docker en EC2)

---

## 📖 Documentación Extendida

- [Arquitectura Detallada](docs/ARCHITECTURE.md)
- [Diseño de Bases de Datos](docs/database-design.md)
- [Guía de Setup](SETUP.md)
- [Ejemplos de Queries](docs/queries-examples.md)
- [Análisis de Costos](docs/cost-analysis.md)

---
