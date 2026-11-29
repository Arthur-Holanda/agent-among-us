"""Testes offline dos helpers visuais (ui/styles.py) e do roteador (app.py)."""

from pathlib import Path

import pytest

from core.models import RoleId
from ui import styles

RAIZ = Path(__file__).resolve().parent.parent


def test_todos_os_papeis_tem_metadados_e_sprite():
    for role in RoleId:
        meta = styles.ROLE_META[role]
        assert {"cargo", "cor", "hex", "descricao", "arquivo"} <= set(meta)
        assert (styles.ASSETS_DIR / meta["arquivo"]).exists()
        assert styles.get_sprite_base64(role).startswith("data:image/png;base64,")


def test_cores_conforme_spec():
    esperado = {
        RoleId.FINANCEIRO: "#E53935",
        RoleId.RH: "#1E88E5",
        RoleId.CONTROLADORIA: "#43A047",
        RoleId.COMPRAS: "#F9A825",
        RoleId.CHEFE: "#00ACC1",
    }
    assert {r: styles.ROLE_META[r]["hex"] for r in RoleId} == esperado


def test_balao_escapa_html_da_fala():
    html_saida = styles.speech_bubble_html(RoleId.RH, '<script>alert("x")</script>')
    assert "<script>" not in html_saida
    assert "&lt;script&gt;" in html_saida


def test_balao_mostra_cobertura():
    html_saida = styles.speech_bubble_html(RoleId.RH, "ok", covering_role_id=RoleId.FINANCEIRO)
    assert "Cobrindo: Gerente Financeiro" in html_saida


def test_card_demitido_tem_selo_e_classe():
    demitido = styles.agent_card_html(RoleId.COMPRAS, "texto", fired=True)
    vivo = styles.agent_card_html(RoleId.COMPRAS, "texto", fired=False)
    assert "agent-fired" in demitido and "DEMITIDO" in demitido
    assert "agent-fired" not in vivo and "DEMITIDO" not in vivo


def test_banner_do_chefe_tem_rotulo():
    assert styles.CHIEF_LABEL in styles.chief_banner_html("Bom dia")


def test_css_tem_as_classes_do_spec():
    for trecho in (".agent-fired", "grayscale(100%)", "opacity: 0.45", "#1E222B", "border-left: 5px"):
        assert trecho in styles.GLOBAL_CSS


def test_app_abre_na_rota_inicio_sem_erro():
    testing = pytest.importorskip("streamlit.testing.v1")
    at = testing.AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30).run()
    assert not at.exception
    # Tela 1 (rota padrão): pede o PIN do apresentador
    assert [t.label for t in at.text_input] == ["PIN do Apresentador"]
    assert any("Among Us dos Agentes" in m.value for m in at.markdown)
