from datetime import datetime

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from mysql.connector import Error

from app.db.connection import create_db_connection, execute_query, fetch_query
from app.utils.auth_helpers import is_user_system_admin

users_bp = Blueprint('users', __name__)


@users_bp.route('/users', methods=['GET'])
@jwt_required()
def get_users():
    """
    Lista todos os usuários do sistema.
    Somente administradores do sistema podem acessar.
    """
    current_user_id = get_jwt_identity()
    if not is_user_system_admin(int(current_user_id)):
        return jsonify({"success": False, "message": "Acesso negado. Apenas administradores do sistema podem listar todos os usuários."}), 403

    conn = None
    try:
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        users = fetch_query(conn, "SELECT id_usuario, cpf, nome, email, ativo, is_system_admin FROM usuario ORDER BY nome")
        return jsonify({"success": True, "data": users or []}), 200

    except Error as e:
        print(f"[Users] Erro ao listar usuários: {e}")
        return jsonify({"success": False, "message": f"Erro interno ao listar usuários: {e}"}), 500
    finally:
        if conn:
            conn.close()


@users_bp.route('/users/search', methods=['GET'])
@jwt_required()
def search_users():
    """
    Pesquisa usuários por nome ou CPF.
    Acessível a qualquer usuário autenticado.
    """
    conn = None
    try:
        current_user_id = get_jwt_identity()
        query_param = request.args.get('query', '').strip()

        if not query_param:
            return jsonify({"success": False, "message": "Parâmetro de busca 'query' é obrigatório."}), 400

        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        users = fetch_query(
            conn,
            """
            SELECT id_usuario, nome, email, cpf
            FROM usuario
            WHERE ativo = TRUE
              AND id_usuario != %s
              AND (nome LIKE %s OR cpf LIKE %s)
            ORDER BY nome
            """,
            (int(current_user_id), f"%{query_param}%", f"%{query_param}%")
        )

        return jsonify({"success": True, "data": users or []}), 200

    except Error as e:
        print(f"[Users] Erro ao pesquisar usuários: {e}")
        return jsonify({"success": False, "message": f"Erro interno ao pesquisar usuários: {e}"}), 500
    finally:
        if conn:
            conn.close()


@users_bp.route('/users/<int:user_id>/set_active_status', methods=['POST'])
@jwt_required()
def set_user_active_status(user_id):
    """
    Permite que um administrador ative ou inative um usuário. (Ponto 1.12)
    """
    conn = None
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()
        new_status = data.get('ativo')

        if new_status is None or not isinstance(new_status, bool):
            return jsonify({"success": False, "message": "O novo status 'ativo' (true/false) é obrigatório."}), 400

        if not is_user_system_admin(int(current_user_id)):
            return jsonify({"success": False, "message": "Acesso negado. Apenas administradores do sistema podem alterar o status de usuários."}), 403

        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        target_user = fetch_query(conn, "SELECT 1 FROM usuario WHERE id_usuario = %s", (user_id,), fetchone=True)
        if not target_user:
            return jsonify({"success": False, "message": "Usuário não encontrado."}), 404

        if int(current_user_id) == user_id and not new_status:
            return jsonify({"success": False, "message": "Um administrador não pode desativar a si mesmo."}), 403

        updated = execute_query(conn, "UPDATE usuario SET ativo = %s WHERE id_usuario = %s", (new_status, user_id))
        if updated:
            action = "ativado" if new_status else "inativado"
            return jsonify({"success": True, "message": f"Usuário {user_id} {action} com sucesso!"}), 200
        return jsonify({"success": False, "message": "Falha ao alterar o status do usuário."}), 500

    except Error as e:
        print(f"[Users] Erro ao alterar status: {e}")
        return jsonify({"success": False, "message": f"Erro interno ao alterar status do usuário: {e}"}), 500
    finally:
        if conn:
            conn.close()


