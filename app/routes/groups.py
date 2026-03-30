from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from mysql.connector import Error

from app.db.connection import create_db_connection, execute_query, fetch_query
from app.utils.auth_helpers import is_user_system_admin, is_user_group_admin

groups_bp = Blueprint('groups', __name__)


@groups_bp.route('/groups/create', methods=['POST'])
@jwt_required()
def create_group():
    """
    Cria um novo grupo e define o criador como administrador. (Ponto 1.2)
    """
    conn = None
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()
        nome_grupo = data.get('nome_grupo')
        descricao = data.get('descricao')

        if not nome_grupo:
            return jsonify({"success": False, "message": "O nome do grupo é obrigatório."}), 400

        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        group_id = execute_query(
            conn,
            "INSERT INTO grupo (nome_grupo, criador_usuario_id, descricao, ativo) VALUES (%s, %s, %s, TRUE)",
            (nome_grupo, int(current_user_id), descricao)
        )
        if not group_id:
            return jsonify({"success": False, "message": "Falha ao criar o grupo."}), 500

        member_added = execute_query(
            conn,
            "INSERT INTO membro_grupo (usuario_id, grupo_id, is_group_admin) VALUES (%s, %s, TRUE)",
            (int(current_user_id), group_id)
        )
        if not member_added:
            execute_query(conn, "DELETE FROM grupo WHERE id_grupo = %s", (group_id,))
            return jsonify({"success": False, "message": "Grupo criado, mas falha ao adicionar o criador como administrador."}), 500

        return jsonify({"success": True, "data": {"id_grupo": group_id, "message": "Grupo criado com sucesso e você foi adicionado como administrador!"}}), 201

    except Error as e:
        print(f"[Groups] Erro ao criar grupo: {e}")
        if conn:
            conn.rollback()
        return jsonify({"success": False, "message": f"Erro interno ao criar grupo: {e}"}), 500
    finally:
        if conn:
            conn.close()


@groups_bp.route('/groups/<int:group_id>/add_member', methods=['POST'])
@jwt_required()
def add_group_member(group_id):
    """
    Adiciona um novo membro a um grupo. (Ponto 1.3)
    Somente administradores do grupo podem adicionar.
    """
    conn = None
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()
        user_id_to_add = data.get('user_id')

        if not user_id_to_add:
            return jsonify({"success": False, "message": "O ID do usuário a ser adicionado é obrigatório."}), 400

        if not is_user_group_admin(int(current_user_id), group_id):
            return jsonify({"success": False, "message": "Apenas administradores do grupo podem adicionar membros."}), 403

        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        group = fetch_query(conn, "SELECT 1 FROM grupo WHERE id_grupo = %s AND ativo = TRUE", (group_id,), fetchone=True)
        if not group:
            return jsonify({"success": False, "message": "Grupo não encontrado ou inativo."}), 404

        user = fetch_query(conn, "SELECT 1 FROM usuario WHERE id_usuario = %s AND ativo = TRUE", (user_id_to_add,), fetchone=True)
        if not user:
            return jsonify({"success": False, "message": "Usuário a ser adicionado não encontrado ou inativo."}), 404

        already = fetch_query(conn, "SELECT 1 FROM membro_grupo WHERE usuario_id = %s AND grupo_id = %s", (user_id_to_add, group_id), fetchone=True)
        if already:
            return jsonify({"success": False, "message": "Usuário já é membro deste grupo."}), 409

        execute_query(conn, "INSERT INTO membro_grupo (usuario_id, grupo_id, is_group_admin) VALUES (%s, %s, FALSE)", (user_id_to_add, group_id))
        return jsonify({"success": True, "message": "Membro adicionado ao grupo com sucesso!"}), 200

    except Error as e:
        print(f"[Groups] Erro ao adicionar membro: {e}")
        return jsonify({"success": False, "message": f"Erro interno ao adicionar membro ao grupo: {e}"}), 500
    finally:
        if conn:
            conn.close()


