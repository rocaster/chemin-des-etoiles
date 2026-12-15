"""Configuracao insegura nao pode ser o padrao: SECRET_KEY obrigatoria no Azure e modo teste desligado."""
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
with patch("dotenv.load_dotenv", return_value=False):
    import app as A

_VARIAVEIS = ("SECRET_KEY", "WEBSITE_SITE_NAME", "NCL_USUARIOS_TESTE", "NCL_SENHA_TESTE")


def _importar_app(tmp_path, **env_extra):
    """Importa app.py num processo novo, a partir de uma pasta vazia (sem .env), e devolve o resultado."""
    env = {k: v for k, v in os.environ.items() if k not in _VARIAVEIS}
    env.update(env_extra)
    codigo = (
        "import sys; sys.path.insert(0, %r)\n"
        "import app\n"
        "print(sorted(app.USUARIOS_TESTE), len(app.app.secret_key), app.app.config['SESSION_COOKIE_SECURE'])\n"
    ) % str(RAIZ)
    return subprocess.run([sys.executable, "-c", codigo], cwd=tmp_path, env=env,
                          capture_output=True, text=True, timeout=60)


def test_azure_sem_secret_key_nao_sobe(tmp_path):
    r = _importar_app(tmp_path, WEBSITE_SITE_NAME="app-ncl-simulado")
    assert r.returncode != 0
    assert "SECRET_KEY nao definida" in r.stderr


def test_azure_com_secret_key_usa_cookie_secure(tmp_path):
    r = _importar_app(tmp_path, WEBSITE_SITE_NAME="app-ncl-simulado", SECRET_KEY="x" * 64)
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ["[]", "64", "True"]


def test_local_sem_secret_key_usa_chave_aleatoria_e_sem_usuario_teste(tmp_path):
    r = _importar_app(tmp_path)
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ["[]", "64", "False"]
    assert "dev-somente-local" not in (RAIZ / "app.py").read_text(encoding="utf-8")


@pytest.fixture
def cliente_com_usuario_teste(monkeypatch):
    monkeypatch.setattr(A, "USUARIOS_TESTE", {"teste"})
    A.app.config["TESTING"] = True
    return A.app.test_client()


def test_login_teste_sem_senha_configurada_e_recusado(cliente_com_usuario_teste, monkeypatch):
    monkeypatch.delenv("NCL_SENHA_TESTE", raising=False)
    r = cliente_com_usuario_teste.post("/login", data={"usuario": "teste", "senha": "qualquer"})
    assert r.status_code == 401
    with cliente_com_usuario_teste.session_transaction() as s:
        assert "teste" not in s


def test_login_teste_com_senha_errada_e_recusado(cliente_com_usuario_teste, monkeypatch):
    monkeypatch.setenv("NCL_SENHA_TESTE", "senha-certa")
    r = cliente_com_usuario_teste.post("/login", data={"usuario": "teste", "senha": "senha-errada"})
    assert r.status_code == 401


def test_login_teste_com_senha_certa_entra(cliente_com_usuario_teste, monkeypatch):
    monkeypatch.setenv("NCL_SENHA_TESTE", "senha-certa")
    r = cliente_com_usuario_teste.post("/login", data={"usuario": "teste", "senha": "senha-certa"})
    assert r.status_code == 302
    with cliente_com_usuario_teste.session_transaction() as s:
        assert s.get("teste") == "teste"
