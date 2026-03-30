from datetime import datetime

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from mysql.connector import Error

from app.db.connection import create_db_connection, execute_query, fetch_query
from app.utils.auth_helpers import is_user_system_admin

messages_bp = Blueprint('messages', __name__)


@messages_bp.route('/messages/send', methods=['POST'])
@jwt_required()
def send_message():
    """
    Envia uma mensagem privada ou para um grupo. (Pontos 1.4 e 1.5)
    Permite que o usuário envie mensagens para si mesmo. (Ponto 1.10)
    """
    conn = None
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()
        conteudo = data.get('conteudo')
        destinatario_usuario_id = data.get('destinatario_usuario_id')
        grupo_id = data.get('grupo_id')

        if not conteudo:
            return jsonify({"success": False, "message": "O conteúdo da mensagem não pode estar vazio."}), 400

        if (destinatario_usuario_id is not None) == (grupo_id is not None):
            return jsonify({"success": False, "message": "A mensagem deve ter um destinatário ou um grupo, mas não ambos."}), 400

        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        if destinatario_usuario_id:
            for bloqueador, bloqueado, msg in [
                (int(current_user_id), destinatario_usuario_id, "Você bloqueou este usuário e não pode enviar mensagens para ele."),
                (destinatario_usuario_id, int(current_user_id), "Você foi bloqueado por este usuário e não pode enviar mensagens para ele.")
            ]:
                if fetch_query(conn, "SELECT 1 FROM bloqueio_usuario WHERE bloqueador_id = %s AND bloqueado_id = %s", (bloqueador, bloqueado), fetchone=True):
                    return jsonify({"success": False, "message": msg}), 403

            dest = fetch_query(conn, "SELECT id_usuario FROM usuario WHERE id_usuario = %s AND ativo = TRUE", (destinatario_usuario_id,), fetchone=True)
            if not dest:
                return jsonify({"success": False, "message": "Destinatário não encontrado ou inativo."}), 404

            execute_query(
                conn,
                "INSERT INTO mensagem (remetente_usuario_id, destinatario_usuario_id, conteudo, data_envio) VALUES (%s, %s, %s, %s)",
                (int(current_user_id), destinatario_usuario_id, conteudo, datetime.now())
            )
            return jsonify({"success": True, "message": "Mensagem privada enviada com sucesso!"}), 201

        # Mensagem para grupo
        is_member = fetch_query(
            conn,
            "SELECT 1 FROM membro_grupo WHERE usuario_id = %s AND grupo_id = %s",
            (int(current_user_id), grupo_id),
            fetchone=True
        )
        if not is_member:
            return jsonify({"success": False, "message": "Você não é membro deste grupo e não pode enviar mensagens."}), 403

        execute_query(
            conn,
            "INSERT INTO mensagem (remetente_usuario_id, grupo_id, conteudo, data_envio) VALUES (%s, %s, %s, %s)",
            (int(current_user_id), grupo_id, conteudo, datetime.now())
        )
        return jsonify({"success": True, "message": "Mensagem para o grupo enviada com sucesso!"}), 201

    except Error as e:
        print(f"[Messages] Erro ao enviar mensagem: {e}")
        return jsonify({"success": False, "message": f"Erro interno ao enviar mensagem: {e}"}), 500
    finally:
        if conn:
            conn.close()


def _serialize_messages(messages: list) -> list:
    """Serializa campos datetime e IDs das mensagens para JSON."""
    for msg in messages:
        if isinstance(msg.get('timestamp'), datetime):
            msg['timestamp'] = msg['timestamp'].isoformat()
        for key in ('remetente_id', 'destinatario_usuario_id'):
            if msg.get(key) is not None:
                msg[key] = str(msg[key])
    return messages