@groups_bp.route('/groups/<int:group_id>/members', methods=['GET'])
@jwt_required()
def get_group_members(group_id):
    """Lista os membros de um grupo específico."""
    conn = None
    try:
        current_user_id = get_jwt_identity()
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        group = fetch_query(conn, "SELECT 1 FROM grupo WHERE id_grupo = %s AND ativo = TRUE", (group_id,), fetchone=True)
        if not group:
            return jsonify({"success": False, "message": "Grupo não encontrado ou inativo."}), 404

        is_member = fetch_query(conn, "SELECT 1 FROM membro_grupo WHERE usuario_id = %s AND grupo_id = %s", (int(current_user_id), group_id), fetchone=True)
        if not is_member:
            return jsonify({"success": False, "message": "Você não é membro deste grupo e não pode listar seus membros."}), 403

        members = fetch_query(
            conn,
            """
            SELECT u.id_usuario, u.nome, u.email, mg.is_group_admin
            FROM usuario u
            JOIN membro_grupo mg ON u.id_usuario = mg.usuario_id
            WHERE mg.grupo_id = %s AND u.ativo = TRUE
            ORDER BY u.nome
            """,
            (group_id,)
        )
        return jsonify({"success": True, "data": members or []}), 200

    except Error as e:
        print(f"[Groups] Erro ao listar membros: {e}")
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@groups_bp.route('/my_groups', methods=['GET'])
@jwt_required()
def get_my_groups():
    """Lista todos os grupos dos quais o usuário logado é membro."""
    conn = None
    try:
        current_user_id = get_jwt_identity()
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        groups = fetch_query(
            conn,
            """
            SELECT g.id_grupo, g.nome_grupo, g.descricao, mg.is_group_admin
            FROM grupo g
            JOIN membro_grupo mg ON g.id_grupo = mg.grupo_id
            WHERE mg.usuario_id = %s AND g.ativo = TRUE
            ORDER BY g.nome_grupo
            """,
            (int(current_user_id),)
        )
        return jsonify({"success": True, "data": groups or []}), 200

    except Error as e:
        print(f"[Groups] Erro ao listar meus grupos: {e}")
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@groups_bp.route('/groups/<int:group_id>/leave', methods=['DELETE'])
@jwt_required()
def leave_group(group_id):
    """
    Permite que um usuário saia de um grupo.
    O usuário não pode sair se for o único administrador.
    """
    conn = None
    try:
        current_user_id = get_jwt_identity()
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        group = fetch_query(conn, "SELECT 1 FROM grupo WHERE id_grupo = %s AND ativo = TRUE", (group_id,), fetchone=True)
        if not group:
            return jsonify({"success": False, "message": "Grupo não encontrado ou inativo."}), 404

        member = fetch_query(conn, "SELECT is_group_admin FROM membro_grupo WHERE usuario_id = %s AND grupo_id = %s", (int(current_user_id), group_id), fetchone=True)
        if not member:
            return jsonify({"success": False, "message": "Você não é membro deste grupo."}), 403

        if member['is_group_admin']:
            admin_count = fetch_query(conn, "SELECT COUNT(*) as c FROM membro_grupo WHERE grupo_id = %s AND is_group_admin = TRUE", (group_id,), fetchone=True)
            if admin_count and admin_count['c'] == 1:
                return jsonify({"success": False, "message": "Você é o único administrador. Transfira a administração antes de sair."}), 403

        execute_query(conn, "DELETE FROM membro_grupo WHERE usuario_id = %s AND grupo_id = %s", (int(current_user_id), group_id))
        return jsonify({"success": True, "message": "Você saiu do grupo com sucesso!"}), 200

    except Error as e:
        print(f"[Groups] Erro ao sair do grupo: {e}")
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@groups_bp.route('/groups/<int:group_id>/remove_member', methods=['DELETE'])
@jwt_required()
def remove_group_member(group_id):
    """
    Permite que um administrador do grupo remova um membro.
    """
    conn = None
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()
        user_id_to_remove = int(data.get('user_id', 0))

        if not user_id_to_remove:
            return jsonify({"success": False, "message": "O ID do usuário a ser removido é obrigatório."}), 400

        if not is_user_group_admin(int(current_user_id), group_id):
            return jsonify({"success": False, "message": "Apenas administradores do grupo podem remover membros."}), 403

        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        group = fetch_query(conn, "SELECT 1 FROM grupo WHERE id_grupo = %s AND ativo = TRUE", (group_id,), fetchone=True)
        if not group:
            return jsonify({"success": False, "message": "Grupo não encontrado ou inativo."}), 404

        member_info = fetch_query(conn, "SELECT is_group_admin FROM membro_grupo WHERE usuario_id = %s AND grupo_id = %s", (user_id_to_remove, group_id), fetchone=True)
        if not member_info:
            return jsonify({"success": False, "message": "O usuário especificado não é membro deste grupo."}), 404

        if int(current_user_id) == user_id_to_remove and member_info['is_group_admin']:
            admin_count = fetch_query(conn, "SELECT COUNT(*) as c FROM membro_grupo WHERE grupo_id = %s AND is_group_admin = TRUE", (group_id,), fetchone=True)
            if admin_count and admin_count['c'] == 1:
                return jsonify({"success": False, "message": "Você é o único administrador. Transfira a administração antes de se remover."}), 403

        execute_query(conn, "DELETE FROM membro_grupo WHERE usuario_id = %s AND grupo_id = %s", (user_id_to_remove, group_id))
        return jsonify({"success": True, "message": f"Usuário {user_id_to_remove} removido do grupo {group_id} com sucesso!"}), 200

    except Error as e:
        print(f"[Groups] Erro ao remover membro: {e}")
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@groups_bp.route('/groups/<int:group_id>/delete', methods=['DELETE'])
@jwt_required()
def delete_group(group_id):
    """
    Deleta um grupo e seus dados. (Ponto 1.12)
    Somente administradores do grupo ou do sistema podem excluir.
    """
    conn = None
    try:
        current_user_id = get_jwt_identity()
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        group = fetch_query(conn, "SELECT 1 FROM grupo WHERE id_grupo = %s", (group_id,), fetchone=True)
        if not group:
            return jsonify({"success": False, "message": "Grupo não encontrado."}), 404

        if not is_user_group_admin(int(current_user_id), group_id) and not is_user_system_admin(int(current_user_id)):
            return jsonify({"success": False, "message": "Apenas administradores do grupo ou do sistema podem excluir este grupo."}), 403

        execute_query(conn, "DELETE FROM mensagem WHERE grupo_id = %s", (group_id,))
        execute_query(conn, "DELETE FROM membro_grupo WHERE grupo_id = %s", (group_id,))
        execute_query(conn, "DELETE FROM grupo WHERE id_grupo = %s", (group_id,))

        return jsonify({"success": True, "message": "Grupo e seus dados relacionados excluídos com sucesso!"}), 200

    except Error as e:
        print(f"[Groups] Erro ao deletar grupo: {e}")
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()
