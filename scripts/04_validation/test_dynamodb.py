#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests de Validación - DynamoDB
===============================

Suite de pruebas para validar la correcta carga y funcionamiento de DynamoDB.

Tests incluidos:
    1. Conexión a tabla
    2. Query por partition key (carrera)
    3. Query con sort key range (fecha)
    4. Query usando GSI (empresa)
    5. Scan con count
    6. Validación de tipos de datos
    7. Verificación de TTL

Autor: Cesar Sanchez
Fecha: 2025-11-06
Versión: 2.0

Uso:
    python3 test_dynamodb.py
    
Output:
    - Resultados de cada test
    - Ejemplos de datos
    - Métricas de performance
"""

import boto3
from datetime import datetime
from decimal import Decimal
import sys
import os

# ============================================================================
# CONFIGURACIÓN
# ============================================================================

DYNAMODB_TABLE = os.environ.get('DYNAMODB_TABLE', 'ofertas_activas')
AWS_REGION = os.environ.get('AWS_REGION', 'us-east-1')

# ============================================================================
# TESTS
# ============================================================================

def test_conexion(table) -> bool:
    """Test 1: Verificar conexión a tabla"""
    print("\n[TEST 1] Conexión a tabla DynamoDB")
    try:
        # Describe table
        response = table.meta.client.describe_table(TableName=DYNAMODB_TABLE)
        status = response['Table']['TableStatus']
        item_count = response['Table']['ItemCount']
        
        print(f"   ✅ Tabla: {DYNAMODB_TABLE}")
        print(f"   ✅ Status: {status}")
        print(f"   ✅ Items (aprox): {item_count}")
        
        return status == 'ACTIVE'
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        return False


def test_query_por_carrera(table) -> bool:
    """Test 2: Query por partition key"""
    print("\n[TEST 2] Query: Ofertas de sistemas (limit 5)")
    try:
        response = table.query(
            KeyConditionExpression='carrera = :carrera',
            ExpressionAttributeValues={':carrera': 'sistemas'},
            Limit=5,
            ScanIndexForward=False  # Más recientes primero
        )
        
        items = response['Items']
        print(f"   ✅ Items encontrados: {len(items)}")
        
        if items:
            print(f"\n   Ejemplos:")
            for item in items[:3]:
                empresa = item.get('empresa', 'N/A')
                titulo = item.get('titulo', 'N/A')[:50]
                subvencion = item.get('subvencion_num', 0)
                print(f"   - {empresa}: {titulo}... (S/. {subvencion})")
        
        return len(items) > 0
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        return False


def test_query_con_rango_fecha(table) -> bool:
    """Test 3: Query con sort key range"""
    print("\n[TEST 3] Query: Ofertas de sistemas desde 2025-11-01")
    try:
        response = table.query(
            KeyConditionExpression='carrera = :carrera AND fecha_scraping >= :fecha',
            ExpressionAttributeValues={
                ':carrera': 'sistemas',
                ':fecha': '2025-11-01'
            },
            Limit=10
        )
        
        items = response['Items']
        print(f"   ✅ Items en rango: {len(items)}")
        
        if items:
            fechas = [item['fecha_scraping'] for item in items]
            print(f"   📅 Fecha más antigua: {min(fechas)}")
            print(f"   📅 Fecha más reciente: {max(fechas)}")
        
        return True
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        return False


def test_query_gsi_empresa(table) -> bool:
    """Test 4: Query usando Global Secondary Index"""
    print("\n[TEST 4] Query GSI: Ofertas de empresas específicas")
    
    # Buscar empresas que existan
    scan_response = table.scan(Limit=10)
    empresas_disponibles = set([item.get('empresa') for item in scan_response['Items'] if item.get('empresa')])
    
    if not empresas_disponibles:
        print("   ⚠️  No hay empresas para probar GSI")
        return True
    
    # Probar con primera empresa encontrada
    empresa_test = list(empresas_disponibles)[0]
    
    try:
        response = table.query(
            IndexName='GSI_EMPRESA',
            KeyConditionExpression='empresa = :empresa',
            ExpressionAttributeValues={':empresa': empresa_test},
            Limit=5
        )
        
        items = response['Items']
        print(f"   ✅ Empresa: {empresa_test}")
        print(f"   ✅ Ofertas encontradas: {len(items)}")
        
        if items:
            for item in items[:3]:
                titulo = item.get('titulo', 'N/A')[:40]
                fecha = item.get('fecha_scraping', 'N/A')[:10]
                print(f"   - {fecha}: {titulo}...")
        
        return True
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        return False


def test_scan_count(table) -> bool:
    """Test 5: Scan con count total"""
    print("\n[TEST 5] Scan: Count total de registros")
    try:
        response = table.scan(Select='COUNT')
        total = response['Count']
        
        print(f"   ✅ Total registros: {total}")
        
        # Count por carrera
        print(f"\n   Distribución por carrera:")
        for carrera in ['sistemas', 'administracion', 'psicologia']:
            response = table.query(
                KeyConditionExpression='carrera = :carrera',
                ExpressionAttributeValues={':carrera': carrera},
                Select='COUNT'
            )
            count = response['Count']
            print(f"   - {carrera}: {count}")
        
        return total > 0
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        return False


def test_tipos_datos(table) -> bool:
    """Test 6: Validación de tipos de datos"""
    print("\n[TEST 6] Validación de tipos de datos")
    try:
        response = table.scan(Limit=1)
        
        if not response['Items']:
            print("   ⚠️  No hay items para validar")
            return True
        
        item = response['Items'][0]
        
        # Validar tipos esperados
        validaciones = {
            'carrera': str,
            'fecha_scraping': str,
            'oferta_id': str,
            'empresa': str,
            'titulo': str,
            'subvencion_num': Decimal,
            'vacantes': int,
            'ttl': int
        }
        
        errores = []
        for campo, tipo_esperado in validaciones.items():
            if campo in item:
                tipo_actual = type(item[campo])
                if tipo_actual != tipo_esperado:
                    errores.append(f"{campo}: esperado {tipo_esperado}, actual {tipo_actual}")
        
        if errores:
            print(f"   ⚠️  Errores de tipo:")
            for error in errores:
                print(f"      - {error}")
            return False
        else:
            print(f"   ✅ Todos los tipos correctos")
            return True
            
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        return False


def test_ttl_configurado(table) -> bool:
    """Test 7: Verificación de TTL"""
    print("\n[TEST 7] Verificación de TTL")
    try:
        response = table.scan(Limit=1)
        
        if not response['Items']:
            print("   ⚠️  No hay items para validar TTL")
            return True
        
        item = response['Items'][0]
        
        if 'ttl' not in item:
            print("   ❌ Campo TTL no existe")
            return False
        
        ttl_value = int(item['ttl'])
        ttl_date = datetime.fromtimestamp(ttl_value)
        dias_hasta_expiracion = (ttl_date - datetime.now()).days
        
        print(f"   ✅ TTL configurado: {ttl_value}")
        print(f"   📅 Fecha expiración: {ttl_date.strftime('%Y-%m-%d')}")
        print(f"   ⏰ Días restantes: {dias_hasta_expiracion}")
        
        return dias_hasta_expiracion > 0
        
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        return False


# ============================================================================
# MÉTRICAS DE PERFORMANCE
# ============================================================================

def medir_latencia_query(table, num_queries: int = 10) -> float:
    """
    Mide latencia promedio de queries.
    
    Args:
        table: Tabla de DynamoDB
        num_queries: Número de queries a ejecutar
        
    Returns:
        Latencia promedio en milisegundos
    """
    import time
    
    print(f"\n[PERFORMANCE] Midiendo latencia de queries ({num_queries} queries)...")
    
    latencias = []
    for i in range(num_queries):
        start = time.time()
        table.query(
            KeyConditionExpression='carrera = :carrera',
            ExpressionAttributeValues={':carrera': 'sistemas'},
            Limit=1
        )
        end = time.time()
        latencias.append((end - start) * 1000)  # Convertir a ms
    
    latencia_promedio = sum(latencias) / len(latencias)
    latencia_min = min(latencias)
    latencia_max = max(latencias)
    
    print(f"   ⚡ Latencia promedio: {latencia_promedio:.2f} ms")
    print(f"   ⚡ Latencia mínima: {latencia_min:.2f} ms")
    print(f"   ⚡ Latencia máxima: {latencia_max:.2f} ms")
    
    return latencia_promedio


# ============================================================================
# MAIN
# ============================================================================

def main():
    """
    Ejecuta suite completa de tests.
    
    Returns:
        0 si todos los tests pasan, 1 en caso contrario
    """
    print("=" * 80)
    print("SUITE DE TESTS - DYNAMODB")
    print("=" * 80)
    print(f"\nTabla: {DYNAMODB_TABLE}")
    print(f"Región: {AWS_REGION}")
    
    # Conectar a DynamoDB
    try:
        dynamodb = boto3.resource('dynamodb', region_name=AWS_REGION)
        table = dynamodb.Table(DYNAMODB_TABLE)
    except Exception as e:
        print(f"\n❌ Error conectando a DynamoDB: {str(e)}")
        return 1
    
    # Ejecutar tests
    tests = [
        ("Conexión", lambda: test_conexion(table)),
        ("Query por carrera", lambda: test_query_por_carrera(table)),
        ("Query con rango de fecha", lambda: test_query_con_rango_fecha(table)),
        ("Query GSI empresa", lambda: test_query_gsi_empresa(table)),
        ("Scan count", lambda: test_scan_count(table)),
        ("Validación de tipos", lambda: test_tipos_datos(table)),
        ("Verificación TTL", lambda: test_ttl_configurado(table))
    ]
    
    resultados = []
    for nombre, test_func in tests:
        resultado = test_func()
        resultados.append((nombre, resultado))
    
    # Métricas de performance
    medir_latencia_query(table)
    
    # Resumen
    print("\n" + "=" * 80)
    print("RESUMEN DE TESTS")
    print("=" * 80)
    
    total_tests = len(resultados)
    tests_exitosos = sum(1 for _, resultado in resultados if resultado)
    
    print(f"\nResultados:")
    for nombre, resultado in resultados:
        status = "✅ PASS" if resultado else "❌ FAIL"
        print(f"  {status} - {nombre}")
    
    print(f"\nTotal: {tests_exitosos}/{total_tests} tests exitosos")
    
    if tests_exitosos == total_tests:
        print("\n✅ TODOS LOS TESTS PASARON")
        return 0
    else:
        print(f"\n⚠️  {total_tests - tests_exitosos} TESTS FALLARON")
        return 1


if __name__ == "__main__":
    sys.exit(main())