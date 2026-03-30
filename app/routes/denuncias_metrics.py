from datetime import datetime

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from mysql.connector import Error

from app.db.connection import create_db_connection, execute_query, fetch_query
from app.utils.auth_helpers import is_user_system_admin

denuncias_bp = Blueprint('denuncias', __name__)
metrics_bp = Blueprint('metrics', __name__)

# ---------------------------------------------------------------------------
# Denúncias
# ---------------------------------------------------------------------------

@denuncias_bp.route('/denuncias/report', methods=['POST'])
@jwt_required()
def report_denuncia():
    """
    Permite que um usuário envie uma denúncia. (Ponto 1.6)
    Pode denunciar mensagens, usuários ou grupos.
    """
    conn = None
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()

        tipo_denuncia = data.get('tipo_denuncia')
        id_referencia = data.get('id_referencia')
        motivo = data.get('motivo')
        detalhes = data.get('detalhes')

        if not all([tipo_denuncia, id_referencia, motivo]):
            return jsonify({"success": False, "message": "tipo_denuncia, id_referencia e motivo são obrigatórios."}), 400

        valid_types = {'mensagem': 'mensagem', 'usuario': 'usuario', 'grupo': 'grupo'}
        if tipo_denuncia not in valid_types:
            return jsonify({"success": False, "message": "Tipo de denúncia inválido. Use 'mensagem', 'usuario' ou 'grupo'."}), 400

        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        check_queries = {
            'mensagem': "SELECT 1 FROM mensagem WHERE id_mensagem = %s",
            'usuario':  "SELECT 1 FROM usuario WHERE id_usuario = %s",
            'grupo':    "SELECT 1 FROM grupo WHERE id_grupo = %s"
        }
        exists = fetch_query(conn, check_queries[tipo_denuncia], (id_referencia,), fetchone=True)
        if not exists:
            return jsonify({"success": False, "message": f"O {tipo_denuncia} com ID {id_referencia} não foi encontrado."}), 404

        denunciado_usuario_id = id_referencia if tipo_denuncia == 'usuario' else None
        mensagem_id          = id_referencia if tipo_denuncia == 'mensagem' else None
        grupo_id             = id_referencia if tipo_denuncia == 'grupo'    else None

        denuncia_id = execute_query(
            conn,
            """
            INSERT INTO denuncia
                (denunciante_usuario_id, denunciado_usuario_id, mensagem_id, grupo_id,
                 motivo, detalhes, data_denuncia, status_denuncia)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'pendente')
            """,
            (int(current_user_id), denunciado_usuario_id, mensagem_id, grupo_id, motivo, detalhes, datetime.now())
        )

        if denuncia_id:
            return jsonify({"success": True, "message": "Denúncia registrada com sucesso!", "id_denuncia": denuncia_id}), 201
        return jsonify({"success": False, "message": "Falha ao registrar denúncia."}), 500

    except Error as e:
        print(f"[Denuncias] Erro ao registrar: {e}")
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@denuncias_bp.route('/denuncias', methods=['GET'])
@jwt_required()
def get_denuncias():
    """
    Lista todas as denúncias registradas. (Questão 2.4)
    Somente administradores do sistema podem acessar.
    """
    conn = None
    try:
        current_user_id = get_jwt_identity()
        if not is_user_system_admin(int(current_user_id)):
            return jsonify({"success": False, "message": "Acesso negado. Apenas administradores do sistema podem listar denúncias."}), 403

        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        denuncias = fetch_query(
            conn,
            """
            SELECT
                d.id_denuncia,
                d.denunciante_usuario_id, u_den.nome AS denunciante_nome,
                d.denunciado_usuario_id,  u_ddo.nome AS denunciado_nome,
                d.mensagem_id, m.conteudo AS mensagem_conteudo,
                d.grupo_id,   g.nome_grupo AS grupo_nome,
                d.motivo, d.detalhes, d.data_denuncia, d.status_denuncia
            FROM denuncia d
            JOIN  usuario u_den ON d.denunciante_usuario_id = u_den.id_usuario
            LEFT JOIN usuario u_ddo ON d.denunciado_usuario_id = u_ddo.id_usuario
            LEFT JOIN mensagem m   ON d.mensagem_id = m.id_mensagem
            LEFT JOIN grupo g      ON d.grupo_id    = g.id_grupo
            ORDER BY d.data_denuncia DESC
            """
        )

        if denuncias:
            for d in denuncias:
                if isinstance(d.get('data_denuncia'), datetime):
                    d['data_denuncia'] = d['data_denuncia'].isoformat()
            return jsonify({"success": True, "data": denuncias}), 200

        return jsonify({"success": True, "data": [], "message": "Nenhuma denúncia encontrada."}), 200

    except Error as e:
        print(f"[Denuncias] Erro ao listar: {e}")
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


