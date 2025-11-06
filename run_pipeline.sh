#!/bin/bash
# ============================================================================
# Pipeline Automatizado - Ofertas Laborales AWS
# ============================================================================
# Ejecuta el pipeline completo end-to-end
# 
# Uso:
#   ./run_pipeline.sh              # Pipeline completo
#   ./run_pipeline.sh --scrape     # Solo scraping
#   ./run_pipeline.sh --process    # Solo procesamiento
#   ./run_pipeline.sh --load       # Solo carga a DBs
#   ./run_pipeline.sh --test       # Solo tests
#
# Autor: Cesar Sanchez
# Fecha: 2025-11-06
# ============================================================================

set -e  # Exit on error

# Colors para output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Funciones de logging
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Banner
echo "============================================================================"
echo "  PIPELINE OFERTAS LABORALES AWS"
echo "============================================================================"
echo ""

# Verificar Python
if ! command -v python3 &> /dev/null; then
    log_error "Python3 no encontrado. Por favor instalar Python 3.10+"
    exit 1
fi

# Verificar dependencias
log_info "Verificando dependencias..."
python3 -c "import boto3, pandas, requests, cassandra" 2>/dev/null || {
    log_warn "Faltan dependencias. Instalando..."
    pip3 install -r config/requirements.txt --quiet
}

# Verificar AWS CLI
if ! command -v aws &> /dev/null; then
    log_error "AWS CLI no encontrado. Por favor instalar AWS CLI v2"
    exit 1
fi

# Verificar credenciales AWS
aws sts get-caller-identity &> /dev/null || {
    log_error "AWS credentials no configuradas. Ejecutar: aws configure"
    exit 1
}

log_info "✓ Todas las dependencias OK"
echo ""

# Determinar qué ejecutar
RUN_SCRAPING=true
RUN_PROCESSING=true
RUN_LOADING=true
RUN_TESTS=true

if [ "$1" == "--scrape" ]; then
    RUN_PROCESSING=false
    RUN_LOADING=false
    RUN_TESTS=false
elif [ "$1" == "--process" ]; then
    RUN_SCRAPING=false
    RUN_LOADING=false
    RUN_TESTS=false
elif [ "$1" == "--load" ]; then
    RUN_SCRAPING=false
    RUN_PROCESSING=false
    RUN_TESTS=false
elif [ "$1" == "--test" ]; then
    RUN_SCRAPING=false
    RUN_PROCESSING=false
    RUN_LOADING=false
fi

# ============================================================================
# ETAPA 1: SCRAPING
# ============================================================================
if [ "$RUN_SCRAPING" = true ]; then
    log_info "ETAPA 1: Scraping de ofertas"
    echo "----------------------------------------"
    
    python3 scripts/01_scraping/scraper_aws.py
    
    if [ $? -eq 0 ]; then
        log_info "✓ Scraping completado"
    else
        log_error "✗ Scraping falló"
        exit 1
    fi
    echo ""
fi

# ============================================================================
# ETAPA 2: PROCESAMIENTO
# ============================================================================
if [ "$RUN_PROCESSING" = true ]; then
    log_info "ETAPA 2: Procesamiento de datos"
    echo "----------------------------------------"
    
    python3 scripts/02_processing/process_local.py
    
    if [ $? -eq 0 ]; then
        log_info "✓ Procesamiento completado"
    else
        log_error "✗ Procesamiento falló"
        exit 1
    fi
    echo ""
fi

# ============================================================================
# ETAPA 3: CARGA A BASES DE DATOS
# ============================================================================
if [ "$RUN_LOADING" = true ]; then
    log_info "ETAPA 3: Carga a bases de datos"
    echo "----------------------------------------"
    
    # DynamoDB
    log_info "  3.1. Cargando a DynamoDB..."
    python3 scripts/03_loading/load_dynamodb.py
    
    if [ $? -eq 0 ]; then
        log_info "  ✓ DynamoDB cargado"
    else
        log_error "  ✗ Carga a DynamoDB falló"
        exit 1
    fi
    
    # Cassandra
    log_info "  3.2. Cargando a Cassandra..."
    python3 scripts/03_loading/load_cassandra.py
    
    if [ $? -eq 0 ]; then
        log_info "  ✓ Cassandra cargado"
    else
        log_error "  ✗ Carga a Cassandra falló"
        exit 1
    fi
    echo ""
fi

# ============================================================================
# ETAPA 4: VALIDACIÓN
# ============================================================================
if [ "$RUN_TESTS" = true ]; then
    log_info "ETAPA 4: Validación"
    echo "----------------------------------------"
    
    # Tests DynamoDB
    log_info "  4.1. Tests DynamoDB..."
    python3 scripts/04_validation/test_dynamodb.py
    DYNAMODB_RESULT=$?
    
    # Tests Cassandra
    log_info "  4.2. Tests Cassandra..."
    python3 scripts/04_validation/test_cassandra.py
    CASSANDRA_RESULT=$?
    
    if [ $DYNAMODB_RESULT -eq 0 ] && [ $CASSANDRA_RESULT -eq 0 ]; then
        log_info "  ✓ Todos los tests pasaron"
    else
        log_warn "  ⚠ Algunos tests fallaron (revisar logs)"
    fi
    echo ""
fi

# ============================================================================
# RESUMEN FINAL
# ============================================================================
echo "============================================================================"
echo "  PIPELINE COMPLETADO"
echo "============================================================================"
log_info "Resumen de ejecución:"

if [ "$RUN_SCRAPING" = true ]; then
    echo "  ✓ Scraping ejecutado"
fi

if [ "$RUN_PROCESSING" = true ]; then
    echo "  ✓ Procesamiento ejecutado"
fi

if [ "$RUN_LOADING" = true ]; then
    echo "  ✓ Carga a DBs ejecutada"
fi

if [ "$RUN_TESTS" = true ]; then
    echo "  ✓ Tests ejecutados"
fi

echo ""
log_info "Archivos generados:"
echo "  - CSV local: ~/ofertas_procesadas.csv"
echo "  - JSON local: ~/ofertas_procesadas.json"
echo "  - S3 raw: s3://\$BUCKET/raw/"
echo "  - S3 processed: s3://\$BUCKET/processed/"
echo ""

log_info "Bases de datos actualizadas:"
echo "  - DynamoDB: ofertas_activas"
echo "  - Cassandra: mercado_laboral.ofertas_historico"
echo ""

log_info "🎉 Pipeline completado exitosamente"
echo ""