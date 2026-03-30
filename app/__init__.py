import os
from flask import Flask
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from dotenv import load_dotenv

load_dotenv()


def create_app():
    """Factory da aplicação Flask. Registra todos os blueprints e extensões."""
    app = Flask(__name__)
    CORS(app)

    app.config["JWT_SECRET_KEY"] = os.getenv(
        "JWT_SECRET_KEY",
        "uma_chave_secreta_padrao_muito_insegura_em_producao"
    )
    JWTManager(app)

    # Importações locais para evitar importações circulares
    from app.routes.auth import auth_bp
    from app.routes.users import users_bp
    from app.routes.messages import messages_bp
    from app.routes.groups import groups_bp
    from app.routes.denuncias_metrics import denuncias_bp, metrics_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(messages_bp)
    app.register_blueprint(groups_bp)
    app.register_blueprint(denuncias_bp)
    app.register_blueprint(metrics_bp)

    @app.route('/')
    def home():
        return "Servidor de Mensagens API está rodando!", 200

    return app
