import os
import mysql.connector
from mysql.connector import Error
from dotenv import load_dotenv

load_dotenv()

DB_HOST = os.getenv("DB_HOST")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_NAME = os.getenv("DB_NAME")


def create_db_connection():
    """Cria e retorna uma nova conexão com o banco de dados MySQL."""
    try:
        connection = mysql.connector.connect(
            host=DB_HOST,
            user=DB_USER,
            passwd=DB_PASSWORD,
            database=DB_NAME
        )
        return connection
    except Error as e:
        print(f"[DB] Erro ao conectar ao MySQL: '{e}'")
        return None


def execute_query(connection, query, params=None):
    """
    Executa uma query de escrita (INSERT, UPDATE, DELETE).
    Retorna o lastrowid em inserts, True em outros casos, ou False em erro.
    """
    cursor = connection.cursor()
    try:
        cursor.execute(query, params)
        connection.commit()
        return cursor.lastrowid if cursor.lastrowid else True
    except Error as e:
        print(f"[DB] Erro ao executar query: '{e}'")
        connection.rollback()
        return False
    finally:
        cursor.close()


def fetch_query(connection, query, params=None, fetchone=False):
    """
    Executa uma query de leitura (SELECT).
    Retorna um dicionário (fetchone=True) ou lista de dicionários, ou None em erro.
    """
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(query, params)
        return cursor.fetchone() if fetchone else cursor.fetchall()
    except Error as e:
        print(f"[DB] MySQL Error ao buscar dados: '{e}'")
        return None
    except Exception as e:
        print(f"[DB] Erro inesperado ao buscar dados: '{type(e).__name__}: {e}'")
        return None
    finally:
        cursor.close()
