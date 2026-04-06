from flask import Flask
from flask_cors import CORS
from config import FLASK_PORT, FLASK_DEBUG
from api.routes import api_bp
from models.database import init_db


def create_app():
    app = Flask(__name__)
    CORS(app)

    # 注册蓝图
    app.register_blueprint(api_bp, url_prefix="/api")

    # 初始化数据库
    with app.app_context():
        init_db()

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(host="0.0.0.0", port=FLASK_PORT, debug=FLASK_DEBUG)
