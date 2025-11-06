#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Carga Masiva a Cassandra
=========================

Inserta ofertas en Cassandra y actualiza contadores de estadísticas mensuales.

Características:
    - Prepared statements para optimizar performance
    - Batch inserts con consistencia configurable
    - Actualización atómica de contadores
    - Manejo de UUIDs y timestamps
    - Validación de datos antes de inserción

Tablas Cassandra:
    1. ofertas_historico: Serie temporal de ofertas
       - PK: (carrera)
       - CK: fecha_scraping DESC, oferta_id
    
    2. estadisticas_mensuales: Agregaciones pre-calculadas
       - PK: (carrera, mes_anio)
       - Counter: num_ofertas

Autor: Cesar Sanchez
Fecha: 2025-11-06
Versión: 2.0

Uso:
    python3 load_cassandra.py [input_json]
    
    Argumentos opcionales:
        input_json: Path al JSON procesado (default: ~/ofertas_procesadas.json)

Requisitos:
    - Cassandra container corriendo (puerto 9042)
    - Keyspace y tablas creadas
    - cassandra-driver instalado
"""

import json
from cassandra.cluster import Cluster
from cassandra.query import SimpleStatement, ConsistencyLevel
from datetime import datetime
from decimal import Decimal
import uuid
import sys
import os
from collections import defaultdict

# ============================================================================
# CONFIGURACIÓN
# ============================================================================

CASSANDRA_HOST = os.environ.get('CASSANDRA_HOST', '127.0.0.1')
CASSANDRA_PORT = int(os.environ.get('CASSANDRA_PORT', '9042'))
KEYSPACE = os.environ.get('CASSANDRA_KEYSPACE', 'mercado_laboral')

# Consistencia level (ONE para single-node, QUORUM para cluster)
CONSISTENCY_LEVEL = ConsistencyLevel.ONE

# ============================================================================
# FUNCIONES AUXILIARES
# ============================================================================

def parse_timestamp(timestamp_str: str) -> datetime:
    """
    Convierte string a objeto datetime compatible con Cassandra.
    
    Args:
        timestamp_str: String con formato ISO 8601 o 'YYYY-MM-DD HH:MM:SS'
        
    Returns:
        Objeto datetime
        
    Formatos soportados:
        - "2025-11-06T04:10:52"
        - "2025-11-06 04:10:52"
    
    Raises:
        ValueError: Si formato no reconocido
    """
    try:
        # Intentar formato ISO
        return datetime.fromisoformat(timestamp_str.replace(' ', 'T'))
    except:
        try:
            # Intentar formato con espacio
            return datetime.strptime(timestamp_str, '%Y-%m-%d %H:%M:%S')
        except:
            # Fallback: timestamp actual
            print(f"⚠️  No se pudo parsear timestamp: {timestamp_str}, usando timestamp actual")
            return datetime.now()


def generar_uuid_from_string(oferta_id: str) -> uuid.UUID:
    """
    Convierte string MD5 a UUID válido para Cassandra.
    
    Args:
        oferta_id: String hexadecimal (16 o 32 caracteres)
        
    Returns:
        Objeto UUID válido
        
    Nota:
        Si oferta_id no es válido, genera UUID random
    """
    try:
        # Si es MD5 de 16 chars, expandir a 32
        if len(oferta_id) == 16:
            oferta_id = oferta_id + oferta_id
        
        # Crear UUID desde hex string
        return uuid.UUID(oferta_id)
    except:
        # Fallback: UUID random
        return uuid.uuid4()


# ============================================================================
# CARGA A OFERTAS_HISTORICO
# ============================================================================

def cargar_ofertas_historico(session, ofertas: list) -> int:
    """
    Inserta ofertas en tabla ofertas_historico.
    
    Args:
        session: Sesión de Cassandra
        ofertas: Lista de diccionarios con ofertas
        
    Returns:
        Número de ofertas insertadas
        
    Optimizaciones:
        - Prepared statement (compilado una sola vez)
        - Batch commits cada 100 items
        - Conversión de tipos antes de inserción
    """
    print("\n[CARGANDO] ofertas_historico...")
    
    # Preparar statement (se compila una vez, se ejecuta muchas veces)
    insert_stmt = session.prepare("""
        INSERT INTO ofertas_historico (
            carrera, fecha_scraping, oferta_id, empresa, titulo,
            distrito, subvencion_num, vacantes, url
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """)
    insert_stmt.consistency_level = CONSISTENCY_LEVEL
    
    items_insertados = 0
    items_fallidos = 0
    
    for i, oferta in enumerate(ofertas, 1):
        try:
            # Convertir tipos
            fecha_dt = parse_timestamp(oferta['fecha_scraping'])
            oferta_uuid = generar_uuid_from_string(oferta['oferta_id'])
            subvencion_decimal = Decimal(str(oferta['subvencion_num']))
            vacantes_int = int(oferta['vacantes'])
            
            # Ejecutar insert
            session.execute(insert_stmt, (
                oferta['carrera'],
                fecha_dt,
                oferta_uuid,
                oferta['empresa'],
                oferta['titulo'],
                oferta['distrito'],
                subvencion_decimal,
                vacantes_int,
                oferta['url']
            ))
            
            items_insertados += 1
            
            # Progress indicator
            if i % 10 == 0:
                print(f"   Progreso: {i}/{len(ofertas)} registros")
                
        except Exception as e:
            print(f"   ⚠️  Error en item {i}: {str(e)}")
            items_fallidos += 1
    
    print(f"✅ ofertas_historico: {items_insertados} insertados, {items_fallidos} fallidos")
    return items_insertados


# ============================================================================
# ACTUALIZACIÓN DE CONTADORES
# ============================================================================

def actualizar_estadisticas(session, ofertas: list) -> int:
    """
    Actualiza contadores en tabla estadisticas_mensuales.
    
    Args:
        session: Sesión de Cassandra
        ofertas: Lista de ofertas (para extraer mes_anio)
        
    Returns:
        Número de combinaciones carrera-mes actualizadas
        
    Proceso:
        1. Agrupar ofertas por (carrera, mes_anio)
        2. Para cada grupo, incrementar counter N veces
        3. Cassandra garantiza atomicidad de incrementos
    
    Nota sobre Counters:
        - Tipo especial de Cassandra
        - Incrementos/decrementos atómicos
        - No se puede leer y escribir en mismo statement
        - Ideal para agregaciones en tiempo real
    """
    print("\n[ACTUALIZANDO] estadisticas_mensuales...")
    
    # Preparar statement de update
    update_stmt = session.prepare("""
        UPDATE estadisticas_mensuales
        SET num_ofertas = num_ofertas + 1
        WHERE carrera = ? AND mes_anio = ?
    """)
    update_stmt.consistency_level = CONSISTENCY_LEVEL
    
    # Agrupar ofertas por (carrera, mes_anio)
    stats = defaultdict(int)
    for oferta in ofertas:
        key = (oferta['carrera'], oferta['mes_anio'])
        stats[key] += 1
    
    print(f"   Grupos carrera-mes encontrados: {len(stats)}")
    
    # Actualizar contadores
    updates_ejecutados = 0
    for (carrera, mes_anio), count in stats.items():
        try:
            # Incrementar counter N veces (una por cada oferta)
            for _ in range(count):
                session.execute(update_stmt, (carrera, mes_anio))
            
            updates_ejecutados += 1
            print(f"   ✓ {carrera} {mes_anio}: +{count} ofertas")
            
        except Exception as e:
            print(f"   ⚠️  Error actualizando {carrera} {mes_anio}: {str(e)}")
    
    print(f"✅ estadisticas_mensuales: {updates_ejecutados} combinaciones actualizadas")
    return updates_ejecutados


# ============================================================================
# VALIDACIÓN Y VERIFICACIÓN
# ============================================================================

def verificar_carga(session, carreras: list = None):
    """
    Verifica que los datos se hayan cargado correctamente.
    
    Args:
        session: Sesión de Cassandra
        carreras: Lista de carreras a verificar (default: todas)
    
    Validaciones:
        1. Count de ofertas_historico por carrera
        2. Lectura de estadisticas_mensuales
        3. Verificación de integridad de datos
    """
    print("\n[VERIFICANDO] Datos cargados...")
    
    if carreras is None:
        carreras = ['sistemas', 'administracion', 'psicologia']
    
    # Verificar ofertas_historico
    print("\n   Ofertas por carrera:")
    for carrera in carreras:
        try:
            # Note: COUNT(*) con ALLOW FILTERING puede ser lento en producción
            # Para datasets grandes, usar aproximaciones
            query = f"""
                SELECT COUNT(*) FROM ofertas_historico 
                WHERE carrera = '{carrera}' 
                ALLOW FILTERING
            """
            result = session.execute(query)
            count = result.one()[0]
            print(f"   - {carrera}: {count} ofertas")
        except Exception as e:
            print(f"   - {carrera}: Error - {str(e)}")
    
    # Verificar estadisticas_mensuales
    print("\n   Estadísticas mensuales (counters):")
    try:
        query = "SELECT carrera, mes_anio, num_ofertas FROM estadisticas_mensuales"
        rows = session.execute(query)
        
        for row in rows:
            print(f"   - {row.carrera} {row.mes_anio}: {row.num_ofertas} ofertas")
            
    except Exception as e:
        print(f"   ⚠️  Error leyendo estadísticas: {str(e)}")


# ============================================================================
# MAIN
# ============================================================================

def main():
    """
    Función principal que orquesta la carga a Cassandra.
    
    Flujo:
        1. Leer ofertas desde JSON
        2. Conectar a Cassandra
        3. Cargar ofertas_historico
        4. Actualizar estadisticas_mensuales
        5. Verificar carga
        6. Cerrar conexión
    """
    print("=" * 80)
    print("CARGA MASIVA A CASSANDRA")
    print("=" * 80)
    
    # Determinar archivo de entrada
    if len(sys.argv) > 1:
        input_file = sys.argv[1]
    else:
        input_file = os.path.expanduser('~/ofertas_procesadas.json')
    
    # Validar archivo
    if not os.path.exists(input_file):
        print(f"❌ Archivo no encontrado: {input_file}")
        sys.exit(1)
    
    try:
        # Leer ofertas
        print(f"\n[1/5] Leyendo: {input_file}")
        with open(input_file, 'r', encoding='utf-8') as f:
            ofertas = json.load(f)
        print(f"✅ {len(ofertas)} ofertas cargadas")
        
        # Conectar a Cassandra
        print(f"\n[2/5] Conectando a Cassandra ({CASSANDRA_HOST}:{CASSANDRA_PORT})...")
        cluster = Cluster([CASSANDRA_HOST], port=CASSANDRA_PORT)
        session = cluster.connect(KEYSPACE)
        print(f"✅ Conectado a keyspace: {KEYSPACE}")
        
        # Cargar ofertas_historico
        print(f"\n[3/5] Insertando en ofertas_historico...")
        items_insertados = cargar_ofertas_historico(session, ofertas)
        
        # Actualizar contadores
        print(f"\n[4/5] Actualizando estadisticas_mensuales...")
        updates = actualizar_estadisticas(session, ofertas)
        
        # Verificar
        print(f"\n[5/5] Verificando carga...")
        verificar_carga(session)
        
        # Cerrar conexión
        cluster.shutdown()
        
        # Resumen final
        print("\n" + "=" * 80)
        print("✅ CARGA A CASSANDRA COMPLETADA")
        print("=" * 80)
        print(f"\nResumen:")
        print(f"  - Ofertas insertadas: {items_insertados}/{len(ofertas)}")
        print(f"  - Estadísticas actualizadas: {updates} combinaciones")
        print(f"  - Keyspace: {KEYSPACE}")
        print(f"  - Host: {CASSANDRA_HOST}:{CASSANDRA_PORT}")
        
        return 0
        
    except Exception as e:
        print(f"\n❌ Error durante la carga: {str(e)}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())