# ---------------------------------------------------------------------------
# Métricas — todas exigem is_system_admin
# ---------------------------------------------------------------------------

def _require_admin():
    """Helper que retorna (user_id, None) ou (None, response_403)."""
    uid = get_jwt_identity()
    if not is_user_system_admin(int(uid)):
        return None, (jsonify({"success": False, "message": "Acesso negado. Apenas administradores do sistema podem acessar esta métrica."}), 403)
    return int(uid), None


@metrics_bp.route('/metrics/average_messages_received', methods=['GET'])
@jwt_required()
def get_average_messages_received():
    """Calcula o percentual de mensagens recebidas por cada usuário. (Questão 2.1)"""
    _, err = _require_admin()
    if err:
        return err

    conn = None
    try:
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        total_sent = fetch_query(conn, "SELECT COUNT(id_mensagem) AS total FROM mensagem", fetchone=True)
        total = total_sent['total'] if total_sent else 0

        per_user = fetch_query(
            conn,
            """
            SELECT u.id_usuario, u.nome, COUNT(m.id_mensagem) AS mensagens_recebidas
            FROM usuario u
            LEFT JOIN mensagem m ON u.id_usuario = m.destinatario_usuario_id AND m.grupo_id IS NULL
            GROUP BY u.id_usuario, u.nome
            ORDER BY mensagens_recebidas DESC, u.nome ASC
            """
        )
        if per_user is None:
            return jsonify({"success": False, "message": "Erro ao buscar dados."}), 500

        result = [
            {
                "id_usuario": row['id_usuario'],
                "nome": row['nome'],
                "mensagens_recebidas": row['mensagens_recebidas'],
                "percentual_recebido": round(row['mensagens_recebidas'] / total * 100, 2) if total > 0 else 0
            }
            for row in per_user
        ]
        return jsonify({"success": True, "data": {"total_mensagens_enviadas_no_sistema": total, "percentual_por_usuario": result}}), 200

    except Error as e:
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@metrics_bp.route('/metrics/most_friends', methods=['GET'])
@jwt_required()
def get_most_friends():
    """Identifica os usuários com mais amigos (conversas privadas). (Questão 2.2)"""
    _, err = _require_admin()
    if err:
        return err

    conn = None
    try:
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        data = fetch_query(
            conn,
            """
            SELECT u.id_usuario, u.nome,
                COUNT(DISTINCT CASE
                    WHEN m.remetente_usuario_id   = u.id_usuario THEN m.destinatario_usuario_id
                    WHEN m.destinatario_usuario_id = u.id_usuario THEN m.remetente_usuario_id
                END) AS numero_de_amigos_distintos
            FROM usuario u
            LEFT JOIN mensagem m ON (u.id_usuario = m.remetente_usuario_id OR u.id_usuario = m.destinatario_usuario_id)
                                AND m.grupo_id IS NULL
            GROUP BY u.id_usuario, u.nome
            ORDER BY numero_de_amigos_distintos DESC, u.nome ASC
            """
        )
        return jsonify({"success": True, "data": data or []}), 200

    except Error as e:
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@metrics_bp.route('/metrics/group_member_counts', methods=['GET'])
@jwt_required()
def get_group_member_counts():
    """Indica a quantidade de usuários em cada grupo. (Questão 2.3)"""
    _, err = _require_admin()
    if err:
        return err

    conn = None
    try:
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        data = fetch_query(
            conn,
            """
            SELECT g.id_grupo, g.nome_grupo, COUNT(mg.usuario_id) AS total_membros
            FROM grupo g
            LEFT JOIN membro_grupo mg ON g.id_grupo = mg.grupo_id
            WHERE g.ativo = TRUE
            GROUP BY g.id_grupo, g.nome_grupo
            ORDER BY total_membros DESC, g.nome_grupo ASC
            """
        )
        return jsonify({"success": True, "data": data or []}), 200

    except Error as e:
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@metrics_bp.route('/metrics/users_with_many_denuncias', methods=['GET'])
@jwt_required()
def get_users_with_many_denuncias():
    """Lista os usuários denunciados mais de 3 vezes. (Questão 2.4)"""
    _, err = _require_admin()
    if err:
        return err

    conn = None
    try:
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        data = fetch_query(
            conn,
            """
            SELECT u.id_usuario, u.nome, u.email, COUNT(d.id_denuncia) AS total_denuncias_recebidas
            FROM usuario u
            JOIN denuncia d ON u.id_usuario = d.denunciado_usuario_id
            GROUP BY u.id_usuario, u.nome, u.email
            HAVING total_denuncias_recebidas > 3
            ORDER BY total_denuncias_recebidas DESC, u.nome ASC
            """
        )
        return jsonify({"success": True, "data": data or []}), 200

    except Error as e:
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@metrics_bp.route('/metrics/common_denuncia_motives', methods=['GET'])
@jwt_required()
def get_common_denuncia_motives():
    """Indica os motivos mais comuns de denúncia. (Questão 2.5)"""
    _, err = _require_admin()
    if err:
        return err

    conn = None
    try:
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        data = fetch_query(
            conn,
            """
            SELECT motivo, COUNT(id_denuncia) AS total_ocorrencias
            FROM denuncia
            GROUP BY motivo
            ORDER BY total_ocorrencias DESC, motivo ASC
            """
        )
        return jsonify({"success": True, "data": data or []}), 200

    except Error as e:
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@metrics_bp.route('/metrics/users_in_most_groups', methods=['GET'])
@jwt_required()
def get_users_in_most_groups():
    """Indica os usuários que estão em mais grupos. (Questão 2.6)"""
    _, err = _require_admin()
    if err:
        return err

    conn = None
    try:
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        data = fetch_query(
            conn,
            """
            SELECT u.id_usuario, u.nome, u.email, COUNT(mg.grupo_id) AS total_grupos_pertencidos
            FROM usuario u
            JOIN membro_grupo mg ON u.id_usuario = mg.usuario_id
            JOIN grupo g         ON mg.grupo_id  = g.id_grupo
            WHERE g.ativo = TRUE
            GROUP BY u.id_usuario, u.nome, u.email
            ORDER BY total_grupos_pertencidos DESC, u.nome ASC
            """
        )
        return jsonify({"success": True, "data": data or []}), 200

    except Error as e:
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()


