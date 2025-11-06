#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests de Validación - Cassandra
================================

Suite de pruebas para validar la correcta carga y funcionamiento de Cassandra.

Tests incluidos:
    1. Conexión a keyspace
    2. Query por partition key
    3. Query con ordering (clustering key)
    4. Lectura de contadores
    5. Validación de tipos
    6. Test de consistencia

Autor: Cesar Sanchez
Fecha: 2025-11-06
Versión: 2.0

Uso:
    python3 test_cassandra.py
"""

from cassandra.cluster import Cluster
from cassandra.query import SimpleStatement, ConsistencyLevel
from datetime import datetime
import sys
import os

# ============================================================================
# CONFIGURACIÓN
# ============================================================================

CASSANDRA_HOST = os.environ.get('CASSANDRA_HOST', '127.0.0.1')
CASSANDRA_PORT = int(os.environ.get('CASSANDRA_PORT', '9042'))
KEYSPACE = os.environ.get('CASSANDRA_KEYSPACE', 'mercado_laboral')

# ============================================================================
# TESTS
# ============================================================================

def test_conexion(session) -> bool:
    """Test 1: Verificar conexión a keyspace"""
    print("\n[TEST 1] Conexión a keyspace Cassandra")
    try:
        # Verificar keyspace
        query = f"SELECT keyspace_name FROM system_schema.keyspaces WHERE keyspace_name = '{KEYSPACE}'"
        result = session.execute(query)
        
        if result.one():
            print(f"   ✅ Keyspace: {KEYSPACE}")
            
            # Listar tablas
            query = f"SELECT table_name FROM system_schema.tables WHERE keyspace_name = '{KEYSPACE}'"
            tables = [row.table_name for row in session.execute(query)]
            print(f"   ✅ Tablas: {', '.join(tables)}")
            
            return True
        else:
            print(f"   ❌ Keyspace no encontrado")
            return False
            
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        return False


def test_query_ofertas(session) -> bool:
    """Test 2: Query ofertas_historico por carrera"""
    print("\n[TEST 2] Query: Últimas 5 ofertas de sistemas")
    try:
        query = """
            SELECT empresa, titulo, fecha_scraping, subvencion_num
            FROM ofertas_historico
            WHERE carrera = 'sistemas'
            LIMIT 5
        """
        rows = session.execute(query)
        
        items = list(rows)
        print(f"   ✅ Items encontrados: {len(items)}")
        
        if items:
            print(f"\n   Ejemplos (ordenados por fecha DESC):")
            for row in items[:3]:
                empresa = row.empresa
                titulo = row.titulo[:50]
                fecha = row.fecha_scraping.strftime('%Y-%m-%d')
                print(f"   - {fecha} | {empresa}: {titulo}...")
        
        return len(items) > 0
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        return False


def test_ordering_clustering_key(session) -> bool:
    """Test 3: Verificar ordering por clustering key"""
    print("\n[TEST 3] Verificar ordenamiento por fecha (DESC)")
    try:
        query = """
            SELECT fecha_scraping
            FROM ofertas_historico
            WHERE carrera = 'sistemas'
            LIMIT 10
        """
        rows = session.execute(query)
        
        fechas = [row.fecha_scraping for row in rows]
        
        if len(fechas) < 2:
            print("   ⚠️  No hay suficientes datos para validar ordenamiento")
            return True
        
        # Verificar que están en orden descendente
        ordenado_correcto = all(fechas[i] >= fechas[i+1] for i in range(len(fechas)-1))
        
        if ordenado_correcto:
            print(f"   ✅ Ordenamiento correcto (DESC)")
            print(f"   📅 Más reciente: {fechas[0]}")
            print(f"   📅 Más antigua: {fechas[-1]}")
            return True
        else:
            print(f"   ❌ Ordenamiento incorrecto")
            return False
            
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        return False


def test_contadores(session) -> bool:
    """Test 4: Lectura de estadisticas_mensuales (counters)"""
    print("\n[TEST 4] Lectura de contadores (estadisticas_mensuales)")
    try:
        query = "SELECT carrera, mes_anio, num_ofertas FROM estadisticas_mensuales"
        rows = session.execute(query)
        
        items = list(rows)
        print(f"   ✅ Combinaciones carrera-mes: {len(items)}")
        
        if items:
            print(f"\n   Estadísticas:")
            total_ofertas = 0
            for row in items:
                print(f"   - {row.carrera} {row.mes_anio}: {row.num_ofertas} ofertas")
                total_ofertas += row.num_ofertas
            
            print(f"\n   📊 Total ofertas (suma de contadores): {total_ofertas}")
        
        return len(items) > 0
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        return False


def test_count_por_carrera(session) -> bool:
    """Test 5: Count de ofertas por carrera"""
    print("\n[TEST 5] Count de ofertas por carrera")
    
    resultados = {}
    for carrera in ['sistemas', 'administracion', 'psicologia']:
        try:
            query = f"""
                SELECT COUNT(*) 
                FROM ofertas_historico 
                WHERE carrera = '{carrera}' 
                ALLOW FILTERING
            """
            result = session.execute(query)
            count = result.one()[0]
            resultados[carrera] = count
            print(f"   - {carrera}: {count} ofertas")
        except Exception as e:
            print(f"   - {carrera}: Error - {str(e)}")
            resultados[carrera] = -1
    
    # Validar que al menos una carrera tiene datos
    tiene_datos = any(count > 0 for count in resultados.values())
    
    if tiene_datos:
        print(f"   ✅ Al menos una carrera tiene datos")
        return True
    else:
        print(f"   ❌ Ninguna carrera tiene datos")
        return False


def test_tipos_datos(session) -> bool:
    """Test 6: Validación de tipos de datos"""
    print("\n[TEST 6] Validación de tipos de datos")
    try:
        query = """
            SELECT *
            FROM ofertas_historico
            LIMIT 1
        """
        rows = session.execute(query)
        row = rows.one()
        
        if not row:
            print("   ⚠️  No hay datos para validar")
            return True
        
        # Validar tipos
        validaciones = [
            ('carrera', str),
            ('fecha_scraping', datetime),
            ('empresa', str),
            ('titulo', str),
            ('vacantes', int)
        ]
        
        errores = []
        for campo, tipo_esperado in validaciones:
            valor = getattr(row, campo, None)
            if valor is not None:
                if not isinstance(valor, tipo_esperado):
                    errores.append(f"{campo}: esperado {tipo_esperado}, actual {type(valor)}")
        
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


def test_query_rango_fecha(session) -> bool:
    """Test 7: Query con rango de fechas"""
    print("\n[TEST 7] Query: Ofertas en rango de fechas")
    try:
        query = """
            SELECT COUNT(*)
            FROM ofertas_historico
            WHERE carrera = 'sistemas'
              AND fecha_scraping >= '2025-11-01'
              AND fecha_scraping < '2025-12-01'
        """
        result = session.execute(query)
        count = result.one()[0]
        
        print(f"   ✅ Ofertas en noviembre 2025: {count}")
        return True
        
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        return False


# ============================================================================
# MÉTRICAS DE PERFORMANCE
# ============================================================================

def medir_latencia_query(session, num_queries: int = 10) -> float:
    """Mide latencia promedio de queries"""
    import time
    
    print(f"\n[PERFORMANCE] Midiendo latencia ({num_queries} queries)...")
    
    query = """
        SELECT * FROM ofertas_historico
        WHERE carrera = 'sistemas'
        LIMIT 1
    """
    
    latencias = []
    for i in range(num_queries):
        start = time.time()
        session.execute(query)
        end = time.time()
        latencias.append((end - start) * 1000)
    
    latencia_promedio = sum(latencias) / len(latencias)
    print(f"   ⚡ Latencia promedio: {latencia_promedio:.2f} ms")
    print(f"   ⚡ Latencia mínima: {min(latencias):.2f} ms")
    print(f"   ⚡ Latencia máxima: {max(latencias):.2f} ms")
    
    return latencia_promedio


# ============================================================================
# MAIN
# ============================================================================

def main():
    """Ejecuta suite completa de tests"""
    print("=" * 80)
    print("SUITE DE TESTS - CASSANDRA")
    print("=" * 80)
    print(f"\nHost: {CASSANDRA_HOST}:{CASSANDRA_PORT}")
    print(f"Keyspace: {KEYSPACE}")
    
    # Conectar a Cassandra
    try:
        print("\n[CONECTANDO] Cassandra...")
        cluster = Cluster([CASSANDRA_HOST], port=CASSANDRA_PORT)
        session = cluster.connect(KEYSPACE)
        print("✅ Conexión exitosa")
    except Exception as e:
        print(f"❌ Error conectando: {str(e)}")
        return 1
    
    # Ejecutar tests
    tests = [
        ("Conexión keyspace", lambda: test_conexion(session)),
        ("Query ofertas", lambda: test_query_ofertas(session)),
        ("Ordenamiento clustering key", lambda: test_ordering_clustering_key(session)),
        ("Contadores", lambda: test_contadores(session)),
        ("Count por carrera", lambda: test_count_por_carrera(session)),
        ("Validación de tipos", lambda: test_tipos_datos(session)),
        ("Query rango fecha", lambda: test_query_rango_fecha(session))
    ]
    
    resultados = []
    for nombre, test_func in tests:
        resultado = test_func()
        resultados.append((nombre, resultado))
    
    # Performance
    medir_latencia_query(session)
    
    # Cerrar conexión
    cluster.shutdown()
    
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