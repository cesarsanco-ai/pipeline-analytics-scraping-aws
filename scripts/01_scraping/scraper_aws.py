#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Web Scraper para Ofertas Laborales - practicas.pe
==================================================

Extrae ofertas de prácticas pre-profesionales desde practicas.pe
y las almacena en S3 para procesamiento posterior.

Autor: Cesar Sanchez
Fecha: 2025-11-06
Versión: 2.0

Dependencias:
    - beautifulsoup4: Parsing HTML
    - requests: HTTP requests
    - boto3: AWS SDK
    - pandas: Manipulación de datos
    - lxml: Parser HTML rápido

Uso:
    python3 scraper_aws.py

Output:
    - S3: s3://BUCKET/raw/ofertas_YYYYMMDD_HHMMSS.csv
    - S3: s3://BUCKET/data/ofertas_latest.csv (sobrescribe)
    - Local: ~/ofertas_YYYYMMDD_HHMMSS.csv
"""

import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
import re
import logging
import boto3
from datetime import datetime
from typing import Dict, List
import sys
import os

# ============================================================================
# CONFIGURACIÓN
# ============================================================================

# Logging
LOG_FILE = os.path.expanduser('~/logs/scraping.log')
os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(sys.stdout)
    ]
)

# Headers HTTP para evitar bloqueos
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
}

BASE_URL = "https://www.practicas.pe"

# AWS Configuration
S3_BUCKET = os.environ.get('S3_BUCKET', 'practicas-scraping-2025')
S3_REGION = os.environ.get('AWS_REGION', 'us-east-1')

# Delay entre requests (respeto al servidor)
DELAY_SECONDS = 2

# Carreras a scrapear
CARRERAS_CONFIG = {
    'sistemas': '/preprofesionales-para-ingenieria-de-sistemas-18.html',
    'psicologia': '/preprofesionales-para-psicologia-28.html',
    'administracion': '/preprofesionales-para-administracion-1.html'
}

# ============================================================================
# FUNCIONES AUXILIARES
# ============================================================================

def limpiar_texto(texto: str) -> str:
    """
    Limpia y normaliza texto eliminando espacios excesivos.
    
    Args:
        texto: String a limpiar
        
    Returns:
        String limpio o vacío si input es None
    """
    if not texto:
        return ""
    return ' '.join(texto.strip().split())


def extraer_salario(texto: str) -> str:
    """
    Extrae monto de subvención del texto.
    
    Args:
        texto: String que puede contener salario
        
    Returns:
        String con formato "S/. XXX" o "No especificado"
        
    Ejemplos:
        >>> extraer_salario("Subvención: S/. 1,000 mensuales")
        'S/. 1,000'
    """
    match = re.search(r'S/\.?\s*[\d,]+\.?\d*', texto)
    return match.group(0) if match else "No especificado"


def extraer_fecha(texto: str) -> str:
    """
    Extrae fecha de cierre de convocatoria.
    
    Args:
        texto: String que puede contener fecha
        
    Returns:
        String con fecha encontrada o "No especificada"
        
    Patrones soportados:
        - "15 de noviembre del 2025"
        - "15/11/2025"
    """
    patterns = [
        r'(\d{1,2})\s+de\s+(\w+)\s+del?\s+(\d{4})',
        r'(\d{1,2})/(\d{1,2})/(\d{4})',
    ]
    for pattern in patterns:
        match = re.search(pattern, texto, re.IGNORECASE)
        if match:
            return match.group(0)
    return "No especificada"


# ============================================================================
# SCRAPING PRINCIPAL
# ============================================================================

def obtener_ofertas_por_carrera(carrera: str, max_ofertas: int = 50) -> List[Dict]:
    """
    Obtiene URLs de ofertas para una carrera específica.
    
    Args:
        carrera: Nombre de la carrera (sistemas, psicologia, administracion)
        max_ofertas: Límite de ofertas a extraer
        
    Returns:
        Lista de diccionarios con {'url': str, 'carrera_buscada': str}
        
    Raises:
        requests.exceptions.RequestException: Si falla la conexión HTTP
    """
    logging.info(f"Buscando ofertas para: {carrera.upper()}")
    
    url_path = CARRERAS_CONFIG.get(carrera, CARRERAS_CONFIG['sistemas'])
    url = BASE_URL + url_path

    try:
        logging.info(f"Accediendo a: {url}")
        response = requests.get(url, headers=HEADERS, timeout=15)
        response.raise_for_status()

        soup = BeautifulSoup(response.content, 'lxml')
        ofertas = []

        # Buscar todos los links en la página
        all_links = soup.find_all('a', href=True)

        for link in all_links:
            href = link.get('href', '')

            # Filtros para identificar ofertas válidas
            if all([
                'oferta-' in href or 'convocatoria-' in href,
                'lima' in href.lower(),
                # Excluir links de redes sociales
                'whatsapp' not in href.lower(),
                'linkedin' not in href.lower(),
                'twitter' not in href.lower(),
                'facebook' not in href.lower(),
                'instagram' not in href.lower(),
                'youtube' not in href.lower(),
                '.php' not in href,
                'javascript' not in href,
            ]):
                # Construir URL completa
                if href.startswith('/'):
                    url_completa = BASE_URL + href
                elif href.startswith('http'):
                    url_completa = href
                else:
                    url_completa = BASE_URL + '/' + href

                # Evitar duplicados
                if url_completa not in [o['url'] for o in ofertas]:
                    ofertas.append({
                        'url': url_completa,
                        'carrera_buscada': carrera
                    })
                    logging.info(f"Encontrada: {url_completa[:80]}...")

                    if len(ofertas) >= max_ofertas:
                        break

        logging.info(f"Total encontradas para {carrera}: {len(ofertas)}")
        return ofertas

    except Exception as e:
        logging.error(f"Error en {carrera}: {str(e)}")
        return []


def extraer_detalles(url: str, carrera: str) -> Dict:
    """
    Extrae información detallada de una oferta individual.
    
    Args:
        url: URL de la oferta
        carrera: Carrera asociada
        
    Returns:
        Diccionario con todos los campos de la oferta
        
    Campos extraídos:
        - timestamp_scraping: Fecha/hora de extracción
        - url: URL original
        - carrera_filtrada: Carrera asignada
        - empresa: Nombre de la empresa
        - titulo: Título de la oferta
        - vacantes: Número de plazas
        - modalidad: Tipo de práctica (Pre-Profesional)
        - carreras_requeridas: Carreras solicitadas
        - requisitos: Requisitos del puesto
        - actividades: Actividades a realizar
        - subvencion: Monto de subvención
        - ubicacion: Ciudad (Lima)
        - lugar_exacto: Distrito específico
        - fecha_cierre: Fecha límite de postulación
        - como_postular: Instrucciones de postulación
        - link_postulacion: URL de postulación
    """
    logging.info(f"Extrayendo detalles: {url[:70]}...")

    try:
        response = requests.get(url, headers=HEADERS, timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'lxml')

        # Obtener todo el texto de la página
        texto = soup.get_text(separator=' ', strip=True)

        # Inicializar oferta con valores por defecto
        oferta = {
            'timestamp_scraping': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'url': url,
            'carrera_filtrada': carrera,
            'empresa': '',
            'titulo': '',
            'vacantes': '',
            'modalidad': 'Pre-Profesional',
            'carreras_requeridas': '',
            'requisitos': '',
            'actividades': '',
            'subvencion': '',
            'ubicacion': 'Lima',
            'lugar_exacto': '',
            'fecha_cierre': '',
            'como_postular': '',
            'link_postulacion': '',
        }

        # TÍTULO (desde tag <title>)
        title_tag = soup.find('title')
        if title_tag:
            oferta['titulo'] = limpiar_texto(title_tag.get_text())

        # EMPRESA (patrones comunes)
        empresa_patterns = [
            r'^([A-Z\s]+):',
            r'Organización:\s*([^\n]+)',
            r'Convocatoria\s+([A-Z\s]+)\s+N'
        ]
        for pattern in empresa_patterns:
            match = re.search(pattern, texto)
            if match:
                oferta['empresa'] = limpiar_texto(match.group(1))[:100]
                break

        # VACANTES
        vac_match = re.search(r'Número de vacantes?:\s*(\d+)', texto, re.I)
        if vac_match:
            oferta['vacantes'] = vac_match.group(1)

        # CARRERAS REQUERIDAS
        carr_match = re.search(
            r'(?:Formación académica|carrera|especialidad|Se requiere practicantes de)[:]\s*([^\n]{20,200})',
            texto, re.I
        )
        if carr_match:
            oferta['carreras_requeridas'] = limpiar_texto(carr_match.group(1))[:300]

        # REQUISITOS
        req_match = re.search(
            r'(?:Requisitos?|Pueden postular|Se requiere)[:]\s*([^\n]{20,200})',
            texto, re.I
        )
        if req_match:
            oferta['requisitos'] = limpiar_texto(req_match.group(1))[:300]

        # ACTIVIDADES
        act_match = re.search(
            r'Actividades?:\s*(.*?)(?:Subvención|Lugar|Plazo|Como)',
            texto, re.I | re.DOTALL
        )
        if act_match:
            actividades_raw = limpiar_texto(act_match.group(1))
            oferta['actividades'] = actividades_raw[:400]

        # SUBVENCIÓN
        oferta['subvencion'] = extraer_salario(texto)

        # LUGAR EXACTO
        lugar_match = re.search(r'Lugar de prácticas?:\s*([^\n]+)', texto, re.I)
        if lugar_match:
            oferta['lugar_exacto'] = limpiar_texto(lugar_match.group(1))[:200]

        # FECHA DE CIERRE
        oferta['fecha_cierre'] = extraer_fecha(texto)

        # CÓMO POSTULAR
        post_match = re.search(
            r'(?:COMO POSTULAR|Como postular):\s*([^\n]+)',
            texto, re.I
        )
        if post_match:
            oferta['como_postular'] = limpiar_texto(post_match.group(1))[:300]

        # LINK DE POSTULACIÓN
        postula_link = soup.find('a', string=re.compile(r'POSTULA', re.I))
        if postula_link:
            oferta['link_postulacion'] = postula_link.get('href', '')

        logging.info(f"Extraído OK: {oferta['empresa'][:40]}")
        return oferta

    except Exception as e:
        logging.error(f"Error extrayendo {url}: {str(e)}")
        return None


# ============================================================================
# ALMACENAMIENTO EN S3
# ============================================================================

def upload_to_s3(df: pd.DataFrame, timestamp: str) -> bool:
    """
    Sube CSV a S3 en dos ubicaciones: histórico y latest.
    
    Args:
        df: DataFrame con ofertas
        timestamp: String timestamp para nombre de archivo
        
    Returns:
        True si upload exitoso, False en caso contrario
        
    Uploads:
        1. s3://BUCKET/raw/ofertas_{timestamp}.csv (histórico)
        2. s3://BUCKET/data/ofertas_latest.csv (sobrescribe para Power BI)
    """
    try:
        s3_client = boto3.client('s3', region_name=S3_REGION)
        
        # Convertir DataFrame a CSV
        csv_data = df.to_csv(index=False, encoding='utf-8-sig')
        
        # Upload 1: Histórico con timestamp
        filename_hist = f'ofertas_{timestamp}.csv'
        s3_client.put_object(
            Bucket=S3_BUCKET,
            Key=f'raw/{filename_hist}',
            Body=csv_data,
            ContentType='text/csv'
        )
        logging.info(f"✅ Subido a S3: raw/{filename_hist}")
        
        # Upload 2: Latest (sobrescribe) para Power BI
        s3_client.put_object(
            Bucket=S3_BUCKET,
            Key='data/ofertas_latest.csv',
            Body=csv_data,
            ContentType='text/csv'
        )
        logging.info("✅ Actualizado: data/ofertas_latest.csv")
        
        # URL pública
        public_url = f"https://{S3_BUCKET}.s3.{S3_REGION}.amazonaws.com/data/ofertas_latest.csv"
        logging.info(f"🔗 URL pública: {public_url}")
        
        return True
        
    except Exception as e:
        logging.error(f"❌ Error subiendo a S3: {str(e)}")
        return False


# ============================================================================
# MAIN
# ============================================================================

def main():
    """
    Función principal que orquesta el proceso completo de scraping.
    
    Flujo:
        1. Obtener URLs de ofertas por cada carrera
        2. Extraer detalles de cada oferta
        3. Consolidar en DataFrame
        4. Guardar localmente
        5. Subir a S3
        6. Generar estadísticas
    """
    logging.info("=" * 80)
    logging.info("INICIANDO SCRAPING DE OFERTAS LABORALES")
    logging.info("=" * 80)
    
    todas_ofertas = []
    
    # Iterar por cada carrera configurada
    for carrera in ['sistemas', 'psicologia', 'administracion']:
        # Obtener URLs de ofertas
        ofertas_links = obtener_ofertas_por_carrera(carrera, max_ofertas=50)
        
        # Extraer detalles de cada oferta
        for link_data in ofertas_links:
            detalles = extraer_detalles(link_data['url'], carrera)
            if detalles:
                todas_ofertas.append(detalles)
            
            # Delay para no sobrecargar el servidor
            time.sleep(DELAY_SECONDS)
    
    # Validar resultados
    if not todas_ofertas:
        logging.error("❌ No se encontraron ofertas")
        sys.exit(1)
    
    # Crear DataFrame
    df = pd.DataFrame(todas_ofertas)
    
    # Estadísticas
    logging.info("=" * 80)
    logging.info(f"✅ Total ofertas extraídas: {len(df)}")
    logging.info(f"📊 Empresas únicas: {df['empresa'].nunique()}")
    logging.info(f"📈 Distribución por carrera:")
    logging.info(f"\n{df['carrera_filtrada'].value_counts()}")
    logging.info("=" * 80)
    
    # Guardar localmente
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    local_file = os.path.expanduser(f'~/ofertas_{timestamp}.csv')
    df.to_csv(local_file, index=False, encoding='utf-8-sig')
    logging.info(f"💾 Guardado localmente: {local_file}")
    
    # Subir a S3
    if upload_to_s3(df, timestamp):
        logging.info("✅ SCRAPING COMPLETADO EXITOSAMENTE")
        return 0
    else:
        logging.error("❌ Error subiendo a S3")
        return 1


if __name__ == "__main__":
    sys.exit(main())