from mysql.connector import Error
from app.db.connection import create_db_connection, fetch_query


def is_user_system_admin(user_id: int) -> bool:
    """Verifica se um usuário é administrador do sistema."""
    conn = None
    try:
        conn = create_db_connection()
        if not conn:
            return False
        result = fetch_query(
            conn,
            "SELECT is_system_admin FROM usuario WHERE id_usuario = %s",
            (user_id,),
            fetchone=True
        )
        return bool(result and result.get('is_system_admin'))
    except Error as e:
        print(f"[Auth] Erro ao verificar admin do sistema: {e}")
        return False
    finally:
        if conn:
            conn.close()


def is_user_group_admin(user_id: int, group_id: int) -> bool:
    """Verifica se um usuário é administrador de um grupo específico."""
    conn = None
    try:
        conn = create_db_connection()
        if not conn:
            return False
        result = fetch_query(
            conn,
            "SELECT is_group_admin FROM membro_grupo WHERE usuario_id = %s AND grupo_id = %s",
            (user_id, group_id),
            fetchone=True
        )
        return bool(result and result.get('is_group_admin'))
    except Error as e:
        print(f"[Auth] Erro ao verificar admin do grupo: {e}")
        return False
    finally:
        if conn:
            conn.close()
