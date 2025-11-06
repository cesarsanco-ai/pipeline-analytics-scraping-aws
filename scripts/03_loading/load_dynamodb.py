#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Carga Masiva a DynamoDB
=======================

Inserta ofertas procesadas en DynamoDB usando batch writes para optimizar throughput.

Características:
    - Batch writes (25 items por lote - límite AWS)
    - Conversión automática de tipos (float → Decimal)
    - Manejo de errores con reintentos
    - Validación de datos antes de inserción
    - Métricas de rendimiento

Tabla DynamoDB:
    - Nombre: ofertas_activas
    - PK: carrera (String)
    - SK: fecha_scraping (String)
    - GSI: GSI_EMPRESA (empresa + fecha_scraping)
    - TTL: 60 días

Autor: Cesar Sanchez
Fecha: 2025-11-06
Versión: 2.0

Uso:
    python3 load_dynamodb.py [input_json]
    
    Argumentos opcionales:
        input_json: Path al JSON procesado (default: ~/ofertas_procesadas.json)

Requisitos:
    - AWS credentials configuradas
    - Tabla DynamoDB creada
    - Permisos: dynamodb:BatchWriteItem, dynamodb:PutItem
"""

import json
import boto3
from datetime import datetime, timedelta
from decimal import Decimal
import sys
import os
import time

# ============================================================================
# CONFIGURACIÓN
# ============================================================================

DYNAMODB_TABLE = os.environ.get('DYNAMODB_TABLE', 'ofertas_activas')
AWS_REGION = os.environ.get('AWS_REGION', 'us-east-1')

# TTL: 60 días desde fecha de inserción
TTL_DAYS = 60

# ============================================================================
# FUNCIONES AUXILIARES
# ============================================================================

def convert_floats_to_decimal(obj):
    """
    Convierte recursivamente floats a Decimal para DynamoDB.
    
    DynamoDB no soporta tipo float nativo, requiere Decimal.
    
    Args:
        obj: Objeto Python (dict, list, float, etc.)
        
    Returns:
        Objeto con floats convertidos a Decimal
        
    Ejemplos:
        >>> convert_floats_to_decimal({'price': 1000.5})
        {'price': Decimal('1000.5')}
    """
    if isinstance(obj, float):
        return Decimal(str(obj))
    elif isinstance(obj, dict):
        return {k: convert_floats_to_decimal(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [convert_floats_to_decimal(i) for i in obj]
    return obj


def generar_ttl(dias: int = TTL_DAYS) -> int:
    """
    Genera timestamp Unix para TTL de DynamoDB.
    
    Args:
        dias: Días desde ahora para expiración
        
    Returns:
        Unix timestamp (epoch seconds)
        
    Nota:
        DynamoDB elimina automáticamente items cuando current_time > ttl
    """
    expiration_date = datetime.now() + timedelta(days=dias)
    return int(expiration_date.timestamp())


def validar_item(item: dict) -> bool:
    """
    Valida que un item tenga los campos requeridos.
    
    Args:
        item: Diccionario con datos de oferta
        
    Returns:
        True si válido, False en caso contrario
        
    Validaciones:
        - Debe tener partition key (carrera)
        - Debe tener sort key (fecha_scraping)
        - Campos no deben estar vacíos
    """
    required_fields = ['carrera', 'fecha_scraping', 'oferta_id']
    
    for field in required_fields:
        if field not in item or not item[field]:
            print(f"⚠️  Item inválido: falta campo '{field}'")
            return False
    
    return True


# ============================================================================
# CARGA PRINCIPAL
# ============================================================================

def cargar_a_dynamodb(ofertas: list, tabla_nombre: str = DYNAMODB_TABLE):
    """
    Ejecuta carga masiva a DynamoDB con batch writes.
    
    Args:
        ofertas: Lista de diccionarios con ofertas procesadas
        tabla_nombre: Nombre de la tabla DynamoDB
        
    Returns:
        Número de items insertados exitosamente
        
    Proceso:
        1. Conectar a DynamoDB
        2. Preparar items (conversión de tipos, TTL)
        3. Insertar en lotes de 25 (límite AWS)
        4. Validar inserción
        
    Manejo de errores:
        - UnprocessedItems: Reintenta automáticamente
        - ValidationException: Registra error y continúa
        - ProvisionedThroughputExceededException: Espera y reintenta
    """
    print("=" * 80)
    print("CARGA MASIVA A DYNAMODB")
    print("=" * 80)
    
    # Conectar a DynamoDB
    print(f"\n[1/4] Conectando a DynamoDB...")
    dynamodb = boto3.resource('dynamodb', region_name=AWS_REGION)
    table = dynamodb.Table(tabla_nombre)
    print(f"✅ Conectado a tabla: {tabla_nombre}")
    
    # Contador de éxitos
    items_insertados = 0
    items_fallidos = 0
    
    # Batch write
    print(f"\n[2/4] Insertando {len(ofertas)} registros...")
    print("   (Batch size: 25 items por lote)")
    
    with table.batch_writer() as batch:
        for i, oferta in enumerate(ofertas, 1):
            try:
                # Preparar item para DynamoDB
                item = convert_floats_to_decimal({
                    'carrera': oferta['carrera'],
                    'fecha_scraping': oferta['fecha_scraping'],
                    'oferta_id': oferta['oferta_id'],
                    'empresa': oferta['empresa'],
                    'titulo': oferta['titulo'],
                    'distrito': oferta['distrito'],
                    'subvencion_num': oferta['subvencion_num'],
                    'vacantes': int(oferta['vacantes']),
                    'url': oferta['url'],
                    'requisitos': oferta['requisitos'][:1000],  # Límite DynamoDB
                    'actividades': oferta['actividades'][:1000],
                    'mes_anio': oferta['mes_anio'],
                    'modalidad': oferta['modalidad'],
                    'timestamp_insert': datetime.now().isoformat(),
                    'ttl': generar_ttl(TTL_DAYS)
                })
                
                # Validar antes de insertar
                if not validar_item(item):
                    items_fallidos += 1
                    continue
                
                # Insertar
                batch.put_item(Item=item)
                items_insertados += 1
                
                # Progress indicator
                if i % 10 == 0:
                    print(f"   Progreso: {i}/{len(ofertas)} registros ({items_insertados} exitosos, {items_fallidos} fallidos)")
                    
            except Exception as e:
                print(f"   ⚠️  Error en item {i}: {str(e)}")
                items_fallidos += 1
    
    print(f"\n✅ Inserción completada:")
    print(f"   - Exitosos: {items_insertados}")
    print(f"   - Fallidos: {items_fallidos}")
    
    # Verificación
    print(f"\n[3/4] Verificando inserción...")
    
    # Count total
    response = table.scan(Select='COUNT')
    total_count = response['Count']
    print(f"✅ Total registros en tabla: {total_count}")
    
    # Count por carrera
    print(f"\n[4/4] Conteo por carrera:")
    for carrera in ['sistemas', 'administracion', 'psicologia']:
        try:
            response = table.query(
                KeyConditionExpression='carrera = :carrera',
                ExpressionAttributeValues={':carrera': carrera},
                Select='COUNT'
            )
            count = response['Count']
            print(f"   - {carrera}: {count} ofertas")
        except Exception as e:
            print(f"   - {carrera}: Error - {str(e)}")
    
    return items_insertados


# ============================================================================
# ESTADÍSTICAS Y MÉTRICAS
# ============================================================================

def generar_estadisticas(tabla_nombre: str = DYNAMODB_TABLE):
    """
    Genera estadísticas descriptivas de los datos cargados.
    
    Args:
        tabla_nombre: Nombre de la tabla DynamoDB
        
    Métricas generadas:
        - Total de ofertas
        - Ofertas por carrera
        - Top 5 empresas
        - Rango de subvenciones
        - Distribución temporal
    """
    print("\n" + "=" * 80)
    print("ESTADÍSTICAS DE DATOS CARGADOS")
    print("=" * 80)
    
    dynamodb = boto3.resource('dynamodb', region_name=AWS_REGION)
    table = dynamodb.Table(tabla_nombre)
    
    # Scan completo (solo para datasets pequeños)
    response = table.scan()
    items = response['Items']
    
    # Métricas básicas
    print(f"\nTotal de ofertas: {len(items)}")
    
    # Por carrera
    carreras = {}
    for item in items:
        carrera = item.get('carrera', 'unknown')
        carreras[carrera] = carreras.get(carrera, 0) + 1
    
    print("\nOfertas por carrera:")
    for carrera, count in sorted(carreras.items()):
        print(f"  - {carrera}: {count}")
    
    # Top empresas
    empresas = {}
    for item in items:
        empresa = item.get('empresa', 'unknown')
        empresas[empresa] = empresas.get(empresa, 0) + 1
    
    print("\nTop 5 empresas:")
    top_empresas = sorted(empresas.items(), key=lambda x: x[1], reverse=True)[:5]
    for empresa, count in top_empresas:
        print(f"  - {empresa}: {count} ofertas")
    
    # Rango de subvenciones
    subvenciones = [float(item.get('subvencion_num', 0)) for item in items if 'subvencion_num' in item]
    if subvenciones:
        print(f"\nSubvenciones:")
        print(f"  - Mínima: S/. {min(subvenciones):.2f}")
        print(f"  - Máxima: S/. {max(subvenciones):.2f}")
        print(f"  - Promedio: S/. {sum(subvenciones)/len(subvenciones):.2f}")


# ============================================================================
# MAIN
# ============================================================================

def main():
    """
    Función principal que orquesta la carga a DynamoDB.
    
    Flujo:
        1. Leer ofertas desde JSON procesado
        2. Validar conexión a DynamoDB
        3. Ejecutar carga masiva
        4. Generar estadísticas
        5. Reportar resultados
    """
    # Determinar archivo de entrada
    if len(sys.argv) > 1:
        input_file = sys.argv[1]
    else:
        input_file = os.path.expanduser('~/ofertas_procesadas.json')
    
    # Validar archivo
    if not os.path.exists(input_file):
        print(f"❌ Archivo no encontrado: {input_file}")
        print(f"   Uso: python3 {sys.argv[0]} [input_json]")
        sys.exit(1)
    
    try:
        # Leer ofertas
        print(f"[LEYENDO] {input_file}")
        with open(input_file, 'r', encoding='utf-8') as f:
            ofertas = json.load(f)
        
        print(f"✅ {len(ofertas)} ofertas cargadas desde archivo")
        
        # Cargar a DynamoDB
        items_insertados = cargar_a_dynamodb(ofertas)
        
        # Generar estadísticas
        if items_insertados > 0:
            generar_estadisticas()
        
        # Resultado final
        print("\n" + "=" * 80)
        print("✅ CARGA A DYNAMODB COMPLETADA")
        print("=" * 80)
        print(f"\nResumen:")
        print(f"  - Items insertados: {items_insertados}/{len(ofertas)}")
        print(f"  - Tabla: {DYNAMODB_TABLE}")
        print(f"  - Región: {AWS_REGION}")
        print(f"  - TTL configurado: {TTL_DAYS} días")
        
        return 0
        
    except Exception as e:
        print(f"\n❌ Error durante la carga: {str(e)}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())