@messages_bp.route('/messages/private/<int:other_user_id>', methods=['GET'])
@jwt_required()
def get_private_messages(other_user_id):
    """Obtém o histórico de mensagens privadas entre o usuário logado e outro."""
    conn = None
    try:
        current_user_id = get_jwt_identity()
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        other_user = fetch_query(conn, "SELECT 1 FROM usuario WHERE id_usuario = %s AND ativo = TRUE", (other_user_id,), fetchone=True)
        if not other_user:
            return jsonify({"success": False, "message": "Usuário não encontrado."}), 404

        messages = fetch_query(
            conn,
            """
            SELECT m.id_mensagem, m.remetente_usuario_id AS remetente_id,
                   u_rem.nome AS remetente_nome, m.conteudo, m.data_envio AS timestamp
            FROM mensagem m
            JOIN usuario u_rem ON m.remetente_usuario_id = u_rem.id_usuario
            WHERE (m.remetente_usuario_id = %s AND m.destinatario_usuario_id = %s)
               OR (m.remetente_usuario_id = %s AND m.destinatario_usuario_id = %s)
            ORDER BY m.data_envio ASC
            """,
            (int(current_user_id), other_user_id, other_user_id, int(current_user_id))
        )

        if messages is None:
            return jsonify({"success": False, "message": "Erro interno ao buscar mensagens privadas."}), 500

        return jsonify({"success": True, "data": _serialize_messages(messages)}), 200

    except Error as e:
        print(f"[Messages] Erro ao obter mensagens privadas: {e}")
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@messages_bp.route('/messages/group/<int:group_id>', methods=['GET'])
@jwt_required()
def get_group_messages(group_id):
    """Obtém o histórico de mensagens de um grupo específico."""
    conn = None
    try:
        current_user_id = get_jwt_identity()
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        is_member = fetch_query(
            conn,
            "SELECT 1 FROM membro_grupo WHERE usuario_id = %s AND grupo_id = %s",
            (int(current_user_id), group_id),
            fetchone=True
        )
        if not is_member:
            return jsonify({"success": False, "message": "Você não é membro deste grupo e não pode ver suas mensagens."}), 403

        messages = fetch_query(
            conn,
            """
            SELECT m.id_mensagem, m.remetente_usuario_id AS remetente_id,
                   u.nome AS remetente_nome, m.conteudo, m.data_envio AS timestamp
            FROM mensagem m
            JOIN usuario u ON m.remetente_usuario_id = u.id_usuario
            WHERE m.grupo_id = %s
            ORDER BY m.data_envio ASC
            """,
            (group_id,)
        )

        if messages is None:
            return jsonify({"success": False, "message": "Erro interno ao buscar mensagens do grupo."}), 500

        return jsonify({"success": True, "data": _serialize_messages(messages)}), 200

    except Error as e:
        print(f"[Messages] Erro ao obter mensagens do grupo: {e}")
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@messages_bp.route('/messages/search', methods=['GET'])
@jwt_required()
def search_messages():
    """
    Busca mensagens por usuário, grupo, conteúdo e/ou data. (Ponto 1.8)
    O usuário só pode ver mensagens que ele participa.
    """
    conn = None
    try:
        current_user_id = get_jwt_identity()
        search_user_id = request.args.get('user_id', type=int)
        search_group_id = request.args.get('group_id', type=int)
        content_keyword = request.args.get('content')
        start_date_str = request.args.get('start_date')
        end_date_str = request.args.get('end_date')

        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        query = """
        SELECT m.id_mensagem,
               m.remetente_usuario_id AS remetente_id,
               u_rem.nome AS remetente_nome,
               m.destinatario_usuario_id,
               u_dest.nome AS destinatario_nome,
               m.grupo_id,
               g.nome_grupo AS grupo_nome,
               m.conteudo,
               m.data_envio AS timestamp
        FROM mensagem m
        JOIN usuario u_rem ON m.remetente_usuario_id = u_rem.id_usuario
        LEFT JOIN usuario u_dest ON m.destinatario_usuario_id = u_dest.id_usuario
        LEFT JOIN grupo g ON m.grupo_id = g.id_grupo
        WHERE 1=1
        """
        params = []

        query += " AND (m.remetente_usuario_id = %s OR m.destinatario_usuario_id = %s OR m.grupo_id IN (SELECT grupo_id FROM membro_grupo WHERE usuario_id = %s))"
        params.extend([int(current_user_id), int(current_user_id), int(current_user_id)])

        if search_user_id:
            query += " AND m.grupo_id IS NULL AND (m.remetente_usuario_id = %s OR m.destinatario_usuario_id = %s)"
            params.extend([search_user_id, search_user_id])

        if search_group_id:
            query += " AND m.grupo_id = %s"
            params.append(search_group_id)
            if not fetch_query(conn, "SELECT 1 FROM membro_grupo WHERE usuario_id = %s AND grupo_id = %s", (int(current_user_id), search_group_id), fetchone=True):
                return jsonify({"success": False, "message": "Você não é membro deste grupo."}), 403

        if content_keyword:
            query += " AND m.conteudo LIKE %s"
            params.append(f"%{content_keyword}%")

        if start_date_str:
            try:
                query += " AND m.data_envio >= %s"
                params.append(datetime.strptime(start_date_str, '%Y-%m-%d'))
            except ValueError:
                return jsonify({"success": False, "message": "Formato de data inicial inválido. Use AAAA-MM-DD."}), 400

        if end_date_str:
            try:
                end_dt = datetime.strptime(end_date_str, '%Y-%m-%d').replace(hour=23, minute=59, second=59)
                query += " AND m.data_envio <= %s"
                params.append(end_dt)
            except ValueError:
                return jsonify({"success": False, "message": "Formato de data final inválido. Use AAAA-MM-DD."}), 400

        query += " ORDER BY m.data_envio DESC"
        messages = fetch_query(conn, query, tuple(params))

        if messages is None:
            return jsonify({"success": False, "message": "Erro interno ao buscar mensagens."}), 500

        return jsonify({"success": True, "data": _serialize_messages(messages)}), 200

    except Error as e:
        print(f"[Messages] Erro ao buscar mensagens: {e}")
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@messages_bp.route('/messages/<int:message_id>/edit', methods=['PUT'])
@jwt_required()
def edit_message(message_id):
    """
    Edita o conteúdo de uma mensagem. (Ponto 1.8)
    Somente o remetente pode editar.
    """
    conn = None
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()
        new_content = data.get('conteudo')

        if not new_content:
            return jsonify({"success": False, "message": "O novo conteúdo da mensagem não pode estar vazio."}), 400

        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        message = fetch_query(conn, "SELECT remetente_usuario_id FROM mensagem WHERE id_mensagem = %s", (message_id,), fetchone=True)
        if not message:
            return jsonify({"success": False, "message": "Mensagem não encontrada."}), 404
        if message['remetente_usuario_id'] != int(current_user_id):
            return jsonify({"success": False, "message": "Você não tem permissão para editar esta mensagem."}), 403

        execute_query(conn, "UPDATE mensagem SET conteudo = %s, data_envio = NOW() WHERE id_mensagem = %s", (new_content, message_id))
        return jsonify({"success": True, "message": "Mensagem atualizada com sucesso!"}), 200

    except Error as e:
        print(f"[Messages] Erro ao editar mensagem: {e}")
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@messages_bp.route('/messages/<int:message_id>/delete', methods=['DELETE'])
@jwt_required()
def delete_message(message_id):
    """
    Deleta uma mensagem fisicamente. (Ponto 1.8)
    Somente o remetente ou um admin do sistema pode deletar.
    """
    conn = None
    try:
        current_user_id = get_jwt_identity()
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        message = fetch_query(conn, "SELECT remetente_usuario_id FROM mensagem WHERE id_mensagem = %s", (message_id,), fetchone=True)
        if not message:
            return jsonify({"success": False, "message": "Mensagem não encontrada."}), 404

        if message['remetente_usuario_id'] != int(current_user_id) and not is_user_system_admin(int(current_user_id)):
            return jsonify({"success": False, "message": "Você não tem permissão para deletar esta mensagem."}), 403

        execute_query(conn, "DELETE FROM visualizacao_mensagem WHERE mensagem_id = %s", (message_id,))
        execute_query(conn, "DELETE FROM mensagem WHERE id_mensagem = %s", (message_id,))
        return jsonify({"success": True, "message": "Mensagem deletada com sucesso!"}), 200

    except Error as e:
        print(f"[Messages] Erro ao deletar mensagem: {e}")
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@messages_bp.route('/messages/<int:message_id>/soft_remove', methods=['POST'])
@jwt_required()
def soft_remove_message(message_id):
    """
    Remove uma mensagem da caixa do usuário (exclusão lógica).
    A mensagem é marcada como removida na tabela visualizacao_mensagem.
    """
    conn = None
    try:
        current_user_id = get_jwt_identity()
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        msg_exists = fetch_query(conn, "SELECT 1 FROM mensagem WHERE id_mensagem = %s", (message_id,), fetchone=True)
        if not msg_exists:
            return jsonify({"success": False, "message": "Mensagem não encontrada."}), 404

        participant = fetch_query(
            conn,
            """
            SELECT CASE
                WHEN m.remetente_usuario_id = %s THEN TRUE
                WHEN m.destinatario_usuario_id = %s THEN TRUE
                WHEN mg.usuario_id = %s THEN TRUE
                ELSE FALSE
            END AS is_participant
            FROM mensagem m
            LEFT JOIN membro_grupo mg ON m.grupo_id = mg.grupo_id AND mg.usuario_id = %s
            WHERE m.id_mensagem = %s
            LIMIT 1
            """,
            (int(current_user_id), int(current_user_id), int(current_user_id), int(current_user_id), message_id),
            fetchone=True
        )
        if not participant or not participant['is_participant']:
            return jsonify({"success": False, "message": "Você não é participante desta mensagem."}), 403

        execute_query(
            conn,
            """
            INSERT INTO visualizacao_mensagem (usuario_id, mensagem_id, removida_pelo_usuario)
            VALUES (%s, %s, TRUE)
            ON DUPLICATE KEY UPDATE removida_pelo_usuario = TRUE
            """,
            (int(current_user_id), message_id)
        )
        return jsonify({"success": True, "message": "Mensagem removida de sua caixa com sucesso (exclusão lógica)."}), 200

    except Error as e:
        print(f"[Messages] Erro ao remover mensagem (soft): {e}")
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@messages_bp.route('/messages/auto_delete_removed', methods=['POST'])
@jwt_required()
def auto_delete_removed_messages():
    """
    Exclui automaticamente mensagens removidas por todos os participantes. (Ponto 2.8)
    Somente administradores do sistema podem acionar.
    """
    conn = None
    try:
        current_user_id = get_jwt_identity()
        if not is_user_system_admin(int(current_user_id)):
            return jsonify({"success": False, "message": "Acesso negado. Apenas administradores do sistema podem acionar a exclusão automática."}), 403

        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        to_delete = fetch_query(
            conn,
            """
            SELECT m.id_mensagem
            FROM mensagem m
            JOIN visualizacao_mensagem vm_rem  ON vm_rem.mensagem_id  = m.id_mensagem AND vm_rem.usuario_id  = m.remetente_usuario_id  AND vm_rem.removida_pelo_usuario  = TRUE
            JOIN visualizacao_mensagem vm_dest ON vm_dest.mensagem_id = m.id_mensagem AND vm_dest.usuario_id = m.destinatario_usuario_id AND vm_dest.removida_pelo_usuario = TRUE
            WHERE m.grupo_id IS NULL
            """
        )

        count = 0
        if to_delete:
            for msg in to_delete:
                mid = msg['id_mensagem']
                execute_query(conn, "DELETE FROM visualizacao_mensagem WHERE mensagem_id = %s", (mid,))
                if execute_query(conn, "DELETE FROM mensagem WHERE id_mensagem = %s", (mid,)):
                    count += 1

        return jsonify({
            "success": True,
            "message": f"Operação concluída. {count} mensagens privadas foram excluídas.",
            "messages_deleted_count": count
        }), 200

    except Error as e:
        print(f"[Messages] Erro na exclusão automática: {e}")
        if conn:
            conn.rollback()
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()
