# 🛠️ Guía de Instalación y Configuración

Esta guía detalla los pasos para replicar el proyecto desde cero en AWS.

---

## 📋 Prerrequisitos

### Software Local
- **AWS CLI 2.x**: [Instalación](https://aws.amazon.com/cli/)
- **Python 3.10+**: [Descargar](https://www.python.org/downloads/)
- **Docker**: [Instalar](https://docs.docker.com/get-docker/) (solo para Cassandra)
- **Git**: Para clonar el repositorio

### Credenciales AWS
- Cuenta AWS (AWS Educate, Free Tier, o cuenta regular)
- Usuario IAM con permisos:
  - EC2 (FullAccess)
  - S3 (FullAccess)
  - DynamoDB (FullAccess)
  - IAM (ReadOnly para roles)

---

## 🚀 Instalación Paso a Paso

### PASO 1: Clonar Repositorio
```bash
git clone https://github.com/cesarsanco-ai/pipeline-analytics-scraping-aws
cd scraping-deploy-aws
```

---

### PASO 2: Configurar AWS CLI
```bash
# Configurar credenciales
aws configure

# Ingresar:
# - AWS Access Key ID
# - AWS Secret Access Key
# - Default region: us-east-1
# - Default output format: json

# Verificar configuración
aws sts get-caller-identity
```

**Output esperado**:
```json
{
    "UserId": "AIDAXXXXXXXXX",
    "Account": "123456789012",
    "Arn": "arn:aws:iam::123456789012:user/tu-usuario"
}
```

---

### PASO 3: Instalar Dependencias Python
```bash
# Crear entorno virtual (opcional pero recomendado)
python3 -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate   # Windows

# Instalar dependencias
pip install -r config/requirements.txt

# Verificar instalación
python3 -c "import boto3, pandas, requests; print('✅ Todas las librerías instaladas')"
```

---

### PASO 4: Crear Bucket S3
```bash
# Configurar variables
export BUCKET_NAME="practicas-scraping-$(date +%s)"
export AWS_REGION="us-east-1"

# Crear bucket
aws s3 mb s3://$BUCKET_NAME --region $AWS_REGION

# Crear estructura de carpetas
aws s3api put-object --bucket $BUCKET_NAME --key raw/
aws s3api put-object --bucket $BUCKET_NAME --key processed/
aws s3api put-object --bucket $BUCKET_NAME --key scripts/
aws s3api put-object --bucket $BUCKET_NAME --key data/
aws s3api put-object --bucket $BUCKET_NAME --key docs/
aws s3api put-object --bucket $BUCKET_NAME --key logs/

# Configurar política pública para Power BI
cat > bucket-policy.json << EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "PublicReadForDataFolder",
      "Effect": "Allow",
      "Principal": "*",
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::$BUCKET_NAME/data/*"
    }
  ]
}
EOF

aws s3api put-bucket-policy --bucket $BUCKET_NAME --policy file://bucket-policy.json

echo "✅ Bucket creado: s3://$BUCKET_NAME"
```

---

### PASO 5: Crear Tabla DynamoDB
```bash
# Usar el schema del repositorio
aws dynamodb create-table \
  --cli-input-json file://sql/dynamodb/create_table.json \
  --region $AWS_REGION

# Verificar creación
aws dynamodb describe-table \
  --table-name ofertas_activas \
  --region $AWS_REGION \
  --query 'Table.TableStatus'
```

**Output esperado**: `"ACTIVE"`

---

### PASO 6: Lanzar EC2 y Configurar Cassandra

#### 6.1 Lanzar instancia EC2
```bash
# Crear key pair
aws ec2 create-key-pair \
  --key-name ofertas-key \
  --query 'KeyMaterial' \
  --output text > ~/.ssh/ofertas-key.pem

chmod 400 ~/.ssh/ofertas-key.pem

# Lanzar instancia
aws ec2 run-instances \
  --image-id ami-0c55b159cbfafe1f0 \
  --instance-type t3.medium \
  --key-name ofertas-key \
  --security-groups default \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=ofertas-ec2}]'

# Obtener IP pública (esperar 2 minutos)
export EC2_IP=$(aws ec2 describe-instances \
  --filters "Name=tag:Name,Values=ofertas-ec2" "Name=instance-state-name,Values=running" \
  --query 'Reservations[0].Instances[0].PublicIpAddress' \
  --output text)

echo "EC2 IP: $EC2_IP"
```

#### 6.2 Conectar y configurar EC2
```bash
# Conectar por SSH
ssh -i ~/.ssh/ofertas-key.pem ubuntu@$EC2_IP

# En la EC2, ejecutar:
sudo apt update && sudo apt upgrade -y
sudo apt install -y docker.io python3-pip
sudo usermod -aG docker ubuntu

# Reconectar para aplicar cambios de grupo
exit
ssh -i ~/.ssh/ofertas-key.pem ubuntu@$EC2_IP
```

#### 6.3 Instalar Cassandra en Docker
```bash
# Crear directorio de datos
mkdir -p ~/cassandra-data

# Lanzar container
docker run -d \
  --name cassandra-ofertas \
  -p 9042:9042 \
  -v ~/cassandra-data:/var/lib/cassandra \
  -e CASSANDRA_CLUSTER_NAME=OfertasCluster \
  --restart unless-stopped \
  cassandra:4.0

# Esperar 60 segundos para que Cassandra arranque
sleep 60

# Verificar
docker exec cassandra-ofertas nodetool status
```

**Output esperado**: `UN  127.0.0.1  ...` (UN = Up Normal)

#### 6.4 Crear schema de Cassandra
```bash
# Copiar schema desde repositorio local a EC2
scp -i ~/.ssh/ofertas-key.pem sql/cassandra/schema.cql ubuntu@$EC2_IP:~/

# En EC2, ejecutar:
docker exec -i cassandra-ofertas cqlsh < schema.cql

# Verificar
docker exec cassandra-ofertas cqlsh -e "DESCRIBE mercado_laboral;"
```

---

### PASO 7: Transferir Scripts a EC2
```bash
# Desde tu máquina local
scp -i ~/.ssh/ofertas-key.pem -r scripts/ ubuntu@$EC2_IP:~/

# Instalar dependencias en EC2
ssh -i ~/.ssh/ofertas-key.pem ubuntu@$EC2_IP << 'EOF'
pip3 install beautifulsoup4 requests pandas boto3 cassandra-driver lxml --break-system-packages
EOF
```

---

### PASO 8: Configurar Variables de Entorno en EC2
```bash
ssh -i ~/.ssh/ofertas-key.pem ubuntu@$EC2_IP

# Crear archivo de configuración
cat >> ~/.bashrc << EOF
export S3_BUCKET="$BUCKET_NAME"
export AWS_REGION="us-east-1"
export DYNAMODB_TABLE="ofertas_activas"
EOF

source ~/.bashrc
```

---

## ✅ Verificación de Instalación

### Test 1: S3 Bucket
```bash
aws s3 ls s3://$BUCKET_NAME/
```
**Esperado**: Lista de carpetas (raw/, processed/, etc.)

### Test 2: DynamoDB
```bash
aws dynamodb describe-table --table-name ofertas_activas --query 'Table.TableStatus'
```
**Esperado**: `"ACTIVE"`

### Test 3: Cassandra
```bash
ssh -i ~/.ssh/ofertas-key.pem ubuntu@$EC2_IP "docker exec cassandra-ofertas cqlsh -e 'DESCRIBE KEYSPACES;'"
```
**Esperado**: Debe incluir `mercado_laboral`

---

## 🎯 Ejecución del Pipeline

### Desde EC2
```bash
# Conectar a EC2
ssh -i ~/.ssh/ofertas-key.pem ubuntu@$EC2_IP

# 1. Scraping
cd ~/scripts/01_scraping
python3 scraper_aws.py
# Tiempo: ~3 minutos
# Output: JSON en S3 raw/

# 2. Procesamiento
cd ~/scripts/02_processing
python3 process_local.py
# Tiempo: ~5 segundos
# Output: CSV y JSON en S3 processed/

# 3. Carga a DynamoDB
cd ~/scripts/03_loading
python3 load_dynamodb.py
# Tiempo: ~3 segundos
# Output: 68 registros en DynamoDB

# 4. Carga a Cassandra
python3 load_cassandra.py
# Tiempo: ~5 segundos
# Output: 68 registros en Cassandra

# 5. Validación
cd ~/scripts/04_validation
python3 test_dynamodb.py
python3 test_cassandra.py
```

---

## 🧹 Limpieza de Recursos

### Eliminar recursos para no generar costos
```bash
# 1. Terminar instancia EC2
aws ec2 terminate-instances --instance-ids $(aws ec2 describe-instances \
  --filters "Name=tag:Name,Values=ofertas-ec2" \
  --query 'Reservations[0].Instances[0].InstanceId' \
  --output text)

# 2. Eliminar tabla DynamoDB (opcional)
aws dynamodb delete-table --table-name ofertas_activas

# 3. Vaciar y eliminar bucket S3
aws s3 rm s3://$BUCKET_NAME --recursive
aws s3 rb s3://$BUCKET_NAME

# 4. Eliminar key pair
aws ec2 delete-key-pair --key-name ofertas-key
rm ~/.ssh/ofertas-key.pem
```

---

## ❓ Troubleshooting

### Problema: Cassandra no arranca
```bash
# Ver logs
docker logs cassandra-ofertas

# Solución común: Esperar más tiempo (2 minutos)
docker restart cassandra-ofertas
sleep 120
```

### Problema: Error de permisos en S3
```bash
# Verificar política del bucket
aws s3api get-bucket-policy --bucket $BUCKET_NAME

# Reaplicar política pública
aws s3api put-bucket-policy --bucket $BUCKET_NAME --policy file://bucket-policy.json
```

### Problema: DynamoDB sin acceso
```bash
# Verificar permisos IAM
aws iam get-user
aws iam list-attached-user-policies --user-name TU_USUARIO
```

---
