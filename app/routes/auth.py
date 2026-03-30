from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity
from werkzeug.security import generate_password_hash, check_password_hash
from mysql.connector import Error

from app.db.connection import create_db_connection, execute_query, fetch_query
from app.utils.auth_helpers import is_user_system_admin

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/register', methods=['POST'])
@jwt_required(optional=True)
def register():
    """
    Registra um novo usuário ou administrador. (Ponto 1.1)
    O primeiro admin pode ser registrado sem autenticação.
    """
    conn = None
    try:
        data = request.get_json()
        cpf = data.get('cpf')
        nome = data.get('nome')
        email = data.get('email')
        senha = data.get('senha')
        is_system_admin_request = data.get('is_system_admin', False)

        if not all([cpf, nome, email, senha]):
            return jsonify({"success": False, "message": "Todos os campos (cpf, nome, email, senha) são obrigatórios."}), 400

        hashed_password = generate_password_hash(senha)

        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        existing_user = fetch_query(
            conn,
            "SELECT id_usuario FROM usuario WHERE cpf = %s OR email = %s",
            (cpf, email),
            fetchone=True
        )
        if existing_user:
            return jsonify({"success": False, "message": "CPF ou email já cadastrados."}), 409

        is_system_admin_to_save = False

        if is_system_admin_request:
            admin_count_data = fetch_query(
                conn,
                "SELECT COUNT(*) as admin_count FROM usuario WHERE is_system_admin = TRUE",
                fetchone=True
            )
            admin_count = admin_count_data['admin_count'] if admin_count_data else 0

            if admin_count == 0:
                is_system_admin_to_save = True
            else:
                current_user_id = get_jwt_identity()
                if not current_user_id:
                    return jsonify({"success": False, "message": "Para registrar um administrador, você deve estar logado como um administrador existente."}), 401
                if is_user_system_admin(int(current_user_id)):
                    is_system_admin_to_save = True
                else:
                    return jsonify({"success": False, "message": "Apenas administradores existentes podem registrar novos administradores do sistema."}), 403

        user_id = execute_query(
            conn,
            "INSERT INTO usuario (cpf, nome, email, senha_hash, ativo, is_system_admin) VALUES (%s, %s, %s, %s, TRUE, %s)",
            (cpf, nome, email, hashed_password, is_system_admin_to_save)
        )

        if user_id:
            return jsonify({"success": True, "data": {"user_id": user_id, "message": "Usuário registrado com sucesso."}}), 201
        return jsonify({"success": False, "message": "Falha ao registrar usuário."}), 500

    except Error as e:
        print(f"[Auth] Erro no registro (MySQL): {e}")
        return jsonify({"success": False, "message": f"Erro interno no registro: {e}"}), 500
    except Exception as e:
        print(f"[Auth] Erro inesperado no registro: {e}")
        return jsonify({"success": False, "message": f"Erro inesperado: {e}"}), 500
    finally:
        if conn:
            conn.close()


@auth_bp.route('/login', methods=['POST'])
def login():
    """Autentica um usuário e retorna um token JWT."""
    conn = None
    try:
        data = request.get_json()
        email_cpf = data.get('email_cpf')
        senha = data.get('senha')

        if not all([email_cpf, senha]):
            return jsonify({"success": False, "message": "Email/CPF e senha são obrigatórios."}), 400

        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        user = fetch_query(
            conn,
            "SELECT id_usuario, nome, senha_hash, ativo, is_system_admin FROM usuario WHERE email = %s OR cpf = %s",
            (email_cpf, email_cpf),
            fetchone=True
        )

        if not user or not check_password_hash(user['senha_hash'], senha):
            return jsonify({"success": False, "message": "Credenciais inválidas."}), 401

        if not user['ativo']:
            return jsonify({"success": False, "message": "Sua conta está inativa. Por favor, contate um administrador."}), 403

        access_token = create_access_token(identity=str(user['id_usuario']))
        return jsonify({
            "success": True,
            "data": {
                "access_token": access_token,
                "user_id": user['id_usuario'],
                "user_name": user['nome'],
                "is_system_admin": user['is_system_admin']
            }
        }), 200

    except Error as e:
        print(f"[Auth] Erro no login (MySQL): {e}")
        return jsonify({"success": False, "message": f"Erro interno no login: {e}"}), 500
    except Exception as e:
        print(f"[Auth] Erro inesperado no login: {e}")
        return jsonify({"success": False, "message": f"Erro inesperado: {e}"}), 500
    finally:
        if conn:
            conn.close()


@auth_bp.route('/protected', methods=['GET'])
@jwt_required()
def protected():
    """Rota de teste protegida por JWT."""
    current_user_id = get_jwt_identity()
    return jsonify({
        "success": True,
        "message": f"Bem-vindo! Você acessou uma rota protegida. Seu ID de usuário é: {current_user_id}"
    }), 200
