"""
Ejemplos de Queries - DynamoDB
===============================

Colección de queries comunes para ofertas_activas.
"""

import boto3
from boto3.dynamodb.conditions import Key, Attr

dynamodb = boto3.resource('dynamodb', region_name='us-east-1')
table = dynamodb.Table('ofertas_activas')

# ===========================================
# QUERY 1: Todas las ofertas de una carrera
# ===========================================
response = table.query(
    KeyConditionExpression=Key('carrera').eq('sistemas')
)
print(f"Total ofertas sistemas: {response['Count']}")

# ===========================================
# QUERY 2: Ofertas recientes (último mes)
# ===========================================
response = table.query(
    KeyConditionExpression=Key('carrera').eq('sistemas') & Key('fecha_scraping').gte('2025-11-01')
)
print(f"Ofertas noviembre: {response['Count']}")

# ===========================================
# QUERY 3: Ofertas de una empresa (GSI)
# ===========================================
response = table.query(
    IndexName='GSI_EMPRESA',
    KeyConditionExpression=Key('empresa').eq('CENCOSUD')
)
print(f"Ofertas CENCOSUD: {response['Count']}")

# ===========================================
# QUERY 4: Filtrar por subvención mínima
# ===========================================
response = table.query(
    KeyConditionExpression=Key('carrera').eq('sistemas'),
    FilterExpression=Attr('subvencion_num').gte(1500)
)
print(f"Ofertas con subvención >= S/. 1500: {response['Count']}")

# ===========================================
# QUERY 5: Buscar por distrito
# ===========================================
response = table.query(
    KeyConditionExpression=Key('carrera').eq('sistemas'),
    FilterExpression=Attr('distrito').eq('san_isidro')
)
print(f"Ofertas en San Isidro: {response['Count']}")