@metrics_bp.route('/metrics/longest_inactive_sender', methods=['GET'])
@jwt_required()
def get_longest_inactive_sender():
    """Identifica o usuário há mais tempo sem enviar mensagens. (Questão 2.7)"""
    _, err = _require_admin()
    if err:
        return err

    conn = None
    try:
        conn = create_db_connection()
        if not conn:
            return jsonify({"success": False, "message": "Erro de conexão com o banco de dados."}), 500

        row = fetch_query(
            conn,
            """
            SELECT u.id_usuario, u.nome, u.email, MAX(m.data_envio) AS ultima_data_envio
            FROM usuario u
            JOIN mensagem m ON u.id_usuario = m.remetente_usuario_id
            GROUP BY u.id_usuario, u.nome, u.email
            ORDER BY ultima_data_envio ASC
            LIMIT 1
            """,
            fetchone=True
        )

        if not row:
            return jsonify({"success": True, "data": {}, "message": "Nenhum usuário com mensagens enviadas encontrado."}), 200

        last_sent = row['ultima_data_envio']
        diff = datetime.now() - last_sent

        return jsonify({
            "success": True,
            "data": {
                "id_usuario": row['id_usuario'],
                "nome": row['nome'],
                "email": row['email'],
                "ultima_data_envio": last_sent.isoformat(),
                "tempo_desde_ultima_mensagem": {
                    "dias": diff.days,
                    "horas": diff.seconds // 3600,
                    "minutos": (diff.seconds % 3600) // 60,
                    "segundos": diff.seconds % 60
                }
            }
        }), 200

    except Error as e:
        return jsonify({"success": False, "message": f"Erro interno: {e}"}), 500
    finally:
        if conn:
            conn.close()
