#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Procesamiento ETL de Ofertas Laborales
=======================================

Limpia, transforma y enriquece datos scrapeados para análisis posterior.

Transformaciones aplicadas:
    - Generación de IDs únicos (MD5 hash)
    - Extracción numérica de salarios
    - Normalización de distritos
    - Limpieza de campos de texto
    - Extracción de mes-año para agregaciones
    - Conversión de tipos de datos

Autor: Cesar Sanchez
Fecha: 2025-11-06
Versión: 2.0

Uso:
    python3 process_local.py [input_json] [output_prefix]
    
    Argumentos opcionales:
        input_json: Path al JSON a procesar (default: último archivo en ~/)
        output_prefix: Prefijo para archivos de salida (default: ofertas_procesadas)

Output:
    - CSV local: ~/ofertas_procesadas.csv
    - JSON local: ~/ofertas_procesadas.json
    - S3: s3://BUCKET/processed/ofertas_procesadas.csv
    - S3: s3://BUCKET/processed/ofertas_procesadas.json
"""

import json
import pandas as pd
import hashlib
from datetime import datetime
import re
import boto3
import sys
import os
import glob

# ============================================================================
# CONFIGURACIÓN
# ============================================================================

S3_BUCKET = os.environ.get('S3_BUCKET', 'practicas-scraping-2025')
S3_REGION = os.environ.get('AWS_REGION', 'us-east-1')

# ============================================================================
# FUNCIONES DE TRANSFORMACIÓN
# ============================================================================

def extraer_salario_numerico(salario_str) -> float:
    """
    Convierte string de salario a número.
    
    Args:
        salario_str: String con formato "S/. 1,000" o similar
        
    Returns:
        Float con el monto numérico (default: 1000.0)
        
    Ejemplos:
        >>> extraer_salario_numerico("S/. 1,500")
        1500.0
        >>> extraer_salario_numerico("No especificado")
        1000.0
    """
    if pd.isna(salario_str) or str(salario_str) == "No especificado":
        return 1000.0
    match = re.search(r'([\d,]+)', str(salario_str))
    if match:
        return float(match.group(1).replace(',', ''))
    return 1000.0


def extraer_distrito(lugar_exacto) -> str:
    """
    Extrae y normaliza nombre de distrito.
    
    Args:
        lugar_exacto: String con ubicación (ej: "San Borja, Lima, Perú")
        
    Returns:
        String con distrito normalizado (lowercase, sin espacios)
        
    Ejemplos:
        >>> extraer_distrito("San Borja, Lima, Perú")
        'san_borja'
        >>> extraer_distrito("Lima")
        'lima_centro'
    """
    if pd.isna(lugar_exacto) or str(lugar_exacto) == "Lima":
        return "lima_centro"
    
    match = re.search(r'Lima\s*-\s*(.+)', str(lugar_exacto), re.IGNORECASE)
    if match:
        return match.group(1).strip().lower().replace(' ', '_')
    
    # Alternativa: tomar primera palabra del lugar_exacto
    primera_parte = str(lugar_exacto).split(',')[0].strip()
    return primera_parte.lower().replace(' ', '_') if primera_parte else "lima_centro"


def safe_str(value, default: str = "") -> str:
    """
    Convierte cualquier valor a string seguro.
    
    Args:
        value: Valor a convertir
        default: Valor por defecto si value es NaN
        
    Returns:
        String limpio o default
    """
    if pd.isna(value):
        return default
    return str(value).strip()


def generar_oferta_id(url: str, timestamp: str) -> str:
    """
    Genera ID único para una oferta basado en URL + timestamp.
    
    Args:
        url: URL de la oferta
        timestamp: Timestamp del scraping
        
    Returns:
        String MD5 hash (16 caracteres)
        
    Propósito:
        - Identificador único y determinístico
        - Permite detectar duplicados
        - Compatible con UUID en Cassandra
    """
    combined = f"{url}_{timestamp}"
    return hashlib.md5(combined.encode()).hexdigest()[:16]


# ============================================================================
# PROCESAMIENTO PRINCIPAL
# ============================================================================

def procesar_ofertas(input_file: str) -> pd.DataFrame:
    """
    Ejecuta pipeline completo de transformaciones ETL.
    
    Args:
        input_file: Path al archivo JSON con ofertas raw
        
    Returns:
        DataFrame con ofertas limpias y transformadas
        
    Transformaciones:
        1. Generación de IDs únicos
        2. Limpieza de campos de texto
        3. Conversión de tipos de datos
        4. Extracción de campos derivados
        5. Normalización de valores
    """
    print("=" * 80)
    print("PROCESAMIENTO ETL DE OFERTAS")
    print("=" * 80)
    
    # Leer JSON
    print(f"\n[1/7] Leyendo archivo: {input_file}")
    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    df = pd.DataFrame(data)
    print(f"✅ Registros leídos: {len(df)}")
    print(f"✅ Columnas: {list(df.columns)}")
    
    # Generar IDs únicos
    print("\n[2/7] Generando IDs únicos...")
    df['oferta_id'] = df.apply(
        lambda row: generar_oferta_id(
            safe_str(row.get('url', '')),
            safe_str(row.get('timestamp_scraping', ''))
        ),
        axis=1
    )
    print(f"✅ {len(df['oferta_id'].unique())} IDs únicos generados")
    
    # Limpieza de campos básicos
    print("\n[3/7] Limpiando campos de texto...")
    df['empresa'] = df['empresa'].fillna('Empresa Desconocida')
    df['titulo'] = df['titulo'].fillna('Practicante')
    df['carrera'] = df['carrera_filtrada'].fillna('no_especificada')
    df['ubicacion'] = 'lima'
    df['modalidad'] = df['modalidad'].fillna('Pre-Profesional')
    
    # Transformaciones numéricas
    print("\n[4/7] Convirtiendo datos numéricos...")
    df['subvencion_num'] = df['subvencion'].apply(extraer_salario_numerico)
    df['vacantes'] = pd.to_numeric(df['vacantes'], errors='coerce').fillna(1).astype(int)
    
    # Extracción de distrito
    print("\n[5/7] Extrayendo distritos...")
    df['distrito'] = df['lugar_exacto'].apply(extraer_distrito)
    
    # Limpieza de campos largos
    print("\n[6/7] Truncando campos largos...")
    df['requisitos'] = df['requisitos'].fillna('No especificado').astype(str).str[:500]
    df['actividades'] = df['actividades'].fillna('Por definir').astype(str).str[:500]
    
    # Campos adicionales
    df['url'] = df['url'].fillna('')
    df['fecha_scraping'] = df['timestamp_scraping'].fillna(datetime.now().isoformat())
    df['mes_anio'] = pd.to_datetime(df['fecha_scraping'], errors='coerce').dt.strftime('%Y-%m').fillna('2025-11')
    
    # Seleccionar columnas finales
    columnas_finales = [
        'oferta_id', 'empresa', 'titulo', 'carrera', 'ubicacion',
        'distrito', 'subvencion_num', 'vacantes', 'requisitos',
        'actividades', 'url', 'fecha_scraping', 'mes_anio', 'modalidad'
    ]
    
    df_clean = df[columnas_finales].copy()
    
    print(f"\n[7/7] Datos limpios: {len(df_clean)} registros")
    
    # Estadísticas
    print("\n" + "=" * 80)
    print("ESTADÍSTICAS DE PROCESAMIENTO")
    print("=" * 80)
    print(f"Total registros: {len(df_clean)}")
    print(f"Empresas únicas: {df_clean['empresa'].nunique()}")
    print(f"Carreras únicas: {df_clean['carrera'].nunique()}")
    print(f"\nDistribución por carrera:")
    print(df_clean['carrera'].value_counts())
    print(f"\nTop 5 empresas:")
    print(df_clean['empresa'].value_counts().head())
    print("=" * 80)
    
    return df_clean


def guardar_archivos(df: pd.DataFrame, output_prefix: str = 'ofertas_procesadas'):
    """
    Guarda DataFrames localmente y en S3.
    
    Args:
        df: DataFrame a guardar
        output_prefix: Prefijo para nombres de archivo
        
    Outputs:
        - Local: ~/ofertas_procesadas.csv
        - Local: ~/ofertas_procesadas.json
        - S3: processed/ofertas_procesadas.csv
        - S3: processed/ofertas_procesadas.json
        - S3: processed/resumen_procesamiento.json
    """
    print("\n[GUARDANDO] Archivos locales...")
    
    # Archivos locales
    csv_file = os.path.expanduser(f'~/{output_prefix}.csv')
    json_file = os.path.expanduser(f'~/{output_prefix}.json')
    
    df.to_csv(csv_file, index=False, encoding='utf-8-sig')
    print(f"✅ CSV: {csv_file}")
    
    df.to_json(json_file, orient='records', force_ascii=False, indent=2)
    print(f"✅ JSON: {json_file}")
    
    # Subir a S3
    print("\n[SUBIENDO] Archivos a S3...")
    s3 = boto3.client('s3', region_name=S3_REGION)
    
    s3.upload_file(csv_file, S3_BUCKET, f'processed/{output_prefix}.csv')
    print(f"✅ S3: processed/{output_prefix}.csv")
    
    s3.upload_file(json_file, S3_BUCKET, f'processed/{output_prefix}.json')
    print(f"✅ S3: processed/{output_prefix}.json")
    
    # Generar resumen
    resumen = {
        "total_ofertas": len(df),
        "empresas_unicas": int(df['empresa'].nunique()),
        "carreras": df['carrera'].value_counts().to_dict(),
        "timestamp_proceso": datetime.now().isoformat(),
        "archivos_generados": [
            f"processed/{output_prefix}.csv",
            f"processed/{output_prefix}.json"
        ]
    }
    
    resumen_file = os.path.expanduser('~/resumen_procesamiento.json')
    with open(resumen_file, 'w') as f:
        json.dump(resumen, f, indent=2)
    
    s3.upload_file(resumen_file, S3_BUCKET, 'processed/resumen_procesamiento.json')
    print(f"✅ S3: processed/resumen_procesamiento.json")


# ============================================================================
# MAIN
# ============================================================================

def main():
    """
    Función principal del script.
    
    Uso:
        python3 process_local.py                               # Último JSON
        python3 process_local.py ofertas_20251106.json         # JSON específico
        python3 process_local.py ofertas_20251106.json output  # Custom output
    """
    # Determinar archivo de entrada
    if len(sys.argv) > 1:
        input_file = sys.argv[1]
    else:
        # Buscar el JSON más reciente en home
        pattern = os.path.expanduser('~/ofertas_*.json')
        files = glob.glob(pattern)
        if not files:
            print("❌ No se encontró ningún archivo JSON de ofertas")
            print(f"   Buscado en: {pattern}")
            sys.exit(1)
        input_file = max(files, key=os.path.getctime)
    
    # Determinar prefijo de salida
    output_prefix = sys.argv[2] if len(sys.argv) > 2 else 'ofertas_procesadas'
    
    # Validar que el archivo existe
    if not os.path.exists(input_file):
        print(f"❌ Archivo no encontrado: {input_file}")
        sys.exit(1)
    
    try:
        # Procesar
        df_clean = procesar_ofertas(input_file)
        
        # Guardar
        guardar_archivos(df_clean, output_prefix)
        
        print("\n" + "=" * 80)
        print("✅ PROCESAMIENTO COMPLETADO EXITOSAMENTE")
        print("=" * 80)
        
        return 0
        
    except Exception as e:
        print(f"\n❌ Error durante el procesamiento: {str(e)}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())