@users_bp.route('/users/<int:user_id>/block', methods=['POST'])
@jwt_required()
def block_user(user_id):
    """Permite que um usuário bloqueie outro."""
    conn = None
    try:
        current_user_id = get_jwt_identity()

        if int(current_user_id) == user_id:
            return jsonify({"success": False, "message": "Você não pode bloquear a si mesmo."}), 400

        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        target = fetch_query(conn, "SELECT 1 FROM usuario WHERE id_usuario = %s AND ativo = TRUE", (user_id,), fetchone=True)
        if not target:
            return jsonify({"success": False, "message": "Usuário a ser bloqueado não encontrado ou inativo."}), 404

        existing = fetch_query(
            conn,
            "SELECT 1 FROM bloqueio_usuario WHERE bloqueador_id = %s AND bloqueado_id = %s",
            (int(current_user_id), user_id),
            fetchone=True
        )
        if existing:
            return jsonify({"success": False, "message": "Este usuário já está bloqueado por você."}), 409

        added = execute_query(
            conn,
            "INSERT INTO bloqueio_usuario (bloqueador_id, bloqueado_id) VALUES (%s, %s)",
            (int(current_user_id), user_id)
        )
        if added:
            return jsonify({"success": True, "message": f"Usuário {user_id} bloqueado com sucesso!"}), 201
        return jsonify({"success": False, "message": "Falha ao bloquear usuário."}), 500

    except Error as e:
        print(f"[Users] Erro ao bloquear usuário: {e}")
        return jsonify({"success": False, "message": f"Erro interno ao bloquear usuário: {e}"}), 500
    finally:
        if conn:
            conn.close()


@users_bp.route('/users/<int:user_id>/unblock', methods=['DELETE'])
@jwt_required()
def unblock_user(user_id):
    """Permite que um usuário desbloqueie outro."""
    conn = None
    try:
        current_user_id = get_jwt_identity()
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        existing = fetch_query(
            conn,
            "SELECT 1 FROM bloqueio_usuario WHERE bloqueador_id = %s AND bloqueado_id = %s",
            (int(current_user_id), user_id),
            fetchone=True
        )
        if not existing:
            return jsonify({"success": False, "message": "Este usuário não está bloqueado por você."}), 404

        removed = execute_query(
            conn,
            "DELETE FROM bloqueio_usuario WHERE bloqueador_id = %s AND bloqueado_id = %s",
            (int(current_user_id), user_id)
        )
        if removed:
            return jsonify({"success": True, "message": f"Usuário {user_id} desbloqueado com sucesso!"}), 200
        return jsonify({"success": False, "message": "Falha ao desbloquear usuário."}), 500

    except Error as e:
        print(f"[Users] Erro ao desbloquear usuário: {e}")
        return jsonify({"success": False, "message": f"Erro interno ao desbloquear usuário: {e}"}), 500
    finally:
        if conn:
            conn.close()


@users_bp.route('/users/blocked', methods=['GET'])
@jwt_required()
def get_blocked_users():
    """Lista todos os usuários bloqueados pelo usuário logado."""
    conn = None
    try:
        current_user_id = get_jwt_identity()
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        blocked = fetch_query(
            conn,
            """
            SELECT bu.bloqueado_id, u.nome, u.email, bu.data_bloqueio
            FROM bloqueio_usuario bu
            JOIN usuario u ON bu.bloqueado_id = u.id_usuario
            WHERE bu.bloqueador_id = %s
            ORDER BY bu.data_bloqueio DESC
            """,
            (int(current_user_id),)
        )

        if blocked:
            for user in blocked:
                if isinstance(user.get('data_bloqueio'), datetime):
                    user['data_bloqueio'] = user['data_bloqueio'].isoformat()
            return jsonify({"success": True, "data": blocked}), 200

        return jsonify({"success": True, "data": [], "message": "Você não bloqueou nenhum usuário."}), 200

    except Error as e:
        print(f"[Users] Erro ao listar bloqueados: {e}")
        return jsonify({"success": False, "message": f"Erro interno ao listar usuários bloqueados: {e}"}), 500
    finally:
        if conn:
            conn.close()
