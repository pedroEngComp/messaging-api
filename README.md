# 💬 Messaging API

API REST para um sistema de mensagens com autenticação JWT, grupos, denúncias e métricas administrativas. Desenvolvida com **Python**, **Flask** e **MySQL**.

---

## 📋 Sumário

- [Sobre o Projeto](#sobre-o-projeto)
- [Tecnologias](#tecnologias)
- [Estrutura do Projeto](#estrutura-do-projeto)
- [Como Rodar Localmente](#como-rodar-localmente)
- [Variáveis de Ambiente](#variáveis-de-ambiente)
- [Endpoints da API](#endpoints-da-api)
- [Autenticação](#autenticação)

---

## Sobre o Projeto

Sistema de mensagens que permite cadastro de usuários, envio de mensagens privadas e em grupo, bloqueio de usuários, denúncias e um painel de métricas para administradores do sistema.

**Funcionalidades principais:**
- Cadastro e autenticação de usuários via JWT
- Mensagens privadas e em grupo
- Bloqueio e desbloqueio de usuários
- Grupos com administradores e controle de membros
- Sistema de denúncias (mensagens, usuários e grupos)
- Remoção lógica de mensagens
- Métricas administrativas (engajamento, denúncias, grupos)

---

## Tecnologias

| Tecnologia | Versão | Uso |
|---|---|---|
| Python | 3.10+ | Linguagem principal |
| Flask | 3.x | Framework web |
| MySQL / MariaDB | 8.x | Banco de dados |
| Flask-JWT-Extended | 4.x | Autenticação JWT |
| mysql-connector-python | 9.x | Driver MySQL |
| Flask-CORS | 4.x | Suporte a CORS |
| python-dotenv | 1.x | Variáveis de ambiente |
| Werkzeug | 3.x | Hash de senhas |

---

## Estrutura do Projeto

```
messaging_api/
├── run.py                        # Ponto de entrada da aplicação
├── .env.example                  # Modelo de variáveis de ambiente
├── requirements.txt              # Dependências do projeto
└── app/
    ├── __init__.py               # Factory create_app() — registra blueprints
    ├── db/
    │   └── connection.py         # Conexão com MySQL e helpers de query
    ├── utils/
    │   └── auth_helpers.py       # Verificação de permissões (admin sistema/grupo)
    └── routes/
        ├── auth.py               # Rotas: /register, /login, /protected
        ├── users.py              # Rotas: /users, bloqueio, status
        ├── messages.py           # Rotas: envio, busca, edição, remoção
        ├── groups.py             # Rotas: grupos e membros
        └── denuncias_metrics.py  # Rotas: /denuncias e /metrics
```

---

## Como Rodar Localmente

### Pré-requisitos

- Python 3.10+
- MySQL ou MariaDB rodando localmente
- Git

### Passo a passo

**1. Clone o repositório**
```bash
git clone https://github.com/seu-usuario/messaging-api.git
cd messaging-api
```

**2. Crie e ative um ambiente virtual**
```bash
python -m venv venv

# Linux / macOS
source venv/bin/activate

# Windows
venv\Scripts\activate
```

**3. Instale as dependências**
```bash
pip install -r requirements.txt
```

**4. Configure as variáveis de ambiente**
```bash
cp .env.example .env
# Edite o .env com suas credenciais do MySQL e uma JWT_SECRET_KEY segura
```

**5. Crie o banco de dados**

Execute o script SQL do seu banco de dados no MySQL antes de iniciar a API.

**6. Inicie o servidor**
```bash
python run.py
```

A API estará disponível em `http://localhost:5000`.

---

## Variáveis de Ambiente

Crie um arquivo `.env` na raiz do projeto com base no `.env.example`:

```env
DB_HOST=localhost
DB_USER=seu_usuario_mysql
DB_PASSWORD=sua_senha_mysql
DB_NAME=nome_do_banco
JWT_SECRET_KEY=troque_por_uma_chave_longa_e_aleatoria
```

> ⚠️ **Nunca comite o arquivo `.env` no Git.** Ele já está incluído no `.gitignore`.

---

## Endpoints da API

### 🔐 Autenticação

| Método | Rota | Descrição | Auth |
|--------|------|-----------|------|
| POST | `/register` | Registra um novo usuário | Opcional |
| POST | `/login` | Autentica e retorna token JWT | ❌ |
| GET | `/protected` | Rota de teste protegida | ✅ |

### 👤 Usuários

| Método | Rota | Descrição | Auth |
|--------|------|-----------|------|
| GET | `/users` | Lista todos os usuários | ✅ Admin |
| GET | `/users/search?query=` | Pesquisa usuários por nome ou CPF | ✅ |
| POST | `/users/<id>/set_active_status` | Ativa ou inativa um usuário | ✅ Admin |
| POST | `/users/<id>/block` | Bloqueia um usuário | ✅ |
| DELETE | `/users/<id>/unblock` | Desbloqueia um usuário | ✅ |
| GET | `/users/blocked` | Lista usuários bloqueados pelo usuário logado | ✅ |

### 💬 Mensagens

| Método | Rota | Descrição | Auth |
|--------|------|-----------|------|
| POST | `/messages/send` | Envia mensagem privada ou para grupo | ✅ |
| GET | `/messages/private/<id>` | Histórico de mensagens privadas com outro usuário | ✅ |
| GET | `/messages/group/<id>` | Mensagens de um grupo | ✅ Membro |
| GET | `/messages/search` | Busca mensagens por filtros | ✅ |
| PUT | `/messages/<id>/edit` | Edita o conteúdo de uma mensagem | ✅ Remetente |
| DELETE | `/messages/<id>/delete` | Deleta uma mensagem fisicamente | ✅ Remetente/Admin |
| POST | `/messages/<id>/soft_remove` | Remove mensagem da caixa do usuário (lógico) | ✅ |
| POST | `/messages/auto_delete_removed` | Exclui mensagens removidas por todos os participantes | ✅ Admin |

**Parâmetros de busca em `/messages/search`:**

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `user_id` | int | Filtra por conversa privada com o usuário |
| `group_id` | int | Filtra por grupo |
| `content` | string | Busca por palavra-chave no conteúdo |
| `start_date` | string | Data inicial (formato: `AAAA-MM-DD`) |
| `end_date` | string | Data final (formato: `AAAA-MM-DD`) |

### 👥 Grupos

| Método | Rota | Descrição | Auth |
|--------|------|-----------|------|
| POST | `/groups/create` | Cria um novo grupo | ✅ |
| POST | `/groups/<id>/add_member` | Adiciona membro ao grupo | ✅ Admin Grupo |
| GET | `/groups/<id>/members` | Lista membros de um grupo | ✅ Membro |
| GET | `/my_groups` | Lista grupos do usuário logado | ✅ |
| DELETE | `/groups/<id>/leave` | Sai de um grupo | ✅ |
| DELETE | `/groups/<id>/remove_member` | Remove um membro do grupo | ✅ Admin Grupo |
| DELETE | `/groups/<id>/delete` | Exclui um grupo | ✅ Admin Grupo/Sistema |

### 🚨 Denúncias

| Método | Rota | Descrição | Auth |
|--------|------|-----------|------|
| POST | `/denuncias/report` | Envia uma denúncia | ✅ |
| GET | `/denuncias` | Lista todas as denúncias | ✅ Admin |

**Tipos de denúncia aceitos em `/denuncias/report`:**
```json
{
  "tipo_denuncia": "mensagem",
  "id_referencia": 42,
  "motivo": "conteúdo ofensivo",
  "detalhes": "descrição opcional"
}
```
> Valores válidos para `tipo_denuncia`: `"mensagem"`, `"usuario"`, `"grupo"`

### 📊 Métricas (apenas Admin do Sistema)

| Método | Rota | Descrição |
|--------|------|-----------|
| GET | `/metrics/average_messages_received` | Percentual de mensagens recebidas por usuário |
| GET | `/metrics/most_friends` | Usuários com mais contatos em conversas privadas |
| GET | `/metrics/group_member_counts` | Quantidade de membros por grupo |
| GET | `/metrics/users_with_many_denuncias` | Usuários com mais de 3 denúncias recebidas |
| GET | `/metrics/common_denuncia_motives` | Motivos de denúncia mais comuns |
| GET | `/metrics/users_in_most_groups` | Usuários participando de mais grupos |
| GET | `/metrics/longest_inactive_sender` | Usuário há mais tempo sem enviar mensagens |

---

## Autenticação

A API utiliza **JWT (JSON Web Token)**. Após o login, inclua o token no header de todas as requisições protegidas:

```
Authorization: Bearer <seu_token_jwt>
```

**Exemplo de login:**
```bash
curl -X POST http://localhost:5000/login \
  -H "Content-Type: application/json" \
  -d '{"email_cpf": "usuario@email.com", "senha": "suasenha"}'
```

**Exemplo de requisição autenticada:**
```bash
curl http://localhost:5000/my_groups \
  -H "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
```

---

## Níveis de Acesso

| Nível | Descrição |
|-------|-----------|
| Público | Rotas sem autenticação (`/login`, `/register` sem admin) |
| Usuário autenticado | Qualquer usuário com token JWT válido |
| Admin de Grupo | Usuário com `is_group_admin = TRUE` no grupo |
| Admin do Sistema | Usuário com `is_system_admin = TRUE` |

---

*Projeto desenvolvido como trabalho acadêmico de Banco de Dados — refatorado com boas práticas de modularização para portfólio.*
