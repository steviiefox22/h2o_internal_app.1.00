# H2O Unificado

Estrutura única para Linux com um único processo Flask, blueprints internos e banco PostgreSQL.

## O que foi consolidado

Este pacote unifica:
- Portal e autenticação
- Produtividade dos projetistas
- Controle de boletos
- Controle de montagens
- Controle de entregas
- Assistências técnicas

## Principais mudanças

- Elimina o antigo gateway por portas e junta tudo em uma aplicação só.
- Troca o acesso espalhado a `sqlite3` por uma camada única com SQLAlchemy.
- Permite rodar em PostgreSQL no Linux.
- Mantém fallback para SQLite apenas para desenvolvimento local, se `DATABASE_URL` não for definido.
- Remove dependências presas ao Windows, como caminho fixo de logo.

## Requisitos

- Python 3.11+
- PostgreSQL 14+
- Ambiente virtual Python

## Instalação no Linux

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip postgresql postgresql-contrib nginx

sudo -u postgres psql -c "CREATE DATABASE h2o_unificado;"
sudo -u postgres psql -c "CREATE USER h2o_app WITH PASSWORD 'troque-esta-senha';"
sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE h2o_unificado TO h2o_app;"
```

```bash
cd /opt
sudo mkdir -p h2o-unificado
sudo chown $USER:$USER h2o-unificado
cd h2o-unificado
```

Copie os arquivos para esse diretório e depois:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

Edite o `.env`:

```env
SECRET_KEY=uma-chave-grande-e-segura
DATABASE_URL=postgresql+psycopg://h2o_app:troque-esta-senha@localhost:5432/h2o_unificado
DEFAULT_ADMIN_USERNAME=admin
DEFAULT_ADMIN_PASSWORD=TroqueAgora123!
HOST=0.0.0.0
PORT=8000
H2O_LOGO_PATH=/opt/h2o-unificado/app/static/logo_h2o.png
```

## Executar

### Modo simples

```bash
source .venv/bin/activate
python run.py
```

### Produção com Gunicorn

```bash
source .venv/bin/activate
gunicorn -w 4 -b 0.0.0.0:8000 "run:app"
```

## systemd

Arquivo exemplo em `deploy/h2o-unificado.service`.

## Nginx

Arquivo exemplo em `deploy/nginx-h2o-unificado.conf`.

## Migração SQLite -> PostgreSQL

Este pacote inclui `migrate_sqlite_to_postgres.py`.

Exemplo:

```bash
source .venv/bin/activate
python migrate_sqlite_to_postgres.py \
  --database-url "postgresql+psycopg://h2o_app:troque-esta-senha@localhost:5432/h2o_unificado" \
  --gateway-db /caminho/gateway.db \
  --produtividade-db /caminho/produtividade.db \
  --boletos-db /caminho/boletos.db \
  --montagens-db /caminho/montagens.db \
  --entregas-db /caminho/entregas.db \
  --assistencias-db /caminho/assistencias_h2o.db \
  --truncate
```

### O que o migrador faz

- Cria as tabelas no destino, se ainda não existirem.
- Importa usuários do gateway para `users` com hash de senha.
- Importa registros de produtividade, boletos, montagens, entregas e assistências.
- Preserva IDs quando possível.
- Reajusta sequências do PostgreSQL no final.

## Observações importantes

- Troque a senha padrão do administrador depois do primeiro login.
- O layout foi padronizado. A função principal foi preservada, mas não repliquei 100% do HTML antigo.
- Para migrar dados reais, você precisa apontar o script para os arquivos `.db` SQLite originais.
